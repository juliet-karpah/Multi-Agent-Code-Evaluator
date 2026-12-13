"""
Checks on the question set itself. Every question needs a clean schema, and every
question that has a reference solution must pass all of its own tests in the sandbox.
A failing test here means the question or its tests are wrong, not the model.
"""
import json
import os
from pathlib import Path

import pytest

from Backend.evaluation import evaluate_response
from Backend.util.questions import DEFAULT_QUESTIONS_FILE, load_questions

QUESTIONS_FILE = os.getenv("QUESTIONS_FILE", str(DEFAULT_QUESTIONS_FILE))
QUESTIONS = load_questions(QUESTIONS_FILE)
REFERENCES = json.loads(
    (Path(__file__).parent / "fixtures" / "reference_solutions.json").read_text()
)


def test_ids_are_unique():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("q", QUESTIONS, ids=lambda q: f"{q['id']}-{q['title']}")
def test_question_schema(q):
    for field in ("id", "difficulty", "category", "title", "description",
                  "signature", "function_name", "tests"):
        assert field in q, f"missing {field}"
    assert q["difficulty"] in ("easy", "medium", "hard")
    assert f"def {q['function_name']}(" in q["signature"]
    assert q["tests"], "needs at least one test"
    for t in q["tests"]:
        assert ("input" in t) != ("args" in t), "each test needs exactly one of input / args"
        assert "expected" in t
        if "args" in t:
            assert isinstance(t["args"], list)


@pytest.mark.parametrize(
    "q", [q for q in QUESTIONS if str(q["id"]) in REFERENCES], ids=lambda q: f"{q['id']}-{q['title']}"
)
def test_reference_solution_passes_every_test(q):
    reply = f"```python\n{REFERENCES[str(q['id'])]}\n```"
    result = evaluate_response(reply, q)
    assert result["failure_type"] is None, result["results"]
    assert result["test_summary"]["passed"] == len(q["tests"])