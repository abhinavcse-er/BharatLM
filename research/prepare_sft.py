"""Prepare reviewed JSONL instruction data for assistant-only SFT."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from research.byte_tokenizer import ByteBPETokenizer
from research.sft_data import prepare_sft_dataset
from research.tokenizer import BPETokenizer, CharTokenizer


def load_tokenizer(kind: str, path: Path):
    if kind == "byte-bpe":
        return ByteBPETokenizer.load(path)
    if kind == "bpe":
        return BPETokenizer.load(path)
    if kind == "char":
        return CharTokenizer.load(path)
    raise ValueError(f"Unsupported tokenizer type: {kind}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Reviewed conversation JSONL")
    parser.add_argument("--tokenizer-file", type=Path, required=True)
    parser.add_argument(
        "--tokenizer-type", choices=("byte-bpe", "bpe", "char"), default="byte-bpe"
    )
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/sft-data"))
    parser.add_argument("--max-length", type=int, default=2049, help="Unshifted sequence length")
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    try:
        tokenizer = load_tokenizer(args.tokenizer_type, args.tokenizer_file)
        report = prepare_sft_dataset(
            args.input,
            args.output_dir,
            tokenizer,
            max_length=args.max_length,
            validation_ratio=args.validation_ratio,
            seed=args.seed,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
