from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests
from bs4 import BeautifulSoup

try:
    from pypdf import PdfReader
except Exception:  # pragma: no cover - optional import guard
    PdfReader = None  # type: ignore[assignment]


@dataclass
class FetchedDocument:
    url: str
    title: str = ""
    text: str = ""
    links: list[dict[str, str]] = field(default_factory=list)
    content_type: str = ""
    error: str = ""


def direct_download_url(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.casefold()
    if "dropbox.com" in host:
        query = parse_qs(parsed.query)
        query["dl"] = ["1"]
        return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))
    if "drive.google.com" in host:
        match = re.search(r"/file/d/([^/]+)", parsed.path)
        file_id = match.group(1) if match else parse_qs(parsed.query).get("id", [""])[0]
        if file_id:
            return f"https://drive.google.com/uc?export=download&id={file_id}"
    if "docs.google.com" in host and "/document/" in parsed.path:
        return re.sub(r"/edit.*$", "/export?format=pdf", url)
    return url


def is_probably_blocked_url(url: str) -> bool:
    host = urlparse(url).netloc.casefold()
    blocked = [
        "linkedin.com",
        "facebook.com",
        "twitter.com",
        "x.com",
        "instagram.com",
        "youtube.com",
        "semanticscholar.org",
        "researchgate.net",
    ]
    return any(domain in host for domain in blocked)


def _html_to_text_and_links(html: str, base_url: str) -> tuple[str, str, list[dict[str, str]]]:
    soup = BeautifulSoup(html, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True)
    links = []
    for anchor in soup.find_all("a", href=True)[:300]:
        href = requests.compat.urljoin(base_url, anchor.get("href", ""))
        links.append(
            {
                "url": href,
                "anchor": anchor.get_text(" ", strip=True),
                "title": anchor.get("title", ""),
            }
        )
    return title, re.sub(r"\s+", " ", text).strip(), links


def _pdf_text(content: bytes) -> str:
    if PdfReader is None:
        return ""
    from io import BytesIO

    reader = PdfReader(BytesIO(content))
    pages = []
    for page in reader.pages[:20]:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            continue
    return re.sub(r"\s+", " ", "\n".join(pages)).strip()


def fetch_document(url: str, timeout: int = 25, session: requests.Session | None = None) -> FetchedDocument:
    if not url or is_probably_blocked_url(url):
        return FetchedDocument(url=url, error="blocked_or_empty_url")
    session = session or requests.Session()
    final_url = direct_download_url(url)
    try:
        response = session.get(final_url, timeout=timeout, headers={"User-Agent": "author-phd-search/0.1"})
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        return FetchedDocument(url=url, error=str(exc)[:300])
    content_type = response.headers.get("content-type", "")
    raw_url = response.url or final_url
    if "pdf" in content_type.casefold() or Path(urlparse(raw_url).path).suffix.casefold() == ".pdf":
        text = _pdf_text(response.content)
        return FetchedDocument(url=raw_url, title=Path(urlparse(raw_url).path).name, text=text, content_type=content_type)
    title, text, links = _html_to_text_and_links(response.text, raw_url)
    return FetchedDocument(url=raw_url, title=title, text=text, links=links, content_type=content_type)


def candidate_cv_links(links: list[dict[str, str]], author_name: str, limit: int = 5) -> list[dict[str, str]]:
    first = author_name.split()[0].casefold() if author_name.split() else ""
    last = author_name.split()[-1].casefold() if author_name.split() else ""
    ranked = []
    for link in links:
        haystack = " ".join([link.get("url", ""), link.get("anchor", ""), link.get("title", "")]).casefold()
        score = 0
        if re.search(r"\b(cv|c\.v\.|curriculum|vitae|resume)\b", haystack):
            score += 60
        if ".pdf" in haystack:
            score += 25
        if "drive.google.com" in haystack or "dropbox.com" in haystack or "docs.google.com" in haystack:
            score += 25
        if last and last in haystack:
            score += 15
        if first and first in haystack:
            score += 8
        if score >= 45:
            ranked.append((score, link))
    return [link for _, link in sorted(ranked, key=lambda item: item[0], reverse=True)[:limit]]

