# BharatLM: from-scratch language model track

This folder contains a deliberately small educational decoder-only Transformer. It is a learning implementation, not a production chatbot or a pretrained foundation model.

## What is implemented
- Character-level tokenizer with a saved vocabulary.
- Causal self-attention (future tokens are masked).
- Decoder blocks with residual connections, LayerNorm and an MLP.
- Next-token training on a plain-text corpus.
- Checkpoint save/load and simple text generation.

## Setup
Python 3.10+ and PyTorch are required:

```bash
pip install -r requirements.txt
python -m research.train --data data/sample.txt --steps 2000
python -m research.generate --checkpoint artifacts/bharatlm.pt --prompt "Bharat"
```

Run commands from the repository root. The sample corpus is tiny and only proves the training loop works; it cannot teach broad factual knowledge. For meaningful experiments, add legally usable, high-quality Hindi/English text and document its source, license, filtering and evaluation.

## Model defaults
A tiny 4-layer, 4-head, 128-dimensional model with a 256-token context window. These settings are for CPU-friendly experimentation and can be overridden in the training script.

## Responsible data practice
Do not train on private applicant documents, credentials, Aadhaar/PAN data, or scraped copyrighted corpora without permission. Keep personal data out of Git. Evaluate memorization and harmful outputs before sharing checkpoints.
