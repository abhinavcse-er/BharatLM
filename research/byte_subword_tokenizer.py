"""Lossless UTF-8 byte-subword tokenizer for BharatLM experiments.

The vocabulary always contains all 256 byte values, so unseen Unicode characters
never collapse to an unknown token. Frequent byte n-grams are added as optional
subword units. This is a compact research tokenizer, not a claim of parity with
SentencePiece or production BPE implementations.
"""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import random
from typing import Iterable

SPECIAL_TOKENS = (
    "<|bos|>",
    "<|eos|>",
    "<|pad|>",
    "<|system|>",
    "<|user|>",
    "<|assistant|>",
    "<|end|>",
)
FORMAT = "bharatlm-byte-subword-v1"


class ByteSubwordTokenizer:
    def __init__(self, tokens: list[bytes], special_tokens: tuple[str, ...] = SPECIAL_TOKENS):
        if len(tokens) < 256 or tokens[:256] != [bytes([value]) for value in range(256)]:
            raise ValueError("Vocabulary must begin with the complete 256-byte alphabet")
        if len(tokens) != len(set(tokens)):
            raise ValueError("Vocabulary contains duplicate byte tokens")
        if len(special_tokens) != len(set(special_tokens)):
            raise ValueError("Special tokens must be unique")
        self.tokens = list(tokens)
        self.special_tokens = tuple(special_tokens)
        self.special_token_ids = {
            token: len(self.tokens) + index for index, token in enumerate(self.special_tokens)
        }
        self.vocab_size = len(self.tokens) + len(self.special_tokens)
        self._trie: dict = {}
        for token_id, token in enumerate(self.tokens):
            node = self._trie
            for value in token:
                node = node.setdefault(value, {})
            node[None] = token_id

    @classmethod
    def train(
        cls,
        texts: Iterable[str],
        vocab_size: int = 4096,
        min_frequency: int = 2,
        max_training_bytes: int = 250_000,
        max_token_bytes: int = 8,
        sample_seed: int = 42,
    ) -> "ByteSubwordTokenizer":
        if vocab_size < 256 + len(SPECIAL_TOKENS):
            raise ValueError(f"vocab_size must be at least {256 + len(SPECIAL_TOKENS)}")
        if min_frequency < 1 or max_training_bytes < 1 or max_token_bytes < 2:
            raise ValueError("min_frequency/max_training_bytes/max_token_bytes must be positive")
        if sample_seed < 0:
            raise ValueError("sample_seed must be non-negative")

        # Deterministic reservoir sampling across the entire input, rather than
        # truncating at the beginning of the corpus (which biases vocabularies
        # toward whichever language/source happens to be listed first).
        chunk_bytes = min(1024, max_training_bytes)
        capacity = max(1, max_training_bytes // chunk_bytes)
        rng = random.Random(sample_seed)
        samples: list[bytes] = []
        chunks_seen = 0
        for text in texts:
            if not isinstance(text, str):
                raise ValueError("Tokenizer training input must contain strings")
            encoded = text.encode("utf-8")
            for offset in range(0, len(encoded), chunk_bytes):
                chunk = encoded[offset:offset + chunk_bytes]
                if not chunk:
                    continue
                chunks_seen += 1
                if len(samples) < capacity:
                    samples.append(chunk)
                else:
                    slot = rng.randrange(chunks_seen)
                    if slot < capacity:
                        samples[slot] = chunk
        if not samples:
            raise ValueError("Tokenizer training corpus is empty")

        counts: Counter[bytes] = Counter()
        for sample in samples:
            upper = min(max_token_bytes, len(sample))
            for width in range(2, upper + 1):
                counts.update(sample[index:index + width] for index in range(len(sample) - width + 1))

        capacity = vocab_size - 256 - len(SPECIAL_TOKENS)
        candidates = [
            (token, frequency) for token, frequency in counts.items()
            if frequency >= min_frequency
        ]
        candidates.sort(key=lambda item: (
            -(item[1] * len(item[0])), -item[1], -len(item[0]), item[0]
        ))
        learned = [token for token, _ in candidates[:capacity]]
        return cls([bytes([value]) for value in range(256)] + learned)

    def special_id(self, token: str) -> int:
        try:
            return self.special_token_ids[token]
        except KeyError as exc:
            raise ValueError(f"Unknown special token: {token}") from exc

    def encode(self, text: str) -> list[int]:
        if not isinstance(text, str):
            raise TypeError("Tokenizer input must be a string")
        raw = text.encode("utf-8")
        output: list[int] = []
        offset = 0
        while offset < len(raw):
            node = self._trie
            cursor = offset
            best_id = None
            best_end = offset
            while cursor < len(raw) and raw[cursor] in node:
                node = node[raw[cursor]]
                cursor += 1
                if None in node:
                    best_id = node[None]
                    best_end = cursor
            if best_id is None:
                raise RuntimeError("Byte fallback vocabulary is incomplete")
            output.append(best_id)
            offset = best_end
        return output

    def decode(self, ids: Iterable[int]) -> str:
        output = bytearray()
        for raw_id in ids:
            token_id = int(raw_id)
            if 0 <= token_id < len(self.tokens):
                output.extend(self.tokens[token_id])
            elif len(self.tokens) <= token_id < self.vocab_size:
                special = self.special_tokens[token_id - len(self.tokens)]
                output.extend(special.encode("utf-8"))
            else:
                raise ValueError(f"Token id outside vocabulary: {token_id}")
        return bytes(output).decode("utf-8", errors="replace")

    def save(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "format": FORMAT,
            "tokens_hex": [token.hex() for token in self.tokens],
            "special_tokens": list(self.special_tokens),
            "vocab_size": self.vocab_size,
            "fallback": "all-256-utf8-bytes",
        }
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "ByteSubwordTokenizer":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("format") != FORMAT:
            raise ValueError("Unsupported byte-subword tokenizer format")
        tokens = [bytes.fromhex(value) for value in payload["tokens_hex"]]
        tokenizer = cls(tokens, tuple(payload["special_tokens"]))
        if payload.get("vocab_size") != tokenizer.vocab_size:
            raise ValueError("Tokenizer vocabulary size does not match its metadata")
        return tokenizer
