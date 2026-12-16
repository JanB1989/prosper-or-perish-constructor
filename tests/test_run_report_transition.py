"""The food page's transition panel: the four metrics on a small frame (no dataset)."""

from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_transition as rt
from prosper_or_perish_constructor.run_report_charts import xaxis


def _run() -> SimpleNamespace:
    """Two saves. Paris and Lyon sit in province 1, Dijon in province 2; the ocean location is no land region.
    People (thousands): save 1 400 in province 1 + 100 in province 2, save 2 500 + 100."""
    locations = pl.DataFrame({
        "snapshot_id": ["s1"] * 3 + ["s2"] * 3,
        "slug": ["paris", "lyon", "dijon"] * 2,
        "province": [1, 1, 2] * 2,
        "macro_region": ["western_europe", "western_europe", "eastern_europe"] * 2,
        "super_region": ["europe"] * 6,
        "total_population": [300.0, 100.0, 100.0, 400.0, 100.0, 100.0],
        "unemployed_peasants": [200.0, 50.0, 50.0, 200.0, 50.0, 50.0],
        "population_tribesmen": [0.0, 0.0, 50.0, 0.0, 0.0, 50.0],
    })
    market_goods = pl.DataFrame({
        "snapshot_id": ["s1", "s1", "s2", "s2"],
        "market_id": [1, 2, 1, 2],
        "good_id": ["victuals", "wheat", "victuals", "victuals"],
        "supply": [450.0, 999.0, 500.0, 100.0],
        "demand": [500.0, 999.0, 600.0, 150.0],
    })
    snapshots = pl.DataFrame({"snapshot_id": ["s1", "s2"], "year": [1342, 1347], "date_sort": [13420401, 13470401]})
    return SimpleNamespace(locations=locations, market_goods=market_goods, snapshots=snapshots, playthrough_id="run")


def test_victuals_per_million_people_and_the_unmet_share() -> None:
    run = _run()
    supply, demand, unmet = rt.victuals_series(run, xaxis(run))
    # people are thousands: save 1 is 450 units over half a million people = 900 per million, save 2 600 over 0.6 M
    assert supply == pytest.approx([900.0, 1000.0]) and demand == pytest.approx([1000.0, 1250.0])
    assert unmet == pytest.approx([10.0, 20.0])  # (500 - 450) / 500 and (750 - 600) / 750


def test_out_of_subsistence_counts_idle_peasants_and_every_tribesman() -> None:
    frame = rt.subsistence_frame(_run()).sort("snapshot_id", "region")
    rows = {(r["snapshot_id"], r["region"]): r for r in frame.iter_rows(named=True)}
    # Paris and Lyon: 400 people, 250 idle peasants -> 150 at work or above
    assert rows[("s1", "western_europe")]["working"] == pytest.approx(150.0)
    # Dijon: 100 people, 50 idle peasants and 50 tribesmen -> none
    assert rows[("s1", "eastern_europe")]["working"] == pytest.approx(0.0)
    assert rows[("s2", "western_europe")]["working"] == pytest.approx(250.0)


def test_idle_slaves_count_where_the_locations_table_carries_them() -> None:
    run = _run()
    run.locations = run.locations.with_columns(pl.lit(10.0).alias("unemployed_slaves"))
    frame = rt.subsistence_frame(run).filter((pl.col("snapshot_id") == "s1") & (pl.col("region") == "western_europe"))
    assert frame["working"][0] == pytest.approx(130.0)  # two locations, 10 idle slaves each


def test_store_tails_split_the_people_by_their_province_store(tmp_path: Path) -> None:
    run = _run()
    dataset = tmp_path / "dataset"
    for table, data in {
        "province_food": {"snapshot_id": ["s1", "s1", "s2", "s2"], "province_id": [1, 2, 1, 2],
                          # months = food_current / base_food_consumption: 20, 4, 12, 4
                          "food_current": [200.0, 40.0, 120.0, 40.0], "base_food_consumption": [10.0] * 4},
        "locations": run.locations.to_dict(as_series=False),
    }.items():
        folder = dataset / "tables" / table / "playthrough_id=run"
        folder.mkdir(parents=True)
        pl.DataFrame(data).write_parquet(folder / "s.parquet")
    tails = rt.store_tails(run, dataset, xaxis(run)).sort("snapshot_id", "region")
    rows = {(r["snapshot_id"], r["region"]): r for r in tails.iter_rows(named=True)}
    # save 1: province 1 at 20 months is the full tail, province 2 at 4 months the short one
    assert rows[("s1", "western_europe")] == {"snapshot_id": "s1", "region": "western_europe", "people": 400.0,
                                              "full": 400.0, "short": 0.0}
    assert rows[("s1", "eastern_europe")]["short"] == pytest.approx(100.0)
    # save 2: province 1 fell to 12 months, in neither tail
    assert rows[("s2", "western_europe")]["full"] == 0.0 and rows[("s2", "western_europe")]["short"] == 0.0


def test_the_panel_builds_four_charts_with_values(tmp_path: Path) -> None:
    run = _run()
    charts = rt.transition_charts(run, xaxis(run), None)
    keys = [c["key"] for c in charts]
    assert keys == ["victuals_per_person", "victuals_unmet", "out_of_subsistence"]  # no dataset: no store tails
    assert {c["section"] for c in charts} == {rt.SECTION}
    for c in charts:
        for v in c["views"]:
            assert any(point[1] is not None for s in v["option"]["series"] for point in s["data"])
