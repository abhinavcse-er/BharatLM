"""Lossless UTF-8 byte-fallback BPE tokenizer for multilingual BharatLM experiments."""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

# Whitespace is preserved as data; merges do not cross pre-tokenized pieces.
_PIECE_PATTERN = re.compile(r"\s+|[\w]+|[^\w\s]+", re.UNICODE)
_BASE_BYTES = [f"{value:02x}" for value in range(256)]


class ByteBPETokenizer:
    """BPE tokenizer with a complete 256-byte alphabet and no unknown characters.

    The dependency-free trainer is intended for bounded experiments and CI smoke
    tests. Large-corpus production training should use an optimized Rust trainer.
    """

    def __init__(self, tokens: list[str], merges: list[tuple[str, str]]):
        if tokens[:256] != _BASE_BYTES:
            raise ValueError("Byte BPE vocabulary must start with all 256 byte tokens")
        if len(tokens) != len(set(tokens)):
            raise ValueError("Byte BPE vocabulary contains duplicate tokens")
        self.tokens = list(tokens)
        self.stoi = {token: index for index, token in enumerate(self.tokens)}
        self.itos = {index: token for token, index in self.stoi.items()}
        self.merges = [tuple(pair) for pair in merges]
        known = set(_BASE_BYTES)
        for left, right in self.merges:
            merged = left + right
            if left not in known or right not in known or merged not in self.stoi:
                raise ValueError("Byte BPE merge references an undefined token")
            known.add(merged)

    @property
    def vocab_size(self) -> int:
        return len(self.tokens)

    @staticmethod
    def _pieces(text: str) -> list[str]:
        return _PIECE_PATTERN.findall(text)

    @classmethod
    def train(
        cls, text: str, vocab_size: int = 512, min_frequency: int = 2
    ) -> "ByteBPETokenizer":
        if not isinstance(text, str) or not text:
            raise ValueError("Training text must be a non-empty string")
        if vocab_size < 256:
            raise ValueError("Byte BPE vocab_size must be at least 256")
        if min_frequency < 1:
            raise ValueError("min_frequency must be positive")

        sequences = [
            [f"{value:02x}" for value in piece.encode("utf-8")]
            for piece in cls._pieces(text)
        ]
        tokens = list(_BASE_BYTES)
        known = set(tokens)
        merges: list[tuple[str, str]] = []

        while len(tokens) < vocab_size:
            counts: Counter[tuple[str, str]] = Counter()
            for sequence in sequences:
                counts.update(zip(sequence, sequence[1:]))
            candidates = [
                (pair, count)
                for pair, count in counts.items()
                if pair[0] + pair[1] not in known
            ]
            if not candidates:
                break
            pair, frequency = min(candidates, key=lambda item: (-item[1], item[0]))
            if frequency < min_frequency:
                break

            merged = pair[0] + pair[1]
            merges.append(pair)
            tokens.append(merged)
            known.add(merged)

            updated: list[list[str]] = []
            for sequence in sequences:
                result: list[str] = []
                index = 0
                while index < len(sequence):
                    if (
                        index + 1 < len(sequence)
                        and (sequence[index], sequence[index + 1]) == pair
                    ):
                        result.append(merged)
                        index += 2
                    else:
                        result.append(sequence[index])
                        index += 1
                updated.append(result)
            sequences = updated

        return cls(tokens, merges)

    def encode(self, text: str) -> list[int]:
        if not isinstance(text, str):
            raise TypeError("Tokenizer input must be text")
        token_ids: list[int] = []
        for piece in self._pieces(text):
            parts = [f"{value:02x}" for value in piece.encode("utf-8")]
            for left, right in self.merges:
                merged = left + right
                result: list[str] = []
                index = 0
                while index < len(parts):
                    if (
                        index + 1 < len(parts)
                        and parts[index] == left
                        and parts[index + 1] == right
                    ):
                        result.append(merged)
                        index += 2
                    else:
                        result.append(parts[index])
                        index += 1
                parts = result
            token_ids.extend(self.stoi[token] for token in parts)
        return token_ids

    def decode(self, token_ids: list[int]) -> str:
        payload = bytearray()
        for token_id in token_ids:
            try:
                token = self.itos[int(token_id)]
                payload.extend(bytes.fromhex(token))
            except (KeyError, ValueError, TypeError) as exc:
                raise ValueError(f"Invalid byte BPE token id: {token_id}") from exc
        return payload.decode("utf-8", errors="replace")

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": "bharatlm-byte-bpe-v1",
            "tokens": self.tokens,
            "merges": [list(pair) for pair in self.merges],
        }
        target.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: str | Path) -> "ByteBPETokenizer":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("format") != "bharatlm-byte-bpe-v1":
            raise ValueError("Unsupported byte BPE tokenizer format")
        return cls(payload["tokens"], [tuple(pair) for pair in payload["merges"]])
