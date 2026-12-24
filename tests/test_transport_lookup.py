"""Tests for ``scripts/transport_lookup.py``.

The script is imported by name because pytest puts ``scripts/`` on the import path.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import transport_lookup as tl

if TYPE_CHECKING:
    from pathlib import Path

    import pytest

TRANSPORTS = (
    "# Origin\tDestination\tmenuOption menuTarget objectID\tSkills\tItems\tQuests\tDuration\n"
    "2677 3404 0\t2677 9804 0\tClimb-down Ladder 17384\t\t\t\t2\n"
    "\t\t\t\t\t\t\n"
    "# Temple of Ikov stairs\t\t\t\t\t\t\n"
    "2649 9808 0\t2641 9764 0\tClimb-down Stairs 98\t\tLIGHT_SOURCE=1\t\t1\n"
    "2657 9875 0\t2664 9876 0\tTalk-to Winelda 3447\t\t\tTemple of Ikov\t9\n"
)
SPELLS = "#Destination\tItems\tDuration\tDisplay info\n3221 3218 0\t\t4\tLumbridge Teleport\n"
ITEMS = "#name\tids\tstaves\toffhands\nLIGHT_SOURCE\t32,33,4550\t\t\nROPE\t954\n"


def make_plugin(tmp_path: Path) -> Path:
    """Build a minimal plugin checkout with two transport TSVs and an item table."""
    transports = tmp_path / "src/main/resources/transports"
    transports.mkdir(parents=True)
    (transports / "transports.tsv").write_text(TRANSPORTS, encoding="utf-8")
    (transports / "teleportation_spells.tsv").write_text(SPELLS, encoding="utf-8")
    (tmp_path / "src/main/resources/item-variations.tsv").write_text(ITEMS, encoding="utf-8")
    return tmp_path


def run(capsys: pytest.CaptureFixture[str], plugin: Path, *args: str) -> tuple[int, list[str]]:
    """Run the CLI and return its exit code and output lines."""
    code = tl.main(["--plugin", str(plugin), *args])
    return code, capsys.readouterr().out.splitlines()


def test_rows_keep_their_file_line_and_skip_blank_and_comment_lines(tmp_path: Path) -> None:
    """Every row knows where it came from; blank and comment lines are not rows."""
    rows = tl.load_rows(make_plugin(tmp_path))
    where = [(r.file.rsplit("/", 1)[-1], r.line) for r in rows]
    assert where == [
        ("teleportation_spells.tsv", 2),
        ("transports.tsv", 2),
        ("transports.tsv", 5),
        ("transports.tsv", 6),
    ]
    assert rows[0].origin is None
    assert rows[0].destination == (3221, 3218, 0)


def test_near_matches_either_end_on_the_same_plane(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A row is near a tile when its origin or destination is within the radius."""
    plugin = make_plugin(tmp_path)
    code, out = run(capsys, plugin, "near", "2641", "9762", "0", "-r", "2")
    assert code == 0
    expected = (
        "src/main/resources/transports/transports.tsv:5  2649 9808 0 -> 2641 9764 0  "
        "Climb-down Stairs 98  Items=LIGHT_SOURCE=1  Duration=1"
    )
    assert out == [expected]
    code, out = run(capsys, plugin, "near", "2641", "9762", "1", "-r", "2")
    assert code == 1
    assert out == ["no matching rows"]


def test_object_find_and_box(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Rows can be found by object ID, by text in any column, and by a box."""
    plugin = make_plugin(tmp_path)
    assert run(capsys, plugin, "object", "17384")[1][0].endswith(
        "Climb-down Ladder 17384  Duration=2"
    )
    assert "Quests=Temple of Ikov" in run(capsys, plugin, "find", "WINELDA")[1][0]
    _, out = run(capsys, plugin, "box", "2660", "9880", "2640", "9760", "0")
    assert len(out) == 2


def test_limit_and_width_keep_output_short(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rows past the limit are counted, not printed, and long cells are shortened."""
    plugin = make_plugin(tmp_path)
    _, out = run(capsys, plugin, "--limit", "1", "--file", "transports.tsv", "find", "climb")
    assert out[1] == "... 1 more (raise --limit or narrow with --file)"
    _, out = run(capsys, plugin, "--width", "8", "object", "98")
    assert "Items=LIGHT..." in out[0]


def test_item_groups_resolve_both_ways(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A group name lists its IDs; an ID lists the groups that hold it."""
    plugin = make_plugin(tmp_path)
    assert run(capsys, plugin, "item", "light_source") == (0, ["LIGHT_SOURCE (3 ids): 32,33,4550"])
    assert run(capsys, plugin, "item", "4550") == (0, ["4550 is in: LIGHT_SOURCE"])
    assert run(capsys, plugin, "item", "LIGHT") == (1, ["no group LIGHT; similar: LIGHT_SOURCE"])
    assert run(capsys, plugin, "item", "1") == (1, ["1 is in no item group"])


class OpenRoom:
    """A fake collision map: a walkable 3x2 room at x 10-12, y 20-21, walls all round."""

    def _inside(self, x: int, y: int) -> bool:
        return 10 <= x <= 12 and 20 <= y <= 21

    def is_blocked(self, x: int, y: int, z: int) -> bool:
        return z != 0 or not self._inside(x, y)

    def n(self, x: int, y: int, z: int) -> bool:  # noqa: ARG002
        return self._inside(x, y) and self._inside(x, y + 1)

    def s(self, x: int, y: int, z: int) -> bool:  # noqa: ARG002
        return self._inside(x, y) and self._inside(x, y - 1)

    def e(self, x: int, y: int, z: int) -> bool:  # noqa: ARG002
        return self._inside(x, y) and self._inside(x + 1, y)

    def w(self, x: int, y: int, z: int) -> bool:  # noqa: ARG002
        return self._inside(x, y) and self._inside(x - 1, y)


def test_flood_fills_the_room_and_starts_beside_a_blocked_tile() -> None:
    """The walking area is every tile joined by open edges, even from a wall tile."""
    room = {(x, y) for x in range(10, 13) for y in range(20, 22)}
    assert tl.flood(OpenRoom(), 11, 20, 0) == room
    assert tl.flood(OpenRoom(), 13, 21, 0) == room
