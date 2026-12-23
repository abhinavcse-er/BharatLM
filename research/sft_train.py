"""Supervised fine-tuning of BharatLM using assistant-response-only loss."""
from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path
import random
import shutil

import torch

from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def _read_examples(path: Path, vocab_size: int, block_size: int) -> list[dict]:
    if not path.is_file():
        raise ValueError(f"SFT split not found: {path}")
    examples = []
    seen_ids = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path} line {line_number}: {exc}") from exc
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise ValueError(f"{path} line {line_number} needs an id")
        if row["id"] in seen_ids:
            raise ValueError(f"Duplicate example id in {path}: {row['id']}")
        seen_ids.add(row["id"])
        inputs, labels = row.get("input_ids"), row.get("labels")
        if not isinstance(inputs, list) or not isinstance(labels, list) or len(inputs) != len(labels):
            raise ValueError(f"{path} line {line_number} has mismatched input_ids/labels")
        if not inputs or len(inputs) > block_size:
            raise ValueError(f"{path} line {line_number} must contain 1..{block_size} input tokens")
        if any(type(token) is not int or token < 0 or token >= vocab_size for token in inputs):
            raise ValueError(f"{path} line {line_number} contains an out-of-vocabulary input id")
        if any(
            type(token) is not int or (token != -100 and not 0 <= token < vocab_size)
            for token in labels
        ):
            raise ValueError(f"{path} line {line_number} contains an invalid target id")
        if not any(token != -100 for token in labels):
            raise ValueError(f"{path} line {line_number} has no assistant response targets")
        examples.append({"id": row["id"], "input_ids": inputs, "labels": labels})
    if not examples:
        raise ValueError(f"No SFT examples found in {path}")
    return examples


def _collate(rows: list[dict], device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    max_length = max(len(row["input_ids"]) for row in rows)
    input_ids = torch.zeros((len(rows), max_length), dtype=torch.long)
    labels = torch.full((len(rows), max_length), -100, dtype=torch.long)
    for index, row in enumerate(rows):
        length = len(row["input_ids"])
        input_ids[index, :length] = torch.tensor(row["input_ids"], dtype=torch.long)
        labels[index, :length] = torch.tensor(row["labels"], dtype=torch.long)
    return input_ids.to(device), labels.to(device)


def _evaluate(
    model: BharatLM, examples: list[dict], batch_size: int, device: torch.device
) -> tuple[float, int]:
    model.eval()
    loss_sum = 0.0
    token_count = 0
    with torch.no_grad():
        for start in range(0, len(examples), batch_size):
            batch = examples[start : start + batch_size]
            input_ids, labels = _collate(batch, device)
            _, loss = model(input_ids, labels)
            count = int((labels != -100).sum().item())
            loss_sum += float(loss.item()) * count
            token_count += count
    if token_count == 0:
        raise ValueError("Validation split contains no assistant response targets")
    return loss_sum / token_count, token_count


def _load_tokenizer(tokenizer_type: str, tokenizer_path: Path):
    if tokenizer_type == "byte-bpe":
        return ByteBPETokenizer.load(tokenizer_path)
    if tokenizer_type == "bpe":
        return BPETokenizer.load(tokenizer_path)
    if tokenizer_type == "char":
        return CharTokenizer.load(tokenizer_path)
    raise ValueError(f"Unsupported tokenizer type: {tokenizer_type}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True, help="Pretraining checkpoint")
    parser.add_argument("--train-data", type=Path, required=True)
    parser.add_argument("--validation-data", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("artifacts/bharatlm_sft.pt"))
    parser.add_argument("--metrics-output", type=Path, default=Path("artifacts/sft_metrics.json"))
    parser.add_argument("--steps", type=int, default=1000)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--learning-rate", type=float, default=5e-5)
    parser.add_argument("--weight-decay", type=float, default=0.01)
    parser.add_argument("--eval-interval", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.steps < 1 or args.batch_size < 1 or args.eval_interval < 1:
        parser.error("steps, batch-size and eval-interval must be positive")
    if args.learning_rate <= 0 or args.weight_decay < 0:
        parser.error("learning-rate must be positive and weight-decay non-negative")
    if not args.checkpoint.is_file():
        parser.error(f"Base checkpoint not found: {args.checkpoint}")

    try:
        base = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        config = base.get("model_config") or {
            **base.get("config", {}),
            "block_size": base["block_size"],
        }
        model = BharatLM(int(base["vocab_size"]), **config)
        model.load_state_dict(base["model_state"])
        tokenizer_type = base.get("tokenizer_type", "char")
        tokenizer_file = base.get("tokenizer_file")
        if not isinstance(tokenizer_file, str) or not tokenizer_file:
            raise ValueError("Base checkpoint does not identify its tokenizer file")
        source_tokenizer = args.checkpoint.parent / tokenizer_file
        if not source_tokenizer.is_file():
            raise ValueError(f"Base checkpoint tokenizer file not found: {source_tokenizer}")
        tokenizer = _load_tokenizer(tokenizer_type, source_tokenizer)
        if tokenizer.vocab_size != int(base["vocab_size"]):
            raise ValueError("Tokenizer vocabulary size does not match the base checkpoint")
        block_size = int(base["block_size"])
        train_examples = _read_examples(args.train_data, tokenizer.vocab_size, block_size)
        validation_examples = _read_examples(args.validation_data, tokenizer.vocab_size, block_size)
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=args.learning_rate, weight_decay=args.weight_decay
    )
    rng = random.Random(args.seed)

    best_val_loss = float("inf")
    best_step = 0
    best_state = None
    history = []
    for step in range(1, args.steps + 1):
        rows = [rng.choice(train_examples) for _ in range(args.batch_size)]
        input_ids, labels = _collate(rows, device)
        model.train()
        _, loss = model(input_ids, labels)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            val_loss, val_tokens = _evaluate(
                model, validation_examples, args.batch_size, device
            )
            snapshot = {
                "step": step,
                "train_response_loss": float(loss.item()),
                "validation_response_loss": val_loss,
                "validation_response_perplexity": math.exp(min(val_loss, 20)),
                "validation_target_tokens": val_tokens,
            }
            history.append(snapshot)
            print(json.dumps(snapshot, ensure_ascii=False))
            if val_loss < best_val_loss:
                best_val_loss = val_loss
                best_step = step
                best_state = copy.deepcopy(model.state_dict())

    if best_state is None:
        parser.error("SFT did not produce a valid checkpoint")
    model.load_state_dict(best_state)

    output = args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    copied_tokenizer = output.parent / tokenizer_file
    if source_tokenizer.resolve() != copied_tokenizer.resolve():
        shutil.copy2(source_tokenizer, copied_tokenizer)
    sft_metadata = {
        "phase": "supervised_finetuning",
        "steps_requested": args.steps,
        "best_step": best_step,
        "best_validation_response_loss": best_val_loss,
        "learning_rate": args.learning_rate,
        "weight_decay": args.weight_decay,
        "batch_size": args.batch_size,
        "seed": args.seed,
        "train_examples": len(train_examples),
        "validation_examples": len(validation_examples),
        "loss_masking": "assistant_response_tokens_only",
        "base_checkpoint": str(args.checkpoint),
        "history": history,
        "warning": (
            "SFT metrics measure next-token loss on assistant response tokens only. "
            "They do not prove general answer correctness; run the fixed prompt benchmark "
            "and human review before claiming quality improvement."
        ),
    }
    checkpoint = {
        **base,
        "model_state": model.state_dict(),
        "tokenizer_file": tokenizer_file,
        "training": {**(base.get("training") or {}), "sft": sft_metadata},
    }
    torch.save(checkpoint, output)

    metrics = {
        "status": "completed",
        "device": str(device),
        "vocabulary_size": tokenizer.vocab_size,
        "model_config": config,
        **sft_metadata,
        "checkpoint": str(output),
    }
    args.metrics_output.parent.mkdir(parents=True, exist_ok=True)
    args.metrics_output.write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(metrics, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
