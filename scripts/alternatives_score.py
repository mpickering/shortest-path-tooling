#!/usr/bin/env python3
"""Score an ``alternativesReport`` file, or compare it with an earlier one.

``./gradlew alternativesReport`` writes one JSON line per scenario after a header line.  The
scores, over the trips that were reached:

* choice: trips offered at least one alternative (higher is better, if the next four stay low);
* missed: trips with fewer alternatives than the feature shows, though a separate search found
  another good way that none of the offered routes takes;
* beaten: trips whose quickest alternative is slower than another way that search found;
* pointless: alternatives slower than a route using no journeys but their own;
* same name: alternatives that read the same in the list as another route of the trip.

A good way is one within the budget (``--budget-percent`` and ``--budget-ticks``), which is kept
here, not read from the plugin, so changing the plugin's budget does not move the target.

Exit status: 0; 1 when the separate search disagrees with a fastest route, so the scores cannot
be trusted; 2 when the input is unusable.
"""

import argparse
import collections
import json
import statistics
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

type Row = dict[str, Any]

SHOWN = 2  # the alternatives the plugin offers at most
FLAWS = ("missed", "beaten", "pointless", "same name")


class InputError(Exception):
    """A report that cannot be scored."""


def load(path: Path) -> tuple[Row, dict[str, Row]]:
    """Return the header and the reached and unreached rows by scenario name."""
    try:
        lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        header = lines[0]["header"]
        rows = {row["scenario"]: row for row in lines[1:]}
    except (OSError, ValueError, LookupError, TypeError) as error:
        message = f"{path}: not an alternativesReport file ({error!r})"
        raise InputError(message) from error
    if not rows:
        message = f"{path}: no scenarios"
        raise InputError(message)
    return header, rows


def name(route: Row) -> str:
    """Return the route as the plugin's list would describe it."""
    labels: list[str] = [journey["label"] for journey in route["journeys"]]
    return ", then ".join(labels) if labels else "Walk"


def flaws(row: Row, limit: Callable[[int], int]) -> collections.Counter[str]:
    """Count what is wrong with the alternatives of one reached trip."""
    fastest, *offered = row["routes"]
    good = [way for way in row.get("otherWays", []) if way["cost"] <= limit(fastest["cost"])]
    found: collections.Counter[str] = collections.Counter()
    found["missed"] = int(len(offered) < SHOWN and any(way["unoffered"] for way in good))
    best = min((route["cost"] for route in offered), default=None)
    found["beaten"] = int(
        best is not None and any(way["differs"] and way["cost"] < best for way in good)
    )
    found["pointless"] = sum(
        route.get("ownBest", route["cost"]) < route["cost"] for route in offered
    )
    found["same name"] = len(row["routes"]) - len({name(route) for route in row["routes"]})
    return found


def share(part: int, whole: int) -> str:
    """Return ``part`` with its percentage of ``whole``."""
    return f"{part} ({100 * part / whole:.1f}%)" if whole else "0"


def summary(rows: Sequence[Row], limit: Callable[[int], int]) -> dict[str, str]:
    """Return the scores of the reached trips among ``rows``, ready to print."""
    reached = [row for row in rows if row["reached"]]
    offered = [route for row in reached for route in row["routes"][1:]]
    total: collections.Counter[str] = collections.Counter()
    for row in reached:
        total.update(flaws(row, limit))
    extra = [
        route["cost"] - row["routes"][0]["cost"] for row in reached for route in row["routes"][1:]
    ]
    shared = [100 * route["sharedTiles"] / route["tiles"] for route in offered]
    times = sorted(row["alternativesMs"] for row in reached)
    return {
        "trips": str(len(reached)),
        "choice": share(sum(len(row["routes"]) > 1 for row in reached), len(reached)),
        "alternatives": str(len(offered)),
        "missed": share(total["missed"], len(reached)),
        "beaten": share(total["beaten"], len(reached)),
        "pointless": share(total["pointless"], len(offered)),
        "same name": share(total["same name"], len(offered)),
        "extra ticks (median)": f"{statistics.median(extra):g}" if extra else "-",
        "tiles shared (median)": f"{statistics.median(shared):.0f}%" if shared else "-",
        "ms (median / p90 / max)": " / ".join(
            f"{value:.0f}"
            for value in (times[len(times) // 2], times[len(times) * 9 // 10], times[-1])
        )
        if times
        else "-",
    }


def table(columns: dict[str, dict[str, str]]) -> str:
    """Lay ``columns`` of scores side by side, a line per score."""
    lines = [["", *columns]]
    lines += [
        [key, *(column[key] for column in columns.values())] for key in next(iter(columns.values()))
    ]
    widths = [max(len(line[i]) for line in lines) for i in range(len(lines[0]))]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths, strict=True)).rstrip()
        for line in lines
    )


def describe(row: Row) -> str:
    """Return a trip, its routes and the other ways it has that were not offered, for reading."""
    lines = [f"{row['scenario']}: {row['description']}"]
    lines += [f"  {route['cost']:>5}  {name(route)}" for route in row["routes"]]
    offered = {(route["cost"], name(route)) for route in row["routes"]}
    others = {(way["cost"], name(way)) for way in row.get("otherWays", []) if way["differs"]}
    lines += [f"  {cost:>5}  not offered: {label}" for cost, label in sorted(others - offered)]
    return "\n".join(lines)


def changed(before: Row, after: Row) -> bool:
    """Whether a trip's offered routes differ."""

    def offered(row: Row) -> list[tuple[int, str]]:
        return [(route["cost"], name(route)) for route in row.get("routes", [])]

    return offered(before) != offered(after)


def parse(argv: Sequence[str] | None) -> argparse.Namespace:
    """Parse the command line."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("report", type=Path)
    parser.add_argument(
        "--before", type=Path, help="an earlier report of the same trips to compare with"
    )
    parser.add_argument(
        "--by", choices=("category", "profile"), help="also score each group on its own"
    )
    parser.add_argument(
        "--list", choices=(*FLAWS, "changed"), help="print the trips with this flaw"
    )
    parser.add_argument("--limit", type=int, default=20, help="how many trips --list prints")
    parser.add_argument("--budget-percent", type=int, default=25)
    parser.add_argument("--budget-ticks", type=int, default=20)
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    """Print the scores and return the exit status."""

    def limit(cost: int) -> int:
        ticks = int(args.budget_ticks)
        percent = int(args.budget_percent)
        return cost + max(ticks, cost * percent // 100)

    header, rows = load(args.report)
    before = load(args.before)[1] if args.before else None
    if before is not None and before.keys() != rows.keys():
        message = "the two reports are of different trips"
        raise InputError(message)
    if args.list == "changed" and before is None:
        message = "--list changed needs --before"
        raise InputError(message)

    print(", ".join(f"{key} {value}" for key, value in header.items()))
    columns = {"before": summary(list(before.values()), limit)} if before is not None else {}
    print(table(columns | {"now": summary(list(rows.values()), limit)}))
    if args.by:
        groups: dict[str, list[Row]] = collections.defaultdict(list)
        for row in rows.values():
            groups[row[args.by]].append(row)
        print("\n" + table({key: summary(group, limit) for key, group in sorted(groups.items())}))
    if before is not None:
        print(
            f"\n{sum(changed(before[key], rows[key]) for key in rows)} trips offer different routes"
        )
    if args.list:
        listed = [
            row
            for key, row in rows.items()
            if (
                changed(before[key], row)
                if args.list == "changed" and before is not None
                else row["reached"] and flaws(row, limit)[args.list]
            )
        ]
        print(f"\n{len(listed)} trips: {args.list}")
        print(
            "\n".join(
                describe(row) if row["reached"] else row["scenario"] for row in listed[: args.limit]
            )
        )

    wrong = [
        key
        for key, row in rows.items()
        if "oracleFastest" in row and row["oracleFastest"] != row["routes"][0]["cost"]
    ]
    if wrong:
        print(
            f"\nThe separate search disagrees on {len(wrong)} fastest routes, e.g. {wrong[0]}",
            file=sys.stderr,
        )
    return int(bool(wrong))


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line tool."""
    try:
        return run(parse(argv))
    except InputError as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
