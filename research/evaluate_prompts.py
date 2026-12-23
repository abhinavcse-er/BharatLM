"""Run a fixed Hindi-English prompt suite against one or two BharatLM checkpoints."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def load_model(checkpoint_path: Path, device: torch.device):
    if not checkpoint_path.is_file():
        raise ValueError(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    tokenizer_type = checkpoint.get("tokenizer_type", "char")
    tokenizer_file = checkpoint.get("tokenizer_file")
    if not isinstance(tokenizer_file, str) or not tokenizer_file:
        raise ValueError(f"Checkpoint has no tokenizer_file: {checkpoint_path}")
    tokenizer_path = checkpoint_path.parent / tokenizer_file
    if tokenizer_type == "byte-bpe":
        tokenizer = ByteBPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "bpe":
        tokenizer = BPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "char":
        tokenizer = CharTokenizer.load(tokenizer_path)
    else:
        raise ValueError(f"Unsupported tokenizer type: {tokenizer_type}")
    if tokenizer.vocab_size != int(checkpoint["vocab_size"]):
        raise ValueError(f"Tokenizer vocabulary mismatch for {checkpoint_path}")
    config = checkpoint.get("model_config") or {
        **checkpoint.get("config", {}),
        "block_size": checkpoint["block_size"],
    }
    model = BharatLM(int(checkpoint["vocab_size"]), **config)
    model.load_state_dict(checkpoint["model_state"])
    model.to(device).eval()
    return model, tokenizer, int(checkpoint["block_size"])


def load_prompts(path: Path) -> list[dict]:
    if not path.is_file():
        raise ValueError(f"Prompt benchmark not found: {path}")
    rows = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError(f"Prompt line {line_number} must be a JSON object")
        if not isinstance(row.get("id"), str) or not isinstance(row.get("prompt"), str):
            raise ValueError(f"Prompt line {line_number} needs string id and prompt")
        if row["id"] in seen:
            raise ValueError(f"Duplicate prompt id: {row['id']}")
        if row.get("language") not in {"en", "hi", "hinglish"}:
            raise ValueError(f"Invalid language label on prompt line {line_number}")
        seen.add(row["id"])
        rows.append(row)
    if not rows:
        raise ValueError("Prompt benchmark contains no examples")
    return rows


def generate_one(model, tokenizer, prompt: str, max_new_tokens: int, seed: int) -> dict:
    rendered_prompt = f"\n### USER\n{prompt}\n### ASSISTANT\n"
    prompt_ids = tokenizer.encode(rendered_prompt)
    if not prompt_ids:
        raise ValueError("Prompt encoded to zero tokens")
    torch.manual_seed(seed)
    start = torch.tensor([prompt_ids], dtype=torch.long, device=next(model.parameters()).device)
    with torch.no_grad():
        result = model.generate(
            start,
            max_new_tokens=max_new_tokens,
            temperature=1.0,
            top_k=1,
        )[0].tolist()
    continuation = result[len(prompt_ids):]
    text = tokenizer.decode(continuation).strip()
    words = text.split()
    trigrams = [tuple(words[index:index + 3]) for index in range(max(0, len(words) - 2))]
    repeated_trigram_ratio = (
        0.0 if not trigrams else 1.0 - len(set(trigrams)) / len(trigrams)
    )
    return {
        "text": text,
        "generated_tokens": len(continuation),
        "empty": not bool(text),
        "contains_unicode_replacement": "\ufffd" in text,
        "repeated_trigram_ratio": round(repeated_trigram_ratio, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True, help="Baseline checkpoint")
    parser.add_argument(
        "--candidate-checkpoint",
        type=Path,
        default=None,
        help="Optional newer checkpoint; both models receive the exact same prompts",
    )
    parser.add_argument(
        "--prompts",
        type=Path,
        default=Path("data/evaluation/hindi_english_prompts.jsonl"),
    )
    parser.add_argument("--output", type=Path, default=Path("artifacts/prompt_evaluation.json"))
    parser.add_argument("--max-new-tokens", type=int, default=96)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.max_new_tokens < 1:
        parser.error("--max-new-tokens must be positive")

    try:
        prompts = load_prompts(args.prompts)
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        baseline_model, baseline_tokenizer, _ = load_model(args.checkpoint, device)
        candidate = None
        if args.candidate_checkpoint:
            candidate = load_model(args.candidate_checkpoint, device)
        results = []
        for row in prompts:
            baseline_output = generate_one(
                baseline_model, baseline_tokenizer, row["prompt"], args.max_new_tokens, args.seed
            )
            result = {
                "id": row["id"],
                "language": row["language"],
                "category": row.get("category", "general"),
                "prompt": row["prompt"],
                "baseline": baseline_output,
            }
            if candidate is not None:
                candidate_model, candidate_tokenizer, _ = candidate
                result["candidate"] = generate_one(
                    candidate_model, candidate_tokenizer, row["prompt"],
                    args.max_new_tokens, args.seed,
                )
            result["human_review_required"] = True
            results.append(result)
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))

    report = {
        "status": "completed",
        "baseline_checkpoint": str(args.checkpoint),
        "candidate_checkpoint": (
            str(args.candidate_checkpoint) if args.candidate_checkpoint else None
        ),
        "prompt_count": len(results),
        "seed": args.seed,
        "max_new_tokens": args.max_new_tokens,
        "automated_checks": {
            "baseline_empty_outputs": sum(row["baseline"]["empty"] for row in results),
            "baseline_unicode_replacement_outputs": sum(
                row["baseline"]["contains_unicode_replacement"] for row in results
            ),
            "candidate_empty_outputs": (
                sum(row["candidate"]["empty"] for row in results)
                if args.candidate_checkpoint else None
            ),
            "candidate_unicode_replacement_outputs": (
                sum(row["candidate"]["contains_unicode_replacement"] for row in results)
                if args.candidate_checkpoint else None
            ),
        },
        "quality_score": None,
        "quality_score_note": (
            "No automated scalar quality score is claimed. Review each answer for factuality, "
            "helpfulness, language correctness and instruction following."
        ),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
