"""Template characterization and XML rendering helpers for report shells."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date
from typing import List, Sequence, Tuple

from ..models import ProgramRow


SECTION_CLOSE_TAG = "</hs:sec>"
LEFT_QUOTE = "\u2018"
RIGHT_QUOTE = "\u2019"


@dataclass(frozen=True)
class TemplateParts:
    """Detected XML regions from the current HWPX template."""

    raw_section: str
    prefix: str
    audit_template: str
    violation_template: str = ""
    close_tag: str = SECTION_CLOSE_TAG


def extract_template_parts(section_xml: str) -> TemplateParts:
    """Detect list/header prefix and the blank audit block template."""

    if not section_xml.endswith(SECTION_CLOSE_TAG):
        raise ValueError("section0.xml does not end with </hs:sec>")

    audit_starts = _audit_outer_starts(section_xml)
    if len(audit_starts) < 2:
        raise ValueError("at least two audit blocks are required to extract a template")

    first_audit_start = audit_starts[0]
    prefix_region = section_xml[:first_audit_start]
    violation_starts = _violation_outer_starts(prefix_region)
    if violation_starts:
        prefix = prefix_region[: violation_starts[0]]
        violation_end = violation_starts[1] if len(violation_starts) > 1 else len(prefix_region)
        violation_template = prefix_region[violation_starts[0] : violation_end]
    else:
        prefix = prefix_region
        violation_template = ""
    audit_template = section_xml[audit_starts[0] : audit_starts[1]]
    return TemplateParts(
        raw_section=section_xml,
        prefix=prefix,
        audit_template=audit_template,
        violation_template=violation_template,
    )


def render_section_shell(parts: TemplateParts, programs: Sequence[ProgramRow]) -> str:
    """Render a shell section from template parts and workbook rows."""

    prefix = rebuild_list_tables(parts.prefix, programs)
    blocks = "".join(render_audit_block(parts.audit_template, program, index) for index, program in enumerate(programs))
    return prefix + parts.violation_template + blocks + parts.close_tag


def audit_block_spans(section_xml: str) -> List[Tuple[int, int]]:
    """Return outer section spans for generated audit blocks."""

    starts = _audit_outer_starts(section_xml)
    close_start = section_xml.rfind(SECTION_CLOSE_TAG)
    if close_start < 0:
        close_start = len(section_xml)
    spans: List[Tuple[int, int]] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else close_start
        spans.append((start, end))
    return spans


def violation_block_spans(section_xml: str) -> List[Tuple[int, int]]:
    """Return outer spans for violation-summary pages before audit blocks."""

    audit_starts = _audit_outer_starts(section_xml)
    close_start = section_xml.rfind(SECTION_CLOSE_TAG)
    if close_start < 0:
        close_start = len(section_xml)
    stop = audit_starts[0] if audit_starts else close_start
    starts = _violation_outer_starts(section_xml[:stop])
    spans: List[Tuple[int, int]] = []
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else stop
        spans.append((start, end))
    return spans


def rebuild_list_tables(prefix: str, programs: Sequence[ProgramRow]) -> str:
    """Rebuild the three list tables while preserving their original row counts."""

    table_matches = [
        match
        for match in re.finditer(r"<hp:tbl\b[^>]*>.*?</hp:tbl>", prefix, re.DOTALL)
        if "순서" in match.group(0)
    ]
    if len(table_matches) != 3:
        raise ValueError(f"expected 3 list tables, found {len(table_matches)}")

    chunks = _chunk_programs(programs, [14, 13, 15])
    total_minutes = sum(program.duration_minutes for program in programs)
    rendered = prefix
    blank_template = _find_blank_row(table_matches[-1].group(0))

    for page_index in reversed(range(3)):
        match = table_matches[page_index]
        table_xml = match.group(0)
        new_table = _render_list_table(
            table_xml,
            chunks[page_index],
            start_order=sum(len(chunk) for chunk in chunks[:page_index]) + 1,
            total_minutes=total_minutes,
            blank_template=blank_template,
        )
        rendered = rendered[: match.start()] + new_table + rendered[match.end() :]
    return rendered


def render_audit_block(template_block: str, program: ProgramRow, index: int) -> str:
    """Render one audit block for a program row."""

    block = template_block
    block = replace_first_text(block, "자료사명 ", program.channel)
    block = replace_first_text(block, f"{LEFT_QUOTE}프로그램 제목{RIGHT_QUOTE}", f"{LEFT_QUOTE}{clean_program_title(program.program_title)}{RIGHT_QUOTE}")
    block = replace_first_text(block, "○○○", program.planner)
    block = replace_first_text(block, "○○○", program.director)
    block = replace_first_text(block, "진행자/출연자(소속)", program.cast)
    block = replace_first_text(block, "2024년 1월 16일(금) 20:30~21:20", format_source_datetime(program))
    block = replace_first_text(block, "○○○", program.writer)
    block = replace_first_text(block, "○○○", program.producer)
    block = replace_first_text(block, "○○○○○", program.program_type)
    block = replace_first_text(block, "○○○○○", program.rating)
    block = replace_first_text(block, "- 해당 프로그램이 어떤 것인지 알 수 있도록 설명", f"- {program.overview}")
    return assign_table_ids(block, 1000 + index * 10)


def assign_table_ids(xml: str, start_id: int) -> str:
    """Assign unique table ids inside a generated block."""

    counter = start_id

    def replace(match: re.Match[str]) -> str:
        nonlocal counter
        prefix, _old, suffix = match.groups()
        value = f'{prefix}{counter}{suffix}'
        counter += 1
        return value

    return re.sub(r"(<hp:tbl\b[^>]*\bid=\")(\d+)(\")", replace, xml)


def replace_first_text(xml: str, old_text: str, new_text: str) -> str:
    """Replace the first exact hp:t text occurrence."""

    old = f"<hp:t>{old_text}</hp:t>"
    new = f"<hp:t>{escape_xml_text(new_text)}</hp:t>"
    if old not in xml:
        raise ValueError(f"template text not found: {old_text}")
    return xml.replace(old, new, 1)


def replace_cell_text(cell_xml: str, value: str) -> str:
    """Replace the first hp:t content in a table cell."""

    return re.sub(
        r"(<hp:t>).*?(</hp:t>)",
        lambda match: f"{match.group(1)}{value}{match.group(2)}",
        cell_xml,
        count=1,
        flags=re.DOTALL,
    )


def format_source_datetime(program: ProgramRow) -> str:
    d = program.source_date
    day = ["월", "화", "수", "목", "금", "토", "일"][d.weekday()]
    return f"{d.year}년 {d.month}월 {d.day}일({day}) {program.source_time}"


def clean_program_title(title: str) -> str:
    return re.sub(r"\(\s*재\s*\)", "", title).strip()


def replay_label(program: ProgramRow) -> str:
    if re.search(r"\(\s*재\s*\)", program.program_title) or "재방" in program.source_detail:
        return "재방"
    return "본방"


def escape_xml_text(value: str) -> str:
    return html.escape(str(value or "-"), quote=False)


def _render_list_table(
    table_xml: str,
    programs: Sequence[ProgramRow],
    *,
    start_order: int,
    total_minutes: int,
    blank_template: str,
) -> str:
    rows = [match.group(0) for match in re.finditer(r"<hp:tr\b.*?</hp:tr>", table_xml, re.DOTALL)]
    header = rows[0]
    data_template = rows[1]
    total_template = rows[-1]
    capacity = len(rows) - 2
    rendered_rows = [header]

    for offset in range(capacity):
        row_addr = offset + 1
        if offset < len(programs):
            rendered_rows.append(_render_program_list_row(data_template, programs[offset], start_order + offset, row_addr))
        else:
            rendered_rows.append(_blank_row(blank_template, row_addr))
    rendered_rows.append(_render_total_row(total_template, total_minutes, len(rows) - 1))

    header_start = table_xml.find(rows[0])
    total_end = table_xml.rfind(rows[-1]) + len(rows[-1])
    rebuilt = table_xml[:header_start]
    rebuilt += "".join(rendered_rows)
    rebuilt += table_xml[total_end:]
    rebuilt = re.sub(r'rowCnt="\d+"', f'rowCnt="{len(rendered_rows)}"', rebuilt, count=1)
    return rebuilt


def _render_program_list_row(template_row: str, program: ProgramRow, order: int, row_addr: int) -> str:
    row = _set_row_addr(template_row, row_addr)
    cells = [match.group(0) for match in re.finditer(r"<hp:tc\b.*?</hp:tc>", row, re.DOTALL)]
    values = [
        escape_xml_text(order),
        f"{_format_short_date(program.source_date)}<hp:lineBreak/>({program.daily_cumulative_minutes}분)",
        f"{escape_xml_text(program.source_time)}<hp:lineBreak/>({program.duration_minutes}분)",
        escape_xml_text(program.channel),
        escape_xml_text(clean_program_title(program.program_title)),
        escape_xml_text(program.program_type),
        escape_xml_text(replay_label(program)),
    ]
    for cell, value in zip(cells, values):
        row = row.replace(cell, replace_cell_text(cell, value), 1)
    return row


def _blank_row(template_row: str, row_addr: int) -> str:
    row = _set_row_addr(template_row, row_addr)
    cells = [match.group(0) for match in re.finditer(r"<hp:tc\b.*?</hp:tc>", row, re.DOTALL)]
    for cell in cells:
        row = row.replace(cell, replace_cell_text(cell, ""), 1)
    return row


def _render_total_row(template_row: str, total_minutes: int, row_addr: int) -> str:
    row = _set_row_addr(template_row, row_addr)
    return replace_cell_text(row, f"총 {total_minutes:,}분")


def _set_row_addr(row_xml: str, row_addr: int) -> str:
    return re.sub(r'rowAddr="\d+"', f'rowAddr="{row_addr}"', row_xml)


def _find_blank_row(table_xml: str) -> str:
    rows = [match.group(0) for match in re.finditer(r"<hp:tr\b.*?</hp:tr>", table_xml, re.DOTALL)]
    for row in rows[1:-1]:
        texts = [re.sub(r"<[^>]+>", "", text).strip() for text in re.findall(r"<hp:t>(.*?)</hp:t>", row, re.DOTALL)]
        if not any(texts):
            return row
    return rows[-2]


def _format_short_date(value: date) -> str:
    return f"{value.month}/{value.day}"


def _chunk_programs(programs: Sequence[ProgramRow], capacities: Sequence[int]) -> List[Sequence[ProgramRow]]:
    chunks: List[Sequence[ProgramRow]] = []
    start = 0
    for capacity in capacities:
        chunks.append(programs[start : start + capacity])
        start += capacity
    if start < len(programs):
        raise ValueError(f"too many programs for template list tables: {len(programs)}")
    return chunks


def _audit_outer_starts(section_xml: str) -> List[int]:
    starts: List[int] = []
    for marker in re.finditer("방 송 심 의 일 지", section_xml):
        table_start = _rfind_tag_start(section_xml, "hp:tbl", marker.start())
        p_start = _rfind_tag_start(section_xml, "hp:p", table_start)
        if p_start >= 0:
            starts.append(p_start)
    return starts


def _violation_outer_starts(section_xml: str) -> List[int]:
    starts: List[int] = []
    for marker in re.finditer("검토기준 위반사항", section_xml):
        table_start = _rfind_tag_start(section_xml, "hp:tbl", marker.start())
        p_start = _rfind_tag_start(section_xml, "hp:p", table_start)
        if p_start >= 0 and (not starts or starts[-1] != p_start):
            starts.append(p_start)
    return starts


def _rfind_tag_start(xml: str, tag: str, end: int) -> int:
    with_attrs = xml.rfind(f"<{tag} ", 0, end)
    without_attrs = xml.rfind(f"<{tag}>", 0, end)
    return max(with_attrs, without_attrs)
