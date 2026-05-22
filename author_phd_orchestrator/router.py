from __future__ import annotations

from .state import AuthorState
from .tools.validate import evidence_text, safe_int
from .tools.parse import extract_phd_year


def deterministic_exact_candidates(state: AuthorState):
    for candidate in state.evidence:
        parsed = extract_phd_year(evidence_text(candidate))
        if parsed and parsed.year == candidate.candidate_phd_year:
            yield candidate


def has_conflicting_years(state: AuthorState) -> bool:
    years = {
        safe_int(candidate.candidate_phd_year)
        for candidate in state.evidence
        if safe_int(candidate.candidate_phd_year)
    }
    return len(years) > 1


def has_unfetched_url(state: AuthorState) -> bool:
    for candidate in state.evidence:
        if candidate.source_url and candidate.source_url not in state.fetched_urls and not candidate.fetched_text:
            return True
    return False


def next_action(state: AuthorState, *, llm_enabled: bool, search_enabled: bool) -> str:
    if state.status in {"done", "needs_review"}:
        return "stop"
    if any(True for _ in deterministic_exact_candidates(state)) and not has_conflicting_years(state):
        return "apply_deterministic"
    if has_unfetched_url(state) and state.budget.get("fetches_remaining", 0) > 0:
        return "fetch"
    if search_enabled and state.budget.get("searches_remaining", 0) > 0:
        return "search"
    if llm_enabled and state.evidence and state.budget.get("llm_calls_remaining", 0) > 0:
        return "adjudicate"
    return "unknown"

