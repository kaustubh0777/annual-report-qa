RUN = cd backend && PYTHONPATH=.:.. uv run python -m

.PHONY: ingest inspect check eval
ingest: ## Rebuild the whole search index. Safe to re-run
	$(RUN) ingestion.cli ingest

eval: ## Run the evaluation. Resumes where it stopped
	$(RUN) evaluation.run

inspect: ## Extract and chunk the reports without uploading anything
	$(RUN) ingestion.cli inspect

check: ## Run every lint, type check and test, side by side
	@$(MAKE) -s -j6 check-lint check-types check-test check-web-lint check-web-types check-web-test

.PHONY: check-lint check-types check-test check-web-lint check-web-types
check-lint:
	cd backend && uv run ruff check . ../ingestion ../evaluation && uv run ruff format --check . ../ingestion ../evaluation
check-types:
	cd backend && MYPYPATH=.. uv run mypy . ../ingestion ../evaluation
check-test:
	cd backend && uv run pytest -q
check-web-lint:
	cd frontend && npm run -s lint
check-web-types:
	cd frontend && npm run -s typecheck
check-web-test:
	cd frontend && npm test --silent
