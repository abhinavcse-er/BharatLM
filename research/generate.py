"""Generate text from a trained BharatLM checkpoint."""
from __future__ import annotations

import argparse
from pathlib import Path
import torch

from research.model import BharatLM
from research.tokenizer import CharTokenizer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="artifacts/bharatlm.pt")
    parser.add_argument("--prompt", default="Bharat")
    parser.add_argument("--tokens", type=int, default=300)
    parser.add_argument("--temperature", type=float, default=0.8)
    args = parser.parse_args()

    path = Path(args.checkpoint)
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    tokenizer = CharTokenizer.load(path.with_suffix(".vocab.json"))
    model = BharatLM(
        checkpoint["vocab_size"],
        block_size=checkpoint["block_size"],
        **checkpoint["config"],
    )
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    try:
        prompt_ids = tokenizer.encode(args.prompt)
    except ValueError as exc:
        parser.error(str(exc))
    if not prompt_ids:
        parser.error("Prompt must not be empty")
    start = torch.tensor([prompt_ids], dtype=torch.long)
    result = model.generate(start, args.tokens, args.temperature)[0].tolist()
    print(tokenizer.decode(result))


if __name__ == "__main__":
    main()
