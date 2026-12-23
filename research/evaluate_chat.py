"""Run a fixed prompt pack against a BharatLM V2 chat checkpoint."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.model import BharatLM


def load_prompts(path: Path) -> list[dict]:
    prompts = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if (
                not isinstance(row, dict)
                or not isinstance(row.get("id"), str)
                or not isinstance(row.get("prompt"), str)
                or not row["prompt"].strip()
                or row.get("language") not in {"en", "hi", "hi-en"}
            ):
                raise ValueError(f"{path}:{line_number}: invalid evaluation prompt")
            prompts.append(row)
    if not prompts:
        raise ValueError(f"Evaluation prompt file is empty: {path}")
    ids = [row["id"] for row in prompts]
    if len(ids) != len(set(ids)):
        raise ValueError("Evaluation prompt IDs must be unique")
    return prompts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--prompts", default="data/evaluation/v2/prompts.jsonl")
    parser.add_argument("--output", default="artifacts/chat_evaluation.json")
    parser.add_argument("--max-new-tokens", type=int, default=160)
    args = parser.parse_args()
    if args.max_new_tokens < 1:
        parser.error("--max-new-tokens must be positive")

    checkpoint_path = Path(args.checkpoint)
    if not checkpoint_path.is_file():
        parser.error(f"Checkpoint not found: {checkpoint_path}")
    checkpoint_bytes = checkpoint_path.read_bytes()
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    if checkpoint.get("tokenizer_type") != "byte-subword":
        parser.error("Chat V2 evaluation requires a byte-subword checkpoint")
    tokenizer_path = checkpoint_path.parent / checkpoint["tokenizer_file"]
    tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
    if tokenizer.vocab_size != checkpoint["vocab_size"]:
        parser.error("Checkpoint and tokenizer vocabulary sizes do not match")

    model_config = checkpoint.get("model_config") or {
        **checkpoint.get("config", {}),
        "block_size": checkpoint["block_size"],
    }
    model = BharatLM(checkpoint["vocab_size"], **model_config)
    model.load_state_dict(checkpoint["model_state"])
    model.eval()

    prompts = load_prompts(Path(args.prompts))
    results = []
    bos_id = tokenizer.special_id("<|bos|>")
    user_id = tokenizer.special_id("<|user|>")
    assistant_id = tokenizer.special_id("<|assistant|>")
    end_id = tokenizer.special_id("<|end|>")
    for row in prompts:
        prompt_ids = [bos_id, user_id, *tokenizer.encode(row["prompt"]), assistant_id]
        if len(prompt_ids) >= int(checkpoint["block_size"]):
            raise ValueError(f"Prompt {row['id']} is too long for the checkpoint context")
        with torch.no_grad():
            output_ids = model.generate(
                torch.tensor([prompt_ids], dtype=torch.long),
                max_new_tokens=args.max_new_tokens,
                temperature=1.0,
                top_k=None,
                do_sample=False,
                stop_token_id=end_id,
            )[0].tolist()
        answer_ids = output_ids[len(prompt_ids):]
        answer = tokenizer.decode(answer_ids)
        answer = answer.split("<|end|>", 1)[0].strip()
        results.append({
            "id": row["id"],
            "language": row["language"],
            "category": row.get("category", "general"),
            "prompt": row["prompt"],
            "generated_answer": answer,
            "human_review": {
                "instruction_following_0_to_2": None,
                "factuality_0_to_2": None,
                "language_quality_0_to_2": None,
                "overall_0_to_2": None,
                "reviewer_notes": None,
            },
        })

    report = {
        "status": "generated_needs_human_review",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checkpoint": checkpoint_path.name,
        "checkpoint_sha256": hashlib.sha256(checkpoint_bytes).hexdigest(),
        "tokenizer": "byte-subword",
        "decode_mode": "deterministic_greedy",
        "prompt_pack": str(args.prompts),
        "prompt_count": len(results),
        "evaluation_scope": (
            "Frozen development prompt pack. Outputs are unscored until a human reviews them; "
            "this is not a hidden benchmark or a claim of answer accuracy."
        ),
        "results": results,
    }
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
