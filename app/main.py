from fastapi import FastAPI, Query
from app.schemas import EligibilityRequest, EligibilityResult
from app.eligibility import check_eligibility
from app.notice_provenance import (
    NoticeProvenance,
    NoticeValidationReport,
    validate_notice_provenance,
)
from app.source_status import build_source_status_report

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
