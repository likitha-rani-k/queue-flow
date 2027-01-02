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
        s.push("GM-001")
        s.push("GM-002")
        s.push("GM-003")
        self.assertFalse(s.is_empty())
        self.assertEqual(s.peek(), "GM-003")
        self.assertEqual(s.to_array(), ["GM-003", "GM-002", "GM-001"])
        self.assertEqual(s.pop(), "GM-003")
        self.assertEqual(s.pop(), "GM-002")
        self.assertEqual(s.pop(), "GM-001")
        self.assertTrue(s.is_empty())
        self.assertIsNone(s.pop())

    def test_reuse_after_emptying(self):
        s = Stack()
        s.push("GM-001")
        self.assertEqual(s.pop(), "GM-001")
        s.push("GM-002")
        self.assertEqual(s.peek(), "GM-002")
        self.assertEqual(s.pop(), "GM-002")
        self.assertTrue(s.is_empty())

    def test_push_none_raises(self):
        s = Stack()
        with self.assertRaises(ValueError):
            s.push(None)


if __name__ == "__main__":
    unittest.main()
