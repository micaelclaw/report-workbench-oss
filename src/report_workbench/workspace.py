"""Drive workspace intake and classification helpers."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Optional

from .models import ClassificationEntry, ClassificationManifest
from .naming import extract_run_id, normalize_filename, working_name_for


DESTINATION_DIRS = {
    "source-workbook": Path("03_registry/sheets"),
    "hwpx-template": Path("01_reference/templates"),
    "sample-report": Path("01_reference/sample-reports"),
    "legacy-skill": Path("01_reference/legacy-skills"),
    "regulation": Path("01_reference/regulations"),
    "prompt": Path("04_automation/prompts"),
    "final-report": Path("02_weekly-runs"),
    "matched-transcript": Path("00_inbox/transcripts/unmatched"),
    "misc": Path("00_inbox/misc"),
}


def classify_kind(path: Path) -> str:
    """Classify a user-uploaded artifact by name and extension."""

    name = normalize_filename(path.name)
    stem = normalize_filename(path.stem)
    suffix = path.suffix.lower()

    lowered = stem.lower()

    if suffix == ".xlsx" and (
        "자료" in stem or "source" in lowered or "review" in lowered or "registry" in lowered
    ):
        return "source-workbook"
    if suffix == ".skill":
        return "legacy-skill"
    if suffix == ".hwpx":
        run_id = extract_run_id(name)
        if _is_sample_report_name(stem, has_run_id=bool(run_id)):
            return "sample-report"
        return "final-report" if run_id else "hwpx-template"
    if suffix == ".md":
        if "스크립트 요약" in stem or "gemini" in stem.lower():
            return "prompt"
        if "기준" in stem or "규칙" in stem or "검토" in stem:
            return "regulation"
        return "misc"
    if suffix == ".txt":
        return "matched-transcript"
    return "misc"


def _is_sample_report_name(stem: str, *, has_run_id: bool) -> bool:
    lowered = stem.lower()
    sample_keywords = ("샘플", "기준", "예시", "sample", "style", "reference")
    report_keywords = ("보고서", "리포트", "report")
    template_keywords = ("양식", "template", "blank")
    if any(keyword in lowered for keyword in template_keywords):
        return False
    has_sample_marker = any(keyword in lowered for keyword in sample_keywords)
    has_report_marker = any(keyword in lowered for keyword in report_keywords)
    if has_run_id:
        return has_sample_marker and has_report_marker
    return has_report_marker


def classify_files(
    source_dir: Path,
    workspace_root: Path,
    *,
    apply: bool = False,
    now: Optional[datetime] = None,
) -> ClassificationManifest:
    """Classify files from source_dir into the workspace.

    By default this is a dry run. Pass apply=True to create destinations and move files.
    """

    source_dir = Path(source_dir).expanduser().resolve()
    workspace_root = Path(workspace_root).expanduser().resolve()
    timestamp = now or datetime.now(timezone.utc)
    entries: List[ClassificationEntry] = []

    for path in sorted(_iter_files(source_dir)):
        kind = classify_kind(path)
        target = _target_for(workspace_root, kind, path)
        actual_target = _dedupe_target(target) if apply else target
        action = "move" if apply else "dry-run"
        modified_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        entry = ClassificationEntry(
            original_path=path,
            target_path=actual_target,
            kind=kind,
            action=action,
            original_name=normalize_filename(path.name),
            working_name=actual_target.name,
            modified_at=modified_at,
        )
        entries.append(entry)
        if apply:
            actual_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(actual_target))

    return ClassificationManifest(created_at=timestamp, source_dir=source_dir, entries=entries)


def _iter_files(source_dir: Path) -> Iterable[Path]:
    if not source_dir.exists():
        return []
    return (path for path in source_dir.iterdir() if path.is_file())


def _target_for(workspace_root: Path, kind: str, path: Path) -> Path:
    name = working_name_for(kind, path)
    if kind == "final-report":
        run_id = extract_run_id(path.name) or "unknown-week"
        return workspace_root / "02_weekly-runs" / run_id / "07_final" / name
    return workspace_root / DESTINATION_DIRS.get(kind, DESTINATION_DIRS["misc"]) / name


def _dedupe_target(target: Path) -> Path:
    if not target.exists():
        return target
    counter = 2
    while True:
        candidate = target.with_name(f"{target.stem}_{counter}{target.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1
