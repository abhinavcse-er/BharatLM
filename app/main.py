from __future__ import annotations

import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, HttpUrl

from app.eligibility import check_eligibility
from app.notice_discovery import discover_notice_links, NoticeDiscoveryError
from app.notice_provenance import (
    NoticeProvenance,
    NoticeValidationReport,
    validate_notice_provenance,
)
from app.review_store import (
    create_candidate,
    get_notice,
    list_audit_events,
    list_notices,
    set_review,
)
from app.safe_fetch import fetch_official_document, SafeFetchError
from app.schemas import EligibilityRequest, EligibilityResult
from app.source_registry import load_source_registry
from app.source_status import build_source_status_report
from app.upsc_adapter import get_upsc_discovery_page
from app.bpsc_adapter import get_bpsc_discovery_page
from app.ssc_adapter import get_ssc_discovery_page

@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize persistent review storage using FastAPI's lifespan API."""
    from app.review_store import initialize_database

    initialize_database()
    yield


app = FastAPI(
    title="BharatLM API",
    description="Government vacancy discovery, evidence-backed human review and transparent eligibility screening.",
    version="0.2.0",
    lifespan=lifespan,
)
bearer = HTTPBearer(auto_error=False)


class NoticeDiscoveryRequest(BaseModel):
    source_id: str
    source_page_url: HttpUrl


class UPSCDiscoveryRequest(BaseModel):
    page_type: Literal["examinations", "recruitment_tests"]


class ReviewDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    reviewer_id: str = Header(alias="X-Reviewer-ID", min_length=1, max_length=80),
) -> str:
    """Fail closed unless a server-side admin bearer token is configured."""
    expected = os.getenv("BHARATLM_ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=503, detail="Admin review is not configured on this server.")
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Admin bearer token required.")
    if not hmac.compare_digest(credentials.credentials, expected):
        raise HTTPException(status_code=401, detail="Invalid admin bearer token.")
    normalized_reviewer = reviewer_id.strip()
    if not normalized_reviewer or not re.fullmatch(r"[A-Za-z0-9._@-]{1,80}", normalized_reviewer):
        raise HTTPException(status_code=422, detail="X-Reviewer-ID must contain 1-80 safe identifier characters.")
    return normalized_reviewer


@app.get("/health")
def health():
    return {"ok": True, "service": "bharatlm-api", "version": "0.2.0"}


@app.get("/api/v1/jobs")
def list_jobs():
    """Return approved original recruitment notices with no unresolved update chain."""
    # Any non-rejected update, including a candidate awaiting human review,
    # suppresses its parent. Otherwise an old approved notice could remain
    # visible while a possible corrigendum/cancellation is unresolved.
    all_records = list_notices()
    updated_notice_ids = {
        record["notice"].get("related_notice_id")
        for record in all_records
        if record["status"] != "rejected" and record["notice"].get("related_notice_id")
    }
    jobs = []
    for record in all_records:
        if record["status"] != "approved":
            continue
        notice = record["notice"]
        freshness = validate_notice_provenance(NoticeProvenance.model_validate(notice))
        if not freshness.review_gate_passed:
            continue
        # Do not publish corrigenda, cancellations, postponements, results or admit cards
        # as fresh vacancies. Hide the original until its update chain is handled.
        if notice.get("notice_kind") != "original" or notice["notice_id"] in updated_notice_ids:
            continue
        fields = notice["fields"]
        jobs.append(
            {
                "id": notice["notice_id"],
                "title": fields["post_title"],
                "organization": fields["organization"],
                "source_url": notice["document_url"],
                "notification_url": notice["document_url"],
                "source_name": notice["source_id"],
                "published_on": fields.get("published_on"),
                "application_start": fields.get("application_start"),
                "application_end": fields.get("application_end"),
                "retrieved_at": notice["retrieved_at"],
                "last_checked_at": notice["last_checked_at"],
                "notice_sha256": notice["content_sha256"],
                "verified_official_source": True,
                "review_status": "approved",
            }
        )
    return {"count": len(jobs), "jobs": jobs}


@app.get("/api/v1/sources")
def list_source_status(max_age_days: int = Query(default=30, ge=1, le=365)):
    """List curated source entry points and the age of their last human verification."""
    return build_source_status_report(max_age_days=max_age_days)


@app.post("/api/v1/notices/discover")
def discover_notices(payload: NoticeDiscoveryRequest):
    """Fetch one allow-listed official HTML page and return unapproved link candidates."""
    sources = load_source_registry()
    try:
        document = fetch_official_document(
            payload.source_id,
            str(payload.source_page_url),
            sources=sources,
        )
        if document.content_type not in {"text/html", "application/xhtml+xml"}:
            raise HTTPException(status_code=415, detail="Discovery page must be HTML.")
        candidates = discover_notice_links(
            source_id=payload.source_id,
            source_page_url=str(payload.source_page_url),
            html=document.content,
            sources=sources,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown official source ID.") from exc
    except (SafeFetchError, NoticeDiscoveryError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "source_id": document.source_id,
        "source_page_url": document.final_url,
        "retrieved_at": document.retrieved_at,
        "page_sha256": document.content_sha256,
        "candidate_count": len(candidates),
        "candidates": [candidate.__dict__ for candidate in candidates],
        "publication_status": "not_published",
        "review_required": True,
    }


@app.post("/api/v1/sources/upsc/discover")
def discover_upsc_notices(payload: UPSCDiscoveryRequest):
    """Discover candidate document links from one fixed official UPSC listing page."""
    sources = load_source_registry()
    try:
        page = get_upsc_discovery_page(payload.page_type, sources=sources)
        document = fetch_official_document("upsc", page.url, sources=sources)
        if document.content_type not in {"text/html", "application/xhtml+xml"}:
            raise HTTPException(status_code=415, detail="UPSC discovery page must be HTML.")
        candidates = discover_notice_links(
            source_id="upsc",
            source_page_url=page.url,
            html=document.content,
            sources=sources,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="UPSC source is missing from the registry.") from exc
    except (SafeFetchError, NoticeDiscoveryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "source_id": "upsc",
        "page_type": page.page_type,
        "page_label": page.label,
        "source_page_url": document.final_url,
        "retrieved_at": document.retrieved_at,
        "page_sha256": document.content_sha256,
        "candidate_count": len(candidates),
        "candidates": [candidate.__dict__ for candidate in candidates],
        "publication_status": "not_published",
        "review_required": True,
        "next_step": "Submit a primary notice with page-level evidence through the authenticated review workflow.",
    }


@app.post("/api/v1/sources/bpsc/discover")
def discover_bpsc_notices():
    """Discover candidate document links from the fixed official BPSC listing page."""
    sources = load_source_registry()
    try:
        page = get_bpsc_discovery_page(sources=sources)
        document = fetch_official_document("bpsc", page.url, sources=sources)
        if document.content_type not in {"text/html", "application/xhtml+xml"}:
            raise HTTPException(status_code=415, detail="BPSC discovery page must be HTML.")
        candidates = discover_notice_links(
            source_id="bpsc",
            source_page_url=page.url,
            html=document.content,
            sources=sources,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="BPSC source is missing from the registry.") from exc
    except (SafeFetchError, NoticeDiscoveryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "source_id": "bpsc",
        "page_label": page.label,
        "source_page_url": document.final_url,
        "retrieved_at": document.retrieved_at,
        "page_sha256": document.content_sha256,
        "candidate_count": len(candidates),
        "candidates": [candidate.__dict__ for candidate in candidates],
        "publication_status": "not_published",
        "review_required": True,
        "next_step": "Submit a primary notice with page-level evidence through the authenticated review workflow.",
    }


@app.post("/api/v1/sources/ssc/discover")
def discover_ssc_notices():
    """Discover candidate document links from the fixed official SSC notice board."""
    sources = load_source_registry()
    try:
        page = get_ssc_discovery_page(sources=sources)
        document = fetch_official_document("ssc", page.url, sources=sources)
        if document.content_type not in {"text/html", "application/xhtml+xml"}:
            raise HTTPException(status_code=415, detail="SSC notice board must be HTML.")
        candidates = discover_notice_links(
            source_id="ssc",
            source_page_url=page.url,
            html=document.content,
            sources=sources,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="SSC source is missing from the registry.") from exc
    except (SafeFetchError, NoticeDiscoveryError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "source_id": "ssc",
        "page_label": page.label,
        "source_page_url": document.final_url,
        "retrieved_at": document.retrieved_at,
        "page_sha256": document.content_sha256,
        "candidate_count": len(candidates),
        "candidates": [candidate.__dict__ for candidate in candidates],
        "publication_status": "not_published",
        "review_required": True,
        "next_step": "Submit a primary notice with page-level evidence through the authenticated review workflow.",
    }


@app.post("/api/v1/notices/provenance/check", response_model=NoticeValidationReport)
def notice_provenance_check(payload: NoticeProvenance):
    """Validate evidence and freshness without saving or publishing."""
    return validate_notice_provenance(payload)


@app.post("/api/v1/admin/notices", status_code=201)
def submit_notice_candidate(
    payload: NoticeProvenance,
    reviewer_id: str = Depends(require_admin),
):
    """Persist a candidate snapshot. Submission never approves or publishes it."""
    if payload.review_status != "candidate":
        raise HTTPException(status_code=422, detail="New notices must enter as candidate.")
    try:
        return create_candidate(payload.model_dump(mode="json"), reviewer_id)
    except Exception as exc:
        # Duplicate IDs are a conflict; do not overwrite an existing audit history.
        from sqlite3 import IntegrityError

        if isinstance(exc, IntegrityError):
            raise HTTPException(status_code=409, detail="A notice with this notice_id already exists.") from exc
        raise


@app.get("/api/v1/admin/notices")
def admin_list_notices(
    status: Literal["candidate", "approved", "rejected"] | None = None,
    reviewer_id: str = Depends(require_admin),
):
    return {"count": len(list_notices(status)), "notices": list_notices(status)}


@app.get("/api/v1/admin/notices/{notice_id}/audit")
def notice_audit(
    notice_id: str,
    reviewer_id: str = Depends(require_admin),
):
    if get_notice(notice_id) is None:
        raise HTTPException(status_code=404, detail="Notice not found.")
    return {"notice_id": notice_id, "events": list_audit_events(notice_id)}


@app.post("/api/v1/admin/notices/{notice_id}/review")
def review_notice(
    notice_id: str,
    decision: ReviewDecision,
    reviewer_id: str = Depends(require_admin),
):
    """Approve only if the full evidence and freshness gate passes; otherwise reject."""
    stored = get_notice(notice_id)
    if stored is None:
        raise HTTPException(status_code=404, detail="Notice not found.")
    if stored["status"] != "candidate":
        raise HTTPException(status_code=409, detail="Only candidate notices can be reviewed.")

    payload = dict(stored["notice"])
    now = datetime.now(timezone.utc)
    payload["review_status"] = decision.decision
    payload["reviewer_id"] = reviewer_id
    payload["reviewed_at"] = now.isoformat()
    try:
        notice = NoticeProvenance.model_validate(payload)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Invalid reviewed notice: {exc}") from exc

    if decision.decision == "approved":
        report = validate_notice_provenance(notice, now=now)
        if not report.review_gate_passed:
            raise HTTPException(
                status_code=422,
                detail={"message": "Notice did not pass the publication gate.", "issues": report.issues},
            )

    try:
        updated = set_review(
            notice_id,
            notice.model_dump(mode="json"),
            expected_status="candidate",
            new_status=decision.decision,
            actor=reviewer_id,
            note=decision.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Notice not found.")
    return updated


@app.post("/api/v1/eligibility/check", response_model=EligibilityResult)
def eligibility_check(payload: EligibilityRequest):
    return check_eligibility(payload.profile, payload.job)
