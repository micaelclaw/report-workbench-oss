"""Codex manual prompt packet export."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .timestamps import source_time_range_display


def render_codex_prompt(packet: Dict[str, Any]) -> str:
    """Render one review packet as a paste-ready Codex prompt."""

    program = packet.get("program", {})
    candidates = packet.get("candidates", [])
    evidence = packet.get("evidence", [])
    sections = packet.get("sections", {})
    title = program.get("program_title", "unknown program")
    lines = [
        f"# Codex 수동 보고서 작성 프롬프트: {title}",
        "",
        "아래 지시와 패킷을 바탕으로 자료 검토 보고서 초안을 작성해줘.",
        "",
        "## 핵심 지시",
        "",
        "- 오직 아래 패킷만 근거로 사용할 것.",
        "- 이전 대화, 다른 프로그램, 다른 회차 정보는 모두 무시할 것.",
        "- 워크북 메타데이터를 최상위 기준으로 삼고, 스크립트 evidence와 충돌하는 내용은 확정 표현으로 쓰지 말 것.",
        "- timestamp를 새로 계산하거나 만들지 말 것.",
        "- 문제 구간 자료시각은 evidence의 `report_time_range` 값을, 영상 캡쳐용 분초는 evidence의 `source_time_range` 값을 그대로 사용할 것.",
        "- `자료내용`과 `검토내용`의 문제 설명 문장은 `~함` 문체로 끝낼 것.",
        "- `자료내용`은 evidence가 충분하면 최소 5개, 권장 6~8개 bullet로 작성할 것.",
        "- `자료내용`은 오프닝, 주요 화제/코너 흐름, 주요 출연자 발언, 마무리 흐름을 얇게 압축하지 말고 나누어 적을 것.",
        "- `검토내용`은 문제 1건마다 반드시 `<자료시각> <영상분초> \"문제 발화 원문\" 왜 문제인지` bullet 다음 줄에 `관련 기준:` bullet을 붙여 한 세트로 작성할 것.",
        "- `관련 기준:` 줄은 기준명과 조항만 적고 별도 판단 문구를 붙이지 말 것.",
        "- `\"문제 발화 원문\"`은 evidence의 실제 문구를 짧게 인용하고, 닫는 따옴표 뒤에는 왜 문제가 되는지 구체적으로 설명할 것.",
        "- 여러 시간대를 하나의 `관련 기준` 줄로 묶지 말고, 각 시간대마다 관련 기준을 반복해서 연결할 것.",
        "- `final_problem`은 검토내용에 우선 반영하고, `review_candidate`는 확정 표현을 피하고 사용자 검토 후보로 분리할 것.",
        "- 후보가 `rejected_or_no_issue`뿐이거나 채널별 판단 기준상 반영할 문제가 없으면 검토내용은 정확히 `없음`으로 작성할 것.",
        "- `검토의견` 섹션은 작성하지 말 것.",
        "- 출력은 아래 `출력 형식`만 따르고, 코드블록은 만들지 말 것.",
        "",
        "## 채널별 판단 기준",
        "",
        "- `ReviewDesk`와 `SampleSourceB`은 일반적인 종목·수급·시장 해설 또는 샘플 정보만으로는 검토내용을 만들지 말 것.",
        "- `ReviewDesk`와 `SampleSourceB`은 제품·브랜드·업체·가격·구매 유도·협찬·간접광고 등 과도한 광고효과가 evidence에 명확할 때만 문제 후보로 작성할 것.",
        "- `SampleSourceA`은 범죄·궁금한이야기류 편성이 많으므로 범죄 표현, 피해자 인권, 선정성, 폭력성, 개인정보 노출, 청소년 보호 리스크를 우선 검토할 것.",
        "",
    ]
    profile_lines = _style_profile_lines(packet.get("style_profile"))
    if profile_lines:
        lines.extend(profile_lines)
    lines.extend(
        [
            "## 출력 형식",
            "",
            "○ 자료내용",
            "- ...함",
            "- ...함",
            "- ...함",
            "- ...함",
            "- ...함",
            "",
            "○ 검토내용",
            "- <HH:MM~HH:MM> <MM:SS~MM:SS> \"문제 발화 원문\" ... 문제가 되는 이유를 설명함",
            "- 관련 기준: 자료검토에 관한 기준 제00조(조항명)",
            "- <HH:MM~HH:MM> <MM:SS~MM:SS> \"문제 발화 원문\" ... 문제가 되는 이유를 설명함",
            "- 관련 기준: 자료검토에 관한 기준 제00조(조항명)",
            "",
            "문제가 없을 때:",
            "- 없음",
            "",
            "## 워크북 메타데이터",
            "",
            f"- 프로그램명: {program.get('program_title', '-')}",
            f"- 자료사명: {program.get('channel', '-')}",
            f"- 자료일자: {program.get('source_date', '-')}",
            f"- 자료시간: {program.get('source_time', '-')}",
            f"- 프로그램 유형: {program.get('program_type', '-')}",
            f"- 등급: {program.get('rating', '-')}",
            f"- 진행/출연: {program.get('cast', '-')}",
            f"- 개요: {program.get('overview', '-')}",
            "",
            "## Deterministic Evidence",
            "",
        ]
    )
    for item in _select_evidence(evidence, candidates):
        lines.append(
            "- "
            f"{item.get('report_time_range', '-')}"
            f" / source_time_range={_source_time_range(item)}"
            f" / source_seconds={item.get('source_start_seconds', '-')}"
            f"~{item.get('source_end_seconds', '-')}"
            f" / line={item.get('line_number', '-')}"
            f" / {item.get('text', '')}"
        )
    lines.extend(["", "## Issue Candidates", ""])
    for candidate in candidates:
        lines.extend(_candidate_lines(candidate))
    lines.extend(["", "## Local Draft 참고", ""])
    for key, label in [
        ("source_content", "자료내용"),
        ("problem_content", "검토내용"),
    ]:
        lines.append(f"### {label}")
        for value in sections.get(key, []):
            lines.append(f"- {value}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def export_codex_prompts(
    result: Dict[str, Any],
    output_dir: Path,
    *,
    style_profiles: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Write one prompt per review packet plus an index."""

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    prompts: List[Dict[str, str]] = []
    for packet in result.get("packets", []):
        packet = _packet_with_style_profile(packet, style_profiles)
        path = output_dir / prompt_filename(packet)
        path.write_text(render_codex_prompt(packet), encoding="utf-8")
        program = packet.get("program", {})
        prompts.append(
            {
                "program_title": str(program.get("program_title", "")),
                "source_date": str(program.get("source_date", "")),
                "path": str(path),
            }
        )
    index_path = output_dir / f"codex-draft-prompts_{result.get('run_id', 'unknown-run')}.md"
    index_path.write_text(_render_index(result, prompts), encoding="utf-8")
    return {
        "run_id": result.get("run_id"),
        "output_dir": str(output_dir),
        "index_path": str(index_path),
        "summary": {"prompts": len(prompts)},
        "prompts": prompts,
    }


def load_review_packets(path: Path) -> Dict[str, Any]:
    """Load a draft packet JSON file."""

    return json.loads(Path(path).read_text(encoding="utf-8"))


def _packet_with_style_profile(
    packet: Dict[str, Any],
    style_profiles: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    if not style_profiles or packet.get("style_profile"):
        return packet
    from .style_profiles import profile_for_program

    profile = profile_for_program(style_profiles, packet.get("program", {}))
    if not profile:
        return packet
    return {**packet, "style_profile": profile}


def _style_profile_lines(profile: Optional[Dict[str, Any]]) -> List[str]:
    if not profile:
        return []
    lines = [
        "## 과거 보고서 작성 스타일",
        "",
        f"- 기준 프로그램: {profile.get('channel', '-')} / {profile.get('program_title_base', '-')}",
        f"- 과거 블록: {profile.get('report_blocks', 0)}건, 검토내용 작성: {profile.get('problem_blocks', 0)}건",
    ]
    for guidance in profile.get("guidance", [])[:5]:
        lines.append(f"- {guidance}")
    common_rules = profile.get("common_rules", [])[:4]
    if common_rules:
        lines.append(
            "- 자주 연결된 기준: "
            + ", ".join(str(item.get("rule", "-")) for item in common_rules)
        )
    examples = profile.get("example_problem_lines", [])[:3]
    if examples:
        lines.append("- 과거 검토내용 예시:")
        for example in examples:
            lines.append(f"  - {example}")
    lines.append("")
    return lines


def _select_evidence(evidence: List[Dict[str, Any]], candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    selected: List[Dict[str, Any]] = []
    candidate_ranges = {
        item.get("report_time_range")
        for candidate in candidates
        for item in candidate.get("evidence", [])
        if item.get("report_time_range")
    }
    for item in evidence:
        if item.get("report_time_range") in candidate_ranges:
            selected.append(item)
    if len(selected) < 12:
        step = max(1, len(evidence) // 12) if evidence else 1
        for item in evidence[0::step]:
            if item not in selected:
                selected.append(item)
            if len(selected) >= 20:
                break
    return selected[:20]


def _candidate_lines(candidate: Dict[str, Any]) -> List[str]:
    lines = [
        f"- status: {candidate.get('status', '-')}",
        f"  category: {candidate.get('category', '-')}",
        f"  confidence: {candidate.get('confidence', '-')}",
        f"  reason: {candidate.get('reason', '-')}",
    ]
    for item in candidate.get("evidence", []):
        lines.append(
            "  evidence: "
            f"{item.get('report_time_range', '-')}"
            f" / source_time_range={_source_time_range(item)}"
            f" / {item.get('text', '')}"
        )
    for ref in candidate.get("regulation_refs", []):
        lines.append(
            "  regulation: "
            f"{ref.get('regulation_name', '-')}"
            f" {ref.get('article', '')}"
            f"({ref.get('title', '')})"
        )
    return lines


def _source_time_range(item: Dict[str, Any]) -> str:
    if item.get("source_time_range"):
        return str(item["source_time_range"])
    if item.get("source_start_seconds") is None:
        return "-"
    return source_time_range_display(item.get("source_start_seconds"), item.get("source_end_seconds"))


def prompt_filename(packet: Dict[str, Any]) -> str:
    """Return the stable prompt filename for a review packet."""

    transcript = Path(str(packet.get("transcript_path", ""))).stem
    if transcript.startswith("transcript_"):
        transcript = transcript[len("transcript_") :]
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in transcript).strip("-")
    return f"codex-draft-prompt_{safe or 'packet'}.md"


def _render_index(result: Dict[str, Any], prompts: List[Dict[str, str]]) -> str:
    lines = [
        "# Codex Draft Prompt Index",
        "",
        f"- Run: `{result.get('run_id', '-')}`",
        f"- Prompts: {len(prompts)}",
        "",
        "## Prompts",
        "",
    ]
    for item in prompts:
        lines.append(
            f"- {item['source_date']} {item['program_title']}: `{item['path']}`"
        )
    return "\n".join(lines) + "\n"
