from datetime import date

import hashlib
import socket

import pytest

from app.safe_fetch import SafeFetchError, fetch_official_document
from app.source_registry import OfficialSource


def make_test_source(*hosts):
    return OfficialSource(
        id="test-source",
        name="Test Recruitment Authority",
        authority="Test Government",
        source_type="primary_recruitment_authority",
        discovery_url=f"https://{hosts[0]}/notices",
        allowed_document_hosts=tuple(hosts),
        ingestion_mode="manual_review_only",
        last_verified_on=date(2026, 12, 1),
        verification_note="Synthetic source used only in unit tests.",
    )


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"notice"):
        self.status = status
        self.headers = {key.lower(): value for key, value in (headers or {}).items()}
        self.body = body
        self.closed = False
        self.read_called = False

    def getheader(self, name):
        return self.headers.get(name.lower())

    def read(self, amount=-1):
        self.read_called = True
        return self.body if amount < 0 else self.body[:amount]

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, response, calls):
        self.response = response
        self.calls = calls
        self.closed = False

    def request(self, method, target, headers):
        self.calls.append((method, target, headers))

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


def make_harness(responses, dns_answers=None):
    dns_answers = dns_answers or {}
    resolved_hosts = []
    connections = []
    requests = []
    pending = list(responses)

    def resolver(host, port, type):
        assert port == 443
        assert type == socket.SOCK_STREAM
        resolved_hosts.append(host)
        answer = dns_answers.get(host, ["93.184.216.34"])
        return [
            (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, 443))
            for ip in answer
        ]

    def connection_factory(host, ip, timeout):
        response = pending.pop(0)
        connections.append((host, ip, timeout))
        connection = FakeConnection(response, requests)
        return connection

    return resolver, connection_factory, resolved_hosts, connections, requests


def fetch(url, responses, *, hosts=("portal.gov.in",), dns_answers=None, **kwargs):
    resolver, factory, resolved, connections, requests = make_harness(responses, dns_answers)
    result = fetch_official_document(
        "test-source",
        url,
        sources=(make_test_source(*hosts),),
        resolver=resolver,
        connection_factory=factory,
        **kwargs,
    )
    return result, resolved, connections, requests


def test_fetch_returns_bytes_hash_and_request_metadata():
    payload = b"%PDF-1.7 sample notice"
    response = FakeResponse(
        headers={"Content-Type": "application/pdf", "Content-Length": str(len(payload))},
        body=payload,
    )
    result, resolved, connections, requests = fetch(
        "https://portal.gov.in/notices/1.pdf",
        [response],
    )

    assert result.content == payload
    assert result.size_bytes == len(payload)
    assert result.content_sha256 == hashlib.sha256(payload).hexdigest()
    assert result.final_url == "https://portal.gov.in/notices/1.pdf"
    assert result.source_id == "test-source"
    assert resolved == ["portal.gov.in"]
    assert connections == [("portal.gov.in", "93.184.216.34", 8.0)]
    assert requests[0][0:2] == ("GET", "/notices/1.pdf")
    assert requests[0][2]["Accept-Encoding"] == "identity"
    assert "Cookie" not in requests[0][2]
    assert response.closed


def test_allowlisted_redirect_is_revalidated_and_resolved_again():
    first = FakeResponse(status=302, headers={"Location": "https://docs.gov.in/final.pdf"})
    second = FakeResponse(headers={"Content-Type": "application/pdf"}, body=b"pdf")
    result, resolved, connections, _ = fetch(
        "https://portal.gov.in/start",
        [first, second],
        hosts=("portal.gov.in", "docs.gov.in"),
    )

    assert result.final_url == "https://docs.gov.in/final.pdf"
    assert resolved == ["portal.gov.in", "docs.gov.in"]
    assert connections == [
        ("portal.gov.in", "93.184.216.34", 8.0),
        ("docs.gov.in", "93.184.216.34", 8.0),
    ]
    assert first.closed and second.closed


@pytest.mark.parametrize(
    "url",
    [
        "http://portal.gov.in/notice",
        "https://user:pass@portal.gov.in/notice",
        "https://portal.gov.in:8443/notice",
        "https://127.0.0.1/notice",
        "https://portal.gov.in/notice#fragment",
        "https://portal.gov.in\\evil.gov/notice",
    ],
)
def test_unsafe_url_forms_are_rejected_before_dns(url):
    resolver, factory, resolved, connections, _ = make_harness([FakeResponse()])
    with pytest.raises(SafeFetchError):
        fetch_official_document(
            "test-source",
            url,
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert resolved == []
    assert connections == []


def test_unlisted_exact_host_is_rejected():
    resolver, factory, resolved, connections, _ = make_harness([FakeResponse()])
    with pytest.raises(SafeFetchError, match="allow-list"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in.attacker.example/notice",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert resolved == []
    assert connections == []


@pytest.mark.parametrize("ip", ["127.0.0.1", "10.1.2.3", "169.254.1.1", "::1", "fc00::1"])
def test_non_public_dns_destination_is_blocked(ip):
    resolver, factory, resolved, connections, _ = make_harness(
        [FakeResponse()],
        {"portal.gov.in": [ip]},
    )
    with pytest.raises(SafeFetchError, match="non-public"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in/notice.pdf",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert resolved == ["portal.gov.in"]
    assert connections == []


def test_mixed_public_and_private_dns_answers_are_all_rejected():
    resolver, factory, _, connections, _ = make_harness(
        [FakeResponse()],
        {"portal.gov.in": ["93.184.216.34", "192.168.1.10"]},
    )
    with pytest.raises(SafeFetchError, match="non-public"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in/notice.pdf",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert connections == []


def test_redirect_to_unlisted_host_is_blocked_before_second_connection():
    redirect = FakeResponse(status=302, headers={"Location": "https://attacker.example/collect"})
    resolver, factory, resolved, connections, _ = make_harness([redirect])
    with pytest.raises(SafeFetchError, match="allow-list"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in/notice",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert resolved == ["portal.gov.in"]
    assert len(connections) == 1
    assert redirect.closed


def test_content_length_is_checked_before_body_read():
    response = FakeResponse(
        headers={"Content-Type": "application/pdf", "Content-Length": "101"},
        body=b"x" * 101,
    )
    with pytest.raises(SafeFetchError, match="size limit"):
        fetch(
            "https://portal.gov.in/notice.pdf",
            [response],
            max_bytes=100,
        )
    assert response.read_called is False


def test_streamed_body_without_content_length_is_still_bounded():
    response = FakeResponse(
        headers={"Content-Type": "application/pdf"},
        body=b"x" * 101,
    )
    with pytest.raises(SafeFetchError, match="size limit"):
        fetch(
            "https://portal.gov.in/notice.pdf",
            [response],
            max_bytes=100,
        )
    assert response.read_called is True


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Type": "application/octet-stream"},
        {"Content-Type": "application/pdf", "Content-Encoding": "gzip"},
        {"Content-Type": "application/pdf", "Content-Length": "-1"},
    ],
)
def test_unsupported_or_ambiguous_response_metadata_is_rejected(headers):
    response = FakeResponse(headers=headers, body=b"payload")
    with pytest.raises(SafeFetchError):
        fetch("https://portal.gov.in/notice.pdf", [response])
    assert response.closed


def test_empty_body_is_rejected():
    response = FakeResponse(headers={"Content-Type": "application/pdf"}, body=b"")
    with pytest.raises(SafeFetchError, match="empty"):
        fetch("https://portal.gov.in/notice.pdf", [response])


def test_http_error_status_is_not_treated_as_a_notice():
    response = FakeResponse(status=404, headers={"Content-Type": "text/html"}, body=b"not found")
    with pytest.raises(SafeFetchError, match="HTTP 404"):
        fetch("https://portal.gov.in/missing", [response])


def test_redirect_count_is_bounded():
    responses = [
        FakeResponse(status=302, headers={"Location": f"https://portal.gov.in/{index + 1}"})
        for index in range(4)
    ]
    resolver, factory, _, connections, _ = make_harness(responses)
    with pytest.raises(SafeFetchError, match="Maximum redirect"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in/0",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert len(connections) == 4


def test_redirect_loop_is_detected():
    response = FakeResponse(status=302, headers={"Location": "https://portal.gov.in/start"})
    resolver, factory, _, connections, _ = make_harness([response, response])
    with pytest.raises(SafeFetchError, match="loop"):
        fetch_official_document(
            "test-source",
            "https://portal.gov.in/start",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert len(connections) == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_bytes": 0},
        {"max_bytes": 10 * 1024 * 1024 + 1},
        {"timeout": 0},
        {"timeout": 31},
        {"max_redirects": -1},
        {"max_redirects": 4},
    ],
)
def test_fetch_limits_cannot_be_relaxed_beyond_policy(kwargs):
    with pytest.raises(SafeFetchError):
        fetch(
            "https://portal.gov.in/notice.pdf",
            [FakeResponse(headers={"Content-Type": "application/pdf"})],
            **kwargs,
        )


def test_body_length_must_match_content_length():
    response = FakeResponse(
        headers={"Content-Type": "application/pdf", "Content-Length": "20"},
        body=b"short",
    )
    with pytest.raises(SafeFetchError, match="does not match Content-Length"):
        fetch("https://portal.gov.in/notice.pdf", [response])
    assert response.closed


def test_unknown_source_id_is_rejected_before_dns():
    resolver, factory, resolved, connections, _ = make_harness([FakeResponse()])
    with pytest.raises(SafeFetchError, match="Unknown official source ID"):
        fetch_official_document(
            "not-registered",
            "https://portal.gov.in/notice.pdf",
            sources=(make_test_source("portal.gov.in"),),
            resolver=resolver,
            connection_factory=factory,
        )
    assert resolved == []
    assert connections == []
