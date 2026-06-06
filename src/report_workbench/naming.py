"""Filename normalization and working-name helpers."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path


REGULATION_NAME_MAP = {
    "자료광고검토에 관한 기준": "source-ad-review",
    "자료검토에 관한 기준": "source-review",
    "자료프로그램의 등급분류 및 표시 등에 관한 규칙": "content-rating-and-display-rules",
    "상품소개 및 판매자료 검토에 관한 기준": "home-shopping-review",
    "선거자료검토에 관한 특별기준": "election-source-review",
    "협찬고지 등에 관한 규칙": "sponsorship-disclosure-rules",
}


def normalize_filename(name: str) -> str:
    """Normalize user-provided names for stable matching."""

    return unicodedata.normalize("NFC", name).strip()


def slugify(value: str, *, fallback_prefix: str = "item") -> str:
    """Create a stable ASCII slug from mixed Korean/English text."""

    normalized = normalize_filename(value).lower()
    ascii_text = unicodedata.normalize("NFKD", normalized).encode("ascii", "ignore").decode()
    ascii_text = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if ascii_text:
        return ascii_text
    digest = hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:10]
    return f"{fallback_prefix}-{digest}"


def episode_suffix(stem: str) -> str:
    match = re.search(r"\((\d+)\s*회\)", stem)
    if not match:
        return ""
    return f"_ep{int(match.group(1)):04d}"


def working_name_for(kind: str, source_path: Path) -> str:
    """Return the English working filename for a classified file."""

    source_path = Path(source_path)
    original_name = normalize_filename(source_path.name)
    stem = normalize_filename(source_path.stem)
    suffix = source_path.suffix.lower()

    if kind == "source-workbook":
        return "review-workbook.xlsx"
    if kind == "hwpx-template":
        return "review-template_blank-final2_2025.hwpx"
    if kind == "sample-report":
        run_id = extract_run_id(original_name)
        slug = run_id or slugify(stem, fallback_prefix="sample-report")
        return f"sample-report_{slug}.hwpx"
    if kind == "legacy-skill":
        return f"legacy-skill_{slugify(stem, fallback_prefix='skill')}.skill"
    if kind == "prompt":
        return f"legacy-gemini_{slugify(stem, fallback_prefix='prompt')}.md"
    if kind == "regulation":
        mapped = REGULATION_NAME_MAP.get(stem, slugify(stem, fallback_prefix="regulation"))
        return f"regulation_{mapped}.md"
    if kind == "final-report":
        run_id = extract_run_id(original_name) or "unknown-week"
        return f"final-report_{run_id}.hwpx"
    if kind == "matched-transcript":
        base = re.sub(r"\(\s*재\s*\)", "", stem)
        slug = slugify(base, fallback_prefix="transcript")
        return f"transcript_{slug}{episode_suffix(stem)}.txt"
    return f"misc_{slugify(stem, fallback_prefix='file')}{suffix}"


def extract_run_id(name: str) -> str:
    match = re.search(r"(\d{8})-(\d{8})", normalize_filename(name))
    return f"{match.group(1)}-{match.group(2)}" if match else ""
