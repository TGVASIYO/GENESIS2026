up:
	docker compose up -d --build
down:
	docker compose down
logs:
	docker compose logs -f backend
test:
	cd backend && python -m pytest -q
seed:
	docker compose exec backend python -m app.seed
contracts-check:
	cd frontend && npm run check:contract-drift
contracts-generate:
	cd frontend && npm run generate:contracts
contract-test:
	cd backend && python -m pytest tests/contract -q

.PHONY: up down logs test seed contracts-check contracts-generate contract-test
