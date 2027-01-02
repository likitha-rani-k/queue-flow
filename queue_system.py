import datetime
import json
import secrets
import threading
import time

from data_structures.hash_table import HashTable
from data_structures.stack import Stack
from eta import ETA_NOTE, EtaInfo, estimate_if_arrive_now, get_cached_eta
from models import (
    DOC_OFF_DUTY,
    DOC_ON_BREAK,
    DOC_ON_DUTY,
    LEVEL_EMERGENCY,
    LEVEL_NORMAL,
    LEVEL_PRIORITY,
    LEVEL_URGENT,
    MAX_MISSES,
    STATUS_AT_LAB,
    STATUS_CALLED,
    STATUS_CANCELLED,
    STATUS_DONE,
    STATUS_EXPIRED,
    STATUS_IN_CONSULT,
    STATUS_MISSED,
    STATUS_REGISTERED,
    STATUS_WAITING,
    VALID_PRIORITY_REASONS,
    Department,
    Patient,
    TokenEntry,
    is_active_status,
    is_terminal_status,
    level_name,
)
from scheduler import (
    SOURCE_EMERGENCY,
    SOURCE_NORMAL,
    SOURCE_PRIORITY,
    SOURCE_REVIEW,
    SOURCE_URGENT,
    choose_next,
)


def _is_whole_number(value):
    return type(value) is int


def _is_positive_number(value):
    if type(value) is int or type(value) is float:
        return value > 0
    return False


def _validate_hh_mm(text):
    if type(text) is not str:
        raise ValueError("closing_time must be a string in HH:MM format.")
    parts = text.strip().split(":")
    if len(parts) != 2:
        raise ValueError("closing_time must be in HH:MM format.")
    if not parts[0].isdigit() or not parts[1].isdigit():
        raise ValueError("closing_time must contain digits only.")
    hour = int(parts[0])
    minute = int(parts[1])
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ValueError("closing_time hour must be 00-23 and minute 00-59.")


def validate_config(config):
    if type(config) is not dict:
        raise ValueError("Config must be a JSON object.")

    required_keys = [
        "hospital_name",
        "departments",
        "closing_time",
        "aging_minutes",
        "call_grace_minutes",
    ]
    for key in required_keys:
        if key not in config:
            raise ValueError("Missing config field: " + key)

    if type(config["hospital_name"]) is not str or config["hospital_name"].strip() == "":
        raise ValueError("hospital_name cannot be empty.")

    _validate_hh_mm(config["closing_time"])

    departments = config["departments"]
    if type(departments) is not list or len(departments) == 0:
        raise ValueError("departments must be a non-empty list.")

    i = 0
    while i < len(departments):
        entry = departments[i]
        if type(entry) is not dict:
            raise ValueError("Each department must be a JSON object.")
        for field in ("code", "name", "doctors", "avg_consult_minutes"):
            if field not in entry:
                raise ValueError("Department missing field: " + field)
        if type(entry["code"]) is not str or entry["code"].strip() == "":
            raise ValueError("Department code cannot be empty.")
        if type(entry["name"]) is not str or entry["name"].strip() == "":
            raise ValueError("Department name cannot be empty.")
        if not _is_whole_number(entry["doctors"]) or entry["doctors"] < 1:
            raise ValueError("Department doctors must be a positive whole number.")
        if not _is_positive_number(entry["avg_consult_minutes"]):
            raise ValueError("avg_consult_minutes must be a positive number.")
        i = i + 1

    # Pairwise check avoids Python sets while rejecting duplicate department codes.
    i = 0
    while i < len(departments):
        j = i + 1
        while j < len(departments):
            if departments[i]["code"].strip().upper() == departments[j]["code"].strip().upper():
                raise ValueError("Duplicate department code: " + departments[i]["code"])
            j = j + 1
        i = i + 1

    aging = config["aging_minutes"]
    if type(aging) is not dict or "priority" not in aging or "normal" not in aging:
        raise ValueError("aging_minutes must define priority and normal limits.")
    if not _is_positive_number(aging["priority"]) or not _is_positive_number(aging["normal"]):
        raise ValueError("aging_minutes limits must be positive numbers.")
    if not _is_positive_number(config["call_grace_minutes"]):
        raise ValueError("call_grace_minutes must be a positive number.")

    if "duration_window" in config:
        if not _is_whole_number(config["duration_window"]) or config["duration_window"] < 1:
            raise ValueError("duration_window must be a positive whole number.")
    if "eta_cache_seconds" in config:
        if not _is_positive_number(config["eta_cache_seconds"]):
            raise ValueError("eta_cache_seconds must be a positive number.")


def load_config(path):
    with open(path, "r", encoding="utf-8") as file:
        config = json.load(file)
    validate_config(config)
    return config


def _normalize_phone(raw_phone):
    if type(raw_phone) is not str:
        raise ValueError("Phone number must be text.")
    digits = ""
    i = 0
    while i < len(raw_phone):
        ch = raw_phone[i]
        if ch >= "0" and ch <= "9":
            digits = digits + ch
        elif ch == " " or ch == "-" or ch == "+" or ch == "(" or ch == ")":
            pass
        else:
            raise ValueError("Phone number may contain digits, spaces, +, -, or parentheses only.")
        i = i + 1
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("Phone number must have between 7 and 15 digits.")
    return digits


def _normalize_name(raw_name):
    if type(raw_name) is not str or raw_name.strip() == "":
        raise ValueError("Patient name cannot be empty.")
    cleaned = raw_name.strip()
    if len(cleaned) > 120:
        raise ValueError("Patient name is too long (max 120 characters).")
    return cleaned


def _visit_row_from_patient(patient, overrides=None):
    row = {
        "service_date": patient.service_date,
        "token": patient.token,
        "name": patient.name,
        "phone": patient.phone,
        "department_code": patient.department_code,
        "level": patient.level,
        "declared_priority": patient.declared_priority,
        "priority_reason": patient.priority_reason,
        "priority_verified": patient.priority_verified,
        "emergency_flag": patient.emergency_flag,
        "status": patient.status,
        "in_review_queue": patient.in_review_queue,
        "registered_at": patient.registered_at,
        "arrived_at": patient.arrived_at,
        "queued_time": patient.queued_time,
        "called_at": patient.called_at,
        "consult_started_at": patient.consult_started_at,
        "completed_at": patient.completed_at,
        "doctor_id": patient.doctor_id,
        "miss_count": patient.miss_count,
        "secret_code": patient.secret_code,
    }
    if overrides is not None:
        for key in overrides:
            row[key] = overrides[key]
    return row


def _parse_token_sequence(token):
    parts = token.split("-")
    if len(parts) != 2 or not parts[1].isdigit():
        return 0
    return int(parts[1])


def _insertion_sort_waiting(items):
    # Plain insertion sort keeps startup rebuild free of Python's sort()/sorted().
    i = 1
    while i < len(items):
        current = items[i]
        current_time = current.queued_time
        if current_time is None:
            current_time = current.registered_at
        j = i - 1
        while j >= 0:
            other_time = items[j].queued_time
            if other_time is None:
                other_time = items[j].registered_at
            if other_time > current_time:
                items[j + 1] = items[j]
                j = j - 1
            else:
                break
        items[j + 1] = current
        i = i + 1


class QueueSystem:
    # Central OPD queue coordinator combining custom data structures with optional PostgreSQL persistence.
    def __init__(self, config, db=None, service_date=None, now=None):
        validate_config(config)
        self.config = config
        self.hospital_name = config["hospital_name"].strip()
        self.closing_time_str = config["closing_time"].strip()
        self.priority_aging_seconds = config["aging_minutes"]["priority"] * 60
        self.normal_aging_seconds = config["aging_minutes"]["normal"] * 60
        self.call_grace_seconds = config["call_grace_minutes"] * 60
        self.duration_window = config.get("duration_window", 10)
        self.eta_cache_seconds = config.get("eta_cache_seconds", 30)
        self.db = db
        self.lock = threading.Lock()

        current_time = self._get_now(now)
        if service_date is None:
            self.service_date = self._date_from_epoch(current_time)
        else:
            self.service_date = str(service_date)

        self._init_departments(config["departments"])
        self.token_table = HashTable()
        self.phone_table = HashTable()
        self.secret_table = HashTable()
        self.desk_code = self._generate_desk_code()
        self.day_closed = False

        if self.db is not None:
            self.rebuild_from_db(self.service_date, current_time)
        else:
            self.desk_code = self._generate_desk_code()

    def _init_departments(self, raw_departments):
        self.departments = [None] * len(raw_departments)
        self.dept_table = HashTable()
        self.doctor_table = HashTable()

        i = 0
        while i < len(raw_departments):
            entry = raw_departments[i]
            code = entry["code"].strip().upper()
            dept = Department(
                code=code,
                name=entry["name"].strip(),
                doctor_count=entry["doctors"],
                default_consult_minutes=entry["avg_consult_minutes"],
                duration_window=self.duration_window,
            )
            self.departments[i] = dept
            self.dept_table.insert(code, dept)

            j = 0
            while j < len(dept.doctors):
                doctor = dept.doctors[j]
                self.doctor_table.insert(doctor.id, doctor)
                j = j + 1
            i = i + 1

    def _generate_desk_code(self):
        # Short uppercase code that staff read out or post at the check-in desk each day.
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        code = ""
        i = 0
        while i < 6:
            code = code + alphabet[secrets.randbelow(len(alphabet))]
            i = i + 1
        return code

    def _get_now(self, now):
        if now is None:
            return time.time()
        if type(now) is int or type(now) is float:
            return float(now)
        raise ValueError("Time value must be a number of seconds.")

    def _date_from_epoch(self, epoch):
        return datetime.datetime.fromtimestamp(epoch).strftime("%Y-%m-%d")

    def _closing_epoch(self, service_date=None):
        target = service_date
        if target is None:
            target = self.service_date
        hour_str, minute_str = self.closing_time_str.split(":")
        day = datetime.date.fromisoformat(target)
        closing_dt = datetime.datetime(day.year, day.month, day.day, int(hour_str), int(minute_str), 0)
        return closing_dt.timestamp()

    def _find_department(self, code):
        if type(code) is not str or code.strip() == "":
            raise ValueError("Department code is required.")
        clean = code.strip().upper()
        dept = self.dept_table.search(clean)
        if dept is None:
            raise ValueError("Unknown department: " + clean)
        return dept

    def _find_doctor(self, doctor_id):
        if type(doctor_id) is not str or doctor_id.strip() == "":
            raise ValueError("Doctor id is required.")
        clean = doctor_id.strip().upper()
        doctor = self.doctor_table.search(clean)
        if doctor is None:
            raise ValueError("Unknown doctor: " + clean)
        return doctor

    def _find_entry(self, token):
        if type(token) is not str or token.strip() == "":
            raise ValueError("Token is required.")
        clean = token.strip().upper()
        entry = self.token_table.search(clean)
        if entry is None:
            raise ValueError("Token not found: " + clean)
        return entry

    def _make_event(self, token, action, actor, details, created_at):
        return {
            "service_date": self.service_date,
            "token": token,
            "action": action,
            "actor": actor,
            "details": details,
            "created_at": created_at,
        }

    def _save_new_visit(self, patient, event):
        if self.db is not None:
            self.db.insert_visit_with_event(_visit_row_from_patient(patient), event)

    def _save_visit_update(self, patient, overrides, event):
        if self.db is not None:
            self.db.update_visit_with_event(_visit_row_from_patient(patient, overrides), event)

    def _save_event_only(self, event):
        if self.db is not None:
            self.db.insert_event(event)

    def _add_token_to_phone_table(self, phone, token):
        existing = self.phone_table.search(phone)
        if existing is None:
            self.phone_table.insert(phone, [token])
        else:
            existing.append(token)

    def _has_duplicate_active(self, phone, name, department_code):
        tokens = self.phone_table.search(phone)
        if tokens is None:
            return False
        wanted_name = name.strip().lower()
        i = 0
        while i < len(tokens):
            entry = self.token_table.search(tokens[i])
            if entry is not None:
                p = entry.patient
                if (
                    is_active_status(p.status)
                    and p.department_code == department_code
                    and p.name.strip().lower() == wanted_name
                ):
                    return True
            i = i + 1
        return False

    def _check_not_terminal(self, patient, action_label):
        if is_terminal_status(patient.status):
            raise ValueError(
                "Cannot " + action_label + " token " + patient.token
                + " because its status is " + patient.status + "."
            )

    def _ensure_not_after_closing(self, dept, level, current_time):
        if self.day_closed:
            raise ValueError("Registration is closed because the OPD day has already been closed.")
        # TEMP_DISABLED_CLOSING_TIME (uncomment when ready):
        # closing_ts = self._closing_epoch()
        # if current_time >= closing_ts:
        #     raise ValueError(
        #         "Registration is closed after closing time (" + self.closing_time_str + ")."
        #     )
        if not dept.has_on_duty_doctor():
            raise ValueError(
                "No doctor is currently on duty in " + dept.name + ". Please check at the desk."
            )
        eta = estimate_if_arrive_now(
            dept,
            level,
            current_time,
            self.priority_aging_seconds,
            self.normal_aging_seconds,
        )
        if not eta.available:
            raise ValueError(
                "No doctor is currently available in " + dept.name + ". Please check at the desk."
            )
        # TEMP_DISABLED_CLOSING_TIME (uncomment when ready):
        # estimated_start = current_time + eta.wait_seconds
        # if estimated_start > closing_ts:
        #     raise ValueError(
        #         "Estimated consultation start is after closing time ("
        #         + self.closing_time_str + "). Registration is closed for " + dept.name + "."
        #     )

    def register(
        self,
        name,
        phone,
        department_code,
        declared_priority=False,
        priority_reason="",
        emergency_flag=False,
        staff_level=None,
        actor="patient",
        now=None,
    ):
        current_time = self._get_now(now)
        clean_name = _normalize_name(name)
        clean_phone = _normalize_phone(phone)
        dept = self._find_department(department_code)

        if type(declared_priority) is not bool:
            raise ValueError("declared_priority must be true or false.")
        if type(emergency_flag) is not bool:
            raise ValueError("emergency_flag must be true or false.")

        clean_reason = ""
        if declared_priority:
            if type(priority_reason) is not str or priority_reason.strip() not in VALID_PRIORITY_REASONS:
                raise ValueError("Please select a valid Priority reason.")
            clean_reason = priority_reason.strip()

        if staff_level is not None:
            if actor != "staff":
                raise ValueError("Only staff can assign Emergency or Urgent priority levels.")
            if type(staff_level) is not int or staff_level < 1 or staff_level > 4:
                raise ValueError("Priority level must be 1, 2, 3, or 4.")
            level = staff_level
            if level == LEVEL_PRIORITY and not declared_priority:
                declared_priority = True
                if clean_reason == "":
                    clean_reason = "age_60_plus"
        elif declared_priority:
            level = LEVEL_PRIORITY
        else:
            level = LEVEL_NORMAL

        # Never auto-raise an emergency warning sign to Level 1; only flag for staff.
        if self._has_duplicate_active(clean_phone, clean_name, dept.code):
            raise ValueError(
                "An active token already exists for " + clean_name
                + " in " + dept.name + " with this phone number."
            )

        self._ensure_not_after_closing(dept, level, current_time)

        seq = dept.next_sequence
        token = dept.code + "-" + str(seq).zfill(3)
        secret_code = secrets.token_urlsafe(12)

        patient = Patient(
            token=token,
            service_date=self.service_date,
            name=clean_name,
            phone=clean_phone,
            department_code=dept.code,
            level=level,
            registered_at=current_time,
            secret_code=secret_code,
            declared_priority=declared_priority,
            priority_reason=clean_reason,
            emergency_flag=emergency_flag,
        )
        if staff_level is not None and (staff_level == LEVEL_EMERGENCY or staff_level == LEVEL_URGENT):
            patient.priority_verified = True

        event = self._make_event(
            token,
            "REGISTER",
            actor,
            {
                "department_code": dept.code,
                "level": level,
                "emergency_flag": emergency_flag,
                "declared_priority": declared_priority,
                "priority_reason": clean_reason,
            },
            current_time,
        )

        # Save to DB first so memory stays untouched if the transaction fails.
        self._save_new_visit(patient, event)

        dept.next_sequence = seq + 1
        entry = TokenEntry(patient, None)
        self.token_table.insert(token, entry)
        self._add_token_to_phone_table(clean_phone, token)
        self.secret_table.insert(secret_code, token)
        dept.invalidate_eta()
        return patient

    def _enqueue_waiting(self, entry, current_time, actor, action, extra_details=None):
        patient = entry.patient
        dept = self._find_department(patient.department_code)
        details = {"department_code": dept.code, "level": patient.level}
        if extra_details is not None:
            for key in extra_details:
                details[key] = extra_details[key]

        new_arrived_at = patient.arrived_at
        if new_arrived_at is None:
            new_arrived_at = current_time

        overrides = {
            "status": STATUS_WAITING,
            "arrived_at": new_arrived_at,
            "queued_time": current_time,
            "doctor_id": None,
        }
        event = self._make_event(patient.token, action, actor, details, current_time)
        self._save_visit_update(patient, overrides, event)

        patient.status = STATUS_WAITING
        patient.arrived_at = new_arrived_at
        patient.queued_time = current_time
        patient.doctor_id = None
        target_queue = dept.queue_for_patient(patient)
        entry.node = target_queue.append(patient)
        dept.invalidate_eta()
        return patient

    def check_in_by_secret(self, secret_code, desk_code, now=None):
        current_time = self._get_now(now)
        if type(desk_code) is not str or desk_code.strip().upper() != self.desk_code:
            raise ValueError("Invalid desk check-in code. Please check the code posted at the desk.")
        patient = self.find_patient_by_secret(secret_code)
        entry = self._find_entry(patient.token)
        self._check_not_terminal(patient, "check in")
        if patient.status != STATUS_REGISTERED:
            raise ValueError("Only REGISTERED patients can check in (current status: " + patient.status + ").")
        return self._enqueue_waiting(entry, current_time, "patient", "CHECK_IN")

    def mark_arrived(self, token, now=None):
        current_time = self._get_now(now)
        entry = self._find_entry(token)
        patient = entry.patient
        self._check_not_terminal(patient, "mark arrived")
        if patient.status != STATUS_REGISTERED:
            raise ValueError("Only REGISTERED patients can be marked arrived (current status: " + patient.status + ").")
        return self._enqueue_waiting(entry, current_time, "staff", "MARK_ARRIVED")

    def _queue_for_source(self, dept, source):
        if source == SOURCE_EMERGENCY:
            return dept.queues[0]
        if source == SOURCE_URGENT:
            return dept.queues[1]
        if source == SOURCE_PRIORITY:
            return dept.queues[2]
        if source == SOURCE_NORMAL:
            return dept.queues[3]
        return dept.review_queue

    def call_next(self, department_code, doctor_id, now=None):
        current_time = self._get_now(now)
        dept = self._find_department(department_code)
        doctor = self._find_doctor(doctor_id)

        if doctor.department_code != dept.code:
            raise ValueError(doctor.name + " does not belong to " + dept.name + ".")
        if doctor.status != DOC_ON_DUTY:
            raise ValueError(doctor.name + " is currently " + doctor.status + " and cannot call a patient.")
        if doctor.current_patient is not None:
            raise ValueError(
                doctor.name + " is already busy with " + doctor.current_patient.token + "."
            )

        source, is_aging = choose_next(
            dept.queues[0].peek(),
            dept.queues[1].peek(),
            dept.queues[2].peek(),
            dept.queues[3].peek(),
            dept.review_queue.peek(),
            dept.new_since_review,
            dept.last_was_aging_override,
            current_time,
            self.priority_aging_seconds,
            self.normal_aging_seconds,
        )
        if source is None:
            raise ValueError("No checked-in patients waiting in " + dept.name + ".")

        target_queue = self._queue_for_source(dept, source)
        patient = target_queue.peek()
        entry = self._find_entry(patient.token)

        if source == SOURCE_REVIEW:
            next_new_since_review = 0
        else:
            next_new_since_review = dept.new_since_review + 1

        overrides = {
            "status": STATUS_CALLED,
            "called_at": current_time,
            "doctor_id": doctor.id,
        }
        event = self._make_event(
            patient.token,
            "CALL_NEXT",
            "staff",
            {
                "department_code": dept.code,
                "doctor_id": doctor.id,
                "source": source,
                "is_aging_override": is_aging,
                "new_since_review": next_new_since_review,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        # Pop from queue only after DB commit succeeds.
        target_queue.pop_front()
        entry.node = None
        patient.status = STATUS_CALLED
        patient.called_at = current_time
        patient.doctor_id = doctor.id
        doctor.current_patient = patient
        dept.new_since_review = next_new_since_review
        dept.last_was_aging_override = is_aging
        dept.invalidate_eta()
        return (doctor, patient, source, is_aging)

    def start_consult(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no called patient.")
        patient = doctor.current_patient
        if patient.status != STATUS_CALLED:
            raise ValueError("Token " + patient.token + " must be CALLED before starting consultation.")

        overrides = {
            "status": STATUS_IN_CONSULT,
            "consult_started_at": current_time,
        }
        event = self._make_event(
            patient.token,
            "START_CONSULT",
            "staff",
            {"doctor_id": doctor.id, "department_code": doctor.department_code},
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        patient.status = STATUS_IN_CONSULT
        patient.consult_started_at = current_time
        self._find_department(doctor.department_code).invalidate_eta()
        return patient

    def _compute_duration_minutes(self, patient, current_time):
        started = patient.consult_started_at
        if started is None:
            started = patient.called_at
        if started is None:
            return 1.0
        elapsed_minutes = (current_time - started) / 60.0
        if elapsed_minutes < 0.1:
            return 0.1
        return elapsed_minutes

    def complete(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no patient in consultation.")
        patient = doctor.current_patient
        if patient.status != STATUS_IN_CONSULT:
            raise ValueError("Start the consultation before marking " + patient.token + " done.")

        duration = self._compute_duration_minutes(patient, current_time)
        overrides = {
            "status": STATUS_DONE,
            "completed_at": current_time,
        }
        event = self._make_event(
            patient.token,
            "COMPLETE",
            "staff",
            {
                "doctor_id": doctor.id,
                "department_code": doctor.department_code,
                "duration_minutes": duration,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        patient.status = STATUS_DONE
        patient.completed_at = current_time
        doctor.current_patient = None
        doctor.served_count = doctor.served_count + 1
        doctor.durations.add(duration)
        self._find_department(doctor.department_code).invalidate_eta()
        return patient

    def send_to_lab(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no patient in consultation.")
        patient = doctor.current_patient
        if patient.status != STATUS_IN_CONSULT:
            raise ValueError("Start the consultation before sending " + patient.token + " to the lab.")

        duration = self._compute_duration_minutes(patient, current_time)
        overrides = {
            "status": STATUS_AT_LAB,
            "doctor_id": None,
        }
        event = self._make_event(
            patient.token,
            "SEND_TO_LAB",
            "staff",
            {
                "doctor_id": doctor.id,
                "department_code": doctor.department_code,
                "duration_minutes": duration,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        patient.status = STATUS_AT_LAB
        patient.doctor_id = None
        doctor.current_patient = None
        doctor.served_count = doctor.served_count + 1
        doctor.durations.add(duration)
        self._find_department(doctor.department_code).invalidate_eta()
        return patient

    def return_from_lab(self, token, now=None):
        current_time = self._get_now(now)
        entry = self._find_entry(token)
        patient = entry.patient
        self._check_not_terminal(patient, "return from lab")
        if patient.status != STATUS_AT_LAB:
            raise ValueError("Only AT_LAB patients can return to the review queue.")

        dept = self._find_department(patient.department_code)
        overrides = {
            "status": STATUS_WAITING,
            "in_review_queue": True,
            "queued_time": current_time,
            "doctor_id": None,
        }
        event = self._make_event(
            patient.token,
            "RETURN_FROM_LAB",
            "staff",
            {"department_code": dept.code},
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        patient.status = STATUS_WAITING
        patient.in_review_queue = True
        patient.queued_time = current_time
        patient.doctor_id = None
        entry.node = dept.review_queue.append(patient)
        dept.invalidate_eta()
        return patient

    def refer(self, doctor_id, target_dept_code, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no patient in consultation.")
        patient = doctor.current_patient
        if patient.status != STATUS_IN_CONSULT:
            raise ValueError("Start the consultation before referring " + patient.token + ".")

        source_dept = self._find_department(doctor.department_code)
        target_dept = self._find_department(target_dept_code)
        if target_dept.code == source_dept.code:
            raise ValueError("Choose a different department when referring a patient.")

        duration = self._compute_duration_minutes(patient, current_time)
        entry = self._find_entry(patient.token)
        overrides = {
            "department_code": target_dept.code,
            "status": STATUS_WAITING,
            "in_review_queue": False,
            "queued_time": current_time,
            "doctor_id": None,
        }
        event = self._make_event(
            patient.token,
            "REFER",
            "staff",
            {
                "doctor_id": doctor.id,
                "from_department": source_dept.code,
                "to_department": target_dept.code,
                "level": patient.level,
                "duration_minutes": duration,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        doctor.current_patient = None
        doctor.served_count = doctor.served_count + 1
        doctor.durations.add(duration)

        # Keep the patient's priority level and place them at the back of the new department.
        patient.department_code = target_dept.code
        patient.status = STATUS_WAITING
        patient.in_review_queue = False
        patient.queued_time = current_time
        patient.doctor_id = None
        entry.node = target_dept.queues[patient.level - 1].append(patient)

        source_dept.invalidate_eta()
        target_dept.invalidate_eta()
        return patient

    def mark_missed(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no called patient.")
        patient = doctor.current_patient
        if patient.status != STATUS_CALLED:
            raise ValueError("Only a CALLED patient can be marked missed.")

        waited = current_time - patient.called_at
        if waited < self.call_grace_seconds:
            remaining = int(self.call_grace_seconds - waited)
            if remaining < 1:
                remaining = 1
            raise ValueError(
                "Call grace period has not ended yet. Wait " + str(remaining) + " more seconds."
            )

        dept = self._find_department(doctor.department_code)
        new_misses = patient.miss_count + 1
        expired = new_misses >= MAX_MISSES
        new_status = STATUS_EXPIRED if expired else STATUS_MISSED
        completed_at = current_time if expired else None

        overrides = {
            "status": new_status,
            "doctor_id": None,
            "miss_count": new_misses,
            "completed_at": completed_at,
        }
        event = self._make_event(
            patient.token,
            "MARK_MISSED",
            "staff",
            {
                "doctor_id": doctor.id,
                "department_code": dept.code,
                "miss_count": new_misses,
                "expired": expired,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        patient.status = new_status
        patient.doctor_id = None
        patient.miss_count = new_misses
        patient.completed_at = completed_at
        doctor.current_patient = None

        if not expired:
            dept.missed_stack.push(patient)
        dept.invalidate_eta()
        return patient

    def rejoin(self, token, now=None):
        current_time = self._get_now(now)
        entry = self._find_entry(token)
        patient = entry.patient
        self._check_not_terminal(patient, "rejoin")
        if patient.status != STATUS_MISSED:
            raise ValueError("Only MISSED tokens can rejoin (current status: " + patient.status + ").")
        if patient.miss_count >= MAX_MISSES:
            raise ValueError("Token " + patient.token + " has expired after 2 misses.")

        return self._enqueue_waiting(
            entry,
            current_time,
            "staff",
            "REJOIN",
            {"in_review_queue": patient.in_review_queue},
        )

    def rejoin_last(self, department_code, now=None):
        current_time = self._get_now(now)
        dept = self._find_department(department_code)
        while not dept.missed_stack.is_empty():
            candidate = dept.missed_stack.peek()
            # Skip stale stack entries if the patient already rejoined by token or expired.
            if candidate.status != STATUS_MISSED or candidate.miss_count >= MAX_MISSES:
                dept.missed_stack.pop()
                continue
            entry = self._find_entry(candidate.token)
            patient = self._enqueue_waiting(
                entry,
                current_time,
                "staff",
                "REJOIN_LAST",
                {"in_review_queue": candidate.in_review_queue},
            )
            dept.missed_stack.pop()
            return patient
        raise ValueError("No missed patients waiting to rejoin in " + dept.name + ".")

    def change_level(self, token, new_level, now=None):
        current_time = self._get_now(now)
        if type(new_level) is not int or new_level < 1 or new_level > 4:
            raise ValueError("Priority level must be 1, 2, 3, or 4.")
        entry = self._find_entry(token)
        patient = entry.patient
        self._check_not_terminal(patient, "change level for")
        if patient.status != STATUS_WAITING:
            raise ValueError("Only WAITING patients can change priority level.")

        dept = self._find_department(patient.department_code)
        old_level = patient.level
        old_in_review = patient.in_review_queue
        if old_level == new_level and not old_in_review:
            return patient

        # Raising a lab-review patient to Emergency or Urgent moves them out of review immediately.
        new_in_review = old_in_review and (new_level != LEVEL_EMERGENCY and new_level != LEVEL_URGENT)

        overrides = {
            "level": new_level,
            "in_review_queue": new_in_review,
            "queued_time": current_time,
            "priority_verified": True if (new_level <= 2) else patient.priority_verified,
        }
        event = self._make_event(
            patient.token,
            "CHANGE_LEVEL",
            "staff",
            {
                "department_code": dept.code,
                "old_level": old_level,
                "new_level": new_level,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        # Remove from old queue and append to new queue in O(1). arrived_at stays unchanged.
        old_queue = dept.queue_for_patient(patient)
        if entry.node is not None:
            old_queue.remove(entry.node)
        patient.level = new_level
        patient.in_review_queue = new_in_review
        patient.queued_time = current_time
        if new_level <= 2:
            patient.priority_verified = True
        new_queue = dept.queue_for_patient(patient)
        entry.node = new_queue.append(patient)
        dept.invalidate_eta()
        return patient

    def verify_priority(self, token, approved, now=None):
        current_time = self._get_now(now)
        if type(approved) is not bool:
            raise ValueError("approved must be true or false.")
        entry = self._find_entry(token)
        patient = entry.patient
        self._check_not_terminal(patient, "verify priority for")
        if patient.level != LEVEL_PRIORITY and not patient.declared_priority:
            raise ValueError("Token " + patient.token + " has no Priority claim to verify.")

        dept = self._find_department(patient.department_code)
        if approved:
            overrides = {"priority_verified": True}
            event = self._make_event(
                patient.token,
                "VERIFY_PRIORITY",
                "staff",
                {"approved": True, "department_code": dept.code},
                current_time,
            )
            self._save_visit_update(patient, overrides, event)
            patient.priority_verified = True
            return patient

        # Claim rejected: move to the back of Normal if still waiting, keeping arrived_at intact.
        move_queue = (patient.status == STATUS_WAITING and not patient.in_review_queue)
        new_queued_time = current_time if move_queue else patient.queued_time
        overrides = {
            "level": LEVEL_NORMAL,
            "declared_priority": False,
            "priority_verified": False,
            "queued_time": new_queued_time,
        }
        event = self._make_event(
            patient.token,
            "VERIFY_PRIORITY",
            "staff",
            {"approved": False, "moved_to": "NORMAL", "department_code": dept.code},
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        if move_queue and entry.node is not None:
            dept.queues[patient.level - 1].remove(entry.node)
            patient.level = LEVEL_NORMAL
            patient.queued_time = current_time
            entry.node = dept.queues[LEVEL_NORMAL - 1].append(patient)
            dept.invalidate_eta()
        else:
            patient.level = LEVEL_NORMAL
        patient.declared_priority = False
        patient.priority_verified = False
        return patient

    def _cancel_entry(self, entry, actor, current_time):
        patient = entry.patient
        self._check_not_terminal(patient, "cancel")
        if patient.status != STATUS_REGISTERED and patient.status != STATUS_WAITING:
            raise ValueError(
                "Token " + patient.token + " can only be cancelled while REGISTERED or WAITING."
            )

        dept = self._find_department(patient.department_code)
        overrides = {
            "status": STATUS_CANCELLED,
            "completed_at": current_time,
        }
        event = self._make_event(
            patient.token,
            "CANCEL",
            actor,
            {"department_code": dept.code, "previous_status": patient.status},
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        if patient.status == STATUS_WAITING and entry.node is not None:
            dept.queue_for_patient(patient).remove(entry.node)
            entry.node = None
            dept.invalidate_eta()

        patient.status = STATUS_CANCELLED
        patient.completed_at = current_time
        return patient

    def cancel_by_secret(self, secret_code, now=None):
        current_time = self._get_now(now)
        patient = self.find_patient_by_secret(secret_code)
        entry = self._find_entry(patient.token)
        return self._cancel_entry(entry, "patient", current_time)

    def cancel(self, token, now=None):
        current_time = self._get_now(now)
        entry = self._find_entry(token)
        return self._cancel_entry(entry, "staff", current_time)

    def hand_back_patient(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is None:
            raise ValueError(doctor.name + " has no patient to hand back.")
        patient = doctor.current_patient
        entry = self._find_entry(patient.token)
        dept = self._find_department(doctor.department_code)

        overrides = {
            "status": STATUS_WAITING,
            "doctor_id": None,
            "called_at": None,
            "consult_started_at": None,
        }
        event = self._make_event(
            patient.token,
            "HAND_BACK",
            "staff",
            {
                "doctor_id": doctor.id,
                "department_code": dept.code,
                "in_review_queue": patient.in_review_queue,
                "level": patient.level,
            },
            current_time,
        )
        self._save_visit_update(patient, overrides, event)

        # Prepend puts the patient right back at the front so they don't lose their turn.
        patient.status = STATUS_WAITING
        patient.doctor_id = None
        patient.called_at = None
        patient.consult_started_at = None
        doctor.current_patient = None
        entry.node = dept.queue_for_patient(patient).prepend(patient)
        dept.invalidate_eta()
        return patient

    def set_doctor_break(self, doctor_id, return_time=None, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is not None:
            raise ValueError(
                doctor.name + " must finish or hand back "
                + doctor.current_patient.token + " before going on break."
            )
        if return_time is not None:
            if type(return_time) is not int and type(return_time) is not float:
                raise ValueError("return_time must be a valid timestamp.")
            return_time = float(return_time)

        event = self._make_event(
            None,
            "DOCTOR_STATUS",
            "staff",
            {
                "doctor_id": doctor.id,
                "status": DOC_ON_BREAK,
                "break_until": return_time,
            },
            current_time,
        )
        self._save_event_only(event)

        doctor.status = DOC_ON_BREAK
        doctor.break_until = return_time
        self._find_department(doctor.department_code).invalidate_eta()
        return doctor

    def set_doctor_off_duty(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)
        if doctor.current_patient is not None:
            raise ValueError(
                doctor.name + " must finish or hand back "
                + doctor.current_patient.token + " before going off duty."
            )

        event = self._make_event(
            None,
            "DOCTOR_STATUS",
            "staff",
            {"doctor_id": doctor.id, "status": DOC_OFF_DUTY, "break_until": None},
            current_time,
        )
        self._save_event_only(event)

        doctor.status = DOC_OFF_DUTY
        doctor.break_until = None
        self._find_department(doctor.department_code).invalidate_eta()
        return doctor

    def set_doctor_on_duty(self, doctor_id, now=None):
        current_time = self._get_now(now)
        doctor = self._find_doctor(doctor_id)

        event = self._make_event(
            None,
            "DOCTOR_STATUS",
            "staff",
            {"doctor_id": doctor.id, "status": DOC_ON_DUTY, "break_until": None},
            current_time,
        )
        self._save_event_only(event)

        doctor.status = DOC_ON_DUTY
        doctor.break_until = None
        self._find_department(doctor.department_code).invalidate_eta()
        return doctor

    def close_day(self, now=None):
        current_time = self._get_now(now)
        keys = self.token_table.keys_array()
        visit_rows = []
        event_rows = []
        to_expire = []

        i = 0
        while i < len(keys):
            entry = self.token_table.search(keys[i])
            patient = entry.patient
            if not is_terminal_status(patient.status):
                to_expire.append(entry)
                visit_rows.append({
                    "service_date": patient.service_date,
                    "token": patient.token,
                    "status": STATUS_EXPIRED,
                    "in_review_queue": patient.in_review_queue,
                    "doctor_id": None,
                    "completed_at": current_time,
                })
                event_rows.append(
                    self._make_event(
                        patient.token,
                        "CLOSE_DAY_EXPIRE",
                        "staff",
                        {"previous_status": patient.status, "department_code": patient.department_code},
                        current_time,
                    )
                )
            i = i + 1

        event_rows.append(
            self._make_event(
                None,
                "CLOSE_DAY",
                "staff",
                {"expired_count": len(to_expire)},
                current_time,
            )
        )

        if self.db is not None:
            self.db.update_visits_batch_with_events(visit_rows, event_rows)

        i = 0
        while i < len(to_expire):
            entry = to_expire[i]
            patient = entry.patient
            dept = self._find_department(patient.department_code)
            if entry.node is not None:
                dept.queue_for_patient(patient).remove(entry.node)
                entry.node = None
            patient.status = STATUS_EXPIRED
            patient.doctor_id = None
            patient.completed_at = current_time
            i = i + 1

        i = 0
        while i < len(self.departments):
            dept = self.departments[i]
            j = 0
            while j < len(dept.doctors):
                dept.doctors[j].current_patient = None
                j = j + 1
            dept.missed_stack = Stack()
            dept.invalidate_eta()
            i = i + 1

        self.day_closed = True
        return len(to_expire)

    def find_patient_by_secret(self, secret_code):
        if type(secret_code) is not str or secret_code.strip() == "":
            raise ValueError("Missing patient status code.")
        token = self.secret_table.search(secret_code.strip())
        if token is None:
            raise ValueError("Invalid patient status link.")
        entry = self.token_table.search(token)
        if entry is None:
            raise ValueError("Invalid patient status link.")
        return entry.patient

    def get_patient_eta(self, patient, now=None):
        current_time = self._get_now(now)
        dept = self._find_department(patient.department_code)

        if patient.status == STATUS_WAITING:
            return get_cached_eta(
                dept,
                patient.token,
                current_time,
                self.priority_aging_seconds,
                self.normal_aging_seconds,
                self.eta_cache_seconds,
            )

        if patient.status == STATUS_REGISTERED:
            info = estimate_if_arrive_now(
                dept,
                patient.level,
                current_time,
                self.priority_aging_seconds,
                self.normal_aging_seconds,
            )
            if not info.available:
                return info
            return EtaInfo(
                True,
                info.people_ahead,
                info.wait_seconds,
                info.low_minutes,
                info.high_minutes,
                info.text + " (if you arrive now)",
                info.note,
            )

        return EtaInfo(False, None, None, None, None, "", ETA_NOTE)

    def get_patient_status_by_secret(self, secret_code, now=None):
        current_time = self._get_now(now)
        patient = self.find_patient_by_secret(secret_code)
        dept = self._find_department(patient.department_code)
        eta = self.get_patient_eta(patient, current_time)

        # Never return other patients' names or phone numbers here.
        doctor_label = None
        if patient.doctor_id is not None:
            doc = self.doctor_table.search(patient.doctor_id)
            if doc is not None:
                doctor_label = doc.name

        return {
            "token": patient.token,
            "department_code": dept.code,
            "department_name": dept.name,
            "level": patient.level,
            "level_name": level_name(patient.level),
            "status": patient.status,
            "in_review_queue": patient.in_review_queue,
            "emergency_flag": patient.emergency_flag,
            "emergency_message": "Go to the emergency desk now" if patient.emergency_flag else "",
            "doctor_label": doctor_label,
            "miss_count": patient.miss_count,
            "people_ahead": eta.people_ahead,
            "estimated_wait_text": eta.text,
            "estimate_available": eta.available,
            "estimate_note": eta.note,
            "can_check_in": patient.status == STATUS_REGISTERED,
            "can_cancel": patient.status == STATUS_REGISTERED or patient.status == STATUS_WAITING,
        }

    def rebuild_from_db(self, service_date, now=None):
        # Rebuild every in-memory data structure from PostgreSQL after a server restart.
        current_time = self._get_now(now)
        self.service_date = str(service_date)
        self._init_departments(self.config["departments"])
        self.token_table = HashTable()
        self.phone_table = HashTable()
        self.secret_table = HashTable()
        self.day_closed = False

        visits = self.db.load_visits_for_date(self.service_date)
        events = self.db.load_events_for_date(self.service_date)

        waiting_patients = []
        i = 0
        while i < len(visits):
            row = visits[i]
            patient = Patient(
                token=row["token"],
                service_date=str(row["service_date"]),
                name=row["name"],
                phone=row["phone"],
                department_code=row["department_code"],
                level=row["level"],
                registered_at=row["registered_at"],
                secret_code=row["secret_code"],
                declared_priority=row["declared_priority"],
                priority_reason=row["priority_reason"],
                emergency_flag=row["emergency_flag"],
            )
            patient.priority_verified = row["priority_verified"]
            patient.status = row["status"]
            patient.in_review_queue = row["in_review_queue"]
            patient.arrived_at = row["arrived_at"]
            patient.queued_time = row["queued_time"]
            patient.called_at = row["called_at"]
            patient.consult_started_at = row["consult_started_at"]
            patient.completed_at = row["completed_at"]
            patient.doctor_id = row["doctor_id"]
            patient.miss_count = row["miss_count"]

            entry = TokenEntry(patient, None)
            self.token_table.insert(patient.token, entry)
            self._add_token_to_phone_table(patient.phone, patient.token)
            self.secret_table.insert(patient.secret_code, patient.token)

            dept = self.dept_table.search(patient.department_code)
            if dept is not None:
                seq = _parse_token_sequence(patient.token)
                if seq >= dept.next_sequence:
                    dept.next_sequence = seq + 1

            if patient.status == STATUS_WAITING:
                waiting_patients.append(patient)
            elif (patient.status == STATUS_CALLED or patient.status == STATUS_IN_CONSULT) and patient.doctor_id is not None:
                doctor = self.doctor_table.search(patient.doctor_id)
                if doctor is not None:
                    doctor.current_patient = patient
            i = i + 1

        # Also track daily desk code, rolling doctor durations, scheduler counters, missed stack, and hand-backs.
        found_desk_code = None
        handed_back_tokens = HashTable()
        i = 0
        while i < len(events):
            ev = events[i]
            action = ev["action"]
            details = ev["details"]
            if type(details) is str:
                details = json.loads(details)
            token = ev["token"]

            if action == "DESK_CODE":
                found_desk_code = details.get("desk_code")
            elif action == "CLOSE_DAY":
                self.day_closed = True
            elif action == "DOCTOR_STATUS":
                doc = self.doctor_table.search(details.get("doctor_id", ""))
                if doc is not None:
                    doc.status = details.get("status", DOC_ON_DUTY)
                    doc.break_until = details.get("break_until")
            elif action == "CALL_NEXT":
                dept = self.dept_table.search(details.get("department_code", ""))
                if dept is not None:
                    dept.new_since_review = details.get("new_since_review", 0)
                    dept.last_was_aging_override = bool(details.get("is_aging_override", False))
                if token is not None and handed_back_tokens.contains(token):
                    handed_back_tokens.delete(token)
            elif action == "COMPLETE" or action == "SEND_TO_LAB" or action == "REFER":
                doc = self.doctor_table.search(details.get("doctor_id", ""))
                if doc is not None:
                    doc.served_count = doc.served_count + 1
                    duration = details.get("duration_minutes")
                    if duration is not None and duration > 0:
                        doc.durations.add(duration)
            elif action == "MARK_MISSED":
                if token is not None and not details.get("expired", False):
                    entry = self.token_table.search(token)
                    if entry is not None and entry.patient.status == STATUS_MISSED:
                        dept = self.dept_table.search(entry.patient.department_code)
                        if dept is not None:
                            dept.missed_stack.push(entry.patient)
            elif action == "HAND_BACK":
                if token is not None:
                    if not handed_back_tokens.update(token, True):
                        handed_back_tokens.insert(token, True)
            elif action == "CHANGE_LEVEL" or action == "CANCEL" or action == "REJOIN" or action == "REJOIN_LAST":
                if token is not None and handed_back_tokens.contains(token):
                    handed_back_tokens.delete(token)
            i = i + 1

        # Re-enqueue waiting patients in queued_time order, then prepend any handed-back ones.
        _insertion_sort_waiting(waiting_patients)
        i = 0
        while i < len(waiting_patients):
            patient = waiting_patients[i]
            if not handed_back_tokens.contains(patient.token):
                entry = self.token_table.search(patient.token)
                dept = self.dept_table.search(patient.department_code)
                if dept is not None:
                    entry.node = dept.queue_for_patient(patient).append(patient)
            i = i + 1

        i = len(waiting_patients) - 1
        while i >= 0:
            patient = waiting_patients[i]
            if handed_back_tokens.contains(patient.token):
                entry = self.token_table.search(patient.token)
                dept = self.dept_table.search(patient.department_code)
                if dept is not None:
                    entry.node = dept.queue_for_patient(patient).prepend(patient)
            i = i - 1

        if found_desk_code is not None and found_desk_code != "":
            self.desk_code = found_desk_code
        else:
            self.desk_code = self._generate_desk_code()
            self._save_event_only(
                self._make_event(None, "DESK_CODE", "system", {"desk_code": self.desk_code}, current_time)
            )
