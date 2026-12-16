"""Read-only freshness reporting for the curated official-source registry.

Freshness describes when a human last reviewed registry metadata. It does not
probe a portal, verify its current ownership, or establish that a vacancy exists.
"""
from __future__ import annotations

from datetime import date
from app.source_registry import load_source_registry


def build_source_status_report(
    *,
    today: date | None = None,
    max_age_days: int = 30,
) -> dict:
    if not isinstance(max_age_days, int) or isinstance(max_age_days, bool) or not 1 <= max_age_days <= 365:
        raise ValueError("max_age_days must be an integer between 1 and 365")

    checked_on = today or date.today()
    entries = []
    for source in load_source_registry():
        age_days = (checked_on - source.last_verified_on).days
        if age_days < 0:
            freshness = "unknown"
            age_days_value = None
            note = "Registry verification date is in the future; manual review is required."
        elif age_days > max_age_days:
            freshness = "stale"
            age_days_value = age_days
            note = "Registry metadata review is overdue; re-check the official entry point and host allow-list."
        else:
            freshness = "fresh"
            age_days_value = age_days
            note = "Registry metadata was reviewed within the configured age window; portal availability is not checked."

        entries.append({
            "id": source.id,
            "name": source.name,
            "authority": source.authority,
            "source_type": source.source_type,
            "discovery_url": source.discovery_url,
            "last_verified_on": source.last_verified_on.isoformat(),
            "age_days": age_days_value,
            "freshness": freshness,
            "ingestion_mode": source.ingestion_mode,
            "note": note,
        })

    return {
        "checked_on": checked_on.isoformat(),
        "max_age_days": max_age_days,
        "count": len(entries),
        "sources": entries,
        "disclaimer": "Freshness measures registry review age only; it does not confirm live portal availability, current vacancy notices, or vacancy verification.",
    }
