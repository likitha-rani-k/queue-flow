class MinHeap:
    # Binary min-heap storing (priority_value, item) pairs for earliest-doctor lookup.
    def __init__(self, initial_capacity=8):
        if type(initial_capacity) is not int or initial_capacity <= 0:
            raise ValueError("MinHeap capacity must be a positive integer.")
        self.items = [None] * initial_capacity
        self.capacity = initial_capacity
        self.count = 0
        # Monotonic tie-breaker keeps equal priorities in insertion order without comparing items.
        self.sequence = 0

    def _grow(self):
        new_capacity = self.capacity * 2
        new_items = [None] * new_capacity
        i = 0
        while i < self.count:
            new_items[i] = self.items[i]
            i = i + 1
        self.items = new_items
        self.capacity = new_capacity

    def _is_smaller(self, index_a, index_b):
        entry_a = self.items[index_a]
        entry_b = self.items[index_b]
        if entry_a[0] != entry_b[0]:
            return entry_a[0] < entry_b[0]
        return entry_a[1] < entry_b[1]

    def _swap(self, index_a, index_b):
        temp = self.items[index_a]
        self.items[index_a] = self.items[index_b]
        self.items[index_b] = temp

    def _sift_up(self, index):
        while index > 0:
            parent = (index - 1) // 2
            if self._is_smaller(index, parent):
                self._swap(index, parent)
                index = parent
            else:
                break

    def _sift_down(self, index):
        while True:
            left = 2 * index + 1
            right = 2 * index + 2
            smallest = index

            if left < self.count and self._is_smaller(left, smallest):
                smallest = left
            if right < self.count and self._is_smaller(right, smallest):
                smallest = right

            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest

    def push(self, priority_value, item):
        if type(priority_value) is not int and type(priority_value) is not float:
            raise ValueError("Heap priority value must be a number.")
        if item is None:
            raise ValueError("Cannot push None into MinHeap.")

        if self.count == self.capacity:
            self._grow()

        self.items[self.count] = (priority_value, self.sequence, item)
        self.sequence = self.sequence + 1
        self._sift_up(self.count)
        self.count = self.count + 1

    def pop(self):
        if self.count == 0:
            return None
        top = self.items[0]
        last_index = self.count - 1
        self.items[0] = self.items[last_index]
        self.items[last_index] = None
        self.count = last_index

        if self.count > 0:
            self._sift_down(0)
        return (top[0], top[2])

    def peek(self):
        if self.count == 0:
            return None
        top = self.items[0]
        return (top[0], top[2])

    def is_empty(self):
        return self.count == 0

    def size(self):
        return self.count

    def to_array(self):
        # Returns the current heap array entries as (priority_value, item) pairs.
        result = [None] * self.count
        i = 0
        while i < self.count:
            entry = self.items[i]
            result[i] = (entry[0], entry[2])
            i = i + 1
        return result
