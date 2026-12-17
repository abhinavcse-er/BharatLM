"""Fixed-entry-point adapter for UPSC's public examination and recruitment notice pages.

The adapter discovers document links only. It does not parse vacancy facts,
download candidate PDFs automatically, approve records, or publish jobs.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.source_registry import OfficialSource, get_source

UPSCPageType = Literal["examinations", "recruitment_tests"]


@dataclass(frozen=True)
class UPSCDiscoveryPage:
    page_type: UPSCPageType
    label: str
    url: str


_UPSC_PAGES = {
    "examinations": UPSCDiscoveryPage(
        page_type="examinations",
        label="UPSC Examination Notifications",
        url="https://www.upsc.gov.in/exam-notification/",
    ),
    "recruitment_tests": UPSCDiscoveryPage(
        page_type="recruitment_tests",
        label="UPSC Recruitment Test Notices",
        url="https://www.upsc.gov.in/recruitment-tests/notice/",
    ),
}


def get_upsc_discovery_page(
    page_type: UPSCPageType,
    *,
    sources: tuple[OfficialSource, ...] | None = None,
) -> UPSCDiscoveryPage:
    """Return one hard-coded official entry point after registry allow-list validation."""
    try:
        page = _UPSC_PAGES[page_type]
    except KeyError as exc:
        raise ValueError("Unsupported UPSC discovery page type.") from exc

    source = get_source("upsc", sources)
    from app.source_registry import is_allowed_document_url

    if not is_allowed_document_url(source.id, page.url, sources or (source,)):
        raise ValueError("Configured UPSC discovery page is outside the exact HTTPS allow-list.")
    return page
