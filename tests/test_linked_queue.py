import unittest

from data_structures.linked_queue import LinkedQueue


class TestLinkedQueue(unittest.TestCase):
    def test_empty_queue(self):
        q = LinkedQueue()
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)
        self.assertIsNone(q.peek())
        self.assertIsNone(q.dequeue())
        self.assertEqual(q.to_array(), [])

    def test_single_item(self):
        q = LinkedQueue()
        q.enqueue("T101")
        self.assertFalse(q.is_empty())
        self.assertEqual(q.size(), 1)
        self.assertEqual(q.peek(), "T101")
        self.assertEqual(q.dequeue(), "T101")
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)
        self.assertIsNone(q.front)
        self.assertIsNone(q.rear)

    def test_fifo_order(self):
        q = LinkedQueue()
        q.enqueue("T101")
        q.enqueue("T102")
        q.enqueue("T103")
        self.assertEqual(q.size(), 3)
        self.assertEqual(q.to_array(), ["T101", "T102", "T103"])
        self.assertEqual(q.dequeue(), "T101")
        self.assertEqual(q.dequeue(), "T102")
        self.assertEqual(q.dequeue(), "T103")
        self.assertIsNone(q.dequeue())

    def test_reuse_after_emptying(self):
        q = LinkedQueue()
        q.enqueue("T101")
        q.enqueue("T102")
        self.assertEqual(q.dequeue(), "T101")
        self.assertEqual(q.dequeue(), "T102")
        self.assertIsNone(q.front)
        self.assertIsNone(q.rear)

        q.enqueue("T103")
        q.enqueue("T104")
        self.assertEqual(q.size(), 2)
        self.assertEqual(q.peek(), "T103")
        self.assertEqual(q.dequeue(), "T103")
        self.assertEqual(q.dequeue(), "T104")
        self.assertTrue(q.is_empty())

    def test_enqueue_none_raises(self):
        q = LinkedQueue()
        with self.assertRaises(ValueError):
            q.enqueue(None)


if __name__ == "__main__":
    unittest.main()
