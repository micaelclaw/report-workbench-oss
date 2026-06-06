import unittest
from datetime import date
from pathlib import Path

from report_workbench.evidence import build_evidence_packet
from report_workbench.issue_candidates import candidate_summary, detect_issue_candidates
from report_workbench.models import ProgramRow
from report_workbench.regulations import RegulationIndex, RegulationReference


class IssueCandidateTest(unittest.TestCase):
    def test_clear_violent_expression_becomes_final_problem(self):
        packet = build_evidence_packet(
            _program(program_type="교양", channel="SampleSourceA"),
            Path("transcript.txt"),
            "[60s -> 62s] 살인은 두 번째 세 번째가 훨씬 쉬워진다는 발언이 나옴",
        )

        candidates = detect_issue_candidates(packet, _regulations())

        self.assertEqual(candidates[0].status, "final_problem")
        self.assertEqual(candidates[0].regulation_refs[0].article, "제27조")

    def test_investment_language_stays_review_candidate_on_general_channel(self):
        packet = build_evidence_packet(
            _program(program_type="경제", channel="경제채널"),
            Path("transcript.txt"),
            "[120s -> 122s] 이 종목은 수익을 기대할 수 있으니 매수 타이밍을 보라고 설명함",
        )

        candidates = detect_issue_candidates(packet, _regulations())

        self.assertEqual(candidates[0].status, "review_candidate")
        self.assertIn("투자", candidate_summary(candidates[0]))

    def test_reviewdesk_investment_language_without_ad_effect_is_not_candidate(self):
        packet = build_evidence_packet(
            _program(program_type="경제", channel="ReviewDesk"),
            Path("transcript.txt"),
            "[120s -> 122s] 이 종목은 수익을 기대할 수 있으니 매수 타이밍을 보라고 설명함",
        )

        candidates = detect_issue_candidates(packet, _regulations())

        self.assertEqual(candidates[0].status, "rejected_or_no_issue")

    def test_low_issue_channel_ad_effect_stays_review_candidate(self):
        packet = build_evidence_packet(
            _program(program_type="샘플", channel="SampleSourceB"),
            Path("transcript.txt"),
            "[120s -> 122s] 특정 브랜드 제품의 가격과 구매 가능한 매장을 반복해서 안내함",
        )

        candidates = detect_issue_candidates(packet, _regulations())

        self.assertEqual(candidates[0].status, "review_candidate")
        self.assertEqual(candidates[0].category, "과도한 광고효과")

    def test_no_issue_packet_is_visible(self):
        packet = build_evidence_packet(
            _program(),
            Path("transcript.txt"),
            "[0s -> 3s] 진행자가 자료 시작을 알림",
        )

        candidates = detect_issue_candidates(packet, _regulations())

        self.assertEqual(candidates[0].status, "rejected_or_no_issue")


def _program(program_type="경제", channel="ReviewDesk"):
    return ProgramRow(
        source_date=date(2026, 5, 28),
        source_time="06:50~07:50",
        duration_minutes=60,
        daily_cumulative_minutes=60,
        source_detail="본방",
        channel=channel,
        program_title="테스트 프로그램(1회)",
        program_type=program_type,
        planner="-",
        director="-",
        cast="진행자",
        writer="-",
        producer="-",
        rating="전체관람가",
        overview="프로그램 개요",
        source_row=2,
    )


def _regulations():
    return RegulationIndex(
        references=[
            RegulationReference(
                regulation_name="자료검토에 관한 기준",
                article="제27조",
                title="품위 유지",
                text="자료은 품위를 유지하여야 한다.",
                source_path=Path("source.md"),
            ),
            RegulationReference(
                regulation_name="상품소개 및 판매자료 검토에 관한 기준",
                article="제58조",
                title="투자자문업ㆍ투자일임업",
                text="투자 운용실적을 보장하는 표현을 하여서는 아니 된다.",
                source_path=Path("home.md"),
            ),
        ]
    )


if __name__ == "__main__":
    unittest.main()
