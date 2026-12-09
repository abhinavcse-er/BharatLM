# Human review and notice provenance

This stage adds a typed record for an official-notice snapshot and a conservative
validation endpoint. It is deliberately **not** a crawler, PDF parser, reviewer
authentication system, job database, or publication API.

## Snapshot requirements

Each candidate records:

- the stable official-source ID and source page;
- the original document URL and final URL after redirects;
- retrieval and latest-check timestamps with explicit time zones;
- content type, byte size (maximum 10 MiB), SHA-256 and parser version;
- normalized post, organization, vacancy, dates, fees, age, education, domicile,
  category, application-link and explicitly unmodeled requirements;
- page-level evidence for each reviewed field; and
- candidate / approved / rejected state with an audit reviewer label and time.

The original and final URLs are checked independently against the source's exact
HTTPS host allow-list. A redirect is not trusted merely because its starting URL
was allowed. A regional RRB domain must be separately reviewed and registered.

## Explicit field dispositions

For approval, every key in REQUIRED_REVIEW_FIELDS needs a field review:

- extracted: a normalized value is present;
- not_stated: the reviewer checked the notice and recorded that it does not state
  the field; the normalized value must remain empty;
- not_applicable: the field does not apply to this notice; the normalized value
  must remain empty.

Each disposition needs at least one page number and a short excerpt or review
note. This makes missing age cut-offs, fees, dates and eligibility rules visible
instead of silently filling them with defaults. The post title and organization
must be explicitly extracted. Requirements that the current eligibility engine
cannot evaluate (for example, experience, professional registration, subject-
specific degrees, or post-specific physical standards) must be recorded in
unmodeled_requirements. Any such requirement forces the rule engine to return
needs_review rather than potentially_eligible.

## Bounded document downloader

The repository includes `app/safe_fetch.py`, a synchronous downloader for one
explicitly supplied URL at a time. It:

- accepts only HTTPS URLs on the selected source's exact host allow-list;
- revalidates every redirect and limits redirects, timeouts and response size;
- resolves DNS and rejects non-public destinations, then pins the connection to
  a validated address while retaining TLS hostname verification;
- accepts only PDF and HTML media types and rejects compressed responses; and
- returns the downloaded bytes, final URL, retrieval time, size and SHA-256.

It does **not** discover links, crawl portals, parse PDF/HTML into fields, persist
documents, authenticate reviewers, approve notices or publish vacancies. It
must be called only with a specific public document URL already identified for
review. Its tests use mocked DNS and HTTP connections; they do not prove that
any live recruitment portal is reachable or that a notice is genuine.

## Validation endpoint

POST /api/v1/notices/provenance/check accepts a NoticeProvenance JSON object
and returns review_gate_passed, freshness, age_seconds and issues.

- Approval requires all field dispositions, evidence, reviewer label and review
  timestamp, measured document size and SHA-256.
- The source must be checked within the default seven-day operational freshness
  window. The limit is configurable in Python and is not a legal definition of
  whether an application is open.
- The endpoint is read-only: it does not save a notice, set
  verified_official_source, add a vacancy, or make the record visible in jobs.
  review_gate_passed means only that the submitted metadata passed this gate; it
  does not prove that a vacancy is currently open or that any applicant is eligible.
- The API receives metadata, not document bytes. It checks the SHA-256 format and
  declared size but does not recompute the hash or independently measure the file.
  The downloader computes these values from bytes, but the current API does not
  bind an uploaded payload to that metadata.
- The official application URL is stored as extracted data but is not checked
  against the recruitment-source host allow-list. Do not auto-open or publish it
  until a separately reviewed application-portal allow-list exists.
- A corrigendum, cancellation or postponement must reference its related notice.
  Consumers must apply the update chain; they must not continue showing an
  original notice as current after a superseding update.

The reviewer label is **not authentication**. A production deployment must add
access control and an auditable reviewer identity before relying on approvals.
The downloader and validation endpoint are separate components today; no
automated ingestion-to-review-to-publication workflow is implemented.

## Still required before automated ingestion or publication

A future ingestion service must discover candidate links under a separately
reviewed policy, respect each site's terms and robots policy, use source-specific
rate limits, retain document snapshots, and detect changed versions. It must
not follow login, application, CAPTCHA, OTP or payment flows.

A separate publication workflow must re-check the primary issuer's latest page,
compare content hashes, process corrigenda/cancellations, and require a human
reviewer with authorization. Applicant profiles and personal documents must
never be placed in this notice corpus or used for model-training data.
