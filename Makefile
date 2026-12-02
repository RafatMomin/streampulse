.PHONY: up down logs migrate seed test lint simulate loadtest report reset

SCENARIO ?= baseline
VIEWERS ?= 300
DURATION ?= 180

up:
	docker compose up -d --build

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

migrate:
	docker compose exec api alembic upgrade head

seed:
	docker compose exec api python -m scripts.seed

test:
	docker compose exec api pytest -v

lint:
	docker compose exec api ruff check app tests
	docker compose exec api mypy app
	docker compose exec frontend npm run lint

simulate:
	docker compose run --rm --no-deps api python -m simulator.runner --scenario $(SCENARIO) --viewers $(VIEWERS) --duration $(DURATION)

loadtest:
	docker compose run --rm --no-deps api locust -f loadtest/locustfile.py --headless -u 100 -r 20 -t 60s --host http://api:8000

report:
	docker compose run --rm --no-deps api python -m scripts.generate_report

reset:
	docker compose down -v
	docker compose up -d --build
