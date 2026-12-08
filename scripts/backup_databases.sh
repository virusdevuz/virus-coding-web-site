#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
set -a
# shellcheck disable=SC1091
source .env
set +a
OUT="${1:-backups}"
mkdir -p "$OUT"
STAMP="$(date +%Y%m%d-%H%M%S)"
command -v pg_dump >/dev/null || { echo "pg_dump topilmadi"; exit 1; }
pg_dump "$TIDB_DATABASE_URL" --format=custom --no-owner --file="$OUT/virus-main-$STAMP.dump"
pg_dump "$NEON_DATABASE_URL" --format=custom --no-owner --file="$OUT/virus-auth-$STAMP.dump"
echo "Backups: $OUT/virus-main-$STAMP.dump $OUT/virus-auth-$STAMP.dump"
