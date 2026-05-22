from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .agents.adjudicator import adjudicate
from .agents.llm import LLMConfig, llm_available
from .io import append_jsonl, read_csv, write_csv
from .router import deterministic_exact_candidates, next_action
from .state import AuthorState, EvidenceCandidate, clean_text
from .tools.fetch import candidate_cv_links, fetch_document
from .tools.parse import classify_text, compact_text, extract_phd_year
from .tools.search import SearchResult, available_providers, build_queries, search
from .tools.validate import apply_deterministic_candidate, apply_validated_decision, repair_exact_year_from_evidence


@dataclass
class OrchestratorConfig:
    search_enabled: bool = True
    llm_enabled: bool = True
    providers: list[str] = field(default_factory=lambda: ["tavily", "serper", "exa"])
    max_queries_per_row: int = 8
    max_results_per_query: int = 5
    max_fetches_per_row: int = 12
    max_searches_per_row: int = 8
    max_llm_calls_per_row: int = 1
    timeout: int = 25
    llm_provider: str = "openrouter"
    llm_model: str = ""
    checkpoint_path: str | None = None


def row_key(row: dict[str, str]) -> str:
    parts = [
        clean_text(row.get("filename")),
        clean_text(row.get("doi")),
        clean_text(row.get("author_position")),
        clean_text(row.get("author_name")),
    ]
    return "|".join(parts)


def init_state(row: dict[str, str], config: OrchestratorConfig) -> AuthorState:
    author_fields = [
        "filename",
        "doi",
        "paper_title",
        "publication_year",
        "author_position",
        "author_name",
        "author_institution",
        "author_country",
        "orcid",
        "openalex_author_id",
    ]
    current_fields = [
        "phd_year",
        "is_current_phd_student",
        "career_stage_at_publication",
        "evidence_status",
        "evidence_method",
        "evidence_source_url",
        "evidence_excerpt",
    ]
    state = AuthorState(
        row_key=row_key(row),
        author={field: clean_text(row.get(field)) for field in author_fields},
        current_result={field: clean_text(row.get(field)) for field in current_fields},
    )
    state.budget = {
        "searches_remaining": config.max_searches_per_row,
        "fetches_remaining": config.max_fetches_per_row,
        "llm_calls_remaining": config.max_llm_calls_per_row,
    }
    if row.get("evidence_excerpt"):
        parsed = extract_phd_year(row.get("evidence_excerpt", ""))
        state.add_evidence(
            EvidenceCandidate(
                source_id=state.next_source_id(),
                source_type="current_pipeline_result",
                source_url=clean_text(row.get("evidence_source_url")),
                source_title="current_pipeline_result",
                source_method=clean_text(row.get("evidence_method")),
                excerpt=clean_text(row.get("evidence_excerpt")),
                candidate_phd_year=parsed.year if parsed else None,
                reason="Existing pipeline evidence supplied in input row.",
            )
        )
    return state


def candidate_from_search_result(state: AuthorState, result: SearchResult) -> EvidenceCandidate:
    classified = classify_text(
        f"{result.title} {result.snippet}",
        result.title,
        state.author.get("author_name", ""),
        result.url,
        0.60,
    )
    return EvidenceCandidate(
        source_id=state.next_source_id(),
        source_type=f"{result.provider}_search_result",
        source_url=result.url,
        source_title=result.title,
        source_method=result.provider,
        excerpt=result.snippet,
        candidate_phd_year=classified.get("phd_year") if classified else None,
        candidate_current_phd_student=classified.get("is_current_phd_student") if classified else None,
        confidence=classified.get("confidence") if classified else result.score,
        reason=f"{result.provider} query: {result.query}",
    )


def search_step(state: AuthorState, config: OrchestratorConfig) -> None:
    providers = available_providers(config.providers)
    if not providers:
        state.budget["searches_remaining"] = 0
        state.add_trace("search_skipped", reason="no_search_provider_keys")
        return
    queries = [query for query in build_queries(state.author, config.max_queries_per_row) if query not in state.searched_queries]
    for query in queries:
        if state.budget["searches_remaining"] <= 0:
            break
        provider = providers[0]
        try:
            results = search(provider, query, max_results=config.max_results_per_query, timeout=config.timeout)
        except Exception as exc:  # noqa: BLE001
            state.rejected.append({"type": "search_error", "provider": provider, "query": query, "error": str(exc)[:300]})
            results = []
        state.searched_queries.append(query)
        state.budget["searches_remaining"] -= 1
        state.add_trace("searched", provider=provider, query=query, results=len(results))
        for result in results:
            if not result.url:
                continue
            state.add_evidence(candidate_from_search_result(state, result))
        if any(candidate.candidate_phd_year or candidate.candidate_current_phd_student for candidate in state.evidence):
            break


def fetch_step(state: AuthorState, config: OrchestratorConfig) -> None:
    for candidate in list(state.evidence):
        if state.budget["fetches_remaining"] <= 0:
            return
        if not candidate.source_url or candidate.source_url in state.fetched_urls or candidate.fetched_text:
            continue
        doc = fetch_document(candidate.source_url, timeout=config.timeout)
        state.fetched_urls.append(candidate.source_url)
        state.budget["fetches_remaining"] -= 1
        if doc.error:
            state.rejected.append({"type": "fetch_error", "url": candidate.source_url, "error": doc.error})
            continue
        candidate.fetched_text = doc.text
        if doc.title:
            candidate.source_title = doc.title
        classified = classify_text(doc.text, doc.title, state.author.get("author_name", ""), doc.url, 0.80)
        if classified:
            state.add_evidence(
                EvidenceCandidate(
                    source_id=state.next_source_id(),
                    source_type="fetched_page",
                    source_url=doc.url,
                    source_title=doc.title,
                    source_method="page_fetch",
                    excerpt=classified["excerpt"],
                    candidate_phd_year=classified.get("phd_year"),
                    candidate_current_phd_student=classified.get("is_current_phd_student"),
                    confidence=classified.get("confidence"),
                    reason=classified["reason"],
                    fetched_text=doc.text,
                )
            )
        for link in candidate_cv_links(doc.links, state.author.get("author_name", ""), limit=3):
            state.add_evidence(
                EvidenceCandidate(
                    source_id=state.next_source_id(),
                    source_type="linked_cv_url",
                    source_url=link["url"],
                    source_title=link.get("anchor") or link.get("title", ""),
                    source_method="linked_cv_discovery",
                    excerpt=compact_text(" ".join([link.get("anchor", ""), link.get("title", ""), link.get("url", "")])),
                    reason=f"CV-like link found on {doc.url}",
                )
            )
        state.add_trace("fetched", url=doc.url, text_chars=len(doc.text), links=len(doc.links))
        return


def unknown_output(state: AuthorState) -> dict[str, Any]:
    repair = repair_exact_year_from_evidence(state)
    if repair:
        state.status = "done"
        state.output = {
            **state.author,
            "phd_year": str(repair["year"]),
            "is_current_phd_student": "0",
            "career_stage_source": "exact_phd_year",
            "evidence_status": "classified",
            "evidence_method": "deterministic_repair_exact_phd_year",
            "evidence_source_url": repair.get("source_url", ""),
            "evidence_excerpt": repair.get("excerpt", ""),
            "needs_review": "0",
        }
        return state.output
    state.status = "done"
    state.output = {
        **state.author,
        "phd_year": "",
        "is_current_phd_student": "0",
        "career_stage_source": "unknown",
        "evidence_status": "unresolved",
        "evidence_method": "orchestrator_no_supported_exact_evidence",
        "evidence_source_url": "",
        "evidence_excerpt": "",
        "needs_review": "0",
    }
    return state.output


def run_author(row: dict[str, str], config: OrchestratorConfig | None = None) -> AuthorState:
    config = config or OrchestratorConfig()
    state = init_state(row, config)
    state.add_trace("started")
    llm_enabled = config.llm_enabled and llm_available(config.llm_provider)
    search_enabled = config.search_enabled

    while state.status not in {"done", "needs_review"}:
        action = next_action(state, llm_enabled=llm_enabled, search_enabled=search_enabled)
        state.add_trace("route", action=action)
        if action == "apply_deterministic":
            candidate = next(deterministic_exact_candidates(state))
            apply_deterministic_candidate(state, candidate)
        elif action == "fetch":
            fetch_step(state, config)
        elif action == "search":
            search_step(state, config)
        elif action == "adjudicate":
            state.budget["llm_calls_remaining"] -= 1
            decision = adjudicate(state, LLMConfig.from_env(config.llm_provider, config.llm_model))
            apply_validated_decision(state, decision)
        elif action == "unknown":
            unknown_output(state)
        else:
            break
        if config.checkpoint_path:
            append_jsonl(config.checkpoint_path, state.as_dict())
    state.add_trace("finished", status=state.status)
    return state


def run_csv(input_path: str | Path, output_path: str | Path, config: OrchestratorConfig | None = None, limit: int = 0) -> list[AuthorState]:
    config = config or OrchestratorConfig()
    rows = read_csv(input_path)
    if limit:
        rows = rows[:limit]
    states = [run_author(row, config) for row in rows]
    write_csv(output_path, [state.output or state.author for state in states])
    return states

