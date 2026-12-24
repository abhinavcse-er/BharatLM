import hashlib
import json
import sys

import torch

from research.evaluate_chat import main as evaluate_chat_main
from research.train import main as pretrain_main
from research.train_sft import main as sft_main


def test_v2_pretrain_sft_and_deterministic_chat_eval_smoke(tmp_path, monkeypatch):
    train_text = (
        "English: A transformer learns token relationships.\n"
        "Hindi: ट्रांसफॉर्मर tokens के संबंध सीखता है।\n"
    ) * 50
    validation_text = (
        "English: Better data improves language models.\n"
        "Hindi: बेहतर data भाषा मॉडल सुधारता है।\n"
    ) * 20
    train_path = tmp_path / "train.txt"
    validation_path = tmp_path / "validation.txt"
    train_path.write_text(train_text, encoding="utf-8")
    validation_path.write_text(validation_text, encoding="utf-8")
    dataset_report_path = tmp_path / "dataset_report.json"
    dataset_report_path.write_text(json.dumps({
        "training_eligible": True,
        "sample_mode": False,
        "dataset_sha256": "a" * 64,
        "train_sha256": hashlib.sha256(train_text.encode("utf-8")).hexdigest(),
        "validation_sha256": hashlib.sha256(validation_text.encode("utf-8")).hexdigest(),
    }), encoding="utf-8")

    base_checkpoint = tmp_path / "base.pt"
    pretrain_metrics = tmp_path / "pretrain.json"
    monkeypatch.setattr(sys, "argv", [
        "research.train",
        "--data", str(train_path),
        "--validation-data", str(validation_path),
        "--require-dataset-report",
        "--steps", "2",
        "--batch-size", "2",
        "--block-size", "128",
        "--vocab-size", "300",
        "--tokenizer", "byte-subword",
        "--d-model", "16",
        "--n-heads", "4",
        "--n-layers", "1",
        "--dropout", "0",
        "--eval-interval", "1",
        "--eval-batches", "1",
        "--warmup-steps", "0",
        "--output", str(base_checkpoint),
        "--metrics-output", str(pretrain_metrics),
    ])
    pretrain_main()
    assert base_checkpoint.is_file()
    assert pretrain_metrics.is_file()

    sft_train = tmp_path / "sft_train.jsonl"
    sft_validation = tmp_path / "sft_validation.jsonl"
    train_payload = json.dumps({
        "id": "train-1",
        "source_id": "test-source",
        "language": "en",
        "messages": [
            {"role": "user", "content": "What is a transformer?"},
            {"role": "assistant", "content": "A transformer learns relationships between tokens."},
        ],
    }, ensure_ascii=False) + "\n"
    validation_payload = json.dumps({
        "id": "val-1",
        "source_id": "test-source",
        "language": "hi",
        "messages": [
            {"role": "user", "content": "टोकन क्या है?"},
            {"role": "assistant", "content": "टोकन text की एक छोटी इकाई है।"},
        ],
    }, ensure_ascii=False) + "\n"
    # Hash and persist the exact UTF-8 bytes. Path.write_text() performs
    # newline translation on Windows, which can otherwise change the hash.
    train_bytes = train_payload.encode("utf-8")
    validation_bytes = validation_payload.encode("utf-8")
    sft_train.write_bytes(train_bytes)
    sft_validation.write_bytes(validation_bytes)
    dataset_report = tmp_path / "sft_report.json"
    dataset_report.write_text(json.dumps({
        "training_eligible": True,
        "sample_mode": False,
        "dataset_version": "test",
        "train_sha256": hashlib.sha256(train_bytes).hexdigest(),
        "validation_sha256": hashlib.sha256(validation_bytes).hexdigest(),
        "sources": [{"source_id": "test-source", "license": "CC-BY-4.0"}],
    }), encoding="utf-8")

    sft_checkpoint = tmp_path / "sft.pt"
    sft_metrics = tmp_path / "sft_metrics.json"
    monkeypatch.setattr(sys, "argv", [
        "research.train_sft",
        "--checkpoint", str(base_checkpoint),
        "--train-data", str(sft_train),
        "--validation-data", str(sft_validation),
        "--dataset-report", str(dataset_report),
        "--steps", "2",
        "--batch-size", "1",
        "--learning-rate", "0.0001",
        "--warmup-steps", "0",
        "--eval-interval", "1",
        "--output", str(sft_checkpoint),
        "--metrics-output", str(sft_metrics),
    ])
    sft_main()
    assert sft_checkpoint.is_file()
    assert json.loads(sft_metrics.read_text(encoding="utf-8"))["loss_scope"].startswith(
        "assistant response tokens"
    )

    prompts = tmp_path / "prompts.jsonl"
    prompts.write_text(
        json.dumps({"id": "smoke", "language": "en", "prompt": "Hello"}) + "\n",
        encoding="utf-8",
    )
    evaluation_output = tmp_path / "chat_eval.json"
    monkeypatch.setattr(sys, "argv", [
        "research.evaluate_chat",
        "--checkpoint", str(sft_checkpoint),
        "--prompts", str(prompts),
        "--output", str(evaluation_output),
        "--max-new-tokens", "4",
    ])
    evaluate_chat_main()
    report = json.loads(evaluation_output.read_text(encoding="utf-8"))
    assert report["status"] == "generated_needs_human_review"
    assert report["decode_mode"] == "deterministic_greedy"
    assert report["prompt_count"] == 1
    assert report["results"][0]["human_review"]["overall_0_to_2"] is None
