import hmac
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from database import Database
from models import (
    LEVEL_NAMES,
    STATUS_AT_LAB,
    STATUS_CALLED,
    STATUS_IN_CONSULT,
    STATUS_MISSED,
    STATUS_REGISTERED,
    STATUS_WAITING,
    VALID_PRIORITY_REASONS,
    level_name,
)
from queue_system import QueueSystem, load_config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
WEB_DIR = os.path.join(BASE_DIR, "web")
MAX_BODY_BYTES = 32768

# Strict allow-list so only the patient and staff web assets inside web/ are served.
STATIC_FILES = {
    "/": ("patient.html", "text/html; charset=utf-8"),
    "/patient": ("patient.html", "text/html; charset=utf-8"),
    "/patient.html": ("patient.html", "text/html; charset=utf-8"),
    "/patient.js": ("patient.js", "application/javascript; charset=utf-8"),
    "/staff": ("staff.html", "text/html; charset=utf-8"),
    "/staff.html": ("staff.html", "text/html; charset=utf-8"),
    "/staff.js": ("staff.js", "application/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def _format_patient_staff(patient, now):
    wait_seconds = 0
    if patient.status == STATUS_WAITING and patient.queued_time is not None:
        wait_seconds = now - patient.queued_time
        if wait_seconds < 0:
            wait_seconds = 0
    return {
        "token": patient.token,
        "name": patient.name,
        "phone": patient.phone,
        "department_code": patient.department_code,
        "level": patient.level,
        "level_name": level_name(patient.level),
        "declared_priority": patient.declared_priority,
        "priority_reason": patient.priority_reason,
        "priority_verified": patient.priority_verified,
        "emergency_flag": patient.emergency_flag,
        "status": patient.status,
        "in_review_queue": patient.in_review_queue,
        "doctor_id": patient.doctor_id,
        "miss_count": patient.miss_count,
        "registered_at": patient.registered_at,
        "arrived_at": patient.arrived_at,
        "queued_time": patient.queued_time,
        "called_at": patient.called_at,
        "wait_minutes_elapsed": int(wait_seconds // 60),
    }


def _build_public_config(system):
    depts = []
    i = 0
    while i < len(system.departments):
        d = system.departments[i]
        depts.append({
            "code": d.code,
            "name": d.name,
            "has_on_duty_doctor": d.has_on_duty_doctor(),
        })
        i = i + 1
    return {
        "hospital_name": system.hospital_name,
        "closing_time": system.closing_time_str,
        "day_closed": system.day_closed,
        "departments": depts,
        "priority_reasons": [
            {"value": "age_60_plus", "label": "Age 60 or above"},
            {"value": "pregnant", "label": "Pregnant"},
            {"value": "disability", "label": "Disability"},
            {"value": "under_5", "label": "Child under 5 years"},
        ],
    }


def _build_staff_state(system, now):
    depts_out = []
    all_keys = system.token_table.keys_array()
    flagged_out = []
    registered_out = []
    lab_out = []
    missed_out = []

    i = 0
    while i < len(all_keys):
        entry = system.token_table.search(all_keys[i])
        p = entry.patient
        if p.emergency_flag and (p.status == STATUS_REGISTERED or p.status == STATUS_WAITING):
            flagged_out.append(_format_patient_staff(p, now))
        if p.status == STATUS_REGISTERED:
            registered_out.append(_format_patient_staff(p, now))
        elif p.status == STATUS_AT_LAB:
            lab_out.append(_format_patient_staff(p, now))
        elif p.status == STATUS_MISSED:
            missed_out.append(_format_patient_staff(p, now))
        i = i + 1

    i = 0
    while i < len(system.departments):
        dept = system.departments[i]
        queues_out = []
        q_idx = 0
        while q_idx < 4:
            raw_items = dept.queues[q_idx].to_array()
            items_out = []
            j = 0
            while j < len(raw_items):
                p = raw_items[j]
                eta = system.get_patient_eta(p, now)
                pdata = _format_patient_staff(p, now)
                pdata["eta_text"] = eta.text
                pdata["people_ahead"] = eta.people_ahead
                items_out.append(pdata)
                j = j + 1
            queues_out.append({
                "level": q_idx + 1,
                "label": LEVEL_NAMES[q_idx + 1],
                "size": dept.queues[q_idx].size(),
                "items": items_out,
            })
            q_idx = q_idx + 1

        raw_review = dept.review_queue.to_array()
        review_out = []
        j = 0
        while j < len(raw_review):
            p = raw_review[j]
            eta = system.get_patient_eta(p, now)
            pdata = _format_patient_staff(p, now)
            pdata["eta_text"] = eta.text
            pdata["people_ahead"] = eta.people_ahead
            review_out.append(pdata)
            j = j + 1

        doctors_out = []
        j = 0
        while j < len(dept.doctors):
            doc = dept.doctors[j]
            cur_data = None
            if doc.current_patient is not None:
                cur_data = _format_patient_staff(doc.current_patient, now)
            raw_durations = doc.durations.to_array()
            durations_out = []
            k = 0
            while k < len(raw_durations):
                durations_out.append(round(raw_durations[k], 1))
                k = k + 1
            doctors_out.append({
                "id": doc.id,
                "name": doc.name,
                "status": doc.status,
                "break_until": doc.break_until,
                "served_count": doc.served_count,
                "avg_consult_minutes": round(doc.avg_consult_minutes(), 1),
                "durations": durations_out,
                "current_patient": cur_data,
            })
            j = j + 1

        depts_out.append({
            "code": dept.code,
            "name": dept.name,
            "new_since_review": dept.new_since_review,
            "last_was_aging_override": dept.last_was_aging_override,
            "queues": queues_out,
            "review_queue": review_out,
            "doctors": doctors_out,
        })
        i = i + 1

    return {
        "hospital_name": system.hospital_name,
        "service_date": system.service_date,
        "desk_code": system.desk_code,
        "closing_time": system.closing_time_str,
        "day_closed": system.day_closed,
        "aging_minutes": {
            "priority": int(system.priority_aging_seconds // 60),
            "normal": int(system.normal_aging_seconds // 60),
        },
        "call_grace_minutes": int(system.call_grace_seconds // 60),
        "departments": depts_out,
        "flagged_emergency": flagged_out,
        "registered_waiting_checkin": registered_out,
        "at_lab": lab_out,
        "missed_patients": missed_out,
    }


def _parse_int_field(value, field_name):
    if type(value) is int:
        return value
    if type(value) is str and value.strip().isdigit():
        return int(value.strip())
    raise ValueError(field_name + " must be a whole number.")


class OPDHandler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, format_string, *args):
        return

    def _send_json(self, status_code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, status_code, message):
        self._send_json(status_code, {"error": message})

    def _serve_static(self, path):
        filename, content_type = STATIC_FILES[path]
        file_path = os.path.join(WEB_DIR, filename)
        if not os.path.isfile(file_path):
            self._send_error(404, "File not found.")
            return
        with open(file_path, "rb") as file:
            data = file.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self):
        raw_length = self.headers.get("Content-Length")
        if raw_length is None or raw_length.strip() == "":
            return {}
        try:
            length = int(raw_length)
        except ValueError:
            raise ValueError("Invalid Content-Length header.")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request body size is invalid.")
        if length == 0:
            return {}
        raw_bytes = self.rfile.read(length)
        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ValueError("Request body must be valid JSON.")
        if type(data) is not dict:
            raise ValueError("Request body must be a JSON object.")
        return data

    def _require_staff_pin(self):
        expected = self.server.staff_pin
        provided = self.headers.get("X-Staff-Pin", "")
        if expected == "":
            self._send_error(500, "STAFF_PIN is not configured on the server.")
            return False
        if not hmac.compare_digest(provided, expected):
            self._send_error(401, "Invalid or missing staff PIN.")
            return False
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        system = self.server.queue_system

        if path in STATIC_FILES:
            self._serve_static(path)
            return

        if path == "/api/public/config":
            with system.lock:
                self._send_json(200, _build_public_config(system))
            return

        if path == "/api/patient/status":
            query = parse_qs(parsed.query)
            codes = query.get("code")
            if codes is None or len(codes) == 0:
                self._send_error(400, "Missing status code.")
                return
            try:
                with system.lock:
                    status_data = system.get_patient_status_by_secret(codes[0], now=time.time())
                self._send_json(200, status_data)
            except ValueError as err:
                self._send_error(400, str(err))
            return

        if path == "/api/staff/state":
            if not self._require_staff_pin():
                return
            with system.lock:
                data = _build_staff_state(system, time.time())
            self._send_json(200, data)
            return

        self._send_error(404, "Endpoint not found.")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        system = self.server.queue_system
        now = time.time()

        try:
            body = self._read_json_body()

            # Patient endpoints (no staff PIN required).
            if path == "/api/patient/register":
                name = body.get("name")
                phone = body.get("phone")
                dept_code = body.get("department_code")
                declared_priority = bool(body.get("declared_priority", False))
                priority_reason = body.get("priority_reason", "")
                if priority_reason is None:
                    priority_reason = ""
                emergency_flag = bool(body.get("emergency_flag", False))

                with system.lock:
                    patient = system.register(
                        name=name,
                        phone=phone,
                        department_code=dept_code,
                        declared_priority=declared_priority,
                        priority_reason=priority_reason,
                        emergency_flag=emergency_flag,
                        staff_level=None,
                        actor="patient",
                        now=now,
                    )
                    status_data = system.get_patient_status_by_secret(patient.secret_code, now=now)
                self._send_json(200, {
                    "token": patient.token,
                    "secret_code": patient.secret_code,
                    "status_url": "/patient.html?code=" + patient.secret_code,
                    "status": status_data,
                })
                return

            if path == "/api/patient/checkin":
                secret_code = body.get("code")
                desk_code = body.get("desk_code")
                with system.lock:
                    system.check_in_by_secret(secret_code, desk_code, now=now)
                    status_data = system.get_patient_status_by_secret(secret_code, now=now)
                self._send_json(200, {"message": "Checked in successfully.", "status": status_data})
                return

            if path == "/api/patient/cancel":
                secret_code = body.get("code")
                with system.lock:
                    system.cancel_by_secret(secret_code, now=now)
                    status_data = system.get_patient_status_by_secret(secret_code, now=now)
                self._send_json(200, {"message": "Token cancelled.", "status": status_data})
                return

            # Staff endpoints (protected by STAFF_PIN on every request).
            if path.startswith("/api/staff/"):
                if not self._require_staff_pin():
                    return

                with system.lock:
                    message = self._handle_staff_action(system, path, body, now)
                    state = _build_staff_state(system, now)
                self._send_json(200, {"message": message, "state": state})
                return

        except ValueError as err:
            self._send_error(400, str(err))
            return
        except Exception as err:
            self._send_error(500, "Server error: " + str(err))
            return

        self._send_error(404, "Endpoint not found.")

    def _handle_staff_action(self, system, path, body, now):
        if path == "/api/staff/register":
            level = _parse_int_field(body.get("level", 4), "level")
            reason = body.get("priority_reason", "")
            if reason is None:
                reason = ""
            declared = (level == 3) or bool(body.get("declared_priority", False))
            if declared and reason not in VALID_PRIORITY_REASONS:
                reason = "age_60_plus"
            patient = system.register(
                name=body.get("name"),
                phone=body.get("phone"),
                department_code=body.get("department_code"),
                declared_priority=declared,
                priority_reason=reason if declared else "",
                emergency_flag=bool(body.get("emergency_flag", False)),
                staff_level=level,
                actor="staff",
                now=now,
            )
            if bool(body.get("mark_arrived", True)):
                system.mark_arrived(patient.token, now=now)
            return "Issued " + patient.token + " (" + level_name(patient.level) + ")."

        if path == "/api/staff/arrived":
            p = system.mark_arrived(body.get("token"), now=now)
            return "Marked " + p.token + " as arrived and waiting."

        if path == "/api/staff/level":
            level = _parse_int_field(body.get("level"), "level")
            p = system.change_level(body.get("token"), level, now=now)
            return "Changed " + p.token + " to " + level_name(p.level) + "."

        if path == "/api/staff/verify":
            approved = bool(body.get("approved", False))
            p = system.verify_priority(body.get("token"), approved, now=now)
            if approved:
                return "Verified Priority claim for " + p.token + "."
            return "Rejected Priority claim for " + p.token + "; moved to Normal."

        if path == "/api/staff/call":
            doc, p, source, is_aging = system.call_next(
                body.get("department_code"),
                body.get("doctor_id"),
                now=now,
            )
            note = " (aging override)" if is_aging else ""
            return doc.name + " called " + p.token + " [" + source + "]" + note + "."

        if path == "/api/staff/start":
            p = system.start_consult(body.get("doctor_id"), now=now)
            return "Started consultation for " + p.token + "."

        if path == "/api/staff/done":
            p = system.complete(body.get("doctor_id"), now=now)
            return "Completed consultation for " + p.token + "."

        if path == "/api/staff/lab":
            p = system.send_to_lab(body.get("doctor_id"), now=now)
            return "Sent " + p.token + " to the lab."

        if path == "/api/staff/lab_return":
            p = system.return_from_lab(body.get("token"), now=now)
            return "Returned " + p.token + " to the review queue."

        if path == "/api/staff/refer":
            p = system.refer(body.get("doctor_id"), body.get("target_department"), now=now)
            return "Referred " + p.token + " to " + p.department_code + " (kept " + level_name(p.level) + ")."

        if path == "/api/staff/missed":
            p = system.mark_missed(body.get("doctor_id"), now=now)
            if p.status == "EXPIRED":
                return "Token " + p.token + " expired after 2 misses."
            return "Marked " + p.token + " as MISSED."

        if path == "/api/staff/rejoin":
            p = system.rejoin(body.get("token"), now=now)
            return "Rejoined " + p.token + " at the back of its queue."

        if path == "/api/staff/rejoin_last":
            p = system.rejoin_last(body.get("department_code"), now=now)
            return "Rejoined last missed token " + p.token + "."

        if path == "/api/staff/cancel":
            p = system.cancel(body.get("token"), now=now)
            return "Cancelled " + p.token + "."

        if path == "/api/staff/hand_back":
            p = system.hand_back_patient(body.get("doctor_id"), now=now)
            return "Handed " + p.token + " back to the front of its queue."

        if path == "/api/staff/doctor_status":
            status = str(body.get("status", "")).strip().upper()
            doc_id = body.get("doctor_id")
            if status == "ON_BREAK":
                minutes = body.get("return_minutes")
                return_time = None
                if minutes is not None and str(minutes).strip() != "":
                    mins = float(minutes)
                    if mins <= 0:
                        raise ValueError("Break return minutes must be positive.")
                    return_time = now + mins * 60
                doc = system.set_doctor_break(doc_id, return_time=return_time, now=now)
                return doc.name + " is now ON BREAK."
            if status == "OFF_DUTY":
                doc = system.set_doctor_off_duty(doc_id, now=now)
                return doc.name + " is now OFF DUTY."
            if status == "ON_DUTY":
                doc = system.set_doctor_on_duty(doc_id, now=now)
                return doc.name + " is now ON DUTY."
            raise ValueError("Invalid doctor status.")

        if path == "/api/staff/close_day":
            count = system.close_day(now=now)
            return "OPD day closed. Expired " + str(count) + " remaining token(s)."

        raise ValueError("Unknown staff endpoint: " + path)


def run_server(host="0.0.0.0", port=None):
    if port is None:
        raw_port = os.environ.get("PORT", "8000").strip()
        if raw_port == "" or not raw_port.isdigit():
            raise ValueError("PORT environment variable must be a positive whole number.")
        port = int(raw_port)

    staff_pin = os.environ.get("STAFF_PIN", "").strip()
    if staff_pin == "":
        print("ERROR: Set STAFF_PIN environment variable before starting QueueFlow.", flush=True)
        print('Example (PowerShell): $env:STAFF_PIN = "1234"', flush=True)
        sys.exit(1)

    config = load_config(CONFIG_PATH)
    dsn = os.environ.get("QUEUEFLOW_DB", "").strip()
    db = None
    if dsn != "":
        db = Database(dsn)
        db.init_schema(SCHEMA_PATH)
        print("Connected to PostgreSQL via QUEUEFLOW_DB.", flush=True)
    else:
        print("WARNING: QUEUEFLOW_DB not set. Running in-memory only (data resets on restart).", flush=True)

    system = QueueSystem(config, db=db)
    server = ThreadingHTTPServer((host, port), OPDHandler)
    server.queue_system = system
    server.staff_pin = staff_pin

    print("QueueFlow Hospital OPD running at http://" + host + ":" + str(port), flush=True)
    print("Patient page: /patient.html", flush=True)
    print("Staff console: /staff.html", flush=True)
    print("Today's desk check-in code: " + system.desk_code, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping QueueFlow server.")
    finally:
        server.server_close()
        if db is not None:
            db.close()


if __name__ == "__main__":
    run_server()
