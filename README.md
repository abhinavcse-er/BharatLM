# BharatLM — Government Jobs Assistant + Hindi–English LLM research

<p align="center">
  <img src="https://img.shields.io/badge/Project-BharatLM-2563eb?style=for-the-badge" alt="BharatLM project" />
  <img src="https://img.shields.io/badge/Language-Hindi%20%2B%20English-0f766e?style=for-the-badge" alt="Hindi and English" />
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
2. An educational Hindi–English language-model research track, including a bilingual Wikidata entity-description subset, a BPE tokenizer and a decoder-only Transformer training pipeline.

> **Honest scope:** the Transformer is an educational baseline. This repository does not contain a pretrained foundation model. A useful large language model requires substantial legally usable data, compute, evaluation and safety work.

## What BharatLM is being built for

**BharatLM's primary product goal is a Government Jobs Assistant powered by a language model built by this project itself.** It is meant to help people find suitable government vacancies and move through the application process with less confusion—not to be a generic chatbot.

The intended workflow is:

1. **Find jobs:** discover relevant government vacancies from official recruitment websites and notifications.
2. **Understand notices:** extract post name, department, vacancies, dates, fees, age limits, qualifications, domicile/category rules and official links.
3. **Match the applicant:** compare a user's voluntarily provided profile with each notice and explain eligibility, possible mismatches and missing information.
4. **Prepare the application:** create a document/checklist of required information and help the applicant fill forms accurately, with their review.
5. **Track deadlines:** highlight opening dates, closing dates, exam/admit-card updates and source changes, always linking to the official notice.
6. **Keep the applicant in control:** never invent vacancies or eligibility rules. Never bypass CAPTCHA, OTP, identity checks or payment controls. The assistant may help prepare an application, but final submission and payment require the applicant's explicit confirmation on the official portal.

### The model's role

The long-term aim is to make the assistant's language understanding and explanations run on **BharatLM's own from-scratch model**, rather than quietly substituting an external hosted LLM. The current small Transformer is an early research baseline and is not yet capable of reliably performing these tasks. Until it passes task-specific evaluations, job extraction and eligibility decisions must remain transparent, testable software rules with official-source links—not claims that the model can already do them.

### Language direction

The product's initial language and model-development priority is **English-first**. The existing Dataset v1 is a small bilingual Hindi/English research subset; that does not mean the model is already fluent in either language. Hindi support can be expanded and evaluated deliberately as the project grows.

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

Wikidata structured data (CC0)
        -> Hindi/English entity labels + descriptions
        -> Provenance report + train/validation split
        -> BPE tokenizer -> Decoder-only Transformer
        -> Training metrics + checkpoint + generation preview
```

## BharatLM Studio — view model outputs

- **Dashboard:** https://abhinavcse-er.github.io/BharatLM/
- **Auto-publish workflow:** [Publish BharatLM model demo](https://github.com/abhinavcse-er/BharatLM/actions/workflows/publish-model-demo.yml).
- After a successful Dataset v1 training run, the workflow publishes the generated text, training metrics, dataset preview and run link to the dashboard. It does not expose the private checkpoint as a public web API or claim live interactive inference.
- For the already completed training run, open the publish workflow, choose **Run workflow**, and enter training run ID `46254940017`. Ensure **Settings → Pages → Build and deployment → Source** is set to **GitHub Actions** before the first deployment.

## BharatLM Dataset v1 — Hindi + English

The first bilingual corpus uses **Wikidata structured entity labels and descriptions** in English and Hindi. Wikidata's official licensing policy states that structured data is CC0. The builder does not ingest Wikipedia article prose or Wikimedia Commons media.

- Source/licence review: [Dataset v1 plan](data/DATASET_V1.md).
- Build workflow: [Build BharatLM Dataset v1](https://github.com/abhinavcse-er/BharatLM/actions/workflows/build-dataset-v1.yml).
- Training workflow: [Train BharatLM on Dataset v1](https://github.com/abhinavcse-er/BharatLM/actions/workflows/train-dataset.yml).

The dataset workflow fetches a bounded maximum of 600 records, requires at least 250 valid English/Hindi pairs, rejects malformed or non-Devanagari Hindi records, and produces 25-record shards. It writes a source manifest, query hash, retrieval timestamp, data-quality report, deterministic 90/10 document split and SHA-256 dataset fingerprint.

After the dataset build succeeds, the training workflow automatically downloads that exact artifact, checks the CC0 report and language pair, then trains with the separate `train.txt` and `validation.txt` files. Its `bharatlm-dataset-v1-model` artifact contains the checkpoint, tokenizer, metrics, dataset report and generation preview.

**Scope note:** these are aligned labels and entity descriptions for the same Wikidata item, not guaranteed literal translations or parallel sentence data. This is a small research subset, not a large language corpus or a production-ready foundation model. Source review is AI-assisted and is not represented as human legal sign-off.

### Restore the exact Dataset v1 files locally

The generated corpus is intentionally stored as a GitHub Actions artifact, not committed to the repository. Therefore, a fresh clone does not contain `artifacts/dataset/`; this is expected and does not mean the checkpoint is missing. Dataset artifacts have a limited retention period (30 days).

To restore the dataset used by a checkpoint, install and authenticate the [GitHub CLI](https://cli.github.com/), then run this from the repository root in Windows PowerShell:

```powershell
.scriptsestore_dataset.ps1 -RunId 51352388041
```

The script downloads the `bharatlm-dataset-v1` artifact from that workflow run and verifies the dataset fingerprint against `models/latest/training_metrics.json`, then verifies the exact UTF-8 train and validation file hashes before placing the files in `artifacts/dataset/`. It refuses to overwrite an existing directory or accept a mismatched artifact.

If that run's artifact has expired, open the [Build BharatLM Dataset v1 workflow](https://github.com/abhinavcse-er/BharatLM/actions/workflows/build-dataset-v1.yml), run it again, and use the new successful run ID. A newly built dataset may have a different fingerprint; it must not be paired with an older checkpoint unless the fingerprints match.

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

This legacy workflow uses GitHub-hosted CPU compute and the tiny checked-in sample corpus. It verifies that the training pipeline runs; it does **not** create a capable or knowledgeable LLM. Use the Dataset v1 workflow above for the bilingual corpus pipeline.

## Optional local development

Python 3.11+ with uv:

```bash
uv sync --locked --group dev
uv run --locked --group dev pytest -q
uv run --locked --group dev python -m research.train --data data/sample.txt --steps 500 --tokenizer bpe
uv run --locked --group dev python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "The future of India"
```

The committed `uv.lock` is the canonical, checksum-verified dependency graph. `requirements.txt` remains a compact PyPI audit input; CI installs from `uv.lock`.

For the API, run `uvicorn app.main:app --reload` and open `http://127.0.0.1:8000/docs`.

## Automated quality and security

- **Tests:** runs on pushes and pull requests.
- **CodeQL:** scans Python code for security-relevant patterns.
- **OpenSSF Scorecard:** checks repository security and maintenance practices; its workflow is pinned to full commit SHAs.
- **Python dependency security audit:** runs strict `pip-audit` and verifies the complete checksum-locked dependency graph in `uv.lock`.
- **Dataset v1:** builds a bounded CC0 Hindi–English Wikidata subset with source provenance, language checks, duplicate removal, deterministic split and SHA-256 fingerprint.
- **Dataset v1 training:** automatically trains from the successful dataset artifact with a separate validation corpus.
- **Manual smoke training:** remains available for the tiny checked-in sample corpus only.
- **Community health:** contribution guide, code of conduct, security policy, issue forms and pull-request template.

Workflow badges report actual workflow status; they may show no status until the first run completes.

## API

- `GET /health` — service health.
- `GET /api/v1/jobs` — approved notices only, with official-source provenance.
- `POST /api/v1/eligibility/check` — evaluate a profile against supplied published criteria.
- `POST /api/v1/notices/provenance/check` — validate notice provenance, field-level evidence and freshness without writing.
- `POST /api/v1/sources/bpsc/discover` — discover unapproved candidate links from the registry-controlled BPSC notification page.
- `/api/v1/admin/notices*` — authenticated candidate submission, review queue, approval/rejection and audit history. Requires server-side `BHARATLM_ADMIN_TOKEN` plus `X-Reviewer-ID`; see [the review workflow](docs/NOTICE_REVIEW_WORKFLOW.md).

The review API stores notice snapshots in SQLite (`data/bharatlm.sqlite3` by default). Set `BHARATLM_DATABASE_PATH` to a persistent mounted path before using production data. Do not use the default local/ephemeral path as a production database.

The eligibility engine returns `needs_review` whenever a notice contains additional requirements that are not yet represented by deterministic applicant-profile fields (such as experience or professional registration).

Job records must be sourced and verified; the initial version does not invent vacancies.

## BharatLM V2 quality work

The V2 research pipeline adds:
- A lossless UTF-8 byte-fallback subword tokenizer (`research/byte_subword_tokenizer.py`) so unseen Hindi/Unicode characters are never mapped to an unknown token.
- License/provenance-aware conversation preparation (`research/prepare_sft_data.py`).
- Assistant-response-only supervised fine-tuning (`research/train_sft.py`).
- Deterministic fixed-prompt output evaluation with human-review fields (`research/evaluate_chat.py` and `data/evaluation/v2/prompts.jsonl`).

See [BharatLM V2 training and evaluation](docs/BHARATLM_V2_TRAINING.md) for source formats, commands, GPU requirements and acceptance criteria. These are pipeline improvements, not evidence that a new checkpoint is already accurate. The current V1 checkpoint remains an educational baseline.

## Repository layout

- `app/` — API, schemas, conservative eligibility rules, official-source allow-list and notice-provenance gate.
- `data/official_sources.json` — curated government recruitment discovery entry points (manual review only; not a live vacancy feed).
- `data/evaluation/candidates/` — source-linked notice extraction seeds awaiting human review; never treated as live vacancies.
- `docs/NOTICE_REVIEW_WORKFLOW.md` — evidence, review and freshness requirements before any notice can be considered publishable.
- `tests/` — automated API, eligibility, tokenizer and model tests.
- `research/` — dataset builders, BPE/byte-subword/character tokenizers, Transformer, pretraining, assistant-only SFT, generation and evaluation.
- `data/` — tiny training smoke corpus, source manifest, [Dataset v1 plan](data/DATASET_V1.md) and [dataset guide](data/DATASET_GUIDE.md).
- `docs/` — [BharatLM V2 training and evaluation](docs/BHARATLM_V2_TRAINING.md), [official-source ingestion safeguards](docs/OFFICIAL_SOURCE_INGESTION.md), [branch protection setup](docs/BRANCH_PROTECTION.md) and [dependency security policy](docs/DEPENDENCY_SECURITY.md).
- `.github/workflows/` — Tests, CodeQL, Scorecard, pip-audit, dataset build, dataset training, and legacy smoke training/evaluation.

## Safety and privacy

Never commit Aadhaar, PAN, certificates, passwords, OTPs, signatures or other personal documents. Use official recruitment portals for final applications. Verify dates, fees, eligibility and corrigenda in the original notification. Use only data you have the right to train on, and evaluate memorization and harmful outputs before sharing checkpoints.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) and [SECURITY.md](SECURITY.md).

## License

MIT — see [LICENSE](LICENSE).


## Inference API checkpoint compatibility

The inference API loads the tokenizer named by the checkpoint metadata. It supports the legacy `bpe` and `char` tokenizers as well as the V2 `byte-subword` tokenizer, and rejects a checkpoint if its declared vocabulary size does not match the loaded tokenizer. The generation endpoint also accepts `do_sample=false` for deterministic greedy decoding. This decoding option does not improve model knowledge or translation ability; quality still depends on suitable training data, training and evaluation.

## Interactive BharatLM Studio

The GitHub Pages dashboard includes a prompt UI. Its inference service is hosted separately because GitHub Pages only serves static files.

### One-time model publication

1. Open [Publish BharatLM model demo](https://github.com/abhinavcse-er/BharatLM/actions/workflows/publish-model-demo.yml).
2. Select **Run workflow** on `main`.
3. Enter the successful training run ID (currently `46254940017`) and run it.
4. The workflow publishes the model checkpoint and tokenizer under `models/latest/` and deploys the dashboard.

### Deploy the inference API

1. Open [Render](https://render.com/) and choose **New → Blueprint**.
2. Connect this repository and select `render.yaml`.
3. Create the `bharatlm-inference` web service. The blueprint installs the CPU PyTorch wheel and starts the FastAPI app.
4. Wait until `https://bharatlm-inference.onrender.com/health` reports `"status":"ready"`.
5. Open [BharatLM Studio](https://abhinavcse-er.github.io/BharatLM/) and submit a prompt.

The free Render instance may sleep when idle, so the first request can take time. The API applies a small per-IP rate limit. The current model is a tiny educational checkpoint; it may generate incoherent text and is not a reliable assistant. Do not use it for high-stakes decisions.
