"""Run a repeatable, descriptive prompt suite against a BharatLM checkpoint.

This is a generation smoke benchmark, not a measure of factual accuracy or fluency.
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import torch

from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


def repetition_ratio(text: str, n: int = 3) -> float:
    """Fraction of character n-grams that are duplicates; 0 means no repeats."""
    grams = [text[i:i + n] for i in range(max(0, len(text) - n + 1))]
    if not grams:
        return 0.0
    return 1.0 - (len(set(grams)) / len(grams))


def describe_output(text: str) -> dict:
    visible = [char for char in text if not char.isspace()]
    devanagari = sum("\u0900" <= char <= "\u097f" for char in visible)
    latin = sum(char.isascii() and char.isalpha() for char in visible)
    return {
        "characters": len(text),
        "visible_characters": len(visible),
        "unique_character_ratio": (len(set(visible)) / len(visible)) if visible else 0.0,
        "repeated_trigram_ratio": repetition_ratio(text),
        "devanagari_character_ratio": (devanagari / len(visible)) if visible else 0.0,
        "latin_letter_ratio": (latin / len(visible)) if visible else 0.0,
        "empty": not text.strip(),
    }


def load_model(checkpoint_path: Path):
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    tokenizer_name = checkpoint.get("tokenizer_file")
    if not tokenizer_name:
        tokenizer_name = checkpoint_path.with_suffix(".vocab.json").name
    tokenizer_path = checkpoint_path.parent / tokenizer_name
    tokenizer_type = checkpoint.get("tokenizer_type", "char")
    if tokenizer_type == "bpe":
        tokenizer = BPETokenizer.load(tokenizer_path)
    elif tokenizer_type == "char":
        tokenizer = CharTokenizer.load(tokenizer_path)
    else:
        raise ValueError(f"Unsupported tokenizer type: {tokenizer_type}")
    config = checkpoint.get("model_config")
    if config is None:
        config = {**checkpoint.get("config", {}), "block_size": checkpoint["block_size"]}
    model = BharatLM(checkpoint["vocab_size"], **config)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()
    return model, tokenizer, checkpoint


def run_benchmark(checkpoint_path: Path, prompts_path: Path, max_new_tokens: int, seed: int) -> dict:
    prompts = json.loads(prompts_path.read_text(encoding="utf-8"))
    if not isinstance(prompts, list) or not prompts:
        raise ValueError("Prompt suite must be a non-empty JSON array")
    model, tokenizer, checkpoint = load_model(checkpoint_path)
    results = []
    for index, item in enumerate(prompts):
        if not isinstance(item, dict) or not item.get("id") or not item.get("prompt"):
            raise ValueError(f"Invalid prompt record at index {index}")
        random.seed(seed + index)
        torch.manual_seed(seed + index)
        prompt_ids = tokenizer.encode(item["prompt"])
        if not prompt_ids:
            raise ValueError(f"Prompt {item['id']} encoded to no tokens")
        context = torch.tensor([prompt_ids[-int(checkpoint["block_size"]):]], dtype=torch.long)
        with torch.no_grad():
            generated = model.generate(context, max_new_tokens=max_new_tokens, temperature=0.8)[0].tolist()
        decoded = tokenizer.decode(generated[len(context[0]):])
        results.append({
            "id": item["id"],
            "language": item.get("language", "unspecified"),
            "prompt": item["prompt"],
            "generated_text": decoded,
            "diagnostics": describe_output(decoded),
        })
    return {
        "status": "completed",
        "benchmark_version": "1.0",
        "checkpoint": str(checkpoint_path),
        "checkpoint_training": checkpoint.get("training", {}),
        "seed": seed,
        "max_new_tokens": max_new_tokens,
        "prompt_count": len(results),
        "results": results,
        "limitations": [
            "Descriptive smoke benchmark only; it does not score factual correctness, instruction following, or human-rated fluency.",
            "The prompt suite is small and is not a representative Hindi-English evaluation set.",
            "Do not compare scores across different prompt-suite versions without recording the version."
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--prompts", default="research/benchmark_prompts.json")
    parser.add_argument("--output", default="artifacts/benchmark.json")
    parser.add_argument("--max-new-tokens", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.max_new_tokens < 1:
        parser.error("--max-new-tokens must be positive")
    checkpoint_path = Path(args.checkpoint)
    prompts_path = Path(args.prompts)
    if not checkpoint_path.is_file():
        parser.error(f"Checkpoint not found: {checkpoint_path}")
    if not prompts_path.is_file():
        parser.error(f"Prompt suite not found: {prompts_path}")
    try:
        report = run_benchmark(checkpoint_path, prompts_path, args.max_new_tokens, args.seed)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
