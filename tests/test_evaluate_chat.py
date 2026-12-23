from pathlib import Path

import pytest

from research.evaluate_chat import load_prompts


def test_fixed_v2_prompt_pack_has_unique_ids_and_language_tags():
    prompts = load_prompts(Path("data/evaluation/v2/prompts.jsonl"))
    assert len(prompts) >= 10
    assert len({row["id"] for row in prompts}) == len(prompts)
    assert {row["language"] for row in prompts} == {"en", "hi", "hi-en"}


def test_prompt_pack_rejects_duplicate_ids(tmp_path):
    path = tmp_path / "prompts.jsonl"
    path.write_text(
        '{"id":"same","language":"en","prompt":"One"}\n'
        '{"id":"same","language":"hi","prompt":"दो"}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="IDs must be unique"):
        load_prompts(path)


def test_prompt_pack_rejects_unknown_language(tmp_path):
    path = tmp_path / "prompts.jsonl"
    path.write_text('{"id":"one","language":"fr","prompt":"Bonjour"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="invalid evaluation prompt"):
        load_prompts(path)
