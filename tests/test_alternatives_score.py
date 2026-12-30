"""Pins for ``scripts/alternatives_score.py``: each flaw, the comparison and the exit codes."""

import json
from typing import TYPE_CHECKING, Any

import pytest

import alternatives_score as score

if TYPE_CHECKING:
    from pathlib import Path

type Row = dict[str, Any]


def route(cost: int, *labels: str, **extra: int) -> Row:
    journeys = [{"label": label, "banked": False, "to": [3200, 3200, 0]} for label in labels]
    return {"cost": cost, "tiles": 10, "sharedTiles": 5, "journeys": journeys} | extra


def other(cost: int, *, differs: bool = True, unoffered: bool = True) -> Row:
    return route(cost, "Other") | {"differs": differs, "unoffered": unoffered}


def trip(*routes: Row, others: tuple[Row, ...] = (), **extra: object) -> Row:
    return {
        "scenario": "a/maxed",
        "category": "a",
        "description": "Here to there",
        "profile": "maxed",
        "reached": True,
        "firstMs": 1.0,
        "alternativesMs": 2.0,
        "routes": list(routes),
        "oracleFastest": routes[0]["cost"],
        "otherWays": list(others),
    } | extra


def report(path: Path, *rows: Row) -> Path:
    lines = [{"header": {"suite": "canonical"}}, *rows]
    path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")
    return path


def flaws(row: Row) -> set[str]:
    return {flaw for flaw, count in score.flaws(row, lambda cost: cost + 20).items() if count}


def test_a_good_set_of_routes_has_no_flaws() -> None:
    offered = other(110, unoffered=False)
    assert not flaws(trip(route(100, "A"), route(110, "B", ownBest=110), others=(offered,)))


@pytest.mark.parametrize(
    ("cost", "unoffered", "expected"),
    [(120, True, {"missed"}), (121, True, set()), (120, False, set())],
)
def test_missed_is_an_unoffered_way_within_the_budget(
    cost: int, *, unoffered: bool, expected: set[str]
) -> None:
    assert flaws(trip(route(100, "A"), others=(other(cost, unoffered=unoffered),))) == expected


def test_nothing_is_missed_once_the_list_is_full() -> None:
    routes = (route(100, "A"), route(101, "B"), route(102, "C"))
    assert not flaws(trip(*routes, others=(other(110),)))


def test_beaten_is_a_different_way_quicker_than_the_best_alternative() -> None:
    offered = (route(100, "A"), route(110, "B"))
    assert flaws(trip(*offered, others=(other(109, unoffered=False),))) == {"beaten"}
    assert not flaws(trip(*offered, others=(other(109, differs=False, unoffered=False),)))


def test_pointless_is_slower_than_its_own_journeys_allow() -> None:
    assert flaws(trip(route(100, "A"), route(110, "B", ownBest=105))) == {"pointless"}


def test_routes_that_read_the_same() -> None:
    assert flaws(trip(route(100, "A"), route(110, "A"))) == {"same name"}


def test_comparison_lists_changed_trips(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = report(tmp_path / "before", trip(route(100, "A")))
    now = report(tmp_path / "now", trip(route(100, "A"), route(110, "B")))
    assert (
        score.main([str(now), "--before", str(before), "--list", "changed", "--by", "profile"]) == 0
    )
    out = capsys.readouterr().out
    assert "1 trips offer different routes" in out
    assert "110  B" in out


def test_an_unreached_trip_is_not_scored(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    unreached = {"scenario": "b/early", "category": "b", "profile": "early", "reached": False}
    assert score.main([str(report(tmp_path / "now", unreached))]) == 0
    assert "trips" in capsys.readouterr().out


def test_a_wrong_fastest_route_fails(tmp_path: Path) -> None:
    assert score.main([str(report(tmp_path / "now", trip(route(100, "A"), oracleFastest=99)))]) == 1


def test_unusable_input(tmp_path: Path) -> None:
    now = report(tmp_path / "now", trip(route(100, "A")))
    different = report(tmp_path / "different", trip(route(100, "A"), scenario="c/mid"))
    assert score.main([str(tmp_path / "missing")]) == 2
    assert score.main([str(report(tmp_path / "empty"))]) == 2
    assert score.main([str(now), "--before", str(different)]) == 2
    assert score.main([str(now), "--list", "changed"]) == 2
