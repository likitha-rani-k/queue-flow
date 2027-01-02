import unittest

from data_structures.doubly_linked_queue import DoublyLinkedQueue


class TestDoublyLinkedQueue(unittest.TestCase):
    def test_empty_queue(self):
        q = DoublyLinkedQueue()
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)
        self.assertIsNone(q.peek())
        self.assertIsNone(q.pop_front())
        self.assertEqual(q.to_array(), [])

    def test_append_and_pop_fifo(self):
        q = DoublyLinkedQueue()
        q.append("GM-001")
        q.append("GM-002")
        q.append("GM-003")
        self.assertEqual(q.size(), 3)
        self.assertEqual(q.peek(), "GM-001")
        self.assertEqual(q.to_array(), ["GM-001", "GM-002", "GM-003"])
        self.assertEqual(q.pop_front(), "GM-001")
        self.assertEqual(q.pop_front(), "GM-002")
        self.assertEqual(q.pop_front(), "GM-003")
        self.assertTrue(q.is_empty())
        self.assertIsNone(q.front)
        self.assertIsNone(q.rear)

    def test_prepend_for_hand_back(self):
        q = DoublyLinkedQueue()
        q.append("GM-002")
        q.prepend("GM-001")
        self.assertEqual(q.to_array(), ["GM-001", "GM-002"])
        self.assertEqual(q.front.value, "GM-001")
        self.assertIsNone(q.front.prev)
        self.assertEqual(q.rear.value, "GM-002")
        self.assertEqual(q.rear.prev.value, "GM-001")

    def test_prepend_on_empty(self):
        q = DoublyLinkedQueue()
        node = q.prepend("GM-001")
        self.assertEqual(q.front, node)
        self.assertEqual(q.rear, node)
        self.assertEqual(q.size(), 1)

    def test_remove_middle_front_rear_and_only(self):
        q = DoublyLinkedQueue()
        n1 = q.append("GM-001")
        n2 = q.append("GM-002")
        n3 = q.append("GM-003")

        # Remove middle node in O(1).
        self.assertEqual(q.remove(n2), "GM-002")
        self.assertEqual(q.to_array(), ["GM-001", "GM-003"])
        self.assertEqual(q.size(), 2)
        self.assertEqual(n1.next, n3)
        self.assertEqual(n3.prev, n1)

        # Remove front node.
        self.assertEqual(q.remove(n1), "GM-001")
        self.assertEqual(q.front, n3)
        self.assertIsNone(n3.prev)

        # Remove last remaining node.
        self.assertEqual(q.remove(n3), "GM-003")
        self.assertTrue(q.is_empty())
        self.assertIsNone(q.front)
        self.assertIsNone(q.rear)

        # Remove rear from a multi-item queue.
        a = q.append("PD-001")
        b = q.append("PD-002")
        self.assertEqual(q.remove(b), "PD-002")
        self.assertEqual(q.rear, a)
        self.assertIsNone(a.next)

    def test_invalid_operations_raise(self):
        q1 = DoublyLinkedQueue()
        q2 = DoublyLinkedQueue()
        n1 = q1.append("GM-001")

        with self.assertRaises(ValueError):
            q1.append(None)
        with self.assertRaises(ValueError):
            q1.prepend(None)
        with self.assertRaises(ValueError):
            q1.remove(None)
        with self.assertRaises(ValueError):
            q2.remove(n1)

        q1.remove(n1)
        with self.assertRaises(ValueError):
            q1.remove(n1)


if __name__ == "__main__":
    unittest.main()
