import json
import time

from customer import Customer
from data_structures.hash_table import HashTable
from data_structures.linked_queue import LinkedQueue
from data_structures.stack import Stack


class Counter:
    # Tracks one physical service counter and its load.
    def __init__(self, counter_id, active):
        self.id = counter_id
        self.active = active
        self.current_customer = None
        self.served_count = 0


def _is_whole_number(value):
    return type(value) is int


def _is_positive_number(value):
    if type(value) is int or type(value) is float:
        return value > 0
    return False


def _validate_categories(categories):
    if type(categories) is not dict or len(categories) == 0:
        raise ValueError("Config categories must be a non-empty object.")

    max_priority = 0
    for name in categories:
        if type(name) is not str or name.strip() == "":
            raise ValueError("Category name cannot be empty.")
        priority = categories[name]
        if not _is_whole_number(priority) or priority < 1:
            raise ValueError("Category priority must be a whole number starting at 1.")
        if priority > max_priority:
            max_priority = priority

    # Check there are no gaps between 1 and max_priority using a fixed-size array.
    seen = [False] * max_priority
    for name in categories:
        priority = categories[name]
        seen[priority - 1] = True

    index = 0
    while index < max_priority:
        if not seen[index]:
            raise ValueError("Priorities must start at 1 with no gaps.")
        index = index + 1

    return max_priority


def _validate_counters(counters):
    if type(counters) is not list or len(counters) == 0:
        raise ValueError("Config counters must be a non-empty list.")

    count = len(counters)
    i = 0
    while i < count:
        entry = counters[i]
        if type(entry) is not dict:
            raise ValueError("Each counter must be an object with id and active.")
        if "id" not in entry or "active" not in entry:
            raise ValueError("Each counter must define both id and active.")
        if not _is_whole_number(entry["id"]) or entry["id"] < 1:
            raise ValueError("Counter id must be a positive whole number.")
        if type(entry["active"]) is not bool:
            raise ValueError("Counter active flag must be true or false.")
        i = i + 1

    # Linear pairwise check avoids Python sets while rejecting duplicate counter ids.
    i = 0
    while i < count:
        j = i + 1
        while j < count:
            if counters[i]["id"] == counters[j]["id"]:
                raise ValueError("Duplicate counter id: " + str(counters[i]["id"]))
            j = j + 1
        i = i + 1


def validate_config(config):
    if type(config) is not dict:
        raise ValueError("Config must be a JSON object.")

    required_keys = [
        "organisation",
        "categories",
        "counters",
        "max_wait_minutes",
        "avg_service_minutes",
    ]
    for key in required_keys:
        if key not in config:
            raise ValueError("Missing config field: " + key)

    if type(config["organisation"]) is not str or config["organisation"].strip() == "":
        raise ValueError("Organisation name cannot be empty.")

    max_priority = _validate_categories(config["categories"])
    _validate_counters(config["counters"])

    if not _is_positive_number(config["max_wait_minutes"]):
        raise ValueError("max_wait_minutes must be a positive number.")
    if not _is_positive_number(config["avg_service_minutes"]):
        raise ValueError("avg_service_minutes must be a positive number.")

    return max_priority


def load_config(path):
    with open(path, "r", encoding="utf-8") as file:
        config = json.load(file)
    validate_config(config)
    return config


class QueueSystem:
    # Holds all queues, counters, customer lookup, and missed-visitor stack.
    def __init__(self, config):
        max_priority = validate_config(config)

        self.organisation = config["organisation"].strip()
        self.max_priority = max_priority
        self.max_wait_minutes = config["max_wait_minutes"]
        self.max_wait_seconds = self.max_wait_minutes * 60
        self.avg_service_minutes = config["avg_service_minutes"]

        # Store categories in a fixed-size array of (name, priority) pairs.
        raw_categories = config["categories"]
        self.categories = [None] * len(raw_categories)
        cat_index = 0
        for name in raw_categories:
            self.categories[cat_index] = (name.strip(), raw_categories[name])
            cat_index = cat_index + 1

        # Index = priority - 1 so priority 1 sits at queues[0].
        self.queues = [None] * self.max_priority
        i = 0
        while i < self.max_priority:
            self.queues[i] = LinkedQueue()
            i = i + 1

        raw_counters = config["counters"]
        self.counters = [None] * len(raw_counters)
        i = 0
        while i < len(raw_counters):
            entry = raw_counters[i]
            self.counters[i] = Counter(entry["id"], entry["active"])
            i = i + 1

        self.customers = HashTable()
        self.missed_stack = Stack()
        self.next_token = 101

    def _get_now(self, now):
        if now is None:
            return time.time()
        if type(now) is int or type(now) is float:
            return now
        raise ValueError("Time value must be a number of seconds.")

    def _find_priority(self, category_name):
        i = 0
        while i < len(self.categories):
            if self.categories[i][0] == category_name:
                return self.categories[i][1]
            i = i + 1
        return None

    def register(self, name, category, now=None):
        if type(name) is not str or name.strip() == "":
            raise ValueError("Customer name cannot be empty.")
        if type(category) is not str or category.strip() == "":
            raise ValueError("Category cannot be empty.")

        clean_name = name.strip()
        clean_category = category.strip()
        priority = self._find_priority(clean_category)
        if priority is None:
            raise ValueError("Unknown category: " + clean_category)

        current_time = self._get_now(now)
        token = self.next_token
        self.next_token = self.next_token + 1

        customer = Customer(token, clean_name, clean_category, priority, current_time)
        self.queues[priority - 1].enqueue(customer)
        self.customers.insert(token, customer)
        return customer
