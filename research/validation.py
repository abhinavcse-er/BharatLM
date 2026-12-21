"""Deterministic sampling helpers for repeatable validation."""
from __future__ import annotations

import random


def fixed_eval_starts(
    source_length: int,
    block_size: int,
    batch_size: int,
    eval_batches: int,
    seed: int,
) -> list[list[int]]:
    """Precompute validation windows so checkpoint comparisons use identical samples."""
    if source_length <= block_size:
        raise ValueError("source_length must exceed block_size")
    if min(block_size, batch_size, eval_batches) < 1:
        raise ValueError("block_size, batch_size and eval_batches must be positive")
    rng = random.Random(seed)
    max_start = source_length - block_size - 1
    if max_start < 0:
        raise ValueError("source_length must include at least block_size + 1 tokens")
    return [
        [rng.randint(0, max_start) for _ in range(batch_size)]
        for _ in range(eval_batches)
    ]
