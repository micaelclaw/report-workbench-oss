"""Workbook loader for the weekly source log."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Tuple

from .config import ConfigurationError
from .models import ProgramRow, WeeklyRun
from .weekly import WeekRange, parse_date, week_range_for


WEEKLY_SHEET_NAME = "주간자료일지"

REQUIRED_HEADERS = {
    "자료날짜": "source_date",
    "자료시간": "source_time",
    "소요시간": "duration_minutes",
    "일일누적": "daily_cumulative_minutes",
    "자료상세": "source_detail",
    "자료사명": "channel",
    "프로그램명": "program_title",
    "프로그램유형": "program_type",
    "기획": "planner",
    "연출": "director",
    "진행(출연)": "cast",
    "극본": "writer",
    "제작": "producer",
    "등급": "rating",
    "프로그램 개요": "overview",
}


def load_weekly_run(workbook_path: Path, target_date: Any) -> WeeklyRun:
    """Load the weekly run containing target_date from the source workbook."""

    week = week_range_for(target_date)
    return WeeklyRun(
        run_id=week.run_id,
        start_date=week.start,
        end_date=week.end,
        programs=load_program_rows(workbook_path, week),
    )


def load_all_program_rows(workbook_path: Path) -> List[ProgramRow]:
    """Load all dated source rows from the weekly source log sheet."""

    return _load_program_rows(workbook_path, week=None)


def load_program_rows(workbook_path: Path, week: WeekRange) -> List[ProgramRow]:
    """Load source workbook rows for a Thursday-to-Wednesday week."""

    return _load_program_rows(workbook_path, week=week)


def _load_program_rows(workbook_path: Path, week: Optional[WeekRange]) -> List[ProgramRow]:
    """Load workbook rows, optionally restricted to a week."""

    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ConfigurationError("openpyxl is required to read source workbooks") from exc

    workbook_path = Path(workbook_path).expanduser().resolve()
    if not workbook_path.exists():
        raise ConfigurationError(f"source workbook does not exist: {workbook_path}")

    wb = load_workbook(workbook_path, read_only=True, data_only=True)
    if WEEKLY_SHEET_NAME not in wb.sheetnames:
        raise ConfigurationError(f"missing required sheet: {WEEKLY_SHEET_NAME}")

    ws = wb[WEEKLY_SHEET_NAME]
    rows = ws.iter_rows(values_only=True)
    try:
        headers = next(rows)
    except StopIteration as exc:
        raise ConfigurationError(f"{WEEKLY_SHEET_NAME} sheet is empty") from exc

    header_map = _build_header_map(headers)
    programs: List[ProgramRow] = []
    for row_index, row in enumerate(rows, start=2):
        raw_date = _value(row, header_map, "자료날짜")
        if raw_date in (None, ""):
            continue
        source_date = _parse_workbook_date(raw_date)
        if week and not (week.start <= source_date <= week.end):
            continue
        programs.append(_program_from_row(row, header_map, row_index, source_date))
    return programs


def write_weekly_manifest(run: WeeklyRun, output_path: Path) -> None:
    """Write a weekly source manifest for downstream agents."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(run.to_manifest(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _build_header_map(headers: Iterable[Any]) -> Dict[str, int]:
    header_values = list(headers)
    header_map: Dict[str, int] = {}
    for index, header in enumerate(header_values):
        if header is None:
            continue
        text = str(header).strip()
        if text and text not in header_map:
            header_map[text] = index
    if "자료날짜" not in header_map and header_values:
        first_header = header_values[0]
        if first_header is None or not str(first_header).strip():
            header_map["자료날짜"] = 0
    missing = [header for header in REQUIRED_HEADERS if header not in header_map]
    if missing:
        raise ConfigurationError("missing required workbook columns: " + ", ".join(missing))
    return header_map


def _program_from_row(
    row: Tuple[Any, ...],
    header_map: Mapping[str, int],
    source_row: int,
    source_date: date,
) -> ProgramRow:
    return ProgramRow(
        source_date=source_date,
        source_time=_text(_value(row, header_map, "자료시간")),
        duration_minutes=_int_minutes(_value(row, header_map, "소요시간")),
        daily_cumulative_minutes=_int_minutes(_value(row, header_map, "일일누적")),
        source_detail=_text(_value(row, header_map, "자료상세")),
        channel=_text(_value(row, header_map, "자료사명")),
        program_title=_text(_value(row, header_map, "프로그램명")),
        program_type=_text(_value(row, header_map, "프로그램유형")),
        planner=_text(_value(row, header_map, "기획")),
        director=_text(_value(row, header_map, "연출")),
        cast=_text(_value(row, header_map, "진행(출연)")),
        writer=_text(_value(row, header_map, "극본")),
        producer=_text(_value(row, header_map, "제작")),
        rating=_text(_value(row, header_map, "등급")),
        overview=_text(_value(row, header_map, "프로그램 개요")),
        source_row=source_row,
    )


def _value(row: Tuple[Any, ...], header_map: Mapping[str, int], header: str) -> Any:
    index = header_map[header]
    return row[index] if index < len(row) else None


def _parse_workbook_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return parse_date(str(value).split(".")[0])


def _int_minutes(value: Any) -> int:
    if value in (None, ""):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace(",", "")
    digits = "".join(ch for ch in text if ch.isdigit())
    return int(digits) if digits else 0


def _text(value: Any) -> str:
    if value is None:
        return "-"
    text = str(value).strip()
    return text if text else "-"
