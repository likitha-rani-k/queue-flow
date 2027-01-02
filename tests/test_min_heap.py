import unittest

from data_structures.min_heap import MinHeap


class TestMinHeap(unittest.TestCase):
    def test_invalid_capacity_and_inputs(self):
        with self.assertRaises(ValueError):
            MinHeap(0)
        heap = MinHeap()
        with self.assertRaises(ValueError):
            heap.push("bad", "D1")
        with self.assertRaises(ValueError):
            heap.push(10, None)

    def test_empty_heap(self):
        heap = MinHeap()
        self.assertTrue(heap.is_empty())
        self.assertEqual(heap.size(), 0)
        self.assertIsNone(heap.peek())
        self.assertIsNone(heap.pop())
        self.assertEqual(heap.to_array(), [])

    def test_min_order_and_growth(self):
        heap = MinHeap(2)
        heap.push(30, "D3")
        heap.push(10, "D1")
        heap.push(25, "D4")
        heap.push(15, "D2")
        heap.push(5, "D5")

        self.assertEqual(heap.size(), 5)
        self.assertEqual(heap.peek(), (5, "D5"))
        self.assertEqual(heap.pop(), (5, "D5"))
        self.assertEqual(heap.pop(), (10, "D1"))
        self.assertEqual(heap.pop(), (15, "D2"))
        self.assertEqual(heap.pop(), (25, "D4"))
        self.assertEqual(heap.pop(), (30, "D3"))
        self.assertTrue(heap.is_empty())

    def test_tie_breaking_keeps_insertion_order(self):
        heap = MinHeap()
        heap.push(100, {"id": "D1"})
        heap.push(100, {"id": "D2"})
        heap.push(100, {"id": "D3"})
        self.assertEqual(heap.pop()[1]["id"], "D1")
        self.assertEqual(heap.pop()[1]["id"], "D2")
        self.assertEqual(heap.pop()[1]["id"], "D3")


if __name__ == "__main__":
    unittest.main()
