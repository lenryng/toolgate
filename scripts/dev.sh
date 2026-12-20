#!/bin/sh
# Local dev helper: seed the DB, then run the API server in the foreground.
set -e
cd "$(dirname "$0")/.."
PORT="${1:-8787}"
DB="${TOOLGATE_DB:-server/data/toolgate.db}"
python3 server/seed.py --db "$DB" ${2:+--reset}
exec python3 server/app.py --port "$PORT" --db "$DB"
