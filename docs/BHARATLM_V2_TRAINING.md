# BharatLM V2 — data, tokenizer, SFT and evaluation

This document defines a reproducible route from the current educational checkpoint to a better-tested, bilingual model. It does **not** claim that the current model is capable or that a future checkpoint will be accurate.

## Why V1 generation is weak

Dataset v1 is a small collection of bilingual Wikidata entity labels and descriptions. It is not a broad natural-language corpus and contains no conversational instruction-response training objective. The earlier checkpoint also used a character-oriented BPE vocabulary that maps unseen Unicode characters to `<unk>`. V1's 32-token context and small 2-layer model are useful for a pipeline demonstration, not for a general assistant.

## V2 stages

1. **Pretraining corpus:** collect lawful English and Hindi text from approved sources. Balance language token counts deliberately, retain source metadata, deduplicate documents, and create document-level train/validation splits. Do not include applicant profiles or personal application documents.
2. **Tokenizer:** the new `research/byte_subword_tokenizer.py` is a lossless UTF-8 byte-fallback experiment. It always includes all 256 byte values, then adds frequent byte n-grams. This guarantees unseen Unicode can still be encoded and decoded. It is not yet a replacement claim for SentencePiece; compare compression, speed and language coverage before selecting a production tokenizer.
3. **Pretraining:** use `research.train` with `--tokenizer byte-subword`. Use separate train and validation text files and a dataset report with a source fingerprint.
4. **Instruction fine-tuning:** prepare reviewed conversation JSONL with `research.prepare_sft_data`, then use `research.train_sft`. The loss mask supervises assistant response tokens and the end marker only; system/user prompt tokens are context, not targets.
5. **Evaluation:** run `research.evaluate_chat` against the fixed prompt pack. It uses deterministic greedy decoding and saves raw outputs plus empty human-review fields. A generated sample or lower loss is not an accuracy score.

## SFT data format

Input JSONL: one conversation per line.

```json
{"id":"example-001","source_id":"approved-source-a","language":"hi-en","messages":[{"role":"user","content":"Binary search kya hai?"},{"role":"assistant","content":"Binary search sorted data par kaam karta hai..."}]}
```

Allowed roles are `system` (optional and only first), `user`, and `assistant`. Messages must alternate user/assistant and end with an assistant response. Supported language tags are `en`, `hi`, `hi-Latn`, `hi-en`, and `mul`.

The source manifest is JSON:

```json
{
  "schema_version": 1,
  "dataset_version": "2026-12-23-v1",
  "sources": [
    {
      "source_id": "approved-source-a",
      "title": "Dataset title",
      "url": "https://publisher.example/dataset",
      "license": "CC-BY-4.0",
      "license_url": "https://creativecommons.org/licenses/by/4.0/",
      "attribution": "Required attribution text",
      "reviewed_for_ml": true,
      "privacy_reviewed": true,
      "contains_personal_data": false
    }
  ]
}
```

The preparer accepts only licenses already listed in `research.prepare_data.ALLOWED_LICENSES`, requires HTTPS source/license URLs, `reviewed_for_ml=true`, `privacy_reviewed=true`, and `contains_personal_data=false`. These are maintainer attestations, not automated PII detection or independent legal advice. A human must inspect the complete dataset/source, its license, attribution, non-commercial restrictions, redistribution terms, and privacy characteristics before creating the manifest. Do not mark a source reviewed merely to make the script pass. Never train on applicant profiles or personal application documents.

## Prepare and train

Prepare conversations after you have downloaded and reviewed the source files:

```bash
uv run --locked --group dev python -m research.prepare_sft_data \
  --input data/sft/conversations.jsonl \
  --source-manifest data/sft/sources.json \
  --output-dir artifacts/sft
```

First prepare a plain-text corpus. Put one UTF-8 `.txt` file per reviewed source in `data/raw/`, and provide a schema-version-2 manifest at `data/raw/sources.json` with a metadata entry for every file (see [Dataset Guide](../data/DATASET_GUIDE.md)):

```bash
uv run --locked --group dev python -m research.prepare_data \
  --raw-dir data/raw \
  --manifest data/raw/sources.json \
  --output-dir artifacts/corpus \
  --validation-ratio 0.1 --seed 42
```

The preparation report must show `training_eligible=true`, `sample_mode=false`, and a SHA-256 dataset fingerprint. Review the language balance and source terms before using the corpus. The preparer accepts UTF-8 text files; converting Parquet/Hugging Face datasets into those files is a separate source-specific acquisition step and must preserve provenance.

Pretrain a new checkpoint on approved corpus files (do not use the tiny `data/sample.txt` as real training data):

```bash
uv run --locked --group dev python -m research.train \
  --data artifacts/corpus/train.txt \
  --validation-data artifacts/corpus/validation.txt \
  --require-dataset-report \
  --steps 10000 --batch-size 4 --block-size 512 \
  --vocab-size 4096 --tokenizer byte-subword \
  --d-model 256 --n-heads 8 --n-layers 8 \
  --output artifacts/bharatlm_v2_pretrain.pt \
  --metrics-output artifacts/pretrain_metrics.json
```

Fine-tune the pretrained checkpoint on the prepared SFT split:

```bash
uv run --locked --group dev python -m research.train_sft \
  --checkpoint artifacts/bharatlm_v2_pretrain.pt \
  --train-data artifacts/sft/train.jsonl \
  --validation-data artifacts/sft/validation.jsonl \
  --dataset-report artifacts/sft/dataset_report.json \
  --steps 2000 --batch-size 4 \
  --output artifacts/bharatlm_v2_sft.pt \
  --metrics-output artifacts/sft_metrics.json
```

Run the same prompt pack on V1/V2 checkpoints:

```bash
uv run --locked --group dev python -m research.evaluate_chat \
  --checkpoint artifacts/bharatlm_v2_sft.pt \
  --prompts data/evaluation/v2/prompts.jsonl \
  --output artifacts/bharatlm_v2_chat_eval.json
```

The model config and token budget must be selected for the actual GPU memory. The example commands are starting configurations, not guaranteed to fit every device. Do not increase model size or steps without observing validation loss, GPU memory, throughput and generated outputs.

## Metrics and acceptance

Track at least:

- training and held-out validation loss/perplexity;
- tokenization byte/character fertility by English, Devanagari Hindi, and Hinglish;
- unknown-token count (must be zero for the byte-fallback tokenizer);
- response-only SFT validation loss;
- fixed prompt outputs with human ratings: instruction following, factuality, language quality, and overall score (0–2);
- memorization, source attribution, and safety regression checks.

Never report validation perplexity as conversational accuracy. The fixed prompt pack is a development set and is visible in the repository; use a separate, privately maintained holdout for release decisions.

## GPU compute

The normal GitHub-hosted CPU test runner is for CI and tiny smoke tests, not multi-billion-token pretraining. Large training needs an appropriately sized CUDA GPU runner or a GPU machine. Keep GPU training a manually approved action; avoid workflows that silently provision paid compute. A self-hosted GitHub Actions runner must already have compatible NVIDIA drivers and a CUDA-enabled PyTorch build. The repository's default dependency lock currently selects CPU PyTorch, so the GPU environment must be configured deliberately and verified with `torch.cuda.is_available()` before training.

## Research references

- [nanochat](https://github.com/karpathy/nanochat) — staged pretraining, SFT and evaluation design.
- [SentencePiece](https://github.com/google/sentencepiece) — multilingual Unicode subword tokenization reference.
- [AI4Bharat IndicInstruct](https://github.com/AI4Bharat/IndicInstruct) — Indic instruction-data and benchmark reference.
- [EleutherAI lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) — reproducible evaluation framework.

These repositories are references, not dependencies or a substitute for data licensing review.
