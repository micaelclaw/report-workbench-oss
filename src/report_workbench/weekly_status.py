"""Weekly run status dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .capture_pack import CAPTURE_STATUSES, default_capture_pack_output
from .final_submit_check import default_final_submit_check_output
from .publisher import (
    default_candidate_output_dir,
    default_report_output,
    default_report_validation_output,
)
from .weekly_finalize import default_weekly_finalize_output
from .weekly_gate import default_weekly_gate_output


def default_weekly_status_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-status JSON output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-status_{run_id}.json"


def default_weekly_status_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default weekly-status Markdown output path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"weekly-status_{run_id}.md"


def run_weekly_status(*, workspace_root: Path, run_id: str) -> Dict[str, Any]:
    """Summarize the current weekly automation state from existing artifacts."""

    workspace_root = Path(workspace_root).expanduser().resolve()
    paths = _default_paths(workspace_root, run_id)
    candidates = _candidate_summary(paths["candidates_dir"])
    capture_pack = _load_json(paths["capture_pack"])
    weekly_finalize = _load_json(paths["weekly_finalize"])
    weekly_gate = _load_json(paths["weekly_gate"])
    final_submit = _load_json(paths["final_submit_check"])
    capture_summary = _capture_summary(capture_pack)
    final_summary = (final_submit or {}).get("summary", {})
    stage = _stage(
        final_submit=final_submit,
        weekly_finalize=weekly_finalize,
        weekly_gate=weekly_gate,
        capture_summary=capture_summary,
        candidates=candidates,
        paths=paths,
    )
    submission_ready = bool(final_submit and final_submit.get("passed") is True)
    next_actions = _next_actions(stage, capture_summary, final_submit)
    return {
        "run_id": run_id,
        "stage": stage,
        "submission_ready": submission_ready,
        "summary": {
            "candidates": candidates["candidates"],
            "approved": candidates["approved"],
            "insert_ready": candidates["insert_ready"],
            "report_exists": paths["report"].exists(),
            "report_validation_exists": paths["report_validation"].exists(),
            "weekly_finalize_passed": bool(weekly_finalize and weekly_finalize.get("passed") is True),
            "weekly_gate_passed": bool(weekly_gate and weekly_gate.get("passed") is True),
            "final_submit_passed": submission_ready,
            "capture_items": capture_summary["capture_items"],
            "capture_statuses": capture_summary["capture_statuses"],
            "unresolved_capture_items": capture_summary["unresolved"],
            "final_submit_errors": int(final_summary.get("errors", 0)),
        },
        "artifacts": _artifacts(paths, weekly_finalize, weekly_gate, capture_pack, final_submit),
        "next_actions": next_actions,
    }


def write_weekly_status_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-status JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_weekly_status_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write weekly-status Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_weekly_status_markdown(report), encoding="utf-8")


def render_weekly_status_markdown(report: Dict[str, Any]) -> str:
    """Render weekly status for operator review."""

    summary = report.get("summary", {})
    lines = [
        "# Weekly Status",
        "",
        f"- Run: `{report.get('run_id', '-')}`",
        f"- Stage: `{report.get('stage', '-')}`",
        f"- Submission ready: `{str(bool(report.get('submission_ready'))).lower()}`",
        f"- Candidates: `{summary.get('candidates', 0)}`",
        f"- Insert ready: `{summary.get('insert_ready', 0)}`",
        f"- Capture items: `{summary.get('capture_items', 0)}`",
        f"- Unresolved captures: `{summary.get('unresolved_capture_items', 0)}`",
        "",
        "## Capture Statuses",
        "",
    ]
    statuses = summary.get("capture_statuses", {})
    for status in CAPTURE_STATUSES:
        lines.append(f"- {status}: `{statuses.get(status, 0)}`")
    lines.extend(["", "## Artifacts", "", "| Artifact | Exists | Passed | Path |", "|---|---|---|---|"])
    for artifact in report.get("artifacts", []):
        passed = artifact.get("passed")
        passed_label = "-" if passed is None else "PASS" if passed else "FAIL"
        lines.append(
            f"| {artifact.get('id', '-')} | {str(bool(artifact.get('exists'))).lower()} | "
            f"{passed_label} | `{artifact.get('path', '-')}` |"
        )
    lines.extend(["", "## Next Actions", ""])
    actions = report.get("next_actions", [])
    if actions:
        lines.extend(f"- {action}" for action in actions)
    else:
        lines.append("- No next actions")
    lines.append("")
    return "\n".join(lines)


def _default_paths(workspace_root: Path, run_id: str) -> Dict[str, Path]:
    run_root = workspace_root / "02_weekly-runs" / run_id
    return {
        "run_root": run_root,
        "candidates_dir": default_candidate_output_dir(workspace_root, run_id),
        "shell": run_root / "03_generated" / f"shell_{run_id}.hwpx",
        "report": default_report_output(workspace_root, run_id),
        "report_validation": default_report_validation_output(workspace_root, run_id),
        "weekly_finalize": default_weekly_finalize_output(workspace_root, run_id),
        "weekly_gate": default_weekly_gate_output(workspace_root, run_id),
        "capture_pack": default_capture_pack_output(workspace_root, run_id),
        "final_submit_check": default_final_submit_check_output(workspace_root, run_id),
    }


def _candidate_summary(candidates_dir: Path) -> Dict[str, int]:
    candidates = []
    for path in sorted(Path(candidates_dir).glob("hwpx-insert-candidate_*.json")):
        payload = _load_json(path)
        if payload:
            candidates.append(payload)
    return {
        "candidates": len(candidates),
        "approved": sum(1 for item in candidates if item.get("status") == "approved"),
        "insert_ready": sum(1 for item in candidates if item.get("insert_ready") is True),
    }


def _capture_summary(capture_pack: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    statuses = {status: 0 for status in CAPTURE_STATUSES}
    if not capture_pack:
        return {"capture_items": 0, "capture_statuses": statuses, "unresolved": 0}
    items = list(capture_pack.get("capture_items", []))
    for item in items:
        status = str(item.get("capture_status") or "pending")
        statuses[status] = statuses.get(status, 0) + 1
    return {
        "capture_items": len(items),
        "capture_statuses": statuses,
        "unresolved": sum(statuses.get(status, 0) for status in ("pending", "needs_review")),
    }


def _stage(
    *,
    final_submit: Optional[Dict[str, Any]],
    weekly_finalize: Optional[Dict[str, Any]],
    weekly_gate: Optional[Dict[str, Any]],
    capture_summary: Dict[str, Any],
    candidates: Dict[str, int],
    paths: Dict[str, Path],
) -> str:
    if final_submit and final_submit.get("passed") is True:
        return "submit_ready"
    if capture_summary["unresolved"] > 0:
        return "capture_pending"
    if final_submit and final_submit.get("passed") is not True:
        return "submission_blocked"
    if weekly_finalize and weekly_finalize.get("passed") is True:
        return "final_submit_check_needed"
    if weekly_gate and weekly_gate.get("passed") is True:
        return "weekly_finalize_needed"
    if paths["report"].exists():
        return "weekly_gate_needed"
    if candidates["insert_ready"] > 0:
        return "weekly_finalize_needed"
    if candidates["candidates"] > 0:
        return "candidate_review"
    return "prepare_needed"


def _next_actions(
    stage: str,
    capture_summary: Dict[str, Any],
    final_submit: Optional[Dict[str, Any]],
) -> List[str]:
    if stage == "submit_ready":
        return ["Final submission artifacts are ready for human submission."]
    if stage == "capture_pending":
        return [f"Resolve pending capture items ({capture_summary['unresolved']} remaining)."]
    if stage == "submission_blocked":
        errors = int((final_submit or {}).get("summary", {}).get("errors", 0))
        return [f"Review final-submit-check findings ({errors} blocking errors)."]
    if stage == "final_submit_check_needed":
        return ["Run final-submit-check for this weekly run."]
    if stage == "weekly_finalize_needed":
        return ["Run weekly-finalize --dry-run, then weekly-finalize when ready."]
    if stage == "weekly_gate_needed":
        return ["Run weekly-gate or weekly-finalize for this weekly run."]
    if stage == "candidate_review":
        return ["Review and approve candidates before insertion."]
    return ["Prepare the weekly run artifacts."]


def _artifacts(
    paths: Dict[str, Path],
    weekly_finalize: Optional[Dict[str, Any]],
    weekly_gate: Optional[Dict[str, Any]],
    capture_pack: Optional[Dict[str, Any]],
    final_submit: Optional[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    return [
        _artifact("shell", paths["shell"]),
        _artifact("report", paths["report"]),
        _artifact("report-validation", paths["report_validation"], _json_passed(paths["report_validation"])),
        _artifact("weekly-finalize", paths["weekly_finalize"], _passed(weekly_finalize)),
        _artifact("weekly-gate", paths["weekly_gate"], _passed(weekly_gate)),
        _artifact("capture-pack", paths["capture_pack"], _passed(capture_pack)),
        _artifact("final-submit-check", paths["final_submit_check"], _passed(final_submit)),
    ]


def _artifact(artifact_id: str, path: Path, passed: Optional[bool] = None) -> Dict[str, Any]:
    return {"id": artifact_id, "exists": Path(path).exists(), "passed": passed, "path": str(Path(path))}


def _json_passed(path: Path) -> Optional[bool]:
    payload = _load_json(path)
    if payload is None:
        return None
    return bool(payload.get("passed"))


def _passed(payload: Optional[Dict[str, Any]]) -> Optional[bool]:
    if payload is None:
        return None
    return bool(payload.get("passed"))


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
