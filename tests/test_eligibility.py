from datetime import date
from app.schemas import ApplicantProfile, EducationLevel, JobCriteria, JobRecord
from app.eligibility import age_on, check_eligibility


def sample_job():
    return JobRecord(
        id="demo-001",
        title="Junior Assistant",
        organization="Example Recruitment Board",
        source_url="https://example.gov.in",
        criteria=JobCriteria(min_age=18, max_age=27, accepted_education=[EducationLevel.diploma]),
        source_name="Example official notice",
        verified_official_source=True,
        application_end=date(2026, 12, 31),
    )


def test_age_calculation_before_birthday():
    assert age_on(date(2000, 12, 20), date(2026, 12, 19)) == 25


def test_eligible_profile_is_only_potentially_eligible():
    profile = ApplicantProfile(date_of_birth=date(2000, 1, 1), education=EducationLevel.diploma)
    result = check_eligibility(profile, sample_job())
    assert result.status == "potentially_eligible"
    assert result.reasons == []


def test_wrong_education_is_rejected():
    profile = ApplicantProfile(date_of_birth=date(2000, 1, 1), education=EducationLevel.matric)
    result = check_eligibility(profile, sample_job())
    assert result.status == "not_eligible"
    assert any("Education" in reason for reason in result.reasons)
