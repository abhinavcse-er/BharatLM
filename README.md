# BharatLM — Government Jobs Assistant

BharatLM is an open-source project to help Indian applicants discover government vacancies, understand official notifications, check eligibility, prepare application data, and navigate official application portals.

> **Honest scope:** this repository starts with a transparent job-assistant backend and an experimental language-model-from-scratch track. It does not claim to contain a trained foundation model. Training a capable LLM from scratch requires a large, legally usable corpus and substantial GPU compute; this project will begin with a small educational model and build toward it incrementally.

## Project goals

- Discover vacancies from verified official recruitment sources.
- Normalize notifications into a consistent job record with source URL and publication/deadline dates.
- Check age, education, domicile, category and other criteria using explicit rules.
- Explain the result in simple English/Hinglish, showing which rule caused a match or mismatch.
- Prepare a draft application checklist and user-approved form data.
- Keep the applicant in control: **no automatic final submission, fee payment, OTP handling, or bypassing CAPTCHA**.

## Architecture

```text
Official notices / APIs
        |
        v
Source adapters -> Normalized job records -> Search & filters
                                         |
Applicant profile -> Eligibility engine -+
                                         |
                                         v
                               Explanation / checklist API
                                         |
                            Optional BharatLM language layer
```

## Quick start

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API.

## API

- `GET /health` — service health.
- `GET /api/v1/jobs` — currently indexed jobs (initially empty).
- `POST /api/v1/eligibility/check` — evaluate a profile against a job's published criteria.

The initial version deliberately does not scrape arbitrary websites or invent vacancies. Official source adapters and verified job records will be added with source-specific tests.

## Repository layout

- `app/` — API, schemas, eligibility rules and source registry.
- `tests/` — automated tests.
- `research/` — from-scratch tokenizer/model experiments (planned).
- `data/` — local development data only; do not commit personal applicant documents.

## Roadmap

1. Reliable job schema, API and deterministic eligibility engine.
2. Official-source registry, ingestion adapters, deduplication and expiry checks.
3. Applicant profile with consent, privacy controls and document checklist.
4. Notification summarization with citations to the official PDF/page.
5. Small tokenizer + decoder-only Transformer educational implementation.
6. Evaluation, multilingual support and safe application assistance.

## Safety and privacy

Never commit Aadhaar, PAN, certificates, passwords, OTPs, signatures or other personal documents. Use official recruitment portals for final applications. Always verify dates, fees, eligibility and corrigenda in the original notification.

## License

MIT — see [LICENSE](LICENSE).
