# BharatLM product mission

## One-line mission

Build an original, from-scratch language model and use it to power a trustworthy Government Jobs Assistant that helps applicants discover vacancies, understand official notifications, check preliminary eligibility, prepare applications and track deadlines.

## Primary user problem

Government recruitment information is spread across many official portals and long notifications. Applicants can miss suitable vacancies, misunderstand eligibility conditions, or overlook deadlines and required documents. BharatLM should make that process easier while keeping every important claim traceable to an official source.

## Product workflow

1. Discover vacancies from official recruitment-board and government sources.
2. Parse and normalize notices into structured records with source URL, publication date and application dates.
3. Explain post details, qualifications, age criteria, relaxations, domicile/category conditions, fees and required documents.
4. Compare the notice against an applicant profile using explicit, testable rules; show reasons and uncertainty.
5. Prepare a personalized checklist and assist with form preparation using only applicant-approved data.
6. Track deadlines and notice updates, and link the applicant back to the official portal.

## Automation and applicant control

The product can automate discovery, extraction, matching, reminders and preparation. It must not bypass CAPTCHA, OTP, identity verification or payment controls. It must not submit an application or pay a fee without the applicant's explicit final approval on the official portal. Never claim that an application was submitted unless the official portal confirms it.

## Model strategy

- Build BharatLM itself: tokenizer, decoder-only Transformer, training, evaluation and inference.
- Do not replace the project's model with an API wrapper or silently route prompts to another hosted LLM.
- Current checkpoint is a small educational baseline. Do not describe it as a capable government-jobs assistant until it passes task-specific evaluations.
- Keep job facts and eligibility decisions grounded in official notices and deterministic, tested rules. Use model-generated explanations only with evidence and uncertainty clearly shown.
- Product language priority is English-first. Dataset v1 currently contains a small bilingual Hindi/English Wikidata subset; it is not evidence of language fluency.

## Quality gates before real-world use

- Official-source provenance and freshness for every vacancy.
- Tests for age cut-off dates, category relaxations, education equivalence, domicile and deadline boundaries.
- Evaluation set of real, legally usable recruitment notices with reviewed expected extractions.
- No fabricated vacancies, dates, fees, eligibility or source URLs.
- Privacy-by-design: collect only necessary profile fields; do not train on applicant profiles or uploaded personal documents.
- Clear warnings that eligibility output is preliminary and the official notification controls.

## Current implementation snapshot

The repository has an eligibility-rule engine, API scaffolding, a from-scratch Transformer training pipeline and a small Dataset v1 workflow. A curated official-source discovery registry now covers SSC, UPSC, IBPS, BPSC, Employment News and the RRB directory; it is manual-review-only and does not yet ingest or publish vacancies. Eligibility screening now treats missing age cut-off dates and missing criteria as unknown, with explicit review warnings. The vacancy catalogue is still empty and the latest checkpoint's generated text is not coherent enough for user-facing job guidance. Next engineering work must implement a safe, bounded document fetch/ingestion pipeline and a reviewed recruitment-notice evaluation set, while continuing model research separately.
