#!/usr/bin/env bash
# Replace the local database with one of the sample databases in samples/.
# Usage: scripts/load_sample_db.sh showcase|scale_20k
set -euo pipefail
cd "$(dirname "$0")/.."

NAME="${1:-}"
DUMP="samples/${NAME}.dump"
if [[ -z "$NAME" || ! -f "$DUMP" ]]; then
  echo "Usage: scripts/load_sample_db.sh <name>   (available: $(ls samples/*.dump | xargs -n1 basename | sed 's/.dump//' | tr '\n' ' '))"
  exit 1
fi

RESTORE_FLAGS="--clean --if-exists --no-owner --no-privileges"
if docker compose ps --status running postgres 2>/dev/null | grep -q postgres; then
  echo "Restoring $DUMP into the docker postgres service..."
  docker compose exec -T postgres pg_restore $RESTORE_FLAGS -U fmc -d fmc < "$DUMP"
  docker compose exec -T web python manage.py migrate --noinput
  docker compose exec -T web python manage.py shell -c "from django.core.cache import cache; cache.clear()"
else
  DATABASE_URL="${DATABASE_URL:-$(grep -E '^DATABASE_URL=' .env 2>/dev/null | cut -d= -f2- || true)}"
  DATABASE_URL="${DATABASE_URL:-postgres://fmc:fmc@localhost:5432/fmc}"
  echo "Restoring $DUMP into $DATABASE_URL ..."
  pg_restore $RESTORE_FLAGS -d "$DATABASE_URL" "$DUMP"
  PYTHON="${PYTHON:-python}"
  "$PYTHON" manage.py migrate --noinput
  "$PYTHON" manage.py shell -c "from django.core.cache import cache; cache.clear()"
fi
echo "Done. See docs/SAMPLE_DATA.md for the logins and what to look at."
