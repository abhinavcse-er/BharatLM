# BharatLM Dataset v1

**Status: pipeline and provenance rules ready; production corpus not yet populated.**

Dataset v1 is intended to become the first reproducible, source-tracked training corpus for BharatLM. It is not a claim that the current sample files form a real training dataset.

## Candidate source

### AI4Bharat IndicCorp v2

- Dataset card: https://huggingface.co/datasets/ai4bharat/IndicCorpV2
- Research paper: https://aclanthology.org/2023.acl-long.693/
- The dataset card describes it as pretraining data for research covering 24 languages and states that the datasets created for the work are released under CC0.
- The Hugging Face dataset viewer currently reports an estimated 275 GB corpus. That is far too large to clone into this Git repository or fetch as a complete corpus in an ordinary GitHub-hosted CPU workflow.

**Decision:** candidate for a later, carefully bounded language-shard pilot. Do not download or redistribute the full corpus through this repository. Before adding any shard, inspect the exact files, source provenance, current license terms and attribution requirements, then record the reviewed scope in `data/sources.json`.

### Samanantar — not included in v1 at this stage

The Hugging Face dataset card currently labels Samanantar as CC-BY-NC-4.0, while AI4Bharat's project page describes a CC0 waiver for the packaging and also says the underlying texts are not owned by the project. Because the available license descriptions are not aligned and the non-commercial restriction would conflict with the project's permissive training policy, it is excluded pending a clear source-level rights review.

## v1 acceptance criteria

- Every training document has a matching manifest record.
- Source URL and exact license URL are recorded.
- License is on the repository allowlist.
- A human has reviewed the terms for the intended ML use and recorded reviewer/date.
- The language tag is recorded for every document.
- Duplicate removal and document-level splitting are reproducible.
- A dataset report contains per-language counts, provenance and a SHA-256 fingerprint.
- Sample fixtures are kept outside `data/raw/` and can never be marked as training-eligible.

## Current state

`data/sources.json` is intentionally empty. The two earlier example texts were moved to `tests/fixtures/dataset_sample/`; they are only pipeline fixtures and are not represented as licensed data.

The next data milestone is to select a small, license-reviewed source subset and add its actual text plus complete provenance. Do not label Dataset v1 as ready for model training until that step has passed.
