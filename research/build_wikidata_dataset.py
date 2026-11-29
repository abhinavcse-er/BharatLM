"""Build a bounded Hindi-English entity-description corpus from Wikidata CC0 data."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ENDPOINT = "https://query-next.wikidata.org/sparql"
POLICY_URL = "https://www.wikidata.org/wiki/Wikidata:Licensing"
LICENSE_URL = "https://creativecommons.org/publicdomain/zero/1.0/"
USER_AGENT = (
    "BharatLM-DatasetBuilder/1.0 "
    "(https://github.com/abhinavcse-er/BharatLM) Python/3.11"
)
QUERY_TEMPLATE = """PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>

SELECT ?item ?labelEn ?descriptionEn ?labelHi ?descriptionHi
WHERE {
  ?item rdfs:label ?labelEn .
  ?item rdfs:label ?labelHi .
  ?item schema:description ?descriptionEn .
  ?item schema:description ?descriptionHi .
  FILTER(LANG(?labelEn) = "en")
  FILTER(LANG(?descriptionEn) = "en")
  FILTER(LANG(?labelHi) = "hi")
  FILTER(LANG(?descriptionHi) = "hi")
}
ORDER BY SHA256(STR(?item))
LIMIT {limit}
"""
QID_RE = re.compile(r"Q[1-9][0-9]*$")
DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
ENGLISH_RE = re.compile(r"[A-Za-z]")


def _value(binding: dict, key: str) -> str:
    node = binding.get(key)
    if not isinstance(node, dict) or not isinstance(node.get("value"), str):
        return ""
    return " ".join(node["value"].replace("\x00", "").split()).strip()


def extract_records(payload: dict) -> tuple[list[dict], dict[str, int]]:
    """Validate and deduplicate bilingual entity rows from SPARQL JSON."""
    bindings = payload.get("results", {}).get("bindings")
    if not isinstance(bindings, list):
        raise ValueError("Wikidata response is missing results.bindings")

    records: dict[str, dict] = {}
    rejected = {
        "invalid_qid": 0,
        "missing_text": 0,
        "missing_devanagari": 0,
        "missing_english": 0,
        "duplicates": 0,
    }
    for binding in bindings:
        if not isinstance(binding, dict):
            rejected["missing_text"] += 1
            continue
        item_uri = _value(binding, "item")
        qid = item_uri.rsplit("/", 1)[-1]
        english_label = _value(binding, "labelEn")
        english_description = _value(binding, "descriptionEn")
        hindi_label = _value(binding, "labelHi")
        hindi_description = _value(binding, "descriptionHi")

        if not QID_RE.fullmatch(qid) or not item_uri.startswith("http"):
            rejected["invalid_qid"] += 1
            continue
        if any(len(text) < 3 for text in (
            english_label, english_description, hindi_label, hindi_description
        )):
            rejected["missing_text"] += 1
            continue
        if not ENGLISH_RE.search(english_label + " " + english_description):
            rejected["missing_english"] += 1
            continue
        if not DEVANAGARI_RE.search(hindi_label + " " + hindi_description):
            rejected["missing_devanagari"] += 1
            continue
        if qid in records:
            rejected["duplicates"] += 1
            continue

        records[qid] = {
            "qid": qid,
            "url": f"https://www.wikidata.org/wiki/{qid}",
            "english_label": english_label,
            "english_description": english_description,
            "hindi_label": hindi_label,
            "hindi_description": hindi_description,
        }

    result = sorted(records.values(), key=lambda row: int(row["qid"][1:]))
    return result, rejected


def fetch_wikidata(limit: int = 600) -> tuple[dict, str]:
    """Fetch one bounded query, retrying politely on transient throttling."""
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    query = QUERY_TEMPLATE.replace("{limit}", str(limit))
    body = urlencode({"query": query}).encode("utf-8")
    request = Request(
        ENDPOINT,
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            with urlopen(request, timeout=75) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return payload, query
        except HTTPError as exc:
            last_error = exc
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise RuntimeError(f"Wikidata query failed with HTTP {exc.code}") from exc
            retry_after = exc.headers.get("Retry-After", "")
            delay = int(retry_after) if retry_after.isdigit() else (2 ** attempt) * 5
            time.sleep(min(max(delay, 2), 30))
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == 3:
                break
            time.sleep((2 ** attempt) * 3)
    raise RuntimeError(f"Could not retrieve Wikidata rows after retries: {last_error}")


def render_record(record: dict) -> str:
    """Render a same-entity English/Hindi pair; this is alignment, not translation."""
    return (
        f"Entity: {record['qid']}\n"
        f"English: {record['english_label']}. {record['english_description']}\n"
        f"Hindi: {record['hindi_label']}। {record['hindi_description']}\n"
        f"Wikidata: {record['url']}"
    )


def build_dataset(
    raw_dir: Path,
    output_dir: Path,
    manifest_path: Path,
    limit: int = 600,
    min_records: int = 250,
    chunk_size: int = 25,
) -> dict:
    if not 1 <= min_records <= limit <= 1000:
        raise ValueError("Require 1 <= min_records <= limit <= 1000")
    if not 5 <= chunk_size <= 100:
        raise ValueError("chunk_size must be between 5 and 100")
    raw_dir.mkdir(parents=True, exist_ok=True)
    existing_txt = sorted(raw_dir.glob("*.txt"))
    if existing_txt:
        raise ValueError(
            "Refusing to mix downloaded Wikidata rows with existing raw text: "
            + ", ".join(path.name for path in existing_txt[:5])
        )

    payload, query = fetch_wikidata(limit)
    records, rejected = extract_records(payload)
    if len(records) < min_records:
        raise ValueError(
            f"Wikidata returned only {len(records)} valid bilingual records; "
            f"at least {min_records} are required. Rejection counts: {rejected}"
        )

    records = records[:limit]
    chunks = [records[i:i + chunk_size] for i in range(0, len(records), chunk_size)]
    reviewed_on = datetime.now(timezone.utc).date().isoformat()
    query_sha256 = hashlib.sha256(query.encode("utf-8")).hexdigest()
    source_entries = []

    for index, chunk in enumerate(chunks, start=1):
        filename = f"wikidata_hi_en_{index:03d}.txt"
        body = "\n\n".join(render_record(row) for row in chunk) + "\n"
        (raw_dir / filename).write_text(body, encoding="utf-8")
        source_entries.append({
            "file": filename,
            "title": f"Wikidata bilingual entity labels and descriptions (shard {index})",
            "url": ENDPOINT,
            "license": "CC0-1.0",
            "license_url": LICENSE_URL,
            "language": "mul",
            "languages": ["en", "hi"],
            "attribution": (
                "Wikidata contributors; structured data is released under CC0 1.0. "
                "Attribution is retained as a courtesy."
            ),
            "reviewed_for_ml": True,
            "reviewed_on": reviewed_on,
            "reviewed_by": "AI-assisted source and scope review (ChatGPT; maintainer can re-check)",
            "review_method": (
                "Checked Wikidata's official licensing policy and limited extraction to "
                "structured entity labels/descriptions. This is not legal advice or a human legal sign-off."
            ),
            "policy_url": POLICY_URL,
            "query_sha256": query_sha256,
            "records_in_shard": len(chunk),
        })

    manifest = {
        "schema_version": 2,
        "dataset_version": "1.0.0",
        "sources": source_entries,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "source_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    preview_lines = [
        "# BharatLM Dataset v1 — bilingual entity-alignment preview",
        "# Each English/Hindi pair describes the same Wikidata entity; it is not asserted to be a literal translation.",
        "",
    ]
    preview_lines.extend(render_record(row) + "\n" for row in records[:8])
    (output_dir / "dataset_preview.txt").write_text(
        "\n\n".join(preview_lines).strip() + "\n",
        encoding="utf-8",
    )

    report = {
        "status": "source_downloaded_and_validated",
        "dataset_version": "1.0.0",
        "source": "Wikidata structured entity labels and descriptions",
        "source_endpoint": ENDPOINT,
        "source_policy": POLICY_URL,
        "license": "CC0-1.0",
        "license_url": LICENSE_URL,
        "language_pair": ["en", "hi"],
        "record_type": "same-entity bilingual label and description alignment",
        "not_a_translation_claim": True,
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "query_sha256": query_sha256,
        "records_requested": limit,
        "records_accepted": len(records),
        "records_rejected": rejected,
        "documents_created": len(chunks),
        "chunk_size": chunk_size,
        "minimum_records_required": min_records,
        "review": {
            "reviewed_by": "AI-assisted source and scope review (ChatGPT)",
            "reviewed_on": reviewed_on,
            "review_method": (
                "Official Wikidata structured-data CC0 policy checked; only English and Hindi "
                "entity labels/descriptions were requested; malformed, duplicate and non-Devanagari "
                "Hindi rows are rejected. Human legal sign-off is not claimed."
            ),
        },
        "dataset_preview": [
            {
                "qid": row["qid"],
                "english": f"{row['english_label']}: {row['english_description']}",
                "hindi": f"{row['hindi_label']}: {row['hindi_description']}",
            }
            for row in records[:8]
        ],
        "warning": (
            "This is a small research corpus of aligned entity labels/descriptions, not parallel "
            "sentence translation, not web-page prose and not a foundation-model-scale corpus. "
            "Review the artifact and source terms before public redistribution."
        ),
    }
    (output_dir / "builder_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=Path("data/raw"))
    parser.add_argument("--output-dir", type=Path, default=Path("processed"))
    parser.add_argument("--manifest", type=Path, default=Path("processed/sources.json"))
    parser.add_argument("--limit", type=int, default=600)
    parser.add_argument("--min-records", type=int, default=250)
    parser.add_argument("--chunk-size", type=int, default=25)
    args = parser.parse_args()
    try:
        build_dataset(
            args.raw_dir,
            args.output_dir,
            args.manifest,
            args.limit,
            args.min_records,
            args.chunk_size,
        )
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
