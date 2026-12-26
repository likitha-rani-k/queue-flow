from data_structures.node import Node


class HashTable:
    # Fixed-size hash table with separate chaining for fast token lookup.
    def __init__(self, size=11):
        if type(size) is not int or size <= 0:
            raise ValueError("Hash table size must be a positive integer.")
        self.size = size
        self.buckets = [None] * size

    def _bucket_index(self, key):
        if type(key) is not int or key < 0:
            raise ValueError("Token key must be a non-negative integer.")
        return key % self.size

    def insert(self, key, value):
        if value is None:
            raise ValueError("Cannot insert None as a hash table value.")
        index = self._bucket_index(key)
        head = self.buckets[index]
        new_node = Node((key, value))

        if head is None:
            self.buckets[index] = new_node
            return

        # Walk the chain to reject duplicate keys and keep arrival order in the bucket.
        current = head
        previous = None
        while current is not None:
            if current.value[0] == key:
                raise ValueError("Duplicate token key: " + str(key))
            previous = current
            current = current.next

        previous.next = new_node

    def search(self, key):
        index = self._bucket_index(key)
        current = self.buckets[index]
        while current is not None:
            if current.value[0] == key:
                return current.value[1]
            current = current.next
        return None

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
                return True
            previous = current
            current = current.next
        return False

    def bucket_items(self, index):
        # Returns (key, value) pairs in one bucket chain as a fixed-size array.
        if type(index) is not int or index < 0 or index >= self.size:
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
