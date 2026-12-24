"""Fixed-entry-point adapter for the Staff Selection Commission notice board.

The adapter discovers candidate document links only. It does not extract vacancy
facts, approve notices, or publish jobs.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.source_registry import OfficialSource, get_source, is_allowed_document_url


@dataclass(frozen=True)
class SSCDiscoveryPage:
    label: str
    url: str


_NOTICE_BOARD = SSCDiscoveryPage(
    label="SSC Official Notice Board",
    url="https://ssc.gov.in/home/notice-board",
)


def get_ssc_discovery_page(
    *, sources: tuple[OfficialSource, ...] | None = None
) -> SSCDiscoveryPage:
    """Return SSC's fixed public notice-board URL after exact-host validation."""
    source = get_source("ssc", sources)
    if not is_allowed_document_url(source.id, _NOTICE_BOARD.url, sources or (source,)):
        raise ValueError(
            "Configured SSC notice-board page is outside the exact HTTPS allow-list."
        )
    return _NOTICE_BOARD
