#!/bin/sh
# End-to-end check. Expects a server running on $TOOLGATE_SERVER (default http://127.0.0.1:8787).
set -e
cd "$(dirname "$0")/.."
echo "== core tests =="
PYTHONPATH=core python3 -m unittest discover -s core/tests
echo "== server tests =="
PYTHONPATH=core:server python3 -m unittest discover -s server/tests
echo "== policy validate =="
./toolgate policy validate --file server/seed_policy.yaml
echo "== seed + demo =="
python3 server/seed.py
python3 demo/run_demo.py
