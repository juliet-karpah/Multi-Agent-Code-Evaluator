import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

TIME_LIMIT = 5  # seconds; covers container start-up plus the tests
EXECUTOR = Path(__file__).with_name("executor.py")


def _result(stdout="", stderr="", runtime_ms=0.0, exit_code=None, timed_out=False):
    crashed = (not timed_out) and exit_code not in (0, None)
    return {
        "stdout": stdout,
        "stderr": stderr,
        "runtime_ms": runtime_ms,
        "exit_code": exit_code,
        "timed_out": int(timed_out),
        "crashed": int(crashed),
        "execution_success": int(not timed_out and exit_code == 0),
    }


def run_code_in_sandbox(agent_code, tests, function_name):
    """
    Run agent code against test cases in an isolated Docker container.

    Args:
        agent_code: String containing the agent's solution.
        tests: List of dicts with "input" (or "args") and "expected" keys.
        function_name: The name of the function to call.

    Returns:
        A dict with stdout, stderr, runtime_ms, exit_code, timed_out, crashed and
        execution_success. A timeout returns a result too (timed_out=1).

    Set SANDBOX_MODE=local to run the executor in a plain subprocess instead of
    Docker. That mode has NO isolation and exists only for tests on machines
    without Docker; never use it on untrusted model output.
    """
    payload_json = json.dumps(
        {"code": agent_code, "tests": tests, "function_name": function_name}
    )

    if os.getenv("SANDBOX_MODE", "docker") == "local":
        return _run_local(payload_json)
    return _run_docker(payload_json)


def _run_local(payload_json):
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-I", str(EXECUTOR)],
            input=payload_json,
            text=True,
            capture_output=True,
            timeout=TIME_LIMIT,
        )
    except subprocess.TimeoutExpired:
        return _result(runtime_ms=(time.perf_counter() - start) * 1000, timed_out=True)
    return _result(
        proc.stdout,
        proc.stderr,
        (time.perf_counter() - start) * 1000,
        proc.returncode,
    )


def _run_docker(payload_json):
    container_name = f"sandbox-{uuid.uuid4()}"
    start = time.perf_counter()
    try:
        proc = subprocess.run(
            [
                "docker", "run",
                "--name", container_name,
                "--rm",
                "--network=none",
                "--memory=256m",
                "--cpus=0.5",
                "--pids-limit=64",
                "--tmpfs", "/tmp",
                "--read-only",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "-i",
                "python-sandbox",
            ],
            input=payload_json,
            text=True,
            capture_output=True,
            timeout=TIME_LIMIT,
        )
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", container_name], capture_output=True)
        return _result(runtime_ms=(time.perf_counter() - start) * 1000, timed_out=True)

    return _result(
        proc.stdout,
        proc.stderr,
        (time.perf_counter() - start) * 1000,
        proc.returncode,
    )
