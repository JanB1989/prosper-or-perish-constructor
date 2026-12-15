from __future__ import annotations

import json
import re
from pathlib import Path

from prosper_or_perish_constructor import food_storage_gui


ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
MAP_MODE_ROOT = MOD_ROOT / "in_game" / "gfx" / "map" / "map_modes"
LOCALIZATION = MOD_ROOT / "main_menu" / "localization" / "english" / "pp_building_adjustments_l_english.yml"
FOOD_STORAGE_LOCALIZATION = MOD_ROOT / food_storage_gui.FOOD_STORAGE_LOCALIZATION
CALIBRATION = ROOT / "tools" / "map_mode_scale_calibration.json"
BUILDING_EFFICIENCY_SCRIPT_VALUE = (
    MOD_ROOT / "in_game" / "common" / "script_values" / "pp_building_efficiency_map_mode.txt"
)
VANILLA_TRAFFIC_COLORS = (
    "define:NMapColors|MAP_COLOR_MIN",
    "define:NMapColors|MAP_COLOR_LOW",
    "define:NMapColors|MAP_COLOR_MID",
    "define:NMapColors|MAP_COLOR_HIGH",
    "define:NMapColors|MAP_COLOR_MAX",
)

LEGACY_COLORS = (
    "rgb { 0 34 78 }",
    "rgb { 53 69 108 }",
    "rgb { 125 124 120 }",
    "rgb { 200 184 102 }",
    "rgb { 254 232 56 }",
    "rgb { 0 255 0 }",
    "rgb { 255 0 0 }",
)

CUSTOM_MAP_MODE_FILES = (
    MAP_MODE_ROOT / "pp_goods_output_map_modes_generated.txt",
    MAP_MODE_ROOT / "pp_local_output_modifier_map_modes.txt",
    MAP_MODE_ROOT / "pp_population_capacity_map_modes.txt",
    MAP_MODE_ROOT / "pp_population_delta_map_modes.txt",
    MAP_MODE_ROOT / "pp_food_map_modes.txt",
    MAP_MODE_ROOT / "pp_unemployed_peasants_map_modes.txt",
    MAP_MODE_ROOT / "pp_building_levels_map_modes.txt",
    MAP_MODE_ROOT / "pp_rgo_level_map_modes.txt",
)

VALUE_SOURCE_MODES = {
    "pp_pop_delta_location": "pp_pop_delta_location_pct",
    "pp_pop_delta_province": "pp_pop_delta_province_pct",
    "pp_pop_delta_area": "pp_pop_delta_area_pct",
    "pp_pop_delta_region": "pp_pop_delta_region_pct",
    "pp_pop_delta_macro_region": "pp_pop_delta_macro_region_pct",
    "pp_pop_delta_super_region": "pp_pop_delta_super_region_pct",
    "pp_positive_province_food_growth": "pp_province_food_storage_months",
    "pp_food_balance": "pp_food_balance_avg_share",
    "pp_fishing_village_capacity": "fish_capacity",
    "pp_farming_village_capacity": "farm_capacity",
    "pp_forest_village_capacity": "forest_capacity",
    "pp_unemployed_peasants": "pp_unemployed_population",
    "pp_building_levels": "total_building_levels",
    "pp_unsupported_building_levels": "pp_unsupported_building_levels_map_value",
    "pp_building_efficiency": "pp_building_efficiency_map_value",
    "pp_rgo_level": "pp_rgo_level_for_map",
}

STRUCTURE_SNIPPETS = {
    "pp_pop_delta_location": (
        "category = population",
        "index = 1",
        "pp_pop_delta_location_pct",
        "has_variable = pp_pop_baseline",
        "small_map_names = location",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_LOCATION_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "MAPMODE_PP_POP_DELTA_PLUS_10",
        "MAPMODE_PP_POP_DELTA_PLUS_200",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_pop_delta_province": (
        "category = population",
        "index = 1",
        "pp_pop_delta_province_pct",
        "has_variable = pp_province_pop_baseline",
        "small_map_names = province",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_PROVINCE_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_pop_delta_area": (
        "category = population",
        "index = 1",
        "pp_pop_delta_area_pct",
        "has_variable = pp_area_pop_baseline",
        "small_map_names = area",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_AREA_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_pop_delta_region": (
        "category = population",
        "index = 1",
        "pp_pop_delta_region_pct",
        "has_variable = pp_region_pop_baseline",
        "small_map_names = region",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_REGION_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_pop_delta_macro_region": (
        "category = population",
        "index = 1",
        "pp_pop_delta_macro_region_pct",
        "has_variable = pp_macro_region_pop_baseline",
        "small_map_names = sub_continent",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_MACRO_REGION_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_pop_delta_super_region": (
        "category = population",
        "index = 1",
        "pp_pop_delta_super_region_pct",
        "has_variable = pp_super_region_pop_baseline",
        "small_map_names = continent",
        "small_tooltip_context = location",
        "MAPMODE_PP_POP_DELTA_SUPER_REGION_TT_LAND",
        "MAPMODE_PP_POP_DELTA_MINUS_100",
        "color_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_population_growth": (
        "category = population",
        "index = 1",
        "secondary_map_color = {",
        "pp_population_growth_map_value >= @pp_population_growth_cap_stripe",
        "province = { is_starving = yes }",
        "define:NMapColors|POPULATION_STARVING_COLOR_STRIPE",
        "MAPMODE_PP_POPULATION_GROWTH_STARVING",
        "color_refresh_counters = { LocationDevelopmentChanged LocationPopulationChanged }",
    ),
    "pp_victuals_price": (
        "category = economy",
        "index = 3",
        "small_map_names = market",
        "small_tooltip_context = market",
        "market_marker = yes",
        "toll_marker = yes",
        "map_lines_mode = ToMarketCenter",
        "color_and_names_refresh_counters = { MarketReach LocationOwnerChanged }",
        "market.pp_victuals_price_map_value",
    ),
    "pp_manual_labor_market_price": (
        "category = economy",
        "index = 3",
        "small_map_names = market",
        "small_tooltip_context = market",
        "market_marker = yes",
        "toll_marker = yes",
        "map_lines_mode = ToMarketCenter",
        "color_and_names_refresh_counters = { MarketReach LocationOwnerChanged }",
        "market.pp_manual_labor_market_price_map_value",
    ),
    "pp_positive_province_food_growth": (
        "category = economy",
        "index = 3",
        "small_map_names = province",
        "small_tooltip_context = location",
        "pp_province_food_storage_months",
        "secondary_map_color = {",
        "province = { is_starving = yes }",
        "define:NMapColors|POPULATION_STARVING_COLOR_STRIPE",
        "pp_stored_food_step > 23.5",
        "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STRIPED",
        "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STARVING",
        "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_TT_LAND",
        "color_refresh_counters = { Month }",
        "color_and_names_refresh_counters = { LocationOwnerChanged CountryStatus }",
    ),
    "pp_food_balance": (
        "category = economy",
        "index = 3",
        "small_map_names = province",
        "small_tooltip_context = location",
        "province ?= { has_variable = pp_tav_bal_avg }",
        "MAPMODE_PP_FOOD_BALANCE_TT_LAND",
        "MAPMODE_PP_FOOD_BALANCE_TT_NO_AVERAGE",
        "color_refresh_counters = { Month }",
        "color_and_names_refresh_counters = { LocationOwnerChanged CountryStatus }",
    ),
    "pp_fishing_village_capacity": (
        "category = geography",
        "index = 1",
        "color_refresh_counters = { TopographyVegetationDatabaseUpdate }",
    ),
    "pp_farming_village_capacity": (
        "category = geography",
        "index = 1",
        "secondary_map_color = {",
        "location_population_percentage > @pp_farming_overuse_full",
        "location_population_percentage >= @pp_farming_overuse_fade_start",
        "MAPMODE_PP_FARMING_VILLAGE_CAPACITY_FILLING",
        "MAPMODE_PP_FARMING_VILLAGE_CAPACITY_OVERUSED",
        "color_refresh_counters = { TopographyVegetationDatabaseUpdate ProductionList LocationPopulationChanged }",
    ),
    "pp_forest_village_capacity": (
        "category = geography",
        "index = 1",
        "color_refresh_counters = { TopographyVegetationDatabaseUpdate }",
    ),
    "pp_unemployed_peasants": (
        "category = population",
        "index = 1",
        "color_refresh_counters = { Day }",
        "color_and_names_refresh_counters = { LocationPopulationChanged }",
    ),
    "pp_building_levels": (
        "category = economy",
        "index = 0",
        "secondary_map_color = {",
        "total_building_levels > pp_supported_building_levels_map_value",
        "MAPMODE_PP_BUILDING_LEVELS_OVER_SUPPORTED",
        "color_refresh_counters = { ProductionList LocationDevelopmentChanged }",
    ),
    "pp_building_efficiency": (
        "category = economy",
        "index = 0",
        "pp_building_efficiency_map_value",
        "MAPMODE_PP_BUILDING_EFFICIENCY_TT_LAND",
        "color_refresh_counters = { ProductionList LocationDevelopmentChanged LocationPopulationChanged }",
    ),
    "pp_unsupported_building_levels": (
        "category = economy",
        "index = 0",
        "pp_unsupported_building_levels_map_value",
        "MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_TT_LAND",
        "color_refresh_counters = { ProductionList LocationDevelopmentChanged LocationPopulationChanged }",
    ),
    "pp_rgo_level": (
        "category = economy",
        "index = 1",
        "color_refresh_counters = { ProductionList LocationDevelopmentChanged }",
    ),
}


def _all_blocks() -> dict[str, str]:
    blocks: dict[str, str] = {}
    for path in CUSTOM_MAP_MODE_FILES:
        text = path.read_text(encoding="utf-8-sig")
        starts = list(re.finditer(r"^(pp_[a-z0-9_]+)\s*=\s*\{", text, flags=re.MULTILINE))
        for index, match in enumerate(starts):
            end = starts[index + 1].start() if index + 1 < len(starts) else len(text)
            blocks[match.group(1)] = text[match.start() : end]
    return blocks


def _thresholds(block: str, value_name: str) -> list[float]:
    constants = _constant_values()
    pattern = rf"{re.escape(value_name)} < (@[a-zA-Z0-9_]+|-?[0-9]+(?:\.[0-9]+)?)"
    return [
        constants[value] if value.startswith("@") else float(value)
        for value in re.findall(pattern, block)
    ]


def _constant_values() -> dict[str, float]:
    constants: dict[str, float] = {}
    for path in CUSTOM_MAP_MODE_FILES:
        text = path.read_text(encoding="utf-8-sig")
        constants.update(
            {
                f"@{name}": float(value)
                for name, value in re.findall(
                    r"^@([a-zA-Z0-9_]+)\s*=\s*(-?[0-9]+(?:\.[0-9]+)?)\s*$",
                    text,
                    flags=re.MULTILINE,
                )
            }
        )
    return constants


def test_custom_map_modes_do_not_use_rejected_palettes() -> None:
    bad: list[str] = []
    for path in CUSTOM_MAP_MODE_FILES:
        text = path.read_text(encoding="utf-8-sig")
        for snippet in LEGACY_COLORS:
            if snippet in text:
                bad.append(f"{path.name}: {snippet}")

    assert not bad


def test_custom_map_mode_constants_are_numeric_only() -> None:
    bad: list[str] = []
    for path in CUSTOM_MAP_MODE_FILES:
        text = path.read_text(encoding="utf-8-sig")
        for name, value in re.findall(r"^(@[a-zA-Z0-9_]+)\s*=\s*(.+?)\s*$", text, flags=re.MULTILINE):
            value = value.split("#", 1)[0].strip()
            if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
                bad.append(f"{path.name}: {name} = {value}")

    assert not bad


def test_quantity_map_modes_use_vanilla_traffic_light_buckets_without_losing_sources() -> None:
    blocks = _all_blocks()

    bad: list[str] = []
    for mode, value_source in VALUE_SOURCE_MODES.items():
        block = blocks[mode]
        if value_source not in block:
            bad.append(f"{mode}: missing value source {value_source}")
        if block.count("lerp = {") < 4:
            bad.append(f"{mode}: missing bucket gradients")
        if block.count("legend_key =") < 5:
            bad.append(f"{mode}: missing concise legend anchors")
        for color in VANILLA_TRAFFIC_COLORS:
            if color not in block:
                bad.append(f"{mode}: missing {color}")
        if "max = 1" not in block or "min = 0" not in block:
            bad.append(f"{mode}: missing factor clamps")

    assert not bad


def test_static_map_modes_match_calibration_thresholds() -> None:
    blocks = _all_blocks()
    calibration = json.loads(CALIBRATION.read_text(encoding="utf-8"))["scales"]

    expected = {
        "pp_fishing_village_capacity": ("fish_capacity", calibration["food_capacity"]["fish"]["thresholds"]),
        "pp_farming_village_capacity": ("farm_capacity", calibration["food_capacity"]["farm"]["thresholds"]),
        "pp_forest_village_capacity": ("forest_capacity", calibration["food_capacity"]["forest"]["thresholds"]),
        "pp_unemployed_peasants": ("pp_unemployed_population", calibration["unemployment"]["thresholds"]),
        "pp_building_levels": ("total_building_levels", calibration["building_levels"]["thresholds"]),
        "pp_rgo_level": ("pp_rgo_level_for_map", calibration["rgo_level"]["thresholds"]),
    }

    bad: list[str] = []
    for mode, (value_source, thresholds) in expected.items():
        generated = _thresholds(blocks[mode], value_source)
        wanted = [float(value) for value in thresholds]
        if generated != wanted:
            bad.append(f"{mode}: generated {generated}, calibration {wanted}")

    expected_signed = {
        "pp_building_efficiency": (
            "pp_building_efficiency_map_value",
            calibration["building_efficiency"],
        ),
    }

    for mode, (value_source, scale) in expected_signed.items():
        generated = _thresholds(blocks[mode], value_source)
        wanted = [
            *[float(value) for value in scale["negative_thresholds"]],
            float(scale["neutral_low"]),
            float(scale["neutral_high"]),
            *[float(value) for value in scale["positive_thresholds"]],
        ]
        if generated != wanted:
            bad.append(f"{mode}: generated {generated}, calibration {wanted}")

    assert not bad


def test_farm_capacity_scale_keeps_developed_locations_distinguishable() -> None:
    thresholds = [
        float(value)
        for value in json.loads(CALIBRATION.read_text(encoding="utf-8"))["scales"]["food_capacity"][
            "farm"
        ]["thresholds"]
    ]

    assert thresholds[2] < 14 < 18 < thresholds[3]
    assert thresholds[3] - thresholds[2] >= 8


def test_arable_land_lives_in_the_farming_capacity_map_mode() -> None:
    # 2026-10-18 (Jan): one map answers "where can I build farms" (colours) and "where are the people over the
    # Arable Land" (stripes fading in as the land fills); the separate Arable Land map mode is gone.
    blocks = _all_blocks()
    text = LOCALIZATION.read_text(encoding="utf-8-sig")
    constants = _constant_values()
    block = blocks["pp_farming_village_capacity"]

    assert "pp_population_capacity" not in blocks
    assert "mapmode_pp_population_capacity_name" not in text
    fade = [
        constants[f"@pp_farming_overuse_{name}"]
        for name in ("fade_start", "fade_mid", "fade_high", "full", "severe")
    ]
    assert fade == sorted(fade) and fade[0] < 1 == fade[3] < fade[4]
    assert block.count("location_population_percentage") == 5
    # the hover carries the numbers; one physical line per entry (a raw line break ends the string in game)
    hover = next(
        line for line in text.splitlines() if line.startswith("  MAPMODE_PP_FARMING_VILLAGE_CAPACITY_TT_LAND:")
    )
    assert hover.endswith('"')
    for getter in ("ScriptValue('farm_capacity')|0", "GetTotalPopulation|0", "GetPopulationCapacity|0"):
        assert getter in hover
    stray = [
        number
        for number, line in enumerate(text.splitlines()[1:], start=2)
        if line.strip() and not re.match(r"\s*(#|[A-Za-z0-9_.\-]+:)", line)
    ]
    assert not stray


def test_population_delta_debug_modes_use_shared_percent_change_scale() -> None:
    blocks = _all_blocks()
    text = LOCALIZATION.read_text(encoding="utf-8-sig")
    modes = (
        ("pp_pop_delta_location", "pp_pop_delta_location_pct", "location", "pp_pop_baseline"),
        ("pp_pop_delta_province", "pp_pop_delta_province_pct", "province", "pp_province_pop_baseline"),
        ("pp_pop_delta_area", "pp_pop_delta_area_pct", "area", "pp_area_pop_baseline"),
        ("pp_pop_delta_region", "pp_pop_delta_region_pct", "region", "pp_region_pop_baseline"),
        (
            "pp_pop_delta_macro_region",
            "pp_pop_delta_macro_region_pct",
            "sub_continent",
            "pp_macro_region_pop_baseline",
        ),
        (
            "pp_pop_delta_super_region",
            "pp_pop_delta_super_region_pct",
            "continent",
            "pp_super_region_pop_baseline",
        ),
    )

    for mode, value_source, scope_name, baseline_var in modes:
        block = blocks[mode]
        assert _thresholds(block, value_source) == [
            -1.0,
            -0.5,
            0.0,
            0.1,
            0.5,
            2.0,
        ]
        assert block.count("lerp = {") >= 4
        assert block.count("legend_key =") == 11
        # Not debug: vanilla gates the debug map-mode menu behind [IsBuildDebug] in
        # hud_bot.gui, so a debug-category mode is unreachable in a retail build.
        assert "category = population" in block
        assert "index = 1" in block
        assert f"small_map_names = {scope_name}" in block
        assert "small_tooltip_context = location" in block
        assert f"has_variable = {baseline_var}" in block
        assert f"mapmode_{mode}_name" in text
        assert f"MAPMODE_{mode.upper()}" in text
        assert f"MAPMODE_{mode.upper()}_TT_LAND" in text
        assert "Saved:" in text
        assert "Current:" in text
        assert "Change:" in text
        # -50%..0% must lerp so mid-range losses (e.g. -17%) are not solid MID.
        assert f"{value_source} < @pp_pop_delta_zero" in block
        assert "add = 0.5" in block
        assert "divide = 0.5" in block

    assert "event pp_population_baseline_debug.1" in text
    assert "MAPMODE_PP_POP_DELTA_MINUS_100" in text
    assert "MAPMODE_PP_POP_DELTA_MINUS_25" in text
    assert "MAPMODE_PP_POP_DELTA_PLUS_10" in text
    assert "MAPMODE_PP_POP_DELTA_PLUS_50" in text
    assert "MAPMODE_PP_POP_DELTA_PLUS_200" in text
    assert "MAPMODE_PP_POP_DELTA_NO_BASELINE" in text


def test_population_delta_map_modes_have_picker_icons_and_concept_localization() -> None:
    """Every pop-delta map mode needs a DDS, a game concept and that concept's loc keys.

    A concept without `game_concept_<id>` / `_desc` still renders its icon but logs
    "Missing localization key" on every load.
    """
    concepts = MOD_ROOT / "main_menu" / "common" / "game_concepts" / "pp_pop_delta_map_modes.txt"
    assert concepts.is_file()
    concept_text = concepts.read_text(encoding="utf-8-sig")
    text = LOCALIZATION.read_text(encoding="utf-8-sig")

    missing: list[str] = []
    for mode in (
        "pp_pop_delta_location",
        "pp_pop_delta_province",
        "pp_pop_delta_area",
        "pp_pop_delta_region",
        "pp_pop_delta_macro_region",
        "pp_pop_delta_super_region",
    ):
        icon = (
            MOD_ROOT
            / "main_menu"
            / "gfx"
            / "interface"
            / "icons"
            / "map_modes"
            / f"{mode}.dds"
        )
        if not icon.is_file():
            missing.append(f"{mode}: icon")
        if f'{mode} = {{' not in concept_text:
            missing.append(f"{mode}: concept block")
        if f'texture = "map_modes/{mode}"' not in concept_text:
            missing.append(f"{mode}: concept texture")
        if f"game_concept_{mode}:" not in text:
            missing.append(f"{mode}: game_concept loc")
        if f"game_concept_{mode}_desc:" not in text:
            missing.append(f"{mode}: game_concept desc loc")

    assert not missing


def test_removed_debug_and_market_food_map_modes_stay_gone() -> None:
    """Density debug view and the Market Food Price map were removed before release."""
    blocks = _all_blocks()
    for mode in (
        "pp_population_capacity_density",
        "pp_market_food_price",
    ):
        assert mode not in blocks
    assert "market_food_price" not in json.loads(CALIBRATION.read_text(encoding="utf-8"))["scales"]


def test_victuals_price_uses_default_price_centered_buckets() -> None:
    block = _all_blocks()["pp_victuals_price"]

    assert _thresholds(block, "market.pp_victuals_price_map_value") == [
        1.5,
        2.25,
        3.0,
        4.5,
        6.0,
    ]
    assert block.count("lerp = {") == 4
    assert "MAPMODE_PP_VICTUALS_PRICE_VERY_CHEAP" in block
    assert "MAPMODE_PP_VICTUALS_PRICE_CHEAP" in block
    assert "MAPMODE_PP_VICTUALS_PRICE_NEUTRAL" in block
    assert "MAPMODE_PP_VICTUALS_PRICE_EXPENSIVE" in block
    assert "MAPMODE_PP_VICTUALS_PRICE_SEVERE" in block
    assert "min_color = define:NMapColors|MAP_COLOR_MAX" in block
    assert "max_color = define:NMapColors|MAP_COLOR_MIN" in block
    assert "market_marker = yes" in block
    assert "map_lines_mode = ToMarketCenter" in block


def test_manual_labor_market_price_uses_floor_anchored_buckets() -> None:
    # Labour trades near its 20 % floor (1 gold), so the scale starts at the floor
    # instead of centring on the default price like victuals.
    block = _all_blocks()["pp_manual_labor_market_price"]

    assert _thresholds(block, "market.pp_manual_labor_market_price_map_value") == [
        1.05,
        1.25,
        1.5,
        2.0,
        2.5,
    ]
    assert block.count("lerp = {") == 4
    for bucket in ("VERY_CHEAP", "CHEAP", "NEUTRAL", "EXPENSIVE", "SEVERE"):
        assert f"MAPMODE_PP_MANUAL_LABOR_MARKET_PRICE_{bucket}" in block
    assert "min_color = define:NMapColors|MAP_COLOR_MAX" in block
    assert "max_color = define:NMapColors|MAP_COLOR_MIN" in block

    loc = (
        MOD_ROOT / "main_menu" / "localization" / "english" / "pp_manual_labor_map_mode_l_english.yml"
    ).read_text(encoding="utf-8-sig")
    for key in re.findall(r'"?(MAPMODE_PP_MANUAL_LABOR_MARKET_PRICE\w*)', block):
        assert f"{key}:" in loc, key
    icon = MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons" / "map_modes" / "pp_manual_labor_market_price.dds"
    assert icon.is_file()


def test_population_growth_preserves_working_gradient_and_stripes() -> None:
    block = _all_blocks()["pp_population_growth"]

    assert block.count("lerp = {") == 4
    assert "limit = { has_owner = yes }" in block
    assert "value = pp_population_growth_map_value" in block
    assert "pp_population_growth_map_value < @pp_population_growth_negative_cap" in block
    assert "pp_population_growth_map_value < @pp_population_growth_neutral_low" in block
    assert "pp_population_growth_map_value < @pp_population_growth_neutral_high" in block
    assert "pp_population_growth_map_value < @pp_population_growth_cap_stripe" in block
    assert "secondary_map_color = {" in block
    assert "province = { is_starving = yes }" in block
    assert "define:NMapColors|POPULATION_STARVING_COLOR_STRIPE" in block
    assert "pp_population_growth_map_value >= @pp_population_growth_cap_stripe" in block
    assert block.index("pp_population_growth_map_value >= @pp_population_growth_cap_stripe") < block.index(
        "province = { is_starving = yes }"
    )
    assert "MAPMODE_PP_POPULATION_GROWTH_STARVING" in block
    assert "MAPMODE_PP_POPULATION_GROWTH_STRIPE" in block


def test_positive_province_food_growth_map_mode_reads_months_from_script_value() -> None:
    block = _all_blocks()["pp_positive_province_food_growth"]
    localization = LOCALIZATION.read_text(encoding="utf-8-sig")
    food_storage_localization = FOOD_STORAGE_LOCALIZATION.read_text(encoding="utf-8-sig")
    static_modifiers = (
        MOD_ROOT
        / "main_menu"
        / "common"
        / "static_modifiers"
        / "pp_location_modifier_adjustments.txt"
    ).read_text(encoding="utf-8-sig")
    storage_values = (
        MOD_ROOT / "in_game" / "common" / "script_values" / "pp_province_food_storage.txt"
    ).read_text(encoding="utf-8-sig")
    icon = (
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_positive_province_food_growth.dds"
    )

    max_months = food_storage_gui.load_food_storage_max_months(
        profile="constructor",
        load_order_path=ROOT / "constructor.load_order.toml",
    )
    step = max_months / 4
    assert _thresholds(block, "pp_province_food_storage_months") == [
        step,
        step * 2,
        step * 3,
        max_months,
    ]
    assert block.count("lerp = {") == 4
    assert block.count("legend_key =") == 7
    assert block.count("map_names = province") == 3
    assert block.count("tooltip_context = location") == 3
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_HIGH" in block
    assert len(re.findall(r"(?<![@:\w])pp_province_food_storage_months\b", block)) == 8
    assert "modifier:" not in block
    assert block.count("divide = @pp_province_food_storage_months_step") == 4
    assert "secondary_map_color = {" in block
    # stripes = the top Stored Food step (months rounded to the cap), never the store's capacity (2026-10-06, Jan)
    assert "pp_stored_food_step > 23.5" in block and "province_food_percentage" not in block
    assert "value = rgb { 35 35 42 }" in block
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STRIPED" in block
    assert "province = { is_starving = yes }" in block
    assert "define:NMapColors|POPULATION_STARVING_COLOR_STRIPE" in block
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STARVING" in block
    assert block.index("province = { is_starving = yes }") < block.index("pp_stored_food_step > 23.5")
    # EU5 1.4 deleted the engine-scaled positive_province_food_growth modifier that carried the months as a marker;
    # the months are a script value (province food / its monthly consumption, capped at the growth cap in months)
    assert "TRY_REPLACE:positive_province_food_growth" not in static_modifiers
    # (location scope delegates to the province-scope value; test_stored_food.py pins both)
    months_value = storage_values.split("\npp_province_food_storage_months = {", 1)[1].split("\n}", 1)[0]
    assert "add = pp_stored_food_province_months" in months_value
    province_months = storage_values.split("\npp_stored_food_province_months = {", 1)[1].split("\n}", 1)[0]
    assert "value = province_food" in province_months
    assert "divide = pp_stored_food_province_consumption" in province_months
    assert "value = define:NEconomy|GROWTH_FROM_FOOD_MULTIPLIER_MAX" in province_months
    assert "add = food_consumption" in storage_values
    # growth from stored food is the Stored Food modifier's; its display value is generated with it
    # (test_stored_food.py pins it)
    assert "\npp_province_food_storage_growth = {" not in storage_values
    assert not (
        MOD_ROOT
        / "in_game"
        / "common"
        / "script_values"
        / "pp_positive_province_food_growth_map_mode.txt"
    ).exists()
    assert "GetModifierValueFixed('pp_province_food_storage_months')" not in localization
    assert "MakeScope.ScriptValue('pp_province_food_storage_months')|0" in localization
    assert "MakeScope.ScriptValue('pp_province_food_storage_growth')" in localization
    assert "positive_province_food_growth')" not in localization
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_NONE" not in localization
    assert (
        f'MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_MAX: '
        f'"{food_storage_gui.format_gui_fixed_point(max_months)}+ months"'
    ) in food_storage_localization
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STRIPED" in food_storage_localization
    assert "MAPMODE_PP_POSITIVE_PROVINCE_FOOD_GROWTH_STARVING" in food_storage_localization
    assert "ROOT.GetLocation.GetProvince.GetFoodModifierEffect" in localization
    assert "ROOT.GetLocation.GetProvince.GetFoodCapacity" in localization
    assert icon.is_file()


def test_food_balance_map_mode_shows_the_taverns_average_as_a_share_of_consumption() -> None:
    """Food Balance (2026-12-15, Jan): the province's food balance as the Tavern averages it (province variable
    pp_tav_bal_avg), over its monthly consumption; red below 0, yellow at 0, green above, grey without the variable."""
    block = _all_blocks()["pp_food_balance"]
    values = (MOD_ROOT / "in_game" / "common" / "script_values" / "pp_food_balance_map_mode.txt").read_text(encoding="utf-8-sig")
    tavern = (MOD_ROOT / "in_game" / "common" / "script_values" / "pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    effect = (MOD_ROOT / "in_game" / "common" / "scripted_effects" / "pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    loc = (
        MOD_ROOT / "main_menu" / "localization" / "english" / "pp_food_balance_map_mode_l_english.yml"
    ).read_text(encoding="utf-8-sig")
    icon = MOD_ROOT / "main_menu" / "gfx" / "interface" / "icons" / "map_modes" / "pp_food_balance.dds"

    # the share: the average the Tavern keeps (and its build rule reads) over the consumption the Tavern uses
    assert "set_variable = { name = pp_tav_bal_avg" in effect
    avg_value = tavern.split("\npp_tavern_avg_balance = {", 1)[1].split("\n}", 1)[0]
    assert "add = var:pp_tav_bal_avg" in avg_value
    share = values.split("\npp_food_balance_avg_share = {", 1)[1].split("\n}", 1)[0]
    assert "value = pp_tavern_avg_balance" in share and "divide = pp_tavern_cons" in share
    month = values.split("\npp_food_balance_month_share = {", 1)[1].split("\n}", 1)[0]
    assert "value = pp_food_balance_month" in month and "divide = pp_tavern_cons" in month
    # this month's real store change, the number the average follows (2026-12-15 evening)
    assert "var:pp_tav_store_chg" in values.split("\npp_food_balance_month = {", 1)[1].split("\n}", 1)[0]

    # deficit red, even yellow (0), surplus green; grey first where the province has no average or no owner
    assert _thresholds(block, "pp_food_balance_avg_share") == [-0.2, -0.05, 0.0, 0.1, 0.3]
    assert block.count("lerp = {") == 4
    grey = block.index("value = rgb { 128 128 128 }")
    assert block.index("NOT = { province ?= { has_variable = pp_tav_bal_avg } }") < grey
    assert grey < block.index("pp_food_balance_avg_share <")
    order = [block.index(f"desc = \"MAPMODE_PP_FOOD_BALANCE_{k}\" color = define:NMapColors|MAP_COLOR_{c}")
             for k, c in (("DEFICIT_SEVERE", "MIN"), ("DEFICIT", "LOW"), ("EVEN", "MID"), ("SURPLUS", "HIGH"),
                          ("SURPLUS_HIGH", "MAX"))]
    assert order == sorted(order)
    # the even anchor sits at 0, where the AI's Tavern build rule needs the average below
    assert "pp_tavern_avg_balance divide = pp_tavern_cons multiply = 24" in tavern  # the build rule reads it
    assert re.search(r"^@pp_food_balance_even = 0$", _food_map_mode_text(), flags=re.MULTILINE)

    for key in set(re.findall(r'(MAPMODE_PP_FOOD_BALANCE\w*)', block)) | {"MAPMODE_PP_FOOD_BALANCE"}:
        assert f"  {key}:" in loc, key
    assert "mapmode_pp_food_balance_name:" in loc
    for value in ("pp_food_balance_avg_share", "pp_tavern_avg_balance", "pp_food_balance_month_share",
                  "pp_food_balance_month"):
        assert f"ScriptValue('{value}')" in loc, value
    assert "[pop_food_consumption|e]" in loc and "[ShowBuildingTypeName('tavern')|e]" in loc
    assert "36" not in loc and "24" not in loc  # the averaging window is a tuning number, not player text
    assert icon.is_file()


def _food_map_mode_text() -> str:
    return (MAP_MODE_ROOT / "pp_food_map_modes.txt").read_text(encoding="utf-8-sig")


def test_building_levels_stripes_locations_above_supported_levels() -> None:
    block = _all_blocks()["pp_building_levels"]
    text = LOCALIZATION.read_text(encoding="utf-8-sig")

    assert _thresholds(block, "total_building_levels") == [
        10.0,
        25.0,
        50.0,
        75.0,
        100.0,
        150.0,
        200.0,
        250.0,
        300.0,
        400.0,
        500.0,
    ]
    assert block.count("lerp = {") == 11
    assert block.count("legend_key =") == 13
    assert "define:NMapColors|MAP_COLOR_TOP" not in block
    assert "rgb { 245 245 245 }" not in block
    assert "rgb { 170 235 255 }" not in block
    assert "rgb { 70 210 255 }" not in block
    assert "MAPMODE_PP_BUILDING_LEVELS_RANGE_150_200" in text
    assert "MAPMODE_PP_BUILDING_LEVELS_RANGE_250_300" in text
    assert "MAPMODE_PP_BUILDING_LEVELS_RANGE_400_500" in text
    assert "500 or more building levels" in text
    assert "secondary_map_color = {" in block
    assert "has_owner = yes" in block
    assert "total_building_levels > pp_supported_building_levels_map_value" in block
    assert "MAPMODE_PP_BUILDING_LEVELS_OVER_SUPPORTED" in block
    assert "Above supported building levels" in text
    # the tooltip shows the limit and the counted levels in level terms, as the location view does
    assert "count toward its limit of [ROOT.GetLocation.MakeScope.ScriptValue('pp_supported_building_levels_map_value')|0]" in text


def test_supported_building_levels_map_mode_uses_weighted_capacity_buckets() -> None:
    block = _all_blocks()["pp_supported_building_levels"]
    text = LOCALIZATION.read_text(encoding="utf-8-sig")

    assert _thresholds(block, "pp_supported_building_levels_map_value") == [30.0, 70.0, 120.0, 200.0, 300.0]
    assert "limit = { has_owner = yes }" not in block
    assert block.count("lerp = {") == 5
    assert block.count("legend_key =") == 5
    assert "max_color = rgb { 245 245 245 }" in block
    assert "color_refresh_counters = { ProductionList LocationDevelopmentChanged LocationPopulationChanged }" in block
    assert "mapmode_pp_supported_building_levels_name" in text
    assert 'mapmode_pp_supported_building_levels_name: "Supported Building Levels"' in text
    assert "MAPMODE_PP_SUPPORTED_BUILDING_LEVELS_TT_LAND" in text
    assert "has a limit of [ROOT.GetLocation.MakeScope.ScriptValue('pp_supported_building_levels_map_value')|0]" in text
    assert "GetModifierValueFixed('free_building_levels')" not in text   # the raw modifier is not the limit any more
    assert (
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_supported_building_levels.dds"
    ).is_file()
    assert (
        MOD_ROOT
        / "main_menu"
        / "common"
        / "game_concepts"
        / "pp_supported_building_levels_map_mode.txt"
    ).is_file()


def test_building_efficiency_map_mode_uses_local_modifier_and_assets() -> None:
    block = _all_blocks()["pp_building_efficiency"]
    text = LOCALIZATION.read_text(encoding="utf-8-sig")
    script_value = BUILDING_EFFICIENCY_SCRIPT_VALUE.read_text(encoding="utf-8-sig")

    assert block.count("lerp = {") == 4
    assert "pp_building_efficiency_map_value < -1" in block
    assert "pp_building_efficiency_map_value < -0.5" in block
    assert "pp_building_efficiency_map_value < -0.1" in block
    assert "pp_building_efficiency_map_value < 0.1" in block
    assert "pp_building_efficiency_map_value < 0.5" in block
    assert "pp_building_efficiency_map_value < 1" in block
    assert "value = pp_building_efficiency_map_value" in block
    assert "add = 1" in block
    assert "subtract = 0.5" in block
    assert "pp_building_efficiency_map_value = {" in script_value
    assert "value = modifier:local_build_buildings_efficiency" in script_value
    assert "mapmode_pp_building_efficiency_name" in text
    assert 'mapmode_pp_building_efficiency_name: "Building Cost Modifier"' in text
    assert "MAPMODE_PP_BUILDING_EFFICIENCY_TT_LAND" in text
    assert "GetModifierValue('local_build_buildings_efficiency')|2%+" in text
    assert (
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_building_efficiency.dds"
    ).is_file()
    assert (
        MOD_ROOT
        / "main_menu"
        / "common"
        / "game_concepts"
        / "pp_building_efficiency_map_mode.txt"
    ).is_file()


def test_unsupported_building_levels_map_mode_uses_over_capacity_buckets() -> None:
    block = _all_blocks()["pp_unsupported_building_levels"]
    text = LOCALIZATION.read_text(encoding="utf-8-sig")
    script_value = BUILDING_EFFICIENCY_SCRIPT_VALUE.read_text(encoding="utf-8-sig")

    assert _thresholds(block, "pp_unsupported_building_levels_map_value") == [
        1.0,
        5.0,
        15.0,
        30.0,
        60.0,
    ]
    assert "limit = { has_owner = yes }" in block
    assert block.count("lerp = {") == 4
    assert block.count("legend_key =") == 5
    assert "value = define:NMapColors|MAP_COLOR_MAX" in block
    assert "max_color = define:NMapColors|MAP_COLOR_MIN" in block
    assert "pp_unsupported_building_levels_map_value = {" in script_value
    assert "value = total_building_levels" in script_value
    assert "subtract = pp_supported_building_levels_map_value" in script_value
    assert "divide = 2" in script_value  # a staffed level over the limit shows as one, a closed one as half
    # the engine's allowance: local free levels x (1 + the owner's global percent), floored at 0 (2026-11-24)
    supported = script_value.split("pp_supported_building_levels_map_value = {", 1)[1].split("\n}", 1)[0]
    assert "owner ?= { add = modifier:global_free_building_levels_modifier }" in supported
    assert "multiply = modifier:free_building_levels" in supported and "min = 0" in supported
    assert "min = 0" in script_value
    assert "mapmode_pp_unsupported_building_levels_name" in text
    assert 'mapmode_pp_unsupported_building_levels_name: "Unsupported Building Levels"' in text
    assert 'MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_SUPPORTED: "No unsupported building levels"' in text
    assert 'MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_LOW: "1 to 4 unsupported building levels"' in text
    assert 'MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_MEDIUM: "5 to 14 unsupported building levels"' in text
    assert 'MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_HIGH: "15 to 29 unsupported building levels"' in text
    assert 'MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_SEVERE: "30 or more unsupported building levels"' in text
    assert "MAPMODE_PP_UNSUPPORTED_BUILDING_LEVELS_TT_LAND" in text
    assert "ScriptValue('pp_unsupported_building_levels_map_value')|0" in text
    assert (
        MOD_ROOT
        / "main_menu"
        / "gfx"
        / "interface"
        / "icons"
        / "map_modes"
        / "pp_unsupported_building_levels.dds"
    ).is_file()
    concept = (
        MOD_ROOT
        / "main_menu"
        / "common"
        / "game_concepts"
        / "pp_unsupported_building_levels_map_mode.txt"
    ).read_text(encoding="utf-8-sig")
    assert 'texture = "map_modes/pp_unsupported_building_levels"' in concept


def test_custom_map_modes_preserve_context_and_refresh_behavior() -> None:
    blocks = _all_blocks()

    bad: list[str] = []
    for mode, snippets in STRUCTURE_SNIPPETS.items():
        block = blocks[mode]
        missing = [snippet for snippet in snippets if snippet not in block]
        if missing:
            bad.append(f"{mode}: {missing}")

    assert not bad


def test_custom_map_mode_localization_uses_traffic_light_copy_without_hardcoded_caps() -> None:
    text = LOCALIZATION.read_text(encoding="utf-8-sig")

    stale_phrases = (
        "Dark blue",
        "dark blue",
        "Cividis",
        "purple-to-green",
        "Purple-to-green",
        "Brown marks",
        "teal marks",
        "50k unemployed",
        "0-150",
        "0-300",
    )
    found = [phrase for phrase in stale_phrases if phrase in text]

    assert not found
    assert not re.search(r"(?<!\d)0-70(?!\d)", text)
    assert "Red marks scarce capacity" in text
    assert "Green marks low unemployment" in text


def test_every_mod_game_concept_has_localization() -> None:
    """Guards the whole game_concepts folder."""
    concept_dir = MOD_ROOT / "main_menu" / "common" / "game_concepts"
    loc_dir = MOD_ROOT / "main_menu" / "localization" / "english"
    loc_text = "\n".join(
        path.read_text(encoding="utf-8-sig") for path in sorted(loc_dir.glob("*.yml"))
    )

    missing: list[str] = []
    for path in sorted(concept_dir.glob("*.txt")):
        body = path.read_text(encoding="utf-8-sig")
        # Top-level concept ids only: a name at column 0 followed by ` = {`.
        for concept in re.findall(r"^([a-z_0-9]+) = \{", body, flags=re.MULTILINE):
            if f"game_concept_{concept}:" not in loc_text:
                missing.append(f"{path.name}: game_concept_{concept}")
            if f"game_concept_{concept}_desc:" not in loc_text:
                missing.append(f"{path.name}: game_concept_{concept}_desc")

    assert not missing
