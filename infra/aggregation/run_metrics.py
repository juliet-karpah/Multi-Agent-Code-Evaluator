"""Run-level metrics from stored evaluations and judge results."""
from collections import Counter, defaultdict

import numpy as np

from infra.aggregation.model_stability import aggregate_dimension_scoring

FAILURE_TYPES = [
    "wrong_answer", "runtime_error", "timeout", "crash",
    "no_code", "syntax_error", "missing_function", "model_error",
]


def judge_win_rates(judgments):
    """
    {model: {"wins", "judged", "win_rate"}} over judged pairs. Pairs whose judge
    output was unusable (no winner) are left out of the denominator.
    """
    wins, judged = Counter(), Counter()
    for j in judgments:
        if j.get("winner_response_id") is None:
            continue
        for model in (j["model_a"], j["model_b"]):
            judged[model] += 1
        wins[j["winner_model"]] += 1
    return {
        m: {"wins": wins[m], "judged": judged[m], "win_rate": wins[m] / judged[m]}
        for m in judged
    }


def compute_run_metrics(evaluations, judgments):
    """
    Args:
        evaluations: dicts with model_id, question_id, runtime_ms, failure_type,
            test_summary and a "score" dict (problem_score, pass_rate, execution_success).
        judgments: dicts with model_a, model_b, winner_model, winner_response_id.

    Returns:
        {"flat": {metric_name: float} for MLflow, "by_model": {...} for the report}
    """
    by_model = defaultdict(list)
    for e in evaluations:
        by_model[e["model_id"]].append(e)

    wins = judge_win_rates(judgments)
    flat, detail = {}, {}
    for model, rows in by_model.items():
        scores = [r["score"] for r in rows]
        agg = aggregate_dimension_scoring(scores)
        failures = Counter(r["failure_type"] for r in rows if r["failure_type"])
        n = len(rows)
        detail[model] = {
            "questions": n,
            "pass_rate": float(np.mean([s["pass_rate"] for s in scores])),
            "fully_correct": sum(r["failure_type"] is None for r in rows) / n,
            "avg_runtime_ms": float(np.mean([s["runtime_ms"] for s in scores])),
            "final_score": agg["final_score"],
            "stability": agg["dimensions"]["stability"],
            "failures": {t: failures.get(t, 0) for t in FAILURE_TYPES},
            "judge": wins.get(model),
        }
        d = detail[model]
        flat[f"{model}.pass_rate"] = d["pass_rate"]
        flat[f"{model}.fully_correct_rate"] = d["fully_correct"]
        flat[f"{model}.avg_runtime_ms"] = d["avg_runtime_ms"]
        flat[f"{model}.final_score"] = d["final_score"]
        flat[f"{model}.stability"] = d["stability"]
        for t, c in d["failures"].items():
            flat[f"{model}.failures.{t}"] = float(c)
        if d["judge"]:
            flat[f"{model}.judge_win_rate"] = d["judge"]["win_rate"]
    return {"flat": flat, "by_model": detail}
