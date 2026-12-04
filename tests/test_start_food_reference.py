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
        serfdom_by_owner={"AAA": 0.8}, country_lines={"AAA": {"peasants": -0.2}},
        winter={"normal": {"peasants": 0.25, "slaves": 0.2}}, winter_by_climate={"ha1300_climate_continental_monsoon": "normal"},
        winter_share=0.25)
    types = {"peasants": 80.0, "slaves": 20.0}
    rates = {"peasants": 1.0, "slaves": 0.5}
    # land 50 k, 100 k people, 60 k idle peasants: the engine capacity is 50 + 100 - 60 = 90 k (available land, 1 - 100/90 < 0)
    cap = sft.engine_capacity(50.0, 100.0, 60.0)
    assert cap == 90.0
    parts = terms.location(types, rates, pop_k=100.0, capacity_k=200.0, raw_material="goods:wheat", owner="AAA",
                           staffed={"cookshop": 2}, prosperity=0.5, climate="continental_monsoon")
    assert abs(parts["privileges"] - -0.2 * 80) < 1e-9                 # the start privileges' peasant line
    assert abs(parts["winter"] - 0.25 * (0.25 * 80 + 0.2 * 20 * 0.5)) < 1e-9   # a quarter of the year at the winter level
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


def test_held_at_start_follows_requires_and_institutions() -> None:
    """The game hands out a starting advance only along its requires chain and where the country has embraced the
    institutions its allow names (2026-12-04: efficient_logistics needs meritocracy_advance, which needs the
    meritocracy institution; only countries with it in their capital hold it)."""
    from prosper_or_perish_constructor import start_technology as st

    keys = {"meritocracy_advance", "educated_bureaucrats", "efficient_bureaucracy", "efficient_logistics", "windmills"}
    parents = {"educated_bureaucrats": ["meritocracy_advance"], "efficient_bureaucracy": ["educated_bureaucrats"],
               "efficient_logistics": ["efficient_bureaucracy"]}
    level = {"meritocracy_advance": 6, "educated_bureaucrats": 7, "efficient_bureaucracy": 8, "efficient_logistics": 8,
             "windmills": 7}
    needs = {"meritocracy_advance": {"meritocracy"}}
    assert st.held_at_start(keys, parents, level, 8, set(), needs) == {"windmills"}
    assert st.held_at_start(keys, parents, level, 8, {"meritocracy"}, needs) == keys
    assert st.held_at_start(keys, parents, level, 7, {"meritocracy"}, needs) == {"meritocracy_advance",
                                                                                  "educated_bureaucrats", "windmills"}


def test_country_peasant_food_counts_held_advances() -> None:
    from prosper_or_perish_constructor.worldbuilder import start_placement as sp

    advances = {"windmills_advance": -0.05, "efficient_logistics": -0.05}
    levels = {"windmills_advance": 7, "efficient_logistics": 8}
    got = sp.country_peasant_food(0.25, advances, levels, {"FRA": 8, "JAP": 8},
                                  {"FRA": {"windmills_advance"}, "JAP": {"windmills_advance", "efficient_logistics"}})
    assert got == {"FRA": 0.2, "JAP": 0.15}


def test_victuals_start_stock_follows_the_injection() -> None:
    """Day 0 the Taverns buy from the market's start stock: the engine's own (existing months x supply) plus what
    start_market_stock.plan injects (min(months x flow, share x ceiling) - existing months x flow)."""
    from types import SimpleNamespace

    from prosper_or_perish_constructor.worldbuilder.start_simulation import Simulation

    rule = {"months": 4.85, "existing_months": 2.0, "min_amount": 1.0, "input_factor": 0.8, "pop_factor": 0.4,
            "output_factor": 2.4, "ceiling_base": 275.0, "ceiling_per_development": 100.0, "ceiling_share": 0.85}
    sim = SimpleNamespace(stock_rule=rule, base={"centre": {"development": 10.0}})
    # flow = max(0.8 x 100, 2.4 x 5) = 80; 4.85 x 80 = 388 (below 0.85 x 1275); injected 388 - 160 = 228; + 2 x 20
    got = Simulation.victuals_start_stock(sim, "centre", 100.0, 0.0, 5.0, 20.0)
    assert abs(got - (228.0 + 40.0)) < 1e-9
    sim.base["centre"]["development"] = 0.0          # ceiling 275 x 0.85 = 233.75 caps the total
    assert abs(Simulation.victuals_start_stock(sim, "centre", 100.0, 0.0, 5.0, 20.0) - (233.75 - 160.0 + 40.0)) < 1e-9
    sim.stock_rule = dict(rule, inject=False)        # victuals in [start_market_stock] not_goods: the engine's own only
    assert abs(Simulation.victuals_start_stock(sim, "centre", 100.0, 0.0, 5.0, 20.0) - 40.0) < 1e-9
    sim.stock_rule = None
    assert Simulation.victuals_start_stock(sim, "centre", 100.0, 0.0, 5.0, 20.0) == 0.0


def test_victuals_get_no_start_stock() -> None:
    """Start food set 3 (2026-12-04, Jan): the start market stock pass leaves victuals out (``[start_market_stock]
    not_goods``), the generated on_action adds none, and the start food model reads the same list."""
    from prosper_or_perish_constructor import start_market_stock as sms
    from prosper_or_perish_constructor.worldbuilder.start_simulation import victuals_stock_rule

    project = REPO / "constructor.toml"
    assert "victuals" in sms.load_project_config(project).not_goods
    rule = victuals_stock_rule(REPO, project)
    assert rule is not None and rule["inject"] is False
    assert "goods:victuals" not in (REPO / "mod" / "pp" / sms.OUTPUT).read_text(encoding="utf-8-sig")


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
    # winter: the mod's injects on the winter statics and each climate's level (vanilla and the World Builder's)
    assert 0 < terms.winter["mild"]["peasants"] < terms.winter["normal"]["peasants"] < terms.winter["severe"]["peasants"]
    assert terms.winter_level("continental_monsoon") == "normal" and terms.winter_level("subpolar") == "severe"
    assert terms.winter_level("tropical") == "none"


def test_the_country_start_objects_give_food_lines() -> None:
    """The start privileges (noble_serfdom_rights, partial_yield) take peasant and laborer eating off in hundreds of
    countries, and every societal value's Province Food line reaches the countries at their setup positions."""
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root
    from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

    rules = Rules(REPO, REPO / "constructor.toml")
    food = sft.country_food(rules, vanilla_root(REPO, REPO / "constructor.toml"), REPO / "mod" / "pp")
    assert food.sources.get("privilege:partial_yield", 0) > 500
    assert food.sources.get("privilege:noble_serfdom_rights", 0) > 300
    assert sum(1 for lines in food.lines.values() if lines.get("peasants", 0.0) < 0) > 800
    assert len(food.societal_output) > 1500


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
    # with the start privileges, every societal value's Province Food line and winter the rebuild closes on the save
    # within a few points world-wide (7.8 % before them; start_food_reference.UNEXPLAINED)
    assert abs(world["closure_residual"] / world["base"]) < 0.04
    assert world["privileges"] < 0 and world["winter"] > 0
    # the rebuilt base matches the save's own base_food_consumption
    assert abs(world["base"] / world["base_food_consumption"] - 1.0) < 0.03


def test_day0_reference_has_the_start_terms() -> None:
    """The month-1 save (run 14f33d06, 1337.5.2): the start privileges and the Taverns on the start stock are there."""
    ref = sfr.load_reference(REPO, sfr.REFERENCE_DAY0)
    assert ref, f"missing {sfr.REFERENCE_DAY0} (tools/start_food_reference.py --day0)"
    world = ref["World"]
    assert -0.08 < world["privileges"] / world["base"] < -0.02
    assert world["tavern_food"] / world["base"] > 0.02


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
    serfdom within a third (serfdom within 0.8: since 2026-12-04 the rebuild leaves out the 12 pools without a food
    record, Delhi's large slave pools among them, 6.8 M slaves); literacy at most the game's (the model counts the general
    first-age advances only, so it errs low) and at least a quarter of it."""
    world = _comparison()["World"]
    assert abs(_f(world, "model_subsistence_per_idle") / _f(world, "game_subsistence_per_idle") - 1) < 0.02
    for term, tolerance in (("free_land", 0.35), ("rgo_statics", 0.35), ("serfdom", 0.8)):
        model, game = _f(world, f"model_{term}_pct"), _f(world, f"game_{term}_pct") * SET3_FREE_LAND_RATIO.get(term, 1.0)
        assert abs(model / game - 1) < tolerance, (term, model, game)
    literacy = _f(world, "model_literacy_pct") / _f(world, "game_literacy_pct")
    assert 0.25 <= literacy <= 1.05, literacy


# Settled model at the game's share of jobless workers minus the game's rebuilt 1342 balance (prosperity 0, no harvest
# roll, no winter), points of base consumption, as the model achieves it on 0.11 after the second round (2026-12-04:
# W Europe -5.0, E Europe -20.8, MENA -4.5, South Asia +0.2, East Asia -5.7, SE Asia -3.7, Other -17.2, world -5.4).
# Most of what is left is the game's own later state: privileges the AI adopted by 1342 (world 4 points; China enacts
# noble_serfdom_rights in its first month) and the rebuild's Taverns in E Europe and Other (start_food_residual.md
# section 5: it overstates Tavern pools by about 10 points of their base); the bounds hold the model there.
# On the zero-RGO line (the live build, and the build the reference save came from) the model sits further below the
# game: W Europe -14.5, E Europe -23.0, MENA -9.9, South Asia -3.0, East Asia -10.7, SE Asia -9.8, Other -19.0, world
# -10.6 (2026-12-04). That gap is OPEN, not accepted: the bounds cover both lines so a drift beyond today's state fails.
# Start food set 3 (2026-12-04, Jan: base value +35 %, meritocracy and the age advances give back more, available free
# land -0.175 -> -0.05, no victuals start stock) changed the mod's numbers AFTER both reference saves were played, so the
# game side of a term the set moved is no longer the game at today's numbers. The reference is not rebuilt from those
# saves as if nothing changed; instead the game side is moved by the model's own response to the set, measured on 0.11
# with the same build before and after (the model reproduces those terms per person, so the game at today's numbers
# would move about as much): the settled balance at the game's mix (SET3_BALANCE_SHIFT, points of base consumption,
# model after - before), the day-0 country peasant modifier (SET3_DAY0_SHIFT) and the free-land term (world ratio
# after / before). Everything else compares as before. Rebuild the references from saves of a set-3 build to drop these.
SET3_BALANCE_SHIFT = {"W Europe": -3.5, "E Europe": -5.7, "MENA": -4.6, "South Asia": -5.7, "East Asia": -3.2,
                      "SE Asia": -2.3, "Other": -5.1, "World": -4.2}
SET3_DAY0_SHIFT = {"country_modifier": {"W Europe": 6.30, "E Europe": 5.57, "MENA": 5.76, "South Asia": 6.97,
                                        "East Asia": 3.68, "SE Asia": 6.47, "Other": 5.44, "World": 5.52}}
SET3_FREE_LAND_RATIO = {"free_land": round(-1.27 / -4.24, 4)}   # model world free-land term after / before the set
SETTLED_BOUNDS = {"W Europe": (-16.0, 0.0), "E Europe": (-25.0, -14.0), "MENA": (-11.0, 0.0), "South Asia": (-4.0, 4.0),
                  "East Asia": (-12.0, -1.0), "SE Asia": (-11.0, 1.0), "Other": (-22.0, -12.0), "World": (-12.0, -2.0)}
# Day 0 against the month-1 save, per term (points of base consumption, model - game). The start privileges match
# within a point except East Asia (China's first-month noble_serfdom_rights); the country peasant modifier and
# Provisioning run a little low because the save's pops are after the laborer trim (more peasants per unit of base).
DAY0_TERM_BOUNDS = {"privileges": 1.5, "country_modifier": 3.0, "provision_food": 3.5}
DAY0_TERM_EXCEPTIONS = {("East Asia", "privileges"): 8.0, ("World", "privileges"): 3.0}


def test_model_balance_at_the_games_class_mix_stays_near_the_game() -> None:
    """The settled budget at the game's share of jobless workers against the game's rebuilt 1342 balance, per region
    within ``SETTLED_BOUNDS`` (the game side moved by ``SET3_BALANCE_SHIFT``)."""
    rows = _comparison()
    for region, (low, high) in SETTLED_BOUNDS.items():
        value = _f(rows[region], "at_game_mix_minus_game_pct") - SET3_BALANCE_SHIFT[region]
        assert low <= value <= high, (region, value)


def test_day0_terms_follow_the_month1_save() -> None:
    """The day-0 budget's privileges, country peasant modifier and Provisioning per unit of base consumption against
    the month-1 save (run 14f33d06), per region within ``DAY0_TERM_BOUNDS``."""
    rows = _comparison()
    if "day0_privileges_minus_game0_pct" not in rows["World"]:
        pytest.skip("no day-0 reference in the last build's comparison")
    for region in (*sft.REGIONS, "World"):
        for term, bound in DAY0_TERM_BOUNDS.items():
            value = _f(rows[region], f"day0_{term}_minus_game0_pct") - SET3_DAY0_SHIFT.get(term, {}).get(region, 0.0)
            assert abs(value) <= DAY0_TERM_EXCEPTIONS.get((region, term), bound), (region, term, value)


def test_start_holdings_advance_files_are_stage_inputs() -> None:
    """Every mod advance file that writes a level, requires, allow, age or a peasant food / literacy line into a
    first-age advance is a stage input (cli.START_HOLDINGS_ADVANCE_FILES): the advances a country holds at the start
    depend on them, and the rest of the advance folder stays out so that its edits do not rerun the start setup."""
    from prosper_or_perish_constructor import start_technology as st
    from prosper_or_perish_constructor.cli import START_HOLDINGS_ADVANCE_FILES
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    mod = REPO / "mod" / "pp"
    first = set(st.first_age(st.effective_advances(vanilla_root(REPO, REPO / "constructor.toml"), mod)))
    keys = {"requires", "allow", "potential", st.LEVEL_KEY, "age", "global_peasants_food_consumption",
            "global_max_literacy", "global_peasants_max_literacy"}
    writers = set()
    for path in sorted((mod / st.ADVANCES_DIR).glob("*.txt")):
        for stmt in st.parse_statements(path.read_text(encoding="utf-8-sig")):
            if stmt.key and stmt.is_block and st._mode(stmt.key)[1] in first and any(s.key in keys for s in stmt.value):
                writers.add(path.name)
    assert writers <= set(START_HOLDINGS_ADVANCE_FILES), sorted(writers - set(START_HOLDINGS_ADVANCE_FILES))
