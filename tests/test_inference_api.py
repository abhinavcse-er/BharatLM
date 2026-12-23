from fastapi.testclient import TestClient
import torch

from api import main


def test_root_describes_service():
    response = TestClient(main.app).get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "bharatlm-inference"


def test_health_returns_503_without_checkpoint(monkeypatch):
    monkeypatch.setattr(main, "_model", None)
    monkeypatch.setattr(main, "_tokenizer", None)
    monkeypatch.setattr(main, "_load_error", "checkpoint missing")
    response = TestClient(main.app).get("/health")
    assert response.status_code == 503
    assert response.json()["detail"]["status"] == "model_not_ready"


def test_health_reports_tokenizer_from_checkpoint_type(monkeypatch):
    class StubModel:
        block_size = 32

        def parameters(self):
            return [torch.zeros(3), torch.zeros(2)]

    class StubTokenizer:
        vocab_size = 512

    monkeypatch.setattr(main, "_model", StubModel())
    monkeypatch.setattr(main, "_tokenizer", StubTokenizer())
    monkeypatch.setattr(
        main,
        "_model_info",
        {
            "tokenizer_type": "bpe",
            "tokenizer": "bpe",
            "steps": 1500,
            "vocabulary_size": 512,
            "block_size": 32,
            "parameter_count": 5,
            "final_metrics": {"val": {"loss": 2.95, "perplexity": 19.12}},
        },
    )

    response = TestClient(main.app).get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["tokenizer"] == "bpe"
    assert payload["steps"] == 1500
    assert payload["block_size"] == 32
    assert payload["parameter_count"] == 5
    assert payload["validation_loss"] == 2.95


def test_generate_preserves_original_prompt_when_context_is_truncated(monkeypatch):
    class StubTokenizer:
        def encode(self, text):
            return list(range(1, len(text) + 1))

        def decode(self, ids):
            return "<generated>" if ids == [999] else ""

    class StubModel:
        block_size = 5

        def generate(self, start, max_new_tokens, temperature, top_k, do_sample=True):
            assert start.tolist() == [[8, 9, 10, 11, 12]]
            assert max_new_tokens == 4
            assert temperature == 0.8
            assert top_k == 4
            assert do_sample is True
            return torch.cat([start, torch.tensor([[999]])], dim=1)

    monkeypatch.setattr(main, "_model", StubModel())
    monkeypatch.setattr(main, "_tokenizer", StubTokenizer())
    monkeypatch.setattr(main, "_model_info", {"tokenizer": "bpe"})

    prompt = "abcdefghijkl"
    response = TestClient(main.app).post(
        "/v1/generate",
        json={"prompt": prompt, "max_new_tokens": 4, "temperature": 0.8, "top_k": 4},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["prompt"] == prompt
    assert payload["completion"] == "<generated>"
    assert payload["text"] == prompt + "<generated>"
    assert payload["generated_tokens"] == 1
    assert payload["context_tokens"] == 5
    assert payload["prompt_truncated"] is True
    assert payload["tokenizer"] == "bpe"
    assert payload["top_k"] == 4
    assert payload["truncated_prompt_tokens"] == 7


def test_generate_rejects_empty_prompt():
    response = TestClient(main.app).post(
        "/v1/generate",
        json={"prompt": "", "max_new_tokens": 8, "temperature": 0.8},
    )
    assert response.status_code == 422



def test_generate_supports_deterministic_greedy_decoding(monkeypatch):
    class StubTokenizer:
        def encode(self, text):
            return [1, 2]

        def decode(self, ids):
            return " Gandhi"

    class StubModel:
        block_size = 8

        def generate(self, start, max_new_tokens, temperature, top_k, do_sample=True):
            assert top_k is None
            assert do_sample is False
            return torch.cat([start, torch.tensor([[3]])], dim=1)

    monkeypatch.setattr(main, "_model", StubModel())
    monkeypatch.setattr(main, "_tokenizer", StubTokenizer())
    monkeypatch.setattr(main, "_model_info", {"tokenizer": "byte-subword"})

    response = TestClient(main.app).post(
        "/v1/generate",
        json={"prompt": "English: Mahatma Gandhi. Hindi:", "do_sample": False},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["completion"] == " Gandhi"
    assert payload["do_sample"] is False
    assert payload["top_k"] is None
    assert payload["tokenizer"] == "byte-subword"
