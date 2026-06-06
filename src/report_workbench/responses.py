"""Manual Codex response intake for HWPX insertion candidates."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .content_qa import TIME_RANGE_RE
from .prompt_packets import prompt_filename
from .timestamps import source_time_range_display


SECTION_LABELS = {
    "source_content": "자료내용",
    "problem_content": "검토내용",
    "review_opinion": "검토의견",
}
SECTION_ORDER = ["source_content", "problem_content", "review_opinion"]
REPORT_SECTION_ORDER = ["source_content", "problem_content"]
MIN_SOURCE_CONTENT_LINES = 5
LOW_ISSUE_CHANNEL_KEYWORDS = ("ReviewDesk", "SampleSourceB")
AD_EFFECT_KEYWORDS = (
    "광고",
    "협찬",
    "간접광고",
    "브랜드",
    "제품",
    "상품",
    "업체",
    "상호",
    "로고",
    "매장",
    "가격",
    "할인",
    "구매",
    "구입",
    "판매",
    "주문",
    "홈페이지",
    "사이트",
    "앱",
    "어플",
    "전화번호",
    "홍보",
)
QUOTE_RE = re.compile(r'"[^"]+"')


class ResponseImportError(Exception):
    """Raised when a Codex response cannot be tied to a review packet."""


def parse_codex_response(text: str) -> Dict[str, List[str]]:
    """Parse a manual Codex answer into report sections."""

    sections: Dict[str, List[str]] = {key: [] for key in SECTION_ORDER}
    current: Optional[str] = None
    for raw_line in str(text).replace("\r\n", "\n").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("```"):
            continue
        section = _section_key(line)
        if section:
            current = section
            continue
        if current:
            value = _clean_section_line(line)
            if value:
                sections[current].append(value)
    return sections


def import_codex_response_candidate(
    result: Dict[str, Any],
    *,
    prompt_path: Path,
    response_path: Path,
    output_dir: Path,
) -> Dict[str, Any]:
    """Import one manual Codex answer as a reviewable HWPX insertion candidate."""

    prompt_path = Path(prompt_path).expanduser().resolve()
    response_path = Path(response_path).expanduser().resolve()
    output_dir = Path(output_dir)
    packet = _packet_for_prompt(result, prompt_path)
    sections = parse_codex_response(response_path.read_text(encoding="utf-8"))
    validation = validate_response_candidate(packet, sections)
    slug = _candidate_slug(prompt_path)
    json_path = output_dir / f"hwpx-insert-candidate_{slug}.json"
    markdown_path = output_dir / f"hwpx-insert-candidate_{slug}.md"
    candidate = {
        "run_id": result.get("run_id"),
        "status": "needs_review" if validation["passed"] else "needs_fix",
        "insert_ready": False,
        "program": packet.get("program", {}),
        "prompt_path": str(prompt_path),
        "response_path": str(response_path),
        "candidate_json_path": str(json_path),
        "candidate_markdown_path": str(markdown_path),
        "sections": sections,
        "validation": validation,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_candidate_markdown(candidate), encoding="utf-8")
    index = write_candidate_index(output_dir, result.get("run_id", "unknown-run"))
    return {
        "run_id": result.get("run_id"),
        "output_dir": str(output_dir),
        "imported_candidate": candidate,
        "index_path": index["index_path"],
        "index_markdown_path": index["index_markdown_path"],
        "summary": index["summary"],
    }


def approve_response_candidate(
    candidate_path: Path,
    *,
    approved_by: str = "user",
    note: str = "",
    approved_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Approve a validated response candidate for a later HWPX insertion step."""

    candidate_path = Path(candidate_path).expanduser().resolve()
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    validation = candidate.get("validation", {})
    if validation.get("passed") is not True:
        raise ResponseImportError(f"candidate cannot be approved until validation passes: {candidate_path}")
    candidate["status"] = "approved"
    candidate["insert_ready"] = True
    candidate["approval"] = {
        "approved_by": str(approved_by or "user"),
        "approved_at": approved_at or datetime.now(timezone.utc).isoformat(),
        "note": str(note or ""),
    }
    markdown_path = Path(candidate.get("candidate_markdown_path") or candidate_path.with_suffix(".md"))
    candidate["candidate_json_path"] = str(candidate_path)
    candidate["candidate_markdown_path"] = str(markdown_path)
    candidate_path.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_candidate_markdown(candidate), encoding="utf-8")
    index = write_candidate_index(candidate_path.parent, str(candidate.get("run_id", "unknown-run")))
    return {
        "run_id": candidate.get("run_id"),
        "approved_candidate": candidate,
        "index_path": index["index_path"],
        "index_markdown_path": index["index_markdown_path"],
        "summary": index["summary"],
    }


def validate_response_candidate(packet: Dict[str, Any], sections: Dict[str, List[str]]) -> Dict[str, Any]:
    """Validate a parsed Codex answer against the originating packet."""

    evidence_ranges = {
        item.get("report_time_range")
        for item in packet.get("evidence", [])
        if isinstance(item, dict) and item.get("report_time_range")
    }
    source_time_ranges = {
        _source_time_range(item)
        for item in packet.get("evidence", [])
        if isinstance(item, dict) and _source_time_range(item)
    }
    return validate_candidate_sections(
        sections,
        program=packet.get("program", {}),
        evidence_ranges=evidence_ranges,
        source_time_ranges=source_time_ranges,
    )


def validate_candidate_sections(
    sections: Dict[str, List[str]],
    *,
    program: Optional[Dict[str, Any]] = None,
    evidence_ranges: Optional[set[str]] = None,
    source_time_ranges: Optional[set[str]] = None,
) -> Dict[str, Any]:
    """Validate candidate report text quality and traceability."""

    findings: List[Dict[str, str]] = []
    known_time_ranges: Optional[set[str]] = None
    if evidence_ranges is not None or source_time_ranges is not None:
        known_time_ranges = set(evidence_ranges or set()) | set(source_time_ranges or set())
    for key in REPORT_SECTION_ORDER:
        if not sections.get(key):
            findings.append(
                {
                    "severity": "error",
                    "id": f"missing_{key}",
                    "description": f"{SECTION_LABELS[key]} section is empty",
                }
            )
    _validate_source_density(sections, findings)
    _validate_problem_structure(sections, findings, source_time_ranges=source_time_ranges)
    _validate_channel_policy(program or {}, sections, findings)
    for key in REPORT_SECTION_ORDER:
        lines = sections.get(key, [])
        for line in lines:
            for timestamp in TIME_RANGE_RE.findall(line):
                if known_time_ranges is not None and timestamp not in known_time_ranges:
                    findings.append(
                        {
                            "severity": "error",
                            "id": "timestamp_not_in_evidence",
                            "description": f"{SECTION_LABELS[key]} uses timestamp not in packet evidence: {timestamp}",
                        }
                    )
            if not _has_report_tone(line):
                findings.append(
                    {
                        "severity": "warning",
                        "id": "tone_not_report_style",
                        "description": f"{SECTION_LABELS[key]} line should end with ~함: {line}",
                    }
                )
    has_errors = any(finding["severity"] == "error" for finding in findings)
    return {"passed": not has_errors, "findings": findings}


def render_candidate_markdown(candidate: Dict[str, Any]) -> str:
    """Render one insertion candidate for human review."""

    program = candidate.get("program", {})
    validation = candidate.get("validation", {})
    lines = [
        "# HWPX Insert Candidate",
        "",
        f"- Run: `{candidate.get('run_id', '-')}`",
        f"- Status: `{candidate.get('status', '-')}`",
        f"- Insert ready: `{candidate.get('insert_ready', False)}`",
        f"- Validation: `{'PASS' if validation.get('passed') else 'FAIL'}`",
        f"- Program: {program.get('source_date', '-')} {program.get('channel', '-')} {program.get('program_title', '-')}",
        f"- Prompt: `{candidate.get('prompt_path', '-')}`",
        f"- Response: `{candidate.get('response_path', '-')}`",
        "",
    ]
    approval = candidate.get("approval")
    if approval:
        lines.extend(
            [
                "## Approval",
                "",
                f"- Approved by: {approval.get('approved_by', '-')}",
                f"- Approved at: `{approval.get('approved_at', '-')}`",
                f"- Note: {approval.get('note', '')}",
                "",
            ]
        )
    for key in REPORT_SECTION_ORDER:
        lines.extend([f"## {SECTION_LABELS[key]}", ""])
        values = candidate.get("sections", {}).get(key, [])
        if values:
            lines.extend(f"- {value}" for value in values)
        else:
            lines.append("-")
        lines.append("")
    findings = validation.get("findings", [])
    lines.extend(["## Validation Findings", ""])
    if findings:
        for finding in findings:
            lines.append(
                f"- [{finding.get('severity', '-')}] {finding.get('id', '-')}: {finding.get('description', '-')}"
            )
    else:
        lines.append("- No findings")
    lines.append("")
    return "\n".join(lines)


def write_candidate_index(output_dir: Path, run_id: str) -> Dict[str, Any]:
    """Write JSON and Markdown indexes for all HWPX insertion candidates."""

    output_dir = Path(output_dir)
    candidates = []
    for path in sorted(output_dir.glob("hwpx-insert-candidate_*.json")):
        candidates.append(json.loads(path.read_text(encoding="utf-8")))
    index_path = output_dir / f"hwpx-insert-candidates_{run_id}.json"
    index_markdown_path = output_dir / f"hwpx-insert-candidates_{run_id}.md"
    summary = {
        "candidates": len(candidates),
        "needs_review": sum(1 for item in candidates if item.get("status") == "needs_review"),
        "needs_fix": sum(1 for item in candidates if item.get("status") == "needs_fix"),
        "approved": sum(1 for item in candidates if item.get("status") == "approved"),
        "insert_ready": sum(1 for item in candidates if item.get("insert_ready") is True),
    }
    payload = {"run_id": run_id, "summary": summary, "candidates": candidates}
    output_dir.mkdir(parents=True, exist_ok=True)
    index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    index_markdown_path.write_text(_render_candidate_index_markdown(payload), encoding="utf-8")
    return {
        "index_path": str(index_path),
        "index_markdown_path": str(index_markdown_path),
        "summary": summary,
    }


def _packet_for_prompt(result: Dict[str, Any], prompt_path: Path) -> Dict[str, Any]:
    name = Path(prompt_path).name
    for packet in result.get("packets", []):
        if prompt_filename(packet) == name:
            return packet
    raise ResponseImportError(f"prompt does not match any draft packet: {prompt_path}")


def _section_key(line: str) -> Optional[str]:
    normalized = re.sub(r"^[#\-\*\s0-9.)○●■]+", "", line).strip().rstrip(":：")
    for key, label in SECTION_LABELS.items():
        if normalized == label:
            return key
    return None


def _clean_section_line(line: str) -> str:
    value = re.sub(r"^(?:[-*]\s*|\d+[.)]\s*)", "", line).strip()
    return value


def _has_report_tone(line: str) -> bool:
    value = str(line).strip().rstrip(".。")
    if value == "없음":
        return True
    if _is_related_regulation_line(value):
        return True
    return value.endswith("함")


def _validate_source_density(
    sections: Dict[str, List[str]],
    findings: List[Dict[str, str]],
) -> None:
    lines = [line for line in sections.get("source_content", []) if str(line).strip()]
    if lines and len(lines) < MIN_SOURCE_CONTENT_LINES:
        findings.append(
            {
                "severity": "error",
                "id": "source_content_too_short",
                "description": (
                    f"자료내용 must contain at least {MIN_SOURCE_CONTENT_LINES} lines; "
                    f"found {len(lines)}"
                ),
            }
        )


def _validate_problem_structure(
    sections: Dict[str, List[str]],
    findings: List[Dict[str, str]],
    *,
    source_time_ranges: Optional[set[str]] = None,
) -> None:
    lines = [str(line).strip() for line in sections.get("problem_content", []) if str(line).strip()]
    if not lines or _is_no_issue_problem(lines):
        return
    timestamp_indexes = [index for index, line in enumerate(lines) if TIME_RANGE_RE.search(line)]
    if not timestamp_indexes:
        findings.append(
            {
                "severity": "error",
                "id": "problem_content_requires_timestamp_or_none",
                "description": "검토내용 must be exactly 없음 or contain timestamped issue lines",
            }
        )
        return
    for position, index in enumerate(timestamp_indexes):
        _validate_problem_line_detail(
            lines[index],
            findings,
            source_time_ranges=source_time_ranges,
        )
        next_index = timestamp_indexes[position + 1] if position + 1 < len(timestamp_indexes) else len(lines)
        related_lines = lines[index + 1 : next_index]
        if not any(_is_related_regulation_line(line) for line in related_lines):
            findings.append(
                {
                    "severity": "error",
                    "id": "problem_regulation_pair_missing",
                    "description": (
                        "Each timestamped 검토내용 line must be followed by a related regulation "
                        f"before the next timestamp: {lines[index]}"
                    ),
                }
            )


def _validate_problem_line_detail(
    line: str,
    findings: List[Dict[str, str]],
    *,
    source_time_ranges: Optional[set[str]] = None,
) -> None:
    ranges = TIME_RANGE_RE.findall(line)
    has_source_range = len(ranges) >= 2
    if source_time_ranges is not None:
        has_source_range = any(timestamp in source_time_ranges for timestamp in ranges)
    if not has_source_range:
        findings.append(
            {
                "severity": "error",
                "id": "problem_source_time_missing",
                "description": (
                    "Each timestamped 검토내용 line must include the video source minute/second range "
                    f"after the source time: {line}"
                ),
            }
        )
    if not QUOTE_RE.search(line):
        findings.append(
            {
                "severity": "error",
                "id": "problem_quote_missing",
                "description": f'Each timestamped 검토내용 line must quote script evidence with "": {line}',
            }
        )


def _validate_channel_policy(
    program: Dict[str, Any],
    sections: Dict[str, List[str]],
    findings: List[Dict[str, str]],
) -> None:
    if not _is_low_issue_channel(program):
        return
    problem_lines = [str(line).strip() for line in sections.get("problem_content", []) if str(line).strip()]
    if not problem_lines or _is_no_issue_problem(problem_lines):
        return
    timestamp_lines = [line for line in problem_lines if TIME_RANGE_RE.search(line)]
    if not timestamp_lines:
        return
    if not any(_contains_ad_effect_keyword(line) for line in timestamp_lines):
        channel = str(program.get("channel", "")).strip() or "unknown channel"
        findings.append(
            {
                "severity": "error",
                "id": "channel_policy_requires_ad_effect",
                "description": (
                    f"{channel} 검토내용은 과도한 광고효과가 명확한 timestamp line만 허용함"
                ),
            }
        )


def _is_no_issue_problem(lines: List[str]) -> bool:
    return len(lines) == 1 and lines[0].strip() == "없음"


def _is_related_regulation_line(line: str) -> bool:
    return str(line).strip().startswith("관련 기준:")


def _is_low_issue_channel(program: Dict[str, Any]) -> bool:
    channel = str(program.get("channel", ""))
    return any(keyword in channel for keyword in LOW_ISSUE_CHANNEL_KEYWORDS)


def _contains_ad_effect_keyword(line: str) -> bool:
    return any(keyword in line for keyword in AD_EFFECT_KEYWORDS)


def _source_time_range(item: Dict[str, Any]) -> str:
    if item.get("source_time_range"):
        return str(item["source_time_range"])
    if item.get("source_start_seconds") is None:
        return ""
    return source_time_range_display(item.get("source_start_seconds"), item.get("source_end_seconds"))


def _candidate_slug(prompt_path: Path) -> str:
    stem = Path(prompt_path).stem
    prefix = "codex-draft-prompt_"
    if stem.startswith(prefix):
        stem = stem[len(prefix) :]
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in stem).strip("-")
    return safe or "response"


def _render_candidate_index_markdown(payload: Dict[str, Any]) -> str:
    summary = payload["summary"]
    lines = [
        "# HWPX Insert Candidate Index",
        "",
        f"- Run: `{payload.get('run_id', '-')}`",
        f"- Candidates: {summary['candidates']}",
        f"- Needs review: {summary['needs_review']}",
        f"- Needs fix: {summary['needs_fix']}",
        f"- Approved: {summary['approved']}",
        f"- Insert ready: {summary['insert_ready']}",
        "",
        "## Candidates",
        "",
    ]
    for item in payload["candidates"]:
        program = item.get("program", {})
        lines.append(
            "- "
            f"`{item.get('status', '-')}` "
            f"{program.get('source_date', '-')} "
            f"{program.get('channel', '-')} "
            f"{program.get('program_title', '-')} "
            f"-> `{item.get('candidate_markdown_path', '-')}`"
        )
    return "\n".join(lines) + "\n"
