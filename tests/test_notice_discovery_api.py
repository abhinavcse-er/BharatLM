from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app


def test_discovery_endpoint_returns_candidates_without_publishing(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        return SimpleNamespace(
            source_id=source_id,
            final_url=url,
            retrieved_at=datetime(2026, 12, 15, tzinfo=timezone.utc),
            content_sha256="a" * 64,
            content_type="text/html",
            content=b'<a href="/notice/recruitment-2026.pdf">Recruitment notice</a>',
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post(
        "/api/v1/notices/discover",
        json={
            "source_id": "upsc",
            "source_page_url": "https://www.upsc.gov.in/exam-notification/",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["candidate_count"] == 1
    assert payload["candidates"][0]["review_status"] == "candidate"
    assert payload["publication_status"] == "not_published"
    assert payload["review_required"] is True


def test_discovery_endpoint_rejects_pdf_as_discovery_page(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        return SimpleNamespace(content_type="application/pdf")

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post(
        "/api/v1/notices/discover",
        json={
            "source_id": "upsc",
            "source_page_url": "https://www.upsc.gov.in/exam-notification/",
        },
    )
    assert response.status_code == 415


def test_discovery_endpoint_maps_unknown_source_to_404(monkeypatch):
    def fake_fetch(source_id, url, *, sources):
        raise KeyError(source_id)

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post(
        "/api/v1/notices/discover",
        json={
            "source_id": "not-a-real-source",
            "source_page_url": "https://www.upsc.gov.in/exam-notification/",
        },
    )
    assert response.status_code == 404


def test_discovery_endpoint_maps_fetch_policy_failure_to_422(monkeypatch):
    from app.safe_fetch import SafeFetchError

    def fake_fetch(source_id, url, *, sources):
        raise SafeFetchError("URL host is outside this source's exact HTTPS allow-list.")

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post(
        "/api/v1/notices/discover",
        json={
            "source_id": "upsc",
            "source_page_url": "https://www.upsc.gov.in/exam-notification/",
        },
    )
    assert response.status_code == 422
    assert "allow-list" in response.json()["detail"]
