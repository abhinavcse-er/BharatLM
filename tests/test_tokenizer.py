import pytest

from research.tokenizer import CharTokenizer


def test_tokenizer_round_trip_unicode():
    text = "BharatLM भारत 123"
    tokenizer = CharTokenizer(text)
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_tokenizer_rejects_unknown_characters():
    tokenizer = CharTokenizer("abc")
    with pytest.raises(ValueError, match="outside vocabulary"):
        tokenizer.encode("abcd")


def test_tokenizer_save_and_load(tmp_path):
    tokenizer = CharTokenizer("नमस्ते Bharat")
    path = tmp_path / "nested" / "vocab.json"
    tokenizer.save(path)
    loaded = CharTokenizer.load(path)
    assert loaded.decode(loaded.encode("नमस्ते Bharat")) == "नमस्ते Bharat"
    assert loaded.vocab_size == tokenizer.vocab_size


def test_tokenizer_rejects_empty_training_text():
    with pytest.raises(ValueError, match="empty"):
        CharTokenizer("")
