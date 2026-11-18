from __future__ import annotations

import unittest
from unittest.mock import patch

from robot_napcat.api.client import SimpleCache


class SimpleCacheTests(unittest.TestCase):
    def test_get_moves_item_to_most_recent_position(self) -> None:
        cache = SimpleCache(max_size=2)
        cache.set(("a",), 1)
        cache.set(("b",), 2)

        self.assertEqual(cache.get(("a",)), 1)
        cache.set(("c",), 3)

        self.assertIsNone(cache.get(("b",)))
        self.assertEqual(cache.get(("a",)), 1)
        self.assertEqual(cache.get(("c",)), 3)

    def test_expired_item_is_removed(self) -> None:
        cache = SimpleCache(ttl=10)
        with patch("robot_napcat.api.client.time.time", return_value=100):
            cache.set(("a",), 1)
        with patch("robot_napcat.api.client.time.time", return_value=111):
            self.assertIsNone(cache.get(("a",)))
        self.assertNotIn(("a",), cache._items)

    def test_zero_ttl_is_respected(self) -> None:
        cache = SimpleCache(ttl=10)
        with patch("robot_napcat.api.client.time.time", return_value=100):
            cache.set(("a",), 1, ttl=0)
        with patch("robot_napcat.api.client.time.time", return_value=101):
            self.assertIsNone(cache.get(("a",)))

    def test_invalidate_prefix_removes_matching_entries(self) -> None:
        cache = SimpleCache()
        cache.set(("group", "1"), 1)
        cache.set(("group", "2"), 2)
        cache.set(("user", "1"), 3)

        cache.invalidate_prefix("group")

        self.assertIsNone(cache.get(("group", "1")))
        self.assertIsNone(cache.get(("group", "2")))
        self.assertEqual(cache.get(("user", "1")), 3)


if __name__ == "__main__":
    unittest.main()
