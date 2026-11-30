"""The start investment report: what the game-start buildings are worth and how evenly the gold is spread."""

import polars as pl
import pytest

from prosper_or_perish_constructor.worldbuilder import start_investment as si

SETUP = """
# a comment with a brace {
locations = { a = { rank = town } }
building_manager = {
	castle = {
		tag = AAA
		level = 2
		location = a
	}
	wheat_farm = { tag = BBB level = 3 location = b }
	granary = { tag = BBB location = b }   # no level: one
}
"""

CATALOG = pl.DataFrame({
    "building_type": ["castle", "wheat_farm", "granary"],
    "base_price": [100.0, 10.0, 50.0],
    "increase_per_level_cost": [None, 0.5, 0.0],
    "price_basis": ["explicit", "explicit", "first_age"],
    "investment_category": ["military", "food_farms", "food_service"],
})


def test_setup_rows_are_read_from_the_building_manager_block() -> None:
    rows = si.parse_buildings(SETUP)
    assert [(r["building_type"], r["owner"], r["level"], r["location_tag"]) for r in rows] == [
        ("castle", "AAA", 2.0, "a"), ("wheat_farm", "BBB", 3.0, "b"), ("granary", "BBB", 1.0, "b"),
    ]


def test_levels_are_valued_at_list_price_with_the_level_cost() -> None:
    rows = pl.DataFrame([{**r, "source": "script"} for r in si.parse_buildings(SETUP)])
    gold = dict(zip(*si.valued(rows, CATALOG).select("building_type", "gold")))
    # castle 2 x 100; farm 10 x (3 + 0.5 x 3 x 2 / 2) = 45; granary 50
    assert gold == {"castle": 200.0, "wheat_farm": 45.0, "granary": 50.0}
    unknown = si.valued(pl.DataFrame([{"building_type": "new", "owner": "AAA", "level": 1.0, "location_tag": "a", "source": "script"}]),
                        CATALOG)
    assert unknown["unknown_type"].to_list() == [True] and unknown["gold"][0] > 0


def test_location_table_splits_sources_and_counts_per_1000_people() -> None:
    buildings = pl.DataFrame({
        "location_tag": ["a", "a", "b"], "source": ["script", "setup", "script"], "gold": [30.0, 70.0, 10.0],
        "food": [True, False, False], "level": [3.0, 1.0, 1.0],
    })
    locations = pl.DataFrame({"location_tag": ["a", "b", "c"], "region": ["x", "x", "y"], "owner": ["AAA", "AAA", None],
                              "population_k": [10.0, 5.0, 0.0]})
    table = si.location_table(buildings, locations).sort("location_tag")
    assert table["gold_script"].to_list() == [30.0, 10.0, 0.0]
    assert table["gold_script_food"].to_list() == [30.0, 0.0, 0.0]
    assert table["gold_total"].to_list() == [100.0, 10.0, 0.0]
    assert table["script_per_1000"].to_list() == [3.0, 2.0, None]        # a location without people has no rate
    region = si.grouped(table, "region").filter(pl.col("region") == "x").row(0, named=True)
    assert region["gold_script"] == 40.0 and region["script_per_1000"] == pytest.approx(40 / 15)
    assert region["script_share"] == pytest.approx(40 / 110)
    assert si.grouped(table, "owner")["owner"].to_list() == ["AAA"]      # unowned land has no country row


def test_concentration_is_even_for_equal_shares_and_high_for_one_holder() -> None:
    even = pl.DataFrame({"population_k": [10.0] * 10, "gold_script": [5.0] * 10})
    assert si.concentration(even)["gini_over_people"] == pytest.approx(0.0, abs=1e-9)
    assert si.concentration(even)["top_10pct_people_hold"] == pytest.approx(0.1)
    one = pl.DataFrame({"population_k": [10.0] * 10, "gold_script": [50.0] + [0.0] * 9})
    result = si.concentration(one)
    assert result["top_10pct_people_hold"] == 1.0 and result["gini_over_people"] == pytest.approx(0.9)
    assert si.concentration(pl.DataFrame({"population_k": [1.0], "gold_script": [0.0]})) == {}
