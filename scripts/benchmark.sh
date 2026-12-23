#!/usr/bin/env bash
# Benchmark k6: 1, 2, dan 3 replika; 3 kali per skenario. Hasil di results/.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p results
for n in ${REPLICA_SET:-1 2 3}; do
  docker compose up -d --scale backend="$n" --wait
  sleep 5   # beri waktu Nginx memperbarui daftar replika dari DNS
  for t in $(seq 1 "${TRIALS:-3}"); do
    echo "== $n replika, percobaan $t"
    # Kode 99 = threshold tidak tercapai; itu hasil ukur, bukan galat skrip.
    docker compose run --rm -v "$PWD/results:/results" --user "$(id -u):$(id -g)" k6 \
      run --quiet --summary-export "/results/r$n-$t.json" /tests/stress_test.js \
      > "results/r$n-$t.txt" 2>&1 || [ $? -eq 99 ]
  done
done
python3 scripts/summarize.py
