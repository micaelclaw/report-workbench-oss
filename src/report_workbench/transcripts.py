"""Transcript parsing helpers."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List


SECONDS_RANGE_RE = re.compile(
    r"^\s*\[(?P<start>\d+(?:\.\d+)?)s\s*->\s*(?P<end>\d+(?:\.\d+)?)s\]\s*(?P<text>.*)$"
)


@dataclass(frozen=True)
class TranscriptSegment:
    """One timestamped transcript segment."""

    start_seconds: float
    end_seconds: float
    text: str
    line_number: int


@dataclass(frozen=True)
class TranscriptParseResult:
    """Parsed transcript segments and warnings."""

    segments: List[TranscriptSegment]
    warnings: List[str]


def parse_transcript(text: str) -> TranscriptParseResult:
    """Parse transcript text containing seconds-based timestamp ranges."""

    segments: List[TranscriptSegment] = []
    warnings: List[str] = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        match = SECONDS_RANGE_RE.match(line)
        if not match:
            warnings.append(f"line {line_number}: unparseable timestamp")
            continue
        start = float(match.group("start"))
        end = float(match.group("end"))
        if end < start:
            warnings.append(f"line {line_number}: end timestamp before start")
            continue
        segments.append(
            TranscriptSegment(
                start_seconds=start,
                end_seconds=end,
                text=match.group("text").strip(),
                line_number=line_number,
            )
        )

    return TranscriptParseResult(segments=segments, warnings=warnings)

