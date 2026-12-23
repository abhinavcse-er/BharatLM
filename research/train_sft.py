"""Supervised fine-tuning with loss applied only to assistant response tokens."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import random
import shutil

import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.model import BharatLM
from research.schedule import warmup_cosine_lr


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("messages"), list):
                raise ValueError(f"{path}:{line_number}: invalid SFT row")
            rows.append(row)
    if not rows:
        raise ValueError(f"SFT file is empty: {path}")
    return rows


def encode_conversation(row: dict, tokenizer: ByteSubwordTokenizer, block_size: int) -> tuple[list[int], list[int]]:
    token_ids = [tokenizer.special_id("<|bos|>")]
    target_weights = [0]
    for message in row["messages"]:
        role = message["role"]
        token_ids.append(tokenizer.special_id(f"<|{role}|>"))
        target_weights.append(0)
        content_ids = tokenizer.encode(message["content"])
        token_ids.extend(content_ids)
        target_weights.extend([1 if role == "assistant" else 0] * len(content_ids))
        if role == "assistant":
            token_ids.append(tokenizer.special_id("<|end|>"))
            target_weights.append(1)
    if len(token_ids) < 2:
        raise ValueError(f"Conversation {row.get('id', '<unknown>')} has no trainable sequence")
    if len(token_ids) - 1 > block_size:
        raise ValueError(
            f"Conversation {row.get('id', '<unknown>')} has {len(token_ids) - 1} tokens; "
            f"model block_size is {block_size}. Shorten the example explicitly rather than truncating silently."
        )
    if sum(target_weights[1:]) == 0:
        raise ValueError(f"Conversation {row.get('id', '<unknown>')} has no assistant target tokens")
    return token_ids, target_weights


def collate(rows: list[tuple[list[int], list[int]]], pad_id: int, device: str):
    max_length = max(len(tokens) - 1 for tokens, _ in rows)
    inputs = torch.full((len(rows), max_length), pad_id, dtype=torch.long)
    targets = torch.full((len(rows), max_length), pad_id, dtype=torch.long)
    weights = torch.zeros((len(rows), max_length), dtype=torch.float32)
    for index, (tokens, token_weights) in enumerate(rows):
        length = len(tokens) - 1
        inputs[index, :length] = torch.tensor(tokens[:-1], dtype=torch.long)
        targets[index, :length] = torch.tensor(tokens[1:], dtype=torch.long)
        weights[index, :length] = torch.tensor(token_weights[1:], dtype=torch.float32)
    return inputs.to(device), targets.to(device), weights.to(device)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True, help="Byte-subword pretrained checkpoint")
    parser.add_argument("--train-data", required=True, help="Prepared SFT train.jsonl")
    parser.add_argument("--validation-data", required=True, help="Prepared SFT validation.jsonl")
    parser.add_argument("--dataset-report", required=True, help="Prepared SFT dataset_report.json")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--warmup-steps", type=int, default=100)
    parser.add_argument("--min-lr-ratio", type=float, default=0.1)
    parser.add_argument("--eval-interval", type=int, default=200)
    parser.add_argument("--output", default="artifacts/bharatlm_sft.pt")
    parser.add_argument("--metrics-output", default="artifacts/sft_metrics.json")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if min(args.steps, args.batch_size, args.eval_interval) < 1:
        parser.error("steps, batch-size and eval-interval must be positive")
    if args.learning_rate <= 0 or args.warmup_steps < 0 or not 0 < args.min_lr_ratio <= 1:
        parser.error("invalid learning-rate, warmup-steps or min-lr-ratio")

    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.is_file():
        parser.error(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    if checkpoint.get("tokenizer_type") != "byte-subword":
        parser.error("SFT V2 requires a checkpoint trained with tokenizer_type='byte-subword'")
    tokenizer_path = checkpoint_path.parent / checkpoint["tokenizer_file"]
    tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
    if tokenizer.vocab_size != checkpoint["vocab_size"]:
        parser.error("Checkpoint and tokenizer vocabulary sizes do not match")

    report = json.loads(Path(args.dataset_report).read_text(encoding="utf-8"))
    if report.get("training_eligible") is not True or report.get("sample_mode") is not False:
        parser.error("Refusing to fine-tune on sample or unreviewed data")
    train_path = Path(args.train_data)
    validation_path = Path(args.validation_data)
    for path, field in (
        (train_path, "train_sha256"),
        (validation_path, "validation_sha256"),
    ):
        expected = report.get(field)
        if not isinstance(expected, str) or len(expected) != 64:
            parser.error(f"SFT dataset report is missing a valid {field}")
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            parser.error(f"SFT data fingerprint mismatch for {path}")
    sources = report.get("sources")
    if not isinstance(sources, list) or not sources:
        parser.error("SFT dataset report must list reviewed sources")
    for source in sources:
        if not isinstance(source, dict) or source.get("license") not in {
            "CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PUBLIC-DOMAIN"
        }:
            parser.error("SFT dataset report contains an unapproved or missing source license")
    train_rows = load_jsonl(train_path)
    validation_rows = load_jsonl(validation_path)
    block_size = int(checkpoint["block_size"])
    train_examples = [encode_conversation(row, tokenizer, block_size) for row in train_rows]
    validation_examples = [encode_conversation(row, tokenizer, block_size) for row in validation_rows]

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model_config = checkpoint.get("model_config") or {
        **checkpoint.get("config", {}),
        "block_size": block_size,
    }
    model = BharatLM(checkpoint["vocab_size"], **model_config).to(device)
    model.load_state_dict(checkpoint["model_state"])
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate, weight_decay=0.01)
    pad_id = tokenizer.special_id("<|pad|>")

    @torch.no_grad()
    def evaluate() -> dict:
        model.eval()
        weighted_loss = 0.0
        supervised_tokens = 0.0
        batch_size = args.batch_size
        for start in range(0, len(validation_examples), batch_size):
            xb, yb, mask = collate(validation_examples[start:start + batch_size], pad_id, device)
            _, loss = model(xb, yb, loss_mask=mask)
            count = float(mask.sum().item())
            weighted_loss += float(loss.item()) * count
            supervised_tokens += count
        model.train()
        mean_loss = weighted_loss / max(supervised_tokens, 1.0)
        return {
            "assistant_token_loss": mean_loss,
            "assistant_token_perplexity": math.exp(min(mean_loss, 20)),
            "supervised_tokens": int(supervised_tokens),
        }

    best_loss = float("inf")
    best_step = 0
    best_state = None
    best_metrics = None
    for step in range(1, args.steps + 1):
        lr = warmup_cosine_lr(
            step, args.steps, args.learning_rate, args.warmup_steps, args.min_lr_ratio
        )
        for group in optimizer.param_groups:
            group["lr"] = lr
        chosen = random.choices(train_examples, k=args.batch_size)
        xb, yb, mask = collate(chosen, pad_id, device)
        _, loss = model(xb, yb, loss_mask=mask)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            metrics = evaluate()
            if metrics["assistant_token_loss"] < best_loss:
                best_loss = metrics["assistant_token_loss"]
                best_step = step
                best_state = copy.deepcopy(model.state_dict())
                best_metrics = metrics
            print(
                f"step {step:5d} | train batch loss {loss.item():.4f} | "
                f"validation assistant loss {metrics['assistant_token_loss']:.4f} "
                f"(ppl {metrics['assistant_token_perplexity']:.2f})"
            )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output_tokenizer = output.parent / tokenizer_path.name
    if tokenizer_path.resolve() != output_tokenizer.resolve():
        shutil.copyfile(tokenizer_path, output_tokenizer)
    if best_state is not None:
        model.load_state_dict(best_state)
    metadata = {
        "stage": "supervised_fine_tuning",
        "steps": args.steps,
        "best_step": best_step,
        "learning_rate": args.learning_rate,
        "seed": args.seed,
        "dataset_report": str(args.dataset_report),
        "train_conversations": len(train_examples),
        "validation_conversations": len(validation_examples),
        "validation_metrics": best_metrics,
        "loss_scope": "assistant response tokens and end markers only",
        "warning": "SFT loss is not general answer accuracy; use the fixed human-reviewed prompt benchmark.",
    }
    torch.save(
        {
            **checkpoint,
            "model_state": model.state_dict(),
            "tokenizer_file": output_tokenizer.name,
            "training": {**checkpoint.get("training", {}), "sft": metadata},
        },
        output,
    )
    metrics_payload = {
        "status": "completed",
        "device": device,
        "checkpoint": output.name,
        "tokenizer": "byte-subword",
        **metadata,
    }
    metrics_path = Path(args.metrics_output)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.write_text(json.dumps(metrics_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics_payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
