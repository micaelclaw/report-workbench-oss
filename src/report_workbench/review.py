"""Weekly review packet orchestration."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from .drafting import DraftingAdapter, LocalDraftingAdapter, ReviewPacket, draft_review_packet
from .matching import extract_episode
from .models import ProgramRow, WeeklyRun


CANONICAL_TRANSCRIPT_RE = re.compile(r"^transcript_(?P<date>\d{8})_(?P<body>.+?)(?:_part\d+)?(?:_rerun)?\.txt$")
EPISODE_RE = re.compile(r"_ep(?P<episode>\d{4})")
CHANNEL_ALIASES = {
    "ReviewDesk": "reviewdesk",
    "SampleSourceA": "lifetime",
    "SampleSourceB": "sample-source-b",
}


def draft_weekly_review_packets(
    weekly_run: WeeklyRun,
    transcripts_dir: Path,
    regulations_dir: Path,
    *,
    context_minutes: int = 2,
    adapter: Optional[DraftingAdapter] = None,
) -> Dict[str, Any]:
    """Draft review packets for transcripts matched to a weekly run."""

    adapter = adapter or LocalDraftingAdapter()
    transcripts_dir = Path(transcripts_dir)
    packets: List[ReviewPacket] = []
    unmatched: List[str] = []
    for transcript_path in sorted(transcripts_dir.glob("*.txt")):
        program = _match_program_for_path(transcript_path, weekly_run.programs)
        if not program:
            unmatched.append(str(transcript_path))
            continue
        packets.append(
            draft_review_packet(
                run_id=weekly_run.run_id,
                program=program,
                transcript_path=transcript_path,
                regulations_dir=regulations_dir,
                context_minutes=context_minutes,
                adapter=adapter,
            )
        )

    packet_dicts = [packet.to_dict() for packet in packets]
    qa_failed = sum(1 for packet in packet_dicts if not packet["qa"]["passed"])
    return {
        "run_id": weekly_run.run_id,
        "summary": {
            "packets": len(packet_dicts),
            "unmatched_transcripts": len(unmatched),
            "qa_failed": qa_failed,
            "drafting_adapter": adapter.name,
        },
        "packets": packet_dicts,
        "unmatched_transcripts": unmatched,
    }


def render_weekly_review_markdown(result: Dict[str, Any]) -> str:
    """Render weekly review packets in a compact Markdown form."""

    lines = [
        "# Weekly Draft Review Packets",
        "",
        f"- Run: `{result['run_id']}`",
        f"- Drafting adapter: `{result['summary'].get('drafting_adapter', 'unknown')}`",
        f"- Packets: {result['summary']['packets']}",
        f"- QA failed: {result['summary']['qa_failed']}",
        "",
    ]
    for packet in result["packets"]:
        program = packet["program"]
        lines.extend(
            [
                f"## {program['source_date']} {program['channel']} {program['program_title']}",
                "",
                "### 자료내용",
            ]
        )
        lines.extend(f"- {line}" for line in packet["sections"]["source_content"])
        lines.extend(["", "### 검토내용"])
        lines.extend(f"- {line}" for line in packet["sections"]["problem_content"])
        lines.extend(["", "### 검토의견"])
        lines.extend(f"- {line}" for line in packet["sections"]["review_opinion"])
        lines.extend(["", "### 후보"])
        for candidate in packet["candidates"]:
            lines.append(f"- {candidate['status']} / {candidate['category']} / {candidate['reason']}")
        lines.append("")
    if result["unmatched_transcripts"]:
        lines.extend(["## Unmatched Transcripts", ""])
        lines.extend(f"- `{path}`" for path in result["unmatched_transcripts"])
        lines.append("")
    return "\n".join(lines)


def match_canonical_transcript(path: Path, program: ProgramRow) -> bool:
    """Match a canonical English transcript filename to a workbook row."""

    metadata = _canonical_metadata(Path(path))
    if not metadata:
        return False
    if metadata["date"] != program.source_date.strftime("%Y%m%d"):
        return False
    episode = extract_episode(program.program_title)
    if episode is not None and metadata.get("episode") != episode:
        return False
    channel_alias = CHANNEL_ALIASES.get(program.channel)
    if channel_alias and channel_alias not in metadata["body"]:
        return False
    file_part = _part_number(metadata["body"])
    program_part = _part_number(program.program_title)
    if file_part is not None or program_part is not None:
        return file_part == program_part
    return True


def _match_program_for_path(path: Path, programs: List[ProgramRow]) -> Optional[ProgramRow]:
    matches = [program for program in programs if match_canonical_transcript(path, program)]
    if len(matches) == 1:
        return matches[0]
    return None


def _canonical_metadata(path: Path) -> Optional[Dict[str, Any]]:
    match = CANONICAL_TRANSCRIPT_RE.match(path.name)
    if not match:
        return None
    episode_match = EPISODE_RE.search(path.stem)
    return {
        "date": match.group("date"),
        "body": match.group("body"),
        "episode": int(episode_match.group("episode")) if episode_match else None,
    }


def _part_number(value: str) -> Optional[int]:
    match = re.search(r"(?:part[-_ ]?|)([123])부", value)
    if match:
        return int(match.group(1))
    match = re.search(r"part[-_ ]?(?P<part>[123])", value, flags=re.IGNORECASE)
    if match:
        return int(match.group("part"))
    return None
