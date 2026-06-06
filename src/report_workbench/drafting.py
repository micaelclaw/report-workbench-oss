"""Review-oriented draft packet generation."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

from .content_qa import validate_review_packet
from .evidence import EvidencePacket, build_evidence_packet
from .issue_candidates import FINAL_PROBLEM, NO_ISSUE, REVIEW_CANDIDATE, IssueCandidate, detect_issue_candidates
from .models import ProgramRow
from .regulations import load_regulation_index
from .config import ConfigurationError


@dataclass(frozen=True)
class DraftSection:
    """Draft report sections for one program."""

    source_content: List[str]
    problem_content: List[str]
    review_opinion: List[str]

    def to_dict(self) -> Dict[str, List[str]]:
        return {
            "source_content": self.source_content,
            "problem_content": self.problem_content,
            "review_opinion": self.review_opinion,
        }


@dataclass(frozen=True)
class DraftingContext:
    """Compact context passed to drafting adapters."""

    run_id: str
    program: ProgramRow
    evidence_packet: EvidencePacket
    candidates: List[IssueCandidate]


class DraftingAdapter(Protocol):
    """Adapter boundary for producing review draft sections."""

    name: str

    def draft_sections(self, context: DraftingContext) -> DraftSection:
        """Return report-style draft sections."""


class LocalDraftingAdapter:
    """Deterministic local drafting adapter."""

    name = "local"

    def draft_sections(self, context: DraftingContext) -> DraftSection:
        return _draft_sections(context.evidence_packet, context.candidates)


class FakeDraftingAdapter:
    """Test adapter that proves section generation is pluggable."""

    name = "fake"

    def draft_sections(self, context: DraftingContext) -> DraftSection:
        first_range = (
            context.evidence_packet.segments[0].report_time_range
            if context.evidence_packet.segments
            else ""
        )
        first_source_range = (
            context.evidence_packet.segments[0].source_time_range
            if context.evidence_packet.segments
            else ""
        )
        first_text = (
            context.evidence_packet.segments[0].text
            if context.evidence_packet.segments
            else "fake adapter 후보"
        )
        return DraftSection(
            source_content=[
                f"{context.program.program_title}의 자료내용을 fake adapter가 생성함",
            ],
            problem_content=[
                _ensure_report_tone(
                    f"{first_range} {first_source_range} \"{first_text}\" fake adapter가 후보 검토 문장을 생성함".strip()
                ),
            ],
            review_opinion=[
                "fake adapter를 통해 외부 drafting backend 교체 가능성을 검증함",
            ],
        )


@dataclass(frozen=True)
class ReviewPacket:
    """Review-ready packet for one matched transcript."""

    run_id: str
    transcript_path: Path
    program: Dict[str, Any]
    evidence: List[Dict[str, Any]]
    candidates: List[Dict[str, Any]]
    sections: DraftSection
    qa: Any
    draft_adapter: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        qa = self.qa.to_dict() if hasattr(self.qa, "to_dict") else self.qa
        return {
            "run_id": self.run_id,
            "transcript_path": str(self.transcript_path),
            "program": self.program,
            "evidence": self.evidence,
            "candidates": self.candidates,
            "sections": self.sections.to_dict(),
            "qa": qa,
            "draft_adapter": self.draft_adapter,
        }


def draft_review_packet(
    *,
    run_id: str,
    program: ProgramRow,
    transcript_path: Path,
    regulations_dir: Path,
    context_minutes: int = 2,
    adapter: Optional[DraftingAdapter] = None,
) -> ReviewPacket:
    """Create a deterministic review packet for one transcript."""

    adapter = adapter or LocalDraftingAdapter()
    transcript_path = Path(transcript_path)
    packet = build_evidence_packet(
        program,
        transcript_path,
        transcript_path.read_text(encoding="utf-8"),
        context_minutes=context_minutes,
    )
    regulations = load_regulation_index(regulations_dir)
    candidates = detect_issue_candidates(packet, regulations)
    context = DraftingContext(
        run_id=run_id,
        program=program,
        evidence_packet=packet,
        candidates=candidates,
    )
    review_packet = ReviewPacket(
        run_id=run_id,
        transcript_path=transcript_path,
        program=_program_payload(program),
        evidence=[segment.to_dict() for segment in packet.segments],
        candidates=[candidate.to_dict() for candidate in candidates],
        sections=adapter.draft_sections(context),
        qa=[],
        draft_adapter={"name": adapter.name},
    )
    return replace(review_packet, qa=validate_review_packet(review_packet).to_dict())


def get_drafting_adapter(name: str) -> DraftingAdapter:
    """Resolve a configured drafting adapter."""

    normalized = str(name or "local").strip().lower()
    if normalized in {"local", "review"}:
        return LocalDraftingAdapter()
    if normalized == "fake":
        return FakeDraftingAdapter()
    raise ConfigurationError(f"unsupported drafting adapter: {name}")


def _program_payload(program: ProgramRow) -> Dict[str, Any]:
    payload = program.to_dict()
    payload["source_date"] = program.source_date.isoformat()
    return payload


def _draft_sections(packet: EvidencePacket, candidates: List[IssueCandidate]) -> DraftSection:
    return DraftSection(
        source_content=_source_content(packet),
        problem_content=_problem_content(candidates),
        review_opinion=_review_opinion(candidates),
    )


def _source_content(packet: EvidencePacket) -> List[str]:
    if not packet.segments:
        return ["timestamp가 있는 자료 스크립트 구간이 없어 자료내용 초안 작성이 보류됨"]
    sampled = _sample_segments(packet.segments, max_lines=8)
    return [
        _ensure_report_tone(f"{segment.report_time_range} 구간에서 {segment.text} 내용을 전달함")
        for segment in sampled
    ]


def _problem_content(candidates: List[IssueCandidate]) -> List[str]:
    if len(candidates) == 1 and candidates[0].status == NO_ISSUE:
        return ["규칙 기반 1차 검토에서 문제 후보나 특이사항이 확인되지 않았음을 기록함"]
    lines: List[str] = []
    for candidate in candidates:
        if not candidate.evidence:
            continue
        segment = candidate.evidence[0]
        state = "최종 문제 후보" if candidate.status == FINAL_PROBLEM else "사용자 검토 후보"
        lines.append(
            _ensure_report_tone(
                f"{segment.report_time_range} {segment.source_time_range} \"{segment.text}\" 구간은 {candidate.reason}에 따라 {state}로 분류함"
            )
        )
        for reference in candidate.regulation_refs[:1]:
            lines.append(f"관련 기준: {reference.regulation_name} {reference.article}({reference.title})")
    return lines


def _review_opinion(candidates: List[IssueCandidate]) -> List[str]:
    if len(candidates) == 1 and candidates[0].status == NO_ISSUE:
        return ["현재 패킷은 자동 초안 단계에서 문제 소지가 낮은 것으로 분류되었으나 최종 검수 전 원문 확인이 필요함"]
    review_count = sum(1 for candidate in candidates if candidate.status == REVIEW_CANDIDATE)
    final_count = sum(1 for candidate in candidates if candidate.status == FINAL_PROBLEM)
    return [
        _ensure_report_tone(
            f"자동 검토 결과 최종 문제 후보 {final_count}건과 사용자 검토 후보 {review_count}건이 산출됨"
        ),
        "모든 시간 표기는 transcript 초 단위 timestamp를 자료 시작시각에 더해 deterministic 범위로 산출되었음을 확인함",
    ]


def _sample_segments(segments, *, max_lines: int):
    if len(segments) <= max_lines:
        return list(segments)
    step = max(1, len(segments) // max_lines)
    sampled = list(segments[0::step])[:max_lines]
    return sampled


def _ensure_report_tone(value: str) -> str:
    text = str(value).strip().rstrip(".。")
    if text.endswith("함"):
        return text
    if text.endswith("됨"):
        return text[:-1] + "되었음을 확인함"
    if text.endswith("임"):
        return text + "을 확인함"
    return f"{text}함"
