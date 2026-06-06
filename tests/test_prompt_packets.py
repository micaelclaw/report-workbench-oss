import json
import tempfile
import unittest
from pathlib import Path

from report_workbench.prompt_packets import export_codex_prompts, render_codex_prompt


class PromptPacketsTest(unittest.TestCase):
    def test_render_prompt_contains_guardrails_and_packet_data(self):
        prompt = render_codex_prompt(_packet())

        self.assertIn("오직 아래 패킷만 근거", prompt)
        self.assertIn("이전 대화", prompt)
        self.assertIn("<06:53~06:55>", prompt)
        self.assertIn("<03:00~03:01>", prompt)
        self.assertIn("source_time_range", prompt)
        self.assertIn("timestamp를 새로 계산하거나 만들지 말 것", prompt)
        self.assertIn('"문제 발화 원문"', prompt)
        self.assertIn("최소 5개", prompt)
        self.assertIn("각 시간대마다 관련 기준을 반복", prompt)
        self.assertIn("ReviewDesk", prompt)
        self.assertIn("과도한 광고효과", prompt)
        self.assertIn("SampleSourceA", prompt)
        self.assertIn("자료내용", prompt)
        self.assertIn("검토내용", prompt)
        self.assertIn("검토의견` 섹션은 작성하지 말 것", prompt)
        self.assertNotIn("○ 검토의견", prompt)
        self.assertNotIn("### 검토의견", prompt)

    def test_export_writes_index_and_program_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            output_dir = Path(tmp) / "prompts"
            result = {
                "run_id": "20260528-20260603",
                "summary": {"packets": 1, "qa_failed": 0, "drafting_adapter": "local"},
                "packets": [_packet()],
            }

            manifest = export_codex_prompts(result, output_dir)

            self.assertEqual(manifest["summary"]["prompts"], 1)
            self.assertTrue(Path(manifest["index_path"]).exists())
            self.assertTrue(Path(manifest["prompts"][0]["path"]).exists())
            self.assertIn("codex-draft-prompt_", Path(manifest["prompts"][0]["path"]).name)


def _packet():
    return {
        "run_id": "20260528-20260603",
        "transcript_path": "/tmp/transcript_20260528_reviewdesk_test_ep0001.txt",
        "program": {
            "source_date": "2026-05-28",
            "source_time": "06:50~07:50",
            "channel": "ReviewDesk",
            "program_title": "테스트 프로그램(1회)",
            "program_type": "경제",
            "rating": "전체관람가",
            "overview": "프로그램 개요",
            "cast": "진행자",
        },
        "evidence": [
            {
                "line_number": 1,
                "source_start_seconds": 180,
                "source_end_seconds": 181,
                "report_time_range": "<06:53~06:55>",
                "source_time_range": "<03:00~03:01>",
                "text": "문제 발언",
            }
        ],
        "candidates": [
            {
                "status": "review_candidate",
                "category": "투자 정보 표현",
                "confidence": 0.55,
                "reason": "맥락 확인이 필요한 후보로 보존함",
                "evidence": [
                    {
                        "report_time_range": "<06:53~06:55>",
                        "source_time_range": "<03:00~03:01>",
                        "text": "문제 발언",
                    }
                ],
                "regulation_refs": [
                    {
                        "regulation_name": "상품소개 및 판매자료 검토에 관한 기준",
                        "article": "제58조",
                        "title": "투자자문업ㆍ투자일임업",
                    }
                ],
            }
        ],
        "sections": {
            "source_content": ["기존 local 초안 문장함"],
            "problem_content": ['<06:53~06:55> <03:00~03:01> "문제 발언" 후보 문장함'],
            "review_opinion": ["사용자 확인이 필요함"],
        },
        "qa": {"passed": True, "findings": []},
        "draft_adapter": {"name": "local"},
    }


if __name__ == "__main__":
    unittest.main()
