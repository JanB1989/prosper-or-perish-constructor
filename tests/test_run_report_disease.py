"""Disease deaths of a run: windows between saves, placed where the disease's resistance rose, the disease benchmarks."""

from __future__ import annotations

import polars as pl
import pytest

from prosper_or_perish_constructor.run_report_benchmarks import disease_measure
from prosper_or_perish_constructor.run_report_disease import UNATTRIBUTED, group_of, new_deaths, place_deaths, region_deaths


def _locations() -> pl.DataFrame:
    # location 1, 2: country 1 (Western Europe); 3: country 2 (Middle East) in s1, country 1 from s2 on;
    # 4: country 2 (South Asia), 5: unpeopled
    rows = []
    for snap in ("s1", "s2", "s3"):
        rows += [(snap, 1, 1, 300.0, "western_europe", "europe"), (snap, 2, 1, 100.0, "western_europe", "europe"),
                 (snap, 3, 2 if snap == "s1" else 1, 100.0, "middle_east", "asia"), (snap, 4, 2, 50.0, "south_asia", "asia"),
                 (snap, 5, 1, 0.0, "western_europe", "europe")]
    return pl.DataFrame(rows, schema=["snapshot_id", "location_id", "owner_country_id", "total_population", "macro_region", "super_region"],
                        orient="row")


def _deaths(rows: list[tuple[int, str, float]]) -> pl.DataFrame:
    # one outbreak per disease
    outbreak = {"bubonic_plague": 10, "smallpox": 20, "typhus": 30}
    return pl.DataFrame([(outbreak[d], c, d, v) for c, d, v in rows], schema=["outbreak_id", "country_id", "disease", "deaths"], orient="row")


def _state(rows: list[tuple[str, int, int]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=["disease", "location_id", "resistance"], orient="row")


def _placed() -> pl.DataFrame:
    deaths = {
        "s1": _deaths([(1, "bubonic_plague", 40.0), (2, "smallpox", 5.0)]),
        # country 2 lost location 3 in s2 but died of the plague there; country 3 never owned land
        "s2": _deaths([(1, "bubonic_plague", 100.0), (2, "bubonic_plague", 6.0), (2, "smallpox", 9.0), (3, "typhus", 2.0)]),
        "s3": _deaths([(1, "bubonic_plague", 100.0), (2, "bubonic_plague", 6.0), (2, "smallpox", 9.0), (3, "typhus", 2.0)]),
    }
    states = {
        "s1": _state([("bubonic_plague", 1, 60), ("bubonic_plague", 2, 60), ("bubonic_plague", 3, 60), ("smallpox", 4, 10)]),
        # the plague passed through 1 and 3 (resistance up), not 2; smallpox: no rise anywhere
        "s2": _state([("bubonic_plague", 1, 1000), ("bubonic_plague", 2, 50), ("bubonic_plague", 3, 1000), ("smallpox", 4, 8)]),
        "s3": _state([("bubonic_plague", 1, 900), ("bubonic_plague", 2, 50), ("bubonic_plague", 3, 900), ("smallpox", 4, 8)]),
    }
    return place_deaths(deaths, states, ["s1", "s2", "s3"], _locations())


def _sum(frame: pl.DataFrame, **f: object) -> float:
    return float(frame.filter(*[pl.col(k) == v if v is not None else pl.col(k).is_null() for k, v in f.items()])["deaths"].sum())


def test_deaths_go_where_resistance_rose() -> None:
    placed = _placed()
    # the first window: no rise over the setup value (plague 60 everywhere): the country's land by people (5 has nobody)
    assert _sum(placed, snapshot_id="s1") == pytest.approx(45.0)
    assert _sum(placed, snapshot_id="s1", location_id=1) == pytest.approx(30.0)
    assert _sum(placed, snapshot_id="s1", location_id=2) == pytest.approx(10.0)
    # s2: 60 new plague deaths of country 1 on its struck locations 1 and 3, by people x rise (300 x 940 : 100 x 940)
    assert _sum(placed, snapshot_id="s2", location_id=2) == pytest.approx(0.0)
    assert _sum(placed, snapshot_id="s2", location_id=1) == pytest.approx(45.0)
    # country 2's 6 plague deaths: location 3, which it owned at the window's start
    assert _sum(placed, snapshot_id="s2", location_id=3) == pytest.approx(15.0 + 6.0)
    # smallpox rose nowhere: country 2's land at the window's end (location 4)
    assert _sum(placed, snapshot_id="s2", location_id=4) == pytest.approx(4.0)
    # country 3 never owned land: unplaced
    assert _sum(placed, snapshot_id="s2", disease="typhus", location_id=None) == pytest.approx(2.0)
    assert _sum(placed, snapshot_id="s3") == 0.0  # nothing new


def test_first_window_over_the_setup_value() -> None:
    deaths = {"s1": _deaths([(1, "smallpox", 8.0)])}
    # most locations at the setup value 10; location 2 above it: the smallpox passed there
    states = {"s1": _state([("smallpox", 1, 10), ("smallpox", 2, 900), ("smallpox", 3, 10), ("smallpox", 4, 10), ("smallpox", 5, 10)])}
    placed = place_deaths(deaths, states, ["s1"], _locations())
    assert _sum(placed, location_id=2) == pytest.approx(8.0)


def test_records_passed_on_are_not_counted_twice() -> None:
    before = pl.DataFrame([(10, 1, "bubonic_plague", 30.0), (10, 2, "bubonic_plague", 10.0)],
                          schema=["outbreak_id", "country_id", "disease", "deaths"], orient="row")
    # country 2 is gone and its 10 went to country 1, which also had 6 new deaths, country 3 had 4 new
    after = pl.DataFrame([(10, 1, "bubonic_plague", 46.0), (10, 3, "bubonic_plague", 4.0)],
                         schema=["outbreak_id", "country_id", "disease", "deaths"], orient="row")
    new = dict(new_deaths(after, before).select("country_id", "new").iter_rows())
    assert sum(new.values()) == pytest.approx(10.0)  # what the save added: 50 - 40
    assert new[1] == pytest.approx(16 * 10 / 20) and new[3] == pytest.approx(4 * 10 / 20)


def test_region_deaths() -> None:
    regions = region_deaths(_placed(), _locations())
    assert _sum(regions, snapshot_id="s2", macro_region="middle_east") == pytest.approx(21.0)
    assert _sum(regions, snapshot_id="s2", macro_region=UNATTRIBUTED) == pytest.approx(2.0)


def test_no_records() -> None:
    assert place_deaths({}, {}, ["s1"], _locations()).is_empty()


def test_groups() -> None:
    assert group_of("bubonic_plague") == "plague" and group_of("typhus") == "other" and group_of("great_pestilence") == "great_pestilence"


def test_disease_measures() -> None:
    frame = region_deaths(_placed(), _locations())
    xs = {"s1": 1347.25, "s2": 1352.25, "s3": 1357.25}
    locations = _locations()
    assert disease_measure("disease_deaths:bubonic_plague:world:1346:1352", frame, locations, xs) == pytest.approx(0.106)
    # Europe's plague deaths over Europe's people at the last save at or before 1347.25 (400 thousand)
    assert disease_measure("disease_share:bubonic_plague:super_region:europe:1347.25:1357", frame, locations, xs) == pytest.approx(45 / 400)
    assert disease_measure("disease_deaths:all:world:1360:1370", frame, locations, xs) is None  # no save in the window
    assert disease_measure("disease_deaths:all:world:1346:1352", None, locations, xs) is None
