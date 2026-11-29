"""Train a small BharatLM decoder-only Transformer on a UTF-8 text corpus."""
from __future__ import annotations

import argparse
import math
from pathlib import Path
import random

import torch

from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/sample.txt", help="UTF-8 training text")
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--block-size", type=int, default=128)
    parser.add_argument("--vocab-size", type=int, default=512)
    parser.add_argument("--tokenizer", choices=("bpe", "char"), default="bpe")
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--d-model", type=int, default=64)
    parser.add_argument("--n-heads", type=int, default=4)
    parser.add_argument("--n-layers", type=int, default=2)
    parser.add_argument("--dropout", type=float, default=0.1)
    parser.add_argument("--eval-interval", type=int, default=100)
    parser.add_argument("--eval-batches", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="artifacts/bharatlm.pt")
    args = parser.parse_args()

    if min(args.steps, args.batch_size, args.block_size, args.eval_interval, args.eval_batches) < 1:
        parser.error("steps, batch-size, block-size, eval-interval and eval-batches must be positive")
    if args.vocab_size < 4 or args.d_model < 1 or args.n_heads < 1 or args.n_layers < 1:
        parser.error("vocab-size, d-model, n-heads and n-layers must be positive (vocab-size >= 4)")
    if args.d_model % args.n_heads:
        parser.error("--d-model must be divisible by --n-heads")
    if not 0 <= args.dropout < 1 or args.learning_rate <= 0:
        parser.error("dropout must be in [0, 1) and learning-rate must be positive")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    corpus = Path(args.data).read_text(encoding="utf-8")
    tokenizer = (
        BPETokenizer.train(corpus, vocab_size=args.vocab_size)
        if args.tokenizer == "bpe"
        else CharTokenizer(corpus)
    )
    ids = torch.tensor(tokenizer.encode(corpus), dtype=torch.long)
    if len(ids) <= args.block_size + 1:
        parser.error("Tokenized corpus must contain more than block-size + 1 tokens")

    split = max(args.block_size + 1, int(0.9 * len(ids)))
    if split >= len(ids):
        split = len(ids)
    train_ids = ids[:split]
    val_ids = ids[split:]
    if len(train_ids) <= args.block_size:
        parser.error("Not enough training tokens for the selected block-size")
    if len(val_ids) <= args.block_size:
        val_ids = train_ids

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_config = {
        "d_model": args.d_model,
        "n_heads": args.n_heads,
        "n_layers": args.n_layers,
        "block_size": args.block_size,
        "dropout": args.dropout,
    }
    model = BharatLM(tokenizer.vocab_size, **model_config).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)

    def batch(source: torch.Tensor):
        max_start = len(source) - args.block_size - 1
        starts = torch.randint(max_start + 1, (args.batch_size,))
        x = torch.stack([source[s:s + args.block_size] for s in starts]).to(device)
        y = torch.stack([source[s + 1:s + args.block_size + 1] for s in starts]).to(device)
        return x, y

    @torch.no_grad()
    def estimate_loss():
        model.eval()
        metrics = {}
        for name, source in (("train", train_ids), ("val", val_ids)):
            losses = []
            for _ in range(args.eval_batches):
                xb, yb = batch(source)
                _, loss = model(xb, yb)
                losses.append(loss.item())
            mean_loss = sum(losses) / len(losses)
            metrics[name] = {"loss": mean_loss, "perplexity": math.exp(min(mean_loss, 20))}
        model.train()
        return metrics

    for step in range(1, args.steps + 1):
        model.train()
        xb, yb = batch(train_ids)
        _, loss = model(xb, yb)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            metrics = estimate_loss()
            print(
                f"step {step:5d} | "
                f"train loss {metrics['train']['loss']:.4f} "
                f"(ppl {metrics['train']['perplexity']:.2f}) | "
                f"val loss {metrics['val']['loss']:.4f} "
                f"(ppl {metrics['val']['perplexity']:.2f})"
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tokenizer_path = output.with_suffix(
        ".tokenizer.json" if args.tokenizer == "bpe" else ".vocab.json"
    )
    tokenizer.save(tokenizer_path)
    torch.save(
        {
            "model_state": model.state_dict(),
            "vocab_size": tokenizer.vocab_size,
            "block_size": args.block_size,
            "model_config": model_config,
            "tokenizer_type": args.tokenizer,
            "tokenizer_file": tokenizer_path.name,
            "training": {
                "steps": args.steps,
                "seed": args.seed,
                "learning_rate": args.learning_rate,
                "batch_size": args.batch_size,
                "corpus": str(args.data),
            },
        },
        output,
    )
    print(f"Saved checkpoint: {output}")
    print(f"Saved tokenizer:  {tokenizer_path}")
    print(f"Device: {device} | tokens: {len(ids)} | vocabulary: {tokenizer.vocab_size}")


if __name__ == "__main__":
    main()
