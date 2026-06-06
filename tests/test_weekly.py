import unittest
from datetime import date

from report_workbench.config import ConfigurationError
from report_workbench.weekly import parse_date, week_range_for, week_range_from_run_id


class WeeklyTest(unittest.TestCase):
    def test_target_thursday_week(self):
        week = week_range_for("2026-05-28")

        self.assertEqual(week.start, date(2026, 5, 28))
        self.assertEqual(week.end, date(2026, 6, 3))
        self.assertEqual(week.run_id, "20260528-20260603")

    def test_wednesday_stays_in_current_week(self):
        self.assertEqual(week_range_for("2026-06-03").run_id, "20260528-20260603")

    def test_next_thursday_starts_next_week(self):
        self.assertEqual(week_range_for("2026-06-04").run_id, "20260604-20260610")

    def test_parse_date_accepts_compact_and_dash_formats(self):
        self.assertEqual(parse_date("20260528"), date(2026, 5, 28))
        self.assertEqual(parse_date("2026-05-28"), date(2026, 5, 28))

    def test_run_id_must_start_on_thursday(self):
        with self.assertRaisesRegex(ConfigurationError, "Thursday"):
            week_range_from_run_id("20260529-20260604")


if __name__ == "__main__":
    unittest.main()

