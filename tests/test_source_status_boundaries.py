"""Boundary tests for official-source registry freshness classification."""

from datetime import date

from app.source_registry import OfficialSource
from app.source_status import build_source_status_report


def _one_source():
    return (
        OfficialSource(
            id="boundary-test",
            name="Boundary test source",
            authority="Test authority",
            source_type="primary_recruitment_authority",
            discovery_url="https://example.gov.in/",
            allowed_document_hosts=("example.gov.in",),
            ingestion_mode="manual_review_only",
            last_verified_on=date(2026, 11, 30),
            verification_note="Test fixture",
        ),
    )


def test_source_review_is_fresh_on_the_configured_age_boundary(monkeypatch):
    # Isolate one source so the boundary is independent of other review dates.
    monkeypatch.setattr("app.source_status.load_source_registry", _one_source)
    report = build_source_status_report(today=date(2026, 12, 30), max_age_days=30)

    assert report["count"] == 1
    assert report["sources"][0]["age_days"] == 30
    assert report["sources"][0]["freshness"] == "fresh"


def test_source_review_becomes_stale_one_day_after_the_configured_boundary(monkeypatch):
    monkeypatch.setattr("app.source_status.load_source_registry", _one_source)
    report = build_source_status_report(today=date(2026, 12, 31), max_age_days=30)

    assert report["count"] == 1
    assert report["sources"][0]["age_days"] == 31
    assert report["sources"][0]["freshness"] == "stale"
