# Multi-Agent Code Evaluator

A pipeline for evaluating code written by open-source LLMs. It asks coding models to solve algorithm problems, runs each answer in an isolated Docker sandbox against test cases, scores the results, and uses a stronger LLM as a judge to pick the better of two correct solutions.

![Architecture](architecture.png)

## How it works

```
CLI runner -> question set -> Model A + Model B -> Docker sandbox -> scoring -> LLM judge -> results.json + MLflow
```

1. **Run an experiment.** A YAML config chooses the models, the question filter (difficulty, topic), prompt versions, and whether the judge is on. One CLI run is one experiment.
2. **Generate solutions.** Each selected model (via the Hugging Face Inference API) solves each question.
3. **Execute safely.** Generated code runs in a locked-down container against the question's test cases.
4. **Score.** Each answer gets a problem score from its pass rate, whether it ran without errors, and its runtime. Models are ranked per question and aggregated per run, including a stability measure.
5. **Judge.** For pairs of solutions, a larger model picks a winner (A or B) on algorithmic clarity, efficiency, and implementation quality, and returns a confidence value and a short reason.
6. **Save and track.** Every answer, score and judgment is written to `reports/<run_id>/results.json`, with a Markdown report and charts. Run-level metrics, the config and those files are logged to MLflow.

## Sandbox safety

Model-generated code is untrusted, so each submission runs in a throwaway container with:

- no network access
- 256 MB memory and 0.5 CPU limits
- a 64-process limit and a 2-second timeout
- a read-only filesystem (with a small tmpfs)
- all Linux capabilities dropped and `no-new-privileges`
- a non-root user inside the image

## Scoring

| Level | What it measures |
|---|---|
| Problem score (model x question) | 70% correctness (pass rate + clean execution), 30% runtime |
| Run score (model x run) | Mean problem score, runtime, and stability across questions |
| Judge result (question) | Winner, confidence, reason |

## Project structure

```
Backend/          run.py (CLI), evaluation.py, llm_judge.py, report.py, results_store.py, prompts/, data/
infra/
  sandbox/        Dockerfile, executor, sandbox runner
  models/         Hugging Face client, model registry, scoring
  aggregation/    run-level scoring and stability
  observability/  MLflow logger
configs/          experiment configs (config_v1.yaml)
```

## Getting started

Requires Python 3.9+, Docker, and a Hugging Face API key.

```bash
# 1. Install dependencies and build the sandbox image
pip install -r requirements.txt
docker build -t python-sandbox infra/sandbox

# 2. Set your Hugging Face key, and start MLflow (UI at http://localhost:5001)
export HF_API_KEY=...
docker compose up -d
export MLFLOW_TRACKING_URI=http://localhost:5001

# 3. Run an experiment from the repo root
make eval                 # python -m Backend.run --config configs/config_v1.yaml
make eval-local           # same, but skip MLflow
```

Each run writes `results.json` and a report (tables and charts) to `reports/<run_id>/`, and logs them to MLflow.
Rebuild a report later with `python -m Backend.report --run-id <run_id>`.

## Tests and CI

```bash
make test                       # unit tests (no Docker needed)
python scripts/ci_gate.py       # quality gate: saved replies through the sandbox
```

On every push, GitHub Actions runs the tests and the gate. The gate fails if a model's pass rate on the
saved replies drops below `tests/fixtures/baseline.json`, or if saved judge outputs stop parsing.

## Tech stack

Python, Docker, Hugging Face Inference API, MLflow, GitHub Actions

## Status and roadmap

- [x] Docker sandbox and test-case execution
- [x] Problem scoring and ranking
- [x] LLM judge (pairwise)
- [x] Config-driven CLI runs
- [x] Run-level metrics logged to MLflow
- [x] Results report (tables and charts)
- [ ] Larger question set (currently 5 seed questions)
- [x] CI check against saved model responses

## References

- [Demystifying evals for AI agents (Anthropic)](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- [Preference data (RLHF Book)](https://rlhfbook.com/c/11-preference-data)
- [Agentic engineering patterns (Simon Willison)](https://simonwillison.net/guides/agentic-engineering-patterns/)