import pytest

from research.byte_subword_tokenizer import ByteSubwordTokenizer


def test_byte_subword_round_trips_english_hindi_hinglish_and_emoji():
    train_texts = [
        "BharatLM is a bilingual language model.",
        "भारत एक विविध भाषाओं वाला देश है।",
        "GATE CSE ki preparation रोज़ाना करनी चाहिए।",
    ]
    tokenizer = ByteSubwordTokenizer.train(train_texts, vocab_size=512)
    unseen = "नमस्ते! नए शब्द, ಕನ್ನಡ, বাংলা, தமிழ், 🧪🚀 and café."
    assert tokenizer.decode(tokenizer.encode(unseen)) == unseen


def test_every_unicode_string_has_lossless_byte_fallback():
    tokenizer = ByteSubwordTokenizer.train(["short training corpus"], vocab_size=300)
    unseen = "🧑🏽‍💻𓀀漢字\x00"
    encoded = tokenizer.encode(unseen)
    assert encoded
    assert tokenizer.decode(encoded) == unseen
    assert all(0 <= token_id < len(tokenizer.tokens) for token_id in encoded)


def test_special_tokens_are_reserved_and_round_trip():
    tokenizer = ByteSubwordTokenizer.train(["Hello नमस्ते"], vocab_size=300)
    token_id = tokenizer.special_id("<|assistant|>")
    assert token_id >= len(tokenizer.tokens)
    assert tokenizer.decode([token_id]) == "<|assistant|>"


def test_save_and_load_preserves_tokenization(tmp_path):
    texts = ["Hello world", "नमस्ते दुनिया"]
    tokenizer = ByteSubwordTokenizer.train(texts, vocab_size=400)
    path = tmp_path / "byte-tokenizer.json"
    tokenizer.save(path)
    loaded = ByteSubwordTokenizer.load(path)
    sample = "Unseen text: भारत 🇮🇳"
    assert loaded.encode(sample) == tokenizer.encode(sample)
    assert loaded.decode(loaded.encode(sample)) == sample
    assert loaded.vocab_size == tokenizer.vocab_size


def test_training_is_deterministic():
    texts = ["भारत भारत language language", "नमस्ते नमस्ते hello hello"]
    first = ByteSubwordTokenizer.train(texts, vocab_size=400)
    second = ByteSubwordTokenizer.train(texts, vocab_size=400)
    assert first.tokens == second.tokens


@pytest.mark.parametrize("kwargs", [
    {"vocab_size": 200},
    {"min_frequency": 0},
    {"max_training_bytes": 0},
    {"max_token_bytes": 1},
])
def test_invalid_training_options_are_rejected(kwargs):
    with pytest.raises(ValueError):
        ByteSubwordTokenizer.train(["hello"], **kwargs)


def test_empty_training_data_is_rejected():
    with pytest.raises(ValueError, match="empty"):
        ByteSubwordTokenizer.train(["", ""])


def test_decode_handles_incomplete_generated_utf8_bytes_without_crashing():
    tokenizer = ByteSubwordTokenizer.train(["hello world"], vocab_size=300)
    assert tokenizer.decode([255]) == "�"
