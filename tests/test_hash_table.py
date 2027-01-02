import unittest

from data_structures.hash_table import HashTable


class TestHashTable(unittest.TestCase):
    def test_invalid_capacity_raises(self):
        with self.assertRaises(ValueError):
            HashTable(0)
        with self.assertRaises(ValueError):
            HashTable(-5)

    def test_invalid_key_and_value_raise(self):
        table = HashTable()
        with self.assertRaises(ValueError):
            table.insert("", "Alice")
        with self.assertRaises(ValueError):
            table.insert(101, "Alice")
        with self.assertRaises(ValueError):
            table.insert("GM-001", None)
        with self.assertRaises(ValueError):
            table.search("")
        with self.assertRaises(ValueError):
            table.delete(123)
        with self.assertRaises(ValueError):
            table.update("GM-001", None)

    def test_insert_search_update_and_contains(self):
        table = HashTable()
        table.insert("GM-001", "Alice")
        table.insert("PD-001", "Bob")
        self.assertTrue(table.contains("GM-001"))
        self.assertFalse(table.contains("OR-001"))
        self.assertEqual(table.search("GM-001"), "Alice")
        self.assertEqual(table.search("PD-001"), "Bob")
        self.assertIsNone(table.search("MISSING"))

        self.assertTrue(table.update("GM-001", "Alice Updated"))
        self.assertFalse(table.update("MISSING", "Nobody"))
        self.assertEqual(table.search("GM-001"), "Alice Updated")

    def test_duplicate_key_rejected(self):
        table = HashTable()
        table.insert("GM-001", "Alice")
        with self.assertRaises(ValueError):
            table.insert("GM-001", "Other Alice")
        self.assertEqual(table.size(), 1)
        self.assertEqual(table.search("GM-001"), "Alice")

    def test_collision_and_delete_first_middle_last(self):
        # Capacity 1 ensures all keys collide into bucket 0 when we stop resize by testing delete directly.
        # Better: find three distinct string keys that share the same bucket with capacity 11.
        table = HashTable(11)
        colliding = []
        num = 1
        while len(colliding) < 3:
            key = "K" + str(num)
            if table._bucket_index(key) == 0:
                colliding.append(key)
            num = num + 1

        table.insert(colliding[0], "First")
        table.insert(colliding[1], "Middle")
        table.insert(colliding[2], "Last")
        self.assertEqual(
            table.bucket_items(0),
            [(colliding[0], "First"), (colliding[1], "Middle"), (colliding[2], "Last")],
        )

        # Delete middle node.
        self.assertTrue(table.delete(colliding[1]))
        self.assertIsNone(table.search(colliding[1]))
        self.assertEqual(
            table.bucket_items(0),
            [(colliding[0], "First"), (colliding[2], "Last")],
        )

        # Delete first node.
        self.assertTrue(table.delete(colliding[0]))
        self.assertEqual(table.bucket_items(0), [(colliding[2], "Last")])

        # Delete last node.
        self.assertTrue(table.delete(colliding[2]))
        self.assertEqual(table.bucket_items(0), [])
        self.assertFalse(table.delete(colliding[2]))
        self.assertEqual(table.size(), 0)

    def test_resize_when_load_factor_exceeds_075(self):
        table = HashTable(11)
        i = 1
        while i <= 8:
            table.insert("GM-" + str(i).zfill(3), "P" + str(i))
            i = i + 1
        # 8 / 11 = 0.727 <= 0.75, so no resize yet.
        self.assertEqual(table.capacity, 11)

        table.insert("GM-009", "P9")
        # 9 / 11 = 0.818 > 0.75, so table grows to the next prime >= 22 (which is 23).
        self.assertEqual(table.capacity, 23)
        self.assertLessEqual(table.load_factor(), 0.75)

        i = 1
        while i <= 9:
            self.assertEqual(table.search("GM-" + str(i).zfill(3)), "P" + str(i))
            i = i + 1
        self.assertEqual(len(table.keys_array()), 9)

    def test_bucket_items_invalid_index(self):
        table = HashTable(11)
        with self.assertRaises(ValueError):
            table.bucket_items(-1)
        with self.assertRaises(ValueError):
            table.bucket_items(11)


if __name__ == "__main__":
    unittest.main()
