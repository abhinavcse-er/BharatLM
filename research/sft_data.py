"""Prepare provenance-checked instruction examples with assistant-only loss labels."""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from urllib.parse import urlsplit

ALLOWED_LICENSES = {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PUBLIC-DOMAIN"}
SUPPORTED_LANGUAGES = {"en", "hi", "hinglish", "mixed"}
ALLOWED_ROLES = {"system", "user", "assistant"}


def validate_record(record: dict) -> dict:
    """Validate one public, licensed, non-personal instruction conversation."""
    if not isinstance(record, dict):
        raise ValueError("Each SFT record must be a JSON object")
    record_id = record.get("id")
    if not isinstance(record_id, str) or not record_id.strip():
        raise ValueError("SFT record needs a non-empty string id")
    language = record.get("language")
    if not isinstance(language, str) or language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language label for {record_id}: {language!r}")

    source = record.get("source")
    if not isinstance(source, dict):
        raise ValueError(f"Record {record_id} needs source provenance metadata")
    url = source.get("url")
    parsed_url = urlsplit(url) if isinstance(url, str) else None
    if not parsed_url or parsed_url.scheme != "https" or not parsed_url.hostname:
        raise ValueError(f"Record {record_id} source URL must be HTTPS")
    license_name = source.get("license")
    if not isinstance(license_name, str) or license_name not in ALLOWED_LICENSES:
        raise ValueError(f"Record {record_id} has an unapproved or missing license")
    if source.get("reviewed_for_ml") is not True:
        raise ValueError(f"Record {record_id} source must be reviewed_for_ml=true")
    if source.get("contains_personal_data") is not False:
        raise ValueError(f"Record {record_id} must explicitly attest contains_personal_data=false")

    messages = record.get("messages")
    if not isinstance(messages, list) or len(messages) < 2:
        raise ValueError(f"Record {record_id} needs at least one user and one assistant message")
    roles = []
    for message in messages:
        if (
            not isinstance(message, dict)
            or not isinstance(message.get("role"), str)
            or message.get("role") not in ALLOWED_ROLES
        ):
            raise ValueError(f"Record {record_id} contains an unsupported message role")
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ValueError(f"Record {record_id} messages need non-empty string content")
        roles.append(message["role"])
    if "user" not in roles or "assistant" not in roles or roles[-1] != "assistant":
        raise ValueError(f"Record {record_id} must contain a user turn and end with an assistant turn")
    if roles.count("system") > 1 or ("system" in roles and roles[0] != "system"):
        raise ValueError(f"Record {record_id} may have one system message, only at the start")

    return record


def encode_conversation(record: dict, tokenizer, max_length: int = 2049) -> dict:
    """Render a chat and mask every target except assistant response content.

    The returned input_ids/labels are already shifted for next-token prediction.
    A label of -100 means that position is not included in the loss.
    """
    record = validate_record(record)
    if max_length < 3:
        raise ValueError("max_length must be at least 3")

    token_ids: list[int] = []
    supervised: list[bool] = []
    for message in record["messages"]:
        role = message["role"]
        header_ids = tokenizer.encode(f"\n### {role.upper()}\n")
        content_ids = tokenizer.encode(message["content"])
        ending_ids = tokenizer.encode("\n")
        token_ids.extend(header_ids)
        supervised.extend([False] * len(header_ids))
        token_ids.extend(content_ids)
        supervised.extend([role == "assistant"] * len(content_ids))
        token_ids.extend(ending_ids)
        supervised.extend([role == "assistant"] * len(ending_ids))

    assistant_tokens = sum(supervised)
    if assistant_tokens == 0:
        raise ValueError(f"Record {record['id']} has no assistant response tokens")
    if assistant_tokens > max_length:
        raise ValueError(
            f"Record {record['id']} assistant response has {assistant_tokens} tokens, "
            f"exceeding max_length={max_length}"
        )
    if len(token_ids) > max_length:
        trim = len(token_ids) - max_length
        first_target = next(index for index, is_target in enumerate(supervised) if is_target)
        if trim > first_target - 1:
            raise ValueError(
                f"Record {record['id']} cannot fit its assistant response and one context token "
                f"within max_length={max_length}"
            )
        token_ids = token_ids[trim:]
        supervised = supervised[trim:]

    # At position t, the model sees token_ids[t] and predicts token_ids[t + 1].
    input_ids = token_ids[:-1]
    labels = [
        token_ids[index + 1] if supervised[index + 1] else -100
        for index in range(len(token_ids) - 1)
    ]
    target_count = sum(label != -100 for label in labels)
    if not input_ids or target_count == 0:
        raise ValueError(f"Record {record['id']} has no trainable assistant targets after shifting")

    source = record["source"]
    return {
        "id": record["id"],
        "language": record["language"],
        "input_ids": input_ids,
        "labels": labels,
        "assistant_target_tokens": target_count,
        "source_url": source["url"],
        "source_license": source["license"],
    }


def _read_jsonl(path: Path) -> list[dict]:
    records = []
    seen_ids = set()
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc
        record = validate_record(record)
        if record["id"] in seen_ids:
            raise ValueError(f"Duplicate SFT record id: {record['id']}")
        seen_ids.add(record["id"])
        records.append(record)
    if len(records) < 2:
        raise ValueError("At least two reviewed SFT records are required for train/validation split")
    return records


def prepare_sft_dataset(
    input_path: str | Path,
    output_dir: str | Path,
    tokenizer,
    max_length: int = 2049,
    validation_ratio: float = 0.1,
    seed: int = 42,
) -> dict:
    """Validate, encode, deterministically split and fingerprint an SFT JSONL corpus."""
    source_path = Path(input_path)
    if not source_path.is_file():
        raise ValueError(f"SFT input file not found: {source_path}")
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    if seed < 0:
        raise ValueError("seed must be non-negative")

    raw_bytes = source_path.read_bytes()
    raw_text = raw_bytes.decode("utf-8")
    records = _read_jsonl(source_path)
    encoded = [encode_conversation(record, tokenizer, max_length) for record in records]

    indices = list(range(len(encoded)))
    random.Random(seed).shuffle(indices)
    validation_count = max(1, round(len(indices) * validation_ratio))
    if validation_count >= len(indices):
        validation_count = 1
    validation_ids = set(indices[:validation_count])
    train_rows = [row for index, row in enumerate(encoded) if index not in validation_ids]
    validation_rows = [row for index, row in enumerate(encoded) if index in validation_ids]

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    def write_jsonl(path: Path, rows: list[dict]) -> None:
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    write_jsonl(destination / "train.jsonl", train_rows)
    write_jsonl(destination / "validation.jsonl", validation_rows)
    report = {
        "status": "prepared",
        "records_total": len(encoded),
        "records_train": len(train_rows),
        "records_validation": len(validation_rows),
        "assistant_target_tokens": sum(row["assistant_target_tokens"] for row in encoded),
        "language_counts": {
            language: sum(row["language"] == language for row in encoded)
            for language in sorted({row["language"] for row in encoded})
        },
        "licenses": sorted({row["source_license"] for row in encoded}),
        "input_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "validation_ratio": validation_ratio,
        "seed": seed,
        "max_length_including_unshifted_sequence": max_length,
        "loss_masking": "assistant_response_tokens_only",
        "privacy_policy": "records must attest contains_personal_data=false",
        "warning": (
            "Automated metadata checks do not replace human review of source terms, "
            "attribution, privacy, or factual quality."
        ),
    }
    (destination / "sft_dataset_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report
