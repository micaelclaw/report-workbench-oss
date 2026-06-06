"""Apply approved candidates and run the weekly gate."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Dict, Iterable

from .hwpx.builder import write_validation_report
from .hwpx.inserter import apply_insert_ready_candidates
from .weekly_gate import (
    run_weekly_gate,
    write_weekly_gate_markdown,
    write_weekly_gate_report,
)


def default_weekly_finalize_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-finalize JSON output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-finalize_{run_id}.json"


def default_weekly_finalize_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-finalize Markdown output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-finalize_{run_id}.md"


def run_weekly_finalize(
    *,
    run_id: str,
    shell_path: Path,
    report_path: Path,
    candidates_dir: Path,
    report_validation_output: Path,
    sample_report_paths: Iterable[Path],
    style_profiles: Dict[str, Any],
    quality_output: Path,
    history_output: Path,
    history_markdown_output: Path,
    final_output: Path,
    weekly_gate_output: Path,
    weekly_gate_markdown_output: Path,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Apply candidates, validate the report, then run the weekly gate."""

    if dry_run:
        target_paths = {
            "report": Path(report_path).expanduser().resolve(),
            "report_validation": Path(report_validation_output).expanduser().resolve(),
            "quality": Path(quality_output).expanduser().resolve(),
            "history": Path(history_output).expanduser().resolve(),
            "history_markdown": Path(history_markdown_output).expanduser().resolve(),
            "final_check": Path(final_output).expanduser().resolve(),
            "weekly_gate": Path(weekly_gate_output).expanduser().resolve(),
            "weekly_gate_markdown": Path(weekly_gate_markdown_output).expanduser().resolve(),
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            report = _run_weekly_finalize(
                run_id=run_id,
                shell_path=shell_path,
                report_path=tmp_dir / "report.hwpx",
                candidates_dir=candidates_dir,
                report_validation_output=tmp_dir / "report-validation.json",
                sample_report_paths=sample_report_paths,
                style_profiles=style_profiles,
                quality_output=tmp_dir / "quality-review.json",
                history_output=tmp_dir / "history-review.json",
                history_markdown_output=tmp_dir / "history-review.md",
                final_output=tmp_dir / "final-check.json",
                weekly_gate_output=tmp_dir / "weekly-gate.json",
                weekly_gate_markdown_output=tmp_dir / "weekly-gate.md",
            )
        report["dry_run"] = True
        report["paths"].update(
            {
                "report": str(target_paths["report"]),
                "report_validation": str(target_paths["report_validation"]),
                "weekly_gate": str(target_paths["weekly_gate"]),
                "weekly_gate_markdown": str(target_paths["weekly_gate_markdown"]),
            }
        )
        report["would_write"] = [str(path) for path in target_paths.values()]
        report["apply_candidates"]["summary"]["output_path"] = str(target_paths["report"])
        report.get("weekly_gate", {}).get("paths", {}).update(
            {
                "report": str(target_paths["report"]),
                "validation_report": str(target_paths["report_validation"]),
            }
        )
        gate_targets = {
            "quality-review": target_paths["quality"],
            "history-review": target_paths["history"],
            "final-check": target_paths["final_check"],
        }
        for gate in report.get("weekly_gate", {}).get("gates", []):
            target = gate_targets.get(str(gate.get("id", "")))
            if target:
                gate["output_path"] = str(target)
        return report

    report = _run_weekly_finalize(
        run_id=run_id,
        shell_path=shell_path,
        report_path=report_path,
        candidates_dir=candidates_dir,
        report_validation_output=report_validation_output,
        sample_report_paths=sample_report_paths,
        style_profiles=style_profiles,
        quality_output=quality_output,
        history_output=history_output,
        history_markdown_output=history_markdown_output,
        final_output=final_output,
        weekly_gate_output=weekly_gate_output,
        weekly_gate_markdown_output=weekly_gate_markdown_output,
    )
    report["dry_run"] = False
    return report


def _run_weekly_finalize(
    *,
    run_id: str,
    shell_path: Path,
    report_path: Path,
    candidates_dir: Path,
    report_validation_output: Path,
    sample_report_paths: Iterable[Path],
    style_profiles: Dict[str, Any],
    quality_output: Path,
    history_output: Path,
    history_markdown_output: Path,
    final_output: Path,
    weekly_gate_output: Path,
    weekly_gate_markdown_output: Path,
) -> Dict[str, Any]:
    apply_result = apply_insert_ready_candidates(shell_path, report_path, candidates_dir)
    write_validation_report(apply_result.validation, report_validation_output)
    weekly_gate = run_weekly_gate(
        run_id=run_id,
        candidates_dir=candidates_dir,
        sample_report_paths=sample_report_paths,
        style_profiles=style_profiles,
        report_path=report_path,
        validation_report_path=report_validation_output,
        quality_output=quality_output,
        history_output=history_output,
        history_markdown_output=history_markdown_output,
        final_output=final_output,
    )
    write_weekly_gate_report(weekly_gate, weekly_gate_output)
    write_weekly_gate_markdown(weekly_gate, weekly_gate_markdown_output)
    return {
        "run_id": run_id,
        "passed": bool(apply_result.validation.passed and weekly_gate.get("passed")),
        "summary": {
            "candidates": apply_result.summary.get("candidates", 0),
            "inserted": apply_result.summary.get("inserted", 0),
            "weekly_gate_passed": bool(weekly_gate.get("passed")),
        },
        "paths": {
            "shell": str(Path(shell_path).expanduser().resolve()),
            "report": str(Path(report_path).expanduser().resolve()),
            "candidates_dir": str(Path(candidates_dir).expanduser().resolve()),
            "report_validation": str(Path(report_validation_output).expanduser().resolve()),
            "weekly_gate": str(Path(weekly_gate_output).expanduser().resolve()),
            "weekly_gate_markdown": str(Path(weekly_gate_markdown_output).expanduser().resolve()),
        },
        "apply_candidates": {
            "summary": apply_result.summary,
            "validation": apply_result.validation.to_dict(),
        },
        "weekly_gate": weekly_gate,
    }


def write_weekly_finalize_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-finalize JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_weekly_finalize_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-finalize Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_weekly_finalize_markdown(report), encoding="utf-8")


def render_weekly_finalize_markdown(report: Dict[str, Any]) -> str:
    """Render weekly-finalize report for operator review."""

    status = "PASS" if report.get("passed") else "FAIL"
    summary = report.get("summary", {})
    weekly_gate = report.get("weekly_gate", {})
    lines = [
        "# Weekly Finalize",
        "",
        f"- Run: `{report.get('run_id', '-')}`",
        f"- Status: `{status}`",
        f"- Dry run: `{str(bool(report.get('dry_run'))).lower()}`",
        f"- Candidates: `{summary.get('candidates', 0)}`",
        f"- Inserted: `{summary.get('inserted', 0)}`",
        f"- Weekly gate: `{'PASS' if weekly_gate.get('passed') else 'FAIL'}`",
        "",
        "## Steps",
        "",
        "| Step | Status | Output |",
        "|---|---|---|",
        (
            f"| apply-candidates | {'PASS' if report.get('apply_candidates', {}).get('validation', {}).get('passed') else 'FAIL'} | "
            f"`{report.get('paths', {}).get('report', '-')}` |"
        ),
        (
            f"| weekly-gate | {'PASS' if weekly_gate.get('passed') else 'FAIL'} | "
            f"`{report.get('paths', {}).get('weekly_gate', '-')}` |"
        ),
        "",
    ]
    would_write = report.get("would_write", [])
    if would_write:
        lines.extend(["## Would write", ""])
        lines.extend(f"- `{path}`" for path in would_write)
        lines.append("")
    return "\n".join(lines)
