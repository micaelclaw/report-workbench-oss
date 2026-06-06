import unittest
from datetime import date, datetime, timezone
from pathlib import Path

from report_workbench.matching import (
    TranscriptMatch,
    UnmatchedTranscript,
    extract_episode,
    match_transcript,
    normalize_title_for_match,
)
from report_workbench.models import ProgramRow


class MatchingTest(unittest.TestCase):
    def test_normalize_ignores_subtitle_replay_prefix_and_spaces(self):
        source = "[특집] 파워인터뷰 화제인(224회)<큐비트시큐리티 대표>(재)"

        self.assertEqual(normalize_title_for_match(source), "파워인터뷰화제인(224회)")

    def test_extract_episode(self):
        self.assertEqual(extract_episode("Daily Review 5(1642회).txt"), 1642)

    def test_workbook_subtitle_matches_transcript_without_subtitle(self):
        result = match_transcript(
            Path("파워인터뷰 화제인(224회).txt"),
            [
                _program(
                    "파워인터뷰 화제인(224회)<큐비트시큐리티 신승민 대표>",
                    date(2026, 5, 29),
                )
            ],
        )

        self.assertIsInstance(result, TranscriptMatch)
        self.assertEqual(result.program.source_date, date(2026, 5, 29))

    def test_modified_date_resolves_repeated_title_across_weeks(self):
        result = match_transcript(
            Path("내일을 여는 지혜(31회).txt"),
            [
                _program("내일을 여는 지혜(31회)", date(2026, 5, 16)),
                _program("내일을 여는 지혜(31회)", date(2026, 5, 23)),
            ],
            modified_at=datetime(2026, 5, 24, tzinfo=timezone.utc),
        )

        self.assertIsInstance(result, TranscriptMatch)
        self.assertEqual(result.program.source_date, date(2026, 5, 23))
        self.assertEqual(result.reason, "modified date weekly tie-breaker")

    def test_ambiguous_without_tie_breaker_is_not_guessed(self):
        result = match_transcript(
            Path("내일을 여는 지혜(31회).txt"),
            [
                _program("내일을 여는 지혜(31회)", date(2026, 5, 16)),
                _program("내일을 여는 지혜(31회)", date(2026, 5, 23)),
            ],
        )

        self.assertIsInstance(result, UnmatchedTranscript)
        self.assertEqual(len(result.candidate_programs), 2)

    def test_split_part_suffix_stays_matchable(self):
        result = match_transcript(
            Path("외바늘 시즌2(84회)_1.txt"),
            [_program("외바늘 시즌2(84회)", date(2026, 5, 26))],
        )

        self.assertIsInstance(result, TranscriptMatch)

    def test_renamed_english_file_can_match_with_original_name(self):
        result = match_transcript(
            Path("transcript_20260529_reviewdesk_power-interview-hot-person_ep0224.txt"),
            [
                _program(
                    "파워인터뷰 화제인(224회)<큐비트시큐리티 신승민 대표>",
                    date(2026, 5, 29),
                )
            ],
            original_name="파워인터뷰 화제인(224회).txt",
        )

        self.assertIsInstance(result, TranscriptMatch)


def _program(title, source_date):
    return ProgramRow(
        source_date=source_date,
        source_time="06:50~07:50",
        duration_minutes=60,
        daily_cumulative_minutes=60,
        source_detail="본방",
        channel="ReviewDesk",
        program_title=title,
        program_type="경제",
        planner="-",
        director="-",
        cast="-",
        writer="-",
        producer="-",
        rating="전체관람가",
        overview="-",
        source_row=2,
    )


if __name__ == "__main__":
    unittest.main()
