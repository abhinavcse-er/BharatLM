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


def _store_approved_original(client, payload, notice_id):
    from datetime import datetime, timedelta, timezone
    from app.review_store import create_candidate, set_review

    now = datetime.now(timezone.utc)
    payload = dict(payload)
    payload.update({
        "notice_id": notice_id,
        "notice_kind": "original",
        "related_notice_id": None,
        "retrieved_at": (now - timedelta(minutes=2)).isoformat(),
        "last_checked_at": (now - timedelta(minutes=1)).isoformat(),
        "document_size_bytes": 1024,
        "content_sha256": "b" * 64,
        "review_status": "candidate",
        "reviewer_id": None,
        "reviewed_at": None,
    })
    create_candidate(payload, "reviewer-test-01")
    approved = dict(payload)
    approved.update({
        "review_status": "approved",
        "reviewer_id": "reviewer-test-01",
        "reviewed_at": now.isoformat(),
    })
    set_review(
        notice_id, approved, expected_status="candidate",
        new_status="approved", actor="reviewer-test-01",
    )
    return approved


def test_pending_corrigendum_suppresses_previously_approved_original(monkeypatch, tmp_path):
    from app.review_store import create_candidate

    with _client(monkeypatch, tmp_path) as client:
        source = json.loads(FIXTURE.read_text(encoding="utf-8"))
        original = _store_approved_original(client, source, "upsc-original-fresh")
        update = dict(original)
        update.update({
            "notice_id": "upsc-corrigendum-pending",
            "notice_kind": "corrigendum",
            "related_notice_id": "upsc-original-fresh",
            "review_status": "candidate",
            "reviewer_id": None,
            "reviewed_at": None,
        })
        create_candidate(update, "reviewer-test-01")

        response = client.get("/api/v1/jobs")
        assert response.status_code == 200
        assert response.json() == {"count": 0, "jobs": []}


def test_stale_approved_notice_is_not_published(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone
    from app.review_store import create_candidate, set_review

    with _client(monkeypatch, tmp_path) as client:
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        now = datetime.now(timezone.utc)
        payload.update({
            "notice_id": "upsc-original-stale",
            "retrieved_at": (now - timedelta(days=20)).isoformat(),
            "last_checked_at": (now - timedelta(days=20)).isoformat(),
            "document_size_bytes": 1024,
            "content_sha256": "c" * 64,
        })
        create_candidate(payload, "reviewer-test-01")
        approved = dict(payload)
        approved.update({
            "review_status": "approved",
            "reviewer_id": "reviewer-test-01",
            "reviewed_at": (now - timedelta(days=19)).isoformat(),
        })
        set_review(
            payload["notice_id"], approved, expected_status="candidate",
            new_status="approved", actor="reviewer-test-01",
        )

        response = client.get("/api/v1/jobs")
        assert response.status_code == 200
        assert response.json() == {"count": 0, "jobs": []}
