from __future__ import annotations

from typing import Any

from ..state import AuthorState, EvidenceCandidate
from .parse import MAX_COMPLETED_PHD_YEAR, extract_phd_year


def safe_int(value: object) -> int | None:
    try:
        if value in {None, ""}:
            return None
        return int(float(str(value)))
    except ValueError:
        return None


def evidence_text(candidate: EvidenceCandidate) -> str:
    return " ".join(
        [
            candidate.source_title,
            candidate.source_url,
            candidate.excerpt,
            candidate.fetched_text[:12000],
        ]
    )


def accepted_candidates(state: AuthorState, decision: dict[str, Any]) -> list[EvidenceCandidate]:
    accepted_ids = decision.get("accepted_source_ids") or []
    if isinstance(accepted_ids, str):
        accepted_ids = [accepted_ids]
    wanted = {str(source_id) for source_id in accepted_ids}
    return [candidate for candidate in state.evidence if candidate.source_id in wanted]


def validate_exact_decision(state: AuthorState, decision: dict[str, Any]) -> dict[str, Any]:
    year = safe_int(decision.get("recommended_phd_year"))
    if not year or year < 1950 or year > MAX_COMPLETED_PHD_YEAR:
        return {"ok": False, "reason": "invalid_or_future_year"}
    for candidate in accepted_candidates(state, decision):
        parsed = extract_phd_year(evidence_text(candidate))
        if parsed and parsed.year == year:
            return {
                "ok": True,
                "year": year,
                "source_id": candidate.source_id,
                "source_url": candidate.source_url,
                "excerpt": parsed.excerpt,
                "reason": "accepted_source_validated",
            }
    repair = repair_exact_year_from_evidence(state, excluded_year=None)
    if repair:
        repair["ok"] = True
        repair["reason"] = "repaired_from_collected_evidence"
        return repair
    return {"ok": False, "reason": "accepted_sources_do_not_support_year"}


def repair_exact_year_from_evidence(state: AuthorState, excluded_year: int | None = None) -> dict[str, Any]:
    repaired = []
    for candidate in state.evidence:
        parsed = extract_phd_year(evidence_text(candidate))
        if not parsed:
            continue
        if excluded_year and parsed.year == excluded_year:
            continue
        source_bonus = 0.0
        joined = " ".join([candidate.source_type, candidate.source_method, candidate.source_url, candidate.source_title]).casefold()
        if "orcid" in joined:
            source_bonus += 70
        if "repec" in joined or "terminal degree" in evidence_text(candidate).casefold():
            source_bonus += 55
        if "cv" in joined or "vita" in joined or ".pdf" in joined:
            source_bonus += 45
        if "fetched" in joined or candidate.fetched_text:
            source_bonus += 25
        score = parsed.score + source_bonus
        if score >= 110:
            repaired.append((score, parsed, candidate))
    if not repaired:
        return {}
    score, parsed, candidate = max(repaired, key=lambda item: (item[0], item[1].year))
    return {
        "year": parsed.year,
        "source_id": candidate.source_id,
        "source_url": candidate.source_url,
        "source_title": candidate.source_title,
        "excerpt": parsed.excerpt,
        "score": score,
    }


def apply_validated_decision(state: AuthorState, decision: dict[str, Any]) -> dict[str, Any]:
    decision_name = str(decision.get("decision") or "")
    same_person = decision.get("same_person") is True
    if decision_name == "accept_exact_phd_year" and same_person:
        validation = validate_exact_decision(state, decision)
        state.validation = validation
        if validation.get("ok"):
            output = {
                **state.author,
                "phd_year": str(validation["year"]),
                "is_current_phd_student": "0",
                "career_stage_source": "exact_phd_year",
                "evidence_status": "classified",
                "evidence_method": "llm_adjudicated_validated_exact_phd_year",
                "evidence_source_url": validation.get("source_url", ""),
                "evidence_excerpt": validation.get("excerpt", ""),
                "needs_review": "0",
            }
            state.output = output
            state.status = "done"
            return output
        state.status = "needs_review"
        state.output = {
            **state.author,
            "phd_year": "",
            "is_current_phd_student": "0",
            "evidence_status": "needs_review",
            "evidence_method": "llm_exact_year_failed_validation",
            "evidence_source_url": decision.get("best_source_url") or "",
            "evidence_excerpt": decision.get("evidence") or "",
            "needs_review": "1",
        }
        return state.output
    if decision_name == "accept_current_phd_student" and same_person and decision.get("recommended_is_current_phd_student") is True:
        state.status = "done"
        state.output = {
            **state.author,
            "phd_year": "",
            "is_current_phd_student": "1",
            "career_stage_source": "current_phd_student",
            "evidence_status": "classified",
            "evidence_method": "llm_adjudicated_current_phd_student",
            "evidence_source_url": decision.get("best_source_url") or "",
            "evidence_excerpt": decision.get("evidence") or "",
            "needs_review": "0",
        }
        return state.output
    if decision_name in {"accept_proxy_only", "accept_unknown_no_evidence"}:
        state.status = "done"
        state.output = {
            **state.author,
            "phd_year": "",
            "is_current_phd_student": "0",
            "career_stage_source": "proxy_or_unknown",
            "evidence_status": "proxy_only" if decision_name == "accept_proxy_only" else "unresolved",
            "evidence_method": f"llm_{decision_name}",
            "evidence_source_url": decision.get("best_source_url") or "",
            "evidence_excerpt": decision.get("evidence") or "",
            "needs_review": "0",
        }
        return state.output
    state.status = "needs_review"
    state.output = {
        **state.author,
        "phd_year": "",
        "is_current_phd_student": "0",
        "career_stage_source": "needs_review",
        "evidence_status": "needs_review",
        "evidence_method": f"llm_{decision_name or 'unapplied'}",
        "evidence_source_url": decision.get("best_source_url") or "",
        "evidence_excerpt": decision.get("evidence") or "",
        "needs_review": "1",
    }
    return state.output


def apply_deterministic_candidate(state: AuthorState, candidate: EvidenceCandidate) -> dict[str, Any]:
    parsed = extract_phd_year(evidence_text(candidate))
    if not parsed:
        raise ValueError("candidate does not contain deterministic PhD-year evidence")
    state.status = "done"
    state.validation = {
        "ok": True,
        "year": parsed.year,
        "source_id": candidate.source_id,
        "source_url": candidate.source_url,
        "excerpt": parsed.excerpt,
        "reason": "deterministic_candidate_validated",
    }
    state.output = {
        **state.author,
        "phd_year": str(parsed.year),
        "is_current_phd_student": "0",
        "career_stage_source": "exact_phd_year",
        "evidence_status": "classified",
        "evidence_method": "deterministic_validated_exact_phd_year",
        "evidence_source_url": candidate.source_url,
        "evidence_excerpt": parsed.excerpt,
        "needs_review": "0",
    }
    return state.output

