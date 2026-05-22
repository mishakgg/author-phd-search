from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.casefold() in {"none", "null", "nan"}:
        return ""
    return text


@dataclass
class EvidenceCandidate:
    source_id: str
    source_type: str
    source_url: str = ""
    source_title: str = ""
    source_method: str = ""
    excerpt: str = ""
    candidate_phd_year: int | None = None
    candidate_current_phd_student: bool | None = None
    confidence: float | None = None
    reason: str = ""
    fetched_text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuthorState:
    row_key: str
    author: dict[str, str]
    current_result: dict[str, str] = field(default_factory=dict)
    evidence: list[EvidenceCandidate] = field(default_factory=list)
    searched_queries: list[str] = field(default_factory=list)
    fetched_urls: list[str] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    decision: dict[str, Any] | None = None
    validation: dict[str, Any] | None = None
    output: dict[str, Any] | None = None
    status: str = "queued"
    budget: dict[str, int] = field(
        default_factory=lambda: {
            "searches_remaining": 8,
            "fetches_remaining": 12,
            "llm_calls_remaining": 1,
        }
    )
    trace: list[dict[str, Any]] = field(default_factory=list)

    def add_trace(self, event: str, **payload: Any) -> None:
        self.trace.append({"ts": now_iso(), "event": event, **payload})

    def next_source_id(self) -> str:
        return f"ev_{len(self.evidence) + 1:03d}"

    def add_evidence(self, candidate: EvidenceCandidate) -> None:
        if not candidate.source_id:
            candidate.source_id = self.next_source_id()
        dedupe_key = (
            candidate.source_type,
            candidate.source_url.casefold(),
            str(candidate.candidate_phd_year or ""),
            str(candidate.candidate_current_phd_student or ""),
            candidate.excerpt[:160],
        )
        for existing in self.evidence:
            existing_key = (
                existing.source_type,
                existing.source_url.casefold(),
                str(existing.candidate_phd_year or ""),
                str(existing.candidate_current_phd_student or ""),
                existing.excerpt[:160],
            )
            if existing_key == dedupe_key:
                return
        self.evidence.append(candidate)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["evidence"] = [candidate.as_dict() for candidate in self.evidence]
        return data

