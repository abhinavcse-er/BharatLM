# BharatLM — Government Jobs Assistant

BharatLM helps Indian applicants discover government vacancies, understand official notifications, check eligibility, prepare application data, and navigate official application portals.

> **Honest scope:** this repository contains a transparent job-assistant backend and an educational language-model-from-scratch track. The tiny Transformer is a learning baseline, not a trained foundation model. A useful large LLM requires substantial legally usable data, compute, evaluation and safety work.

## Project goals

- Discover vacancies from verified official recruitment sources.
- Normalize notices into job records with source URLs and publication/deadline dates.
- Check age, education, domicile, category and other criteria using explicit rules.
- Explain matches and mismatches in simple English/Hinglish.
- Prepare an application checklist and user-approved form data.
- Keep applicants in control: **no automatic final submission, fee payment, OTP handling, or CAPTCHA bypass**.

## Architecture

```text
Official notices / APIs
        |
Source adapters -> Normalized job records -> Search & filters
                                         |
Applicant profile -> Eligibility engine -+
                                         |
                         Explanation / checklist API
                                         |
                         Optional BharatLM language layer
```

## Quick start: job assistant API

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API.

## Train the educational language model

The `research/` folder now includes a character tokenizer, causal decoder-only Transformer, training loop and generation script.

```bash
pip install -r requirements.txt
python -m research.train --data data/sample.txt --steps 2000
python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "Bharat"
```

The sample corpus is only a smoke-test dataset. It does not provide factual knowledge or meaningful Hindi/English fluency. Read [research/README.md](research/README.md) before adding data.

## API

- `GET /health` — service health.
- `GET /api/v1/jobs` — indexed jobs (initially empty).
- `POST /api/v1/eligibility/check` — evaluate a profile against published criteria.

The initial version does not scrape arbitrary websites or invent vacancies. Official source adapters and verified job records will be added with source-specific tests.

## Repository layout

- `app/` — API, schemas, eligibility rules and source registry.
- `tests/` — automated tests.
- `research/` — tokenizer, Transformer, training and generation experiments.
- `data/` — local development corpora only; never commit personal applicant documents.

## Roadmap

1. Reliable job schema, API and deterministic eligibility engine.
2. Official-source registry, ingestion adapters, deduplication and expiry checks.
3. Applicant profile with consent, privacy controls and document checklist.
4. Notification summarization with citations to official PDF/pages.
5. Small tokenizer + decoder-only Transformer baseline.
6. Hindi/English corpus pipeline, evaluation and model improvements.
7. Safe application assistance with user confirmation at every consequential step.

## Safety and privacy

Never commit Aadhaar, PAN, certificates, passwords, OTPs, signatures or other personal documents. Use official recruitment portals for final applications. Verify dates, fees, eligibility and corrigenda in the original notification. Use only data you have the right to train on, and evaluate memorization and harmful outputs before sharing checkpoints.

## License

MIT — see [LICENSE](LICENSE).
