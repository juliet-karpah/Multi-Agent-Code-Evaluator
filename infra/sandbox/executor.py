"""
Runs inside the sandbox container. Reads {"code", "tests", "function_name"} as JSON
on stdin, runs the function on every test input, and prints the results between
SANDBOX_RESULT_START / SANDBOX_RESULT_END markers.
"""
import json
import sys

payload = json.load(sys.stdin)

agent_code = payload["code"]
tests = payload["tests"]
function_name = payload["function_name"]


def emit(results):
    print("SANDBOX_RESULT_START")
    print(json.dumps(results))
    print("SANDBOX_RESULT_END")


namespace = {}
try:
    exec(agent_code, namespace)
    function = namespace[function_name]
except Exception as e:
    # The submission failed to load: every test fails with the same error.
    emit(
        [
            {"index": i, "output": None, "error": f"{type(e).__name__}: {e}"}
            for i, _ in enumerate(tests)
        ]
    )
    sys.exit(0)

results = []
for i, test in enumerate(tests):
    try:
        # "args" is a list of positional arguments; otherwise "input" is one argument.
        if "args" in test:
            output = function(*test["args"])
        else:
            output = function(test["input"])
        results.append({"index": i, "output": repr(output), "error": None})
    except Exception as e:
        results.append({"index": i, "output": None, "error": f"{type(e).__name__}: {e}"})

emit(results)
