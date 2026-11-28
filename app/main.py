from fastapi import FastAPI
from app.schemas import EligibilityRequest, EligibilityResult
from app.eligibility import check_eligibility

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
