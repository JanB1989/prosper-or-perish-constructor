"""Food building niches (2026-09-25): Cookshop / Public Kitchen feed the locals, the Tavern serves bought-in victuals,
the Victualling Yard packs full province stores into victuals. No negative goods inputs, no export pulse."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from pathlib import Path

from prosper_or_perish_constructor import staple_foods
from prosper_or_perish_constructor.worldbuilder.start_food_model_v2 import FoodModelConfig
from prosper_or_perish_constructor.worldbuilder.start_simulation import Simulation

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"


def _mod_text_files():
    for path in MOD_ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".txt", ".yml", ".gui"}:
            yield path


def test_the_export_pulse_and_its_tally_good_are_gone() -> None:
    offenders = [
        str(path.relative_to(MOD_ROOT))
        for path in _mod_text_files()
        if re.search(r"export_tally|pp_deliver_victuals_exports|victuals_export_delivery", path.read_text(encoding="utf-8-sig", errors="replace"))
    ]
    assert offenders == []


def test_old_building_keys_are_gone_from_the_mod() -> None:
    pattern = re.compile(r"\b(cookery|victuals_market|victuals_market_import)\b|pp_cookery_|pp_victuals_market_")
    offenders = [
        str(path.relative_to(MOD_ROOT))
        for path in _mod_text_files()
        if pattern.search(path.read_text(encoding="utf-8-sig", errors="replace"))
    ]
    assert offenders == []


def test_the_tavern_keeps_food_from_spoiling_like_the_cookshop() -> None:
    # 2026-10-04 (Jan): victuals do not rot, so a serving Tavern cuts store decay as a Cookshop does (staffing-scaled)
    text = (BLUEPRINTS / "tavern.yml").read_text(encoding="utf-8-sig")
    modifier = text.split("    modifier = {", 1)[1].split("}", 1)[0]
    assert "local_food_preservation_efficiency_modifier = 0.04" in modifier


def test_no_blueprint_sells_victuals_as_a_negative_input() -> None:
    enabled = list(BLUEPRINTS.glob("*.yml"))
    offenders = [p.name for p in enabled if re.search(r"^\s*victuals = -", p.read_text(encoding="utf-8-sig"), re.M)]
    assert offenders == []


def test_the_cookshop_line_only_feeds_the_province() -> None:
    # Farm reward (2026-10-03, Jan): thin offset recipes at any store, the food is the flat modifier food alone
    for key in ("cookshop", "public_kitchen"):
        text = (BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8-sig")
        assert "produced = victuals" not in text, key
        assert f"pp_{key}_pottery_jars" not in text and f"pp_{key}_tin_cans" not in text, key   # packing moved away
        assert "produced = local_food" not in text and "daily_fare" not in text, key              # off the store lever
        assert "local_monthly_food = " in text, key                                                # the food
        assert "local_food_preservation_efficiency_modifier = " in text, key
        assert "local_peasants_food_consumption = -" in text, key
        assert "pp_location_stored_months" not in text, key                                        # AI weight: no store terms
        for name, body in re.findall(rf"(pp_{key}_\w+) = \{{([^}}]*)\}}", text, re.S):
            assert "produced = offset" in body, name
            out = float(re.search(r"output = ([\d.]+)", body).group(1))
            cost = sum(float(v) for g, v in re.findall(r"(\w+) = ([\d.]+)", body) if g == "manual_labor")
            assert out > cost, name                                                                 # never below its labour


def test_kitchens_rise_only_in_the_province_capital() -> None:
    # 2026-10-10 (Jan): the province capital only (was towns and up or the capital: every town got the whole cap)
    for key in ("cookshop", "public_kitchen"):
        text = (BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8-sig")
        gate = re.search(r"\ballow = \{(.*?)\n    \t\}", text, re.S)
        assert gate and gate.group(1).split() == ["is_province_capital", "=", "yes"], key
        assert "location_potential = {" not in text, key   # an owner change would delete the building
    assert "obsolete = cookshop" in (BLUEPRINTS / "public_kitchen.yml").read_text(encoding="utf-8-sig")


def test_the_kitchen_cap_is_one_budget_per_province() -> None:
    # 2026-10-10 (Jan): the engine moves province capitals; kitchens left behind keep counting, so a new capital only
    # builds what is left. Whole building levels, not a raw_modifier counter (that one follows input fulfilment).
    caps = (MOD_ROOT / "in_game/common/script_values/pp_building_caps.txt").read_text(encoding="utf-8-sig")
    cap = caps[caps.index("cookshop_max_level = {"):]
    cap = cap[: cap.index("\n}")]
    assert "subtract = {" in cap and "this.cookshop_max_level_pp_building_level_province_kitchens_elsewhere" in cap
    assert 'min = { desc = "BUILDING_LEVEL_WB_MINIMUM" value = 0 }' in cap
    helper = caps[caps.index("cookshop_max_level_pp_building_level_province_kitchens_elsewhere = {"):]
    helper = helper[: helper.index("\n}")]
    assert "value = pp_location_province_kitchen_levels" in helper and "subtract = pp_location_kitchen_levels" in helper
    values = (MOD_ROOT / "in_game/common/script_values/pp_food_building_values.txt").read_text(encoding="utf-8-sig")
    own = values[values.index("pp_location_kitchen_levels = {"):]
    own = own[: own.index("\n}")]
    for key in ("cookshop", "public_kitchen"):
        assert f'"location_building_level(building_type:{key})"' in own
    province = values[values.index("pp_province_kitchen_levels = {"):]
    assert "every_location_in_province = {\n\t\tadd = pp_location_kitchen_levels" in province[: province.index("\n}")]


def test_the_start_planner_gives_a_province_one_kitchen_budget() -> None:
    from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

    rules = Rules(ROOT, ROOT / "constructor.toml")
    capital = {"location_rank": "town", "is_province_capital": True, "buildings": {"cookshop": 2},
               "modifiers": {}, "pp_location_province_farm_levels": 50, "pp_location_province_victualling_yard_levels": 0,
               "pp_location_province_kitchen_levels": 2 + 7}
    # 50 farm levels / 6 = 8 (one per 5 until 2026-11-30), less the 7 kitchen levels left in a former capital
    assert rules.cap("cookshop", capital) == 1
    town = {**capital, "is_province_capital": False}
    assert rules.cap("cookshop", town) == 0


def _method(text, key):
    match = re.search(rf"{key} = \{{([^}}]*)\}}", text, re.S)
    assert match, key
    return {k: float(v) if re.fullmatch(r"-?[\d.]+", v) else v for k, v in re.findall(r"(\w+) = (\S+)", match.group(1))}


def test_the_harbour_yard_ships_grain_and_takes_no_store_food() -> None:
    """The harbour Victualling Yard (2026-09-26; scaled x0.4 on 2026-09-30; no food part since 2026-10-03): burghers,
    a staple shipment slot and the Market gate; no store food, no Provisions slot; food-neutral against the Tavern; no
    packing slot (the grain arrives packed); no food capacity (the Granary's job)."""
    text = (BLUEPRINTS / "victualling_yard.yml").read_text(encoding="utf-8-sig")
    for gone in ("river_barges", "merchantmen", "armed_convoy"):
        assert f"pp_victualling_yard_{gone}" not in text
    assert "victualling_yard_armed_convoy_advance" not in text and "local_monthly_food" not in text
    shipments = [_method(text, f"pp_victualling_yard_{m}_shipment") for m in ("grain", "rice", "millet")]
    assert [next(g for g in ("wheat", "rice", "millet") if g in m) for m in shipments] == ["wheat", "rice", "millet"]
    # 0.932 until the 2026-11-28 food set (Jan: the Yard weaker, about 20 % fewer victuals from the same staples)
    assert all(m["produced"] == "victuals" and m["output"] == 0.825 for m in shipments)   # 0.75 until 2026-12-09
    # 2.33 staples (10.8 food each in the farms' Provisioning since 2026-11-28, 12 before) for 0.75 victuals: 33.6
    # staple food per victual (30 until 2026-11-28, food-neutral against the Tavern; now packing costs about a tenth)
    grain = shipments[0]["wheat"]
    assert abs(grain * 10.8 / 0.825 - 30.53) < 0.05
    # the per-level line on victuals is config/level_scaling.toml's (2026-12-04; a raw +1 % before)
    assert "local_victuals_output_modifier" not in text
    assert "employment_size = 0.4" in text and "pop_type = burghers" in text   # doubled 2026-12-09 (Jan)
    assert "local_food_capacity" not in text and "local_sailors = 0.002" in text
    assert "increase_per_level_cost = 0.25" in text and "{gold = 40}" in text   # 2026-12-09 (Jan)
    assert "free_building_levels" not in text   # supported levels come only from attributes and rank (2026-09-30)
    # 2026-12-12 (Jan): the packing slot is on the Yard too; every packing adds victuals and takes no store food
    for packing, good in (("pottery_jars", "pottery"), ("coopered_barrels", "furniture"), ("tin_cans", "steel")):
        assert re.search(rf"pp_victualling_yard_{packing} = \{{[^}}]*{good} = [0-9.]+[^}}]*produced = victuals", text, re.S)
    grange = (BLUEPRINTS / "grange.yml").read_text(encoding="utf-8-sig")
    assert "unlock_production_method = pp_victualling_yard_tin_cans" in grange
    assert "unlock_production_method = pp_grange_tin_cans" in grange   # the advance moved with the packing slot


def test_the_logistics_caps_are_generated_under_the_new_names() -> None:
    text = (MOD_ROOT / "in_game/common/script_values/pp_victuals_logistics.txt").read_text(encoding="utf-8-sig")
    assert "tavern_max_level = {" in text and "victualling_yard_max_level = {" in text
    assert "victuals_market" not in text
    yard = text[text.index("victualling_yard_max_level = {"):]
    assert "raw_material = goods:" not in yard and "vegetation = farmland" not in yard   # it packs the store, not crops
    # harbour capacity x8 (2026-10-04); the staple ports building-levels modifier (Staple Port +3, Grand +8, on the town
    # right) adds on top, harbour and inland alike
    assert "modifier:harbor_suitability multiply = 8" in yard
    key = "local_victualling_yard_building_levels"
    staple = f"if = {{ limit = {{ modifier:{key} > 0 }} add = {{ desc = PP_VM_CAP_STAPLE_PORT value = modifier:{key} }} }}"
    rights = (MOD_ROOT / "in_game/common/town_rights/pp_town_rights.txt").read_text(encoding="utf-8-sig")
    for right, n in (("staple_port", 3), ("royal_staple_rights", 8)):
        assert re.search(rf"TRY_INJECT:{right} = \{{\s*location_modifier = \{{\s*{key} = {n}\s*\}}", rights)
    types = (MOD_ROOT / "main_menu/common/modifier_type_definitions/pp_building_cap_modifiers.txt").read_text(encoding="utf-8-sig")
    assert f"{key} = {{" in types
    # three branches: harbour site, inland market centre, great waterway alone (2026-11-26, Jan: the Grand Canal)
    assert yard.count(staple) == 3
    waterway = "if = { limit = { pp_victualling_yard_waterway = yes } add = { desc = PP_VM_CAP_WATERWAY value = 3 } }"
    assert yard.split("grange_max_level")[0].count(waterway) == 2   # on top in the harbour and the inland branch
    assert "else_if = { limit = { pp_victualling_yard_waterway = yes } add = { desc = PP_VM_CAP_WATERWAY value = 3 }" in yard
    sites = (MOD_ROOT / "in_game/common/scripted_triggers/pp_victuals_site_triggers.txt").read_text(encoding="utf-8-sig")
    assert "is_in_scripted_geography = scripted_geography:chinese_canal_geography" in sites
    building = (MOD_ROOT / "in_game/common/building_types/zz_pp_victualling_yard.txt").read_text(encoding="utf-8-sig")
    assert "pp_victualling_yard_waterway = yes" in building
    # no upper limit (2026-10-04, Jan)
    assert "PP_VM_CAP_MAXIMUM" not in yard.split("grange_max_level")[0]
    assert f"min = {{ desc = PP_VM_CAP_MINIMUM value = 2 }} {staple}" in yard


def _packer_sim(caps):
    sim = Simulation.__new__(Simulation)
    sim.food_model = FoodModelConfig()
    sim.numbers = {Simulation.YARD: {"local_monthly_food": -20.0}, Simulation.GRANGE: {"local_monthly_food": -60.0}}
    sim.counts = defaultdict(Counter)
    sim.cap = lambda tag, key: caps.get((tag, key), 0)
    sim.order = lambda tags, key: [t for t in tags if caps.get((t, key), 0) > sim.counts[t][key]]

    def add(tag, key, want):
        n = max(0, min(want, caps.get((tag, key), 0) - sim.counts[tag][key]))
        sim.counts[tag][key] += n
        return n

    sim.add = add
    return sim


def test_yard_pools_prefer_harbour_sites_then_well_connected_surplus() -> None:
    caps = {("h", Simulation.YARD): 1, ("r", Simulation.GRANGE): 6, ("i", Simulation.GRANGE): 1}
    sim = _packer_sim(caps)
    sim.groups = {("A", "harbour"): ["h"], ("A", "river"): ["r"], ("A", "inland"): ["i"]}
    budgets = {g: {"demand": 1000.0, "supply": 1400.0, "market_food": 0.0, "capacity_months": 30.0, "yard_levels": 0}
               for g in sim.groups}
    budgets[("A", "inland")]["supply"] = 1500.0          # more surplus, but a smaller cap
    order = [g for g, *_ in sim._yard_pools(list(sim.groups), budgets, 1.1)]
    assert order == [("A", "harbour"), ("A", "river"), ("A", "inland")]


def test_a_harbour_yard_needs_only_spare_food_a_grange_the_surplus_share() -> None:
    caps = {("h", Simulation.YARD): 2, ("h", Simulation.GRANGE): 0, ("c", Simulation.GRANGE): 3}
    sim = _packer_sim(caps)
    sim.groups = {("A", "port"): ["h"], ("A", "farm"): ["c"]}
    # both pools feed themselves by only +15 %: below the Grange's 25 % surplus share, above the target
    budgets = {g: {"demand": 1000.0, "supply": 1150.0, "market_food": 0.0, "capacity_months": 30.0, "yard_levels": 0}
               for g in sim.groups}
    placed = sim._place_yards(list(sim.groups), budgets, 1.1, victuals=6.0)
    assert sim.counts["h"][Simulation.YARD] == 2 and sim.counts["c"][Simulation.GRANGE] == 0
    assert placed == 2


STAPLE_FOODS = set(staple_foods.staple_foods())   # the one list (2026-10-04): staple crops, animals and fruits


def test_every_staple_food_maker_raises_the_cookshop_cap() -> None:
    # 2026-10-03 (Jan): the Cookshop cap counts every staple food maker, not only the crop farms and orchards; the
    # fisheries, flocks, hunting forests and palm groves carry local_pp_staple_levels (farms keep local_pp_farm_levels,
    # which their own spread term reads too). Sheep count although they make wool (Jan: a staple).
    missing, marked = [], set()
    for path in sorted((MOD_ROOT / "in_game/common/building_types").glob("*.txt")):
        text = re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig"))
        pos = 0
        top = re.compile(r"(?:REPLACE:|INJECT:|TRY_INJECT:|REPLACE_OR_CREATE:)?(\w+)\s*=\s*\{")
        while (m := top.search(text, pos)):   # top-level blocks only: the files do not indent building bodies
            depth, i = 1, m.end()
            while depth and i < len(text):
                depth += (text[i] == "{") - (text[i] == "}")
                i += 1
            pos = i
            body = text[m.end():i]
            if re.search(r"always\s*=\s*no", body) and "max_levels = 0" in body:
                continue   # retired (farming_village)
            makes = set(re.findall(r"produced\s*=\s*(\w+)", body)) & STAPLE_FOODS
            # one per standing level on every tier (2026-11-28, Jan: farms built count, not farm land)
            assert not re.search(r"local_pp_(?:farm|staple)_levels = 0\.\d+", body), m.group(1)
            counted = "local_pp_farm_levels = 1" in body or "local_pp_staple_levels = 1" in body
            if counted:
                marked.add(m.group(1))
            if makes and not counted and path.name != "rural_buildings.txt":
                missing.append(f"{m.group(1)} ({', '.join(sorted(makes))})")
    assert missing == []
    assert {"fishing_village", "ocean_fishery", "sheep_farms", "forest_village", "eng_royal_forest",
            "maghreb_palm_irrigation", "wheat_farm", "fruit_orchard"} <= marked
    # the cap counts the whole levels of every building with either marker (food_level_counts.py); the farms' spread
    # term reads only their own marker
    values = (MOD_ROOT / "in_game/common/script_values/pp_food_building_values.txt").read_text(encoding="utf-8-sig")
    block = values[values.index("pp_province_farm_levels = {"):]
    block = block[:block.index("\n}\n")]
    assert "add = pp_location_farm_building_levels" in block and "modifier:" not in block
    counts = (MOD_ROOT / "in_game/common/script_values/pp_food_building_level_counts.txt").read_text(encoding="utf-8-sig")
    # each by its own line or by the one tag pass (2026-12-17), which counts exactly the types carrying the tag
    from prosper_or_perish_constructor import food_level_counts
    tag = food_level_counts.TAGGED["pp_location_farm_building_levels"]
    tags = food_level_counts.tags(MOD_ROOT)
    by_tag = f"has_tag = {tag} }} add = building_level" in counts
    assert all(f"location_building_level(building_type:{key})" in counts
               or (by_tag and tags.get(key) and tag in tags[key]) for key in marked)
    wheat = (MOD_ROOT / "in_game/common/building_types/zz_pp_wheat_farm_tier0.txt").read_text(encoding="utf-8-sig")
    # since 2026-12-16 the crop farms spread by the payback site factor, which counts whole farm levels
    weight = wheat[wheat.index("ai_construct_weight = {"):]
    weight = weight[:weight.index("\n}\n")]
    assert "local_pp_farm_levels" not in weight and "local_pp_staple_levels" not in wheat
    payback = (MOD_ROOT / "in_game/common/script_values/pp_payback_weight.txt").read_text(encoding="utf-8-sig")
    site = payback[payback.index("pp_pb_site_factor = {"):]
    assert "pp_location_farm_building_levels" in site[:site.index("\n}\n")]
