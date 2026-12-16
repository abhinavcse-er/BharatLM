from app.review_store import (
    create_candidate,
    get_notice,
    list_audit_events,
    list_notices,
    set_review,
)


def test_sqlite_store_persists_records_and_append_only_audit(monkeypatch, tmp_path):
    monkeypatch.setenv("BHARATLM_DATABASE_PATH", str(tmp_path / "store.sqlite3"))
    payload = {"notice_id": "test-notice-001", "review_status": "candidate"}
    created = create_candidate(payload, "reviewer-a")
    assert created["status"] == "candidate"
    assert get_notice("test-notice-001")["notice"] == payload

    updated = set_review(
        "test-notice-001",
        {"notice_id": "test-notice-001", "review_status": "rejected"},
        expected_status="candidate",
        new_status="rejected",
        actor="reviewer-a",
        note="Not an official source.",
    )
    assert updated["status"] == "rejected"
    assert list_notices("candidate") == []
    events = list_audit_events("test-notice-001")
    assert len(events) == 2
    assert events[1]["from_status"] == "candidate"
    assert events[1]["to_status"] == "rejected"
    assert events[1]["note"] == "Not an official source."


def test_review_transition_rejects_stale_expected_status(monkeypatch, tmp_path):
    monkeypatch.setenv("BHARATLM_DATABASE_PATH", str(tmp_path / "store.sqlite3"))
    create_candidate({"notice_id": "test-notice-002"}, "reviewer-a")
    try:
        set_review(
            "test-notice-002",
            {"notice_id": "test-notice-002"},
            expected_status="approved",
            new_status="rejected",
            actor="reviewer-a",
        )
    except ValueError as exc:
        assert "status changed" in str(exc)
    else:
        raise AssertionError("Expected optimistic status check to reject the transition.")
