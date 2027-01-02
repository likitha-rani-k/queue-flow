class Node:
    # Single-link node shared by HashTable chains and Stack.
    def __init__(self, value):
        self.value = value
        self.next = None


class DoublyNode:
    # Two-link node for DoublyLinkedQueue so removing any middle node is O(1).
    def __init__(self, value):
        self.value = value
        self.prev = None
        self.next = None
        # Tracks which queue currently owns this node to prevent corrupting count.
        self.owner = None
