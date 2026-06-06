import unittest
from datetime import date, time

from report_workbench.config import ConfigurationError
from report_workbench.timestamps import (
    parse_source_time_range,
    report_time_range,
    source_time_range_display,
)


class TimestampTest(unittest.TestCase):
    def test_issue_at_180_seconds_uses_context_range(self):
        evidence = report_time_range(
            source_date=date(2026, 5, 28),
            source_time="06:50~07:50",
            source_start_seconds=180,
            context_minutes=2,
        )

        self.assertEqual(evidence.display, "<06:53~06:55>")
        self.assertEqual(evidence.source_display, "<03:00~03:00>")
        self.assertEqual(evidence.source_start_seconds, 180)

    def test_source_time_range_uses_video_minute_second(self):
        self.assertEqual(source_time_range_display(250, 260), "<04:10~04:20>")
        self.assertEqual(source_time_range_display(3661, 3668), "<61:01~61:08>")

    def test_segment_end_can_extend_range(self):
        evidence = report_time_range(
            source_date=date(2026, 5, 28),
            source_time="06:50~07:50",
            source_start_seconds=180,
            source_end_seconds=380,
            context_minutes=2,
        )

        self.assertEqual(evidence.display, "<06:53~06:57>")

    def test_near_start_clamps_to_source_start(self):
        evidence = report_time_range(
            source_date=date(2026, 5, 28),
            source_time="06:50~07:50",
            source_start_seconds=5,
            context_minutes=2,
        )

        self.assertEqual(evidence.display, "<06:50~06:52>")

    def test_near_end_clamps_to_source_end(self):
        evidence = report_time_range(
            source_date=date(2026, 5, 28),
            source_time="06:50~06:55",
            source_start_seconds=290,
            duration_minutes=5,
            context_minutes=2,
        )

        self.assertEqual(evidence.display, "<06:54~06:55>")

    def test_parse_source_time_range(self):
        start, end = parse_source_time_range("06:50~07:50")

        self.assertEqual(start, time(6, 50))
        self.assertEqual(end, time(7, 50))

    def test_invalid_source_time_fails(self):
        with self.assertRaises(ConfigurationError):
            parse_source_time_range("bad")


if __name__ == "__main__":
    unittest.main()
