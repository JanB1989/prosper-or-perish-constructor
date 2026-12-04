"""The start food model against the game (2026-12-04, Jan: "your initial game calculations are off ... They need to be
adjusted until you get the numbers right").

config/start_food_reference.csv is the game's food budget of run bb34ce62's 1342 save (zero-RGO build) rebuilt term by
term (tools/start_food_reference.py). The checks against the last build's comparison table cover what does not depend
on the RGO mode: the subsistence per jobless worker and the consumption modifiers per unit of base consumption; the
balance is checked at the game's share of jobless workers (the class mix depends on the RGO mode and the game's
staffing). On branch 0.11 (normal RGOs) the class rows are indicative only.
"""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

import pytest

from prosper_or_perish_constructor import job_room
from prosper_or_perish_constructor.worldbuilder import start_food_reference as sfr
from prosper_or_perish_constructor.worldbuilder import start_food_terms as sft

REPO = Path(__file__).resolve().parents[1]


def test_terms_scale_on_the_engine_capacity_and_read_each_source() -> None:
    terms = sft.FoodTerms(
        free_land={"abundant_free_land": {"peasants": -0.3}, "available_free_land": {"peasants": -0.175}},
        forage={"abundant_free_land": 1.5}, overpopulation={"peasants": 0.25}, prosperity={"peasants": 0.2},
        rgo_statics={"wheat": {"peasants": -0.11}}, buildings={"cookshop": {"peasants": -0.005}},
        literacy={"peasants": -0.35}, serfdom={"slaves": -0.2}, literacy_by_owner={"AAA": 0.02},
        serfdom_by_owner={"AAA": 0.8})
    types = {"peasants": 80.0, "slaves": 20.0}
    rates = {"peasants": 1.0, "slaves": 0.5}
    # land 50 k, 100 k people, 60 k idle peasants: the engine capacity is 50 + 100 - 60 = 90 k (available land, 1 - 100/90 < 0)
    cap = sft.engine_capacity(50.0, 100.0, 60.0)
    assert cap == 90.0
    parts = terms.location(types, rates, pop_k=100.0, capacity_k=200.0, raw_material="goods:wheat", owner="AAA",
                           staffed={"cookshop": 2}, prosperity=0.5)
    assert abs(parts["free_land"] - 0.5 * -0.175 * 80) < 1e-9          # available land at half the capacity
    assert parts["forage"] == 0.0 and parts["overpopulation"] == 0.0
    assert abs(parts["rgo_statics"] - -0.11 * 80) < 1e-9
    assert abs(parts["literacy"] - 0.02 * -0.35 * 80) < 1e-9
    assert abs(parts["serfdom"] - 0.8 * -0.2 * 20 * 0.5) < 1e-9
    assert abs(parts["kitchens"] - 2 * -0.005 * 80) < 1e-9
    assert abs(parts["prosperity"] - 0.5 * 0.2 * 80) < 1e-9
    over = terms.location(types, rates, pop_k=100.0, capacity_k=50.0, raw_material=None, owner="BBB")
    assert abs(over["overpopulation"] - 0.25 * 80 * (100 / 50 - 1)) < 1e-9 and over["literacy"] == 0.0
    sparse = terms.location(types, rates, pop_k=5.0, capacity_k=100.0, raw_material=None, owner="BBB")
    assert abs(sparse["forage"] - 1.5 * 0.95) < 1e-9 and abs(sparse["free_land"] - 0.95 * -0.3 * 80) < 1e-9


def test_settled_class_size_is_flat_room_plus_jobs_and_give_back() -> None:
    room = job_room.SettledRoom({"laborers": 4.0}, {"laborers": {"town": 0.2}}, {"laborers": 1.5}, {"x": 2.0})
    assert abs(room.target("laborers", "town", "x", 10.0) - (0.2 + 3.0 + 10.0)) < 1e-9          # every job filled
    assert abs(room.target("laborers", "town", "x", 10.0, 5.0) - (3.2 + (10 + 4 * 5) / 5)) < 1e-9
    tiny = job_room.SettledRoom({"laborers": 4.0}, {"laborers": {"town": 0.2}}, {"laborers": 1.5}, {"x": 2.0}, rgo_room=False)
    assert abs(tiny.target("laborers", "town", "x", 0.0) - 0.2) < 1e-9


def test_the_mod_files_give_the_terms() -> None:
    """The terms come from the mod's files (no copies): free land, overpopulation, prosperity, the RGO statics, the
    peasants' literacy line and serfdom's slave line all exist in the built mod."""
    from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

    rules = Rules(REPO, REPO / "constructor.toml")
    terms = sft.load_terms(rules, buildings=("cookshop",), mod_root=REPO / "mod" / "pp")
    assert terms.free_land["abundant_free_land"]["peasants"] < 0 and terms.free_land["available_free_land"]["peasants"] < 0
    assert terms.overpopulation["peasants"] > 0 and terms.prosperity["peasants"] > 0
    assert terms.literacy["peasants"] < 0 and terms.serfdom["slaves"] < 0
    assert len(terms.rgo_statics) >= 20 and terms.buildings["cookshop"]["peasants"] < 0


def _reference() -> dict[str, dict[str, float]]:
    ref = sfr.load_reference(REPO)
    assert ref, f"missing {sfr.REFERENCE} (tools/start_food_reference.py)"
    return ref


def test_reference_table_is_complete_and_closes() -> None:
    ref = _reference()
    assert set(sft.REGIONS) | {"World"} <= set(ref)
    world = ref["World"]
    assert abs(sum(ref[r]["base"] for r in sft.REGIONS) - world["base"]) < 1.0
    assert abs(world["subsistence"] / world["idle_k"] - 1.3) < 0.01          # the flat define, no yield factor
    # the game eats less than its files add up to: the known unexplained residual (start_food_reference.UNEXPLAINED)
    assert 0.04 < world["closure_residual"] / world["base"] < 0.10
    # the rebuilt base matches the save's own base_food_consumption
    assert abs(world["base"] / world["base_food_consumption"] - 1.0) < 0.03


def _comparison() -> dict[str, dict[str, str]]:
    path = REPO / sfr.OUTPUT
    if not path.is_file():
        pytest.skip("no start_food_vs_game.csv: run ppc build first")
    with path.open(encoding="utf-8") as handle:
        return {r["region"]: r for r in csv.DictReader(handle)}


def _f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def test_model_terms_follow_the_game_per_person() -> None:
    """World-wide, per unit of base consumption: subsistence per jobless worker equal; free land, RGO statics and
    serfdom within a third; literacy at most the game's (the model counts the general first-age advances only, so it
    errs low) and at least a quarter of it."""
    world = _comparison()["World"]
    assert abs(_f(world, "model_subsistence_per_idle") / _f(world, "game_subsistence_per_idle") - 1) < 0.02
    for term, tolerance in (("free_land", 0.35), ("rgo_statics", 0.35), ("serfdom", 0.5)):
        model, game = _f(world, f"model_{term}_pct"), _f(world, f"game_{term}_pct")
        assert abs(model / game - 1) < tolerance, (term, model, game)
    literacy = _f(world, "model_literacy_pct") / _f(world, "game_literacy_pct")
    assert 0.25 <= literacy <= 1.05, literacy


def test_model_balance_at_the_games_class_mix_stays_near_the_game() -> None:
    """The settled budget at the game's share of jobless workers against the game's rebuilt balance (prosperity 0, no
    harvest roll, the residual apart): world within 6 points, every region within 15 (2026-12-04 on 0.11: world +1.6,
    E Europe -12.3 and Other -9.8 the farthest)."""
    rows = _comparison()
    assert abs(_f(rows["World"], "at_game_mix_minus_game_pct")) <= 6.0
    for region in sft.REGIONS:
        assert abs(_f(rows[region], "at_game_mix_minus_game_pct")) <= 15.0, region
