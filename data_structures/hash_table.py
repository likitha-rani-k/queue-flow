from data_structures.node import Node

LOAD_FACTOR_LIMIT = 0.75
HASH_BASE = 31


def _is_prime(number):
    if number < 2:
        return False
    if number == 2:
        return True
    if number % 2 == 0:
        return False
    divisor = 3
    while divisor * divisor <= number:
        if number % divisor == 0:
            return False
        divisor = divisor + 2
    return True


def _next_prime(minimum):
    candidate = minimum
    while not _is_prime(candidate):
        candidate = candidate + 1
    return candidate


class HashTable:
    # Separate-chaining hash table with string keys, polynomial hash, and auto-resize.
    def __init__(self, initial_capacity=11):
        if type(initial_capacity) is not int or initial_capacity <= 0:
            raise ValueError("Hash table capacity must be a positive integer.")
        self.capacity = initial_capacity
        self.buckets = [None] * initial_capacity
        self.count = 0

    def _validate_key(self, key):
        if type(key) is not str or key == "":
            raise ValueError("Hash table key must be a non-empty string.")

    def _hash_with_capacity(self, key, capacity):
        # Rolling polynomial hash avoids Python's built-in hash() and spreads similar tokens.
        total = 0
        i = 0
        while i < len(key):
            total = (total * HASH_BASE + ord(key[i])) % capacity
            i = i + 1
        return total

    def _bucket_index(self, key):
        self._validate_key(key)
        return self._hash_with_capacity(key, self.capacity)

    def load_factor(self):
        return self.count / self.capacity

    def size(self):
        return self.count

    def _resize(self):
        # Grow to a prime >= double the current capacity to keep bucket chains short.
        new_capacity = _next_prime(self.capacity * 2)
        new_buckets = [None] * new_capacity

        i = 0
        while i < self.capacity:
            current = self.buckets[i]
            while current is not None:
                next_node = current.next
                key = current.value[0]
                new_index = self._hash_with_capacity(key, new_capacity)
                # Re-link existing Node objects at the head of their new bucket in O(1).
                current.next = new_buckets[new_index]
                new_buckets[new_index] = current
                current = next_node
            i = i + 1

        self.buckets = new_buckets
        self.capacity = new_capacity

    def insert(self, key, value):
        if value is None:
            raise ValueError("Cannot insert None as a hash table value.")
        index = self._bucket_index(key)
        head = self.buckets[index]
        new_node = Node((key, value))

        if head is None:
            self.buckets[index] = new_node
        else:
            current = head
            previous = None
            while current is not None:
                if current.value[0] == key:
                    raise ValueError("Duplicate hash table key: " + key)
                previous = current
                current = current.next
            previous.next = new_node

        self.count = self.count + 1
        # Keep average chain length small by resizing once load factor exceeds 0.75.
        if self.load_factor() > LOAD_FACTOR_LIMIT:
            self._resize()

    def search(self, key):
        index = self._bucket_index(key)
        current = self.buckets[index]
        while current is not None:
            if current.value[0] == key:
                return current.value[1]
            current = current.next
        return None

    def contains(self, key):
        return self.search(key) is not None

    def update(self, key, value):
        if value is None:
            raise ValueError("Cannot store None as a hash table value.")
        index = self._bucket_index(key)
        current = self.buckets[index]
        while current is not None:
            if current.value[0] == key:
                current.value = (key, value)
                return True
            current = current.next
        return False

    def delete(self, key):
        index = self._bucket_index(key)
        current = self.buckets[index]
        previous = None
        while current is not None:
            if current.value[0] == key:
                if previous is None:
                    self.buckets[index] = current.next
                else:
                    previous.next = current.next
                self.count = self.count - 1
                return True
            previous = current
            current = current.next
        return False

    def bucket_items(self, index):
        # Returns (key, value) pairs in one bucket chain as a fixed-size array.
        if type(index) is not int or index < 0 or index >= self.capacity:
            raise ValueError("Bucket index out of range.")
        length = 0
        current = self.buckets[index]
        while current is not None:
            length = length + 1
            current = current.next

        items = [None] * length
        position = 0
        current = self.buckets[index]
        while current is not None:
            items[position] = current.value
            position = position + 1
            current = current.next
        return items

    def keys_array(self):
        # Returns all keys currently stored in a fixed-size array without using dict/list.append.
        keys = [None] * self.count
        position = 0
        i = 0
        while i < self.capacity:
            current = self.buckets[i]
            while current is not None:
                keys[position] = current.value[0]
                position = position + 1
                current = current.next
            i = i + 1
        return keys
