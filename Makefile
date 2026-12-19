.PHONY: install dev test lint format demo serve eval holdout docker clean

install:
	pip install -e .

dev:
	pip install -e ".[dev]"

test:
	pytest

lint:
	ruff check .
	ruff format --check .

format:
	ruff check . --fix
	ruff format .

demo:
	cirrus demo

serve:
	cirrus ingest evaluation/datasets/acme/manifest.yaml
	cirrus serve

eval:
	cirrus eval --experiment evaluation/experiments/configs/main.yaml

holdout:
	cirrus eval --experiment evaluation/experiments/configs/holdout.yaml

docker:
	docker compose up --build

clean:
	rm -rf data .pytest_cache .ruff_cache evaluation/reports/*/_index
