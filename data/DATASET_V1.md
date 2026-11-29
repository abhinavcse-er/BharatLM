# BharatLM Dataset v1 — Hindi–English

**Scope:** a bounded, reproducible bilingual subset of Wikidata structured entity data.

**Source:** English and Hindi entity labels plus entity descriptions returned by the Wikidata Query Service. Each English/Hindi pair belongs to the same Wikidata item. These are aligned entity descriptions, not claimed to be sentence-level translations.

## Source and licence review

- Official policy: https://www.wikidata.org/wiki/Wikidata:Licensing
- Official CC0 1.0 deed: https://creativecommons.org/publicdomain/zero/1.0/
- Query service API documentation: https://www.wikidata.org/wiki/Wikidata:SPARQL_query_service/API
- Endpoint used by the builder: https://query-next.wikidata.org/sparql

Wikidata's licensing policy says structured data is released under CC0. The builder requests only entity `rdfs:label` and `schema:description` values in English (`en`) and Hindi (`hi`). It does not fetch Wikipedia article prose, Commons images, or other Wikimedia namespace content.

The metadata records an **AI-assisted source and scope review**. This is not a human legal sign-off or legal advice. The project maintainer should re-check the official policy and generated preview before redistributing a model checkpoint publicly.

## Build

The GitHub Actions workflow **Build BharatLM Dataset v1** fetches up to 600 valid bilingual records in one bounded SPARQL request. It rejects malformed QIDs, empty fields, non-English text, Hindi rows without Devanagari characters, and duplicate entity IDs. It writes 25 records per source shard and then uses the common preparation pipeline to:

- normalize whitespace while preserving paragraphs;
- remove exact duplicate shard files;
- make a deterministic document-level 90/10 train/validation split;
- store the source manifest, source query hash, retrieval timestamp, data-quality counts and a SHA-256 dataset fingerprint.

A minimum of 250 valid bilingual records is required. The workflow uploads `bharatlm-dataset-v1` for 30 days.

## Training

After the dataset workflow succeeds, **Train BharatLM on Dataset v1** automatically downloads that exact workflow run's artifact. It verifies the non-sample flag, CC0 licence, language pair, record threshold and SHA-256 fingerprint, then trains with `train.txt` and a separate held-out `validation.txt`.

The model artifact contains the checkpoint, BPE tokenizer, train/validation metrics, source report and a short Hindi generation preview. Training is CPU-only and intentionally small.

## Limits

This is a small bilingual entity-label/description corpus, not a large natural-language corpus, not a complete Hindi-English parallel translation dataset, and not a foundation-model-scale pretraining set. A low loss on this subset does not demonstrate general language ability. Do not describe the resulting checkpoint as production-ready or as a capable general-purpose LLM.
