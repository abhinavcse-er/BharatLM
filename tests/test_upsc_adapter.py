from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.upsc_adapter import get_upsc_discovery_page


@pytest.mark.parametrize(
    ("page_type", "expected_url"),
    [
        ("examinations", "https://www.upsc.gov.in/exam-notification/"),
        ("recruitment_tests", "https://www.upsc.gov.in/recruitment-tests/notice/"),
    ],
)
def test_upsc_adapter_uses_only_fixed_official_entry_points(page_type, expected_url):
    page = get_upsc_discovery_page(page_type)
    assert page.url == expected_url
    assert page.page_type == page_type


def test_upsc_adapter_rejects_unknown_page_type():
    with pytest.raises(ValueError, match="Unsupported UPSC"):
        get_upsc_discovery_page("arbitrary")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("page_type", "expected_path"),
    [
        ("examinations", "/exam-notification/"),
        ("recruitment_tests", "/recruitment-tests/notice/"),
    ],
)
def test_upsc_discovery_endpoint_returns_candidates_without_publishing(
    monkeypatch, page_type, expected_path
):
    def fake_fetch(source_id, url, *, sources):
        assert source_id == "upsc"
        assert url == f"https://www.upsc.gov.in{expected_path}"
        return SimpleNamespace(
            source_id=source_id,
            final_url=url,
            retrieved_at=datetime(2026, 12, 16, tzinfo=timezone.utc),
            content_sha256="b" * 64,
            content_type="text/html",
            content=b'<a href="/uploads/2026/12/notice-2026.pdf">Examination Notice 2026</a>',
        )

    monkeypatch.setattr("app.main.fetch_official_document", fake_fetch)
    response = TestClient(app).post(
        "/api/v1/sources/upsc/discover",
        json={"page_type": page_type},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_id"] == "upsc"
    assert payload["page_type"] == page_type
    assert payload["candidate_count"] == 1
    assert payload["candidates"][0]["document_url"].endswith("/notice-2026.pdf")
    assert payload["publication_status"] == "not_published"
    assert payload["review_required"] is True


def test_upsc_discovery_endpoint_does_not_accept_arbitrary_urls():
    response = TestClient(app).post(
        "/api/v1/sources/upsc/discover",
        json={
            "page_type": "examinations",
            "source_page_url": "https://attacker.example/fake",
        },
    )
    assert response.status_code == 422


def test_upsc_discovery_endpoint_rejects_unknown_page_type():
    response = TestClient(app).post(
        "/api/v1/sources/upsc/discover",
        json={"page_type": "third_party"},
    )
    assert response.status_code == 422
