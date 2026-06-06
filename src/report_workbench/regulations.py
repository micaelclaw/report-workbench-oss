"""Regulation indexing and lightweight retrieval."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Sequence

from .config import ConfigurationError


ARTICLE_RE = re.compile(r"(?P<article>제\d+조(?:의\d+)?)\((?P<title>[^)]+)\)")
TOKEN_RE = re.compile(r"[0-9A-Za-z가-힣]+")


@dataclass(frozen=True)
class RegulationReference:
    """One regulation article reference."""

    regulation_name: str
    article: str
    title: str
    text: str
    source_path: Path

    def to_dict(self) -> Dict[str, str]:
        return {
            "regulation_name": self.regulation_name,
            "article": self.article,
            "title": self.title,
            "text": self.text,
            "source_path": str(self.source_path),
        }


@dataclass(frozen=True)
class RegulationIndex:
    """Searchable regulation references."""

    references: List[RegulationReference]


def load_regulation_index(regulations_dir: Path) -> RegulationIndex:
    """Load regulation article headings from markdown files."""

    regulations_dir = Path(regulations_dir).expanduser().resolve()
    references: List[RegulationReference] = []
    for path in sorted(regulations_dir.glob("*.md")):
        references.extend(_references_from_file(path))
    if not references:
        raise ConfigurationError(f"no regulation articles found in {regulations_dir}")
    return RegulationIndex(references=references)


def find_regulation_references(
    query: str,
    index: RegulationIndex,
    *,
    limit: int = 3,
) -> List[RegulationReference]:
    """Return likely regulation references for a compact issue query."""

    query_tokens = _tokens(query)
    scored = []
    for reference in index.references:
        haystack = _tokens(
            " ".join(
                [
                    reference.regulation_name,
                    reference.article,
                    reference.title,
                    reference.text,
                ]
            )
        )
        score = sum(1 for token in query_tokens if token in haystack)
        if score:
            scored.append((score, reference.article, reference))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [reference for _score, _article, reference in scored[:limit]]


def _references_from_file(path: Path) -> List[RegulationReference]:
    text = path.read_text(encoding="utf-8")
    regulation_name = _regulation_name(text, path)
    references: List[RegulationReference] = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = ARTICLE_RE.search(line)
        if not match:
            continue
        article_text = _article_text(lines, index)
        references.append(
            RegulationReference(
                regulation_name=regulation_name,
                article=match.group("article"),
                title=match.group("title"),
                text=article_text,
                source_path=path,
            )
        )
    return references


def _regulation_name(text: str, path: Path) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return path.stem


def _article_text(lines: Sequence[str], start: int) -> str:
    chunks = [lines[start].strip()]
    for line in lines[start + 1 : start + 4]:
        if ARTICLE_RE.search(line):
            break
        stripped = line.strip()
        if stripped:
            chunks.append(stripped)
    return " ".join(chunks)


def _tokens(value: str) -> set[str]:
    return {token.lower() for token in TOKEN_RE.findall(str(value)) if len(token) >= 2}
