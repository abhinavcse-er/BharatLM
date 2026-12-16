# Recruitment notice evaluation candidates

This directory contains source-linked extraction seeds, not approved ground truth
and not live vacancy listings.

## UPSC Advertisement 12/2026 — Law Officer

- Primary document: https://www.upsc.gov.in/uploads/2026/10/AdvtNo-12-2026-Engl-250926_0.pdf
- Vacancy No.: 26091203226
- Current fixture state: candidate; human review required.
- The original application deadline shown in the notice was 16 October 2026 at 18:00. It is historical and must not be displayed as an open vacancy. A later corrigendum or extension has not been ruled out by this fixture.
- The PDF bytes were not available to this run for a local checksum calculation. Therefore document_size_bytes and content_sha256 are null, and the provenance gate correctly rejects approval.
- The notice requires a subject-specific Law degree and two years of relevant legal experience. The current applicant profile cannot verify degree discipline or experience, and the deterministic engine does not model the detailed GNCTD OBC / PwBD / service-based conditions. These are retained in unmodeled_requirements so the engine must return needs_review rather than a false positive.

The record is an AI-assisted transcription seed based on the official PDF, not a human-reviewed benchmark. A maintainer must verify every field and page reference against the PDF, compute the real file size and SHA-256, inspect later corrigenda, and explicitly approve it before using it as evaluation ground truth.
