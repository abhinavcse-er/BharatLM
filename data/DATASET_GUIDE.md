# BharatLM Dataset v1 — source and preparation guide

The raw corpus directory is reserved for source texts that have been reviewed for the intended model-training use. The sample documents used to test the pipeline live under `tests/fixtures/dataset_sample/` and must never be copied into the production corpus.

## Add a source

1. Put one UTF-8 `.txt` document in `data/raw/`.
2. Add exactly one matching entry to `data/sources.json`.
3. Record the original source URL, exact license URL, language tag, attribution, review date and reviewer.
4. Read the terms that apply to the actual text. Set `reviewed_for_ml` to `true` only after a human has checked that the intended ML use is permitted.
5. Keep a copy of the source terms or a stable URL for later audits. A permissive license badge on a hosting page is not, by itself, proof that every underlying text is covered.

The current allowlist is `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, and `PUBLIC-DOMAIN`. Non-commercial licenses are intentionally excluded. The allowlist is a project policy gate, not legal advice or independent license verification.

Example entry (replace every value with real, checked metadata):

```json
{
  "file": "hindi_open_text_001.txt",
  "title": "Exact source title",
  "url": "https://publisher.example/source",
  "license": "CC0-1.0",
  "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
  "language": "hi",
  "attribution": "Provider and source attribution",
  "reviewed_for_ml": true,
  "reviewed_on": "2026-11-29",
  "reviewed_by": "github-user"
}
```

Do not copy this example as a real source entry. `reviewed_for_ml` is a human attestation; the script cannot decide whether a source's terms are legally sufficient.

## Run the GitHub workflow

Open **Actions → Prepare BharatLM Dataset v1 → Run workflow**.

- Leave `sample_mode` unchecked for a real corpus. The manually dispatched workflow reads only `data/raw/*.txt` and requires matching, reviewed source records.
- Tick `sample_mode` only to test the pipeline. It reads from `tests/fixtures/dataset_sample/` and uploads a separate `bharatlm-sample-smoke-test` artifact.
- Pushes that change the preparation code or test fixtures automatically run the sample smoke test. Adding real corpus files or editing the manifest does not auto-run sample mode; manually dispatch the workflow to validate the real corpus.
- A successful real-data run uploads `bharatlm-dataset-v1`, including `train.txt`, `validation.txt`, and `dataset_report.json`.

## What preparation does

- Checks manifest schema, file-to-source matching, HTTPS source/license links, language tags and the declared license allowlist.
- Requires a human review attestation for ML use.
- Normalizes whitespace while preserving paragraph boundaries.
- Removes exact duplicate documents.
- Creates a deterministic document-level train/validation split.
- Reports per-language document counts, provenance and a reproducible dataset SHA-256 fingerprint.

The output report records declared metadata and human attestations. It does not independently verify source ownership, underlying third-party rights, privacy, or whether every downstream use is permitted. Keep independent evaluation data separate from the training corpus.
