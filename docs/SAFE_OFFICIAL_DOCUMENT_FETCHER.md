# Bounded official-document fetcher

**Implementation:** [app/safe_fetch.py](../app/safe_fetch.py)  
**Tests:** [tests/test_safe_fetch.py](../tests/test_safe_fetch.py)  
**Source allow-list:** [data/official_sources.json](../data/official_sources.json)

## Scope

The fetch_official_document function downloads one caller-supplied public URL for a known source ID. It is not a crawler, vacancy parser, reviewer-authentication system, database writer, or publication endpoint. A successful download only returns bytes and integrity metadata; it does not approve a notice or establish that an application is open.

The caller must still preserve the original notice, inspect the source page and all corrigenda, create field-level evidence, and obtain human review before a vacancy can be published.

## Network boundary

- Only absolute HTTPS URLs on the source's exact host allow-list are accepted.
- User-info, IP-literal URLs, fragments, control characters, backslashes and non-standard ports are rejected.
- Every redirect is treated as a new untrusted URL and rechecked against the same source allow-list.
- At most three redirects are followed. Redirects to a regional RRB or another unregistered host fail closed.
- DNS is resolved before each request. If any returned address is private, loopback, link-local, multicast, reserved, unspecified or otherwise non-global, the entire DNS answer is rejected.
- The TCP socket connects directly to one validated IP from that DNS answer. The HTTP/TLS hostname remains the original allow-listed host, preserving SNI and certificate hostname verification. This avoids a second hostname lookup between validation and connection.
- Proxy environment variables are not consulted by this direct socket implementation.
- Only GET is sent. No cookies, authorization, form submissions, CAPTCHA, OTP, identity or payment endpoints are used.

## Response limits

- Connection/read timeout: 8 seconds by default; caller cannot raise it above 30 seconds.
- Maximum body size: 10 MiB; caller cannot raise the limit.
- Only application/pdf, text/html and application/xhtml+xml are accepted.
- Compression is disabled and non-identity Content-Encoding is rejected to avoid decompression expansion.
- Content-Length is validated before reading when present; the body is also read with a one-byte-over-limit sentinel.
- Empty bodies and non-200 final responses are rejected.
- The returned record includes original/final URL, content type, retrieval timestamp, byte count and SHA-256 of the exact downloaded bytes.

## Operational cautions

1. This is a synchronous single-document fetch. Do not call it in a request handler without moving the work to a bounded background job or worker.
2. DNS pinning and TLS verification are implemented in the transport itself. Do not replace the connection factory with a client that performs its own unpinned DNS lookup in production.
3. The current registry intentionally includes only a few exact official hosts. Add a regional host only after independent verification; never use suffix matching such as endswith('gov.in').
4. A trusted host can still serve an irrelevant, maliciously changed, or stale file. Validate the document's content, source page, date, corrigenda and notice identity separately.
5. The fetcher does not persist the document. A future storage layer must use private storage, content-addressed integrity checks, retention controls and a separate authenticated review workflow.
6. This implementation has unit tests with injected DNS and connection fakes. Before enabling production network ingestion, add an isolated integration test environment and independent security review of the runtime/network boundary.

## Safe extension checklist

Before adding concurrency, crawling or persistence, require explicit per-source policy, bounded queue sizes, rate limits, retry budgets, cancellation, audit logs without applicant PII, immutable document versions, and a reviewer-controlled publication state machine. Never fetch applicant-submitted URLs with this privileged source-fetch path.
