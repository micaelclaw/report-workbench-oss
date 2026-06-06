"""Shared domain models for report workflow automation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ProgramRow:
    """One row from the weekly source log sheet."""

    source_date: date
    source_time: str
    duration_minutes: int
    daily_cumulative_minutes: int
    source_detail: str
    channel: str
    program_title: str
    program_type: str
    planner: str
    director: str
    cast: str
    writer: str
    producer: str
    rating: str
    overview: str
    source_row: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_date": self.source_date.isoformat(),
            "source_time": self.source_time,
            "duration_minutes": self.duration_minutes,
            "daily_cumulative_minutes": self.daily_cumulative_minutes,
            "source_detail": self.source_detail,
            "channel": self.channel,
            "program_title": self.program_title,
            "program_type": self.program_type,
            "planner": self.planner,
            "director": self.director,
            "cast": self.cast,
            "writer": self.writer,
            "producer": self.producer,
            "rating": self.rating,
            "overview": self.overview,
            "source_row": self.source_row,
        }


@dataclass(frozen=True)
class WeeklyRun:
    """A Thursday-to-Wednesday reporting run."""

    run_id: str
    start_date: date
    end_date: date
    programs: List[ProgramRow] = field(default_factory=list)

    def to_manifest(self) -> Dict[str, Any]:
        channels: Dict[str, int] = {}
        total_minutes = 0
        for program in self.programs:
            channels[program.channel] = channels.get(program.channel, 0) + 1
            total_minutes += program.duration_minutes

        return {
            "run_id": self.run_id,
            "start_date": self.start_date.isoformat(),
            "end_date": self.end_date.isoformat(),
            "program_count": len(self.programs),
            "total_minutes": total_minutes,
            "channels": channels,
            "programs": [program.to_dict() for program in self.programs],
        }


@dataclass(frozen=True)
class ClassificationEntry:
    """A single intake classification decision."""

    original_path: Path
    target_path: Path
    kind: str
    action: str
    original_name: str
    working_name: str
    note: str = ""
    modified_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_path": str(self.original_path),
            "target_path": str(self.target_path),
            "kind": self.kind,
            "action": self.action,
            "original_name": self.original_name,
            "working_name": self.working_name,
            "note": self.note,
            "modified_at": self.modified_at.isoformat() if self.modified_at else None,
        }


@dataclass(frozen=True)
class ClassificationManifest:
    """A manifest for one classification run."""

    created_at: datetime
    source_dir: Path
    entries: List[ClassificationEntry]

    def summary(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in self.entries:
            counts[entry.kind] = counts.get(entry.kind, 0) + 1
        return counts

    def to_dict(self) -> Dict[str, Any]:
        return {
            "created_at": self.created_at.isoformat(),
            "source_dir": str(self.source_dir),
            "summary": self.summary(),
            "entries": [entry.to_dict() for entry in self.entries],
        }

