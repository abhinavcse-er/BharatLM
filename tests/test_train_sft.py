import pytest
import torch

from research.byte_subword_tokenizer import ByteSubwordTokenizer
from research.train_sft import collate, encode_conversation


def _tokenizer():
    return ByteSubwordTokenizer.train(
        ["Explain an operating system.", "ऑपरेटिंग सिस्टम कंप्यूटर चलाता है।", "This is an answer."],
        vocab_size=400,
    )


def test_sft_encoding_masks_user_and_system_but_trains_assistant_tokens():
    tokenizer = _tokenizer()
    row = {
        "id": "sample-1",
        "messages": [
            {"role": "system", "content": "Be concise."},
            {"role": "user", "content": "What is an operating system?"},
            {"role": "assistant", "content": "It manages computer resources."},
        ],
    }
    token_ids, weights = encode_conversation(row, tokenizer, block_size=1024)
    user_start = token_ids.index(tokenizer.special_id("<|user|>"))
    assistant_start = token_ids.index(tokenizer.special_id("<|assistant|>"))
    end_position = token_ids.index(tokenizer.special_id("<|end|>"))
    assert sum(weights[:assistant_start + 1]) == 0
    assert all(value == 1 for value in weights[assistant_start + 1:end_position + 1])
    assert end_position < len(token_ids)
    assert weights[0] == 0
    assert user_start < assistant_start


def test_collate_pads_sequences_and_masks_padding():
    tokenizer = _tokenizer()
    short = encode_conversation({
        "id": "short",
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello."},
        ],
    }, tokenizer, block_size=128)
    long = encode_conversation({
        "id": "long",
        "messages": [
            {"role": "user", "content": "Explain this topic."},
            {"role": "assistant", "content": "Here is a longer answer."},
        ],
    }, tokenizer, block_size=128)
    x, y, mask = collate([short, long], tokenizer.special_id("<|pad|>"), "cpu")
    assert x.shape == y.shape == mask.shape
    assert x.shape[0] == 2
    assert torch.all(mask >= 0)
    assert torch.all(mask <= 1)
    assert mask.sum().item() > 0


def test_sft_encoding_refuses_silent_truncation():
    tokenizer = _tokenizer()
    row = {
        "id": "too-long",
        "messages": [
            {"role": "user", "content": "hello"},
            {"role": "assistant", "content": "answer " * 30},
        ],
    }
    with pytest.raises(ValueError, match="Shorten the example explicitly"):
        encode_conversation(row, tokenizer, block_size=16)


def test_sft_encoding_requires_assistant_target():
    tokenizer = _tokenizer()
    row = {
        "id": "no-answer",
        "messages": [{"role": "user", "content": "Hi"}],
    }
    with pytest.raises(ValueError, match="no assistant target"):
        encode_conversation(row, tokenizer, block_size=128)
