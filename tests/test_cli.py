import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from report_workbench.cli import main
from tests.test_hwpx_builder import _write_template
from tests.test_workbook import _write_workbook


class CliTest(unittest.TestCase):
    def test_missing_workspace_root_returns_error(self):
        self.assertEqual(_run_cli(["prepare-week", "--date", "2026-05-28"]), 2)

    def test_validate_hwpx_does_not_require_workspace(self):
        self.assertEqual(_run_cli(["validate-hwpx", "example.hwpx"]), 1)

    def test_classify_dry_run_writes_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            source = Path(tmp) / "inbox"
            manifest_base = Path(tmp) / "manifest"
            root.mkdir()
            source.mkdir()
            (source / "자료검토에 관한 기준.md").write_text("rule", encoding="utf-8")

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "classify",
                    "--source-dir",
                    str(source),
                    "--manifest-base",
                    str(manifest_base),
                ]
            )

            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "manifest.json").exists())
            self.assertTrue((Path(tmp) / "manifest.md").exists())

    def test_build_shell_writes_output_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
            output = Path(tmp) / "shell.hwpx"
            validation = Path(tmp) / "validation.json"
            workbook.parent.mkdir(parents=True)
            template.parent.mkdir(parents=True)
            _write_workbook(workbook)
            _write_template(template)

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "build-shell",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--validation-output",
                    str(validation),
                ]
            )

            self.assertEqual(code, 0)
            self.assertTrue(output.exists())
            self.assertTrue(validation.exists())
            with zipfile.ZipFile(output) as zf:
                section = zf.read("Contents/section0.xml").decode("utf-8")
            self.assertIn("Sample Case(43회)", section)

    def test_draft_writes_review_packets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            regulations = root / "01_reference" / "regulations"
            transcripts = root / "02_weekly-runs" / "20260528-20260603" / "01_source" / "transcripts"
            output = Path(tmp) / "draft.json"
            markdown = Path(tmp) / "draft.md"
            workbook.parent.mkdir(parents=True)
            regulations.mkdir(parents=True)
            transcripts.mkdir(parents=True)
            _write_workbook(workbook)
            regulations.joinpath("regulation_source-review.md").write_text(
                "# 자료검토에 관한 기준\n\n제27조(품위 유지) 자료은 품위를 유지하여야 한다.\n",
                encoding="utf-8",
            )
            transcripts.joinpath("transcript_20260601_reviewdesk_daily-review-5_ep1642.txt").write_text(
                "[180s -> 181s] 살인은 두 번째가 쉽다는 발언이 나옴\n",
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "draft",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown),
                    "--drafting-adapter",
                    "fake",
                ]
            )

            self.assertEqual(code, 0)
            self.assertTrue(output.exists())
            self.assertTrue(markdown.exists())
            self.assertIn("final_problem", output.read_text(encoding="utf-8"))
            self.assertIn('"drafting_adapter": "fake"', output.read_text(encoding="utf-8"))

    def test_classify_transcripts_deletes_duplicate_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            source = Path(tmp) / "to-classify"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            target = (
                root
                / "02_weekly-runs"
                / "20260528-20260603"
                / "01_source"
                / "transcripts"
                / "transcript_20260601_reviewdesk_daily-review-5_ep1642.txt"
            )
            source.mkdir()
            workbook.parent.mkdir(parents=True)
            target.parent.mkdir(parents=True)
            _write_workbook(workbook)
            transcript = source / "Daily Review 5(1642회).txt"
            transcript.write_text("same", encoding="utf-8")
            target.write_text("same", encoding="utf-8")

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "classify-transcripts",
                    "--source-dir",
                    str(source),
                    "--apply",
                ]
            )

            self.assertEqual(code, 0)
            self.assertFalse(transcript.exists())

    def test_export_prompts_writes_codex_prompt_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            review_dir = root / "02_weekly-runs" / "20260528-20260603" / "06_review"
            review_dir.mkdir(parents=True)
            review_dir.joinpath("draft-packets_20260528-20260603.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260528-20260603",
                        "summary": {"packets": 1},
                        "packets": [
                            {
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
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "export-prompts",
                    "--run-id",
                    "20260528-20260603",
                ]
            )

            self.assertEqual(code, 0)
            prompts = list((review_dir / "prompts").glob("codex-draft-prompt_*.md"))
            self.assertEqual(len(prompts), 1)
            self.assertIn("오직 아래 패킷만 근거", prompts[0].read_text(encoding="utf-8"))

    def test_import_response_writes_hwpx_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            review_dir = root / "02_weekly-runs" / "20260528-20260603" / "06_review"
            prompts_dir = review_dir / "prompts"
            response = Path(tmp) / "codex-answer.md"
            review_dir.mkdir(parents=True)
            prompts_dir.mkdir(parents=True)
            review_dir.joinpath("draft-packets_20260528-20260603.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260528-20260603",
                        "summary": {"packets": 1},
                        "packets": [
                            {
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
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            prompt = prompts_dir / "codex-draft-prompt_20260528_reviewdesk_test_ep0001.md"
            prompt.write_text("prompt", encoding="utf-8")
            response.write_text(_valid_codex_response_text(), encoding="utf-8")

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "import-response",
                    "--run-id",
                    "20260528-20260603",
                    "--prompt",
                    str(prompt),
                    "--response-file",
                    str(response),
                ]
            )

            self.assertEqual(code, 0)
            candidates = list((review_dir / "candidates").glob("hwpx-insert-candidate_*.json"))
            self.assertEqual(len(candidates), 1)
            payload = json.loads(candidates[0].read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "needs_review")
            self.assertFalse(payload["insert_ready"])

    def test_approve_candidate_marks_insert_ready_without_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "hwpx-insert-candidate_test.json"
            markdown = Path(tmp) / "hwpx-insert-candidate_test.md"
            candidate.write_text(
                json.dumps(
                    {
                        "run_id": "20260528-20260603",
                        "status": "needs_review",
                        "insert_ready": False,
                        "program": {
                            "source_date": "2026-05-28",
                            "channel": "ReviewDesk",
                            "program_title": "테스트 프로그램(1회)",
                        },
                        "candidate_json_path": str(candidate),
                        "candidate_markdown_path": str(markdown),
                        "sections": {
                            "source_content": ["자료내용함"],
                            "problem_content": ["검토내용함"],
                            "review_opinion": ["검토의견함"],
                        },
                        "validation": {"passed": True, "findings": []},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "approve-candidate",
                    "--candidate",
                    str(candidate),
                    "--approved-by",
                    "micael",
                    "--note",
                    "검토 완료",
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(candidate.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], "approved")
            self.assertTrue(payload["insert_ready"])
            self.assertEqual(payload["approval"]["approved_by"], "micael")

    def test_apply_candidates_writes_report_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            workbook.parent.mkdir(parents=True)
            template.parent.mkdir(parents=True)
            candidates.mkdir(parents=True)
            _write_workbook(workbook)
            _write_template(template)
            candidates.joinpath("hwpx-insert-candidate_20260528_test.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260528-20260603",
                        "status": "approved",
                        "insert_ready": True,
                        "program": {
                            "source_date": "2026-05-28",
                            "source_time": "06:50~07:50",
                            "channel": "SampleSourceB",
                            "program_title": "Sample Case(43회)",
                        },
                        "sections": {
                            "source_content": [
                                "CLI 승인 자료내용 첫 번째 줄을 삽입함",
                                "CLI 승인 자료내용 두 번째 줄을 삽입함",
                                "CLI 승인 자료내용 세 번째 줄을 삽입함",
                                "CLI 승인 자료내용 네 번째 줄을 삽입함",
                                "CLI 승인 자료내용 다섯 번째 줄을 삽입함",
                            ],
                            "problem_content": [
                                '<06:53~06:55> <03:00~03:01> "문제 발언" CLI 제품과 브랜드 구매 유도 표현이 반복되어 일반 정보 제공을 넘어 과도한 광고효과로 인식될 소지가 있어 검토내용을 삽입함',
                                "관련 기준: 자료검토에 관한 기준 제27조",
                            ],
                            "review_opinion": [
                                "CLI 검토의견을 삽입함",
                                "원문 기준으로 최종 반영 여부를 판단해야 함",
                            ],
                        },
                        "validation": {"passed": True, "findings": []},
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "build-shell",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "apply-candidates",
                    "--run-id",
                    "20260528-20260603",
                ]
            )

            output = root / "02_weekly-runs" / "20260528-20260603" / "03_generated" / "report_20260528-20260603.hwpx"
            validation = root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "report-validation_20260528-20260603.json"
            final_check = root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "final-check_20260528-20260603.json"
            self.assertEqual(code, 0)
            self.assertTrue(output.exists())
            self.assertTrue(validation.exists())
            with zipfile.ZipFile(output) as zf:
                section = zf.read("Contents/section0.xml").decode("utf-8")
            self.assertIn("CLI 승인 자료내용 첫 번째 줄을 삽입함", section)
            self.assertNotIn("CLI 검토의견을 삽입함", section)
            self.assertNotIn("검토의견", section)

            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "final-check",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )
            self.assertTrue(final_check.exists())
            self.assertTrue(json.loads(final_check.read_text(encoding="utf-8"))["passed"])

    def test_quality_review_writes_gate_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            samples = root / "01_reference" / "sample-reports"
            output = Path(tmp) / "quality.json"
            candidates.mkdir(parents=True)
            samples.mkdir(parents=True)
            candidates.joinpath("hwpx-insert-candidate_test.json").write_text(
                json.dumps(_valid_candidate_payload(), ensure_ascii=False),
                encoding="utf-8",
            )
            _write_sample_hwpx(samples / "sample-report_2026.hwpx")

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "quality-review",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["candidates"], 1)
            self.assertEqual(payload["summary"]["sample_reports"], 1)

    def test_style_profiles_writes_reference_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            final_dir = root / "02_weekly-runs" / "20260514-20260520" / "07_final"
            final_dir.mkdir(parents=True)
            _write_history_hwpx(final_dir / "final-report_20260514-20260520.hwpx")

            code = _run_cli(["--workspace-root", str(root), "style-profiles"])

            output = root / "01_reference" / "program-style-profiles.json"
            markdown = root / "01_reference" / "program-style-profiles.md"
            self.assertEqual(code, 0)
            self.assertTrue(output.exists())
            self.assertTrue(markdown.exists())
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["summary"]["profiles"], 1)
            self.assertIn("Case Study Weekly", markdown.read_text(encoding="utf-8"))

    def test_export_prompts_includes_matching_style_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            review_dir = root / "02_weekly-runs" / "20260528-20260603" / "06_review"
            profiles = root / "01_reference" / "program-style-profiles.json"
            review_dir.mkdir(parents=True)
            profiles.parent.mkdir(parents=True)
            review_dir.joinpath("draft-packets_20260528-20260603.json").write_text(
                json.dumps(
                    {
                        "run_id": "20260528-20260603",
                        "summary": {"packets": 1},
                        "packets": [
                            {
                                "run_id": "20260528-20260603",
                                "transcript_path": "/tmp/transcript_20260531_lifetime_story_ep0741.txt",
                                "program": {
                                    "source_date": "2026-05-31",
                                    "source_time": "17:00~18:10",
                                    "channel": "SampleSourceA",
                                    "program_title": "Case Study Weekly(741회)",
                                },
                                "evidence": [],
                                "candidates": [],
                                "sections": {
                                    "source_content": ["자료내용함"],
                                    "problem_content": ["없음"],
                                    "review_opinion": [],
                                },
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            profiles.write_text(
                json.dumps(
                    {
                        "summary": {"profiles": 1},
                        "profiles": [
                            {
                                "channel": "SampleSourceA",
                                "program_title_base": "Case Study Weekly",
                                "report_blocks": 2,
                                "problem_blocks": 2,
                                "guidance": ["피해자 인권과 범죄수법 묘사를 우선 점검함"],
                                "common_rules": [{"rule": "제38조(범죄 및 약물묘사)", "count": 2}],
                                "example_problem_lines": [],
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "export-prompts",
                    "--run-id",
                    "20260528-20260603",
                ]
            )

            self.assertEqual(code, 0)
            prompts = list((review_dir / "prompts").glob("codex-draft-prompt_*.md"))
            self.assertEqual(len(prompts), 1)
            prompt_text = prompts[0].read_text(encoding="utf-8")
            self.assertIn("## 과거 보고서 작성 스타일", prompt_text)
            self.assertIn("피해자 인권과 범죄수법", prompt_text)

    def test_history_review_writes_comparison_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            profiles = root / "01_reference" / "program-style-profiles.json"
            output = Path(tmp) / "history-review.json"
            markdown_output = Path(tmp) / "history-review.md"
            candidates.mkdir(parents=True)
            profiles.parent.mkdir(parents=True)
            candidates.joinpath("hwpx-insert-candidate_test.json").write_text(
                json.dumps(_valid_candidate_payload(), ensure_ascii=False),
                encoding="utf-8",
            )
            profiles.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "channel": "SampleSourceA",
                                "program_title_base": "Case Study Weekly",
                                "report_blocks": 16,
                                "problem_blocks": 13,
                                "source_content": {"avg_lines": 7.0},
                                "common_rules": [{"rule": "제27조(품위 유지)", "count": 3}],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "history-review",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["candidates"], 1)
            self.assertEqual(payload["summary"]["profiles_matched"], 1)
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# History Review", markdown)
            self.assertIn("Case Study Weekly(741회)", markdown)

    def test_weekly_gate_writes_aggregate_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            profiles = root / "01_reference" / "program-style-profiles.json"
            output = Path(tmp) / "weekly-gate.json"
            markdown_output = Path(tmp) / "weekly-gate.md"
            workbook.parent.mkdir(parents=True)
            template.parent.mkdir(parents=True)
            candidates.mkdir(parents=True)
            profiles.parent.mkdir(parents=True, exist_ok=True)
            _write_workbook(workbook)
            _write_template(template)
            weekly_candidate_payload = _valid_candidate_payload()
            weekly_candidate_payload["program"] = {
                "source_date": "2026-05-28",
                "source_time": "06:50~07:50",
                "channel": "SampleSourceB",
                "program_title": "Sample Case(43회)",
            }
            weekly_candidate_payload["sections"]["problem_content"] = ["없음"]
            weekly_candidate_payload["validation"] = {"passed": True, "findings": []}
            candidates.joinpath("hwpx-insert-candidate_test.json").write_text(
                json.dumps(weekly_candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            profiles.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "channel": "SampleSourceB",
                                "program_title_base": "Sample Case",
                                "report_blocks": 16,
                                "problem_blocks": 0,
                                "source_content": {"avg_lines": 6.0},
                                "common_rules": [],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "build-shell",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "apply-candidates",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "weekly-gate",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["gates_passed"], 3)
            self.assertEqual(payload["summary"]["gates_failed"], 0)
            self.assertTrue(
                (root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "quality-review_20260528-20260603.json").exists()
            )
            self.assertTrue(
                (root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "history-review_20260528-20260603.md").exists()
            )
            self.assertTrue(
                (root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "final-check_20260528-20260603.json").exists()
            )
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# Weekly Gate", markdown)
            self.assertIn("quality-review", markdown)
            self.assertIn("history-review", markdown)
            self.assertIn("final-check", markdown)

    def test_weekly_finalize_applies_candidates_and_runs_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            profiles = root / "01_reference" / "program-style-profiles.json"
            output = Path(tmp) / "weekly-finalize.json"
            markdown_output = Path(tmp) / "weekly-finalize.md"
            workbook.parent.mkdir(parents=True)
            template.parent.mkdir(parents=True)
            candidates.mkdir(parents=True)
            profiles.parent.mkdir(parents=True, exist_ok=True)
            _write_workbook(workbook)
            _write_template(template)
            finalize_candidate_payload = _valid_candidate_payload()
            finalize_candidate_payload["program"] = {
                "source_date": "2026-05-28",
                "source_time": "06:50~07:50",
                "channel": "SampleSourceB",
                "program_title": "Sample Case(43회)",
            }
            finalize_candidate_payload["sections"]["problem_content"] = ["없음"]
            finalize_candidate_payload["validation"] = {"passed": True, "findings": []}
            candidates.joinpath("hwpx-insert-candidate_test.json").write_text(
                json.dumps(finalize_candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            profiles.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "channel": "SampleSourceB",
                                "program_title_base": "Sample Case",
                                "report_blocks": 16,
                                "problem_blocks": 0,
                                "source_content": {"avg_lines": 6.0},
                                "common_rules": [],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "build-shell",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "weekly-finalize",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["inserted"], 1)
            self.assertEqual(payload["weekly_gate"]["summary"]["gates_passed"], 3)
            report = root / "02_weekly-runs" / "20260528-20260603" / "03_generated" / "report_20260528-20260603.hwpx"
            self.assertTrue(report.exists())
            self.assertTrue(
                (root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "weekly-gate_20260528-20260603.json").exists()
            )
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# Weekly Finalize", markdown)
            self.assertIn("apply-candidates", markdown)
            self.assertIn("weekly-gate", markdown)

    def test_weekly_finalize_dry_run_does_not_write_report_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            profiles = root / "01_reference" / "program-style-profiles.json"
            output = Path(tmp) / "weekly-finalize-dry-run.json"
            markdown_output = Path(tmp) / "weekly-finalize-dry-run.md"
            workbook.parent.mkdir(parents=True)
            template.parent.mkdir(parents=True)
            candidates.mkdir(parents=True)
            profiles.parent.mkdir(parents=True, exist_ok=True)
            _write_workbook(workbook)
            _write_template(template)
            finalize_candidate_payload = _valid_candidate_payload()
            finalize_candidate_payload["program"] = {
                "source_date": "2026-05-28",
                "source_time": "06:50~07:50",
                "channel": "SampleSourceB",
                "program_title": "Sample Case(43회)",
            }
            finalize_candidate_payload["sections"]["problem_content"] = ["없음"]
            finalize_candidate_payload["validation"] = {"passed": True, "findings": []}
            candidates.joinpath("hwpx-insert-candidate_test.json").write_text(
                json.dumps(finalize_candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            profiles.write_text(
                json.dumps(
                    {
                        "profiles": [
                            {
                                "channel": "SampleSourceB",
                                "program_title_base": "Sample Case",
                                "report_blocks": 16,
                                "problem_blocks": 0,
                                "source_content": {"avg_lines": 6.0},
                                "common_rules": [],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "build-shell",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "weekly-finalize",
                    "--run-id",
                    "20260528-20260603",
                    "--dry-run",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            report_path = root / "02_weekly-runs" / "20260528-20260603" / "03_generated" / "report_20260528-20260603.hwpx"
            validation_path = root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "report-validation_20260528-20260603.json"
            weekly_gate_path = root / "02_weekly-runs" / "20260528-20260603" / "04_validation" / "weekly-gate_20260528-20260603.json"
            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertTrue(payload["dry_run"])
            self.assertEqual(payload["summary"]["inserted"], 1)
            self.assertFalse(report_path.exists())
            self.assertFalse(validation_path.exists())
            self.assertFalse(weekly_gate_path.exists())
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("Dry run: `true`", markdown)
            self.assertIn("Would write", markdown)

    def test_capture_pack_writes_capture_checklist_from_insert_ready_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            output = Path(tmp) / "capture-pack.json"
            markdown_output = Path(tmp) / "capture-pack.md"
            candidates.mkdir(parents=True)
            candidate_payload = _valid_candidate_payload()
            candidate_path = candidates / "hwpx-insert-candidate_lifetime_issue.json"
            candidate_payload["candidate_json_path"] = str(candidate_path)
            candidate_payload["validation"] = {"passed": True, "findings": []}
            candidates.joinpath("hwpx-insert-candidate_lifetime_issue.json").write_text(
                json.dumps(candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "capture-pack",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["summary"]["candidates"], 1)
            self.assertEqual(payload["summary"]["capture_items"], 1)
            item = payload["capture_items"][0]
            self.assertEqual(item["program"]["program_title"], "Case Study Weekly(741회)")
            self.assertEqual(item["report_time_range"], "<17:02~17:04>")
            self.assertEqual(item["source_time_range"], "<04:25~04:28>")
            self.assertEqual(item["quote"], "민감한 사건명을 그대로 공개함.")
            self.assertEqual(item["capture_status"], "pending")
            self.assertEqual(item["related_regulations"], ["자료검토에 관한 기준 제27조(품위 유지)"])
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# Capture Pack", markdown)
            self.assertIn("- [ ]", markdown)
            self.assertIn("<04:25~04:28>", markdown)
            self.assertIn('"민감한 사건명을 그대로 공개함."', markdown)
            self.assertIn("자료검토에 관한 기준 제27조(품위 유지)", markdown)

    def test_mark_capture_updates_capture_status_and_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            output = Path(tmp) / "capture-pack.json"
            markdown_output = Path(tmp) / "capture-pack.md"
            candidates.mkdir(parents=True)
            candidate_payload = _valid_candidate_payload()
            candidate_payload["validation"] = {"passed": True, "findings": []}
            candidates.joinpath("hwpx-insert-candidate_lifetime_issue.json").write_text(
                json.dumps(candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "capture-pack",
                        "--run-id",
                        "20260528-20260603",
                        "--output",
                        str(output),
                        "--markdown-output",
                        str(markdown_output),
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "mark-capture",
                    "--run-id",
                    "20260528-20260603",
                    "--capture-pack",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                    "--item",
                    "1",
                    "--status",
                    "captured",
                    "--note",
                    "캡처 완료",
                    "--updated-by",
                    "micael",
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            item = payload["capture_items"][0]
            self.assertEqual(item["capture_status"], "captured")
            self.assertEqual(item["capture_note"], "캡처 완료")
            self.assertEqual(item["capture_updated_by"], "micael")
            self.assertIn("capture_updated_at", item)
            self.assertEqual(payload["summary"]["capture_statuses"]["captured"], 1)
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("- [x] 1.", markdown)
            self.assertIn("Capture status: `captured`", markdown)
            self.assertIn("Note: 캡처 완료", markdown)

    def test_capture_review_updates_multiple_capture_decisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
            output = Path(tmp) / "capture-pack.json"
            markdown_output = Path(tmp) / "capture-pack.md"
            candidates.mkdir(parents=True)
            candidate_payload = _valid_candidate_payload()
            candidate_payload["validation"] = {"passed": True, "findings": []}
            candidate_payload["sections"]["problem_content"].extend(
                [
                    '<17:12~17:14> <14:25~14:28> "돈을 당장 보내라." 피해자 압박 발언을 직접 제시해 불안감을 자극적으로 부각할 소지가 있어 검토가 필요함',
                    "관련 기준: 자료검토에 관한 기준 제38조(범죄 및 약물묘사)",
                ]
            )
            candidates.joinpath("hwpx-insert-candidate_lifetime_issue.json").write_text(
                json.dumps(candidate_payload, ensure_ascii=False),
                encoding="utf-8",
            )
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "capture-pack",
                        "--run-id",
                        "20260528-20260603",
                        "--output",
                        str(output),
                        "--markdown-output",
                        str(markdown_output),
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "capture-review",
                    "--run-id",
                    "20260528-20260603",
                    "--capture-pack",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                    "--captured",
                    "1",
                    "--needs-review",
                    "2",
                    "--note",
                    "1번 캡처 완료, 2번 원본 재확인 필요",
                    "--updated-by",
                    "micael",
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            first, second = payload["capture_items"]
            self.assertEqual(first["capture_status"], "captured")
            self.assertEqual(second["capture_status"], "needs_review")
            self.assertEqual(first["capture_note"], "1번 캡처 완료, 2번 원본 재확인 필요")
            self.assertEqual(second["capture_updated_by"], "micael")
            self.assertEqual(payload["summary"]["capture_statuses"]["captured"], 1)
            self.assertEqual(payload["summary"]["capture_statuses"]["needs_review"], 1)
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("- [x] 1.", markdown)
            self.assertIn("Capture status: `needs_review`", markdown)
            self.assertIn("Note: 1번 캡처 완료, 2번 원본 재확인 필요", markdown)

    def test_final_submit_check_passes_when_report_and_captures_are_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _prepare_final_submit_workspace(tmp)
            output = Path(tmp) / "final-submit-check.json"
            markdown_output = Path(tmp) / "final-submit-check.md"
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "mark-capture",
                        "--run-id",
                        "20260528-20260603",
                        "--item",
                        "1",
                        "--status",
                        "captured",
                        "--note",
                        "캡처 완료",
                        "--updated-by",
                        "micael",
                    ]
                ),
                0,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "final-submit-check",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertTrue(payload["passed"])
            self.assertEqual(payload["summary"]["readiness_gate"], "weekly-finalize")
            self.assertEqual(payload["summary"]["capture_items"], 1)
            self.assertEqual(payload["summary"]["capture_statuses"]["captured"], 1)
            self.assertEqual(payload["summary"]["errors"], 0)
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# Final Submit Check", markdown)
            self.assertIn("Status: `PASS`", markdown)
            self.assertIn("weekly-finalize", markdown)
            self.assertIn("captured", markdown)

    def test_final_submit_check_fails_when_capture_items_are_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _prepare_final_submit_workspace(tmp)
            output = Path(tmp) / "final-submit-check.json"
            markdown_output = Path(tmp) / "final-submit-check.md"

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "final-submit-check",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 1)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertFalse(payload["passed"])
            finding_ids = {finding["id"] for finding in payload["findings"]}
            self.assertIn("capture_items_not_resolved", finding_ids)
            self.assertEqual(payload["summary"]["capture_statuses"]["pending"], 1)
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("capture_items_not_resolved", markdown)

    def test_weekly_status_summarizes_submission_blockers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = _prepare_final_submit_workspace(tmp)
            output = Path(tmp) / "weekly-status.json"
            markdown_output = Path(tmp) / "weekly-status.md"
            self.assertEqual(
                _run_cli(
                    [
                        "--workspace-root",
                        str(root),
                        "final-submit-check",
                        "--run-id",
                        "20260528-20260603",
                    ]
                ),
                1,
            )

            code = _run_cli(
                [
                    "--workspace-root",
                    str(root),
                    "weekly-status",
                    "--run-id",
                    "20260528-20260603",
                    "--output",
                    str(output),
                    "--markdown-output",
                    str(markdown_output),
                ]
            )

            self.assertEqual(code, 0)
            payload = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(payload["stage"], "capture_pending")
            self.assertFalse(payload["submission_ready"])
            self.assertEqual(payload["summary"]["candidates"], 1)
            self.assertEqual(payload["summary"]["insert_ready"], 1)
            self.assertEqual(payload["summary"]["capture_statuses"]["pending"], 1)
            self.assertEqual(payload["summary"]["unresolved_capture_items"], 1)
            self.assertIn("Resolve pending capture items", payload["next_actions"][0])
            markdown = markdown_output.read_text(encoding="utf-8")
            self.assertIn("# Weekly Status", markdown)
            self.assertIn("Stage: `capture_pending`", markdown)
            self.assertIn("pending: `1`", markdown)
            self.assertIn("final-submit-check", markdown)


def _run_cli(args):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        try:
            return main(args)
        except SystemExit as exc:
            return int(exc.code)


def _prepare_final_submit_workspace(tmp):
    root = Path(tmp) / "workspace"
    workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
    template = root / "01_reference" / "templates" / "review-template_blank-final2_2025.hwpx"
    candidates = root / "02_weekly-runs" / "20260528-20260603" / "06_review" / "candidates"
    profiles = root / "01_reference" / "program-style-profiles.json"
    workbook.parent.mkdir(parents=True)
    template.parent.mkdir(parents=True)
    candidates.mkdir(parents=True)
    profiles.parent.mkdir(parents=True, exist_ok=True)
    _write_workbook(workbook)
    _write_template(template)
    candidate_payload = _valid_candidate_payload()
    candidate_payload["program"] = {
        "source_date": "2026-05-28",
        "source_time": "06:50~07:50",
        "channel": "SampleSourceB",
        "program_title": "Sample Case(43회)",
    }
    candidate_payload["sections"]["problem_content"] = [
        '<06:53~06:55> <03:00~03:01> "특정 제품을 구매하세요" 특정 제품과 브랜드 구매를 직접 유도하며 판매처와 구매 행동을 반복적으로 부각해 과도한 광고효과로 인식될 소지가 있어 검토가 필요함',
        "관련 기준: 자료광고검토에 관한 기준 제46조(광고효과의 제한)",
    ]
    candidate_payload["validation"] = {"passed": True, "findings": []}
    candidates.joinpath("hwpx-insert-candidate_final_submit.json").write_text(
        json.dumps(candidate_payload, ensure_ascii=False),
        encoding="utf-8",
    )
    profiles.write_text(
        json.dumps(
            {
                "profiles": [
                    {
                        "channel": "SampleSourceB",
                        "program_title_base": "Sample Case",
                        "report_blocks": 4,
                        "problem_blocks": 2,
                        "source_content": {"avg_lines": 6.0},
                        "common_rules": [{"rule": "제46조(광고효과의 제한)", "count": 2}],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    for command in (
        ["--workspace-root", str(root), "build-shell", "--run-id", "20260528-20260603"],
        ["--workspace-root", str(root), "weekly-finalize", "--run-id", "20260528-20260603"],
        ["--workspace-root", str(root), "capture-pack", "--run-id", "20260528-20260603"],
    ):
        code = _run_cli(command)
        if code != 0:
            raise AssertionError(f"setup command failed with {code}: {command}")
    return root


def _valid_codex_response_text():
    return """○ 자료내용
- 테스트 자료의 오프닝 흐름을 정리함
- 진행자가 주요 화제를 소개한 내용을 정리함
- 중간 코너에서 다룬 사례를 정리함
- 후반부에 이어진 안내 내용을 정리함
- 마무리 발언과 다음 흐름을 정리함

○ 검토내용
- <06:53~06:55> <03:00~03:01> "문제 발언" 특정 제품과 브랜드 구매를 유도하는 광고효과 표현이 확인됨
- 관련 기준: 자료검토에 관한 기준 제27조
"""


def _valid_candidate_payload():
    return {
        "status": "approved",
        "insert_ready": True,
        "program": {
            "source_date": "2026-05-31",
            "channel": "SampleSourceA",
            "program_title": "Case Study Weekly(741회)",
        },
        "sections": {
            "source_content": [
                "샘플 사례의 배경과 자료 수집 경위를 설명함",
                "관련 당사자의 주장과 확인되지 않은 세부 정보를 구분해 설명함",
                "동생이 다친 뒤 민감 사건 고소로 이어진 과정과 부상 내용을 전달함",
                "커뮤니티 모금 사례의 금액과 사용처 의혹을 별도 사례로 다룸",
                "교육기관 관련 샘플 사례에서 이해관계자의 피해 주장을 소개함",
                "관계자들이 조사와 검증 절차를 거쳐야 한다는 흐름으로 마무리함",
            ],
            "problem_content": [
                '<17:02~17:04> <04:25~04:28> "민감한 사건명을 그대로 공개함." 샘플 사례를 다루는 과정에서 민감한 사건명과 확인되지 않은 피해 정황을 직접 제시해 과도한 인상을 줄 소지가 있어 검토가 필요함',
                "관련 기준: 자료검토에 관한 기준 제27조(품위 유지)",
            ],
        },
    }


def _write_sample_hwpx(path):
    with zipfile.ZipFile(path, "w") as zf:
        section = (
            '<root xmlns:hp="urn:test">'
            "<hp:p><hp:run><hp:t>○ 자료내용</hp:t></hp:run></hp:p>"
            "<hp:p><hp:run><hp:t>- 사람이 작성한 기준 자료내용 문장 길이를 참고함</hp:t></hp:run></hp:p>"
            "</root>"
        )
        zf.writestr("Contents/section0.xml", section.encode("utf-8"))


def _write_history_hwpx(path):
    with zipfile.ZipFile(path, "w") as zf:
        lines = [
            "검토기준 위반사항 및 특이사항",
            "프로그램명",
            "(부제명)",
            "SampleSourceA",
            "‘Case Study Weekly(739회)’",
            "○ 자료내용",
            "- 사건의 배경과 주요 제보 내용을 정리함",
            "- 취재진이 당사자 반론과 주변 진술을 확인하는 흐름을 전달함",
            "○ 검토내용",
            '- <18:59~19:02> "검증되지 않은 예측" 비과학적 내용을 사실처럼 다루어 객관성 검토가 필요함',
            "- 관련 기준: 자료검토에 관한 기준 제14조(객관성)",
        ]
        texts = "".join(f"<hp:p><hp:run><hp:t>{line}</hp:t></hp:run></hp:p>" for line in lines)
        zf.writestr("Contents/section0.xml", f'<root xmlns:hp="urn:test">{texts}</root>'.encode("utf-8"))


if __name__ == "__main__":
    unittest.main()
