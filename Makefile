UV ?= uv
PYTHON_VERSION ?= 3.12
UV_RUN = $(UV) run --python $(PYTHON_VERSION) --with pyyaml --with pytest --with tiktoken
ARGS ?=

.DEFAULT_GOAL := help
.PHONY: help test eval charts audit eval-live

help: ## Show available benchmark targets
	@printf "Available targets:\n"
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-12s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

test: ## Run full pytest suite
	$(UV_RUN) pytest -q

eval: ## Run one-click deterministic offline evaluation
	$(UV_RUN) pytest -q
	$(UV_RUN) python -m src.compressors.structural data/public --check
	@if [ -f src/compressors/caveman.py ]; then \
		echo "--> running caveman compressor check"; \
		$(UV_RUN) python -m src.compressors.caveman data/public --check; \
	fi
	@if [ -f tools/offline_eval.py ]; then \
		echo "--> running offline evaluation"; \
		$(UV_RUN) python tools/offline_eval.py; \
	fi
	$(UV) run --python $(PYTHON_VERSION) python tools/check-paper-figures.py
	$(UV) run --python $(PYTHON_VERSION) python tools/check-paper-anchors.py

charts: ## Regenerate paper figures and Pareto chart, then validate SVGs
	$(UV) run --python $(PYTHON_VERSION) python tools/paper-figures.py
	$(UV) run --python $(PYTHON_VERSION) --with pyyaml --with tiktoken python tools/headline-pareto.py
	$(UV) run --python $(PYTHON_VERSION) python tools/check-paper-figures.py

audit: ## Run OSS hygiene audit and generic pre-release scan
	$(UV) run --python $(PYTHON_VERSION) python tools/audit_oss.py --allowlist-only
	scripts/pre-release-scan.sh --generic-only

eval-live: ## Run live API benchmark via scripts/run-benchmark.sh (requires .env + credentials; pass ARGS="...")
	@if [ ! -f .env ] && [ -z "$$BENCH_PRIMARY_BASE_URL" ] && [ -z "$$OPENAI_API_KEY" ]; then \
		echo "[eval-live] Missing .env and API credentials. Copy .env.sample to .env, set endpoints/credentials, and sign in before running live evaluation (never falls back to mock)." >&2; \
		exit 2; \
	fi
	scripts/run-benchmark.sh $(ARGS)
