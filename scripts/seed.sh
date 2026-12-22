#!/usr/bin/env bash
# Mengisi beberapa data contoh lewat API.
set -euo pipefail
URL="${BASE_URL:-http://localhost:8080}"
add() {
  curl -sS -X POST "$URL/applications" -H 'Content-Type: application/json' \
    -d "{\"nama\":\"$1\",\"nim\":\"$2\",\"judul_ta\":\"$3\"}"; echo
}
add "Budi Santoso"  "101012300901" "Sistem Monitoring Suhu Server Berbasis IoT"
add "Siti Rahmawati" "101012300902" "Klasifikasi Citra Daun Menggunakan CNN"
add "Andi Pratama"  "101012300903" "Analisis Kinerja Load Balancing pada Kontainer"
