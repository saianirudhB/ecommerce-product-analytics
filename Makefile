# Convenience commands. Run `make help` to see them.
# (Make is just a task runner here - each target is a shell shortcut.)

.PHONY: help up down logs psql ingest ingest-nov indexes analytics charts abtest notebook all test clean

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

up: ## Start PostgreSQL in Docker
	docker compose up -d
	@echo "Waiting for the database to be healthy..."
	@until [ "$$(docker inspect -f '{{.State.Health.Status}}' ecom_pg 2>/dev/null)" = "healthy" ]; do sleep 2; done
	@echo "Database ready on localhost:5433"

down: ## Stop containers (data is kept in the Docker volume)
	docker compose down

logs: ## Tail database logs
	docker compose logs -f db

psql: ## Open an interactive SQL shell
	docker compose exec db psql -U analyst -d ecommerce_analytics

ingest: ## Load October 2019 into the database
	python src/ingestion.py --month 2019-Oct

ingest-nov: ## Also load November 2019
	python src/ingestion.py --month 2019-Nov

indexes: ## (Re)build indexes and ANALYZE
	python src/ingestion.py --indexes-only

analytics: ## Rebuild analytics tables + CSV extracts for Power BI
	python src/metrics.py

charts: ## Regenerate the PNG charts in analytics/figures/
	python src/charts.py

abtest: ## Run the simulated A/B test (writes ab_test_results.csv)
	python src/ab_test.py

notebook: ## Re-execute the A/B test notebook in place
	python -m jupyter nbconvert --to notebook --execute --inplace \
		--ExecutePreprocessor.timeout=300 notebooks/01_ab_test_analysis.ipynb

all: analytics abtest charts ## Rebuild every analytical output

test: ## Run data-quality checks
	docker compose exec -T db psql -U analyst -d ecommerce_analytics -f /dev/stdin < sql/01_data_quality.sql

clean: ## DESTROY the database volume (irreversible)
	docker compose down -v
