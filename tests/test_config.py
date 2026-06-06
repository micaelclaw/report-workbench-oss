import tempfile
import unittest
from pathlib import Path

from report_workbench.config import ConfigurationError, load_settings, validate_run_id


class ConfigTest(unittest.TestCase):
    def test_load_settings_from_workspace_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = load_settings(env={"REPORT_WORKBENCH_ROOT": tmp})

        self.assertEqual(settings.workspace_root, Path(tmp).resolve())
        self.assertTrue(str(settings.source_workbook).endswith("review-workbook.xlsx"))
        self.assertEqual(settings.timestamp_context_minutes, 2)
        self.assertEqual(settings.drafting_mode, "review")
        self.assertEqual(settings.drafting_adapter, "local")

    def test_missing_workspace_root_is_clear_error(self):
        with self.assertRaisesRegex(ConfigurationError, "REPORT_WORKBENCH_ROOT is required"):
            load_settings(env={})

    def test_missing_workspace_directory_is_clear_error(self):
        with self.assertRaisesRegex(ConfigurationError, "workspace root does not exist"):
            load_settings(env={"REPORT_WORKBENCH_ROOT": "/path/that/does/not/exist"})

    def test_validate_run_id(self):
        self.assertEqual(validate_run_id("20260528-20260603"), "20260528-20260603")
        with self.assertRaises(ConfigurationError):
            validate_run_id("2026-05-28")


if __name__ == "__main__":
    unittest.main()
