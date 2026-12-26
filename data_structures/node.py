class Node:
    # Single link shared by LinkedQueue, HashTable chains, and Stack.
    def __init__(self, value):
        self.value = value
        self.next = None
