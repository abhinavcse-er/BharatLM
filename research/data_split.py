"""Leakage-safe text splitting helpers for small corpus experiments."""
from __future__ import annotations


def split_text_for_validation(text: str, validation_ratio: float = 0.1) -> tuple[str, str]:
    """Split at a line boundary so validation text is never used to fit the tokenizer."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("corpus text must be a non-empty string")
    if not 0 < validation_ratio < 0.5:
        raise ValueError("validation_ratio must be greater than 0 and less than 0.5")
    target = int(len(text) * (1.0 - validation_ratio))
    boundary = text.find("\n", target)
    if boundary < 0:
        boundary = text.rfind("\n", 0, target)
    if boundary < 0:
        boundary = text.rfind("\\\\n", 0, target)
    if boundary < 0:
        raise ValueError("corpus must contain a line boundary for a leakage-safe split")
    train_text, validation_text = text[:boundary].strip(), text[boundary:].strip()
    if not train_text or not validation_text:
        raise ValueError("corpus needs enough text on both sides of the validation split")
    return train_text, validation_text
