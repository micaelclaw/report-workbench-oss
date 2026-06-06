"""Workbook-aware transcript source intake."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from .matching import TranscriptMatch, match_transcript
from .models import ProgramRow
from .naming import normalize_filename, slugify, working_name_for
from .weekly import week_range_for
from .workbook import load_all_program_rows


CHANNEL_SLUGS = {
    "ReviewDesk": "reviewdesk",
    "SampleSourceA": "sample-source-a",
    "SampleSourceB": "sample-source-b",
}

PROGRAM_SLUGS = {
    "Daily Review 5": "daily-review-5",
    "Operations Brief": "operations-brief",
    "Quality Roundup": "quality-roundup",
    "Field Guide": "field-guide",
    "Product Review": "product-review",
    "Field Notes": "field-notes",
    "Sample Case": "sample-case",
    "Case Review Part 1": "case-review-part-1",
    "Case Review Part 2": "case-review-part-2",
    "Case Study Weekly": "case-study-weekly",
    "Market Notes": "market-notes",
}


@dataclass(frozen=True)
class TranscriptSourceEntry:
    """One source transcript intake decision."""

    original_path: Path
    target_path: Path
    action: str
    original_name: str
    working_name: str
    note: str = ""
    program: Optional[ProgramRow] = None
    archive_path: Optional[Path] = None
    source_sha256: Optional[str] = None
    target_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "original_path": str(self.original_path),
            "target_path": str(self.target_path),
            "action": self.action,
            "original_name": self.original_name,
            "working_name": self.working_name,
            "note": self.note,
            "program": self.program.to_dict() if self.program else None,
            "archive_path": str(self.archive_path) if self.archive_path else None,
            "source_sha256": self.source_sha256,
            "target_sha256": self.target_sha256,
        }


@dataclass(frozen=True)
class TranscriptSourceManifest:
    """Manifest for workbook-aware transcript source intake."""

    created_at: datetime
    source_dir: Path
    entries: List[TranscriptSourceEntry]

    def summary(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in self.entries:
            counts[entry.action] = counts.get(entry.action, 0) + 1
        return counts

    def to_dict(self) -> Dict[str, Any]:
        return {
            "created_at": self.created_at.isoformat(),
            "source_dir": str(self.source_dir),
            "summary": self.summary(),
            "entries": [entry.to_dict() for entry in self.entries],
        }


def classify_transcript_sources(
    source_dir: Path,
    workspace_root: Path,
    workbook_path: Path,
    *,
    apply: bool = False,
    now: Optional[datetime] = None,
) -> TranscriptSourceManifest:
    """Classify transcript uploads into weekly source folders.

    Exact duplicates are deleted only when apply=True and the canonical target
    already exists with the same SHA-256 hash.
    """

    source_dir = Path(source_dir).expanduser().resolve()
    workspace_root = Path(workspace_root).expanduser().resolve()
    programs = load_all_program_rows(workbook_path)
    created_at = now or datetime.now(timezone.utc)
    entries: List[TranscriptSourceEntry] = []

    for path in sorted(_iter_transcripts(source_dir)):
        modified_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        match = match_transcript(path, programs, modified_at=modified_at, original_name=path.name)
        if not isinstance(match, TranscriptMatch):
            target = workspace_root / "00_inbox" / "transcripts" / "unmatched" / working_name_for("matched-transcript", path)
            actual_target = _dedupe_target(target) if apply else target
            entries.append(
                TranscriptSourceEntry(
                    original_path=path,
                    target_path=actual_target,
                    action="unmatched-moved" if apply else "unmatched-dry-run",
                    original_name=normalize_filename(path.name),
                    working_name=actual_target.name,
                    note=match.reason,
                    source_sha256=_sha256(path),
                )
            )
            if apply:
                actual_target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(actual_target))
            continue

        target = _target_for(workspace_root, match.program, path)
        source_hash = _sha256(path)
        if target.exists():
            target_hash = _sha256(target)
            if source_hash == target_hash:
                entries.append(
                    TranscriptSourceEntry(
                        original_path=path,
                        target_path=target,
                        action="duplicate-deleted" if apply else "duplicate-dry-run",
                        original_name=normalize_filename(path.name),
                        working_name=target.name,
                        note=match.reason,
                        program=match.program,
                        source_sha256=source_hash,
                        target_sha256=target_hash,
                    )
                )
                if apply:
                    path.unlink()
            else:
                archive = _replacement_archive_target(workspace_root, created_at, target.name)
                entries.append(
                    TranscriptSourceEntry(
                        original_path=path,
                        target_path=target,
                        action="updated-canonical" if apply else "update-dry-run",
                        original_name=normalize_filename(path.name),
                        working_name=target.name,
                        note=match.reason,
                        program=match.program,
                        archive_path=archive,
                        source_sha256=source_hash,
                        target_sha256=target_hash,
                    )
                )
                if apply:
                    archive.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(target), str(archive))
                    shutil.move(str(path), str(target))
            continue

        entries.append(
            TranscriptSourceEntry(
                original_path=path,
                target_path=target,
                action="moved-to-weekly-source" if apply else "weekly-source-dry-run",
                original_name=normalize_filename(path.name),
                working_name=target.name,
                note=match.reason,
                program=match.program,
                source_sha256=source_hash,
            )
        )
        if apply:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))

    return TranscriptSourceManifest(created_at=created_at, source_dir=source_dir, entries=entries)


def write_transcript_source_manifest(manifest: TranscriptSourceManifest, output_base: Path) -> None:
    """Write transcript source manifest as JSON and Markdown."""

    output_base = Path(output_base)
    output_base.parent.mkdir(parents=True, exist_ok=True)
    output_base.with_suffix(".json").write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    output_base.with_suffix(".md").write_text(render_transcript_source_manifest(manifest), encoding="utf-8")


def render_transcript_source_manifest(manifest: TranscriptSourceManifest) -> str:
    lines = [
        "# Transcript Source Classification Manifest",
        "",
        f"- Classified at: {manifest.created_at.isoformat()}",
        f"- Source: `{manifest.source_dir}`",
        "",
        "## Summary",
    ]
    for action, count in sorted(manifest.summary().items()):
        lines.append(f"- {action}: {count}")
    lines.extend(["", "## Entries"])
    for entry in manifest.entries:
        program = f" / {entry.program.source_date:%Y%m%d} {entry.program.program_title}" if entry.program else ""
        lines.append(
            f"- `{entry.original_name}` -> `{entry.target_path}` "
            f"({entry.action}{program})"
        )
        if entry.archive_path:
            lines.append(f"  - archive: `{entry.archive_path}`")
        if entry.note:
            lines.append(f"  - note: {entry.note}")
    return "\n".join(lines) + "\n"


def canonical_transcript_name(program: ProgramRow, original_path: Path) -> str:
    """Return canonical weekly source transcript name."""

    date_part = program.source_date.strftime("%Y%m%d")
    channel = CHANNEL_SLUGS.get(program.channel, slugify(program.channel, fallback_prefix="channel"))
    title_slug = PROGRAM_SLUGS.get(_program_title_key(program.program_title))
    if title_slug is None:
        title_slug = slugify(_program_title_key(program.program_title), fallback_prefix="program")
    episode = _episode_suffix(program.program_title)
    part = _source_part_suffix(original_path)
    rerun = "_rerun" if "(재)" in program.program_title or "재방" in program.source_detail else ""
    return f"transcript_{date_part}_{channel}_{title_slug}{episode}{part}{rerun}.txt"


def _target_for(workspace_root: Path, program: ProgramRow, original_path: Path) -> Path:
    run_id = week_range_for(program.source_date).run_id
    return (
        workspace_root
        / "02_weekly-runs"
        / run_id
        / "01_source"
        / "transcripts"
        / canonical_transcript_name(program, original_path)
    )


def _iter_transcripts(source_dir: Path) -> Iterable[Path]:
    if not source_dir.exists():
        return []
    return (path for path in source_dir.iterdir() if path.is_file() and path.suffix.lower() == ".txt")


def _program_title_key(title: str) -> str:
    text = normalize_filename(title)
    text = re.sub(r"^\[[^\]]+\]\s*", "", text)
    text = re.sub(r"<[^>]*>", "", text)
    text = re.sub(r"\(\s*\d+\s*회\)", "", text)
    text = re.sub(r"\(\s*재\s*\)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _episode_suffix(title: str) -> str:
    match = re.search(r"\((\d+)\s*회\)", normalize_filename(title))
    return f"_ep{int(match.group(1)):04d}" if match else ""


def _source_part_suffix(path: Path) -> str:
    match = re.search(r"_(\d+)$", normalize_filename(Path(path).stem))
    return f"_part{int(match.group(1))}" if match else ""


def _replacement_archive_target(workspace_root: Path, created_at: datetime, name: str) -> Path:
    stamp = created_at.strftime("%Y%m%d-%H%M%S")
    return _dedupe_target(workspace_root / "99_archive" / "replaced-transcripts" / stamp / name)


def _dedupe_target(target: Path) -> Path:
    if not target.exists():
        return target
    counter = 2
    while True:
        candidate = target.with_name(f"{target.stem}_{counter}{target.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
