"""Leakage-safe text splitting helpers for small corpus experiments."""
from __future__ import annotations


def split_text_for_validation(text: str, validation_ratio: float = 0.1) -> tuple[str, str]:
    """Split at the nearest viable line boundary around the requested holdout size."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("corpus text must be a non-empty string")
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")

    target = int(len(text) * (1.0 - validation_ratio))
    boundaries = [index for index, char in enumerate(text) if char == "\n"]
    candidates = []
    for boundary in boundaries:
        train_text = text[:boundary].strip()
        validation_text = text[boundary:].strip()
        if train_text and validation_text:
            candidates.append((abs(boundary - target), boundary, train_text, validation_text))

    if not candidates:
        raise ValueError("corpus must contain at least two non-empty lines for a leakage-safe split")

    _, _, train_text, validation_text = min(candidates, key=lambda item: (item[0], item[1]))
    return train_text, validation_text
