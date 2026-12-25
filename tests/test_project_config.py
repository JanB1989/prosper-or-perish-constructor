import csv
import csv
import json
import os
import re
from pathlib import Path


from eu5_building_pipeline.template import load_template
from eu5gameparser.clausewitz.parser import parse_file, parse_text
from eu5gameparser.clausewitz.serializer import normalized_value
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.domain.availability import annotate_building_data_availability
from eu5gameparser.domain.eu5 import load_eu5_data
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory
from eu5_mod_orchestrator.adapters.parser import load_raw_material_goods
from eu5_mod_orchestrator.blueprints import accepted_blueprint_files, enabled_manifest_entries, validate_blueprint_file
from eu5_mod_orchestrator.config import load_project_config
from prosper_or_perish_constructor import cli
from prosper_or_perish_constructor.rural_capacity import capacity_max_omitted_buildings_by_building

WATER_CONTROL_BUILDINGS = (
    "land_clearance", "field_drainage", "irrigation_systems", "qanats", "irrigated_fields", "bund", "terraces",
    "polders", "khmer_baray", "aqueduct_system",
)
from prosper_or_perish_constructor.vanilla_setup import (
    expand_town_setup,
    parse_setup_model,
    parse_town_setups,
)
from prosper_or_perish_constructor import yaml_io


ROOT = Path(__file__).resolve().parents[1]


def _stockpile_building_gold(gold: float) -> float:
    """Branch stockpile-prices: a building price in gold x1.5 x [tier_lines] price_factor (the rank build efficiency,
    2026-11-06), in steps of 5 (prices/zz_pp_building_price_stockpile.txt)."""
    from prosper_or_perish_constructor import tier_lines

    return float(tier_lines.final_gold(gold * 1.5, tier_lines.load_config(ROOT / "constructor.toml")))
MOD_ROOT = ROOT / "mod" / "pp"


def _own_price(buildings: dict, building: str) -> str | None:
    """The building's own price key (None = the age price): the estate co-payment (estate_copay.py) writes its
    group's key, with the same gold, into the building's block."""
    from prosper_or_perish_constructor.estate_copay import own_price_keys

    own = own_price_keys(MOD_ROOT)
    return own[building] if building in own else buildings[building]["price"]


def _own_price_kind(buildings: dict, building: str) -> str:
    from prosper_or_perish_constructor.estate_copay import own_price_keys

    own = own_price_keys(MOD_ROOT)
    if building in own:
        return "explicit" if own[building] else "baseline_age"
    return buildings[building]["price_kind"]
ESTATE_PRIVILEGE_ADJUSTMENTS = (
    MOD_ROOT / "in_game" / "common" / "estate_privileges" / "pp_estate_privilege_adjustments.txt"
)
GOVERNMENT_REFORM_ADJUSTMENTS = (
    MOD_ROOT / "in_game" / "common" / "government_reforms" / "pp_government_reform_adjustments.txt"
)
ESTATE_ADJUSTMENTS = MOD_ROOT / "in_game" / "common" / "estates" / "pp_estate_adjustments.txt"
GOODS_DEMAND = MOD_ROOT / "in_game" / "common" / "goods_demand" / "pp_new_goods_demands.txt"
LAW_ADJUSTMENTS = MOD_ROOT / "in_game" / "common" / "laws" / "pp_law_adjustments.txt"
PROSPERITY_ADVANCES = MOD_ROOT / "in_game" / "common" / "advances" / "pp_prosperity_advances_adjustments.txt"
SOCIETAL_VALUE_ADJUSTMENTS = (
    MOD_ROOT / "in_game" / "common" / "societal_values" / "pp_societal_value_adjustments.txt"
)
GOODS_CATEGORIES = ROOT / "config" / "goods_categories.csv"
PROVINCE_FOOD_SALES_GOOD = MOD_ROOT / "in_game" / "common" / "goods" / "pp_goods_province_food_sales.txt"
OFFSET_GOOD = MOD_ROOT / "in_game" / "common" / "goods" / "pp_goods_offset.txt"
SCRIPT_VALUES_ROOT = MOD_ROOT / "in_game" / "common" / "script_values"
BUILDING_CAPS = SCRIPT_VALUES_ROOT / "pp_building_caps.txt"
FARMING_CAPACITY = SCRIPT_VALUES_ROOT / "pp_farming_capacity.txt"
FISHING_CAPACITY = SCRIPT_VALUES_ROOT / "pp_fishing_capacity.txt"
FOREST_CAPACITY = SCRIPT_VALUES_ROOT / "pp_forest_capacity.txt"
BUILDING_CAPACITY_SCRIPT_VALUE_FILES = (
    BUILDING_CAPS,
    FARMING_CAPACITY,
    FISHING_CAPACITY,
    FOREST_CAPACITY,
)
BUILDING_CAP_ADJUSTMENTS = SCRIPT_VALUES_ROOT / "pp_building_cap_adjustments.txt"
BUILDING_CAPACITY_VALUES = SCRIPT_VALUES_ROOT / "pp_building_capacity_values.txt"
BUILDING_TYPE_ROOT = MOD_ROOT / "in_game" / "common" / "building_types"
GOLD_TO_JEWELRY_BUILDINGS = BUILDING_TYPE_ROOT / "pp_gold_to_jewelry_buildings.txt"
EMPLOYMENT_SYSTEMS_ROOT = MOD_ROOT / "in_game" / "common" / "employment_systems"
PRODUCTION_METHODS_ROOT = MOD_ROOT / "in_game" / "common" / "production_methods"
GAME_START = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_game_start.txt"
STARTING_PROVINCE_FOOD_ACTION = (
    MOD_ROOT / "in_game" / "common" / "on_action" / "pp_starting_province_food.txt"
)
STARTING_PROVINCE_FOOD_VALUE = SCRIPT_VALUES_ROOT / "pp_starting_province_food.txt"
BUILDING_CULLING = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_building_culling.txt"
BUILDING_CAPACITY_CULLING_V2 = (
    MOD_ROOT / "in_game" / "common" / "on_action" / "pp_building_capacity_culling_v2.txt"
)
AI_LOGISTICS_BUILDING_EFFECTS = (
    MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_ai_logistics_building_effects.txt"
)
ESTATE_SETUP_CULLING = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_estate_setup_culling.txt"
ESTATE_START_PRESERVATION = (
    MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_estate_start_preservation.txt"
)
CAPACITY_CULLING_EFFECTS = (
    MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_capacity_culling_effects.txt"
)
COUNTRY_FOUR_YEARLY = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_country_four_yearly.txt"
COUNTRY_YEARLY = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_country_yearly.txt"
AI_BUILDING_REVIEW_EFFECTS = (
    MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_ai_building_review_effects.txt"
)
VICTUALS_IMPORT_TRIGGERS = (
    MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_tavern_triggers.txt"
)
MARKET_FOOD_PRICE_EXTREME_ON_ACTION = (
    MOD_ROOT / "in_game" / "common" / "on_action" / "pp_market_food_price_extremes.txt"
)
MARKET_FOOD_PRICE_EXTREMES = (
    MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_market_food_price_extremes.txt"
)
CAPACITY_CULLING_DEBUG_EVENT = (
    MOD_ROOT / "in_game" / "events" / "debug" / "pp_capacity_culling_debug.txt"
)
LOCATION_RANKS = MOD_ROOT / "in_game" / "common" / "location_ranks" / "pp_location_rank_adjustments.txt"
FOOD_MAP_MODES = MOD_ROOT / "in_game" / "gfx" / "map" / "map_modes" / "pp_food_map_modes.txt"
SITUATION_ROOT = MOD_ROOT / "in_game" / "common" / "situations"
PRICE_ROOT = MOD_ROOT / "in_game" / "common" / "prices"
MODIFIER_TYPE_DEFINITIONS = MOD_ROOT / "main_menu" / "common" / "modifier_type_definitions"
MODIFIER_ICONS = MOD_ROOT / "main_menu" / "common" / "modifier_icons"
GAME_CONCEPT_ROOT = MOD_ROOT / "main_menu" / "common" / "game_concepts"
LOCALIZATION_ROOT = MOD_ROOT / "main_menu" / "localization" / "english"
STARTING_PROVINCE_FOOD_RULES = (
    MOD_ROOT / "main_menu" / "common" / "game_rules" / "pp_starting_province_food_rules.txt"
)
CAPACITY_PRECALC = MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_capacity_precalc.txt"
RGO_STATIC_BONUSES = MOD_ROOT / "in_game" / "common" / "static_modifiers" / "pp_rgo_static_bonuses.txt"
RGO_STATIC_BONUS_EFFECTS = (
    MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_rgo_static_bonus_effects.txt"
)
RAW_MATERIAL_CHANGED = MOD_ROOT / "in_game" / "common" / "on_action" / "pp_raw_material_changed.txt"
COLUMBIAN_EXCHANGE_RGO_REFRESH_ACTIONS = (
    MOD_ROOT
    / "in_game"
    / "common"
    / "generic_actions"
    / "pp_columbian_exchange_rgo_refresh.txt"
)
COLUMBIAN_EXCHANGE_DEBUG_EVENT = (
    MOD_ROOT / "in_game" / "events" / "debug" / "pp_columbian_exchange_debug.txt"
)
BUILDING_BLUEPRINT_ROOT = ROOT / "blueprints" / "accepted" / "buildings"
WHEAT_FARM_BLUEPRINT = BUILDING_BLUEPRINT_ROOT / "wheat_farm.yml"
WHEAT_MODEL_FARM_BLUEPRINT = BUILDING_BLUEPRINT_ROOT / "wheat_model_farm.yml"
# The crop farm chains of config/crop_farms.toml, stem-major, tier 0..3 within a chain.
CROP_FARM_STEMS = ("wheat", "rice", "millet", "maize", "legume", "potato", "olive", "cattle")
CROP_FARM_TIER_SUFFIXES = ("farm", "farmstead", "rotations", "model_farm")
CROP_FARM_BUILDINGS = tuple(f"{stem}_{suffix}" for stem in CROP_FARM_STEMS for suffix in CROP_FARM_TIER_SUFFIXES)
LAND_FARM_BUILDINGS = (
    *CROP_FARM_BUILDINGS,
    "fruit_orchard",
    "nursery_orchard",
    "pomological_orchard",
    "sheep_farms",
    "hurdled_sheepcotes",
    "enclosed_sheep_walks",
    "horse_breeders",
    "stud_farm",
    "elephant_kraal",
    "elephant_hunting_grounds",
    "eng_royal_forest",
    "camel_herders",
    "camel_stud",
    "fiber_crops_farm",
    "fiber_dressing_yard",
    "cotton_plantation",
    "cotton_farm",
    "market_cotton_farm",
    "sugar_plantation",
    "sugarcane_farm",
    "trapiche_sugarcane_farm",
    "tobacco_plantation",
    "tobacco_farm",
    "market_tobacco_farm",
    "dye_plantation",
    "chili_plantation",
    "clove_grove",
    "cocoa_grove",
    "managed_cocoa_grove",
    "coffee_grove",
    "terraced_coffee_grove",
    "incense_grove",
    "pepper_garden",
    "managed_pepper_garden",
    "saffron_croft",
    "saffron_kiln_croft",
    "sericulture_farm",
    "regulated_sericulture_farm",
    "simplers_grove",
    "tea_garden",
    "tea_sorting_garden",
    "vineyard_estate",
)
LAND_FARM_BLUEPRINTS = tuple(BUILDING_BLUEPRINT_ROOT / f"{key}.yml" for key in LAND_FARM_BUILDINGS)
FISH_CAP_BUILDINGS = (
    "fishing_village",
    "net_curing_yard",
    "ocean_fishery",
    "drift_net_fishery",
    "offshore_fishery",
)
FOREST_CAP_BUILDINGS = (
    "forest_village",
    "managed_forest_village",
    "lumber_mill",
    "water_sawmill",
    "lumber_mill_improved",
)
FISH_CAPACITY_MAX_VALUES = tuple(f"fish_capacity_max_{key}" for key in FISH_CAP_BUILDINGS)
FOREST_CAPACITY_MAX_VALUES = tuple(f"forest_capacity_max_{key}" for key in FOREST_CAP_BUILDINGS)
FISH_CAP_BLUEPRINTS = tuple(BUILDING_BLUEPRINT_ROOT / f"{key}.yml" for key in FISH_CAP_BUILDINGS)
FOREST_CAP_BLUEPRINTS = tuple(BUILDING_BLUEPRINT_ROOT / f"{key}.yml" for key in FOREST_CAP_BUILDINGS)
FISH_CAP_MAX_OMISSIONS = capacity_max_omitted_buildings_by_building(
    blueprint_root=BUILDING_BLUEPRINT_ROOT,
    capacity_buildings=FISH_CAP_BUILDINGS,
)
FOREST_CAP_MAX_OMISSIONS = capacity_max_omitted_buildings_by_building(
    blueprint_root=BUILDING_BLUEPRINT_ROOT,
    capacity_buildings=FOREST_CAP_BUILDINGS,
)
EXCLUDED_FARM_CAP_BUILDINGS = (
    "perfumery",
    "cookshop",
    "public_kitchen",
    "saltpeter_guild",
    "saltpeter_workshop",
    "putrefaction_mill",
    "putrefaction_works",
    "fishing_village",
    "net_curing_yard",
    "ocean_fishery",
    "drift_net_fishery",
    "offshore_fishery",
    "pearl_fishery",
    "forest_village",
    "managed_forest_village",
    "lumber_mill",
    "water_sawmill",
    "lumber_mill_improved",
    "charcoal_maker",
    "improved_charcoal_maker",
    "ivory_hunting_camp",
    "coastal_saltern",
    "salt_mine",
    "salt_mine_improved",
    "inland_saltworks",
    "engineered_brine_saltworks",
    "saltpeter_beds",
    "sand_pit",
    "sand_washery",
    "stone_quarry",
)

FOOD_SECURITY_PRIORITY_GROUPS = {
    "food_storage": (
        125000,  # 2026-12-02 (Jan): above every other food tag (was 85000)
        "Food storage remains a high priority to limit food fluctuations for AI.",
        ("granary",),
    ),
    "direct_food_production": (
        110000,
        "Direct food production needs second highest priority so we do not enter starvation loops.",
        ("cookshop", "public_kitchen"),
    ),
    "food_distribution": (
        120000,
        "Taverns and Victualling Yards receive the highest food-security priority so prepared food is distributed reliably.",
        ("tavern",),
    ),
    "water_control": (
        95000,
        (
            "Irrigation and other water-control buildings need high priority so food production "
            "or capacity are not destroyed through underemployment."
        ),
        ("irrigation_systems", "bund", "terraces", "polders", "khmer_baray", "incamisana", "land_clearance", "field_management", "field_management_convertible", "field_management_improved", "field_drainage", "irrigated_fields", "paddy_water_control", "qanats"),
    ),
    "staple_food_production": (
        90000,
        (
            "Staple-food producer buildings need to be manned first to avoid being outcompeted "
            "by non-food-related buildings."
        ),
        (
            *CROP_FARM_BUILDINGS,
            "fishing_village",
            "net_curing_yard",
            "ocean_fishery",
            "drift_net_fishery",
            "offshore_fishery",
            "fruit_orchard",
            "nursery_orchard",
            "pomological_orchard",
            "forest_village",
            "managed_forest_village",
            "sheep_farms",
            "hurdled_sheepcotes",
            "enclosed_sheep_walks",
        ),
    ),
}
FOOD_SECURITY_GENERAL_PRIORITY_TAG = "pp_food_security_priority"
FOOD_SECURITY_PRIORITY_TAGS_BY_GROUP = {
    "food_storage": "pp_food_storage_priority",
    "direct_food_production": "pp_direct_food_priority",
    "food_distribution": "pp_food_distribution_priority",
    "water_control": "pp_water_control_priority",
    "staple_food_production": "pp_staple_food_priority",
}
EDUCATION_PRIORITY_TAG = "pp_education_priority"
EDUCATION_PRIORITY_BONUS = 20000000
EDUCATION_PRIORITY_BUILDINGS = ("library", "university", "pp_village_school", "pp_trade_school")
EDUCATION_POP_TYPES = {
    "library": "clergy",
    "university": "clergy",
    "pp_village_school": "clergy",
    "pp_trade_school": "burghers",
}
# Literacy rework 2026-11-25 (Jan): the Library's promotion speed moved to the Village School, its burgher room to the
# Trade School; the Library has neither any more.
EDUCATION_PROMOTION_SPEEDS = {
    "library": None,
    "university": 0.0025,  # half steps 2026-11-29 (0.005 / 0.002 until then)
    "pp_village_school": 0.001,
    "pp_trade_school": None,
}
EDUCATION_DESIRED_POP_MODIFIERS = {
    # spare room (2026-11-27, Jan): the schooling buildings give room for the classes they teach, which new production
    # buildings hire from (AGENTS.md "Job Room"). Burghers and laborers x 5: their flat room counts a fifth.
    # half steps 2026-11-29: half per level, twice the levels
    "library": {"local_burghers_desired_pop": 0.625, "local_clergy_desired_pop": 0.05, "local_nobles_desired_pop": 0.025},
    "pp_village_school": {"local_laborers_desired_pop": 0.5},  # 0.1 idle laborers x 5 (no soldiers)
    "pp_trade_school": {"local_burghers_desired_pop": 1.35},  # 0.25 x 5 of its own + 4 x its 0.025 jobs given back (job_room.py)
    "university": {
        "local_burghers_desired_pop": 1.5,
        "local_clergy_desired_pop": 0.15,
        "local_nobles_desired_pop": 0.1,
    },
}
EDUCATION_MAINTENANCE_INPUTS = {
    "library": {  # half steps 2026-11-29: no paper (0.2 / 0.5 / 0.1 until then)
        "books": 0.1,
        "glass": 0.025,
    },
    "university": {  # half per level since 2026-11-29
        "paper": 0.5,
        "books": 0.25,
        "glass": 0.25,
        "beeswax": 0.05,
    },
}
EMPLOYMENT_SYSTEMS_WITH_FOOD_SECURITY_PRIORITY = (
    "equality",
    "first_come_first_serve",
    "capitalism",
    "capitalism_prioritising_infrastructure",
    "capitalism_prioritising_infrastructure_trade",
    "capitalism_prioritising_infrastructure_trade_and_culture",
)
FOOD_SECURITY_WORKER_BUILDINGS = {
    "cookshop": ("laborers", 1),
    "public_kitchen": ("laborers", 1),
    "tavern": ("nobles", 0.001),
    "granary": ("laborers", 0.05),  # 2026-12-02 (Jan): 50 laborers a level (was 0.25)
}
NORMALIZED_PRODUCTION_SITE_CATEGORIES = {
    "rgo_building_category",
    "village_category",
    "colonial_category",
}
NORMALIZED_DIRECT_PRODUCTION_BUILDINGS = {"cookshop", "public_kitchen"}
NORMALIZED_EXCLUDED_PRODUCTION_BUILDINGS = {"victualling_yard", "tavern"}


def test_constructor_config_loads() -> None:
    config = load_project_config(ROOT / "constructor.toml")

    assert config.name == "Prosper or Perish Constructor"
    assert config.mod_root == ROOT / "mod" / "pp"
    if (ROOT / "constructor.local.toml").exists():
        assert config.deploy_target is not None
    else:
        assert config.deploy_target is None
    assert config.accepted_blueprints_dir == ROOT / "blueprints" / "accepted"
    assert config.profile == "constructor"
    assert config.load_order_path == ROOT / "constructor.load_order.toml"
    assert config.building_outputs.prefix == "pp_"
    assert config.building_outputs.building_types == "in_game/common/building_types/zz_{prefix}{tag}.txt"
    assert config.building_artifact_dir == ROOT / "artifacts" / "data" / "buildings"
    assert config.savegame_artifact_dir == ROOT / "artifacts" / "data" / "savegame"
    assert config.graph_dir == ROOT / "graphs"
    assert config.blueprint_evaluation.raw_input_efficiency_per_good == 0.05
    assert config.blueprint_evaluation.profit_percent_min == -0.30
    assert config.blueprint_evaluation.profit_percent_max == 0.30
    assert config.blueprint_evaluation.base_output_per_1k_min == 0.07
    assert config.blueprint_evaluation.base_output_per_1k_max == 0.15
    assert config.blueprint_evaluation.throughput_gold_per_1k["laborers"] == 1.5
    assert config.blueprint_evaluation.age_throughput_growth == 0.10
    assert config.blueprint_evaluation.throughput_tolerance == 0.30
    assert config.blueprint_evaluation.amortization_months_min == 120.0
    assert config.blueprint_evaluation.amortization_months_max == 360.0
    assert config.blueprint_evaluation.employment_size_constants == {}
    infrastructure_modifiers = config.blueprint_evaluation.modifier_categories["infrastructure_category"]
    assert infrastructure_modifiers.modifiers == (
        "market_access",
        "local_market_access",
        "free_building_levels",
        "local_distance_from_capital_speed_propagation",
    )


def test_constructor_path_configuration_is_portable_and_documented(tmp_path: Path) -> None:
    load_order_text = (ROOT / "constructor.load_order.toml").read_text(encoding="utf-8")
    load_order_example = (ROOT / "constructor.load_order.example.toml").read_text(encoding="utf-8")
    local_example = (ROOT / "constructor.local.example.toml").read_text(encoding="utf-8")

    assert r'C:\Games\steamapps\common\Europa Universalis V' in load_order_text
    assert "/mnt/c/Games/steamapps/common/Europa Universalis V" in load_order_text
    assert "Windows drive paths on WSL/Linux" in load_order_text
    assert 'root = "mod/pp"' in load_order_text

    assert r'C:\Games\steamapps\common\Europa Universalis V' in load_order_example
    assert "/mnt/c/Games/steamapps/common/Europa Universalis V" in load_order_example
    assert "/mnt/d/SteamLibrary/steamapps/common/Europa Universalis V" in load_order_example
    assert 'root = "mod/pp"' in load_order_example

    assert "/mnt/c/Users/<windows-user>/Documents/Paradox Interactive/Europa Universalis V" in local_example

    # The tracked file on its own, without a machine-local constructor.load_order.local.toml override.
    tracked = tmp_path / "constructor.load_order.toml"
    tracked.write_text(load_order_text, encoding="utf-8")
    load_order = LoadOrderConfig.load(tracked)
    expected_vanilla_root = (
        Path(r"C:\Games\steamapps\common\Europa Universalis V")
        if os.name == "nt"
        else Path("/mnt/c/Games/steamapps/common/Europa Universalis V")
    )
    assert load_order.vanilla_root == expected_vanilla_root


def test_published_docs_examples_do_not_embed_local_constructor_roots() -> None:
    docs_examples = ROOT / "docs" / "examples"
    forbidden = (
        "/" + "mnt/c/Development/ProsperOrPerishConstructor",
        "C:" + r"\Development\ProsperOrPerishConstructor",
        "/" + "home/jan/development/ProsperOrPerishConstructor",
    )
    offenders: list[str] = []
    for path in docs_examples.glob("*"):
        if path.suffix not in {".html", ".json"}:
            continue
        text = path.read_text(encoding="utf-8")
        for needle in forbidden:
            if needle in text:
                offenders.append(f"{path.relative_to(ROOT)}: {needle}")

    assert not offenders


def test_accepted_blueprints_validate() -> None:
    for blueprint in accepted_blueprint_files(ROOT / "blueprints" / "accepted"):
        validate_blueprint_file(blueprint)


def test_building_blueprints_do_not_emit_orphaned_optional_comparisons() -> None:
    pattern = re.compile(r"^\s*\? =", re.MULTILINE)
    offenders: list[str] = []
    for path in accepted_blueprint_files(ROOT / "blueprints" / "accepted"):
        if pattern.search(path.read_text(encoding="utf-8-sig")):
            offenders.append(str(path.relative_to(ROOT)))
    for path in BUILDING_TYPE_ROOT.glob("*.txt"):
        if pattern.search(path.read_text(encoding="utf-8-sig")):
            offenders.append(str(path.relative_to(ROOT)))

    assert not offenders




def test_granary_storage_and_startup_placement_are_compatible() -> None:
    granary_text = (BUILDING_BLUEPRINT_ROOT / "granary.yml").read_text(encoding="utf-8-sig")
    assert "local_food_preservation_efficiency_modifier = 0.03" in granary_text
    assert "local_food_capacity = 600" in granary_text
    assert "local_food_capacity_modifier = 0.15" in granary_text
    assert "price = pp_granary_price" in granary_text
    # one Granary site per province (2026-10-06, Jan) and a flat AI weight where a level would fill
    assert "is_province_capital = yes" in granary_text
    assert "value = pp_granary_ai_weight" in granary_text
    # the capital test sits in allow: the engine removes buildings whose location_potential fails after a change of
    # owner (run 31ef07ce: half of the conquered capital Granaries gone), allow only gates new levels
    potential = granary_text.partition("location_potential = {")[2].split("\n        }", 1)[0]
    assert "is_province_capital" not in potential
    assert "allow = {\n            is_province_capital = yes" in granary_text
    for rank in ("rural_settlement", "town", "city", "megalopolis"):   # every rank (the flags; no rank test needed)
        assert f"\n        {rank} = yes" in granary_text


def test_no_blueprint_tests_the_province_capital_in_location_potential() -> None:
    # The engine re-checks location_potential when a location changes owner and removes the building if it fails
    # (run 31ef07ce, 2026-10-06: about half of the conquered Granaries and Taverns gone even where the location stayed
    # the province capital). Capital tests belong in allow, which only gates new levels.
    offenders = []
    for path in sorted(BUILDING_BLUEPRINT_ROOT.glob("*.yml")):
        text = re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig"))
        for match in re.finditer(r"location_potential\s*=\s*\{", text):
            depth, end = 1, match.end()
            while depth and end < len(text):
                depth += {"{": 1, "}": -1}.get(text[end], 0)
                end += 1
            if "is_province_capital" in text[match.end():end]:
                offenders.append(path.stem)
    assert offenders == []


def test_food_security_priority_syntax_matches_vanilla_employment_systems() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_game = load_order.vanilla_root / "game"
    building_readme = (
        vanilla_game / "in_game" / "common" / "building_types" / "readme.txt"
    ).read_text(encoding="utf-8-sig")
    employment_readme = (
        vanilla_game / "in_game" / "common" / "employment_systems" / "readme.txt"
    ).read_text(encoding="utf-8-sig")
    employment_defaults = (
        vanilla_game / "in_game" / "common" / "employment_systems" / "00_default.txt"
    ).read_text(encoding="utf-8-sig")
    building_scope_example = (
        vanilla_game / "in_game" / "common" / "generic_actions" / "japanese_shogunate.txt"
    ).read_text(encoding="utf-8-sig")

    assert "# - custom_tags = { <strings> }" in building_readme
    assert "# priority = script value to return the building priority" in employment_readme
    assert "priority = {\n\t\tvalue = building_potential_profit" in employment_defaults
    assert "building_type = building_type:kokufu" in building_scope_example


def test_building_types_do_not_render_unsupported_priority_fields() -> None:
    priority_field = re.compile(r"^\s*priority\s*=", re.MULTILINE)
    roots = (BUILDING_BLUEPRINT_ROOT, BUILDING_TYPE_ROOT)
    offenders = [
        path.relative_to(ROOT).as_posix()
        for root in roots
        for path in sorted(root.glob("*.*"))
        if priority_field.search(path.read_text(encoding="utf-8-sig"))
    ]

    assert offenders == []


def test_local_governor_replacement_keeps_vanilla_non_capital_location_gate() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_capital_buildings = (
        load_order.vanilla_root
        / "game"
        / "in_game"
        / "common"
        / "building_types"
        / "capital_buildings.txt"
    )
    vanilla_entries = {
        entry.key: entry.value for entry in parse_file(vanilla_capital_buildings).entries
    }
    mod_entries = {
        entry.key: entry.value for entry in parse_file(GOLD_TO_JEWELRY_BUILDINGS).entries
    }

    vanilla_governor = vanilla_entries["local_governor"]
    mod_governor = mod_entries["REPLACE:local_governor"]
    assert isinstance(vanilla_governor, CList)
    assert isinstance(mod_governor, CList)

    vanilla_location_potential = _entry_values(vanilla_governor)["location_potential"]
    mod_location_potential = _entry_values(mod_governor)["location_potential"]
    assert isinstance(vanilla_location_potential, CList)
    assert isinstance(mod_location_potential, CList)

    def canon(value: object) -> object:
        if isinstance(value, CList):
            return tuple((entry.key, entry.op, canon(entry.value)) for entry in value.entries)
        return str(value)

    # EU5 1.4: the non-capital gate is is_capital = no, next to the Seat of the Itinerant Court and King's Manor
    # exclusions; the mod's replacement keeps every vanilla location gate.
    vanilla_gates = canon(vanilla_location_potential)
    mod_gates = canon(mod_location_potential)
    assert ("is_capital", "=", "False") in vanilla_gates  # the parser reads "no" as False
    assert [gate for gate in vanilla_gates if gate not in mod_gates] == []


EMPLOYMENT_PRIORITY_BONUS = SCRIPT_VALUES_ROOT / "pp_employment_priority.txt"
EMPLOYMENT_PRIORITY_TIER_GAP = 1000  # > the systems' own values (building_index 0..~53, monthly profit ~0..40)


def test_employment_systems_add_the_shared_priority_bonus_once() -> None:
    # One bonus for all six systems; the tiers sit far enough apart that the system's own value only orders buildings
    # within a tier (the engine sorts by priority; only the order and ties count).
    employment_text = (EMPLOYMENT_SYSTEMS_ROOT / "pp_food_security_priorities.txt").read_text(encoding="utf-8-sig")
    assert "has_tag" not in employment_text
    employment_systems = _database_entries(EMPLOYMENT_SYSTEMS_ROOT)
    for system in EMPLOYMENT_SYSTEMS_WITH_FOOD_SECURITY_PRIORITY:
        system_block = employment_systems[system]
        assert isinstance(system_block, CList)
        priority_block = _entry_values(system_block)["priority"]
        assert isinstance(priority_block, CList)
        adds = [entry.value for entry in priority_block.entries if entry.key == "add"]
        assert adds.count("pp_employment_priority_bonus") == 1, system

    bonus = {entry.key: entry.value for entry in parse_file(EMPLOYMENT_PRIORITY_BONUS).entries}
    assert "pp_employment_priority_bonus" in bonus
    bonus_text = EMPLOYMENT_PRIORITY_BONUS.read_text(encoding="utf-8-sig")
    tiers = sorted({int(value) for value in re.findall(r"add = (\d+)", bonus_text)})
    assert all(b - a >= EMPLOYMENT_PRIORITY_TIER_GAP for a, b in zip(tiers, tiers[1:]))
    # the vanilla category bonuses of the capitalism variants are scaled the same way (x1000); the EU5 1.4.2
    # rgo_enhancement_category bonus sits just below the food tiers in the plain systems and between infrastructure
    # and education in the infrastructure variants; the EU5 1.4.10 military_category bonus (vanilla +10000) sits
    # 10000 under the RGO enhancers in the plain systems and equals infrastructure in the variants
    category_bonuses = sorted({int(value) for value in re.findall(r"add = (\d+)", employment_text)})
    assert category_bonuses == [70000, 80000, 100000, 1000000, 10000000, 15000000]
    assert 80000 < min(tiers)
    # logistics rank above everything (tests/test_logistics_infrastructure_buildings.py); education above the rest
    logistics = set(re.findall(r"(?s)has_tag = pp_logistics \}(.*?)\n\t\}", bonus_text)[0].split("add = ")[1:])
    logistics_tiers = {int(re.match(r"\d+", value).group(0)) for value in logistics}
    rest = [t for t in tiers if t != EDUCATION_PRIORITY_BONUS and t not in logistics_tiers]
    assert EDUCATION_PRIORITY_BONUS > max(category_bonuses) + max(rest)


def test_food_security_building_priorities_are_in_employment_systems() -> None:
    priority_text = EMPLOYMENT_PRIORITY_BONUS.read_text(encoding="utf-8-sig")
    rendered_buildings = _database_entries(BUILDING_TYPE_ROOT)

    assert "pp_food_security_building_priority" not in priority_text
    assert priority_text.count(f"has_tag = {FOOD_SECURITY_GENERAL_PRIORITY_TAG}") == 1

    for _group, (priority, comment, buildings) in FOOD_SECURITY_PRIORITY_GROUPS.items():
        tag = FOOD_SECURITY_PRIORITY_TAGS_BY_GROUP[_group]
        assert f"# {comment}" in priority_text
        pattern = re.compile(rf"has_tag\s*=\s*{re.escape(tag)}[\s\S]*?add\s*=\s*{priority}")
        assert pattern.search(priority_text), tag

        for building in buildings:
            blueprint_values = _accepted_blueprint_building_values(building)
            assert _custom_tags(blueprint_values["custom_tags"]) >= {
                FOOD_SECURITY_GENERAL_PRIORITY_TAG,
                tag,
            }

            rendered = rendered_buildings[building]
            assert isinstance(rendered, CList)
            assert _custom_tags(_entry_values(rendered)["custom_tags"]) >= {
                FOOD_SECURITY_GENERAL_PRIORITY_TAG,
                tag,
            }

    bonus = {entry.key: entry.value for entry in parse_file(EMPLOYMENT_PRIORITY_BONUS).entries}
    ladder = bonus["pp_employment_priority_bonus"]
    assert isinstance(ladder, CList)
    assert any(
        entry.key in {"if", "else_if"}  # logistics lead the ladder since 2026-10-01
        and isinstance(entry.value, CList)
        and _clist_contains(entry.value, "has_tag", FOOD_SECURITY_GENERAL_PRIORITY_TAG)
        for entry in ladder.entries
    )


def test_education_building_priorities_are_in_employment_systems() -> None:
    priority_text = EMPLOYMENT_PRIORITY_BONUS.read_text(encoding="utf-8-sig")
    rendered_buildings = _database_entries(BUILDING_TYPE_ROOT)
    production_methods = _database_entries(PRODUCTION_METHODS_ROOT)

    assert priority_text.count(f"has_tag = {EDUCATION_PRIORITY_TAG}") == 1
    pattern = re.compile(
        rf"has_tag\s*=\s*{re.escape(EDUCATION_PRIORITY_TAG)}[\s\S]*?"
        rf"add\s*=\s*{EDUCATION_PRIORITY_BONUS}"
    )
    assert len(pattern.findall(priority_text)) == 1

    for building in EDUCATION_PRIORITY_BUILDINGS:
        rendered = rendered_buildings[building]
        assert isinstance(rendered, CList)
        values = _entry_values(rendered)
        assert values["pop_type"] == EDUCATION_POP_TYPES[building]
        assert EDUCATION_PRIORITY_TAG in _custom_tags(values["custom_tags"])
        modifier = values["modifier"]
        assert isinstance(modifier, CList)
        modifier_values = _entry_values(modifier)
        desired = {k: v for k, v in modifier_values.items() if k.endswith("_desired_pop")}
        assert desired == EDUCATION_DESIRED_POP_MODIFIERS[building], building

        assert modifier_values.get("local_pop_promotion_speed") == EDUCATION_PROMOTION_SPEEDS[building], building

    library_maintenance = production_methods["pp_library_maintenance"]
    assert isinstance(library_maintenance, CList)
    library_maintenance_values = _entry_values(library_maintenance)
    for input_good, expected_amount in EDUCATION_MAINTENANCE_INPUTS["library"].items():
        assert library_maintenance_values[input_good] == expected_amount

    library = rendered_buildings["library"]
    assert isinstance(library, CList)
    library_values = _entry_values(library)
    assert library_values["rural_settlement"] is True

    university = rendered_buildings["university"]
    assert isinstance(university, CList)
    university_values = _entry_values(university)
    unique_methods = university_values["unique_production_methods"]
    assert isinstance(unique_methods, CList)
    university_maintenance = _entry_values(unique_methods)["pp_university_maintenance"]
    assert isinstance(university_maintenance, CList)
    university_maintenance_values = _entry_values(university_maintenance)
    for input_good, expected_amount in EDUCATION_MAINTENANCE_INPUTS["university"].items():
        assert university_maintenance_values[input_good] == expected_amount


def _rendered_employment(pop_type: str, blueprint_size: float) -> float:
    """The compiled employment_size: [building_scaling.employment_cut] replaces the reference size of its pop types."""
    from prosper_or_perish_constructor.building_scaling import load_employment_cut

    cut = load_employment_cut(ROOT / "constructor.toml").get(pop_type)
    if cut is not None and float(cut.reference) == float(blueprint_size):
        return float(cut.employment)
    return blueprint_size


def test_food_security_storage_and_market_workers_match_source_blueprints() -> None:
    rendered_buildings = _database_entries(BUILDING_TYPE_ROOT)

    for building, (pop_type, employment_size) in FOOD_SECURITY_WORKER_BUILDINGS.items():
        blueprint_values = _accepted_blueprint_building_values(building)
        assert blueprint_values["pop_type"] == pop_type
        assert blueprint_values["employment_size"] == employment_size

        rendered = rendered_buildings[building]
        assert isinstance(rendered, CList)
        rendered_values = _entry_values(rendered)
        assert rendered_values["pop_type"] == pop_type
        assert rendered_values["employment_size"] == _rendered_employment(pop_type, employment_size)










def test_farm_space_used_modifier_path_is_removed() -> None:
    roots = (
        BUILDING_BLUEPRINT_ROOT,
        MOD_ROOT / "in_game" / "common" / "building_types",
        MODIFIER_TYPE_DEFINITIONS,
        MODIFIER_ICONS,
        LOCALIZATION_ROOT,
    )
    offenders: list[str] = []

    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix not in {".txt", ".yml"}:
                continue
            if "farm_space_used" in path.read_text(encoding="utf-8-sig", errors="replace"):
                offenders.append(str(path.relative_to(ROOT)))

    assert offenders == []


def test_farming_capacity_old_fixed_environment_path_is_removed() -> None:
    tokens = (
        "pp_farming_village_fixed_env_bonus",
        "pp_farming_village_capacity_value",
        "pp_farming_village_global_",
    )
    roots = (
        MOD_ROOT / "in_game" / "common" / "script_values",
        MOD_ROOT / "in_game" / "common" / "on_action",
        MOD_ROOT / "in_game" / "common" / "scripted_effects",
        MOD_ROOT / "in_game" / "common" / "customizable_localization",
        MOD_ROOT / "in_game" / "common" / "building_types",
        MOD_ROOT / "in_game" / "gfx" / "map" / "map_modes",
        LOCALIZATION_ROOT,
        ROOT / "blueprints" / "accepted" / "buildings",
    )
    offenders: list[str] = []

    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix not in {".txt", ".yml"}:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for token in tokens:
                if token in text:
                    offenders.append(f"{path.relative_to(ROOT)}: {token}")

    assert offenders == []


def test_obsolete_fruit_sheep_capacity_systems_are_removed() -> None:
    tokens = (
        "sheep_farms_max_level",
        "farming_village_max_level_modifier",
        "pp_fruit_orchard_fixed_env_bonus",
        "pp_sheep_farms_fixed_env_bonus",
        "pp_fruit_orchard_global_",
        "pp_sheep_farms_global_",
        "pp_fruit_orchard_capacity_value",
        "pp_sheep_farms_capacity_value",
        "MAPMODE_PP_FRUIT_ORCHARD_CAPACITY",
        "MAPMODE_PP_SHEEP_FARMS_CAPACITY",
        "mapmode_pp_fruit_orchard_capacity_name",
        "mapmode_pp_sheep_farms_capacity_name",
    )
    roots = (
        MOD_ROOT / "in_game" / "common" / "script_values",
        MOD_ROOT / "in_game" / "common" / "on_action",
        MOD_ROOT / "in_game" / "common" / "scripted_effects",
        MOD_ROOT / "in_game" / "common" / "customizable_localization",
        MOD_ROOT / "in_game" / "common" / "building_types",
        MOD_ROOT / "in_game" / "gfx" / "map" / "map_modes",
        MODIFIER_TYPE_DEFINITIONS,
        MODIFIER_ICONS,
        LOCALIZATION_ROOT,
        BUILDING_BLUEPRINT_ROOT,
    )
    offenders: list[str] = []

    for root in roots:
        for path in sorted(root.rglob("*")):
            if path.suffix not in {".txt", ".yml", ".md"}:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            for token in tokens:
                if token in text:
                    offenders.append(f"{path.relative_to(ROOT)}: {token}")

    obsolete_icons = (
        MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons" / "map_modes" / "pp_fruit_orchard_capacity.dds",
        MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons" / "map_modes" / "pp_sheep_farms_capacity.dds",
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "modifier_types"
        / "fruit_orchard_max_level_modifier.dds",
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "modifier_types"
        / "sheep_farms_max_level_modifier.dds",
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "modifier_types"
        / "farming_village_max_level_modifier.dds",
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "modifier_types"
        / "farm_capacity.dds"
    )
    offenders.extend(str(path.relative_to(ROOT)) for path in obsolete_icons if path.exists())

    assert offenders == []


def test_fish_and_forest_fixed_environment_paths_are_removed() -> None:
    cap_values = BUILDING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    cap_text = "\n".join(
        path.read_text(encoding="utf-8-sig") for path in BUILDING_CAPACITY_SCRIPT_VALUE_FILES
    )
    game_start = GAME_START.read_text(encoding="utf-8-sig")
    map_text = FOOD_MAP_MODES.read_text(encoding="utf-8-sig")
    localization_text = (LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml").read_text(
        encoding="utf-8-sig"
    )

    required = (
        "pp_fish_base_capacity_value",
        "pp_forest_base_capacity_value",
        "fish_capacity",
        "forest_capacity",
    )
    combined = "\n".join((cap_values, cap_text, game_start, map_text, localization_text))
    missing = [token for token in required if token not in combined]
    assert not missing

    obsolete = (
        "pp_farm_base_capacity_value",   # never-read static farm value, removed 2026-10-24
        "pp_fishing_village_fixed_env_bonus",
        "pp_forest_village_fixed_env_bonus",
        "pp_fishing_village_capacity_value",
        "pp_forest_village_capacity_value",
        "pp_fishing_village_global_",
        "pp_forest_village_global_",
        "fishing_village_max_level",
        "ocean_fishery_max_level",
        "offshore_fishery_max_level",
        "fish_gross_capacity",
        "fish_max_level",
        "fish_capacity_available",
        "fish_capacity_cost",
        "BUILDING_LEVEL_FISH_SPACE_USED_BY_OTHER_FISH_BUILDINGS",
        "BUILDING_LEVEL_FISH_CAPACITY_USED",
        "BUILDING_LEVEL_FISH_CAPACITY_IMPROVEMENTS",
        "forest_village_max_level",
        "forest_gross_capacity",
        "forest_max_level",
        "forest_capacity_available",
        "forest_capacity_cost",
        "forest_rank_capacity_modifier",
        "BUILDING_LEVEL_FOREST_CAPACITY_USED",
        "BUILDING_LEVEL_FOREST_CAPACITY_IMPROVEMENTS",
        "fishing_village_max_level_modifier",
        "forest_village_max_level_modifier",
    )
    offenders = [token for token in obsolete if token in combined]
    assert offenders == []
    # their modifier type icons went with them (removed before release)
    icons = MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons" / "modifier_types"
    stale = ("fishing_village_max_level_modifier.dds", "forest_village_max_level_modifier.dds")
    assert [name for name in stale if (icons / name).exists()] == []


def _tooltip_helpers(text: str) -> set[str]:
    """Script values a file reads through this. (one-row max-level tooltip helpers, cap_tooltips.py) and defines."""
    defined = set(re.findall(r"(?m)^(\w+) = \{", text))
    return set(re.findall(r"\bthis\.(\w+)", text)) & defined


def test_fish_capacity_uses_water_rgo_size_and_used_fish_levels_only() -> None:
    text = FISHING_CAPACITY.read_text(encoding="utf-8-sig")
    cap_values = BUILDING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    entries = {entry.key for entry in parse_file(FISHING_CAPACITY).entries} - _tooltip_helpers(text)
    obsolete_value = "fish_" "natural_capacity"
    obsolete_modifier = f"{obsolete_value}_modifier"

    assert entries == {"fish_capacity", *FISH_CAPACITY_MAX_VALUES}
    assert "fish_rgo_capacity_bonus" not in entries
    assert "fish_rgo_scaling_capacity" not in entries
    assert "fish_capacity_remaining" not in entries
    assert "fish_building_levels" not in entries
    assert obsolete_value not in entries

    base_block = _text_block_between(
        cap_values,
        "pp_fish_base_capacity_value = {",
        "\npp_forest_base_capacity_value = {",
    )
    capacity_block = _script_value_block(text, "fish_capacity")

    for snippet in (
        "raw_material = goods:fish",
        "add = 3.00",
        "pp_is_sea_coast = yes",   # sea fishing: the open sea coast (river banks count through has_river)
        "add = 4.50",
        "is_adjacent_to_lake = yes",
        "topography = wetlands",
        "add = 1.50",
    ):
        assert snippet in base_block
    assert "has_river = yes" not in base_block
    assert "add = 2.25" not in base_block

    assert "has_location_modifier = river_flowing_through_" not in base_block
    assert "has_location_modifier = river_flowing_through_" not in capacity_block
    assert "has_river = yes" not in capacity_block
    assert "limit = { has_variable = pp_fish_base_capacity }" in capacity_block
    assert "value = var:pp_fish_base_capacity" in capacity_block
    assert "value = pp_fish_base_capacity_value" in capacity_block
    assert 'desc = "BUILDING_LEVEL_BASE_FISHING"' in capacity_block
    assert 'desc = "BUILDING_LEVEL_RGO_SIZE_FISHING"' in capacity_block
    assert "add = modifier:fish_capacity_from_river_size" not in capacity_block
    assert "has_town_rights = town_rights_type:manorial_customals" in capacity_block
    assert capacity_block.count("multiply = max_rgo_workers") == 1
    assert capacity_block.count("multiply = 0.030") == 1
    assert (
        'desc = "BUILDING_LEVEL_FISH_RIVER"\n\t\tvalue = modifier:fish_capacity_from_river_size'
        in capacity_block
    )
    assert (
        'desc = "BUILDING_LEVEL_FISH_MANORIAL_CUSTOMALS"\n\t\t\tvalue = 2'
        in capacity_block
    )
    for building in FISH_CAP_BUILDINGS:
        assert f"limit = {{ has_building = building_type:{building} }}" in capacity_block
        assert f'value = "location_building_level(building_type:{building})"' in capacity_block
        assert f'desc = "BUILDING_LEVEL_FISH_{building.upper()}"' in capacity_block
    assert obsolete_value not in capacity_block
    assert obsolete_modifier not in text
    assert "max = 20" not in capacity_block
    assert "Public remaining-capacity path" in capacity_block
    for obsolete in (
        "fish_gross_capacity",
        "fish_max_level",
        "fish_capacity_available",
        "fish_capacity_cost",
        "fish_capacity_remaining",
        "fishing_village_max_level",
        "BUILDING_LEVEL_FISH_CAPACITY_USED",
        "BUILDING_LEVEL_FISH_CAPACITY_IMPROVEMENTS",
    ):
        assert obsolete not in capacity_block
    assert "min = 0" not in capacity_block
    assert "_other_fish_building_levels" not in text
    assert "BUILDING_LEVEL_FISH_SPACE_USED_BY_OTHER_FISH_BUILDINGS" not in text
    assert len(re.findall(r"modifier:fish_capacity\b", text)) == 0
    for building in FISH_CAP_BUILDINGS:
        max_block = _script_value_block(text, f"fish_capacity_max_{building}")
        assert f"value = fish_capacity" not in max_block
        omitted_buildings = set(FISH_CAP_MAX_OMISSIONS[building])
        for omitted_building in omitted_buildings:
            assert f'desc = "BUILDING_LEVEL_FISH_{omitted_building.upper()}"' not in max_block
            assert f'value = "location_building_level(building_type:{omitted_building})"' not in max_block
        for other_building in FISH_CAP_BUILDINGS:
            if other_building in omitted_buildings:
                continue
            assert f'desc = "BUILDING_LEVEL_FISH_{other_building.upper()}"' in max_block

    forbidden = ("value = population", "value = development", "local_population_capacity", "total_building_levels", "rank_capacity")
    assert not [token for token in forbidden if token in capacity_block]
    assert "value = max_rgo_workers\n\t\tmultiply = 0.40" not in capacity_block
    assert "multiply = 1.12" not in capacity_block


def test_urban_industry_cap_adjustments_double_growth_factors() -> None:
    text = BUILDING_CAP_ADJUSTMENTS.read_text(encoding="utf-8-sig")
    entries = {entry.key: entry.value for entry in parse_file(BUILDING_CAP_ADJUSTMENTS).entries}
    expected = {
        "guild_max_level": ("0.4", "0.2", "20", "40"),
        "workshop_max_level": ("1", "0.2", "40", "80"),
        "manufactory_max_level": ("2", "0.4", "80", "160"),
        "mills_max_level": ("4", "1", "100", "200"),
    }

    for cap, (development, population, city, megalopolis) in expected.items():
        assert f"REPLACE:{cap}" in entries
        block = text.split(f"REPLACE:{cap} = {{", 1)[1].split("\n\nREPLACE:", 1)[0]
        # each scaled row is one tooltip row: it reads its helper through this. (cap_tooltips.py)
        assert f'desc = "BUILDING_LEVEL_DEVELOPMENT"\n\t\tvalue = this.{cap}_building_level_development' in block
        assert f'{cap}_building_level_development = {{\n\tvalue = development\n\tmultiply = {development}\n}}' in block
        assert f'desc = "BUILDING_LEVEL_POPULATION"\n\t\tvalue = this.{cap}_building_level_population' in block
        assert f'{cap}_building_level_population = {{\n\tvalue = population\n\tmultiply = {population}\n}}' in block
        assert re.search(
            rf'desc = "BUILDING_LEVEL_IS_CITY"\s+value = {city}\b',
            block,
        )
        assert re.search(
            rf'desc = "BUILDING_LEVEL_IS_MEGAPOLIS"\s+value = {megalopolis}\b',
            block,
        )
        assert "BUILDING_LEVEL_LOW_MARKET_ACCESS_PENALTY" in block
        assert re.search(r'^\tmin = \{ desc = "BUILDING_LEVEL_WB_MINIMUM" value = 1 \}$', block, flags=re.M)


def test_irrigation_cap_scales_with_river_static_modifier_level() -> None:
    text = BUILDING_CAP_ADJUSTMENTS.read_text(encoding="utf-8-sig")
    modifier_icon_text = (MODIFIER_ICONS / "pp_building_cap_modifier_icons.txt").read_text(
        encoding="utf-8-sig"
    )
    entries = {entry.key: entry.value for entry in parse_file(BUILDING_CAP_ADJUSTMENTS).entries}
    assert "REPLACE:irrigant_cap" in entries

    irrigant_cap = text.split("REPLACE:irrigant_cap = {", 1)[1]
    assert "has_river = yes" not in irrigant_cap
    assert 'desc = "BUILDING_LEVEL_BASE"\n\t\tvalue = 1' in irrigant_cap
    assert "value = development\n\t\tmultiply = 0.1" in irrigant_cap
    assert re.search(
        r"is_adjacent_to_lake\s*=\s*yes\b.*?desc\s*=\s*\"BUILDING_LEVEL_IS_ADJACENT_TO_LAKE\".*?value\s*=\s*1\b",
        irrigant_cap,
        flags=re.S,
    )
    assert "has_location_modifier = river_flowing_through_" not in irrigant_cap
    assert (
        'desc = "BUILDING_LEVEL_HAS_RIVER"\n\t\tvalue = modifier:irrigant_cap_modifier'
        in irrigant_cap
    )
    assert (
        'desc = "BUILDING_LEVEL_FROM_OWNER_MODIFIERS"\n\t\tadd = owner.modifier:irrigant_cap_level'
        in irrigant_cap
    )
    assert (
        'irrigant_cap_modifier = {\n\tpositive = "gfx/interface/icons/buildings/irrigation_systems.dds"\n}'
        in modifier_icon_text
    )




def test_direct_fish_capacity_modifier_replaces_hidden_natural_path() -> None:
    obsolete_value = "fish_" "natural_capacity"
    obsolete_modifier = f"{obsolete_value}_modifier"
    location_modifier_adjustments = (
        MOD_ROOT / "main_menu" / "common" / "static_modifiers" / "pp_location_modifier_adjustments.txt"
    )
    checked_text = "\n".join(
        path.read_text(encoding="utf-8-sig")
        for path in (
            *BUILDING_CAPACITY_SCRIPT_VALUE_FILES,
            location_modifier_adjustments,
            MODIFIER_TYPE_DEFINITIONS / "pp_building_cap_modifiers.txt",
            MODIFIER_ICONS / "pp_building_cap_modifier_icons.txt",
            LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml",
        )
    )
    modifier_types = _database_keys(MODIFIER_TYPE_DEFINITIONS)
    modifier_icons = _database_keys(MODIFIER_ICONS)

    assert obsolete_value not in checked_text
    assert obsolete_modifier not in modifier_types
    assert obsolete_modifier not in modifier_icons
    assert "fish_capacity" not in modifier_types
    assert "fish_capacity" not in modifier_icons
    assert "fish_capacity_cost" not in modifier_types
    assert "fish_capacity_cost" not in modifier_icons
    assert "fish_capacity_from_river_size" in modifier_types
    assert "fish_capacity_from_river_size" in modifier_icons
    assert "MODIFIER_TYPE_NAME_fish_capacity:" not in checked_text
    assert "MODIFIER_TYPE_NAME_fish_capacity_cost:" not in checked_text
    assert "MODIFIER_TYPE_NAME_fish_capacity_from_river_size:" in checked_text


def test_forest_capacity_uses_forest_rgo_rank_urbanization_and_used_levels() -> None:
    text = FOREST_CAPACITY.read_text(encoding="utf-8-sig")
    cap_values = BUILDING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    entries = {entry.key for entry in parse_file(FOREST_CAPACITY).entries} - _tooltip_helpers(text)
    assert entries == {"forest_capacity", *FOREST_CAPACITY_MAX_VALUES}
    assert "forest_rgo_capacity_bonus" not in entries
    assert "forest_capacity_remaining" not in entries
    assert "forest_building_levels" not in entries
    assert "non_forest_building_levels" not in entries

    base_block = "pp_forest_base_capacity_value = {" + cap_values.split(
        "pp_forest_base_capacity_value = {",
        1,
    )[1]
    capacity_block = _script_value_block(text, "forest_capacity")

    for snippet in (
        "raw_material = goods:lumber",
        "raw_material = goods:fur",
        "raw_material = goods:wild_game",
        "vegetation = forest",
        "add = 6.6",
        "vegetation = woods",
        "add = 4.4",
        "vegetation = jungle",
        "add = 3.3",
    ):
        assert snippet in base_block

    assert "limit = { has_variable = pp_forest_base_capacity }" in capacity_block
    assert (
        'desc = "BUILDING_LEVEL_RGO_SIZE_FOREST"\n\t\t\tvalue = var:pp_forest_base_capacity\n\t\t\tmultiply = max_rgo_workers\n\t\t\tmultiply = 0.040'
        in capacity_block
    )
    assert "value = modifier:forest_capacity" not in capacity_block
    assert "max = 20" not in capacity_block
    assert "Public remaining-capacity path" in capacity_block
    assert "has_town_rights = town_rights_type:manorial_customals" in capacity_block
    assert 'desc = "BUILDING_LEVEL_FOREST_MANORIAL_CUSTOMALS"\n\t\t\tvalue = 1' in capacity_block
    for rank_name, value in {"megalopolis": -20, "city": -5, "town": -1}.items():
        assert f"limit = {{ location_rank = location_rank:{rank_name} }}" in capacity_block
        assert f"value = {value}" in capacity_block
    for building in FOREST_CAP_BUILDINGS:
        assert f"limit = {{ has_building = building_type:{building} }}" in capacity_block
        assert f'value = "location_building_level(building_type:{building})"' in capacity_block
        assert f'desc = "BUILDING_LEVEL_FOREST_{building.upper()}"' in capacity_block
    assert (
        'desc = "BUILDING_LEVEL_FOREST_URBANIZATION"\n'
        "\t\tvalue = total_building_levels\n"
        "\t\tmultiply = 0.05"
        in capacity_block
    )
    for obsolete in (
        "forest_gross_capacity",
        "forest_max_level",
        "forest_capacity_available",
        "forest_capacity_cost",
        "forest_rank_capacity_modifier",
        "forest_capacity_remaining",
        "forest_building_levels",
        "non_forest_building_levels",
        "BUILDING_LEVEL_FOREST_CAPACITY_USED",
        "BUILDING_LEVEL_FOREST_CAPACITY_IMPROVEMENTS",
    ):
        assert obsolete not in capacity_block
    assert "value = non_forest_building_levels" not in capacity_block
    assert "min = 0" not in capacity_block
    assert len(re.findall(r"modifier:forest_capacity\b", text)) == 0
    for building in FOREST_CAP_BUILDINGS:
        max_block = _script_value_block(text, f"forest_capacity_max_{building}")
        assert f"value = forest_capacity" not in max_block
        omitted_buildings = set(FOREST_CAP_MAX_OMISSIONS[building])
        for omitted_building in omitted_buildings:
            assert f'desc = "BUILDING_LEVEL_FOREST_{omitted_building.upper()}"' not in max_block
            assert f'value = "location_building_level(building_type:{omitted_building})"' not in max_block
        for other_building in FOREST_CAP_BUILDINGS:
            if other_building in omitted_buildings:
                continue
            assert f'desc = "BUILDING_LEVEL_FOREST_{other_building.upper()}"' in max_block
    assert not [token for token in ("value = population", "value = development", "local_population_capacity") if token in capacity_block]
    assert "value = max_rgo_workers\n\t\tmultiply = 0.50" not in capacity_block
    assert "multiply = 1.25" not in capacity_block


def test_land_farm_blueprints_use_shared_capacity_pool() -> None:
    missing_paths = [path for path in LAND_FARM_BLUEPRINTS if not path.exists()]
    assert missing_paths == []

    for blueprint in LAND_FARM_BLUEPRINTS:
        text = blueprint.read_text(encoding="utf-8-sig")
        # the cap itself, or a block whose value is the cap (the royal forest keeps one level, Ori's +2 elephant grounds)
        expected_max = rf"max_levels = (?:\{{\s*value = )?farm_capacity_max_{blueprint.stem}\b"

        assert re.search(expected_max, text), blueprint.stem
        assert re.search(r"^\s*max_levels\s*=\s*farm_capacity\s*$", text, flags=re.M) is None
        assert "fruit_orchard_max_level" not in text
        assert "farm_space_used" not in text
        assert "farm_capacity = -1" not in text
        assert "farm_capacity > 0" not in text
        assert "max_levels = farming_capacity" not in text
        assert "max_levels = farming_village_max_level" not in text
        assert "location_potential = {" in text
        assert "pp_farming_village_fixed_env_bonus" not in text

    for blueprint in (WHEAT_FARM_BLUEPRINT, WHEAT_MODEL_FARM_BLUEPRINT):
        text = blueprint.read_text(encoding="utf-8-sig")

        # the crop gate trigger (pp_crop_farm_triggers.txt) ANDs the general farmable gate with the crop's rule
        assert "pp_wheat_farm_location_potential = yes" in text
        assert "max_rgo_workers > 0" not in text
        assert "modifier:local_population_capacity > 0" not in text


def test_broad_farm_capacity_buildings_have_static_location_potential_gates() -> None:
    horse_breeders = (BUILDING_BLUEPRINT_ROOT / "horse_breeders.yml").read_text(encoding="utf-8-sig")
    horse_potential = _text_block_between(horse_breeders, "location_potential = {", "\n\n    unique_production_methods = {")
    stud_farm = (BUILDING_BLUEPRINT_ROOT / "stud_farm.yml").read_text(encoding="utf-8-sig")
    stud_potential = _text_block_between(stud_farm, "location_potential = {", "\n\n    unique_production_methods = {")
    compatibility = (
        MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_startup_building_compatibility.txt"
    ).read_text(encoding="utf-8-sig")

    assert "pp_horse_breeders_location_potential = yes" in horse_potential
    assert "pp_horse_breeders_location_potential = yes" in stud_potential
    assert "market = {\n\t\t\tis_produced_in_market = goods:horses" in compatibility
    assert "sub_continent = sub_continent:north_america" in compatibility
    assert "sub_continent = sub_continent:south_america" in compatibility
    for snippet in (
        "raw_material = goods:wool",
        "raw_material = goods:livestock",
        "raw_material = goods:horses",
        "vegetation = farmland",
        "vegetation = grasslands",
        "vegetation = sparse",
    ):
        assert snippet in compatibility
    assert "farm_capacity > 0" not in horse_breeders
    assert "farm_capacity > 0" not in stud_farm
    _, horse_trigger = compatibility.split("pp_horse_breeders_location_potential = {", 1)
    assert "climate =" not in horse_trigger
    assert "climate =" not in horse_breeders

    fiber_crops = (BUILDING_BLUEPRINT_ROOT / "fiber_crops_farm.yml").read_text(encoding="utf-8-sig")
    fiber_potential = _text_block_between(fiber_crops, "location_potential = {", "\n\n    unique_production_methods = {")

    assert "pp_fiber_crops_farm_location_potential = yes" in fiber_potential
    assert "raw_material = goods:fiber_crops" in compatibility
    assert "NOT = {\n\t\t\traw_material = goods:fiber_crops" not in compatibility
    for snippet in (
        "NOT = { climate = arctic }",
        "NOT = { OR = { climate = cold_arid climate = cold_semi_arid } }",
        "topography = flatland",
        "topography = hills",
        "topography = plateau",
        "topography = wetlands",
        "vegetation = farmland",
        "vegetation = grasslands",
        "vegetation = woods",
        "vegetation = forest",
    ):
        assert snippet in compatibility


def test_general_farm_eligibility_triggers_are_conservative() -> None:
    capacity_text = BUILDING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    trigger_text = (
        MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_startup_building_compatibility.txt"
    ).read_text(encoding="utf-8-sig")
    # never-called leftovers, removed 2026-10-24
    assert "pp_farm_base_capacity_value" not in capacity_text
    assert "pp_orchard_friendly_location_potential" not in trigger_text
    general_block = _text_block_between(
        trigger_text,
        "pp_general_farmable_food_location_potential = {",
        "\npp_pasture_friendly_location_potential = {",
    )
    pasture_block = _text_block_between(
        trigger_text,
        "pp_pasture_friendly_location_potential = {",
        "\npp_fiber_crops_farm_location_potential = {",
    )

    expected_allowed = {
        general_block: (
            "wheat",
            "maize",
            "rice",
            "millet",
            "legumes",
            "potato",
            "livestock",
            "olives",
            "fruit",
            "wool",
            "beeswax",
        ),
        pasture_block: ("wool", "livestock", "horses"),
    }
    forbidden = ("fish", "clay", "lumber", "stone", "tin", "silver", "gold", "goods_gold", "gems", "saltpeter", "amber")

    for block, goods in expected_allowed.items():
        assert "is_ownable = yes" in block
        for good in goods:
            assert f"raw_material = goods:{good}" in block
        for good in forbidden:
            assert f"raw_material = goods:{good}" not in block

    assert "vegetation = farmland" in general_block


def test_current_invalid_building_rows_are_covered_by_blueprint_potentials() -> None:
    # Snapshot of the invalid building rows from the current EU5 error.log.
    current_invalid_locations = {
        "farming_village": """
            hunfeld katzenelnbogen minden strelitz rohrbach klagenfurt friedberg rakovnik
            stafford cambridge minehead roxburgh naas loudun belleme riom carhaix
            monfort_sur_meu rethel tonnerre saint_claude dax st_affrique thiviers
            neufchateau_des_vosges angouleme forcalquier riano alba_de_aliste adrada
            soria cervera sora urbino asola alba nicosiasic debrecen bratislava segesd
            piotrkow_trybunalski svencionys legnica tula_russia ura_tyube kayseri cankiri
            konrapa bayramlu nusaybin manbij damavand zarghun_shahr changting putian
            ningyuan yongfeng taihe_taihe wannian guangde juegang yuexi wuhe xianzhu
            nishikanbara nyuu aki_shikoku hakata kimotsuki ou kamihei hanawa kamo_izu hoi
            adachi_kanto ganggye aju guangning yanshan longqing yanshi huangxian zhucheng
            jiaxiang otog liaoshan yilun duling rongshui bengmara lanka nabagram kasipur
            phulbani rander dhadar lahri gurramkonda chennur magadi singarh chambargonda
            palani anuradhapura devanagara chakaria minbya weithali visnupura thaungdut
            hoan_chau van_kiep purwalingga malang balibo kotabumi tizgane tlemcen
        """.split(),
        "fishing_village": "harris islay swansea laredo san_vicente_barquera bilbao valmaseda".split(),
        "fruit_orchard": """
            changsha yizhang hengyang macheng xiangyang xingguo shangrao nanchang dongliu
            jiangdu huaining linan tangxian hezhong dadu kaifeng qixia pingjin
            xinyi_gaozhou shilong nanhai bozhou jingzhao fuzhou_sichuan
        """.split(),
        "granary": """
            leuven sint_niklaas ypres deventer dordrecht mons kiel berlin rostock stralsund
            boston norwich inverness wexford chalons_champagne montauban aix_en_provence
            arles medina_del_campo tudela lleida tortosa morella ecija foggia manfredonia
            brindisi taranto matera melfi cotrone gaeta velletri orvietano lodi assisi
            vercelli villa_di_chiesa catania girgenti mazara trapani modica udine chioggia
            esztergom campulung_muscel vosporo shumen varna cherven ruse athens ioannina
            jerusalem al_ahsa jeddah gutian jinjiang yiyang_changsha lichuan changshu
            jiangning hezhou_he linan zhuji liaoyang guangping yongcheng luoyang xinzheng
            yangdi nanhai gengma gengdang leh dingqiang turpan kanauj pandua puri dhar
            khambat bidar gulbarga bombay kanchipuram kayal lamphun mansoura tidsi meknes
            azemmour begho walata manan bamako dieribakoro dutsi birni_lalle
        """.split(),
        "winery": "bordeaux xiaogan shaoxing xingzhong qingxiang luzhou".split(),
    }
    log_text = "\n".join(
        f"[11:44:00][initialize_from_bookmark.cpp:364]: Location {location} has an invalid building {building}"
        for building, locations in current_invalid_locations.items()
        for location in locations
    )
    invalid_rows = re.findall(r"Location\s+(\S+)\s+has an invalid building\s+(\w+)", log_text)

    assert len(invalid_rows) == 255

    capacity_text = BUILDING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    trigger_text = (
        MOD_ROOT
        / "in_game"
        / "common"
        / "scripted_triggers"
        / "pp_startup_building_compatibility.txt"
    ).read_text(encoding="utf-8-sig")
    general_farm_block = _text_block_between(
        trigger_text,
        "pp_general_farmable_food_location_potential = {",
        "\npp_pasture_friendly_location_potential = {",
    )
    granary_text = (BUILDING_BLUEPRINT_ROOT / "granary.yml").read_text(encoding="utf-8-sig")
    fishing_potential_block = _accepted_blueprint_building_values("fishing_village")[
        "location_potential"
    ]
    assert isinstance(fishing_potential_block, CList)
    fishing_potential = json.dumps(normalized_value(fishing_potential_block), sort_keys=True)
    fruit_trigger_text = (
        MOD_ROOT
        / "in_game"
        / "common"
        / "scripted_triggers"
        / "pp_startup_building_compatibility.txt"
    ).read_text(encoding="utf-8-sig")
    fruit_text = (BUILDING_BLUEPRINT_ROOT / "fruit_orchard.yml").read_text(encoding="utf-8-sig")
    winery_blueprint = BUILDING_BLUEPRINT_ROOT / "winery.yml"
    winery_manufactory_blueprint = BUILDING_BLUEPRINT_ROOT / "winery_manufactory.yml"
    winery_text = winery_blueprint.read_text(encoding="utf-8-sig") if winery_blueprint.exists() else ""
    winery_manufactory_text = (
        winery_manufactory_blueprint.read_text(encoding="utf-8-sig")
        if winery_manufactory_blueprint.exists()
        else ""
    )

    # no start exceptions (2026-10-23, Jan): the setup orchards that fail the gate are removed from the setup
    # (start_simulation drop_invalid), never let through by a location list
    assert "this = location:" not in fruit_trigger_text
    assert "var:pp_fruit_orchard_eligible > 0" in fruit_text
    assert "pp_fruit_orchard_location_potential = yes" in fruit_text
    assert "pp_vanilla_start_fruit_orchard_location" not in fruit_text
    assert "raw_material = goods:beeswax" in general_farm_block
    assert "vegetation = farmland" in general_farm_block
    assert "is_coastal" in fishing_potential
    assert "is_province_capital = yes" in granary_text   # one Granary site per province (2026-10-06)
    for rank in ("rural_settlement", "town", "city", "megalopolis"):
        assert f"\n        {rank} = yes" in granary_text
    _assert_absent_or_cost_only_building_inject(winery_blueprint)
    _assert_absent_or_cost_only_building_inject(winery_manufactory_blueprint)
    assert "NOT = { raw_material = goods:wine }" not in winery_text
    assert "NOT = { raw_material = goods:wine }" not in winery_manufactory_text

    unsupported = []
    for location, building in invalid_rows:
        if building == "farming_village" and "raw_material = goods:beeswax" not in general_farm_block:
            unsupported.append((location, building))
        elif building == "fishing_village" and "is_coastal" not in fishing_potential:
            unsupported.append((location, building))
        elif building == "granary" and "is_province_capital = yes" not in granary_text:
            # since 2026-10-06 the Granary stands at province capitals only (its allow); the start planner
            # (drop_invalid, which tests allow since 2026-10-23) removes the setup Granaries elsewhere
            unsupported.append((location, building))
        elif building == "winery" and "NOT = { raw_material = goods:wine }" in winery_text:
            unsupported.append((location, building))
        elif building not in {"farming_village", "fruit_orchard", "fishing_village", "granary", "winery"}:
            unsupported.append((location, building))

    assert unsupported == []


def _assert_absent_or_cost_only_building_inject(path: Path) -> None:
    if not path.exists():
        return
    raw = yaml_io.safe_load(path.read_text(encoding="utf-8-sig"))
    building = raw["building"]
    body = building["body"]

    if building["mode"] == "REPLACE":
        assert building.get("production_method_slots")
        assert "unique_production_methods" in body
        assert "possible_production_methods" not in body
        return

    assert building["mode"] == "TRY_INJECT"
    assert "location_potential" not in body
    assert re.fullmatch(r"\s*increase_per_level_cost\s*=\s*0\.\d{2}\s*", body)


def test_water_control_buildings_have_manual_increase_per_level_cost() -> None:
    for building in WATER_CONTROL_BUILDINGS:
        text = (BUILDING_BLUEPRINT_ROOT / f"{building}.yml").read_text(encoding="utf-8-sig")
        assert re.search(r"^\s*increase_per_level_cost\s*=\s*0\.\d{2}\s*$", text, flags=re.M), building


def test_fruit_and_sheep_families_use_shared_eligibility_gates() -> None:
    gates = {
        "fruit_orchard": "pp_fruit_orchard_location_potential",
        "pomological_orchard": "pp_fruit_orchard_location_potential",
        "sheep_farms": "pp_pasture_friendly_location_potential",
        "enclosed_sheep_walks": "pp_pasture_friendly_location_potential",
        "horse_breeders": "pp_horse_breeders_location_potential",
        "stud_farm": "pp_horse_breeders_location_potential",
    }

    for building, gate in gates.items():
        text = (BUILDING_BLUEPRINT_ROOT / f"{building}.yml").read_text(encoding="utf-8-sig")
        assert f"{gate} = yes" in text
        assert "farm_capacity > 0" not in text
        assert "pp_fruit_orchard_fixed_env_bonus" not in text
        assert "pp_sheep_farms_fixed_env_bonus" not in text

    fruit_text = (BUILDING_BLUEPRINT_ROOT / "fruit_orchard.yml").read_text(encoding="utf-8-sig")
    assert "var:pp_fruit_orchard_eligible > 0" in fruit_text
    assert "NOT = { has_variable = pp_fruit_orchard_eligible }" in fruit_text

    game_start = GAME_START.read_text(encoding="utf-8-sig")
    assert "pp_remove_invalid_buildings" not in game_start   # never-called cull, removed before release
    assert "building_type:farming_village" not in game_start
    assert "pp_orchard_friendly_location_potential" not in game_start
    assert "pp_general_farmable_food_location > 0" not in game_start
    assert "pp_orchard_friendly_location > 0" not in game_start
    assert "pp_pasture_friendly_location > 0" not in game_start
    assert "NOT = { raw_material = goods:fruit }" not in game_start
    assert "NOT = { raw_material = goods:wool }" not in game_start

    rgo_effects = RGO_STATIC_BONUS_EFFECTS.read_text(encoding="utf-8-sig")
    assert "pp_refresh_fruit_orchard_eligibility" in rgo_effects
    assert "set_variable = { name = pp_fruit_orchard_eligible value = 0 }" in rgo_effects
    assert "set_variable = { name = pp_fruit_orchard_eligible value = 1 }" in rgo_effects
    assert "raw_material = goods:fruit" in rgo_effects
    assert "raw_material = goods:wool" in rgo_effects


def test_fish_blueprints_use_shared_capacity_pool_and_keep_distinctions() -> None:
    missing_paths = [path for path in FISH_CAP_BLUEPRINTS if not path.exists()]
    assert missing_paths == []

    for blueprint in FISH_CAP_BLUEPRINTS:
        text = blueprint.read_text(encoding="utf-8-sig")
        assert f"max_levels = fish_capacity_max_{blueprint.stem}" in text
        assert re.search(r"^\s*max_levels\s*=\s*fish_capacity\s*$", text, flags=re.M) is None
        assert "_fishery_max_level" not in text
        assert "fishing_village_max_level" not in text
        assert "text = PP_HAS_FISHING_CAPACITY" not in text
        assert "fish_capacity > 0" not in text
        assert "fish_capacity_cost = -1" not in text
        assert "pp_fishing_village_fixed_env_bonus" not in text

    fishing_village = (BUILDING_BLUEPRINT_ROOT / "fishing_village.yml").read_text(encoding="utf-8-sig")
    for gate in (
        "has_river = yes",
        "is_adjacent_to_lake = yes",
        "topography = wetlands",
        "is_coastal = yes",   # river and lake fishing: any navigable water
        "raw_material = goods:fish",
    ):
        assert gate in fishing_village

    for blueprint in ("ocean_fishery", "offshore_fishery"):
        location_potential_block = _accepted_blueprint_building_values(blueprint)[
            "location_potential"
        ]
        assert isinstance(location_potential_block, CList)
        location_potential = json.dumps(normalized_value(location_potential_block), sort_keys=True)
        assert "pp_is_sea_coast" in location_potential   # ocean fishing: the open sea coast only
        assert "has_river" not in location_potential
        assert "is_adjacent_to_lake" not in location_potential

    pearl = (BUILDING_BLUEPRINT_ROOT / "pearl_fishery.yml").read_text(encoding="utf-8-sig")
    assert "fish_capacity" not in pearl
    assert "fish_capacity" not in pearl


def test_forest_blueprints_use_shared_capacity_pool() -> None:
    missing_paths = [path for path in FOREST_CAP_BLUEPRINTS if not path.exists()]
    assert missing_paths == []

    for blueprint in FOREST_CAP_BLUEPRINTS:
        text = blueprint.read_text(encoding="utf-8-sig")
        assert f"max_levels = forest_capacity_max_{blueprint.stem}" in text
        assert re.search(r"^\s*max_levels\s*=\s*forest_capacity\s*$", text, flags=re.M) is None
        assert "forest_capacity > 0" not in text
        assert "forest_capacity_cost = -1" not in text
        assert "forest_village_max_level" not in text
        assert "pp_forest_village_fixed_env_bonus" not in text
        for gate in (
            "vegetation = woods",
            "vegetation = forest",
            "vegetation = jungle",
            "raw_material = goods:lumber",
            "raw_material = goods:fur",
            "raw_material = goods:wild_game",
        ):
            assert gate in text

    for excluded in ("charcoal_maker", "improved_charcoal_maker", "ivory_hunting_camp", "pearl_fishery"):
        text = (BUILDING_BLUEPRINT_ROOT / f"{excluded}.yml").read_text(encoding="utf-8-sig")
        assert "forest_capacity" not in text
        assert "forest_capacity" not in text


def test_capacity_blueprints_are_tagged_for_filtered_blueprint_workflows() -> None:
    groups = {
        "farming_capacity": LAND_FARM_BUILDINGS,
        "fishing_capacity": FISH_CAP_BUILDINGS,
        "forest_capacity": FOREST_CAP_BUILDINGS,
    }

    for tag, buildings in groups.items():
        for building in buildings:
            values = _accepted_blueprint_building_values(building)
            assert tag in _custom_tags(values["custom_tags"]), f"{building} missing {tag}"






def test_water_control_capacity_buildings_use_scaled_gold_prices() -> None:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    buildings = {row["name"]: row for row in data.building_data.buildings.to_dicts()}
    expected_prices = {
        # 2026-12-01 (Jan): by real cost per person fed, square root, land clearance 1,000 per 10,000 people of land,
        # x the land a level gives (prices/zz_pp_building_price_stockpile.txt)
        # 2026-10-05: one 5,000-people level each, 160 gold x a history-ordered cost factor x strength
        "bund": ("pp_bund_price", 289.0),
        "irrigation_systems": ("pp_irrigation_systems_price", 322.0),
        "terraces": ("pp_terraces_price", 100.0),
        "polders": ("pp_polders_price", 378.0),
        "khmer_baray": ("pp_khmer_baray_price", 1156.0),
        "incamisana": ("pp_incamisana_price", 1022.0),
        # 2026-11-27: the merged improvements (10,000 people a level) cost 2.05x, so a full build-out costs the same per person
        "land_clearance": ("pp_land_clearance_price", 445.0),
        "field_management": ("pp_field_management_price", 700.0),
        "field_management_convertible": ("pp_field_management_convertible_price", 800.0),
        "field_management_improved": ("pp_field_management_improved_price", 1156.0),
        "field_drainage": ("pp_field_drainage_price", 255.0),
        "irrigated_fields": ("pp_irrigated_fields_price", 420.0),   # x0.6 2026-12-16
        "paddy_water_control": ("pp_paddy_water_control_price", 420.0),   # x0.6 2026-12-16
        "qanats": ("pp_qanats_price", 289.0),
        "aqueduct_system": ("expand_aqueduct_system", 1000.0),
    }

    for building, (price_key, gold) in expected_prices.items():
        assert _own_price(buildings, building) == price_key
        # branch stockpile-prices: every building price x1.5 x1.30, rounded to 5 (prices/zz_pp_building_price_stockpile.txt)
        assert buildings[building]["price_gold"] == _stockpile_building_gold(gold)


def test_excluded_buildings_do_not_use_land_farm_capacity_pool() -> None:
    explicit_missing = [
        key for key in EXCLUDED_FARM_CAP_BUILDINGS if not (BUILDING_BLUEPRINT_ROOT / f"{key}.yml").exists()
    ]
    assert explicit_missing == []

    excluded_blueprints = _farm_cap_excluded_blueprints()
    assert excluded_blueprints

    offenders: list[str] = []
    for blueprint in excluded_blueprints:
        text = blueprint.read_text(encoding="utf-8-sig")
        if re.search(r"^\s*max_levels\s*=\s*farm_capacity\s*$", text, flags=re.M):
            offenders.append(f"{blueprint.relative_to(ROOT)}: farm_capacity")
        if "farm_capacity_max_" in text:
            offenders.append(f"{blueprint.relative_to(ROOT)}: per-building farm max level")
        if "farm_space_used" in text:
            offenders.append(f"{blueprint.relative_to(ROOT)}: farm_space_used")
        if "farm_capacity > 0" in text:
            offenders.append(f"{blueprint.relative_to(ROOT)}: farm_capacity")

    assert offenders == []


def test_farming_capacity_map_uses_current_farm_capacity_value() -> None:
    map_text = FOOD_MAP_MODES.read_text(encoding="utf-8-sig")
    localization_text = (LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml").read_text(
        encoding="utf-8-sig"
    )

    assert "value = farm_capacity" in map_text
    assert "ScriptValue('farm_capacity')" in localization_text
    assert "ScriptValue('farm_capacity_available')" not in localization_text
    assert "ScriptValue('farm_gross_capacity')" not in localization_text
    assert "GetModifierValue('farm_capacity_cost')" not in localization_text
    assert "ScriptValue('land_farm_capacity_used')" not in localization_text
    assert "farm_capacity_used" not in localization_text
    assert "ScriptValue('farm_urbanization_pressure')" not in localization_text
    assert "Current Capacity:" in localization_text
    assert "same value" in localization_text
    assert "Farming Villages and Model Farms" not in localization_text


def test_fish_and_forest_capacity_maps_use_current_capacity_and_tooltips_show_sources() -> None:
    map_text = FOOD_MAP_MODES.read_text(encoding="utf-8-sig")
    localization_text = (LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml").read_text(
        encoding="utf-8-sig"
    )

    assert "value = fish_capacity" in map_text
    assert "value = forest_capacity" in map_text
    assert "var:pp_fishing_village_fixed_env_bonus" not in map_text
    assert "var:pp_forest_village_fixed_env_bonus" not in map_text
    assert "global_var:pp_fishing_village_global_" not in map_text
    assert "global_var:pp_forest_village_global_" not in map_text

    assert "ScriptValue('fish_capacity')" in localization_text
    assert "ScriptValue('fish_gross_capacity')" not in localization_text
    assert "ScriptValue('forest_capacity')" in localization_text
    assert "ScriptValue('forest_gross_capacity')" not in localization_text
    assert "GetVariable('pp_fishing_village_fixed_env_bonus')" not in localization_text
    assert "GetVariable('pp_forest_village_fixed_env_bonus')" not in localization_text
    assert 'BUILDING_LEVEL_BASE_FISHING: "Natural Fishing Grounds"' in localization_text
    assert 'BUILDING_LEVEL_RGO_SIZE_FISHING: "Maximum RGO Size"' in localization_text
    assert "BUILDING_LEVEL_FISH_CAPACITY_IMPROVEMENTS" not in localization_text
    assert "BUILDING_LEVEL_FISH_CAPACITY_USED" not in localization_text
    assert "BUILDING_LEVEL_FISH_SPACE_USED_BY_OTHER_FISH_BUILDINGS" not in localization_text
    assert 'BUILDING_LEVEL_BASE_FOREST: "Forest Geography and [rgo|e]"' in localization_text
    assert 'BUILDING_LEVEL_RGO_SIZE_FOREST: "Maximum RGO Size"' in localization_text
    assert "BUILDING_LEVEL_FOREST_CAPACITY_IMPROVEMENTS" not in localization_text
    assert "BUILDING_LEVEL_FOREST_CAPACITY_USED" not in localization_text
    assert "Current Capacity:" in localization_text
    assert "Available Capacity:" not in localization_text
    assert "Gross Capacity:" not in localization_text
    assert "Fishing Capacity modifiers, including river size and town rights" not in localization_text


def test_victuals_price_map_mode_uses_default_relative_scale_and_assets() -> None:
    map_text = FOOD_MAP_MODES.read_text(encoding="utf-8-sig")
    localization_text = (LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml").read_text(
        encoding="utf-8-sig"
    )
    script_value_text = (
        MOD_ROOT
        / "in_game"
        / "common"
        / "script_values"
        / "pp_victuals_price_map_mode.txt"
    ).read_text(encoding="utf-8-sig")
    block = _text_block_between(
        map_text,
        "pp_victuals_price = {",
        "\npp_positive_province_food_growth = {",
    )

    assert "@pp_victuals_price_neutral = 3.0" in map_text
    assert "@pp_victuals_price_very_cheap = 1.5" in map_text
    assert "@pp_victuals_price_severe = 6.0" in map_text
    assert 'value = "market_price(goods:victuals)"' in script_value_text
    required_map_snippets = (
        "value = market.pp_victuals_price_map_value",
        "limit = { has_owner = yes }",
        "min_color = define:NMapColors|MAP_COLOR_MAX",
        "max_color = define:NMapColors|MAP_COLOR_MIN",
        "market.pp_victuals_price_map_value < @pp_victuals_price_cheap",
        "market.pp_victuals_price_map_value < @pp_victuals_price_neutral",
        "market.pp_victuals_price_map_value < @pp_victuals_price_expensive",
        "max = 1",
        "min = 0",
        "category = economy",
        "small_map_names = market",
        "market_marker = yes",
        "color_and_names_refresh_counters = { MarketReach LocationOwnerChanged }",
        "map_lines_mode = ToMarketCenter",
        "MAPMODE_PP_VICTUALS_PRICE_VERY_CHEAP",
        "MAPMODE_PP_VICTUALS_PRICE_CHEAP",
        "MAPMODE_PP_VICTUALS_PRICE_NEUTRAL",
        "MAPMODE_PP_VICTUALS_PRICE_EXPENSIVE",
        "MAPMODE_PP_VICTUALS_PRICE_SEVERE",
    )
    missing_map_snippets = [snippet for snippet in required_map_snippets if snippet not in block]
    assert not missing_map_snippets
    assert block.count("lerp = {") == 4

    required_localization = (
        "mapmode_pp_victuals_price_name",
        "MAPMODE_PP_VICTUALS_PRICE",
        "MAPMODE_PP_VICTUALS_PRICE_VERY_CHEAP",
        "MAPMODE_PP_VICTUALS_PRICE_CHEAP",
        "MAPMODE_PP_VICTUALS_PRICE_NEUTRAL",
        "MAPMODE_PP_VICTUALS_PRICE_EXPENSIVE",
        "MAPMODE_PP_VICTUALS_PRICE_SEVERE",
        "MAPMODE_PP_VICTUALS_PRICE_TT_LAND",
        "MAPMODE_PP_VICTUALS_PRICE_TT_WATER",
        "[Market.GetName]",
        "ScriptValue('pp_victuals_price_map_value')",
        "ShowGoodsName('victuals')",
    )
    missing_localization = [
        snippet for snippet in required_localization if snippet not in localization_text
    ]
    assert not missing_localization

    assert (
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_victuals_price.dds"
    ).is_file()
    assert not (
        MOD_ROOT
        / "in_game"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_victuals_price.dds"
    ).exists()


def test_capacity_map_mode_europedia_links_have_game_concepts() -> None:
    expected_concepts = (
        "pp_fish_capacity",
        "pp_farm_capacity",
        "pp_forest_capacity",
    )
    localization_text = "\n".join(
        path.read_text(encoding="utf-8-sig")
        for path in (
            LOCALIZATION_ROOT / "pp_building_adjustments_l_english.yml",
            LOCALIZATION_ROOT / "pp_europedia_l_english.yml",
        )
    )

    for concept in expected_concepts:
        concept_path = GAME_CONCEPT_ROOT / f"{concept}.txt"
        assert concept_path.exists()
        assert f"{concept} = {{" in concept_path.read_text(encoding="utf-8-sig")
        assert f"[{concept}|e]" in localization_text


def test_building_capacity_europedia_explains_capacity_pools_and_rural_cap() -> None:
    """The Rural Capacities card (2026-10-10): farms take Arable Land, fishing and forest buildings share their own
    capacities, other rural works have their own cap. The card's rows are tied to their sources in
    tests/test_europedia_style.py."""
    localization = dict(
        re.findall(
            r'(?m)^\s*(\w+):\d*\s*"(.*)"\s*$',
            (LOCALIZATION_ROOT / "pp_europedia_l_english.yml").read_text(encoding="utf-8-sig"),
        )
    )
    assert localization["game_concept_pp_farm_capacity"] == "P&P: Rural Capacities"
    lead = localization["game_concept_pp_farm_capacity_desc"]
    for link in ("[population_capacity|e]", "[pp_fish_capacity|e]", "[pp_forest_capacity|e]"):
        assert link in lead
    assert "[population_capacity|e]" in localization["PP_EU_RURAL_FARMS_DESC"]
    assert "ShowModifierTypeName('local_population_capacity')" in localization["PP_EU_RURAL_FARMS_NOTES"]
    assert "ShowBuildingTypeName('pearl_fishery')" in localization["PP_EU_RURAL_FISH_NOTES"]
    where = localization["PP_EU_RURAL_WHERE_DESC"]
    for term in ("Geography group", "mines, quarries", "$mapmode_pp_farming_village_capacity_name$"):
        assert term in where
    card_text = " ".join(
        value
        for key, value in localization.items()
        if key.startswith(("PP_EU_RURAL_", "game_concept_pp_farm_capacity", "game_concept_pp_fish_capacity", "game_concept_pp_forest_capacity"))
    )
    for forbidden in ("[pp_farm_output|e]", "Gross Capacity", "Farming Capacity is one current sum"):
        assert forbidden not in card_text


def test_game_loaded_text_files_are_finalized_with_utf8_bom() -> None:
    cli._ensure_constructor_text_boms(MOD_ROOT)
    expected_paths = (
        GAME_CONCEPT_ROOT / "pp_fish_capacity.txt",
        GAME_CONCEPT_ROOT / "pp_forest_capacity.txt",
        BUILDING_CAPACITY_VALUES,
        CAPACITY_PRECALC,
        MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_startup_building_compatibility.txt",
    )
    configured_paths = {MOD_ROOT / path for path in cli.BOM_TEXT_RELATIVE_PATHS}
    game_loaded_paths = set(cli._iter_game_loaded_text_files(MOD_ROOT))

    for path in expected_paths:
        assert path in configured_paths or path in game_loaded_paths

    missing_bom: list[str] = []
    invalid_utf8: list[str] = []
    for path in sorted(game_loaded_paths):
        raw = path.read_bytes()
        expects_bom = not cli._is_setup_start_file(MOD_ROOT, path)
        if expects_bom and not raw.startswith(b"\xef\xbb\xbf"):
            missing_bom.append(str(path.relative_to(MOD_ROOT)))
        if not expects_bom and raw.startswith(b"\xef\xbb\xbf"):
            missing_bom.append(f"unexpected setup BOM: {path.relative_to(MOD_ROOT)}")
        try:
            raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            invalid_utf8.append(f"{path.relative_to(MOD_ROOT)}: {error}")

    assert not missing_bom
    assert not invalid_utf8


def test_situation_can_end_blocks_use_direct_trigger_conditions() -> None:
    offenders: list[str] = []

    for path in sorted(SITUATION_ROOT.glob("*.txt")):
        for situation in parse_file(path).entries:
            if not isinstance(situation.value, CList):
                continue
            for entry in situation.value.entries:
                if entry.key != "can_end":
                    continue
                if not isinstance(entry.value, CList):
                    offenders.append(f"{path.relative_to(ROOT)}:{situation.key}: can_end is not a block")
                    continue

                if not entry.value.entries:
                    offenders.append(f"{path.relative_to(ROOT)}:{situation.key}: can_end is empty")

                if any(child.key == "end_reason" for child in entry.value.entries):
                    offenders.append(
                        f"{path.relative_to(ROOT)}:{situation.key}: can_end contains engine-invalid end_reason"
                    )

    assert not offenders


def test_legacy_capacity_culling_is_removed() -> None:
    text = BUILDING_CULLING.read_text(encoding="utf-8-sig")
    entries = {entry.key for entry in parse_file(BUILDING_CULLING).entries}

    assert "pp_cull_over_cap_buildings" not in entries
    assert "farm_capacity_remaining < 0" not in text
    assert "fish_capacity_remaining < 0" not in text
    assert "forest_capacity_remaining < 0" not in text
    assert "value > fruit_orchard_max_level" not in text


def test_yearly_closed_building_review_is_removed() -> None:
    # Removed 2026-10-01: the engine closes buildings after one losing month (producers) or for the country's
    # maintenance budget (libraries, temples, ...) and reopens them slowly, so the yearly cull of closed levels deleted
    # temporarily closed buildings that the AI then rebuilt at full price. The four-yearly capacity cull stays.
    entries = {entry.key for entry in parse_file(BUILDING_CULLING).entries}
    assert "pp_yearly_ai_building_review" not in entries
    assert not COUNTRY_YEARLY.exists()
    assert not AI_BUILDING_REVIEW_EFFECTS.exists()
    assert not (MOD_ROOT / "in_game" / "events" / "debug" / "pp_ai_building_review_debug.txt").exists()
    assert not (SCRIPT_VALUES_ROOT / "pp_ai_building_review.txt").exists()
    assert not VICTUALS_IMPORT_TRIGGERS.exists()
    # the debug loc holds only the population baseline events of the pop-delta map modes (back 2026-10-24)
    assert "pp_ai_building_review" not in (LOCALIZATION_ROOT / "pp_debug_l_english.yml").read_text(encoding="utf-8-sig")
    scripts = [*(MOD_ROOT / "in_game" / "common").rglob("*.txt"), *(MOD_ROOT / "in_game" / "events").rglob("*.txt")]
    for path in scripts:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        assert "pp_ai_building_review" not in text, path
        # no script culls closed levels again (the Construction Plan reads a closed building only to leave it alone)
        if "is_opened = no" in text:
            assert not re.search(r"destroy_building|remove_building|change_building_level|set_building_level", text), path


CULL_LOG_FIELDS = (
    ";[GetDateString];[THIS.GetBuilding.GetOwner.GetTag];[THIS.GetBuilding.GetLocation.GetKey];"
    "[THIS.GetBuilding.GetType.GetNameWithNoTooltip];[THIS.GetBuilding.GetLevel]\""
)


def test_scripted_culls_ship_without_debug_logging() -> None:
    # The cull's debug hooks (PPBLD error_log line and the pp_dbg_script_cull counter) are generated only with
    # CULL_DEBUG = True in scripts/generate_rural_capacity_values.py; the shipped mod carries none (2026-10-03, Jan).
    capacity = CAPACITY_CULLING_EFFECTS.read_text(encoding="utf-8-sig")
    helper = capacity.split("pp_cull_capacity_building_above_max = {\n", maxsplit=1)[1]
    assert "error_log" not in helper and "pp_dbg_script_cull" not in helper and "PPBLD" not in helper
    assert "change_building_level_in_location" in helper


def test_only_abundant_free_land_gives_foraging_food() -> None:
    text = (MOD_ROOT / "main_menu" / "common" / "static_modifiers" / "pp_capacity_pressure_effects.txt").read_text(
        encoding="utf-8-sig"
    )

    def block(name: str) -> str:
        return text.split(f"TRY_REPLACE:{name} = {{", maxsplit=1)[1].split("\n}", maxsplit=1)[0]

    assert "\tlocal_monthly_food = 1.5\n" in block("abundant_free_land")  # 1 until 2026-12-02
    assert "\tlocal_monthly_food = 0\n" in block("available_free_land")


def test_devastation_does_not_speed_up_construction() -> None:
    text = (MOD_ROOT / "main_menu" / "common" / "static_modifiers" / "pp_location_modifier_adjustments.txt").read_text(
        encoding="utf-8-sig"
    )
    devastation = text.split("TRY_REPLACE:devastation = {", maxsplit=1)[1].split("\n}", maxsplit=1)[0]
    assert "local_mercenaries_modifier" in devastation
    assert "local_construction_speed" not in devastation


def test_four_yearly_capacity_culling_v2_is_wired_without_legacy_double_cull() -> None:
    pulse_entries = {entry.key: entry.value for entry in parse_file(COUNTRY_FOUR_YEARLY).entries}
    assert "four_yearly_country_pulse" in pulse_entries

    pulse = pulse_entries["four_yearly_country_pulse"]
    assert isinstance(pulse, CList)
    on_actions = _entry_values(pulse)["on_actions"]
    assert isinstance(on_actions, CList)

    assert on_actions.items == [
        "pp_raise_owned_zero_rgo_max_workers",
        "pp_cull_capacity_buildings_over_max_v2",
    ]

    capacity_action_entries = {
        entry.key: entry.value for entry in parse_file(BUILDING_CAPACITY_CULLING_V2).entries
    }
    capacity_action = capacity_action_entries["pp_cull_capacity_buildings_over_max_v2"]
    assert isinstance(capacity_action, CList)
    capacity_action_effect = _entry_values(capacity_action)["effect"]
    assert isinstance(capacity_action_effect, CList)
    assert _entry_values(capacity_action_effect)["pp_cull_capacity_buildings_over_max_v2_effect"] is True

    legacy_entries = {entry.key for entry in parse_file(BUILDING_CULLING).entries}
    assert "pp_cull_over_cap_buildings" not in legacy_entries

    # the scripted logistics builder was removed 2026-09-30: the AI builds logistics buildings for their profit
    assert not AI_LOGISTICS_BUILDING_EFFECTS.exists()
    assert "pp_ai_logistics_on_unsupported_building_levels" not in legacy_entries


def test_four_yearly_zero_rgo_floor_repairs_owned_locations_for_all_countries() -> None:
    text = BUILDING_CULLING.read_text(encoding="utf-8-sig")
    entries = {entry.key for entry in parse_file(BUILDING_CULLING).entries}
    action_text = text.split("pp_raise_owned_zero_rgo_max_workers", maxsplit=1)[1]

    assert "pp_raise_owned_zero_rgo_max_workers" in entries
    assert "every_owned_location" in action_text
    assert "exists = raw_material" in action_text
    assert re.search(r"\brgo_level\s*>=\s*0\b", action_text)
    assert re.search(r"NOT\s*=\s*\{\s*rgo_level\s*>=\s*1\s*\}", action_text)
    assert '"unemployed_pops_of_pop_type_in_location(pop_type:laborers)" > 0' in action_text
    assert '"unemployed_pops_of_pop_type_in_location(pop_type:slaves)" > 0' in action_text
    assert "change_max_raw_material_workers = 1" in action_text
    assert "is_ai" not in action_text
    assert "every_location_in_the_world" not in action_text


def test_console_debug_events_and_market_food_topup_are_gone() -> None:
    # no script rides the yearly country pulse (the closed-building review was removed 2026-10-01)
    assert not COUNTRY_YEARLY.exists()
    # removed before release (2026-10-24): the never-called market food top-up and the console debug events
    assert not MARKET_FOOD_PRICE_EXTREME_ON_ACTION.exists()
    assert not MARKET_FOOD_PRICE_EXTREMES.exists()
    assert not CAPACITY_CULLING_DEBUG_EVENT.exists()
    assert not COLUMBIAN_EXCHANGE_DEBUG_EVENT.exists()
    # the population baseline events stay: the pop-delta map modes name them (restored 2026-10-24)
    assert sorted(p.name for p in (MOD_ROOT / "in_game" / "events" / "debug").iterdir()) == ["pp_population_baseline_debug.txt"]


def test_capacity_culling_v2_calls_helper_for_each_capacity_building() -> None:
    expected_calls = [
        *((building, f"farm_capacity_max_{building}") for building in LAND_FARM_BUILDINGS),
        *((building, f"fish_capacity_max_{building}") for building in FISH_CAP_BUILDINGS),
        *((building, f"forest_capacity_max_{building}") for building in FOREST_CAP_BUILDINGS),
        # victuals packing and serving: caps are 0 in the wrong kind of location, so the cull also clears misplaced ones
        ("victualling_yard", "victualling_yard_max_level"),
        ("grange", "grange_max_level"),
        ("tavern", "tavern_max_level"),   # province capitals only, any rank (2026-10-04)
    ]

    effect_entries = {entry.key: entry.value for entry in parse_file(CAPACITY_CULLING_EFFECTS).entries}
    action = effect_entries["pp_cull_capacity_buildings_over_max_v2_effect"]
    assert isinstance(action, CList)

    location_scopes = [entry.value for entry in action.entries if entry.key == "every_owned_location"]
    assert len(location_scopes) == 1
    location = location_scopes[0]
    assert isinstance(location, CList)

    calls = []
    for entry in location.entries:
        if entry.key != "pp_cull_capacity_building_above_max":
            continue
        assert isinstance(entry.value, CList)
        values = _entry_values(entry.value)
        calls.append((values["building"], values["max_level"]))

    assert calls == expected_calls


def test_capacity_culling_helper_reduces_any_level_above_max() -> None:
    effect_entries = {entry.key: entry.value for entry in parse_file(CAPACITY_CULLING_EFFECTS).entries}
    helper = effect_entries["pp_cull_capacity_building_above_max"]
    assert isinstance(helper, CList)

    helper_if = _entry_values(helper)["if"]
    assert isinstance(helper_if, CList)
    helper_if_values = _entry_values(helper_if)

    limit = helper_if_values["limit"]
    assert isinstance(limit, CList)
    limit_values = _entry_values(limit)
    assert limit_values["has_building"] == "building_type:$building$"
    building_level = _entry_values(limit)["location_building_level"]
    assert isinstance(building_level, CList)

    building_level_entries = {entry.key: entry for entry in building_level.entries}
    assert building_level_entries["building_type"].value == "building_type:$building$"
    assert building_level_entries["value"].op == ">"

    assert building_level_entries["value"].value == "$max_level$"

    change = helper_if_values["change_building_level_in_location"]
    assert isinstance(change, CList)
    assert _entry_values(change) == {"building": "building_type:$building$", "value": -1}


def test_capacity_culling_v2_avoids_pooled_and_iterative_culling() -> None:
    text = "\n".join(
        path.read_text(encoding="utf-8-sig")
        for path in (BUILDING_CAPACITY_CULLING_V2, CAPACITY_CULLING_EFFECTS)
    )
    forbidden_tokens = (
        "destroy_building",
        "while =",
        "random_buildings_in_location",
        "ordered_buildings_in_location",
        "every_buildings_in_location",
        "farm_capacity_remaining < 0",
        "fish_capacity_remaining < 0",
        "forest_capacity_remaining < 0",
    )
    assert not [token for token in forbidden_tokens if token in text]


def test_no_estate_building_cull_at_game_start() -> None:
    """The random game-start estate cull and its vanilla location lists are deleted (2026-10-24, Jan: no special rules)."""
    assert not ESTATE_SETUP_CULLING.exists()
    assert not ESTATE_START_PRESERVATION.exists()
    for path in (MOD_ROOT / "in_game" / "common").rglob("*.txt"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        assert "pp_cull_setup_estate_buildings" not in text and "pp_vanilla_start_" not in text, path.name


def test_game_start_keeps_vanilla_province_food() -> None:
    game_start_entries = {entry.key: entry.value for entry in parse_file(GAME_START).entries}
    game_start = game_start_entries["on_game_start"]
    assert isinstance(game_start, CList)
    on_actions = _entry_values(game_start)["on_actions"]
    assert isinstance(on_actions, CList)
    assert "pp_set_starting_province_food" not in on_actions.items   # stores start full (engine default)
    assert "pp_food_building_startup" not in on_actions.items   # game-start buildings are setup data now
    assert not STARTING_PROVINCE_FOOD_ACTION.exists()
    assert not STARTING_PROVINCE_FOOD_VALUE.exists()
    assert not STARTING_PROVINCE_FOOD_RULES.exists()


def test_replaced_buildings_do_not_reuse_vanilla_unique_method_names() -> None:
    vanilla_methods_by_building = _vanilla_unique_methods_by_building()
    offenders = []

    for blueprint in accepted_blueprint_files(ROOT / "blueprints" / "accepted"):
        template = load_template(blueprint)
        if template.mode != "REPLACE":
            continue
        vanilla_methods = vanilla_methods_by_building.get(template.key)
        if not vanilla_methods:
            continue
        rendered = parse_text(
            f"{template.key} = {{\n{template.building_body}\n}}\n",
            path=blueprint,
        )
        unique_methods = _unique_production_method_names(rendered.entries[0].value)
        reused = sorted(unique_methods & vanilla_methods)
        if reused:
            offenders.append(f"{blueprint.relative_to(ROOT)}: {', '.join(reused)}")
        non_pp = sorted(method for method in unique_methods if not method.startswith("pp_"))
        if non_pp:
            offenders.append(f"{blueprint.relative_to(ROOT)} non-pp methods: {', '.join(non_pp)}")

    assert not offenders


def test_mod_production_methods_do_not_shadow_vanilla_unique_method_names() -> None:
    mod_methods = _database_keys(PRODUCTION_METHODS_ROOT)
    offenders = []

    for building, vanilla_methods in _vanilla_unique_methods_by_building().items():
        reused = sorted(mod_methods & vanilla_methods)
        if reused:
            offenders.append(f"{building}: {', '.join(reused)}")

    assert not offenders


def test_replaced_buildings_preserve_vanilla_audio_and_startup_fields() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_profile = load_order.profile("vanilla")
    vanilla_buildings = {
        entry.key: entry.value
        for entry in load_merged_directory(vanilla_profile, "building_types").entries
    }
    checked_fields = ("audio_tier", "startup_ramp_target")
    offenders = []

    for blueprint in accepted_blueprint_files(ROOT / "blueprints" / "accepted"):
        template = load_template(blueprint)
        if template.mode != "REPLACE":
            continue
        vanilla = vanilla_buildings.get(template.key)
        if vanilla is None:
            offenders.append(f"{blueprint.relative_to(ROOT)}: missing vanilla building {template.key}")
            continue
        rendered = parse_text(
            f"{template.key} = {{\n{template.building_body}\n}}\n",
            path=blueprint,
        )
        body = rendered.entries[0].value
        assert isinstance(body, CList)
        for field in checked_fields:
            expected = vanilla.values(field)
            actual = body.values(field)
            if actual != expected:
                offenders.append(
                    f"{blueprint.relative_to(ROOT)}: {field} expected {expected!r}, got {actual!r}"
                )

    assert not offenders


def test_land_owning_farmers_is_a_full_privilege_replacement() -> None:
    parsed = parse_file(ESTATE_PRIVILEGE_ADJUSTMENTS)
    entries = {entry.key: entry.value for entry in parsed.entries}

    assert "TRY_REPLACE:land_owning_farmers" in entries
    assert "TRY_INJECT:land_owning_farmers" not in entries
    privilege = entries["TRY_REPLACE:land_owning_farmers"]
    assert isinstance(privilege, CList)

    privilege_values = _entry_values(privilege)
    assert privilege_values["estate"] == "peasants_estate"
    assert privilege_values["content_priority"] == 200
    assert "potential" in privilege_values
    assert "can_revoke" in privilege_values

    country_modifier = privilege_values["country_modifier"]
    assert isinstance(country_modifier, CList)
    modifier_values = _entry_values(country_modifier)
    assert "global_monthly_food_modifier" not in modifier_values
    assert modifier_values["levy_combat_efficiency_modifier"] == 0.05
    assert modifier_values["global_population_capacity_modifier"] == 0.05
    assert modifier_values["global_wheat_output_modifier"] == 0.05
    assert modifier_values["global_fish_output_modifier"] == 0.05
    assert modifier_values["global_millet_output_modifier"] == 0.05
    assert modifier_values["global_peasants_estate_power"] == 0.5


def test_agricultural_cultivation_keeps_vanilla_effects_without_direct_food() -> None:
    entries = {entry.key: entry.value for entry in parse_file(GOVERNMENT_REFORM_ADJUSTMENTS).entries}
    country_modifier = _entry_values(entries["REPLACE:agricultural_cultivation"])["country_modifier"]
    assert isinstance(country_modifier, CList)
    modifier_values = _entry_values(country_modifier)
    assert modifier_values["monthly_towards_land"] == "societal_value_monthly_move"
    assert "monthly_towards_serfdom" not in modifier_values
    assert modifier_values["global_monthly_prosperity"] == 0.001
    assert "global_monthly_food_modifier" not in modifier_values
    assert modifier_values["global_wheat_output_modifier"] == 0.075


def test_powerful_magnates_food_modifier_is_zeroed_by_replacement() -> None:
    parsed = parse_file(GOVERNMENT_REFORM_ADJUSTMENTS)
    entries = {entry.key: entry.value for entry in parsed.entries}

    assert "REPLACE:hun_power_to_magnates" in entries
    assert "TRY_INJECT:hun_power_to_magnates" not in entries
    reform = entries["REPLACE:hun_power_to_magnates"]
    assert isinstance(reform, CList)

    reform_values = _entry_values(reform)
    assert reform_values["age"] == "age_2_renaissance"
    assert reform_values["unique"] is True
    assert reform_values["content_priority"] == 600
    assert "potential" in reform_values
    assert reform_values["years"] == 2

    country_modifier = reform_values["country_modifier"]
    assert isinstance(country_modifier, CList)
    modifier_values = _entry_values(country_modifier)
    assert modifier_values["global_nobles_estate_power"] == 1.0
    assert modifier_values["global_estate_target_satisfaction"] == "medium_permanent_target_satisfaction"
    assert modifier_values["global_monthly_food_modifier"] == 0


def test_dhimmi_satisfaction_is_not_overridden_by_estate_adjustments() -> None:
    parsed = parse_file(ESTATE_ADJUSTMENTS)
    entries = {entry.key: entry.value for entry in parsed.entries}

    assert "TRY_INJECT:dhimmi_estate" not in entries


def test_inject_targets_exist_in_constructor_load_order() -> None:
    """Every inject names an existing object. A plain INJECT needs one of the base game (or the mod); an object only a
    DLC folder (game/dlc/<folder>) defines takes a TRY_INJECT only, which does nothing where that folder is absent."""
    from eu5gameparser.load_order import dlc_roots

    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_root = load_order.vanilla_root
    offenders: list[str] = []

    for relative_common, vanilla_common in (
        (Path("in_game") / "common", vanilla_root / "game" / "in_game" / "common"),
        (Path("main_menu") / "common", vanilla_root / "game" / "main_menu" / "common"),
    ):
        mod_common = MOD_ROOT / relative_common
        for collection_dir in sorted(path for path in mod_common.iterdir() if path.is_dir()):
            collection = collection_dir.relative_to(mod_common)
            existing = _database_keys(vanilla_common / collection)
            if collection == Path("static_modifiers"):
                existing |= _database_keys(vanilla_root / "game" / "main_menu" / "common" / collection)
            dlc_only = set()
            for dlc in dlc_roots(vanilla_root):
                dlc_only |= _database_keys(dlc / relative_common / collection)
                if collection == Path("static_modifiers"):
                    dlc_only |= _database_keys(dlc / "main_menu" / "common" / collection)
            dlc_only -= existing

            for path in sorted(collection_dir.rglob("*.txt")):
                for entry in parse_file(path).entries:
                    if not isinstance(entry.value, CList):
                        continue
                    mode, key = _entry_mode(entry.key)
                    if mode == "TRY_INJECT" and key in dlc_only:
                        continue
                    if mode in {"INJECT", "TRY_INJECT"} and key not in existing:
                        offenders.append(
                            f"{path.relative_to(ROOT)}:{entry.location.line} {mode}:{key}"
                        )
                    if mode in {"CREATE", "REPLACE", "REPLACE_OR_CREATE", "INJECT_OR_CREATE"}:
                        existing.add(key)
                    elif mode in {"TRY_REPLACE", "INJECT", "TRY_INJECT"} and key in existing:
                        existing.add(key)

    assert not offenders


def test_constructor_building_methods_are_resolved_and_unique() -> None:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")

    assert data.building_data.duplicate_production_methods.is_empty()
    assert data.building_data.unresolved_production_methods.is_empty()
    assert data.building_data.warnings == []


def test_cookshop_building_line_has_resolved_prices() -> None:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    annotated = annotate_building_data_availability(data.building_data, data.advancements)
    buildings = {row["name"]: row for row in annotated.buildings.to_dicts()}

    # [building_price_brake]: the Cookshop pays its own price key, 40 gold since 2026-10-01 (75 on 2026-09-30, the brake's 100)
    # Branch stockpile-prices: every building price x1.5 x1.30, rounded to 5 (prices/zz_pp_building_price_stockpile.txt).
    assert _own_price(buildings, "cookshop") == "pp_cookshop_price"
    assert buildings["cookshop"]["effective_price_gold"] == _stockpile_building_gold(40.0)
    assert buildings["cookshop"]["price_kind"] == "explicit"

    assert _own_price(buildings, "public_kitchen") == "pp_public_kitchen_price"
    assert buildings["public_kitchen"]["effective_price_gold"] == 140.0   # [tier_lines.price_overrides] 100 x price_factor (farm set 2026-12-08)
    assert buildings["public_kitchen"]["price_kind"] == "explicit"

    assert _own_price(buildings, "tavern") == "pp_tavern_price"
    assert buildings["tavern"]["price_gold"] == _stockpile_building_gold(70.0)  # doubled 2026-10-01: the expensive urban option
    assert buildings["tavern"]["effective_price_gold"] == _stockpile_building_gold(70.0)  # doubled 2026-10-01: the expensive urban option
    assert buildings["tavern"]["price_kind"] == "explicit"


def test_normalized_production_sites_use_unit_employment_and_baseline_prices() -> None:
    from prosper_or_perish_constructor.provisioning import PROVISIONED_GOOD_BY_BUILDING

    scoped_blueprints = _normalized_production_site_blueprints()
    assert len(scoped_blueprints) == 134   # +2 amber diggings and deep copper works 2026-11-02; 102 before the crop farm split: 4 farm tiers became 32; +2 camel herders/stud

    # the staple food buildings employ 1.25 per level, peasants and laborers alike (2026-10-05, Jan, early-game nerf;
    # 1.25 is not the cut reference, so their laborer tiers keep it); their age 4-5 tiers are back to the unit size
    # (2026-10-14, Jan: later farms need fewer hands); every other site the unit size
    later_tiers = {"offshore_fishery", "managed_forest_village", "pomological_orchard", "enclosed_sheep_walks"}
    # the crop farm tiers take their own workers per level (2026-11-28, Jan, farm tiers: 1.25 / 1.5 / 1.75 / 2.0,
    # config/crop_farms.toml tier_employment_size; tiers 2-3 were 1.0)
    from prosper_or_perish_constructor import crop_farms

    table = crop_farms.load_crop_table(ROOT)
    crop_tiers = {table.building(crop, tier): float(table.tier_value("tier_employment_size", tier))
                  for crop in table.crops for tier in crop_farms.TIERS}

    # the free cash-crop farms employ peasants at the laborers' cut size, which the cut does not touch for peasants
    # (2026-12-04, Jan; test_atlantic_supply.py)
    PEASANT_CASH_CROP_FARMS = {"sugarcane_farm", "trapiche_sugarcane_farm", "cotton_farm", "market_cotton_farm",
                               "tobacco_farm", "market_tobacco_farm", "coffee_grove", "terraced_coffee_grove", "cocoa_grove",
                               "managed_cocoa_grove", "dye_plantation", "chili_plantation",
                               "tea_garden", "tea_sorting_garden"}  # tea on peasants since 2026-12-09 / 12-11 (Jan)

    def unit(building: str) -> float:
        if building in PEASANT_CASH_CROP_FARMS:
            return 0.8
        if building in crop_tiers:
            return crop_tiers[building]
        if building in later_tiers:
            return 1.0
        return 1.25 if building in PROVISIONED_GOOD_BY_BUILDING else 1.0

    for building, blueprint in scoped_blueprints:
        if "tier step" in blueprint.read_text(encoding="utf-8-sig"):
            continue  # an upgrade employs a bit more than what it replaces (2026-12-10, test_tier_employment_step.py)
        blueprint_values = _accepted_blueprint_building_values_from_path(blueprint)
        assert blueprint_values["employment_size"] == unit(building), building

    scoped_buildings = tuple(building for building, _blueprint in scoped_blueprints)
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    annotated = annotate_building_data_availability(data.building_data, data.advancements)
    buildings = {row["name"]: row for row in annotated.buildings.to_dicts()}

    # [building_price_brake]: non-raw producers carry their own doubled price, every other site the age price
    from prosper_or_perish_constructor.goods_categories import _price_brake, accepted_blueprint_paths_by_building

    from prosper_or_perish_constructor import tier_lines

    _factor, braked = _price_brake(ROOT / "constructor.toml", accepted_blueprint_paths_by_building(ROOT))
    tiered = {tier.tag for tier in tier_lines.plan(ROOT, ROOT / "constructor.toml")}
    assert {"cloth_guild", "cookshop", "tools_guild"} <= braked and "mason" not in braked
    stepped = {b for b, path in scoped_blueprints if "tier step" in path.read_text(encoding="utf-8-sig")}
    for building in scoped_buildings:
        if building in stepped:
            continue  # tier steps 2026-12-10: test_tier_employment_step.py
        expected = _rendered_employment(buildings[building]["pop_type"], unit(building))
        assert buildings[building]["employment_size"] == expected, building
        if building in braked or building in tiered:
            assert _own_price(buildings, building) == f"pp_{building}_price", building
            assert _own_price_kind(buildings, building) == "explicit", building
        else:
            assert _own_price(buildings, building) is None, building
            assert _own_price_kind(buildings, building) == "baseline_age", building

    # the Tavern stays a one-pop market; the harbour Yard employs about 200 burghers per level (test value 2026-09-26)
    for building, price, employment in (
        ("tavern", "pp_tavern_price", 0.001),
        ("victualling_yard", "pp_victualling_yard_price", 0.4),
    ):
        victualling_yard = buildings[building]
        assert victualling_yard["employment_size"] == employment
        assert _own_price(buildings, building) == price
        assert _own_price_kind(buildings, building) == "explicit"


def test_victuals_have_no_pop_demand() -> None:
    """No pop demand for victuals since 2026-11-28 (Jan's food set; was victuals = 1 in pop_demand and demand_add /
    demand_multiply in the goods file): written like vanilla's goods without pop demand."""
    entries = {entry.key: entry.value for entry in parse_file(GOODS_DEMAND).entries}
    pop_demand = entries["REPLACE:pop_demand"]
    assert isinstance(pop_demand, CList)

    values = _entry_values(pop_demand)
    assert "victuals" not in values
    goods = (ROOT / "mod" / "pp" / "in_game" / "common" / "goods" / "pp_goods_victuals.txt").read_text(encoding="utf-8-sig")
    body = "\n".join(line.split("#", 1)[0] for line in goods.splitlines())
    for key in ("demand_add", "demand_multiply", "wealth_impact_threshold", "development_threshold"):
        assert key not in body


def _vanilla_goods_demand_objects() -> dict[str, dict[str, object]]:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    folder = load_order.vanilla_root / "game" / "in_game" / "common" / "goods_demand"
    objects: dict[str, dict[str, object]] = {}
    for path in sorted(folder.glob("*.txt")):
        for entry in parse_file(path).entries:
            if isinstance(entry.value, CList):
                objects[entry.key] = _entry_values(entry.value)
    return objects


def test_pop_demand_replace_keeps_vanilla_content() -> None:
    """The game rejects an INJECT of a good vanilla's pop_demand already lists ("Goods already specified"), so PP
    REPLACEs the object: every vanilla good stays, only PP's deliberate values differ."""
    vanilla = _vanilla_goods_demand_objects()["pop_demand"]
    values = _entry_values({e.key: e.value for e in parse_file(GOODS_DEMAND).entries}["REPLACE:pop_demand"])
    assert set(vanilla) <= set(values)
    assert set(values) - set(vanilla) == {"silk"}   # victuals left on 2026-11-28 (no pop demand, Jan's food set)
    changed = {key for key in vanilla if str(values[key]) != str(vanilla[key])}
    # the staple foods keep their 2026-10-14 numbers; the goods config/pop_demand.csv sets have 1 since 2026-12-08
    # (horses, salt, tea, cocoa were cut here; the engine does not apply the number, pop_demand.py)
    assert changed == {"wheat", "rice", "millet", "maize", "potato", "legumes", "livestock", "fish", "wild_game",
                       "camels", "fruit", "olives"}
    from prosper_or_perish_constructor.pop_demand import owned_goods

    assert all(str(values[good]) == "1" for good in owned_goods(ROOT) if good in values)
    assert values["category"] == "pop_needs"


def test_no_mod_file_injects_goods_vanilla_demand_objects_already_list() -> None:
    """An INJECT/TRY_INJECT of a good the vanilla goods_demand object already lists is rejected by the game, and an
    inject into an object the mod REPLACEs is ignored; such values must live in the mod's REPLACE."""
    vanilla = _vanilla_goods_demand_objects()
    replaced: set[str] = set()
    injects: list[tuple[str, str, dict[str, object]]] = []
    for path in sorted((MOD_ROOT / "in_game" / "common" / "goods_demand").glob("*.txt")):
        for entry in parse_file(path).entries:
            mode, _, name = entry.key.rpartition(":")
            if mode in {"REPLACE", "TRY_REPLACE", "REPLACE_OR_CREATE"}:
                replaced.add(name)
            elif mode in {"INJECT", "TRY_INJECT", "INJECT_OR_CREATE"} and isinstance(entry.value, CList):
                injects.append((path.name, name, _entry_values(entry.value)))
    offenders = [
        (file, name, sorted(set(values) & set(vanilla.get(name, {})) - {"category"}))
        for file, name, values in injects
        if set(values) & set(vanilla.get(name, {})) - {"category"}
    ]
    assert offenders == []
    assert [(file, name) for file, name, _ in injects if name in replaced] == []


def test_alum_takes_a_share_of_lumber_but_dyes_keep_an_alum_free_recipe() -> None:
    """2026-10-14 (Jan): alum replaces half of lumber's value in the dye lines' alum recipes and 20 % in the paper lines
    (sizing). The dyes guild's plain recipe stays alum-free: it is the line's fallback where alum is missing and the
    legacy pass carries it up the line."""
    buildings = ROOT / "blueprints" / "accepted" / "buildings"

    def method_goods(blueprint: str, method: str) -> dict[str, float]:
        text = (buildings / f"{blueprint}.yml").read_text(encoding="utf-8")
        body = re.search(rf"^\s*{method} = \{{\n(.*?)^\s*\}}", text, flags=re.S | re.M).group(1)
        return {k: float(v) for k, v in re.findall(r"^\s*([a-z_]+) = ([0-9.]+)", body, flags=re.M)}

    assert "alum" not in method_goods("dyes_guild", "pp_dyes_guild_dyes_guild_maintenance")
    for blueprint, method in [("dyes_guild", "pp_dyes_guild_alum_dyes_guild_maintenance"),
                              ("dyes_mill", "pp_dyes_mill_dyesmill_maintenance"),
                              ("paper_workshop", "pp_paper_workshop_paper_workshop_cloth_maintenance"),
                              ("paper_guild", "pp_paper_guild_paper_guild_fiber_pulp_maintenance"),
                              ("paper_manufactory", "pp_paper_manufactory_paper_manufactory_maintenance")]:
        assert method_goods(blueprint, method).get("alum", 0) > 0, method
        assert "keep_goods: [alum]" in (buildings / f"{blueprint}.yml").read_text(encoding="utf-8"), blueprint


def test_silk_is_a_farmed_upper_class_luxury() -> None:
    """2026-10-14 (Jan): pops (upper classes) demand silk, tea and cocoa demand is cut, fiber crops make silk only when
    it is dear (guild output 0.6 -> 0.3) and sericulture farms carry silk (0.2 / 0.3 silk per level)."""
    demand = _entry_values({e.key: e.value for e in parse_file(GOODS_DEMAND).entries}["REPLACE:pop_demand"])
    assert float(demand["silk"]) == 1
    # base demand and gate in config/pop_demand.csv since 2026-12-08 (the list's tea / cocoa cuts were never applied)
    from prosper_or_perish_constructor.pop_demand import load_table

    silk_row = load_table(ROOT, None).owned["silk"]
    assert silk_row.values["nobles"] > 0 and silk_row.values["laborers"] == 0 and silk_row.values["peasants"] == 0
    assert silk_row.threshold_upper is not None and silk_row.threshold_upper > 0   # an upper-class luxury: a wealth gate
    goods = {e.key: e.value for e in parse_file(MOD_ROOT / "in_game/common/goods/pp_goods_adjustments.txt").entries}
    silk = {e.key: e.value for e in goods["TRY_INJECT:silk"].entries}
    assert "development_threshold" not in silk and "demand_add" not in silk
    buildings = ROOT / "blueprints" / "accepted" / "buildings"

    def silk_out(blueprint: str) -> float:
        text = (buildings / f"{blueprint}.yml").read_text(encoding="utf-8")
        total = 0.0
        # the tier 0 traditional method (2026-12-10) is the low-tech alternative to reeling, not extra silk
        for body in re.findall(r"^\s*pp_(?!sericulture_farm_wild_cocoon)\w+ = \{\n(.*?)^\s*\}", text, flags=re.S | re.M):
            if re.search(r"produced = silk", body) and "offset" not in body:
                total += float(re.search(r"output = ([0-9.]+)", body).group(1))
        return total

    assert abs(silk_out("silk_production_guild") - 0.3) < 1e-9
    assert abs(silk_out("sericulture_farm") - 0.2) < 1e-9
    assert abs(silk_out("regulated_sericulture_farm") - 0.299) < 1e-9


def test_jewelry_guild_cuts_gems_in_its_base_slot() -> None:
    """2026-10-14 (Jan): gems feed the jewelry guild's base slot (gem cutting) next to gold, silver and copper, at the
    metal bases' margin at default prices (0.67 gems x 4 + labour for 0.7 jewelry x 5)."""
    text = (ROOT / "blueprints" / "accepted" / "buildings" / "jewelry_guild.yml").read_text(encoding="utf-8")
    slot = re.search(r"- name: slot_1\n    methods:\n((?:    - \S+\n)+)", text).group(1)
    assert "pp_jewelry_guild_gems_base" in slot and "pp_jewelry_guild_silver_base" in slot
    body = re.search(r"pp_jewelry_guild_gems_base = \{\n(.*?)\n\s*\}", text, flags=re.S).group(1)
    assert re.search(r"^\s*gems = 0\.67$", body, flags=re.M) and re.search(r"^\s*output = 0\.7$", body, flags=re.M)


def test_staple_and_victuals_transport_costs() -> None:
    """Merchant capacity per traded unit. 2026-12-14 (Jan): set per good by how far it travelled in history against
    how far it travels in the games, with its price in view (default price / transport cost = value one capacity
    carries): staples dearer to carry (they crossed regions three to four times as much as in history), bullion,
    spices, gems and tea cheaper. A good is only offered for export while default price / transport cost >= 1."""
    goods = MOD_ROOT / "in_game" / "common" / "goods"
    merged: dict[str, str] = {}
    for path in (goods / "pp_goods_adjustments.txt", goods / "pp_goods_victuals.txt"):
        for entry in parse_file(path).entries:
            if isinstance(entry.value, CList):
                values = _entry_values(entry.value)
                if "transport_cost" in values:
                    merged[entry.key.split(":")[-1]] = str(values["transport_cost"])
    expected = {good: 1.0 for good in ("wheat", "rice", "millet", "maize", "potato", "fish", "olives", "wild_game")}
    expected |= {"legumes": 1.5, "fruit": 1.5, "livestock": 1.5, "beer": 1.0, "pottery": 1.0, "wool": 1.25, "victuals": 1.0}
    # 2026-11-27 (Jan): the plantation crops at half the merchant capacity per unit; tea joins them
    expected |= {"sugar": 0.5, "cotton": 0.5, "tobacco": 0.5, "cocoa": 0.5, "coffee": 0.5, "tea": 0.5}
    expected |= {"silver": 1.0, "goods_gold": 1.0, "pepper": 0.5, "cloves": 0.5, "gems": 0.5, "pearls": 0.5, "ivory": 0.5,
                 "saltpeter": 0.5, "medicaments": 0.5, "steel": 0.75, "copper": 0.75, "tin": 0.75, "tar": 0.75, "incense": 0.75}
    assert {good: float(merged[good]) for good in expected} == expected
    assert "dyes" in merged and float(merged["dyes"]) == 1.0  # the 2026-10-06 floor stays
    prices = {}
    for line in (goods / "zz_pp_goods_stockpile_prices.txt").read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"TRY_INJECT:(\w+) = \{ default_market_price = ([\d.]+)", line)
        if match:
            prices[match.group(1)] = float(match.group(2))
    assert not {good: (prices[good], cost) for good, cost in expected.items() if good in prices and prices[good] < cost}


def test_staple_and_horse_pop_demand_cut() -> None:
    """2026-10-14 (Jan): pops' demand for every staple food (goods_categories.csv staple_group) and horses ~30 % below
    vanilla's pop_demand multipliers (1, wheat 0.75, fruit 0.5); wool has no pop demand."""
    entries = {entry.key: entry.value for entry in parse_file(GOODS_DEMAND).entries}
    values = _entry_values(entries["REPLACE:pop_demand"])
    vanilla = {"wheat": 0.75, "fruit": 0.5}
    staples = [row["good"] for row in csv.DictReader((ROOT / "config/goods_categories.csv").open(encoding="utf-8"))
               if row["staple_group"] and row["good"] != "wool"]
    for good in staples:
        assert abs(float(values[good]) / vanilla.get(good, 1) - 0.7) < 0.011, good
    # horses and salt: config/pop_demand.csv since 2026-12-08, their list number is 1 (not applied by the engine)
    assert float(values["horses"]) == 1 and float(values["salt"]) == 1


def test_pp_law_adjustments_use_existing_modifier_types() -> None:
    text = LAW_ADJUSTMENTS.read_text(encoding="utf-8-sig")

    assert "army_infantry_maintenance_cost_modifier" not in text
    assert "trade_efficiency =" not in text
    assert "enable_pronoia_subject = yes" in text
    assert "subject_income_modifier = 0.15" in text
    assert "trade_land_efficiency = small_trade_efficiency_bonus" in text
    assert "trade_sea_efficiency = small_trade_efficiency_bonus" in text


def test_prosperity_advances_cut_peasant_food_consumption_without_capacity_or_goods_output() -> None:
    entries = {entry.key: entry.value for entry in parse_file(PROSPERITY_ADVANCES).entries}
    checked_advances = (
        "TRY_INJECT:fertile_lands",
        "TRY_INJECT:serfdom",
        "TRY_INJECT:food_advance_renaissance",
        "TRY_INJECT:new_world_crops",
        "TRY_INJECT:food_advance_reformation",
        "TRY_INJECT:food_advance_absolutism",
        "TRY_INJECT:rotherham_plough",
    )
    # 2026-10-27 (Jan): the former capacity % (5/5/6/7/8/9) at half size (-3/-3/-3/-4/-4/-5), then a third of that
    # (world 1.39 bn by 1837 in run 3f8fec0a), rounded to whole percent; 2026-11-29 (Jan, growth replay on run
    # 0f0a5482): shifted to the late game, reformation none (-0.01), absolutism -0.03 (-0.01), rotherham -0.08 (-0.02);
    # the same day after run 669f8e8e (mid game above its band): new world crops none (-0.01), rotherham -0.15;
    # 2026-12-05 (food test set F2, fitted on the class simulator): rotherham -0.25
    expected_consumption = {
        "TRY_INJECT:fertile_lands": -0.05,   # 2026-12-16 (Jan): Asian food set, South / East / South East Asia only
        "TRY_INJECT:food_advance_renaissance": -0.01,
        "TRY_INJECT:food_advance_absolutism": -0.03,
        "TRY_INJECT:rotherham_plough": -0.25,
    }

    for advance in checked_advances:
        block = entries[advance]
        assert isinstance(block, CList)
        values = _entry_values(block)
        output_keys = [
            key
            for key in values
            if key.startswith("global_") and key.endswith("_output_modifier")
        ]
        assert output_keys == []
        assert "global_population_capacity_modifier" not in values
        assert values.get("global_peasants_food_consumption") == expected_consumption.get(advance), advance


def test_capitals_colonial_nations_and_ville_franche_give_no_population_capacity_percent() -> None:
    profile = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").profile("constructor")
    rights = {entry.key: entry.value for entry in load_merged_directory(profile, "town_rights").entries}
    ville_franche = [e for block in rights["ville_franche_town_rights"].values("location_modifier") for e in block.entries]
    assert abs(sum(e.value for e in ville_franche if e.key == "local_population_capacity_modifier")) < 1e-9
    assert sum(e.value for e in ville_franche if e.key == "local_population_capacity") == 20   # flat housing instead
    statics = {entry.key: entry.value for entry in load_merged_directory(profile, "static_modifiers", scope="main_menu").entries}
    for name in ("capital", "province_capital"):
        net = sum(e.value for e in statics[name].entries if e.key == "local_population_capacity_modifier")
        assert abs(net) < 1e-9, (name, net)
    subjects = {entry.key: entry.value for entry in load_merged_directory(profile, "subject_types").entries}
    subject_modifier = _entry_values(subjects["colonial_nation"])["subject_modifier"]
    assert "global_population_capacity_modifier" not in _entry_values(subject_modifier)


def test_holy_sites_give_no_population_capacity_percent() -> None:
    # 2026-12-25 (Jan): vanilla's holy cities had +50 %; our copy is vanilla's block without that line
    config = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    def blocks(profile: str) -> dict:
        found = {}
        for entry in load_merged_directory(config.profile(profile), "holy_site_types").entries:
            found[entry.key] = {e.key: e.value for block in entry.value.values("location_modifier") for e in block.entries}
        return found
    ours, vanilla = blocks("constructor"), blocks("vanilla")
    assert [name for name, values in ours.items() if "local_population_capacity_modifier" in values] == []
    assert ours["city"] == {k: v for k, v in vanilla["city"].items() if k != "local_population_capacity_modifier"}


def test_colonial_nations_set_no_trade_policy_and_focus_plantation_crops() -> None:
    # 2026-11-27 (Jan): colonial nations may not tariff or subsidise. A rate is held between minus the subvention cap
    # and the tariff cap, each clamped to 0..1, so each total must stay at or below 0.
    profile = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").profile("constructor")
    subjects = {entry.key: entry.value for entry in load_merged_directory(profile, "subject_types").entries}
    values = _entry_values(_entry_values(subjects["colonial_nation"])["subject_modifier"])
    assert float(values["max_tariff"]) <= -1.0
    assert float(values["max_trade_subventions"]) <= -1.0
    for good in ("sugar", "cotton", "tobacco"):
        assert float(values[f"global_{good}_output_modifier"]) == 0.5
    assert float(values["global_cocoa_output_modifier"]) == 0.1


def test_land_vs_naval_output_modifiers_are_capped_and_targeted() -> None:
    entries = {entry.key: entry.value for entry in parse_file(SOCIETAL_VALUE_ADJUSTMENTS).entries}
    land_vs_naval = entries["TRY_INJECT:land_vs_naval"]
    assert isinstance(land_vs_naval, CList)

    values = _entry_values(land_vs_naval)
    left = values["left_modifier"]
    right = values["right_modifier"]
    assert isinstance(left, CList)
    assert isinstance(right, CList)

    staple_output_keys = {f"global_{good}_output_modifier" for good in _goods_by_subcategory("staple_crops")}
    expected_left = {
        "global_iron_output_modifier",
        "global_horses_output_modifier",
        "global_stone_output_modifier",
        "global_local_food_output_modifier",
        *staple_output_keys,
    }
    expected_right = {
        "global_fish_output_modifier",
        "global_lumber_output_modifier",
        "global_naval_supplies_output_modifier",
        "global_salt_output_modifier",
        "global_pearls_output_modifier",
        "global_tar_output_modifier",
    }

    assert _global_output_values(left) == {key: 0.05 for key in expected_left}
    # victuals are ship provisioning, so naval gets the double share
    assert _global_output_values(right) == {
        **{key: 0.05 for key in expected_right},
        "global_victuals_output_modifier": 0.10,
    }

    for societal_value in (
        "TRY_INJECT:capital_economy_vs_traditional_economy",
        "TRY_INJECT:aristocracy_vs_plutocracy",
        "TRY_INJECT:serfdom_vs_free_subjects",
    ):
        block = entries[societal_value]
        assert isinstance(block, CList)
        assert not _clist_has_key(block, "global_peasants_food_consumption")


def test_feudal_administration_override_tracks_vanilla_law() -> None:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_entries = _database_entries(
        load_order.vanilla_root / "game" / "in_game" / "common" / "laws"
    )
    mod_entries = {entry.key: entry.value for entry in parse_file(LAW_ADJUSTMENTS).entries}

    vanilla_admin = vanilla_entries["administrative_system"]
    mod_admin = mod_entries["TRY_REPLACE:administrative_system"]
    assert isinstance(vanilla_admin, CList)
    assert isinstance(mod_admin, CList)

    assert _normalized_without_entry(vanilla_admin, "feudal_administration") == (
        _normalized_without_entry(mod_admin, "feudal_administration")
    )

    feudal = _entry_values(mod_admin)["feudal_administration"]
    assert isinstance(feudal, CList)
    country_modifier = _entry_values(feudal)["country_modifier"]
    assert isinstance(country_modifier, CList)

    modifier_values = _entry_values(country_modifier)
    assert "global_monthly_food_modifier" not in modifier_values
    assert _global_output_values(country_modifier) == {
        f"global_{good}_output_modifier": 0.05
        for good in _goods_by_subcategory("staple_crops")
    }
    assert "global_peasants_food_consumption" not in modifier_values


def test_pp_building_prices_have_modifier_type_assets_and_localization() -> None:
    price_keys = {
        key
        for key in _database_keys(PRICE_ROOT)
        if key.startswith("pp_") and key.endswith("_price")
    }
    expected = {f"{price_key}_cost_modifier" for price_key in price_keys}

    modifier_types = _database_keys(MODIFIER_TYPE_DEFINITIONS)
    modifier_icons = _database_keys(MODIFIER_ICONS)
    localization_text = "\n".join(
        path.read_text(encoding="utf-8-sig") for path in sorted(LOCALIZATION_ROOT.glob("*.yml"))
    )
    actual_price_modifier_types = {
        key
        for key in modifier_types
        if key.startswith("pp_") and key.endswith("_price_cost_modifier")
    }
    actual_price_modifier_icons = {
        key
        for key in modifier_icons
        if key.startswith("pp_") and key.endswith("_price_cost_modifier")
    }
    actual_price_modifier_localization = set(
        re.findall(
            r"(?m)^\s*MODIFIER_TYPE_(?:DESC|NAME)_(pp_[A-Za-z0-9_]+_price_cost_modifier):",
            localization_text,
        )
    )

    assert expected
    assert actual_price_modifier_types == expected
    assert actual_price_modifier_icons == expected
    assert actual_price_modifier_localization <= expected
    assert not (expected - modifier_types)
    assert not (expected - modifier_icons)
    assert not [
        key
        for key in sorted(expected)
        if f"MODIFIER_TYPE_DESC_{key}:" not in localization_text
        or f"MODIFIER_TYPE_NAME_{key}:" not in localization_text
    ]
    assert not [key for key in sorted(price_keys) if f"{key}:" not in localization_text]


def test_price_cost_modifier_finalizer_prunes_stale_generated_assets(tmp_path: Path) -> None:
    mod_root = tmp_path / "mod"
    prices = mod_root / "in_game" / "common" / "prices"
    prices.mkdir(parents=True)
    (prices / "pp_current.txt").write_text("pp_current_price = { gold = 1 }\n", encoding="utf-8")

    modifier_types = mod_root / cli.PRICE_MODIFIER_TYPE_DEFINITIONS
    modifier_types.parent.mkdir(parents=True)
    modifier_types.write_text(
        cli._price_cost_modifier_type_block("pp_current_price_cost_modifier")
        + "\n\n"
        + cli._price_cost_modifier_type_block("pp_stale_price_cost_modifier")
        + "\n",
        encoding="utf-8-sig",
    )

    stale_icons = mod_root / "main_menu" / "common" / "modifier_icons" / "pp_stale_icons.txt"
    stale_icons.parent.mkdir(parents=True)
    stale_icons.write_text(
        "# stale price icon file\n"
        "pp_stale_price_cost_modifier = {\n"
        '\tpositive = "gfx/interface/icons/modifier_types/_default.dds"\n'
        "}\n",
        encoding="utf-8-sig",
    )

    localization = mod_root / cli.PRICE_MODIFIER_LOCALIZATION
    localization.parent.mkdir(parents=True)
    localization.write_text(
        'l_english:\n'
        '  MODIFIER_TYPE_DESC_pp_stale_price_cost_modifier: "Stale desc"\n'
        '  MODIFIER_TYPE_NAME_pp_stale_price_cost_modifier: "Stale Cost"\n',
        encoding="utf-8-sig",
    )

    cli._ensure_price_cost_modifier_assets(mod_root)

    assert _database_keys(mod_root / "main_menu" / "common" / "modifier_type_definitions") == {
        "pp_current_price_cost_modifier"
    }
    assert _database_keys(mod_root / "main_menu" / "common" / "modifier_icons") == {
        "pp_current_price_cost_modifier"
    }
    assert not stale_icons.exists()

    localization_text = localization.read_text(encoding="utf-8-sig")
    assert "pp_stale_price_cost_modifier" not in localization_text
    assert "MODIFIER_TYPE_DESC_pp_current_price_cost_modifier:" in localization_text
    assert "MODIFIER_TYPE_NAME_pp_current_price_cost_modifier:" in localization_text


def test_price_cost_modifier_names_are_building_links(tmp_path: Path) -> None:
    """A price cost modifier's name links its building, whether it is new or was typed by hand ("Tavern Cost")."""
    mod_root = tmp_path / "mod"
    prices = mod_root / "in_game" / "common" / "prices"
    prices.mkdir(parents=True)
    (prices / "pp_x.txt").write_text("pp_tavern_price = { gold = 1 }\npp_grange_price = { gold = 1 }\n", encoding="utf-8")
    localization = mod_root / cli.PRICE_MODIFIER_LOCALIZATION
    localization.parent.mkdir(parents=True)
    localization.write_text(
        'l_english:\n'
        '  MODIFIER_TYPE_DESC_pp_tavern_price_cost_modifier: "Affects the cost of building [ShowBuildingTypeName(\'tavern\')|e]."\n'
        '  MODIFIER_TYPE_NAME_pp_tavern_price_cost_modifier: "Tavern Cost"\n',
        encoding="utf-8-sig",
    )

    cli._ensure_price_cost_modifier_assets(mod_root)

    text = localization.read_text(encoding="utf-8-sig")
    assert '  MODIFIER_TYPE_NAME_pp_tavern_price_cost_modifier: "[ShowBuildingTypeName(\'tavern\')|e] Cost"\n' in text
    assert '  MODIFIER_TYPE_NAME_pp_grange_price_cost_modifier: "[ShowBuildingTypeName(\'grange\')|e] Cost"\n' in text
    assert "Tavern Cost" not in text
    assert text.count("MODIFIER_TYPE_NAME_pp_tavern_price_cost_modifier") == 1


def test_victuals_pop_demand_modifier_type_is_registered() -> None:
    modifier_types = _database_keys(MODIFIER_TYPE_DEFINITIONS)
    modifier_icons = _database_keys(MODIFIER_ICONS)
    localization_text = "\n".join(
        path.read_text(encoding="utf-8-sig") for path in sorted(LOCALIZATION_ROOT.glob("*.yml"))
    )

    assert "global_victuals_pop_demand" in modifier_types
    assert "global_victuals_pop_demand" in modifier_icons
    assert "MODIFIER_TYPE_NAME_global_victuals_pop_demand:" in localization_text
    assert "MODIFIER_TYPE_DESC_global_victuals_pop_demand:" in localization_text
    assert "global_province_food_sales_modifier" in modifier_types
    assert "global_province_food_sales_modifier" in modifier_icons
    assert "MODIFIER_TYPE_NAME_global_province_food_sales_modifier:" in localization_text
    assert "MODIFIER_TYPE_DESC_global_province_food_sales_modifier:" in localization_text
    assert "global_offset_modifier" in modifier_types
    assert "global_offset_modifier" in modifier_icons
    assert "MODIFIER_TYPE_NAME_global_offset_modifier:" in localization_text
    assert "MODIFIER_TYPE_DESC_global_offset_modifier:" in localization_text
    # EU5 1.4: the stored food months are a script value (pp_province_food_storage.txt), no modifier type any more
    assert "pp_province_food_storage_months" not in modifier_types
    assert "pp_province_food_storage_months" not in modifier_icons
    assert "MODIFIER_TYPE_NAME_pp_province_food_storage_months:" not in localization_text


def test_province_food_market_goods_share_balance_values() -> None:
    goods = {}
    for path in (PROVINCE_FOOD_SALES_GOOD, OFFSET_GOOD):
        goods.update(
            {
                entry.key: _entry_values(entry.value)
                for entry in parse_file(path).entries
                if isinstance(entry.value, CList)
            }
        )

    sales = dict(goods["province_food_sales"])
    offset = dict(goods["offset"])
    assert sales.pop("color") == "goods_province_food_sales"
    assert offset.pop("color") == "goods_offset"
    assert offset["category"] == sales["category"]
    assert offset["transport_cost"] == sales["transport_cost"]


def test_maintenance_efficiency_totals_never_sit_on_minus_one() -> None:
    # The AI values maintenance efficiency through 1 / (1 + x) without a floor; a total of exactly -1 crashed the game
    # (2026-09-30, Yuan). Script steps are 0.001, so a base offset below that keeps every total off -1.
    text = (MOD_ROOT / "in_game" / "common" / "auto_modifiers" / "pp_country_base_values.txt").read_text(
        encoding="utf-8-sig"
    )
    for key in ("army_maintenance_efficiency", "navy_maintenance_efficiency", "mercenary_maintenance_efficiency"):
        values = re.findall(rf"^[\t ]*{key}[\t ]*=[\t ]*([^\s#]+)", text, flags=re.MULTILINE)
        assert len(values) == 1, key
        assert 0 < float(values[0]) < 0.001, key


def test_internal_dummy_goods_are_never_traded() -> None:
    # Dummy goods carry local price signals (storage legs, labour, logistics wage); trade between markets is banned
    # for every country so it cannot arbitrage them.
    text = (MOD_ROOT / "in_game" / "common" / "auto_modifiers" / "pp_country_base_values.txt").read_text(
        encoding="utf-8-sig"
    )
    for good in ("logistics", "manual_labor", "offset", "province_food_sales"):
        for direction in ("exports", "imports"):
            key = f"ban_{direction}_of_{good}"
            assert re.search(rf"^[\t ]*{key}[\t ]*=[\t ]*yes\b", text, flags=re.MULTILINE), key


def test_civil_war_surrender_at_max_war_exhaustion() -> None:
    # Vanilla AI only surrenders hopeless civil wars; worn-out ones ran for decades at full war exhaustion
    # (run c5c4, 2026-09-30). The override lets the exhausted side surrender regardless of size, and the AI does.
    interaction = parse_file(MOD_ROOT / "in_game" / "common" / "country_interactions" / "surrender_civil_war.txt")
    text = (MOD_ROOT / "in_game" / "common" / "country_interactions" / "surrender_civil_war.txt").read_text(
        encoding="utf-8-sig"
    )
    assert interaction is not None
    enabled = text.split("enabled = {", 1)[1].split("ai_will_do", 1)[0]
    ai_will_do = text.split("ai_will_do = {", 1)[1].split("effect = {", 1)[0]
    assert "pp_civil_war_exhausted = yes" in enabled
    assert "pp_civil_war_exhausted = yes" in ai_will_do
    triggers = (MOD_ROOT / "in_game" / "common" / "scripted_triggers" / "pp_civil_war_triggers.txt").read_text(
        encoding="utf-8-sig"
    )
    assert "modifier:max_war_exhaustion" in triggers
    assert re.search(r"^pp_civil_war_exhausted = \{", triggers, flags=re.MULTILINE)
    localization = (MOD_ROOT / "main_menu" / "localization" / "english" / "pp_civil_war_l_english.yml").read_text(
        encoding="utf-8-sig"
    )
    assert "pp_civil_war_exhausted_tt:" in localization


def test_retained_export_offsets_match_food_sales_values() -> None:
    modifier_sources = (
        (MOD_ROOT / "in_game" / "common" / "auto_modifiers" / "pp_country_base_values.txt", "global"),
        (MOD_ROOT / "in_game" / "common" / "location_ranks" / "pp_location_rank_adjustments.txt", "local"),
        (MOD_ROOT / "in_game" / "common" / "societal_values" / "pp_societal_value_adjustments.txt", "global"),
        (
            MOD_ROOT / "main_menu" / "common" / "static_modifiers" / "pp_location_modifier_adjustments.txt",
            "local",
        ),
    )

    for path, scope in modifier_sources:
        text = path.read_text(encoding="utf-8-sig")
        sales = re.findall(
            rf"^[\t ]*{scope}_province_food_sales_output_modifier[\t ]*=[\t ]*([^\s#]+)",
            text,
            flags=re.MULTILINE,
        )
        offset = re.findall(
            rf"^[\t ]*{scope}_offset_output_modifier[\t ]*=[\t ]*([^\s#]+)",
            text,
            flags=re.MULTILINE,
        )
        # The disabled export blueprint leaves some old offset modifiers in place.
        # They must still match sales values; new sales sources need no inert clone.
        # The country base values carry no store constants any more (2026-10-02: the store lever is zero at the
        # pivot, so -100 % Surplus Sales, and +1900 % offset are gone).
        from collections import Counter
        if scope == "global" and path.name == "pp_country_base_values.txt":
            assert offset == [] and sales == [], path
            continue
        assert not (Counter(offset) - Counter(sales)), path


def test_internal_trade_good_icons_use_game_compatible_dds_layout() -> None:
    icon_root = MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons"
    paths = (
        icon_root / "trade_goods" / "icon_goods_province_food_sales.dds",
        icon_root / "modifier_types" / "province_food_sales_positive.dds",
        icon_root / "trade_goods" / "icon_goods_manual_labor.dds",
        icon_root / "modifier_types" / "manual_labor_positive.dds",
        icon_root / "trade_goods" / "icon_goods_offset.dds",
        icon_root / "modifier_types" / "offset_positive.dds",
        icon_root / "trade_goods" / "illustrations" / "icon_goods_province_food_sales.dds",
        icon_root / "trade_goods" / "illustrations" / "icon_goods_manual_labor.dds",
        icon_root / "trade_goods" / "illustrations" / "icon_goods_offset.dds",
    )

    for path in paths:
        data = path.read_bytes()
        assert data[:4] == b"DDS ", path
        assert data[84:88] == (b"DX10" if "illustrations" in path.parts else b"DXT5"), path   # pictures BC7
        dimensions = (
            int.from_bytes(data[16:20], "little"),
            int.from_bytes(data[12:16], "little"),
        )
        mip_count = int.from_bytes(data[28:32], "little")
        if "illustrations" in path.parts:
            assert dimensions == (1080, 440), path
            assert mip_count <= 1, path   # one level (2641cae9)
        else:
            assert dimensions == (128, 128), path
            assert mip_count == 8, path


def test_good_illustrations_are_stored_at_game_size() -> None:
    """Every market illustration PNG is 1080 x 440 (good_icons resizes, it never crops) and the build installs it."""
    from PIL import Image

    from prosper_or_perish_constructor import good_icons

    goods = good_icons.illustration_goods(ROOT)
    assert {"offset", "logistics", "manual_labor", "province_food_sales", "local_food", "victuals"} <= set(goods)
    for good in goods:
        with Image.open(ROOT / good_icons.ASSET_ROOT / "illustrations" / f"icon_goods_{good}.png") as image:
            assert image.size == good_icons.ILLUSTRATION_SIZE, good
        dds = MOD_ROOT / good_icons.ICON_ROOT / "trade_goods" / "illustrations" / f"icon_goods_{good}.dds"
        assert dds.read_bytes()[84:88] == b"DX10", good   # BC7, the picture format


def test_current_megalopolis_buildings_allow_megalopolis() -> None:
    for blueprint_name in ("dock", "fruit_orchard", "irrigation_systems"):
        template = load_template(ROOT / "blueprints" / "accepted" / "buildings" / f"{blueprint_name}.yml")
        rendered = parse_text(
            f"{template.key} = {{\n{template.building_body}\n}}\n",
            path=Path(f"{blueprint_name}.yml"),
        )
        values = _entry_values(rendered.entries[0].value)
        assert values["megalopolis"] is True


def test_victuals_trade_construction_and_coastal_saltern_debug_keys_are_localized() -> None:
    victualling_yard = load_template(
        ROOT / "blueprints" / "accepted" / "buildings" / "victualling_yard.yml"
    )
    coastal_saltern = load_template(ROOT / "blueprints" / "accepted" / "buildings" / "coastal_saltern.yml")

    assert victualling_yard.localization["victuals_trade_construction"] == "Victuals Trade Construction"

    rendered = parse_text(
        f"{coastal_saltern.key} = {{\n{coastal_saltern.building_body}\n}}\n",
        path=Path("coastal_saltern.yml"),
    )
    body = rendered.entries[0].value
    assert isinstance(body, CList)
    methods = body.values("unique_production_methods")[0]
    assert isinstance(methods, CList)
    base = _entry_values(methods)["pp_coastal_saltern_base_salt"]
    assert isinstance(base, CList)
    base_values = _entry_values(base)
    assert base_values["output"] == 0.08

    # slot 1 is the location-gated Sun Pans slot (2026-11-22); the worked methods follow it
    sun_pans_slot = body.values("unique_production_methods")[1]
    assert isinstance(sun_pans_slot, CList)
    assert list(_entry_values(sun_pans_slot)) == ["pp_coastal_saltern_no_sun_pans", "pp_coastal_saltern_sun_pans"]

    worked_methods = next(slot for slot in body.values("unique_production_methods")
                          if isinstance(slot, CList) and "pp_coastal_saltern_lined_evaporation_pans" in _entry_values(slot))
    assert isinstance(worked_methods, CList)
    lined_pans = _entry_values(worked_methods)["pp_coastal_saltern_lined_evaporation_pans"]
    assert isinstance(lined_pans, CList)
    values = _entry_values(lined_pans)
    assert values["output"] == 0.24
    # production labour (primary class share + extra_share) replaced part of the goods
    assert values["clay"] == 0.97
    assert values["pottery"] == 0.28
    assert values["manual_labor"] == 0.28


def test_salt_rgo_bonus_reduces_food_decay_without_affecting_saltpeter() -> None:
    bonuses = {entry.key: entry.value for entry in parse_file(RGO_STATIC_BONUSES).entries}

    salt = bonuses["pp_rgo_bonus_salt"]
    saltpeter = bonuses["pp_rgo_bonus_saltpeter"]
    assert isinstance(salt, CList)
    assert isinstance(saltpeter, CList)

    # EU5 1.4 replaced local_food_decay_modifier with local_food_preservation_efficiency_modifier (positive = good)
    assert _entry_values(salt)["local_food_preservation_efficiency_modifier"] == 0.0007
    assert "local_food_decay_modifier" not in _entry_values(salt)
    assert "local_food_preservation_efficiency_modifier" not in _entry_values(saltpeter)


def test_rgo_static_bonus_own_good_outputs_are_twenty_percent() -> None:
    for good, values in _rgo_bonus_values().items():
        own_output = f"local_{good}_output_modifier"
        assert values[own_output] == 0.20, good


def test_rgo_static_bonus_manpower_effects_are_toned_down() -> None:
    bonuses = _rgo_bonus_values()

    assert bonuses["elephants"]["local_manpower"] == 0.001
    assert bonuses["horses"]["local_manpower"] == 0.001
    assert bonuses["lead"]["local_manpower_modifier"] == 0.001
    assert bonuses["saltpeter"]["local_manpower_modifier"] == 0.002


def test_rgo_static_bonuses_do_not_use_rejected_modifier_hooks() -> None:
    rejected = {
        "local_trade_center_power",
        "local_ship_build_speed",
        "local_slave_pop_satisfaction",
    }

    for good, values in _rgo_bonus_values().items():
        assert rejected.isdisjoint(values), good


def test_rgo_static_bonus_production_efficiency_is_limited_and_has_downsides() -> None:
    bonuses = _rgo_bonus_values()
    allowed = {"alum", "dyes", "mercury"}
    actual = {good for good, values in bonuses.items() if "local_production_efficiency" in values}
    assert actual == allowed

    negative_downsides = {
        "local_disease_resistance",
        "local_population_capacity_modifier",
        "local_population_growth",
    }
    for good in allowed:
        values = bonuses[good]
        has_negative_downside = any(float(values.get(key, 0)) < 0 for key in negative_downsides)
        has_unrest_downside = float(values.get("local_unrest", 0)) > 0
        assert has_negative_downside or has_unrest_downside, good


def test_rgo_static_bonus_max_control_magnitude_is_capped() -> None:
    for good, values in _rgo_bonus_values().items():
        if "local_max_control" in values:
            assert abs(float(values["local_max_control"])) <= 0.05, good


def test_wool_rgo_bonus_has_no_population_growth_penalty() -> None:
    assert "local_population_growth" not in _rgo_bonus_values()["wool"]


def test_rgo_static_bonus_game_start_uses_shared_refresh_effect() -> None:
    game_start = GAME_START.read_text(encoding="utf-8-sig")

    assert "pp_refresh_rgo_static_bonus = yes" in game_start
    assert "pp_refresh_fruit_orchard_eligibility = yes" in game_start
    assert "set_variable = { name = pp_fruit_orchard_eligible value = 0 }" in game_start
    assert "modifier = pp_rgo_bonus_" not in game_start


def test_raw_material_change_hook_refreshes_rgo_static_bonus() -> None:
    entries = {entry.key: entry.value for entry in parse_file(RAW_MATERIAL_CHANGED).entries}

    on_raw_material_changed = entries["on_raw_material_changed"]
    refresh_on_action = entries["pp_refresh_rgo_static_bonus_on_raw_material_changed"]
    assert isinstance(on_raw_material_changed, CList)
    assert isinstance(refresh_on_action, CList)

    on_actions = _entry_values(on_raw_material_changed)["on_actions"]
    assert isinstance(on_actions, CList)
    assert "pp_refresh_rgo_static_bonus_on_raw_material_changed" in {str(item) for item in on_actions.items}
    assert _clist_contains(refresh_on_action, "pp_refresh_rgo_static_bonus", True)
    assert _clist_contains(refresh_on_action, "pp_refresh_fruit_orchard_eligibility", True)


def test_rgo_static_bonus_refresh_removes_and_reapplies_all_bonus_modifiers() -> None:
    bonuses = _rgo_bonus_values()
    effect_text = RGO_STATIC_BONUS_EFFECTS.read_text(encoding="utf-8-sig")
    effects = {entry.key: entry.value for entry in parse_file(RGO_STATIC_BONUS_EFFECTS).entries}
    refresh = effects["pp_refresh_rgo_static_bonus"]
    orchard_refresh = effects["pp_refresh_fruit_orchard_eligibility"]
    assert isinstance(refresh, CList)
    assert isinstance(orchard_refresh, CList)
    assert "set_variable = { name = pp_fruit_orchard_eligible value = 0 }" in effect_text
    assert "set_variable = { name = pp_fruit_orchard_eligible value = 1 }" in effect_text
    assert "pp_fruit_orchard_location_potential = yes" in effect_text

    for good in bonuses:
        modifier = f"pp_rgo_bonus_{good}"
        assert _clist_contains(refresh, "remove_location_modifier", modifier), good
        assert f"raw_material = goods:{good}" in effect_text, good
        assert f"modifier = {modifier}" in effect_text, good


def test_columbian_exchange_actions_refresh_rgo_bonus_after_raw_material_swap() -> None:
    action_text = COLUMBIAN_EXCHANGE_RGO_REFRESH_ACTIONS.read_text(encoding="utf-8-sig")
    entries = {entry.key: entry.value for entry in parse_file(COLUMBIAN_EXCHANGE_RGO_REFRESH_ACTIONS).entries}

    for action_key in (
        "TRY_REPLACE:move_nw_good_to_new_location",
        "TRY_REPLACE:move_ow_good_to_new_location",
    ):
        assert action_key in entries

    assert action_text.count("change_raw_material = scope:target_good") == 2
    assert action_text.count("pp_refresh_rgo_static_bonus = yes") == 2
    assert action_text.count("pp_refresh_fruit_orchard_eligibility = yes") == 2
    assert action_text.count(
        "change_raw_material = scope:target_good\n\t\t\tpp_refresh_rgo_static_bonus = yes"
    ) == 2


def _vanilla_estate_buildings() -> tuple[str, ...]:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    estate_buildings = (
        load_order.vanilla_root
        / "game"
        / "in_game"
        / "common"
        / "building_types"
        / "estate_buildings.txt"
    )
    return tuple(entry.key for entry in parse_file(estate_buildings).entries if isinstance(entry.value, CList))


def _vanilla_start_estate_locations_by_building() -> dict[str, set[str]]:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    vanilla_root = load_order.vanilla_root / "game"
    estate_buildings = set(_vanilla_estate_buildings())

    setup = parse_setup_model(
        (vanilla_root / "main_menu" / "setup" / "1337" / "07_cities_and_buildings.txt").read_text(
            encoding="utf-8-sig"
        )
    )
    town_setups = parse_town_setups(
        (vanilla_root / "in_game" / "common" / "town_setups" / "00_default.txt").read_text(
            encoding="utf-8-sig"
        )
    )

    result: dict[str, set[str]] = {building: set() for building in estate_buildings}
    for entry in setup.direct_entries:
        if entry.building in estate_buildings:
            result[entry.building].add(entry.location)

    for location, entry in setup.locations.items():
        if entry.town_setup is None:
            continue
        expanded = expand_town_setup(entry.town_setup, town_setups)
        for building in expanded:
            if building in estate_buildings:
                result[building].add(location)

    return {building: locations for building, locations in sorted(result.items()) if locations}


def _vanilla_unique_methods_by_building() -> dict[str, set[str]]:
    load_order = LoadOrderConfig.load(ROOT / "constructor.load_order.toml")
    building_dir = load_order.vanilla_root / "game" / "in_game" / "common" / "building_types"
    result: dict[str, set[str]] = {}
    for path in sorted(building_dir.glob("*.txt")):
        for entry in parse_file(path).entries:
            if isinstance(entry.value, CList):
                methods = _unique_production_method_names(entry.value)
                if methods:
                    result[entry.key] = methods
    return result


def _custom_tags(value: object) -> set[str]:
    assert isinstance(value, CList)
    return {str(item) for item in value.items}


def _clist_contains(block: CList, key: str, value: object) -> bool:
    return any(
        (entry.key == key and entry.value == value)
        or (isinstance(entry.value, CList) and _clist_contains(entry.value, key, value))
        for entry in block.entries
    )


def _clist_has_key(block: CList, key: str) -> bool:
    return any(
        entry.key == key or (isinstance(entry.value, CList) and _clist_has_key(entry.value, key))
        for entry in block.entries
    )


def _entry_values(block: CList) -> dict[str, object]:
    return {entry.key: entry.value for entry in block.entries}


def _global_output_values(block: CList) -> dict[str, object]:
    return {
        entry.key: entry.value
        for entry in block.entries
        if entry.key.startswith("global_") and entry.key.endswith("_output_modifier")
    }


def _goods_by_subcategory(subcategory: str) -> set[str]:
    with GOODS_CATEGORIES.open("r", encoding="utf-8") as stream:
        return {
            row["good"]
            for row in csv.DictReader(stream)
            if row["subcategory"] == subcategory
        }


def _accepted_blueprint_building_values(building: str) -> dict[str, object]:
    filename = "victualling_yard.yml" if building == "victualling_yard" else f"{building}.yml"
    return _accepted_blueprint_building_values_from_path(BUILDING_BLUEPRINT_ROOT / filename)


def _accepted_blueprint_building_values_from_path(blueprint: Path) -> dict[str, object]:
    template = load_template(blueprint)
    rendered = parse_text(
        f"{template.key} = {{\n{template.building_body}\n}}\n",
        path=blueprint,
    )
    body = rendered.entries[0].value
    assert isinstance(body, CList)
    return _entry_values(body)


def _normalized_production_site_blueprints() -> tuple[tuple[str, Path], ...]:
    config = load_project_config(ROOT / "constructor.toml")
    manifest = yaml_io.safe_load((ROOT / "blueprints" / "buildings.manifest.yml").read_text(encoding="utf-8"))
    raw_material_goods = set(load_raw_material_goods(profile=config.profile, load_order_path=config.load_order_path))

    buildings: list[tuple[str, Path]] = []
    for entry in enabled_manifest_entries(manifest.get("enabled", []), source=ROOT / "blueprints" / "buildings.manifest.yml"):
        blueprint = ROOT / "blueprints" / "accepted" / entry
        data = yaml_io.safe_load(blueprint.read_text(encoding="utf-8-sig"))
        building = data.get("building") or {}
        key = building.get("key")
        mode = building.get("mode")
        body = building.get("body") or ""
        if key in NORMALIZED_EXCLUDED_PRODUCTION_BUILDINGS or mode not in {"CREATE", "REPLACE"}:
            continue

        category_match = re.search(r"(?m)^\s*category\s*=\s*([A-Za-z0-9_]+)\b", body)
        category = category_match.group(1) if category_match else None
        produced_goods = set(re.findall(r"(?m)^\s*produced\s*=\s*([A-Za-z0-9_]+)\b", body))
        if key in NORMALIZED_DIRECT_PRODUCTION_BUILDINGS or (
            category in NORMALIZED_PRODUCTION_SITE_CATEGORIES
            and bool(produced_goods & raw_material_goods)
        ):
            assert isinstance(key, str)
            buildings.append((key, blueprint))

    return tuple(buildings)


def _rgo_bonus_values() -> dict[str, dict[str, object]]:
    bonuses: dict[str, dict[str, object]] = {}
    for entry in parse_file(RGO_STATIC_BONUSES).entries:
        if not entry.key.startswith("pp_rgo_bonus_"):
            continue
        assert isinstance(entry.value, CList)
        bonuses[entry.key.removeprefix("pp_rgo_bonus_")] = _entry_values(entry.value)
    return bonuses


def _database_keys(root: Path) -> set[str]:
    if not root.exists():
        return set()
    keys: set[str] = set()
    for path in sorted(root.rglob("*.txt")):
        for entry in parse_file(path).entries:
            if isinstance(entry.value, CList):
                keys.add(_entry_mode(entry.key)[1])
    return keys


def _database_entries(root: Path) -> dict[str, object]:
    entries: dict[str, object] = {}
    for path in sorted(root.rglob("*.txt")):
        for entry in parse_file(path).entries:
            if isinstance(entry.value, CList):
                mode, key = _entry_mode(entry.key)
                if mode in {"INJECT", "TRY_INJECT"} and key in entries:
                    continue
                entries[key] = entry.value
    return entries


def _normalized_without_entry(block: CList, key: str) -> object:
    normalized = normalized_value(block)
    assert isinstance(normalized, dict)
    normalized["entries"] = [
        {"key": entry["key"], "op": entry["op"], "value": f"<{key}>"}
        if entry["key"] == key
        else entry
        for entry in normalized["entries"]
    ]
    return normalized


def _entry_mode(raw_key: str) -> tuple[str, str]:
    if ":" not in raw_key:
        return "CREATE", raw_key
    mode, key = raw_key.split(":", 1)
    return mode.strip().upper(), key


def _text_block_between(text: str, start: str, end: str) -> str:
    _, tail = text.split(start, 1)
    block, _ = tail.split(end, 1)
    return start + block


def _script_value_block(text: str, key: str) -> str:
    marker = f"{key} = {{"
    start = text.index(marker)
    brace_start = text.index("{", start)
    depth = 0
    for index in range(brace_start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise AssertionError(f"unterminated scripted value block: {key}")


def _farm_cap_excluded_blueprints() -> tuple[Path, ...]:
    excluded = set(EXCLUDED_FARM_CAP_BUILDINGS)
    extractive_markers = (
        "_mine",
        "_quarry",
        "_pit",
        "_washmill",
        "_collector",
        "_smelter",
        "_diggings",
        "_sluice",
        "_beds",
        "_washery",
    )

    for path in BUILDING_BLUEPRINT_ROOT.glob("*.yml"):
        key = path.stem
        if key in LAND_FARM_BUILDINGS:
            continue
        if any(marker in key for marker in extractive_markers):
            excluded.add(key)
        if "smelter" in key:
            excluded.add(key)

    return tuple(sorted(BUILDING_BLUEPRINT_ROOT / f"{key}.yml" for key in excluded))


def _unique_production_method_names(block: CList) -> set[str]:
    names: set[str] = set()
    for value in block.values("unique_production_methods"):
        if isinstance(value, CList):
            names.update(entry.key for entry in value.entries)
    return names


def test_scarcity_premium_good_is_gone() -> None:
    # 2026-10-06 (Jan): province_food_purchase (Scarcity Premium) had no producer since the store lever; removed outright
    for path in MOD_ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".txt", ".yml", ".gui"}:
            assert "province_food_purchase" not in path.read_text(encoding="utf-8-sig", errors="ignore"), path
        assert "province_food_purchase" not in path.name, path
