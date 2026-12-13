import ast
import json
import re
import uuid

from Backend.prompts.loader import load_prompt
from infra.models.scoring import rank_models_per_run, score_problem
from infra.sandbox.sandbox_runner import run_code_in_sandbox

CODE_BLOCK = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)


def extract_code(response):
    """Return the first fenced code block in a model reply, or the whole reply."""
    match = CODE_BLOCK.search(response)
    return (match.group(1) if match else response).strip()


class SandboxOutputError(Exception):
    pass


def process_sandbox_response(stdout, tests):
    """
    Turn the executor's printed output into one result dict per test.

    Raises SandboxOutputError if the output is missing or malformed.
    """
    start = stdout.find("SANDBOX_RESULT_START")
    end = stdout.find("SANDBOX_RESULT_END")
    if start == -1 or end == -1:
        raise SandboxOutputError("missing sandbox markers")

    try:
        raw_results = json.loads(stdout[start + len("SANDBOX_RESULT_START"):end].strip())
    except json.JSONDecodeError as e:
        raise SandboxOutputError("invalid sandbox JSON") from e

    results = []
    for item in raw_results:
        test = tests[item["index"]]
        expected = test["expected"]
        error = item["error"]
        try:
            actual = ast.literal_eval(item["output"]) if item["output"] is not None else None
        except Exception:
            actual = item["output"]
        results.append(
            {
                "input": test.get("input", test.get("args")),
                "actual": actual,
                "expected": expected,
                "error": error,
                "passed": error is None and actual == expected,
            }
        )
    return results


def _failed_result(failure_type, error=None):
    return {
        "results": [],
        "test_summary": {"total_tests": 0, "passed": 0, "failed": 0},
        "runtime_ms": 0.0,
        "agent_code": None,
        "failure_type": failure_type,
        "error": error,
    }


def evaluate_response(output, question):
    """
    Run one model reply against a question's tests.

    Returns a dict with results, test_summary, runtime_ms, agent_code, failure_type
    (None when every test passed) and error. Never raises for a bad submission.

    Failure types decided before the sandbox runs:
      no_code          the reply has no code block and does not parse as Python
      syntax_error     there is a code block, but it does not parse
      missing_function the code parses but has no top-level function with the
                       name the question asks for
    """
    code = extract_code(output)
    function_name = question["function_name"]

    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        had_code_block = bool(CODE_BLOCK.search(output))
        failed = _failed_result("syntax_error" if had_code_block else "no_code", str(e))
        failed["agent_code"] = code if had_code_block else output
        return failed

    defined = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if function_name not in defined:
        failed = _failed_result(
            "missing_function", f"no top-level function named {function_name}"
        )
        failed["agent_code"] = code
        return failed

    tests = question["tests"]
    sandbox = run_code_in_sandbox(code, tests, function_name)

    if sandbox["timed_out"]:
        failed = _failed_result("timeout", "exceeded time limit")
        failed.update(agent_code=code, runtime_ms=sandbox["runtime_ms"])
        return failed

    try:
        results = process_sandbox_response(sandbox["stdout"], tests)
    except SandboxOutputError as e:
        failed = _failed_result("crash", f"{e}: {sandbox['stderr'][:500]}")
        failed.update(agent_code=code, runtime_ms=sandbox["runtime_ms"])
        return failed

    passed = sum(r["passed"] for r in results)
    if passed == len(tests):
        failure_type = None
    elif any(r["error"] for r in results):
        failure_type = "runtime_error"
    else:
        failure_type = "wrong_answer"

    return {
        "results": results,
        "test_summary": {
            "total_tests": len(tests),
            "passed": passed,
            "failed": len(tests) - passed,
        },
        "runtime_ms": sandbox["runtime_ms"],
        "agent_code": code,
        "failure_type": failure_type,
        "error": None,
    }


async def run_evaluation(*, question, models, client, prompt_version, run_id, store):
    """
    Ask every model one question, run each answer in the sandbox, score and store it.

    Args:
        question: A question dict (id, title, description, tests).
        models: {model_key: provider_model_id}.
        client: A ModelClient.
        prompt_version: The solver prompt version.
        run_id: The id of the current run.
        store: Where to write records (a ResultsStore).

    Returns:
        {"question_id", "evaluations": {model_key: {...evaluation + score + id}}, "ranking"}
    """
    system_prompt = load_prompt("solver", prompt_version, "system")
    user_prompt = (
        f"Problem:\nTitle: {question['title']}\nDescription: {question['description']}\n name the function {question['function_name']}"
    )
    prompt = f"{system_prompt}\n\n{user_prompt}"

    replies = await client.generate_from_many(list(models.values()), prompt)

    evaluations = {}
    scores = {}
    for key, provider_id in models.items():
        reply = replies[provider_id]
        if reply["success"] and reply["output"]:
            evaluation = evaluate_response(reply["output"], question)
        else:
            evaluation = _failed_result("model_error", reply["error"] or "empty reply")

        evaluation["id"] = str(uuid.uuid4())
        evaluation["score"] = score_problem(evaluation)
        evaluations[key] = evaluation
        scores[key] = evaluation["score"]

        store.insert_raw_eval(
            {
                "id": evaluation["id"],
                "run_id": str(run_id),
                "model_id": key,
                "question_id": question["id"],
                "solver_prompt_version": prompt_version,
                "agent_code": evaluation["agent_code"],
                "results": evaluation["results"],
                "test_summary": evaluation["test_summary"],
                "runtime_ms": evaluation["runtime_ms"],
                "failure_type": evaluation["failure_type"],
            }
        )
        store.insert_problem_score(
            {
                "evaluation_id": evaluation["id"],
                "problem_score": evaluation["score"]["problem_score"],
                "pass_rate": evaluation["score"]["pass_rate"],
                "execution_success": evaluation["score"]["execution_success"],
                "runtime_ms": evaluation["score"]["runtime_ms"],
            }
        )

    return {
        "question_id": question["id"],
        "evaluations": evaluations,
        "ranking": rank_models_per_run(scores),
    }
