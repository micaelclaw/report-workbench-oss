import tempfile
import unittest
from datetime import date
from pathlib import Path

from report_workbench.drafting import FakeDraftingAdapter, draft_review_packet, get_drafting_adapter
from report_workbench.models import ProgramRow


class DraftingTest(unittest.TestCase):
    def test_draft_packet_uses_deterministic_evidence_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            regs = Path(tmp)
            (regs / "regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제27조(품위 유지) 자료은 품위를 유지하여야 한다.\n",
                encoding="utf-8",
            )
            transcript = Path(tmp) / "transcript.txt"
            transcript.write_text("[180s -> 181s] 살인은 두 번째가 쉽다는 발언이 나옴\n", encoding="utf-8")

            packet = draft_review_packet(
                run_id="20260528-20260603",
                program=_program(),
                transcript_path=transcript,
                regulations_dir=regs,
            )

        self.assertEqual(packet.evidence[0]["report_time_range"], "<06:53~06:55>")
        self.assertEqual(packet.evidence[0]["source_time_range"], "<03:00~03:01>")
        self.assertIn('<03:00~03:01> "살인은 두 번째가 쉽다는 발언이 나옴"', packet.sections.problem_content[0])
        self.assertEqual(packet.candidates[0]["status"], "final_problem")
        self.assertEqual(packet.draft_adapter["name"], "local")
        self.assertTrue(packet.qa["passed"])

    def test_no_issue_transcript_still_produces_review_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            regs = Path(tmp)
            (regs / "regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제9조(공정성) 자료은 진실을 왜곡하지 아니하여야 한다.\n",
                encoding="utf-8",
            )
            transcript = Path(tmp) / "transcript.txt"
            transcript.write_text("[0s -> 5s] 진행자가 오프닝을 진행함\n", encoding="utf-8")

            packet = draft_review_packet(
                run_id="20260528-20260603",
                program=_program(),
                transcript_path=transcript,
                regulations_dir=regs,
            )

        self.assertEqual(packet.candidates[0]["status"], "rejected_or_no_issue")
        self.assertIn("특이사항이 확인되지 않았음을 기록함", packet.sections.problem_content[0])

    def test_fake_adapter_replaces_section_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            regs = Path(tmp)
            (regs / "regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제27조(품위 유지) 자료은 품위를 유지하여야 한다.\n",
                encoding="utf-8",
            )
            transcript = Path(tmp) / "transcript.txt"
            transcript.write_text("[180s -> 181s] 살인은 두 번째가 쉽다는 발언이 나옴\n", encoding="utf-8")

            packet = draft_review_packet(
                run_id="20260528-20260603",
                program=_program(),
                transcript_path=transcript,
                regulations_dir=regs,
                adapter=FakeDraftingAdapter(),
            )

        self.assertEqual(packet.draft_adapter["name"], "fake")
        self.assertIn("fake adapter", packet.sections.source_content[0])
        self.assertTrue(packet.qa["passed"])

    def test_unknown_adapter_fails(self):
        with self.assertRaisesRegex(ValueError, "unsupported drafting adapter"):
            get_drafting_adapter("missing")


def _program():
    return ProgramRow(
        source_date=date(2026, 5, 28),
        source_time="06:50~07:50",
        duration_minutes=60,
        daily_cumulative_minutes=60,
        source_detail="본방",
        channel="ReviewDesk",
        program_title="테스트 프로그램(1회)",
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
