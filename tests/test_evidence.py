import unittest
from datetime import date
from pathlib import Path

from report_workbench.evidence import build_evidence_packet
from report_workbench.models import ProgramRow


class EvidenceTest(unittest.TestCase):
    def test_build_packet_preserves_source_seconds_and_report_range(self):
        packet = build_evidence_packet(
            _program(),
            Path("transcript.txt"),
            "[180s -> 181s] 문제 발언\n[240s -> 245s] 후속 설명",
            context_minutes=2,
        )

        self.assertEqual(packet.program_title, "테스트 프로그램(1회)")
        self.assertEqual(packet.segments[0].source_start_seconds, 180)
        self.assertEqual(packet.segments[0].report_time_range, "<06:53~06:55>")
        self.assertEqual(packet.segments[0].source_time_range, "<03:00~03:01>")
        self.assertEqual(packet.segments[0].to_dict()["source_time_range"], "<03:00~03:01>")
        self.assertEqual(packet.parse_warnings, [])


def _program():
    return ProgramRow(
        source_date=date(2026, 5, 28),
        source_time="06:50~07:50",
        duration_minutes=60,
        daily_cumulative_minutes=60,
        source_detail="본방",
        channel="ReviewDesk",
        program_title="테스트 프로그램(1회)",
        program_type="경제",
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
