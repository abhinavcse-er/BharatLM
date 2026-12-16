from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.source_status import build_source_status_report


def test_source_report_marks_recent_registry_reviews_fresh():
    report = build_source_status_report(today=date(2026, 12, 12), max_age_days=30)
    assert report["count"] == 6
    assert all(item["freshness"] == "fresh" for item in report["sources"])
    assert all(item["age_days"] == 12 for item in report["sources"])
    assert "does not confirm live portal availability" in report["disclaimer"]


def test_source_report_marks_old_registry_reviews_stale():
    report = build_source_status_report(today=date(2027, 1, 1), max_age_days=30)
    assert all(item["freshness"] == "stale" for item in report["sources"])
    assert all(item["age_days"] == 32 for item in report["sources"])


def test_source_report_does_not_treat_future_review_date_as_fresh():
    report = build_source_status_report(today=date(2026, 11, 29))
    assert all(item["freshness"] == "unknown" for item in report["sources"])
    assert all(item["age_days"] is None for item in report["sources"])


@pytest.mark.parametrize("days", [0, -1, 366, True])
def test_source_report_rejects_invalid_freshness_windows(days):
    with pytest.raises(ValueError, match="max_age_days"):
        build_source_status_report(today=date(2026, 12, 12), max_age_days=days)


def test_source_status_endpoint_is_read_only_and_available():
    response = TestClient(app).get("/api/v1/sources")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 6
    assert {item["id"] for item in payload["sources"]} == {
        "ssc", "upsc", "ibps", "bpsc", "employment-news", "rrb-directory"
    }


def test_source_status_endpoint_validates_max_age_days():
    response = TestClient(app).get("/api/v1/sources?max_age_days=0")
    assert response.status_code == 422
