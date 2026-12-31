import json
import tempfile
import unittest
from pathlib import Path

from scripts.validate_telegraph_evalpool import validate_file, validate_row


def valid_row(prompt="Evaluate this Hindi-English model response for factual accuracy."):
    return {
        "prompt": prompt,
        "truth": "The answer must preserve the stated facts and clearly identify unsupported claims.",
        "chosen": "The response preserves the facts and flags the unsupported claim.",
        "rejected": "The response is fully correct and every claim is verified.",
        "label_kind": "preference_pair",
        "intent_id": "LLM_OUTPUT_EVALUATION_GENERAL",
        "provenance": {"source_kind": "synthetic"},
    }


class TelegraphEvalpoolValidatorTests(unittest.TestCase):
    def test_accepts_well_formed_preference_pair(self):
        errors, warnings = validate_row(valid_row(), 1, "LLM_OUTPUT_EVALUATION_GENERAL")
        self.assertEqual(errors, [])
        self.assertTrue(any("unverified" in warning for warning in warnings))

    def test_rejects_identical_chosen_and_rejected(self):
        row = valid_row()
        row["rejected"] = row["chosen"]
        errors, _ = validate_row(row, 1)
        self.assertTrue(any("chosen and rejected must differ" in e for e in errors))

    def test_rejects_missing_label_kind(self):
        row = valid_row()
        del row["label_kind"]
        errors, _ = validate_row(row, 1)
        self.assertTrue(any("label_kind" in e for e in errors))

    def test_rejects_missing_truth(self):
        row = valid_row()
        del row["truth"]
        errors, _ = validate_row(row, 1)
        self.assertTrue(any("truth must be a non-empty string" in e for e in errors))

    def test_rejects_wrong_intent(self):
        row = valid_row()
        row["intent_id"] = "QUESTION_ANSWERING_GENERAL"
        errors, _ = validate_row(row, 1, "LLM_OUTPUT_EVALUATION_GENERAL")
        self.assertTrue(any("does not match expected" in e for e in errors))

    def test_rejects_missing_intent_when_expected_intent_is_supplied(self):
        row = valid_row()
        del row["intent_id"]
        errors, _ = validate_row(row, 1, "LLM_OUTPUT_EVALUATION_GENERAL")
        self.assertTrue(any("intent_id None does not match expected" in e for e in errors))

    def test_detects_normalised_duplicate_prompts(self):
        first = valid_row("Check this Hindi-English output for accuracy and meaning.")
        second = valid_row("  Check   this Hindi-English output for accuracy and meaning.  ")
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "rows.jsonl"
            path.write_text(
                json.dumps(first, ensure_ascii=False) + "\n"
                + json.dumps(second, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            rows, errors, _ = validate_file(path, "LLM_OUTPUT_EVALUATION_GENERAL")
        self.assertEqual(rows, 2)
        self.assertTrue(any("duplicate normalised prompt" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
