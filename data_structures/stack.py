from data_structures.node import Node


class Stack:
    # LIFO stack using linked nodes so the most recently missed visitor is on top.
    def __init__(self):
        self.top = None
        self.count = 0

    def push(self, value):
        if value is None:
            raise ValueError("Cannot push None onto the stack.")
        new_node = Node(value)
        new_node.next = self.top
        self.top = new_node
        self.count = self.count + 1

    def pop(self):
        if self.top is None:
            return None
        value = self.top.value
        self.top = self.top.next
        self.count = self.count - 1
        return value

    def peek(self):
        if self.top is None:
            return None
        return self.top.value

    def is_empty(self):
        return self.top is None

    def to_array(self):
        # Returns values from top to bottom in a fixed-size array for display.
        items = [None] * self.count
        current = self.top
        index = 0
        while current is not None:
            items[index] = current.value
            current = current.next
            index = index + 1
        return items
