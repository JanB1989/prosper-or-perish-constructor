"""The estates page's data (run_report_estates), the art section (run_report_art) and the benchmarks left off the report."""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_art as ra
from prosper_or_perish_constructor import run_report_benchmarks as rb
from prosper_or_perish_constructor import run_report_estates as re_

REPO = Path(__file__).resolve().parents[1]
PT = "p1"
SNAP = "1500_04_01_x"


def test_a_construction_names_its_building_or_road() -> None:
    assert re_.construction_name("pp_trade_school_price") == "pp_trade_school"
    assert re_.construction_name("build_gravel_road") == "gravel_road"
    assert re_.construction_name(None) is None


def test_the_output_index_benchmarks_stay_in_the_file_but_off_the_report() -> None:
    marks = {b.id: b.show for b in rb.load_benchmarks(REPO)}
    assert marks["world_output"] is False and marks["world_output_per_head"] is False
    assert marks["world_population"] is True


def test_art_dates_sort_as_numbers() -> None:
    assert ra._date_sort("1077.1.1") == 10770101
    assert ra._date_sort("1537.12.31") == 15371231
    assert ra._date_sort(None) is None


def _write(root: Path, table: str, frame: pl.DataFrame) -> None:
    folder = root / "tables" / table / f"playthrough_id={PT}"
    folder.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(folder / f"{SNAP}.parquet")


def test_one_save_gives_each_estate_its_measures(tmp_path: Path) -> None:
    """Two estates of one country: wealth gates, privileges by estate, shares, the crown's constructions."""
    ledger = {c: [0.0, 0.0, 0.0] for c in (*re_.ESTATE_IN, *re_.ESTATE_OUT)}
    ledger["taxable_income"] = [30.0, 10.0, 5.0]
    ledger["paid_taxes"] = [6.0, 0.0, 0.0]
    ledger["pop_expense"] = [12.0, 15.0, 0.0]
    _write(tmp_path, "estate_ledger", pl.DataFrame({
        "country_id": [7, 7, 7], "estate_type": ["nobles_estate", "peasants_estate", "crown_estate"],
        "gold": [60.0, 1.0, 100.0], "balance": [12.0, -5.0, 5.0], "wealth_impact": [1.2, 0.6, 0.0], "satisfaction": [0.5, 0.8, 1.0],
        "planned_building": ["granary", None, None], **ledger}))
    _write(tmp_path, "locations", pl.DataFrame({"location_id": [1, 2], "owner_country_id": [7, 7], "total_population": [30.0, 70.0],
                                               "macro_region": ["western_europe"] * 2, "super_region": ["europe"] * 2}))
    _write(tmp_path, "countries", pl.DataFrame({"country_id": [7], "country_tag": ["FRA"], "country_name": ["France"], "capital": [1]}))
    _write(tmp_path, "population", pl.DataFrame({"location_id": [1, 2, 2], "pop_type": ["nobles", "peasants", "peasants"],
                                                "size": [1.0, 40.0, 59.0], "estate": ["nobles_estate", "peasants_estate", "peasants_estate"]}))
    _write(tmp_path, "country_government", pl.DataFrame({"country_id": [7, 7, 7], "kind": ["privilege", "privilege", "law"],
                                                        "object": ["noble_courts", "unknown_one", "some_law"]}))
    _write(tmp_path, "constructions", pl.DataFrame({"type": ["CIVIL", "CIVIL", "NAVY"], "country_id": [7, 7, 7], "estate": [None, "nobles_estate", None],
                                                   "price": ["pp_granary_price", "build_gravel_road", None]}))
    game = {"privileges": {"noble_courts": "nobles_estate"}, "gates": {"nobles": [("gems", 1.0), ("ivory", 1.5)], "peasants": [("sugar", 0.55)]}}
    out = re_.save_estates(tmp_path, PT, SNAP, game)
    assert out is not None
    rows = {r["estate_type"]: r for r in out["rows"].iter_rows(named=True)}
    nobles, peasants = rows["nobles_estate"], rows["peasants_estate"]
    assert nobles["satisfaction"] == pytest.approx(50.0)
    assert nobles["gates_open"] == pytest.approx(50.0)  # 1.2 reaches gems (1.0), not ivory (1.5)
    assert peasants["gates_open"] == pytest.approx(100.0)
    assert nobles["privileges"] == 1.0 and peasants["privileges"] == 0.0  # the unknown privilege and the law count for nobody
    assert peasants["people_share"] == pytest.approx(99.0) and nobles["people_share"] == pytest.approx(1.0)
    assert nobles["income_share"] == pytest.approx(30.0 / 45.0 * 100)
    assert nobles["tax_rate"] == pytest.approx(20.0) and nobles["gold_months"] == pytest.approx(2.0)
    assert peasants["deficit"] == 100.0 and nobles["deficit"] == 0.0
    assert nobles["income_head"] == pytest.approx(30.0) and peasants["income_head"] == pytest.approx(10.0 / 99.0)
    assert nobles["building"] == 100.0 and rows["crown_estate"]["building"] == 100.0
    build = {(e, b): n for _, e, b, n in out["build"].iter_rows()}
    assert build == {("crown_estate", "pp_granary"): 1.0, ("nobles_estate", "gravel_road"): 1.0}  # the navy order is no building
    assert out["plans"].to_dicts() == [{"country_id": 7, "estate_type": "nobles_estate", "building": "granary"}]
