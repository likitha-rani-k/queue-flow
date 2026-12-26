import unittest

from data_structures.hash_table import HashTable


class TestHashTable(unittest.TestCase):
    def test_invalid_size_raises(self):
        with self.assertRaises(ValueError):
            HashTable(0)
        with self.assertRaises(ValueError):
            HashTable(-5)

    def test_invalid_key_raises(self):
        table = HashTable()
        with self.assertRaises(ValueError):
            table.insert("T101", "Alice")
        with self.assertRaises(ValueError):
            table.insert(-1, "Alice")
        with self.assertRaises(ValueError):
            table.insert(True, "Alice")
        with self.assertRaises(ValueError):
            table.search("T101")
        with self.assertRaises(ValueError):
            table.delete(-3)

    def test_insert_none_value_raises(self):
        table = HashTable()
        with self.assertRaises(ValueError):
            table.insert(101, None)

    def test_insert_and_search(self):
        table = HashTable()
        table.insert(101, "Alice")
        table.insert(102, "Bob")
        self.assertEqual(table.search(101), "Alice")
        self.assertEqual(table.search(102), "Bob")

    def test_missing_token_returns_none(self):
        table = HashTable()
        table.insert(101, "Alice")
        self.assertIsNone(table.search(999))
        self.assertFalse(table.delete(999))

    def test_duplicate_key_rejected(self):
        table = HashTable()
        table.insert(101, "Alice")
        with self.assertRaises(ValueError):
            table.insert(101, "Another Alice")
        self.assertEqual(table.search(101), "Alice")

    def test_collision_101_and_112(self):
        table = HashTable(11)
        table.insert(101, "Alice")
        table.insert(112, "Bob")
        # Both 101 and 112 map to bucket 2 because 101 % 11 == 112 % 11 == 2.
        self.assertEqual(table.search(101), "Alice")
        self.assertEqual(table.search(112), "Bob")
        self.assertEqual(table.bucket_items(2), [(101, "Alice"), (112, "Bob")])

    def test_delete_first_in_chain(self):
        table = HashTable(11)
        table.insert(101, "Alice")
        table.insert(112, "Bob")
        table.insert(123, "Cara")
        self.assertTrue(table.delete(101))
        self.assertIsNone(table.search(101))
        self.assertEqual(table.search(112), "Bob")
        self.assertEqual(table.search(123), "Cara")
        self.assertEqual(table.bucket_items(2), [(112, "Bob"), (123, "Cara")])

    def test_delete_middle_in_chain(self):
        table = HashTable(11)
        table.insert(101, "Alice")
        table.insert(112, "Bob")
        table.insert(123, "Cara")
        self.assertTrue(table.delete(112))
        self.assertIsNone(table.search(112))
        self.assertEqual(table.search(101), "Alice")
        self.assertEqual(table.search(123), "Cara")
        self.assertEqual(table.bucket_items(2), [(101, "Alice"), (123, "Cara")])

    def test_bucket_items_invalid_index(self):
        table = HashTable(11)
        with self.assertRaises(ValueError):
            table.bucket_items(-1)
        with self.assertRaises(ValueError):
            table.bucket_items(11)


if __name__ == "__main__":
    unittest.main()
