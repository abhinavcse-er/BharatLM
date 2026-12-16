"""Fail-closed resolution of corrigendum/cancellation notice chains.

This module selects the latest linked notice snapshot. It does not establish
freshness, approval, vacancy status, or applicant eligibility; callers must
still run the provenance and eligibility gates before displaying a vacancy.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable

from app.notice_provenance import NoticeProvenance


class NoticeUpdateChainError(ValueError):
    """Raised when notice relationships are incomplete or ambiguous."""


@dataclass(frozen=True)
class ResolvedNoticeChain:
    root_notice_id: str
    current_notice: NoticeProvenance

    @property
    def is_cancelled(self) -> bool:
        return self.current_notice.notice_kind == "cancellation"


def resolve_notice_chains(
    notices: Iterable[NoticeProvenance],
) -> tuple[ResolvedNoticeChain, ...]:
    """Return one terminal snapshot per original notice, failing closed.

    Candidate updates are included in the chain: even an unreviewed
    corrigendum/cancellation prevents the older original from being treated
    as current. Missing parents, cross-source links, duplicate IDs, cycles,
    and competing updates are rejected instead of guessed around.
    """
    by_id: dict[str, NoticeProvenance] = {}
    children: dict[str, list[str]] = {}

    for notice in notices:
        if notice.notice_id in by_id:
            raise NoticeUpdateChainError(f"Duplicate notice_id: {notice.notice_id}")
        by_id[notice.notice_id] = notice
        children[notice.notice_id] = []

    roots = sorted(
        notice.notice_id
        for notice in by_id.values()
        if notice.notice_kind == "original"
    )

    for notice in by_id.values():
        if notice.notice_kind == "original":
            continue
        parent_id = notice.related_notice_id
        if parent_id not in by_id:
            raise NoticeUpdateChainError(
                f"Notice {notice.notice_id} references missing parent {parent_id}."
            )
        parent = by_id[parent_id]
        if parent.source_id != notice.source_id:
            raise NoticeUpdateChainError(
                f"Notice {notice.notice_id} and its parent belong to different sources."
            )
        children[parent_id].append(notice.notice_id)

    for parent_id, child_ids in children.items():
        if len(child_ids) > 1:
            raise NoticeUpdateChainError(
                f"Notice {parent_id} has competing updates: {', '.join(sorted(child_ids))}."
            )

    resolved: list[ResolvedNoticeChain] = []
    visited: set[str] = set()
    for root_id in roots:
        current_id = root_id
        chain_seen: set[str] = set()
        while children[current_id]:
            if current_id in chain_seen:
                raise NoticeUpdateChainError(f"Cycle detected in chain rooted at {root_id}.")
            chain_seen.add(current_id)
            current_id = children[current_id][0]
        if current_id in chain_seen:
            raise NoticeUpdateChainError(f"Cycle detected in chain rooted at {root_id}.")
        visited.update(chain_seen)
        visited.add(current_id)
        resolved.append(
            ResolvedNoticeChain(root_notice_id=root_id, current_notice=by_id[current_id])
        )

    unrooted = set(by_id) - visited
    if unrooted:
        raise NoticeUpdateChainError(
            "Notice records are not reachable from an original notice: "
            + ", ".join(sorted(unrooted))
        )
    return tuple(resolved)
