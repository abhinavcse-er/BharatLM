import pytest

from research.tokenizer import BPETokenizer


def test_bpe_round_trip_english_text():
    text = "The quick brown fox jumps over the lazy dog.\nBharatLM builds language models."
    tokenizer = BPETokenizer.train(text, vocab_size=100)
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_bpe_learns_reusable_merges():
    text = "language language language model model model"
    tokenizer = BPETokenizer.train(text, vocab_size=64)
    assert tokenizer.merges
    assert tokenizer.vocab_size > len(set(text)) + 1
    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_bpe_unknown_characters_use_unknown_token():
    tokenizer = BPETokenizer.train("hello world", vocab_size=32)
    encoded = tokenizer.encode("hello 🧪")
    assert tokenizer.stoi["<unk>"] in encoded
    assert "�" in tokenizer.decode(encoded)


def test_bpe_save_and_load(tmp_path):
    text = "This is a small English tokenizer test."
    tokenizer = BPETokenizer.train(text, vocab_size=48)
    path = tmp_path / "tokenizer.json"
    tokenizer.save(path)
    loaded = BPETokenizer.load(path)
    assert loaded.decode(loaded.encode(text)) == text
    assert loaded.tokens == tokenizer.tokens
    assert loaded.merges == tokenizer.merges


def test_bpe_rejects_empty_corpus():
    with pytest.raises(ValueError, match="empty"):
        BPETokenizer.train("")


def test_bpe_learns_reusable_devanagari_word_merges():
    text = "महात्मा गांधी भारत भारत भारत भारत महात्मा गांधी"
    tokenizer = BPETokenizer.train(text, vocab_size=96, min_frequency=2)
    encoded = tokenizer.encode(text)
    assert tokenizer.merges
    assert len(encoded) < len(text)
    assert tokenizer.decode(encoded) == text
