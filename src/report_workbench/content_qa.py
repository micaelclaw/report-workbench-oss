"""Content QA for generated review packets."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List

from .timestamps import source_time_range_display

TIME_RANGE_RE = re.compile(r"<\d{1,3}:\d{2}~\d{1,3}:\d{2}>")


@dataclass(frozen=True)
class ContentQaReport:
    """Draft QA result."""

    passed: bool
    findings: List[str]

    def to_dict(self) -> Dict[str, object]:
        return {"passed": self.passed, "findings": self.findings}


def validate_review_packet(packet) -> ContentQaReport:
    """Validate tone and timestamp traceability in a review packet."""

    findings: List[str] = []
    evidence_ranges = _evidence_time_ranges(packet.evidence)
    for section_name, lines in _section_lines(packet).items():
        for line in lines:
            clean = _clean_line(line)
            for timestamp in TIME_RANGE_RE.findall(line):
                if timestamp not in evidence_ranges:
                    findings.append(f"{section_name}: invented timestamp not in evidence: {timestamp}")
            if clean and not _has_report_tone(clean):
                findings.append(f"{section_name}: line must end with ~함: {line}")

    for candidate in packet.candidates:
        if candidate.get("status") in {"final_problem", "review_candidate"} and not candidate.get("regulation_refs"):
            findings.append(f"candidate missing regulation reference: {candidate.get('category')}")

    return ContentQaReport(passed=not findings, findings=findings)


def _evidence_time_ranges(evidence_items) -> set[str]:
    ranges: set[str] = set()
    for evidence in evidence_items:
        if not isinstance(evidence, dict):
            continue
        if evidence.get("report_time_range"):
            ranges.add(evidence["report_time_range"])
        if evidence.get("source_time_range"):
            ranges.add(evidence["source_time_range"])
        elif evidence.get("source_start_seconds") is not None:
            ranges.add(
                source_time_range_display(
                    evidence.get("source_start_seconds"),
                    evidence.get("source_end_seconds"),
                )
            )
    return ranges


def _section_lines(packet) -> Dict[str, List[str]]:
    sections = packet.sections
    return {
        "source_content": list(sections.source_content),
        "problem_content": list(sections.problem_content),
        "review_opinion": list(sections.review_opinion),
    }


def _clean_line(line: str) -> str:
    return str(line).strip().lstrip("- ").strip()


def _has_report_tone(line: str) -> bool:
    if line == "없음":
        return True
    if line.startswith("관련 기준:"):
        return True
    return line.endswith("함")
