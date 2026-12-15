# BharatLM Phase 2 — bilingual generation benchmark

## What this change delivers

Phase 2 begins with a reproducible evaluation gate before increasing model size or claiming better language ability.

- `research/benchmark_prompts.json` contains a small fixed smoke suite for English, Hindi and Hinglish prompts.
- `research/benchmark.py` loads a saved BharatLM checkpoint and generates one completion per prompt.
- Each completion records output length, unique-character ratio, repeated-trigram ratio and script ratios.
- The JSON report records checkpoint training metadata, seed, prompt count and limitations.

## Run

```bash
uv run --locked --group dev python -m research.benchmark \
  --checkpoint models/latest/bharatlm_dataset_v1.pt \
  --output artifacts/phase2-benchmark.json \
  --seed 42
```

## Validation

```bash
uv run --locked --group dev pytest -q
```

## Release gate and limitations

This is a smoke benchmark, not a quality leaderboard. Character-level diagnostics can flag empty, repetitive or script-mismatched output, but cannot establish factuality, grammar, instruction following or human-rated fluency. Before describing a new checkpoint as improved, compare it with the previous checkpoint using the same prompt-suite version and seed, then add independent human-reviewed evaluation data and blind ratings.

The current model remains a small educational baseline. This change does not retrain or deploy a new checkpoint, alter the production API, or claim that BharatLM is a production-ready assistant.
