"""Unit tests for the World Builder handover stage (no game files needed)."""

from __future__ import annotations

import json
from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor.location_baseline import apply_location_template_overlay, parse_location_templates_text
from prosper_or_perish_constructor.worldbuilder import buildings as wb_buildings
from prosper_or_perish_constructor.worldbuilder import modifiers as wb_modifiers
from prosper_or_perish_constructor.worldbuilder.contract import Contract, units
from prosper_or_perish_constructor import yaml_io


def _contract(tmp_path: Path) -> Contract:
    meta = {"schema_version": "1.0", "version": "test", "attributes": {"features": ["climate", "fertility"], "reference_classes": {"climate": "continental", "fertility": "moderate"}, "capacity_percent_per_point": 0.01}}
    rows = pl.DataFrame({
        "attribute": ["reference", "climate", "fertility"], "value": ["intercept", "arid", "high"], "capacity_people": [20000.0, -9000.0, 2400.0],
        "game_key": ["", "arid", "ha1300_fertility_is_high"], "output_wheat": [0.05, -0.2, 0.12], "output_incense": [-0.1, 0.4, None],
    })
    types = pl.DataFrame({"building": ["clearing"], "unit_people_per_level": [5200.0], "level_limit": [20], "gate_json": ['[{"climate": ["arid", "continental"]}]'],
                          "cap_equation_json": [json.dumps({"base_levels": 2, "levels_per_development_point": 0.03, "class_terms": [{"attribute": "climate", "value": "arid", "levels": 1}, {"attribute": "fertility", "value": "high", "levels": 2}]})]})
    lb = pl.DataFrame({"location_tag": ["a", "b"], "building": ["clearing", "clearing"], "starting_levels": [3, 0], "cap_at_start": [3, 1], "cap_at_reference_development": [4, 2]})
    lt = pl.DataFrame({"location_tag": ["a", "b"], "attribute_flat_people": [11000.0, 22400.0], "starting_target_people": [30000.0, 25000.0], "maximum_target_people": [40000.0, 30000.0], "development": [20.0, 40.0]})
    la = pl.DataFrame({"location_tag": ["a", "b"], "climate": ["arid", "continental"], "fertility": ["moderate", "high"]})
    floors = pl.DataFrame({"location_tag": ["a"], "good": ["incense"], "predicted": [-0.4], "target": [None], "reason": ["predicted below floor -0.2"]})
    return Contract(root=tmp_path, meta=meta, attribute_rows=rows, building_types=types, location_buildings=lb, location_targets=lt, location_attributes=la, goods_floor=floors)


def test_units_and_class_rows_fold_intercepts_into_climate_only(tmp_path):
    c = _contract(tmp_path)
    assert units(5200) == 5.2
    rows = wb_modifiers.class_rows(c)
    assert rows[("climate", "arid")]["local_population_capacity"] == units(20000 - 9000)
    assert rows[("climate", "arid")]["local_wheat_output_modifier"] == -0.15      # -0.2 + the wheat intercept 0.05
    assert rows[("climate", "arid")]["local_incense_output_modifier"] == 0.3      # 0.4 + the incense intercept -0.1
    assert rows[("climate", "continental")] == {"local_population_capacity": 20.0, "local_wheat_output_modifier": 0.05, "local_incense_output_modifier": -0.1}
    assert rows[("fertility", "high")] == {"local_population_capacity": 2.4, "local_wheat_output_modifier": 0.12}   # no intercept off climate


def test_parse_class_capacity_reads_vanilla_values_and_legacy_effects(tmp_path):
    defs = tmp_path / "00_default.txt"
    defs.write_text("arid = {\n\tcolor = x\n\tlocation_modifier = {\n\t\tlocal_population_capacity_modifier = 0.50\n\t\tlocal_food_decay = 0.001\n\t\tlocal_monthly_food_modifier = -0.33\n\t}\n}\nfarmland = {\n\tlocation_modifier = { local_population_capacity = 100 }\n}\n", encoding="utf-8")
    found = wb_modifiers.parse_class_capacity([defs])
    assert found["arid"] == {"local_population_capacity_modifier": 0.5, "local_monthly_food_modifier": -0.33} and found["farmland"] == {"local_population_capacity": 100.0}
    legacy = tmp_path / "climates.txt"
    legacy.write_text("TRY_INJECT:arid = {\n\tlocation_modifier = {\n\t\tlocal_population_capacity_modifier = -0.5\n\t\tlocal_monthly_food_modifier = 0.33\n\t\tfree_building_levels = -6\n\t}\n}\n", encoding="utf-8")
    assert wb_modifiers.parse_legacy_effects(legacy) == {"arid": {"free_building_levels": "-6"}}   # food never inherited


def test_cap_script_value_and_gate_use_game_keys(tmp_path):
    c = _contract(tmp_path)
    eq = json.loads(c.building_types["cap_equation_json"][0])
    text = wb_buildings.cap_script_value(c, "land_clearance", eq, 1.0, 20)
    assert "limit = { climate = arid }" in text and "limit = { has_location_modifier = pp_wb_fertility_high }" in text
    assert "value = development" in text and "multiply = 0.03" in text and 'max = { desc = "BUILDING_LEVEL_WB_MAXIMUM" value = 20 }' in text
    assert wb_buildings.gate_trigger(c, [{"climate": ["arid", "continental"]}]) == ["OR = { climate = arid climate = continental }"]
    assert wb_buildings.gate_trigger(c, []) == ["always = yes"]
    assert wb_buildings.trigger_for(c, "river_level", "0") == "has_river = no"
    # river size as a modifier value: has_location_modifier does not see the engine's own river statics
    assert wb_buildings.trigger_for(c, "river_level", "3") == "pp_wb_river_size_3 = yes"


def test_empty_gate_writes_no_always_yes():
    body = "    max_levels = 1\n    location_potential = {\n      always = yes\n    }\n    modifier = {\n    }\n"
    # beside other conditions (a niche lock) the empty gate adds nothing; alone the block goes (buildable everywhere)
    locked = wb_buildings._set_location_potential(body, ["dominant_culture ?= culture:x", "always = yes"])
    assert "location_potential = {\n      dominant_culture ?= culture:x\n    }" in locked and "always" not in locked
    assert wb_buildings._set_location_potential(body, ["always = yes"]) == "    max_levels = 1\n    modifier = {\n    }\n"


def test_cap_terms_of_one_exclusive_attribute_chain_with_else_if(tmp_path):
    c = _contract(tmp_path)
    eq = {"base_levels": 1, "levels_per_development_point": 0, "class_terms": [
        {"attribute": "climate", "value": "arid", "levels": 1}, {"attribute": "climate", "value": "tropical", "levels": 0},
        {"attribute": "climate", "value": "oceanic", "levels": 2}, {"attribute": "fertility", "value": "high", "levels": 2},
        {"attribute": "river_level", "value": "2", "levels": 1}, {"attribute": "river_level", "value": "3", "levels": 1}]}
    text = wb_buildings.cap_script_value(c, "x", eq, 1.0, 20)
    branches = [line.strip().split(" ")[0] for line in text.splitlines() if line.strip().startswith(("if =", "else_if ="))]
    # climate chains (the zero term emits nothing), fertility starts its own chain, river levels stay independent
    assert branches == ["if", "else_if", "if", "if", "if"]


def test_cap_clamp_rows_show_only_where_they_can_cut(tmp_path):
    c = _contract(tmp_path)
    eq = {"base_levels": 1, "levels_per_development_point": 0, "class_terms": [{"attribute": "climate", "value": "arid", "levels": -2}]}
    text = wb_buildings.cap_script_value(c, "x", eq, 1.0, 20)
    assert text.startswith("pp_wb_cap_x = {\n\tadd = pp_wb_cap_x_terms\n") and "pp_wb_cap_x_terms = {" in text
    # 1 - 2 goes below 0 in arid locations; without a development term the sum never passes 1: no upper-limit row
    assert '\tif = { limit = { pp_wb_cap_x_terms < 0 } min = { desc = "BUILDING_LEVEL_WB_MINIMUM" value = 0 } }' in text
    assert "MAXIMUM" not in text


def test_shared_caps_keep_their_numbers_with_conditional_rows(tmp_path):
    from collections import Counter

    from eu5gameparser.clausewitz.parser import parse_text

    from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

    c = _contract(tmp_path)
    wb_buildings.write_caps(c, _cfg(tmp_path, {"terraces_x": {"family": "land_clearance", "strength": 1.5}}), tmp_path)
    rules = Rules.__new__(Rules)
    rules.unsupported = Counter()
    rules.values = {e.key: e.value for e in parse_text((tmp_path / wb_buildings.CAPS_PATH).read_text(encoding="utf-8-sig")).entries}
    rules.statics, rules.buildings, rules.triggers = {}, {}, {}

    def cap(key: str, development: float, arid: bool = False, high: bool = False, **levels: int) -> float:
        ctx = {"development": development, "climate": "arid" if arid else "continental",
               "static_modifiers": {"pp_wb_fertility_high"} if high else set(),
               "buildings": {k: v for k, v in levels.items()},
               # a short upkeep good scales the raw_modifier counter: the cap must not see it
               "modifiers": {f"pp_wb_levels_{k}": 0.5 * v for k, v in levels.items()}}
        return rules.value("pp_wb_cap_" + key, ctx)

    # base 2 + arid 1 + high fertility 2 + 0.03 per development point, clamped to 20, minus the other member's levels, >= 0
    assert cap("land_clearance", 10, arid=True, high=True) == pytest.approx(5.3)
    assert cap("land_clearance", 10, arid=True, terraces_x=2) == pytest.approx(1.3)
    assert cap("terraces_x", 0, land_clearance=7) == 0
    assert cap("land_clearance", 1000) == 20 and cap("land_clearance", 1000, terraces_x=25) == 0


def test_raw_modifier_replacement_merges_duplicate_blocks_and_drops_bridges():
    body = "    max_levels = 5\n    raw_modifier = {\n      farm_capacity_from_land_clearance = 0.60\n      local_population_capacity = 7.65\n    }\n\n      raw_modifier = {\n          farm_capacity_from_x = -1\n        }\n\n    modifier = {\n    }\n"
    out = wb_buildings._replace_raw_modifier(body, {"local_population_capacity": "2.8"}, drop_prefixes=("farm_capacity_from_land",))
    assert out.count("raw_modifier = {") == 1
    assert "local_population_capacity = 2.8" in out and "farm_capacity_from_x = -1" in out and "farm_capacity_from_land_clearance" not in out
    assert wb_buildings._set_max_levels(body, "pp_wb_cap_land_clearance").startswith("    max_levels = pp_wb_cap_land_clearance")
    without = "    is_foreign = no\n    pop_type = peasants\n"
    assert "max_levels = pp_wb_cap_bund" in wb_buildings._set_max_levels(without, "pp_wb_cap_bund")


def test_setup_rows_use_owner_tags_and_scale(tmp_path):
    c = _contract(tmp_path)
    caps = {"land_clearance": {"kind": "clearing", "unit_people": 5200.0, "unit_units": 5.2, "scale": 2.0, "limit": 40}}
    from prosper_or_perish_constructor.worldbuilder.contract import WorldBuilderConfig
    cfg = WorldBuilderConfig(handover=tmp_path, geography_export=tmp_path, building_map={"clearing": "land_clearance"}, farm_land={"arable": {"land": 5, "reserve": 5}}, farm_classes={}, level_scale={}, level_limit=20, sync_geography=False)
    mod_root = tmp_path / "mod"
    result = wb_buildings.write_setup(c, cfg, caps, {"a": "SWE"}, mod_root)
    text = (mod_root / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")
    assert result["rows"] == 1 and result["unowned_skipped"] == 0 and result["clamped_to_cap"] == 0 and "land_clearance = { tag = SWE level = 6 location = a }" in text


def test_location_templates_overlay_replaces_fields_by_tag():
    templates = parse_location_templates_text("a = { climate = arid raw_material = goods:wheat natural_harbor_suitability = 0.5 }\n# comment\nb = { climate = oceanic }\n")
    assert templates["a"] == {"climate": "arid", "raw_material": "wheat", "natural_harbor_suitability": 0.5}
    base = pl.DataFrame({"location_tag": ["a", "b", "c"], "climate": ["x", "y", "z"], "raw_material": ["fish", "fish", "fish"], "natural_harbor_suitability": [0.0, 0.0, 0.0]})
    out = apply_location_template_overlay(base, templates)
    assert out["climate"].to_list() == ["arid", "oceanic", "z"] and out["raw_material"].to_list() == ["wheat", "fish", "fish"]
    assert out["natural_harbor_suitability"].to_list() == [0.5, 0.0, 0.0]


def test_farm_constants_by_class(tmp_path):
    from prosper_or_perish_constructor.worldbuilder.contract import WorldBuilderConfig
    cfg = WorldBuilderConfig(handover=tmp_path, geography_export=tmp_path, building_map={}, farm_land={"arable": {"land": 5, "reserve": 5}, "herd": {"land": 2, "reserve": 1}}, farm_classes={"herd": ["sheep_farms", "cattle_farm"]}, level_scale={}, level_limit=20, sync_geography=False)
    assert wb_buildings.farm_constants(cfg, "sheep_farms") == (2.0, 1.0) and wb_buildings.farm_constants(cfg, "wheat_farm") == (5.0, 5.0)
    assert wb_buildings.farm_constants(cfg, "cattle_farm") == (2.0, 1.0)


def _cfg(tmp_path: Path, niche: dict | None = None):
    from prosper_or_perish_constructor.worldbuilder.contract import WorldBuilderConfig

    return WorldBuilderConfig(
        handover=tmp_path, geography_export=tmp_path, building_map={"clearing": "land_clearance"}, niche=niche or {},
        farm_land={"arable": {"land": 5.0, "reserve": 5.0}}, farm_classes={}, level_scale={}, level_limit=20,
        sync_geography=False,
    )


def test_niche_buildings_share_the_family_cap_and_are_stronger(tmp_path):
    c = _contract(tmp_path)
    cfg = _cfg(tmp_path, {"terraces_x": {"family": "land_clearance", "strength": 1.5, "lock": ["dominant_culture ?= culture:x"]}})
    caps = wb_buildings.write_caps(c, cfg, tmp_path)
    text = (tmp_path / wb_buildings.CAPS_PATH).read_text(encoding="utf-8-sig")
    assert "pp_wb_cap_land_clearance_shared = {" in text and 'desc = "BUILDING_LEVEL_WB_FAMILY"' not in text
    # the family's equation is named unlabelled, so the max-level tooltip lists its rows (base, classes, development)
    # as the cap's own; another member's levels and the minimum show only where they change the value
    general = text.split("pp_wb_cap_land_clearance = {")[1].split("\n}")[0]
    assert general.startswith("\n\tadd = pp_wb_cap_land_clearance_shared\n")
    # whole standing levels and the levels under construction, never the input-scaled raw_modifier counter
    # (2026-11-13, Treviso: a Bund short of its upkeep good opened a Drainage Ditches level that was not there)
    assert "modifier:pp_wb_levels_" not in text
    assert ('\tif = { limit = { pp_wb_standing_terraces_x > 0 } subtract = { desc = "BUILDING_LEVEL_WB_SHARED_TERRACES_X" '
            "value = pp_wb_standing_terraces_x } }") in general
    assert ('\tif = { limit = { pp_wb_queued_pp_wb_cap_land_clearance > 0 } subtract = { desc = "BUILDING_LEVEL_WB_QUEUED" '
            "value = pp_wb_queued_pp_wb_cap_land_clearance } }") in general
    assert ("\tif = { limit = { OR = { pp_wb_standing_terraces_x > 0 pp_wb_queued_pp_wb_cap_land_clearance > 0 } "
            'pp_wb_cap_land_clearance_open < 0 } min = { desc = "BUILDING_LEVEL_WB_MINIMUM" value = 0 } }') in general
    assert ("pp_wb_cap_land_clearance_open = {\n\tvalue = pp_wb_cap_land_clearance_shared\n\tmax = 20\n"
            "\tsubtract = pp_wb_standing_terraces_x\n\tsubtract = pp_wb_queued_pp_wb_cap_land_clearance\n}") in text
    assert 'pp_wb_standing_terraces_x = {\n\tvalue = "location_building_level(building_type:terraces_x)"\n}' in text
    queued = text.split("pp_wb_queued_pp_wb_cap_land_clearance = {")[1].split("\n}")[0]
    assert "OR = { building_type = building_type:terraces_x }" in queued and "land_clearance" not in queued
    niche = text.split("pp_wb_cap_terraces_x = {")[1].split("\n}")[0]
    assert niche.startswith("\n\tadd = pp_wb_cap_land_clearance_shared\n") and "pp_wb_standing_land_clearance > 0" in niche
    # the family's upper limit (base 2 + 3 class levels + 0.03 per development point) can only bind past development 500
    assert '\tif = { limit = { development > 500 pp_wb_cap_land_clearance_shared > 20 } max = { desc = "BUILDING_LEVEL_WB_MAXIMUM" value = 20 } }' in general
    assert caps["terraces_x"]["unit_units"] == round(5.2 * 1.5, 2) and caps["terraces_x"]["niche"] and caps["terraces_x"]["family"] == "land_clearance"
    types = (tmp_path / wb_buildings.LEVELS_TYPES_PATH).read_text(encoding="utf-8-sig")
    assert "pp_wb_levels_land_clearance = {" in types and "pp_wb_levels_terraces_x = {" in types and "pp_wb_capacity_land_clearance = {" in types
    loc = (tmp_path / "main_menu/localization/english/pp_wb_building_caps_l_english.yml").read_text(encoding="utf-8-sig")
    assert '''BUILDING_LEVEL_WB_SHARED_TERRACES_X: "Used by [ShowBuildingTypeName('terraces_x')|e]"''' in loc
    # the class by its game name with the attribute's concept linked; every building named is a link
    assert 'BUILDING_LEVEL_WB_CLIMATE_ARID: "$arid$ ([climate|e])"' in loc
    assert 'BUILDING_LEVEL_WB_FERTILITY_HIGH: "High [ha1300_fertility|e]"' in loc
    levels_loc = (tmp_path / wb_buildings.LEVELS_LOC_PATH).read_text(encoding="utf-8-sig")
    assert '''MODIFIER_TYPE_NAME_pp_wb_capacity_land_clearance: "[ShowBuildingTypeName('land_clearance')|e] Capacity"''' in levels_loc
    assert "this [location|e] can hold. [ShowBuildingTypeName('terraces_x')|e] share this limit." in levels_loc
    assert '''MODIFIER_TYPE_NAME_pp_wb_levels_terraces_x: "Uses [ShowBuildingTypeName('land_clearance')|e] Capacity"''' in levels_loc
    assert "$" not in levels_loc.replace("$land_clearance$", "")   # no plain names left (the fixture's only building)
    # setup rows only come from the general member (the niche shares its kind)
    owners = {"a": "SWE"}
    out = wb_buildings.write_setup(c, cfg, caps, owners, tmp_path)
    rows = (tmp_path / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")
    assert out["rows"] == 1 and "land_clearance = { tag = SWE level = 3 location = a }" in rows and "terraces_x" not in rows


def test_cap_group_members_share_one_cap_and_keep_their_1337_works(tmp_path):
    import dataclasses

    c = _contract(tmp_path)
    eq = c.building_types["cap_equation_json"][0]
    types = pl.DataFrame({"building": ["bunds", "drains"], "unit_people_per_level": [5000.0, 5000.0], "level_limit": [15, 15],
                          "gate_json": ['[{"climate": ["arid", "continental"]}]'] * 2, "cap_equation_json": [eq, eq], "cap_group": ["water", "water"]})
    lb = pl.DataFrame({"location_tag": ["a", "a"], "building": ["bunds", "drains"], "starting_levels": [5, 1], "cap_at_start": [3, 3], "cap_at_reference_development": [4, 4]})
    c = dataclasses.replace(c, building_types=types, location_buildings=lb)
    cfg = dataclasses.replace(_cfg(tmp_path, {"baray_x": {"family": "bund", "strength": 1.5}}), building_map={"bunds": "bund", "drains": "field_drainage"})
    caps = wb_buildings.write_caps(c, cfg, tmp_path)
    text = (tmp_path / wb_buildings.CAPS_PATH).read_text(encoding="utf-8-sig")
    assert text.count("pp_wb_cap_water_shared = {") == 1
    # each member: the group's equation minus every other member's levels, the niche of a member included
    for key, others in (("bund", ("field_drainage", "baray_x")), ("field_drainage", ("bund", "baray_x")), ("baray_x", ("bund", "field_drainage"))):
        block = text.split(f"pp_wb_cap_{key} = {{")[1].split("\n}")[0]
        assert "add = pp_wb_cap_water_shared" in block and all(f"pp_wb_standing_{o}" in block for o in others)
    assert caps["bund"]["group"] == "water" and caps["baray_x"]["group"] == "water" and caps["baray_x"]["shared"]
    # 1337 works above the cap stop at the cap: no building stands above its cap (2026-10-24, Jan)
    out = wb_buildings.write_setup(c, cfg, caps, {"a": "SWE"}, tmp_path)
    assert "bund = { tag = SWE level = 3 location = a }" in (tmp_path / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")
    assert out["clamped_to_cap"] == 1 and "starting_works_above_cap" not in out


def test_niche_blueprint_gets_lock_gate_counter_and_must_be_replace(tmp_path):
    import yaml

    c = _contract(tmp_path)
    cfg = _cfg(tmp_path, {"terraces_x": {"family": "land_clearance", "strength": 1.5, "lock": ["dominant_culture ?= culture:x"]}})
    bp = tmp_path / wb_buildings.BLUEPRINTS
    bp.mkdir(parents=True)
    body = "    is_foreign = no\n    max_levels = 1\n    location_potential = {\n      always = yes\n    }\n    modifier = {\n    }\n"
    for key, mode in (("land_clearance", "REPLACE"), ("terraces_x", "REPLACE")):
        (bp / f"{key}.yml").write_text(yaml.safe_dump({"version": 2, "tag": key, "building": {"key": key, "mode": mode, "body": body}}, sort_keys=False), encoding="utf-8")
    (tmp_path / wb_buildings.MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / wb_buildings.MANIFEST).write_text("enabled: {}\n", encoding="utf-8")
    caps = wb_buildings.write_caps(c, cfg, tmp_path)
    patched = wb_buildings.patch_improvement_blueprints(c, cfg, tmp_path, caps)
    assert set(patched) == {"land_clearance", "terraces_x"}
    niche = yaml_io.safe_load((bp / "terraces_x.yml").read_text(encoding="utf-8"))["building"]["body"]
    assert "max_levels = pp_wb_cap_terraces_x" in niche
    assert "local_population_capacity = 7.8" in niche and "pp_wb_levels_terraces_x = 1" in niche
    assert "location_potential = {\n      dominant_culture ?= culture:x\n      OR = { climate = arid climate = continental }\n    }" in niche
    general = yaml_io.safe_load((bp / "land_clearance.yml").read_text(encoding="utf-8"))["building"]["body"]
    assert "pp_wb_levels_land_clearance = 1" in general and "dominant_culture" not in general
    (bp / "terraces_x.yml").write_text(yaml.safe_dump({"version": 2, "tag": "terraces_x", "building": {"key": "terraces_x", "mode": "TRY_INJECT", "body": body}}, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="REPLACE"):
        wb_buildings.patch_improvement_blueprints(c, cfg, tmp_path, caps)


def test_vanilla_capacity_leaks_need_replace_blueprints(tmp_path):
    import yaml

    vanilla = tmp_path / "vanilla"
    folder = vanilla / "game/in_game/common/building_types"
    folder.mkdir(parents=True)
    (folder / "unique.txt").write_text(
        "﻿bund = {\n\tmax_levels = 3\n\tmodifier = {\n\t\tlocal_population_capacity = 0.5\n\t}\n}\n\npolders = {\n\tmodifier = {\n\t\tlocal_population_capacity_modifier = 0.025\n\t}\n}\n\nmill = {\n\tmodifier = {\n\t\tlocal_grain_output_modifier = 0.1\n\t}\n}\n",
        encoding="utf-8",
    )
    assert wb_buildings.vanilla_capacity_buildings(vanilla) == {"bund": "unique.txt", "polders": "unique.txt"}
    repo = tmp_path / "repo"
    bp = repo / wb_buildings.BLUEPRINTS
    bp.mkdir(parents=True)
    (bp / "bund.yml").write_text(yaml.safe_dump({"building": {"key": "bund", "mode": "INJECT", "body": "x"}}), encoding="utf-8")
    (bp / "polders.yml").write_text(yaml.safe_dump({"building": {"key": "polders", "mode": "REPLACE", "body": "x"}}), encoding="utf-8")
    (repo / wb_buildings.MANIFEST).write_text("enabled:\n  buildings/bund.yml: true\n  buildings/polders.yml: true\n", encoding="utf-8")
    leaks = wb_buildings.vanilla_capacity_leaks(repo, vanilla)
    assert set(leaks) == {"bund"} and "INJECT" in leaks["bund"]
    (bp / "bund.yml").write_text(yaml.safe_dump({"building": {"key": "bund", "mode": "REPLACE", "body": "x"}}), encoding="utf-8")
    assert wb_buildings.vanilla_capacity_leaks(repo, vanilla) == {}
    (repo / wb_buildings.MANIFEST).write_text("enabled:\n  buildings/bund.yml: false\n  buildings/polders.yml: true\n", encoding="utf-8")
    assert "disabled" in wb_buildings.vanilla_capacity_leaks(repo, vanilla)["bund"]


def test_setup_never_places_more_levels_than_the_cap(tmp_path):
    c = _contract(tmp_path)
    eq = json.loads(c.building_types["cap_equation_json"][0])
    # location a: arid (+1), fertility moderate (0), development 20 -> base 2 + 1 + 0.6 = 3.6 -> 3 at scale 1, 7 at scale 2
    assert wb_buildings.cap_levels(eq, {"climate": "arid", "fertility": "moderate", "development": 20.0}, 1.0, 20) == 3
    assert wb_buildings.cap_levels(eq, {"climate": "arid", "fertility": "moderate", "development": 20.0}, 2.0, 40) == 7
    caps = {"land_clearance": {"kind": "clearing", "unit_people": 5200.0, "unit_units": 5.2, "scale": 1.0, "limit": 20}}
    lb = c.location_buildings.with_columns(pl.when(pl.col("location_tag") == "a").then(9).otherwise(pl.col("starting_levels")).alias("starting_levels"))
    c2 = Contract(root=c.root, meta=c.meta, attribute_rows=c.attribute_rows, building_types=c.building_types, location_buildings=lb, location_targets=c.location_targets, location_attributes=c.location_attributes, goods_floor=c.goods_floor)
    out = wb_buildings.write_setup(c2, _cfg(tmp_path), caps, {"a": "SWE"}, tmp_path)
    assert out["clamped_to_cap"] == 1
    assert "land_clearance = { tag = SWE level = 3 location = a }" in (tmp_path / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")


def test_merged_levels_round_with_the_offset_and_keep_the_first_level(tmp_path):
    """level_scale 0.5 merges two levels (2026-11-27, Jan): the merged sum carries the offset, a location whose unmerged
    cap holds one level keeps one merged level, and the 1337 works come from the ledger's people, rounded half up."""
    import dataclasses

    c = _contract(tmp_path)
    raw = {"level_rounding": {"offset": 0.3, "first_level": True}}
    assert wb_buildings.merge_rounding(raw, 1.0) == (0.0, None) and wb_buildings.merge_rounding(raw, 2.0) == (0.0, None)
    assert wb_buildings.merge_rounding(raw, 0.5) == (0.3, 0.799)       # 0.8, tested a hair lower (float sums)
    eq = json.loads(c.building_types["cap_equation_json"][0])
    # unmerged 2 + arid 1 + 0.03 x 20 = 3.6 -> 3 levels; merged 1.8 + 0.3 = 2.1 -> 2 levels
    a = {"climate": "arid", "fertility": "moderate", "development": 20.0}
    assert wb_buildings.cap_levels(eq, a, 0.5, 10, 0.3, 0.799) == 2
    # an unmerged cap of exactly one level is a merged 0.8: one merged level, not none
    one = {"base_levels": 2, "levels_per_development_point": 0, "class_terms": [{"attribute": "climate", "value": "arid", "levels": -1}]}
    assert wb_buildings.cap_levels(one, {"climate": "arid", "development": 0.0}, 0.5, 10, 0.3, 0.799) == 1
    assert wb_buildings.cap_levels(one, {"climate": "arid", "development": 0.0}, 0.5, 10, 0.3) == 0
    text = wb_buildings.cap_script_value(c, "x", one, 0.5, 20, offset=0.3, first_level=0.799)
    assert ('\tif = { limit = { pp_wb_cap_x_terms >= 0.799 pp_wb_cap_x_terms < 1 } '
            'min = { desc = "BUILDING_LEVEL_WB_FIRST_LEVEL" value = 1 } }') in text
    assert "\t\tvalue = 1.3\n" in text                                     # base 2 x 0.5 + the offset 0.3
    # setup: a's 1337 works are 15,600 people (3 levels of 5,200): 1.5 merged levels of 10,400 round up to 2
    c2 = dataclasses.replace(c, location_buildings=c.location_buildings.with_columns(pl.Series("starting_ledger_people", [15600.0, 0.0])))
    caps = {"land_clearance": {"kind": "clearing", "unit_people": 10400.0, "unit_units": 10.4, "scale": 0.5, "limit": 10,
                               "offset": 0.3, "first_level": 0.799}}
    wb_buildings.write_setup(c2, _cfg(tmp_path), caps, {"a": "SWE"}, tmp_path)
    assert "land_clearance = { tag = SWE level = 2 location = a }" in (tmp_path / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")


def test_static_modifiers_cover_reference_classes_and_are_placed_in_the_setup(tmp_path):
    c = _contract(tmp_path)
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("river_flowing_through_1 = {\n\tlocal_population_capacity_modifier = 0.1\n}\n", encoding="utf-8")
    wb_modifiers.write_static_modifiers(c, _cfg(tmp_path), tmp_path, vanilla)
    statics = (tmp_path / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    assert "pp_wb_fertility_high = {" in statics and "pp_wb_fertility_moderate = {" in statics   # reference class too
    setup = (tmp_path / wb_modifiers.SETUP_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    assert "locations = {" in setup
    assert '{ modifier = "pp_wb_fertility_high" start_date = 1111.1.1 date = 9999.1.1 size = 1 }' in setup
    assert "\ta = {" in setup and "\tb = {" in setup


def test_shore_modifiers_carry_flavour_effects_but_never_fitted_keys(tmp_path):
    import dataclasses
    import pytest
    c = _contract(tmp_path)
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("", encoding="utf-8")
    cfg = dataclasses.replace(_cfg(tmp_path), raw={"flavour": {"pp_wb_lake": {"local_migration_attraction": 0.3, "local_defensive": 0.1}}})
    wb_modifiers.write_static_modifiers(c, cfg, tmp_path, vanilla)
    statics = (tmp_path / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    lake = statics.split("pp_wb_lake = {")[1].split("\n}")[0]
    assert "local_migration_attraction = 0.3" in lake and "local_defensive = 0.1" in lake
    bad = dataclasses.replace(cfg, raw={"flavour": {"pp_wb_lake": {"local_population_capacity": 1.0}}})
    with pytest.raises(ValueError, match="fitted keys"):
        wb_modifiers.write_static_modifiers(c, bad, tmp_path, vanilla)


def test_no_intercept_or_floor_modifier_is_written(tmp_path):
    c = _contract(tmp_path)
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("", encoding="utf-8")
    stale = tmp_path / "main_menu/common/static_modifiers/pp_wb_rgo_floor_modifiers.txt"
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_text("pp_wb_rgo_floor_a = { }\n", encoding="utf-8")
    wb_modifiers.write_static_modifiers(c, _cfg(tmp_path), tmp_path, vanilla)
    statics = (tmp_path / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    assert "pp_wb_rgo_base" not in statics     # the raw-material bonus (pp_rgo_bonus_<good>) is the base
    assert not stale.exists()                  # no floor: the RGO keeps what its rows give
    assert "pp_wb_rgo_floor" not in (tmp_path / wb_modifiers.LOCALIZATION_PATH).read_text(encoding="utf-8-sig")

def test_class_injects_cancel_vanilla_food_exactly_and_rivers_drop_food(tmp_path):
    c = _contract(tmp_path)
    export = tmp_path / "export"
    (export / "in_game/common/climates").mkdir(parents=True)
    (export / "in_game/common/climates/00_default.txt").write_text("arid = {\n\tlocation_modifier = {\n\t\tlocal_monthly_food_modifier = -0.33\n\t}\n}\ncontinental = {\n}\n", encoding="utf-8")
    for d in ("vegetation", "topography"):
        (export / "in_game/common" / d).mkdir(parents=True)
    wb_modifiers.write_class_injects(c, export, tmp_path, tmp_path)
    text = (tmp_path / "in_game/common/climates/pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig")
    arid = text[text.index("TRY_INJECT:arid"):]
    arid = arid[: arid.index("\n}") + 2]
    assert "local_monthly_food_modifier = 0.33" in arid      # vanilla -0.33 cancelled exactly
    assert "local_monthly_food_modifier" not in text.replace(arid, "")   # nowhere else
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("river_flowing_through_2 = {\n\tgame_data = {\n\t\tcategory = location\n\t}\n\tlocal_population_capacity_modifier = 0.2\n\tlocal_monthly_food_modifier = 0.10\n\tlocal_supply_limit_modifier = 0.10\n}\n", encoding="utf-8")
    assert wb_modifiers.river_bodies(vanilla)[2] == ["game_data = {", "category = location", "}", "local_supply_limit_modifier = 0.10"]


def test_class_injects_resolve_named_script_values_without_stale_food_negatives(tmp_path):
    """EU5 1.4 writes class food percentages as monthly_food_productivity_* script values, which the mod zeroes:
    nothing to cancel there, while plain numbers, the food multiplier and other script values still cancel exactly."""
    c = _contract(tmp_path)
    vanilla = tmp_path / "vanilla"
    export = tmp_path / "export"
    (vanilla / "game/main_menu/common/script_values").mkdir(parents=True)
    (vanilla / "game/main_menu/common/script_values/default_values.txt").write_text("monthly_food_productivity_mild_penalty = -0.10\nsome_capacity_value = 0.25\n", encoding="utf-8")
    (vanilla / "game/in_game/common/topography").mkdir(parents=True)
    (vanilla / "game/in_game/common/topography/00_default.txt").write_text(
        "hills = {\n\tlocation_modifier = {\n\t\tlocal_monthly_food_modifier = monthly_food_productivity_mild_penalty\n\t\tlocal_population_capacity_modifier = some_capacity_value\n\t}\n}\n"
        "wetlands = {\n\tlocation_modifier = {\n\t\tlocal_food_production_mult = -0.2\n\t\tlocal_population_capacity_modifier = unknown_value\n\t}\n}\n",
        encoding="utf-8",
    )
    for d in ("climates", "vegetation", "topography"):
        (export / "in_game/common" / d).mkdir(parents=True, exist_ok=True)
    values = wb_modifiers.numeric_script_values(vanilla / "game")
    with pytest.warns(UserWarning, match="unknown_value"):
        defs = wb_modifiers.parse_class_capacity(wb_modifiers.effective_class_files(Path("topography"), export, vanilla), values)
    assert defs["hills"] == {"local_monthly_food_modifier": 0.0, "local_population_capacity_modifier": 0.25}
    assert defs["wetlands"] == {"local_food_production_mult": -0.2}
    with pytest.warns(UserWarning, match="unknown_value"):
        wb_modifiers.write_class_injects(c, export, tmp_path, repo=tmp_path, vanilla_root=vanilla)
    text = (tmp_path / "in_game/common/topography/pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig")
    hills = text[text.index("TRY_INJECT:hills"):]
    hills = hills[: hills.index("\n}") + 2]
    wetlands = text[text.index("TRY_INJECT:wetlands"):]
    wetlands = wetlands[: wetlands.index("\n}") + 2]
    assert "local_monthly_food_modifier" not in hills                   # zeroed script value: no stale negative
    assert "local_population_capacity_modifier = -0.25" in hills         # other script values still cancel
    assert "local_food_production_mult = 0.2" in wetlands                # the 1.4 food multiplier cancels too


def test_effective_class_files_keep_vanilla_definitions_the_export_does_not_replace(tmp_path):
    vanilla = tmp_path / "vanilla"
    export = tmp_path / "export"
    (vanilla / "game/in_game/common/topography").mkdir(parents=True)
    (export / "in_game/common/topography").mkdir(parents=True)
    (vanilla / "game/in_game/common/topography/00_default.txt").write_text("hills = {\n\tlocation_modifier = {\n\t\tlocal_monthly_food_modifier = -0.1\n\t\tlocal_population_capacity_modifier = -0.2\n\t}\n}\n", encoding="utf-8")
    (export / "in_game/common/topography/ha1300_topography.txt").write_text("ha1300_topo_deltas = {\n\tlocation_modifier = {\n\t}\n}\nhills = {\n\tlocation_modifier = {\n\t\tlocal_monthly_food_modifier = -0.3\n\t}\n}\n", encoding="utf-8")
    files = wb_modifiers.effective_class_files(Path("topography"), export, vanilla)
    assert [f.name for f in files] == ["00_default.txt", "ha1300_topography.txt"]
    defs = wb_modifiers.parse_class_capacity(files)
    assert defs["hills"] == {"local_monthly_food_modifier": -0.3}      # later file replaces the class definition
    assert defs["ha1300_topo_deltas"] == {}
    # the export replacing 00_default.txt wins over vanilla's copy
    (export / "in_game/common/topography/00_default.txt").write_text("hills = {\n\tlocation_modifier = {\n\t\tlocal_monthly_food_modifier = -0.5\n\t}\n}\n", encoding="utf-8")
    (export / "in_game/common/topography/ha1300_topography.txt").write_text("ha1300_topo_deltas = {\n}\n", encoding="utf-8")
    defs = wb_modifiers.parse_class_capacity(wb_modifiers.effective_class_files(Path("topography"), export, vanilla))
    assert defs["hills"] == {"local_monthly_food_modifier": -0.5}


def test_expand_attribute_tests_widens_parents_once_and_leaves_the_rest(tmp_path):
    from prosper_or_perish_constructor.worldbuilder import compat as wb_compat

    fam = {"vegetation": {"forest": ["ha1300_veg_coniferous_forest", "ha1300_veg_swamp"]}, "climate": {"tropical": ["ha1300_climate_savanna"]}, "topography": {}}
    text = "x = {\n\tvegetation = forest\n\tNOT = { climate = tropical }   # keep this comment: climate = tropical\n\tvegetation = jungle\n\tOR = { vegetation = forest vegetation = ha1300_veg_coniferous_forest vegetation = ha1300_veg_swamp }\n}\n"
    out, n = wb_compat.expand_attribute_tests(text, fam)
    assert n == 2
    assert "\tOR = { vegetation = forest vegetation = ha1300_veg_coniferous_forest vegetation = ha1300_veg_swamp }\n" in out
    assert "NOT = { OR = { climate = tropical climate = ha1300_climate_savanna } }   # keep this comment: climate = tropical" in out
    assert "vegetation = jungle" in out
    again, m = wb_compat.expand_attribute_tests(out, fam)
    assert m == 0 and again == out
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/in_game/common/diseases").mkdir(parents=True)
    (vanilla / "game/in_game/common/diseases/malaria.txt").write_text(text, encoding="utf-8")
    (vanilla / "game/in_game/common/diseases/none.txt").write_text("y = { vegetation = jungle }\n", encoding="utf-8")
    mod = tmp_path / "mod"
    report = wb_compat.write_compat_patches(vanilla, mod, tmp_path, fam, ["in_game/common/diseases/malaria.txt", "in_game/common/diseases/none.txt"])
    assert report == {"files": 1, "tests_widened": 2, "unchanged": ["in_game/common/diseases/none.txt"]}
    assert (mod / "in_game/common/diseases/malaria.txt").is_file() and not (mod / "in_game/common/diseases/none.txt").exists()


def test_compat_copy_leaves_replaced_objects_alone_and_never_undoes_earlier_overrides(tmp_path):
    from prosper_or_perish_constructor.worldbuilder import compat as wb_compat

    fam = {"vegetation": {"sparse": ["ha1300_veg_scrubland"]}, "climate": {}, "topography": {}}
    rel = "in_game/common/building_types/unique_buildings.txt"
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/in_game/common/building_types").mkdir(parents=True)
    source = vanilla / "game" / rel
    source.write_text("palm = {\n\tlocation_potential = { vegetation = sparse }\n}\n# a } in a comment\ngym = {\n\tname = \"a { b\"\n}\n", encoding="utf-8")
    assert [n for n, _, _ in wb_compat.top_level_objects(source.read_text(encoding="utf-8"))] == ["palm", "gym"]
    folder = tmp_path / "mod/in_game/common/building_types"
    folder.mkdir(parents=True)
    (folder / "zz_pp_palm.txt").write_text("REPLACE:palm = {\n}\n", encoding="utf-8")
    # a stale copy from an earlier run is removed even when the manifest does not list it
    (folder / "unique_buildings.txt").write_text(wb_compat.HEADER + "\npalm = {}\n", encoding="utf-8")
    report = wb_compat.write_compat_patches(vanilla, tmp_path / "mod", tmp_path, fam, [rel])
    assert report["files"] == 0 and report["unchanged"] == [rel]
    assert not (folder / "unique_buildings.txt").exists()
    # an object widened outside the replaced ones needs the copy, which must not load after an earlier REPLACE of gym
    (folder / "zz_pp_palm.txt").unlink()
    (folder / "pp_culture.txt").write_text("REPLACE:gym = {\n}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"gym \(REPLACE in pp_culture.txt\)"):
        wb_compat.write_compat_patches(vanilla, tmp_path / "mod", tmp_path, fam, [rel])
    (folder / "pp_culture.txt").rename(folder / "zz_pp_culture.txt")
    report = wb_compat.write_compat_patches(vanilla, tmp_path / "mod", tmp_path, fam, [rel])
    assert report["files"] == 1 and "OR = { vegetation = sparse vegetation = ha1300_veg_scrubland }" in (folder / "unique_buildings.txt").read_text(encoding="utf-8")


def test_compat_removes_deleted_vanilla_objects_and_rewrites_their_references(tmp_path):
    from prosper_or_perish_constructor.worldbuilder import compat as wb_compat

    fam = {"vegetation": {}, "climate": {}, "topography": {}}
    rel = "in_game/common/building_types/rural_buildings.txt"
    ref = "in_game/events/flavor.txt"
    vanilla = tmp_path / "vanilla" / "game"
    (vanilla / rel).parent.mkdir(parents=True)
    (vanilla / ref).parent.mkdir(parents=True)
    (vanilla / rel).write_text("village = {\n\tmax_levels = 5\n}\nmine = {\n\tmax_levels = 2\n}\n", encoding="utf-8")
    (vanilla / ref).write_text("e = { trigger = { has_building = village } }\n", encoding="utf-8")
    mod = tmp_path / "mod"
    # nothing to widen, but the copy is written: without it the vanilla definition would come back
    report = wb_compat.write_compat_patches(vanilla.parent, mod, tmp_path, fam, [rel], {rel: ["village"]},
                                            {ref: [("has_building = village", "has_building = mine", 1)]})
    assert report["files"] == 2
    copy = (mod / rel).read_text(encoding="utf-8-sig")
    assert [n for n, _, _ in wb_compat.top_level_objects(copy)] == ["mine"]
    assert "has_building = mine" in (mod / ref).read_text(encoding="utf-8-sig")
    with pytest.raises(ValueError, match="objects to remove not found: gone"):
        wb_compat.write_compat_patches(vanilla.parent, mod, tmp_path, fam, [rel], {rel: ["gone"]})
    with pytest.raises(ValueError, match="expected 1 occurrence"):
        wb_compat.write_compat_patches(vanilla.parent, mod, tmp_path, fam, [], None, {ref: [("has_building = farm", "x", 1)]})


def test_population_capacity_cell_bands_the_gauge_and_names_both_sides_of_the_ratio():
    from prosper_or_perish_constructor import location_view as wb_geography

    # EU5 1.4: one template draws the population cell of the location card and of the location view header
    template = """template location_card_population_button_body {
\tblock "location_card_population_size" {
\t\tsize = { 100 28 }
\t}
\thbox = {
\t\tvbox = {
\t\t\tlayoutpolicy_horizontal = expanding
\t\t\tmargin_right = 8
\t\t\tmargin_bottom = 3

\t\t\ttext_single = {
\t\t\t\tsize = { -1 15 }
\t\t\t\tvisible = "[HasPopBreakdownIntelOn(Location.Self)]"
\t\t\t\traw_text = "[Location.GetTotalPopulation]@population!"
\t\t\t\tblock "location_card_population_text_format" {}
\t\t\t\tfontsize = 13
\t\t\t\tblock "location_population_sort_highlight" {}
\t\t\t}

\t\t\tblock "location_card_population_progressbar" {
\t\t\t\tprogressbar = {
\t\t\t\t\tlayoutpolicy_horizontal = expanding
\t\t\t\t\tsize = { -1 5 }
\t\t\t\t\tvisible = "[HasPopBreakdownIntelOn(Location.Self)]"
\t\t\t\t\tusing = progress_bar_green_alt
\t\t\t\t\tvalue = "[Location.GetCapacityPercentage]"
\t\t\t\t\tdirection = horizontal
\t\t\t\t}
\t\t\t}
\t\t}
\t}
}
"""
    card = "types T {\n\ttype location_card = hbox {\n\t\tbutton_regular = {\n\t\t\tusing = location_card_population_button_body\n\t\t}\n\t}\n}\n"
    header = "window = {\n\tbutton_regular = {\n\t\tusing = location_card_population_button_body\n\t\tblockoverride \"location_card_population_size\" { size = { 90 28 } }\n\t}\n}\n"
    out = wb_geography.merge_population_capacity(card + header + template)

    assert out.count("template location_card_population_button_body {") == 1   # the vanilla cell stays for the header
    assert out.count("template pp_location_card_population_button_body {") == 1
    copy = out[out.index("template pp_location_card_population_button_body"):]
    assert "using = pp_location_card_population_button_body" in out.split("window = {")[0]   # the location card switches
    assert "\t\tusing = location_card_population_button_body\n\t\tblockoverride" in out          # the header does not
    assert "size = { 139 28 }" in copy and "size = { 100 28 }" not in copy   # only the card's cell widens
    assert "ignoreinvisible = yes" in copy                      # the hidden gauges must not reserve rows
    assert "GetTotalPopulation]@population!" not in copy

    # raw_text, not a loc key: a loc key resolved to an empty cell in game.
    assert 'raw_text = "[Location.GetTotalPopulation]/[Location.GetPopulationCapacity] · [Location.GetCapacityPercentage|0]%"' in copy
    assert "fontsize = 12" in copy and copy.count('block "location_population_sort_highlight" {}') == 1
    assert "using = progress_bar_green_alt" not in copy        # replaced by four explicitly textured bars
    assert copy.count('name = "pp_pop_capacity_bar_') == 4
    assert copy.count("gfx/interface/progressbars/progress_bar_red_alt.dds") == 1

    # GetCapacityPercentage is 0..100, so the bars restate the range rather than rescaling the value.
    assert copy.count("\t\t\t\t\tmin = 0\n\t\t\t\t\tmax = 100\n") == 4

    # Half-open bands: every fill lights exactly one bar, with no overlap and no gap.
    percent = "Location.GetCapacityPercentage"
    assert f"And(HasPopBreakdownIntelOn(Location.Self), LessThan_float({percent}, '(float)70'))" in out
    assert f"And3(HasPopBreakdownIntelOn(Location.Self), GreaterThanOrEqualTo_float({percent}, '(float)70'), LessThan_float({percent}, '(float)90'))" in out
    assert f"And(HasPopBreakdownIntelOn(Location.Self), GreaterThanOrEqualTo_float({percent}, '(float)100'))" in out

    with pytest.raises(ValueError, match="population-cell anchor"):
        wb_geography.merge_population_capacity(out)


def test_development_row_from_the_handover(tmp_path):
    c = _contract(tmp_path)
    c.meta["attributes"]["capacity_people_per_development_point"] = 1000.0
    assert c.people_per_development_point == 1000.0
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("river_flowing_through_1 = {\n\tlocal_population_capacity_modifier = 0.1\n}\n", encoding="utf-8")
    adj = tmp_path / wb_modifiers.ADJUSTMENTS_PATH
    adj.parent.mkdir(parents=True, exist_ok=True)
    adj.write_text("\ufeffTRY_REPLACE:development = {\n\tgame_data = {\n\t\tcategory = location\n\t}\n\tlocal_supply_limit_modifier = 0.02\n\tlocal_population_capacity = 0\n\tlocal_population_capacity_modifier = 0.00125\n}\n\nTRY_INJECT:river_flowing_through_1 = {\n\tfree_building_levels = 10\n}\n", encoding="utf-8")
    wb_modifiers.write_static_modifiers(c, _cfg(tmp_path), tmp_path, vanilla)
    text = adj.read_text(encoding="utf-8-sig")
    block = text[text.index("TRY_REPLACE:development"): text.index("TRY_INJECT:river")]
    assert block.count("local_population_capacity") == 1 and "local_population_capacity = 1\n" in block and "0.00125" not in block
    assert "local_supply_limit_modifier = 0.02" in block and "free_building_levels = 10" in text
    assert not (tmp_path / "main_menu/common/static_modifiers/pp_wb_development.txt").exists()
    c.meta["attributes"]["capacity_people_per_development_point"] = 0.0
    wb_modifiers.write_static_modifiers(c, _cfg(tmp_path), tmp_path, vanilla)
    block = adj.read_text(encoding="utf-8-sig").split("TRY_INJECT:river")[0]
    assert "local_population_capacity" not in block and "no population capacity from development" in block


def test_river_replacements_fold_in_the_configured_river_levels(tmp_path):
    import dataclasses

    c = _contract(tmp_path)
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("river_flowing_through_1 = {\n\tlocal_population_capacity_modifier = 0.1\n}\nriver_flowing_through_2 = {\n\tgame_data = {\n\t\tcategory = location\n\t}\n\tlocal_population_capacity_modifier = 0.2\n\tlocal_monthly_food_modifier = 0.10\n\tlocal_supply_limit_modifier = 0.10\n}\n", encoding="utf-8")
    adj = tmp_path / wb_modifiers.ADJUSTMENTS_PATH
    adj.parent.mkdir(parents=True, exist_ok=True)
    adj.write_text("TRY_REPLACE:development = {\n\tgame_data = {\n\t\tcategory = location\n\t}\n}\n", encoding="utf-8")
    levels = {"fish_capacity_from_river_size": [1, 1], "free_building_levels": [3, 15], "local_supply_limit_modifier": [0.0, 0.05]}
    cfg = dataclasses.replace(_cfg(tmp_path), raw={"river_levels": levels})
    wb_modifiers.write_static_modifiers(c, cfg, tmp_path, vanilla)
    text = (tmp_path / wb_modifiers.RIVER_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    block = text[text.index("TRY_REPLACE:river_flowing_through_2"):]
    assert "free_building_levels = 15" in block and "fish_capacity_from_river_size = 1" in block
    assert "local_supply_limit_modifier = 0.15" in block            # vanilla 0.10 + the configured 0.05
    assert "local_population_capacity_modifier" not in block and "local_monthly_food_modifier" not in block
    for bad in ({"local_monthly_food_modifier": [0.1, 0.1]}, {"free_building_levels": [1, 2, 3]}):
        with pytest.raises(ValueError):
            wb_modifiers.write_static_modifiers(c, dataclasses.replace(cfg, raw={"river_levels": bad}), tmp_path, vanilla)


def test_river_levels_live_in_config_not_in_ignored_injects() -> None:
    # The engine ignores an inject into the blocks the World Builder replaces (verified 2026-09-21), so the mod's river
    # effects are config; the free building levels, efficiency and speed stay equal to the weights sheet's river rows.
    import re
    import tomllib

    from prosper_or_perish_constructor.free_building_levels import (
        STATIC_MODIFIER_FACTORS_NOT_COMPILED,
        read_local_free_building_level_sheet_csv,
    )

    repo = Path(__file__).resolve().parents[1]
    mod = repo / "mod/pp"
    adjustments = (mod / wb_modifiers.ADJUSTMENTS_PATH).read_text(encoding="utf-8-sig")
    assert "river_flowing_through" not in "\n".join(l.split("#", 1)[0] for l in adjustments.splitlines())
    assert "river_level" in STATIC_MODIFIER_FACTORS_NOT_COMPILED
    levels = tomllib.loads((repo / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]["river_levels"]
    sheet = read_local_free_building_level_sheet_csv(repo=repo).filter(pl.col("factor") == "river_level")
    for key in ("free_building_levels", "local_build_buildings_efficiency", "local_construction_speed"):
        by_level = {int(v): float(x) for v, x in sheet.select("value", key).iter_rows() if int(v) > 0}
        assert [float(x) for x in levels[key]] == [by_level[level] for level in sorted(by_level)], key
    river = (mod / wb_modifiers.RIVER_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    for level, lines in wb_modifiers.river_level_lines(levels).items():
        block = river[river.index(f"TRY_REPLACE:river_flowing_through_{level} = {{"):].split("\n}")[0]
        for line in lines:
            key = line.split(" = ")[0]
            assert re.search(rf"^\t{key} = ", block, re.M), (level, key)


def test_rgo_chip_lists_the_bonus_of_the_location_raw_material_only():
    from prosper_or_perish_constructor import location_view as wb_geography

    goods = wb_geography.rgo_bonus_goods("pp_rgo_bonus_wheat = {\n}\n# pp_rgo_bonus_x = {\npp_rgo_bonus_goods_gold = {\n}\n")
    assert goods == ["wheat", "goods_gold"]
    gui = "widget = { name = \"ha1300_native_fertility\" }\n### IS BLOCKADED by ice\nwidget = {}\n"
    out = wb_geography.add_rgo_chip(gui, goods)
    assert out.index('name = "pp_rgo_chip"') < out.index("### IS BLOCKADED by ice")
    assert "[LocationView.GetLocation.HasRawMaterial]" in out and "GetMapMode('raw_material')" in out
    rgo = "LocationView.GetLocation.GetRawMaterial"
    assert f"visible = \"[EqualTo_string({rgo}.GetKey, 'goods_gold')]\" textcontext = \"[ShowModifierEffect('pp_rgo_bonus_goods_gold')]\"" in out
    assert out.count("ShowModifierEffect('pp_rgo_bonus_") == 2
    assert out.count("{") == out.count("}")
    assert wb_geography.add_rgo_chip(gui, []) == gui
    with pytest.raises(ValueError, match="RGO chip"):
        wb_geography.add_rgo_chip(out + "### IS BLOCKADED by ice\n", goods)


def test_rgo_chip_help_is_localized():
    loc = (Path(__file__).resolve().parents[1] / "mod/pp/main_menu/localization/english/pp_rgo_modifiers_l_english.yml").read_text(encoding="utf-8-sig")
    assert "\nPP_RGO_CHIP_HELP:" in loc


def test_setup_levels_rise_to_the_cap_where_the_pops_need_the_room(tmp_path):
    c = _contract(tmp_path)
    caps = {"land_clearance": {"kind": "clearing", "unit_people": 5200.0, "unit_units": 5.2, "scale": 1.0, "limit": 20}}
    # b: ledger 0 levels, cap = base 2 + fertility high 2 + 0.03 x 40 = 5; 12,000 people of demand need 3 levels
    out = wb_buildings.write_setup(c, _cfg(tmp_path), caps, {"a": "SWE", "b": "DAN"}, tmp_path, demand={"b": 12000.0, "a": 1e9})
    text = (tmp_path / wb_buildings.SETUP_PATH).read_text(encoding="utf-8-sig")
    assert "land_clearance = { tag = DAN level = 3 location = b }" in text
    assert "land_clearance = { tag = SWE level = 3 location = a }" in text        # a is already at its cap of 3
    assert out["levels_raised_for_pops"] == 3 and out["locations_filled_for_pops"] == 1 and out["locations_still_short"] == 1



def test_terrain_free_building_levels_come_from_the_weights_sheet() -> None:
    # 2026-09-30: the legacy class snapshot kept old free building levels (hills -10) after the sheet changed; the sheet wins.
    from prosper_or_perish_constructor.free_building_levels import read_local_free_building_level_sheet_csv
    from prosper_or_perish_constructor.worldbuilder.modifiers import with_sheet_free_building_levels

    repo = Path(__file__).resolve().parents[1]
    sheet = read_local_free_building_level_sheet_csv(repo=repo)
    hills = sheet.filter((sheet["factor"] == "topography") & (sheet["value"] == "hills"))["free_building_levels"].item()
    merged = with_sheet_free_building_levels({"hills": {"free_building_levels": "-10", "local_construction_speed": "-0.08"}}, "topography", repo)
    assert float(merged["hills"]["free_building_levels"]) == hills
    assert merged["hills"]["local_construction_speed"] == "-0.08"


def test_zero_employment_buildings_support_their_own_level() -> None:
    # 2026-09-30: the engine counts raw levels of every building (employment 0 included) against the free building
    # levels, so a worker-less building supports its own level. Since 2026-11-24 the allowance is doubled (country base
    # value +100 %) and a staffed level counts twice: a worker-less level counts once, so it carries half a free level
    # (doubled to one); a capacity building with workers counts twice and keeps one.
    import re as _re

    import yaml as _yaml

    repo = Path(__file__).resolve().parents[1]
    manifest = _yaml.safe_load((repo / "blueprints/buildings.manifest.yml").read_text(encoding="utf-8"))["enabled"]
    missing = []
    for rel, on in manifest.items():
        path = repo / "blueprints/accepted" / rel
        if not on or not path.is_file():
            continue
        body = str((_yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("building", {}).get("body", ""))
        zero = _re.search(r"(?m)^\s*employment_size\s*=\s*0(?:\.0+)?\s*$", body)
        capacity = "max_levels = pp_wb_cap_" in body   # farmland units, not buildings that need logistics
        if not (zero or capacity):
            continue
        want = "free_building_levels = 0.5" if zero else "free_building_levels = 1"
        if not _re.search(rf"(?m)^\s*{_re.escape(want)}\s*$", body):
            missing.append(rel)
    assert missing == []


def test_foreign_buildings_support_their_own_level() -> None:
    # 2026-10-01: foreign countries open trade offices and the like with 1 + 0.1 x development + 0.05 x population levels
    # each (Mantova: 267 foreign levels of 437); every level of the vanilla foreign buildings supports itself, and the
    # line survives the footprint finalize in the compiled mod.
    import re as _re

    from prosper_or_perish_constructor import building_footprint
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    repo = Path(__file__).resolve().parents[1]
    vanilla = Path(vanilla_root(repo, repo / "constructor.toml"))
    text = (vanilla / "game/in_game/common/building_types/foreign_buildings.txt").read_text(encoding="utf-8-sig")
    foreign = [
        block.group("key")
        for block in _re.finditer(r"(?ms)^(?P<key>[a-z_0-9]+) = \{\n(?P<body>.*?)\n\}", text)
        if _re.search(r"(?m)^\s*is_foreign = yes", block.group("body"))
    ]
    assert len(foreign) == 8, foreign
    # EU5 1.4 made the Rock of Monaco (an event building of Nice) foreign as well.
    events = (vanilla / "game/in_game/common/building_types/event_only_buildings.txt").read_text(encoding="utf-8-sig")
    monaco = _re.search(r"(?ms)^rock_of_monaco = \{[^\n]*\n(?P<body>.*?)\n\}", events)
    assert monaco is not None and _re.search(r"(?m)^\s*is_foreign = yes", monaco.group("body"))
    foreign.append("rock_of_monaco")
    mod = repo / "mod" / "pp"
    owners = building_footprint.owner_blocks(mod, vanilla)
    for key in foreign:
        owner = owners[key]
        body = owner.path.read_text(encoding="utf-8-sig")[owner.open + 1 : owner.close]
        raw = _re.search(r"(?ms)^\s*raw_modifier = \{(?P<inner>.*?)\}", body)
        assert raw is not None, key
        assert _re.search(r"(?m)^\s*free_building_levels = 1\s*$", raw.group("inner")), key


def test_river_restore_sees_the_engine_river() -> None:
    # the engine's river_flowing_through_N is invisible to has_location_modifier; has_river reads it (no double river)
    mod = Path(__file__).resolve().parents[1] / "mod" / "pp"
    text = (mod / "in_game/common/scripted_triggers/pp_navigation_rivers.txt").read_text(encoding="utf-8-sig")
    assert "pp_navigation_has_river = { OR = { has_river = yes" in text


def test_hostile_movement_cost_lands_on_terrain_injects_and_soil_modifiers(tmp_path):
    import dataclasses
    base = _contract(tmp_path)
    extra = pl.DataFrame({"attribute": ["topography", "soil_type"], "value": ["mountains", "peat"], "capacity_people": [-5000.0, -1000.0],
                          "game_key": ["mountains", "ha1300_soil_is_peat"]})
    rows = pl.concat([base.attribute_rows, extra], how="diagonal")
    la = base.location_attributes.with_columns(pl.Series("topography", ["mountains", "flatland"]), pl.Series("soil_type", ["peat", "loam"]))
    c = Contract(root=base.root, meta=base.meta, attribute_rows=rows, building_types=base.building_types, location_buildings=base.location_buildings,
                 location_targets=base.location_targets, location_attributes=la, goods_floor=base.goods_floor)
    export = tmp_path / "export"
    for d in ("climates", "vegetation", "topography"):
        (export / "in_game/common" / d).mkdir(parents=True)
    wb_modifiers.write_class_injects(c, export, tmp_path, tmp_path, hostile_config={"topography": {"mountains": 0.3}})
    topo = (tmp_path / "in_game/common/topography/pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig")
    mountains = topo[topo.index("TRY_INJECT:mountains"):]
    assert "hostile_movement_cost = 0.3" in mountains[: mountains.index("\n}")]
    assert topo.count("hostile_movement_cost") == 1
    vanilla = tmp_path / "vanilla"
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("", encoding="utf-8")
    cfg = dataclasses.replace(_cfg(tmp_path), raw={"hostile_movement": {"soil_type": {"peat": 0.1}}})
    wb_modifiers.write_static_modifiers(c, cfg, tmp_path, vanilla)
    statics = (tmp_path / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    peat = statics.split("pp_wb_soil_peat = {")[1].split("\n}")[0]
    assert "hostile_movement_cost = 0.1" in peat and statics.count("hostile_movement_cost") == 1
    # rivers take none, unknown classes and classes without a row to carry the line are errors
    with pytest.raises(ValueError, match="only topography"):
        wb_modifiers.hostile_movement({"river_level": {"5": 0.1}}, c)
    with pytest.raises(ValueError, match="unknown classes"):
        wb_modifiers.hostile_movement({"topography": {"mountainz": 0.3}}, c)
    with pytest.raises(ValueError, match="no attribute row"):
        wb_modifiers.write_class_injects(c, export, tmp_path, tmp_path, hostile_config={"topography": {"flatland": 0.1}})


def test_hostile_movement_config_matches_the_handover_classes():
    import tomllib
    repo = Path(__file__).resolve().parents[1]
    config = tomllib.loads((repo / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]["hostile_movement"]
    assert set(config) == {"topography", "vegetation", "soil_type"}   # never rivers (Jan, 2026-10-07)
    assert all(0 < v <= 0.45 for classes in config.values() for v in classes.values())   # x1.5 on 2026-10-16 (Jan)


def _effects_contract(tmp_path: Path) -> Contract:
    base = _contract(tmp_path)
    extra = pl.DataFrame({"attribute": ["vegetation", "soil_type"], "value": ["swamp", "clay"], "capacity_people": [1300.0, 1100.0],
                          "game_key": ["ha1300_veg_swamp", "ha1300_soil_is_clay"]})
    rows = pl.concat([base.attribute_rows, extra], how="diagonal")
    la = base.location_attributes.with_columns(pl.Series("vegetation", ["swamp", "grasslands"]), pl.Series("soil_type", ["clay", "loam"]))
    return Contract(root=base.root, meta=base.meta, attribute_rows=rows, building_types=base.building_types, location_buildings=base.location_buildings,
                    location_targets=base.location_targets, location_attributes=la, goods_floor=base.goods_floor)


def _block(text: str, header: str) -> str:
    start = text.index(header + " = {")
    return text[start: text.index("\n}", start)]


def test_attribute_effects_land_on_class_injects_and_static_modifiers(tmp_path):
    import dataclasses
    c = _effects_contract(tmp_path)
    vanilla, export = tmp_path / "vanilla", tmp_path / "export"
    types = vanilla / wb_modifiers.MODIFIER_TYPES_DIR
    types.mkdir(parents=True)
    (types / "00_modifier_types.txt").write_text("".join(f"{k}={{\n\tpercent=yes\n}}\n" for k in (
        "local_fur_output_modifier", "local_road_building_time", "local_supply_limit_modifier", "local_clay_output_modifier")), encoding="utf-8")
    (vanilla / "game/main_menu/common/static_modifiers").mkdir(parents=True)
    (vanilla / "game/main_menu/common/static_modifiers/location.txt").write_text("", encoding="utf-8")
    for d in ("climates", "vegetation", "topography"):
        (export / "in_game/common" / d).mkdir(parents=True)
    # the class's own lines: a vanilla fur line (replaced like a goods row) and the swamp's road time (kept, the effect adds)
    (export / "in_game/common/climates/00_default.txt").write_text("arid = {\n\tlocation_modifier = {\n\t\tlocal_fur_output_modifier = 0.02\n\t}\n}\n", encoding="utf-8")
    (export / "in_game/common/vegetation/ha1300_global_vegetation.txt").write_text("ha1300_veg_swamp = {\n\tlocation_modifier = {\n\t\tlocal_road_building_time = 1.0\n\t}\n}\n", encoding="utf-8")
    effects = {"climate": {"arid": {"local_fur_output_modifier": 0.10}}, "vegetation": {"swamp": {"local_road_building_time": 0.30}},
               "soil_type": {"clay": {"local_clay_output_modifier": 0.10}},
               "fertility": {"high": {"local_supply_limit_modifier": 0.05}, "moderate": {"local_supply_limit_modifier": 0.075}}}
    wb_modifiers.write_class_injects(c, export, tmp_path, tmp_path, vanilla, hostile_config={"vegetation": {"swamp": 0.35}}, effects_config=effects)
    climates = (tmp_path / "in_game/common/climates/pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig")
    assert "local_fur_output_modifier = 0.08" in _block(climates, "TRY_INJECT:arid")     # 0.10 in game: vanilla's 0.02 replaced
    assert climates.count("local_fur_output_modifier") == 1
    swamp = _block((tmp_path / "in_game/common/vegetation/pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig"), "TRY_INJECT:ha1300_veg_swamp")
    assert "local_road_building_time = 0.3" in swamp and "hostile_movement_cost = 0.35" in swamp   # on top of the class's 1.0
    cfg = dataclasses.replace(_cfg(tmp_path), raw={"attribute_effects": effects, "hostile_movement": {"soil_type": {"clay": 0.075}}})
    wb_modifiers.write_static_modifiers(c, cfg, tmp_path, vanilla)
    statics = (tmp_path / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    clay = _block(statics, "pp_wb_soil_clay")
    assert "local_clay_output_modifier = 0.1" in clay and "hostile_movement_cost" in clay and "local_population_capacity = 1.1" in clay
    assert "local_supply_limit_modifier = 0.05" in _block(statics, "pp_wb_fertility_high")
    # the reference class (no fit row) carries effects too; a tuned third decimal is written as set
    assert "local_supply_limit_modifier = 0.075" in _block(statics, "pp_wb_fertility_moderate")
    assert statics.count("local_supply_limit_modifier") == 2 and statics.count("local_clay_output_modifier") == 1


def test_attribute_effects_refuse_lines_owned_elsewhere_and_unknown_names(tmp_path):
    c = _effects_contract(tmp_path)
    known = {"local_road_building_time", "local_fur_output_modifier"}
    assert wb_modifiers.attribute_effects({"vegetation": {"swamp": {"local_road_building_time": 0.3}}}, c, known) == {("vegetation", "swamp"): {"local_road_building_time": 0.3}}
    bad = [
        ({"river_level": {"1": {"local_road_building_time": 0.1}}}, "only climate"),                 # rivers: [worldbuilder.river_levels]
        ({"vegetation": {"swampz": {"local_road_building_time": 0.1}}}, "unknown classes"),
        ({"climate": {"arid": {"local_wheat_output_modifier": 0.1}}}, "fit owns the wheat"),          # a fitted good
        ({"climate": {"arid": {"local_population_capacity": 1.0}}}, "not hand-set here"),            # capacity is the fit's
        ({"climate": {"arid": {"local_monthly_food_modifier": 0.1}}}, "not hand-set here"),          # no food on attributes
        ({"soil_type": {"clay": {"hostile_movement_cost": 0.1}}}, "not hand-set here"),             # its own section
        ({"climate": {"arid": {"local_fur_output_modifer": 0.1}}}, "no modifier type"),             # a typo
        ({"climate": {"arid": {"local_fur_output_modifier": "0.1"}}}, "must be a number"),
        ({"climate": {"arid": 0.1}}, "expected a table"),
    ]
    for raw, message in bad:
        with pytest.raises(ValueError, match=message):
            wb_modifiers.attribute_effects(raw, c, known)
    export = tmp_path / "export"
    for d in ("climates", "vegetation", "topography"):
        (export / "in_game/common" / d).mkdir(parents=True)
    with pytest.raises(ValueError, match="no attribute row"):   # grasslands is the reference vegetation: no inject block carries it
        wb_modifiers.write_class_injects(c, export, tmp_path, tmp_path, effects_config={"vegetation": {"grasslands": {"local_road_building_time": 0.1}}})


def _game_and_handover():
    """(repo, vanilla root, contract) of this checkout, or a skip when the vanilla mirror or the handover is missing."""
    from prosper_or_perish_constructor.worldbuilder.contract import load_config, load_contract
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    repo = Path(__file__).resolve().parents[1]
    vanilla = vanilla_root(repo, repo / "constructor.toml")
    if not (vanilla / wb_modifiers.MODIFIER_TYPES_DIR).is_dir():
        pytest.skip(f"vanilla game files not available at {vanilla}")
    handover = load_config(repo, repo / "constructor.toml").handover
    if not (handover / "attribute_rows.csv").is_file():
        pytest.skip(f"World Builder handover not available at {handover}")
    return repo, vanilla, load_contract(handover)


def _effects_config(repo: Path) -> dict:
    import tomllib
    return tomllib.loads((repo / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]["attribute_effects"]


def test_attribute_effects_config_is_small_and_names_game_modifiers_and_handover_classes():
    repo, vanilla, contract = _game_and_handover()
    config = _effects_config(repo)
    effects = wb_modifiers.attribute_effects(config, contract, wb_modifiers.game_modifier_types(vanilla))   # raises on anything unknown
    assert effects and set(config) <= set(wb_modifiers.ATTRIBUTE_EFFECT_ATTRIBUTES)
    for (attribute, value), lines in effects.items():
        for key, number in lines.items():
            limit = 0.15 if key.endswith("_output_modifier") else 0.5    # Jan 2026-11-22: keep the output lines small
            assert abs(number) <= limit, (attribute, value, key, number)


def test_built_mod_carries_and_shows_the_attribute_effects():
    """The class injects and static modifiers of the built mod hold every configured line, and the location-window
    chips (attribute_tooltips views, read from the files the game loads) show it: goods output in the goods table,
    the rest among the effects, on top of the class's own line."""
    import re

    from prosper_or_perish_constructor import attribute_tooltips as tt

    repo, vanilla, contract = _game_and_handover()
    mod = repo / "mod/pp"
    effects = wb_modifiers.attribute_effects(_effects_config(repo), contract)
    views = tt.build_views(vanilla, mod)
    by_view = {(view.attribute, view.value): view for attribute_views in views.values() for view in attribute_views}
    statics = (mod / wb_modifiers.STATIC_MODIFIERS_PATH).read_text(encoding="utf-8-sig")
    for (attribute, value), lines in effects.items():
        if attribute in wb_modifiers.STATIC_ATTRIBUTES:
            block = _block(statics, wb_modifiers.STATIC_ATTRIBUTES[attribute] + value)
            view = by_view[("soil" if attribute == "soil_type" else attribute, value)]
            own: dict[str, str] = {}
        else:
            key = wb_modifiers.game_key_of(contract, attribute, value)
            inject = (mod / "in_game/common" / wb_modifiers.CLASS_DIRS[attribute] / "pp_wb_attribute_rows.txt").read_text(encoding="utf-8-sig")
            block = _block(inject, f"TRY_INJECT:{key}")
            view = by_view[(attribute, key)]
            files = [p for p in tt.game_files(vanilla, mod, f"in_game/common/{wb_modifiers.CLASS_DIRS[attribute]}") if p.name != "pp_wb_attribute_rows.txt"]
            own = tt.modifier_lines(tt.definitions(files)[key], "location_modifier")   # the class without the mod's inject
        for name, number in lines.items():
            assert f"{name} = {wb_modifiers._fmt_fine(number)}" in block, (attribute, value, name)   # no vanilla class has these output lines
            good = re.fullmatch(r"local_(\w+)_output_modifier", name)
            if good:
                assert (good[1], pytest.approx(number)) in view.goods, (attribute, value, name)
            else:
                assert float(view.effects[name]) == pytest.approx(float(own.get(name, 0)) + number), (attribute, value, name)


def _cap_types(gates: dict[str, str], terms: list[dict], group: str = "") -> pl.DataFrame:
    equation = json.dumps({"base_levels": 2, "levels_per_development_point": 0.0, "class_terms": terms})
    return pl.DataFrame({"building": list(gates), "gate_json": list(gates.values()), "cap_group": [group] * len(gates),
                         "cap_equation_json": [equation] * len(gates)})


def test_cap_terms_no_buildable_location_meets_are_dropped():
    """A class the building's gate rules out, or that no location passing the gate has, adds nothing to any cap: its
    term goes (Steam, 2026-12-02: mediterranean climate listed levels of irrigated fields nobody can build there)."""
    from prosper_or_perish_constructor.worldbuilder import contract as wb_contract

    terms = [{"attribute": "climate", "value": "tropical", "levels": 1}, {"attribute": "climate", "value": "mediterranean", "levels": 3},
             {"attribute": "vegetation", "value": "jungle", "levels": 4}, {"attribute": "vegetation", "value": "tundra", "levels": 4},
             {"attribute": "is_coastal", "value": "True", "levels": 1}]
    locations = pl.DataFrame({"location_tag": ["a", "b"], "climate": ["tropical", "mediterranean"], "vegetation": ["jungle", "tundra"],
                              "is_coastal": ["true", "false"]})
    types = _cap_types({"paddy": '[{"climate": ["tropical"]}]'}, terms)
    dead = wb_contract.unreachable_cap_terms(types, locations)["paddy"]
    assert [(t["attribute"], t["value"]) for t in dead] == [("climate", "mediterranean"), ("vegetation", "tundra")]
    kept = json.loads(wb_contract.drop_unreachable_cap_terms(types, locations)["cap_equation_json"][0])
    assert [t["value"] for t in kept["class_terms"]] == ["tropical", "jungle", "True"] and kept["base_levels"] == 2
    # buildings sharing a cap share its rows: a class one of them can meet stays for all of them
    group = _cap_types({"paddy": '[{"climate": ["tropical"]}]', "oasis": '[{"climate": ["mediterranean"]}]'}, terms, group="water")
    assert wb_contract.unreachable_cap_terms(group, locations) == {"paddy": [], "oasis": []}
    # no gate: every class a location has stays
    assert wb_contract.unreachable_cap_terms(_cap_types({"management": "[]"}, terms), locations) == {"management": []}


def test_handover_caps_carry_only_reachable_terms_and_keep_every_cap():
    """The loaded handover has no unreachable cap term left, dropping them changed no cap at any location that can
    hold the building, and the built mod's cap equations name none of them (so no tooltip shows one)."""
    from prosper_or_perish_constructor.worldbuilder import contract as wb_contract

    repo, _, contract = _game_and_handover()
    raw = pl.read_csv(contract.root / "building_types.csv", infer_schema_length=100000)
    dead = wb_contract.unreachable_cap_terms(raw, contract.location_attributes)
    assert not any(wb_contract.unreachable_cap_terms(contract.building_types, contract.location_attributes).values())
    locations = list(contract.location_attributes.iter_rows(named=True))
    after = {str(r["building"]): json.loads(str(r["cap_equation_json"])) for r in contract.building_types.iter_rows(named=True)}
    for row in raw.iter_rows(named=True):
        kind, gate, before = str(row["building"]), json.loads(str(row["gate_json"])), json.loads(str(row["cap_equation_json"]))
        assert len(before["class_terms"]) - len(after[kind]["class_terms"]) == len(dead[kind])
        for location in locations:
            if wb_contract.gate_matches(gate, location):
                assert wb_buildings.cap_levels(before, location, 1.0, 99) == wb_buildings.cap_levels(after[kind], location, 1.0, 99), (kind, location["location_tag"])
    caps = repo / "mod/pp" / wb_buildings.CAPS_PATH
    if not caps.is_file():
        pytest.skip(f"built mod not available at {caps}")
    text = caps.read_text(encoding="utf-8-sig")
    cfg = wb_contract.load_config(repo, repo / "constructor.toml")
    for row in raw.iter_rows(named=True):
        kind, group = str(row["building"]), str(row.get("cap_group") or "")
        key = cfg.building_map[kind]
        names = [n for n in (f"pp_wb_cap_{key}_terms", f"pp_wb_cap_{group or key}_shared") if f"\n{n} = {{" in text]
        assert names, kind
        for name in names:
            block = _block(text, "\n" + name)
            for term in dead[kind]:
                label = f'BUILDING_LEVEL_WB_{str(term["attribute"]).upper()}_{str(term["value"]).upper()}"'
                assert label not in block, (name, term)


def test_dominant_parents_take_the_first_vanilla_class_of_the_handover(tmp_path):
    (tmp_path / wb_modifiers.VANILLA_COUNTS_FILE).write_text(
        "attribute,game_key,vanilla_class,locations\nclimate,steppe,cold_semi_arid,9\nclimate,steppe,arid,2\n"
        "vegetation,bog,forest,3\n", encoding="utf-8")
    assert wb_modifiers.dominant_parents(tmp_path, "climate") == {"steppe": "cold_arid"}   # the 1.4 class reads as its parent
    assert wb_modifiers.dominant_parents(tmp_path, "vegetation") == {"bog": "forest"}
