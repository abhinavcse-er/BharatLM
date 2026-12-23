import json

import pytest
import torch

from research.byte_tokenizer import ByteBPETokenizer
from research.model import BharatLM
from research.sft_data import encode_conversation, prepare_sft_dataset


def _record(record_id: str, prompt: str, answer: str) -> dict:
    return {
        "id": record_id,
        "language": "hinglish",
        "messages": [
            {"role": "system", "content": "Answer clearly."},
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": answer},
        ],
        "source": {
            "url": "https://data.example.org/synthetic-fixture",
            "license": "CC0-1.0",
            "reviewed_for_ml": True,
            "contains_personal_data": False,
        },
    }


def test_byte_bpe_round_trips_seen_and_unseen_unicode(tmp_path):
    training_text = "Hello BharatLM नमस्ते भारत Python हिंदी English 😊\n"
    tokenizer = ByteBPETokenizer.train(training_text * 4, vocab_size=320)

    unseen_text = "ગુજરાતી 中文 বাংলা 🧑🏽‍💻 — नई भाषा"
    assert tokenizer.decode(tokenizer.encode(training_text)) == training_text
    assert tokenizer.decode(tokenizer.encode(unseen_text)) == unseen_text

    path = tmp_path / "tokenizer.bytebpe.json"
    tokenizer.save(path)
    restored = ByteBPETokenizer.load(path)
    assert restored.decode(restored.encode(unseen_text)) == unseen_text
    assert restored.vocab_size == tokenizer.vocab_size


def test_byte_bpe_requires_full_byte_alphabet():
    with pytest.raises(ValueError, match="at least 256"):
        ByteBPETokenizer.train("hello", vocab_size=255)


def test_sft_labels_supervise_only_assistant_response():
    tokenizer = ByteBPETokenizer.train("Answer clearly. What is 2 + 2? 4.", vocab_size=280)
    answer = "4 is the answer."
    encoded = encode_conversation(
        _record("sample-1", "What is 2 + 2?", answer),
        tokenizer,
        max_length=512,
    )
    assert len(encoded["input_ids"]) == len(encoded["labels"])
    assert encoded["assistant_target_tokens"] == len(tokenizer.encode(answer + "\n"))
    assert sum(label != -100 for label in encoded["labels"]) == encoded["assistant_target_tokens"]
    assert all(label == -100 or 0 <= label < tokenizer.vocab_size for label in encoded["labels"])


def test_sft_rejects_records_marked_as_personal_data():
    tokenizer = ByteBPETokenizer.train("Answer clearly. Hello. Hi.", vocab_size=270)
    record = _record("private-1", "Hello", "Hi")
    record["source"]["contains_personal_data"] = True
    with pytest.raises(ValueError, match="contains_personal_data=false"):
        encode_conversation(record, tokenizer)


def test_prepare_sft_dataset_writes_deterministic_train_and_validation(tmp_path):
    tokenizer = ByteBPETokenizer.train("Question Answer नमस्ते जवाब", vocab_size=280)
    source = tmp_path / "conversations.jsonl"
    rows = [
        _record("a", "Question one?", "Answer one."),
        _record("b", "Question two?", "Answer two."),
        _record("c", "तीसरा सवाल?", "तीसरा जवाब।"),
        _record("d", "Fourth question?", "Fourth answer."),
    ]
    source.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    output = tmp_path / "prepared"
    report = prepare_sft_dataset(source, output, tokenizer, max_length=512, seed=7)

    train_rows = [json.loads(line) for line in (output / "train.jsonl").read_text(encoding="utf-8").splitlines()]
    validation_rows = [
        json.loads(line)
        for line in (output / "validation.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert report["records_total"] == 4
    assert report["records_train"] == 3
    assert report["records_validation"] == 1
    assert set(row["id"] for row in train_rows).isdisjoint(
        row["id"] for row in validation_rows
    )
    assert report["loss_masking"] == "assistant_response_tokens_only"


def test_model_loss_ignores_masked_prompt_tokens():
    model = BharatLM(vocab_size=16, d_model=16, n_heads=4, n_layers=1, block_size=8, dropout=0.0)
    model.eval()
    inputs = torch.tensor([[1, 2, 3, 4]])
    targets = torch.tensor([[-100, -100, 5, 6]])
    logits, loss = model(inputs, targets)
    expected = torch.nn.functional.cross_entropy(
        logits.reshape(-1, 16), targets.reshape(-1), ignore_index=-100
    )
    assert loss is not None
    assert torch.allclose(loss, expected)


def test_model_rejects_batches_without_assistant_targets():
    model = BharatLM(vocab_size=16, d_model=16, n_heads=4, n_layers=1, block_size=8, dropout=0.0)
    inputs = torch.tensor([[1, 2, 3]])
    targets = torch.full_like(inputs, -100)
    with pytest.raises(ValueError, match="at least one supervised token"):
        model(inputs, targets)
