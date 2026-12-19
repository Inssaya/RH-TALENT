#!/bin/sh
# Run the backend tests in a throwaway container: current working copy mounted over the image code,
# real Postgres test database (talentmatch_test) from the running compose stack. No rebuild needed.
# Usage: scripts/test-backend.sh [pytest args]     e.g. scripts/test-backend.sh -q tests/test_flow.py
set -e
cd "$(dirname "$0")/.."
PW=$(grep -E '^POSTGRES_PASSWORD=' .env | cut -d= -f2-)
ROOT=$(pwd -W 2>/dev/null || pwd)
MSYS_NO_PATHCONV=1 docker run --rm --network pfa5_default \
  -e TEST_DATABASE_URL="postgresql+psycopg://talentmatch:${PW}@db:5432/talentmatch_test" \
  -v "$ROOT/backend/app:/srv/app:ro" -v "$ROOT/backend/tests:/srv/tests:ro" \
  --entrypoint sh pfa5-api -c "pip install -q pytest >/dev/null 2>&1 && cd /srv && python -m pytest -p no:cacheprovider $*"
