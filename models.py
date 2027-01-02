from data_structures.circular_buffer import CircularBuffer
from data_structures.doubly_linked_queue import DoublyLinkedQueue
from data_structures.hash_table import HashTable
from data_structures.stack import Stack

# Patient lifecycle statuses.
STATUS_REGISTERED = "REGISTERED"
STATUS_WAITING = "WAITING"
STATUS_CALLED = "CALLED"
STATUS_IN_CONSULT = "IN_CONSULT"
STATUS_DONE = "DONE"
STATUS_AT_LAB = "AT_LAB"
STATUS_CANCELLED = "CANCELLED"
STATUS_MISSED = "MISSED"
STATUS_EXPIRED = "EXPIRED"

# Priority levels (1 is highest urgency).
LEVEL_EMERGENCY = 1
LEVEL_URGENT = 2
LEVEL_PRIORITY = 3
LEVEL_NORMAL = 4

LEVEL_NAMES = {
    LEVEL_EMERGENCY: "Emergency",
    LEVEL_URGENT: "Urgent",
    LEVEL_PRIORITY: "Priority",
    LEVEL_NORMAL: "Normal",
}

VALID_PRIORITY_REASONS = (
    "age_60_plus",
    "pregnant",
    "disability",
    "under_5",
)

# Doctor duty statuses.
DOC_ON_DUTY = "ON_DUTY"
DOC_ON_BREAK = "ON_BREAK"
DOC_OFF_DUTY = "OFF_DUTY"

# Maximum number of missed calls before a token automatically expires.
MAX_MISSES = 2


def is_terminal_status(status):
    return (
        status == STATUS_DONE
        or status == STATUS_CANCELLED
        or status == STATUS_EXPIRED
    )


def is_active_status(status):
    # A missed token with < MAX_MISSES can still rejoin, so it still blocks duplicates.
    return not is_terminal_status(status)


def level_name(level):
    if level in LEVEL_NAMES:
        return LEVEL_NAMES[level]
    return "Unknown"


class Patient:
    # Represents one OPD visit token tracked from registration to completion or expiry.
    def __init__(
        self,
        token,
        service_date,
        name,
        phone,
        department_code,
        level,
        registered_at,
        secret_code,
        declared_priority=False,
        priority_reason="",
        emergency_flag=False,
    ):
        self.token = token
        self.service_date = service_date
        self.name = name
        self.phone = phone
        self.department_code = department_code
        self.level = level
        self.declared_priority = declared_priority
        self.priority_reason = priority_reason
        self.priority_verified = False
        # Staff must review emergency flags manually; we never auto-raise to level 1.
        self.emergency_flag = emergency_flag
        self.status = STATUS_REGISTERED
        self.in_review_queue = False
        self.registered_at = registered_at
        # arrived_at stays fixed once checked in, even if priority level changes later.
        self.arrived_at = None
        # queued_time resets whenever the patient enters a new queue (level change, rejoin, lab return).
        self.queued_time = None
        self.called_at = None
        self.consult_started_at = None
        self.completed_at = None
        self.doctor_id = None
        self.miss_count = 0
        self.secret_code = secret_code


class TokenEntry:
    # Stored in the token HashTable so cancel and level change reach the queue node in O(1).
    def __init__(self, patient, node=None):
        self.patient = patient
        self.node = node


class Doctor:
    # Tracks one doctor's availability, active patient, and rolling consultation duration buffer.
    def __init__(self, doctor_id, name, department_code, default_consult_minutes, duration_window=10):
        self.id = doctor_id
        self.name = name
        self.department_code = department_code
        self.status = DOC_ON_DUTY
        self.break_until = None
        self.current_patient = None
        self.durations = CircularBuffer(duration_window)
        self.served_count = 0
        self.default_consult_minutes = default_consult_minutes

    def avg_consult_minutes(self):
        rolling = self.durations.average()
        if rolling is None:
            return self.default_consult_minutes
        return rolling

    def is_available_for_call(self):
        return self.status == DOC_ON_DUTY and self.current_patient is None

    def expected_free_time(self, now):
        # Returns the epoch time when this doctor can next take a patient, or None if unavailable.
        if self.status == DOC_OFF_DUTY:
            return None
        if self.status == DOC_ON_BREAK:
            if self.break_until is None:
                return None
            if self.break_until > now:
                return self.break_until
            return now
        if self.current_patient is None:
            return now
        started = self.current_patient.consult_started_at
        if started is None:
            started = self.current_patient.called_at
        if started is None:
            started = now
        finish = started + self.avg_consult_minutes() * 60
        if finish < now:
            return now
        return finish


class Department:
    # Holds one shared queue set per OPD department (levels 1-4 + lab review queue).
    def __init__(self, code, name, doctor_count, default_consult_minutes, duration_window=10):
        self.code = code
        self.name = name
        self.default_consult_minutes = default_consult_minutes

        # Fixed-size array of 4 queues indexed by (level - 1).
        self.queues = [None] * 4
        i = 0
        while i < 4:
            self.queues[i] = DoublyLinkedQueue()
            i = i + 1

        # Separate FIFO queue for patients returning from the lab for report review.
        self.review_queue = DoublyLinkedQueue()

        self.doctors = [None] * doctor_count
        i = 0
        while i < doctor_count:
            doc_id = code + "-D" + str(i + 1)
            doc_name = "Dr. " + str(i + 1) + " (" + code + ")"
            self.doctors[i] = Doctor(doc_id, doc_name, code, default_consult_minutes, duration_window)
            i = i + 1

        self.missed_stack = Stack()
        # Used by scheduler rule 3 (review front after 2 new calls).
        self.new_since_review = 0
        # Used by scheduler rule 4 (skip aging override once if Priority is waiting).
        self.last_was_aging_override = False
        self.next_sequence = 1

        # Cached ETA results so phone polling does not re-run the simulation every request.
        self.eta_cache_time = None
        self.eta_cache_dirty = True
        self.eta_cache_results = HashTable()
        self.eta_cache_available = False

    def queue_for_patient(self, patient):
        if patient.in_review_queue:
            return self.review_queue
        return self.queues[patient.level - 1]

    def has_on_duty_doctor(self):
        i = 0
        while i < len(self.doctors):
            if self.doctors[i].status == DOC_ON_DUTY:
                return True
            i = i + 1
        return False

    def invalidate_eta(self):
        self.eta_cache_dirty = True
