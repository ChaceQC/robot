from __future__ import annotations

import unittest
from unittest.mock import patch

from robot_core.events import services
from robot_core.events.services import MessageEventReporter


class StageTimingThresholdTests(unittest.TestCase):
    def test_message_stages_are_skipped_at_or_below_half_millisecond(self) -> None:
        reporter = MessageEventReporter()

        with patch.object(services.bot_log, "debug") as debug:
            reporter.report_stage_durations({}, 0.0005)

        debug.assert_not_called()

    def test_message_stages_are_reported_above_half_millisecond(self) -> None:
        reporter = MessageEventReporter()

        with patch.object(services.bot_log, "debug") as debug:
            reporter.report_stage_durations({}, 0.000501)

        debug.assert_called_once()


if __name__ == "__main__":
    unittest.main()
