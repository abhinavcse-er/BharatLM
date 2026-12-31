# Public recruitment-source recheck — 1 January 2027

This is a dated discovery snapshot based on public official pages checked on 1 January 2027. It is not a human registry sign-off, does not update `data/official_sources.json` verification dates, and does not create or approve vacancy records. Every actionable record still requires the complete primary notice, applicable corrigenda, field-level evidence and human review.

## Newly verified official issuing-authority pages

| Issuing authority | Official item | Dates / scale visible on official page | Safe interpretation |
|---|---|---|---|
| Delhi Subordinate Services Selection Board (DSSSB) | Advertisement 07/2026, dated 30 Dec 2026 | Applications open 7 Jan 2027 at 12:00 noon and close 5 Feb 2027 at 11:59 PM. The advertisement states 1,994 tentative vacancies across 25 posts. | Official DSSSB vacancy notice and PDF are primary evidence. The PDF says vacancy inputs are tentative and candidates must check the detailed recruitment rules. Do not infer eligibility across the 25 posts from the summary table. |
| Oriental Insurance Company Ltd. (OICL) | Direct Recruitment Administrative Officers (Scale I), exercise 2026; advertisement uploaded 29 Dec 2026 | 596 posts: 200 Generalist and 396 Specialist. Registration 29 Dec 2026–12 Jan 2027. | Official OICL careers page confirms the notice and links its registration portal. Specialist streams have distinct qualifications; do not represent all 596 as open to every graduate or CSE applicant. |
| National Bank for Financing Infrastructure and Development (NaBFID) | Analyst and Senior Analyst recruitment notices dated 30 Dec 2026 | Official careers page lists Analyst (full-term regular), Senior Analyst (full-term regular), and Senior Analyst (fixed-term contract). Application window shown as 31 Dec 2026–21 Jan 2027. | Three separate advertisements and employment types must remain distinct. Review each PDF for qualifications, experience, age, category rules and post counts before extraction. |
| NaBFID | Officer Analyst Grade application portal | Portal displays registration 31 Dec 2026–21 Jan 2027 for the Analyst advertisement. | Portal date corroborates the opening window, but the official advertisement remains authoritative for eligibility. |

## Existing discovery listings — date rollover check

The IBPS Other Ongoing Recruitments page was rechecked on 1 January 2027. The page lists the following dates:

- Bank of Maharashtra Generalist Officers (Scale II): closing date 31 Dec 2026 — treat as past as of this snapshot; do not show as open without a primary-source extension.
- CRNSSBL Junior Officers (Clerical Grade): closing date 31 Dec 2026 — treat as past unless the issuing authority publishes an extension.
- RCF Various Posts: closing date 2 Jan 2027.
- RCF Operator (Chemical) Trainee: closing date 6 Jan 2027.
- RCF Officer (Finance) E1 Grade: closing date 9 Jan 2027.
- NABARD Assistant Manager: closing date 11 Jan 2027.
- IPPB Junior Associate / Assistant Manager: closing date 10 Jan 2027.
- Canara Bank contractual engagements: closing date 14 Jan 2027.

IBPS is a discovery index for other recruiting organizations. Its listing is not a substitute for each organization's primary notice, and a listed closing date does not establish current availability if the primary portal or a corrigendum says otherwise.

UPSC's official public material also shows:

- Advertisement No. 15/2026: PIB announcement says the application window closes 1 Jan 2027. Verify the complete UPSC advertisement and current portal status before describing it as open; the closing time should be taken from the primary notice, not inferred from the PIB summary.
- CBI (DSP) LDCE 2027: UPSC Active Examinations lists the application deadline as 5 Jan 2027 at 6:00 PM. This is a limited departmental competitive examination, not a general open recruitment vacancy.

## Official evidence links

- DSSSB vacancy listing: https://dsssb.delhi.gov.in/dsssb-vacancies
- DSSSB Advertisement 07/2026 PDF: https://dsssb.delhi.gov.in/sites/default/files/DSSSB/circulars-orders/final_advertisement_07-2026_1.pdf
- OICL official careers page: https://orientalinsurance.org.in/careers
- OICL application portal: https://ibpsreg.ibps.in/oiclaoapr26/
- NaBFID official careers page: https://nabfid.org/careers/
- NaBFID Analyst application portal: https://ibpsreg.ibps.in/nabananov26/
- IBPS Other Ongoing Recruitments: https://www.ibps.in/recruitment/
- UPSC Active Examinations: https://www.upsc.gov.in/active-examinations/
- UPSC Advertisement 15/2026 PIB announcement: https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=2349229&lang=1&reg=3
- UPSC CBI (DSP) LDCE 2027 notice PDF: https://www.upsc.gov.in/uploads/2026/11/Notif-CBI-DSP-LDCE-2027-Engl-161226.pdf

## Ingestion and safety decisions

- No new host was added to `allowed_document_hosts`; this snapshot is not an allow-list security review.
- No `last_verified_on` field was changed. A dated public-page observation is not the registry's human metadata sign-off.
- No vacancy was inserted, approved or marked open.
- Do not combine OICL Generalist and Specialist criteria or the three NaBFID advertisements into a single eligibility profile.
- Keep extracted values separate from verified values; preserve the original PDF, URL, retrieval time, content hash, parser version and page-level evidence in any future candidate.
- Do not use applicant profiles, CVs, certificates or personal documents as model-training data.
- Application preparation must remain user-controlled. Never automate CAPTCHA, OTP, identity checks or payments, and require explicit applicant approval before final submission.

The next implementation step is a reviewed primary-notice fixture for one selected advertisement, followed by schema and field-level evidence tests. Do not convert this discovery snapshot directly into live vacancy data.
