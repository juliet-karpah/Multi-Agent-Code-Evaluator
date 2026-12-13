export MLFLOW_TRACKING_URI ?= http://localhost:5001
CONFIG ?= configs/config_v1.yaml

eval:
	python -m Backend.run --config $(CONFIG)

eval-local:
	python -m Backend.run --config $(CONFIG) --no-mlflow

test:
	python -m pytest tests -q
