"""Final submission readiness gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .capture_pack import CAPTURE_STATUSES
from .hwpx.diagnostics import validate_hwpx


def default_final_submit_check_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default final-submit-check JSON output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"final-submit-check_{run_id}.json"


def default_final_submit_check_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default final-submit-check Markdown output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"final-submit-check_{run_id}.md"


def run_final_submit_check(
    *,
    run_id: str,
    report_path: Path,
    report_validation_path: Path,
    weekly_finalize_path: Path,
    weekly_gate_path: Path,
    capture_pack_path: Path,
) -> Dict[str, Any]:
    """Check whether generated report artifacts are ready for final submission."""

    report_path = Path(report_path).expanduser().resolve()
    report_validation_path = Path(report_validation_path).expanduser().resolve()
    weekly_finalize_path = Path(weekly_finalize_path).expanduser().resolve()
    weekly_gate_path = Path(weekly_gate_path).expanduser().resolve()
    capture_pack_path = Path(capture_pack_path).expanduser().resolve()
    findings: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []

    hwpx_report = _hwpx_report(report_path, findings)
    checks.append(_check("hwpx-report", hwpx_report.get("passed") is True, str(report_path)))

    report_validation = _load_json(
        report_validation_path,
        findings,
        missing_id="report_validation_missing",
        invalid_id="report_validation_invalid_json",
    )
    report_validation_passed = bool(report_validation and report_validation.get("passed") is True)
    if report_validation and not report_validation_passed:
        findings.append(
            {
                "severity": "error",
                "id": "report_validation_failed",
                "description": "Stored report validation JSON is not passing",
                "detail": str(report_validation_path),
            }
        )
    checks.append(_check("report-validation", report_validation_passed, str(report_validation_path)))

    readiness_gate, readiness_payload, readiness_passed = _readiness_gate(
        weekly_finalize_path=weekly_finalize_path,
        weekly_gate_path=weekly_gate_path,
        findings=findings,
    )
    checks.append(
        _check(
            "readiness-gate",
            readiness_passed,
            str(weekly_finalize_path if readiness_gate == "weekly-finalize" else weekly_gate_path),
        )
    )

    capture_pack = _load_json(
        capture_pack_path,
        findings,
        missing_id="capture_pack_missing",
        invalid_id="capture_pack_invalid_json",
    )
    capture_summary = _capture_summary(capture_pack)
    _append_capture_findings(capture_pack, capture_summary, findings)
    checks.append(
        _check(
            "capture-pack",
            bool(
                capture_pack
                and capture_pack.get("passed") is True
                and capture_summary["unresolved"] == 0
                and capture_summary["skipped_without_note"] == 0
            ),
            str(capture_pack_path),
        )
    )

    errors = [finding for finding in findings if finding.get("severity") == "error"]
    warnings = [finding for finding in findings if finding.get("severity") == "warning"]
    return {
        "run_id": run_id,
        "passed": not errors,
        "summary": {
            "checks": len(checks),
            "checks_passed": sum(1 for check in checks if check.get("passed")),
            "errors": len(errors),
            "warnings": len(warnings),
            "readiness_gate": readiness_gate,
            "capture_items": capture_summary["capture_items"],
            "capture_statuses": capture_summary["capture_statuses"],
            "unresolved_capture_items": capture_summary["unresolved"],
            "skipped_without_note": capture_summary["skipped_without_note"],
        },
        "paths": {
            "report": str(report_path),
            "report_validation": str(report_validation_path),
            "weekly_finalize": str(weekly_finalize_path),
            "weekly_gate": str(weekly_gate_path),
            "capture_pack": str(capture_pack_path),
        },
        "checks": checks,
        "hwpx_validation": hwpx_report,
        "findings": findings,
    }


def write_final_submit_check_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write final-submit-check JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_final_submit_check_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write final-submit-check Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_final_submit_check_markdown(report), encoding="utf-8")


def render_final_submit_check_markdown(report: Dict[str, Any]) -> str:
    """Render final-submit-check report for operator review."""

    summary = report.get("summary", {})
    status = "PASS" if report.get("passed") else "FAIL"
    lines = [
        "# Final Submit Check",
        "",
        f"- Run: `{report.get('run_id', '-')}`",
        f"- Status: `{status}`",
        f"- Readiness gate: `{summary.get('readiness_gate', '-')}`",
        f"- Capture items: `{summary.get('capture_items', 0)}`",
        f"- Unresolved capture items: `{summary.get('unresolved_capture_items', 0)}`",
        f"- Errors: `{summary.get('errors', 0)}`",
        "",
        "## Checks",
        "",
        "| Check | Status | Path |",
        "|---|---|---|",
    ]
    for check in report.get("checks", []):
        lines.append(
            f"| {check.get('id', '-')} | {'PASS' if check.get('passed') else 'FAIL'} | `{check.get('path', '-')}` |"
        )
    lines.extend(["", "## Capture Statuses", ""])
    statuses = summary.get("capture_statuses", {})
    for status_name in CAPTURE_STATUSES:
        lines.append(f"- {status_name}: `{statuses.get(status_name, 0)}`")
    lines.extend(["", "## Fix First", ""])
    errors = [finding for finding in report.get("findings", []) if finding.get("severity") == "error"]
    if errors:
        for finding in errors:
            lines.append(f"- `{finding.get('id', '-')}`: {finding.get('description', '-')}")
    else:
        lines.append("- No blocking findings")
    lines.append("")
    return "\n".join(lines)


def _hwpx_report(report_path: Path, findings: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not report_path.exists():
        findings.append(
            {
                "severity": "error",
                "id": "report_missing",
                "description": "Generated HWPX report is missing",
                "detail": str(report_path),
            }
        )
    diagnostic = validate_hwpx(report_path).to_dict()
    if diagnostic.get("passed") is not True:
        findings.append(
            {
                "severity": "error",
                "id": "hwpx_validation_failed",
                "description": "Generated HWPX report does not pass structural validation",
                "detail": diagnostic,
            }
        )
    return diagnostic


def _readiness_gate(
    *,
    weekly_finalize_path: Path,
    weekly_gate_path: Path,
    findings: List[Dict[str, Any]],
) -> tuple[str, Optional[Dict[str, Any]], bool]:
    weekly_finalize = _load_optional_json(weekly_finalize_path, findings, invalid_id="weekly_finalize_invalid_json")
    if weekly_finalize is not None:
        passed = weekly_finalize.get("passed") is True and weekly_finalize.get("dry_run") is not True
        if weekly_finalize.get("dry_run") is True:
            findings.append(
                {
                    "severity": "error",
                    "id": "weekly_finalize_is_dry_run",
                    "description": "Weekly finalize report is only a dry run",
                    "detail": str(weekly_finalize_path),
                }
            )
        if weekly_finalize.get("passed") is not True:
            findings.append(
                {
                    "severity": "error",
                    "id": "weekly_finalize_failed",
                    "description": "Weekly finalize report is not passing",
                    "detail": str(weekly_finalize_path),
                }
            )
        return "weekly-finalize", weekly_finalize, passed

    weekly_gate = _load_optional_json(weekly_gate_path, findings, invalid_id="weekly_gate_invalid_json")
    if weekly_gate is not None:
        passed = weekly_gate.get("passed") is True
        if weekly_gate.get("passed") is not True:
            findings.append(
                {
                    "severity": "error",
                    "id": "weekly_gate_failed",
                    "description": "Weekly gate report is not passing",
                    "detail": str(weekly_gate_path),
                }
            )
        return "weekly-gate", weekly_gate, passed

    findings.append(
        {
            "severity": "error",
            "id": "readiness_gate_missing",
            "description": "Neither weekly-finalize nor weekly-gate report exists",
            "detail": {"weekly_finalize": str(weekly_finalize_path), "weekly_gate": str(weekly_gate_path)},
        }
    )
    return "missing", None, False


def _append_capture_findings(
    capture_pack: Optional[Dict[str, Any]],
    capture_summary: Dict[str, Any],
    findings: List[Dict[str, Any]],
) -> None:
    if capture_pack is None:
        return
    if capture_pack.get("passed") is not True:
        findings.append(
            {
                "severity": "error",
                "id": "capture_pack_failed",
                "description": "Capture pack has missing required fields",
                "detail": capture_pack.get("summary", {}),
            }
        )
    unresolved = [
        item
        for item in capture_pack.get("capture_items", [])
        if str(item.get("capture_status") or "pending") in {"pending", "needs_review"}
    ]
    if unresolved:
        findings.append(
            {
                "severity": "error",
                "id": "capture_items_not_resolved",
                "description": "Capture items remain pending or need review",
                "detail": [_capture_item_detail(item) for item in unresolved],
            }
        )
    skipped_without_note = [
        item
        for item in capture_pack.get("capture_items", [])
        if str(item.get("capture_status")) == "skipped" and not str(item.get("capture_note", "")).strip()
    ]
    if skipped_without_note:
        findings.append(
            {
                "severity": "error",
                "id": "skipped_capture_requires_note",
                "description": "Skipped capture items must include an operator note",
                "detail": [_capture_item_detail(item) for item in skipped_without_note],
            }
        )
    unknown_status = [
        item
        for item in capture_pack.get("capture_items", [])
        if str(item.get("capture_status") or "pending") not in CAPTURE_STATUSES
    ]
    if unknown_status:
        findings.append(
            {
                "severity": "error",
                "id": "capture_status_unknown",
                "description": "Capture items contain unsupported statuses",
                "detail": [_capture_item_detail(item) for item in unknown_status],
            }
        )


def _capture_summary(capture_pack: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    statuses = {status: 0 for status in CAPTURE_STATUSES}
    if not capture_pack:
        return {
            "capture_items": 0,
            "capture_statuses": statuses,
            "unresolved": 0,
            "skipped_without_note": 0,
        }
    items = list(capture_pack.get("capture_items", []))
    for item in items:
        status = str(item.get("capture_status") or "pending")
        statuses[status] = statuses.get(status, 0) + 1
    return {
        "capture_items": len(items),
        "capture_statuses": statuses,
        "unresolved": sum(statuses.get(status, 0) for status in ("pending", "needs_review")),
        "skipped_without_note": sum(
            1
            for item in items
            if str(item.get("capture_status")) == "skipped" and not str(item.get("capture_note", "")).strip()
        ),
    }


def _load_json(
    path: Path,
    findings: List[Dict[str, Any]],
    *,
    missing_id: str,
    invalid_id: str,
) -> Optional[Dict[str, Any]]:
    if not path.exists():
        findings.append(
            {
                "severity": "error",
                "id": missing_id,
                "description": "Required final submission artifact is missing",
                "detail": str(path),
            }
        )
        return None
    return _load_optional_json(path, findings, invalid_id=invalid_id)


def _load_optional_json(path: Path, findings: List[Dict[str, Any]], *, invalid_id: str) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        findings.append(
            {
                "severity": "error",
                "id": invalid_id,
                "description": "JSON artifact could not be parsed",
                "detail": {"path": str(path), "error": str(exc)},
            }
        )
        return None


def _check(check_id: str, passed: bool, path: str) -> Dict[str, Any]:
    return {"id": check_id, "passed": bool(passed), "path": path}


def _capture_item_detail(item: Dict[str, Any]) -> Dict[str, Any]:
    program = item.get("program", {})
    return {
        "program_title": program.get("program_title"),
        "source_date": program.get("source_date"),
        "report_time_range": item.get("report_time_range"),
        "source_time_range": item.get("source_time_range"),
        "capture_status": item.get("capture_status", "pending"),
        "quote": item.get("quote"),
    }
