import pytest

from research.data_split import split_text_for_validation
from research.tokenizer import BPETokenizer


def test_split_keeps_validation_only_characters_out_of_tokenizer_vocabulary():
    train, validation = split_text_for_validation(
        "alpha beta gamma\ndelta epsilon zeta\nΩmega validation-only\n", 0.34
    )
    tokenizer = BPETokenizer.train(train, vocab_size=64)
    assert "Ω" not in tokenizer.stoi
    assert tokenizer.stoi["<unk>"] in tokenizer.encode(validation)


def test_split_preserves_all_content_and_uses_line_boundary():
    text = "one document\ntwo document\nthree document\nfour document\n"
    train, validation = split_text_for_validation(text, 0.25)
    assert train + "\n" + validation == text.strip()
    assert train.endswith("document")
    assert validation.startswith("four")


@pytest.mark.parametrize("ratio", [0, 0.5, 1, -0.1])
def test_split_rejects_invalid_validation_ratio(ratio):
    with pytest.raises(ValueError):
        split_text_for_validation("some\ntext\nwith\nlines", ratio)


def test_split_rejects_empty_or_unsplittable_corpus():
    with pytest.raises(ValueError):
        split_text_for_validation("")
    with pytest.raises(ValueError):
        split_text_for_validation("single-line", 0.1)
