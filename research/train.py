"""Train a small BharatLM decoder-only Transformer on a UTF-8 text corpus."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random

import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.byte_tokenizer import ByteBPETokenizer
from research.data_split import split_text_for_validation
from research.model import BharatLM
from research.schedule import warmup_cosine_lr
from research.tokenizer import BPETokenizer, CharTokenizer
from research.validation import fixed_eval_starts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data/sample.txt", help="UTF-8 training text")
    parser.add_argument(
        "--validation-data",
        default=None,
        help="Optional independent UTF-8 validation text (tokenizer is trained on --data only)",
    )
    parser.add_argument(
        "--require-dataset-report",
        action="store_true",
        help="Require a matching dataset_report.json marked training_eligible and non-sample",
    )
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--block-size", type=int, default=32)
    parser.add_argument("--vocab-size", type=int, default=512)
    parser.add_argument("--tokenizer", choices=("bpe", "char", "byte-bpe", "byte-subword"), default="bpe")
    parser.add_argument("--learning-rate", type=float, default=3e-4)
    parser.add_argument("--weight-decay", type=float, default=0.1)
    parser.add_argument("--warmup-steps", type=int, default=50)
    parser.add_argument("--min-lr-ratio", type=float, default=0.1)
    parser.add_argument("--d-model", type=int, default=64)
    parser.add_argument("--n-heads", type=int, default=4)
    parser.add_argument("--n-layers", type=int, default=2)
    parser.add_argument("--dropout", type=float, default=0.1)
    parser.add_argument("--eval-interval", type=int, default=100)
    parser.add_argument("--eval-batches", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="artifacts/bharatlm.pt")
    parser.add_argument("--metrics-output", default=None)
    args = parser.parse_args()

    if min(args.steps, args.batch_size, args.block_size, args.eval_interval, args.eval_batches) < 1:
        parser.error("steps, batch-size, block-size, eval-interval and eval-batches must be positive")
    if args.tokenizer == "byte-bpe" and args.vocab_size < 256:
        parser.error("--vocab-size must be at least 256 for byte-bpe")
    if args.tokenizer == "byte-subword" and args.vocab_size < 263:
        parser.error("--vocab-size must be at least 263 for byte-subword")
    if args.vocab_size < 4 or args.d_model < 1 or args.n_heads < 1 or args.n_layers < 1:
        parser.error("vocab-size, d-model, n-heads and n-layers must be positive (vocab-size >= 4)")
    if args.d_model % args.n_heads:
        parser.error("--d-model must be divisible by --n-heads")
    if not 0 <= args.dropout < 1 or args.learning_rate <= 0 or args.weight_decay < 0:
        parser.error("dropout must be in [0, 1), learning-rate positive, and weight-decay non-negative")
    if args.warmup_steps < 0 or not 0 < args.min_lr_ratio <= 1:
        parser.error("warmup-steps must be non-negative and min-lr-ratio must be in (0, 1]")

    training_path = Path(args.data)
    if not training_path.is_file():
        parser.error(f"Training corpus not found: {training_path}")
    dataset_report = None
    dataset_sha256 = None
    if args.require_dataset_report:
        if not args.validation_data:
            parser.error("--require-dataset-report requires a separate --validation-data file")
        report_path = training_path.parent / "dataset_report.json"
        if not report_path.is_file():
            parser.error(f"Required dataset report not found: {report_path}")
        try:
            dataset_report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            parser.error(f"Could not read dataset report: {exc}")
        if dataset_report.get("training_eligible") is not True or dataset_report.get("sample_mode") is not False:
            parser.error("Refusing to train: dataset report is not marked training_eligible/non-sample")
        dataset_sha256 = dataset_report.get("dataset_sha256")
        if not isinstance(dataset_sha256, str) or len(dataset_sha256) != 64:
            parser.error("Dataset report has no valid SHA-256 fingerprint")

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    corpus = training_path.read_text(encoding="utf-8")
    if args.validation_data:
        validation_path = Path(args.validation_data)
        if not validation_path.is_file():
            parser.error(f"Validation corpus not found: {validation_path}")
        train_text = corpus
        validation_text = validation_path.read_text(encoding="utf-8")
        validation_source = str(validation_path)
        if dataset_report is not None:
            for data_path, text_value, field in (
                (training_path, train_text, "train_sha256"),
                (validation_path, validation_text, "validation_sha256"),
            ):
                expected = dataset_report.get(field)
                if not isinstance(expected, str) or len(expected) != 64:
                    parser.error(f"Required dataset report has no valid {field}")
                actual = hashlib.sha256(text_value.encode("utf-8")).hexdigest()
                if actual != expected:
                    parser.error(f"Dataset fingerprint mismatch for {data_path}")
    else:
        try:
            train_text, validation_text = split_text_for_validation(corpus)
        except ValueError as exc:
            parser.error(str(exc))
        validation_source = "last 10% of the corpus, split at a line boundary"

    # Fit tokenizer on training text only. Validation-only characters become <unk>
    # for BPE rather than leaking into the learned vocabulary.
    if args.tokenizer == "byte-subword":
        tokenizer = ByteSubwordTokenizer.train([train_text], vocab_size=args.vocab_size)
    elif args.tokenizer == "byte-bpe":
        tokenizer = ByteBPETokenizer.train(train_text, vocab_size=args.vocab_size)
    elif args.tokenizer == "bpe":
        tokenizer = BPETokenizer.train(train_text, vocab_size=args.vocab_size)
    else:
        tokenizer = CharTokenizer(train_text)
    train_ids = torch.tensor(tokenizer.encode(train_text), dtype=torch.long)
    val_ids = torch.tensor(tokenizer.encode(validation_text), dtype=torch.long)

    if len(train_ids) <= args.block_size:
        parser.error("Not enough training tokens for the selected block-size")
    if len(val_ids) <= args.block_size:
        parser.error(
            f"Validation corpus has {len(val_ids)} tokens; need more than {args.block_size}. "
            "Provide a larger independent --validation-data file."
        )

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_config = {
        "d_model": args.d_model,
        "n_heads": args.n_heads,
        "n_layers": args.n_layers,
        "block_size": args.block_size,
        "dropout": args.dropout,
    }
    model = BharatLM(tokenizer.vocab_size, **model_config).to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )

    def batch(source: torch.Tensor):
        max_start = len(source) - args.block_size - 1
        starts = torch.randint(max_start + 1, (args.batch_size,))
        x = torch.stack([source[s:s + args.block_size] for s in starts]).to(device)
        y = torch.stack([source[s + 1:s + args.block_size + 1] for s in starts]).to(device)
        return x, y

    validation_starts = fixed_eval_starts(
        len(val_ids), args.block_size, args.batch_size, args.eval_batches, args.seed + 1
    )

    def make_batch(source: torch.Tensor, starts: list[int]):
        x = torch.stack([source[start:start + args.block_size] for start in starts]).to(device)
        y = torch.stack([source[start + 1:start + args.block_size + 1] for start in starts]).to(device)
        return x, y

    @torch.no_grad()
    def estimate_loss():
        model.eval()
        metrics = {}
        for name, source in (("train", train_ids), ("val", val_ids)):
            losses = []
            starts_list = validation_starts if name == "val" else None
            for batch_index in range(args.eval_batches):
                if starts_list is None:
                    xb, yb = batch(source)
                else:
                    xb, yb = make_batch(source, starts_list[batch_index])
                _, loss = model(xb, yb)
                losses.append(loss.item())
            mean_loss = sum(losses) / len(losses)
            metrics[name] = {"loss": mean_loss, "perplexity": math.exp(min(mean_loss, 20))}
        model.train()
        return metrics

    final_metrics = None
    best_val_loss = float("inf")
    best_step = 0
    best_state = None
    best_metrics = None
    for step in range(1, args.steps + 1):
        current_lr = warmup_cosine_lr(
            step, args.steps, args.learning_rate, args.warmup_steps, args.min_lr_ratio
        )
        for group in optimizer.param_groups:
            group["lr"] = current_lr
        model.train()
        xb, yb = batch(train_ids)
        _, loss = model(xb, yb)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            final_metrics = estimate_loss()
            if final_metrics["val"]["loss"] < best_val_loss:
                best_val_loss = final_metrics["val"]["loss"]
                best_step = step
                best_state = copy.deepcopy(model.state_dict())
                best_metrics = copy.deepcopy(final_metrics)
            print(
                f"step {step:5d} | lr {current_lr:.2e} | "
                f"train loss {final_metrics['train']['loss']:.4f} "
                f"(ppl {final_metrics['train']['perplexity']:.2f}) | "
                f"val loss {final_metrics['val']['loss']:.4f} "
                f"(ppl {final_metrics['val']['perplexity']:.2f})"
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    tokenizer_suffix = {
        "bpe": ".tokenizer.json",
        "char": ".vocab.json",
        "byte-bpe": ".bytebpe.json",
        "byte-subword": ".byte-tokenizer.json",
    }[args.tokenizer]
    tokenizer_path = output.with_suffix(tokenizer_suffix)
    tokenizer.save(tokenizer_path)
    training_metadata = {
        "steps": args.steps,
        "seed": args.seed,
        "learning_rate": args.learning_rate,
        "weight_decay": args.weight_decay,
        "warmup_steps": args.warmup_steps,
        "min_lr_ratio": args.min_lr_ratio,
        "best_step": best_step,
        "best_validation_loss": best_val_loss,
        "batch_size": args.batch_size,
        "corpus": str(training_path),
        "validation_corpus": validation_source,
        "training_tokens": len(train_ids),
        "validation_tokens": len(val_ids),
        "dataset_version": dataset_report.get("dataset_version") if dataset_report else None,
        "dataset_sha256": dataset_sha256,
        "tokenizer": args.tokenizer,
        "model_config": model_config,
        "final_metrics": best_metrics or final_metrics,
    }
    if best_state is not None:
        model.load_state_dict(best_state)
    torch.save(
        {
            "model_state": model.state_dict(),
            "vocab_size": tokenizer.vocab_size,
            "block_size": args.block_size,
            "model_config": model_config,
            "tokenizer_type": args.tokenizer,
            "tokenizer_file": tokenizer_path.name,
            "training": training_metadata,
        },
        output,
    )

    metrics_payload = {
        "status": "completed",
        "device": device,
        "tokenizer": args.tokenizer,
        "vocabulary_size": tokenizer.vocab_size,
        "dataset_version": training_metadata["dataset_version"],
        "dataset_sha256": dataset_sha256,
        "training_tokens": len(train_ids),
        "validation_tokens": len(val_ids),
        "validation_source": validation_source,
        "steps": args.steps,
        "best_step": best_step,
        "best_validation_loss": best_val_loss,
        "model_config": model_config,
        "final_metrics": best_metrics or final_metrics,
        "checkpoint": output.name,
        "tokenizer_file": tokenizer_path.name,
        "warning": (
            "Small educational Transformer trained on a bounded bilingual entity-description subset. "
            "This is not a foundation model or an independent quality benchmark."
        ),
    }
    if args.metrics_output:
        metrics_path = Path(args.metrics_output)
        metrics_path.parent.mkdir(parents=True, exist_ok=True)
        metrics_path.write_text(
            json.dumps(metrics_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(metrics_payload, ensure_ascii=False, indent=2))
    print(f"Saved checkpoint: {output}")
    print(f"Saved tokenizer:  {tokenizer_path}")


if __name__ == "__main__":
    main()
