import json

import pytest

from research.prepare_sft_data import prepare_sft_data


def _write_dataset(root, rows, license_name="CC-BY-4.0", reviewed=True, privacy_reviewed=True, contains_personal_data=False):
    raw = root / "conversations.jsonl"
    raw.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    manifest = root / "sources.json"
    manifest.write_text(json.dumps({
        "schema_version": 1,
        "dataset_version": "v2-test",
        "sources": [{
            "source_id": "test-source",
            "title": "Test conversation source",
            "url": "https://example.org/dataset",
            "license": license_name,
            "license_url": "https://creativecommons.org/licenses/by/4.0/",
            "attribution": "Test attribution",
            "reviewed_for_ml": reviewed,
            "privacy_reviewed": privacy_reviewed,
            "contains_personal_data": contains_personal_data,
        }],
    }), encoding="utf-8")
    return raw, manifest


def _conversation(identifier, language, user, answer):
    return {
        "id": identifier,
        "source_id": "test-source",
        "language": language,
        "messages": [
            {"role": "user", "content": user},
            {"role": "assistant", "content": answer},
        ],
    }


def test_prepare_sft_data_splits_deduplicates_and_records_provenance(tmp_path):
    rows = [
        _conversation("one", "en", "Explain attention.", "Attention weighs token relationships."),
        _conversation("two", "hi", "ध्यान क्या है?", "ध्यान एकाग्रता है।"),
        _conversation("three", "hi-en", "OS kya hai?", "OS manages computer resources."),
        _conversation("duplicate", "en", "Explain attention.", "Attention weighs token relationships."),
    ]
    raw, manifest = _write_dataset(tmp_path, rows)
    report = prepare_sft_data(raw, manifest, tmp_path / "out", validation_ratio=0.34, seed=7)
    train_rows = (tmp_path / "out/train.jsonl").read_text(encoding="utf-8").splitlines()
    val_rows = (tmp_path / "out/validation.jsonl").read_text(encoding="utf-8").splitlines()
    assert report["conversations_total"] == 3
    assert report["duplicates_removed"] == 1
    assert len(train_rows) + len(val_rows) == 3
    assert report["training_eligible"] is True
    assert report["sources"][0]["license"] == "CC-BY-4.0"
    assert len(report["train_sha256"]) == 64
    assert len(report["validation_sha256"]) == 64


def test_prepare_sft_data_is_deterministic(tmp_path):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        _conversation("two", "hi", "प्रश्न दो?", "उत्तर दो।"),
        _conversation("three", "hi-en", "Question three?", "Answer three."),
        _conversation("four", "en", "Question four?", "Answer four."),
    ]
    raw, manifest = _write_dataset(tmp_path, rows)
    first = prepare_sft_data(raw, manifest, tmp_path / "first", seed=19)
    second = prepare_sft_data(raw, manifest, tmp_path / "second", seed=19)
    assert first["train_sha256"] == second["train_sha256"]
    assert first["validation_sha256"] == second["validation_sha256"]


@pytest.mark.parametrize("license_name", ["ALL-RIGHTS-RESERVED", "UNKNOWN"])
def test_prepare_sft_data_rejects_unapproved_license(tmp_path, license_name):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        _conversation("two", "hi", "प्रश्न दो?", "उत्तर दो।"),
    ]
    raw, manifest = _write_dataset(tmp_path, rows, license_name=license_name)
    with pytest.raises(ValueError, match="not approved"):
        prepare_sft_data(raw, manifest, tmp_path / "out")


def test_prepare_sft_data_rejects_unreviewed_source(tmp_path):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        _conversation("two", "hi", "प्रश्न दो?", "उत्तर दो।"),
    ]
    raw, manifest = _write_dataset(tmp_path, rows, reviewed=False)
    with pytest.raises(ValueError, match="reviewed_for_ml"):
        prepare_sft_data(raw, manifest, tmp_path / "out")


def test_prepare_sft_data_rejects_alternation_errors(tmp_path):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        {
            "id": "bad",
            "source_id": "test-source",
            "language": "hi",
            "messages": [
                {"role": "user", "content": "पहला प्रश्न"},
                {"role": "user", "content": "दूसरा प्रश्न"},
                {"role": "assistant", "content": "उत्तर"},
            ],
        },
    ]
    raw, manifest = _write_dataset(tmp_path, rows)
    with pytest.raises(ValueError, match="expected 'assistant'"):
        prepare_sft_data(raw, manifest, tmp_path / "out")


def test_prepare_sft_data_rejects_unknown_source_and_invalid_language(tmp_path):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        _conversation("two", "hi", "प्रश्न दो?", "उत्तर दो।"),
        {
            **_conversation("three", "fr", "Bonjour?", "Bonjour."),
            "source_id": "unknown",
        },
    ]
    raw, manifest = _write_dataset(tmp_path, rows)
    with pytest.raises(ValueError, match="unknown or unreviewed source_id"):
        prepare_sft_data(raw, manifest, tmp_path / "out")


def test_prepare_sft_data_requires_two_unique_conversations(tmp_path):
    rows = [
        _conversation("one", "en", "Same question?", "Same answer."),
        _conversation("two", "en", "Same question?", "Same answer."),
    ]
    raw, manifest = _write_dataset(tmp_path, rows)
    with pytest.raises(ValueError, match="two unique conversations"):
        prepare_sft_data(raw, manifest, tmp_path / "out")


@pytest.mark.parametrize(
    "privacy_reviewed,contains_personal_data,match",
    [(False, False, "privacy_reviewed"), (True, True, "contains_personal_data")],
)
def test_prepare_sft_data_rejects_missing_privacy_review_or_personal_data(
    tmp_path, privacy_reviewed, contains_personal_data, match
):
    rows = [
        _conversation("one", "en", "Question one?", "Answer one."),
        _conversation("two", "hi", "प्रश्न दो?", "उत्तर दो।"),
    ]
    raw, manifest = _write_dataset(
        tmp_path, rows, privacy_reviewed=privacy_reviewed,
        contains_personal_data=contains_personal_data,
    )
    with pytest.raises(ValueError, match=match):
        prepare_sft_data(raw, manifest, tmp_path / "out")
