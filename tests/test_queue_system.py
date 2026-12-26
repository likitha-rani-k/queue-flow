import os
import unittest

from customer import STATUS_WAITING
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


if __name__ == "__main__":
    unittest.main()
