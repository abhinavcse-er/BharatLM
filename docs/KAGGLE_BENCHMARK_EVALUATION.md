# Kaggle GPU training and benchmark evaluation

Open `notebooks/BharatLM_Kaggle_Benchmark.ipynb` in Kaggle. Enable **Internet** and **GPU** in Notebook settings. Add a Kaggle secret named `GH_TOKEN` with GitHub Actions read access; never paste the token into a notebook cell.

## Verified data flow

- Source workflow: `.github/workflows/build-dataset-v1.yml`.
- Artifact name: `bharatlm-dataset-v1`.
- Artifact files: `train.txt`, `validation.txt`, and `dataset_report.json` (inside the processed output directory).
- The notebook verifies `training_eligible=true`, `sample_mode=false`, and then the training script validates the train/validation SHA-256 values in the report.

The dataset artifact is **not** a model checkpoint. The notebook trains a fresh Kaggle GPU checkpoint from it.

## Training configuration

- Context length: 128 tokens (up from the previous 32-token baseline).
- Architecture: d_model=64, 4 attention heads, 2 layers.
- Tokenizer: existing BPE, vocabulary target 512.
- Steps: 3,000; batch size 16; evaluation every 200 steps.
- Output: `models/kaggle/bharatlm_128.pt` and `models/kaggle/training_metrics.json`.

The model uses learned absolute positional embeddings and a fixed causal mask. Therefore a 128-token model must be trained with `block_size=128`; the old 32-token checkpoint cannot simply be relabeled as 128.

## Evaluation

The notebook runs EleutherAI `lm-evaluation-harness` zero-shot on ARC-Easy, HellaSwag and SciQ, limited to 100 examples per task for an initial smoke run. It also records English, Hindi and Hinglish generation probes and per-prompt latency. The JSON report is written to `/kaggle/working/bharatlm_kaggle_evaluation.json`.

## Limitations and interpretation

This is a reproducible engineering baseline, not an official leaderboard submission. A 128-token context still truncates longer prompts; scores are not directly comparable with modern foundation models. The current corpus is a small bilingual entity-description subset. More context does not guarantee better generation quality. Compare validation loss, held-out generation quality and benchmark results against the previous checkpoint before claiming improvement.

Hindi/Hinglish probes are qualitative only. A standardized Indic benchmark suite is a separate phase. No Kaggle execution or benchmark scores are claimed by this PR; the notebook must be run on a Kaggle GPU before results exist.

## References

- EleutherAI lm-evaluation-harness: https://github.com/EleutherAI/lm-evaluation-harness
- AI4Bharat Indic-LLM-Eval-Suite: https://github.com/AI4Bharat/indic-llm-eval-suite
