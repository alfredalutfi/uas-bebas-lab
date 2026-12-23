#!/usr/bin/env bash
# Uji Data Immunity: hapus paksa SEMUA kontainer backend proyek ini, buat ulang, bandingkan data.
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${BASE_URL:-http://localhost:8080}"; N="${1:-2}"
snapshot() { curl -fsS "$URL/applications?limit=500" | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["data"], indent=1, ensure_ascii=False))'; }
before="$(snapshot)"
echo "Data sebelum : $(grep -c '"id"' <<<"$before" || true) pengajuan"
echo "+ docker rm -f (backend)"
docker compose ps -aq backend | xargs docker rm -f
docker compose up -d --scale backend="$N" --wait
after="$(snapshot)"
echo "Data sesudah : $(grep -c '"id"' <<<"$after" || true) pengajuan"
if [ "$before" = "$after" ]; then echo "LULUS: data identik"; else echo "GAGAL: data berubah"; exit 1; fi
