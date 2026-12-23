.PHONY: dev frontend test db-up db-down db-init db-setup db-check seed-corpus lint logs-clear docker-build docker-run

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

# Re-apply backend/init-db.sql to a running database (idempotent: CREATE ... IF NOT EXISTS)
db-init:
	docker compose exec -T postgres psql -U postgres -d requirements_ai < backend/init-db.sql

# Create / verify every table the API needs (extension, app tables, LangGraph checkpoints). Idempotent.
# Works against any database named by the DB_* environment variables, e.g. a hosted one.
db-setup:
	cd backend && PYTHONPATH=src python scripts/setup_db.py

db-check:
	cd backend && PYTHONPATH=src python scripts/setup_db.py --check

# Production image of the API (what Railway builds). See docs/DEPLOYMENT.md.
docker-build:
	docker build -t requirements-ai-api backend

docker-run:
	docker run --rm -p 8017:8017 -e DB_HOST=host.docker.internal -e DB_PASSWORD=postgres requirements-ai-api

# Embed backend/seed/corpus.json into requirement_embeddings (needs DB + embeddings API key)
seed-corpus:
	cd backend && PYTHONPATH=src python scripts/seed_corpus.py

lint:
	cd backend && python -m ruff check src/ tests/

# Wipe log files (keeps the folder)
logs-clear:
	rm -f logs/*.log logs/*.log.*
