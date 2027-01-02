class CircularBuffer:
    # Fixed-size ring buffer keeping the last N consultation durations per doctor.
    def __init__(self, capacity=10):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError("CircularBuffer capacity must be a positive integer.")
        self.capacity = capacity
        self.data = [None] * capacity
        # head points to the slot where the next value will be written.
        self.head = 0
        self.count = 0

    def add(self, value):
        if type(value) is not int and type(value) is not float:
            raise ValueError("Duration must be a number.")
        if value <= 0:
            raise ValueError("Duration must be greater than zero.")

        self.data[self.head] = value
        self.head = (self.head + 1) % self.capacity
        if self.count < self.capacity:
            self.count = self.count + 1

    def average(self):
        if self.count == 0:
            return None
        total = 0
        i = 0
        while i < self.count:
            total = total + self.data[i]
            i = i + 1
        return total / self.count

    def size(self):
        return self.count

    def is_empty(self):
        return self.count == 0

    def is_full(self):
        return self.count == self.capacity

    def to_array(self):
        # Returns values from oldest to newest so displays match chronological order.
        result = [None] * self.count
        if self.count == 0:
            return result

        if self.count < self.capacity:
            start = 0
        else:
            start = self.head

        i = 0
        while i < self.count:
            result[i] = self.data[(start + i) % self.capacity]
            i = i + 1
        return result
