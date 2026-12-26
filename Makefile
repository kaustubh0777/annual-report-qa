RUN = cd backend && PYTHONPATH=.:.. uv run python -m

.PHONY: ingest inspect check eval samples dev
ingest: ## Rebuild the whole search index. Safe to re-run
	$(RUN) ingestion.cli ingest

eval: ## Run the evaluation. Resumes where it stopped
	$(RUN) evaluation.run

samples: ## Save fresh answers to the example questions
	$(RUN) evaluation.samples

dev: ## Run the app on this computer at http://localhost:3000
	@$(MAKE) -j2 dev-api dev-web

.PHONY: dev-api dev-web
dev-api:
	cd backend && uv run uvicorn main:app --reload --port 8000
dev-web:
	cd frontend && npm run dev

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
