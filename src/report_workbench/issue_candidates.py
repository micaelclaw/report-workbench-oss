"""Rule-based first-pass issue candidate detection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List

from .evidence import EvidencePacket, EvidenceSegment
from .regulations import RegulationIndex, RegulationReference, find_regulation_references


FINAL_PROBLEM = "final_problem"
REVIEW_CANDIDATE = "review_candidate"
NO_ISSUE = "rejected_or_no_issue"

VIOLENCE_PATTERNS = (
    r"살인(?=이라는|사건|은|을|이|이라는\s*게)",
    r"시신",
    r"사체",
    r"성폭행",
    r"마약",
    r"자살",
    r"폭행",
    r"잔혹",
)
INVESTMENT_KEYWORDS = (
    "투자",
    "종목",
    "매수",
    "매도",
    "수익",
    "손절",
    "목표가",
    "급등",
    "상한가",
    "포트폴리오",
    "어드바이저",
)
GUARANTEE_KEYWORDS = ("보장", "무조건", "반드시", "확실", "100%")
LOW_ISSUE_CHANNEL_KEYWORDS = ("ReviewDesk", "SampleSourceB")
LIFETIME_CHANNEL_KEYWORDS = ("SampleSourceA", "라이프타임")
AD_EFFECT_KEYWORDS = (
    "광고",
    "협찬",
    "간접광고",
    "브랜드",
    "제품",
    "상품",
    "업체",
    "상호",
    "로고",
    "매장",
    "가격",
    "할인",
    "구매",
    "구입",
    "판매",
    "주문",
    "홈페이지",
    "사이트",
    "앱",
    "어플",
    "전화번호",
    "홍보",
)


@dataclass(frozen=True)
class IssueCandidate:
    """One issue candidate or visible no-issue state."""

    status: str
    category: str
    confidence: float
    reason: str
    evidence: List[EvidenceSegment]
    regulation_refs: List[RegulationReference]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "category": self.category,
            "confidence": self.confidence,
            "reason": self.reason,
            "evidence": [segment.to_dict() for segment in self.evidence],
            "regulation_refs": [reference.to_dict() for reference in self.regulation_refs],
        }


def detect_issue_candidates(packet: EvidencePacket, regulations: RegulationIndex) -> List[IssueCandidate]:
    """Detect report candidates without hiding uncertainty."""

    candidates: List[IssueCandidate] = []
    for segment in packet.segments:
        text = segment.text
        if _contains(text, AD_EFFECT_KEYWORDS):
            references = find_regulation_references(
                "협찬고지 간접광고 광고효과 상품 제품 브랜드 구매 판매 홍보",
                regulations,
                limit=4,
            )
            candidates.append(
                IssueCandidate(
                    status=REVIEW_CANDIDATE,
                    category="과도한 광고효과",
                    confidence=0.68,
                    reason="제품·브랜드·구매 유도 등 광고효과 가능성이 있는 표현으로 사용자 검토가 필요함",
                    evidence=[segment],
                    regulation_refs=references[:1],
                )
            )
            continue
        if _contains_pattern(text, VIOLENCE_PATTERNS):
            references = find_regulation_references(
                _violence_reference_query(packet),
                regulations,
                limit=4,
            )
            candidates.append(
                IssueCandidate(
                    status=FINAL_PROBLEM,
                    category="품위 유지",
                    confidence=0.84,
                    reason="강력 범죄나 자극적 표현이 직접 등장해 품위 유지 검토가 필요함",
                    evidence=[segment],
                    regulation_refs=_prefer_reference(references, "자료검토에 관한 기준", "제27조"),
                )
            )
            continue
        if _contains(text, INVESTMENT_KEYWORDS):
            if _is_low_issue_channel(packet):
                continue
            strong = _contains(text, GUARANTEE_KEYWORDS)
            references = find_regulation_references(
                "상품소개 및 판매자료 검토에 관한 기준 투자자문업 투자 운용실적 보장 수익",
                regulations,
                limit=4,
            )
            candidates.append(
                IssueCandidate(
                    status=FINAL_PROBLEM if strong else REVIEW_CANDIDATE,
                    category="투자 정보 표현",
                    confidence=0.72 if strong else 0.55,
                    reason=(
                        "투자 성과를 단정하거나 보장하는 표현 가능성이 있어 최종 문제 후보로 분류함"
                        if strong
                        else "경제 프로그램의 종목·수익 관련 표현으로, 맥락 확인이 필요한 후보로 보존함"
                    ),
                    evidence=[segment],
                    regulation_refs=_prefer_reference(references, "상품소개 및 판매자료 검토에 관한 기준", "제58조"),
                )
            )
    if not candidates:
        first_segment = packet.segments[:1]
        return [
            IssueCandidate(
                status=NO_ISSUE,
                category="특이사항 없음",
                confidence=0.0,
                reason="규칙 기반 1차 검토에서 문제 후보가 확인되지 않았음",
                evidence=first_segment,
                regulation_refs=[],
            )
        ]
    return _limit_candidates(_dedupe_candidates(candidates))


def candidate_summary(candidate: IssueCandidate) -> str:
    """Human-readable candidate summary for Markdown rendering."""

    refs = ", ".join(
        f"{reference.regulation_name} {reference.article}({reference.title})"
        for reference in candidate.regulation_refs
    )
    text = candidate.evidence[0].text if candidate.evidence else ""
    return f"{candidate.status}: {candidate.category} - {candidate.reason} / {text} / {refs}".strip()


def _contains(text: str, keywords: tuple[str, ...]) -> bool:
    return any(keyword in text for keyword in keywords)


def _contains_pattern(text: str, patterns: tuple[str, ...]) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _is_low_issue_channel(packet: EvidencePacket) -> bool:
    channel = str(packet.channel)
    return any(keyword in channel for keyword in LOW_ISSUE_CHANNEL_KEYWORDS)


def _violence_reference_query(packet: EvidencePacket) -> str:
    base = "자료검토에 관한 기준 품위 유지 살인 범죄 자극적 표현"
    if any(keyword in str(packet.channel) for keyword in LIFETIME_CHANNEL_KEYWORDS):
        return f"{base} 피해자 인권 선정성 청소년 보호 범죄 재연"
    return base


def _prefer_reference(
    references: List[RegulationReference],
    regulation_name: str,
    article: str,
) -> List[RegulationReference]:
    preferred = [
        reference
        for reference in references
        if reference.regulation_name == regulation_name and reference.article == article
    ]
    if preferred:
        return preferred[:1]
    return references[:1]


def _dedupe_candidates(candidates: List[IssueCandidate]) -> List[IssueCandidate]:
    seen: set[tuple[str, int]] = set()
    result: List[IssueCandidate] = []
    for candidate in candidates:
        line = candidate.evidence[0].line_number if candidate.evidence else -1
        key = (candidate.category, line)
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return result


def _limit_candidates(candidates: List[IssueCandidate], *, per_category: int = 8) -> List[IssueCandidate]:
    counts: dict[str, int] = {}
    result: List[IssueCandidate] = []
    for candidate in candidates:
        count = counts.get(candidate.category, 0)
        if count >= per_category:
            continue
        counts[candidate.category] = count + 1
        result.append(candidate)
    return result
