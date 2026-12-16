from datetime import date
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator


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
    category: str | None = Field(default=None, min_length=1, max_length=80)
    matric_percentage: float | None = Field(default=None, ge=0, le=100)
    intermediate_percentage: float | None = Field(default=None, ge=0, le=100)
    diploma_percentage: float | None = Field(default=None, ge=0, le=100)
    graduation_percentage: float | None = Field(default=None, ge=0, le=100)
    postgraduate_percentage: float | None = Field(default=None, ge=0, le=100)

    @field_validator("date_of_birth")
    @classmethod
    def date_of_birth_must_not_be_in_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("date_of_birth cannot be in the future")
        return value

    @field_validator("category", "domicile_state")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value


class JobCriteria(BaseModel):
    # Missing criteria stay unknown; do not silently assume a standard age.
    min_age: int | None = Field(default=None, ge=0, le=100)
    max_age: int | None = Field(default=None, ge=0, le=100)
    age_reference_date: date | None = None
    age_relaxation_years: dict[str, int] = Field(default_factory=dict)
    eligible_categories: list[str] = Field(default_factory=list)
    accepted_education: list[EducationLevel] = Field(default_factory=list)
    minimum_percentage: float | None = Field(default=None, ge=0, le=100)
    domicile_states: list[str] = Field(default_factory=list)
    # Criteria not yet represented by deterministic profile fields must block a positive match.
    unmodeled_requirements: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("age_relaxation_years", mode="before")
    @classmethod
    def validate_age_relaxations(cls, value: dict[str, int]) -> dict[str, int]:
        if not isinstance(value, dict):
            raise ValueError("age_relaxation_years must be an object")
        if any(type(years) is not int for years in value.values()):
            raise ValueError("age relaxation values must be integers, not booleans or coerced values")
        normalized: dict[str, int] = {}
        for category, years in value.items():
            key = category.strip()
            if not key:
                raise ValueError("age-relaxation category must not be blank")
            if years < 0 or years > 100:
                raise ValueError("age relaxation must be between 0 and 100 years")
            folded_key = key.casefold()
            if any(existing.casefold() == folded_key for existing in normalized):
                raise ValueError("duplicate age-relaxation category after case normalization")
            normalized[key] = years
        return normalized

    @field_validator("eligible_categories", "domicile_states", "unmodeled_requirements")
    @classmethod
    def normalize_lists(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("list values must not be blank")
        return normalized

    @model_validator(mode="after")
    def validate_age_range(self) -> "JobCriteria":
        if self.min_age is not None and self.max_age is not None and self.max_age < self.min_age:
            raise ValueError("max_age must be greater than or equal to min_age")
        return self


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

    @model_validator(mode="after")
    def validate_application_window(self) -> "JobRecord":
        if self.application_start and self.application_end and self.application_end < self.application_start:
            raise ValueError("application_end must be on or after application_start")
        return self


class EligibilityRequest(BaseModel):
    profile: ApplicantProfile
    job: JobRecord


class EligibilityResult(BaseModel):
    status: str
    reasons: list[str]
    warnings: list[str]
    age_on_reference_date: int | None = None
    reference_date: date | None = None
