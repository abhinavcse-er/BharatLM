from datetime import datetime, timezone

import pytest

from app.notice_provenance import NoticeProvenance
from app.notice_updates import NoticeUpdateChainError, resolve_notice_chains


NOW = datetime(2026, 12, 16, 8, 0, tzinfo=timezone.utc)


def notice(notice_id, kind="original", parent=None, source="ssc"):
    return NoticeProvenance(
        notice_id=notice_id,
        notice_kind=kind,
        related_notice_id=parent,
        source_id=source,
        source_page_url="https://ssc.gov.in/notices/",
        document_url=f"https://ssc.gov.in/notices/{notice_id}.pdf",
        final_url=f"https://ssc.gov.in/notices/{notice_id}.pdf",
        retrieved_at=NOW,
        last_checked_at=NOW,
        content_type="application/pdf",
        parser_version="test",
        fields={"post_title": "Assistant", "organization": "SSC"},
        review_status="candidate",
    )


def test_original_is_current_without_updates():
    original = notice("ssc-1")
    result = resolve_notice_chains([original])
    assert len(result) == 1
    assert result[0].root_notice_id == "ssc-1"
    assert result[0].current_notice.notice_id == "ssc-1"
    assert result[0].is_cancelled is False


def test_corrigendum_replaces_original_even_while_candidate():
    original = notice("ssc-1")
    update = notice("ssc-1-c1", "corrigendum", "ssc-1")
    result = resolve_notice_chains([original, update])
    assert len(result) == 1
    assert result[0].current_notice.notice_id == "ssc-1-c1"
    assert result[0].current_notice.review_status == "candidate"


def test_later_cancellation_is_terminal_and_explicit():
    original = notice("ssc-1")
    corrigendum = notice("ssc-1-c1", "corrigendum", "ssc-1")
    cancellation = notice("ssc-1-cancel", "cancellation", "ssc-1-c1")
    result = resolve_notice_chains([cancellation, original, corrigendum])
    assert result[0].current_notice.notice_id == "ssc-1-cancel"
    assert result[0].is_cancelled is True


def test_missing_parent_fails_closed():
    with pytest.raises(NoticeUpdateChainError, match="missing parent"):
        resolve_notice_chains([notice("ssc-1-c1", "corrigendum", "missing")])


def test_cross_source_relationship_fails_closed():
    original = notice("ssc-1", source="ssc")
    update = notice("rrb-update", "corrigendum", "ssc-1", source="rrb")
    with pytest.raises(NoticeUpdateChainError, match="different sources"):
        resolve_notice_chains([original, update])


def test_competing_updates_are_not_arbitrarily_ordered():
    original = notice("ssc-1")
    first = notice("ssc-1-c1", "corrigendum", "ssc-1")
    second = notice("ssc-1-c2", "postponement", "ssc-1")
    with pytest.raises(NoticeUpdateChainError, match="competing updates"):
        resolve_notice_chains([original, first, second])


def test_duplicate_notice_ids_are_rejected():
    with pytest.raises(NoticeUpdateChainError, match="Duplicate"):
        resolve_notice_chains([notice("ssc-1"), notice("ssc-1")])


def test_disconnected_update_records_are_rejected():
    original = notice("ssc-1")
    orphan_root = notice("ssc-2-c1", "corrigendum", "ssc-1")
    # A linked record cannot be silently emitted as a separate vacancy.
    with pytest.raises(NoticeUpdateChainError, match="different sources"):
        resolve_notice_chains([original, orphan_root])
