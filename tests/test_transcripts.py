import unittest

from report_workbench.transcripts import parse_transcript


class TranscriptTest(unittest.TestCase):
    def test_parse_seconds_ranges(self):
        result = parse_transcript("[0.00s -> 11.68s] 첫 문장\n[12s -> 18s] 둘째 문장")

        self.assertEqual(len(result.segments), 2)
        self.assertEqual(result.segments[0].start_seconds, 0.0)
        self.assertEqual(result.segments[0].end_seconds, 11.68)
        self.assertEqual(result.segments[0].text, "첫 문장")
        self.assertEqual(result.warnings, [])

    def test_unparseable_lines_are_warnings(self):
        result = parse_transcript("타임스탬프 없음")

        self.assertEqual(result.segments, [])
        self.assertEqual(result.warnings, ["line 1: unparseable timestamp"])

    def test_end_before_start_is_warning(self):
        result = parse_transcript("[20s -> 10s] 잘못된 구간")

        self.assertEqual(result.segments, [])
        self.assertEqual(result.warnings, ["line 1: end timestamp before start"])


if __name__ == "__main__":
    unittest.main()

