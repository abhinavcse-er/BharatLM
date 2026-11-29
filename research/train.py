"""Train a tiny BharatLM decoder model on a UTF-8 text file."""
from __future__ import annotations

import argparse
from pathlib import Path
import torch

from research.model import BharatLM
from research.tokenizer import CharTokenizer


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="data/sample.txt")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--block-size", type=int, default=128)
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--output", default="artifacts/bharatlm.pt")
    args = parser.parse_args()

    if args.steps < 1 or args.batch_size < 1:
        parser.error("--steps and --batch-size must be positive")
    text = Path(args.data).read_text(encoding="utf-8")
    tokenizer = CharTokenizer(text)
    ids = torch.tensor(tokenizer.encode(text), dtype=torch.long)
    if len(ids) <= args.block_size + 1:
        parser.error("Training corpus must contain more than block_size + 1 characters")

    split = int(0.9 * len(ids))
    train_ids, val_ids = ids[:split], ids[split:]
    if len(val_ids) <= args.block_size:
        train_ids, val_ids = ids, ids

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = BharatLM(tokenizer.vocab_size, block_size=args.block_size).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    def batch(source):
        max_start = len(source) - args.block_size - 1
        starts = torch.randint(max_start + 1, (args.batch_size,))
        x = torch.stack([source[s:s + args.block_size] for s in starts]).to(device)
        y = torch.stack([source[s + 1:s + args.block_size + 1] for s in starts]).to(device)
        return x, y

    for step in range(1, args.steps + 1):
        model.train()
        xb, yb = batch(train_ids)
        _, loss = model(xb, yb)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step == 1 or step % 100 == 0:
            model.eval()
            with torch.no_grad():
                vx, vy = batch(val_ids)
                _, val_loss = model(vx, vy)
            print(f"step {step:5d} | train {loss.item():.4f} | val {val_loss.item():.4f}")

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tokenizer.save(output.with_suffix(".vocab.json"))
    torch.save({
        "model_state": model.state_dict(),
        "vocab_size": tokenizer.vocab_size,
        "block_size": args.block_size,
        "config": {"d_model": 128, "n_heads": 4, "n_layers": 4},
    }, output)
    print(f"Saved checkpoint to {output}")


if __name__ == "__main__":
    main()
