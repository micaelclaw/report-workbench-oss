"""Deterministic timestamp conversion for report evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Optional, Tuple

from .config import ConfigurationError


TIME_RANGE_RE = re.compile(r"(?P<start>\d{1,2}:\d{2})\s*~\s*(?P<end>\d{1,2}:\d{2})")


@dataclass(frozen=True)
class ReportTimeRange:
    """Report-ready timestamp range with source offset traceability."""

    source_start_seconds: float
    source_end_seconds: Optional[float]
    start_at: datetime
    end_at: datetime

    @property
    def display(self) -> str:
        return f"<{self.start_at:%H:%M}~{self.end_at:%H:%M}>"

    @property
    def source_display(self) -> str:
        return source_time_range_display(self.source_start_seconds, self.source_end_seconds)


def report_time_range(
    *,
    source_date: date,
    source_time: str,
    source_start_seconds: float,
    source_end_seconds: Optional[float] = None,
    duration_minutes: Optional[int] = None,
    context_minutes: int = 2,
) -> ReportTimeRange:
    """Convert transcript-relative seconds into a source-clock range."""

    if context_minutes < 1:
        raise ConfigurationError("context_minutes must be at least 1")

    start_time, end_time = parse_source_time_range(source_time)
    source_start = datetime.combine(source_date, start_time)
    source_end = (
        datetime.combine(source_date, end_time)
        if end_time > start_time
        else datetime.combine(source_date, end_time) + timedelta(days=1)
    )
    if duration_minutes:
        source_end = min(source_end, source_start + timedelta(minutes=duration_minutes))

    issue_start = source_start + timedelta(seconds=source_start_seconds)
    issue_end = (
        source_start + timedelta(seconds=source_end_seconds)
        if source_end_seconds is not None
        else issue_start
    )

    range_start = _floor_to_minute(issue_start)
    minimum_end = range_start + timedelta(minutes=context_minutes)
    range_end = max(_ceil_to_minute(issue_end), minimum_end)

    range_start = max(range_start, source_start)
    range_end = min(range_end, source_end)
    if range_end <= range_start:
        range_end = min(range_start + timedelta(minutes=context_minutes), source_end)

    return ReportTimeRange(
        source_start_seconds=source_start_seconds,
        source_end_seconds=source_end_seconds,
        start_at=range_start,
        end_at=range_end,
    )


def source_time_range_display(
    source_start_seconds: float,
    source_end_seconds: Optional[float] = None,
) -> str:
    """Return report-friendly video-source minute/second range."""

    end_seconds = source_start_seconds if source_end_seconds is None else source_end_seconds
    return f"<{_format_source_seconds(source_start_seconds)}~{_format_source_seconds(end_seconds)}>"


def parse_source_time_range(value: str) -> Tuple[time, time]:
    match = TIME_RANGE_RE.search(str(value or ""))
    if not match:
        raise ConfigurationError(f"source time must look like HH:MM~HH:MM: {value}")
    return _parse_time(match.group("start")), _parse_time(match.group("end"))


def _parse_time(value: str) -> time:
    hour_text, minute_text = value.split(":", 1)
    hour = int(hour_text)
    minute = int(minute_text)
    if hour > 23 or minute > 59:
        raise ConfigurationError(f"invalid time value: {value}")
    return time(hour=hour, minute=minute)


def _format_source_seconds(value: float) -> str:
    total_seconds = max(0, int(round(float(value or 0))))
    minutes, seconds = divmod(total_seconds, 60)
    return f"{minutes:02d}:{seconds:02d}"


def _floor_to_minute(value: datetime) -> datetime:
    return value.replace(second=0, microsecond=0)


def _ceil_to_minute(value: datetime) -> datetime:
    if value.second == 0 and value.microsecond == 0:
        return value
    return value.replace(second=0, microsecond=0) + timedelta(minutes=1)
