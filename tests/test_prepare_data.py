import json

import pytest

from research.prepare_data import prepare


def _write_source(root, name, text, license_name="CC-BY-4.0", reviewed_for_ml=True):
    raw = root / "raw"
    raw.mkdir(exist_ok=True)
    (raw / name).write_text(text, encoding="utf-8")
    manifest = root / "sources.json"
    existing = json.loads(manifest.read_text()) if manifest.exists() else {
        "schema_version": 2, "dataset_version": "1.0.0", "sources": []
    }
    existing["sources"].append({
        "file": name,
        "title": name,
        "url": f"https://example.org/{name}",
        "license": license_name,
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "language": "en",
        "attribution": "Example attribution",
        "reviewed_for_ml": reviewed_for_ml,
        "reviewed_on": "2026-11-29",
        "reviewed_by": "test-reviewer",
        "review_method": "Automated test fixture review",
        "languages": ["en"],
    })
    manifest.write_text(json.dumps(existing), encoding="utf-8")
    return raw, manifest


def test_prepare_creates_deterministic_document_split(tmp_path):
    raw, manifest = _write_source(tmp_path, "a.txt", "alpha " * 40)
    _write_source(tmp_path, "b.txt", "bravo " * 40)
    report = prepare(raw, manifest, tmp_path / "out", seed=7)
    assert report["documents_total"] == 2
    assert report["documents_train"] == 1
    assert report["documents_validation"] == 1
    assert report["training_eligible"] is True
    assert report["dataset_version"] == "1.0.0"
    assert len(report["dataset_sha256"]) == 64
    assert report["documents_by_language"] == {"en": 2}
    train_text = (tmp_path / "out/train.txt").read_text(encoding="utf-8")
    validation_text = (tmp_path / "out/validation.txt").read_text(encoding="utf-8")
    import hashlib
    assert report["train_sha256"] == hashlib.sha256(train_text.encode("utf-8")).hexdigest()
    assert report["validation_sha256"] == hashlib.sha256(validation_text.encode("utf-8")).hexdigest()
    assert (tmp_path / "out/train.txt").exists()
    assert (tmp_path / "out/validation.txt").exists()
    assert (tmp_path / "out/dataset_report.json").exists()


def test_prepare_rejects_unapproved_license(tmp_path):
    raw, manifest = _write_source(
        tmp_path, "a.txt", "alpha " * 40, "ALL-RIGHTS-RESERVED"
    )
    _write_source(tmp_path, "b.txt", "bravo " * 40)
    with pytest.raises(ValueError, match="License not approved"):
        prepare(raw, manifest, tmp_path / "out")


def test_prepare_rejects_untracked_raw_file(tmp_path):
    raw, manifest = _write_source(tmp_path, "a.txt", "alpha " * 40)
    _write_source(tmp_path, "b.txt", "bravo " * 40)
    (raw / "unlisted.txt").write_text("unlisted " * 40, encoding="utf-8")
    with pytest.raises(ValueError, match="Manifest/file mismatch"):
        prepare(raw, manifest, tmp_path / "out")


def test_prepare_rejects_single_unique_document(tmp_path):
    raw, manifest = _write_source(tmp_path, "a.txt", "same " * 40)
    _write_source(tmp_path, "b.txt", "same " * 40)
    with pytest.raises(ValueError, match="two unique source documents"):
        prepare(raw, manifest, tmp_path / "out")


def test_prepare_rejects_source_without_ml_review_attestation(tmp_path):
    raw, manifest = _write_source(
        tmp_path, "a.txt", "alpha " * 40, reviewed_for_ml=False
    )
    _write_source(tmp_path, "b.txt", "bravo " * 40)
    with pytest.raises(ValueError, match="reviewed_for_ml: true"):
        prepare(raw, manifest, tmp_path / "out")


def test_sample_mode_is_explicitly_not_training_data(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "a.txt").write_text("alpha " * 40, encoding="utf-8")
    (raw / "b.txt").write_text("bravo " * 40, encoding="utf-8")
    manifest = tmp_path / "sources.json"
    manifest.write_text(json.dumps({
        "schema_version": 2, "dataset_version": "1.0.0", "sources": []
    }))

    report = prepare(raw, manifest, tmp_path / "out", sample_mode=True)

    assert report["status"] == "sample_only_not_for_training"
    assert report["sample_mode"] is True
    assert report["training_eligible"] is False
    assert report["licenses"] == []
    assert "not licensed" in report["warning"]
