PY ?= python3

.PHONY: setup models ingest build dev start test test-live test-model e2e verify-memory verify clean

setup:
	$(PY) -m pip install --no-build-isolation --no-deps -e backend
	cd frontend && npm install --no-audit --no-fund
	cd e2e && PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm install --no-audit --no-fund

models:
	$(PY) -m graphrag_kl models-prefetch

ingest:
	$(PY) -m graphrag_kl ingest

build:
	cd frontend && npm run build

dev:
	chmod +x scripts/dev.sh && ./scripts/dev.sh

start: build
	$(PY) -m graphrag_kl serve --frontend

test:
	cd backend && $(PY) -m pytest -m "not live and not model"
	cd frontend && npm test

test-live:
	cd backend && $(PY) -m pytest -m live

test-model:
	cd backend && $(PY) -m pytest -m model

e2e: build
	cd e2e && npx playwright test

verify-memory: build
	$(PY) scripts/verify_memory.py

verify: test test-live test-model e2e verify-memory

clean:
	rm -rf frontend/dist backend/.pytest_cache e2e/test-results e2e/playwright-report
