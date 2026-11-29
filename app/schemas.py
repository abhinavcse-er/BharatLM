from datetime import date
from enum import Enum
from pydantic import BaseModel, Field, HttpUrl


class EducationLevel(str, Enum):
    matric = "matric"
    intermediate = "intermediate"
    diploma = "diploma"
    graduate = "graduate"
    postgraduate = "postgraduate"


class ApplicantProfile(BaseModel):
    """Minimal profile fields for rule-based matching; avoid storing documents."""
    date_of_birth: date
    education: EducationLevel
    domicile_state: str | None = None
    category: str = "General"
    diploma_percentage: float | None = Field(default=None, ge=0, le=100)
    graduation_percentage: float | None = Field(default=None, ge=0, le=100)


class JobCriteria(BaseModel):
    min_age: int = Field(default=18, ge=0, le=100)
    max_age: int | None = Field(default=None, ge=0, le=100)
    age_reference_date: date | None = None
    age_relaxation_years: dict[str, int] = Field(default_factory=dict)
    accepted_education: list[EducationLevel] = Field(default_factory=list)
    minimum_percentage: float | None = Field(default=None, ge=0, le=100)
    domicile_states: list[str] = Field(default_factory=list)


class JobRecord(BaseModel):
    id: str
    title: str
    organization: str
    source_url: HttpUrl
    notification_url: HttpUrl | None = None
    published_on: date | None = None
    application_start: date | None = None
    application_end: date | None = None
    criteria: JobCriteria
    verified_official_source: bool = False
    source_name: str


class EligibilityRequest(BaseModel):
    profile: ApplicantProfile
    job: JobRecord


class EligibilityResult(BaseModel):
    status: str
    reasons: list[str]
    warnings: list[str]
    age_on_reference_date: int
    reference_date: date
