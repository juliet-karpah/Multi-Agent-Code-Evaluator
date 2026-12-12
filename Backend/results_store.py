"""
In-memory record of one run. Everything the report needs lives here, and save()
writes it to results.json so the run can be reloaded later or logged to MLflow.
"""
import json
from pathlib import Path


class ResultsStore:
    def __init__(self):
        self.runs = []
        self.raw_evaluations = []
        self.problem_scores = []
        self.judge_evaluations = []

    def insert_run(self, record):
        self.runs.append(record)

    def insert_raw_eval(self, record):
        self.raw_evaluations.append(record)

    def insert_problem_score(self, record):
        self.problem_scores.append(record)

    def insert_judge_eval(self, record):
        self.judge_evaluations.append(record)

    def get_run_data(self, run_id):
        run_id = str(run_id)
        evaluations = [r for r in self.raw_evaluations if str(r["run_id"]) == run_id]
        ids = {r["id"] for r in evaluations}
        return {
            "evaluations": evaluations,
            "scores": [s for s in self.problem_scores if s["evaluation_id"] in ids],
            "judgments": [r for r in self.judge_evaluations if str(r["run_id"]) == run_id],
        }

    def save(self, run_id, out_dir):
        """Write reports/<run_id>/results.json and return its path."""
        folder = Path(out_dir) / str(run_id)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "results.json"
        path.write_text(json.dumps(self.get_run_data(run_id), indent=2, default=str))
        return path

    @staticmethod
    def load_run_data(path):
        """Read the dict that save() wrote."""
        return json.loads(Path(path).read_text())
