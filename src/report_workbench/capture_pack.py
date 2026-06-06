"""Capture evidence checklist generation for approved report candidates."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .content_qa import TIME_RANGE_RE
from .hwpx.inserter import load_insert_ready_candidates


QUOTE_RE = re.compile(r'"([^"]+)"')
RELATED_REGULATION_PREFIX = "관련 기준:"
CAPTURE_STATUSES = ("pending", "captured", "needs_review", "skipped")


class CapturePackError(Exception):
    """Raised when a capture-pack status update cannot be applied."""


def default_capture_pack_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default capture-pack JSON output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"capture-pack_{run_id}.json"


def default_capture_pack_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default capture-pack Markdown output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"capture-pack_{run_id}.md"


def run_capture_pack(*, run_id: str, candidates_dir: Path) -> Dict[str, Any]:
    """Build a capture checklist from approved insert-ready candidates."""

    candidates_dir = Path(candidates_dir).expanduser().resolve()
    candidates = load_insert_ready_candidates(candidates_dir)
    capture_items: List[Dict[str, Any]] = []
    no_issue_candidates = 0
    for candidate in candidates:
        problem_lines = _problem_lines(candidate)
        if _is_no_issue(problem_lines):
            no_issue_candidates += 1
            continue
        for problem_line, related_lines in _problem_blocks(problem_lines):
            capture_items.append(_capture_item(candidate, problem_line, related_lines))
    summary = _summary(
        candidates=len(candidates),
        capture_items=capture_items,
        no_issue_candidates=no_issue_candidates,
    )
    return {
        "run_id": run_id,
        "passed": summary["missing_required_fields"] == 0,
        "summary": summary,
        "paths": {
            "candidates_dir": str(candidates_dir),
        },
        "capture_items": capture_items,
    }


def mark_capture_status(
    capture_pack_path: Path,
    *,
    item_number: int,
    status: str,
    note: str = "",
    updated_by: str = "user",
    updated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Update one capture checklist item and return the updated report."""

    if status not in CAPTURE_STATUSES:
        raise CapturePackError(f"unsupported capture status: {status}")
    capture_pack_path = Path(capture_pack_path).expanduser().resolve()
    report = json.loads(capture_pack_path.read_text(encoding="utf-8"))
    _apply_capture_status(
        report,
        item_number=item_number,
        status=status,
        note=note,
        updated_by=updated_by,
        updated_at=updated_at or datetime.now(timezone.utc).isoformat(),
    )
    return _refresh_capture_pack_report(report, capture_pack_path)


def review_capture_statuses(
    capture_pack_path: Path,
    *,
    decisions: Dict[str, Iterable[int]],
    note: str = "",
    updated_by: str = "user",
    updated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Update multiple capture checklist statuses and return the updated report."""

    capture_pack_path = Path(capture_pack_path).expanduser().resolve()
    report = json.loads(capture_pack_path.read_text(encoding="utf-8"))
    normalized = _normalize_capture_decisions(decisions)
    updated_at_value = updated_at or datetime.now(timezone.utc).isoformat()
    updated_items: List[Dict[str, Any]] = []
    for status in CAPTURE_STATUSES:
        for item_number in normalized.get(status, []):
            _apply_capture_status(
                report,
                item_number=item_number,
                status=status,
                note=note,
                updated_by=updated_by,
                updated_at=updated_at_value,
            )
            updated_items.append({"item": item_number, "status": status})
    if not updated_items:
        raise CapturePackError("capture-review requires at least one item decision")
    report["capture_review"] = {
        "updated_items": updated_items,
        "updated_by": str(updated_by or "user"),
        "updated_at": updated_at_value,
    }
    return _refresh_capture_pack_report(report, capture_pack_path)


def write_capture_pack_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write capture-pack JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_capture_pack_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write capture-pack Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_capture_pack_markdown(report), encoding="utf-8")


def render_capture_pack_markdown(report: Dict[str, Any]) -> str:
    """Render a capture checklist for operator review."""

    summary = report.get("summary", {})
    status = "PASS" if report.get("passed") else "FAIL"
    lines = [
        "# Capture Pack",
        "",
        f"- Run: `{report.get('run_id', '-')}`",
        f"- Status: `{status}`",
        f"- Candidates: `{summary.get('candidates', 0)}`",
        f"- Capture items: `{summary.get('capture_items', 0)}`",
        f"- Missing required fields: `{summary.get('missing_required_fields', 0)}`",
        "",
        "## Capture Checklist",
        "",
    ]
    items = report.get("capture_items", [])
    if not items:
        lines.extend(["- No capture items", ""])
        return "\n".join(lines)
    for index, item in enumerate(items, start=1):
        program = item.get("program", {})
        label = _program_label(program)
        status_value = str(item.get("capture_status") or "pending")
        checkbox = "x" if status_value == "captured" else " "
        lines.extend(
            [
                f"- [{checkbox}] {index}. {label}",
                f"  - Capture status: `{status_value}`",
                f"  - Report time: `{item.get('report_time_range', '-') or '-'}`",
                f"  - Source time: `{item.get('source_time_range', '-') or '-'}`",
                f"  - Quote: \"{item.get('quote', '')}\"",
                f"  - Reason: {item.get('reason', '-') or '-'}",
                f"  - Related regulations: {_join_values(item.get('related_regulations', []))}",
                f"  - Candidate: `{item.get('candidate_path', '-')}`",
            ]
        )
        if item.get("capture_note"):
            lines.append(f"  - Note: {item.get('capture_note')}")
        if item.get("capture_updated_by") or item.get("capture_updated_at"):
            lines.append(
                f"  - Updated: {item.get('capture_updated_by', '-')} at `{item.get('capture_updated_at', '-')}`"
            )
        missing = item.get("missing_required_fields", [])
        if missing:
            lines.append(f"  - Missing: {_join_values(missing)}")
        lines.append("")
    return "\n".join(lines)


def _problem_lines(candidate: Dict[str, Any]) -> List[str]:
    return [str(line).strip() for line in candidate.get("sections", {}).get("problem_content", []) if str(line).strip()]


def _is_no_issue(problem_lines: List[str]) -> bool:
    return len(problem_lines) == 1 and problem_lines[0] == "없음"


def _problem_blocks(problem_lines: List[str]) -> Iterable[Tuple[str, List[str]]]:
    timestamp_indexes = [index for index, line in enumerate(problem_lines) if TIME_RANGE_RE.search(line)]
    for position, index in enumerate(timestamp_indexes):
        next_index = timestamp_indexes[position + 1] if position + 1 < len(timestamp_indexes) else len(problem_lines)
        yield problem_lines[index], problem_lines[index + 1 : next_index]


def _capture_item(candidate: Dict[str, Any], problem_line: str, related_lines: List[str]) -> Dict[str, Any]:
    ranges = TIME_RANGE_RE.findall(problem_line)
    quote_match = QUOTE_RE.search(problem_line)
    related_regulations = [_clean_related_regulation(line) for line in related_lines if _is_related_regulation_line(line)]
    item = {
        "capture_needed": True,
        "capture_status": "pending",
        "program": candidate.get("program", {}),
        "report_time_range": ranges[0] if ranges else "",
        "source_time_range": ranges[1] if len(ranges) > 1 else "",
        "quote": quote_match.group(1) if quote_match else "",
        "reason": _problem_reason(problem_line, quote_match, ranges),
        "related_regulations": related_regulations,
        "problem_line": problem_line,
        "candidate_path": candidate.get("_source_path") or candidate.get("candidate_json_path", ""),
    }
    item["missing_required_fields"] = _missing_required_fields(item)
    return item


def _problem_reason(problem_line: str, quote_match: re.Match[str] | None, ranges: List[str]) -> str:
    if quote_match:
        return str(problem_line[quote_match.end() :]).strip()
    if ranges:
        return str(problem_line.split(ranges[-1], 1)[-1]).strip()
    return str(problem_line).strip()


def _missing_required_fields(item: Dict[str, Any]) -> List[str]:
    required = [
        ("report_time_range", "report_time_range"),
        ("source_time_range", "source_time_range"),
        ("quote", "quote"),
        ("reason", "reason"),
        ("related_regulations", "related_regulations"),
    ]
    missing = []
    for key, label in required:
        value = item.get(key)
        if not value:
            missing.append(label)
    return missing


def _summary(*, candidates: int, capture_items: List[Dict[str, Any]], no_issue_candidates: int) -> Dict[str, Any]:
    status_counts = {status: 0 for status in CAPTURE_STATUSES}
    for item in capture_items:
        status = str(item.get("capture_status") or "pending")
        status_counts[status] = status_counts.get(status, 0) + 1
    return {
        "candidates": candidates,
        "capture_items": len(capture_items),
        "no_issue_candidates": no_issue_candidates,
        "missing_required_fields": sum(len(item.get("missing_required_fields", [])) for item in capture_items),
        "capture_statuses": status_counts,
    }


def _apply_capture_status(
    report: Dict[str, Any],
    *,
    item_number: int,
    status: str,
    note: str,
    updated_by: str,
    updated_at: str,
) -> None:
    if status not in CAPTURE_STATUSES:
        raise CapturePackError(f"unsupported capture status: {status}")
    items = report.get("capture_items", [])
    if item_number < 1 or item_number > len(items):
        raise CapturePackError(f"capture item out of range: {item_number}")
    item = items[item_number - 1]
    item["capture_status"] = status
    item["capture_note"] = str(note or "")
    item["capture_updated_by"] = str(updated_by or "user")
    item["capture_updated_at"] = updated_at


def _refresh_capture_pack_report(report: Dict[str, Any], capture_pack_path: Path) -> Dict[str, Any]:
    items = report.get("capture_items", [])
    summary = _summary(
        candidates=int(report.get("summary", {}).get("candidates", 0)),
        capture_items=items,
        no_issue_candidates=int(report.get("summary", {}).get("no_issue_candidates", 0)),
    )
    report["summary"] = summary
    report["passed"] = summary["missing_required_fields"] == 0
    report.setdefault("paths", {})["json_output"] = str(capture_pack_path)
    return report


def _normalize_capture_decisions(decisions: Dict[str, Iterable[int]]) -> Dict[str, List[int]]:
    normalized = {status: [] for status in CAPTURE_STATUSES}
    assigned: Dict[int, str] = {}
    for status, item_numbers in decisions.items():
        if status not in CAPTURE_STATUSES:
            raise CapturePackError(f"unsupported capture status: {status}")
        for item_number in item_numbers:
            item_number = int(item_number)
            if item_number in assigned:
                raise CapturePackError(
                    f"capture item assigned to multiple statuses: {item_number} ({assigned[item_number]}, {status})"
                )
            assigned[item_number] = status
            normalized[status].append(item_number)
    return normalized


def _is_related_regulation_line(line: str) -> bool:
    return str(line).strip().startswith(RELATED_REGULATION_PREFIX)


def _clean_related_regulation(line: str) -> str:
    value = str(line).strip()
    if value.startswith(RELATED_REGULATION_PREFIX):
        return value[len(RELATED_REGULATION_PREFIX) :].strip()
    return value


def _program_label(program: Dict[str, Any]) -> str:
    return " ".join(
        str(value).strip()
        for value in (
            program.get("source_date", "-"),
            program.get("channel", "-"),
            program.get("program_title", "-"),
        )
        if str(value).strip()
    )


def _join_values(values: Iterable[str]) -> str:
    values = [str(value).strip() for value in values if str(value).strip()]
    return ", ".join(values) if values else "-"
