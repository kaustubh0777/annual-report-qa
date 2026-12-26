RUN = cd backend && PYTHONPATH=.:.. uv run python -m

.PHONY: inspect check
inspect: ## Extract and chunk the reports without uploading anything
	$(RUN) ingestion.cli inspect

check: ## Run every lint, type check and test, side by side
	@$(MAKE) -s -j5 check-lint check-types check-test check-web-lint check-web-types

.PHONY: check-lint check-types check-test check-web-lint check-web-types
check-lint:
	cd backend && uv run ruff check . ../ingestion ../evaluation && uv run ruff format --check . ../ingestion ../evaluation
check-types:
	cd backend && MYPYPATH=.. uv run mypy . ../ingestion
check-test:
	cd backend && uv run pytest -q
check-web-lint:
	cd frontend && npm run -s lint
check-web-types:
	cd frontend && npm run -s typecheck
