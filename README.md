# BharatLM — Government Jobs Assistant + English-first LLM research

<p align="center">
  <img src="https://img.shields.io/badge/Project-BharatLM-2563eb?style=for-the-badge" alt="BharatLM project" />
  <img src="https://img.shields.io/badge/Language-English--first-0f766e?style=for-the-badge" alt="English first" />
  <img src="https://img.shields.io/badge/Model-From--scratch%20research-7c3aed?style=for-the-badge" alt="From scratch research" />
</p>

<p align="center">
  <a href="https://github.com/abhinavcse-er/BharatLM/actions/workflows/tests.yml"><img src="https://github.com/abhinavcse-er/BharatLM/actions/workflows/tests.yml/badge.svg" alt="Tests" /></a>
  <a href="https://github.com/abhinavcse-er/BharatLM/actions/workflows/codeql.yml"><img src="https://github.com/abhinavcse-er/BharatLM/actions/workflows/codeql.yml/badge.svg" alt="CodeQL" /></a>
  <a href="https://github.com/abhinavcse-er/BharatLM/actions/workflows/scorecard.yml"><img src="https://github.com/abhinavcse-er/BharatLM/actions/workflows/scorecard.yml/badge.svg" alt="OpenSSF Scorecard workflow" /></a>
  <a href="https://api.scorecard.dev/projects/github.com/abhinavcse-er/BharatLM"><img src="https://api.scorecard.dev/projects/github.com/abhinavcse-er/BharatLM/badge" alt="OpenSSF Scorecard" /></a>
  <img src="https://img.shields.io/github/license/abhinavcse-er/BharatLM" alt="MIT License" />
  <img src="https://img.shields.io/badge/Python-3.11-3776ab?logo=python&logoColor=white" alt="Python 3.11" />
  <img src="https://img.shields.io/github/stars/abhinavcse-er/BharatLM?style=social" alt="GitHub stars" />
  <img src="https://img.shields.io/github/forks/abhinavcse-er/BharatLM?style=social" alt="GitHub forks" />
  <img src="https://img.shields.io/github/last-commit/abhinavcse-er/BharatLM" alt="Last commit" />
  <img src="https://img.shields.io/github/issues/abhinavcse-er/BharatLM" alt="Open issues" />
  <img src="https://img.shields.io/github/issues-pr/abhinavcse-er/BharatLM" alt="Open pull requests" />
</p>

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

## Run and train directly from GitHub (no local PC setup)

You do not need to install Python or PyTorch on your own computer for the repository's smoke-training workflow.

1. Open the [Actions tab](https://github.com/abhinavcse-er/BharatLM/actions/workflows/train.yml).
2. Select **Manual CPU training (smoke test)**.
3. Click **Run workflow**, keep the default 500 steps, and start it.
4. When the run finishes, open the run's **Artifacts** section and download `bharatlm-smoke-checkpoint`.

5. Copy the successful training run ID from its URL (for example, the numeric ID at the end of the run URL).
6. Open the [Evaluate BharatLM checkpoint workflow](https://github.com/abhinavcse-er/BharatLM/actions/workflows/evaluate.yml), choose **Run workflow**, and paste that ID into `training_run_id`.
7. Download the `bharatlm-evaluation-report` artifact after the evaluation finishes. It contains validation loss/perplexity and a generated-text sample.

The evaluation uses the final 10% of the same tiny smoke-test corpus as a held-out segment. It is a pipeline check, not an independent benchmark or proof of language ability.

This uses GitHub-hosted CPU compute and the tiny checked-in sample corpus. It verifies that the training pipeline runs; it does **not** create a capable or knowledgeable LLM. The artifact is temporary (7-day retention). Larger training requires an authorized corpus and suitable compute.

## Optional local development

Python 3.10+:

```bash
pip install -r requirements.txt
pytest -q
python -m research.train --data data/sample.txt --steps 500 --tokenizer bpe
python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "The future of India"
```

For the API, run `uvicorn app.main:app --reload` and open `http://127.0.0.1:8000/docs`.

## Automated quality and security

- **Tests:** runs on pushes and pull requests.
- **CodeQL:** scans Python code for security-relevant patterns.
- **OpenSSF Scorecard:** checks repository security and maintenance practices.
- **Manual training:** starts a bounded CPU smoke-training job on demand.
- **Dataset v1:** requires per-file source metadata, exact license links, language tags and a human ML-use review attestation; removes exact duplicates; creates a deterministic document-level split; and reports per-language counts plus a dataset SHA-256 fingerprint. Unverified smoke-test fixtures are isolated from `data/raw/` and uploaded under a different artifact name.
- **Community health:** contribution guide, code of conduct, security policy, issue forms and pull-request template.

Workflow badges report actual workflow status; they may show no status until the first run completes.

## API

- `GET /health` — service health.
- `GET /api/v1/jobs` — indexed jobs (initially empty).
- `POST /api/v1/eligibility/check` — evaluate a profile against published criteria.

Job records must be sourced and verified; the initial version does not invent vacancies.

## Repository layout

- `app/` — API, schemas and eligibility rules.
- `tests/` — automated API, eligibility, tokenizer and model tests.
- `research/` — BPE/character tokenizers, Transformer, training, generation and corpus preparation.
- `data/` — tiny training smoke corpus, versioned source manifest, [Dataset v1 plan](data/DATASET_V1.md) and [dataset guide](data/DATASET_GUIDE.md); put only reviewed, authorized source text in `data/raw/`.
- `.github/workflows/` — test, CodeQL, Scorecard, manual training, evaluation and dataset preparation.

## Safety and privacy

Never commit Aadhaar, PAN, certificates, passwords, OTPs, signatures or other personal documents. Use official recruitment portals for final applications. Verify dates, fees, eligibility and corrigenda in the original notification. Use only data you have the right to train on, and evaluate memorization and harmful outputs before sharing checkpoints.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).
