# BharatLM Parallel Dataset v1 — English ↔ Hindi

This directory defines the acquisition and preparation contract for a real sentence-aligned English-Hindi corpus. **No third-party corpus is bundled here yet.** Do not treat synthetic test fixtures or Wikidata entity labels as a translation corpus.

## Candidate sources and rights status

- **IIT Bombay English-Hindi Parallel Corpus:** the official page states CC BY-NC 4.0 for the compiled corpus and notes that component corpora retain their respective licenses. This is not approved by the current BharatLM training gate because it is non-commercial.
- **Samanantar:** OPUS describes the packaging as CC0, while explicitly noting that the underlying texts are not owned by the dataset publisher and have their own rights. CC0 on packaging alone is not enough to approve every underlying source. Review component/source rights before adding rows.
- No corpus is approved merely because it is publicly downloadable. Record the exact upstream source/component license, ML permission, commercial-use status, attribution and privacy review.

References:
- IIT Bombay official corpus page: https://www.cfilt.iitb.ac.in/iitb_parallel/
- IIT Bombay corpus paper: https://aclanthology.org/L18-1548/
- Samanantar OPUS record: https://opus.nlpl.eu/datasets/Samanantar

## Input format

Use UTF-8 TSV with a header:

~~~tsv
source_id	document_id	en	hi
approved-source-a	doc-0001	Mahatma Gandhi	महात्मा गांधी
approved-source-a	doc-0002	Good morning	सुप्रभात
~~~

document_id is strongly recommended. The splitter keeps all pairs from one document in the same partition. If absent, each pair becomes its own group; this cannot prevent document-level leakage.

## Source manifest

Copy sources.template.json and fill it only after a human has reviewed the exact source/component license and data. The tool rejects non-approved licenses, non-commercial terms, unknown sources, missing attribution, unreviewed ML permission, sources not reviewed for privacy, and any source not explicitly attested as containing no personal data.

These checks validate declarations; they do not independently prove legal rights, detect all personal data, or judge translation quality. Never set review flags to true just to make a run pass.

## Prepare

~~~bash
uv run --locked --group dev python -m research.prepare_parallel_data \
  --input data/parallel/raw/pairs.tsv \
  --source-manifest data/parallel/sources.json \
  --output-dir artifacts/parallel-v1 \
  --validation-ratio 0.1 --seed 42
~~~

Outputs:
- train.jsonl and validation.jsonl retain sentence pairs and source IDs;
- train.txt and validation.txt render both translation directions for the existing causal language-model trainer;
- dataset_report.json records source metadata, rejected-row counts, deterministic split details and SHA-256 fingerprints.

Filtering checks empty/overlong rows, duplicate pairs, basic Latin/Devanagari script and unknown source IDs. These are hygiene checks, not semantic translation validation. Human-review a sample from every source and keep an independent test set out of training and tuning.

## Model limitation

The current BharatLM decoder-only model is a tiny educational language model, not a dedicated encoder-decoder translation architecture. Formatting pairs as next-token training examples is an experiment, not a guarantee of translation ability. Do not train or deploy a new checkpoint until the corpus is sufficiently large, rights-cleared, reviewed, and GPU training/evaluation is available.
