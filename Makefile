.PHONY: up down build logs clean init-db seed shell backend-test frontend-dev

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

clean:
	docker compose down -v
	rm -rf pgdata neo4jdata redisdata

init-db:
	docker compose exec backend python scripts/init_db.py

seed:
	docker compose exec backend python scripts/seed_data.py

shell:
	docker compose exec backend bash

backend-test:
	docker compose exec backend pytest -v

frontend-dev:
	cd frontend && npm run dev
