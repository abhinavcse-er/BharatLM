"""Prepare a reproducible, license-audited text corpus from data/raw/*.txt."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

ALLOWED_LICENSES = {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "PUBLIC-DOMAIN"}
WHITESPACE = re.compile(r"\\s+")


def clean_text(text: str) -> str:
    text = text.replace("\\ufeff", "").replace("\\x00", "")
    return WHITESPACE.sub(" ", text).strip()


def prepare(raw_dir: Path, manifest_path: Path, output_dir: Path, validation_ratio: float = 0.1, seed: int = 42) -> dict:
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources = manifest.get("sources")
    if not isinstance(sources, list):
        raise ValueError("Manifest must contain a 'sources' list")

    records = {}
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Each source entry must be an object")
        required = ("file", "title", "url", "license")
        if any(not isinstance(source.get(k), str) or not source[k].strip() for k in required):
            raise ValueError(f"Each source needs non-empty fields: {', '.join(required)}")
        filename = source["file"]
        if Path(filename).name != filename or not filename.endswith(".txt"):
            raise ValueError(f"Only simple .txt filenames are allowed: {filename!r}")
        if filename in records:
            raise ValueError(f"Duplicate manifest entry for {filename}")
        if source["license"].upper() not in ALLOWED_LICENSES:
            raise ValueError(f"License not approved for training: {source['license']} ({filename})")
        records[filename] = source

    raw_files = sorted(p for p in raw_dir.glob("*.txt") if p.is_file())
    raw_names = {p.name for p in raw_files}
    if not raw_files:
        raise ValueError(f"No .txt corpus files found in {raw_dir}")
    if raw_names != set(records):
        missing = sorted(raw_names - set(records))
        absent = sorted(set(records) - raw_names)
        raise ValueError(f"Manifest/file mismatch; missing metadata={missing}, missing files={absent}")

    docs = []
    seen = set()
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

    # Stable split by document hash: no document can leak across train/validation.
    docs.sort(key=lambda item: hashlib.sha256(f"{seed}:{item[0]}".encode()).hexdigest())
    val_count = max(1, round(len(docs) * validation_ratio))
    if val_count >= len(docs):
        val_count = 1
    validation_docs = docs[:val_count]
    training_docs = docs[val_count:]

    output_dir.mkdir(parents=True, exist_ok=True)
    train_text = "\\n\\n".join(text for _, text in training_docs) + "\\n"
    val_text = "\\n\\n".join(text for _, text in validation_docs) + "\\n"
    (output_dir / "train.txt").write_text(train_text, encoding="utf-8")
    (output_dir / "validation.txt").write_text(val_text, encoding="utf-8")

    report = {
        "status": "prepared",
        "seed": seed,
        "validation_ratio": validation_ratio,
        "documents_total": len(docs),
        "documents_train": len(training_docs),
        "documents_validation": len(validation_docs),
        "duplicates_removed": len(raw_files) - len(docs),
        "characters_train": len(train_text),
        "characters_validation": len(val_text),
        "licenses": sorted({records[name]["license"] for name, _ in docs}),
        "sources": [
            {"file": name, "title": records[name]["title"], "url": records[name]["url"],
             "license": records[name]["license"], "attribution": records[name].get("attribution", "")}
            for name, _ in docs
        ],
        "warning": "This report records declared source metadata; verify each source's terms and attribution before training or redistribution."
    }
    (output_dir / "dataset_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8"
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--manifest", type=Path, default=Path("data/sources.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/processed"))
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    try:
        report = prepare(args.raw_dir, args.manifest, args.output_dir, args.validation_ratio, args.seed)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
