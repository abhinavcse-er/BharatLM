"""Prepare a provenance-aware English-Hindi parallel corpus from reviewed TSV data."""
from __future__ import annotations
import argparse, csv, hashlib, json, re, unicodedata
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from research.prepare_data import ALLOWED_LICENSES

REQUIRED_COLUMNS = {"source_id", "en", "hi"}
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
LATIN = re.compile(r"[A-Za-z]")

def normalize_sentence(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()

def _load_sources(manifest_path: Path) -> dict[str, dict]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Source manifest must be a JSON object")
    if manifest.get("schema_version") != 1 or not isinstance(manifest.get("sources"), list):
        raise ValueError("Source manifest requires schema_version=1 and a sources list")
    sources = {}
    required = ("source_id", "title", "url", "license", "license_url", "attribution",
                "reviewed_for_ml", "commercial_use_allowed", "privacy_reviewed", "contains_personal_data")
    for source in manifest["sources"]:
        if not isinstance(source, dict):
            raise ValueError("Every source manifest entry must be an object")
        for key in required:
            if key not in source:
                raise ValueError(f"Source entry is missing required field: {key}")
        sid = source["source_id"]
        if not isinstance(sid, str) or not sid.strip() or sid in sources:
            raise ValueError(f"Invalid or duplicate source_id: {sid!r}")
        for key in ("title", "url", "license", "license_url", "attribution"):
            if not isinstance(source[key], str) or not source[key].strip():
                raise ValueError(f"{sid}: {key} must be a non-empty string")
        for key in ("url", "license_url"):
            parsed = urlsplit(source[key])
            if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
                    or any(char.isspace() for char in source[key])):
                raise ValueError(f"{sid}: {key} must be a valid HTTPS URL with a host")
        license_name = source["license"].upper()
        if license_name not in ALLOWED_LICENSES:
            raise ValueError(f"{sid}: license not approved for training: {source['license']}")
        for key in ("reviewed_for_ml", "commercial_use_allowed", "privacy_reviewed"):
            if source[key] is not True:
                raise ValueError(f"{sid}: {key} must be true")
        if source["contains_personal_data"] is not False:
            raise ValueError(f"{sid}: contains_personal_data must be false")
        sources[sid] = {**source, "license": license_name}
    if not sources:
        raise ValueError("No approved sources in manifest")
    return sources

def prepare_parallel_data(input_path: Path, source_manifest_path: Path, output_dir: Path,
                          validation_ratio: float = 0.1, seed: int = 42, max_chars: int = 2000) -> dict:
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    if seed < 0 or max_chars < 10:
        raise ValueError("seed must be non-negative and max_chars must be at least 10")
    sources = _load_sources(source_manifest_path)
    pairs, seen, rejected = [], set(), Counter()
    with input_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        if reader.fieldnames is None or not REQUIRED_COLUMNS.issubset(set(reader.fieldnames)):
            raise ValueError("TSV header must contain source_id, en, hi; document_id is optional")
        input_rows = 0
        for line_number, row in enumerate(reader, start=2):
            input_rows += 1
            sid = (row.get("source_id") or "").strip()
            if sid not in sources:
                raise ValueError(f"Line {line_number}: unknown or unreviewed source_id {sid!r}")
            en, hi = normalize_sentence(row.get("en") or ""), normalize_sentence(row.get("hi") or "")
            if not en or not hi:
                rejected["empty"] += 1; continue
            if len(en) > max_chars or len(hi) > max_chars:
                rejected["too_long"] += 1; continue
            if not LATIN.search(en):
                rejected["english_script"] += 1; continue
            if not DEVANAGARI.search(hi):
                rejected["hindi_script"] += 1; continue
            digest = hashlib.sha256(f"{en}\0{hi}".encode("utf-8")).hexdigest()
            if digest in seen:
                rejected["duplicate_pair"] += 1; continue
            seen.add(digest)
            doc = (row.get("document_id") or "").strip()
            pairs.append({"id": digest[:20], "source_id": sid, "document_id": doc or None,
                          "group_id": f"{sid}:{doc}" if doc else f"pair:{digest}",
                          "en": en, "hi": hi, "pair_sha256": digest})
    if len(pairs) < 2:
        raise ValueError("At least two unique valid sentence pairs are required")
    groups = {}
    for pair in pairs:
        groups.setdefault(pair["group_id"], []).append(pair)
    if len(groups) < 2:
        raise ValueError("At least two distinct document_id groups are required for a leakage-safe split")
    ordered = sorted(groups, key=lambda g: hashlib.sha256(f"{seed}:{g}".encode()).hexdigest())
    target = max(1, round(len(pairs) * validation_ratio))
    validation_groups, validation_count = set(), 0
    for group in ordered:
        if validation_count >= target or len(validation_groups) + 1 == len(ordered):
            break
        validation_groups.add(group); validation_count += len(groups[group])
    if not validation_groups:
        validation_groups.add(ordered[0])
    train = [p for p in pairs if p["group_id"] not in validation_groups]
    validation = [p for p in pairs if p["group_id"] in validation_groups]
    if not train or not validation:
        raise ValueError("Unable to create non-empty split; provide more document groups")
    output_dir.mkdir(parents=True, exist_ok=True)
    def write_jsonl(name, rows):
        clean = [{k:p[k] for k in ("id","source_id","document_id","en","hi","pair_sha256")} for p in rows]
        payload = "".join(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n" for p in clean)
        (output_dir / name).write_text(payload, encoding="utf-8")
        return hashlib.sha256(payload.encode()).hexdigest()
    def to_lm_text(rows):
        return "\n\n".join(
            f"Translate English to Hindi.\nEnglish: {p['en']}\nHindi: {p['hi']}\n"
            f"Translate Hindi to English.\nHindi: {p['hi']}\nEnglish: {p['en']}" for p in rows
        ) + "\n"
    train_hash, val_hash = write_jsonl("train.jsonl", train), write_jsonl("validation.jsonl", validation)
    train_text, val_text = to_lm_text(train), to_lm_text(validation)
    (output_dir / "train.txt").write_text(train_text, encoding="utf-8")
    (output_dir / "validation.txt").write_text(val_text, encoding="utf-8")
    report = {
        "status":"prepared_source_review_attested", "dataset_version":"1.0.0",
        "created_at_utc":datetime.now(timezone.utc).isoformat(), "seed":seed,
        "validation_ratio_requested":validation_ratio,
        "split_unit":"document_id; pair-level fallback only when document_id is absent",
        "input_rows":input_rows, "valid_unique_pairs":len(pairs), "train_pairs":len(train),
        "validation_pairs":len(validation), "document_groups_total":len(groups),
        "document_groups_validation":len(validation_groups), "rejected":dict(sorted(rejected.items())),
        "source_pair_counts":dict(sorted(Counter(p["source_id"] for p in pairs).items())),
        "sources":[{"source_id":sid,"title":s["title"],"url":s["url"],"license":s["license"],
                    "license_url":s["license_url"],"attribution":s["attribution"]}
                   for sid,s in sorted(sources.items())],
        "train_jsonl_sha256":train_hash, "validation_jsonl_sha256":val_hash,
        "train_text_sha256":hashlib.sha256(train_text.encode()).hexdigest(),
        "validation_text_sha256":hashlib.sha256(val_text.encode()).hexdigest(),
        "training_eligible":True, "sample_mode":False,
        "quality_warning":"Script checks and deduplication do not establish translation correctness. Human-review a sample and use an independent held-out test set.",
        "rights_warning":"Eligibility reflects maintainer-provided attestations, not automated legal verification. Review each underlying component/source license, commercial-use rights, attribution, privacy and redistribution terms."
    }
    report["dataset_sha256"] = hashlib.sha256(json.dumps(
        {"sources":report["sources"],"train":train_hash,"validation":val_hash,"seed":seed},
        ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    (output_dir / "dataset_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--source-manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/parallel-v1"))
    parser.add_argument("--validation-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--max-chars", type=int, default=2000)
    args = parser.parse_args()
    try:
        report = prepare_parallel_data(args.input,args.source_manifest,args.output_dir,
            args.validation_ratio,args.seed,args.max_chars)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__ == "__main__":
    main()
