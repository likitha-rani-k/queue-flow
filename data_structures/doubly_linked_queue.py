from data_structures.node import DoublyNode


class DoublyLinkedQueue:
    # Doubly linked queue with O(1) append, prepend, peek, pop_front, and remove(node).
    def __init__(self):
        self.front = None
        self.rear = None
        self.count = 0

    def append(self, value):
        if value is None:
            raise ValueError("Cannot append None into the queue.")
        new_node = DoublyNode(value)
        new_node.owner = self

        if self.rear is None:
            self.front = new_node
            self.rear = new_node
        else:
            new_node.prev = self.rear
            self.rear.next = new_node
            self.rear = new_node

        self.count = self.count + 1
        # Returning the node lets the HashTable store it for O(1) removal later.
        return new_node

    def prepend(self, value):
        # Used when a doctor hands a current patient back to the front of their queue.
        if value is None:
            raise ValueError("Cannot prepend None into the queue.")
        new_node = DoublyNode(value)
        new_node.owner = self

        if self.front is None:
            self.front = new_node
            self.rear = new_node
        else:
            new_node.next = self.front
            self.front.prev = new_node
            self.front = new_node

        self.count = self.count + 1
        return new_node

    def peek(self):
        if self.front is None:
            return None
        return self.front.value

    def pop_front(self):
        if self.front is None:
            return None
        node = self.front
        value = node.value
        self.front = node.next

        if self.front is None:
            # Clear rear when the last node leaves so the next append resets both ends.
            self.rear = None
        else:
            self.front.prev = None

        node.prev = None
        node.next = None
        node.owner = None
        self.count = self.count - 1
        return value

    def remove(self, node):
        # Unlinks a known node in O(1) without scanning the queue.
        if node is None:
            raise ValueError("Cannot remove None from the queue.")
        if node.owner is not self:
            raise ValueError("Node does not belong to this queue.")

        if node.prev is None:
            self.front = node.next
        else:
            node.prev.next = node.next

        if node.next is None:
            self.rear = node.prev
        else:
            node.next.prev = node.prev

        node.prev = None
        node.next = None
        node.owner = None
        self.count = self.count - 1
        return node.value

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
