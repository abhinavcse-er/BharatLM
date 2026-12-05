"""Bounded, SSRF-resistant fetches for public official recruitment documents.

This module downloads one explicitly supplied URL at a time. It does not crawl
portals, parse notices, approve records, or publish vacancies. Every redirect
is revalidated and every connection is pinned to a previously validated public
IP while TLS certificate verification continues to use the original hostname.
"""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import quote, urljoin, urlsplit

from app.source_registry import OfficialSource, get_source, is_allowed_document_url


MAX_DOWNLOAD_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 3
_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "text/html",
    "application/xhtml+xml",
}
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_USER_AGENT = "BharatLM-OfficialNoticeFetcher/0.1 (+manual-review; public-documents-only)"


class SafeFetchError(ValueError):
    """Raised when a URL or response violates the official-document fetch policy."""


@dataclass(frozen=True)
class FetchedDocument:
    source_id: str
    original_url: str
    final_url: str
    content_type: str
    content: bytes
    size_bytes: int
    content_sha256: str
    retrieved_at: datetime


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that dials a validated IP but verifies the original host."""

    def __init__(self, host: str, ip_address: str, timeout: float) -> None:
        super().__init__(
            host=host,
            port=443,
            timeout=timeout,
            context=ssl.create_default_context(),
        )
        self._pinned_ip = ip_address

    def connect(self) -> None:
        raw_socket = socket.create_connection(
            (self._pinned_ip, self.port),
            self.timeout,
            self.source_address,
        )
        try:
            # Keep SNI and certificate hostname verification bound to the URL host.
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise


Resolver = Callable[..., list[tuple]]
ConnectionFactory = Callable[[str, str, float], http.client.HTTPSConnection]


def _validated_target(
    source_id: str,
    candidate_url: str,
    sources: tuple[OfficialSource, ...],
) -> tuple[str, str]:
    """Return normalized host and safe origin-form request target."""
    if not isinstance(candidate_url, str) or not candidate_url or len(candidate_url) > 2048:
        raise SafeFetchError("URL must be a non-empty string no longer than 2048 characters.")
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in candidate_url):
        raise SafeFetchError("Control characters are not accepted in URLs.")
    if "\\" in candidate_url:
        raise SafeFetchError("Backslashes are not accepted in URLs.")

    try:
        parts = urlsplit(candidate_url)
        port = parts.port
    except ValueError as exc:
        raise SafeFetchError("URL is malformed.") from exc

    if parts.scheme.lower() != "https" or not parts.hostname:
        raise SafeFetchError("Only absolute HTTPS document URLs are accepted.")
    if parts.username is not None or parts.password is not None:
        raise SafeFetchError("URLs containing credentials are not accepted.")
    if parts.fragment:
        raise SafeFetchError("URL fragments are not accepted.")
    if port not in (None, 443):
        raise SafeFetchError("Only the standard HTTPS port is accepted.")

    try:
        host = parts.hostname.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise SafeFetchError("URL hostname is invalid.") from exc
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise SafeFetchError("IP-literal document URLs are not accepted.")

    if not is_allowed_document_url(source_id, candidate_url, sources):
        raise SafeFetchError("URL host is outside this source's exact HTTPS allow-list.")

    # Quote non-ASCII path/query characters before passing them to http.client.
    safe_chars = "/%:@!$&'()*+,;=-._~"
    path = quote(parts.path or "/", safe=safe_chars)
    query = quote(parts.query, safe=safe_chars + "?")
    request_target = path + (f"?{query}" if query else "")
    return host, request_target


def _resolve_public_addresses(host: str, resolver: Resolver) -> tuple[str, ...]:
    """Resolve once and reject the entire answer if any address is non-public."""
    try:
        records = resolver(host, 443, type=socket.SOCK_STREAM)
    except (OSError, socket.gaierror) as exc:
        raise SafeFetchError(f"DNS resolution failed for {host}.") from exc

    addresses: list[str] = []
    for record in records:
        try:
            raw_address = record[4][0]
            if "%" in raw_address:
                raise ValueError("scoped address")
            address = ipaddress.ip_address(raw_address)
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
        except (IndexError, TypeError, ValueError) as exc:
            raise SafeFetchError(f"DNS returned an invalid address for {host}.") from exc

        if (
            not address.is_global
            or address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise SafeFetchError(f"DNS for {host} includes a non-public IP address.")
        normalized = str(address)
        if normalized not in addresses:
            addresses.append(normalized)

    if not addresses:
        raise SafeFetchError(f"DNS returned no usable addresses for {host}.")
    return tuple(addresses)


def fetch_official_document(
    source_id: str,
    url: str,
    *,
    sources: tuple[OfficialSource, ...] | None = None,
    resolver: Resolver | None = None,
    connection_factory: ConnectionFactory | None = None,
    max_bytes: int = MAX_DOWNLOAD_BYTES,
    timeout: float = 8.0,
    max_redirects: int = MAX_REDIRECTS,
) -> FetchedDocument:
    """Fetch one allow-listed public document with strict redirect and size limits.

    This function is deliberately synchronous and bounded. It sends only GET,
    follows at most three redirects by default, accepts PDF/HTML content types,
    disables compression, and returns bytes plus integrity metadata. It never
    persists data or changes a vacancy's review/publication state.
    """
    if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or not 1 <= max_bytes <= MAX_DOWNLOAD_BYTES:
        raise SafeFetchError(f"max_bytes must be between 1 and {MAX_DOWNLOAD_BYTES}.")
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 < timeout <= 30:
        raise SafeFetchError("timeout must be greater than 0 and no more than 30 seconds.")
    if not isinstance(max_redirects, int) or isinstance(max_redirects, bool) or not 0 <= max_redirects <= MAX_REDIRECTS:
        raise SafeFetchError(f"max_redirects must be between 0 and {MAX_REDIRECTS}.")

    if sources is None:
        from app.source_registry import load_source_registry

        sources = load_source_registry()
    # Fail early for unknown source IDs, before parsing or resolving any URL.
    try:
        get_source(source_id, sources)
    except KeyError as exc:
        raise SafeFetchError(f"Unknown official source ID: {source_id}.") from exc

    resolve = resolver or socket.getaddrinfo
    make_connection = connection_factory or (
        lambda host, ip, request_timeout: _PinnedHTTPSConnection(host, ip, request_timeout)
    )

    original_url = url
    current_url = url
    visited: set[str] = set()

    for redirect_number in range(max_redirects + 1):
        host, request_target = _validated_target(source_id, current_url, sources)
        if current_url in visited:
            raise SafeFetchError("Redirect loop detected.")
        visited.add(current_url)

        addresses = _resolve_public_addresses(host, resolve)
        connection: http.client.HTTPSConnection | None = None
        response = None
        try:
            # Pin the TCP connection to one validated address. Never let the
            # HTTP library perform a second DNS lookup for this hostname.
            connection = make_connection(host, addresses[0], float(timeout))
            connection.request(
                "GET",
                request_target,
                headers={
                    "User-Agent": _USER_AGENT,
                    "Accept": "application/pdf, text/html, application/xhtml+xml",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                },
            )
            response = connection.getresponse()

            if response.status in _REDIRECT_STATUSES:
                location = response.getheader("Location")
                if not location or len(location) > 2048:
                    raise SafeFetchError("Redirect response has no valid Location header.")
                if redirect_number >= max_redirects:
                    raise SafeFetchError("Maximum redirect count exceeded.")
                try:
                    current_url = urljoin(current_url, location)
                except ValueError as exc:
                    raise SafeFetchError("Redirect Location is malformed.") from exc
                continue

            if response.status != 200:
                raise SafeFetchError(f"Document server returned HTTP {response.status}.")

            content_type = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type not in _ALLOWED_CONTENT_TYPES:
                raise SafeFetchError(f"Unsupported document content type: {content_type or 'missing'}.")

            content_encoding = (response.getheader("Content-Encoding") or "identity").strip().lower()
            if content_encoding not in ("", "identity"):
                raise SafeFetchError("Compressed responses are not accepted.")

            content_length = response.getheader("Content-Length")
            expected_content_length: int | None = None
            if content_length is not None:
                content_length = content_length.strip()
                if not content_length.isdecimal():
                    raise SafeFetchError("Content-Length is invalid.")
                expected_content_length = int(content_length)
                if expected_content_length > max_bytes:
                    raise SafeFetchError("Document exceeds the configured download-size limit.")

            try:
                body = response.read(max_bytes + 1)
            except (OSError, http.client.HTTPException) as exc:
                raise SafeFetchError("Document body could not be read completely.") from exc
            if not isinstance(body, bytes):
                raise SafeFetchError("Document server returned a non-byte response body.")
            if len(body) > max_bytes:
                raise SafeFetchError("Document exceeds the configured download-size limit.")
            if expected_content_length is not None and len(body) != expected_content_length:
                raise SafeFetchError("Downloaded body length does not match Content-Length.")
            if not body:
                raise SafeFetchError("Document response is empty.")

            return FetchedDocument(
                source_id=source_id,
                original_url=original_url,
                final_url=current_url,
                content_type=content_type,
                content=body,
                size_bytes=len(body),
                content_sha256=hashlib.sha256(body).hexdigest(),
                retrieved_at=datetime.now(timezone.utc),
            )
        except SafeFetchError:
            raise
        except (OSError, ssl.SSLError, http.client.HTTPException, UnicodeError) as exc:
            raise SafeFetchError("Secure document request failed.") from exc
        finally:
            if response is not None:
                response.close()
            if connection is not None:
                connection.close()

    raise SafeFetchError("Maximum redirect count exceeded.")
