# BharatLM × Telegraph: bilingual LLM evaluation contribution

**Target intent:** \`LLM_OUTPUT_EVALUATION_GENERAL\`  
**Mission:** [Model Economy — Issue #198](https://github.com/telegraphprotocol/bounties/issues/198)  
**Track:** Evaluation Pool Material

## Proposed contribution

Build a small, independently authored Hindi-English / Hinglish evaluation slice for model-output quality. The intended coverage is:

- semantic preservation between Devanagari Hindi, Roman Hindi and English code-switching;
- factual consistency with an explicit passage or reference;
- unsupported statistics and fabricated citations;
- contradictions, unit mistakes and date/version confusion;
- calibrated handling of unknown or unanswerable questions.

The cases should evaluate the quality of a generated answer, not detect whether text was written by a human or AI, and not score whether an agent executed a task.

## Canonical contract

The repository catalogue currently identifies \`LLM_OUTPUT_EVALUATION_GENERAL\` as a judgment Intent in the \`LLM_OUTPUT_EVALUATION\` family. Its request fields are \`task\` and \`output\`; its answer fields are \`rating\`, \`score\`, \`strengths\` and \`errors\`.

Before any upload, re-check the live node schema:

\`\`\`powershell
$node = "https://devnode.telegraphprotocol.com"
$intent = "LLM_OUTPUT_EVALUATION_GENERAL"
Invoke-RestMethod "$node/engine/v1/intents/$intent" |
  ConvertTo-Json -Depth 12
\`\`\`

Do not infer that a catalogue entry alone proves the current node schema is usable.

## Row format and local checks

The current pool format for a judgment preference pair is one JSON object per line with non-empty \`prompt\`, \`truth\`, \`chosen\`, \`rejected\`, and \`label_kind: preference_pair\`. The \`truth\` is the reference answer the judge should use; it is not a source URL.

Run the local structural validator:

\`\`\`powershell
python scripts/validate_telegraph_evalpool.py path\\to\\rows.jsonl --intent LLM_OUTPUT_EVALUATION_GENERAL
python -m unittest tests.test_telegraph_evalpool_validator -v
\`\`\`

The validator checks JSONL structure, required fields, text lengths, chosen/rejected distinction, truth/rejected distinction, duplicate prompts after NFC and whitespace normalisation, intent consistency and basic provenance URL shape. It also warns when the judge's documented prompt/truth read windows are exceeded and when provenance is marked synthetic/generated/LLM.

## Important limitations and submission gates

Local checks do **not** establish semantic correctness, source truth, live-pool uniqueness, near-duplicate status, provenance attestation, or Anjoman admission.

Before uploading:

1. Confirm the exact live canonical Intent and request/response schema.
2. Query \`GET /api/evalpool/status?intent_id=LLM_OUTPUT_EVALUATION_GENERAL\`; inspect the submitter minimum, existing row counts and pool composition.
3. Compare each candidate prompt against existing coverage. The node rejects prompts at 85% or higher similarity to an existing question.
4. Keep raw evaluation rows and credentials out of this public repository.
5. Use a contributor-controlled Ethereum key to sign the exact JSONL bytes (EIP-191) and upload through the official Anjoman flow. Never paste a private key into GitHub, a chat, or this repository.
6. Verify row-level states after upload. Stored, admitted and eligible are different states.

**Current status:** preparation only. No live pool query was completed from this environment; no evaluation rows were uploaded; no Anjoman submission or prize claim is represented as completed.

## Reward clarity

Mission #198 is a collaboration workspace, not a separately funded GitHub bounty. The Part 2 Evaluation Pool Material awards are competitive and subject to the official rules; a claim, accepted row, or PR does not guarantee payment.
