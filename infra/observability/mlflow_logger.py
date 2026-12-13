import json
import tempfile
from pathlib import Path


def log_run(run_id, config_version, dataset_name, dataset_version, models,
            scoring_version, metrics, config_snapshot, artifact_dir=None):
    import mlflow  # imported lazily so the rest of the pipeline runs without it
    mlflow.set_experiment("multi-agent-code-evaluator")
    with mlflow.start_run(run_name=str(run_id)):
        mlflow.log_param("config_version", config_version)
        mlflow.log_param("dataset_name", dataset_name)
        mlflow.log_param("dataset_version", dataset_version)
        mlflow.log_param("models", ",".join(models))
        mlflow.log_param("scoring_version", scoring_version)

        for name, value in metrics.items():
            mlflow.log_metric(name, value)

        with tempfile.TemporaryDirectory() as tmpdir:
            config_path = Path(tmpdir) / "config.json"
            config_path.write_text(json.dumps(config_snapshot, indent=2))
            mlflow.log_artifact(str(config_path))

        if artifact_dir:  # results.json, report.md and charts
            mlflow.log_artifacts(str(artifact_dir))
