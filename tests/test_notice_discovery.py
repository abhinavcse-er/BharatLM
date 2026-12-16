from app.notice_discovery import (
    MAX_HTML_BYTES,
    NoticeDiscoveryError,
    discover_notice_links,
)
from app.source_registry import load_source_registry


def test_discovery_returns_only_allowlisted_notice_candidates():
    sources = load_source_registry()
    html = b"""
      <a href="/notice/advertisement-12.pdf">Advertisement 12</a>
      <a href="https://evil.example/recruitment.pdf">Fake recruitment</a>
      <a href="/about">About us</a>
      <a href="/notice/advertisement-12.pdf">Duplicate</a>
    """
    result = discover_notice_links(
        source_id="upsc",
        source_page_url="https://www.upsc.gov.in/exam-notification/",
        html=html,
        sources=sources,
    )
    assert len(result) == 1
    assert result[0].document_url == "https://www.upsc.gov.in/notice/advertisement-12.pdf"
    assert result[0].review_status == "candidate"
    assert result[0].source_page_url == "https://www.upsc.gov.in/exam-notification/"


def test_discovery_rejects_untrusted_source_page():
    with pytest.raises(NoticeDiscoveryError, match="allow-list"):
        discover_notice_links(
            source_id="upsc",
            source_page_url="https://evil.example/notices",
            html=b'<a href="/recruitment.pdf">Recruitment</a>',
            sources=load_source_registry(),
        )


def test_discovery_rejects_oversized_html():
    with pytest.raises(NoticeDiscoveryError, match="bytes"):
        discover_notice_links(
            source_id="upsc",
            source_page_url="https://www.upsc.gov.in/",
            html=b"x" * (MAX_HTML_BYTES + 1),
            sources=load_source_registry(),
        )


def test_discovery_rejects_invalid_candidate_limit():
    with pytest.raises(NoticeDiscoveryError, match="max_candidates"):
        discover_notice_links(
            source_id="upsc",
            source_page_url="https://www.upsc.gov.in/",
            html=b"<html></html>",
            sources=load_source_registry(),
            max_candidates=0,
        )


def test_discovery_does_not_promote_links_to_approved_notices():
    result = discover_notice_links(
        source_id="ssc",
        source_page_url="https://ssc.gov.in/",
        html=b'<a href="/notice/notice-2026.pdf">Notice</a>',
        sources=load_source_registry(),
    )
    assert result
    assert all(item.review_status == "candidate" for item in result)


import pytest
