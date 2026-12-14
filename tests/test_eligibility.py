from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.eligibility import age_on, check_eligibility
from app.schemas import (
    ApplicantProfile,
    EducationLevel,
    JobCriteria,
    JobRecord,
)


def sample_job():
    return JobRecord(
        id="demo-001",
        title="Junior Assistant",
        organization="Example Recruitment Board",
        source_url="https://example.gov.in/notice",
        criteria=JobCriteria(
            min_age=18,
            max_age=27,
            age_reference_date=date(2026, 12, 31),
            accepted_education=[EducationLevel.diploma],
        ),
        source_name="Example official notice",
        verified_official_source=True,
        application_end=date(2026, 12, 31),
    )


def profile(dob=date(2000, 1, 1), **kwargs):
    return ApplicantProfile(date_of_birth=dob, education=EducationLevel.diploma, **kwargs)


def test_age_calculation_before_and_after_birthday():
    assert age_on(date(2000, 12, 20), date(2026, 12, 19)) == 25
    assert age_on(date(2000, 12, 20), date(2026, 12, 20)) == 26


def test_leap_day_birth_requires_notice_specific_review_in_non_leap_year():
    job = sample_job()
    job.criteria.age_reference_date = date(2025, 2, 28)
    result = check_eligibility(profile(date(2004, 2, 29)), job)
    assert result.status == "needs_review"
    assert result.age_on_reference_date == 20
    assert any("29 February" in warning for warning in result.warnings)


def test_age_on_rejects_a_date_before_birth():
    with pytest.raises(ValueError, match="cannot be after"):
        age_on(date(2000, 1, 2), date(2000, 1, 1))


def test_eligible_profile_is_only_potentially_eligible():
    result = check_eligibility(profile(), sample_job())
    assert result.status == "potentially_eligible"
    assert result.reasons == []
    assert result.age_on_reference_date == 26
    assert result.reference_date == date(2026, 12, 31)


def test_maximum_age_boundary_is_inclusive():
    result = check_eligibility(profile(date(1999, 12, 31)), sample_job())
    assert result.status == "potentially_eligible"
    assert result.age_on_reference_date == 27


def test_age_above_maximum_is_not_eligible():
    result = check_eligibility(profile(date(1998, 12, 30)), sample_job())
    assert result.status == "not_eligible"
    assert any("exceeds the maximum age of 27" in reason for reason in result.reasons)


def test_category_relaxation_is_case_insensitive_and_inclusive():
    job = sample_job()
    job.criteria.age_relaxation_years = {"OBC-NCL": 3}
    result = check_eligibility(profile(date(1996, 12, 31), category="obc-ncl"), job)
    assert result.status == "potentially_eligible"
    assert result.age_on_reference_date == 30


def test_missing_category_does_not_assume_zero_relaxation():
    job = sample_job()
    job.criteria.age_relaxation_years = {"OBC-NCL": 3}
    result = check_eligibility(profile(date(1995, 12, 31)), job)
    assert result.status == "needs_review"
    assert result.reasons == []
    assert any("category-based maximum-age relaxation" in warning for warning in result.warnings)


def test_missing_age_reference_date_is_not_replaced_by_application_end():
    job = sample_job()
    job.criteria.age_reference_date = None
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert result.age_on_reference_date is None
    assert result.reference_date is None
    assert any("age reference date is missing" in warning for warning in result.warnings)


def test_explicit_age_reference_date_overrides_application_end():
    job = sample_job()
    job.criteria.age_reference_date = date(2026, 1, 1)
    job.application_end = date(2026, 12, 31)
    result = check_eligibility(profile(date(2008, 6, 1)), job)
    assert result.reference_date == date(2026, 1, 1)
    assert result.age_on_reference_date == 17
    assert result.status == "not_eligible"


def test_birth_after_reference_date_is_reported_without_crashing():
    job = sample_job()
    job.criteria.age_reference_date = date(2026, 1, 1)
    result = check_eligibility(profile(date(2026, 6, 1)), job)
    assert result.status == "not_eligible"
    assert result.age_on_reference_date is None
    assert any("date of birth is after" in reason for reason in result.reasons)


def test_wrong_education_is_rejected():
    applicant = ApplicantProfile(date_of_birth=date(2000, 1, 1), education=EducationLevel.matric)
    result = check_eligibility(applicant, sample_job())
    assert result.status == "not_eligible"
    assert any("Education" in reason for reason in result.reasons)


def test_missing_accepted_education_requires_review():
    job = sample_job()
    job.criteria.accepted_education = []
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert any("Accepted educational qualifications are missing" in warning for warning in result.warnings)


def test_percentage_uses_the_applicants_actual_qualification_level():
    job = sample_job()
    job.criteria.minimum_percentage = 60
    result = check_eligibility(profile(diploma_percentage=59.5), job)
    assert result.status == "not_eligible"
    assert any("59.5%" in reason for reason in result.reasons)


def test_missing_required_percentage_requires_review():
    job = sample_job()
    job.criteria.minimum_percentage = 60
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert any("diploma marks were not provided" in warning for warning in result.warnings)


def test_missing_domicile_requires_review_but_mismatch_is_rejected():
    job = sample_job()
    job.criteria.domicile_states = ["Bihar"]
    missing = check_eligibility(profile(), job)
    mismatch = check_eligibility(profile(domicile_state="Uttar Pradesh"), job)
    assert missing.status == "needs_review"
    assert missing.reasons == []
    assert mismatch.status == "not_eligible"
    assert any("domicile" in reason for reason in mismatch.reasons)


def test_category_restriction_is_case_insensitive():
    job = sample_job()
    job.criteria.eligible_categories = ["SC", "ST"]
    result = check_eligibility(profile(category="general"), job)
    assert result.status == "not_eligible"
    assert any("eligible categories" in reason for reason in result.reasons)


def test_unverified_job_requires_manual_review():
    job = sample_job()
    job.verified_official_source = False
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert any("not marked as verified" in warning for warning in result.warnings)


def test_expired_application_deadline_requires_review():
    result = check_eligibility(profile(), sample_job(), today=date(2027, 1, 1))
    assert result.status == "needs_review"
    assert any("has passed" in warning for warning in result.warnings)


def test_future_application_start_requires_review_until_open():
    job = sample_job()
    job.application_start = date(2026, 12, 20)
    result = check_eligibility(profile(), job, today=date(2026, 12, 9))
    assert result.status == "needs_review"
    assert any("Applications are listed to open" in warning for warning in result.warnings)


def test_application_end_before_start_is_rejected():
    with pytest.raises(ValidationError, match="application_end"):
        JobRecord(
            id="bad-window",
            title="Example",
            organization="Example Board",
            source_url="https://example.gov.in/notice",
            application_start=date(2026, 12, 20),
            application_end=date(2026, 12, 19),
            criteria=JobCriteria(),
            source_name="Example notice",
        )


def test_missing_application_deadline_requires_review():
    job = sample_job()
    job.application_end = None
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert result.reasons == []
    assert any("application deadline is missing" in warning for warning in result.warnings)


def test_negative_age_relaxation_is_rejected():
    with pytest.raises(ValidationError):
        JobCriteria(age_relaxation_years={"OBC": -1})


def test_inconsistent_age_range_is_rejected():
    with pytest.raises(ValidationError, match="max_age"):
        JobCriteria(min_age=30, max_age=27)


def test_future_date_of_birth_is_rejected():
    with pytest.raises(ValidationError, match="future"):
        profile(date.today() + timedelta(days=1))


def test_unmodeled_notice_requirements_prevent_a_positive_eligibility_result():
    job = sample_job()
    job.criteria.unmodeled_requirements = [
        "Two years of legal work experience is required.",
        "A post-specific professional qualification must be verified.",
    ]
    result = check_eligibility(profile(), job)
    assert result.status == "needs_review"
    assert result.reasons == []
    assert any("not evaluated by the current rules engine" in warning for warning in result.warnings)


def test_blank_unmodeled_requirement_is_rejected():
    with pytest.raises(ValidationError, match="blank"):
        JobCriteria(unmodeled_requirements=["   "])


def test_unmapped_applicant_category_requires_review_when_relaxation_rules_exist():
    job = sample_job()
    job.criteria.age_relaxation_years = {"OBC-NCL": 3, "SC": 5}
    result = check_eligibility(profile(date(1995, 12, 31), category="EWS"), job)
    assert result.status == "needs_review"
    assert result.reasons == []
    assert any("No configured age-relaxation rule matches" in warning for warning in result.warnings)


def test_category_relaxation_mapping_does_not_treat_case_variants_as_distinct():
    with pytest.raises(ValidationError, match="duplicate"):
        JobCriteria(age_relaxation_years={"OBC": 3, " obc ": 5})


def test_application_deadline_is_inclusive_on_the_stated_calendar_date():
    job = sample_job()
    job.application_end = date(2026, 12, 31)
    result = check_eligibility(profile(), job, today=date(2026, 12, 31))
    assert result.status == "potentially_eligible"
    assert not any("has passed" in warning for warning in result.warnings)


def test_application_start_is_open_on_its_stated_calendar_date():
    job = sample_job()
    job.application_start = date(2026, 12, 20)
    result = check_eligibility(profile(), job, today=date(2026, 12, 20))
    assert result.status == "potentially_eligible"
    assert not any("listed to open" in warning for warning in result.warnings)


def test_boolean_age_relaxation_is_rejected_instead_of_becoming_one_year():
    with pytest.raises(ValidationError, match="integers"):
        JobCriteria(age_relaxation_years={"OBC-NCL": True})
