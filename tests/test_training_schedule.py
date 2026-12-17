import pytest

from research.schedule import warmup_cosine_lr


def test_warmup_increases_linearly():
    assert warmup_cosine_lr(1, 100, 1e-3, warmup_steps=4) == pytest.approx(2.5e-4)
    assert warmup_cosine_lr(4, 100, 1e-3, warmup_steps=4) == pytest.approx(1e-3)


def test_cosine_decay_reaches_configured_floor():
    assert warmup_cosine_lr(100, 100, 1e-3, warmup_steps=0, min_lr_ratio=0.2) == pytest.approx(2e-4)


def test_schedule_is_monotonic_after_warmup():
    values = [warmup_cosine_lr(step, 100, 1e-3, warmup_steps=10) for step in range(10, 101)]
    assert values == sorted(values, reverse=True)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"step": 0, "total_steps": 10, "base_lr": 1e-3},
        {"step": 1, "total_steps": 0, "base_lr": 1e-3},
        {"step": 1, "total_steps": 10, "base_lr": 0},
        {"step": 1, "total_steps": 10, "base_lr": 1e-3, "warmup_steps": -1},
        {"step": 1, "total_steps": 10, "base_lr": 1e-3, "min_lr_ratio": 0},
    ],
)
def test_invalid_schedule_parameters_are_rejected(kwargs):
    with pytest.raises(ValueError):
        warmup_cosine_lr(**kwargs)
