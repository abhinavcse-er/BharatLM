"""EleutherAI lm-evaluation-harness adapter for native BharatLM checkpoints.

This is an experimental adapter for BharatLM's small decoder-only research model.
Its short context window and tiny training corpus must be reported alongside scores.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

from lm_eval.api.model import TemplateLM
from lm_eval.api.registry import register_model

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer


@register_model("bharatlm")
class BharatLMEval(TemplateLM):
    """Load a native BharatLM checkpoint without converting it to Transformers."""

    def __init__(
        self,
        checkpoint: str,
        device: str | None = None,
        max_gen_toks: int = 64,
        **_: Any,
    ) -> None:
        super().__init__()
        self.checkpoint_path = Path(checkpoint)
        if not self.checkpoint_path.is_file():
            raise FileNotFoundError(f"BharatLM checkpoint not found: {self.checkpoint_path}")

        self._device = torch.device(
            device or ("cuda" if torch.cuda.is_available() else "cpu")
        )
        payload = torch.load(
            self.checkpoint_path, map_location=self._device, weights_only=True
        )
        tokenizer_name = payload.get("tokenizer_type", "char")
        tokenizer_file = payload.get(
            "tokenizer_file", self.checkpoint_path.with_suffix(".vocab.json").name
        )
        tokenizer_path = self.checkpoint_path.parent / tokenizer_file
        if tokenizer_name == "byte-subword":
            self.tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
        elif tokenizer_name == "byte-bpe":
            self.tokenizer = ByteBPETokenizer.load(tokenizer_path)
        elif tokenizer_name == "bpe":
            self.tokenizer = BPETokenizer.load(tokenizer_path)
        elif tokenizer_name == "char":
            self.tokenizer = CharTokenizer.load(tokenizer_path)
        else:
            raise ValueError(f"Unsupported BharatLM tokenizer: {tokenizer_name}")

        config = payload.get("model_config") or {
            **payload.get("config", {}),
            "block_size": payload["block_size"],
        }
        self.model = BharatLM(payload["vocab_size"], **config).to(self._device)
        self.model.load_state_dict(payload["model_state"])
        self.model.eval()
        self.max_length = int(config["block_size"])
        self.max_gen_toks = int(max_gen_toks)
        if self.max_gen_toks < 1:
            raise ValueError("max_gen_toks must be positive")

    @property
    def eot_token_id(self) -> int:
        # BharatLM's current tokenizers do not define BOS/EOS tokens.
        # Token 0 is used only as a deterministic conditioning prefix.
        return 0

    def tok_encode(
        self, string: str, add_special_tokens: bool | None = None, **kwargs: Any
    ) -> list[int]:
        del add_special_tokens, kwargs
        return self.tokenizer.encode(string)

    def tok_decode(self, tokens: list[int], **kwargs: Any) -> str:
        del kwargs
        return self.tokenizer.decode(tokens)

    def _score_tokens(
        self, context_ids: list[int], continuation_ids: list[int]
    ) -> tuple[float, bool]:
        context = context_ids[-self.max_length :] or [self.eot_token_id]
        total = 0.0
        greedy = True
        for token_id in continuation_ids:
            inputs = torch.tensor([context[-self.max_length :]], dtype=torch.long, device=self._device)
            with torch.inference_mode():
                logits, _ = self.model(inputs)
                next_logits = logits[0, -1]
                log_probs = torch.log_softmax(next_logits.float(), dim=-1)
                total += float(log_probs[token_id].item())
                greedy = greedy and int(torch.argmax(next_logits).item()) == int(token_id)
            context.append(int(token_id))
        return total, greedy

    def _loglikelihood_tokens(
        self,
        requests: list[tuple[tuple[str, str], list[int], list[int]]],
        **kwargs: Any,
    ) -> list[tuple[float, bool]]:
        del kwargs
        results = []
        for _, context_ids, continuation_ids in requests:
            results.append(self._score_tokens(context_ids, continuation_ids))
        return results

    def loglikelihood_rolling(
        self, requests: list[Any], disable_tqdm: bool = False
    ) -> list[float]:
        del disable_tqdm
        scores = []
        for request in requests:
            (text,) = request.args
            token_ids = self.tok_encode(text)
            score, _ = self._score_tokens([self.eot_token_id], token_ids)
            scores.append(score)
        return scores

    def generate_until(
        self, requests: list[Any], disable_tqdm: bool = False
    ) -> list[str]:
        del disable_tqdm
        outputs = []
        for request in requests:
            context, gen_kwargs = request.args
            input_ids = self.tok_encode(context)[-self.max_length :]
            if not input_ids:
                input_ids = [self.eot_token_id]
            limit = int(gen_kwargs.get("max_gen_toks", self.max_gen_toks))
            if limit < 1:
                outputs.append("")
                continue
            generated: list[int] = []
            for _ in range(limit):
                model_input = torch.tensor(
                    [input_ids[-self.max_length :]], dtype=torch.long, device=self._device
                )
                with torch.inference_mode():
                    logits, _ = self.model(model_input)
                    next_id = int(torch.argmax(logits[0, -1]).item())
                generated.append(next_id)
                input_ids.append(next_id)

            text = self.tok_decode(generated)
            stops = gen_kwargs.get("until", [])
            if isinstance(stops, str):
                stops = [stops]
            positions = [text.find(stop) for stop in stops if stop and stop in text]
            if positions:
                text = text[: min(positions)]
            outputs.append(text)
        return outputs
