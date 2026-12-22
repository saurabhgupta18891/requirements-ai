.PHONY: dev test db-up db-down lint

dev:
	cd backend && PYTHONPATH=src uvicorn src.app:app --host 0.0.0.0 --port 8017 --reload

test:
	cd backend && PYTHONPATH=src python -m pytest tests/ -q

db-up:
	docker compose up -d postgres

db-down:
	docker compose down

lint:
	cd backend && python -m ruff check src/ tests/
