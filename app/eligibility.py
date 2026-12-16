import calendar
from datetime import date

from app.schemas import (
    ApplicantProfile,
    EducationLevel,
    EligibilityResult,
    JobRecord,
)


def age_on(born: date, on_date: date) -> int:
    """Return completed calendar years on a stated date.

    Recruitment notices remain authoritative for any special age-counting rule,
    including the treatment of a 29 February birthday in a non-leap year.
    """
    if born > on_date:
        raise ValueError("date of birth cannot be after the reference date")
    return on_date.year - born.year - ((on_date.month, on_date.day) < (born.month, born.day))


def _casefold_set(values: list[str]) -> set[str]:
    return {value.strip().casefold() for value in values}


def _category_relaxation(profile: ApplicantProfile, job: JobRecord) -> int:
    if profile.category is None:
        return 0
    wanted = profile.category.casefold()
    for category, years in job.criteria.age_relaxation_years.items():
        if category.casefold() == wanted:
            return years
    return 0


def check_eligibility(
    profile: ApplicantProfile,
    job: JobRecord,
    today: date | None = None,
) -> EligibilityResult:
    """Conservative deterministic screening, not an official eligibility decision.

    Missing or ambiguous notice criteria are surfaced as review warnings instead
    of being silently replaced with assumed defaults.
    """
    criteria = job.criteria
    current_date = today or date.today()
    reasons: list[str] = []
    warnings: list[str] = []
    review_required = False

    # Age must be evaluated against the notice's stated cut-off date. The
    # application closing date is deliberately not used as a substitute.
    reference_date = criteria.age_reference_date
    age: int | None = None
    if reference_date is None:
        review_required = True
        warnings.append("The notification's age reference date is missing; age eligibility was not evaluated.")
    elif profile.date_of_birth > reference_date:
        reasons.append("Applicant date of birth is after the age reference date.")
    else:
        age = age_on(profile.date_of_birth, reference_date)
        if profile.date_of_birth.month == 2 and profile.date_of_birth.day == 29 and not calendar.isleap(reference_date.year):
            review_required = True
            warnings.append("The applicant was born on 29 February; confirm the notice's applicable leap-day age-counting rule.")

        if criteria.min_age is None:
            review_required = True
            warnings.append("The minimum age is missing from the structured criteria.")
        elif age < criteria.min_age:
            reasons.append(f"Age {age} is below the minimum age of {criteria.min_age}.")

        if criteria.max_age is None:
            review_required = True
            warnings.append("The maximum age is missing from the structured criteria.")
        else:
            if profile.category is None and criteria.age_relaxation_years:
                review_required = True
                warnings.append("Applicant category is missing, so category-based maximum-age relaxation could not be checked.")
            else:
                configured_categories = {
                    category.strip().casefold()
                    for category in criteria.age_relaxation_years
                }
                if configured_categories and profile.category.casefold() not in configured_categories:
                    review_required = True
                    warnings.append(
                        "No configured age-relaxation rule matches the supplied applicant category; "
                        "maximum-age eligibility was not decided."
                    )
                else:
                    max_age = criteria.max_age + _category_relaxation(profile, job)
                    if age > max_age:
                        reasons.append(
                            f"Age {age} exceeds the maximum age of {max_age} after the configured category relaxation."
                        )

    if not criteria.accepted_education:
        review_required = True
        warnings.append("Accepted educational qualifications are missing from the structured criteria.")
    elif profile.education not in criteria.accepted_education:
        reasons.append(f"Education level '{profile.education.value}' is not in the accepted list.")

    if criteria.minimum_percentage is not None:
        marks_by_level = {
            EducationLevel.matric: profile.matric_percentage,
            EducationLevel.intermediate: profile.intermediate_percentage,
            EducationLevel.diploma: profile.diploma_percentage,
            EducationLevel.graduate: profile.graduation_percentage,
            EducationLevel.postgraduate: profile.postgraduate_percentage,
        }
        marks = marks_by_level[profile.education]
        if marks is None:
            review_required = True
            warnings.append(
                f"Required percentage could not be checked because {profile.education.value} marks were not provided."
            )
        elif marks < criteria.minimum_percentage:
            reasons.append(
                f"Percentage {marks:g}% is below the required {criteria.minimum_percentage:g}%."
            )

    if criteria.eligible_categories:
        if profile.category is None:
            review_required = True
            warnings.append("The notice restricts eligible categories, but applicant category was not provided.")
        elif profile.category.casefold() not in _casefold_set(criteria.eligible_categories):
            reasons.append("Applicant category is not in the listed eligible categories.")

    if criteria.domicile_states:
        if profile.domicile_state is None:
            review_required = True
            warnings.append("The notice specifies domicile states, but applicant domicile was not provided.")
        elif profile.domicile_state.casefold() not in _casefold_set(criteria.domicile_states):
            reasons.append("Applicant domicile does not match the listed eligible state(s).")

    if criteria.unmodeled_requirements:
        review_required = True
        warnings.append(
            "Additional notice requirements are not evaluated by the current rules engine and need manual review: "
            + "; ".join(criteria.unmodeled_requirements)
        )

    if not job.verified_official_source:
        review_required = True
        warnings.append("This job record is not marked as verified from an official source.")

    if job.application_start is not None and job.application_start > current_date:
        review_required = True
        warnings.append(
            f"Applications are listed to open on {job.application_start.isoformat()}; confirm the official portal before applying."
        )

    if job.application_end is None:
        review_required = True
        warnings.append("The application deadline is missing; confirm the official notice and any corrigenda before acting.")
    elif job.application_end < current_date:
        review_required = True
        warnings.append(
            f"The listed application deadline ({job.application_end.isoformat()}) has passed; "
            "the record needs review for an official extension or corrigendum before it can be treated as actionable."
        )

    warnings.append(
        "This is a preliminary rule-based check. The complete official notification and any corrigenda control."
    )

    status = "not_eligible" if reasons else ("needs_review" if review_required else "potentially_eligible")
    return EligibilityResult(
        status=status,
        reasons=reasons,
        warnings=warnings,
        age_on_reference_date=age,
        reference_date=reference_date,
    )
