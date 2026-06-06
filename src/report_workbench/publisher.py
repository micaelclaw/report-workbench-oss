"""Artifact publishing helpers."""

from __future__ import annotations

from pathlib import Path

from .models import WeeklyRun


def default_shell_output(workspace_root: Path, weekly_run: WeeklyRun) -> Path:
    """Return the default generated shell path for a weekly run."""

    return (
        Path(workspace_root)
        / "02_weekly-runs"
        / weekly_run.run_id
        / "03_generated"
        / f"shell_{weekly_run.run_id}.hwpx"
    )


def default_validation_output(workspace_root: Path, weekly_run: WeeklyRun) -> Path:
    """Return the default validation report path for a weekly shell."""

    return (
        Path(workspace_root)
        / "02_weekly-runs"
        / weekly_run.run_id
        / "04_validation"
        / f"shell-validation_{weekly_run.run_id}.json"
    )


def default_report_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default generated report path after approved candidate insertion."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "03_generated" / f"report_{run_id}.hwpx"


def default_report_validation_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default validation report path for a generated report."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"report-validation_{run_id}.json"


def default_final_check_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default final-check report path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"final-check_{run_id}.json"


def default_quality_review_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default quality-review gate report path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"quality-review_{run_id}.json"


def default_review_packet_output(workspace_root: Path, weekly_run: WeeklyRun) -> Path:
    """Return the default review packet JSON path for a weekly run."""

    return (
        Path(workspace_root)
        / "02_weekly-runs"
        / weekly_run.run_id
        / "06_review"
        / f"draft-packets_{weekly_run.run_id}.json"
    )


def default_review_markdown_output(workspace_root: Path, weekly_run: WeeklyRun) -> Path:
    """Return the default review packet Markdown path for a weekly run."""

    return (
        Path(workspace_root)
        / "02_weekly-runs"
        / weekly_run.run_id
        / "06_review"
        / f"draft-packets_{weekly_run.run_id}.md"
    )


def default_prompt_output_dir(workspace_root: Path, run_id: str) -> Path:
    """Return the default prompt output directory for a weekly run."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "06_review" / "prompts"


def default_candidate_output_dir(workspace_root: Path, run_id: str) -> Path:
    """Return the default HWPX insertion candidate output directory."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "06_review" / "candidates"
