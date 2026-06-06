"""Program style profiles extracted from previous HWPX reports."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .quality import extract_hwpx_text


KNOWN_CHANNELS = ("SampleSourceA", "SampleSourceB", "ReviewDesk")
SAMPLE_SOURCE_A_TITLE_KEYWORDS = (
    "Daily Review",
    "Case Study Weekly",
    "Field Notes",
)
SAMPLE_SOURCE_B_TITLE_KEYWORDS = ("Product Review", "Field Guide", "Case Log")
REVIEW_DESK_TITLE_KEYWORDS = (
    "ReviewDesk",
    "Market Notes",
    "Operations Brief",
    "Case Review",
    "Quality Roundup",
)
RULE_RE = re.compile(r"제\d+조(?:의\d+)?(?:\([^)]*\))?")
EPISODE_RE = re.compile(r"\([^)]*\d+\s*회[^)]*\)")
TRAILING_RERUN_RE = re.compile(r"\s*\(?재\)?\s*$")


def default_style_profiles_output(workspace_root: Path) -> Path:
    """Return the default program style profile JSON path."""

    return Path(workspace_root) / "01_reference" / "program-style-profiles.json"


def default_style_profiles_markdown_output(workspace_root: Path) -> Path:
    """Return the default program style profile Markdown path."""

    return Path(workspace_root) / "01_reference" / "program-style-profiles.md"


def build_style_profiles(report_paths: Iterable[Path]) -> Dict[str, Any]:
    """Build program-level writing profiles from previous final reports."""

    paths = [Path(path).expanduser().resolve() for path in report_paths]
    blocks: List[Dict[str, Any]] = []
    unreadable: List[str] = []
    for path in paths:
        try:
            blocks.extend(extract_report_blocks(path))
        except Exception:
            unreadable.append(str(path))

    grouped: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        channel = normalize_channel(block.get("channel", ""), block.get("program_title", ""))
        title = normalize_program_title(block.get("program_title", ""))
        if not title:
            continue
        grouped[(channel, title)].append({**block, "channel": channel, "program_title_base": title})

    profiles = [_build_profile(channel, title, items) for (channel, title), items in sorted(grouped.items())]
    return {
        "summary": {
            "reports": len(paths),
            "unreadable_reports": len(unreadable),
            "blocks": len(blocks),
            "profiles": len(profiles),
        },
        "unreadable_reports": unreadable,
        "profiles": profiles,
    }


def extract_report_blocks(path: Path) -> List[Dict[str, Any]]:
    """Extract report item blocks from one HWPX final report."""

    path = Path(path).expanduser().resolve()
    lines = _nonempty_lines(extract_hwpx_text(path).splitlines())
    starts = [index for index, line in enumerate(lines) if line == "검토기준 위반사항 및 특이사항"]
    blocks: List[Dict[str, Any]] = []
    for position, start in enumerate(starts):
        end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        raw_block = lines[start:end]
        block = _parse_report_block(raw_block)
        if block.get("program_title"):
            block["source_report_path"] = str(path)
            block["run_id"] = path.parent.parent.name if path.parent.name == "07_final" else ""
            blocks.append(block)
    return blocks


def write_style_profiles_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write style profiles as JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_style_profiles_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write a human-readable style profile summary."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_style_profiles_markdown(report), encoding="utf-8")


def render_style_profiles_markdown(report: Dict[str, Any]) -> str:
    """Render program style profiles as compact Markdown."""

    summary = report.get("summary", {})
    lines = [
        "# Program Style Profiles",
        "",
        f"- Reports: {summary.get('reports', 0)}",
        f"- Blocks: {summary.get('blocks', 0)}",
        f"- Profiles: {summary.get('profiles', 0)}",
        "",
    ]
    for profile in report.get("profiles", []):
        lines.extend(
            [
                f"## {profile.get('channel', '-')} / {profile.get('program_title_base', '-')}",
                "",
                f"- Report blocks: {profile.get('report_blocks', 0)}",
                f"- Problem blocks: {profile.get('problem_blocks', 0)}",
                f"- Source content avg lines: {profile.get('source_content', {}).get('avg_lines', 0)}",
                "- Guidance:",
            ]
        )
        lines.extend(f"  - {line}" for line in profile.get("guidance", []))
        if profile.get("common_rules"):
            lines.append("- Common rules:")
            lines.extend(
                f"  - {item['rule']}: {item['count']}"
                for item in profile.get("common_rules", [])[:5]
            )
        if profile.get("example_problem_lines"):
            lines.append("- Example problem lines:")
            lines.extend(f"  - {line}" for line in profile.get("example_problem_lines", [])[:3])
        lines.append("")
    return "\n".join(lines)


def load_style_profiles(path: Optional[Path]) -> Dict[str, Any]:
    """Load profile JSON if available."""

    if not path:
        return {}
    profile_path = Path(path).expanduser().resolve()
    if not profile_path.exists():
        return {}
    return json.loads(profile_path.read_text(encoding="utf-8"))


def profile_for_program(profiles_report: Dict[str, Any], program: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Return the closest profile for a workbook program payload."""

    if not profiles_report:
        return None
    channel = normalize_channel(str(program.get("channel", "")), str(program.get("program_title", "")))
    title = normalize_program_title(str(program.get("program_title", "")))
    for profile in profiles_report.get("profiles", []):
        if profile.get("channel") == channel and profile.get("program_title_base") == title:
            return profile
    for profile in profiles_report.get("profiles", []):
        if profile.get("program_title_base") == title:
            return profile
    return None


def normalize_program_title(title: str) -> str:
    """Normalize a program title for profile grouping."""

    value = str(title or "").strip().strip("‘’\"'")
    value = EPISODE_RE.sub("", value)
    value = re.sub(r"<[^>]+>", "", value)
    value = TRAILING_RERUN_RE.sub("", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def normalize_channel(channel: str, title: str = "") -> str:
    """Normalize or infer a known channel for style grouping."""

    value = str(channel or "").strip()
    if value in KNOWN_CHANNELS:
        return value
    title_value = str(title or "")
    if any(keyword in title_value for keyword in SAMPLE_SOURCE_A_TITLE_KEYWORDS):
        return "SampleSourceA"
    if any(keyword in title_value for keyword in SAMPLE_SOURCE_B_TITLE_KEYWORDS):
        return "SampleSourceB"
    if any(keyword in title_value for keyword in REVIEW_DESK_TITLE_KEYWORDS):
        return "ReviewDesk"
    return value or "unknown"


def _parse_report_block(block: List[str]) -> Dict[str, Any]:
    channel = ""
    title = ""
    if "(부제명)" in block:
        index = block.index("(부제명)")
        if index + 1 < len(block):
            channel = block[index + 1]
        if index + 2 < len(block):
            title = block[index + 2].strip().strip("‘’\"'")
    source_content = _section(block, "○ 자료내용")
    problem_content = _section(block, "○ 검토내용")
    problem_lines = [
        line
        for line in problem_content
        if not _is_no_issue_line(line) and "관련 기준" not in line
    ]
    rules = [line for line in problem_content if "관련 기준" in line]
    return {
        "channel": normalize_channel(channel, title),
        "program_title": title,
        "program_title_base": normalize_program_title(title),
        "source_content": source_content,
        "problem_content": problem_content,
        "problem_lines": problem_lines,
        "rules": rules,
    }


def _build_profile(channel: str, title: str, items: List[Dict[str, Any]]) -> Dict[str, Any]:
    problem_items = [item for item in items if item.get("problem_lines")]
    source_items = [item for item in items if item.get("source_content")]
    rule_counter: Counter[str] = Counter()
    for item in items:
        for line in item.get("rules", []):
            match = RULE_RE.search(line)
            if match:
                rule_counter[match.group(0)] += 1
    problem_lines = [line for item in problem_items for line in item.get("problem_lines", [])]
    timestamped_problem_lines = [line for line in problem_lines if "<" in line and ">" in line]
    problem_examples = _sample_unique(timestamped_problem_lines or problem_lines)
    source_examples = _sample_unique(
        line for item in source_items for line in item.get("source_content", [])
    )
    avg_source_lines = (
        round(sum(len(item["source_content"]) for item in source_items) / len(source_items), 1)
        if source_items
        else 0
    )
    profile = {
        "channel": channel,
        "program_title_base": title,
        "report_blocks": len(items),
        "problem_blocks": len(problem_items),
        "no_issue_blocks": len(items) - len(problem_items),
        "source_content": {
            "blocks": len(source_items),
            "avg_lines": avg_source_lines,
            "example_lines": source_examples,
        },
        "common_rules": [
            {"rule": rule, "count": count}
            for rule, count in rule_counter.most_common(8)
        ],
        "example_problem_lines": problem_examples,
    }
    profile["guidance"] = _guidance_for_profile(profile)
    return profile


def _guidance_for_profile(profile: Dict[str, Any]) -> List[str]:
    channel = profile.get("channel", "")
    title = profile.get("program_title_base", "")
    problem_blocks = int(profile.get("problem_blocks", 0))
    report_blocks = max(1, int(profile.get("report_blocks", 0)))
    rules = [item["rule"] for item in profile.get("common_rules", [])[:3]]
    guidance: List[str] = []
    if profile.get("source_content", {}).get("avg_lines", 0):
        guidance.append(
            f"자료내용은 과거 평균 {profile['source_content']['avg_lines']}개 bullet 수준으로 주요 흐름을 나누어 작성함"
        )
    else:
        guidance.append("과거 이력에 자료내용이 부족하므로 현재 스크립트 근거로 6~8개 bullet을 새로 구성함")
    if problem_blocks / report_blocks >= 0.7:
        guidance.append(f"{title}은 과거 이력에서 검토내용이 자주 작성된 프로그램이므로 리스크 후보를 적극 점검함")
    else:
        guidance.append(f"{title}은 과거 이력에서 검토내용이 제한적으로 작성되어 명확한 근거가 있을 때만 반영함")
    if channel in {"ReviewDesk", "SampleSourceB"}:
        guidance.append("일반 정보 전달만으로는 문제 삼지 않고 객관성, 출처, 과장 표현, 문서 품질처럼 명확한 쟁점을 우선함")
    if channel == "SampleSourceA":
        guidance.append("사례 재구성에서는 개인정보, 민감 표현, 출처 누락, 과도한 세부 묘사를 우선 점검함")
    if rules:
        guidance.append("과거 자주 연결된 기준은 " + ", ".join(rules) + " 순으로 확인함")
    return guidance


def _section(block: List[str], marker: str) -> List[str]:
    try:
        start = block.index(marker) + 1
    except ValueError:
        return []
    end = len(block)
    stop_markers = {"○ 자료내용", "○ 검토내용", "검토기준 위반사항 및 특이사항"}
    for index in range(start, len(block)):
        line = block[index]
        if line in stop_markers or line.startswith("○ ") or line.startswith("검토의견"):
            end = index
            break
    return [_clean_bullet(line) for line in block[start:end] if _clean_bullet(line)]


def _sample_unique(lines: Iterable[str], *, limit: int = 5) -> List[str]:
    seen = set()
    samples: List[str] = []
    for line in lines:
        value = _clean_bullet(line)
        if not value or value in seen or _is_no_issue_line(value):
            continue
        seen.add(value)
        samples.append(value)
        if len(samples) >= limit:
            break
    return samples


def _clean_bullet(line: str) -> str:
    return re.sub(r"^[-•]\s*", "", str(line or "").strip())


def _is_no_issue_line(line: str) -> bool:
    value = _clean_bullet(line)
    return value in {"-", "없음"}


def _nonempty_lines(lines: Iterable[str]) -> List[str]:
    return [str(line).strip() for line in lines if str(line).strip()]
