"""
CI quality gate. Re-scores saved model replies in the sandbox and fails if

  * a model's mean pass rate drops below its stored baseline, or
  * saved judge outputs no longer parse the way the fixtures expect.

    python scripts/ci_gate.py                  # check
    python scripts/ci_gate.py --update-baseline  # rewrite baseline.json from this run
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from Backend.evaluation import evaluate_response  # noqa: E402
from Backend.llm_judge import parse_judge_output  # noqa: E402
from Backend.util.questions import load_question  # noqa: E402
from infra.models.scoring import score_problem  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
TOLERANCE = 1e-9


def pass_rates(responses):
    """{model: mean pass rate} over that model's saved replies."""
    rates = {}
    for model, by_question in responses.items():
        values = []
        for qid, reply in by_question.items():
            evaluation = evaluate_response(reply, load_question(int(qid)))
            values.append(score_problem(evaluation)["pass_rate"])
        rates[model] = sum(values) / len(values)
    return rates


def check_judge_outputs(cases):
    failures = []
    for i, case in enumerate(cases):
        got = parse_judge_output(case["raw"])["winner"]
        if got != case["expect_winner"]:
            failures.append(f"judge output case {i}: expected winner {case['expect_winner']!r}, got {got!r}")
    return failures


def run_gate(responses, baseline, judge_cases):
    """Return (failure messages, current pass rates)."""
    rates = pass_rates(responses)
    failures = []
    for model, floor in baseline["pass_rate"].items():
        if model not in rates:
            failures.append(f"{model}: missing from saved responses")
        elif rates[model] < floor - TOLERANCE:
            failures.append(f"{model}: pass rate {rates[model]:.3f} fell below baseline {floor:.3f}")
    return failures + check_judge_outputs(judge_cases), rates


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--update-baseline", action="store_true")
    args = parser.parse_args()

    responses = json.loads((FIXTURES / "saved_responses.json").read_text())["responses"]
    judge_cases = json.loads((FIXTURES / "judge_outputs.json").read_text())["cases"]
    baseline_path = FIXTURES / "baseline.json"

    if args.update_baseline:
        rates = pass_rates(responses)
        baseline_path.write_text(json.dumps({"pass_rate": rates}, indent=2) + "\n")
        print(f"Baseline written: {rates}")
        return 0

    failures, rates = run_gate(responses, json.loads(baseline_path.read_text()), judge_cases)
    print(f"Pass rates: {rates}")
    for f in failures:
        print(f"FAIL: {f}")
    print("Quality gate FAILED" if failures else "Quality gate passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
