import json
from pathlib import Path


FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "evaluation"
    / "candidates"
    / "upsc_advt_16_2026.json"
)


def load_candidate():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_upsc_advt_16_candidate_remains_unapproved_and_source_linked():
    candidate = load_candidate()

    assert candidate["record_type"] == "official_notice_extraction_candidate"
    assert candidate["review_status"] == "source_extracted_pending_independent_human_review"
    assert candidate["authority"] == "Union Public Service Commission"
    assert candidate["advertisement_number"] == "16/2026"
    assert candidate["publication_date"] == "2026-12-26"
    assert candidate["source_url"].startswith("https://www.upsc.gov.in/")
    assert candidate["listing_url"] == "https://www.upsc.gov.in/advertisements/"
    assert candidate["application_window"] == {
        "opens": "2027-01-14",
        "closes": "2027-02-03",
        "closes_at_local_time": "18:00",
        "portal": "https://upsconline.nic.in",
    }


def test_upsc_advt_16_vacancy_counts_and_reservation_are_consistent():
    candidate = load_candidate()
    vacancies = candidate["vacancies"]

    assert len(vacancies) == 2
    assert {item["post"] for item in vacancies} == {
        "Junior Scientific Officer (Psychology)",
        "Veterinary Officer",
    }
    assert sum(item["vacancies"] for item in vacancies) == 17

    veterinary = next(item for item in vacancies if item["post"] == "Veterinary Officer")
    assert sum(veterinary["reservation"].values()) == veterinary["vacancies"]
    assert veterinary["reservation"] == {"UR": 9, "EWS": 2, "SC": 3}

    psychology = next(item for item in vacancies if item["post"] == "Junior Scientific Officer (Psychology)")
    assert psychology["reservation"]["UR"] == psychology["vacancies"]
    # PwBD is a horizontal reservation overlay, not an additional vacancy.
    assert psychology["reservation"]["PwBD_reserved"] <= psychology["vacancies"]


def test_upsc_advt_16_required_fields_have_page_evidence():
    candidate = load_candidate()
    evidence_by_post = {
        item["post"]: {
            field: page
            for evidence in item["evidence"]
            for field in evidence["fields"]
            for page in [evidence["printed_page"]]
        }
        for item in candidate["vacancies"]
    }

    for post, evidence in evidence_by_post.items():
        assert evidence["vacancy_number"] in (1, 3)
        assert evidence["post"] in (1, 3)
        assert evidence["vacancies"] in (1, 3)
        assert evidence["age"] in (1, 4)
        assert evidence["essential_education"] in (1, 4)
        assert evidence["application_window"] == 8
        assert evidence["eligibility_date_rule"] == 8

    assert candidate["extraction_constraints"]
    assert any("not an approved/live job record" in item for item in candidate["extraction_constraints"])
