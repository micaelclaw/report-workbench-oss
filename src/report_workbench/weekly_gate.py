"""Aggregate weekly validation gates into one operator report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable

from .final_check import run_final_check, write_final_check_report
from .history_review import (
    run_history_review,
    write_history_review_markdown,
    write_history_review_report,
)
from .quality import run_quality_review, write_quality_review_report


def default_weekly_gate_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-gate JSON output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-gate_{run_id}.json"


def default_weekly_gate_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-gate Markdown output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-gate_{run_id}.md"


def run_weekly_gate(
    *,
    run_id: str,
    candidates_dir: Path,
    sample_report_paths: Iterable[Path],
    style_profiles: Dict[str, Any],
    report_path: Path,
    validation_report_path: Path,
    quality_output: Path,
    history_output: Path,
    history_markdown_output: Path,
    final_output: Path,
) -> Dict[str, Any]:
    """Run quality, history, and final readiness gates as one workflow."""

    quality_report = run_quality_review(
        candidates_dir=candidates_dir,
        sample_report_paths=sample_report_paths,
    )
    write_quality_review_report(quality_report, quality_output)

    history_report = run_history_review(
        candidates_dir=candidates_dir,
        style_profiles=style_profiles,
    )
    history_report["paths"]["json_output"] = str(Path(history_output).expanduser().resolve())
    history_report["paths"]["markdown_output"] = str(Path(history_markdown_output).expanduser().resolve())
    write_history_review_report(history_report, history_output)
    write_history_review_markdown(history_report, history_markdown_output)

    final_report = run_final_check(
        run_id=run_id,
        report_path=report_path,
        candidates_dir=candidates_dir,
        validation_report_path=validation_report_path,
    )
    write_final_check_report(final_report, final_output)

    gates = [
        _gate_summary("quality-review", quality_report, quality_output),
        _gate_summary("history-review", history_report, history_output),
        _gate_summary("final-check", final_report, final_output),
    ]
    failed = [gate for gate in gates if not gate["passed"]]
    return {
        "run_id": run_id,
        "passed": not failed,
        "summary": {
            "gates": len(gates),
            "gates_passed": len(gates) - len(failed),
            "gates_failed": len(failed),
        },
        "paths": {
            "candidates_dir": str(Path(candidates_dir).expanduser().resolve()),
            "report": str(Path(report_path).expanduser().resolve()),
            "validation_report": str(Path(validation_report_path).expanduser().resolve()),
        },
        "gates": gates,
    }


def write_weekly_gate_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-gate JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_weekly_gate_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-gate Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_weekly_gate_markdown(report), encoding="utf-8")


def render_weekly_gate_markdown(report: Dict[str, Any]) -> str:
    """Render weekly-gate report for operator review."""

    summary = report.get("summary", {})
    status = "PASS" if report.get("passed") else "FAIL"
    lines = [
        "# Weekly Gate",
        "",
        f"- Run: `{report.get('run_id', '-')}`",
        f"- Status: `{status}`",
        f"- Gates passed: `{summary.get('gates_passed', 0)}`",
        f"- Gates failed: `{summary.get('gates_failed', 0)}`",
        "",
        "## Gate Results",
        "",
        "| Gate | Status | Errors | Warnings | Output |",
        "|---|---|---:|---:|---|",
    ]
    for gate in report.get("gates", []):
        gate_status = "PASS" if gate.get("passed") else "FAIL"
        lines.append(
            f"| {gate.get('id', '-')} | {gate_status} | {gate.get('errors', 0)} | "
            f"{gate.get('warnings', 0)} | `{gate.get('output_path', '-')}` |"
        )
    failed = [gate for gate in report.get("gates", []) if not gate.get("passed")]
    lines.extend(["", "## Fix First", ""])
    if failed:
        for gate in failed:
            lines.append(f"- `{gate.get('id', '-')}` failed; inspect `{gate.get('output_path', '-')}`")
    else:
        lines.append("- No failing gates")
    lines.append("")
    return "\n".join(lines)


def _gate_summary(gate_id: str, report: Dict[str, Any], output_path: Path) -> Dict[str, Any]:
    summary = report.get("summary", {})
    return {
        "id": gate_id,
        "passed": bool(report.get("passed")),
        "errors": int(summary.get("errors", 0)),
        "warnings": int(summary.get("warnings", 0)),
        "summary": summary,
        "output_path": str(Path(output_path).expanduser().resolve()),
    }
