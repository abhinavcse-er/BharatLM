import pytest

from research.validation import fixed_eval_starts


def test_fixed_eval_starts_are_reproducible_and_in_bounds():
    first = fixed_eval_starts(100, 8, 4, 3, seed=17)
    second = fixed_eval_starts(100, 8, 4, 3, seed=17)
    assert first == second
    assert len(first) == 3
    assert all(len(batch) == 4 for batch in first)
    assert all(0 <= start <= 91 for batch in first for start in batch)


def test_different_seeds_change_validation_windows():
    assert fixed_eval_starts(100, 8, 4, 3, 17) != fixed_eval_starts(100, 8, 4, 3, 18)


@pytest.mark.parametrize(
    "args",
    [
        (8, 8, 4, 3, 1),
        (100, 0, 4, 3, 1),
        (100, 8, 0, 3, 1),
        (100, 8, 4, 0, 1),
    ],
)
def test_invalid_validation_sampling_parameters_are_rejected(args):
    with pytest.raises(ValueError):
        fixed_eval_starts(*args)
