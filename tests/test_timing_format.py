from __future__ import annotations

import unittest

from robot_core.observability.timing import format_duration


class TimingFormatTests(unittest.TestCase):
    def test_values_below_ten_milliseconds_use_ms(self) -> None:
        self.assertEqual(format_duration(0), "0.000ms")
        self.assertEqual(format_duration(0.0004), "0.400ms")
        self.assertEqual(format_duration(0.001), "1.000ms")
        self.assertEqual(format_duration(0.009), "9.000ms")

    def test_values_at_or_above_ten_milliseconds_use_seconds(self) -> None:
        self.assertEqual(format_duration(0.01), "0.010s")
        self.assertEqual(format_duration(1.23456), "1.235s")

    def test_negative_values_are_clamped_to_zero(self) -> None:
        self.assertEqual(format_duration(-1), "0.000ms")


if __name__ == "__main__":
    unittest.main()
