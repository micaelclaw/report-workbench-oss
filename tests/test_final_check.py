import json
import tempfile
import unittest
from pathlib import Path

from report_workbench.final_check import run_final_check
from report_workbench.hwpx.builder import build_report_shell, write_validation_report
from report_workbench.hwpx.inserter import apply_insert_ready_candidates
from tests.test_hwpx_builder import _write_template
from tests.test_hwpx_inserter import _weekly_run, _write_candidate


class FinalCheckTest(unittest.TestCase):
    def test_run_final_check_passes_when_ready_candidate_is_inserted(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = _build_report_with_candidate(tmp)

            report = run_final_check(
                run_id="20260528-20260603",
                report_path=paths["report"],
                candidates_dir=paths["candidates"],
                validation_report_path=paths["validation"],
            )

            self.assertTrue(report["passed"])
            self.assertEqual(report["summary"]["insert_ready_candidates"], 1)
            self.assertEqual(report["summary"]["missing_candidate_lines"], 0)

    def test_run_final_check_fails_when_candidate_content_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            validation = Path(tmp) / "report-validation.json"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template(template)
            result = build_report_shell(template, shell, _weekly_run())
            write_validation_report(result.validation, validation)
            _write_candidate(candidates / "hwpx-insert-candidate_ready.json")

            report = run_final_check(
                run_id="20260528-20260603",
                report_path=shell,
                candidates_dir=candidates,
                validation_report_path=validation,
            )

            self.assertFalse(report["passed"])
            finding_ids = {finding["id"] for finding in report["findings"]}
            self.assertIn("candidate_content_missing", finding_ids)

    def test_run_final_check_requires_stored_validation_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = _build_report_with_candidate(tmp)

            report = run_final_check(
                run_id="20260528-20260603",
                report_path=paths["report"],
                candidates_dir=paths["candidates"],
                validation_report_path=Path(tmp) / "missing-validation.json",
            )

            self.assertFalse(report["passed"])
            finding_ids = {finding["id"] for finding in report["findings"]}
            self.assertIn("stored_validation_missing", finding_ids)

    def test_run_final_check_fails_when_problem_reason_is_too_thin(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            report_path = Path(tmp) / "report.hwpx"
            validation = Path(tmp) / "report-validation.json"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template(template)
            build_report_shell(template, shell, _weekly_run())
            _write_thin_problem_candidate(candidates / "hwpx-insert-candidate_ready.json")
            result = apply_insert_ready_candidates(shell, report_path, candidates)
            write_validation_report(result.validation, validation)

            report = run_final_check(
                run_id="20260528-20260603",
                report_path=report_path,
                candidates_dir=candidates,
                validation_report_path=validation,
            )

            self.assertFalse(report["passed"])
            finding_ids = {finding["id"] for finding in report["findings"]}
            self.assertIn("candidate_problem_reason_too_thin", finding_ids)


def _build_report_with_candidate(tmp):
    template = Path(tmp) / "template.hwpx"
    shell = Path(tmp) / "shell.hwpx"
    report = Path(tmp) / "report.hwpx"
    validation = Path(tmp) / "report-validation.json"
    candidates = Path(tmp) / "candidates"
    candidates.mkdir()
    _write_template(template)
    build_report_shell(template, shell, _weekly_run())
    _write_candidate(candidates / "hwpx-insert-candidate_ready.json")
    result = apply_insert_ready_candidates(shell, report, candidates)
    write_validation_report(result.validation, validation)
    return {
        "report": report,
        "validation": validation,
        "candidates": candidates,
    }


def _write_thin_problem_candidate(path):
    _write_candidate(path)

    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["sections"]["source_content"] = [
        "승인된 자료내용 첫 번째 줄을 충분한 길이로 삽입함",
        "승인된 자료내용 두 번째 줄을 충분한 길이로 삽입함",
        "승인된 자료내용 세 번째 줄을 충분한 길이로 삽입함",
        "승인된 자료내용 네 번째 줄을 충분한 길이로 삽입함",
        "승인된 자료내용 다섯 번째 줄을 충분한 길이로 삽입함",
        "승인된 자료내용 여섯 번째 줄을 충분한 길이로 삽입함",
    ]
    payload["sections"]["problem_content"] = [
        '<06:53~06:55> <03:00~03:01> "문제 발언" 광고 검토가 필요함',
        "관련 기준: 자료검토에 관한 기준 제27조",
    ]
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
