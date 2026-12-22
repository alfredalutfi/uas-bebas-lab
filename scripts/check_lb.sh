#!/usr/bin/env bash
# Bukti distribusi beban: hitung X-Handled-By dari sejumlah request.
set -euo pipefail
URL="${BASE_URL:-http://localhost:8080}"; N="${1:-12}"
for _ in $(seq 1 "$N"); do
  curl -fsS -o /dev/null -D - "$URL/health" | tr -d '\r' | awk 'tolower($1)=="x-handled-by:"{print $1, $2}'
done | tee /dev/stderr | sort | uniq -c | sed 's/^/TOTAL /'
