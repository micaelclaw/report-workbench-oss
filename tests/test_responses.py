import tempfile
import unittest
from pathlib import Path

from report_workbench.prompt_packets import export_codex_prompts
from report_workbench.responses import (
    ResponseImportError,
    approve_response_candidate,
    import_codex_response_candidate,
    parse_codex_response,
    validate_candidate_sections,
)


class ResponsesTest(unittest.TestCase):
    def test_parse_codex_response_sections(self):
        sections = parse_codex_response(
            """○ 자료내용
- 주요 내용을 설명함

○ 검토내용
- <06:53~06:55> <03:00~03:01> "문제 발언" 해당 표현이 문제 소지가 있어 검토함
- 관련 기준: 자료검토에 관한 기준 제27조

○ 검토의견
- 원문 확인 후 삽입 여부를 판단함
"""
        )

        self.assertEqual(sections["source_content"], ["주요 내용을 설명함"])
        self.assertEqual(
            sections["problem_content"][0],
            '<06:53~06:55> <03:00~03:01> "문제 발언" 해당 표현이 문제 소지가 있어 검토함',
        )
        self.assertEqual(sections["review_opinion"], ["원문 확인 후 삽입 여부를 판단함"])

    def test_import_response_writes_candidate_and_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = {"run_id": "20260528-20260603", "packets": [_packet()]}
            prompt_manifest = export_codex_prompts(result, Path(tmp) / "prompts")
            response = Path(tmp) / "codex-answer.md"
            response.write_text(_valid_response_text(), encoding="utf-8")

            manifest = import_codex_response_candidate(
                result,
                prompt_path=Path(prompt_manifest["prompts"][0]["path"]),
                response_path=response,
                output_dir=Path(tmp) / "candidates",
            )

            candidate = manifest["imported_candidate"]
            self.assertEqual(candidate["status"], "needs_review")
            self.assertTrue(Path(candidate["candidate_json_path"]).exists())
            self.assertTrue(Path(candidate["candidate_markdown_path"]).exists())
            self.assertTrue(Path(manifest["index_path"]).exists())
            self.assertEqual(manifest["summary"]["candidates"], 1)

    def test_import_response_flags_timestamp_outside_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = {"run_id": "20260528-20260603", "packets": [_packet()]}
            prompt_manifest = export_codex_prompts(result, Path(tmp) / "prompts")
            response = Path(tmp) / "codex-answer.md"
            response.write_text(
                f"""○ 자료내용
{_source_lines_text()}

○ 검토내용
- <06:54~06:56> <03:00~03:01> "문제 발언" evidence에 없는 자료시각을 사용함
- 관련 기준: 자료검토에 관한 기준 제27조
""",
                encoding="utf-8",
            )

            manifest = import_codex_response_candidate(
                result,
                prompt_path=Path(prompt_manifest["prompts"][0]["path"]),
                response_path=response,
                output_dir=Path(tmp) / "candidates",
            )

            candidate = manifest["imported_candidate"]
            self.assertEqual(candidate["status"], "needs_fix")
            finding_ids = {item["id"] for item in candidate["validation"]["findings"]}
            self.assertIn("timestamp_not_in_evidence", finding_ids)

    def test_approve_response_candidate_marks_insert_ready_and_updates_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = _write_imported_candidate(tmp)
            candidate_path = Path(manifest["imported_candidate"]["candidate_json_path"])

            approval = approve_response_candidate(
                candidate_path,
                approved_by="micael",
                note="검토 완료",
                approved_at="2026-06-02T02:45:00+00:00",
            )

            candidate = approval["approved_candidate"]
            saved = candidate_path.read_text(encoding="utf-8")
            self.assertEqual(candidate["status"], "approved")
            self.assertTrue(candidate["insert_ready"])
            self.assertIn('"approved_by": "micael"', saved)
            self.assertEqual(approval["summary"]["approved"], 1)
            self.assertEqual(approval["summary"]["insert_ready"], 1)
            self.assertIn("Approved by: micael", Path(candidate["candidate_markdown_path"]).read_text(encoding="utf-8"))

    def test_approve_response_candidate_rejects_failed_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = {"run_id": "20260528-20260603", "packets": [_packet()]}
            prompt_manifest = export_codex_prompts(result, Path(tmp) / "prompts")
            response = Path(tmp) / "codex-answer.md"
            response.write_text(
                f"""○ 자료내용
{_source_lines_text()}

○ 검토내용
- <06:54~06:56> <03:00~03:01> "문제 발언" evidence에 없는 자료시각을 사용함
- 관련 기준: 자료검토에 관한 기준 제27조
""",
                encoding="utf-8",
            )
            manifest = import_codex_response_candidate(
                result,
                prompt_path=Path(prompt_manifest["prompts"][0]["path"]),
                response_path=response,
                output_dir=Path(tmp) / "candidates",
            )

            with self.assertRaises(ResponseImportError):
                approve_response_candidate(Path(manifest["imported_candidate"]["candidate_json_path"]))

    def test_validation_rejects_short_source_content(self):
        validation = validate_candidate_sections(
            {
                "source_content": [
                    "첫 번째 내용을 정리함",
                    "두 번째 내용을 정리함",
                    "세 번째 내용을 정리함",
                ],
                "problem_content": [
                    '<06:53~06:55> <03:00~03:01> "문제 발언" 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인됨',
                    "관련 기준: 자료검토에 관한 기준 제27조",
                ],
            },
            program=_packet()["program"],
            evidence_ranges={"<06:53~06:55>"},
            source_time_ranges={"<03:00~03:01>"},
        )

        self.assertFalse(validation["passed"])
        self.assertIn("source_content_too_short", {item["id"] for item in validation["findings"]})

    def test_validation_requires_regulation_pair_for_each_timestamp(self):
        validation = validate_candidate_sections(
            {
                "source_content": _source_lines(),
                "problem_content": [
                    '<06:53~06:55> <03:00~03:01> "문제 발언" 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인됨',
                    '<06:53~06:55> <03:00~03:01> "문제 발언" 특정 업체 홍보 표현이 반복되어 광고효과 검토가 필요함',
                    "관련 기준: 자료검토에 관한 기준 제27조",
                ],
            },
            program=_packet()["program"],
            evidence_ranges={"<06:53~06:55>"},
            source_time_ranges={"<03:00~03:01>"},
        )

        self.assertFalse(validation["passed"])
        self.assertIn("problem_regulation_pair_missing", {item["id"] for item in validation["findings"]})

    def test_validation_rejects_low_issue_channel_problem_without_ad_effect(self):
        validation = validate_candidate_sections(
            {
                "source_content": _source_lines(),
                "problem_content": [
                    '<06:53~06:55> <03:00~03:01> "문제 발언" 종목 수급과 매수 타이밍을 설명한 표현이 확인됨',
                    "관련 기준: 상품소개 및 판매자료 검토에 관한 기준 제58조",
                ],
            },
            program=_packet()["program"],
            evidence_ranges={"<06:53~06:55>"},
            source_time_ranges={"<03:00~03:01>"},
        )

        self.assertFalse(validation["passed"])
        self.assertIn("channel_policy_requires_ad_effect", {item["id"] for item in validation["findings"]})

    def test_validation_requires_video_source_time_on_problem_line(self):
        validation = validate_candidate_sections(
            {
                "source_content": _source_lines(),
                "problem_content": [
                    '<06:53~06:55> "문제 발언" 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인됨',
                    "관련 기준: 자료검토에 관한 기준 제27조",
                ],
            },
            program=_packet()["program"],
            evidence_ranges={"<06:53~06:55>"},
            source_time_ranges={"<03:00~03:01>"},
        )

        self.assertFalse(validation["passed"])
        self.assertIn("problem_source_time_missing", {item["id"] for item in validation["findings"]})

    def test_validation_requires_quoted_script_phrase_on_problem_line(self):
        validation = validate_candidate_sections(
            {
                "source_content": _source_lines(),
                "problem_content": [
                    "<06:53~06:55> <03:00~03:01> 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인됨",
                    "관련 기준: 자료검토에 관한 기준 제27조",
                ],
            },
            program=_packet()["program"],
            evidence_ranges={"<06:53~06:55>"},
            source_time_ranges={"<03:00~03:01>"},
        )

        self.assertFalse(validation["passed"])
        self.assertIn("problem_quote_missing", {item["id"] for item in validation["findings"]})


def _packet():
    return {
        "run_id": "20260528-20260603",
        "transcript_path": "/tmp/transcript_20260528_reviewdesk_test_ep0001.txt",
        "program": {
            "source_date": "2026-05-28",
            "source_time": "06:50~07:50",
            "channel": "ReviewDesk",
            "program_title": "테스트 프로그램(1회)",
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
        "candidates": [],
        "sections": {
            "source_content": ["자료내용함"],
            "problem_content": ["검토내용함"],
            "review_opinion": ["검토의견함"],
        },
    }


def _write_imported_candidate(tmp):
    result = {"run_id": "20260528-20260603", "packets": [_packet()]}
    prompt_manifest = export_codex_prompts(result, Path(tmp) / "prompts")
    response = Path(tmp) / "codex-answer.md"
    response.write_text(_valid_response_text(), encoding="utf-8")
    return import_codex_response_candidate(
        result,
        prompt_path=Path(prompt_manifest["prompts"][0]["path"]),
        response_path=response,
        output_dir=Path(tmp) / "candidates",
    )


def _valid_response_text():
    return f"""○ 자료내용
{_source_lines_text()}

○ 검토내용
{_valid_problem_lines_text()}
"""


def _source_lines_text():
    return "\n".join(f"- {line}" for line in _source_lines())


def _source_lines():
    return [
        "테스트 프로그램의 오프닝과 진행 흐름을 정리함",
        "주요 출연자가 첫 번째 화제를 설명한 내용을 정리함",
        "중간 코너에서 다룬 핵심 사례를 정리함",
        "후반부에 이어진 시청자 안내 내용을 정리함",
        "마무리 발언과 다음 흐름을 정리함",
    ]


def _valid_problem_lines_text():
    return "\n".join(
        [
            '- <06:53~06:55> <03:00~03:01> "문제 발언" 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인되어 사용자 검토가 필요함',
            "- 관련 기준: 자료검토에 관한 기준 제27조",
        ]
    )


if __name__ == "__main__":
    unittest.main()
