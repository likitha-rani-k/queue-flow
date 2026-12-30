import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from customer import STATUS_MISSED
from queue_system import QueueSystem, load_config

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
WEB_DIR = os.path.join(BASE_DIR, "web")
MAX_BODY_BYTES = 16384

# Strict allow-list so only the three frontend files inside web/ are served.
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/script.js": ("script.js", "application/javascript; charset=utf-8"),
}


def parse_token_id(raw_value):
    if type(raw_value) is int:
        if raw_value < 0:
            raise ValueError("Token must be a valid number like T101.")
        return raw_value

    if type(raw_value) is not str:
        raise ValueError("Token must be like T101.")

    text = raw_value.strip()
    if text == "":
        raise ValueError("Please enter a token number like T101.")

    if text[0] == "T" or text[0] == "t":
        text = text[1:].strip()

    if text == "" or not text.isascii() or not text.isdigit():
        raise ValueError("Invalid token format. Use a token like T101.")

    return int(text)


def parse_counter_id(raw_value):
    if type(raw_value) is int:
        return raw_value
    if type(raw_value) is str:
        text = raw_value.strip()
        if text != "" and text.isascii() and text.isdigit():
            return int(text)
    raise ValueError("Counter id must be a positive whole number.")


def format_customer_brief(customer):
    return {
        "token": customer.token,
        "token_label": customer.token_label(),
        "name": customer.name,
        "category": customer.category,
        "priority": customer.priority,
        "status": customer.status,
        "counter_id": customer.counter_id,
    }


def _priority_label(system, priority):
    label = ""
    i = 0
    while i < len(system.categories):
        if system.categories[i][1] == priority:
            if label != "":
                label = label + " / "
            label = label + system.categories[i][0]
        i = i + 1
    return label


def build_state_data(system):
    now = time.time()

    categories_out = []
    i = 0
    while i < len(system.categories):
        categories_out.append({
            "name": system.categories[i][0],
            "priority": system.categories[i][1],
        })
        i = i + 1

    active_counters = 0
    serving_count = 0
    counters_out = []
    i = 0
    while i < len(system.counters):
        counter = system.counters[i]
        if counter.active:
            active_counters = active_counters + 1
        current_data = None
        if counter.current_customer is not None:
            serving_count = serving_count + 1
            current_data = format_customer_brief(counter.current_customer)
        counters_out.append({
            "id": counter.id,
            "active": counter.active,
            "served_count": counter.served_count,
            "current_customer": current_data,
        })
        i = i + 1

    waiting_count = 0
    queues_out = []
    i = 0
    while i < len(system.queues):
        queue = system.queues[i]
        raw_items = queue.to_array()
        items_out = []
        j = 0
        while j < len(raw_items):
            customer = raw_items[j]
            waiting_count = waiting_count + 1
            wait_seconds = now - customer.queued_time
            if wait_seconds < 0:
                wait_seconds = 0
            wait_minutes_elapsed = int(wait_seconds // 60)
            is_overdue = (customer.priority > 1) and (wait_seconds > system.max_wait_seconds)
            est_minutes = system.estimate_wait_minutes(customer)
            if est_minutes is None:
                est_text = "not available"
            else:
                est_text = str(est_minutes) + " min (estimate)"
            items_out.append({
                "token": customer.token,
                "token_label": customer.token_label(),
                "name": customer.name,
                "category": customer.category,
                "priority": customer.priority,
                "status": customer.status,
                "counter_id": customer.counter_id,
                "wait_minutes_elapsed": wait_minutes_elapsed,
                "is_overdue": is_overdue,
                "estimated_wait_minutes": est_minutes,
                "estimated_wait_text": est_text,
            })
            j = j + 1
        queues_out.append({
            "priority": i + 1,
            "label": _priority_label(system, i + 1),
            "size": queue.size(),
            "items": items_out,
        })
        i = i + 1

    buckets_out = []
    i = 0
    while i < system.customers.size:
        chain = system.customers.bucket_items(i)
        chain_out = []
        j = 0
        while j < len(chain):
            pair = chain[j]
            customer = pair[1]
            chain_out.append({
                "key": pair[0],
                "token_label": customer.token_label(),
                "name": customer.name,
                "status": customer.status,
            })
            j = j + 1
        buckets_out.append({
            "index": i,
            "items": chain_out,
        })
        i = i + 1

    raw_stack = system.missed_stack.to_array()
    stack_out = []
    active_missed_count = 0
    i = 0
    while i < len(raw_stack):
        customer = raw_stack[i]
        is_stale = customer.status != STATUS_MISSED
        if not is_stale:
            active_missed_count = active_missed_count + 1
        stack_out.append({
            "token": customer.token,
            "token_label": customer.token_label(),
            "name": customer.name,
            "category": customer.category,
            "priority": customer.priority,
            "status": customer.status,
            "stale": is_stale,
        })
        i = i + 1

    return {
        "organisation": system.organisation,
        "max_wait_minutes": system.max_wait_minutes,
        "avg_service_minutes": system.avg_service_minutes,
        "categories": categories_out,
        "summary": {
            "waiting_count": waiting_count,
            "serving_count": serving_count,
            "active_counters": active_counters,
            "missed_count": active_missed_count,
        },
        "counters": counters_out,
        "queues": queues_out,
        "hash_table": {
            "size": system.customers.size,
            "buckets": buckets_out,
        },
        "missed_stack": stack_out,
    }


class QueueFlowHandler(BaseHTTPRequestHandler):
    timeout = 5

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

    def _send_error_json(self, status_code, message):
        self._send_json(status_code, {"error": message})

    def _serve_static(self, path):
        file_info = STATIC_FILES[path]
        file_path = os.path.join(WEB_DIR, file_info[0])
        if not os.path.isfile(file_path):
            self._send_error_json(404, "File not found.")
            return
        with open(file_path, "rb") as file:
            data = file.read()
        self.send_response(200)
        self.send_header("Content-Type", file_info[1])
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

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path in STATIC_FILES:
            self._serve_static(path)
            return

        system = self.server.queue_system
        if path == "/api/state":
            self._send_json(200, build_state_data(system))
            return

        if path == "/api/token":
            query = parse_qs(parsed.query)
            raw_ids = query.get("id")
            if raw_ids is None or len(raw_ids) == 0:
                self._send_error_json(400, "Missing token query parameter: id")
                return
            try:
                token = parse_token_id(raw_ids[0])
                status_data = system.get_token_status(token)
            except ValueError as err:
                self._send_error_json(400, str(err))
                return
            self._send_json(200, status_data)
            return

        self._send_error_json(404, "Endpoint not found.")

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        system = self.server.queue_system

        try:
            body = self._read_json_body()

            if path == "/api/register":
                name = body.get("name")
                category = body.get("category")
                customer = system.register(name, category)
                wait_minutes = system.estimate_wait_minutes(customer)
                if wait_minutes is None:
                    wait_text = "not available"
                else:
                    wait_text = str(wait_minutes) + " min (estimate)"
                self._send_json(200, {
                    "message": "Issued " + customer.token_label() + " for " + customer.name + " (" + customer.category + ").",
                    "customer": format_customer_brief(customer),
                    "estimated_wait_text": wait_text,
                    "state": build_state_data(system),
                })
                return

            if path == "/api/call":
                counter, customer = system.call_next()
                self._send_json(200, {
                    "message": "Called " + customer.token_label() + " (" + customer.name + ") to Counter " + str(counter.id) + ".",
                    "counter_id": counter.id,
                    "customer": format_customer_brief(customer),
                    "state": build_state_data(system),
                })
                return

            if path == "/api/complete":
                counter_id = parse_counter_id(body.get("counter_id"))
                customer = system.complete(counter_id)
                self._send_json(200, {
                    "message": "Completed " + customer.token_label() + " at Counter " + str(counter_id) + ".",
                    "customer": format_customer_brief(customer),
                    "state": build_state_data(system),
                })
                return

            if path == "/api/noshow":
                counter_id = parse_counter_id(body.get("counter_id"))
                customer = system.mark_noshow(counter_id)
                self._send_json(200, {
                    "message": "Marked " + customer.token_label() + " as no-show from Counter " + str(counter_id) + ".",
                    "customer": format_customer_brief(customer),
                    "state": build_state_data(system),
                })
                return

            if path == "/api/rejoin":
                token = parse_token_id(body.get("token"))
                customer = system.rejoin(token)
                self._send_json(200, {
                    "message": "Rejoined " + customer.token_label() + " (" + customer.name + ") at the back of the queue.",
                    "customer": format_customer_brief(customer),
                    "state": build_state_data(system),
                })
                return

            if path == "/api/rejoin_last":
                customer = system.rejoin_last()
                self._send_json(200, {
                    "message": "Rejoined last missed visitor " + customer.token_label() + " (" + customer.name + ").",
                    "customer": format_customer_brief(customer),
                    "state": build_state_data(system),
                })
                return

        except ValueError as err:
            self._send_error_json(400, str(err))
            return

        self._send_error_json(404, "Endpoint not found.")


def run_server(host="127.0.0.1", port=8000):
    config = load_config(CONFIG_PATH)
    server = HTTPServer((host, port), QueueFlowHandler)
    server.queue_system = QueueSystem(config)
    print("QueueFlow running at http://" + host + ":" + str(port))
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping QueueFlow server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
