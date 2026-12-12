import argparse
import asyncio
import itertools
import random
import uuid

import yaml

from Backend.evaluation import run_evaluation
from Backend.llm_judge import LLMJudge
from Backend.util.questions import load_questions
from infra.aggregation.run_metrics import compute_run_metrics
from infra.models.registry import MODEL_REGISTRY, Models, resolve_models


def validate_config(config: dict):
    for key in ["models", "questions", "solver", "scoring", "version"]:
        if key not in config:
            raise ValueError(f"Missing required config section: {key}")

    if "selected" not in config["models"]:
        raise ValueError("models.selected is required")
    for name in ("file", "name"):
        if name not in config["questions"]:
            raise ValueError(f"questions.{name} is required")
    if "prompt_version" not in config["solver"]:
        raise ValueError("solver.prompt_version is required")

    if config.get("judge", {}).get("enabled", False):
        for k in ["model", "prompt_version"]:
            if k not in config["judge"]:
                raise ValueError(f"judge.{k} is required when judge.enabled=true")


def model_map(selected):
    """{registry key (e.g. "qwen"): provider model id}."""
    members = [Models[m] for m in selected]
    return dict(zip([m.value for m in members], resolve_models(members)))


async def judge_pairs(judge, question, evaluations, run_id, store):
    """
    Judge every pair of fully correct solutions for one question.

    The A/B order is shuffled per pair (seeded by run, question and pair) so the
    judge's position bias does not favour one model. Unusable judge output is
    stored with no winner.
    """
    correct = [m for m, e in evaluations.items() if e["failure_type"] is None]
    judgments = []
    for first, second in itertools.combinations(correct, 2):
        rng = random.Random(f"{run_id}-{question['id']}-{first}-{second}")
        a, b = (first, second) if rng.random() < 0.5 else (second, first)

        verdict = await judge.compare(
            f"{question['title']}\n{question['description']}",
            evaluations[a]["agent_code"],
            evaluations[b]["agent_code"],
        )
        winner_model = {"A": a, "B": b}.get(verdict["winner"])
        winner_id = evaluations[winner_model]["id"] if winner_model else None

        store.insert_judge_eval(
            {
                "run_id": str(run_id),
                "question_id": question["id"],
                "response_a_id": evaluations[a]["id"],
                "response_b_id": evaluations[b]["id"],
                "winner_response_id": winner_id,
                "judge_model": judge.model,
                "judge_prompt_version": judge.prompt_version,
                "confidence": verdict["confidence"],
                "reason": verdict["reason"],
                "error": verdict["error"],
            }
        )
        judgments.append(
            {
                "model_a": a,
                "model_b": b,
                "winner_model": winner_model,
                "winner_response_id": winner_id,
                "error": verdict["error"],
            }
        )
    return judgments


async def run_experiment(config, client, store, run_id=None):
    """Run one experiment from a validated config. Returns the metrics."""
    models = model_map(config["models"]["selected"])
    questions_cfg = config["questions"]
    questions = load_questions(questions_cfg["file"], filters=questions_cfg.get("filter"))
    if not questions:
        raise ValueError("No questions matched the config filter")

    judge = None
    if config.get("judge", {}).get("enabled", False):
        judge_cfg = config["judge"]
        judge = LLMJudge(
            client=client,
            model=MODEL_REGISTRY[Models[judge_cfg["model"]]],
            config=config["version"],
            prompt_version=judge_cfg["prompt_version"],
        )

    run_id = run_id or uuid.uuid4()
    store.insert_run(
        {
            "id": str(run_id),
            "config_version": config["version"],
            "dataset_version": questions_cfg["version"],
            "scoring_version": config["scoring"]["version"],
        }
    )

    evaluations, judgments = [], []
    for question in questions:
        print(f"Running question {question['id']}: {question['title']}")
        result = await run_evaluation(
            question=question,
            models=models,
            client=client,
            prompt_version=config["solver"]["prompt_version"],
            run_id=run_id,
            store=store,
        )
        for key, e in result["evaluations"].items():
            evaluations.append({**e, "model_id": key, "question_id": question["id"]})
        if judge:
            judgments += await judge_pairs(judge, question, result["evaluations"], run_id, store)

    metrics = compute_run_metrics(evaluations, judgments)
    print(f"Run {run_id} complete")
    return {"run_id": str(run_id), "models": list(models), **metrics}


async def main():
    parser = argparse.ArgumentParser(description="LLM-Eval Runner")
    parser.add_argument("--config", required=True, help="path to the experiment config")
    parser.add_argument("--out", default="reports", help="folder for results.json and the report")
    parser.add_argument("--no-mlflow", action="store_true", help="skip logging to MLflow")
    args = parser.parse_args()

    with open(args.config) as f:
        config = yaml.safe_load(f)
    validate_config(config)

    from Backend.report import build_report
    from Backend.results_store import ResultsStore
    from infra.models.huggingface import HuggingClient

    store = ResultsStore()
    result = await run_experiment(config, HuggingClient(), store)

    run_id = result["run_id"]
    results_path = store.save(run_id, args.out)
    titles = {q["id"]: q["title"] for q in load_questions(config["questions"]["file"])}
    report_path = build_report(run_id, store.get_run_data(run_id), titles, args.out)
    print(f"Results: {results_path}\nReport: {report_path}")

    if not args.no_mlflow:
        from infra.observability.mlflow_logger import log_run

        log_run(
            run_id=run_id,
            config_version=config["version"],
            dataset_name=config["questions"]["name"],
            dataset_version=config["questions"]["version"],
            models=result["models"],
            scoring_version=config["scoring"]["version"],
            metrics=result["flat"],
            config_snapshot=config,
            artifact_dir=report_path.parent,
        )

    for model, d in result["by_model"].items():
        print(f"{model}: pass_rate={d['pass_rate']:.2f} final_score={d['final_score']:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
