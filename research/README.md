# BharatLM: English-first from-scratch language model

This folder contains a compact decoder-only Transformer and an educational tokenizer/training pipeline. It is a learning baseline, not a pretrained or production-grade LLM.

## Implemented
- Dependency-free English-oriented BPE tokenizer with saved vocabulary and merge rules.
- Legacy character tokenizer support for earlier checkpoints.
- Causal self-attention, decoder blocks, residual connections, LayerNorm and MLP.
- Configurable next-token training with deterministic seed, gradient clipping, validation loss and perplexity.
- Checkpoint metadata and generation compatible with both BPE and older character-tokenizer checkpoints.
- Small default model settings intended to be less demanding on CPU-only laptops.

## Quick start

Run from the repository root with Python 3.10+:

```bash
python -m venv .venv
# Windows:
.venv\\Scripts\\activate
# Linux/macOS:
source .venv/bin/activate
pip install -r requirements.txt

python -m research.train --data data/sample.txt --steps 500 --tokenizer bpe
python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "The future of India"
```

The training command writes:
- `artifacts/bharatlm.pt` — model weights and training metadata.
- `artifacts/bharatlm.tokenizer.json` — BPE vocabulary and merge rules.

## Useful training options

```bash
python -m research.train --help
python -m research.train --data path/to/your-clean-english-corpus.txt --steps 5000 --vocab-size 2000 --block-size 128 --batch-size 16 --d-model 128 --n-heads 4 --n-layers 4
```

Keep the corpus plain UTF-8 text. The tokenizer is trained on the supplied corpus. Include validation material that is representative but keep it out of the training portion where possible. Do not evaluate a model only on its training text.

## Tokenizer scope and limitations

The in-repository BPE implementation learns merges over characters within whitespace-, word- and punctuation-preserving pieces. It is intentionally readable and dependency-free. It is not byte-level BPE and maps unseen characters to an unknown-token marker. A production tokenizer needs broader normalization, byte fallback, robust multilingual handling and extensive tests.

## Data quality and responsible use

The sample corpus is a smoke-test dataset only; it cannot teach broad knowledge or useful English fluency. Use only public-domain, permissively licensed, or otherwise authorized English text. Keep a source/license manifest for every corpus. Remove private information and credentials. Do not train on applicant documents. Do not commit large corpora or model checkpoints to Git without checking rights and repository size.

A tiny model trained on a small corpus will produce weak, repetitive text. Meaningful language modeling requires substantially more clean text, compute, evaluation and iterative experiments.
