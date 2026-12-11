.PHONY: setup dev test suite build demo

export PATH := $(HOME)/.local/bin:$(PATH)

setup:
	uv sync --extra dev
	cd web && npm ci

dev:
	CITO_OFFLINE=$${CITO_OFFLINE:-0} uv run cito serve --host 127.0.0.1 --port 8000

test:
	CITO_OFFLINE=1 uv run ruff check cito tests
	CITO_OFFLINE=1 uv run mypy
	CITO_OFFLINE=1 uv run pytest

suite:
	CITO_OFFLINE=1 uv run cito suite run --offline

build:
	cd web && npm ci && npm run build

demo:
	CITO_OFFLINE=1 uv run cito rebuild
	CITO_OFFLINE=1 uv run cito serve --host 127.0.0.1 --port 8000
