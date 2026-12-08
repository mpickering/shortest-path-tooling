#!/usr/bin/env python3
"""Writes the canonical corpus's `sailing-sea-to-sea` routes: from one sea-charting spot, aboard, to another.

Pairs are drawn from the sea-charting spots the `sailing-sea` routes sail to, a third each with the spots under
200 tiles apart, 200 to 600, and 600 or more, so routes range from a short sail to docking, travelling on land and
boarding another boat. The draw is seeded, so the same corpus gives the same pairs. Each account setup starts aboard
the smallest of its boats that could be at the first spot, as the `sailing-aboard` routes do; a setup with none gets
no route.

Routes already tagged `sailing-sea-to-sea` are replaced; the rest of the corpus is kept as it is.

Usage:
  sea_to_sea_routes.py CHARTING_TSV COLLISION_MAP_ZIP [ROUTES_JSON]
"""
import json
import math
import random
import subprocess
import sys
from pathlib import Path

from aboard_start_routes import KINDS, SETUP_AREAS, start_tile
from sea_target_routes import charting_places, sea_numbers

TIER = "sailing-sea-to-sea"
PAIRS = 500
SEED = 20261208
# Distance bands, in tiles, each a third of the pairs
BANDS = [(10, 200), (200, 600), (600, 10 ** 9)]


def main():
    tsv, zip_path = sys.argv[1], sys.argv[2]
    routes_path = Path(sys.argv[3] if len(sys.argv) > 3 else "corpus/corpus/routes-v1.json")
    commit = subprocess.run(["git", "-C", str(Path(tsv).parent), "rev-parse", "--short=7", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or "unknown"
    numbers = sea_numbers(zip_path)
    spots = [p for p in sorted(charting_places(tsv), key=lambda p: (p[1], p[4], p[5]))
             if p[6] == 0 and numbers.get((p[4], p[5]), 0) & 7]
    rng = random.Random(SEED)
    pairs = []
    for band, (low, high) in enumerate(BANDS):
        candidates = [(a, b) for a in range(len(spots)) for b in range(len(spots))
                      if a != b and low <= math.hypot(spots[a][4] - spots[b][4], spots[a][5] - spots[b][5]) < high]
        want = PAIRS // len(BANDS) + (1 if band < PAIRS % len(BANDS) else 0)
        pairs += rng.sample(candidates, want)
    routes = [r for r in json.loads(routes_path.read_text()) if TIER not in r.get("tiers", [])]
    written, skipped = 0, {setup: 0 for setup in SETUP_AREAS}
    for a, b in pairs:
        _, task_a, text_a, sea_a, xa, ya, _ = spots[a]
        line_b, task_b, text_b, sea_b, xb, yb, _ = spots[b]
        starts = {}
        for setup in SETUP_AREAS:
            for kind in KINDS:
                tile = start_tile(numbers, kind, setup, (xa, ya))
                if tile is not None:
                    starts.setdefault((kind, tile), []).append(setup)
                    break
            else:
                skipped[setup] += 1
        for (kind, tile), setups in starts.items():
            written += 1
            route = {
                "id": f"sailing-sea-to-sea-{written:04d}",
                "name": f"{sea_a} (aboard a {kind}) → {sea_b}: {text_b} (sea charting)",
                "start": [tile[0], tile[1], 0],
                "target": [xb, yb, 0],
                "startName": f"{sea_a} sea charting task {task_a}, aboard a {kind}",
                "targetName": f"{sea_b} sea charting task {task_b}",
                "startSource": f"sea charting task {task_a} ({text_a}), nearest tile a {kind} fits",
                "targetSource": f"best-path@{commit}:src/main/resources/com/bestpath/data/charting.tsv:{line_b} "
                                f"(sea charting task {task_b}: {text_b})",
                "allowTransports": True,
                "tiers": [TIER],
                "aboard": kind,
            }
            if len(setups) < len(SETUP_AREAS):
                route["profiles"] = setups
            routes.append(route)
    routes_path.write_text(json.dumps(routes, indent=2, ensure_ascii=False) + "\n")
    print(f"{written} routes from {len(pairs)} pairs written to {routes_path}; setups with no boat that could be at "
          "the start: " + ", ".join(f"{setup} {n}" for setup, n in skipped.items()))


if __name__ == "__main__":
    main()
