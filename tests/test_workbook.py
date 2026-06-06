import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from report_workbench.config import ConfigurationError
from report_workbench.weekly import week_range_for
from report_workbench.workbook import load_program_rows, load_weekly_run


HEADERS = [
    "자료날짜",
    "자료시간",
    "소요시간",
    "일일누적",
    "자료상세",
    "자료사명",
    "프로그램명",
    "프로그램유형",
    "기획",
    "연출",
    "진행(출연)",
    "극본",
    "제작",
    "등급",
    "프로그램 개요",
]


class WorkbookTest(unittest.TestCase):
    def test_load_weekly_rows_from_source_workbook(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook_path = Path(tmp) / "source-info.xlsx"
            _write_workbook(workbook_path)

            run = load_weekly_run(workbook_path, "2026-05-28")

        self.assertEqual(run.run_id, "20260528-20260603")
        self.assertEqual(len(run.programs), 2)
        self.assertEqual(run.programs[0].program_title, "Sample Case(43회)")
        self.assertEqual(run.programs[1].channel, "ReviewDesk")
        self.assertEqual(run.to_manifest()["total_minutes"], 100)

    def test_missing_weekly_sheet_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook_path = Path(tmp) / "bad.xlsx"
            wb = Workbook()
            wb.active.title = "Other"
            wb.save(workbook_path)

            with self.assertRaisesRegex(ConfigurationError, "missing required sheet"):
                load_program_rows(workbook_path, week_range_for("2026-05-28"))

    def test_missing_required_column_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook_path = Path(tmp) / "bad.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.title = "주간자료일지"
            ws.append(["자료날짜"])
            wb.save(workbook_path)

            with self.assertRaisesRegex(ConfigurationError, "missing required workbook columns"):
                load_program_rows(workbook_path, week_range_for("2026-05-28"))

    def test_blank_first_header_is_treated_as_source_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            workbook_path = Path(tmp) / "source-info.xlsx"
            _write_workbook(workbook_path, headers=[""] + HEADERS[1:])

            run = load_weekly_run(workbook_path, "2026-05-28")

        self.assertEqual(run.run_id, "20260528-20260603")
        self.assertEqual(len(run.programs), 2)
        self.assertEqual(run.programs[0].source_date.isoformat(), "2026-05-28")


def _write_workbook(path, headers=HEADERS):
    wb = Workbook()
    ws = wb.active
    ws.title = "주간자료일지"
    ws.append(headers)
    ws.append(
        [
            20260528,
            "06:50~07:50",
            60,
            60,
            "본방",
            "SampleSourceB",
            "Sample Case(43회)",
            "샘플",
            "기획",
            "연출",
            "진행",
            "-",
            "제작",
            "전체관람가",
            "프로그램 개요",
        ]
    )
    ws.append(
        [
            20260601,
            "16:50~17:30",
            40,
            100,
            "본방",
            "ReviewDesk",
            "Daily Review 5(1642회)",
            "경제",
            "기획",
            "연출",
            "진행",
            "-",
            "제작",
            "전체관람가",
            "프로그램 개요",
        ]
    )
    ws.append(
        [
            20260604,
            "06:50~07:50",
            60,
            60,
            "본방",
            "SampleSourceB",
            "다음주 프로그램",
            "샘플",
            "기획",
            "연출",
            "진행",
            "-",
            "제작",
            "전체관람가",
            "프로그램 개요",
        ]
    )
    wb.save(path)


if __name__ == "__main__":
    unittest.main()
