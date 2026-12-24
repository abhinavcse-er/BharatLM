from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.ssc_adapter import get_ssc_discovery_page


def test_ssc_adapter_uses_fixed_official_notice_board():
    page = get_ssc_discovery_page()
    assert page.url == "https://ssc.gov.in/home/notice-board"
    assert page.label == "SSC Official Notice Board"


def test_ssc_adapter_rejects_untrusted_registry_host():
    from app.source_registry import OfficialSource

    source = OfficialSource(
        id="ssc",
        name="SSC",
        authority="Government of India",
        source_type="primary_recruitment_authority",
        discovery_url="https://attacker.example/notices",
        allowed_document_hosts=("attacker.example",),
        ingestion_mode="manual_review_only",
        last_verified_on=date(2026, 11, 30),
        verification_note="test",
    )
    with pytest.raises(ValueError, match="exact HTTPS allow-list"):
        get_ssc_discovery_page(sources=(source,))


def test_ssc_discovery_endpoint_returns_unapproved_candidates(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        assert source_id == "ssc"
        assert url == "https://ssc.gov.in/home/notice-board"
        return SimpleNamespace(
            source_id=source_id,
            final_url=url,
            retrieved_at=datetime(2026, 12, 24, tzinfo=timezone.utc),
            content_sha256="e" * 64,
            content_type="text/html",
            content=b'<a href="/files/notice-2026.pdf">Recruitment Notice 2026</a>',
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post("/api/v1/sources/ssc/discover")
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_id"] == "ssc"
    assert payload["candidate_count"] == 1
    assert payload["candidates"][0]["document_url"] == "https://ssc.gov.in/files/notice-2026.pdf"
    assert payload["publication_status"] == "not_published"
    assert payload["review_required"] is True


def test_ssc_discovery_endpoint_rejects_non_html_page(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        return SimpleNamespace(
            content_type="application/pdf",
            content=b"%PDF-1.7",
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post("/api/v1/sources/ssc/discover")
    assert response.status_code == 415
