#!/usr/bin/env python3
"""Look up shortest-path transport rows and item groups without reading whole TSVs.

Each matching row prints on one line: ``file:line  origin -> destination  menu``,
then only the columns that have a value. Output stops after ``--limit`` rows.

Run standalone::

    python3 scripts/transport_lookup.py near 2677 3404 0 [-r 3]
    python3 scripts/transport_lookup.py box 1470 4230 1535 4290 1
    python3 scripts/transport_lookup.py object 17384
    python3 scripts/transport_lookup.py find winelda
    python3 scripts/transport_lookup.py area 2664 9876 0 [--exits]
    python3 scripts/transport_lookup.py item LIGHT_SOURCE   # or an item ID

``--plugin DIR`` reads a plugin checkout or worktree instead of the submodule;
``--file TEXT`` keeps only rows from TSVs whose path contains TEXT; ``--width N``
shortens cell values longer than N characters (default 80, 0 keeps them whole).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PLUGIN = ROOT / "shortest-path"
TRANSPORTS = Path("src/main/resources/transports")
ITEM_VARIATIONS = Path("src/main/resources/item-variations.tsv")
COLLISION_MAP = Path("src/main/resources/collision-map.zip")
MENU = "menuOption menuTarget objectID"
MAX_AREA_TILES = 400_000
POINT_PARTS = 3

Point = tuple[int, int, int]


class Edges(Protocol):
    """The parts of ``collision_zip.CollisionMap`` the area flood uses."""

    def is_blocked(self, x: int, y: int, z: int) -> bool: ...  # noqa: D102
    def n(self, x: int, y: int, z: int) -> bool: ...  # noqa: D102
    def s(self, x: int, y: int, z: int) -> bool: ...  # noqa: D102
    def e(self, x: int, y: int, z: int) -> bool: ...  # noqa: D102
    def w(self, x: int, y: int, z: int) -> bool: ...  # noqa: D102


@dataclass(frozen=True)
class Row:
    """One transport row and where it came from."""

    file: str
    line: int
    fields: dict[str, str]

    @property
    def origin(self) -> Point | None:
        """The row's origin tile, if it has one (teleports have none)."""
        return parse_point(self.fields.get("Origin", ""))

    @property
    def destination(self) -> Point | None:
        """The row's destination tile, if it has one."""
        return parse_point(self.fields.get("Destination", ""))


def parse_point(cell: str) -> Point | None:
    """Return ``(x, y, z)`` for an ``"x y z"`` cell, else None."""
    parts = cell.split()
    if len(parts) != POINT_PARTS:
        return None
    try:
        x, y, z = (int(p) for p in parts)
    except ValueError:
        return None
    return x, y, z


def load_rows(plugin: Path) -> list[Row]:
    """Load every transport row under the plugin's transports directory."""
    root = plugin / TRANSPORTS
    rows: list[Row] = []
    for path in sorted(root.rglob("*.tsv")):
        header: list[str] | None = None
        rel = path.relative_to(plugin).as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("#"):
                if header is None and "Destination" in line:
                    header = line.lstrip("# ").split("\t")
                continue
            if header is None or not line.strip():
                continue
            rows.append(Row(rel, number, dict(zip(header, line.split("\t"), strict=False))))
    return rows


def object_id(row: Row) -> str | None:
    """Return the trailing object or NPC ID of the menu column, if any."""
    parts = row.fields.get(MENU, "").split()
    return parts[-1] if parts and parts[-1].isdigit() else None


def fmt_point(point: Point | None) -> str:
    """Format a tile as ``x y z``, or ``-`` when absent."""
    return " ".join(map(str, point)) if point else "-"


def clip(value: str, width: int) -> str:
    """Shorten a long cell (a list of 25 varbits) to ``width`` characters; 0 keeps it whole."""
    return value if width <= 0 or len(value) <= width else value[: width - 3] + "..."


def format_row(row: Row, width: int = 0) -> str:
    """One compact line: location, ends, menu, then non-empty extra columns."""
    extras = [
        f"{key}={clip(value.strip(), width)}"
        for key, value in row.fields.items()
        if key not in ("Origin", "Destination", MENU) and value.strip()
    ]
    menu = row.fields.get(MENU, "").strip()
    parts = [f"{row.file}:{row.line}", f"{fmt_point(row.origin)} -> {fmt_point(row.destination)}"]
    if menu:
        parts.append(menu)
    return "  ".join(parts + extras)


def within(point: Point | None, x0: int, y0: int, x1: int, y1: int, z: int) -> bool:
    """Whether a tile lies in the inclusive box on plane z."""
    return point is not None and point[2] == z and x0 <= point[0] <= x1 and y0 <= point[1] <= y1


def flood(cmap: Edges, x: int, y: int, z: int) -> set[tuple[int, int]]:
    """Return the walking area containing (x, y), or beside it when that tile is blocked."""
    blocked = cmap.is_blocked
    if not blocked(x, y, z):
        starts = [(x, y)]
    else:
        starts = [
            (x + dx, y + dy)
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            if not blocked(x + dx, y + dy, z)
        ]
    seen = set(starts)
    stack = list(starts)
    while stack and len(seen) < MAX_AREA_TILES:
        cx, cy = stack.pop()
        for ok, nx, ny in (
            (cmap.n(cx, cy, z), cx, cy + 1),
            (cmap.s(cx, cy, z), cx, cy - 1),
            (cmap.e(cx, cy, z), cx + 1, cy),
            (cmap.w(cx, cy, z), cx - 1, cy),
        ):
            if ok and (nx, ny) not in seen:
                seen.add((nx, ny))
                stack.append((nx, ny))
    return seen


def load_items(plugin: Path) -> dict[str, list[int]]:
    """Map item group names to item IDs, from item-variations.tsv."""
    groups: dict[str, list[int]] = {}
    for line in (plugin / ITEM_VARIATIONS).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        groups[cols[0]] = [int(i) for i in cols[1].split(",") if i.strip()] if len(cols) > 1 else []
    return groups


def item_lines(plugin: Path, query: str) -> list[str]:
    """Describe what a group name resolves to, or which groups hold an item ID."""
    groups = load_items(plugin)
    if query.isdigit():
        wanted = int(query)
        found = [name for name, ids in groups.items() if wanted in ids]
        return [f"{query} is in: {', '.join(found)}"] if found else [f"{query} is in no item group"]
    name = query.upper()
    if name in groups:
        ids = groups[name]
        return [f"{name} ({len(ids)} ids): {','.join(map(str, ids))}"]
    close = [n for n in groups if name in n]
    return [f"no group {name}; similar: {', '.join(close)}" if close else f"no group {name}"]


def select(args: argparse.Namespace, rows: list[Row]) -> list[Row]:
    """Return the rows matching the chosen subcommand."""
    if args.command == "near":
        r = args.radius
        return [
            row
            for row in rows
            if any(
                within(p, args.x - r, args.y - r, args.x + r, args.y + r, args.z)
                for p in (row.origin, row.destination)
            )
        ]
    if args.command == "box":
        x0, x1 = sorted((args.x0, args.x1))
        y0, y1 = sorted((args.y0, args.y1))
        return [
            row
            for row in rows
            if any(within(p, x0, y0, x1, y1, args.z) for p in (row.origin, row.destination))
        ]
    if args.command == "object":
        return [row for row in rows if object_id(row) == str(args.id)]
    if args.command == "find":
        text = args.text.lower()
        return [row for row in rows if any(text in v.lower() for v in row.fields.values())]
    if args.command == "area":
        from collision_zip import CollisionMap  # noqa: PLC0415  (only this subcommand needs it)

        cmap = CollisionMap(args.plugin / COLLISION_MAP)
        tiles = flood(cmap, args.x, args.y, args.z)
        print(f"walking area of {len(tiles)} tiles around {args.x} {args.y} {args.z}")

        def inside(row: Row) -> bool:
            p = row.origin if args.exits else row.destination
            return p is not None and p[2] == args.z and (p[0], p[1]) in tiles

        return [row for row in rows if inside(row)]
    raise AssertionError(args.command)


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line interface."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--plugin", type=Path, default=DEFAULT_PLUGIN, help="plugin checkout (default: submodule)"
    )
    parser.add_argument("--file", default="", help="only TSVs whose path contains this text")
    parser.add_argument("--limit", type=int, default=40, help="most rows to print (0: all)")
    parser.add_argument(
        "--width", type=int, default=80, help="longest cell value printed (0: whole)"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    near = sub.add_parser("near", help="rows with an end within --radius tiles of x y z")
    for name in ("x", "y", "z"):
        near.add_argument(name, type=int)
    near.add_argument("-r", "--radius", type=int, default=3)

    box = sub.add_parser("box", help="rows with an end in the inclusive box x0 y0 x1 y1 z")
    for name in ("x0", "y0", "x1", "y1", "z"):
        box.add_argument(name, type=int)

    obj = sub.add_parser("object", help="rows using an object or NPC ID")
    obj.add_argument("id", type=int)

    find = sub.add_parser("find", help="rows with TEXT in any column (case-insensitive)")
    find.add_argument("text")

    area = sub.add_parser("area", help="rows landing in the walking area of x y z")
    for name in ("x", "y", "z"):
        area.add_argument(name, type=int)
    area.add_argument("--exits", action="store_true", help="rows leaving the area instead")

    item = sub.add_parser("item", help="what an item group holds, or which groups hold an item ID")
    item.add_argument("query")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Print the matching rows; exit 1 when nothing matches."""
    args = build_parser().parse_args(argv)
    if args.command == "item":
        lines = item_lines(args.plugin, args.query)
        print("\n".join(lines))
        return 0 if "no group" not in lines[0] and "no item group" not in lines[0] else 1
    rows = [row for row in load_rows(args.plugin) if args.file in row.file]
    matches = select(args, rows)
    shown = matches if args.limit <= 0 else matches[: args.limit]
    for row in shown:
        print(format_row(row, args.width))
    if len(matches) > len(shown):
        print(f"... {len(matches) - len(shown)} more (raise --limit or narrow with --file)")
    if not matches:
        print("no matching rows")
    return 0 if matches else 1


if __name__ == "__main__":
    sys.exit(main())
