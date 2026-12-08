#!/usr/bin/env python3
"""Compares benchmark runs of a sailing tier (see the README's sailing benchmarks).

Usage: sea_report.py COLLISION_MAP_ZIP TAG=REPORT.json [TAG=REPORT.json ...]

For each run: routes reached, total cost against the best any run found for each route, routes more than 5
ticks worse than that, via routes (whose path leaves the sea and comes back: it docks and boards again on
the way), and route times.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sea_target_routes import sea_codes  # noqa: E402


def load(path):
    runs = {}
    for r in json.load(open(path))["runs"]:
        details = {d.split(": ", 1)[0]: d.split(": ", 1)[1] for d in r["details"] if ": " in d}
        cost = details.get("Cost", "")
        runs[r["name"]] = dict(reached=r["reached"], cost=int(cost) if cost.isdigit() else None,
                               ms=r["stats"]["elapsedNanos"] / 1e6, path=[(s["x"], s["y"], s["plane"]) for s in r["path"]])
    return runs


def sea_stretches(path, sea):
    stretches, at_sea = 0, False
    for x, y, plane in path:
        now = plane == 0 and (x, y) in sea
        if now and not at_sea:
            stretches += 1
        at_sea = now
    return stretches


def pct(values, q):
    values = sorted(values)
    return values[min(len(values) - 1, int(q * len(values)))] if values else 0


def main():
    sea = sea_codes(sys.argv[1])
    runs = {}
    for arg in sys.argv[2:]:
        tag, path = arg.split("=", 1)
        runs[tag] = load(path)
    names = sorted(set.intersection(*(set(r) for r in runs.values())))
    best = {n: min((r[n]["cost"] for r in runs.values() if r[n]["reached"] and r[n]["cost"] is not None), default=None)
            for n in names}
    common = [n for n in names if all(r[n]["reached"] and r[n]["cost"] is not None for r in runs.values())]
    print(f"{len(names)} runs; {len(common)} reached by every version; costs below are over those")
    print(f"{'version':<14}{'reached':>8}{'total':>9}{'vs best':>9}{'>5 worse':>9}{'via':>6}"
          f"{'p50':>8}{'p95':>8}{'p99':>8}{'max':>8}")
    worst = {}
    for tag, r in runs.items():
        reached = sum(r[n]["reached"] for n in names)
        total = sum(r[n]["cost"] for n in common)
        best_total = sum(best[n] for n in common)
        gaps = sorted(((r[n]["cost"] - best[n], n) for n in common), reverse=True)
        via = [n for n in names if r[n]["reached"] and sea_stretches(r[n]["path"], sea) > 1]
        ms = [r[n]["ms"] for n in names]
        print(f"{tag:<14}{reached:>8}{total:>9}{(total - best_total) / best_total:>+9.1%}"
              f"{sum(1 for g, _ in gaps if g > 5):>9}{len(via):>6}"
              f"{pct(ms, .5):>8.0f}{pct(ms, .95):>8.0f}{pct(ms, .99):>8.0f}{max(ms):>8.0f}")
        worst[tag] = (gaps[:6], via[:6])
    for tag, (gaps, via) in worst.items():
        print(f"\n{tag}: worst against best known")
        for gap, n in gaps:
            if gap > 0:
                print(f"  +{gap:<4} {n} ({runs[tag][n]['cost']} vs {best[n]})")
        if via:
            print(f"  via routes, e.g.: {', '.join(via)}")


if __name__ == "__main__":
    main()
