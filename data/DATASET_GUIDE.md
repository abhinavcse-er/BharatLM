# BharatLM dataset guide

BharatLM Dataset v1 is built from a bounded subset of Wikidata's structured entity labels and descriptions in English and Hindi. See [Dataset v1 scope and licence review](DATASET_V1.md).

## Source and licensing

Wikidata's official licensing policy states that structured data is released under CC0. BharatLM requests English and Hindi entity labels/descriptions through the Wikidata Query Service. It does not ingest Wikipedia article text or Wikimedia Commons media.

- Policy: https://www.wikidata.org/wiki/Wikidata:Licensing
- CC0 1.0: https://creativecommons.org/publicdomain/zero/1.0/
- Query API: https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/API

The repository records an AI-assisted source/scope review, not a human legal sign-off. Re-check the official terms and artifact preview before public redistribution.

## Build from GitHub

Open **Actions → Build BharatLM Dataset v1 → Run workflow**. Defaults request up to 600 rows, require at least 250 valid bilingual rows, and create 25-row shards. A push that changes the dataset builder, preparation script, dataset tests, or build workflow also runs the pipeline.

The workflow uploads `bharatlm-dataset-v1` with:

- `train.txt` and `validation.txt`;
- `dataset_report.json` with the dataset SHA-256 fingerprint and per-language counts;
- `builder_report.json` with source, licence, retrieval time, query hash and validation counts;
- `source_manifest.json` and `dataset_preview.txt`.

## Train automatically from the artifact

A successful Dataset v1 workflow triggers **Train BharatLM on Dataset v1**. That workflow downloads the exact artifact from the successful run, verifies the report and source licence, and trains with a separate validation file. It uploads `bharatlm-dataset-v1-model` with the checkpoint, tokenizer, metrics, dataset report and generation preview.

The training job uses GitHub-hosted CPU compute; no local PC installation is required. The model is an educational baseline, not a production LLM.
