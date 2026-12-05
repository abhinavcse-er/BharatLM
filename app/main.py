from fastapi import FastAPI
from app.schemas import EligibilityRequest, EligibilityResult
from app.eligibility import check_eligibility
from app.notice_provenance import (
    NoticeProvenance,
    NoticeValidationReport,
    validate_notice_provenance,
)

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
