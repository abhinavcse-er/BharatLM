# BharatLM V2 data, fine-tuning and evaluation workflow

BharatLM V2 keeps model weights trained from random initialization by this project. The V2 pipeline does not silently replace BharatLM with a hosted model or import someone else's checkpoint as the product model.

## 1. Tokenization

Use `research.byte_tokenizer.ByteBPETokenizer` for V2 experiments:

- the base vocabulary contains all 256 byte values;
- UTF-8 text, including Hindi, Hinglish, unseen scripts and emoji, always has a reversible byte representation;
- learned BPE merges reduce sequence length for repeated byte patterns;
- a round-trip test must pass for both training text and unseen Unicode text.

The pure-Python trainer is a correctness/reference implementation for bounded corpora and CI smoke tests. It is not intended to train a 32K vocabulary over billions of tokens efficiently. A production-scale run should benchmark an optimized Rust/SentencePiece implementation before committing to corpus-scale tokenizer training. The tokenizer is fitted on training text only.

## 2. Pretraining data

Use only public or properly licensed data with documented source, version, license, attribution and retrieval information. Review each source's terms for machine-learning training and redistribution separately. Do not assume that a dataset is usable merely because it is downloadable.

Recommended source discovery starting points:

- AI4Bharat Indic NLP Catalog: https://github.com/AI4Bharat/indicnlp_catalog
- Sangraha: https://huggingface.co/datasets/ai4bharat/sangraha
- IndicCorp resources: https://indicnlp.ai4bharat.org/corpora/
- Samanantar: https://github.com/AI4Bharat/IndicTrans2
- SentencePiece: https://github.com/google/sentencepiece

Before a source enters training, check language distribution, duplication, malformed text, license, attribution, privacy, and holdout contamination. Store document-level train/validation splits; never fit a tokenizer on validation or test text.

## 3. Instruction data format

Each input line is one JSON object:

```json
{
  "id": "stable-example-id",
  "language": "hi",
  "messages": [
    {"role": "user", "content": "भारत की राजधानी क्या है?"},
    {"role": "assistant", "content": "भारत की राजधानी नई दिल्ली है।"}
  ],
  "source": {
    "url": "https://example.org/dataset-card",
    "license": "CC-BY-4.0",
    "reviewed_for_ml": true,
    "contains_personal_data": false
  }
}
```

Supported language labels are `en`, `hi`, `hinglish`, and `mixed`. Roles are `system`, `user`, and `assistant`. The last message must be an assistant response. Source metadata is mandatory. The current validator accepts only CC0-1.0, CC-BY-4.0, CC-BY-SA-4.0, and PUBLIC-DOMAIN; the source terms and attribution obligations still need a human review.

**Never put applicant profiles, resumes, identity documents, contact details, private conversations, or other personal applicant data in language-model training files.** The boolean privacy attestation is a gate, not an automatic PII detector. Human review and source curation remain required.

## 4. Prepare assistant-only SFT data

First build/load the checkpoint's tokenizer, then run:

```bash
python -m research.prepare_sft \
  --input data/sft/reviewed_conversations.jsonl \
  --tokenizer-type byte-bpe \
  --tokenizer-file artifacts/bharatlm.bytebpe.json \
  --max-length 2049 \
  --output-dir artifacts/sft-data
```

The preparation step validates provenance and metadata, makes a deterministic record-level train/validation split, fingerprints the input file, and writes `train.jsonl`, `validation.jsonl`, and `sft_dataset_report.json`.

The model sees system/user/assistant role markers, but only assistant response tokens are targets. Prompt and padding positions use `-100` and are excluded from cross-entropy loss. This prevents the model from being trained to copy the user's prompt as if it were the assistant answer.

## 5. Fine-tune an existing BharatLM checkpoint

```bash
python -m research.sft_train \
  --checkpoint artifacts/bharatlm.pt \
  --train-data artifacts/sft-data/train.jsonl \
  --validation-data artifacts/sft-data/validation.jsonl \
  --steps 1000 \
  --batch-size 4 \
  --learning-rate 0.00005 \
  --output artifacts/bharatlm_sft.pt \
  --metrics-output artifacts/sft_metrics.json
```

The base checkpoint and tokenizer must match the data-preparation tokenizer. The saved SFT checkpoint keeps the same tokenizer and model vocabulary. Validation loss/perplexity covers assistant response tokens only; it is not an answer accuracy score.

## 6. Fixed prompt comparison

Run the exact same Hindi, English and Hinglish prompt suite against both checkpoints:

```bash
python -m research.evaluate_prompts \
  --checkpoint artifacts/bharatlm.pt \
  --candidate-checkpoint artifacts/bharatlm_sft.pt \
  --prompts data/evaluation/hindi_english_prompts.jsonl \
  --output artifacts/prompt_comparison.json
```

The output includes both generations for every prompt, empty-output and Unicode replacement checks, plus a repetition diagnostic. It deliberately does not invent an overall quality score. Review every output for factual correctness, language quality, instruction following and helpfulness. Keep the model-quality status unchanged until the candidate demonstrates a repeatable improvement on held-out prompts and independent task benchmarks.

## 7. Compute and release gates

GitHub Actions CPU jobs run only small pipeline smoke tests; they do not train the planned 160M-parameter model on billions of tokens. Full pretraining requires a budgeted GPU environment and reproducible training artifacts. Before any large run, record GPU type/count, hours, dataset fingerprint, exact commit, configuration, checkpoints and evaluation reports.

No model is promoted because its training loss fell alone. Compare baseline and candidate with the same prompts, held-out examples and seeds. Preserve the previous checkpoint for rollback. Model outputs for government-job eligibility must never override the deterministic, source-backed eligibility engine.
