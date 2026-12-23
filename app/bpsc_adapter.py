"""Fixed-entry-point adapter for BPSC's registered public notification page.

The adapter discovers candidate document links only. It does not parse vacancy
facts, approve records, or publish jobs.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.source_registry import OfficialSource, get_source, is_allowed_document_url


@dataclass(frozen=True)
class BPSCDiscoveryPage:
    label: str
    url: str


def get_bpsc_discovery_page(
    *, sources: tuple[OfficialSource, ...] | None = None
) -> BPSCDiscoveryPage:
    """Return the registry-controlled BPSC entry point after exact-host validation."""
    source = get_source("bpsc", sources)
    if not is_allowed_document_url("bpsc", source.discovery_url, sources or (source,)):
        raise ValueError(
            "Configured BPSC discovery page is outside the exact HTTPS allow-list."
        )
    return BPSCDiscoveryPage(label="BPSC Official Notifications", url=source.discovery_url)
