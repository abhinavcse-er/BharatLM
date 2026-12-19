import pytest

from research.data_split import split_text_for_validation
from research.tokenizer import BPETokenizer
from research.validation import fixed_eval_starts


def test_split_keeps_validation_only_characters_out_of_tokenizer_vocabulary():
    train, validation = split_text_for_validation(
        "alpha beta gamma\ndelta epsilon zeta\nΩmega validation-only\n", 0.34
    )
    tokenizer = BPETokenizer.train(train, vocab_size=64)
    assert "Ω" not in tokenizer.stoi
    assert tokenizer.stoi["<unk>"] in tokenizer.encode(validation)


def test_split_preserves_content_and_line_boundary():
    text = "one document\ntwo document\nthree document\nfour document\n"
    train, validation = split_text_for_validation(text, 0.25)
    assert train + "\n" + validation == text.strip()
    assert validation.startswith("four")


@pytest.mark.parametrize("ratio", [0, 0.5, 1, -0.1])
def test_split_rejects_invalid_ratio(ratio):
    with pytest.raises(ValueError):
        split_text_for_validation("some\ntext\nwith\nlines", ratio)


def test_split_rejects_empty_or_unsplittable_corpus():
    with pytest.raises(ValueError):
        split_text_for_validation("")
    with pytest.raises(ValueError):
        split_text_for_validation("single-line", 0.1)


def test_fixed_validation_windows_are_reproducible_and_bounded():
    first = fixed_eval_starts(100, 8, 4, 3, seed=17)
    assert first == fixed_eval_starts(100, 8, 4, 3, seed=17)
    assert first != fixed_eval_starts(100, 8, 4, 3, seed=18)
    assert all(0 <= start <= 91 for batch in first for start in batch)


@pytest.mark.parametrize("args", [(8, 8, 4, 3, 1), (100, 0, 4, 3, 1), (100, 8, 0, 3, 1)])
def test_fixed_validation_windows_reject_invalid_inputs(args):
    with pytest.raises(ValueError):
        fixed_eval_starts(*args)
