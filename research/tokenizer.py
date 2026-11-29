"""A small, dependency-free English-oriented BPE tokenizer for learning experiments.

This implementation learns merges over Unicode characters inside whitespace-, word-,
and punctuation-preserving pre-tokenized pieces. It is intentionally compact, not a
replacement for production byte-level BPE implementations.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

_PRETOKEN_PATTERN = re.compile(r"\\s+|[A-Za-z0-9]+|[^\\w\\s]+|.", re.UNICODE)


class BPETokenizer:
    def __init__(self, tokens: list[str], merges: list[tuple[str, str]]):
        if not tokens:
            raise ValueError("Tokenizer vocabulary cannot be empty")
        if len(tokens) != len(set(tokens)):
            raise ValueError("Tokenizer vocabulary contains duplicate tokens")
        self.tokens = list(tokens)
        self.stoi = {token: i for i, token in enumerate(self.tokens)}
        self.itos = {i: token for token, i in self.stoi.items()}
        self.merges = [tuple(pair) for pair in merges]
        self.merge_ranks = {pair: rank for rank, pair in enumerate(self.merges)}
        self.unk_token = "<unk>"
        if self.unk_token not in self.stoi:
            raise ValueError("Tokenizer vocabulary must contain <unk>")

    @property
    def vocab_size(self) -> int:
        return len(self.tokens)

    @staticmethod
    def _pieces(text: str) -> list[str]:
        return _PRETOKEN_PATTERN.findall(text)

    @classmethod
    def train(cls, text: str, vocab_size: int = 512, min_frequency: int = 2) -> "BPETokenizer":
        if not text:
            raise ValueError("Training text is empty")
        if vocab_size < 4:
            raise ValueError("vocab_size must be at least 4")
        if min_frequency < 1:
            raise ValueError("min_frequency must be positive")

        sequences = [[char for char in piece] for piece in cls._pieces(text)]
        alphabet = sorted({char for seq in sequences for char in seq})
        tokens = alphabet + ["<unk>"]
        known = set(tokens)
        merges: list[tuple[str, str]] = []

        while len(tokens) < vocab_size:
            counts: Counter[tuple[str, str]] = Counter()
            for seq in sequences:
                counts.update(zip(seq, seq[1:]))
            if not counts:
                break
            best_pair, frequency = min(
                counts.items(), key=lambda item: (-item[1], item[0])
            )
            if frequency < min_frequency:
                break
            merged = best_pair[0] + best_pair[1]
            if merged in known:
                # This pair has already been represented; exclude it and try no
                # further merge rather than risk a non-progressing loop.
                counts.pop(best_pair, None)
                break
            merges.append(best_pair)
            tokens.append(merged)
            known.add(merged)

            updated: list[list[str]] = []
            for seq in sequences:
                result: list[str] = []
                i = 0
                while i < len(seq):
                    if i + 1 < len(seq) and (seq[i], seq[i + 1]) == best_pair:
                        result.append(merged)
                        i += 2
                    else:
                        result.append(seq[i])
                        i += 1
                updated.append(result)
            sequences = updated

        return cls(tokens, merges)

    def _encode_piece(self, piece: str) -> list[str]:
        parts = list(piece)
        for left, right in self.merges:
            merged = left + right
            result: list[str] = []
            i = 0
            while i < len(parts):
                if i + 1 < len(parts) and parts[i] == left and parts[i + 1] == right:
                    result.append(merged)
                    i += 2
                else:
                    result.append(parts[i])
                    i += 1
            parts = result
        return parts

    def encode(self, text: str) -> list[int]:
        ids: list[int] = []
        unknown_id = self.stoi[self.unk_token]
        for piece in self._pieces(text):
            for token in self._encode_piece(piece):
                ids.append(self.stoi.get(token, unknown_id))
        return ids

    def decode(self, ids: list[int]) -> str:
        output: list[str] = []
        for token_id in ids:
            token = self.itos[int(token_id)]
            output.append("�" if token == self.unk_token else token)
        return "".join(output)

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": "bharatlm-bpe-v1",
            "tokens": self.tokens,
            "merges": [list(pair) for pair in self.merges],
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "BPETokenizer":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("format") != "bharatlm-bpe-v1":
            raise ValueError("Unsupported BPE tokenizer format")
        return cls(payload["tokens"], [tuple(pair) for pair in payload["merges"]])


class CharTokenizer:
    """Legacy character tokenizer retained for old checkpoints."""

    def __init__(self, text: str):
        self.chars = sorted(set(text))
        if not self.chars:
            raise ValueError("Training text is empty")
        self.stoi = {ch: i for i, ch in enumerate(self.chars)}
        self.itos = {i: ch for ch, i in self.stoi.items()}

    @property
    def vocab_size(self) -> int:
        return len(self.chars)

    def encode(self, text: str) -> list[int]:
        unknown = sorted(set(text) - set(self.stoi))
        if unknown:
            raise ValueError(f"Text contains characters outside vocabulary: {unknown[:8]!r}")
        return [self.stoi[ch] for ch in text]

    def decode(self, ids: list[int]) -> str:
        return "".join(self.itos[int(i)] for i in ids)

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.chars, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "CharTokenizer":
        chars = json.loads(Path(path).read_text(encoding="utf-8"))
        obj = cls.__new__(cls)
        obj.chars = chars
        obj.stoi = {ch: i for i, ch in enumerate(chars)}
        obj.itos = {i: ch for ch, i in obj.stoi.items()}
        return obj
