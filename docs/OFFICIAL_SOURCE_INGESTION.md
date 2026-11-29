# Official recruitment source registry and ingestion policy

**Registry:** [`data/official_sources.json`](../data/official_sources.json)  
**Validation code:** [`app/source_registry.py`](../app/source_registry.py)

## What is included

The first curated discovery set contains:

- Staff Selection Commission (SSC)
- Union Public Service Commission (UPSC)
- Institute of Banking Personnel Selection (IBPS)
- Bihar Public Service Commission (BPSC)
- Employment News / Rozgar Samachar
- Railway Recruitment Board (RRB) official website directory

The source list was checked against the linked official pages on 30 November 2026. It is a starting allow-list, not evidence that a vacancy is currently open. Employment News is a secondary discovery publication; every lead from it must be traced to the issuing department's primary notice. The RRB entry is a directory only: regional RRB domains are not implicitly trusted and must be verified individually before being added.

## Current implementation boundary

This change does **not** crawl the portals, download PDFs, extract vacancies, or create job records. It provides:

1. Stable source IDs and discovery URLs.
2. Exact HTTPS host allow-lists.
3. A small validation function for candidate document URLs.
4. Tests for HTTP, credentials, non-standard ports, lookalike domains and unlisted regional hosts.

A URL passing the allow-list check is only a candidate document. It is not a verified vacancy and must not be shown as an open job.

## Requirements before enabling automated fetching

A future fetcher must:

- Use only public pages and documents, respect each site's terms and robots policy, and avoid login, registration, application, CAPTCHA, OTP and payment flows.
- Revalidate every redirect target against the same exact-host allow-list. Never follow arbitrary off-domain links.
- Block private, loopback, link-local and reserved IP destinations after DNS resolution; defend against DNS rebinding and SSRF.
- Set connection/read timeouts and strict response-size limits; accept only expected HTML/PDF content types.
- Store the source ID, original URL, final URL, retrieval timestamp, HTTP metadata, SHA-256 content hash and parser version.
- Deduplicate by canonical URL and content hash while preserving changed versions.
- Treat corrigenda, postponements, cancellations and revised vacancy tables as first-class updates linked to the original notice.
- Keep extracted values separate from verified values. Record field-level evidence/page references and extraction confidence.
- Require a human reviewer to confirm post name, organization, vacancies, publication date, application dates, age cut-off, age relaxations, qualifications, domicile/category rules, fees and official application URL before publication.
- Recheck the primary issuer's page before marking an application window open. Never infer an open deadline from a search snippet or a third-party listing.

## Eligibility engine safety

The eligibility engine now treats absent age cut-off dates and absent qualification criteria as unknown rather than assuming the application closing date or a default minimum age. Missing applicant domicile/category/marks produce review warnings when the notice requires them. Exact education-level marks are used; the engine does not substitute diploma marks for graduation marks or vice versa.

The result remains preliminary. The official notification and every applicable corrigendum control.
