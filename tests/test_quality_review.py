import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from report_workbench.quality import extract_hwpx_text, review_candidate_quality, run_quality_review


class QualityReviewTest(unittest.TestCase):
    def test_extract_hwpx_text_reads_report_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "sample.hwpx"
            _write_hwpx(report, ["○ 자료내용", "- 사람이 작성한 자료내용 예시를 확인함"])

            text = extract_hwpx_text(report)

        self.assertIn("○ 자료내용", text)
        self.assertIn("사람이 작성한 자료내용 예시를 확인함", text)

    def test_review_candidate_flags_thin_problem_reason(self):
        candidate = _candidate(
            problem_content=[
                '<17:02~17:04> <04:25~04:28> "민감한 사건명을 그대로 공개함." 검토가 필요함',
                "관련 기준: 자료검토에 관한 기준 제27조(품위 유지)",
            ]
        )

        report = review_candidate_quality(candidate)

        self.assertFalse(report["passed"])
        self.assertIn("problem_reason_too_thin", {finding["id"] for finding in report["findings"]})

    def test_review_candidate_passes_dense_problem_reason(self):
        candidate = _candidate()

        report = review_candidate_quality(candidate)

        self.assertTrue(report["passed"])
        self.assertFalse([finding for finding in report["findings"] if finding["severity"] == "error"])

    def test_run_quality_review_loads_candidates_and_sample_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates"
            samples = Path(tmp) / "samples"
            candidates.mkdir()
            samples.mkdir()
            (candidates / "hwpx-insert-candidate_test.json").write_text(
                json.dumps(_candidate(), ensure_ascii=False),
                encoding="utf-8",
            )
            _write_hwpx(samples / "sample-report_2026.hwpx", ["○ 자료내용", "- 사람이 작성한 기준 문장 길이를 참고함"])

            report = run_quality_review(candidates_dir=candidates, sample_report_paths=list(samples.glob("*.hwpx")))

        self.assertTrue(report["passed"])
        self.assertEqual(report["summary"]["candidates"], 1)
        self.assertEqual(report["summary"]["sample_reports"], 1)
        self.assertEqual(report["summary"]["errors"], 0)


def _candidate(problem_content=None):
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
            "problem_content": problem_content
            or [
                '<17:02~17:04> <04:25~04:28> "민감한 사건명을 그대로 공개함." 샘플 사례를 다루는 과정에서 민감한 사건명과 확인되지 않은 피해 정황을 직접 제시해 과도한 인상을 줄 소지가 있어 검토가 필요함',
                "관련 기준: 자료검토에 관한 기준 제27조(품위 유지)",
            ],
        },
    }


def _write_hwpx(path, lines):
    texts = "".join(f"<hp:p><hp:run><hp:t>{line}</hp:t></hp:run></hp:p>" for line in lines)
    section = f'<root xmlns:hp="urn:test">{texts}</root>'
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("Contents/section0.xml", section.encode("utf-8"), compress_type=zipfile.ZIP_STORED)


if __name__ == "__main__":
    unittest.main()
