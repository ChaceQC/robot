from __future__ import annotations

import unittest
from types import SimpleNamespace

from robot_core.events.pipeline import MessageEventPipeline
from robot_core.events.services import EventGuardDecision


class FakeParser:
    def parse(self, raw_json: str):
        return SimpleNamespace(raw_json=raw_json)


class FakeReplyResolver:
    def remember(self, msg) -> None:
        msg.reply_remembered = True


class FakeDisplayNames:
    def enrich(self, msg) -> None:
        msg.names_enriched = True


class FakeGuard:
    def decide(self, msg) -> EventGuardDecision:
        return EventGuardDecision.accept()


class FakeCommandExecutor:
    def execute(self, msg) -> None:
        msg.command_executed = True


class RecordingReporter:
    def __init__(self) -> None:
        self.stages: dict[str, float] | None = None
        self.total = 0.0
        self.duration = 0.0

    def report_raw(self, raw_json: str) -> None:
        return None

    def report_message(self, msg) -> None:
        return None

    def report_rejected(self, msg, decision) -> None:
        return None

    def report_failure(self, exc, raw_json: str) -> None:
        raise AssertionError(f"unexpected failure: {exc}")

    def report_stage_durations(self, stages: dict[str, float], total: float) -> None:
        self.stages = dict(stages)
        self.total = total

    def report_duration(self, seconds: float) -> None:
        self.duration = seconds


class MessageEventPipelineTimingTests(unittest.TestCase):
    def test_reports_each_pipeline_stage(self) -> None:
        reporter = RecordingReporter()
        pipeline = MessageEventPipeline(
            display_names=FakeDisplayNames(),
            command_executor=FakeCommandExecutor(),
            parser=FakeParser(),
            guard=FakeGuard(),
            reporter=reporter,
            reply_resolver=FakeReplyResolver(),
        )

        result = pipeline.process("{}")

        self.assertEqual(result, "accepted")
        self.assertEqual(
            set(reporter.stages or {}),
            {"queue", "raw", "parse", "reply", "names", "guard", "report", "command"},
        )
        self.assertEqual((reporter.stages or {}).get("queue"), 0.0)
        self.assertGreaterEqual(reporter.total, sum((reporter.stages or {}).values()))
        self.assertEqual(reporter.duration, reporter.total)


if __name__ == "__main__":
    unittest.main()
