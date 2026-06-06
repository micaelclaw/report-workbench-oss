"""Apply approved review candidates to generated HWPX reports."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

from .diagnostics import DiagnosticReport, validate_hwpx
from .package import read_hwpx_files, save_hwpx_preserving_package
from .template import (
    LEFT_QUOTE,
    RIGHT_QUOTE,
    assign_table_ids,
    audit_block_spans,
    clean_program_title,
    escape_xml_text,
    replace_first_text,
    violation_block_spans,
)


SOURCE_PLACEHOLDER = "- 해당 프로그램의 자료 내용 설명"
PROBLEM_PLACEHOLDER = "- 없음"
HANGING_BULLET_INDENT = 1000


class HwpxInsertionError(Exception):
    """Raised when approved candidates cannot be applied safely."""


@dataclass(frozen=True)
class CandidateApplyResult:
    """Result of applying approved candidates to an HWPX package."""

    output_path: Path
    validation: DiagnosticReport
    summary: Dict[str, Any]


def apply_insert_ready_candidates(
    input_path: Path,
    output_path: Path,
    candidates_dir: Path,
) -> CandidateApplyResult:
    """Apply insert-ready candidates to an HWPX shell/report."""

    candidates = load_insert_ready_candidates(candidates_dir)
    if not candidates:
        raise HwpxInsertionError(f"no insert_ready candidates found: {Path(candidates_dir)}")

    files, infos = read_hwpx_files(input_path)
    style_map: Dict[str, str] = {}
    if "Contents/header.xml" in files:
        header_xml = files["Contents/header.xml"].decode("utf-8")
        header_xml, style_map = _ensure_hanging_bullet_styles(header_xml)
        files["Contents/header.xml"] = header_xml.encode("utf-8")
    section = files["Contents/section0.xml"].decode("utf-8")
    section, violation_summaries = apply_violation_summaries_to_section(section, candidates, style_map=style_map)
    section, inserted = apply_candidates_to_section(section, candidates, style_map=style_map)
    if inserted != len(candidates):
        raise HwpxInsertionError(f"only {inserted} of {len(candidates)} insert_ready candidates were applied")

    files["Contents/section0.xml"] = section.encode("utf-8")
    save_hwpx_preserving_package(output_path, files, infos)
    validation = validate_hwpx(output_path)
    return CandidateApplyResult(
        output_path=Path(output_path),
        validation=validation,
        summary={
            "candidates": len(candidates),
            "inserted": inserted,
            "violation_summaries": violation_summaries,
            "output_path": str(Path(output_path)),
        },
    )


def load_insert_ready_candidates(candidates_dir: Path) -> List[Dict[str, Any]]:
    """Load candidates that are explicitly ready for insertion."""

    ready = []
    for path in sorted(Path(candidates_dir).glob("hwpx-insert-candidate_*.json")):
        candidate = json.loads(path.read_text(encoding="utf-8"))
        if (
            candidate.get("insert_ready") is True
            and candidate.get("status") == "approved"
            and candidate.get("validation", {}).get("passed") is True
        ):
            candidate["_source_path"] = str(path)
            ready.append(candidate)
    return ready


def apply_candidates_to_section(
    section_xml: str,
    candidates: Iterable[Dict[str, Any]],
    *,
    style_map: Dict[str, str] | None = None,
) -> Tuple[str, int]:
    """Apply approved candidates to matching audit blocks in section XML."""

    rendered = section_xml
    spans = audit_block_spans(rendered)
    applied_spans = set()
    inserted = 0

    for candidate in candidates:
        match = _matching_span(rendered, spans, candidate, applied_spans)
        if match is None:
            program = candidate.get("program", {})
            raise HwpxInsertionError(f"candidate did not match any audit block: {program.get('program_title', '-')}")
        start, end = match
        block = rendered[start:end]
        new_block = _apply_candidate_to_block(block, candidate, style_map or {})
        rendered = rendered[:start] + new_block + rendered[end:]
        delta = len(new_block) - (end - start)
        spans = _shift_spans(spans, match, delta)
        applied_spans.add((start, start + len(new_block)))
        inserted += 1

    return rendered, inserted


def apply_violation_summaries_to_section(
    section_xml: str,
    candidates: Iterable[Dict[str, Any]],
    *,
    style_map: Dict[str, str] | None = None,
) -> Tuple[str, int]:
    """Replace blank violation-summary pages with problem-only candidate summaries."""

    issue_candidates = _issue_candidates(candidates)
    spans = violation_block_spans(section_xml)
    if not spans:
        if issue_candidates:
            raise HwpxInsertionError("HWPX violation-summary template not found")
        return section_xml, 0

    template = section_xml[spans[0][0] : spans[0][1]]
    rendered = "".join(
        _render_violation_summary_block(template, candidate, index, style_map or {})
        for index, candidate in enumerate(issue_candidates)
    )
    return section_xml[: spans[0][0]] + rendered + section_xml[spans[-1][1] :], len(issue_candidates)


def _matching_span(
    section_xml: str,
    spans: List[Tuple[int, int]],
    candidate: Dict[str, Any],
    applied_spans: set,
) -> Tuple[int, int] | None:
    matches = []
    for span in spans:
        if span in applied_spans:
            continue
        block = section_xml[span[0] : span[1]]
        if _block_matches_candidate(block, candidate):
            matches.append(span)
    if len(matches) > 1:
        program = candidate.get("program", {})
        raise HwpxInsertionError(f"candidate matched multiple audit blocks: {program.get('program_title', '-')}")
    return matches[0] if matches else None


def _block_matches_candidate(block: str, candidate: Dict[str, Any]) -> bool:
    program = candidate.get("program", {})
    title = escape_xml_text(f"{LEFT_QUOTE}{clean_program_title(str(program.get('program_title', '')))}{RIGHT_QUOTE}")
    channel = escape_xml_text(program.get("channel", ""))
    source_datetime = escape_xml_text(_format_candidate_source_datetime(program))
    return title in block and channel in block and source_datetime in block


def _apply_candidate_to_block(block: str, candidate: Dict[str, Any], style_map: Dict[str, str]) -> str:
    sections = candidate.get("sections", {})
    block = _apply_hanging_bullets_between(block, "○ 프로그램 개요", "○ 자료내용", style_map)
    block = _replace_first_text_paragraphs(
        block,
        SOURCE_PLACEHOLDER,
        _section_lines(sections.get("source_content", [])),
        style_map,
    )
    block = _replace_first_text_paragraphs(block, PROBLEM_PLACEHOLDER, _problem_lines(sections), style_map)
    return block


def _issue_candidates(candidates: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        [candidate for candidate in candidates if _has_problem_content(candidate)],
        key=_candidate_order_key,
    )


def _has_problem_content(candidate: Dict[str, Any]) -> bool:
    sections = candidate.get("sections", {})
    for line in sections.get("problem_content", []):
        value = str(line).strip()
        if not value:
            continue
        normalized = re.sub(r"^[\-○\s]+", "", value)
        normalized = re.sub(r"[\s.。]+", "", normalized)
        if normalized not in {"없음", "해당없음", "문제없음", "검토내용없음"}:
            return True
    return False


def _candidate_order_key(candidate: Dict[str, Any]) -> Tuple[str, int, str, str]:
    program = candidate.get("program", {})
    try:
        source_row = int(program.get("source_row", 0) or 0)
    except (TypeError, ValueError):
        source_row = 0
    return (
        str(program.get("source_date", "")),
        source_row,
        str(program.get("source_time", "")),
        str(program.get("program_title", "")),
    )


def _render_violation_summary_block(
    template_block: str,
    candidate: Dict[str, Any],
    index: int,
    style_map: Dict[str, str],
) -> str:
    program = candidate.get("program", {})
    title = f"{LEFT_QUOTE}{clean_program_title(_candidate_value(program, 'program_title'))}{RIGHT_QUOTE}"
    block = template_block
    block = _replace_required_text(block, "자료사명 ", _candidate_value(program, "channel"))
    block = _replace_required_text(block, f"{LEFT_QUOTE}프로그램 제목{RIGHT_QUOTE}", title)
    block = _replace_required_text(block, "○○○", _candidate_value(program, "planner"))
    block = _replace_required_text(block, "○○○", _candidate_value(program, "director"))
    block = _replace_first_available_text(
        block,
        ("진행자/출연자(소속)", "진행자/출연자"),
        _candidate_value(program, "cast"),
    )
    block = _replace_required_text(
        block,
        "2024년 1월 16일(금) 20:30~21:20",
        _format_candidate_source_datetime(program),
    )
    block = _replace_required_text(block, "○○○", _candidate_value(program, "writer"))
    block = _replace_required_text(block, "○○○", _candidate_value(program, "producer"))
    block = _replace_required_text(block, "○○○○○", _candidate_value(program, "program_type"))
    block = _replace_required_text(block, "○○○○○", _candidate_value(program, "rating"))
    block = _replace_violation_problem_paragraphs(block, _problem_lines(candidate.get("sections", {})), style_map)
    block = _set_first_paragraph_page_break(block)
    return assign_table_ids(block, 5000 + index * 10)


def _candidate_value(program: Dict[str, Any], key: str) -> str:
    value = str(program.get(key, "") or "").strip()
    return value or "-"


def _replace_required_text(xml: str, old_text: str, new_text: str) -> str:
    try:
        return replace_first_text(xml, old_text, new_text)
    except ValueError as exc:
        raise HwpxInsertionError(str(exc)) from exc


def _replace_first_available_text(xml: str, old_texts: Tuple[str, ...], new_text: str) -> str:
    for old_text in old_texts:
        if f"<hp:t>{old_text}</hp:t>" in xml:
            return _replace_required_text(xml, old_text, new_text)
    raise HwpxInsertionError(f"HWPX placeholder not found: {' or '.join(old_texts)}")


def _replace_violation_problem_paragraphs(block: str, lines: List[str], style_map: Dict[str, str]) -> str:
    marker = block.find("<hp:t>○ 검토내용</hp:t>")
    if marker < 0:
        raise HwpxInsertionError("HWPX violation-summary problem heading not found")
    paragraphs = [
        match
        for match in re.finditer(r"<hp:p\b[^>]*>.*?</hp:p>", block, re.DOTALL)
        if match.start() > marker and "<hp:t>" in match.group(0)
    ]
    if not paragraphs:
        raise HwpxInsertionError("HWPX violation-summary problem placeholder not found")
    templates = [paragraph.group(0) for paragraph in paragraphs]
    replacement = _render_line_paragraphs(templates, lines, style_map)
    return block[: paragraphs[0].start()] + replacement + block[paragraphs[-1].end() :]


def _replace_first_text_content(xml: str, value: str) -> str:
    return re.sub(
        r"(<hp:t>).*?(</hp:t>)",
        lambda match: f"{match.group(1)}{escape_xml_text(value)}{match.group(2)}",
        xml,
        count=1,
        flags=re.DOTALL,
    )


def _set_first_paragraph_page_break(block: str) -> str:
    match = re.search(r"<hp:p\b[^>]*>", block)
    if not match:
        raise HwpxInsertionError("HWPX violation-summary heading paragraph not found")
    tag = match.group(0)
    if "pageBreak=" in tag:
        new_tag = re.sub(r'pageBreak="[^"]*"', 'pageBreak="1"', tag, count=1)
    else:
        new_tag = tag[:-1] + ' pageBreak="1">'
    return block[: match.start()] + new_tag + block[match.end() :]


def _replace_first_text_paragraphs(
    xml: str,
    old_text: str,
    lines: List[str],
    style_map: Dict[str, str],
) -> str:
    old = f"<hp:t>{old_text}</hp:t>"
    text_start = xml.find(old)
    if text_start < 0:
        raise HwpxInsertionError(f"HWPX placeholder not found: {old_text}")
    start = xml.rfind("<hp:p", 0, text_start)
    end = xml.find("</hp:p>", text_start)
    if start < 0 or end < 0:
        raise HwpxInsertionError(f"HWPX placeholder paragraph not found: {old_text}")
    end += len("</hp:p>")
    replacement = _render_line_paragraphs([xml[start:end]], lines, style_map)
    return xml[:start] + replacement + xml[end:]


def _problem_lines(sections: Dict[str, List[str]]) -> List[str]:
    return _bullet_lines(sections.get("problem_content", []))


def _section_lines(lines: List[str]) -> List[str]:
    return _bullet_lines(lines)


def _bullet_lines(lines: List[str]) -> List[str]:
    values = []
    for line in lines:
        value = str(line).strip()
        if not value:
            continue
        if value.startswith(("-", "○")):
            values.append(value)
        else:
            values.append(f"- {value}")
    return values or ["- 없음"]


def _render_line_paragraphs(templates: List[str], lines: List[str], style_map: Dict[str, str]) -> str:
    if not templates:
        raise HwpxInsertionError("HWPX paragraph template not found")
    default_template = templates[0]
    regulation_template = templates[1] if len(templates) > 1 else default_template
    rendered = []
    for line in lines:
        template = regulation_template if _is_regulation_line(line) else default_template
        paragraph = _replace_first_text_content(template, line)
        if str(line).lstrip().startswith("-"):
            paragraph = _apply_hanging_bullet_style(paragraph, style_map)
        rendered.append(paragraph)
    return "".join(rendered)


def _is_regulation_line(line: str) -> bool:
    return "관련 기준" in str(line)


def _apply_hanging_bullet_style(paragraph: str, style_map: Dict[str, str]) -> str:
    match = re.search(r'paraPrIDRef="([^"]+)"', paragraph)
    if not match:
        return paragraph
    replacement = style_map.get(match.group(1))
    if not replacement:
        return paragraph
    return paragraph[: match.start(1)] + replacement + paragraph[match.end(1) :]


def _apply_hanging_bullets_between(block: str, start_text: str, end_text: str, style_map: Dict[str, str]) -> str:
    if not style_map:
        return block
    start = block.find(start_text)
    if start < 0:
        return block
    end = block.find(end_text, start + len(start_text))
    if end < 0:
        end = len(block)
    segment = block[start:end]
    rendered = []
    cursor = 0
    for match in re.finditer(r"<hp:p\b[^>]*>.*?</hp:p>", segment, re.DOTALL):
        paragraph = match.group(0)
        text = "".join(re.findall(r"<hp:t>(.*?)</hp:t>", paragraph, re.DOTALL)).strip()
        rendered.append(segment[cursor : match.start()])
        if text.startswith("-"):
            rendered.append(_apply_hanging_bullet_style(paragraph, style_map))
        else:
            rendered.append(paragraph)
        cursor = match.end()
    rendered.append(segment[cursor:])
    return block[:start] + "".join(rendered) + block[end:]


def _ensure_hanging_bullet_styles(header_xml: str) -> Tuple[str, Dict[str, str]]:
    matches = list(re.finditer(r"<hh:paraPr\b[^>]*\bid=\"(\d+)\".*?</hh:paraPr>", header_xml, re.DOTALL))
    if not matches:
        return header_xml, {}

    used_ids = {int(match.group(1)) for match in matches}
    next_id = max(used_ids) + 1
    style_map: Dict[str, str] = {}
    clones = []
    for match in matches:
        old_id = match.group(1)
        while next_id in used_ids:
            next_id += 1
        new_id = str(next_id)
        used_ids.add(next_id)
        next_id += 1
        style_map[old_id] = new_id
        clone = _clone_hanging_paragraph_style(match.group(0), new_id)
        clones.append(clone)

    insert_at = matches[-1].end()
    rendered = header_xml[:insert_at] + "".join(clones) + header_xml[insert_at:]
    item_count = len(matches) + len(clones)
    rendered = re.sub(
        r'(<hh:paraProperties\b[^>]*\bitemCnt=")\d+(")',
        rf"\g<1>{item_count}\2",
        rendered,
        count=1,
    )
    return rendered, style_map


def _clone_hanging_paragraph_style(style_xml: str, new_id: str) -> str:
    clone = re.sub(
        r'(<hh:paraPr\b[^>]*\bid=")\d+(")',
        rf"\g<1>{new_id}\2",
        style_xml,
        count=1,
    )
    clone = re.sub(r'(<hc:intent\b[^>]*\bvalue=")[^"]+(")', rf"\g<1>-{HANGING_BULLET_INDENT}\2", clone)
    clone = re.sub(r'(<hc:left\b[^>]*\bvalue=")[^"]+(")', r"\g<1>0\2", clone)
    return clone


def _format_candidate_source_datetime(program: Dict[str, Any]) -> str:
    raw_date = str(program.get("source_date", ""))
    raw_time = str(program.get("source_time", ""))
    try:
        value = date.fromisoformat(raw_date)
    except ValueError:
        return f"{raw_date} {raw_time}".strip()
    day = ["월", "화", "수", "목", "금", "토", "일"][value.weekday()]
    return f"{value.year}년 {value.month}월 {value.day}일({day}) {raw_time}"


def _shift_spans(spans: List[Tuple[int, int]], changed: Tuple[int, int], delta: int) -> List[Tuple[int, int]]:
    shifted = []
    for start, end in spans:
        if (start, end) == changed:
            shifted.append((start, end + delta))
        elif start > changed[0]:
            shifted.append((start + delta, end + delta))
        else:
            shifted.append((start, end))
    return shifted
