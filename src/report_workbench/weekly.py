"""Thursday-to-Wednesday weekly run helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Union

from .config import ConfigurationError, validate_run_id


DateLike = Union[str, int, date, datetime]


@dataclass(frozen=True)
class WeekRange:
    """A Thursday-to-Wednesday reporting range."""

    start: date
    end: date

    @property
    def run_id(self) -> str:
        return f"{self.start:%Y%m%d}-{self.end:%Y%m%d}"


def parse_date(value: DateLike) -> date:
    """Parse date input used by CLI and workbook helpers."""

    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ConfigurationError("date must use YYYY-MM-DD or YYYYMMDD format")


def week_range_for(value: DateLike) -> WeekRange:
    """Return the Thursday-to-Wednesday range containing value."""

    target = parse_date(value)
    days_since_thursday = (target.weekday() - 3) % 7
    start = target - timedelta(days=days_since_thursday)
    return WeekRange(start=start, end=start + timedelta(days=6))


def week_range_from_run_id(run_id: str) -> WeekRange:
    """Parse and validate a run id into a week range."""

    validate_run_id(run_id)
    start_text, end_text = run_id.split("-", 1)
    week = WeekRange(start=parse_date(start_text), end=parse_date(end_text))
    if week.end != week.start + timedelta(days=6):
        raise ConfigurationError("run id end date must be six days after start date")
    if week.start.weekday() != 3:
        raise ConfigurationError("run id start date must be a Thursday")
    return week

