from datetime import date
from app.schemas import ApplicantProfile, JobRecord, EligibilityResult


def age_on(born: date, on_date: date) -> int:
    return on_date.year - born.year - ((on_date.month, on_date.day) < (born.month, born.day))


def check_eligibility(profile: ApplicantProfile, job: JobRecord, today: date | None = None) -> EligibilityResult:
    """Conservative deterministic screening, not a legal/official eligibility decision."""
    reference_date = job.criteria_age_reference_date if hasattr(job, "criteria_age_reference_date") else (job.application_end or today or date.today())
    age = age_on(profile.date_of_birth, reference_date)
    criteria = job.criteria
    relaxation = criteria.age_relaxation_years.get(profile.category, 0)
    max_age = criteria.max_age + relaxation if criteria.max_age is not None else None
    reasons: list[str] = []
    warnings: list[str] = []

    if age < criteria.min_age:
        reasons.append(f"Age {age} is below the minimum age of {criteria.min_age}.")
    if max_age is not None and age > max_age:
        reasons.append(f"Age {age} exceeds the maximum age of {max_age} after the configured category relaxation.")

    if criteria.accepted_education and profile.education not in criteria.accepted_education:
        reasons.append(f"Education level '{profile.education.value}' is not in the accepted list.")

    if criteria.minimum_percentage is not None:
        marks = profile.diploma_percentage if profile.education.value == "diploma" else profile.graduation_percentage
        if marks is None:
            warnings.append("Required percentage could not be checked because marks were not provided.")
        elif marks < criteria.minimum_percentage:
            reasons.append(f"Percentage {marks:g}% is below the required {criteria.minimum_percentage:g}%.")

    if criteria.domicile_states and (not profile.domicile_state or profile.domicile_state.casefold() not in {s.casefold() for s in criteria.domicile_states}):
        reasons.append("Applicant domicile does not match the listed eligible state(s).")

    if not job.verified_official_source:
        warnings.append("This job record is not marked as verified from an official source.")
    warnings.append("This is a preliminary rule-based check. Verify the complete official notification, age cut-off date, relaxations and equivalent-qualification rules.")

    status = "not_eligible" if reasons else ("needs_review" if warnings else "potentially_eligible")
    return EligibilityResult(status=status, reasons=reasons, warnings=warnings, age_on_reference_date=age, reference_date=reference_date)
