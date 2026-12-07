import pytest
import torch

from research.model import BharatLM


def tiny_model():
    return BharatLM(vocab_size=12, d_model=16, n_heads=4, n_layers=2, block_size=8, dropout=0.0)


def test_forward_logits_and_loss_shapes():
    model = tiny_model()
    tokens = torch.randint(0, 12, (2, 6))
    logits, loss = model(tokens, targets=tokens)
    assert logits.shape == (2, 6, 12)
    assert loss is not None
    assert torch.isfinite(loss)


def test_causal_attention_does_not_use_future_tokens_for_earlier_logits():
    model = tiny_model().eval()
    first = torch.tensor([[1, 2, 3, 4]])
    changed_future = torch.tensor([[1, 2, 9, 10]])
    with torch.no_grad():
        logits_a, _ = model(first)
        logits_b, _ = model(changed_future)
    assert torch.allclose(logits_a[:, :2], logits_b[:, :2], atol=1e-6)


def test_forward_rejects_sequence_longer_than_context():
    model = tiny_model()
    with pytest.raises(ValueError, match="exceeds block_size"):
        model(torch.randint(0, 12, (1, 9)))


def test_generate_rejects_non_positive_temperature():
    model = tiny_model()
    with pytest.raises(ValueError, match="temperature"):
        model.generate(torch.tensor([[1, 2]]), max_new_tokens=1, temperature=0)



def test_generate_supports_top_k_sampling():
    model = tiny_model()
    result = model.generate(torch.tensor([[1, 2, 3]]), max_new_tokens=2, temperature=0.8, top_k=1)
    assert result.shape == (1, 5)
    assert torch.all((result >= 0) & (result < 12))


def test_generate_rejects_non_positive_top_k():
    model = tiny_model()
    with pytest.raises(ValueError, match="top_k"):
        model.generate(torch.tensor([[1, 2]]), max_new_tokens=1, top_k=0)
