#!/bin/sh
# Start Toolgate locally: API + dashboard on http://127.0.0.1:<port> (default 8787).
# Seeds the demo database on first run (when server/data/toolgate.db is missing).
set -e
cd "$(dirname "$0")"
PORT="${1:-${TOOLGATE_PORT:-8787}}"
DB="${TOOLGATE_DB:-server/data/toolgate.db}"
HOST="${TOOLGATE_HOST:-127.0.0.1}"
# Team mode: TOOLGATE_HOST=0.0.0.0 TOOLGATE_API_TOKEN=<secret> ./start.sh
# (the server refuses a non-loopback host without TOOLGATE_API_TOKEN)

if [ ! -f "$DB" ]; then
  if [ "${TOOLGATE_DEMO:-1}" = "1" ]; then
    echo "Toolgate: seeding demo data -> $DB"
    python3 server/seed.py --db "$DB"
  else
    echo "Toolgate: clean database (no demo events) -> $DB"
  fi
fi

if [ ! -f "web/dist/index.html" ]; then
  echo "Toolgate: building dashboard (needs pnpm)…"
  (cd web && pnpm install --silent && pnpm build)
fi

echo "Toolgate: http://$HOST:$PORT"
exec python3 server/app.py --host "$HOST" --port "$PORT" --db "$DB"
