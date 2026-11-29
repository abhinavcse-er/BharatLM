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

from research.model import BharatLM
from research.tokenizer import BPETokenizer, CharTokenizer

ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT = Path(os.getenv("BHARATLM_CHECKPOINT", str(ROOT / "models/latest/bharatlm_dataset_v1.pt")))
ALLOWED_ORIGIN = os.getenv("BHARATLM_ALLOWED_ORIGIN", "https://abhinavcse-er.github.io")
_model = None
_tokenizer = None
_model_info: dict = {}
_load_error: str | None = None
_rate_lock = threading.Lock()
_requests: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT = 10
RATE_WINDOW_SECONDS = 60

app = FastAPI(
    title="BharatLM Inference API",
    version="0.1.0",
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


def load_checkpoint() -> None:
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
        else:
            raise ValueError(f"Unsupported tokenizer type: {tokenizer_type}")
        config = checkpoint.get("model_config")
        if config is None:
            config = {**checkpoint.get("config", {}), "block_size": checkpoint["block_size"]}
        model = BharatLM(checkpoint["vocab_size"], **config)
        model.load_state_dict(checkpoint["model_state"])
        model.eval()
        _model, _tokenizer = model, tokenizer
        _model_info = checkpoint.get("training", {})
        _load_error = None
    except Exception as exc:  # Keep the HTTP process alive so health checks can explain setup errors.
        _model = _tokenizer = None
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
        raise HTTPException(status_code=503, detail={"status": "model_not_ready", "reason": _load_error})
    return {
        "status": "ready",
        "model": "BharatLM educational Hindi-English Transformer",
        "tokenizer": _model_info.get("tokenizer", "unknown"),
        "steps": _model_info.get("steps"),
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

    token_ids = _tokenizer.encode(body.prompt)
    if not token_ids:
        raise HTTPException(status_code=422, detail="Prompt produced no tokens.")
    token_ids = token_ids[-_model.block_size:]
    start = torch.tensor([token_ids], dtype=torch.long)
    with torch.inference_mode():
        result = _model.generate(start, body.max_new_tokens, body.temperature)[0].tolist()
    completion = _tokenizer.decode(result[len(token_ids):])
    return {
        "prompt": body.prompt,
        "completion": completion,
        "text": _tokenizer.decode(result),
        "generated_tokens": body.max_new_tokens,
        "model": "BharatLM educational Hindi-English Transformer",
        "warning": "Experimental output only. This small model can produce gibberish and is not a reliable assistant.",
    }
