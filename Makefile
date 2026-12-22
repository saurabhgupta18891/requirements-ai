.PHONY: dev frontend test db-up db-down lint logs-clear

# Backend API — logs to stdout and logs/backend.log
dev:
	mkdir -p logs
	cd backend && PYTHONPATH=src uvicorn src.app:app --host 0.0.0.0 --port 8017 --reload

# Frontend dev server — logs to stdout and logs/frontend.log (tee keeps terminal output too)
frontend:
	mkdir -p logs
	cd frontend && npm run dev 2>&1 | tee ../logs/frontend.log

# Run both in parallel (requires a POSIX shell with job control)
dev-all:
	mkdir -p logs
	$(MAKE) dev & $(MAKE) frontend

test:
	cd backend && PYTHONPATH=src python -m pytest tests/ -q

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

lint:
	cd backend && python -m ruff check src/ tests/

# Wipe log files (keeps the folder)
logs-clear:
	rm -f logs/*.log logs/*.log.*
