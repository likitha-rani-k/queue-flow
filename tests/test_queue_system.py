import os
import unittest

from customer import (
    STATUS_COMPLETED,
    STATUS_MISSED,
    STATUS_SERVING,
    STATUS_WAITING,
)
from queue_system import QueueSystem, load_config, validate_config


def make_config():
    return {
        "organisation": "City Service Centre",
        "categories": {
            "Emergency": 1,
            "Senior Citizen": 2,
            "VIP": 3,
            "Normal": 4,
        },
        "counters": [
            {"id": 1, "active": True},
            {"id": 2, "active": True},
            {"id": 3, "active": True},
        ],
        "max_wait_minutes": 10,
        "avg_service_minutes": 5,
    }


class TestQueueSystemPart1(unittest.TestCase):
    def test_load_project_config_file(self):
        config_path = os.path.join(os.path.dirname(__file__), "..", "config.json")
        config = load_config(config_path)
        system = QueueSystem(config)
        self.assertEqual(system.organisation, "City Service Centre")
        self.assertEqual(len(system.queues), 4)
        self.assertEqual(len(system.counters), 3)

    def test_shared_priority_is_valid(self):
        config = make_config()
        config["categories"] = {
            "Emergency": 1,
            "Senior Citizen": 2,
            "Accessibility": 2,
            "Normal": 3,
        }
        system = QueueSystem(config)
        self.assertEqual(len(system.queues), 3)
        c1 = system.register("Asha", "Senior Citizen", now=100)
        c2 = system.register("Rohan", "Accessibility", now=101)
        self.assertEqual(c1.priority, 2)
        self.assertEqual(c2.priority, 2)
        self.assertEqual(system.queues[1].size(), 2)

    def test_invalid_config_priority_gap(self):
        config = make_config()
        config["categories"] = {"Emergency": 1, "Normal": 3}
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_config_priority_starts_at_two(self):
        config = make_config()
        config["categories"] = {"Senior Citizen": 2, "Normal": 3}
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_config_non_positive_waits(self):
        config = make_config()
        config["max_wait_minutes"] = 0
        with self.assertRaises(ValueError):
            validate_config(config)

        config = make_config()
        config["avg_service_minutes"] = -5
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_config_duplicate_counter_id(self):
        config = make_config()
        config["counters"] = [
            {"id": 1, "active": True},
            {"id": 1, "active": False},
        ]
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_config_empty_organisation(self):
        config = make_config()
        config["organisation"] = "   "
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_invalid_config_bool_priority_or_counter_id(self):
        config = make_config()
        config["categories"] = {"Emergency": True}
        with self.assertRaises(ValueError):
            validate_config(config)

        config = make_config()
        config["counters"] = [{"id": True, "active": True}]
        with self.assertRaises(ValueError):
            validate_config(config)

    def test_register_valid_customers(self):
        system = QueueSystem(make_config())
        c1 = system.register("  Alice  ", "Emergency", now=1000)
        c2 = system.register("Bob", "Normal", now=1005)

        self.assertEqual(c1.token, 101)
        self.assertEqual(c1.token_label(), "T101")
        self.assertEqual(c1.name, "Alice")
        self.assertEqual(c1.category, "Emergency")
        self.assertEqual(c1.priority, 1)
        self.assertEqual(c1.arrival_time, 1000)
        self.assertEqual(c1.queued_time, 1000)
        self.assertEqual(c1.status, STATUS_WAITING)
        self.assertIsNone(c1.counter_id)

        self.assertEqual(c2.token, 102)
        self.assertEqual(c2.token_label(), "T102")
        self.assertEqual(system.queues[0].size(), 1)
        self.assertEqual(system.queues[3].size(), 1)
        self.assertIs(system.customers.search(101), c1)
        self.assertIs(system.customers.search(102), c2)

    def test_register_invalid_name_or_category(self):
        system = QueueSystem(make_config())
        with self.assertRaises(ValueError):
            system.register("", "Normal", now=1000)
        with self.assertRaises(ValueError):
            system.register("   ", "Normal", now=1000)
        with self.assertRaises(ValueError):
            system.register("Alice", "Unknown", now=1000)
        # Rejected registrations must not waste token numbers.
        valid = system.register("Alice", "Normal", now=1000)
        self.assertEqual(valid.token, 101)


class TestQueueSystemPart2(unittest.TestCase):
    def test_priority_order(self):
        system = QueueSystem(make_config())
        normal = system.register("Normal Visitor", "Normal", now=100)
        vip = system.register("VIP Visitor", "VIP", now=101)
        senior = system.register("Senior Visitor", "Senior Citizen", now=102)
        emergency = system.register("Emergency Visitor", "Emergency", now=103)

        counter1, first = system.call_next(now=110)
        self.assertIs(first, emergency)
        self.assertEqual(first.status, STATUS_SERVING)
        self.assertEqual(first.counter_id, counter1.id)
        self.assertIs(counter1.current_customer, emergency)

        counter2, second = system.call_next(now=111)
        self.assertIs(second, senior)
        self.assertEqual(counter2.id, 2)

        counter3, third = system.call_next(now=112)
        self.assertIs(third, vip)
        self.assertEqual(counter3.id, 3)

        system.complete(counter1.id)
        _, fourth = system.call_next(now=113)
        self.assertIs(fourth, normal)

    def test_aging_serves_overdue_customer_with_oldest_queued_time(self):
        system = QueueSystem(make_config())
        normal = system.register("Normal Early", "Normal", now=0)
        vip_late = system.register("VIP Late", "VIP", now=10)
        senior_fresh = system.register("Senior Fresh", "Senior Citizen", now=600)

        # At 600s, Normal waited exactly 10 minutes (not strictly MORE than 10 min).
        _, first = system.call_next(now=600)
        self.assertIs(first, senior_fresh)

        # At 611s, both Normal (611s) and VIP (601s) are overdue; Normal has oldest queued_time.
        _, second = system.call_next(now=611)
        self.assertIs(second, normal)

        _, third = system.call_next(now=612)
        self.assertIs(third, vip_late)

    def test_emergency_beats_overdue_normal(self):
        system = QueueSystem(make_config())
        normal = system.register("Overdue Normal", "Normal", now=0)
        emergency = system.register("Urgent Emergency", "Emergency", now=900)

        _, first = system.call_next(now=901)
        self.assertIs(first, emergency)
        _, second = system.call_next(now=902)
        self.assertIs(second, normal)

    def test_all_counters_busy_keeps_queue_intact(self):
        config = make_config()
        config["counters"] = [{"id": 1, "active": True}]
        system = QueueSystem(config)
        c1 = system.register("Alice", "Normal", now=100)
        c2 = system.register("Bob", "Normal", now=101)

        system.call_next(now=110)
        with self.assertRaises(ValueError):
            system.call_next(now=111)
        self.assertEqual(system.queues[3].size(), 1)
        self.assertIs(system.queues[3].peek(), c2)
        self.assertEqual(c1.status, STATUS_SERVING)

    def test_all_counters_inactive_keeps_queue_intact(self):
        config = make_config()
        config["counters"] = [
            {"id": 1, "active": False},
            {"id": 2, "active": False},
        ]
        system = QueueSystem(config)
        c1 = system.register("Alice", "Emergency", now=100)

        with self.assertRaises(ValueError):
            system.call_next(now=110)
        self.assertEqual(system.queues[0].size(), 1)
        self.assertIs(system.queues[0].peek(), c1)

    def test_call_next_with_no_waiting_customers(self):
        system = QueueSystem(make_config())
        with self.assertRaises(ValueError):
            system.call_next(now=100)

    def test_counter_choice_prefers_smallest_served_count_then_first(self):
        system = QueueSystem(make_config())
        system.register("A", "Normal", now=1)
        system.register("B", "Normal", now=2)
        system.register("C", "Normal", now=3)
        system.register("D", "Normal", now=4)

        # Counter 1 serves one customer so its served_count becomes 1.
        counter, _ = system.call_next(now=10)
        self.assertEqual(counter.id, 1)
        system.complete(1)

        # Next call should skip counter 1 (served=1) and pick counter 2 (served=0, first tie).
        counter, _ = system.call_next(now=11)
        self.assertEqual(counter.id, 2)

        # Next call picks counter 3 (served=0) before counter 1 (served=1).
        counter, _ = system.call_next(now=12)
        self.assertEqual(counter.id, 3)

        # Now only counter 1 is free, so it is chosen.
        counter, _ = system.call_next(now=13)
        self.assertEqual(counter.id, 1)


class TestQueueSystemPart3(unittest.TestCase):
    def test_complete_updates_status_counter_and_count(self):
        system = QueueSystem(make_config())
        system.register("Alice", "Normal", now=100)
        counter, customer = system.call_next(now=110)

        done = system.complete(counter.id)
        self.assertIs(done, customer)
        self.assertEqual(customer.status, STATUS_COMPLETED)
        self.assertIsNone(counter.current_customer)
        self.assertEqual(counter.served_count, 1)

    def test_complete_and_noshow_invalid_counter_or_empty_counter(self):
        system = QueueSystem(make_config())
        with self.assertRaises(ValueError):
            system.complete(99)
        with self.assertRaises(ValueError):
            system.mark_noshow(99)
        with self.assertRaises(ValueError):
            system.complete(1)
        with self.assertRaises(ValueError):
            system.mark_noshow(1)
        with self.assertRaises(ValueError):
            system.complete("1")

    def test_noshow_pushes_stack_without_incrementing_served_count(self):
        system = QueueSystem(make_config())
        system.register("Alice", "Normal", now=100)
        counter, customer = system.call_next(now=110)

        missed = system.mark_noshow(counter.id)
        self.assertIs(missed, customer)
        self.assertEqual(customer.status, STATUS_MISSED)
        self.assertIsNone(counter.current_customer)
        self.assertEqual(counter.served_count, 0)
        self.assertIs(system.missed_stack.peek(), customer)

    def test_rejoin_by_token_resets_queued_time_and_goes_to_back(self):
        config = make_config()
        config["counters"] = [{"id": 1, "active": True}]
        system = QueueSystem(config)

        c1 = system.register("Alice", "Normal", now=0)
        c2 = system.register("Bob", "Normal", now=500)

        system.call_next(now=510)
        system.mark_noshow(1)

        # Alice rejoins at t=700: queued_time resets to 700 and she goes behind Bob.
        rejoined = system.rejoin(c1.token, now=700)
        self.assertIs(rejoined, c1)
        self.assertEqual(c1.status, STATUS_WAITING)
        self.assertEqual(c1.arrival_time, 0)
        self.assertEqual(c1.queued_time, 700)
        self.assertIsNone(c1.counter_id)
        self.assertEqual(system.queues[3].to_array(), [c2, c1])

        # Verify aging respects Bob's older queued_time (500), not Alice's arrival_time (0).
        vip = system.register("VIP Fresh", "VIP", now=1090)
        _, next_called = system.call_next(now=1091)
        self.assertIs(next_called, vip)
        system.complete(1)

        # Now Bob (queued at 500 -> wait 602s) beats Alice (queued at 700 -> wait 402s).
        _, after_vip = system.call_next(now=1102)
        self.assertIs(after_vip, c2)

    def test_rejoin_last_skips_stale_entries(self):
        config = make_config()
        config["counters"] = [{"id": 1, "active": True}]
        system = QueueSystem(config)

        c1 = system.register("Alice", "Normal", now=10)
        c2 = system.register("Bob", "Normal", now=20)

        system.call_next(now=30)
        system.mark_noshow(1)
        system.call_next(now=40)
        system.mark_noshow(1)

        # Stack from top to bottom is [Bob, Alice]. Rejoin Bob by token first.
        system.rejoin(c2.token, now=50)

        # Rejoin last must skip stale Bob and rejoin Alice.
        rejoined = system.rejoin_last(now=60)
        self.assertIs(rejoined, c1)
        self.assertEqual(c1.status, STATUS_WAITING)
        self.assertEqual(c1.queued_time, 60)

        # Stack is now empty.
        with self.assertRaises(ValueError):
            system.rejoin_last(now=70)

    def test_rejoin_invalid_states_and_missing_token(self):
        system = QueueSystem(make_config())
        c1 = system.register("Alice", "Normal", now=10)

        # WAITING cannot rejoin.
        with self.assertRaises(ValueError):
            system.rejoin(c1.token, now=20)

        # SERVING cannot rejoin.
        counter, _ = system.call_next(now=30)
        with self.assertRaises(ValueError):
            system.rejoin(c1.token, now=40)

        # COMPLETED cannot rejoin.
        system.complete(counter.id)
        with self.assertRaises(ValueError):
            system.rejoin(c1.token, now=50)

        # Missing token cannot rejoin.
        with self.assertRaises(ValueError):
            system.rejoin(999, now=60)

        # Invalid now must not pop a missed customer off the stack.
        c2 = system.register("Bob", "Normal", now=70)
        counter2, _ = system.call_next(now=80)
        system.mark_noshow(counter2.id)
        with self.assertRaises(ValueError):
            system.rejoin_last(now="bad")
        self.assertIs(system.missed_stack.peek(), c2)

    def test_token_status_and_estimated_wait(self):
        config = make_config()
        config["counters"] = [
            {"id": 1, "active": True},
            {"id": 2, "active": True},
            {"id": 3, "active": False},
        ]
        system = QueueSystem(config)
        c1 = system.register("Emergency One", "Emergency", now=10)
        c2 = system.register("Normal One", "Normal", now=20)
        c3 = system.register("Normal Two", "Normal", now=30)

        # 2 active counters, 0 busy.
        # c1 ahead=0 -> (0 + 0) // 2 * 5 = 0
        # c2 ahead=1 -> (1 + 0) // 2 * 5 = 0
        # c3 ahead=2 -> (2 + 0) // 2 * 5 = 5
        self.assertEqual(system.get_token_status(c1.token)["estimated_wait_minutes"], 0)
        self.assertEqual(system.get_token_status(c2.token)["estimated_wait_minutes"], 0)
        self.assertEqual(system.get_token_status(c3.token)["estimated_wait_minutes"], 5)
        self.assertEqual(system.get_token_status(c3.token)["estimated_wait_text"], "5 min (estimate)")

        # Serve c1 at counter 1: 2 active counters, 1 busy.
        # c2 ahead=0 -> (0 + 1) // 2 * 5 = 0
        # c3 ahead=1 -> (1 + 1) // 2 * 5 = 5
        system.call_next(now=40)
        c1_status = system.get_token_status(c1.token)
        self.assertEqual(c1_status["status"], STATUS_SERVING)
        self.assertEqual(c1_status["counter_id"], 1)
        self.assertIsNone(c1_status["estimated_wait_minutes"])
        self.assertEqual(system.get_token_status(c3.token)["estimated_wait_minutes"], 5)

        with self.assertRaises(ValueError):
            system.get_token_status(999)

    def test_estimated_wait_with_no_active_counters(self):
        config = make_config()
        config["counters"] = [{"id": 1, "active": False}]
        system = QueueSystem(config)
        c1 = system.register("Alice", "Normal", now=10)

        status = system.get_token_status(c1.token)
        self.assertIsNone(status["estimated_wait_minutes"])
        self.assertEqual(status["estimated_wait_text"], "not available")


if __name__ == "__main__":
    unittest.main()
