"""Evidence-backed notice review and freshness gate.

This module validates metadata supplied by a human-reviewed ingestion process.
It does not download documents, parse PDFs, authenticate reviewers, or publish jobs.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from app.source_registry import OfficialSource, get_source, is_allowed_document_url


REQUIRED_REVIEW_FIELDS = (
    "post_title",
    "organization",
    "vacancy_count",
    "published_on",
    "application_start",
    "application_end",
    "application_fee_text",
    "age_reference_date",
    "min_age",
    "max_age",
    "age_relaxations",
    "accepted_education",
    "minimum_percentage",
    "domicile_states",
    "eligible_categories",
    "official_application_url",
    "unmodeled_requirements",
)


class EvidenceReference(BaseModel):
    """A short, page-addressable reference into the retained source document."""

    page_number: int = Field(ge=1, le=5000)
    excerpt_or_review_note: str = Field(min_length=1, max_length=500)

    @field_validator("excerpt_or_review_note")
    @classmethod
    def excerpt_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("evidence excerpt or review note must not be blank")
        return value


class FieldReview(BaseModel):
    """Human disposition for one extracted field, including explicit absence."""

    status: Literal["extracted", "not_stated", "not_applicable"]
    evidence: list[EvidenceReference] = Field(min_length=1, max_length=8)


class ExtractedNoticeFields(BaseModel):
    """Normalized recruitment-notice fields; unknown values remain null/empty."""

    post_title: str = Field(min_length=1, max_length=200)
    organization: str = Field(min_length=1, max_length=200)
    vacancy_count: int | None = Field(default=None, ge=0, le=1_000_000)
    published_on: date | None = None
    application_start: date | None = None
    application_end: date | None = None
    application_fee_text: str | None = Field(default=None, max_length=500)
    age_reference_date: date | None = None
    min_age: int | None = Field(default=None, ge=0, le=100)
    max_age: int | None = Field(default=None, ge=0, le=100)
    age_relaxations: dict[str, int] = Field(default_factory=dict)
    accepted_education: list[str] = Field(default_factory=list)
    minimum_percentage: float | None = Field(default=None, ge=0, le=100)
    domicile_states: list[str] = Field(default_factory=list)
    eligible_categories: list[str] = Field(default_factory=list)
    official_application_url: HttpUrl | None = None
    unmodeled_requirements: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("age_relaxations")
    @classmethod
    def validate_relaxations(cls, value: dict[str, int]) -> dict[str, int]:
        normalized: dict[str, int] = {}
        seen: set[str] = set()
        for category, years in value.items():
            key = category.strip()
            folded = key.casefold()
            if not key:
                raise ValueError("age-relaxation category must not be blank")
            if folded in seen:
                raise ValueError("age-relaxation categories must be unique ignoring case")
            if years < 0 or years > 100:
                raise ValueError("age relaxation must be between 0 and 100 years")
            seen.add(folded)
            normalized[key] = years
        return normalized

    @field_validator("accepted_education", "domicile_states", "eligible_categories", "unmodeled_requirements")
    @classmethod
    def normalize_nonblank_lists(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("list entries must not be blank")
        return normalized

    @field_validator("post_title", "organization")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value must not be blank")
        return value

    @model_validator(mode="after")
    def validate_date_and_age_ranges(self) -> "ExtractedNoticeFields":
        if (
            self.application_start is not None
            and self.application_end is not None
            and self.application_end < self.application_start
        ):
            raise ValueError("application_end must not be before application_start")
        if (
            self.min_age is not None
            and self.max_age is not None
            and self.max_age < self.min_age
        ):
            raise ValueError("max_age must be greater than or equal to min_age")
        return self


class NoticeProvenance(BaseModel):
    """A document snapshot plus field-level human-review evidence.

    reviewer_id is an audit label only. It is not authentication or authorization.
    """

    notice_id: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]+$")
    notice_kind: Literal[
        "original", "corrigendum", "cancellation", "postponement", "admit_card", "result"
    ] = "original"
    related_notice_id: str | None = Field(default=None, min_length=3, max_length=80)
    source_id: str = Field(min_length=1, max_length=80)
    source_page_url: HttpUrl
    document_url: HttpUrl
    final_url: HttpUrl
    retrieved_at: datetime
    last_checked_at: datetime
    content_type: Literal["application/pdf", "text/html", "application/xhtml+xml"]
    document_size_bytes: int | None = Field(default=None, gt=0, le=10_485_760)
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    parser_version: str = Field(min_length=1, max_length=80)
    fields: ExtractedNoticeFields
    field_reviews: dict[str, FieldReview] = Field(default_factory=dict)
    review_status: Literal["candidate", "approved", "rejected"] = "candidate"
    reviewer_id: str | None = Field(default=None, min_length=1, max_length=80)
    reviewed_at: datetime | None = None

    @field_validator("retrieved_at", "last_checked_at", "reviewed_at")
    @classmethod
    def timestamps_must_be_timezone_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.utcoffset() is None:
            raise ValueError("timestamps must include a timezone")
        return value

    @field_validator("reviewer_id")
    @classmethod
    def normalize_reviewer_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("reviewer_id must not be blank")
        return value

    @model_validator(mode="after")
    def validate_review_state(self) -> "NoticeProvenance":
        if self.last_checked_at < self.retrieved_at:
            raise ValueError("last_checked_at must not be before retrieved_at")
        if self.notice_kind != "original" and not self.related_notice_id:
            raise ValueError("non-original notices must reference related_notice_id")
        if self.related_notice_id == self.notice_id:
            raise ValueError("a notice cannot reference itself as related_notice_id")

        unknown_fields = set(self.field_reviews) - set(REQUIRED_REVIEW_FIELDS)
        if unknown_fields:
            raise ValueError(f"unknown field review keys: {', '.join(sorted(unknown_fields))}")

        for field_name, review in self.field_reviews.items():
            value = getattr(self.fields, field_name)
            empty = value is None or value == "" or value == [] or value == {}
            if review.status == "extracted" and empty:
                raise ValueError(f"{field_name} is marked extracted but has no normalized value")
            if review.status != "extracted" and not empty:
                raise ValueError(f"{field_name} has a value but is marked {review.status}")

        if self.review_status == "approved":
            missing = set(REQUIRED_REVIEW_FIELDS) - set(self.field_reviews)
            if missing:
                raise ValueError(
                    "approved notices require a review disposition and evidence for: "
                    + ", ".join(sorted(missing))
                )
            if self.reviewer_id is None or self.reviewed_at is None:
                raise ValueError("approved notices require reviewer_id and reviewed_at")
            if self.document_size_bytes is None or self.content_sha256 is None:
                raise ValueError("approved notices require measured document_size_bytes and content_sha256")
            if self.reviewed_at < self.last_checked_at:
                raise ValueError("approved notices must be reviewed after the latest source check")
            for required_text in ("post_title", "organization"):
                if self.field_reviews[required_text].status != "extracted":
                    raise ValueError(f"{required_text} must be marked extracted before approval")
        return self


class NoticeValidationReport(BaseModel):
    review_gate_passed: bool
    freshness: Literal["fresh", "stale", "unknown"]
    checked_at: datetime
    age_seconds: int | None = None
    issues: list[str]


def _urls_allowed(
    notice: NoticeProvenance,
    sources: tuple[OfficialSource, ...],
) -> list[str]:
    issues: list[str] = []
    try:
        get_source(notice.source_id, sources)
    except KeyError:
        return [f"Unknown official source id: {notice.source_id}"]

    for label, url in (
        ("source page", notice.source_page_url),
        ("original document", notice.document_url),
        ("final document", notice.final_url),
    ):
        if not is_allowed_document_url(notice.source_id, str(url), sources):
            issues.append(f"{label} URL is outside the exact HTTPS host allow-list.")
    return issues


def validate_notice_provenance(
    notice: NoticeProvenance,
    *,
    now: datetime | None = None,
    max_age: timedelta = timedelta(days=7),
    sources: tuple[OfficialSource, ...] | None = None,
) -> NoticeValidationReport:
    """Return a provenance-gate result; never writes or publishes a job."""
    checked_at = now or datetime.now(timezone.utc)
    if checked_at.utcoffset() is None:
        raise ValueError("now must include a timezone")
    if max_age <= timedelta(0):
        raise ValueError("max_age must be greater than zero")

    if sources is None:
        from app.source_registry import load_source_registry

        sources = load_source_registry()
    issues = _urls_allowed(notice, sources)

    if notice.review_status != "approved":
        issues.append("Notice has not completed human approval.")
    if notice.document_size_bytes is None or notice.content_sha256 is None:
        issues.append("Document size/SHA-256 metadata is missing; source bytes have not been integrity-checked.")

    age_seconds: int | None = None
    freshness: Literal["fresh", "stale", "unknown"] = "unknown"
    if notice.retrieved_at > checked_at:
        issues.append("Document retrieval timestamp is in the future.")
    if notice.last_checked_at > checked_at:
        issues.append("Latest source-check timestamp is in the future.")
    else:
        age = checked_at - notice.last_checked_at
        age_seconds = max(0, int(age.total_seconds()))
        freshness = "stale" if age > max_age else "fresh"
        if freshness == "stale":
            issues.append(
                f"Source was last checked {age_seconds} seconds ago; the freshness limit is {int(max_age.total_seconds())} seconds."
            )

    if notice.reviewed_at is not None and notice.reviewed_at > checked_at:
        issues.append("Human review timestamp is in the future.")
    if notice.review_status == "approved" and notice.reviewed_at is not None:
        if notice.reviewed_at < notice.last_checked_at:
            issues.append("Human approval predates the latest source check.")

    return NoticeValidationReport(
        review_gate_passed=not issues,
        freshness=freshness,
        checked_at=checked_at,
        age_seconds=age_seconds,
        issues=issues,
    )
