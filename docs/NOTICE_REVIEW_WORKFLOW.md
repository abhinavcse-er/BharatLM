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
  The future fetcher must compute both from the downloaded bytes. Candidate
  records may omit them, but they cannot pass the review gate.
- The official application URL is stored as extracted data but is not checked
  against the recruitment-source host allow-list. Do not auto-open or publish it
  until a separately reviewed application-portal allow-list exists.
- A corrigendum, cancellation or postponement must reference its related notice.
  Consumers must apply the update chain; they must not continue showing an
  original notice as current after a superseding update.

The reviewer label is **not authentication**. A production deployment must add
access control and an auditable reviewer identity before relying on approvals.

## Still required before any fetcher or publication

A future network fetcher must enforce redirect-by-redirect host checks, resolve
DNS safely and block private, loopback, link-local and reserved addresses at
connection time, defend against DNS rebinding, use timeouts and response-size
limits, and validate content types. It must not follow login, application,
CAPTCHA, OTP or payment flows. The present code does none of those network
operations and makes no vacancy claims.

A separate publication workflow must re-check the primary issuer's latest page,
compare content hashes, process corrigenda/cancellations, and require a human
reviewer with authorization. Applicant profiles and personal documents must
never be placed in this notice corpus or used as model-training data.
