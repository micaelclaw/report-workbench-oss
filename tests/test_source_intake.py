import tempfile
import unittest
from pathlib import Path

from report_workbench.source_intake import classify_transcript_sources
from tests.test_workbook import _write_workbook


class SourceIntakeTest(unittest.TestCase):
    def test_new_transcript_moves_to_weekly_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "workspace"
            source = Path(tmp) / "to-classify"
            workbook = root / "03_registry" / "sheets" / "review-workbook.xlsx"
            source.mkdir()
            workbook.parent.mkdir(parents=True)
            _write_workbook(workbook)
            transcript = source / "Daily Review 5(1642회).txt"
            transcript.write_text("[0s -> 1s] 테스트", encoding="utf-8")

            manifest = classify_transcript_sources(source, root, workbook, apply=True)

            entry = manifest.entries[0]
            self.assertEqual(entry.action, "moved-to-weekly-source")
            self.assertFalse(transcript.exists())
            self.assertTrue(entry.target_path.exists())
            self.assertEqual(entry.target_path.name, "transcript_20260601_reviewdesk_daily-review-5_ep1642.txt")

    def test_exact_duplicate_upload_is_deleted(self):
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

            manifest = classify_transcript_sources(source, root, workbook, apply=True)

            self.assertEqual(manifest.entries[0].action, "duplicate-deleted")
            self.assertFalse(transcript.exists())
            self.assertEqual(target.read_text(encoding="utf-8"), "same")

    def test_changed_existing_target_replaces_canonical_and_archives_old(self):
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
            transcript.write_text("new", encoding="utf-8")
            target.write_text("old", encoding="utf-8")

            manifest = classify_transcript_sources(source, root, workbook, apply=True)

            entry = manifest.entries[0]
            self.assertEqual(entry.action, "updated-canonical")
            self.assertEqual(target.read_text(encoding="utf-8"), "new")
            self.assertTrue(entry.archive_path.exists())
            self.assertEqual(entry.archive_path.read_text(encoding="utf-8"), "old")


if __name__ == "__main__":
    unittest.main()
