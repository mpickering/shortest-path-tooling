#!/usr/bin/env python3
"""Writes the canonical corpus's `sailing-aboard` routes: the `sailing-sea` routes reversed, starting aboard at sea.

For each sea-charting spot the `sailing-sea` routes sail to, a route starts there aboard a boat and goes to the
land place that route started from. Each account setup starts aboard the smallest of its boats that could be
there: one whose hull fits on a tile near the spot (the sailing layer's fits bit for its kind) and that has the part
the water needs. A setup with no such boat gets no route there, as its player couldn't be there.

The parts each setup has are the best its Sailing and Construction levels build (CanonicalAccounts, and
AccountPathfinderConfig.PART_LEVELS). A raft takes no part for fetid or crystal-flecked water: it has no room for an
inoculation station and no keel. It can carry the eternal brazier, for icy water.

Routes already tagged `sailing-aboard` are replaced; the rest of the corpus is kept as it is.

Usage:
  aboard_start_routes.py CHARTING_TSV COLLISION_MAP_ZIP [ROUTES_JSON]
"""
import json
import math
import subprocess
import sys
from pathlib import Path

from sea_target_routes import STARTS, charting_places, sea_numbers

TIER = "sailing-aboard"
# Area codes in the sailing layer: 1 open water, then 2 + each SeaArea's ordinal
OPEN, TEMPOR_TANTRUM, FETID, CRYSTALLINE, KELP, NORTHERN = 1, 2, 3, 4, 5, 6
KINDS = ["raft", "skiff", "sloop"]
FITS_SHIFT = 3
# The restricted areas each setup's parts let its boats enter, and those a raft can never take a part for
SETUP_AREAS = {
    "early": {TEMPOR_TANTRUM, FETID},
    "mid": {TEMPOR_TANTRUM, FETID, CRYSTALLINE, KELP},
    "end": {TEMPOR_TANTRUM, FETID, CRYSTALLINE, KELP, NORTHERN},
    "maxed": {TEMPOR_TANTRUM, FETID, CRYSTALLINE, KELP, NORTHERN},
}
NO_RAFT_PART = {FETID, CRYSTALLINE}
# How far from the spot a boat's tile may be, in tiles
REACH = 8


def can_enter(kind, setup, area):
    return area == OPEN or area in SETUP_AREAS[setup] and not (kind == "raft" and area in NO_RAFT_PART)


def start_tile(numbers, kind, setup, spot):
    """The tile nearest spot that a boat of kind can be on and the setup's parts let it into, or None."""
    best = None
    for dx in range(-REACH, REACH + 1):
        for dy in range(-REACH, REACH + 1):
            tile = (spot[0] + dx, spot[1] + dy)
            n = numbers.get(tile, 0)
            if not n & (1 << (FITS_SHIFT + KINDS.index(kind))) or not can_enter(kind, setup, n & 7):
                continue
            d = math.hypot(dx, dy)
            if d <= REACH and (best is None or d < best[0]):
                best = (d, tile)
    return None if best is None else best[1]


def main():
    tsv, zip_path = sys.argv[1], sys.argv[2]
    routes_path = Path(sys.argv[3] if len(sys.argv) > 3 else "corpus/corpus/routes-v1.json")
    commit = subprocess.run(["git", "-C", str(Path(tsv).parent), "rev-parse", "--short=7", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or "unknown"
    numbers = sea_numbers(zip_path)
    routes = [r for r in json.loads(routes_path.read_text()) if TIER not in r.get("tiers", [])]
    spots, written, skipped = 0, 0, {setup: 0 for setup in SETUP_AREAS}
    for line_no, task, text, sea_name, x, y, plane in sorted(charting_places(tsv), key=lambda p: (p[1], p[4], p[5])):
        if plane != 0 or not numbers.get((x, y), 0) & 7:
            continue
        # The land place the sailing-sea route to this spot starts from
        land_name, land = STARTS[spots % len(STARTS)]
        spots += 1
        # Each setup's boat and tile; setups that start alike share a route
        starts = {}
        for setup in SETUP_AREAS:
            for kind in KINDS:
                tile = start_tile(numbers, kind, setup, (x, y))
                if tile is not None:
                    starts.setdefault((kind, tile), []).append(setup)
                    break
            else:
                skipped[setup] += 1
        for (kind, tile), setups in starts.items():
            written += 1
            route = {
                "id": f"sailing-aboard-{written:04d}",
                "name": f"{sea_name} (aboard a {kind}) → {land_name}: from {text} (sea charting)",
                "start": [tile[0], tile[1], 0],
                "target": list(land),
                "startName": f"{sea_name} sea charting task {task}, aboard a {kind}",
                "targetName": land_name,
                "startSource": f"best-path@{commit}:src/main/resources/com/bestpath/data/charting.tsv:{line_no} "
                               f"(sea charting task {task}: {text}), nearest tile a {kind} fits",
                "targetSource": "corpus start, reused as the sailing-sea route's start",
                "allowTransports": True,
                "tiers": [TIER],
                "aboard": kind,
            }
            if len(setups) < len(SETUP_AREAS):
                route["profiles"] = setups
            routes.append(route)
    routes_path.write_text(json.dumps(routes, indent=2, ensure_ascii=False) + "\n")
    print(f"{written} routes from {spots} spots written to {routes_path}; setups with no boat that could be there: "
          + ", ".join(f"{setup} {n}" for setup, n in skipped.items()))


if __name__ == "__main__":
    main()
