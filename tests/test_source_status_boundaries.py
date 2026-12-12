"""Boundary tests for official-source registry freshness classification."""

from datetime import date

from app.source_status import build_source_status_report


def test_source_review_is_fresh_on_the_configured_age_boundary():
    # The checked-in registry was last reviewed on 2026-11-30.
    report = build_source_status_report(today=date(2026, 12, 30), max_age_days=30)

    assert report["count"] == 6
    assert all(source["age_days"] == 30 for source in report["sources"])
    assert all(source["freshness"] == "fresh" for source in report["sources"])


def test_source_review_becomes_stale_one_day_after_the_configured_boundary():
    report = build_source_status_report(today=date(2026, 12, 31), max_age_days=30)

    assert report["count"] == 6
    assert all(source["age_days"] == 31 for source in report["sources"])
    assert all(source["freshness"] == "stale" for source in report["sources"])
