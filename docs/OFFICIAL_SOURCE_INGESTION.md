# Official recruitment source registry and ingestion policy

**Registry:** [`data/official_sources.json`](../data/official_sources.json)  
**Validation code:** [`app/source_registry.py`](../app/source_registry.py)  
**Bounded downloader:** [`app/safe_fetch.py`](../app/safe_fetch.py)  
**Downloader security notes:** [`docs/SAFE_OFFICIAL_DOCUMENT_FETCHER.md`](SAFE_OFFICIAL_DOCUMENT_FETCHER.md)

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

The source registry itself does **not** crawl portals, discover vacancies or create job records. A separate bounded single-document downloader is now available for explicit allow-listed URLs; it does not crawl, parse, approve or publish notices. It provides:

1. Stable source IDs and discovery URLs.
2. Exact HTTPS host allow-lists.
3. A small validation function for candidate document URLs.
4. Tests for HTTP, credentials, non-standard ports, lookalike domains and unlisted regional hosts.
5. A separate fetcher with per-redirect allow-list checks, DNS public-IP validation and connection pinning, TLS hostname verification, a 10 MiB cap, timeouts and strict content-type handling.

A URL passing the allow-list check is only a candidate document. It is not a verified vacancy and must not be shown as an open job.

## UPSC source adapter (Phase 4)

The first source-specific adapter exposes two fixed public listing pages on the
UPSC host:

- Examination notifications: `https://www.upsc.gov.in/exam-notification/`
- Recruitment-test notices: `https://www.upsc.gov.in/recruitment-tests/notice/`

Use `POST /api/v1/sources/upsc/discover` with one of these request bodies:

```json
{"page_type": "examinations"}
```

or

```json
{"page_type": "recruitment_tests"}
```

The endpoint does not accept a caller-supplied URL. It fetches only the selected
fixed page through the bounded SSRF-resistant downloader and discovers links
hosted on the exact registered UPSC domain. Returned links are candidates only:
they are not downloaded automatically, parsed into vacancy facts, stored,
approved, or published. A human operator must open the primary notice, verify
all required fields and corrigenda, capture page-level evidence and submit it
through the authenticated review API.

The adapter deliberately does not include `cms.upsc.gov.in`, the separate
recruitment-advertisement subdomain, or the UPSC application portal. Add those
only after independent official-domain verification and a separate allow-list
review. It also does not automate applications, logins, CAPTCHA, OTP, or payment.

The live UPSC listing page currently displays examination notification rows and
their application/document links. The Recruitment Tests > Notice page lists
advertisement number, vacancy number, title, upload date and document links.
The current implementation only discovers same-host links; it does not claim
to extract those table fields. Page structure may change, so monitor candidate
counts and review source health before relying on this adapter.


## BPSC source adapter

The BPSC adapter exposes `POST /api/v1/sources/bpsc/discover` and uses only
the BPSC `discovery_url` already recorded in the official-source registry.
It does not accept a caller-supplied URL. The configured URL is checked against
the exact HTTPS host allow-list before the bounded downloader fetches it.

The response contains same-host document-link candidates and page provenance.
Candidates are not downloaded, parsed into vacancy facts, stored, approved or
published automatically. A human reviewer must verify the primary notice and
submit field-level evidence through the authenticated review API. Non-HTML
responses are rejected. The adapter does not crawl beyond the single registered
listing page or follow application/login flows.


## SSC source adapter

The SSC adapter exposes `POST /api/v1/sources/ssc/discover` and uses the
fixed official Notice Board page:

- `https://ssc.gov.in/home/notice-board`

It does not accept a caller-supplied URL. The URL is checked against the
registered exact HTTPS host allow-list before the bounded downloader fetches
the page. The endpoint returns same-host document-link candidates with page
provenance; candidates remain unapproved and are never published automatically.
A human reviewer must inspect the primary notice, later corrigenda and
field-level evidence through the authenticated review workflow.

The adapter intentionally does not infer whether a notice is a vacancy
advertisement, result, answer key, admit-card update or corrigendum. The
SSC notice board contains all of these notice types, so link discovery is
only a candidate-generation step. A later notice classifier must preserve
the original notice title/date and must not mark every PDF as an open vacancy.
Non-HTML responses are rejected; the endpoint does not crawl pagination or
application/login flows.


## Requirements before enabling scheduled or bulk ingestion

The bounded fetcher only downloads one explicitly supplied URL. It does not discover links, schedule crawls, persist documents, or parse notices. Review [the downloader security notes](SAFE_OFFICIAL_DOCUMENT_FETCHER.md) before extending it.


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

## Source review snapshot — 23 December 2026

This is a dated public-page review, not a change to the registry's
`last_verified_on` field. That field records a human metadata review; a search
result or an automated page read must not silently be treated as that review.
The checks below establish that official entry points currently expose
recruitment-related material, not that every listing is a valid or open vacancy.

| Registry source | Evidence observed on 23 Dec 2026 | Review outcome |
|---|---|---|
| UPSC | The official examination-notification page footer says it was last updated 22 Dec 2026 and displays current examination rows, including CBI (DSP) LDCE 2027 and NDA/CDS (I) 2027. | Listing page reachable and current rows visible. The adapter still covers only its two fixed allow-listed pages; the separate CMS recruitment subdomain remains excluded. |
| IBPS | The official CRP Updates page lists updates dated 21 Dec, 19 Dec and 18 Dec 2026. | Listing page reachable and active. Each update must still be traced to its own primary notice. |
| BPSC | The official BPSC homepage lists a 72nd CCE notice dated 22 Dec 2026 and other December updates. | Listing page reachable and active. |
| Employment News | The official homepage shows job-highlight cards with deadlines in December 2026 and January 2027; its About page identifies the journal as a Ministry of Information and Broadcasting publication. | Secondary discovery source reachable. Do not publish a vacancy without the issuing authority's primary notice. |
| SSC | An official SSC-hosted notice PDF dated 1 Oct 2026 was discoverable, but the root portal could not be fetched by the web inspection tool in this review. | Partial evidence only; re-check the portal directly before changing its verification date or host policy. |
| RRB directory | An official RRB Chandigarh page and an official RRB-hosted recruitment-notice PDF were discoverable, but the configured directory URL could not be fetched in this review. | Partial evidence only. Regional RRB hosts remain untrusted until independently reviewed and allow-listed one by one. |

Evidence links:

- UPSC: https://www.upsc.gov.in/exam-notification/
- IBPS: https://www.ibps.in/index.php/crp-updates/
- BPSC: https://bpsc.bihar.gov.in/
- Employment News: https://employmentnews.gov.in/
- SSC official notice example: https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/notice_01102026.pdf
- RRB Chandigarh: https://www.rrbcdg.gov.in/

The search/page evidence is a discovery aid only. It is not a vacancy feed,
does not validate vacancy counts or eligibility, and does not supersede the
original notification or later corrigenda. No vacancy records or registry
verification dates were changed as part of this snapshot.

## Public source recheck — 25 December 2026

This is a dated discovery snapshot from the linked public official pages. It is not a human registry sign-off, does not update `last_verified_on`, and does not create or approve vacancy records.

| Official source | Latest relevant item visible in this recheck | Interpretation / next action |
|---|---|---|
| UPSC Active Examinations | Page reports last updated 24 Dec 2026. It lists CDS (I) 2027 and NDA/NA (I) 2027 with an application deadline of 24 Dec 2026, 6:00 PM, and CBI (DSP) LDCE 2027 with a deadline of 5 Jan 2027, 6:00 PM. | These are examination-cycle rows, not automatically job vacancies. Verify each original notification and deadline before presenting any action. |
| UPSC Recruitment Advertisements (CMS host) | The separate official CMS advertisements page shows Advertisement No. 16/2026 uploaded 24 Dec 2026, alongside No. 15/2026. | The CMS host is not currently in the adapter allow-list. Do not fetch or ingest it through the adapter until its official relationship, redirect behavior, document hosts and application links receive a separate security review. |
| IBPS PO/MT XVI | The official programme page lists a corrigendum and updated vacancies dated 24 Dec 2026. | Treat both as updates to the original CRP-PO/MT-XVI notice; preserve the notice chain and review the updated vacancy document before changing any structured job facts. |
| IBPS Specialist Officer XVI | The official programme page lists a corrigendum and updated vacancies dated 24 Dec 2026. | Treat as linked updates, not new standalone vacancies; require original-notice linkage and field-level review. |
| IBPS CRP Updates | The central updates page shows CRP-CSA-XVI corrigendum and updated vacancies dated 23 Dec 2026. | Retain the 23 Dec notice chain and verify the primary programme page/document before any record change. |
| BPSC | Official announcements show a 23 Dec 2026 interview-program item (Advt. 90/2025) and a 22 Dec 2026 72nd CCE notice. | These are notice/update candidates, not proof of a newly open application window. Review the original BPSC notice and any related corrigenda. |
| SSC Notice Board | The latest items surfaced in this recheck are dated 9 Dec 2026 and earlier. | No newer notice was established by this search. Recheck the official page directly before any source-health or registry-date change. |

Official discovery links:

- UPSC Active Examinations: https://www.upsc.gov.in/active-examinations/
- UPSC CMS Recruitment Advertisements: https://cms.upsc.gov.in/advertisements/
- IBPS PO/MT XVI: https://www.ibps.in/index.php/management-trainees-xvi/
- IBPS Specialist Officers XVI: https://www.ibps.in/index.php/specialist-officers-xvi/
- IBPS CRP Updates: https://www.ibps.in/index.php/crp-updates/
- BPSC official announcements: https://bpsc.bihar.gov.in/
- SSC Notice Board: https://ssc.gov.in/home/notice-board

No source allow-list, host trust rule, vacancy record, deadline, or eligibility field was changed from these search observations. The next engineering step is a separately reviewed official-domain/redirect assessment for the UPSC CMS host and explicit corrigendum-chain ingestion tests for IBPS; neither should be treated as approved ingestion yet.


## Public source recheck — 26 December 2026

This dated source snapshot records newly published official material. It is discovery and extraction evidence only; it does not update the source registry's human-verification dates, create an approved job record, or authorize automatic publication.

### UPSC Advertisement No. 16/2026

- The official UPSC recruitment-advertisements listing shows Advertisement No. 16/2026 uploaded on 24 December 2026.
- The official PDF states that the vacancies are published on 26 December 2026 and that applications open 14 January 2027 and close 3 February 2027 at 18:00.
- The notice describes two posts: Junior Scientific Officer (Psychology), Railway Board (3 vacancies), and Veterinary Officer, Development Department, Government of NCT of Delhi (14 vacancies).
- The Veterinary Officer notice explicitly lists 2 EWS vacancies and an upper age limit of 35 years for UR/EWS; it lists 40 years for SC and up to 10 years of PwBD relaxation. Its essential qualification includes a recognized veterinary qualification plus registration with a State Veterinary Council or Veterinary Council of India.
- The Junior Scientific Officer (Psychology) notice lists 3 UR vacancies, an upper age limit of 30 years for UR, up to 10 years of PwBD relaxation, a Master's degree in Psychology and two years of specified practical experience.
- The PDF states that eligibility in every respect is determined on the prescribed closing date. The complete notice and applicable instructions must be read before mapping this to a deterministic rule.

The extraction candidate is stored at [`data/evaluation/candidates/upsc_advt_16_2026.json`](../data/evaluation/candidates/upsc_advt_16_2026.json). It includes printed-page evidence references and explicit constraints against conflating desirable experience with essential experience or treating the candidate as an approved vacancy. Its status is `source_extracted_pending_independent_human_review`; it must not be ingested as a live job or used as a gold human-reviewed benchmark until a reviewer independently checks the complete PDF and records approval.

Official evidence:
- UPSC advertisement listing: https://www.upsc.gov.in/advertisements/
- UPSC Advertisement No. 16/2026 PDF: https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-Engl-241226.pdf
- PIB announcement dated 24 December 2026: https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2354783&lang=1&reg=1
- IBPS official homepage also lists PO/MT XVI and Specialist Officer XVI corrigenda dated 24 December 2026, and the CSA-XVI corrigendum dated 23 December 2026: https://www.ibps.in/

No host allow-list, source verification date, vacancy approval state, applicant data, or eligibility engine behavior was changed by this snapshot. The UPSC application portal remains an external official application destination; BharatLM must not automate identity verification, live-photo capture, OTP, CAPTCHA, payment or final submission.


## Public source recheck — 31 December 2026

This is a time-stamped discovery snapshot based on the public official pages checked on 31 December 2026. It is not a human registry sign-off, does not update `last_verified_on`, and does not create or approve vacancy records. Dates below are reproduced as displayed by the official discovery page; each primary recruiting authority's notice and any corrigendum must be checked before an actionable record is created.

| Official source | Item visible in the 31 Dec recheck | Safe interpretation |
|---|---|---|
| IBPS — Other Ongoing Recruitments | The listing displays Bank of Maharashtra Generalist Officers (Scale II) and CRNSSBL Junior Officers (Clerical Grade) with an end date of 31 Dec 2026; RCF Various Posts with 2 Jan 2027; RCF Operator (Chemical) Trainee with 6 Jan 2027; RCF Officer (Finance) E1 Grade with 9 Jan 2027; NABARD Assistant Manager with 11 Jan 2027; IPPB Junior Associate / Assistant Manager with 10 Jan 2027; and Canara Bank contractual engagements with 14 Jan 2027. | IBPS is a discovery listing for notices issued by other organizations. Do not treat the listing as the primary notice or infer qualifications, age, category rules, vacancy totals or application status from this table alone. The two 31 Dec dates require same-day primary-notice checks. |
| UPSC Advertisement No. 16/2026 | The official PDF says the application window opens 14 Jan 2027 and closes 3 Feb 2027 at 18:00. | This is a future application window as of this snapshot. Keep the existing extraction candidate pending independent human review; do not publish it as an approved vacancy. |
| UPSC Advertisement No. 15/2026 | PIB's official announcement dated 14 Dec 2026 says the application window closes 1 Jan 2027. | The PIB announcement is a discovery pointer. Verify the complete UPSC advertisement and any later update before presenting eligibility or application instructions. |

Official evidence checked:

- IBPS Other Ongoing Recruitments: https://www.ibps.in/index.php/recruitment/
- UPSC Advertisement No. 16/2026 PDF: https://www.upsc.gov.in/uploads/2026/12/AdvtNo-16-2026-Engl-241226.pdf
- PIB announcement for UPSC Advertisement No. 16/2026, dated 24 Dec 2026: https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2354783&lang=1&reg=1
- PIB announcement for UPSC Advertisement No. 15/2026, dated 14 Dec 2026: https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2349229&lang=1&reg=3

No vacancy records, source allow-list entries, host trust rules, registry verification dates, or eligibility fields were changed from this public-page recheck. Search/page observations are not substitutes for primary-notice review. Applicant records and personal documents remain excluded from model-training data.
