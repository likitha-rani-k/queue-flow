import math

from data_structures.hash_table import HashTable
from data_structures.min_heap import MinHeap
from models import LEVEL_NORMAL, LEVEL_PRIORITY, Patient
from scheduler import (
    SOURCE_EMERGENCY,
    SOURCE_NORMAL,
    SOURCE_PRIORITY,
    SOURCE_REVIEW,
    SOURCE_URGENT,
    choose_next,
)

ETA_NOTE = "Emergencies can delay this estimate."


class EtaInfo:
    # Immutable snapshot of one patient's simulated wait estimate.
    def __init__(self, available, people_ahead, wait_seconds, low_minutes, high_minutes, text, note):
        self.available = available
        self.people_ahead = people_ahead
        self.wait_seconds = wait_seconds
        self.low_minutes = low_minutes
        self.high_minutes = high_minutes
        self.text = text
        self.note = note


def format_wait_range(wait_seconds, avg_consult_minutes):
    # Shows a realistic range instead of a falsely exact minute count.
    if wait_seconds < 0:
        wait_seconds = 0
    center = wait_seconds / 60.0
    spread = max(2, int(math.ceil(avg_consult_minutes * 0.5)))
    if center < 0.5:
        low = 0
        high = max(2, int(math.ceil(avg_consult_minutes)))
    else:
        low = int(math.floor(center - spread / 2.0))
        if low < 0:
            low = 0
        high = int(math.ceil(center + spread))
        if high < low + 2:
            high = low + 2
    return (low, high, str(low) + "-" + str(high) + " min")


def _build_doctor_heap(dept, now):
    # Push every doctor who is on duty or on break with a known return time.
    heap = MinHeap(max(4, len(dept.doctors)))
    i = 0
    while i < len(dept.doctors):
        doctor = dept.doctors[i]
        free_time = doctor.expected_free_time(now)
        if free_time is not None:
            heap.push(free_time, doctor)
        i = i + 1
    return heap


def _cursor_value(cursor):
    if cursor is None:
        return None
    return cursor.value


def _run_simulation(
    dept,
    now,
    priority_aging_seconds,
    normal_aging_seconds,
    virtual_patient=None,
):
    # Walk the real doubly linked queues with read-only cursors so nothing is mutated.
    heap = _build_doctor_heap(dept, now)
    if heap.is_empty():
        return (False, HashTable(), None)

    emergency_cur = dept.queues[0].front
    urgent_cur = dept.queues[1].front
    priority_cur = dept.queues[2].front
    normal_cur = dept.queues[3].front
    review_cur = dept.review_queue.front

    # Track whether the optional virtual patient sits at the tail of its chosen level.
    virtual_pending = virtual_patient is not None
    virtual_level = None
    if virtual_patient is not None:
        virtual_level = virtual_patient.level

    def front_for(level, cursor):
        if cursor is not None:
            return cursor.value
        if virtual_pending and virtual_level == level:
            return virtual_patient
        return None

    new_since_review = dept.new_since_review
    last_was_aging = dept.last_was_aging_override
    results = HashTable()
    simulated_count = 0
    virtual_result = None

    while True:
        em_front = front_for(1, emergency_cur)
        ur_front = front_for(2, urgent_cur)
        pr_front = front_for(3, priority_cur)
        no_front = front_for(4, normal_cur)
        re_front = _cursor_value(review_cur)

        source, is_aging = choose_next(
            em_front,
            ur_front,
            pr_front,
            no_front,
            re_front,
            new_since_review,
            last_was_aging,
            now,
            priority_aging_seconds,
            normal_aging_seconds,
        )
        if source is None:
            break

        # Pop earliest doctor first so wait time uses that doctor's actual free time.
        free_time, doctor = heap.pop()
        if free_time < now:
            sim_time = now
        else:
            sim_time = free_time

        # Re-run choose_next at sim_time so future aging thresholds match real behavior.
        source, is_aging = choose_next(
            em_front,
            ur_front,
            pr_front,
            no_front,
            re_front,
            new_since_review,
            last_was_aging,
            sim_time,
            priority_aging_seconds,
            normal_aging_seconds,
        )

        if source == SOURCE_EMERGENCY:
            chosen = em_front
            if emergency_cur is not None:
                emergency_cur = emergency_cur.next
            else:
                virtual_pending = False
            new_since_review = new_since_review + 1
        elif source == SOURCE_URGENT:
            chosen = ur_front
            if urgent_cur is not None:
                urgent_cur = urgent_cur.next
            else:
                virtual_pending = False
            new_since_review = new_since_review + 1
        elif source == SOURCE_PRIORITY:
            chosen = pr_front
            if priority_cur is not None:
                priority_cur = priority_cur.next
            else:
                virtual_pending = False
            new_since_review = new_since_review + 1
        elif source == SOURCE_NORMAL:
            chosen = no_front
            if normal_cur is not None:
                normal_cur = normal_cur.next
            else:
                virtual_pending = False
            new_since_review = new_since_review + 1
        else:
            chosen = re_front
            review_cur = review_cur.next
            new_since_review = 0

        last_was_aging = is_aging
        wait_seconds = sim_time - now
        if wait_seconds < 0:
            wait_seconds = 0
        low, high, range_text = format_wait_range(wait_seconds, doctor.avg_consult_minutes())
        info = EtaInfo(True, simulated_count, wait_seconds, low, high, range_text, ETA_NOTE)

        if virtual_patient is not None and chosen is virtual_patient:
            virtual_result = info
            break
        results.insert(chosen.token, info)
        simulated_count = simulated_count + 1

        next_free = sim_time + doctor.avg_consult_minutes() * 60
        heap.push(next_free, doctor)

    return (True, results, virtual_result)


def refresh_department_eta_cache(dept, now, priority_aging_seconds, normal_aging_seconds, cache_seconds):
    # Recompute once when the queue changed or after 30 s, not on every phone poll.
    cache_fresh = (
        not dept.eta_cache_dirty
        and dept.eta_cache_time is not None
        and (now - dept.eta_cache_time) < cache_seconds
    )
    if cache_fresh:
        return

    available, results, _ = _run_simulation(
        dept,
        now,
        priority_aging_seconds,
        normal_aging_seconds,
        virtual_patient=None,
    )
    dept.eta_cache_available = available
    dept.eta_cache_results = results
    dept.eta_cache_time = now
    dept.eta_cache_dirty = False


def get_cached_eta(dept, token, now, priority_aging_seconds, normal_aging_seconds, cache_seconds):
    refresh_department_eta_cache(dept, now, priority_aging_seconds, normal_aging_seconds, cache_seconds)
    if not dept.eta_cache_available:
        return EtaInfo(False, None, None, None, None, "estimate not available", ETA_NOTE)
    cached = dept.eta_cache_results.search(token)
    if cached is None:
        return EtaInfo(False, None, None, None, None, "estimate not available", ETA_NOTE)
    return cached


def estimate_if_arrive_now(dept, level, now, priority_aging_seconds, normal_aging_seconds):
    # Uses a temporary virtual patient placed at the back of its level without touching real queues.
    if level != LEVEL_PRIORITY and level != LEVEL_NORMAL and level != 1 and level != 2:
        raise ValueError("Invalid level for estimate.")
    virtual = Patient(
        token="__VIRTUAL__",
        service_date="",
        name="Virtual",
        phone="",
        department_code=dept.code,
        level=level,
        registered_at=now,
        secret_code="",
    )
    virtual.queued_time = now
    available, _, result = _run_simulation(
        dept,
        now,
        priority_aging_seconds,
        normal_aging_seconds,
        virtual_patient=virtual,
    )
    if not available or result is None:
        return EtaInfo(False, None, None, None, None, "estimate not available", ETA_NOTE)
    return result
