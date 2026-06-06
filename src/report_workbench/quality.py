"""Candidate report quality review gates."""

from __future__ import annotations

import html
import json
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .responses import TIME_RANGE_RE, validate_candidate_sections


QUOTE_RE = re.compile(r'"[^"]+"')
MIN_RECOMMENDED_SOURCE_LINES = 6
MIN_SOURCE_LINE_CHARS = 28
MIN_PROBLEM_REASON_CHARS = 34
GENERIC_REASON_PHRASES = (
    "검토가 필요함",
    "문제가 될 수 있음",
    "문제 소지가 있음",
    "확인이 필요함",
)


def extract_hwpx_text(path: Path) -> str:
    """Extract readable text from an HWPX section for style sampling."""

    path = Path(path).expanduser().resolve()
    with zipfile.ZipFile(path, "r") as zf:
        section = zf.read("Contents/section0.xml").decode("utf-8", errors="replace")
    section = re.sub(r"<hp:lineBreak\s*/>", "\n", section)
    values = re.findall(r"<hp:t\b[^>]*>(.*?)</hp:t>", section, flags=re.DOTALL)
    cleaned = []
    for value in values:
        text = re.sub(r"<[^>]+>", "", value)
        text = html.unescape(text).strip()
        if text:
            cleaned.append(text)
    return "\n".join(cleaned)


def build_style_baseline(sample_report_paths: Iterable[Path]) -> Dict[str, Any]:
    """Summarize uploaded human-written reports for quality-review context."""

    paths = [Path(path) for path in sample_report_paths]
    readable_reports = 0
    bullet_lengths: List[int] = []
    for path in paths:
        try:
            text = extract_hwpx_text(path)
        except Exception:
            continue
        readable_reports += 1
        for line in _nonempty_lines(text.splitlines()):
            if line.startswith("-"):
                bullet_lengths.append(len(line))
    return {
        "sample_reports": readable_reports,
        "sample_bullet_lines": len(bullet_lengths),
        "avg_sample_bullet_chars": round(sum(bullet_lengths) / len(bullet_lengths), 1)
        if bullet_lengths
        else 0,
    }


def review_candidate_quality(
    candidate: Dict[str, Any],
    *,
    baseline: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Review one imported candidate for report-style quality issues."""

    findings: List[Dict[str, Any]] = []
    sections = candidate.get("sections", {})
    program = candidate.get("program", {})
    structural = validate_candidate_sections(sections, program=program)
    findings.extend(structural.get("findings", []))
    _append_source_quality_findings(sections, findings, baseline=baseline)
    _append_problem_quality_findings(sections, findings)
    errors = [finding for finding in findings if finding.get("severity") == "error"]
    return {
        "passed": not errors,
        "summary": {
            "findings": len(findings),
            "errors": len(errors),
            "warnings": sum(1 for finding in findings if finding.get("severity") == "warning"),
        },
        "findings": findings,
    }


def run_quality_review(
    *,
    candidates_dir: Path,
    sample_report_paths: Iterable[Path] = (),
) -> Dict[str, Any]:
    """Review all insertion candidates in a directory."""

    candidates_dir = Path(candidates_dir).expanduser().resolve()
    sample_paths = [Path(path).expanduser().resolve() for path in sample_report_paths]
    baseline = build_style_baseline(sample_paths)
    candidate_reports = []
    for path in sorted(candidates_dir.glob("hwpx-insert-candidate_*.json")):
        candidate = json.loads(path.read_text(encoding="utf-8"))
        report = review_candidate_quality(candidate, baseline=baseline)
        report["candidate_path"] = str(path)
        report["program"] = candidate.get("program", {})
        candidate_reports.append(report)
    errors = sum(report["summary"]["errors"] for report in candidate_reports)
    warnings = sum(report["summary"]["warnings"] for report in candidate_reports)
    findings = sum(report["summary"]["findings"] for report in candidate_reports)
    return {
        "passed": errors == 0,
        "summary": {
            "candidates": len(candidate_reports),
            "sample_reports": baseline["sample_reports"],
            "findings": findings,
            "errors": errors,
            "warnings": warnings,
        },
        "baseline": baseline,
        "paths": {
            "candidates_dir": str(candidates_dir),
            "sample_reports": [str(path) for path in sample_paths],
        },
        "candidates": candidate_reports,
    }


def write_quality_review_report(report: Dict[str, Any], output_path: Path) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _append_source_quality_findings(
    sections: Dict[str, List[str]],
    findings: List[Dict[str, Any]],
    *,
    baseline: Optional[Dict[str, Any]] = None,
) -> None:
    lines = _nonempty_lines(sections.get("source_content", []))
    if not lines:
        return
    if len(lines) < MIN_RECOMMENDED_SOURCE_LINES:
        findings.append(
            {
                "severity": "warning",
                "id": "source_content_below_recommended_density",
                "description": (
                    f"자료내용 should usually contain at least {MIN_RECOMMENDED_SOURCE_LINES} lines "
                    f"for report quality; found {len(lines)}"
                ),
            }
        )
    short_lines = [line for line in lines if len(line) < MIN_SOURCE_LINE_CHARS]
    if short_lines:
        findings.append(
            {
                "severity": "warning",
                "id": "source_content_line_too_thin",
                "description": "자료내용 has lines that look thinner than recent report style",
                "detail": short_lines[:3],
            }
        )
    if baseline and baseline.get("avg_sample_bullet_chars", 0) > 0:
        average = sum(len(line) for line in lines) / len(lines)
        if average < baseline["avg_sample_bullet_chars"] * 0.55:
            findings.append(
                {
                    "severity": "warning",
                    "id": "source_content_below_sample_density",
                    "description": "자료내용 average line length is far below uploaded sample-report style",
                    "detail": {
                        "candidate_avg_chars": round(average, 1),
                        "sample_avg_chars": baseline["avg_sample_bullet_chars"],
                    },
                }
            )


def _append_problem_quality_findings(
    sections: Dict[str, List[str]],
    findings: List[Dict[str, Any]],
) -> None:
    lines = _nonempty_lines(sections.get("problem_content", []))
    if len(lines) == 1 and lines[0] == "없음":
        return
    for line in lines:
        if not TIME_RANGE_RE.search(line) or line.startswith("관련 기준:"):
            continue
        reason = _problem_reason_after_quote(line)
        if _is_thin_problem_reason(reason):
            findings.append(
                {
                    "severity": "error",
                    "id": "problem_reason_too_thin",
                    "description": (
                        "검토내용 timestamp line must explain why the quoted phrase is problematic "
                        "after the closing quote"
                    ),
                    "detail": line,
                }
            )


def _problem_reason_after_quote(line: str) -> str:
    match = QUOTE_RE.search(line)
    if not match:
        return ""
    return str(line[match.end() :]).strip()


def _is_thin_problem_reason(reason: str) -> bool:
    compact = re.sub(r"\s+", "", str(reason or ""))
    if len(compact) < MIN_PROBLEM_REASON_CHARS:
        return True
    return any(compact == re.sub(r"\s+", "", phrase) for phrase in GENERIC_REASON_PHRASES)


def _nonempty_lines(lines: Iterable[str]) -> List[str]:
    return [str(line).strip() for line in lines if str(line).strip()]
