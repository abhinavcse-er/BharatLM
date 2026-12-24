# Kaggle benchmark evaluation

Open `notebooks/BharatLM_Kaggle_Benchmark.ipynb` in Kaggle (or upload the notebook to Kaggle). Enable **Internet** and **GPU** in Notebook settings.

## What it runs

- Downloads the latest successful `bharatlm-dataset-v1-model` GitHub Actions artifact.
- Uses a Kaggle secret named `GH_TOKEN` to access GitHub Actions artifacts. The token needs read access to Actions artifacts (`actions:read`); do not paste it into notebook cells.
- Loads the native PyTorch checkpoint using `research/lm_eval_bharatlm.py`.
- Runs EleutherAI `lm-evaluation-harness` zero-shot on ARC-Easy, HellaSwag and SciQ (100 examples per task by default).
- Records English, Hindi and Hinglish generation samples, latency, GPU details, checkpoint metrics and harness results.
- Writes `/kaggle/working/bharatlm_kaggle_evaluation.json`.

## Important limitations

This is an initial reproducible baseline, not an official leaderboard submission. The current BharatLM checkpoint is an educational model trained on a small bilingual Wikidata entity-description corpus. Its context window is 32 tokens; the adapter truncates long prompts to the supported context. Scores are therefore not directly comparable with modern foundation models that use much longer contexts and instruction tuning.

The native adapter is experimental. Before publishing comparisons, validate its log-likelihood implementation against a known reference implementation. The initial task set is English-only. Hindi/Indic standardized evaluation is a separate next phase; AI4Bharat's Indic-LLM-Eval-Suite includes benchmarks such as IndicIFEval, MILU and other Indic tasks, but task-specific setup and compatible scoring are required.

## References

- EleutherAI lm-evaluation-harness: https://github.com/EleutherAI/lm-evaluation-harness
- AI4Bharat Indic-LLM-Eval-Suite: https://github.com/AI4Bharat/indic-llm-eval-suite
- AI4Bharat suite overview: https://ai4bharat.github.io/indic-llm-eval-suite-blog/

## Run policy

Start with the default 100-example smoke run. If it completes, change LIMIT = 100 to LIMIT = None for the full selected task splits. Preserve task names, few-shot count, harness version and model checkpoint when comparing future runs.
