#!/bin/sh
# Build a client-ready release archive: release/toolgate-<version>.tar.gz (+ .sha256).
# Excludes dev-only artefacts (node_modules, tests caches, local DB, git). Includes web/dist.
set -e
cd "$(dirname "$0")/.."
VERSION="$(cat VERSION 2>/dev/null | tr -d '[:space:]')"
[ -n "$VERSION" ] || VERSION="0.2.0"
NAME="toolgate-$VERSION"
mkdir -p release
rm -f "release/$NAME.tar.gz" "release/$NAME.tar.gz.sha256"
tar -czf "release/$NAME.tar.gz" \
  --exclude 'node_modules' \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.DS_Store' \
  --exclude '.git' \
  --exclude 'server/data' \
  --exclude '.toolgate' \
  --exclude 'release' \
  -C .. "$(basename "$PWD")"
( cd release && shasum -a 256 "$NAME.tar.gz" > "$NAME.tar.gz.sha256" )
echo "release/$NAME.tar.gz"
cat "release/$NAME.tar.gz.sha256"
ls -lh "release/$NAME.tar.gz" | awk '{print $5}'
