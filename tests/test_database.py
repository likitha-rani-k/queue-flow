import os
import unittest

from database import Database
from models import LEVEL_URGENT, STATUS_DONE, STATUS_MISSED, STATUS_WAITING
from queue_system import QueueSystem


def make_config():
    return {
        "hospital_name": "Test OPD",
        "departments": [
            {"code": "GM", "name": "General Medicine", "doctors": 2, "avg_consult_minutes": 6},
            {"code": "PD", "name": "Paediatrics", "doctors": 1, "avg_consult_minutes": 8},
        ],
        "closing_time": "23:59",
        "aging_minutes": {"priority": 20, "normal": 40},
        "call_grace_minutes": 3,
        "duration_window": 10,
        "eta_cache_seconds": 30,
    }


class FakeDatabase:
    # Minimal in-memory substitute for testing transaction failure safety & restart recovery.
    def __init__(self):
        self.visits = {}
        self.events = []
        self.fail_next = False

    def insert_visit_with_event(self, visit_row, event_row):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("Simulated DB failure")
        self.visits[visit_row["token"]] = dict(visit_row)
        self.events.append(dict(event_row))

    def update_visit_with_event(self, visit_row, event_row):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("Simulated DB failure")
        self.visits[visit_row["token"]] = dict(visit_row)
        self.events.append(dict(event_row))

    def update_visits_batch_with_events(self, visit_rows, event_rows):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("Simulated DB failure")
        for row in visit_rows:
            existing = self.visits[row["token"]]
            for key in row:
                existing[key] = row[key]
        for ev in event_rows:
            self.events.append(dict(ev))

    def insert_event(self, event_row):
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("Simulated DB failure")
        self.events.append(dict(event_row))

    def load_visits_for_date(self, service_date):
        result = []
        for token in self.visits:
            if self.visits[token]["service_date"] == service_date:
                result.append(dict(self.visits[token]))
        return result

    def load_events_for_date(self, service_date):
        result = []
        for ev in self.events:
            if ev["service_date"] == service_date:
                result.append(dict(ev))
        return result


class TestPersistenceLogic(unittest.TestCase):
    def test_db_failure_leaves_memory_unchanged(self):
        fake = FakeDatabase()
        sys = QueueSystem(make_config(), db=fake, service_date="2026-12-30", now=1000)

        p = sys.register("Asha", "9876543210", "GM", now=1010)
        sys.mark_arrived(p.token, now=1020)

        # Force DB failure during register -> token table must not gain GM-002.
        fake.fail_next = True
        with self.assertRaises(RuntimeError):
            sys.register("Bala", "9876543211", "GM", now=1030)
        self.assertIsNone(sys.token_table.search("GM-002"))
        self.assertEqual(sys._find_department("GM").next_sequence, 2)

        # Force DB failure during change_level -> patient stays Normal at same queue node.
        fake.fail_next = True
        with self.assertRaises(RuntimeError):
            sys.change_level(p.token, LEVEL_URGENT, now=1040)
        self.assertEqual(p.level, 4)
        self.assertEqual(sys._find_department("GM").queues[3].size(), 1)

    def test_restart_recovery_rebuilds_all_structures(self):
        fake = FakeDatabase()
        t0 = 1798590000.0
        sys1 = QueueSystem(make_config(), db=fake, service_date="2026-12-30", now=t0)
        original_desk_code = sys1.desk_code

        p1 = sys1.register("One", "9000000001", "GM", now=t0 + 1)
        sys1.mark_arrived(p1.token, now=t0 + 2)
        p2 = sys1.register("Two", "9000000002", "GM", now=t0 + 3)
        sys1.mark_arrived(p2.token, now=t0 + 4)
        p3 = sys1.register("Three", "9000000003", "GM", now=t0 + 5)
        sys1.mark_arrived(p3.token, now=t0 + 6)

        # Complete p1 so doctor's CircularBuffer records a 9-minute duration.
        sys1.call_next("GM", "GM-D1", now=t0 + 10)
        sys1.start_consult("GM-D1", now=t0 + 20)
        sys1.complete("GM-D1", now=t0 + 20 + 9 * 60)

        # Mark p2 missed so it lands on missed_stack.
        sys1.call_next("GM", "GM-D2", now=t0 + 600)
        sys1.mark_missed("GM-D2", now=t0 + 800)

        # Simulate server restart with a fresh QueueSystem reading the same DB.
        sys2 = QueueSystem(make_config(), db=fake, service_date="2026-12-30", now=t0 + 900)
        self.assertEqual(sys2.desk_code, original_desk_code)
        self.assertEqual(sys2._find_department("GM").next_sequence, 4)
        self.assertEqual(sys2.token_table.search("GM-001").patient.status, STATUS_DONE)
        self.assertEqual(sys2.token_table.search("GM-002").patient.status, STATUS_MISSED)
        self.assertEqual(sys2.token_table.search("GM-003").patient.status, STATUS_WAITING)
        self.assertEqual(sys2._find_department("GM").queues[3].peek().token, "GM-003")
        self.assertEqual(sys2._find_department("GM").missed_stack.peek().token, "GM-002")
        self.assertAlmostEqual(sys2._find_doctor("GM-D1").avg_consult_minutes(), 9.0)


@unittest.skipUnless(
    os.environ.get("QUEUEFLOW_TEST_DB", "").strip() != "",
    "Set QUEUEFLOW_TEST_DB to run live PostgreSQL integration tests.",
)
class TestPostgresIntegration(unittest.TestCase):
    def setUp(self):
        self.db = Database(os.environ["QUEUEFLOW_TEST_DB"].strip())
        schema_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "schema.sql")
        self.db.init_schema(schema_path)
        conn = self.db.connect()
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("DELETE FROM events WHERE service_date = %s", ("2099-01-01",))
                cur.execute("DELETE FROM visits WHERE service_date = %s", ("2099-01-01",))

    def tearDown(self):
        self.db.close()

    def test_postgres_save_and_restart_recovery(self):
        sys1 = QueueSystem(make_config(), db=self.db, service_date="2099-01-01", now=1000.0)
        p = sys1.register("Postgres Patient", "9876501234", "GM", now=1010.0)
        sys1.mark_arrived(p.token, now=1020.0)

        sys2 = QueueSystem(make_config(), db=self.db, service_date="2099-01-01", now=1030.0)
        self.assertEqual(sys2.desk_code, sys1.desk_code)
        self.assertEqual(sys2.token_table.search(p.token).patient.status, STATUS_WAITING)


if __name__ == "__main__":
    unittest.main()
