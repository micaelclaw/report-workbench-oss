"""Final report readiness checks."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any, Dict, List

from .hwpx.diagnostics import validate_hwpx
from .hwpx.inserter import SOURCE_PLACEHOLDER, PROBLEM_PLACEHOLDER, load_insert_ready_candidates
from .hwpx.template import escape_xml_text
from .quality import review_candidate_quality
from .responses import REPORT_SECTION_ORDER


def run_final_check(
    *,
    run_id: str,
    report_path: Path,
    candidates_dir: Path,
    validation_report_path: Path,
) -> Dict[str, Any]:
    """Check whether a generated report is ready for final human review."""

    report_path = Path(report_path).expanduser().resolve()
    candidates_dir = Path(candidates_dir).expanduser().resolve()
    validation_report_path = Path(validation_report_path).expanduser().resolve()
    findings: List[Dict[str, Any]] = []

    diagnostic = validate_hwpx(report_path)
    if not diagnostic.passed:
        findings.append(
            {
                "severity": "error",
                "id": "hwpx_validation_failed",
                "description": "Generated report does not pass HWPX structural validation",
                "detail": diagnostic.to_dict(),
            }
        )

    validation_payload = _load_validation_report(validation_report_path, findings)
    if validation_payload and validation_payload.get("passed") is not True:
        findings.append(
            {
                "severity": "error",
                "id": "stored_validation_failed",
                "description": "Stored report validation JSON is not passing",
                "detail": validation_payload,
            }
        )
    if validation_payload:
        stored_path_value = str(validation_payload.get("path", "")).strip()
        stored_path = Path(stored_path_value).expanduser() if stored_path_value else None
        if stored_path is not None and stored_path.resolve() != report_path:
            findings.append(
                {
                    "severity": "warning",
                    "id": "stored_validation_path_mismatch",
                    "description": "Stored validation report points at a different HWPX path",
                    "detail": {"stored_path": str(stored_path), "report_path": str(report_path)},
                }
            )

    section = _read_section(report_path, findings)
    candidates = load_insert_ready_candidates(candidates_dir)
    if not candidates:
        findings.append(
            {
                "severity": "error",
                "id": "no_insert_ready_candidates",
                "description": "No approved insert_ready candidates were found",
                "detail": str(candidates_dir),
            }
        )
    _append_candidate_quality_findings(candidates, findings)
    missing = _missing_candidate_lines(section, candidates) if section else []
    for item in missing:
        findings.append(
            {
                "severity": "error",
                "id": "candidate_content_missing",
                "description": "Approved candidate content was not found in the report XML",
                "detail": item,
            }
        )

    placeholder_counts = _placeholder_counts(section) if section else {}
    errors = [finding for finding in findings if finding["severity"] == "error"]
    return {
        "run_id": run_id,
        "passed": not errors,
        "summary": {
            "insert_ready_candidates": len(candidates),
            "missing_candidate_lines": len(missing),
            "findings": len(findings),
            "errors": len(errors),
            "placeholder_counts": placeholder_counts,
        },
        "paths": {
            "report": str(report_path),
            "candidates_dir": str(candidates_dir),
            "validation_report": str(validation_report_path),
        },
        "validation": diagnostic.to_dict(),
        "findings": findings,
    }


def write_final_check_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write final-check report JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _load_validation_report(path: Path, findings: List[Dict[str, Any]]) -> Dict[str, Any] | None:
    if not path.exists():
        findings.append(
            {
                "severity": "error",
                "id": "stored_validation_missing",
                "description": "Stored report validation JSON is missing",
                "detail": str(path),
            }
        )
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        findings.append(
            {
                "severity": "error",
                "id": "stored_validation_invalid_json",
                "description": "Stored report validation JSON could not be parsed",
                "detail": str(exc),
            }
        )
        return None


def _read_section(report_path: Path, findings: List[Dict[str, Any]]) -> str:
    try:
        with zipfile.ZipFile(report_path, "r") as zf:
            return zf.read("Contents/section0.xml").decode("utf-8")
    except Exception as exc:
        findings.append(
            {
                "severity": "error",
                "id": "section_read_failed",
                "description": "Contents/section0.xml could not be read from the report",
                "detail": str(exc),
            }
        )
        return ""


def _missing_candidate_lines(section: str, candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    missing = []
    for candidate in candidates:
        program = candidate.get("program", {})
        sections = candidate.get("sections", {})
        for section_name in REPORT_SECTION_ORDER:
            lines = sections.get(section_name, [])
            for line in lines:
                text = str(line).strip()
                if not text:
                    continue
                if escape_xml_text(text) not in section:
                    missing.append(
                        {
                            "program_title": program.get("program_title"),
                            "source_date": program.get("source_date"),
                            "section": section_name,
                            "line": text,
                            "candidate_path": candidate.get("_source_path"),
                        }
                    )
    return missing


def _append_candidate_quality_findings(
    candidates: List[Dict[str, Any]],
    findings: List[Dict[str, Any]],
) -> None:
    for candidate in candidates:
        quality = review_candidate_quality(candidate)
        program = candidate.get("program", {})
        for finding in quality.get("findings", []):
            findings.append(
                {
                    "severity": finding.get("severity", "warning"),
                    "id": f"candidate_{finding.get('id', 'quality_finding')}",
                    "description": finding.get("description", "Candidate quality finding"),
                    "detail": {
                        "program_title": program.get("program_title"),
                        "source_date": program.get("source_date"),
                        "candidate_path": candidate.get("_source_path"),
                    },
                }
            )


def _placeholder_counts(section: str) -> Dict[str, int]:
    return {
        "source_content": section.count(SOURCE_PLACEHOLDER),
        "problem_content": section.count(PROBLEM_PLACEHOLDER),
    }
