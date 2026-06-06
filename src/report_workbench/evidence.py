"""Evidence packet creation from timestamped transcripts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

from .models import ProgramRow
from .timestamps import report_time_range
from .transcripts import parse_transcript


@dataclass(frozen=True)
class EvidenceSegment:
    """One compact transcript evidence segment."""

    line_number: int
    source_start_seconds: float
    source_end_seconds: float
    report_time_range: str
    source_time_range: str
    text: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "line_number": self.line_number,
            "source_start_seconds": self.source_start_seconds,
            "source_end_seconds": self.source_end_seconds,
            "report_time_range": self.report_time_range,
            "source_time_range": self.source_time_range,
            "text": self.text,
        }


@dataclass(frozen=True)
class EvidencePacket:
    """Workbook metadata plus compact transcript evidence."""

    transcript_path: Path
    channel: str
    program_title: str
    program_type: str
    source_date: str
    source_time: str
    overview: str
    segments: List[EvidenceSegment]
    parse_warnings: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "transcript_path": str(self.transcript_path),
            "channel": self.channel,
            "program_title": self.program_title,
            "program_type": self.program_type,
            "source_date": self.source_date,
            "source_time": self.source_time,
            "overview": self.overview,
            "segments": [segment.to_dict() for segment in self.segments],
            "parse_warnings": self.parse_warnings,
        }


def build_evidence_packet(
    program: ProgramRow,
    transcript_path: Path,
    transcript_text: str,
    *,
    context_minutes: int = 2,
) -> EvidencePacket:
    """Parse transcript text and attach deterministic report time ranges."""

    parsed = parse_transcript(transcript_text)
    segments = []
    for segment in parsed.segments:
        time_range = report_time_range(
            source_date=program.source_date,
            source_time=program.source_time,
            source_start_seconds=segment.start_seconds,
            source_end_seconds=segment.end_seconds,
            duration_minutes=program.duration_minutes,
            context_minutes=context_minutes,
        )
        segments.append(
            EvidenceSegment(
                line_number=segment.line_number,
                source_start_seconds=segment.start_seconds,
                source_end_seconds=segment.end_seconds,
                report_time_range=time_range.display,
                source_time_range=time_range.source_display,
                text=segment.text,
            )
        )
    return EvidencePacket(
        transcript_path=Path(transcript_path),
        channel=program.channel,
        program_title=program.program_title,
        program_type=program.program_type,
        source_date=program.source_date.isoformat(),
        source_time=program.source_time,
        overview=program.overview,
        segments=segments,
        parse_warnings=parsed.warnings,
    )
