# Phase 2: notice update-chain resolution

`app.notice_updates.resolve_notice_chains` selects the terminal linked snapshot
for each original notice. It supports corrigenda, postponements and
cancellations. The order of input records does not affect the result.

## Fail-closed rules

- Every non-original notice must reference an existing parent notice.
- Parent and update must belong to the same registered source ID.
- An original notice may have at most one direct update. Competing branches
  are ambiguous and raise `NoticeUpdateChainError`; the code never guesses
  which one is newer.
- Duplicate IDs and records not reachable from an original are rejected.
- Candidate updates participate in the chain. An unreviewed update therefore
  suppresses the old original from being selected as current.
- A terminal cancellation is explicitly marked by `ResolvedNoticeChain.is_cancelled`.

## Important boundary

Chain resolution is not publication approval. Callers must independently run
`validate_notice_provenance` on the terminal snapshot and enforce its
freshness/review gate. A non-cancelled terminal record is not proof that an
application window remains open, and this module does not decide eligibility.
The resolver does not fetch URLs, persist records, authenticate reviewers,
or use applicant data.
