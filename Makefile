.PHONY: install dev infra api worker ingest test lint eval

install:
	python3 -m venv .venv && .venv/bin/pip install -U pip && .venv/bin/pip install -e ".[dev]"

dev:
	.venv/bin/pip install -e ".[dev,infra]"

infra:
	docker compose up -d

api:
	.venv/bin/uvicorn sre.api.app:app --reload --port 8000

worker:
	.venv/bin/python -m sre.events.worker

ingest:
	.venv/bin/python -m sre.rag.ingest

test:
	.venv/bin/pytest -q

lint:
	.venv/bin/ruff check src tests evals

eval:
	.venv/bin/python evals/run_rca_eval.py && .venv/bin/python evals/run_retrieval_eval.py
