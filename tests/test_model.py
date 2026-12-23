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


def test_response_only_loss_ignores_unmasked_targets():
    model = tiny_model()
    inputs = torch.tensor([[1, 2, 3, 4]])
    targets_a = torch.tensor([[2, 3, 4, 5]])
    targets_b = torch.tensor([[2, 9, 8, 5]])
    mask = torch.tensor([[1.0, 0.0, 0.0, 1.0]])
    _, loss_a = model(inputs, targets_a, loss_mask=mask)
    _, loss_b = model(inputs, targets_b, loss_mask=mask)
    assert torch.allclose(loss_a, loss_b, atol=1e-7)


def test_response_only_loss_rejects_empty_supervision_mask():
    model = tiny_model()
    inputs = torch.tensor([[1, 2, 3]])
    targets = torch.tensor([[2, 3, 4]])
    with pytest.raises(ValueError, match="at least one supervised"):
        model(inputs, targets, loss_mask=torch.zeros_like(targets, dtype=torch.float32))


def test_response_only_loss_rejects_wrong_mask_shape():
    model = tiny_model()
    inputs = torch.tensor([[1, 2, 3]])
    targets = torch.tensor([[2, 3, 4]])
    with pytest.raises(ValueError, match="same shape"):
        model(inputs, targets, loss_mask=torch.ones((1, 2)))


def test_greedy_generation_is_deterministic_and_can_stop():
    model = tiny_model().eval()
    prompt = torch.tensor([[1, 2]])
    first = model.generate(prompt, max_new_tokens=5, do_sample=False, top_k=None)
    second = model.generate(prompt, max_new_tokens=5, do_sample=False, top_k=None)
    assert torch.equal(first, second)


@pytest.mark.parametrize(
    "mask",
    [
        torch.tensor([[1.0, float("nan"), 0.0]]),
        torch.tensor([[1.0, -1.0, 1.0]]),
    ],
)
def test_response_only_loss_rejects_non_finite_or_negative_weights(mask):
    model = tiny_model()
    inputs = torch.tensor([[1, 2, 3]])
    targets = torch.tensor([[2, 3, 4]])
    with pytest.raises(ValueError, match="finite and non-negative"):
        model(inputs, targets, loss_mask=mask)
