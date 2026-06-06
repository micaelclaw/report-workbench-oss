import json
import re
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path

from report_workbench.hwpx.builder import build_report_shell
from report_workbench.hwpx.inserter import (
    HwpxInsertionError,
    apply_insert_ready_candidates,
    load_insert_ready_candidates,
)
from report_workbench.models import WeeklyRun
from tests.test_hwpx_builder import _program, _write_template


class HwpxInserterTest(unittest.TestCase):
    def test_apply_insert_ready_candidates_replaces_matching_audit_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            output = Path(tmp) / "report.hwpx"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template(template)
            build_report_shell(template, shell, _weekly_run())
            _write_candidate(candidates / "hwpx-insert-candidate_ready.json")
            _write_candidate(
                candidates / "hwpx-insert-candidate_not-ready.json",
                status="needs_review",
                insert_ready=False,
            )

            result = apply_insert_ready_candidates(shell, output, candidates)

            with zipfile.ZipFile(output) as zf:
                section = zf.read("Contents/section0.xml").decode("utf-8")
            self.assertTrue(result.validation.passed)
            self.assertEqual(result.summary["inserted"], 1)
            self.assertEqual(result.summary["violation_summaries"], 1)
            self.assertIn("승인된 자료내용 첫 번째 줄을 삽입함", section)
            problem_line = (
                '&lt;06:53~06:55&gt; &lt;03:00~03:01&gt; "문제 발언" 제품과 브랜드 구매 유도 표현이 반복되어 일반 정보 제공을 '
                "넘어 과도한 광고효과로 인식될 소지가 있어 확인됨"
            )
            self.assertEqual(section.count(problem_line), 2)
            self.assertEqual(len(re.findall(r"<hp:p\b[^>]*>.*?" + re.escape(problem_line), section, re.DOTALL)), 2)
            self.assertEqual(section.count("검토기준 위반사항 및 특이사항"), 1)
            self.assertEqual(section.count("방 송 심 의 일 지"), 2)
            violation_summary = section.split("방 송 심 의 일 지", 1)[0]
            violation_block = violation_summary[violation_summary.find("검토기준 위반사항") :]
            self.assertRegex(violation_summary, r'<hp:p\b[^>]*pageBreak="1"[^>]*>.*?검토기준 위반사항')
            self.assertNotIn("<hp:lineBreak/>", violation_block)
            self.assertNotIn("승인된 자료내용 첫 번째 줄을 삽입함", violation_summary)
            self.assertNotIn("프로그램 개요", violation_summary)
            audit_block = section.split("방 송 심 의 일 지", 1)[1].split("방 송 심 의 일 지", 1)[0]
            self.assertNotIn("<hp:lineBreak/>", audit_block)
            self.assertEqual(len(re.findall(r"<hp:p\b[^>]*>.*?승인된 자료내용", audit_block, re.DOTALL)), 5)
            self.assertNotIn("검토의견", section)
            self.assertNotIn("승인된 검토의견을 삽입함", section)
            self.assertEqual(section.count("승인된 자료내용 첫 번째 줄을 삽입함"), 1)
            self.assertEqual(section.count("- 해당 프로그램의 자료 내용 설명"), 1)

    def test_apply_insert_ready_candidates_removes_blank_violation_template_without_issues(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            output = Path(tmp) / "report.hwpx"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template(template)
            build_report_shell(template, shell, _weekly_run())
            _write_candidate(
                candidates / "hwpx-insert-candidate_ready.json",
                problem_content=["없음"],
            )

            result = apply_insert_ready_candidates(shell, output, candidates)

            with zipfile.ZipFile(output) as zf:
                section = zf.read("Contents/section0.xml").decode("utf-8")
            self.assertTrue(result.validation.passed)
            self.assertEqual(result.summary["violation_summaries"], 0)
            self.assertNotIn("검토기준 위반사항", section)
            self.assertEqual(section.count("방 송 심 의 일 지"), 2)

    def test_apply_insert_ready_candidates_uses_hanging_bullet_paragraph_styles(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            output = Path(tmp) / "report.hwpx"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template_with_header(template)
            build_report_shell(template, shell, _weekly_run())
            _write_candidate(candidates / "hwpx-insert-candidate_ready.json")

            result = apply_insert_ready_candidates(shell, output, candidates)

            with zipfile.ZipFile(output) as zf:
                header = zf.read("Contents/header.xml").decode("utf-8")
                section = zf.read("Contents/section0.xml").decode("utf-8")
            self.assertTrue(result.validation.passed)
            self.assertIn('<hh:paraProperties itemCnt="2">', header)
            hanging_ids = _hanging_para_ids(header)
            self.assertTrue(hanging_ids)
            overview_paragraph = _paragraph_containing(section, "- 프로그램 개요")
            source_paragraph = _paragraph_containing(section, "승인된 자료내용 첫 번째 줄을 삽입함")
            problem_paragraph = _paragraph_containing(section, '"문제 발언" 제품과 브랜드 구매 유도 표현')
            self.assertIn(_para_id(overview_paragraph), hanging_ids)
            self.assertIn(_para_id(source_paragraph), hanging_ids)
            self.assertIn(_para_id(problem_paragraph), hanging_ids)

    def test_load_insert_ready_candidates_filters_unapproved_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_candidate(candidates / "hwpx-insert-candidate_ready.json")
            _write_candidate(
                candidates / "hwpx-insert-candidate_needs-review.json",
                status="needs_review",
                insert_ready=False,
            )
            _write_candidate(
                candidates / "hwpx-insert-candidate_failed.json",
                validation_passed=False,
            )

            ready = load_insert_ready_candidates(candidates)

            self.assertEqual(len(ready), 1)
            self.assertEqual(ready[0]["status"], "approved")

    def test_apply_insert_ready_candidates_requires_ready_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "template.hwpx"
            shell = Path(tmp) / "shell.hwpx"
            output = Path(tmp) / "report.hwpx"
            candidates = Path(tmp) / "candidates"
            candidates.mkdir()
            _write_template(template)
            build_report_shell(template, shell, _weekly_run())

            with self.assertRaises(HwpxInsertionError):
                apply_insert_ready_candidates(shell, output, candidates)


def _weekly_run():
    return WeeklyRun(
        run_id="20260528-20260603",
        start_date=date(2026, 5, 28),
        end_date=date(2026, 6, 3),
        programs=[
            _program("Sample Case(43회)", date(2026, 5, 28), 60, 60),
            _program("Daily Review 5(1642회)", date(2026, 6, 1), 40, 100),
        ],
    )


def _write_candidate(path, *, status="approved", insert_ready=True, validation_passed=True, problem_content=None):
    if problem_content is None:
        problem_content = [
            '<06:53~06:55> <03:00~03:01> "문제 발언" 제품과 브랜드 구매 유도 표현이 반복되어 일반 정보 제공을 넘어 과도한 광고효과로 인식될 소지가 있어 확인됨',
            "관련 기준: 자료검토에 관한 기준 제27조",
        ]
    path.write_text(
        json.dumps(
            {
                "run_id": "20260528-20260603",
                "status": status,
                "insert_ready": insert_ready,
                "program": {
                    "source_date": "2026-05-28",
                    "source_time": "06:50~07:50",
                    "channel": "ReviewDesk",
                    "program_title": "Sample Case(43회)",
                },
                "sections": {
                    "source_content": [
                        "승인된 자료내용 첫 번째 줄을 삽입함",
                        "승인된 자료내용 두 번째 줄을 삽입함",
                        "승인된 자료내용 세 번째 줄을 삽입함",
                        "승인된 자료내용 네 번째 줄을 삽입함",
                        "승인된 자료내용 다섯 번째 줄을 삽입함",
                    ],
                    "problem_content": problem_content,
                    "review_opinion": [
                        "승인된 검토의견을 삽입함",
                        "원문 기준으로 최종 반영 여부를 판단해야 함",
                    ],
                },
                "validation": {"passed": validation_passed, "findings": []},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_template_with_header(path):
    _write_template(path)
    with zipfile.ZipFile(path, "a") as zf:
        zf.writestr("Contents/header.xml", _header().encode("utf-8"), compress_type=zipfile.ZIP_STORED)


def _header():
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        '<hh:head xmlns:hh="urn:test-head" xmlns:hc="urn:test-core">'
        '<hh:paraProperties itemCnt="1">'
        '<hh:paraPr id="17" tabPrIDRef="0">'
        '<hh:margin>'
        '<hc:intent value="-900" unit="HWPUNIT"/>'
        '<hc:left value="0" unit="HWPUNIT"/>'
        '<hc:right value="0" unit="HWPUNIT"/>'
        '<hc:prev value="0" unit="HWPUNIT"/>'
        '<hc:next value="0" unit="HWPUNIT"/>'
        '</hh:margin>'
        '</hh:paraPr>'
        '</hh:paraProperties>'
        "</hh:head>"
    )


def _hanging_para_ids(header):
    ids = set()
    for match in re.finditer(r'<hh:paraPr\b[^>]*\bid="([^"]+)".*?</hh:paraPr>', header, re.DOTALL):
        para = match.group(0)
        if '<hc:intent value="-1000"' in para and '<hc:left value="0"' in para:
            ids.add(match.group(1))
    return ids


def _paragraph_containing(section, text):
    for match in re.finditer(r"<hp:p\b[^>]*>.*?</hp:p>", section, re.DOTALL):
        paragraph = match.group(0)
        if text in paragraph:
            return paragraph
    raise AssertionError(f"paragraph not found: {text}")


def _para_id(paragraph):
    match = re.search(r'paraPrIDRef="([^"]+)"', paragraph)
    if not match:
        raise AssertionError("paragraph has no paraPrIDRef")
    return match.group(1)


if __name__ == "__main__":
    unittest.main()
