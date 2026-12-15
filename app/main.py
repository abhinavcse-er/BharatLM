from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, HttpUrl
from app.schemas import EligibilityRequest, EligibilityResult
from app.eligibility import check_eligibility
from app.notice_provenance import (
    NoticeProvenance,
    NoticeValidationReport,
    validate_notice_provenance,
)
from app.source_status import build_source_status_report
from app.notice_discovery import discover_notice_links, NoticeDiscoveryError
from app.safe_fetch import fetch_official_document, SafeFetchError
from app.source_registry import load_source_registry

app = FastAPI(
    title="BharatLM API",
    description="Government vacancy discovery and transparent eligibility screening.",
    version="0.1.0",
)

# Intentionally empty until records can be sourced and verified from official notices.
JOBS: list[dict] = []


@app.get("/health")
def health():
    return {"ok": True, "service": "bharatlm-api", "version": "0.1.0"}


@app.get("/api/v1/jobs")
def list_jobs():
    return {"count": len(JOBS), "jobs": JOBS}


@app.get("/api/v1/sources")
def list_source_status(max_age_days: int = Query(default=30, ge=1, le=365)):
    """List curated source entry points and the age of their last human verification.

    A fresh registry review is not proof that a portal is currently reachable or
    that a vacancy exists. This endpoint performs no network requests.
    """
    return build_source_status_report(max_age_days=max_age_days)


class NoticeDiscoveryRequest(BaseModel):
    source_id: str
    source_page_url: HttpUrl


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


@app.post("/api/v1/eligibility/check", response_model=EligibilityResult)
def eligibility_check(payload: EligibilityRequest):
    return check_eligibility(payload.profile, payload.job)


@app.post(
    "/api/v1/notices/provenance/check",
    response_model=NoticeValidationReport,
)
def notice_provenance_check(payload: NoticeProvenance):
    """Validate provenance and review completeness without saving or publishing."""
    return validate_notice_provenance(payload)
