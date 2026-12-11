"""Unfilled building jobs (run_report_jobs): jobs = levels x workers a level, filled = workers, the production split,
idle people of the class in the location, the counting rule's exclusions and the budget page section."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_jobs as rj
from prosper_or_perish_constructor import run_report_overview as ov

POPS = rj.POP_TYPES


def _catalog() -> pl.DataFrame:
    # a workshop: 1,000 laborers a level; a temple: 100 clergy a level; a farm: 1,250 peasants a level; a tavern: one
    # noble a level. Land clearance employs nobody: it has no row (job_sizes keeps only buildings with jobs).
    return pl.DataFrame({"building_type": ["workshop", "temple", "farm", "tavern"],
                         "pop_type": ["laborers", "clergy", "peasants", "nobles"],
                         "per_level": [1.0, 0.1, 1.25, 0.001], "production": [True, False, True, True]})


def _buildings(rows: list[tuple[str, int, float, float | None, bool | None]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema={"building_type": pl.String, "location_id": pl.Int64, "level": pl.Float64,
                                      "employed": pl.Float64, "open": pl.Boolean}, orient="row")


def _locations(idle: dict[int, dict[str, float]], regions: dict[int, str] | None = None) -> pl.DataFrame:
    ids = sorted(idle)
    regions = regions or {}
    return pl.DataFrame({
        "location_id": ids, "macro_region": [regions.get(i, "western_europe") for i in ids],
        "super_region": ["europe" for _ in ids],
        **{f"unemployed_{p}": [idle[i].get(p, 0.0) for i in ids] for p in POPS},
    })


def test_ten_levels_of_a_thousand_jobs_with_4500_workers_miss_5500() -> None:
    rows = rj.building_jobs(_buildings([("workshop", 1, 10.0, 4.5, None)]), _catalog())
    r = rows.row(0, named=True)
    # the dataset counts people in thousands: 10 = 10,000 jobs, 4.5 = 4,500 workers
    assert r["jobs"] == pytest.approx(10.0) and r["filled"] == pytest.approx(4.5) and r["unfilled"] == pytest.approx(5.5)
    assert r["empty"] == 0.0 and r["closed"] == 0.0


def test_buildings_without_jobs_never_count() -> None:
    # land clearance works at full strength with nobody: no jobs, so it is in no total and gives its location no row
    # (no colour on the map, never "0 % filled"); a building with jobs at level 0 counts no jobs either
    buildings = _buildings([("land_clearance", 1, 5.0, None, None), ("workshop", 2, 2.0, 2.0, None), ("workshop", 3, 0.0, None, None)])
    out = rj.save_jobs(buildings, _locations({1: {}, 2: {}, 3: {}}), _catalog())
    assert out["types"]["building_type"].to_list() == ["workshop"]
    assert out["locations"]["location_id"].to_list() == [2]
    assert float(out["groups"]["jobs"].sum()) == pytest.approx(2.0) and float(out["groups"]["unfilled"].sum()) == 0.0


def test_closed_buildings_fill_nothing_and_workers_never_exceed_jobs() -> None:
    rows = rj.building_jobs(_buildings([("temple", 1, 3.0, 0.2, False), ("workshop", 1, 1.0, 1.4, True), ("workshop", 2, 2.0, None, None)]),
                            _catalog()).sort("location_id", "building_type")
    temple, workshop, idle_shop = (rows.row(i, named=True) for i in range(3))
    assert temple["filled"] == 0.0 and temple["closed"] == pytest.approx(0.3) and temple["empty"] == 0.0
    assert workshop["filled"] == pytest.approx(1.0) and workshop["unfilled"] == 0.0
    # an open building without a worker: all its jobs are unfilled, in a building with nobody at work
    assert idle_shop["unfilled"] == pytest.approx(2.0) and idle_shop["empty"] == pytest.approx(2.0)


def test_production_and_other_buildings_and_classes_apart() -> None:
    buildings = _buildings([("workshop", 1, 10.0, 4.5, None), ("temple", 1, 10.0, 0.5, None), ("farm", 2, 4.0, 5.0, None)])
    out = rj.save_jobs(buildings, _locations({1: {}, 2: {}}), _catalog())
    by_kind = {k: (j, u) for k, j, u in out["groups"].group_by("production").agg(pl.col("jobs").sum(), pl.col("unfilled").sum()).iter_rows()}
    assert by_kind[True] == pytest.approx((15.0, 5.5))  # workshop 10 jobs, 5.5 open; farm 5 jobs, all filled
    assert by_kind[False] == pytest.approx((1.0, 0.5))  # temple 1 job (100 clergy a level), 0.5 open
    by_class = dict(out["groups"].group_by("pop_type").agg(pl.col("unfilled").sum()).iter_rows())
    assert by_class == pytest.approx({"laborers": 5.5, "clergy": 0.5, "peasants": 0.0})
    types = {r["building_type"]: r for r in out["types"].iter_rows(named=True)}
    assert types["workshop"]["levels"] == 10.0 and types["workshop"]["buildings"] == 1.0 and types["farm"]["production"]


def test_idle_people_of_the_class_cover_the_open_jobs_up_to_their_number() -> None:
    # location 1: two workshops miss 3 and 1 laborer jobs (in thousands); 2 laborers are idle there, plus idle peasants
    # who cannot take laborer jobs. Location 2: a workshop misses 2 with 5 idle laborers: all covered.
    buildings = _buildings([("workshop", 1, 4.0, 1.0, None), ("workshop", 1, 2.0, 1.0, None), ("workshop", 2, 3.0, 1.0, None)])
    locations = _locations({1: {"laborers": 2.0, "peasants": 50.0}, 2: {"laborers": 5.0}})
    rows = rj.with_idle(rj.building_jobs(buildings, _catalog()), locations).sort("location_id", "level", descending=[False, True])
    assert rows["idle_there"].to_list() == pytest.approx([1.5, 0.5, 2.0])  # 2 idle over 3 + 1 open by share; then 2 of 2
    out = rj.save_jobs(buildings, locations, _catalog())
    loc = {r["location_id"]: r for r in out["locations"].iter_rows(named=True)}
    assert loc[1]["unfilled"] == pytest.approx(4.0) and loc[1]["idle_there"] == pytest.approx(2.0)
    assert loc[2]["idle_there"] == pytest.approx(2.0)


def test_unfilled_jobs_split_by_whether_the_job_would_pay() -> None:
    # market 1: a staffed workshop with a profit and an empty one (takes the type's profit per worker there: pays);
    # market 2: a staffed workshop at a loss and an empty one (loses); market 3: an empty workshop alone (unknown);
    # a temple is no business: none of the three
    frame = pl.DataFrame(
        [("workshop", 1, 2.0, 1.0, None, 1, 5.0), ("workshop", 2, 1.0, 0.0, None, 1, 0.0),
         ("workshop", 3, 2.0, 0.5, None, 2, -1.0), ("workshop", 4, 1.0, None, None, 2, None),
         ("workshop", 5, 3.0, 0.0, None, 3, 0.0), ("temple", 1, 10.0, 0.0, None, 1, -2.0)],
        schema={"building_type": pl.String, "location_id": pl.Int64, "level": pl.Float64, "employed": pl.Float64,
                "open": pl.Boolean, "market_id": pl.Int64, "last_months_profit": pl.Float64}, orient="row")
    rows = rj.building_jobs(frame, _catalog()).sort("building_type", "location_id")
    shop = rows.filter(pl.col("building_type") == "workshop")
    assert shop["pays"].to_list() == pytest.approx([1.0, 1.0, 0.0, 0.0, 0.0])
    assert shop["losing"].to_list() == pytest.approx([0.0, 0.0, 1.5, 1.0, 0.0])
    assert shop["unknown"].to_list() == pytest.approx([0.0, 0.0, 0.0, 0.0, 3.0])
    temple = rows.filter(pl.col("building_type") == "temple")
    assert temple["unfilled"].item() == pytest.approx(1.0)
    assert temple.select(pl.sum_horizontal("pays", "losing", "unknown")).item() == 0
    # without the two columns every production job is unknown
    plain = rj.building_jobs(_buildings([("workshop", 1, 2.0, 1.0, None)]), _catalog())
    assert plain["unknown"].item() == pytest.approx(1.0) and plain["pays"].item() == 0


def test_regions_outside_the_land_count_as_other() -> None:
    buildings = _buildings([("workshop", 1, 1.0, 0.0, None), ("workshop", 2, 1.0, 0.0, None)])
    locations = _locations({1: {}, 2: {}}).with_columns(pl.Series("super_region", ["europe", "atlantic_ocean_continent"]))
    out = rj.save_jobs(buildings, locations, _catalog())
    assert sorted(out["groups"]["region"].unique().to_list()) == ["other", "western_europe"]


def test_map_colours_brighter_with_more_unfilled_and_hue_by_idle_people() -> None:
    frame = pl.DataFrame({"jobs": [10.0, 10.0, 10.0, 10.0], "unfilled": [0.0, 10.0, 10.0, 5.0], "idle_there": [0.0, 10.0, 0.0, 0.0]})
    rgb, shown = rj.location_colours(frame)
    assert shown.all()
    assert tuple(rgb[0]) == rj.MAP_FILLED  # every job filled: the neutral grey
    assert tuple(rgb[1]) == rj.MAP_IDLE and tuple(rgb[2]) == rj.MAP_MISSING  # all open: full hue
    half = rgb[3].astype(float)
    assert np.all(np.abs(half - np.array(rj.MAP_FILLED)) <= np.abs(np.array(rj.MAP_MISSING) - np.array(rj.MAP_FILLED)))


def test_production_types_follow_the_goods_output_test(tmp_path: Path) -> None:
    vanilla = tmp_path / "vanilla" / "game" / "in_game" / "common"
    (vanilla / "building_types").mkdir(parents=True)
    (vanilla / "production_methods").mkdir(parents=True)
    (vanilla / "building_types" / "00_buildings.txt").write_text(
        "farm = {\n pop_type = peasants\n employment_size = 1\n unique_production_methods = {\n  grow = { produced = wheat }\n }\n}\n"
        "temple = {\n pop_type = clergy\n employment_size = 0.1\n}\n"
        "mill = {\n pop_type = laborers\n employment_size = 1\n possible_production_methods = { milling }\n}\n", encoding="utf-8")
    (vanilla / "production_methods" / "00_methods.txt").write_text("milling = { produced = flour }\n", encoding="utf-8")
    mod = tmp_path / "mod" / "in_game" / "common" / "building_types"
    mod.mkdir(parents=True)
    # the mod gives the temple a method with an output: it becomes a producer
    (mod / "pp_temple.txt").write_text("INJECT:temple = {\n unique_production_methods = {\n  candles = { produced = wax }\n }\n}\n", encoding="utf-8")
    assert rj.production_types(tmp_path / "vanilla", tmp_path / "mod") == {"farm", "mill", "temple"}


def _run(snaps: list[str]) -> SimpleNamespace:
    years = [1340 + 10 * i for i in range(len(snaps))]
    locations = pl.DataFrame({"snapshot_id": [s for s in snaps for _ in (1, 2)], "location_id": [1, 2] * len(snaps),
                              "slug": ["a", "b"] * len(snaps), "macro_region": ["western_europe"] * 2 * len(snaps),
                              "super_region": ["europe"] * 2 * len(snaps), "total_population": [100.0, 50.0] * len(snaps),
                              "unemployed_peasants": [1.0, 0.0] * len(snaps)})
    return SimpleNamespace(playthrough_id="run", locations=locations, years=(years[0], years[-1]),
                           snapshots=pl.DataFrame({"snapshot_id": snaps, "year": years, "date": [f"{y}.4.1" for y in years],
                                                   "date_sort": [y * 10000 + 401 for y in years]}))


def _dataset(root: Path, snaps: list[str]) -> Path:
    for i, snap in enumerate(snaps):
        tables = {
            "buildings": pl.DataFrame({"building_type": ["workshop", "temple", "tavern", "land_clearance"], "location_id": [1, 1, 2, 2],
                                       "level": [10.0, 2.0, 3.0, 4.0], "employed": [4.5 + i, 0.2, 0.0, None], "open": [None, None, None, None]},
                                      schema_overrides={"open": pl.Boolean}),
            "locations": _locations({1: {"laborers": 1.0}, 2: {"nobles": 5.0}}),
            "building_catalog": pl.DataFrame({"building_type": ["workshop", "temple"], "building_name": ["Workshop", "Temple"]}),
        }
        for table, frame in tables.items():
            folder = root / "tables" / table / "playthrough_id=run"
            folder.mkdir(parents=True, exist_ok=True)
            frame.write_parquet(folder / f"{snap}.parquet")
    return root


def test_the_section_over_the_run_lands_on_the_budget_page(tmp_path: Path) -> None:
    snaps = ["s1", "s2"]
    run = _run(snaps)
    jobs = rj.load_jobs(_dataset(tmp_path / "dataset", snaps), "run", snaps, _catalog(), log=lambda _: None)
    world = rj.world_series(jobs, snaps)["all"]
    # workshop 10 jobs (5.5 then 4.5 open), temple 0.2 jobs all filled, tavern 0.003 jobs all open
    assert world["jobs"] == pytest.approx([10.203, 10.203]) and world["unfilled"] == pytest.approx([5.503, 4.503])
    assert world["idle_there"] == pytest.approx([1.003, 1.003])  # one idle laborer at the workshop, idle nobles at the tavern
    charts = rj.jobs_charts(run, jobs)
    assert [c["key"] for c in charts] == ["jobs_unfilled", "jobs_why", "jobs_pay", "jobs_regions"] and all(c["section"] == rj.SECTION for c in charts)
    table = rj.type_table(run, jobs)
    first = dict(zip([c["key"] for c in table["columns"]], table["rows"][0][0]))
    assert first["building"] == "Workshop" and first["kind"] == "production" and first["unfilled"] == pytest.approx(5.5)
    assert first["share"] == pytest.approx(55.0) and first["peak"] == pytest.approx(5.5) and first["peak_year"] == 1340
    intro = rj.intro_html(run, jobs)
    assert "Unfilled jobs" in intro and "No building type is left out" in intro and "5,500" in intro
    # the section goes onto the budget page before the moved sections, with its tiles
    page = tmp_path / "budget.html"
    page.write_text(f"<html><body><div class=main>x{ov.MOVED_MARK}</div></body></html>", encoding="utf-8")
    payload = {"charts": charts + [{"key": "buildings_by_category", "section": "buildings", "title": "B", "caption": "c",
                                    "height": 300, "views": [{"label": "a", "unit": "num", "option": {}}]}],
               "tables": [table], "goods": {}, "groups": []}
    placed = ov.move_sections(tmp_path, payload, [{"key": rj.VIDEO_KEY, "title": "t", "subtitle": "s", "video": "maps/v.mp4",
                                                    "poster": "maps/v.png"}], {"jobs": (rj.VIDEO_KEY,)}, {rj.SECTION: intro})
    text = page.read_text(encoding="utf-8")
    assert placed == {"jobs": "budget.html", "buildings": "budget.html"}
    assert text.index("<h2 id=jobs>") < text.index("moved here") < text.index("<h2 id=buildings>")
    # the video itself is on the maps page; the section links to it
    assert "maps/v.mp4" not in text and f"maps.html#video-{rj.VIDEO_KEY}" in text
    assert "table-jobs_types" in text and "No building type is left out" in text
