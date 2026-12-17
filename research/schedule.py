"""Learning-rate schedules for reproducible BharatLM training."""
from __future__ import annotations

import math


def warmup_cosine_lr(
    step: int,
    total_steps: int,
    base_lr: float,
    warmup_steps: int = 50,
    min_lr_ratio: float = 0.1,
) -> float:
    """Return linear-warmup/cosine-decay LR for a 1-based training step."""
    if step < 1 or total_steps < 1:
        raise ValueError("step and total_steps must be positive")
    if base_lr <= 0:
        raise ValueError("base_lr must be positive")
    if warmup_steps < 0:
        raise ValueError("warmup_steps must be non-negative")
    if not 0 < min_lr_ratio <= 1:
        raise ValueError("min_lr_ratio must be in (0, 1]")

    if warmup_steps and step <= warmup_steps:
        return base_lr * step / warmup_steps
    decay_steps = max(1, total_steps - warmup_steps)
    progress = min(1.0, max(0.0, (step - warmup_steps) / decay_steps))
    cosine = 0.5 * (1.0 + math.cos(math.pi * progress))
    return base_lr * (min_lr_ratio + (1.0 - min_lr_ratio) * cosine)
