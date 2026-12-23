"""Prepare a provenance-tracked text corpus from authorized UTF-8 documents."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
import re
from pathlib import Path

ALLOWED_LICENSES = {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PUBLIC-DOMAIN"}
LANGUAGE_TAG = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*")


def clean_text(text: str) -> str:
    """Normalize line endings and whitespace without flattening paragraphs."""
    text = text.replace("\ufeff", "").replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _https_url(value: str) -> bool:
    return value.startswith("https://") and len(value) > len("https://")


def prepare(
    raw_dir: Path,
    manifest_path: Path,
    output_dir: Path,
    validation_ratio: float = 0.1,
    seed: int = 42,
    sample_mode: bool = False,
) -> dict:
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    if seed < 0:
        raise ValueError("seed must be non-negative")

    raw_files = sorted(p for p in raw_dir.glob("*.txt") if p.is_file())
    if not raw_files:
        raise ValueError(f"No .txt corpus files found in {raw_dir}")

    records: dict[str, dict] = {}
    dataset_version = "sample"
    if sample_mode:
        records = {
            path.name: {
                "title": f"Unverified sample fixture: {path.name}",
                "url": "https://example.invalid/sample-fixture",
                "license": "UNVERIFIED-SAMPLE",
                "license_url": "",
                "language": "und",
                "attribution": "Pipeline smoke test only; not approved training data.",
                "reviewed_for_ml": False,
                "reviewed_on": "",
                "reviewed_by": "",
            }
            for path in raw_files
        }
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema_version") != 2:
            raise ValueError("Manifest schema_version must be 2; see data/DATASET_GUIDE.md")
        dataset_version = manifest.get("dataset_version", "1.0.0")
        if not isinstance(dataset_version, str) or not dataset_version.strip():
            raise ValueError("Manifest dataset_version must be a non-empty string")

        sources = manifest.get("sources")
        if not isinstance(sources, list):
            raise ValueError("Manifest must contain a 'sources' list")
        for source in sources:
            if not isinstance(source, dict):
                raise ValueError("Each source entry must be an object")
            required = (
                "file", "title", "url", "license", "license_url", "language",
                "attribution", "reviewed_for_ml", "reviewed_on", "reviewed_by",
                "review_method",
            )
            for key in required:
                value = source.get(key)
                if key == "reviewed_for_ml":
                    if value is not True:
                        raise ValueError(
                            f"Source {source.get('file', '<unknown>')} must have reviewed_for_ml: true"
                        )
                elif not isinstance(value, str) or not value.strip():
                    raise ValueError(
                        f"Each source needs non-empty fields: {', '.join(required)}"
                    )

            filename = source["file"]
            if Path(filename).name != filename or not filename.endswith(".txt"):
                raise ValueError(f"Only simple .txt filenames are allowed: {filename!r}")
            if filename in records:
                raise ValueError(f"Duplicate manifest entry for {filename}")
            if not _https_url(source["url"]) or not _https_url(source["license_url"]):
                raise ValueError(f"Source and license URLs must use HTTPS: {filename}")
            if not LANGUAGE_TAG.fullmatch(source["language"]):
                raise ValueError(f"Invalid BCP-47-style language tag for {filename}: {source['language']!r}")
            languages = source.get("languages", [source["language"]])
            if (
                not isinstance(languages, list)
                or not languages
                or any(not isinstance(code, str) or not LANGUAGE_TAG.fullmatch(code) for code in languages)
            ):
                raise ValueError(f"languages must be a non-empty list of language tags: {filename}")
            license_name = source["license"].upper()
            if license_name not in ALLOWED_LICENSES:
                raise ValueError(f"License not approved for training: {source['license']} ({filename})")
            try:
                date.fromisoformat(source["reviewed_on"])
            except ValueError as exc:
                raise ValueError(f"reviewed_on must use YYYY-MM-DD for {filename}") from exc
            records[filename] = {**source, "license": license_name, "languages": languages}

        raw_names = {p.name for p in raw_files}
        if raw_names != set(records):
            missing = sorted(raw_names - set(records))
            absent = sorted(set(records) - raw_names)
            raise ValueError(f"Manifest/file mismatch; missing metadata={missing}, missing files={absent}")

    docs: list[tuple[str, str]] = []
    seen: set[str] = set()
    for path in raw_files:
        content = clean_text(path.read_text(encoding="utf-8"))
        if len(content) < 100:
            raise ValueError(f"Document too short (<100 characters): {path.name}")
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        docs.append((path.name, content))

    if len(docs) < 2:
        raise ValueError("At least two unique source documents are required for a document-level split")

    docs.sort(key=lambda item: hashlib.sha256(f"{seed}:{item[0]}".encode()).hexdigest())
    val_count = max(1, round(len(docs) * validation_ratio))
    if val_count >= len(docs):
        val_count = 1
    validation_docs = docs[:val_count]
    training_docs = docs[val_count:]

    output_dir.mkdir(parents=True, exist_ok=True)
    train_text = "\n\n".join(text for _, text in training_docs) + "\n"
    val_text = "\n\n".join(text for _, text in validation_docs) + "\n"
    train_sha256 = hashlib.sha256(train_text.encode("utf-8")).hexdigest()
    validation_sha256 = hashlib.sha256(val_text.encode("utf-8")).hexdigest()
    (output_dir / "train.txt").write_text(train_text, encoding="utf-8")
    (output_dir / "validation.txt").write_text(val_text, encoding="utf-8")

    def language_counts(items: list[tuple[str, str]]) -> dict[str, int]:
        counts: Counter[str] = Counter()
        for name, _ in items:
            counts.update(records[name].get("languages", [records[name]["language"]]))
        return dict(sorted(counts.items()))

    fingerprint_items = []
    for name, content in sorted(docs):
        source = records[name]
        fingerprint_items.append({
            "file": name,
            "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "language": source["language"],
            "languages": source.get("languages", [source["language"]]),
            "title": source["title"],
            "license": source["license"],
            "url": source["url"],
            "license_url": source["license_url"],
            "attribution": source["attribution"],
            "reviewed_for_ml": source["reviewed_for_ml"],
            "reviewed_on": source["reviewed_on"],
            "reviewed_by": source["reviewed_by"],
            "review_method": source.get("review_method", ""),
            "policy_url": source.get("policy_url", ""),
            "query_sha256": source.get("query_sha256", ""),
        })
    fingerprint_payload = {
        "dataset_version": dataset_version,
        "seed": seed,
        "validation_ratio": validation_ratio,
        "documents": fingerprint_items,
    }
    dataset_sha256 = hashlib.sha256(
        json.dumps(fingerprint_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()

    report = {
        "dataset_version": dataset_version,
        "dataset_sha256": dataset_sha256,
        "status": "sample_only_not_for_training" if sample_mode else "prepared_source_review_attested",
        "sample_mode": sample_mode,
        "training_eligible": not sample_mode,
        "source_review_attested": not sample_mode,
        "seed": seed,
        "validation_ratio": validation_ratio,
        "documents_total": len(docs),
        "documents_train": len(training_docs),
        "documents_validation": len(validation_docs),
        "documents_by_language": language_counts(docs),
        "train_documents_by_language": language_counts(training_docs),
        "validation_documents_by_language": language_counts(validation_docs),
        "duplicates_removed": len(raw_files) - len(docs),
        "characters_train": len(train_text),
        "characters_validation": len(val_text),
        "train_sha256": train_sha256,
        "validation_sha256": validation_sha256,
        "licenses": [] if sample_mode else sorted({records[name]["license"] for name, _ in docs}),
        "sources": [
            {
                "file": name,
                "title": records[name]["title"],
                "url": records[name]["url"],
                "license": records[name]["license"],
                "license_url": records[name]["license_url"],
                "language": records[name]["language"],
                "languages": records[name].get("languages", [records[name]["language"]]),
                "attribution": records[name]["attribution"],
                "reviewed_for_ml": records[name]["reviewed_for_ml"],
                "reviewed_on": records[name]["reviewed_on"],
                "reviewed_by": records[name]["reviewed_by"],
                "review_method": records[name].get("review_method", ""),
                "policy_url": records[name].get("policy_url", ""),
                "query_sha256": records[name].get("query_sha256", ""),
            }
            for name, _ in docs
        ],
        "warning": (
            "SAMPLE MODE: output is for pipeline smoke testing only. It is not licensed or approved training data."
            if sample_mode else
            "The workflow validates declared source metadata and review records; it does not independently verify source rights. The Wikidata review is AI-assisted, not a human legal sign-off. Re-check source terms, attribution, privacy and redistribution conditions before public release."
        ),
    }
    (output_dir / "dataset_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--manifest", type=Path, default=Path("data/sources.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sample-mode", action="store_true", help="Run a smoke test without claiming source licenses.")
    args = parser.parse_args()
    try:
        report = prepare(
            args.raw_dir, args.manifest, args.output_dir,
            args.validation_ratio, args.seed, args.sample_mode,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
