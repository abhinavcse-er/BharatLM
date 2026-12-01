from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app.main import app
from app.notice_provenance import (
    REQUIRED_REVIEW_FIELDS,
    ExtractedNoticeFields,
    FieldReview,
    NoticeProvenance,
    validate_notice_provenance,
)


NOW = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)


def make_approved_notice(**overrides):
    fields = ExtractedNoticeFields(
        post_title="Junior Assistant",
        organization="Staff Selection Commission",
        vacancy_count=120,
        published_on=date(2026, 11, 30),
        application_start=date(2026, 12, 1),
        application_end=date(2026, 12, 31),
        application_fee_text="See official notification",
        age_reference_date=date(2026, 1, 1),
        min_age=18,
        max_age=27,
        age_relaxations={"OBC-NCL": 3},
        accepted_education=["Diploma"],
        minimum_percentage=60,
        domicile_states=["Bihar"],
        eligible_categories=["General", "OBC-NCL"],
        official_application_url="https://ssc.gov.in/apply",
    )
    reviews = {}
    for field_name in REQUIRED_REVIEW_FIELDS:
        value = getattr(fields, field_name)
        empty = value is None or value == "" or value == [] or value == {}
        reviews[field_name] = FieldReview(
            status="not_stated" if empty else "extracted",
            evidence=[{"page_number": 2, "excerpt_or_review_note": f"Reviewer checked {field_name}."}],
        )

    payload = {
        "notice_id": "ssc-2026-001",
        "notice_kind": "original",
        "source_id": "ssc",
        "source_page_url": "https://ssc.gov.in/",
        "document_url": "https://ssc.gov.in/notices/notice.pdf",
        "final_url": "https://ssc.gov.in/notices/notice.pdf",
        "retrieved_at": NOW - timedelta(hours=2),
        "last_checked_at": NOW - timedelta(hours=1),
        "content_type": "application/pdf",
        "document_size_bytes": 24000,
        "content_sha256": "a" * 64,
        "parser_version": "manual-review-1",
        "fields": fields,
        "field_reviews": reviews,
        "review_status": "approved",
        "reviewer_id": "reviewer-01",
        "reviewed_at": NOW - timedelta(minutes=30),
    }
    payload.update(overrides)
    return NoticeProvenance.model_validate(payload)


def test_fresh_fully_reviewed_notice_passes_provenance_gate():
    notice = make_approved_notice()
    report = validate_notice_provenance(notice, now=NOW)
    assert report.review_gate_passed is True
    assert report.freshness == "fresh"
    assert report.issues == []


def test_candidate_notice_is_never_publishable():
    notice = make_approved_notice(review_status="candidate", reviewer_id=None, reviewed_at=None)
    report = validate_notice_provenance(notice, now=NOW)
    assert report.review_gate_passed is False
    assert any("human approval" in issue.lower() for issue in report.issues)


def test_unlisted_redirect_destination_is_rejected():
    notice = make_approved_notice(final_url="https://evil.example/notice.pdf")
    report = validate_notice_provenance(notice, now=NOW)
    assert report.review_gate_passed is False
    assert any("final document URL" in issue for issue in report.issues)


def test_unlisted_source_page_is_rejected():
    notice = make_approved_notice(source_page_url="https://ssc.gov.in.evil.example/")
    report = validate_notice_provenance(notice, now=NOW)
    assert report.review_gate_passed is False
    assert any("source page URL" in issue for issue in report.issues)


def test_unknown_source_id_is_rejected():
    notice = make_approved_notice(source_id="not-registered")
    report = validate_notice_provenance(notice, now=NOW)
    assert report.review_gate_passed is False
    assert any("Unknown official source" in issue for issue in report.issues)


def test_old_source_check_is_stale_even_if_notice_was_once_approved():
    notice = make_approved_notice()
    report = validate_notice_provenance(notice, now=NOW + timedelta(days=8))
    assert report.review_gate_passed is False
    assert report.freshness == "stale"
    assert any("freshness limit" in issue for issue in report.issues)


def test_future_source_check_is_not_treated_as_fresh():
    notice = make_approved_notice()
    report = validate_notice_provenance(notice, now=NOW - timedelta(hours=2))
    assert report.review_gate_passed is False
    assert report.freshness == "unknown"
    assert any("future" in issue for issue in report.issues)


def test_approved_notice_requires_review_of_every_critical_field():
    notice = make_approved_notice()
    payload = notice.model_dump()
    payload["field_reviews"].pop("age_reference_date")
    with pytest.raises(ValidationError, match="age_reference_date"):
        NoticeProvenance.model_validate(payload)


def test_field_cannot_be_marked_not_stated_while_a_value_is_present():
    notice = make_approved_notice()
    payload = notice.model_dump()
    payload["field_reviews"]["application_end"] = {
        "status": "not_stated",
        "evidence": [{"page_number": 4, "excerpt_or_review_note": "Reviewed date section."}],
    }
    with pytest.raises(ValidationError, match="application_end has a value"):
        NoticeProvenance.model_validate(payload)


def test_approved_notice_needs_evidence_for_each_field():
    notice = make_approved_notice()
    payload = notice.model_dump()
    payload["field_reviews"]["min_age"]["evidence"] = []
    with pytest.raises(ValidationError):
        NoticeProvenance.model_validate(payload)


def test_approved_notice_requires_measured_document_size_and_hash():
    payload = make_approved_notice().model_dump()
    payload["content_sha256"] = None
    with pytest.raises(ValidationError, match="content_sha256"):
        NoticeProvenance.model_validate(payload)


def test_invalid_document_hash_is_rejected():
    notice = make_approved_notice()
    payload = notice.model_dump()
    payload["content_sha256"] = "not-a-sha256"
    with pytest.raises(ValidationError):
        NoticeProvenance.model_validate(payload)


def test_corrigendum_must_reference_the_notice_it_changes():
    notice = make_approved_notice()
    payload = notice.model_dump()
    payload["notice_kind"] = "corrigendum"
    with pytest.raises(ValidationError, match="related_notice_id"):
        NoticeProvenance.model_validate(payload)


def test_application_window_and_age_range_must_be_ordered():
    with pytest.raises(ValidationError, match="application_end"):
        ExtractedNoticeFields(
            post_title="Assistant",
            organization="Board",
            application_start=date(2026, 12, 10),
            application_end=date(2026, 12, 1),
        )
    with pytest.raises(ValidationError, match="max_age"):
        ExtractedNoticeFields(
            post_title="Assistant",
            organization="Board",
            min_age=30,
            max_age=25,
        )


def test_naive_timestamps_are_rejected():
    payload = make_approved_notice().model_dump()
    payload["retrieved_at"] = datetime(2026, 12, 1, 20, 0)
    with pytest.raises(ValidationError, match="timezone"):
        NoticeProvenance.model_validate(payload)


def test_upsc_law_officer_candidate_fixture_stays_unapproved_and_flags_unmodeled_rules():
    fixture = (
        Path(__file__).resolve().parents[1]
        / "data"
        / "evaluation"
        / "candidates"
        / "upsc_advt_12_2026_law_officer.json"
    )
    notice = NoticeProvenance.model_validate(json.loads(fixture.read_text(encoding="utf-8")))
    report = validate_notice_provenance(
        notice,
        now=datetime.fromisoformat("2026-12-02T00:45:13+05:30"),
    )
    assert notice.review_status == "candidate"
    assert notice.fields.unmodeled_requirements
    assert any("Law degree" in requirement for requirement in notice.fields.unmodeled_requirements)
    assert report.freshness == "fresh"
    assert report.review_gate_passed is False
    assert any("human approval" in issue.lower() for issue in report.issues)
    assert any("SHA-256" in issue for issue in report.issues)


def test_validation_endpoint_is_read_only_and_reports_candidate_state():
    candidate = make_approved_notice(review_status="candidate", reviewer_id=None, reviewed_at=None)
    client = TestClient(app)
    response = client.post(
        "/api/v1/notices/provenance/check",
        json=candidate.model_dump(mode="json"),
    )
    assert response.status_code == 200
    assert response.json()["review_gate_passed"] is False
    assert "human approval" in " ".join(response.json()["issues"]).lower()
