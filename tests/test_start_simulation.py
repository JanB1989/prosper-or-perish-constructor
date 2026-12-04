from collections import Counter

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor.worldbuilder import start_placement as sp
from prosper_or_perish_constructor.worldbuilder.start_rules import Rules
from prosper_or_perish_constructor.worldbuilder.start_simulation import setup_counts


def block(text):
    return CList(entries=parse_text(text).entries, items=[])


def rules():
    r = Rules.__new__(Rules)
    r.values = {}
    r.triggers = {}
    r.buildings = {}
    r.unsupported = Counter()
    return r


def test_cap_evaluates_conditions_floor_and_game_bound_semantics():
    r = rules()
    r.values["cap"] = block(
        "add = 1 add = { value = development multiply = 0.12 } if = { limit = { is_coastal = yes } add = 2 } min = 0 max = 5 floor = yes"
    )
    assert r.value("cap", {"development": 10, "is_coastal": False}) == 2
    assert r.value("cap", {"development": 10, "is_coastal": True}) == 4
    assert r.value("cap", {"development": 100, "is_coastal": True}) == 5


def test_unknown_cap_syntax_cannot_grant_building_levels():
    r = rules()
    r.buildings["test"] = block("rural_settlement = yes max_levels = unknown_cap")
    assert r.cap("test", {"location_rank": "rural_settlement"}) == 0
    assert r.unsupported


def test_native_safe_equality_is_evaluated_for_rank_caps():
    r = rules()
    assert r.test(
        parse_text("test = { location_rank ?= location_rank:city }").entries[0].value,
        {"location_rank": "city"},
    )
    assert not r.test(
        parse_text("test = { location_rank ?= location_rank:city }").entries[0].value,
        {"location_rank": "town"},
    )


def test_shared_capacity_counts_other_buildings():
    r = rules()
    r.values["shared"] = block(
        'value = 4 subtract = { value = "location_building_level(building_type:other)" }'
    )
    r.buildings["test"] = block("rural_settlement = yes max_levels = shared")
    assert r.cap("test", {"buildings": {"other": 3}}) == 1


def test_live_waterway_state_changes_cap_without_rebuilding():
    r = rules()
    v = block(
        "value = 1 if = { limit = { any_neighbor_location = { has_variable = pp_navigation_map_state var:pp_navigation_map_state = 4 } } add = 2 }"
    )
    assert (
        r.value(v, {"neighbors": [{"variables": {"pp_navigation_map_state": 2}}]}) == 1
    )
    assert (
        r.value(v, {"neighbors": [{"variables": {"pp_navigation_map_state": 4}}]}) == 3
    )


def test_worker_pool_cannot_double_use_farm_workers_or_create_nobles():
    start = sp.StartConfig(peasant_work_share=0.6, laborer_conversion_share=0.5)
    pool = sp._Workers([sp.Pop("peasants", 10, "a", "r")], start)
    conversions = []
    pool.take(6, 1, "peasants", "x", conversions)       # the whole work share (60 %) staffs farms
    assert pool.levels(5, 1, "laborers") == 4           # conversions only get the peasants that are left
    assert pool.levels(1, 0.001, "nobles") == 0
    pool.take(4, 1, "laborers", "x", conversions)
    assert pool.levels(1, 1, "laborers") == 0


def test_worker_conversion_uses_multiple_cultures_without_understaffing():
    pool = sp._Workers(
        [sp.Pop("peasants", 2, "a", "r"), sp.Pop("peasants", 2, "b", "r")],
        sp.StartConfig(peasant_work_share=1, laborer_conversion_share=1),
    )
    conversions = []
    pool.take(3, 1, "laborers", "x", conversions)
    assert sum(c.size_k for c in conversions) == 3
    assert {c.culture for c in conversions} == {"a", "b"}


def test_conversion_spanning_identical_pop_rows_preserves_total():
    text = "locations = {\nx = {\n define_pop = { type = peasants size = 1 culture = a religion = r }\n define_pop = { type = peasants size = 2 culture = a religion = r }\n}\n}\n"
    result = sp.parse_pops(
        sp.apply_conversions(
            text, [sp.PopConversion("x", "peasants", "laborers", 2.5, "a", "r")]
        )
    )["x"]
    assert sum(p.size_k for p in result) == 3
    assert sum(p.size_k for p in result if p.type == "laborers") == 2.5


def test_multiline_setup_counts_and_ranks_are_not_lost(tmp_path):
    root = tmp_path / "game/main_menu/setup/1337"
    root.mkdir(parents=True)
    p = root / "07_cities_and_buildings.txt"
    p.write_text(
        "locations = { alpha = { rank = city } }\nbuilding_manager = { farm = {\n location = alpha\n level = 3\n tag = SWE\n} }"
    )
    assert setup_counts(p)["alpha"]["farm"] == 3
    assert sp.load_ranks(tmp_path, tmp_path / "absent") == {"alpha": "city"}


def test_initial_placements_do_not_spend_on_start_navigation_bonus():
    r = rules()
    r.buildings["victualling_yard"] = block("rural_settlement = yes max_levels = cap")
    r.values["cap"] = block(
        "value = 2 if = { limit = { any_neighbor_location = { has_variable = pp_navigation_map_state } } add = 5 }"
    )
    ctx = {"neighbors": [{"variables": {"pp_navigation_map_state": 1}}]}
    assert r.cap("victualling_yard", ctx) == 7
    assert r.cap("victualling_yard", {**ctx, "initializing": True}) == 2


def test_sanitized_setup_preserves_foreign_building_owner(tmp_path):
    from prosper_or_perish_constructor.worldbuilder.start_simulation import (
        write_vanilla,
    )

    doc = parse_text(
        "locations = { port = { rank = town town_setup = old } } building_manager = { trade_office = { location = port tag = HSA level = 3 } }"
    )
    (tmp_path / "main_menu/setup/1337").mkdir(parents=True)
    write_vanilla(
        doc,
        {"port": Counter({"trade_office": 2, "temple": 1})},
        {"port": "DAN"},
        tmp_path,
    )
    output = (tmp_path / "main_menu/setup/1337/07_cities_and_buildings.txt").read_text(
        encoding="utf-8-sig"
    )
    assert "tag = HSA" in output and "town_setup" not in output
    assert (
        setup_counts(tmp_path / "main_menu/setup/1337/07_cities_and_buildings.txt")[
            "port"
        ]["trade_office"]
        == 2
    )


def budget_simulation():
    """A surplus donor, a needy town, and an isolated needy province."""
    from collections import defaultdict
    from types import SimpleNamespace

    from prosper_or_perish_constructor.worldbuilder.start_food_model_v2 import FoodModelConfig
    from prosper_or_perish_constructor.worldbuilder.start_simulation import Simulation

    sim = Simulation.__new__(Simulation)
    sim.rules = rules()
    sim.rules.subsistence = 1.5
    for key in ("purveyors_store", "tavern"):
        sim.rules.buildings[key] = block("town = yes max_levels = 10")
    sim.start = sp.StartConfig(processors={}, food_target_ratio=1.1)
    sim.cfg = SimpleNamespace(raw={})
    # food capacity 20 per 1,000 pops: every pool's store can reach the export band
    sim.food_model = FoodModelConfig(capacity={"per_development": 0.0, "per_population_k": 20.0, "per_location": 0.0, "rank": {}})
    sim.pops = {
        "donor": [sp.Pop("peasants", 300, "a", "r"), sp.Pop("nobles", 0.01, "a", "r")],
        "town": [sp.Pop("clergy", 30, "a", "r"), sp.Pop("nobles", 0.01, "a", "r")],
        "isolated": [sp.Pop("clergy", 30, "a", "r"), sp.Pop("nobles", 0.01, "a", "r")],
    }
    sim.owners = {t: "AAA" for t in sim.pops}
    sim.locations = {t: {"region": "test"} for t in sim.pops}
    sim.groups = {("AAA", t): [t] for t in sim.pops}
    sim.catchments = {
        g: ("isolated" if g[1] == "isolated" else "shared") for g in sim.groups
    }
    sim.attrs = {}
    sim.food = {"peasants": 0.5, "clergy": 2, "nobles": 2, "laborers": 1}
    sim.counts = defaultdict(Counter)
    sim.raw = {}
    sim.conversions = []
    sim.placements = []
    sim.rejections = Counter()
    sim.trimmed = []
    sim.audit = []
    sim.numbers = {
        "purveyors_store": {
            "employment_size": 0.001,
            "pop_type": "nobles",
            "local_monthly_food": -60,
        },
        "tavern": {
            "employment_size": 0.001,
            "pop_type": "nobles",
            "local_monthly_food": 60,
        },
        "cookshop": {
            "employment_size": 1,
            "pop_type": "laborers",
            "local_monthly_food": 0,
        },
    }
    sim.base = {
        t: {
            "location_rank": "town",
            "population": sum(p.size_k for p in pops),
            "modifiers": {"local_population_capacity": 1000},
        }
        for t, pops in sim.pops.items()
    }
    sim.workers()
    return sim


def test_trade_conserves_food_and_keeps_donor_reserve_and_catchment_boundary():
    sim = budget_simulation()
    # the store packer conserves province food; the harbour Yard ships in grain, so its food does not balance here
    sim.rules.buildings["grange"] = sim.rules.buildings.pop("purveyors_store")
    sim.numbers["grange"] = sim.numbers.pop("purveyors_store")
    before = sim.budgets()
    sim.place()
    after = sim.budgets()
    # the town needs 60 x 1.1 = 66 food: two import levels of 60, whose 3 victuals (its gap / 20 food per victual) the
    # donor's Granges must supply x 1.1 -> Grange levels; the isolated province's market has no victuals
    assert sim.counts["donor"]["grange"] == 2
    assert sim.counts["town"]["tavern"] == 2
    assert sim.counts["isolated"]["tavern"] == 0
    assert abs(sum(r["supply"] for r in before.values()) - sum(r["supply"] for r in after.values())) < 1e-9
    assert after[("AAA", "donor")]["coverage"] >= 1.1
    assert after[("AAA", "town")]["shortfall"] == 0 < before[("AAA", "town")]["shortfall"]
    assert sim.verify() == 2


def test_staffed_production_subtracts_lost_subsistence():
    sim = budget_simulation()
    sim.numbers["farm"] = {
        "employment_size": 1,
        "pop_type": "peasants",
        "local_monthly_food": 1.5,
    }
    before = sim.budgets()[("AAA", "donor")]["supply"]
    sim.staffed["donor"]["farm"] = 5
    assert sim.budgets()[("AAA", "donor")]["supply"] == before


def test_clamp_removes_levels_when_live_cap_falls():
    sim = budget_simulation()
    sim.counts["donor"]["purveyors_store"] = 15
    sim.clamp()
    assert sim.counts["donor"]["purveyors_store"] == 10
    assert sim.trimmed == [
        {"location": "donor", "building": "purveyors_store", "before": 15, "after": 10}
    ]


def test_additional_setup_preserves_nonbuilding_sections_and_foreign_owners(tmp_path):
    from prosper_or_perish_constructor.worldbuilder.start_simulation import write_setup

    doc = parse_text(
        "religion_manager = { catholic = { value = 7 } } building_manager = { seat = { location = x tag = PAP level = 2 } }"
    )
    path = tmp_path / "religion.txt"
    write_setup(doc, {"x": Counter({"seat": 1})}, {"x": "FRA"}, path)
    output = parse_text(path.read_text(encoding="utf-8-sig"))
    from eu5gameparser.clausewitz.serializer import render_value

    assert render_value(output.values("religion_manager")[0]) == render_value(
        doc.values("religion_manager")[0]
    )
    assert "tag = PAP" in path.read_text()
    assert setup_counts(path)["x"]["seat"] == 1


def test_every_city_gets_a_tavern_even_without_workers_or_yards():
    """Every city that is a province capital (Taverns stand only there since 2026-10-01); other cities are skipped."""
    sim = budget_simulation()
    sim.base["town"]["location_rank"] = "city"
    sim.base["isolated"]["location_rank"] = "megalopolis"
    sim.base["donor"]["location_rank"] = "city"
    sim.base["town"]["is_province_capital"] = True
    sim.base["isolated"]["is_province_capital"] = True
    sim.base["donor"]["is_province_capital"] = False
    sim.rules.buildings["tavern"] = block(
        "city = yes megalopolis = yes max_levels = 10"
    )
    sim.pools["isolated"].existing["nobles"] = 0
    before = sim.budgets()
    sim.ensure_city_taverns({})
    assert sim.counts["town"]["tavern"] == 1
    assert sim.counts["isolated"]["tavern"] == 1
    assert sim.counts["donor"]["tavern"] == 0
    assert sim.city_tavern_minimum["not_capital"] == ["donor"]
    assert sim.budgets() == before
    assert sim.city_tavern_minimum["added"] == 2
    sim.ensure_city_taverns({})
    assert sim.city_tavern_minimum["added"] == 0
    assert sim.verify() == 2


def test_city_tavern_minimum_skips_a_city_whose_pool_meets_the_food_target():
    """2026-12-05 (Jan): the city minimum is a food-only Tavern; a city whose pool already feeds itself to the target
    gets none (listed under ``fed``), a city whose pool is below it still does."""
    sim = budget_simulation()
    for tag in ("donor", "town"):
        sim.base[tag]["location_rank"] = "city"
        sim.base[tag]["is_province_capital"] = True
    sim.rules.buildings["tavern"] = block("city = yes megalopolis = yes max_levels = 10")
    need = sim.food_need()
    assert need[("AAA", "donor")] == 0 < need[("AAA", "town")]
    sim.ensure_city_taverns({})
    assert sim.counts["donor"]["tavern"] == 0 and sim.city_tavern_minimum["fed"] == ["donor"]
    assert sim.counts["town"]["tavern"] == 1


def village_simulation():
    """budget_simulation with fishing and forest villages (2.5 net food a level after the peasant's 1.5 subsistence)
    and a small pool just below the target."""
    sim = budget_simulation()
    for key in ("fishing_village", "forest_village"):
        sim.rules.buildings[key] = block("town = yes rural_settlement = yes max_levels = 10")
        sim.numbers[key] = {"employment_size": 1, "pop_type": "peasants", "local_monthly_food": 4.0}
    # 10k peasants (15 food) and 5k clergy: eats 15, target 16.5 -> one village level (2.5) meets it
    sim.pops["village"] = [sp.Pop("peasants", 10, "a", "r"), sp.Pop("clergy", 5, "a", "r")]
    sim.owners["village"] = "AAA"
    sim.locations["village"] = {"region": "test"}
    sim.groups[("AAA", "village")] = ["village"]
    sim.catchments[("AAA", "village")] = "shared"
    sim.base["village"] = {"location_rank": "town", "population": 15, "modifiers": {"local_population_capacity": 1000}}
    sim.workers()
    return sim


def test_rural_villages_only_in_pools_below_the_food_target_and_only_until_they_meet_it():
    sim = village_simulation()
    before = sim.food_need()
    assert before[("AAA", "donor")] == 0 and 0 < before[("AAA", "village")] < 2.5
    sim.place_rural_villages()
    villages = ("fishing_village", "forest_village")
    # the donor feeds itself far beyond the target: no food-only level, though it has the peasants and the room
    assert sum(sim.counts["donor"][k] for k in villages) == 0
    # the short pool gets exactly the one level that brings it to the target
    assert sum(sim.counts["village"][k] for k in villages) == 1
    assert sim.food_need()[("AAA", "village")] == 0
    assert sim.rural_villages["levels"] == 1


def test_no_food_only_start_building_lands_in_a_pool_at_the_food_target():
    """The whole placement (villages, food chain, city and short-capital Taverns): a pool that meets the target
    before the food rules gets none of their buildings; the pools below it are brought to it where the rules can."""
    sim = village_simulation()
    sim.base["donor"]["location_rank"] = "city"
    sim.base["donor"]["is_province_capital"] = True
    sim.rules.buildings["tavern"] = block("town = yes city = yes rural_settlement = yes max_levels = 10")
    sim.rules.buildings["cookshop"] = block("town = yes city = yes rural_settlement = yes max_levels = 10")
    sim.place()
    food_only = ("fishing_village", "forest_village", "cookshop", "tavern")
    assert sum(sim.counts["donor"][k] for k in food_only) == 0
    assert sim.food_need()[("AAA", "village")] == 0
    stages = sim.food_stages
    assert list(stages) == ["setup", "goods", "villages", "deficit", "city_taverns", "short_taverns", "granaries"]
    assert stages["setup"]["World"]["pools_below_target"] >= stages["granaries"]["World"]["pools_below_target"]


def test_budget_counts_province_food_of_staffed_levels_unscaled():
    sim = budget_simulation()
    sim.numbers["farm"] = {"employment_size": 1, "pop_type": "peasants", "local_monthly_food": 1.5}
    sim.province_food = {"farm": 0.96}
    before = sim.budgets()[("AAA", "donor")]["supply"]
    sim.staffed["donor"]["farm"] = 5
    assert abs(sim.budgets()[("AAA", "donor")]["supply"] - (before + 5 * 0.96)) < 1e-9


def crop_simulation():
    """budget_simulation plus two rural crop locations with a fake crop plan (weights and availability)."""
    from prosper_or_perish_constructor.worldbuilder import crop_allocation as ca

    sim = budget_simulation()
    farm = "rural_settlement = yes max_levels = 10"
    for key in ("wheat_farm", "rice_farm", "cattle_farm", "maize_farm", "potato_farm"):
        sim.rules.buildings[key] = block(farm)
    sim.rules.buildings["millet_farm"] = block("rural_settlement = yes max_levels = 1")          # refuses its second level
    sim.rules.buildings["legume_farm"] = block("rural_settlement = yes max_levels = legume_cap")
    sim.rules.values["legume_cap"] = block("value = 10 if = { limit = { location_tag = farm_b } value = 2 }")
    sim.rules.buildings["olive_farm"] = block(farm + " location_potential = { climate = mediterranean }")
    for key in sim.rules.buildings:
        if key.endswith("_farm"):
            sim.numbers[key] = {"employment_size": 1, "pop_type": "peasants", "local_monthly_food": 1.5}
    for tag, rgo in (("farm_a", "wheat"), ("farm_b", "rice")):
        sim.pops[tag] = [sp.Pop("peasants", 20, "a", "r")]
        sim.owners[tag] = "AAA"
        sim.locations[tag] = {"region": "test", "raw_material": rgo, "vegetation": "farmland"}
        sim.groups[("AAA", tag)] = [tag]
        sim.catchments[("AAA", tag)] = "farms"
        sim.base[tag] = {
            "location_tag": tag,
            "location_rank": "rural_settlement",
            "climate": "oceanic",
            "population": 20,
            "modifiers": {"local_population_capacity": 1000},
        }
    sim.crop_cfg = ca.CropConfig()
    zero = {g: 0.0 for g in sim.crop_cfg.goods}
    sim.crop_weights = {
        # wheat is the RGO (+0.5); olives are heavier but fail their location potential; legumes fall under the floor
        "farm_a": {**zero, "wheat": 1.0, "millet": 1.2, "legumes": 0.5, "olives": 3.0, "livestock": 0.2},
        # rice is the RGO but not native here (unavailable): no bonus, no levels
        "farm_b": {**zero, "wheat": 1.0, "millet": 0.5, "legumes": 1.1, "rice": 3.0, "livestock": 0.1},
    }
    ungated = frozenset({"wheat", "millet", "legumes", "livestock"})
    sim.crop_available = {"farm_a": ungated | {"olives"}, "farm_b": ungated}
    sim.crop_plan = {}
    sim.workers()
    return sim


def test_place_spreads_farm_levels_over_crop_farms_and_gives_refused_levels_to_the_rgo_crop():
    sim = crop_simulation()
    sim.place()
    a, b = sim.counts["farm_a"], sim.counts["farm_b"]
    # farm_a plan: livestock round(0.2 x 6) = 1, wheat (RGO) 3, millet 2; millet stops at its cap of 1 and the
    # refused level goes to the RGO crop's farm
    assert sim.crop_plan["farm_a"] == {"wheat_farm": 3, "millet_farm": 2, "cattle_farm": 1}
    assert (a["wheat_farm"], a["millet_farm"], a["cattle_farm"], a["olive_farm"], a["legume_farm"]) == (4, 1, 1, 0, 0)
    # farm_b plan: legumes 3, wheat 2, livestock 1; legumes stop at 2 there and, the RGO (rice) being unavailable,
    # the refused level goes to the heaviest other candidate that has room (wheat)
    assert sim.crop_plan["farm_b"] == {"legume_farm": 3, "wheat_farm": 2, "cattle_farm": 1}
    assert (b["legume_farm"], b["wheat_farm"], b["cattle_farm"], b["rice_farm"]) == (2, 3, 1, 0)
    for tag in ("farm_a", "farm_b"):
        crop_levels = sum(sim.counts[tag][k] for k in sim.crop_cfg.buildings.values())
        assert crop_levels == sim.start.max_farm_levels_per_location == sum(sim.crop_placed[tag].values())
    assert sim.rejections["millet_farm: cap or gate"] == 1 and sim.rejections["legume_farm: cap or gate"] == 1


def test_crop_placement_stops_when_no_peasants_are_left():
    sim = crop_simulation()
    sim.pops["farm_a"] = [sp.Pop("peasants", 5, "a", "r")]     # 5k x 0.6 work share = 3 staffed levels
    sim.workers()
    sim.place()
    a = sim.counts["farm_a"]
    assert sum(a[k] for k in sim.crop_cfg.buildings.values()) == 3
    # wheat takes its 3 planned levels, millet finds no worker and placing stops (no leftover attempts)
    assert a["wheat_farm"] == 3 and sim.rejections["millet_farm: workers"] == 1
    assert sim.rejections["cattle_farm: workers"] == 0


def test_cattle_takes_at_most_one_fallback_level_and_the_rest_is_not_placed():
    sim = crop_simulation()
    sim.rules.buildings["wheat_farm"] = block("rural_settlement = yes max_levels = wheat_cap")
    sim.rules.values["wheat_cap"] = block("value = 10 if = { limit = { location_tag = farm_a } value = 1 }")
    sim.rules.values["legume_cap"] = block(
        "value = 10 if = { limit = { location_tag = farm_b } value = 2 } else_if = { limit = { location_tag = farm_a } value = 0 }"
    )
    sim.place()
    a = sim.counts["farm_a"]
    # plan wheat 3, millet 2, cattle 1: wheat and millet stop at 1, no other crop has room, cattle gets its planned
    # level plus one fallback level and the last 2 levels are not placed
    assert sim.crop_plan["farm_a"] == {"wheat_farm": 3, "millet_farm": 2, "cattle_farm": 1}
    assert (a["wheat_farm"], a["millet_farm"], a["cattle_farm"], a["legume_farm"]) == (1, 1, 2, 0)
    assert sim.rejections["crop farms: no room"] == 2


# ------------------------------------------------------------------ placement v2 (start_simulation.place_food_chain)
def v2_simulation():
    """One market: a two-location deficit province (a town and a village), a surplus province and a producer of
    victuals (a brewery counted as a configured victuals producer)."""
    sim = budget_simulation()
    sim.pops = {
        "burgh": [sp.Pop("clergy", 40, "a", "r"), sp.Pop("nobles", 0.05, "a", "r")],
        "hamlet": [sp.Pop("peasants", 2, "a", "r"), sp.Pop("nobles", 0.01, "a", "r")],
        "farms": [sp.Pop("peasants", 300, "a", "r"), sp.Pop("nobles", 0.05, "a", "r")],
        "brewery": [sp.Pop("peasants", 1, "a", "r")],
    }
    sim.owners = {t: "AAA" for t in sim.pops}
    sim.locations = {t: {"region": "test"} for t in sim.pops}
    sim.groups = {("AAA", "deficit"): ["burgh", "hamlet"], ("AAA", "surplus"): ["farms"], ("AAA", "brew"): ["brewery"]}
    sim.catchments = {g: "market" for g in sim.groups}
    sim.base = {
        t: {"location_tag": t, "location_rank": "town" if t == "burgh" else "rural_settlement",
            "population": sum(p.size_k for p in pops), "modifiers": {"local_population_capacity": 1000}}
        for t, pops in sim.pops.items()
    }
    for key in ("purveyors_store", "tavern"):
        sim.rules.buildings[key] = block("town = yes rural_settlement = yes max_levels = 10")
    sim.numbers["brewery"] = {"employment_size": 0, "pop_type": "peasants", "local_monthly_food": 0}
    sim.counts["brewery"]["brewery"] = 1
    return sim


def test_deficit_pool_gets_tavern_levels_sized_to_its_need_at_the_province_capital():
    sim = v2_simulation()
    sim.start = sp.StartConfig(processors={}, food_target_ratio=1.1,
                               victuals={"producers": {"brewery": 100.0}, "consumers": {}, "pop_demand_scale": 0.0})
    sim.workers()
    need = sim.budgets()[("AAA", "deficit")]
    assert need["cookshop_levels"] == 0 and need["subsistence"] > 0
    sim.place()
    wanted = -(-(need["demand"] * 1.1 - need["supply"]) // 60)          # ceil(need / 60 food per level)
    assert sim.counts["burgh"]["tavern"] == wanted       # the town is the province capital
    assert sim.counts["hamlet"]["tavern"] == 0
    assert sim.budgets()[("AAA", "deficit")]["coverage"] >= 1.1
    assert sim.counts["farms"]["purveyors_store"] == 0                  # the brewery covers the victuals: no export


def test_market_short_of_victuals_gets_yards_in_its_surplus_pool_and_stays_balanced():
    sim = v2_simulation()
    sim.start = sp.StartConfig(processors={}, food_target_ratio=1.1,
                               victuals={"producers": {"brewery": 1.0}, "consumers": {}, "pop_demand_scale": 0.0})
    sim.workers()
    sim.place()
    assert sim.counts["farms"]["purveyors_store"] >= 1
    assert sim.counts["burgh"]["tavern"] >= 1
    report = sim.victuals["market"]
    assert report["placed_yard_levels"] == sim.counts["farms"]["purveyors_store"]
    assert report["covered"] >= sim.food_model.victuals_target - 1e-9       # per-market victuals balance
    # food is conserved: the Yards' food is what the Taverns move, and both sides keep their reserve
    b = sim.budgets()
    assert b[("AAA", "surplus")]["coverage"] >= 1.1 and b[("AAA", "deficit")]["coverage"] > 1.0


def test_no_province_gets_both_a_tavern_and_a_yard():
    sim = v2_simulation()
    # the surplus province already has an import market (a vanilla setup row): it must not export as well
    sim.counts["farms"]["tavern"] = 1
    sim.start = sp.StartConfig(processors={}, food_target_ratio=1.1,
                               victuals={"producers": {"brewery": 1.0}, "consumers": {}, "pop_demand_scale": 0.0})
    sim.workers()
    sim.place()
    for tags in sim.groups.values():
        yards = sum(sim.counts[t]["purveyors_store"] for t in tags)
        taverns = sum(sim.counts[t]["tavern"] for t in tags)
        assert not (yards and taverns)
    assert sim.counts["farms"]["purveyors_store"] == 0


def test_market_that_cannot_supply_taverns_places_serve_cookshops_instead():
    sim = v2_simulation()
    sim.pops["hamlet"] = [sp.Pop("peasants", 20, "a", "r"), sp.Pop("laborers", 6, "a", "r"), sp.Pop("nobles", 0.01, "a", "r")]
    sim.pops["burgh"] = [sp.Pop("clergy", 40, "a", "r")]   # no noble: the capital cannot staff a Tavern
    sim.base["hamlet"]["population"] = 26.01
    sim.rules.buildings["cookshop"] = block("rural_settlement = yes town = yes max_levels = 10")
    sim.numbers["cookshop"] = {"employment_size": 1, "pop_type": "laborers", "local_monthly_food": 0}
    sim.province_food = {"cookshop": 27.57}
    sim.rgo_k = {"hamlet": 10.0}
    sim.locations["hamlet"] = {"region": "test", "raw_material": "wheat"}
    sim.__dict__["_serve_inputs"] = (frozenset({"wheat"}), 2.0)
    sim.start = sp.StartConfig(processors={}, food_target_ratio=1.1, max_cookshop_levels_per_location=6,
                               victuals={"producers": {}, "consumers": {}, "pop_demand_scale": 0.0})
    sim.workers()
    sim.place()
    assert sim.counts["hamlet"]["cookshop"] > 0
    assert sim.victuals["market"]["serve_cookshop_levels"] + sim.victuals["market"]["fallback_cookshop_levels"] == sim.counts["hamlet"]["cookshop"]


def test_construction_materials_fill_markets_without_supply():
    from types import SimpleNamespace

    sim = v2_simulation()
    sim.rules.buildings["mason"] = block("rural_settlement = yes town = yes max_levels = 5")
    sim.numbers["mason"] = {"employment_size": 1, "pop_type": "peasants", "local_monthly_food": 0}
    sim.locations["farms"] = {"region": "test", "raw_material": "stone"}
    sim.cfg = SimpleNamespace(raw={"start": {"construction_materials": {"margin": 2.0, "goods": {
        "masonry": {"producers": {"mason": 0.5}, "place": ["mason"], "inputs": ["stone"], "construction_per_million_pops": 1000.0,
                    "per_tavern": 0.1, "max_levels_per_location": 5},
        "tools": {"producers": {"tools_guild": 0.2}, "place": ["tools_guild"], "inputs": ["iron"], "construction_per_million_pops": 1.0},
    }}}})
    sim.workers()
    sim.victuals = {}
    sim.place_construction_materials()
    masonry = sim.construction["masonry"]
    # 2 x 1,000 per million pops x 0.343 M pops = 686 masonry wanted; 5 levels per location, 4 locations cap it
    assert masonry["zero_before"] == 1 and masonry["levels_added"]["mason"] == sum(sim.counts[t]["mason"] for t in sim.pops)
    assert masonry["supply_after"] == 0.5 * masonry["levels_added"]["mason"] > 0
    assert sim.construction["tools"]["no_inputs"] == 1 and sim.construction["tools"]["levels_added"] == {}


def test_town_presets_expand_their_copy_from_base_like_the_game():
    # vanilla's named-city presets (florence_city = copy_from italian_city + extra guilds) add to their base; the seed
    # used to count only the extras, so 40 big cities lost their base buildings
    from prosper_or_perish_constructor.worldbuilder.start_simulation import seed_vanilla, town_levels

    towns = {e.key: e.value for e in parse_text(
        "italian_city = { temple = 1 cloth_guild = 2 granary = 2 }\n"
        "florence_city = { copy_from = italian_city cloth_guild = 3 dyes_guild = 1 }\n"
        "loop_a = { copy_from = loop_b temple = 1 }\nloop_b = { copy_from = loop_a granary = 1 }\n").entries}
    assert town_levels(towns, "florence_city") == Counter({"cloth_guild": 5, "temple": 1, "granary": 2, "dyes_guild": 1})
    assert town_levels(towns, "loop_a") == Counter({"temple": 1, "granary": 1})
    assert town_levels(towns, "missing") == Counter()


def test_seed_vanilla_reads_the_bookmark_setup_folder(tmp_path):
    from prosper_or_perish_constructor.setup_layout import SETUP_DIR
    from prosper_or_perish_constructor.worldbuilder.start_simulation import seed_vanilla

    setup = tmp_path / "game" / SETUP_DIR
    setup.mkdir(parents=True)
    (setup / "07_cities_and_buildings.txt").write_text(
        "locations = { florence = { rank = city town_setup = florence_city } }\n"
        "building_manager = { fine_cloth_guild = { tag = FLO level = 3 location = florence } }\n", encoding="utf-8")
    r = rules()
    r.towns = {e.key: e.value for e in parse_text(
        "italian_city = { temple = 1 fine_cloth_guild = 1 }\nflorence_city = { copy_from = italian_city fine_cloth_guild = 2 }\n").entries}
    _, counts = seed_vanilla(tmp_path, r, {"florence": "FLO"})
    assert counts["florence"] == Counter({"fine_cloth_guild": 6, "temple": 1})


def test_start_granaries_fill_short_pools_until_the_store_lasts_the_configured_months():
    from prosper_or_perish_constructor.worldbuilder import start_food_model_v2 as fm
    from prosper_or_perish_constructor.worldbuilder.start_simulation import Simulation

    sim = Simulation.__new__(Simulation)
    sim.food_model = fm.FoodModelConfig(granary_store_months=48.0)
    sim.numbers = {"granary": {"employment_size": 0.25, "pop_type": "laborers"}}
    sim._food_capacity_per_level = {"granary": 600.0}
    groups = {("AAA", "short"): ["village", "town"], ("AAA", "fed"): ["farm"], ("AAA", "capped"): ["hill"], ("BBB", "split"): ["field"]}
    sim.groups = groups
    capitals = {"town", "farm", "hill"}                                  # BBB's part has no known capital
    sim.base = {t: {"population": 9, "is_province_capital": t in capitals} for ts in groups.values() for t in ts}
    budgets = {
        ("AAA", "short"): {"balance": -40.0, "food_capacity": 600.0},    # needs 40 x 48 = 1,920: 600 + 3 levels
        ("AAA", "fed"): {"balance": 10.0, "food_capacity": 100.0},       # no deficit: nothing
        ("AAA", "capped"): {"balance": -20.0, "food_capacity": 0.0},     # needs 2 levels, the capital takes 1
        ("BBB", "split"): {"balance": -5.0, "food_capacity": 0.0},       # short, but no capital: nothing
    }
    sim.budgets = lambda groups=None: budgets
    caps = {"town": 5, "village": 5, "farm": 9, "hill": 1, "field": 5}
    placed = Counter()

    def add(tag, key, wanted=1):
        if placed[tag] >= caps[tag]:
            return 0
        placed[tag] += 1
        return 1

    sim.add = add
    sim.place_granaries()
    # Granaries stand only at the province capital: the town takes all 3, the village none; the hill stops at its cap
    assert placed == Counter({"town": 3, "hill": 1})
    deficit_rule = {k: sim.granary_start[k] for k in ("store_months", "pools_short", "pools_given", "levels", "pools_still_short")}
    assert deficit_rule == {"store_months": 48.0, "pools_short": 3, "pools_given": 2, "levels": 4, "pools_still_short": 2}
    # off at 0 months
    sim.food_model = fm.FoodModelConfig(granary_store_months=0.0, granary_capacity_months=0.0)
    placed.clear()
    sim.place_granaries()
    assert not placed and sim.granary_start["levels"] == 0


def _capacity_granary_sim(budgets, capacity_months, caps=None, min_people=0.0, capital_people=None):
    """A bare Simulation for the second start Granary rule (2026-12-02): the deficit rule off, one capital per pool
    (``capital_people``: thousand people of each pool's capital, default 50)."""
    from prosper_or_perish_constructor.worldbuilder import start_food_model_v2 as fm
    from prosper_or_perish_constructor.worldbuilder.start_simulation import Simulation

    sim = Simulation.__new__(Simulation)
    sim.food_model = fm.FoodModelConfig(granary_store_months=0.0, granary_capacity_months=capacity_months,
                                        granary_capacity_min_people=min_people)
    sim.numbers = {"granary": {"employment_size": 0.05, "pop_type": "laborers"}}
    sim._food_capacity_per_level = {"granary": 600.0}
    sim.groups = {group: [group[1]] for group in budgets}
    people = capital_people or {}
    sim.base = {group[1]: {"is_province_capital": True, "population": people.get(group[1], 50.0)} for group in budgets}
    sim.budgets = lambda groups=None: budgets
    sim.rejections = Counter()
    caps = caps or {}
    placed = Counter()

    def add(tag, key, wanted=1):
        if placed[tag] >= caps.get(tag, 99):
            sim.rejections[key + ": cap or gate"] += 1
            return 0
        placed[tag] += 1
        return 1

    sim.add = add
    return sim, placed


def test_start_granaries_fill_every_pool_up_to_the_capacity_months():
    budgets = {
        # a surplus pool: 100 a month, 24 months = 2,400 against 1,000: 3 levels (1,600, 2,200, 2,800)
        ("AAA", "surplus"): {"balance": 30.0, "food_capacity": 1000.0, "demand": 100.0, "pop_k": 60.0},
        # already at 24 months: nothing
        ("AAA", "full"): {"balance": 5.0, "food_capacity": 2400.0, "demand": 100.0, "pop_k": 30.0},
        # needs 2 levels, its capital takes 1: still below, stopped by the cap
        ("BBB", "capped"): {"balance": 0.0, "food_capacity": 0.0, "demand": 50.0, "pop_k": 10.0},
    }
    sim, placed = _capacity_granary_sim(budgets, 24.0, caps={"capped": 1})
    sim.place_granaries()
    assert placed == Counter({"surplus": 3, "capped": 1})
    g = sim.granary_start
    assert g["levels"] == 0                                   # the deficit rule is off
    assert g["capacity_levels"] == 4 and g["capacity_pools_given"] == 2
    assert g["capacity_pools_below_before"] == 2 and g["capacity_pools_below_after"] == 1
    assert g["capacity_pop_share_below_before"] == 0.7 and g["capacity_pop_share_below_after"] == 0.1
    assert g["capacity_still_below_reasons"] == {"cap or gate": 1}


def test_start_granaries_skip_a_pool_already_at_the_capacity_months():
    budgets = {("AAA", "full"): {"balance": -5.0, "food_capacity": 2500.0, "demand": 100.0, "pop_k": 30.0}}
    sim, placed = _capacity_granary_sim(budgets, 24.0)
    sim.place_granaries()
    assert not placed and sim.granary_start["capacity_levels"] == 0
    assert sim.granary_start["capacity_pools_below_before"] == 0


def test_start_granaries_capacity_rule_leaves_small_capitals_to_the_ai():
    # Jan 2026-12-02: sparsely settled regions start without Granaries; only capitals of min_people thousand or more
    budgets = {
        ("AAA", "city"): {"balance": 30.0, "food_capacity": 1000.0, "demand": 100.0, "pop_k": 60.0},
        ("AAA", "village"): {"balance": 30.0, "food_capacity": 1000.0, "demand": 100.0, "pop_k": 40.0},
    }
    sim, placed = _capacity_granary_sim(budgets, 24.0, min_people=30.0, capital_people={"city": 45.0, "village": 12.0})
    sim.place_granaries()
    assert placed == Counter({"city": 3})
    g = sim.granary_start
    assert g["capacity_pools_small_capital"] == 1 and g["capacity_pools_below_after"] == 1
    assert g["capacity_pop_share_below_after"] == 0.4


def test_start_granaries_capacity_rule_off_at_zero_months():
    budgets = {("AAA", "surplus"): {"balance": 30.0, "food_capacity": 0.0, "demand": 100.0, "pop_k": 60.0}}
    sim, placed = _capacity_granary_sim(budgets, 0.0)
    sim.place_granaries()
    assert not placed and sim.granary_start["capacity_levels"] == 0
