# BharatLM — Government Jobs Assistant + English-first LLM research

BharatLM is an open-source project with two connected tracks:

1. A transparent government-vacancy assistant backend for source-backed job discovery and preliminary eligibility checks.
2. An educational English-first language-model implementation, including a small BPE tokenizer and decoder-only Transformer training pipeline.

> **Honest scope:** the Transformer is an educational baseline. This repository does not contain a pretrained foundation model. A useful large language model requires substantial legally usable data, compute, evaluation and safety work.

## Project goals

- Discover vacancies from verified official recruitment sources.
- Normalize notices into job records with source URLs and publication/deadline dates.
- Check age, education, domicile, category and other criteria using explicit rules.
- Explain matches and mismatches in plain English.
- Prepare application checklists and user-approved form data.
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

Authorized English text -> BPE tokenizer -> Decoder-only Transformer
                                      -> Training/evaluation -> Checkpoint
```

## Quick start: API

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the API.

## Train the English-first language model

```bash
python -m research.train --data data/sample.txt --steps 500 --tokenizer bpe
python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "The future of India"
```

The sample corpus is only a smoke-test dataset. It does not provide factual knowledge or meaningful English fluency. Read [research/README.md](research/README.md) before adding data.

## API

- `GET /health` — service health.
- `GET /api/v1/jobs` — indexed jobs (initially empty).
- `POST /api/v1/eligibility/check` — evaluate a profile against published criteria.

Job records must be sourced and verified; the initial version does not invent vacancies.

## Repository layout

- `app/` — API, schemas and eligibility rules.
- `tests/` — automated API, eligibility, tokenizer and model tests.
- `research/` — BPE/character tokenizers, Transformer, training and generation.
- `data/` — local development corpora only; do not commit personal applicant documents.

## Safety and privacy

Never commit Aadhaar, PAN, certificates, passwords, OTPs, signatures or other personal documents. Use official recruitment portals for final applications. Verify dates, fees, eligibility and corrigenda in the original notification. Use only data you have the right to train on, and evaluate memorization and harmful outputs before sharing checkpoints.

## License

MIT — see [LICENSE](LICENSE).
