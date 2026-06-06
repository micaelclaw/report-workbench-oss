import unittest
import unicodedata
from pathlib import Path

from report_workbench.naming import normalize_filename, slugify, working_name_for


class NamingTest(unittest.TestCase):
    def test_unicode_normalization_uses_nfc(self):
        decomposed = unicodedata.normalize("NFD", "review registry.xlsx")

        self.assertEqual(normalize_filename(decomposed), "review registry.xlsx")

    def test_known_regulation_gets_english_name(self):
        name = working_name_for("regulation", Path("자료검토에 관한 기준.md"))

        self.assertEqual(name, "regulation_source-review.md")

    def test_transcript_name_has_stable_ascii_fallback_and_episode(self):
        name = working_name_for("matched-transcript", Path("Sample Case(43회).txt"))

        self.assertTrue(name.startswith("transcript_"))
        self.assertTrue(name.endswith("_ep0043.txt"))

    def test_slugify_keeps_existing_ascii_words(self):
        self.assertEqual(slugify("Daily Review 5"), "daily-review-5")


if __name__ == "__main__":
    unittest.main()
