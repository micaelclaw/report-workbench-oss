"""Compare report candidates against historical program writing profiles."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .content_qa import TIME_RANGE_RE
from .style_profiles import profile_for_program


RULE_RE = re.compile(r"제\d+조(?:의\d+)?(?:\([^)]*\))?")
REVIEWED_RE = re.compile(r"관련\s*기준\s*:.*검토함")


def default_history_review_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default history-review report path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"history-review_{run_id}.json"


def default_history_review_markdown_output(workspace_root: Path, run_id: str) -> Path:
    """Return the default history-review Markdown summary path."""

    return Path(workspace_root) / "02_weekly-runs" / run_id / "04_validation" / f"history-review_{run_id}.md"


def run_history_review(
    *,
    candidates_dir: Path,
    style_profiles: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Review candidates against historical style signals."""

    candidates_dir = Path(candidates_dir).expanduser().resolve()
    style_profiles = style_profiles or {}
    candidate_reports = []
    for path in sorted(candidates_dir.glob("hwpx-insert-candidate_*.json")):
        candidate = json.loads(path.read_text(encoding="utf-8"))
        candidate_reports.append(_review_candidate(candidate, path, style_profiles))

    errors = sum(1 for report in candidate_reports for item in report["checklist"] if item["status"] == "fail")
    review_items = sum(1 for report in candidate_reports for item in report["checklist"] if item["status"] == "review")
    average_score = (
        round(sum(report["score"]["value"] for report in candidate_reports) / len(candidate_reports), 1)
        if candidate_reports
        else 0.0
    )
    return {
        "passed": errors == 0,
        "summary": {
            "candidates": len(candidate_reports),
            "profiles_matched": sum(1 for report in candidate_reports if report["profile"].get("matched")),
            "review_items": review_items,
            "errors": errors,
            "average_score": average_score,
        },
        "paths": {"candidates_dir": str(candidates_dir)},
        "candidates": candidate_reports,
    }


def write_history_review_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write history-review report JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_history_review_markdown(report: Dict[str, Any], output_path: Path) -> None:
    """Write human-readable history-review Markdown."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_history_review_markdown(report), encoding="utf-8")


def render_history_review_markdown(report: Dict[str, Any]) -> str:
    """Render a history-review report for operator review."""

    summary = report.get("summary", {})
    status = "PASS" if report.get("passed") else "FAIL"
    candidates = list(report.get("candidates", []))
    lines = [
        "# History Review",
        "",
        f"- Status: `{status}`",
        f"- Candidates: `{summary.get('candidates', 0)}`",
        f"- Profiles matched: `{summary.get('profiles_matched', 0)}`",
        f"- Average score: `{summary.get('average_score', 0)}`",
        f"- Review items: `{summary.get('review_items', 0)}`",
        f"- Errors: `{summary.get('errors', 0)}`",
        "",
    ]
    paths = report.get("paths", {})
    if paths:
        lines.extend(["## Inputs", ""])
        for key in ["candidates_dir", "style_profiles"]:
            if paths.get(key):
                lines.append(f"- {key}: `{paths[key]}`")
        lines.append("")
    fail_candidates = [
        candidate
        for candidate in candidates
        if any(item.get("status") == "fail" for item in candidate.get("checklist", []))
    ]
    lines.extend(["## Fix First", ""])
    if fail_candidates:
        for candidate in fail_candidates:
            program = _program_label(candidate.get("program", {}))
            score = candidate.get("score", {})
            lines.append(f"- `{score.get('value', 0)}` {program}")
            for item in candidate.get("checklist", []):
                if item.get("status") == "fail":
                    lines.append(f"  - `{item.get('id', '-')}`: {item.get('description', '-')}")
                    detail = _detail_text(item.get("detail"))
                    if detail:
                        lines.append(f"    - {detail}")
    else:
        lines.append("- No failing candidates")
    lines.append("")
    review_candidates = [
        candidate
        for candidate in candidates
        if any(item.get("status") == "review" for item in candidate.get("checklist", []))
    ]
    lines.extend(["## Review Items", ""])
    if review_candidates:
        for candidate in review_candidates:
            program = _program_label(candidate.get("program", {}))
            score = candidate.get("score", {})
            review_ids = [
                item.get("id", "-")
                for item in candidate.get("checklist", [])
                if item.get("status") == "review"
            ]
            lines.append(f"- `{score.get('value', 0)}` {program}: {', '.join(review_ids)}")
    else:
        lines.append("- No review items")
    lines.append("")
    lines.extend(["## Candidate Scores", "", "| Score | Grade | Program | Profile | Issues | Rules |", "|---:|---|---|---|---:|---|"])
    for candidate in candidates:
        program = _program_label(candidate.get("program", {}))
        score = candidate.get("score", {})
        profile = candidate.get("profile", {})
        metrics = candidate.get("metrics", {})
        profile_label = profile.get("program_title_base") if profile.get("matched") else "no profile"
        rules = ", ".join(metrics.get("candidate_rules", [])) or "-"
        lines.append(
            f"| {score.get('value', 0)} | {score.get('grade', '-')} | {program} | "
            f"{profile_label} | {metrics.get('problem_issue_lines', 0)} | {rules} |"
        )
    lines.append("")
    lines.extend(["## Candidate Checklist", ""])
    for candidate in candidates:
        program = _program_label(candidate.get("program", {}))
        score = candidate.get("score", {})
        metrics = candidate.get("metrics", {})
        lines.extend(
            [
                f"### {program}",
                "",
                f"- Score: `{score.get('value', 0)}` / `{score.get('grade', '-')}`",
                (
                    f"- Metrics: 자료내용 `{metrics.get('source_lines', 0)}` lines, "
                    f"history avg `{metrics.get('profile_avg_source_lines', 0)}`, "
                    f"검토내용 `{metrics.get('problem_issue_lines', 0)}` issues, "
                    f"관련기준 `{metrics.get('related_regulation_lines', 0)}` lines"
                ),
            ]
        )
        for item in candidate.get("checklist", []):
            lines.append(f"- `{item.get('status', '-')}` `{item.get('id', '-')}` - {item.get('description', '-')}")
            detail = _detail_text(item.get("detail"))
            if detail:
                lines.append(f"  - {detail}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _review_candidate(
    candidate: Dict[str, Any],
    path: Path,
    style_profiles: Dict[str, Any],
) -> Dict[str, Any]:
    program = candidate.get("program", {})
    sections = candidate.get("sections", {})
    profile = profile_for_program(style_profiles, program)
    source_lines = _nonempty_lines(sections.get("source_content", []))
    problem_lines = _nonempty_lines(sections.get("problem_content", []))
    issue_lines = _issue_lines(problem_lines)
    regulation_lines = _regulation_lines(problem_lines)
    profile_rules = [item.get("rule", "") for item in (profile or {}).get("common_rules", []) if item.get("rule")]
    candidate_rules = _extract_rules(regulation_lines)
    common_rule_matches = [rule for rule in candidate_rules if rule in profile_rules]
    profile_report_blocks = int((profile or {}).get("report_blocks") or 0)
    profile_problem_blocks = int((profile or {}).get("problem_blocks") or 0)
    profile_problem_rate = round(profile_problem_blocks / profile_report_blocks, 2) if profile_report_blocks else 0
    profile_avg_source_lines = float((profile or {}).get("source_content", {}).get("avg_lines") or 0)
    metrics = {
        "source_lines": len(source_lines),
        "profile_avg_source_lines": profile_avg_source_lines,
        "source_line_delta": round(len(source_lines) - profile_avg_source_lines, 1),
        "problem_issue_lines": len(issue_lines),
        "related_regulation_lines": len(regulation_lines),
        "profile_problem_rate": profile_problem_rate,
        "candidate_has_problem": bool(issue_lines),
        "candidate_rules": candidate_rules,
        "common_rule_matches": common_rule_matches,
    }
    checklist = [
        _profile_available_item(profile),
        _source_density_item(len(source_lines), profile_avg_source_lines),
        _problem_frequency_item(bool(issue_lines), profile_problem_rate),
        _historical_rule_alignment_item(bool(issue_lines), profile_rules, common_rule_matches),
        _related_regulation_plain_format_item(regulation_lines),
    ]
    return {
        "candidate_path": str(Path(path).expanduser().resolve()),
        "program": program,
        "profile": _profile_summary(profile),
        "metrics": metrics,
        "score": _candidate_score(checklist),
        "checklist": checklist,
    }


def _profile_available_item(profile: Optional[Dict[str, Any]]) -> Dict[str, str]:
    if profile:
        return {"id": "historical_profile_available", "status": "pass", "description": "matching program profile found"}
    return {"id": "historical_profile_available", "status": "review", "description": "no matching historical profile found"}


def _source_density_item(line_count: int, profile_avg: float) -> Dict[str, Any]:
    if profile_avg <= 0:
        minimum = 5
        status = "pass" if line_count >= minimum else "review"
    else:
        minimum = max(5, round(profile_avg * 0.65))
        status = "pass" if line_count >= minimum else "review"
    return {
        "id": "source_density_near_history",
        "status": status,
        "description": "자료내용 line count is compared with historical density",
        "detail": {"candidate_lines": line_count, "minimum_recommended": minimum, "historical_avg": profile_avg},
    }


def _problem_frequency_item(candidate_has_problem: bool, profile_problem_rate: float) -> Dict[str, Any]:
    if profile_problem_rate >= 0.7 and not candidate_has_problem:
        status = "review"
        description = "historically this program often has 검토내용, but candidate says 없음"
    elif profile_problem_rate < 0.3 and candidate_has_problem:
        status = "review"
        description = "historically this program rarely has 검토내용, but candidate has issues"
    else:
        status = "pass"
        description = "candidate issue frequency is plausible against history"
    return {
        "id": "problem_frequency_matches_history",
        "status": status,
        "description": description,
        "detail": {"profile_problem_rate": profile_problem_rate, "candidate_has_problem": candidate_has_problem},
    }


def _historical_rule_alignment_item(
    candidate_has_problem: bool,
    profile_rules: List[str],
    common_rule_matches: List[str],
) -> Dict[str, Any]:
    if not candidate_has_problem or not profile_rules:
        status = "pass"
    elif common_rule_matches:
        status = "pass"
    else:
        status = "review"
    return {
        "id": "historical_rule_alignment",
        "status": status,
        "description": "candidate related rules are compared with historically common rules",
        "detail": {"historical_rules": profile_rules[:5], "matches": common_rule_matches},
    }


def _related_regulation_plain_format_item(regulation_lines: List[str]) -> Dict[str, Any]:
    reviewed_lines = [line for line in regulation_lines if REVIEWED_RE.search(line)]
    status = "fail" if reviewed_lines else "pass"
    return {
        "id": "related_regulation_plain_format",
        "status": status,
        "description": "관련 기준 lines should not add '~를 검토함'",
        "detail": reviewed_lines,
    }


def _candidate_score(checklist: List[Dict[str, Any]]) -> Dict[str, Any]:
    fail_count = sum(1 for item in checklist if item.get("status") == "fail")
    review_count = sum(1 for item in checklist if item.get("status") == "review")
    value = max(0, 100 - fail_count * 35 - review_count * 12)
    if fail_count:
        grade = "fail"
    elif review_count:
        grade = "review"
    else:
        grade = "pass"
    return {
        "value": value,
        "grade": grade,
        "detail": {"fail_items": fail_count, "review_items": review_count},
    }


def _profile_summary(profile: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not profile:
        return {"matched": False}
    return {
        "matched": True,
        "channel": profile.get("channel"),
        "program_title_base": profile.get("program_title_base"),
        "report_blocks": profile.get("report_blocks", 0),
        "problem_blocks": profile.get("problem_blocks", 0),
        "source_avg_lines": profile.get("source_content", {}).get("avg_lines", 0),
        "common_rules": profile.get("common_rules", [])[:5],
    }


def _issue_lines(lines: Iterable[str]) -> List[str]:
    return [line for line in _nonempty_lines(lines) if TIME_RANGE_RE.search(line)]


def _regulation_lines(lines: Iterable[str]) -> List[str]:
    return [line for line in _nonempty_lines(lines) if line.startswith("관련 기준:")]


def _extract_rules(lines: Iterable[str]) -> List[str]:
    rules: List[str] = []
    for line in lines:
        for rule in RULE_RE.findall(line):
            if rule not in rules:
                rules.append(rule)
    return rules


def _nonempty_lines(lines: Iterable[str]) -> List[str]:
    return [str(line).strip().lstrip("- ").strip() for line in lines if str(line).strip()]


def _program_label(program: Dict[str, Any]) -> str:
    parts = [
        str(program.get("source_date") or "").strip(),
        str(program.get("channel") or "").strip(),
        str(program.get("program_title") or "").strip(),
    ]
    return " ".join(part for part in parts if part) or "unknown program"


def _detail_text(detail: Any) -> str:
    if detail is None or detail == [] or detail == {}:
        return ""
    if isinstance(detail, list):
        return "; ".join(str(item) for item in detail)
    if isinstance(detail, dict):
        return ", ".join(f"{key}={value}" for key, value in detail.items())
    return str(detail)
