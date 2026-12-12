CONFIG ?= configs/config_v1.yaml

eval:
	python -m Backend.run --config $(CONFIG)

eval-local:
	python -m Backend.run --config $(CONFIG) --no-mlflow

test:
	python -m pytest tests -q
