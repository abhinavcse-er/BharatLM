from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.bpsc_adapter import get_bpsc_discovery_page
from app.main import app


def test_bpsc_adapter_uses_registry_controlled_official_entry_point():
    page = get_bpsc_discovery_page()
    assert page.url == "https://bpsc.bihar.gov.in/page/134/"
    assert page.label == "BPSC Official Notifications"


def test_bpsc_adapter_rejects_untrusted_registry_host():
    from app.source_registry import OfficialSource
    from datetime import date

    source = OfficialSource(
        id="bpsc",
        name="BPSC",
        authority="Government of Bihar",
        source_type="primary_recruitment_authority",
        discovery_url="https://attacker.example/notices",
        allowed_document_hosts=("bpsc.bihar.gov.in",),
        ingestion_mode="manual_review_only",
        last_verified_on=date(2026, 11, 30),
        verification_note="test",
    )
    with pytest.raises(ValueError, match="exact HTTPS allow-list"):
        get_bpsc_discovery_page(sources=(source,))


def test_bpsc_discovery_endpoint_returns_unapproved_candidates(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        assert source_id == "bpsc"
        assert url == "https://bpsc.bihar.gov.in/page/134/"
        return SimpleNamespace(
            source_id=source_id,
            final_url=url,
            retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
            content_sha256="c" * 64,
            content_type="text/html",
            content=b'<a href="/public/upload/notice-2026.pdf">Advertisement Notice 2026</a>',
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post("/api/v1/sources/bpsc/discover")
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_id"] == "bpsc"
    assert payload["candidate_count"] == 1
    assert payload["candidates"][0]["document_url"].endswith("/notice-2026.pdf")
    assert payload["publication_status"] == "not_published"
    assert payload["review_required"] is True


def test_bpsc_discovery_endpoint_rejects_non_html_page(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        return SimpleNamespace(
            source_id=source_id,
            final_url=url,
            retrieved_at=datetime(2026, 12, 23, tzinfo=timezone.utc),
            content_sha256="d" * 64,
            content_type="application/pdf",
            content=b"%PDF-1.7",
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post("/api/v1/sources/bpsc/discover")
    assert response.status_code == 415
