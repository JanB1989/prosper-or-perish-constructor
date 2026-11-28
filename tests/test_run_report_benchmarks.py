from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_benchmarks as rb

REPO = Path(__file__).resolve().parents[1]


def test_the_benchmark_file_loads_and_every_benchmark_is_sourced() -> None:
    benchmarks = rb.load_benchmarks(REPO)
    ids = [b.id for b in benchmarks]
    assert {"world_population", "world_literacy", "recovery_western_europe", "plague_depth_europe"} <= set(ids)
    for b in benchmarks:
        assert b.sources and b.note and b.unit
        assert all(a[0] < c[0] for a, c in zip(b.points, b.points[1:]))
        assert all(lo <= hi for _, lo, hi in b.points) and (b.banded or b.low <= b.high)


def test_a_broken_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "b.toml"
    path.write_text('[[benchmark]]\nid = "x"\ntitle = "X"\nmeasure = "world_population"\nunit = "m"\nnote = "n"\n'
                    'points = [[1500, 10, 20], [1400, 30, 20]]\n', encoding="utf-8")
    with pytest.raises(rb.BenchmarkError) as error:
        rb.load_benchmarks(tmp_path, path)
    text = str(error.value)
    assert "no sources" in text and "years not ascending" in text and "low above high" in text


def _population() -> rb.Benchmark:
    return rb.Benchmark("pop", "Pop", "world_population", "million people", "n", ["s"], [(1400, 100, 200), (1600, 300, 400)])


def test_the_band_is_interpolated_and_a_series_is_judged_inside_below_above() -> None:
    b = _population()
    assert b.band(1500) == (200, 300) and b.band(1300) is None and b.band(1600) == (300, 400)
    inside = rb.evaluate(b, {"series": [(1400, 150), (1500, 250), (1600, 350)]})
    assert inside["status"] == "inside" and inside["worst"] is None
    low = rb.evaluate(b, {"series": [(1400, 150), (1450, 120), (1500, 180), (1550, 300), (1600, 350), (1700, 10)]})
    # 1450: band 150-250, 120 is 20 % below; 1500: 180 is 10 % below; 1700 is outside the band's years
    assert low["status"] == "below" and low["outside"] == [[1450, 1500, "below"]]
    assert low["worst"] == pytest.approx(-0.2) and "below 1450-1500" in low["summary"]
    mixed = rb.evaluate(b, {"series": [(1400, 90), (1500, 350), (1600, 350)]})
    assert mixed["status"] == "mixed" and [o[2] for o in mixed["outside"]] == ["below", "above"]
    year = rb.Benchmark("rec", "Rec", "recovery_year:world", "year", "n", ["s"], low=1450, high=1550)
    assert rb.evaluate(year, {"value": 1600, "last": 1837})["status"] == "above"
    assert rb.evaluate(year, {"value": None, "last": 1837})["status"] == "not reached"
    assert rb.evaluate(year, {"value": 1500, "last": 1837})["status"] == "inside"


def test_recovery_year_and_plague_loss() -> None:
    series = [(1337, 100.0), (1347, 110.0), (1352, 70.0), (1360, 66.0), (1400, 90.0), (1480, 109.0), (1485, 111.0), (1500, 120.0)]
    assert rb.recovery_year(series) == (1485, 110.0)
    assert rb.plague_loss(series) == pytest.approx(1 - 66 / 110)
    assert rb.recovery_year([(1350, 1.0)]) == (None, None)  # no save before the plague
    assert rb.recovery_year([(1340, 10.0), (1360, 5.0), (1400, 9.0)]) == (None, 10.0)


def test_panel_rows_for_a_small_run() -> None:
    from prosper_or_perish_constructor import run_report as rr

    years = [1337, 1347, 1352, 1400, 1500]
    pops = [400_000.0, 420_000.0, 350_000.0, 380_000.0, 500_000.0]  # thousands
    locations = pl.DataFrame({"snapshot_id": [f"s{y}" for y in years], "total_population": pops,
                              "macro_region": ["western_europe"] * 5, "super_region": ["europe"] * 5})
    run = SimpleNamespace(locations=locations, benchmarks=rb.load_benchmarks(REPO),
                          snapshots=pl.DataFrame({"snapshot_id": [f"s{y}" for y in years], "year": years, "date_sort": [y * 10000 + 101 for y in years]}))
    rows = {r["id"]: r for r in rr.benchmark_rows(run, {"world": {"lit_all": [2.0, 2.0, 2.0, 3.0, 5.0]}, "years": years})}
    assert rows["world_population"]["status"] == "inside"
    assert rows["world_literacy"]["status"] == "inside" and rows["world_literacy"]["value"] == pytest.approx(0.05)
    assert rows["recovery_western_europe"]["status"] == "inside" and rows["recovery_western_europe"]["value"] == 1500
    assert rows["plague_depth_europe"]["value"] == pytest.approx(1 - 350 / 420)
    panel = rr._benchmark_panel(list(rows.values()))
    assert "World population" in panel and "Benchmarks" in panel and "inside" in panel
