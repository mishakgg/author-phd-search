from __future__ import annotations

from typing import Any

from ..state import AuthorState
from .llm import LLMConfig, chat_json

SYSTEM_PROMPT = """You are a conservative research adjudicator for academic author identity and PhD-year evidence.

Rules:
- Decide whether each useful source is clearly about the same person as the paper author.
- Exact PhD year requires explicit source text tying the year to the author's own PhD/doctoral degree.
- Do not infer a PhD year from job starts, seminars, appointments, publications, awards, or seniority.
- Current PhD student must be explicit.
- OpenAlex/proxy context is not exact PhD-year evidence.
- Non-PhD degrees such as JD, LLM, MA, MSc, MBA, BA are not PhD years.
- Same-name or initial-only evidence requires an affiliation, DOI, topic, ORCID, field, or other anchor.

Return JSON only:
{
  "decision": "accept_exact_phd_year" | "accept_current_phd_student" | "accept_proxy_only" | "accept_unknown_no_evidence" | "needs_review" | "invalid_current_result",
  "same_person": true | false | null,
  "recommended_phd_year": number | null,
  "recommended_is_current_phd_student": true | false | null,
  "recommended_career_stage": string | null,
  "accepted_source_ids": ["ev_001"],
  "rejected_source_ids": [],
  "needs_review": true | false,
  "confidence": number,
  "evidence": "short explanation",
  "best_source_id": string | null,
  "best_source_url": string | null
}
"""


def build_adjudication_payload(state: AuthorState, max_candidates: int = 16) -> dict[str, Any]:
    candidates = []
    for candidate in state.evidence[:max_candidates]:
        candidates.append(
            {
                "source_id": candidate.source_id,
                "source_type": candidate.source_type,
                "source_method": candidate.source_method,
                "source_url": candidate.source_url,
                "source_title": candidate.source_title,
                "candidate_phd_year": candidate.candidate_phd_year,
                "candidate_current_phd_student": candidate.candidate_current_phd_student,
                "excerpt": candidate.excerpt[:1800],
                "reason": candidate.reason[:600],
                "confidence": candidate.confidence,
            }
        )
    return {
        "task": "Adjudicate same-person PhD-year/current-student evidence.",
        "author": state.author,
        "current_result": state.current_result,
        "evidence_candidates": candidates,
        "adjudication_rules": {
            "exact_phd_year_requires_same_person": True,
            "openalex_is_proxy_only": True,
            "search_snippet_alone_needs_review": True,
            "non_phd_degrees_are_not_phd_years": True,
        },
    }


def adjudicate(state: AuthorState, config: LLMConfig | None = None) -> dict[str, Any]:
    payload = build_adjudication_payload(state)
    decision = chat_json(SYSTEM_PROMPT, payload, config=config)
    state.decision = decision
    state.add_trace("llm_adjudicated", decision=decision.get("decision"), best_source_id=decision.get("best_source_id"))
    return decision

