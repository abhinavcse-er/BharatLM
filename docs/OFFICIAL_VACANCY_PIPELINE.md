# Official Vacancy Data Pipeline — Implementation Plan

## Why this is the next milestone

BharatLM's government-jobs API currently has an empty in-memory job collection. The next product milestone is to populate it only from verifiable recruitment notices, while preserving the original notice as the authority. This document defines the implementation boundary before adding live sources; it does not claim that live vacancy ingestion is already available.

## Non-negotiable data rules

1. A vacancy is publishable only when it has an official source URL and a recorded retrieval timestamp.
2. Never generate or infer vacancy counts, dates, fees, age limits, qualifications, category relaxations, or domicile rules.
3. Store the source's publication date separately from the time BharatLM retrieved it.
4. Preserve the original notice URL and, where practical, a checksum of the downloaded notice.
5. If a notice is unavailable, ambiguous, or superseded, mark the record for review instead of silently publishing it.
6. A corrigendum must be linked to the original notice and must not erase the audit trail.
7. Eligibility results remain preliminary rule-based guidance and must identify missing or unverified criteria.

## Proposed normalized vacancy record

| Field | Purpose |
|---|---|
| `id` | Stable internal identifier |
| `title` | Official post / recruitment title |
| `organization` | Recruiting department or organization |
| `source_url` | Canonical official notification URL |
| `source_name` | Official source label |
| `published_at` | Publication date stated by the source, if available |
| `retrieved_at` | UTC timestamp when BharatLM fetched the source |
| `application_start` | Verified opening date, nullable |
| `application_end` | Verified closing date, nullable |
| `vacancy_count` | Verified count, nullable |
| `qualification_text` | Verbatim or carefully normalized source requirement |
| `age_min`, `age_max` | Verified limits, nullable |
| `category_rules` | Explicitly sourced relaxation/rules, nullable |
| `domicile_rules` | Explicitly sourced domicile conditions, nullable |
| `notice_sha256` | Integrity fingerprint of the source document, nullable |
| `status` | `draft`, `needs_review`, `published`, `superseded`, or `withdrawn` |

Nullable means unknown—not zero, unrestricted, or not applicable.

## Delivery phases

### Phase 1 — Source registry and provenance
- Add a registry of official recruitment portals with organization, canonical domain, supported retrieval method, and review status.
- Reject non-HTTPS URLs and URLs outside the registered official domain allow-list.
- Record retrieval timestamp, response metadata, and notice checksum.
- Add tests for untrusted domains, missing source URLs, and duplicate notices.

### Phase 2 — Notice ingestion
- Implement one adapter at a time, starting with sources whose pages/documents are stable and publicly accessible.
- Parse only fields that can be tied to source text; leave uncertain fields null.
- Store raw notice metadata and normalized records separately.
- Detect duplicate notices and corrigenda without deleting history.

### Phase 3 — Review and publication
- New or changed records enter `needs_review`.
- Publish only after required fields and source links pass validation.
- Expose source name, notice link, retrieval time, and last verification state in the API.
- Add a scheduled refresh with bounded requests, timeouts, retry/backoff, and a clear failure state.

### Phase 4 — Applicant experience
- Add filters for qualification, location/domicile, age band, category, and closing date.
- Show why a rule matched, failed, or could not be checked.
- Add deadline reminders only after the underlying dates have been verified.
- Keep final application submission and payment on the official portal, under applicant control.

## Acceptance criteria

- No public vacancy record can exist without a valid official source URL.
- Unknown criteria remain null and are never treated as unrestricted.
- Every record exposes source provenance and retrieval time.
- A changed notice creates an auditable revision and can be marked superseded.
- Tests cover malformed notices, missing fields, duplicate records, untrusted domains, and corrigenda.
- The public API returns an empty list rather than fabricated sample vacancies when no verified source data exists.

## Current status

The repository now has SQLite-backed notice snapshots, authenticated admin review endpoints, append-only review audit events, and a public jobs endpoint that exposes approved notices only. This does not mean a live source adapter, automated scheduled ingestion, PDF field extraction, persistent production hosting volume, or applicant deadline reminders are complete. See [NOTICE_REVIEW_WORKFLOW.md](NOTICE_REVIEW_WORKFLOW.md) for environment setup and limitations.
