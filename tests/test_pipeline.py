import asyncio
import json

import pytest

from Backend import evaluation
from Backend.results_store import ResultsStore
from Backend.llm_judge import parse_judge_output
from Backend.run import model_map, run_experiment, validate_config
from infra.models.base import ModelClient
from infra.models.registry import MODEL_REGISTRY, Models
from infra.sandbox import sandbox_runner
from Backend.util.questions import load_question, load_questions

MAJORITY = load_question(2)

GOOD = "```python\ndef majority(nums):\n    return max(set(nums), key=nums.count)\n```\nExplanation"
WRONG = "```python\ndef majority(nums):\n    return 0\n```"
RAISES = "```python\ndef majority(nums):\n    raise ValueError('boom')\n```"
LOOPS = "```python\ndef majority(nums):\n    while True:\n        pass\n```"


def test_extract_code_and_function_name():
    assert evaluation.extract_code("text\n```python\nx = 1\n```\nmore") == "x = 1"
    assert evaluation.extract_code("def f(): pass") == "def f(): pass"
    assert evaluation.extract_function_name("import os\ndef a(): pass\ndef b(): pass") == "a"
    assert evaluation.extract_function_name("not python (") is None


def test_list_input_is_passed_as_one_argument():
    result = evaluation.evaluate_response(GOOD, MAJORITY)
    assert result["failure_type"] is None
    assert result["test_summary"] == {"total_tests": 2, "passed": 2, "failed": 0}


def test_failure_types(monkeypatch):
    assert evaluation.evaluate_response(WRONG, MAJORITY)["failure_type"] == "wrong_answer"
    assert evaluation.evaluate_response(RAISES, MAJORITY)["failure_type"] == "runtime_error"
    assert evaluation.evaluate_response("no code here", MAJORITY)["failure_type"] == "no_code"
    monkeypatch.setattr(sandbox_runner, "TIME_LIMIT", 1)
    assert evaluation.evaluate_response(LOOPS, MAJORITY)["failure_type"] == "timeout"


def test_judge_parsing_never_invents_a_winner():
    ok = parse_judge_output('```json\n{"winner": "b", "reason": "x", "confidence": 0.8}\n```')
    assert ok["winner"] == "B" and ok["error"] is None
    for bad in ["Winner: A", "", '{"winner": "C"}', "not json"]:
        parsed = parse_judge_output(bad)
        assert parsed["winner"] is None and parsed["error"]


class FakeClient(ModelClient):
    """Canned replies keyed by model id; the judge always picks A."""

    def __init__(self, replies):
        self.replies = replies

    async def generate(self, model, prompt):
        if model == MODEL_REGISTRY[Models.QWEN_JUDGE]:
            return json.dumps({"winner": "A", "reason": "cleaner", "confidence": 0.9})
        reply = self.replies[model]
        if isinstance(reply, Exception):
            raise reply
        return reply


def make_config():
    return {
        "version": "test",
        "models": {"selected": ["QWEN", "MISTRAL", "DEEPSEEK"]},
        "solver": {"prompt_version": "v1"},
        "questions": {
            "name": "questions_v1",
            "version": "v1",
            "file": "Backend/data/questions_v1.json",
            "filter": {"title": ["Majority Element"]},
        },
        "scoring": {"version": "v1"},
        "judge": {"enabled": True, "model": "QWEN_JUDGE", "prompt_version": "v1"},
    }


def test_config_paths_and_filters_match_the_data():
    config = __import__("yaml").safe_load(open("configs/config_v1.yaml"))
    validate_config(config)
    q = config["questions"]
    assert len(load_questions(q["file"], q["filter"])) == len(load_questions())
    assert len(model_map(config["models"]["selected"])) == 3


def test_end_to_end_run():
    ids = model_map(["QWEN", "MISTRAL", "DEEPSEEK"])
    client = FakeClient(
        {ids["qwen"]: GOOD, ids["mistral"]: GOOD, ids["deepseek"]: RuntimeError("api down")}
    )
    store = ResultsStore()
    result = asyncio.run(run_experiment(make_config(), client, store))

    assert len(store.raw_evaluations) == 3 and len(store.problem_scores) == 3
    assert len({r["id"] for r in store.raw_evaluations}) == 3  # one id per answer

    # only the two correct answers are judged; the failed one is not
    assert len(store.judge_evaluations) == 1
    assert store.judge_evaluations[0]["winner_response_id"] is not None

    by_model = result["by_model"]
    assert by_model["qwen"]["fully_correct"] == 1.0
    assert by_model["deepseek"]["failures"]["model_error"] == 1
    wins = sum(d["judge"]["wins"] for d in by_model.values() if d["judge"])
    assert wins == 1
    assert result["flat"]["qwen.pass_rate"] == 1.0
    assert result["flat"]["deepseek.failures.model_error"] == 1.0


def test_report_is_built_from_stored_results(tmp_path):
    from Backend.report import build_report, wilson_interval

    lo, hi = wilson_interval(5, 5)
    assert 0.5 < lo < 1.0 and hi == 1.0

    ids = model_map(["QWEN", "MISTRAL"])
    client = FakeClient({ids["qwen"]: GOOD, ids["mistral"]: WRONG})
    config = make_config()
    config["models"]["selected"] = ["QWEN", "MISTRAL"]
    store = ResultsStore()
    result = asyncio.run(run_experiment(config, client, store))

    # round-trip through results.json, as the CLI does
    saved = store.save(result["run_id"], tmp_path)
    data = ResultsStore.load_run_data(saved)
    path = build_report(result["run_id"], data, {2: "Majority Element"}, tmp_path)
    text = path.read_text()
    assert "Majority Element" in text and "| qwen |" in text
    assert (path.parent / "pass_rate.png").exists() and (path.parent / "failures.png").exists()


def _gate():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "ci_gate", Path(__file__).resolve().parents[1] / "scripts" / "ci_gate.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_gate_passes_on_current_baseline_and_fails_on_regression():
    import json
    from pathlib import Path

    gate = _gate()
    fixtures = Path(gate.FIXTURES)
    responses = json.loads((fixtures / "saved_responses.json").read_text())["responses"]
    baseline = json.loads((fixtures / "baseline.json").read_text())
    judge_cases = json.loads((fixtures / "judge_outputs.json").read_text())["cases"]

    failures, _ = gate.run_gate(responses, baseline, judge_cases)
    assert failures == []

    # a model that now answers worse than its baseline fails the gate
    worse = {**responses, "saved_a": {**responses["saved_a"], "2": "```python\ndef f(n):\n    return 0\n```"}}
    failures, _ = gate.run_gate(worse, baseline, judge_cases)
    assert any("saved_a" in f and "below baseline" in f for f in failures)

    # judge output that stops parsing fails the gate
    broken = [{"raw": "Winner: A", "expect_winner": "A"}]
    assert gate.check_judge_outputs(broken)
