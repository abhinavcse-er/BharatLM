# BharatLM dataset guide

The checked-in `sample.txt` is only a tiny smoke-test corpus. It is not a training dataset.

## Add a corpus safely

1. Put one UTF-8 plain-text document per file in `data/raw/`.
2. Add one matching entry to `data/sources.json` for every `.txt` file.
3. Record the exact source title, original URL, license, and attribution when required.
4. Only use material whose terms permit the intended machine-learning use. The preparation script currently accepts declared licenses `CC0-1.0`, `CC-BY-4.0`, `CC-BY-SA-4.0`, and `PUBLIC-DOMAIN`. This allowlist is a conservative project gate, not legal advice or proof that a source is correctly licensed.
5. Do not scrape websites, books, news, social media, or private data without permission. Verify source-specific terms, attribution, share-alike obligations, privacy, and redistribution rights.

Example manifest entry:

```json
{
  "file": "constitution_excerpt.txt",
  "title": "Example public-domain text",
  "url": "https://example.org/source",
  "license": "PUBLIC-DOMAIN",
  "attribution": "Source attribution, if applicable"
}
```

Replace the example URL and metadata with verified information. Never claim a source is public domain merely because it is publicly accessible.

## Prepare the corpus

The GitHub Actions workflow **Prepare licensed dataset** validates the manifest, normalizes whitespace, removes exact duplicate documents, and makes a deterministic document-level train/validation split. It uploads the processed corpus and provenance report as an artifact. The raw corpus is not committed by this workflow.

A minimum of two unique documents, each at least 100 characters, is required. Keep validation documents separate from training documents to reduce leakage. For serious evaluation, use a separate independently sourced benchmark too.
