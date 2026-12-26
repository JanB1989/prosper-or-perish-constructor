"""Production efficiency worked back from the buildings' profits (run_report_efficiency)."""

from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_efficiency as re_
from prosper_or_perish_constructor import run_report_goods as rg

ROOT = Path(__file__).resolve().parents[1]
PRICES = {(1, "cloth"): 3.0, (1, "wool"): 1.0, (1, "local_food"): 2.0, (1, "logistics"): 1.0,
          (2, "cloth"): 3.5, (2, "wool"): 1.2, (2, "local_food"): 2.0, (2, "logistics"): 1.0}


def _recipes() -> rg.Recipes:
    recipes = object.__new__(rg.Recipes)
    recipes.outputs = pl.DataFrame({"method": ["weave", "shear", "provide", "ferry"], "good_id": ["cloth", "wool", "local_food", "logistics"],
                                    "per_level": [1.0, 2.0, 1.0, 1.0]})
    recipes.inputs = pl.DataFrame({"method": ["weave", "guard"], "good_id": ["wool", "wool"], "per_level": [2.0, 9.0]})
    recipes.workers = pl.DataFrame({"building_type": ["weaver", "sheep_farm", "boatmen"], "workers_per_level": [0.5, 1.0, 1.0]})
    recipes.method_building = {"weave": "weaver", "guard": "weaver", "shear": "sheep_farm", "provide": "sheep_farm", "ferry": "boatmen"}
    return recipes


def _reader(buildings: list[dict], methods: list[tuple[int, str]], inputs: list[tuple[int, str, float]] = ()):
    tables = {
        "market_goods": pl.DataFrame({"market_id": [m for m, _ in PRICES], "good_id": [g for _, g in PRICES], "price": list(PRICES.values())}),
        # 1 and 2 are market centres (full access); 3 lies far from market 1
        "locations": pl.DataFrame({"location_id": [1, 2, 3], "market_id": [1, 2, 1], "market_access": [0.4, 0.4, 0.5]}),
        "markets": pl.DataFrame({"center_location_id": [1, 2]}),
        "buildings": pl.DataFrame(buildings, schema={"building_id": pl.Int64, "building_type": pl.String, "location_id": pl.Int64, "level": pl.Float64,
                                                     "employed": pl.Float64, "open": pl.Boolean, "last_months_profit": pl.Float64}),
        "building_methods": pl.DataFrame(methods, schema={"building_id": pl.Int64, "production_method": pl.String}, orient="row"),
        "building_method_inputs": pl.DataFrame(list(inputs), schema={"building_id": pl.Int64, "method": pl.String, "input": pl.Float64}, orient="row"),
    }
    return lambda table, columns: tables[table].select(columns)


def _actual(rows: list[tuple[int, str, float, float]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema={"market_id": pl.Int64, "good_id": pl.String, "made": pl.Float64, "rgo_share": pl.Float64}, orient="row")


def _building(id_: int, kind: str, location: int, level: float, employed: float, profit: float, open_: bool | None = None) -> dict:
    return {"building_id": id_, "building_type": kind, "location_id": location, "level": level, "employed": employed, "open": open_,
            "last_months_profit": profit}


def test_a_buildings_profit_gives_its_efficiency() -> None:
    buildings = [
        _building(10, "weaver", 1, 2.0, 1.0, 2 * (3.0 * 1.5 - 2.0)),  # +50 %, two full levels
        _building(11, "weaver", 2, 1.0, 0.25, 0.5 * (3.5 * 1.2 - 2.4)),  # +20 %, half staffed
        _building(12, "weaver", 1, 1.0, 0.5, 0.25 * (3.0 * 1.1 - 2.0)),  # +10 %, a quarter of its inputs
        _building(13, "weaver", 1, 4.0, 2.0, 0.0, False),  # closed
        _building(14, "weaver", 1, 4.0, None, 0.0),  # nobody works there
    ]
    # the second method of 10 makes nothing: its inputs are upkeep and no part of the profit
    methods = [(10, "weave"), (10, "guard"), (11, "weave"), (12, "weave"), (13, "weave"), (14, "weave")]
    sites = re_.building_efficiency(_reader(buildings, methods, [(12, "weave", 0.25)]), _recipes(), _actual([]))
    rows = {r["building_id"]: r for r in sites.iter_rows(named=True)}
    assert set(rows) == {10, 11, 12}
    assert [rows[i]["efficiency"] for i in (10, 11, 12)] == pytest.approx([0.5, 0.2, 0.1])
    assert [rows[i]["base"] for i in (10, 11, 12)] == pytest.approx([2.0, 0.5, 0.25])


def test_logistics_levels_add_to_the_saved_market_access() -> None:
    # access 0.5 saved; two boatmen levels, one of them staffed: 0.15 x 2 x (0.5 + 0.5 x 0.5) = 0.225 on top
    access = 0.725
    buildings = [_building(20, "weaver", 3, 1.0, 0.5, access * (3.0 * 1.4 - 2.0)), _building(21, "boatmen", 3, 2.0, 1.0, 0.0)]
    sites = re_.building_efficiency(_reader(buildings, [(20, "weave"), (21, "ferry")]), _recipes(), _actual([]))
    row = sites.filter(pl.col("building_id") == 20).row(0, named=True)
    assert row["efficiency"] == pytest.approx(0.4) and row["base"] == pytest.approx(access)


def test_the_markets_total_tells_the_goods_of_one_building_apart() -> None:
    # wool +60 %, food +0 %: the profit only shows their average, +30 %; the market says the farm made 3.2 wool
    farm = [_building(30, "sheep_farm", 1, 1.0, 1.0, 2.0 * 1.6 + 2.0)]
    methods = [(30, "shear"), (30, "provide")]
    recipes = _recipes()

    def wool(actual: pl.DataFrame) -> float:
        return re_.building_efficiency(_reader(farm, methods), recipes, actual).filter(pl.col("good_id") == "wool")["efficiency"][0]

    assert wool(_actual([(1, "wool", 3.2, 0.0)])) == pytest.approx(0.6)
    # where RGOs make much of the good its total says nothing about the farm: the farm's average stays
    assert wool(_actual([(1, "wool", 9.0, 0.6)])) == pytest.approx(0.3)


def test_bands_weigh_buildings_by_their_output_without_efficiency() -> None:
    sites = pl.DataFrame({"building_id": [1, 2, 3, 4], "good_id": ["cloth", "cloth", "cloth", "wool"], "location_id": [1, 2, 3, 1],
                          "base": [8.0, 1.0, 1.0, 10.0], "efficiency": [0.1, 0.5, 2.0, 0.3]})
    bands = re_.efficiency_bands(sites, pl.DataFrame({"good_id": ["cloth", "wool"], "default_price": [3.0, 1.0]}), {"cloth"})
    rows = {r["good_id"]: r for r in bands.iter_rows(named=True)}
    assert set(rows) == {"cloth", "wool", re_.ALL, re_.RAW, re_.MANUFACTURED}
    assert [rows["cloth"][f"q{i}"] for i in range(5)] == [0.1, 0.1, 0.1, 0.1, 0.5] and rows["cloth"]["top"] == 2.0
    assert rows["cloth"]["mean"] == pytest.approx((0.8 + 0.5 + 2.0) / 10)
    assert rows[re_.MANUFACTURED]["mean"] == pytest.approx(rows["cloth"]["mean"]) and rows[re_.RAW]["mean"] == pytest.approx(0.3)
    assert rows[re_.ALL]["mean"] == pytest.approx((30 * 0.33 + 10 * 0.3) / 40)
    series = rg.efficiency_series([bands, bands.clear()])
    assert series["cloth"]["bands"] == [[0.1, 0.1, 0.1, 0.1, 0.5], None] and series["wool"]["mean"] == [0.3, None]


def test_the_logistics_bonus_is_the_blueprints() -> None:
    import re

    found = {}
    for path in (ROOT / "blueprints" / "accepted").rglob("*.yml"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"^logistics:", text, re.M) and (match := re.search(r"raw_modifier\s*=\s*\{[^}]*?local_market_access\s*=\s*([\d.]+)", text)):
            found[path.stem] = float(match.group(1))
    assert len(found) >= 9 and set(found.values()) == {re_.ACCESS_PER_LOGISTICS_LEVEL}, found


def test_the_goods_page_shows_production_efficiency() -> None:
    from prosper_or_perish_constructor.run_report_goods_page import goods_page_html

    page = goods_page_html("Run x", (1337, 1400))
    assert "<button type=button>Production efficiency</button>" in page and "efficiencyView(e.eff)" in page
    assert "id=efftable" in page and "efficiencyTable()" in page and "gainOf(t)" in page
