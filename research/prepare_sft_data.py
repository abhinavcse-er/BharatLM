"""Prepare a provenance-tracked, deduplicated chat SFT corpus."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from research.prepare_data import ALLOWED_LICENSES

LANGUAGES = {"en", "hi", "hi-Latn", "hi-en", "mul"}
ROLES = {"system", "user", "assistant"}


def _canonical_messages(messages: list[dict]) -> str:
    return json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _validate_messages(value: object, line_number: int) -> list[dict]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"Line {line_number}: messages must be a non-empty list")
    messages: list[dict] = []
    expected = "user"
    for index, message in enumerate(value):
        if not isinstance(message, dict):
            raise ValueError(f"Line {line_number}: message {index} must be an object")
        role = message.get("role")
        text = message.get("content")
        if not isinstance(role, str) or role not in ROLES or not isinstance(text, str) or not text.strip():
            raise ValueError(f"Line {line_number}: message {index} has invalid role/content")
        text = text.strip()
        if len(text) > 20_000:
            raise ValueError(f"Line {line_number}: message {index} exceeds 20,000 characters")
        if role == "system":
            if index != 0 or messages:
                raise ValueError(f"Line {line_number}: system message is allowed only at the start")
        elif role != expected:
            raise ValueError(
                f"Line {line_number}: expected {expected!r} message, received {role!r}"
            )
        else:
            expected = "assistant" if role == "user" else "user"
        messages.append({"role": role, "content": text})
    if messages[0]["role"] == "system":
        if len(messages) < 3 or messages[1]["role"] != "user":
            raise ValueError(f"Line {line_number}: system message must be followed by a user turn")
    if messages[-1]["role"] != "assistant":
        raise ValueError(f"Line {line_number}: conversation must end with an assistant response")
    return messages


def prepare_sft_data(
    input_path: Path,
    source_manifest_path: Path,
    output_dir: Path,
    validation_ratio: float = 0.1,
    seed: int = 42,
) -> dict:
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    if seed < 0:
        raise ValueError("seed must be non-negative")
    manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("sources"), list):
        raise ValueError("SFT source manifest requires schema_version=1 and a sources list")

    sources: dict[str, dict] = {}
    for source in manifest["sources"]:
        if not isinstance(source, dict):
            raise ValueError("Each SFT source entry must be an object")
        required = ("source_id", "title", "url", "license", "license_url", "attribution", "privacy_reviewed", "contains_personal_data")
        for field in required:
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise ValueError(f"SFT source is missing required field: {field}")
        source_id = source["source_id"]
        if not source_id.strip():
            raise ValueError("SFT source_id must not be empty")
        if source_id in sources:
            raise ValueError(f"Duplicate SFT source_id: {source_id}")
        if not source["url"].startswith("https://") or not source["license_url"].startswith("https://"):
            raise ValueError(f"SFT source URLs must use HTTPS: {source_id}")
        if source["privacy_reviewed"] is not True:
            raise ValueError(f"SFT source must have privacy_reviewed=true: {source_id}")
        if source["contains_personal_data"] is not False:
            raise ValueError(f"SFT source must explicitly attest contains_personal_data=false: {source_id}")
        license_name = source["license"].upper()
        if license_name not in ALLOWED_LICENSES:
            raise ValueError(f"SFT license not approved for training: {source['license']}")
        if source.get("reviewed_for_ml") is not True:
            raise ValueError(f"SFT source must have reviewed_for_ml=true: {source_id}")
        sources[source_id] = {**source, "license": license_name}

    records: list[dict] = []
    seen: set[str] = set()
    seen_ids: set[str] = set()
    input_records = 0
    language_counts: Counter[str] = Counter()
    with input_path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            if not raw_line.strip():
                continue
            try:
                row = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Line {line_number}: invalid JSON: {exc.msg}") from exc
            input_records += 1
            if not isinstance(row, dict):
                raise ValueError(f"Line {line_number}: each JSONL row must be an object")
            source_id = row.get("source_id")
            if not isinstance(source_id, str) or source_id not in sources:
                raise ValueError(f"Line {line_number}: unknown or unreviewed source_id {source_id!r}")
            language = row.get("language")
            if not isinstance(language, str) or language not in LANGUAGES:
                raise ValueError(f"Line {line_number}: language must be one of {sorted(LANGUAGES)}")
            messages = _validate_messages(row.get("messages"), line_number)
            canonical = _canonical_messages(messages)
            fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if fingerprint in seen:
                continue
            seen.add(fingerprint)
            record_id = row.get("id")
            if record_id is None:
                record_id = fingerprint[:16]
            if not isinstance(record_id, str) or not record_id.strip():
                raise ValueError(f"Line {line_number}: id must be a non-empty string")
            if record_id in seen_ids:
                raise ValueError(f"Line {line_number}: duplicate conversation id {record_id!r}")
            seen_ids.add(record_id)
            records.append({
                "id": record_id,
                "source_id": source_id,
                "language": language,
                "messages": messages,
                "_fingerprint": fingerprint,
            })
            language_counts[language] += 1

    if len(records) < 2:
        raise ValueError("At least two unique conversations are required for a train/validation split")
    records.sort(key=lambda row: hashlib.sha256(
        f"{seed}:{row['_fingerprint']}".encode("utf-8")
    ).hexdigest())
    val_count = max(1, round(len(records) * validation_ratio))
    if val_count >= len(records):
        val_count = 1
    validation = records[:val_count]
    training = records[val_count:]

    output_dir.mkdir(parents=True, exist_ok=True)

    def write_jsonl(name: str, rows: list[dict]) -> str:
        path = output_dir / name
        lines = []
        for row in rows:
            clean = {key: row[key] for key in ("id", "source_id", "language", "messages")}
            lines.append(json.dumps(clean, ensure_ascii=False, sort_keys=True))
        payload = "\n".join(lines) + "\n"
        path.write_text(payload, encoding="utf-8")
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    train_hash = write_jsonl("train.jsonl", training)
    validation_hash = write_jsonl("validation.jsonl", validation)
    report = {
        "status": "prepared",
        "dataset_version": manifest.get("dataset_version", "1.0.0"),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "validation_ratio": validation_ratio,
        "conversations_total": len(records),
        "conversations_train": len(training),
        "conversations_validation": len(validation),
        "duplicates_removed": input_records - len(records),
        "languages": dict(sorted(language_counts.items())),
        "sources": [
            {
                "source_id": source_id,
                "title": source["title"],
                "url": source["url"],
                "license": source["license"],
                "license_url": source["license_url"],
                "attribution": source["attribution"],
                "privacy_reviewed": source["privacy_reviewed"],
                "contains_personal_data": source["contains_personal_data"],
            }
            for source_id, source in sorted(sources.items())
        ],
        "train_sha256": train_hash,
        "validation_sha256": validation_hash,
        "training_eligible": True,
        "sample_mode": False,
        "warning": (
            "Training eligibility records maintainer-provided license and privacy attestations. "
            "These are not automated PII detection or independent legal verification. "
            "A human must inspect the complete source and exclude applicant profiles, "
            "personal documents and private application data before attesting."
        ),
    }
    (output_dir / "dataset_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSONL conversations with source_id/language/messages")
    parser.add_argument("--source-manifest", required=True, help="JSON source/license review manifest")
    parser.add_argument("--output-dir", default="artifacts/sft")
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = prepare_sft_data(
        Path(args.input), Path(args.source_manifest), Path(args.output_dir),
        validation_ratio=args.validation_ratio, seed=args.seed,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
