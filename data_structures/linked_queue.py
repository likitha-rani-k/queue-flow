from data_structures.node import Node


class LinkedQueue:
    # FIFO queue using linked nodes so enqueue and dequeue stay O(1).
    def __init__(self):
        self.front = None
        self.rear = None
        self.count = 0

    def enqueue(self, value):
        if value is None:
            raise ValueError("Cannot enqueue None into the queue.")
        new_node = Node(value)
        if self.rear is None:
            self.front = new_node
            self.rear = new_node
        else:
            self.rear.next = new_node
            self.rear = new_node
        self.count = self.count + 1

    def dequeue(self):
        if self.front is None:
            return None
        value = self.front.value
        self.front = self.front.next
        # Clear rear when the last node leaves so the next enqueue starts cleanly.
        if self.front is None:
            self.rear = None
        self.count = self.count - 1
        return value

    def peek(self):
        if self.front is None:
            return None
        return self.front.value

    def is_empty(self):
        return self.front is None

    def size(self):
        return self.count

    def to_array(self):
        # Returns values from front to rear in a fixed-size array for display.
        items = [None] * self.count
        current = self.front
        index = 0
        while current is not None:
            items[index] = current.value
            current = current.next
            index = index + 1
        return items
