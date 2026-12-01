"""Disease deaths of a run: windows between saves, regions by the country's people, the disease benchmarks."""

from __future__ import annotations

import polars as pl
import pytest

from prosper_or_perish_constructor.run_report_benchmarks import disease_measure
from prosper_or_perish_constructor.run_report_disease import UNATTRIBUTED, window_deaths


def _locations() -> pl.DataFrame:
    # country 1 lives 3/4 in western_europe and 1/4 in middle_east; country 2 owns land only in the first save
    rows = [
        ("s1", 1, "western_europe", "europe", 300.0), ("s1", 1, "middle_east", "asia", 100.0), ("s1", 2, "south_asia", "asia", 50.0),
        ("s2", 1, "western_europe", "europe", 300.0), ("s2", 1, "middle_east", "asia", 100.0),
        ("s3", 1, "western_europe", "europe", 300.0), ("s3", 1, "middle_east", "asia", 100.0),
    ]
    return pl.DataFrame(rows, schema=["snapshot_id", "owner_country_id", "macro_region", "super_region", "total_population"], orient="row")


def _deaths() -> pl.DataFrame:
    # cumulative per country and outbreak, as the save keeps them; country 3 never owned land
    rows = [
        ("s1", "bubonic_plague", 1, 40.0), ("s1", "smallpox", 2, 5.0),
        ("s2", "bubonic_plague", 1, 100.0), ("s2", "smallpox", 2, 9.0), ("s2", "typhus", 3, 2.0),
        ("s3", "bubonic_plague", 1, 100.0), ("s3", "smallpox", 2, 9.0), ("s3", "typhus", 3, 2.0),
    ]
    return pl.DataFrame(rows, schema=["snapshot_id", "disease", "country_id", "deaths"], orient="row")


def test_window_deaths_differences_and_regions() -> None:
    out = window_deaths(_deaths(), ["s1", "s2", "s3"], _locations())
    total = lambda snap, **f: float(out.filter(pl.col("snapshot_id") == snap, *[pl.col(k) == v for k, v in f.items()])["deaths"].sum())  # noqa: E731
    assert total("s1") == pytest.approx(45.0)  # everything since game start
    assert total("s2", disease="bubonic_plague") == pytest.approx(60.0)
    assert total("s2", disease="bubonic_plague", macro_region="western_europe") == pytest.approx(45.0)
    assert total("s2", disease="bubonic_plague", macro_region="middle_east") == pytest.approx(15.0)
    # country 2 lost its land in the window: its land at the window's start counts
    assert total("s2", disease="smallpox", macro_region="south_asia") == pytest.approx(4.0)
    # never landed: no region
    assert total("s2", disease="typhus", macro_region=UNATTRIBUTED) == pytest.approx(2.0)
    assert total("s3") == 0.0  # nothing new


def test_window_deaths_without_records() -> None:
    assert window_deaths(pl.DataFrame(), ["s1"], _locations()).is_empty()


def test_disease_measures() -> None:
    frame = window_deaths(_deaths(), ["s1", "s2", "s3"], _locations())
    xs = {"s1": 1347.25, "s2": 1352.25, "s3": 1357.25}
    locations = _locations()
    assert disease_measure("disease_deaths:bubonic_plague:world:1346:1352", frame, locations, xs) == pytest.approx(0.1)
    # Europe's plague deaths over Europe's people at the last save at or before 1347
    assert disease_measure("disease_share:bubonic_plague:super_region:europe:1347.25:1357", frame, locations, xs) == pytest.approx(45 / 300)
    assert disease_measure("disease_deaths:all:world:1360:1370", frame, locations, xs) is None  # no save in the window
    assert disease_measure("disease_deaths:all:world:1346:1352", None, locations, xs) is None
