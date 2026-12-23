"""HTTP inference API for the small BharatLM research checkpoint."""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

import torch
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = Path(os.getenv("BHARATLM_CHECKPOINT", str(ROOT / "models/latest/bharatlm_dataset_v1.pt")))
ALLOWED_ORIGIN = os.getenv("BHARATLM_ALLOWED_ORIGIN", "https://abhinavcse-er.github.io")
_model: BharatLM | None = None
_tokenizer: BPETokenizer | CharTokenizer | ByteSubwordTokenizer | None = None
_model_info: dict = {}
_load_error: str | None = None
_rate_lock = threading.Lock()
_requests: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60

app = FastAPI(
    title="BharatLM Inference API",
    version="0.2.0",
    description="Prompt-based generation from the small Hindi-English BharatLM research checkpoint.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[ALLOWED_ORIGIN, "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=1000)
    max_new_tokens: int = Field(default=48, ge=1, le=80)
    temperature: float = Field(default=0.8, gt=0.05, le=1.5)
    top_k: int = Field(default=40, ge=1, le=100)
    do_sample: bool = True


def load_checkpoint() -> None:
    """Load the model and tokenizer together; never report ready for a partial load."""
    global _model, _tokenizer, _model_info, _load_error
    try:
        if not CHECKPOINT.is_file():
            raise FileNotFoundError(f"Model checkpoint not found at {CHECKPOINT}")
        torch.set_num_threads(1)
        checkpoint = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
        tokenizer_name = checkpoint.get("tokenizer_file", "")
        if not tokenizer_name or Path(tokenizer_name).name != tokenizer_name:
            raise ValueError("Checkpoint contains an invalid tokenizer filename")
        tokenizer_path = CHECKPOINT.parent / tokenizer_name
        tokenizer_type = checkpoint.get("tokenizer_type", "char")
        if tokenizer_type == "bpe":
            tokenizer = BPETokenizer.load(tokenizer_path)
        elif tokenizer_type == "char":
            tokenizer = CharTokenizer.load(tokenizer_path)
        elif tokenizer_type == "byte-subword":
            tokenizer = ByteSubwordTokenizer.load(tokenizer_path)
        else:
            raise ValueError(f"Unsupported tokenizer type: {tokenizer_type}")

        checkpoint_vocab_size = checkpoint.get("vocab_size")
        if checkpoint_vocab_size != tokenizer.vocab_size:
            raise ValueError(
                "Checkpoint/tokenizer vocabulary mismatch: "
                f"checkpoint={checkpoint_vocab_size}, tokenizer={tokenizer.vocab_size}"
            )

        config = checkpoint.get("model_config")
        if config is None:
            config = {**checkpoint.get("config", {}), "block_size": checkpoint["block_size"]}
        model = BharatLM(checkpoint["vocab_size"], **config)
        model.load_state_dict(checkpoint["model_state"])
        model.eval()

        training_info = checkpoint.get("training", {})
        _model_info = {
            **training_info,
            "tokenizer": training_info.get("tokenizer") or tokenizer_type,
            "tokenizer_type": tokenizer_type,
            "vocabulary_size": tokenizer.vocab_size,
            "block_size": model.block_size,
            "model_config": config,
            "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
        }
        _model, _tokenizer = model, tokenizer
        _load_error = None
    except Exception as exc:  # Keep the HTTP process alive so health checks can explain setup errors.
        _model = _tokenizer = None
        _model_info = {}
        _load_error = f"{type(exc).__name__}: {exc}"


@app.on_event("startup")
def startup() -> None:
    load_checkpoint()


@app.get("/")
def root() -> dict:
    return {"service": "bharatlm-inference", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict:
    if _model is None or _tokenizer is None:
        raise HTTPException(
            status_code=503,
            detail={"status": "model_not_ready", "reason": _load_error},
        )
    validation = (_model_info.get("final_metrics") or {}).get("val") or {}
    return {
        "status": "ready",
        "model": "BharatLM educational Hindi-English Transformer",
        "tokenizer": _model_info.get("tokenizer", _model_info.get("tokenizer_type", "unknown")),
        "vocabulary_size": _model_info.get("vocabulary_size"),
        "steps": _model_info.get("steps"),
        "block_size": _model_info.get("block_size"),
        "parameter_count": _model_info.get("parameter_count"),
        "dataset_version": _model_info.get("dataset_version"),
        "validation_loss": validation.get("loss"),
        "validation_perplexity": validation.get("perplexity"),
        "device": "cpu",
        "warning": "Small research baseline; responses may be incoherent or incorrect.",
    }


@app.post("/v1/generate")
def generate(body: GenerateRequest, request: Request) -> dict:
    if _model is None or _tokenizer is None:
        raise HTTPException(status_code=503, detail="Model is not loaded. Check /health.")

    client_ip = request.client.host if request.client else "unknown"
    now = time.monotonic()
    with _rate_lock:
        bucket = _requests[client_ip]
        while bucket and now - bucket[0] > RATE_WINDOW_SECONDS:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT:
            raise HTTPException(status_code=429, detail="Rate limit: maximum 10 requests per minute.")
        bucket.append(now)

    try:
        prompt_ids = _tokenizer.encode(body.prompt)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not prompt_ids:
        raise HTTPException(status_code=422, detail="Prompt produced no tokens.")

    # The Transformer has a fixed context window. Preserve the newest context for
    # generation, but keep the original prompt intact in the API response.
    context_ids = prompt_ids[-_model.block_size:]
    prompt_truncated = len(context_ids) < len(prompt_ids)
    start = torch.tensor([context_ids], dtype=torch.long)
    with torch.inference_mode():
        result = _model.generate(
            start,
            body.max_new_tokens,
            body.temperature,
            top_k=body.top_k if body.do_sample else None,
            do_sample=body.do_sample,
        )[0].tolist()

    generated_ids = result[len(context_ids):]
    completion = _tokenizer.decode(generated_ids)
    return {
        "prompt": body.prompt,
        "completion": completion,
        "text": body.prompt + completion,
        "generated_tokens": len(generated_ids),
        "context_tokens": len(context_ids),
        "prompt_tokens": len(prompt_ids),
        "truncated_prompt_tokens": len(prompt_ids) - len(context_ids),
        "prompt_truncated": prompt_truncated,
        "model": "BharatLM educational Hindi-English Transformer",
        "tokenizer": _model_info.get("tokenizer", _model_info.get("tokenizer_type", "unknown")),
        "top_k": body.top_k if body.do_sample else None,
        "do_sample": body.do_sample,
        "warning": (
            "Experimental output only. This small model can produce gibberish and is not "
            "a reliable assistant."
        ),
    }
