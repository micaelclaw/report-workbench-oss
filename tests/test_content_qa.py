import unittest
from pathlib import Path

from report_workbench.content_qa import validate_review_packet
from report_workbench.drafting import DraftSection, ReviewPacket


class ContentQaTest(unittest.TestCase):
    def test_rejects_invented_timestamp(self):
        packet = _packet(problem_lines=["<07:10~07:12> 근거 없는 시간이 들어감"])

        report = validate_review_packet(packet)

        self.assertFalse(report.passed)
        self.assertIn("invented timestamp", report.findings[0])

    def test_flags_non_report_tone(self):
        packet = _packet(source_lines=["진행자가 시작했다"])

        report = validate_review_packet(packet)

        self.assertFalse(report.passed)
        self.assertIn("~함", report.findings[0])

    def test_allows_source_time_range_from_evidence(self):
        packet = _packet(problem_lines=['<06:53~06:55> <03:00~03:01> "문제 발언" 문제 후보로 분류함'])

        report = validate_review_packet(packet)

        self.assertTrue(report.passed)


def _packet(source_lines=None, problem_lines=None):
    return ReviewPacket(
        run_id="20260528-20260603",
        transcript_path=Path("transcript.txt"),
        program={
            "program_title": "테스트 프로그램(1회)",
            "channel": "ReviewDesk",
            "source_date": "2026-05-28",
        },
        evidence=[{"report_time_range": "<06:53~06:55>", "source_time_range": "<03:00~03:01>", "text": "문제 발언"}],
        candidates=[],
        sections=DraftSection(
            source_content=source_lines or ["진행자가 주요 내용을 설명함"],
            problem_content=problem_lines or ['<06:53~06:55> <03:00~03:01> "문제 발언" 문제 발언을 검토 후보로 분류함'],
            review_opinion=["추가 확인 후 최종 반영 여부를 판단해야 함"],
        ),
        qa=[],
        draft_adapter={"name": "test"},
    )


if __name__ == "__main__":
    unittest.main()
