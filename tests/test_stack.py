import unittest

from data_structures.stack import Stack


class TestStack(unittest.TestCase):
    def test_empty_stack(self):
        s = Stack()
        self.assertTrue(s.is_empty())
        self.assertIsNone(s.peek())
        self.assertIsNone(s.pop())
        self.assertEqual(s.to_array(), [])

    def test_lifo_order(self):
        s = Stack()
        s.push("T101")
        s.push("T102")
        s.push("T103")
        self.assertFalse(s.is_empty())
        self.assertEqual(s.peek(), "T103")
        self.assertEqual(s.to_array(), ["T103", "T102", "T101"])
        self.assertEqual(s.pop(), "T103")
        self.assertEqual(s.pop(), "T102")
        self.assertEqual(s.pop(), "T101")
        self.assertTrue(s.is_empty())
        self.assertIsNone(s.pop())

    def test_reuse_after_emptying(self):
        s = Stack()
        s.push("T101")
        self.assertEqual(s.pop(), "T101")
        s.push("T102")
        self.assertEqual(s.peek(), "T102")
        self.assertEqual(s.pop(), "T102")
        self.assertTrue(s.is_empty())

    def test_push_none_raises(self):
        s = Stack()
        with self.assertRaises(ValueError):
            s.push(None)


if __name__ == "__main__":
    unittest.main()
