"""Evaluate a BharatLM checkpoint and write a machine-readable smoke report."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", default="artifacts/bharatlm.pt")
    parser.add_argument("--data", default="data/sample.txt")
    parser.add_argument("--output", default="artifacts/evaluation.json")
    parser.add_argument("--prompt", default="The future of India")
    parser.add_argument("--generation-tokens", type=int, default=80)
    args = parser.parse_args()

    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.is_file():
        parser.error(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    tokenizer_path = checkpoint_path.parent / checkpoint["tokenizer_file"]
    tokenizer_type = checkpoint.get("tokenizer_type", "char")
    if tokenizer_type == "byte-subword":
        tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
    elif tokenizer_type == "byte-bpe":
        tokenizer = ByteBPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "bpe":
        tokenizer = BPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "char":
        tokenizer = CharTokenizer.load(tokenizer_path)
    else:
        parser.error(f"Unsupported tokenizer type: {tokenizer_type}")

    config = checkpoint.get("model_config") or {
        **checkpoint.get("config", {}),
        "block_size": checkpoint["block_size"],
    }
    model = BharatLM(checkpoint["vocab_size"], **config)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    corpus = Path(args.data).read_text(encoding="utf-8")
    ids = torch.tensor(tokenizer.encode(corpus), dtype=torch.long)
    block_size = int(checkpoint["block_size"])
    split = max(block_size + 1, int(0.9 * len(ids)))
    if split >= len(ids):
        parser.error("Evaluation corpus is too small to provide a held-out validation segment.")
    validation = ids[split:]
    if len(validation) <= block_size:
        parser.error(
            f"Held-out segment has {len(validation)} tokens; need more than "
            f"{block_size}. Add a larger, properly licensed evaluation corpus."
        )

    losses = []
    with torch.no_grad():
        for start in range(0, len(validation) - block_size, block_size):
            x = validation[start:start + block_size].unsqueeze(0)
            y = validation[start + 1:start + block_size + 1].unsqueeze(0)
            _, loss = model(x, y)
            losses.append(float(loss.item()))
    mean_loss = sum(losses) / len(losses)
    perplexity = math.exp(min(mean_loss, 20))

    prompt_ids = tokenizer.encode(args.prompt)
    if not prompt_ids:
        parser.error("Prompt produced no tokens.")
    with torch.no_grad():
        generated = model.generate(
            torch.tensor([prompt_ids], dtype=torch.long),
            args.generation_tokens,
            temperature=0.8,
        )[0].tolist()
    generated_text = tokenizer.decode(generated)

    report = {
        "status": "completed",
        "checkpoint": str(checkpoint_path),
        "evaluation_data": str(args.data),
        "evaluation_scope": "last 10% of the smoke-test corpus; not an independent benchmark",
        "tokenizer": tokenizer_type,
        "vocabulary_size": tokenizer.vocab_size,
        "total_tokens": len(ids),
        "validation_tokens": len(validation),
        "validation_loss": mean_loss,
        "validation_perplexity": perplexity,
        "generation_prompt": args.prompt,
        "generated_text": generated_text,
        "warning": (
            "This is an educational smoke-test checkpoint trained on the tiny sample corpus. "
            "Metrics do not establish general language ability or production readiness."
        ),
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
