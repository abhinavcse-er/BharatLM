# Human review, persistence and notice provenance

BharatLM stores official-notice candidates in SQLite, protects reviewer operations with
a server-side bearer secret, and keeps an append-only decision audit. A notice is
public only after the authenticated review endpoint passes the existing evidence,
official-host and freshness checks.

## Storage and deployment

- The default database is `data/bharatlm.sqlite3`.
- Set `BHARATLM_DATABASE_PATH` to an absolute path on a persistent mounted volume
  in production. SQLite uses foreign keys, WAL mode and a busy timeout.
- Set `BHARATLM_ADMIN_TOKEN` to a long, random secret in the hosting provider's
  secret/environment settings. Never commit it or expose it to browser code.
- Every admin request also supplies `X-Reviewer-ID`; it is recorded in the audit
  trail. This is an audit label, not a separate identity provider. Anyone holding
  the shared bearer secret can submit that label, so use the token only for a
  trusted small admin group. Per-user identity/role management is a later step.
- Do not enable admin operations on an ephemeral filesystem. Render's free web
  service filesystem is not a durable database volume; use a persistent disk or
  a managed database before production use. Back up the database and protect the
  backup as operational data.

## Authenticated review API

All `/api/v1/admin/*` endpoints require:

```http
Authorization: Bearer <BHARATLM_ADMIN_TOKEN>
X-Reviewer-ID: reviewer-handle
```

- `POST /api/v1/admin/notices` stores a `candidate` snapshot. It cannot approve
  or publish a notice.
- `GET /api/v1/admin/notices?status=candidate` lists the review queue.
- `POST /api/v1/admin/notices/{notice_id}/review` accepts
  `{"decision":"approved"}` or `{"decision":"rejected","note":"..."}`.
- `GET /api/v1/admin/notices/{notice_id}/audit` returns the ordered audit events.
- Duplicate notice IDs return HTTP 409. A notice can transition only once from
  candidate, preventing silent replacement of its review history.
- Admin routes fail closed with HTTP 503 if `BHARATLM_ADMIN_TOKEN` is unset.

Approval re-validates every required field disposition and evidence reference,
the exact official HTTPS host allow-list, document hash/size metadata, timestamps
and the seven-day freshness window. A stale or incomplete notice remains private.
The API accepts notice metadata, not document bytes; the ingestion operator must
compute size and SHA-256 from the retained source document before review.

## Public API

`GET /api/v1/jobs` returns only approved records and includes the original notice
URL, source ID, retrieval time, latest source-check time and SHA-256. It returns an
empty list when no notice has passed review. Eligibility guidance remains
preliminary and cannot override additional requirements recorded in the notice.

## Notice snapshot requirements

Each candidate records the stable official-source ID and source page, original
and final document URLs, timezone-aware retrieval/check timestamps, content type,
size (maximum 10 MiB), SHA-256, parser version, normalized recruitment fields,
page-level evidence, and candidate/approved/rejected state.

Original and final URLs are checked independently against the source's exact
HTTPS host allow-list. A redirect is not trusted merely because its starting URL
was allowed. Regional RRB domains must be separately reviewed and registered.

## Explicit field dispositions

Every key in `REQUIRED_REVIEW_FIELDS` needs a field review before approval:

- `extracted`: a normalized value is present;
- `not_stated`: the reviewer checked the notice and recorded that it does not
  state the field; the normalized value remains empty;
- `not_applicable`: the field does not apply; the normalized value remains empty.

Each disposition needs at least one page number and a short excerpt or review note.
The post title and organization must be explicitly extracted. Requirements that
the current eligibility engine cannot evaluate (for example, experience,
professional registration, subject-specific degrees, or post-specific physical
standards) must be recorded in `unmodeled_requirements`. Such requirements force
the rule engine to return `needs_review` rather than `potentially_eligible`.

## Bounded document downloader

The repository includes `app/safe_fetch.py`, a synchronous downloader for one
explicitly supplied URL at a time. It accepts only HTTPS URLs on the selected
source's exact host allow-list; revalidates redirects; limits redirects, timeouts
and response size; resolves DNS and rejects non-public destinations; pins the
connection to a validated address while retaining TLS hostname verification;
accepts PDF/HTML media types; and returns bytes, final URL, retrieval time, size
and SHA-256.

It does not crawl portals or parse notices into normalized fields. Discovery
returns candidate links only; it never auto-approves or publishes them. Respect
source terms and robots policy, use bounded source-specific request rates, and
never follow login, application, CAPTCHA, OTP or payment flows.

## Important limitations

- The API receives metadata, not document bytes. It validates SHA-256 format and
  declared size but cannot recompute the hash unless the retained file is supplied
  to a trusted ingestion process.
- The official application URL is extracted data; it is not independently checked
  against a separately reviewed application-portal allow-list. Do not auto-open it.
- A corrigendum, cancellation or postponement must reference its related notice.
  Consumers must apply the update chain and must not keep showing a superseded
  original as current.
- The current shared bearer token plus reviewer label is suitable only for a
  trusted small operator group. A multi-user production deployment needs a real
  identity provider, per-user roles, token rotation and operational secret controls.
- SQLite on ephemeral hosting storage is not durable. Configure a persistent
  volume or migrate the store to a managed database before live production data.
- Applicant profiles and personal documents must never be placed in this notice
  corpus or used for model-training data.
