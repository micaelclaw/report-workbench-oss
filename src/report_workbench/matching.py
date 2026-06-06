"""Transcript-to-program matching helpers."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

from .models import ProgramRow
from .weekly import week_range_for


@dataclass(frozen=True)
class TranscriptMatch:
    """A successful transcript match."""

    transcript_path: Path
    program: ProgramRow
    reason: str


@dataclass(frozen=True)
class UnmatchedTranscript:
    """A transcript that could not be matched safely."""

    transcript_path: Path
    reason: str
    candidate_programs: List[ProgramRow]


@dataclass(frozen=True)
class MatchBatch:
    """Batch matching result."""

    matches: List[TranscriptMatch]
    unmatched: List[UnmatchedTranscript]


def normalize_title_for_match(title: str) -> str:
    """Normalize titles while preserving enough identity for matching."""

    text = unicodedata.normalize("NFC", str(title or ""))
    text = re.sub(r"^\[[^\]]+\]\s*", "", text)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"\(\s*재\s*\)", "", text)
    text = re.sub(r"[_-]part\d+$", "", text, flags=re.IGNORECASE)
    text = re.sub(r"_\d+$", "", text)
    text = re.sub(r"\s+", "", text)
    return text.lower()


def extract_episode(title: str) -> Optional[int]:
    match = re.search(r"\((\d+)\s*회\)", unicodedata.normalize("NFC", str(title or "")))
    return int(match.group(1)) if match else None


def match_transcripts(
    transcript_paths: Iterable[Path],
    programs: Sequence[ProgramRow],
    *,
    modified_at: Optional[dict[Path, datetime]] = None,
    original_names: Optional[dict[Path, str]] = None,
) -> MatchBatch:
    """Match transcript files to workbook program rows."""

    matches: List[TranscriptMatch] = []
    unmatched: List[UnmatchedTranscript] = []
    modified_at = modified_at or {}
    original_names = original_names or {}

    for transcript_path in sorted(Path(path) for path in transcript_paths):
        result = match_transcript(
            transcript_path,
            programs,
            modified_at=modified_at.get(transcript_path),
            original_name=original_names.get(transcript_path),
        )
        if isinstance(result, TranscriptMatch):
            matches.append(result)
        else:
            unmatched.append(result)
    return MatchBatch(matches=matches, unmatched=unmatched)


def match_transcript(
    transcript_path: Path,
    programs: Sequence[ProgramRow],
    *,
    modified_at: Optional[datetime] = None,
    original_name: Optional[str] = None,
) -> TranscriptMatch | UnmatchedTranscript:
    """Match one transcript path to exactly one program row, or explain why not."""

    transcript_path = Path(transcript_path)
    match_name = original_name or transcript_path.stem
    transcript_title = normalize_title_for_match(Path(match_name).stem)
    transcript_episode = extract_episode(match_name)

    candidates = [
        program
        for program in programs
        if normalize_title_for_match(program.program_title) == transcript_title
    ]
    if transcript_episode is not None:
        episode_candidates = [
            program
            for program in candidates
            if extract_episode(program.program_title) == transcript_episode
        ]
        if episode_candidates:
            candidates = episode_candidates

    if not candidates:
        return UnmatchedTranscript(transcript_path, "no workbook title candidate", [])
    if len(candidates) == 1:
        return TranscriptMatch(transcript_path, candidates[0], "unique normalized title")

    dated = _filter_by_modified_week(candidates, modified_at)
    if len(dated) == 1:
        return TranscriptMatch(transcript_path, dated[0], "modified date weekly tie-breaker")
    if len(dated) > 1:
        candidates = dated

    prefixed = _filter_by_bracket_prefix(match_name, candidates)
    if len(prefixed) == 1:
        return TranscriptMatch(transcript_path, prefixed[0], "bracket prefix tie-breaker")

    return UnmatchedTranscript(transcript_path, "ambiguous workbook candidates", list(candidates))


def _filter_by_modified_week(
    candidates: Sequence[ProgramRow],
    modified_at: Optional[datetime],
) -> List[ProgramRow]:
    if modified_at is None:
        return []
    modified_date = modified_at.date()
    return [
        program
        for program in candidates
        if _date_in_week(modified_date, program.source_date)
    ]


def _date_in_week(target: date, source_date: date) -> bool:
    week = week_range_for(source_date)
    return week.start <= target <= week.end


def _filter_by_bracket_prefix(stem: str, candidates: Sequence[ProgramRow]) -> List[ProgramRow]:
    match = re.match(r"^\[([^\]]+)\]", unicodedata.normalize("NFC", stem))
    if not match:
        return []
    prefix = normalize_title_for_match(match.group(1))
    return [
        program
        for program in candidates
        if prefix and prefix in normalize_title_for_match(program.program_title)
    ]
