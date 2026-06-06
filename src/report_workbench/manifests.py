"""Manifest writers for classification and weekly runs."""

from __future__ import annotations

import json
from pathlib import Path

from .models import ClassificationManifest


def write_classification_manifest(manifest: ClassificationManifest, output_base: Path) -> None:
    """Write JSON and Markdown manifest files using output_base without suffix."""

    output_base = Path(output_base)
    output_base.parent.mkdir(parents=True, exist_ok=True)
    json_path = output_base.with_suffix(".json")
    md_path = output_base.with_suffix(".md")
    json_path.write_text(
        json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_classification_manifest(manifest), encoding="utf-8")


def render_classification_manifest(manifest: ClassificationManifest) -> str:
    lines = [
        "# File Classification Manifest",
        "",
        f"- Classified at: {manifest.created_at.isoformat()}",
        f"- Source: `{manifest.source_dir}`",
        "",
        "## Summary",
    ]
    for kind, count in sorted(manifest.summary().items()):
        lines.append(f"- {kind}: {count}")
    lines.extend(["", "## Entries"])
    for entry in manifest.entries:
        note = f" - {entry.note}" if entry.note else ""
        lines.append(
            f"- `{entry.original_name}` -> `{entry.target_path}` "
            f"({entry.kind}, {entry.action}){note}"
        )
    return "\n".join(lines) + "\n"

