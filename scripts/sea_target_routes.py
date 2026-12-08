#!/usr/bin/env python3
"""Writes the canonical corpus's `sailing-sea` routes: one to every sea-charting spot on the sea.

Each sea-charting task's place that the plugin's sailing layer counts as sea (sailing/flags, area code
not 0) becomes a route's target. Starts cycle through a fixed set of land places, so routes reach their
boat by different walks, teleports and charters. Routes already tagged `sailing-sea` are replaced; the
rest of the corpus is kept as it is.

Usage:
  sea_target_routes.py CHARTING_TSV COLLISION_MAP_ZIP [ROUTES_JSON]

CHARTING_TSV is best-path's src/main/resources/com/bestpath/data/charting.tsv.
"""
import json
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

TIER = "sailing-sea"
# Land starts the routes cycle through: varied places, so each reaches a boat its own way
STARTS = [
    ("Lumbridge Swamp", (3230, 3155, 0)),
    ("South Falador Farm", (3038, 3294, 0)),
    ("Castle Wars", (2440, 3092, 0)),
    ("Feldip Hills", (2540, 2920, 0)),
    ("White Wolf Mountain", (2849, 3491, 0)),
    ("Kourend Castle", (1627, 3675, 0)),
    ("Shantay Pass", (3304, 3126, 0)),
    ("Fossil Island", (3740, 3805, 0)),
    ("Civitas illa Fortis Anvil", (1777, 3057, 0)),
    ("Shayzien", (1520, 3592, 0)),
]


def sea_codes(zip_path):
    """Each sea tile's area code from the sailing layer's flags, by (x, y)."""
    return {tile: number & 7 for tile, number in sea_numbers(zip_path).items()}


def sea_numbers(zip_path):
    """Each sea tile's number in the sailing layer's flags (area code, fits and wide bits), by (x, y)."""
    data = zipfile.ZipFile(zip_path).read("sailing/flags")
    count, at = struct.unpack_from(">i", data, 0)[0], 4
    codes = {}
    for _ in range(count):
        rx, ry = struct.unpack_from(">HH", data, at)
        at += 4
        fmt = data[at]
        if fmt == 0:
            number = struct.unpack_from(">i", data, at + 1)[0]
            bits = data[at + 5:at + 5 + 512]
            numbers = [number if bits[i >> 3] & (1 << (i & 7)) else 0 for i in range(4096)]
            at += 1 + 4 + 512
        elif fmt == 1:
            n = data[at + 1]
            palette = struct.unpack_from(f">{n}i", data, at + 2)
            places = data[at + 2 + 4 * n:at + 2 + 4 * n + 4096]
            numbers = [palette[p - 1] if p else 0 for p in places]
            at += 2 + 4 * n + 4096
        else:
            numbers = struct.unpack_from(">4096i", data, at + 1)
            at += 1 + 4 * 4096
        for i, number in enumerate(numbers):
            if number & 7:
                codes[(rx * 64 + (i & 63), ry * 64 + (i >> 6))] = number
    return codes


def charting_places(tsv):
    """(line, task, text, sea, x, y, plane) for each charting task's place."""
    header = None
    for line_no, line in enumerate(Path(tsv).read_text().splitlines(), 1):
        if line.startswith("#") or line.startswith("set\t"):
            continue
        cols = line.split("\t")
        if header is None:
            header = cols
            continue
        row = dict(zip(header, cols))
        for place in row.get("places", "").split():
            x, y, plane = map(int, place.split(","))
            # A task names its sea, or the set of tasks (one per sea) it belongs to
            yield line_no, int(row["task"]), row["text"], row["sea"] or row["set"], x, y, plane


def main():
    tsv, zip_path = sys.argv[1], sys.argv[2]
    routes_path = Path(sys.argv[3] if len(sys.argv) > 3 else "corpus/corpus/routes-v1.json")
    commit = subprocess.run(["git", "-C", str(Path(tsv).parent), "rev-parse", "--short=7", "HEAD"],
                            capture_output=True, text=True).stdout.strip() or "unknown"
    sea = sea_codes(zip_path)
    routes = [r for r in json.loads(routes_path.read_text()) if TIER not in r.get("tiers", [])]
    added = 0
    for line_no, task, text, sea_name, x, y, plane in sorted(charting_places(tsv), key=lambda p: (p[1], p[4], p[5])):
        if plane != 0 or (x, y) not in sea:
            continue
        start_name, start = STARTS[added % len(STARTS)]
        added += 1
        routes.append({
            "id": f"sailing-sea-{added:04d}",
            "name": f"{start_name} → {sea_name}: {text} (sea charting)",
            "start": list(start),
            "target": [x, y, plane],
            "startName": start_name,
            "targetName": f"{sea_name} sea charting task {task}",
            "startSource": "corpus start, reused for sea targets",
            "targetSource": f"best-path@{commit}:src/main/resources/com/bestpath/data/charting.tsv:{line_no} "
                            f"(sea charting task {task}: {text})",
            "allowTransports": True,
            "tiers": [TIER],
        })
    routes_path.write_text(json.dumps(routes, indent=2, ensure_ascii=False) + "\n")
    print(f"{added} sea routes written to {routes_path}")


if __name__ == "__main__":
    main()
