#!/usr/bin/env bash
set -euo pipefail

docker compose up -d --no-build --wait db
docker compose run --rm --pull never ingestion python -m unittest -v
docker compose run --rm --pull never ingestion
docker compose run --rm --pull never ingestion python import_candidates.py /data/coverage_followup.json
docker compose run --rm --pull never ingestion python publish_coverage.py /data/approved_amu_coverage.json
docker compose run --rm --pull never ingestion python import_demo.py /data/targeted/baltimore_bridge.json
docker compose run --rm --pull never ingestion python import_demo.py /data/dossiers.json
docker compose up -d --no-build --wait --wait-timeout 180 frontend airflow
docker compose exec -T search python -m unittest -v
docker compose exec -T catalog-api python -m unittest -v
docker compose exec -T airflow /home/airflow/import-env/bin/python /import/targeted.py
curl -fsS "http://127.0.0.1:${FRONTEND_PORT:-8080}/" > /dev/null
curl -fsS "http://127.0.0.1:${FRONTEND_PORT:-8080}/api/events" > /dev/null
curl -fsS "http://127.0.0.1:${FRONTEND_PORT:-8080}/api/search?q=Reko%20Diq" | grep -q 'reko-diq-briefing-2026-12-21'
