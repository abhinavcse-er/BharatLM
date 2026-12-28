import json
from datetime import date

import pytest

from app.source_registry import (
    SourceRegistryError,
    get_source,
    is_allowed_document_url,
    load_source_registry,
)


def test_checked_in_registry_has_unique_manual_review_sources():
    sources = load_source_registry()
    assert len(sources) == 7
    assert len({source.id for source in sources}) == len(sources)
    assert all(source.ingestion_mode == "manual_review_only" for source in sources)
    by_id = {source.id: source for source in sources}
    assert by_id["ssc"].last_verified_on == date(2026, 12, 28)
    assert by_id["upsc"].last_verified_on == date(2026, 12, 28)
    assert by_id["ibps"].last_verified_on == date(2026, 12, 28)
    assert by_id["bpsc"].last_verified_on == date(2026, 11, 30)


@pytest.mark.parametrize(
    ("source_id", "url"),
    [
        ("ssc", "https://ssc.gov.in/api/attachment/notice.pdf"),
        ("upsc", "https://www.upsc.gov.in/exam-notification/"),
        ("ibps", "https://www.ibps.in/wp-content/uploads/notice.pdf"),
        ("bpsc", "https://bpsc.bihar.gov.in/page/134/"),
    ],
)
def test_primary_official_hosts_are_allowed(source_id, url):
    assert is_allowed_document_url(source_id, url)


@pytest.mark.parametrize(
    "url",
    [
        "http://ssc.gov.in/notice.pdf",
        "https://ssc.gov.in.evil.example/notice.pdf",
        "https://evil.example/ssc.gov.in/notice.pdf",
        "https://ssc.gov.in@evil.example/notice.pdf",
        "https://ssc.gov.in:444/notice.pdf",
        "javascript:alert(1)",
        "file:///etc/passwd",
    ],
)
def test_non_https_or_lookalike_hosts_are_rejected(url):
    assert not is_allowed_document_url("ssc", url)


def test_regional_rrb_host_is_not_implicitly_trusted_from_directory():
    assert not is_allowed_document_url("rrb-directory", "https://rrbkolkata.gov.in/notice.pdf")


def test_unknown_source_id_is_an_error():
    with pytest.raises(KeyError, match="Unknown official source"):
        is_allowed_document_url("unknown", "https://example.gov.in/notice.pdf")


def test_registry_rejects_duplicate_ids(tmp_path):
    payload = {
        "schema_version": 1,
        "sources": [
            {
                "id": "ssc",
                "name": "A",
                "authority": "A",
                "source_type": "primary_recruitment_authority",
                "discovery_url": "https://ssc.gov.in/",
                "allowed_document_hosts": ["ssc.gov.in"],
                "ingestion_mode": "manual_review_only",
                "last_verified_on": "2026-11-30",
                "verification_note": "test",
            },
            {
                "id": "ssc",
                "name": "B",
                "authority": "B",
                "source_type": "primary_recruitment_authority",
                "discovery_url": "https://ssc.gov.in/other",
                "allowed_document_hosts": ["ssc.gov.in"],
                "ingestion_mode": "manual_review_only",
                "last_verified_on": "2026-11-30",
                "verification_note": "test",
            },
        ],
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="Duplicate source id"):
        load_source_registry(path)


def test_registry_rejects_discovery_host_outside_allow_list(tmp_path):
    payload = {
        "schema_version": 1,
        "sources": [
            {
                "id": "bad",
                "name": "Bad source",
                "authority": "Unknown",
                "source_type": "primary_recruitment_authority",
                "discovery_url": "https://ssc.gov.in/",
                "allowed_document_hosts": ["evil.example"],
                "ingestion_mode": "manual_review_only",
                "last_verified_on": "2026-11-30",
                "verification_note": "test",
            }
        ],
    }
    path = tmp_path / "registry.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SourceRegistryError, match="not in allowed_document_hosts"):
        load_source_registry(path)
