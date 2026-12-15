"""Conservative link discovery from one explicitly fetched official HTML page.

This module does not perform network requests, parse PDF contents, infer vacancy
facts, approve notices, or publish jobs. Callers must fetch the page through
app.safe_fetch and retain the resulting document provenance.
"""
from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from app.source_registry import OfficialSource, is_allowed_document_url

MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_CANDIDATES = 200
MAX_URL_LENGTH = 2048
_NOTICE_HINTS = (
    "notice", "notification", "advertisement", "recruitment", "vacancy",
    "career", "employment", "download", "pdf", " विज्ञप्ति", "भर्ती",
)


class NoticeDiscoveryError(ValueError):
    """Raised when an HTML discovery input violates bounded parsing rules."""


@dataclass(frozen=True)
class NoticeLinkCandidate:
    source_id: str
    source_page_url: str
    document_url: str
    link_text: str
    reason: str = "official-host link matched a recruitment/notice hint"
    review_status: str = "candidate"


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        self._href = next((value for key, value in attrs if key.lower() == "href"), None)
        self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None and len(self._text) < 20:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            self.links.append((self._href, " ".join(" ".join(self._text).split())[:300]))
            self._href = None
            self._text = []


def discover_notice_links(
    *,
    source_id: str,
    source_page_url: str,
    html: bytes,
    sources: tuple[OfficialSource, ...],
    max_candidates: int = MAX_CANDIDATES,
) -> tuple[NoticeLinkCandidate, ...]:
    """Extract bounded, same-allow-list links; every result remains unreviewed."""
    if not isinstance(html, bytes) or not html or len(html) > MAX_HTML_BYTES:
        raise NoticeDiscoveryError(f"HTML must be 1..{MAX_HTML_BYTES} bytes.")
    if not isinstance(max_candidates, int) or isinstance(max_candidates, bool) or not 1 <= max_candidates <= MAX_CANDIDATES:
        raise NoticeDiscoveryError(f"max_candidates must be between 1 and {MAX_CANDIDATES}.")
    if not is_allowed_document_url(source_id, source_page_url, sources):
        raise NoticeDiscoveryError("Source page URL is outside the exact HTTPS allow-list.")

    parser = _AnchorParser()
    try:
        parser.feed(html.decode("utf-8-sig", errors="replace"))
        parser.close()
    except Exception as exc:
        raise NoticeDiscoveryError("Official page HTML could not be parsed.") from exc

    candidates: list[NoticeLinkCandidate] = []
    seen: set[str] = set()
    for href, link_text in parser.links:
        if not href or len(href) > MAX_URL_LENGTH:
            continue
        candidate_url = urljoin(source_page_url, href)
        if len(candidate_url) > MAX_URL_LENGTH or candidate_url in seen:
            continue
        if not is_allowed_document_url(source_id, candidate_url, sources):
            continue
        parsed = urlsplit(candidate_url)
        haystack = f"{link_text} {parsed.path}".casefold()
        if not any(hint in haystack for hint in _NOTICE_HINTS):
            continue
        seen.add(candidate_url)
        candidates.append(
            NoticeLinkCandidate(
                source_id=source_id,
                source_page_url=source_page_url,
                document_url=candidate_url,
                link_text=link_text or "Untitled official link",
            )
        )
        if len(candidates) >= max_candidates:
            break
    return tuple(candidates)
