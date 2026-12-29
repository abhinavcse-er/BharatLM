#!/usr/bin/env python3
"""Validate Telegraph judgment evaluation-pool JSONL rows locally.

This checks the public row-shape and length rules. It cannot check live-pool
duplicates, semantic quality, provenance signatures, or Anjoman admission.
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

TEXT_LIMITS = {
    "prompt": (16, 16_000),
    "truth": (8, 32_000),
    "chosen": (8, 32_000),
    "rejected": (8, 32_000),
}
REQUIRED_PREFERENCE_FIELDS = ("prompt", "truth", "chosen", "rejected")


def normalise(value: str) -> str:
    """Match the documented NFC + collapsed-whitespace prompt normalisation."""
    return " ".join(unicodedata.normalize("NFC", value).split())


def validate_row(row: Any, line_number: int, expected_intent: str | None = None):
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(row, dict):
        return [f"line {line_number}: expected a JSON object"], warnings

    label_kind = row.get("label_kind")
    if label_kind != "preference_pair":
        errors.append(
            f"line {line_number}: label_kind must be 'preference_pair'; "
            "this validator currently supports preference_pair rows only"
        )
        return errors, warnings

    for field in REQUIRED_PREFERENCE_FIELDS:
        value = row.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"line {line_number}: {field} must be a non-empty string")
            continue
        low, high = TEXT_LIMITS[field]
        length = len(normalise(value))
        if length < low:
            errors.append(f"line {line_number}: {field} is too short ({length} < {low})")
        if length > high:
            errors.append(f"line {line_number}: {field} is too long ({length} > {high})")

    prompt = row.get("prompt")
    truth = row.get("truth")
    chosen = row.get("chosen")
    rejected = row.get("rejected")
    if all(isinstance(v, str) for v in (truth, chosen, rejected)):
        if normalise(chosen) == normalise(rejected):
            errors.append(f"line {line_number}: chosen and rejected must differ")
        if normalise(truth) == normalise(rejected):
            errors.append(f"line {line_number}: truth and rejected must differ")

    if isinstance(prompt, str) and len(normalise(prompt)) > 400:
        warnings.append(
            f"line {line_number}: prompt exceeds the judge's documented 400-char read window"
        )
    if isinstance(truth, str) and len(normalise(truth)) > 700:
        warnings.append(
            f"line {line_number}: truth exceeds the judge's documented 700-char read window"
        )

    intent_id = row.get("intent_id")
    if expected_intent and intent_id != expected_intent:
        errors.append(
            f"line {line_number}: intent_id {intent_id!r} does not match "
            f"expected {expected_intent!r}"
        )

    provenance = row.get("provenance")
    if isinstance(provenance, dict):
        source_kind = provenance.get("source_kind")
        if source_kind in {"llm", "synthetic", "generated", "model"}:
            warnings.append(
                f"line {line_number}: source_kind={source_kind!r} is unverified "
                "under the documented provenance rules"
            )
        source_url = provenance.get("source_url")
        if source_url is not None and (
            not isinstance(source_url, str)
            or not source_url.startswith(("https://", "http://"))
        ):
            errors.append(f"line {line_number}: provenance.source_url must be http(s)")
    elif provenance is not None:
        errors.append(f"line {line_number}: provenance must be an object when supplied")

    return errors, warnings


def validate_file(path: Path, expected_intent: str | None = None):
    errors: list[str] = []
    warnings: list[str] = []
    seen_prompts: dict[str, int] = {}
    rows = 0

    try:
        stream = path.open("r", encoding="utf-8")
    except OSError as exc:
        return 0, [f"cannot open {path}: {exc}"], []

    with stream:
        for line_number, raw_line in enumerate(stream, start=1):
            if not raw_line.strip():
                errors.append(f"line {line_number}: blank lines are not valid JSONL rows")
                continue
            try:
                row = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                errors.append(f"line {line_number}: invalid JSON: {exc.msg}")
                continue

            rows += 1
            row_errors, row_warnings = validate_row(row, line_number, expected_intent)
            errors.extend(row_errors)
            warnings.extend(row_warnings)

            if isinstance(row, dict) and isinstance(row.get("prompt"), str):
                key = normalise(row["prompt"])
                if key in seen_prompts:
                    errors.append(
                        f"line {line_number}: duplicate normalised prompt; "
                        f"first seen on line {seen_prompts[key]}"
                    )
                else:
                    seen_prompts[key] = line_number

    return rows, errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jsonl", type=Path, help="JSON Lines file to validate")
    parser.add_argument("--intent", help="expected canonical intent name")
    args = parser.parse_args()

    rows, errors, warnings = validate_file(args.jsonl, args.intent)
    print(f"Rows read: {rows}")
    for warning in warnings:
        print(f"WARNING: {warning}")
    for error in errors:
        print(f"ERROR: {error}")
    if errors:
        print(f"FAILED: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"PASS: {rows} row(s), {len(warnings)} warning(s)")
    print(
        "NOTE: local validation does not query the live pool or guarantee "
        "admission, uniqueness, or verified provenance."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
