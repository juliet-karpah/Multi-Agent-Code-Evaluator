"""
Results report for one run: a Markdown page plus charts, built from a run's results.json.

    python -m Backend.report --run-id <uuid> [--out reports]
"""
import argparse
import math
from collections import defaultdict
from pathlib import Path

from infra.aggregation.run_metrics import FAILURE_TYPES, compute_run_metrics


def wilson_interval(successes, n, z=1.96):
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return 0.0, 0.0
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def assemble(data):
    """Turn stored rows into the structures compute_run_metrics expects."""
    scores = {s["evaluation_id"]: s for s in data["scores"]}
    evaluations = [
        {**e, "score": scores[e["id"]]} for e in data["evaluations"] if e["id"] in scores
    ]
    model_of = {e["id"]: e["model_id"] for e in data["evaluations"]}
    judgments = [
        {
            "model_a": model_of[j["response_a_id"]],
            "model_b": model_of[j["response_b_id"]],
            "winner_model": model_of.get(j["winner_response_id"]),
            "winner_response_id": j["winner_response_id"],
        }
        for j in data["judgments"]
    ]
    return evaluations, judgments


def hardest_problems(evaluations, titles, top=5):
    """Questions ranked by lowest mean pass rate across all models."""
    by_q = defaultdict(list)
    for e in evaluations:
        by_q[e["question_id"]].append(e["score"]["pass_rate"])
    rows = [(qid, sum(v) / len(v), len(v)) for qid, v in by_q.items()]
    rows.sort(key=lambda r: r[1])
    return [(titles.get(qid, str(qid)), rate, n) for qid, rate, n in rows[:top]]


def _charts(by_model, evaluations, out):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    models = sorted(by_model)
    n_by_model = {m: by_model[m]["questions"] for m in models}

    # 1. Fully correct rate with 95% intervals
    fig, ax = plt.subplots(figsize=(6, 3.5))
    rates, errs = [], [[], []]
    for m in models:
        k = round(by_model[m]["fully_correct"] * n_by_model[m])
        lo, hi = wilson_interval(k, n_by_model[m])
        rate = k / n_by_model[m]
        rates.append(rate)
        errs[0].append(rate - lo)
        errs[1].append(hi - rate)
    ax.bar(models, rates, yerr=errs, capsize=5, color="#4c78a8")
    ax.set_ylim(0, 1)
    ax.set_ylabel("Questions fully solved")
    ax.set_title("Fully correct rate (95% Wilson interval)")
    fig.tight_layout()
    fig.savefig(out / "pass_rate.png", dpi=150)
    plt.close(fig)

    # 2. Failures by type (stacked)
    fig, ax = plt.subplots(figsize=(6, 3.5))
    bottom = [0] * len(models)
    for t in FAILURE_TYPES:
        vals = [by_model[m]["failures"][t] for m in models]
        if any(vals):
            ax.bar(models, vals, bottom=bottom, label=t)
            bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_ylabel("Questions")
    ax.set_title("Failures by type")
    if any(bottom):
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "failures.png", dpi=150)
    plt.close(fig)

    # 3. Judge win rates (only models that were judged)
    judged = [m for m in models if by_model[m]["judge"]]
    if judged:
        fig, ax = plt.subplots(figsize=(6, 3.5))
        ax.bar(judged, [by_model[m]["judge"]["win_rate"] for m in judged], color="#59a14f")
        ax.set_ylim(0, 1)
        ax.set_ylabel("Win rate")
        ax.set_title("Judge win rate (pairs of correct solutions)")
        fig.tight_layout()
        fig.savefig(out / "judge_win_rates.png", dpi=150)
        plt.close(fig)
    return judged


def build_report(run_id, data, titles, out_dir="reports"):
    """Write reports/<run_id>/report.md and charts; return the Markdown path."""
    evaluations, judgments = assemble(data)
    if not evaluations:
        raise ValueError(f"No results found for run {run_id}")
    metrics = compute_run_metrics(evaluations, judgments)
    by_model = metrics["by_model"]

    out = Path(out_dir) / str(run_id)
    out.mkdir(parents=True, exist_ok=True)
    judged = _charts(by_model, evaluations, out)

    lines = [f"# Run report: {run_id}", "", "## Summary", "",
             "| Model | Questions | Fully correct | Mean pass rate | Avg runtime (ms) | Final score | Judge win rate |",
             "|---|---|---|---|---|---|---|"]
    for m in sorted(by_model):
        d = by_model[m]
        win = f"{d['judge']['win_rate']:.0%} ({d['judge']['wins']}/{d['judge']['judged']})" if d["judge"] else "n/a"
        lines.append(
            f"| {m} | {d['questions']} | {d['fully_correct']:.0%} | {d['pass_rate']:.2f} | "
            f"{d['avg_runtime_ms']:.0f} | {d['final_score']:.2f} | {win} |"
        )
    lines += ["", "![Fully correct rate](pass_rate.png)", "",
              "With a small question set the intervals are wide: treat gaps between models as "
              "suggestive, not significant.", "", "## Failures by type", "",
              "| Model | " + " | ".join(FAILURE_TYPES) + " |",
              "|---|" + "---|" * len(FAILURE_TYPES)]
    for m in sorted(by_model):
        lines.append(f"| {m} | " + " | ".join(str(by_model[m]["failures"][t]) for t in FAILURE_TYPES) + " |")
    lines += ["", "![Failures by type](failures.png)", "", "## Hardest problems", "",
              "| Problem | Mean pass rate | Answers |", "|---|---|---|"]
    for title, rate, n in hardest_problems(evaluations, titles):
        lines.append(f"| {title} | {rate:.2f} | {n} |")
    if judged:
        lines += ["", "## Judge win rates", "",
                  "Only pairs where both solutions passed every test are judged; pairs with "
                  "unusable judge output are excluded.", "",
                  "![Judge win rates](judge_win_rates.png)"]
    path = out / "report.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def main():
    parser = argparse.ArgumentParser(description="Rebuild the results report for a saved run")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--out", default="reports", help="folder that holds <run-id>/results.json")
    args = parser.parse_args()

    from Backend.results_store import ResultsStore
    from Backend.util.questions import load_questions

    data = ResultsStore.load_run_data(Path(args.out) / args.run_id / "results.json")
    titles = {q["id"]: q["title"] for q in load_questions()}
    print(f"Wrote {build_report(args.run_id, data, titles, args.out)}")


if __name__ == "__main__":
    main()
