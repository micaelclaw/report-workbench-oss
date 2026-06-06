"""HWPX report shell builder."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..models import WeeklyRun
from .diagnostics import DiagnosticReport, validate_hwpx
from .package import read_hwpx_files, save_hwpx_preserving_package
from .template import extract_template_parts, render_section_shell


@dataclass(frozen=True)
class ShellBuildResult:
    """Result of building an HWPX report shell."""

    output_path: Path
    validation: DiagnosticReport


def build_report_shell(template_path: Path, output_path: Path, weekly_run: WeeklyRun) -> ShellBuildResult:
    """Build a workbook-derived HWPX shell and validate it."""

    files, infos = read_hwpx_files(template_path)
    section = files["Contents/section0.xml"].decode("utf-8")
    parts = extract_template_parts(section)
    files["Contents/section0.xml"] = render_section_shell(parts, weekly_run.programs).encode("utf-8")

    save_hwpx_preserving_package(output_path, files, infos)
    report = validate_hwpx(output_path)
    return ShellBuildResult(output_path=Path(output_path), validation=report)


def write_validation_report(report: DiagnosticReport, output_path: Path) -> None:
    """Write validation report JSON next to generated artifacts."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

