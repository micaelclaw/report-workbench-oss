import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from report_workbench.workspace import classify_files, classify_kind


class WorkspaceTest(unittest.TestCase):
    def test_classify_known_artifact_kinds(self):
        self.assertEqual(classify_kind(Path("review registry.xlsx")), "source-workbook")
        self.assertEqual(classify_kind(Path("review-report.skill")), "legacy-skill")
        self.assertEqual(classify_kind(Path("자료검토에 관한 기준.md")), "regulation")
        self.assertEqual(classify_kind(Path("스크립트 요약 마스터.md")), "prompt")
        self.assertEqual(classify_kind(Path("Sample Case(43회).txt")), "matched-transcript")
        self.assertEqual(
            classify_kind(Path("(20260528-20260603)_SampleSourceB.hwpx")),
            "final-report",
        )
        self.assertEqual(classify_kind(Path("2026 보고서 기준 샘플.hwpx")), "sample-report")
        self.assertEqual(classify_kind(Path("올해 리포트.hwpx")), "sample-report")
        self.assertEqual(classify_kind(Path("자료검토 양식.hwpx")), "hwpx-template")

    def test_classification_dry_run_preserves_source_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "to-classify"
            root = Path(tmp) / "workspace"
            source.mkdir()
            root.mkdir()
            transcript = source / "Sample Case(43회).txt"
            transcript.write_text("hello", encoding="utf-8")

            manifest = classify_files(
                source,
                root,
                apply=False,
                now=datetime(2026, 6, 2, tzinfo=timezone.utc),
            )

            self.assertEqual(len(manifest.entries), 1)
            self.assertEqual(manifest.entries[0].action, "dry-run")
            self.assertTrue(manifest.entries[0].target_path.name.endswith("_ep0043.txt"))
            self.assertTrue(transcript.exists())

    def test_classification_apply_moves_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "to-classify"
            root = Path(tmp) / "workspace"
            source.mkdir()
            root.mkdir()
            workbook = source / "review registry.xlsx"
            workbook.write_bytes(b"fake")

            manifest = classify_files(source, root, apply=True)
            target = manifest.entries[0].target_path

            self.assertFalse(workbook.exists())
            self.assertTrue(target.exists())
            self.assertEqual(target.name, "review-workbook.xlsx")

    def test_apply_manifest_uses_deduped_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "to-classify"
            root = Path(tmp) / "workspace"
            existing_dir = root / "03_registry" / "sheets"
            source.mkdir()
            existing_dir.mkdir(parents=True)
            (existing_dir / "review-workbook.xlsx").write_bytes(b"old")
            workbook = source / "review registry.xlsx"
            workbook.write_bytes(b"new")

            manifest = classify_files(source, root, apply=True)
            target = manifest.entries[0].target_path

            self.assertEqual(target.name, "review-workbook_2.xlsx")
            self.assertTrue(target.exists())

    def test_sample_report_upload_moves_to_reference_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "to-classify"
            root = Path(tmp) / "workspace"
            source.mkdir()
            root.mkdir()
            report = source / "2026 보고서 기준 샘플.hwpx"
            report.write_bytes(b"fake")

            manifest = classify_files(source, root, apply=True)
            target = manifest.entries[0].target_path

            self.assertFalse(report.exists())
            self.assertEqual(manifest.entries[0].kind, "sample-report")
            self.assertEqual(target.parent, (root / "01_reference" / "sample-reports").resolve())
            self.assertTrue(target.name.startswith("sample-report_"))
            self.assertTrue(target.exists())


if __name__ == "__main__":
    unittest.main()
