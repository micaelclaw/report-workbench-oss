import json
import tempfile
import unittest
from pathlib import Path

from report_workbench import history_review
from report_workbench.history_review import run_history_review
from report_workbench.prompt_packets import render_codex_prompt


class HistoryReviewTest(unittest.TestCase):
    def test_render_prompt_does_not_ask_related_regulation_to_say_reviewed(self):
        prompt = render_codex_prompt(
            {
                "program": {
                    "channel": "ReviewDesk",
                    "program_title": "신영일의 비즈정보+(312회)",
                },
                "evidence": [],
                "candidates": [],
                "sections": {"source_content": [], "problem_content": []},
            }
        )

        self.assertIn("관련 기준:", prompt)
        self.assertNotIn("관련 기준: ...함", prompt)
        self.assertNotIn("검토함", prompt)

    def test_run_history_review_compares_candidate_to_program_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            candidate = {
                "program": {
                    "source_date": "2026-05-29",
                    "channel": "ReviewDesk",
                    "program_title": "신영일의 비즈정보+(312회)",
                },
                "sections": {
                    "source_content": [
                        "기능성 워킹화와 아웃도어 매장을 소개하며 도심 보행 환경을 설명함",
                        "매장 공간이 산행 시작점과 휴식처 역할을 하는 콘셉트로 운영된다고 설명함",
                        "등산화, 하이킹화, 워킹화 등 제품군별 기능과 사용 상황을 나누어 소개함",
                        "한국인의 발볼, 접지력, 이중 쿠셔닝 구조 등 신발의 세부 기능을 설명함",
                        "소비자 편의성, 기능성, 차별화된 운영 방식 등을 중심으로 정보를 구성함",
                        "생활 정보와 비즈니스 사례를 현장 취재 형식으로 소개하는 방식으로 마무리함",
                    ],
                    "problem_content": [
                        '<18:02~18:04> <02:53~02:56> "이미 28만족 이상 판매된 등산화입니다." 특정 제품의 판매 실적을 제시해 제품 인지도와 구매 매력을 부각하는 광고효과를 제공할 소지가 있음',
                        "관련 기준: 자료검토에 관한 기준 제46조(광고효과)",
                    ],
                },
            }
            (candidates / "hwpx-insert-candidate_business-info.json").write_text(
                json.dumps(candidate, ensure_ascii=False),
                encoding="utf-8",
            )
            profiles = {
                "summary": {"profiles": 1},
                "profiles": [
                    {
                        "channel": "ReviewDesk",
                        "program_title_base": "신영일의 비즈정보+",
                        "report_blocks": 7,
                        "problem_blocks": 6,
                        "source_content": {"avg_lines": 6.0},
                        "common_rules": [
                            {"rule": "제46조(광고효과)", "count": 6},
                            {"rule": "제42조(의료행위 등)", "count": 3},
                        ],
                    }
                ],
            }

            report = run_history_review(candidates_dir=candidates, style_profiles=profiles)

        self.assertTrue(report["passed"])
        self.assertEqual(report["summary"]["candidates"], 1)
        self.assertEqual(report["summary"]["profiles_matched"], 1)
        reviewed = report["candidates"][0]
        self.assertEqual(reviewed["metrics"]["source_lines"], 6)
        self.assertEqual(reviewed["metrics"]["common_rule_matches"], ["제46조(광고효과)"])
        checklist = {item["id"]: item for item in reviewed["checklist"]}
        self.assertEqual(checklist["related_regulation_plain_format"]["status"], "pass")
        self.assertEqual(checklist["historical_rule_alignment"]["status"], "pass")

    def test_run_history_review_flags_related_regulation_reviewed_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            candidate = {
                "program": {"channel": "SampleSourceA", "program_title": "Case Study Weekly(741회)"},
                "sections": {
                    "source_content": [
                        "사건 배경을 설명함",
                        "당사자 진술을 소개함",
                        "피해 정황을 전달함",
                        "반론 내용을 다룸",
                        "수사 상황을 정리함",
                    ],
                    "problem_content": [
                        '<17:02~17:04> <04:25~04:28> "민감한 사건명" 민감한 피해 정황을 과도하게 부각할 소지가 있음',
                        "관련 기준: 자료검토에 관한 기준 제27조(품위 유지)를 검토함",
                    ],
                },
            }
            (candidates / "hwpx-insert-candidate_story.json").write_text(
                json.dumps(candidate, ensure_ascii=False),
                encoding="utf-8",
            )

            report = run_history_review(candidates_dir=candidates, style_profiles={})

        self.assertFalse(report["passed"])
        checklist = {item["id"]: item for item in report["candidates"][0]["checklist"]}
        self.assertEqual(checklist["related_regulation_plain_format"]["status"], "fail")

    def test_render_history_review_markdown_summarizes_scores_and_fix_targets(self):
        report = {
            "passed": False,
            "summary": {
                "candidates": 2,
                "profiles_matched": 1,
                "review_items": 1,
                "errors": 1,
                "average_score": 82.5,
            },
            "paths": {
                "candidates_dir": "/tmp/candidates",
                "style_profiles": "/tmp/program-style-profiles.json",
            },
            "candidates": [
                {
                    "candidate_path": "/tmp/hwpx-insert-candidate_good.json",
                    "program": {
                        "source_date": "2026-05-29",
                        "channel": "ReviewDesk",
                        "program_title": "신영일의 비즈정보+(312회)",
                    },
                    "score": {"value": 100, "grade": "pass"},
                    "profile": {"matched": True, "program_title_base": "신영일의 비즈정보+"},
                    "metrics": {
                        "source_lines": 6,
                        "profile_avg_source_lines": 6.0,
                        "problem_issue_lines": 1,
                        "related_regulation_lines": 1,
                        "candidate_rules": ["제46조(광고효과)"],
                        "common_rule_matches": ["제46조(광고효과)"],
                    },
                    "checklist": [
                        {"id": "related_regulation_plain_format", "status": "pass", "description": "plain"},
                    ],
                },
                {
                    "candidate_path": "/tmp/hwpx-insert-candidate_story.json",
                    "program": {
                        "source_date": "2026-05-31",
                        "channel": "SampleSourceA",
                        "program_title": "Case Study Weekly(741회)",
                    },
                    "score": {"value": 65, "grade": "fail"},
                    "profile": {"matched": True, "program_title_base": "Case Study Weekly"},
                    "metrics": {
                        "source_lines": 7,
                        "profile_avg_source_lines": 7.0,
                        "problem_issue_lines": 4,
                        "related_regulation_lines": 4,
                        "candidate_rules": ["제27조(품위 유지)"],
                        "common_rule_matches": ["제27조(품위 유지)"],
                    },
                    "checklist": [
                        {
                            "id": "related_regulation_plain_format",
                            "status": "fail",
                            "description": "관련 기준 lines should not add '~를 검토함'",
                            "detail": ["관련 기준: 자료검토에 관한 기준 제27조(품위 유지)를 검토함"],
                        },
                        {
                            "id": "source_density_near_history",
                            "status": "review",
                            "description": "자료내용 line count is compared with historical density",
                            "detail": {"candidate_lines": 7, "minimum_recommended": 5, "historical_avg": 7.0},
                        },
                    ],
                },
            ],
        }

        self.assertTrue(hasattr(history_review, "render_history_review_markdown"))
        markdown = history_review.render_history_review_markdown(report)

        self.assertIn("# History Review", markdown)
        self.assertIn("- Status: `FAIL`", markdown)
        self.assertIn("- Average score: `82.5`", markdown)
        self.assertIn("Case Study Weekly(741회)", markdown)
        self.assertIn("## Fix First", markdown)
        self.assertIn("related_regulation_plain_format", markdown)
        self.assertIn("## Candidate Checklist", markdown)


if __name__ == "__main__":
    unittest.main()
