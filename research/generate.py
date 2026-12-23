"""Generate text from a trained BharatLM checkpoint."""
from __future__ import annotations

import argparse
from pathlib import Path

import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", default="artifacts/bharatlm.pt")
    parser.add_argument("--prompt", default="The future of India")
    parser.add_argument("--tokens", type=int, default=100)
    parser.add_argument("--temperature", type=float, default=0.8)
    args = parser.parse_args()

    if args.tokens < 1:
        parser.error("--tokens must be positive")
    if args.temperature <= 0:
        parser.error("--temperature must be greater than zero")

    path = Path(args.checkpoint)
    if not path.exists():
        parser.error(f"Checkpoint not found: {path}")
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    tokenizer_type = checkpoint.get("tokenizer_type", "char")
    tokenizer_file = checkpoint.get(
        "tokenizer_file",
        path.with_suffix(".vocab.json").name,
    )
    tokenizer_path = path.parent / tokenizer_file
    if tokenizer_type == "byte-subword":
        tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
    elif tokenizer_type == "byte-bpe":
        tokenizer = ByteBPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "bpe":
        tokenizer = BPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "char":
        tokenizer = CharTokenizer.load(tokenizer_path)
    else:
        parser.error(f"Unsupported tokenizer type in checkpoint: {tokenizer_type}")

    config = checkpoint.get("model_config")
    if config is None:  # Backward compatibility with the first checkpoint format.
        config = {
            **checkpoint.get("config", {}),
            "block_size": checkpoint["block_size"],
        }
    model = BharatLM(checkpoint["vocab_size"], **config)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    try:
        prompt_ids = tokenizer.encode(args.prompt)
    except ValueError as exc:
        parser.error(str(exc))
    if not prompt_ids:
        parser.error("Prompt must not be empty")

    start = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.no_grad():
        result = model.generate(start, args.tokens, args.temperature)[0].tolist()
    print(tokenizer.decode(result))


if __name__ == "__main__":
    main()
