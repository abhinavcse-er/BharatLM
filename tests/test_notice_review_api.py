import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "evaluation"
    / "candidates"
    / "upsc_advt_12_2026_law_officer.json"
)


def _client(monkeypatch, tmp_path):
    monkeypatch.setenv("BHARATLM_DATABASE_PATH", str(tmp_path / "review.sqlite3"))
    monkeypatch.setenv("BHARATLM_ADMIN_TOKEN", "test-secret-token")
    return TestClient(app)


def _headers():
    return {
        "Authorization": "Bearer test-secret-token",
        "X-Reviewer-ID": "reviewer-test-01",
    }


def test_admin_routes_require_a_configured_valid_token(monkeypatch, tmp_path):
    monkeypatch.setenv("BHARATLM_DATABASE_PATH", str(tmp_path / "review.sqlite3"))
    monkeypatch.delenv("BHARATLM_ADMIN_TOKEN", raising=False)
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/admin/notices",
            headers={"X-Reviewer-ID": "reviewer-test-01"},
        )
    assert response.status_code == 503


def test_candidate_persists_and_rejection_is_audited(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        response = client.post("/api/v1/admin/notices", json=payload, headers=_headers())
        assert response.status_code == 201
        assert response.json()["status"] == "candidate"

        public = client.get("/api/v1/jobs")
        assert public.status_code == 200
        assert public.json() == {"count": 0, "jobs": []}

        decision = client.post(
            f"/api/v1/admin/notices/{payload['notice_id']}/review",
            json={"decision": "rejected", "note": "Needs fresh source retrieval."},
            headers=_headers(),
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "rejected"
        assert decision.json()["notice"]["reviewer_id"] == "reviewer-test-01"

        audit = client.get(
            f"/api/v1/admin/notices/{payload['notice_id']}/audit",
            headers=_headers(),
        )
        assert audit.status_code == 200
        events = audit.json()["events"]
        assert [event["action"] for event in events] == ["candidate_created", "review_decision"]
        assert events[-1]["actor"] == "reviewer-test-01"
        assert events[-1]["from_status"] == "candidate"
        assert events[-1]["to_status"] == "rejected"


def test_stale_candidate_cannot_be_approved(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        # Supply valid integrity metadata so the approval attempt reaches the freshness gate.
        payload["document_size_bytes"] = 1024
        payload["content_sha256"] = "a" * 64
        created = client.post("/api/v1/admin/notices", json=payload, headers=_headers())
        assert created.status_code == 201

        response = client.post(
            f"/api/v1/admin/notices/{payload['notice_id']}/review",
            json={"decision": "approved"},
            headers=_headers(),
        )
        assert response.status_code == 422
        assert "freshness limit" in " ".join(response.json()["detail"]["issues"]).lower()

        public = client.get("/api/v1/jobs")
        assert public.json() == {"count": 0, "jobs": []}


def test_wrong_admin_token_is_rejected(monkeypatch, tmp_path):
    with _client(monkeypatch, tmp_path) as client:
        response = client.get(
            "/api/v1/admin/notices",
            headers={
                "Authorization": "Bearer wrong-token",
                "X-Reviewer-ID": "reviewer-test-01",
            },
        )
        assert response.status_code == 401
