import tempfile
import unittest
from datetime import date
from pathlib import Path

from report_workbench.drafting import FakeDraftingAdapter
from report_workbench.models import ProgramRow, WeeklyRun
from report_workbench.review import draft_weekly_review_packets, match_canonical_transcript


class ReviewTest(unittest.TestCase):
    def test_canonical_transcript_matches_program_by_date_and_episode(self):
        program = _program("Daily Review 5(1642회)", date(2026, 6, 1))
        path = Path("transcript_20260601_reviewdesk_daily-review-5_ep1642.txt")

        self.assertTrue(match_canonical_transcript(path, program))

    def test_canonical_transcript_uses_part_suffix_for_same_episode(self):
        path = Path("transcript_20260530_reviewdesk_case-review-part-1_ep0198.txt")

        self.assertTrue(match_canonical_transcript(path, _program("Case Review Part 1(198회)", date(2026, 5, 30))))
        self.assertFalse(match_canonical_transcript(path, _program("Case Review Part 2(198회)", date(2026, 5, 30))))

    def test_weekly_review_packet_uses_matched_source_transcripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            regs = root / "regs"
            transcripts = root / "transcripts"
            regs.mkdir()
            transcripts.mkdir()
            (regs / "regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제27조(품위 유지) 자료은 품위를 유지하여야 한다.\n",
                encoding="utf-8",
            )
            (transcripts / "transcript_20260601_reviewdesk_daily-review-5_ep1642.txt").write_text(
                "[180s -> 181s] 살인은 두 번째가 쉽다는 발언이 나옴\n",
                encoding="utf-8",
            )

            result = draft_weekly_review_packets(
                WeeklyRun(
                    run_id="20260528-20260603",
                    start_date=date(2026, 5, 28),
                    end_date=date(2026, 6, 3),
                    programs=[_program("Daily Review 5(1642회)", date(2026, 6, 1))],
                ),
                transcripts,
                regs,
                adapter=FakeDraftingAdapter(),
            )

        self.assertEqual(result["summary"]["packets"], 1)
        self.assertEqual(result["summary"]["drafting_adapter"], "fake")
        self.assertEqual(result["packets"][0]["candidates"][0]["status"], "final_problem")


def _program(title, source_date):
    return ProgramRow(
        source_date=source_date,
        source_time="06:50~07:50",
        duration_minutes=60,
        daily_cumulative_minutes=60,
        source_detail="본방",
        channel="ReviewDesk",
        program_title=title,
        program_type="교양",
        planner="-",
        director="-",
        cast="진행자",
        writer="-",
        producer="-",
        rating="전체관람가",
        overview="프로그램 개요",
        source_row=2,
    )


if __name__ == "__main__":
    unittest.main()
