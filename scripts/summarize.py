"""Median tiap metrik dari results/r<replika>-<percobaan>.json, dicetak sebagai tabel Markdown."""
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import median

runs = defaultdict(list)
for path in Path(__file__).parent.parent.glob("results/r*-*.json"):
    metrics = json.loads(path.read_text())["metrics"]
    duration = metrics["http_req_duration"]
    runs[int(re.match(r"r(\d+)-", path.name)[1])].append((
        metrics["http_reqs"]["rate"], duration["avg"], duration["med"], duration["p(95)"],
        metrics["http_req_failed"]["value"] * 100))

print("| Replika | Percobaan | RPS | Rata-rata (ms) | Median (ms) | p(95) (ms) | Error (%) |")
print("| --- | --- | --- | --- | --- | --- | --- |")
for replicas, rows in sorted(runs.items()):
    print(f"| {replicas} | {len(rows)} | " + " | ".join(f"{median(c):.2f}" for c in zip(*rows)) + " |")
