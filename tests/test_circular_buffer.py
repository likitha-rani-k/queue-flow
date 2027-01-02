import unittest

from data_structures.circular_buffer import CircularBuffer


class TestCircularBuffer(unittest.TestCase):
    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            CircularBuffer(0)
        buf = CircularBuffer(3)
        with self.assertRaises(ValueError):
            buf.add(0)
        with self.assertRaises(ValueError):
            buf.add(-4)
        with self.assertRaises(ValueError):
            buf.add("six")

    def test_empty_buffer(self):
        buf = CircularBuffer(10)
        self.assertTrue(buf.is_empty())
        self.assertFalse(buf.is_full())
        self.assertEqual(buf.size(), 0)
        self.assertIsNone(buf.average())
        self.assertEqual(buf.to_array(), [])

    def test_wrap_around_keeps_last_ten(self):
        buf = CircularBuffer(10)
        i = 1
        while i <= 12:
            buf.add(i)
            i = i + 1
        # Values 1 and 2 were overwritten by 11 and 12.
        self.assertTrue(buf.is_full())
        self.assertEqual(buf.size(), 10)
        self.assertEqual(buf.to_array(), [3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
        self.assertAlmostEqual(buf.average(), 7.5)

    def test_partial_average(self):
        buf = CircularBuffer(5)
        buf.add(6)
        buf.add(8)
        buf.add(10)
        self.assertEqual(buf.size(), 3)
        self.assertFalse(buf.is_full())
        self.assertAlmostEqual(buf.average(), 8.0)
        self.assertEqual(buf.to_array(), [6, 8, 10])


if __name__ == "__main__":
    unittest.main()
