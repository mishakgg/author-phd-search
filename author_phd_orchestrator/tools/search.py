from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Iterable

import requests

from .parse import compact_text

TAVILY_API = "https://api.tavily.com/search"
SERPER_API = "https://google.serper.dev/search"
EXA_API = "https://api.exa.ai/search"


@dataclass(frozen=True)
class SearchResult:
    provider: str
    query: str
    rank: int
    title: str
    url: str
    snippet: str = ""
    score: float | None = None


def build_queries(author: dict[str, str], max_queries: int = 8) -> list[str]:
    name = compact_text(author.get("author_name"))
    institution = compact_text(author.get("author_institution")).split(";")[0].strip()
    title = compact_text(author.get("paper_title"))
    doi = compact_text(author.get("doi"))
    if not name:
        return []
    queries = [
        f'"{name}" "CV"',
        f'"{name}" "curriculum vitae"',
        f'"{name}" "PhD" economist',
        f'"{name}" "Ph.D." economist',
        f'"{name}" "ORCID"',
        f'"{name}" "RePEc"',
        f'"{name}" "dissertation"',
        f'"{name}" "doctoral student"',
        f'"{name}" "PhD candidate"',
    ]
    if institution:
        queries.insert(2, f'"{name}" "{institution}" "PhD"')
        queries.insert(3, f'"{name}" "{institution}" "CV"')
    if doi:
        queries.append(f'"{name}" "{doi}"')
    if title:
        core = title[:90].rsplit(" ", 1)[0] if len(title) > 90 else title
        queries.append(f'"{name}" "{core}"')
    return list(dict.fromkeys(queries))[:max_queries]


def available_providers(preferred: Iterable[str] | None = None) -> list[str]:
    preferred = list(preferred or ["tavily", "serper", "exa"])
    env = {
        "tavily": "TAVILY_API_KEY",
        "serper": "SERPER_API_KEY",
        "exa": "EXA_API_KEY",
    }
    return [provider for provider in preferred if os.environ.get(env[provider])]


def search(provider: str, query: str, max_results: int = 5, timeout: int = 25) -> list[SearchResult]:
    if provider == "tavily":
        return tavily_search(query, max_results=max_results, timeout=timeout)
    if provider == "serper":
        return serper_search(query, max_results=max_results, timeout=timeout)
    if provider == "exa":
        return exa_search(query, max_results=max_results, timeout=timeout)
    raise ValueError(f"unsupported provider: {provider}")


def tavily_search(query: str, max_results: int = 5, timeout: int = 25) -> list[SearchResult]:
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return []
    response = requests.post(
        TAVILY_API,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"query": query, "search_depth": "basic", "max_results": min(max_results, 10), "include_answer": False},
        timeout=timeout,
    )
    response.raise_for_status()
    out = []
    for rank, item in enumerate(response.json().get("results", []) or [], start=1):
        out.append(
            SearchResult(
                provider="tavily",
                query=query,
                rank=rank,
                title=compact_text(item.get("title")),
                url=compact_text(item.get("url")),
                snippet=compact_text(item.get("content")),
                score=float(item.get("score")) if item.get("score") not in {None, ""} else None,
            )
        )
    return out


def serper_search(query: str, max_results: int = 5, timeout: int = 25) -> list[SearchResult]:
    key = os.environ.get("SERPER_API_KEY", "")
    if not key:
        return []
    response = requests.post(
        SERPER_API,
        headers={"X-API-KEY": key, "Content-Type": "application/json"},
        json={"q": query, "num": max_results},
        timeout=timeout,
    )
    response.raise_for_status()
    out = []
    for rank, item in enumerate(response.json().get("organic", []) or [], start=1):
        out.append(
            SearchResult(
                provider="serper",
                query=query,
                rank=rank,
                title=compact_text(item.get("title")),
                url=compact_text(item.get("link")),
                snippet=compact_text(item.get("snippet")),
            )
        )
    return out


def exa_search(query: str, max_results: int = 5, timeout: int = 25) -> list[SearchResult]:
    key = os.environ.get("EXA_API_KEY", "")
    if not key:
        return []
    response = requests.post(
        EXA_API,
        headers={"x-api-key": key, "Content-Type": "application/json"},
        json={"query": query, "numResults": max_results, "contents": {"text": {"maxCharacters": 1200}}},
        timeout=timeout,
    )
    response.raise_for_status()
    out = []
    for rank, item in enumerate(response.json().get("results", []) or [], start=1):
        out.append(
            SearchResult(
                provider="exa",
                query=query,
                rank=rank,
                title=compact_text(item.get("title")),
                url=compact_text(item.get("url")),
                snippet=compact_text(item.get("text") or item.get("summary")),
                score=float(item.get("score")) if item.get("score") not in {None, ""} else None,
            )
        )
    return out

