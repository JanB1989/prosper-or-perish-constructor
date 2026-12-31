"""Command surface for the Prosper or Perish constructor workspace."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from pathlib import Path
from typing import Any, Mapping, Sequence


ROOT_MARKER = "constructor.toml"
CONSTRUCTOR_PROFILE = "constructor"
CONSTRUCTOR_LOAD_ORDER = Path("constructor.load_order.toml")
SAVEGAME_DATASET = Path("graphs/dataset")
SAVEGAME_NOTEBOOK_DATA = Path("graphs/savegame_notebooks/data")
SAVEGAME_NOTEBOOK_EXPORTS = Path("graphs/savegame_notebooks/exports")
SAVEGAME_LEGACY_DATASETS = (
    Path("graphs/dataset_v2"),
    Path("graphs/savegame_progression_dataset"),
    Path("artifacts/data/savegame_progression"),
    Path("graphs/dashboard_benchmark_report.json"),
)
SAVEGAME_ARTIFACT_DIR = Path("artifacts/data/savegame")
SYNC_STATE_PATH = Path("artifacts/sync/state.json")
GOODS_FLOW_EXPLORER = Path("graphs/goods_flow_explorer.html")
SAVEGAME_EXPLORER = Path("graphs/savegame_explorer.html")
SAVEGAME_PROGRESSION_EXPLORER = Path("graphs/savegame_progression.html")
PUBLISHED_SAVEGAME_EXPLORER = Path("docs/examples/savegame_explorer.html")
EUROPEDIA_EXPORT = Path("graphs/europedia.html")
EUROPEDIA_ENTRIES = Path("graphs/europedia_entries.json")
PUBLISHED_GRAPH_EXAMPLES = (
    GOODS_FLOW_EXPLORER.name,
    SAVEGAME_EXPLORER.name,
    EUROPEDIA_EXPORT.name,
    EUROPEDIA_ENTRIES.name,
)
# The World Builder stage patches blueprints, so it runs before the render stage (as in `ppc build`).
SYNC_STAGES = ("worldbuilder", "blueprints")
# Everything `ppc worldbuilder apply` reads besides the project TOML, the handover and the blueprints: the code it
# runs (stage.py's import closure and the scripts it executes), repo data, and the mod folders it parses through
# the constructor load order (scripts, setup, map data).
WORLDBUILDER_CODE_AND_DATA = (
    "src/prosper_or_perish_constructor/worldbuilder",
    "src/prosper_or_perish_constructor/age_food.py",               # crop_farms renders the farm tiers from [age_food]
    "src/prosper_or_perish_constructor/building_footprint.py",
    "src/prosper_or_perish_constructor/building_investment.py",    # worldbuilder/start_investment values the start buildings
    "src/prosper_or_perish_constructor/building_scaling.py",
    "src/prosper_or_perish_constructor/level_scaling.py",        # building_scaling: level cost by level scaling group
    "src/prosper_or_perish_constructor/market_short_weight.py",  # level_scaling takes each building's main good from it
    "src/prosper_or_perish_constructor/script_text.py",          # market_short_weight reads the building files with it
    "src/prosper_or_perish_constructor/crop_farms.py",
    "src/prosper_or_perish_constructor/free_building_levels.py",
    "src/prosper_or_perish_constructor/goods_categories.py",      # crop_farms (start crop allocation) imports these
    "src/prosper_or_perish_constructor/interface_dds.py",         # the geography sync copies icons in the game format
    "src/prosper_or_perish_constructor/job_room.py",              # the pops setup holds the laborers outside buildings
    "src/prosper_or_perish_constructor/building_shutdown.py",     # job_room imports it
    "src/prosper_or_perish_constructor/location_baseline.py",
    "src/prosper_or_perish_constructor/location_methods.py",     # production_gate reads the methods' location gates
    "src/prosper_or_perish_constructor/great_sites_data.py",     # location_methods reads the site gate from the table
    "src/prosper_or_perish_constructor/start_market_stock.py",   # the start food model: Taverns buy from the start victuals stock
    "src/prosper_or_perish_constructor/logistics.py",            # production_labour skips its network methods
    "src/prosper_or_perish_constructor/pop_demand.py",            # the goods copies carry the pop demand table's lines
    "src/prosper_or_perish_constructor/pop_demand_groups.py",     # pop_demand and literacy_sources import it
    "src/prosper_or_perish_constructor/production_gate.py",
    "src/prosper_or_perish_constructor/production_labour.py",
    "src/prosper_or_perish_constructor/provisioning.py",
    "src/prosper_or_perish_constructor/rural_capacity.py",
    "src/prosper_or_perish_constructor/setup_layout.py",          # the setup folder every setup writer uses
    "src/prosper_or_perish_constructor/staple_foods.py",          # the staple crops of the start crop allocation
    "src/prosper_or_perish_constructor/start_technology.py",      # the start buildings a ladder group keeps
    "src/prosper_or_perish_constructor/literacy_sources.py",      # the ladder applies the literacy cut to its advances
    "src/prosper_or_perish_constructor/blank_effects.py",         # the ladder leaves dead lines out of its advances
    "src/prosper_or_perish_constructor/stored_food.py",           # store_lever (start-food validator) reads its config
    "src/prosper_or_perish_constructor/store_lever.py",           # the start-food validator reads the store lever's numbers
    "src/prosper_or_perish_constructor/vanilla_food_productivity.py",   # script value resolution (EU5 1.4 override rule)
    "src/prosper_or_perish_constructor/yaml_io.py",
    # (start food reads the victuals start stock through start_market_stock.py and its table start_market_stock.csv;
    # both stay out on purpose, tests/test_start_market_stock.py and test_sync_fingerprint.py: a recalibration or a
    # finalize change must not rerun the start setup; the budget picks them up at the next stage run, 2026-12-04)
    "scripts/generate_rural_capacity_values.py",
    "scripts/generate_raw_material_local_map_modes.py",
    "tools/map_mode_styles.py",
    "config",
    "data",
)
# The mod advance files that write a level, requires, allow, age or a peasant food / literacy line into a first-age
# advance: the start food model's advance holdings depend on them (start_technology.start_holdings, 2026-12-04).
START_HOLDINGS_ADVANCE_FILES = (
    "pp_clove_grove.txt",
    "pp_cotton_farm.txt",
    "pp_country_advances_adjustments.txt",
    "pp_food_purchase_replacements.txt",
    "pp_forest_village.txt",
    "pp_local_resource_productivity_advances.txt",
    "pp_sugarcane_farm.txt",
    "pp_victualling_yard.txt",
    "pp_wheat_farm_tier0.txt",
    "pp_x_peasant_food_advances.txt",
    "zz_pp_literacy_sources.txt",
    "zz_pp_start_technology.txt",
)
# The mod files the stage reads, measured by tracing every file it opens and every folder it lists during
# `ppc worldbuilder apply` (`tools/trace_worldbuilder_inputs.py`, 2026-10-07). Map data and setup count whole. In
# common/ only the folders the stage lists count whole; in folders it never lists it can only open files by name, so
# only those files count. Everything else in common/ (advances, area preferences, on_actions, AI scripts, ...) is not
# read, and editing it no longer reruns the start setup (it took 70-100 s per sync). Rerun the trace tool when the
# stage starts reading something new.
WORLDBUILDER_MOD_INPUTS = (
    "in_game/map_data",
    "main_menu/setup",
    # start food: the advances each country holds at the start (start_technology.start_holdings, 2026-12-04 second
    # round): the mod files that write a level, requires, allow, age or a peasant food / literacy line into a first-age
    # advance (tests/test_start_food_reference.py keeps this list complete); the rest of the folder is not read for it
    *(f"in_game/common/advances/{name}" for name in START_HOLDINGS_ADVANCE_FILES),
    "in_game/common/auto_modifiers/pp_country_base_values.txt",      # start food: peasant food base value
    "in_game/common/societal_values",                                # start food: serfdom's slave food line, every value's Province Food line
    "in_game/common/estate_privileges",                              # start food: the start privileges' food lines (2026-12-04)
    "in_game/common/laws",                                           # start food: the start law policies' food lines (2026-12-04)
    "in_game/common/government_reforms",                             # start food: the start reforms' food lines (2026-12-04)
    # (government types: the mod has none; the stage reads vanilla's tribe line)
    "in_game/common/building_types",
    "in_game/common/climates",
    "in_game/common/diseases",
    "in_game/common/generic_actions",
    "in_game/common/goods",
    "in_game/common/location_ranks",
    "in_game/common/pop_types",
    "in_game/common/script_values",
    "in_game/common/scripted_triggers",
    "in_game/common/static_modifiers",
    "in_game/common/topography",
    "in_game/common/vegetation",
    "in_game/common/customizable_localization/ha1300_fertility.txt",
    "in_game/common/customizable_localization/ha1300_global_soils.txt",
    "in_game/common/customizable_localization/ha1300_native_geography.txt",
    "in_game/common/decisions",   # compat reads every file's override names (WB_DEFINITION_FOLDERS)
    "in_game/common/expedition_types/circumnavigation_expedition.txt",
    "in_game/common/expedition_types/pacific_crossing.txt",
    "in_game/common/expedition_types/treasure_fleet.txt",
    "in_game/common/religious_order_callings/00_iberian_military.txt",
    "in_game/common/religious_order_zeal_modifiers/00_catholic.txt",
    "in_game/common/scripted_effects/on_action_effects.txt",
    "in_game/common/scripted_effects/pp_start_river_topup.txt",
    "in_game/common/town_rights/13_serbian.txt",
    "loading_screen/common/defines",
    "main_menu/common/script_values",
    "main_menu/common/static_modifiers",
    "main_menu/common/game_concepts/ha1300_fertility.txt",
    "main_menu/common/game_concepts/ha1300_soils.txt",
    "main_menu/common/modifier_icons/ha1300_topography_compatibility.txt",
    "main_menu/common/modifier_type_definitions/ha1300_topography_compatibility.txt",
    "main_menu/common/named_colors/ha1300_climates.txt",
    "main_menu/common/named_colors/ha1300_topography.txt",
    "main_menu/common/named_colors/ha1300_vegetation.txt",
)
SAVEGAME_PURGE_PATHS = (
    SAVEGAME_ARTIFACT_DIR,
    SAVEGAME_EXPLORER,
    SAVEGAME_PROGRESSION_EXPLORER,
    PUBLISHED_SAVEGAME_EXPLORER,
    SAVEGAME_DATASET,
    SAVEGAME_NOTEBOOK_DATA,
    SAVEGAME_NOTEBOOK_EXPORTS,
    *SAVEGAME_LEGACY_DATASETS,
)
BOM_TEXT_RELATIVE_PATHS = (
    Path("main_menu/common/game_concepts/pp_location_potential.txt"),
    Path("main_menu/common/game_concepts/pp_fish_capacity.txt"),
    Path("main_menu/common/game_concepts/pp_forest_capacity.txt"),
    Path("main_menu/common/static_modifiers/pp_capacity_pressure_effects.txt"),
    Path("main_menu/common/static_modifiers/pp_location_modifier_adjustments.txt"),
    Path("main_menu/common/static_modifiers/pp_location_modifiers.txt"),
    Path("in_game/common/climates/pp_climate_changes.txt"),
    Path("in_game/common/vegetation/pp_vegetation_changes.txt"),
    Path("in_game/common/topography/pp_topography_changes.txt"),
    Path("in_game/common/static_modifiers/pp_rgo_static_bonuses.txt"),
    Path("in_game/common/estate_privileges/pp_estate_privilege_adjustments.txt"),
    Path("in_game/common/societal_values/pp_societal_value_adjustments.txt"),
    Path("in_game/common/location_ranks/pp_location_rank_adjustments.txt"),
    Path("in_game/common/advances/pp_local_resource_productivity_advances.txt"),
    Path("in_game/common/advances/pp_prosperity_advances_adjustments.txt"),
    Path("in_game/common/building_types/pp_mercury_patio_adjustments.txt"),
    Path("in_game/common/script_values/pp_building_capacity_values.txt"),
    Path("in_game/common/scripted_effects/pp_capacity_precalc.txt"),
    Path("in_game/common/scripted_effects/pp_capacity_culling_effects.txt"),
    Path("in_game/gfx/map/map_modes/pp_local_output_modifier_map_modes.txt"),
    Path("in_game/common/on_action/pp_apply_location_modifiers.txt"),
    Path("in_game/common/on_action/pp_building_capacity_culling_v2.txt"),
)
GAME_LOADED_TEXT_ROOTS = ("main_menu", "in_game")
GAME_LOADED_TEXT_SUFFIXES = {".asset", ".gfx", ".gui", ".info", ".txt", ".yml"}
EU5_USER_DATA_SUFFIX = Path("Documents/Paradox Interactive/Europa Universalis V")
GAME_RULE_PRESET_RELATIVE_PATH = Path("player/game_rules/presets.txt")
OBSOLETE_MOD_GAME_RULE_SETTING_KEYS = {
    "pp_ai_building_maintenance_normal",
    "pp_ai_building_maintenance_neg_025",
    "pp_ai_building_maintenance_neg_050",
    "pp_ai_building_maintenance_neg_075",
}
PRICE_MODIFIER_TYPE_DEFINITIONS = Path(
    "main_menu/common/modifier_type_definitions/pp_modifier_types.txt"
)
PRICE_MODIFIER_ICONS = Path("main_menu/common/modifier_icons/pp_price_modifier_icons.txt")
PRICE_MODIFIER_LOCALIZATION = Path("main_menu/localization/english/pp_modifier_types_l_english.yml")
FARMING_CAPACITY_RAW_MODIFIER_BRIDGES = Path(
    "in_game/common/building_types/zzzz_pp_farming_capacity_raw_modifier_bridges.txt"
)
FARMING_CAPACITY_MODIFIER_TYPES = Path(
    "main_menu/common/modifier_type_definitions/pp_farming_capacity_modifier_types.txt"
)
FARMING_CAPACITY_MODIFIER_ICONS = Path(
    "main_menu/common/modifier_icons/pp_farming_capacity_modifier_icons.txt"
)
FARMING_CAPACITY_MODIFIER_LOCALIZATION = Path(
    "main_menu/localization/english/pp_farming_capacity_modifier_types_l_english.yml"
)
PROVINCE_FOOD_SALES_MODIFIER_KEY = "local_province_food_sales_output_modifier"
PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE = 0.25
PROVINCE_FOOD_SALES_PRICE_CAP_SCALE = 0.5
PROVINCE_FOOD_SALES_CHEAP_CAP_TARGET = -0.450
PROVINCE_FOOD_SALES_EXPENSIVE_CAP_TARGET = 0.124
PROVINCE_FOOD_SALES_STARVING_TARGET = 0.080
PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MIN = -0.4
PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MAX = 0.4
PROVINCE_FOOD_SALES_GROWTH_CAP_TARGET = 2.0
PROVINCE_FOOD_SALES_TOLERANCE = 0.000001
PROVINCE_FOOD_SALES_PROFITABILITY_BLUEPRINT = Path("buildings/grange.yml")   # the store packer since the harbour Yard split
PROVINCE_FOOD_SALES_PROFITABILITY_METHOD = "pp_grange_porters"
PROVINCE_FOOD_SALES_STATIC_TARGETS = {
    "cheap_food_in_location": -0.900,
    "expensive_food_in_location": 0.248,
    "province_starving": PROVINCE_FOOD_SALES_STARVING_TARGET,
}
PROVINCE_FOOD_SALES_EDGE_PRICE_TARGETS = {
    "cheap_cap_0x": PROVINCE_FOOD_SALES_CHEAP_CAP_TARGET,
    "base_100": 0.0,
    "expensive_cap_2x": PROVINCE_FOOD_SALES_EXPENSIVE_CAP_TARGET,
}
PROVINCE_FOOD_SALES_EDGE_STARVING_TARGETS = {
    "no": 0.0,
    "yes": PROVINCE_FOOD_SALES_STARVING_TARGET,
}
PROVINCE_FOOD_SALES_MATRIX_TARGETS = {
    ("rural_settlement", "cheap_cap_0x", "full", "no"): -0.4,
    ("rural_settlement", "base_100", "full", "no"): 0.050,
    ("megalopolis", "expensive_cap_2x", "empty", "yes"): 0.4,
}
PROVINCE_FOOD_SALES_STORAGE_TARGET_EDGE = ("rural_settlement", "cheap_cap_0x", "full", "no")
PROVINCE_FOOD_SALES_RANK_TARGETS = {
    "rural_settlement": 0.136,
    "town": 0.156,
    "city": 0.176,
    "megalopolis": 0.196,
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args, extra = parser.parse_known_args(argv)

    repo = _resolve_repo(args.repo)
    project = repo / args.project

    sampler = None
    if args.command in MEMORY_CAPPED_COMMANDS:
        from prosper_or_perish_constructor import memory_guard

        with project.open("rb") as handle:
            settings = tomllib.load(handle).get("report", {})
        code = memory_guard.run_capped(list(sys.argv[1:] if argv is None else argv), memory_guard.cap_gb(settings))
        if code is not None:
            return code
        sampler = memory_guard.PeakSampler()
    try:
        return args.handler(args, extra, repo, project)
    except KeyboardInterrupt:
        return 130
    finally:
        if sampler is not None and (line := sampler.line()):
            print(line, flush=True)


# run inside a memory cap (memory_guard): they load whole runs of saves
MEMORY_CAPPED_COMMANDS = frozenset({"report", "savegame-notebooks"})


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ppc",
        description="Prosper or Perish constructor workflow commands.",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=None,
        help="Repository root. Defaults to the nearest parent containing constructor.toml.",
    )
    parser.add_argument(
        "--project",
        default=ROOT_MARKER,
        help="Project TOML path relative to --repo. Defaults to constructor.toml.",
    )

    subcommands = parser.add_subparsers(dest="command", required=True)

    _add_command(
        subcommands,
        "setup",
        "Install dev dependencies, then inspect the constructor project.",
        _setup,
    )
    _add_command(
        subcommands,
        "finalize",
        "Finalize generated mod text, metadata, and UTF-8 BOM encodings.",
        _finalize,
    )
    worldbuilder = _add_command(
        subcommands,
        "worldbuilder",
        "Consume the World Builder handover: geography, attribute rows, improvement buildings, farm land, setup.",
        _worldbuilder,
    )
    worldbuilder.add_argument(
        "action",
        choices=("apply", "export-development", "development-check", "check", "food-check", "food-sim", "start-investment"),
        help="apply writes the mod inputs; export-development writes the game-start development table (vanilla's rules on the configured map) for the World Builder; development-check compares the evaluation of vanilla's development rules on the vanilla map with a vanilla start save and sizes the mod's change; check reports the fit of the written setup; food-check compares the start-food model with the exported save; food-sim reruns the start-food validator (population loop per province pool) on the last apply's input.",
    )
    worldbuilder.add_argument(
        "--months",
        type=int,
        default=None,
        help="food-sim only: months to simulate (default [worldbuilder.start.food_sim] months, 96).",
    )
    worldbuilder.add_argument(
        "--migration",
        action="store_true",
        help="food-sim only: move people between pools with the engine's market migration (docs/migration_rulebook.md) instead of the flat starving out-migration.",
    )
    worldbuilder.add_argument(
        "--markets",
        action="store_true",
        help="food-sim only: put pools into the markets the engine picks at the first tick (docs/market_rulebook.md, config/start_markets.csv) instead of the nearest-centre proxy.",
    )
    worldbuilder.add_argument(
        "--save",
        type=Path,
        default=None,
        help="food-check only: export this .eu5 save first (otherwise the existing artifacts/data/savegame export is used).",
    )
    footprint = _add_command(
        subcommands,
        "footprint",
        "Write each building's footprint population capacity (blueprint footprint class x employment) into the mod.",
        _footprint,
    )
    footprint.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the capacity lines into the compiled mod (ppc build does this too); check validates the classes.",
    )
    shutdown = _add_command(
        subcommands,
        "shutdown",
        "Lock buildings without goods output against closing (can_close = no, ai_forbid_shutdown = yes) by footprint class.",
        _shutdown,
    )
    shutdown.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the flags into the compiled mod (ppc build does this too); check lists locked buildings without them.",
    )
    labour = _add_command(
        subcommands,
        "labour",
        "Set each producing production method's manual labor share (blueprint labour class) in the accepted blueprints.",
        _labour,
    )
    labour.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply rewrites the method inputs in blueprints/accepted; check lists untagged methods and methods off their class.",
    )
    labour.add_argument(
        "--verbose",
        action="store_true",
        help="check: also list every method apply would change.",
    )
    legacy = _add_command(
        subcommands,
        "legacy",
        "Carry the older tiers' recipes up each manufacturing line ([legacy_methods.lines]) as lower-throughput legacy methods.",
        _legacy,
    )
    legacy.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the legacy methods into blueprints/accepted (after ppc labour apply, before ppc gate apply); "
        "check lists blueprints apply would change and problems.",
    )
    legacy.add_argument(
        "--verbose",
        action="store_true",
        help="also print every legacy method with its origin, share, output and margin.",
    )
    age_food = _add_command(
        subcommands,
        "age-food",
        "Food relief by age ([age_food]): flat food and method throughput of the farming buildings, decay of the age advances.",
        _age_food,
    )
    age_food.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply rewrites the listed blueprints and the age advances (then run ppc crop-farms, labour, gate); check lists what is off.",
    )
    ship_upkeep = _add_command(
        subcommands,
        "ship-upkeep",
        "Ship upkeep = the value of the goods it consumes: one price add per navy unit type (in_game/common/prices/pp_ship_upkeep.txt).",
        _ship_upkeep,
    )
    ship_upkeep.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the price file (and the new prices' modifier types, icons and names) from vanilla unit types, goods demands and default prices; check reports whether they are current.",
    )
    ship_upkeep.add_argument("--verbose", action="store_true", help="also print every ship with its old and new base upkeep.")
    peasant_demand = _add_command(
        subcommands,
        "peasant-demand",
        "Peasants buy less of every good: one peasants demand multiplier per good (in_game/common/goods/zzz_pp_peasant_demand.txt).",
        _peasant_demand,
    )
    peasant_demand.add_argument("action", choices=("apply", "check"), help="apply writes the file from the goods' demand and [peasant_demand] cut; check reports whether it is current.")
    pop_demand_cmd = _add_command(
        subcommands,
        "pop-demand",
        "Pop goods demand from config/pop_demand.csv, config/pop_demand_regions.csv and [pop_demand] pops_pay: the goods copies, "
        "the pop_demand list numbers and NPop.POP_NEEDS_INCOME_SCALE (part of finalize).",
        _pop_demand,
    )
    pop_demand_cmd.add_argument("action", choices=("apply", "check"), help="apply writes the files; check reports whether they are current and any problem.")
    industries_cmd = _add_command(
        subcommands,
        "industries",
        "Promote Industry from config/industries.csv: the industry types (a same-path copy of vanilla's "
        "in_game/common/industry_types/01_industries.txt) and their names and descriptions (part of finalize).",
        _industries,
    )
    industries_cmd.add_argument("action", choices=("apply", "check", "pin"),
                                help="apply writes the files; check reports whether they are current and any problem; "
                                     "pin records the hashes of the vanilla files the pass replaces (after a game update).")
    art_cmd = _add_command(
        subcommands,
        "art-works",
        "Works of art from config/art_types.toml, config/art_works.csv and config/art_retypes.csv: the work types, the "
        "artist hire and commission rolls, the historic works and the scripted finish of a commission (part of finalize).",
        _art_works,
    )
    art_cmd.add_argument("action", choices=("apply", "check", "pin"),
                         help="apply writes the files; check reports whether they are current and any problem; "
                              "pin records the hashes of the vanilla files the pass copies (after a game update).")
    slider_demand_cmd = _add_command(
        subcommands,
        "slider-demand",
        "Slider demand from config/slider_demand.toml: the goods baskets the court, diplomatic and cultural sliders buy "
        "in the markets of the proximity sources, their shares and names (part of finalize).",
        _slider_demand,
    )
    slider_demand_cmd.add_argument("action", choices=("apply", "check"),
                                   help="apply writes the files; check reports whether they are current and any problem.")
    event_demand_cmd = _add_command(
        subcommands,
        "event-demand",
        "Goods demand from events, limited to a share of what the mod's world makes (config/event_demand.csv, part of finalize).",
        _event_demand,
    )
    event_demand_cmd.add_argument("action", choices=("apply", "check"),
                                  help="apply writes the baskets; check reports whether they are current and any problem.")
    ship_build = _add_command(
        subcommands,
        "ship-build",
        "A ship's build price follows its construction goods: one price add per navy unit type (in_game/common/prices/pp_ship_build.txt).",
        _ship_build,
    )
    ship_build.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the price file (and the new prices' modifier types, icons and names) from vanilla unit types, goods demands and default prices; check reports whether they are current.",
    )
    ship_build.add_argument("--verbose", action="store_true", help="also print every ship with its old and new build price.")
    start_tech = _add_command(
        subcommands,
        "start-tech",
        "Starting technology ladder: first-age advance levels, each country's group and the start buildings it keeps (config/starting_technology.toml).",
        _start_tech,
    )
    start_tech.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the advance file, the setup level file, the start building table and the reports; check reports whether they are current.",
    )
    start_tech.add_argument("--verbose", action="store_true", help="also list the floors and the setup things that need a ladder advance.")
    literacy = _add_command(
        subcommands,
        "literacy",
        "Country-wide literacy sources: cut the generic max literacy and literacy speed (config/literacy_sources.toml).",
        _literacy,
    )
    literacy.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the replace files (<folder>/zz_pp_literacy_sources.txt) and the reports; check reports whether they are current.",
    )
    literacy.add_argument("--verbose", action="store_true", help="also print every changed value.")
    institution_trees = _add_command(
        subcommands,
        "institution-trees",
        "No economy in the institution-free advance trees: from the second age on every advance that improves the economy "
        "hangs under an institution (config/institution_trees.toml).",
        _institution_trees,
    )
    institution_trees.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes in_game/common/advances/zzz_pp_institution_trees.txt; check reports whether it is current.",
    )
    institution_trees.add_argument("--verbose", action="store_true", help="also list every moved and re-attached advance.")
    disasters = _add_command(
        subcommands,
        "disasters",
        "Long general disasters: growing pain from 25 years, the end with less stability from 50: same-path copies of "
        "vanilla's disasters (in_game/common/disasters, disaster_growing_pain.py).",
        _disasters,
    )
    disasters.add_argument(
        "action",
        choices=("apply", "check", "pin"),
        help="apply writes the copies, relief triggers, step modifiers and their text; check reports whether they are "
        "current and vanilla matches the pins; pin records the vanilla files read (tests/disaster_vanilla_pins.csv).",
    )
    disasters.add_argument("--verbose", action="store_true", help="also print every disaster's class and reason.")
    lia = _add_command(
        subcommands,
        "little-ice-age",
        "Little Ice Age by region and good: a same-path copy of vanilla's situation that gives each location its zone's "
        "output modifier (config/little_ice_age.toml, little_ice_age.py).",
        _little_ice_age,
    )
    lia.add_argument(
        "action",
        choices=("apply", "check", "pin"),
        help="apply writes the situation copy, the zone modifiers, trigger and text; check reports whether they are "
        "current and vanilla matches the pin; pin records vanilla's file (tests/little_ice_age_vanilla_pins.csv).",
    )
    lia.add_argument("--verbose", action="store_true", help="also print every zone's lines.")
    advance_cost = _add_command(
        subcommands,
        "advance-cost",
        "Research cost of every advance as global variables, for the advance tree's research-time chip (in_game/common/on_action/pp_advance_research_cost.txt).",
        _advance_cost,
    )
    advance_cost.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the on_action file from the advances and the research cost defines; check reports whether it is current.",
    )
    stockpile = _add_command(
        subcommands,
        "stockpile",
        "Stockpile prices: the goods' raised default prices and pop demand factors from [stockpile_prices] (in_game/common/goods/zz_pp_goods_stockpile_prices.txt).",
        _stockpile,
    )
    _add_command(
        subcommands,
        "tier-lines",
        "Upgrade lines bound to a raw material: the price and depth of each tier from [tier_lines].",
        _tier_lines,
    )
    level_scaling_command = _add_command(
        subcommands,
        "level-scaling",
        "Per-level effect of each producer on its own good (local_<good>_output_modifier per staffed level) from config/level_scaling.toml.",
        _level_scaling,
    )
    level_scaling_command.add_argument("action", choices=("apply", "check"), help="apply writes the lines; check reports what is off.")
    great_sites_command = _add_command(
        subcommands,
        "great-sites",
        "Great Sites: the named sites of config/great_sites.csv (modifiers, markers, texts, map mode) and their goods' buildings (gates, level caps).",
        _great_sites,
    )
    great_sites_command.add_argument("action", choices=("apply", "check"), help="apply writes the files; check reports what is off.")
    trade_missions_command = _add_command(
        subcommands,
        "trade-missions",
        "Trade Missions: the coasts and sea legs of config/trade_missions.toml as script (triggers, effects, values, arrival event, texts).",
        _trade_missions,
    )
    trade_missions_command.add_argument("action", choices=("apply", "check"), help="apply writes the files; check reports what is off.")
    stockpile.add_argument("action", choices=("apply", "check"), help="apply writes the goods file; check reports it off.")
    blockade = _add_command(
        subcommands,
        "blockade",
        "Blockade capacity x its category's [blockade_capacity] factor for every ship that is not a levy ship, and the galleys' age label (in_game/common/unit_types/pp_blockade_capacity.txt).",
        _blockade,
    )
    blockade.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply writes the unit type injects from vanilla unit types; check reports whether they are current.",
    )
    blockade.add_argument("--verbose", action="store_true", help="also print every ship with its old and new blockade capacity.")
    gate = _add_command(
        subcommands,
        "gate",
        "Order each production building so its flagged gate_method decides the AI profit-margin check (slot last, method last).",
        _gate,
    )
    gate.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply flags unflagged production blueprints and rewrites their slot and method order; check lists what apply would change.",
    )
    gate.add_argument(
        "--verbose",
        action="store_true",
        help="also list every building with its gate method and base-price margin.",
    )
    start_stock = _add_command(
        subcommands,
        "start-stock",
        "Fill every market once at game start with roughly the stock it settles at (start_market_stock.csv).",
        _start_stock,
    )
    start_stock.add_argument(
        "action",
        choices=("apply", "check", "calibrate", "presence", "balance", "settled"),
        help="apply writes the on_action (the finalize pass does this at every build); check says whether it is current and, "
        "with --save, how far a day-0 save's targets sit from the settled prices; calibrate rewrites the table; presence rewrites "
        "start_market_goods.csv (the goods each market produces) from saves of a new game, day 0 and about a month in.",
    )
    start_stock.add_argument(
        "--save", type=Path, action="append", default=[],
        help="A .eu5 save, or a folder of its engine tables: one day-0 save for check and calibrate, one or more for presence.",
    )
    start_stock.add_argument("--runs", nargs="*", default=[], help="calibrate: dataset runs for the settled prices (default: the newest five full runs).")
    start_stock.add_argument("--year", type=int, default=1362, help="calibrate: the year stocks count as settled.")
    logistics = _add_command(
        subcommands,
        "logistics",
        "Set each logistics building's methods, output, market access and gates from its blueprint logistics class.",
        _logistics,
    )
    logistics.add_argument(
        "action",
        choices=("apply", "check"),
        help="apply rewrites the logistics blueprints in blueprints/accepted (after ppc labour apply, before ppc gate "
        "apply); check lists blueprints apply would change, problems and the zone sizes.",
    )
    logistics.add_argument(
        "--verbose",
        action="store_true",
        help="also print every logistics method with its input cost, output and profit per level.",
    )
    clean_game_rule_presets = _add_command(
        subcommands,
        "clean-game-rule-presets",
        "Remove this mod's custom game-rule settings from local EU5 saved presets.",
        _clean_game_rule_presets,
    )
    clean_game_rule_presets.add_argument(
        "--user-data-root",
        type=Path,
        default=None,
        help="EU5 user data root. Defaults to the local Documents/Paradox Interactive/Europa Universalis V folder.",
    )
    clean_game_rule_presets.add_argument(
        "--preset",
        type=Path,
        default=None,
        help="Explicit presets.txt path. Overrides --user-data-root.",
    )
    _add_command(
        subcommands,
        "inspect",
        "Inspect the configured constructor project.",
        _orchestrator("inspect"),
    )
    crop_farms = _add_command(
        subcommands,
        "crop-farms",
        "Check or regenerate the crop farm blueprints and gate triggers from config/crop_farms.toml.",
        _crop_farms,
    )
    crop_farms_mode = crop_farms.add_mutually_exclusive_group()
    crop_farms_mode.add_argument(
        "--check",
        action="store_true",
        help="Fail if the crop farm blueprints, triggers or manifest entries are stale. This is the default.",
    )
    crop_farms_mode.add_argument(
        "--write",
        action="store_true",
        help="Regenerate the 32 crop farm blueprints and the gate triggers; delete the retired farm blueprints.",
    )
    _add_command(
        subcommands,
        "test",
        "Run pytest. Extra args are passed to pytest.",
        _test,
    )
    _add_command(
        subcommands,
        "analyze",
        "Export static parser tables and refresh the goods-flow docs example.",
        _analyze,
    )
    update_audit = _add_command(
        subcommands,
        "update-audit",
        "Audit Prosper or Perish vanilla data dependencies across two EU5 refs.",
        _update_audit,
    )
    update_audit.add_argument(
        "--old-ref",
        required=True,
        help="Older vanilla EU5 Git ref, for example eu5-1.1.10.",
    )
    update_audit.add_argument(
        "--new-ref",
        required=True,
        help="Newer vanilla EU5 Git ref, for example eu5-1.2.3.",
    )
    update_audit.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    update_audit.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Report output directory. Defaults to reports/eu5_update_audit/<old>..<new>.",
    )
    vanilla_pins = _add_command(
        subcommands,
        "vanilla-pins",
        "Pin each vanilla block the mod replaces whole to the vanilla text last reviewed.",
        _vanilla_pins,
    )
    vanilla_pins.add_argument(
        "action",
        choices=("check", "record"),
        help="check lists replaced blocks whose vanilla text changed; record writes today's text as reviewed, after porting.",
    )
    vanilla_pins.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    output_modifiers = _add_command(
        subcommands,
        "output-modifiers",
        "Print cumulative global output modifiers by good and age.",
        _output_modifiers,
    )
    output_modifiers.add_argument(
        "--include-specific",
        action="store_true",
        help="Include output modifiers from advancements with potential-specific gates.",
    )
    output_modifiers.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    output_modifiers.add_argument(
        "--profile",
        default=CONSTRUCTOR_PROFILE,
        help="Parser profile from the load-order TOML. Defaults to constructor.",
    )
    province_food_sales_check = _add_command(
        subcommands,
        "province-food-sales-check",
        "Check parsed Surplus Sales (the Grange's store leg) modifier edge conditions (legacy targets).",
        _province_food_sales_check,
    )
    province_food_sales_check.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    province_food_sales_check.add_argument(
        "--profile",
        default=CONSTRUCTOR_PROFILE,
        help="Parser profile from the load-order TOML. Defaults to constructor.",
    )
    province_food_sales_check.add_argument(
        "--tolerance",
        type=float,
        default=PROVINCE_FOOD_SALES_TOLERANCE,
        help=f"Allowed absolute difference for checks. Defaults to {PROVINCE_FOOD_SALES_TOLERANCE:g}.",
    )
    production_throughput = _add_command(
        subcommands,
        "production-throughput",
        "Print best building production throughput by good and age.",
        _production_throughput,
    )
    production_throughput.add_argument(
        "--include-specific",
        action="store_true",
        help="Include production methods with potential-specific gates.",
    )
    production_throughput.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    production_throughput.add_argument(
        "--profile",
        default=CONSTRUCTOR_PROFILE,
        help="Parser profile from the load-order TOML. Defaults to constructor.",
    )
    production_profit = _add_command(
        subcommands,
        "production-profit",
        "Report and optionally convert vanilla output-producing building blueprint stubs.",
        _production_profit,
    )
    production_profit.add_argument(
        "--include-specific",
        action="store_true",
        help="Include production methods with potential-specific gates in the profit report.",
    )
    production_profit.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    production_profit.add_argument(
        "--profile",
        default=CONSTRUCTOR_PROFILE,
        help="Parser profile from the load-order TOML. Defaults to constructor.",
    )
    production_profit.add_argument(
        "--vanilla-profile",
        default="vanilla",
        help="Parser profile used to identify vanilla production buildings. Defaults to vanilla.",
    )
    production_profit.add_argument(
        "--write-blueprints",
        action="store_true",
        help="Convert cost-only vanilla production stubs into full REPLACE blueprints.",
    )
    production_profit.add_argument(
        "--import-missing",
        action="store_true",
        help="Create faithful REPLACE/CREATE blueprints for production buildings missing from the manifest.",
    )
    production_profit.add_argument(
        "--dry-run",
        action="store_true",
        help="With --write-blueprints or --import-missing, report changes without writing files.",
    )
    _add_command(
        subcommands,
        "savegame",
        "Export latest savegame facts and the savegame explorer.",
        _savegame,
    )
    _add_command(
        subcommands,
        "europedia",
        "Export the custom Prosper or Perish Europedia into the docs examples.",
        _europedia,
    )
    report = _add_command(
        subcommands,
        "report",
        "Build the shareable run report (map videos, progression charts, one page) from graphs/dataset.",
        _report,
    )
    report.add_argument("--playthrough", default=None, help="Playthrough id (default: the newest one in the dataset).")
    report.add_argument("--dataset", type=Path, default=Path("graphs/dataset"), help="Multi-save dataset directory.")
    report.add_argument("--out", type=Path, default=Path("graphs/report"), help="Report root; the run goes to <out>/<playthrough>.")
    report.add_argument("--width", type=int, default=1920, help="Video and map width in pixels (default 1920).")
    report.add_argument("--fps", type=int, default=6, help="Saves shown per second in the map videos (default 6).")
    report.add_argument("--no-build", action="store_true", help="Reuse the report already in --out instead of building it.")
    report.add_argument(
        "--publish", action="store_true",
        help="Stage the report on a GitHub Pages site and show the plan: the latest-run site (this run only, quick), "
        "or with --pin / --unpin / --keep the preview site that keeps the release examples.",
    )
    report.add_argument("--yes", action="store_true", help="With --publish: push the staged site (the run becomes public).")
    report.add_argument("--create-site", action="store_true", help="Create the public site repository and enable GitHub Pages.")
    report.add_argument(
        "--site-repo", default=None,
        help="owner/name of the site repository (default [report] latest_site_repo, or site_repo for the preview site).",
    )
    report.add_argument(
        "--keep", type=int, default=None,
        help="Preview site: unpinned runs kept, newest first (default [report] keep, 0); pinned runs always stay.",
    )
    pinning = report.add_mutually_exclusive_group()
    pinning.add_argument(
        "--pin", default=None, metavar="LABEL",
        help="With --publish: put this run on the preview site, pinned under LABEL (e.g. 0.10); it stays online as an example game.",
    )
    pinning.add_argument("--unpin", action="store_true", help="With --publish: remove this run's pin on the preview site.")
    plan_report = _add_command(
        subcommands,
        "plan-report",
        "Report on a Construction Plan test run (saves, the plan's test log in debug.log, error.log): what it built, "
        "against a baseline run; profile rule states; food stores and market access; stalled constructions; plan errors.",
        _plan_report,
    )
    plan_report.add_argument(
        "--save", action="append", default=[],
        help="A save of the run: a name in the save folder or a path; repeat (sorted by game date).",
    )
    plan_report.add_argument("--glob", default=None, help="Add the run's saves by a file pattern in the save folder, e.g. 'pp_plan_c*'.")
    plan_report.add_argument(
        "--baseline", action="append", default=[],
        help="A save of the control run without the plan, same start; repeat.",
    )
    plan_report.add_argument("--country", default=None, help="Country tag (default: the one owning most locations in the first save).")
    plan_report.add_argument("--debug-log", type=Path, default=None, help="Log with the plan's PPCPLAN lines (default: the game's logs/debug.log).")
    plan_report.add_argument(
        "--error-log", type=Path, action="append", default=None,
        help="error.log to scan for plan lines (default: the game's logs/error.log); repeat for rotated logs.",
    )
    plan_report.add_argument("--out", type=Path, default=None, help="Output folder (default artifacts/plan_test/<today>/report).")
    plan_run_report = _add_command(
        subcommands,
        "plan-run-report",
        "Compare an unattended Construction Plan run with a control run for one country (yearly saves of both): "
        "buildings by kind, closed and under-staffed levels, treasury, income, tax base, population, stored food, "
        "market access, the plan's constructions, purses and savings, the markets it built for, stops, a verdict.",
        _plan_run_report,
    )
    for side, what in (("plan", "the plan run"), ("control", "the control run (the normal AI builds)")):
        plan_run_report.add_argument(
            f"--{side}", action="append", default=[],
            help=f"A save of {what}: a name in the save folder or a path; repeat.",
        )
        plan_run_report.add_argument(f"--{side}-glob", default=None, help=f"Saves of {what} by a file pattern in the save folder.")
        plan_run_report.add_argument(
            f"--{side}-dir", type=Path, default=None,
            help=f"A folder with the saves of {what} (pp_run_loop.ps1 writes pp_testing/runs/<label>): every *.eu5 in it.",
        )
    plan_run_report.add_argument("--country", default=None, help="Country tag in the plan run's first save (default: the country that runs the plan).")
    plan_run_report.add_argument(
        "--debug-log", type=Path, default=None,
        help="The plan run's debug.log (default: logs/debug.log in --plan-dir, else the game's logs/debug.log).",
    )
    plan_run_report.add_argument(
        "--error-log", type=Path, action="append", default=None,
        help="The plan run's error.log (default: logs/error*.log in --plan-dir, else the game's logs/error.log); repeat.",
    )
    plan_run_report.add_argument("--run-log", type=Path, default=None, help="pp_run_loop.ps1's run.log of the plan run (default: run.log in --plan-dir).")
    plan_run_report.add_argument("--out", type=Path, default=None, help="Output folder (default artifacts/plan_test/<today>/run_report).")
    publish_wip = _add_command(
        subcommands,
        "publish-wip",
        "Publish a work-in-progress copy of docs/ to the preview site (main and its released docs stay untouched).",
        _publish_wip,
    )
    publish_wip.add_argument("--yes", action="store_true", help="Push the staged site (the WIP docs become public).")
    publish_wip.add_argument("--create-site", action="store_true", help="Create the public preview repository first.")
    publish_wip.add_argument("--site-repo", default=None, help="owner/name of the preview site repository (default [report] site_repo).")
    savegame_purge = _add_command(
        subcommands,
        "savegame-purge",
        "Delete generated savegame analysis artifacts and notebook datasets.",
        _savegame_purge,
    )
    savegame_purge.add_argument(
        "--dry-run",
        action="store_true",
        help="Print generated savegame paths that would be deleted without deleting them.",
    )
    _add_command(
        subcommands,
        "publish-docs",
        "Copy generated graph outputs into docs/examples.",
        _publish_docs,
    ).add_argument(
        "examples",
        nargs="*",
        help="Optional graph HTML files to publish. Defaults to all examples.",
    )
    _add_command(
        subcommands,
        "build",
        "Build accepted blueprints into the constructor mod copy with --overwrite.",
        _build,
    )
    sync = _add_command(
        subcommands,
        "sync",
        "RISKY: incrementally build and mirror the constructor mod into the live Paradox mod folder.",
        _sync,
    )
    sync.add_argument(
        "--yes",
        action="store_true",
        help="Required confirmation for live mod folder mirroring.",
    )
    sync.add_argument(
        "--force-build",
        action="store_true",
        help="Run smart sync generator stages even when their fingerprints are unchanged.",
    )
    sync.add_argument(
        "--force-deploy",
        action="store_true",
        help="Copy all built mod files to the live target even when they look unchanged.",
    )
    sync.add_argument(
        "--full-build",
        action="store_true",
        help="Use the previous full eu5-orchestrator build workflow before deploy.",
    )
    sync.add_argument(
        "--while-running",
        action="store_true",
        help="Deploy even while EU5 is running (its debug-mode filewatcher then hot-reloads the mod). Only interface, "
        "text and graphics files: changed game data (building types, common/, events ...) is refused, a hot reload "
        "of it corrupted a running game and its saves (2026-10-18).",
    )
    sync.add_argument(
        "--reload-game-data",
        action="store_true",
        help="With --while-running: deploy changed game data into the running game anyway (it and its next saves "
        "may break).",
    )
    vanilla_mirror = _add_command(
        subcommands,
        "vanilla-mirror",
        "Copy the game's data files to the local disk and point the load order at the copy "
        "(re-run after a game update).",
        _vanilla_mirror,
    )
    vanilla_mirror.add_argument(
        "--target",
        type=Path,
        default=None,
        help="Directory for the copy. Defaults to ~/.cache/eu5-vanilla.",
    )

    blueprint = subcommands.add_parser(
        "blueprint",
        help="Run blueprint list, parity, evaluate, ratios, tag, good, or build workflows.",
        description="Blueprint workflow commands. Extra args are passed to eu5-orchestrator.",
    )
    blueprint_subcommands = blueprint.add_subparsers(dest="blueprint_command", required=True)
    _add_command(blueprint_subcommands, "list", "List accepted blueprints.", _blueprint("list"))
    _add_command(
        blueprint_subcommands,
        "parity",
        "Check blueprint output parity against generated mod files.",
        _blueprint("parity"),
    )
    _add_command(
        blueprint_subcommands,
        "evaluate",
        "Evaluate accepted blueprint economics and balance rules.",
        _blueprint("evaluate"),
    )
    ratios = _add_command(
        blueprint_subcommands,
        "ratios",
        "Show a combined modifier ratio table for accepted blueprints.",
        _blueprint_ratios,
    )
    ratios.add_argument(
        "tag",
        nargs="?",
        help="Optional building key, blueprint tag, custom tag, or filename stem.",
    )
    tag = _add_command(
        blueprint_subcommands,
        "tag",
        "Evaluate accepted blueprints matching a tag.",
        _blueprint_tag,
    )
    tag.add_argument(
        "tag",
        help="Building key, blueprint tag, custom tag, or filename stem, for example farming_capacity.",
    )
    good = _add_command(
        blueprint_subcommands,
        "good",
        "Compare production methods that produce one trade good.",
        _blueprint_good,
    )
    good.add_argument("good", help="Trade good id, for example coal or victuals.")
    _add_command(
        blueprint_subcommands,
        "build",
        "Build accepted blueprints into the constructor mod copy with --overwrite.",
        _build,
    )

    savegame_notebooks = subcommands.add_parser(
        "savegame-notebooks",
        help="Build RAM-efficient parquet data for savegame notebooks.",
        description="Savegame notebook commands using the constructor profile and load order.",
    )
    savegame_notebooks_subcommands = savegame_notebooks.add_subparsers(
        dest="savegame_notebooks_command",
        required=True,
    )
    savegame_notebooks_build = _add_savegame_notebooks_command(
        savegame_notebooks_subcommands,
        "build",
        "Ingest savegames, then write notebook-ready parquet data.",
        _savegame_notebooks_build,
    )
    savegame_notebooks_build.add_argument(
        "--save-dir",
        type=Path,
        default=None,
        help="Directory containing .eu5 saves. Defaults to auto-detecting the EU5 documents save folder.",
    )
    savegame_notebooks_build.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Saves the Rust savegame engine parses at once. Defaults to the parser's 12 (EU5SAVE_JOBS).",
    )
    savegame_notebooks_build.add_argument(
        "--no-ingest",
        action="store_true",
        help="Only rebuild notebook parquet from an existing graphs/dataset.",
    )
    savegame_notebooks_build.add_argument(
        "--force",
        action="store_true",
        help="Rebuild notebook parquet even when existing output metadata is current.",
    )
    savegame_notebooks_build.add_argument(
        "--no-report",
        action="store_true",
        help="Skip the run report (map videos, charts, page) for the newest playthrough.",
    )
    return parser


def _add_command(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
    name: str,
    help_text: str,
    handler,
) -> argparse.ArgumentParser:
    command = subcommands.add_parser(
        name,
        help=help_text,
        description=f"{help_text} Use '--' before extra tool arguments when needed.",
    )
    command.set_defaults(handler=handler)
    return command


def _resolve_repo(repo: Path | None) -> Path:
    if repo is not None:
        resolved = repo.expanduser().resolve()
        _require_project_root(resolved)
        return resolved

    current = Path.cwd().resolve()
    for candidate in (current, *current.parents):
        if (candidate / ROOT_MARKER).is_file():
            return candidate

    raise SystemExit(
        f"Could not find {ROOT_MARKER}. Run from the repo or pass --repo /path/to/repo."
    )


def _require_project_root(repo: Path) -> None:
    if not (repo / ROOT_MARKER).is_file():
        raise SystemExit(f"{repo} does not look like this constructor repo; missing {ROOT_MARKER}.")


class _StageClock:
    """Wall time of each stage of `ppc build` / `ppc sync`, printed as one line at the end (2026-10-04, Jan: a sync
    took minutes and nobody saw where)."""

    def __init__(self, command: str) -> None:
        self.command = command
        self.start = time.perf_counter()
        self.stages: list[tuple[str, float]] = []

    def run(self, label: str, func, *args, **kwargs):
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            self.stages.append((label, time.perf_counter() - start))

    def report(self) -> None:
        total = time.perf_counter() - self.start
        parts = ", ".join(f"{label} {seconds:.1f}" for label, seconds in self.stages if seconds >= 0.05)
        print(f"{self.command} took {total:.1f} s ({parts}).", flush=True)


def _run(command: Sequence[str | os.PathLike[str]], repo: Path) -> int:
    printable = " ".join(str(part) for part in command)
    print(f"$ {printable}", flush=True)
    completed = subprocess.run([str(part) for part in command], cwd=repo, check=False)
    return completed.returncode


def _run_collecting_output(
    command: Sequence[str | os.PathLike[str]],
    repo: Path,
    *,
    env: Mapping[str, str] | None = None,
) -> tuple[int, str]:
    printable = " ".join(str(part) for part in command)
    print(f"$ {printable}", flush=True)
    process = subprocess.Popen(
        [str(part) for part in command],
        cwd=repo,
        env=dict(env) if env is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    output: list[str] = []
    if process.stdout is not None:
        for line in process.stdout:
            output.append(line)
            print(line, end="", flush=True)
    return process.wait(), "".join(output)


def _orchestrator(action: str):
    def handler(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
        return _run(["eu5-orchestrator", action, "--project", project, *extra], repo)

    return handler


def _blueprint(action: str):
    def handler(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
        command = ["eu5-orchestrator", "blueprint", action, "--project", project, *extra]
        result = _render_and_record(command, repo, project) if action == "build" else _run(command, repo)
        if result == 0 and action == "build":
            _finalize_constructor_mod(repo, project)
        return result

    return handler


def _blueprint_good(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    return _run(
        ["eu5-orchestrator", "blueprint", "good", "--project", project, "--good", args.good, *extra],
        repo,
    )


def _blueprint_ratios(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    return _run_blueprint_ratios(args.tag, extra, repo, project)


def _blueprint_tag(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    return _run(
        [
            "eu5-orchestrator",
            "blueprint",
            "evaluate",
            "--project",
            project,
            "--building",
            args.tag,
            *extra,
        ],
        repo,
    )


def _run_blueprint_ratios(
    tag: str | None, extra: Sequence[str], repo: Path, project: Path
) -> int:
    command: list[str | os.PathLike[str]] = [
        "eu5-orchestrator",
        "blueprint",
        "ratios",
        "--project",
        project,
    ]
    if tag is not None:
        command.append(tag)
    command.extend(extra)
    return _run(command, repo)


def _setup(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("setup does not accept extra arguments.")

    sync_code = _run(["uv", "sync", "--dev"], repo)
    if sync_code != 0:
        return sync_code
    return _run(["eu5-orchestrator", "inspect", "--project", project], repo)


def _finalize(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("finalize does not accept extra arguments.")

    _finalize_constructor_mod(repo, project)
    return 0


def _clean_game_rule_presets(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("clean-game-rule-presets does not accept extra arguments.")

    mod_root = _project_mod_root(repo, project)
    setting_keys = _mod_game_rule_setting_keys(mod_root) | OBSOLETE_MOD_GAME_RULE_SETTING_KEYS
    if not setting_keys:
        print("mod_game_rule_settings=0", flush=True)
        return 0

    preset = args.preset
    if preset is None:
        user_data_root = args.user_data_root or _default_eu5_user_data_root()
        preset = user_data_root / GAME_RULE_PRESET_RELATIVE_PATH
    if not preset.is_file():
        print(f"missing={preset}", flush=True)
        return 0

    removed = _remove_game_rule_settings_from_preset(preset, setting_keys)
    print(f"preset={preset}", flush=True)
    print(f"removed_game_rule_settings={removed}", flush=True)
    return 0


def _test(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    # Parallel workers come from [tool.pytest.ini_options] addopts; pass -n0 for a serial run.
    return _run([sys.executable, "-m", "pytest", *extra], repo)


def _vanilla_mirror(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("vanilla-mirror does not accept extra arguments.")
    from prosper_or_perish_constructor import vanilla_mirror

    result = vanilla_mirror.mirror(repo / CONSTRUCTOR_LOAD_ORDER, args.target or vanilla_mirror.DEFAULT_TARGET)
    print(
        f"Game data copied from {result['source']} (build {result['buildid']}) to {result['target']}; "
        f"{result['override']} now points vanilla_root at the copy.",
        flush=True,
    )
    return 0


def _crop_farms(
    args: argparse.Namespace,
    extra: Sequence[str],
    repo: Path,
    project: Path,
) -> int:
    if extra:
        raise SystemExit("crop-farms does not accept extra arguments.")

    from prosper_or_perish_constructor import crop_farms

    if args.write:
        changed = crop_farms.write(repo, project)
        for path in changed:
            print(f"crop_farms: wrote {path}", flush=True)
        print("crop_farms=updated" if changed else "crop_farms=unchanged", flush=True)
        return 0

    problems = crop_farms.check(repo, project)
    if not problems:
        print("crop_farms=ok", flush=True)
        return 0
    print("crop_farms=stale", flush=True)
    for problem in problems:
        print(problem, flush=True)
    print("Run: uv run ppc crop-farms --write", flush=True)
    return 1



def _worldbuilder_apply_on_build(project: Path) -> bool:
    with project.open("rb") as handle:
        config = tomllib.load(handle)
    section = config.get("worldbuilder")
    return bool(isinstance(section, dict) and section.get("apply_on_build", True))


def _refresh_start_building_table(repo: Path, project: Path) -> None:
    """The start stage reads which buildings a ladder group may start with from a table, not from the advance files
    (an advance edit does not rerun the start setup); bring it up to date before the stage looks."""
    from prosper_or_perish_constructor import start_technology

    if (repo / start_technology.CONFIG).is_file() and start_technology.refresh_building_table(repo, project):
        print(f"Starting technology: {start_technology.BUILDINGS_CSV} rewritten from the advances.", flush=True)
    # Zero RGO Output experiment: the RGO buildings' candidate table, from the buildings, methods and advances
    from prosper_or_perish_constructor import rgo_building_candidates

    if rgo_building_candidates.refresh_candidates(repo, project):
        print(f"RGO buildings: {rgo_building_candidates.CANDIDATES_CSV} rewritten.", flush=True)


def _worldbuilder_apply(repo: Path, project: Path) -> dict[str, object]:
    from prosper_or_perish_constructor.worldbuilder.stage import apply

    _refresh_start_building_table(repo, project)
    report = apply(repo, project, _project_mod_root(repo, project))
    print(
        "World Builder stage applied: "
        f"{report.get('class_injects')} class injects, "
        f"{(report.get('static_modifiers') or {}).get('static_modifiers')} static modifiers, "
        f"{(report.get('setup') or {}).get('rows')} starting building rows, "
        f"development for {(report.get('development') or {}).get('locations')} locations.",
        flush=True,
    )
    return report


def _worldbuilder(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("worldbuilder does not accept extra arguments.")
    from prosper_or_perish_constructor.worldbuilder import stage

    if args.action == "apply":
        report = _worldbuilder_apply(repo, project)
        print(json.dumps({k: v for k, v in report.items() if k != "blueprints_patched"}, indent=2, default=str))
        return 0
    if args.action == "export-development":
        print(json.dumps(stage.export_development(repo, project), indent=2))
        return 0
    if args.action == "development-check":
        from prosper_or_perish_constructor.worldbuilder import development

        print(json.dumps(development.check(repo, project), indent=2, default=str))
        return 0
    if args.action == "check":
        print(json.dumps(stage.check(repo, project, _project_mod_root(repo, project)), indent=2))
        return 0
    if args.action == "food-check":
        if args.save is not None:
            result = _run(["eu5-orchestrator", "savegame", "--project", project, "--save", args.save], repo)
            if result != 0:
                return result
        from prosper_or_perish_constructor.worldbuilder import food_check

        print(json.dumps(food_check.run(repo, project, _project_mod_root(repo, project)), indent=2, default=str))
        return 0
    if args.action == "start-investment":
        from prosper_or_perish_constructor.worldbuilder import start_investment
        from prosper_or_perish_constructor.worldbuilder.contract import load_config, load_contract

        summary = start_investment.write(
            repo=repo, project=project, mod_root=_project_mod_root(repo, project),
            vanilla_root=stage.vanilla_root(repo, project), contract=load_contract(load_config(repo, project).handover),
        )
        print(json.dumps({k: v for k, v in summary.items() if k != "lines"}, indent=2))
        for line in summary["lines"]:
            print(line)
        return 0
    if args.action == "food-sim":
        from prosper_or_perish_constructor.worldbuilder import food_sim
        from prosper_or_perish_constructor.worldbuilder.contract import load_config

        raw = dict((load_config(repo, project).raw.get("start") or {}).get("food_sim") or {})
        if args.migration:
            raw["migration"] = True
        if args.markets:
            raw["market_assignment"] = True
        summary = food_sim.run_file(repo, raw, args.months)
        print(json.dumps(summary, indent=2))
        print(f"per pool: {food_sim.OUTPUT_RELATIVE_PATH / 'pools.csv'}")
        return 0
    raise SystemExit(f"unknown worldbuilder action {args.action!r}")


def _footprint(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("footprint does not accept extra arguments.")
    from prosper_or_perish_constructor import building_footprint
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    if args.action == "check":
        errors = building_footprint.validate(repo, building_footprint.load_config(project), vanilla_root(repo, project))
        for error in errors:
            print(error)
        print("building footprint: " + (f"{len(errors)} problems" if errors else "every building has a footprint class"))
        return 1 if errors else 0
    _apply_building_footprint(repo, project, _project_mod_root(repo, project))
    return 0


def _shutdown(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("shutdown does not accept extra arguments.")
    from prosper_or_perish_constructor import building_shutdown
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    if args.action == "check":
        problems = building_shutdown.check(repo, _project_mod_root(repo, project), project, vanilla_root(repo, project))
        for problem in problems:
            print(problem)
        print(f"building shutdown: {len(problems)} problems")
        return 1 if problems else 0
    _apply_building_shutdown(repo, project, _project_mod_root(repo, project))
    return 0


def _labour(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("labour does not accept extra arguments.")
    from prosper_or_perish_constructor import production_labour

    result = production_labour.apply(repo, project, write=args.action == "apply")
    for problem in result.problems:
        print(problem)
    if args.action == "check":
        if args.verbose:
            for plan in result.changed:
                print(f"{plan.method.blueprint.name}: {plan.method.name} ({plan.labour_class}) -> {plan.amounts}")
        print(
            f"production labour: {len(result.plans)} methods, {len(result.changed)} off their class, "
            f"{len(result.problems)} problems"
        )
        return 1 if result.problems or result.changed else 0
    if result.problems:
        print(f"production labour: {len(result.problems)} problems, nothing written")
        return 1
    print(
        f"production labour: {len(result.changed)} methods rewritten in {result.files_changed} blueprints; "
        f"report {production_labour.REPORT_RELATIVE_PATH}."
    )
    return 0


def _age_food(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("age-food does not accept extra arguments.")
    from prosper_or_perish_constructor import age_food

    changes = age_food.apply(repo, project, write=args.action == "apply")
    for change in changes:
        print(f"{change.building}: {'; '.join(change.what)}")
    verb = "rewritten" if args.action == "apply" else "off"
    print(f"age food: {len(changes)} files {verb}.")
    return 0 if args.action == "apply" or not changes else 1


def _ship_upkeep(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("ship-upkeep does not accept extra arguments.")
    from prosper_or_perish_constructor import ship_upkeep

    ships, changed = ship_upkeep.apply(repo, project, write=args.action == "apply")
    if args.verbose:
        for ship in sorted(ships, key=lambda s: (s.category, s.age_index, s.unit)):
            print(f"{ship.unit:40s} {ship.category:16s} age {ship.age_index + 1}: {ship.old_base:7.2f} -> {ship.new_base:6.2f}")
    state = ("written" if changed else "unchanged") if args.action == "apply" else ("OFF (run ppc ship-upkeep apply)" if changed else "current")
    print(f"ship upkeep: {len(ships)} navy unit types, {ship_upkeep.OUTPUT} (+ modifier types, icons, names) {state}.")
    return 0 if args.action == "apply" or not changed else 1


def _peasant_demand(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("peasant-demand does not accept extra arguments.")
    from prosper_or_perish_constructor import peasant_demand

    goods, changed = peasant_demand.apply(repo, project, write=args.action == "apply")
    state = ("written" if changed else "unchanged") if args.action == "apply" else ("OFF (run ppc peasant-demand apply)" if changed else "current")
    print(f"peasant demand: {len(goods)} goods cut by {peasant_demand.load_cut(project):.0%}, {peasant_demand.OUTPUT} {state}.")
    return 0 if args.action == "apply" or not changed else 1


def _pop_demand(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("pop-demand does not accept extra arguments.")
    from prosper_or_perish_constructor import pop_demand
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = pop_demand.apply(repo, project, _project_mod_root(repo, project), vanilla_root(repo, project),
                              write=args.action == "apply")
    print(pop_demand.summary(result, args.action))
    for path in result.files_changed:
        print(f"  {path}")
    off = args.action == "check" and bool(result.files_changed)
    return 1 if result.problems or off else 0


def _industries(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("industries does not accept extra arguments.")
    from prosper_or_perish_constructor import industries
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    if args.action == "pin":
        pins = industries.write_pins(repo, vanilla_root(repo, project))
        print(f"industries: {len(pins)} vanilla files pinned in {industries.PINS_PATH}.")
        return 0
    result = industries.apply(repo, _project_mod_root(repo, project), vanilla_root(repo, project),
                              write=args.action == "apply")
    print(industries.summary(result, args.action))
    for path in result.files_changed:
        print(f"  {path}")
    off = args.action == "check" and bool(result.files_changed)
    return 1 if result.problems or off else 0


def _art_works(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("art-works does not accept extra arguments.")
    from prosper_or_perish_constructor import art_works
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    if args.action == "pin":
        pins = art_works.write_pins(repo, vanilla_root(repo, project))
        print(f"art works: {len(pins)} vanilla files pinned in {art_works.PINS_PATH}.")
        return 0
    result = art_works.apply(repo, _project_mod_root(repo, project), vanilla_root(repo, project),
                             write=args.action == "apply")
    print(art_works.summary(result, args.action))
    for path in result.files_changed:
        print(f"  {path}")
    off = args.action == "check" and bool(result.files_changed)
    return 1 if result.problems or off else 0


def _apply_art_works(repo: Path, project: Path, mod_root: Path) -> None:
    """Finalize: the works of art (types, hire and commission copies, hook, event, setup, text); fatal on a problem."""
    from prosper_or_perish_constructor import art_works
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = art_works.apply(repo, mod_root, vanilla_root(repo, project))
    print(art_works.summary(result), flush=True)
    if result.problems:
        raise SystemExit("art works: " + "; ".join(result.problems))


def _apply_industries(repo: Path, project: Path, mod_root: Path) -> None:
    """Finalize: the industry types and their text (before the text passes); fatal on a problem."""
    from prosper_or_perish_constructor import industries
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = industries.apply(repo, mod_root, vanilla_root(repo, project))
    print(industries.summary(result), flush=True)
    if result.problems:
        raise SystemExit("industries: " + "; ".join(result.problems))


def _apply_pop_demand(repo: Path, project: Path, mod_root: Path) -> None:
    """Finalize: after every pass that writes goods demand (the goods copies of the World Builder stage, the hand-written
    injects, the stockpile and peasant files); fatal on a problem (a second owner of a `set` good's demand)."""
    from prosper_or_perish_constructor import pop_demand
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    # literacy_sources ran just before (it carries the groups table's lines into the religions it replaces)
    result = pop_demand.apply(repo, project, mod_root, vanilla_root(repo, project), literacy=False)
    print(pop_demand.summary(result), flush=True)
    if result.problems:
        raise SystemExit("pop demand: " + "; ".join(result.problems))


def _event_demand(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("event-demand does not accept extra arguments.")
    from prosper_or_perish_constructor import event_demand
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = event_demand.apply(repo, vanilla_root(repo, project) / "game", _project_mod_root(repo, project), write=args.action == "apply")
    print(event_demand.summary(result, args.action))
    return 1 if result.problems or (args.action == "check" and result.changed) else 0


def _apply_event_demand(repo: Path, project: Path, mod_root: Path) -> None:
    """Finalize: the events' goods baskets in proportion to the mod's volumes; fatal on a problem."""
    from prosper_or_perish_constructor import event_demand
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = event_demand.apply(repo, vanilla_root(repo, project) / "game", mod_root)
    print(event_demand.summary(result), flush=True)
    if result.problems:
        raise SystemExit("event demand: " + "; ".join(result.problems))


def _slider_demand(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("slider-demand does not accept extra arguments.")
    from prosper_or_perish_constructor import slider_demand

    result = slider_demand.apply(repo, project, _project_mod_root(repo, project), write=args.action == "apply")
    print(slider_demand.summary(result, args.action))
    off = args.action == "check" and bool(result.files_changed)
    return 1 if result.problems or off else 0


def _apply_slider_demand(repo: Path, project: Path, mod_root: Path) -> None:
    """Finalize: the slider demand baskets, shares and names; fatal on a problem."""
    from prosper_or_perish_constructor import slider_demand

    result = slider_demand.apply(repo, project, mod_root)
    print(slider_demand.summary(result), flush=True)
    if result.problems:
        raise SystemExit("slider demand: " + "; ".join(result.problems))


def _ship_build(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("ship-build does not accept extra arguments.")
    from prosper_or_perish_constructor import ship_build_price

    ships, changed = ship_build_price.apply(repo, project, write=args.action == "apply")
    if args.verbose:
        for ship in sorted(ships, key=lambda s: (s.category, s.age_index, s.unit)):
            print(f"{ship.unit:40s} {ship.category:16s} age {ship.age_index + 1}: {ship.old_price:7.0f} -> {ship.new_price:6.0f}")
    state = ("written" if changed else "unchanged") if args.action == "apply" else ("OFF (run ppc ship-build apply)" if changed else "current")
    print(f"ship build price: {len(ships)} navy unit types, {ship_build_price.OUTPUT} (+ modifier types, icons, names) {state}.")
    return 0 if args.action == "apply" or not changed else 1


def _advance_cost(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("advance-cost does not accept extra arguments.")
    from prosper_or_perish_constructor import advance_research_cost

    write = args.action == "apply"
    rows, changed = advance_research_cost.apply(repo, project, _project_mod_root(repo, project), write=write)
    print(advance_research_cost.summary(rows, changed, write))
    return 0 if write or not changed else 1


def _start_tech(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("start-tech does not accept extra arguments.")
    from prosper_or_perish_constructor import start_technology

    check = args.action == "check"
    result = start_technology.apply(repo, project, _project_mod_root(repo, project), write=not check)
    if args.verbose:
        for group in result.floors:
            print(f"floor: {group.tag} {group.csv_group} -> {group.level} ({group.floor})")
        for row in result.requirements:
            if row["countries_affected"]:
                print(f"needs {row['advance']} ({row['advance_level']}): {row['kind']} {row['thing']} [{row['how']}"
                      f"{', negated' if row['negated'] else ''}] {row['countries_affected']} of {row['countries_using']}"
                      f" ({row['affected_with_vanilla_levels']} with vanilla levels, {row['newly_affected']} new)")
    print(start_technology.summary(result, check=check))
    return 1 if check and result.changed else 0


def _literacy(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("literacy does not accept extra arguments.")
    from prosper_or_perish_constructor import literacy_sources

    check = args.action == "check"
    result = literacy_sources.apply(repo, project, _project_mod_root(repo, project), write=not check)
    if args.verbose:
        for change, by in result.changes:
            print(f"{change.folder}/{change.obj} [{change.block}] {change.key}: {change.old} -> {change.new} ({by})")
    print(literacy_sources.summary(result, check=check))
    return 1 if check and result.changed else 0


def _institution_trees(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("institution-trees does not accept extra arguments.")
    from prosper_or_perish_constructor import institution_trees

    check = args.action == "check"
    result = institution_trees.apply(repo, project, _project_mod_root(repo, project), write=not check)
    if args.verbose:
        for key, target in sorted(result.plan.moved.items(), key=lambda item: (item[1], item[0])):
            print(f"moved: {key} -> {target}")
        for key, parents in sorted(result.plan.reparented.items()):
            print(f"re-attached: {key} -> {', '.join(parents)}")
    print(institution_trees.summary(result, check=check))
    return 1 if check and result.changed else 0


def _disasters(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("disasters does not accept extra arguments.")
    from prosper_or_perish_constructor import disaster_growing_pain as dbp

    if args.action == "pin":
        pins = dbp.write_pins(repo, project)
        print(f"Disaster pins: {len(pins)} vanilla files recorded in {dbp.PINS_PATH}.")
        return 0
    check = args.action == "check"
    result = dbp.apply(repo, project, _project_mod_root(repo, project), write=not check)
    if args.verbose:
        for key, spec in sorted(dbp.COVERED.items()):
            relief = f"{spec.relief[0]} -> {spec.relief[1]}" if spec.relief else "no stability bar, no relief"
            print(f"covered {key}: {spec.kind}; {relief}")
        for key, why in sorted(dbp.VANILLA.items()):
            print(f"vanilla {key}: {why}")
        for key, why in sorted(dbp.EXEMPT.items()):
            print(f"exempt {key}: {why}")
    print(dbp.summary(result, check=check))
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    pins, now = dbp.read_pins(repo), dbp.current_pins(game_root(vanilla_root(repo, project)))
    moved = sorted(name for name in set(pins) | set(now) if pins.get(name) != now.get(name))
    if moved:
        print(f"Vanilla disaster files changed since the review: {', '.join(moved)} (review the class, the can_end and "
              "EXIT_NUMBERS, then ppc disasters apply and ppc disasters pin).")
    return 1 if check and (result.changed or result.removed or moved) else 0


def _little_ice_age(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("little-ice-age does not accept extra arguments.")
    from prosper_or_perish_constructor import little_ice_age as lia

    if args.action == "pin":
        print(f"Little Ice Age pin: {lia.write_pin(repo, project)} recorded in {lia.PINS_PATH}.")
        return 0
    check = args.action == "check"
    result = lia.apply(repo, project, _project_mod_root(repo, project), write=not check)
    if args.verbose:
        config = lia.load(repo)
        for name, lines_ in lia.modifiers(config).items():
            lines = ", ".join(f"{good} {value:g}" for good, value in lines_)
            print(f"{name} (per 1 %): {lines}")
    print(lia.summary(result, check=check))
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    moved = lia.read_pin(repo) != lia.current_pin(game_root(vanilla_root(repo, project)))
    if moved:
        print("Vanilla's situations/little_ice_age.txt changed since the review: port it (little_ice_age.replacements), "
              "then ppc little-ice-age apply and ppc little-ice-age pin.")
    return 1 if check and (result.changed or moved) else 0


def _blockade(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("blockade does not accept extra arguments.")
    from prosper_or_perish_constructor import blockade_capacity

    ships, changed = blockade_capacity.apply(repo, project, write=args.action == "apply")
    if args.verbose:
        for ship in sorted(ships, key=lambda s: (s.category, s.unit)):
            print(f"{ship.unit:40s} {ship.category:16s} {ship.vanilla:5.2f} -> {ship.new:6.2f}{' (levy)' if ship.levy else ''}")
    state = ("written" if changed else "unchanged") if args.action == "apply" else ("OFF (run ppc blockade apply)" if changed else "current")
    print(f"blockade: {len(ships)} navy unit types, {sum(s.levy for s in ships)} levy kept, {blockade_capacity.OUTPUT} {state}.")
    return 0 if args.action == "apply" or not changed else 1


def _print_age_food_check(repo: Path, project: Path) -> None:
    from prosper_or_perish_constructor import age_food

    try:
        changes = age_food.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - build summary only
        print(f"Age food check skipped: {exc}", flush=True)
        return
    print(f"Age food: {len(changes)} files off [age_food] (run ppc age-food apply).", flush=True)


def _print_labour_check(repo: Path, project: Path) -> None:
    """Build-time summary; problems are printed, not fatal (tag new producing methods with ppc labour check)."""
    from prosper_or_perish_constructor import production_labour

    try:
        result = production_labour.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - the build must not fail on the advisory check
        print(f"Production labour check skipped: {exc}", flush=True)
        return
    for problem in result.problems:
        print(f"Production labour: {problem}", flush=True)
    print(
        f"Production labour: {len(result.plans)} methods tagged, {len(result.changed)} off their class "
        f"(run ppc labour apply), {len(result.problems)} problems.",
        flush=True,
    )


def _gate(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("gate does not accept extra arguments.")
    from prosper_or_perish_constructor import production_gate

    config = production_gate.load_config(project)
    result = production_gate.apply(repo, project, write=args.action == "apply")
    for problem in result.problems:
        print(problem)
    if args.verbose:
        for plan in result.plans:
            margin = "" if plan.gate_margin is None else f"{plan.gate_margin:.2f}"
            low = " (below threshold)" if plan.gate_margin is not None and plan.gate_margin < config.threshold else ""
            print(f"{plan.building}: {plan.gate} -> {plan.gate_produced} margin {margin}{low}")
    unflagged = [p for p in result.plans if not p.flagged]
    reorders = [p for p in result.plans if p.reorders]
    legs = [p for p in result.plans if p.leg_edit]
    if args.action == "check":
        for plan in result.pending:
            what = "gate leg missing or stale" if plan.leg_edit else "unflagged" if not plan.flagged else "out of order"
            print(f"{plan.blueprint.name}: {what} (gate {plan.gate})")
        print(
            f"production gate: {len(result.plans)} production buildings, "
            f"{sum(1 for p in result.plans if p.leg is not None)} gate legs, {len(unflagged)} unflagged, "
            f"{len(reorders)} out of order, {len(legs)} legs to write, {len(result.problems)} problems"
        )
        return 1 if result.problems or result.pending else 0
    if result.problems:
        print(f"production gate: {len(result.problems)} problems, nothing written")
        return 1
    print(
        f"production gate: {len(unflagged)} blueprints flagged, {len(legs)} gate legs written, {len(reorders)} reordered, {result.files_changed} files "
        f"written; report {production_gate.REPORT_RELATIVE_PATH}."
    )
    return 0


def _stockpile(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("stockpile does not accept extra arguments.")
    from prosper_or_perish_constructor import stockpile_prices

    goods, changed = stockpile_prices.apply(repo, project, write=args.action == "apply")
    state = ("written" if changed else "unchanged") if args.action == "apply" else ("OFF (run ppc stockpile apply)" if changed else "in step")
    print(f"stockpile prices: {goods} goods, {stockpile_prices.OUTPUT} {state}.")
    return 0 if args.action == "apply" or not changed else 1


def _tier_lines(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("tier-lines does not accept extra arguments.")
    from prosper_or_perish_constructor import tier_lines

    for tier in tier_lines.plan(repo, project):
        depth = f" {tier_lines.cap_name(tier.tier)}" if tier.deepens else ""
        print(f"{tier.line:22} {tier.tier} {tier.tag:32} profit {tier.value:6.2f} price {tier.price:5}{depth}")
    return 0


def _print_stockpile_check(repo: Path, project: Path) -> None:
    """Build-time summary; printed, not fatal (ppc stockpile apply brings the goods file back in step)."""
    from prosper_or_perish_constructor import stockpile_prices

    try:
        _, changed = stockpile_prices.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - the build must not fail on the advisory check
        print(f"Stockpile prices check skipped: {exc}", flush=True)
        return
    print(f"Stockpile prices: {'OFF, run ppc stockpile apply' if changed else 'in step'}.", flush=True)


def _print_gate_check(repo: Path, project: Path) -> None:
    """Build-time summary; problems are printed, not fatal (flag new production buildings with ppc gate apply)."""
    from prosper_or_perish_constructor import production_gate

    try:
        result = production_gate.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - the build must not fail on the advisory check
        print(f"Production gate check skipped: {exc}", flush=True)
        return
    for problem in result.problems:
        print(f"Production gate: {problem}", flush=True)
    unflagged = sum(1 for p in result.plans if not p.flagged)
    reorders = sum(1 for p in result.plans if p.reorders)
    legs = sum(1 for p in result.plans if p.leg_edit)
    print(
        f"Production gate: {len(result.plans)} production buildings, {unflagged} unflagged, {reorders} out of order, "
        f"{legs} gate legs missing or stale "
        f"(run ppc gate apply), {len(result.problems)} problems.",
        flush=True,
    )


def _start_stock(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("start-stock does not accept extra arguments.")
    from prosper_or_perish_constructor import start_market_stock
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    mod_root = _project_mod_root(repo, project)
    game = vanilla_root(repo, project)
    if args.action == "presence":
        if not args.save:
            raise SystemExit("start-stock presence needs --save (saves of a new game: day 0 and about a month in).")
        markets, rows = start_market_stock.write_presence(repo, project, args.save)
        print(f"{start_market_stock.PRESENCE}: {markets} markets, {rows} goods produced.")
        return 0
    if args.action == "settled":
        from prosper_or_perish_constructor import start_goods_balance

        if len(args.save) != 2:
            raise SystemExit("start-stock settled needs two --save of one game: a month in, then about five years in.")
        print(f"{start_goods_balance.SETTLED}: {start_goods_balance.write_settled(repo, project, args.save)} goods.")
        return 0
    if args.action == "balance":
        from prosper_or_perish_constructor import start_goods_balance

        rows = start_goods_balance.balance(repo, project, mod_root, game)
        for row in sorted(rows, key=lambda r: -(r["make_per_use"] or 0)):
            print(f"{row['good']:<14} made / used {row['make_per_use']}  scale {row['before']} -> {row['scale']}")
        moved = sum(1 for r in rows if abs(r["scale"] - r["before"]) > 0.1 * r["before"])
        print(f"{start_goods_balance.SCALE_CSV}: {len(rows)} raw materials, {moved} moved by more than a tenth (build again).")
        return 0
    if len(args.save) > 1:
        raise SystemExit(f"start-stock {args.action} takes one --save (a day-0 save).")
    save = args.save[0] if args.save else None
    if args.action == "calibrate":
        if save is None:
            raise SystemExit("start-stock calibrate needs --save (a day-0 save).")
        count = start_market_stock.calibrate(repo, project, mod_root, game, save=save, runs=args.runs, year=args.year)
        print(f"{start_market_stock.TABLE}: {count} goods.")
        return 0
    result = start_market_stock.apply(repo, project, mod_root, game, write=args.action == "apply")
    print(_start_stock_line(result))
    if args.action == "check" and save is not None:
        miss = start_market_stock.check_against_save(repo, project, mod_root, game, save)
        print(
            f"Target against the settled price in {save.name}: typical miss {miss['typical_miss']:.0f} %, mean {miss['mean_miss']:+.0f} % "
            f"(no added stock: {miss['typical_miss_without']:.0f} %, {miss['mean_miss_without']:+.0f} %)."
        )
    return 1 if args.action == "check" and (result.changed or result.missing_goods or result.unlisted_markets) else 0


def _start_stock_line(result) -> str:
    if result.skipped:
        return "Start market stock: inputs unchanged."
    return (
        f"Start market stock: {result.lines} rows in {result.markets} markets, {result.goods} goods, {result.gold:,.0f} gold at default prices"
        + f"; {result.dropped_rows} rows ({result.dropped_gold:,.0f} gold) left out where the market does not produce the good"
        + (" (rewritten)" if result.changed else " (unchanged)")
        + (f"; no table row for {', '.join(result.missing_goods)} (run ppc start-stock calibrate)" if result.missing_goods else "")
        + (f"; no goods list for {', '.join(result.unlisted_markets)} (run ppc start-stock presence)" if result.unlisted_markets else "")
        + "."
    )


def _logistics(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("logistics does not accept extra arguments.")
    from prosper_or_perish_constructor import logistics

    result = logistics.apply(repo, project, write=args.action == "apply")
    for problem in result.problems:
        print(problem)
    if args.verbose:
        for plan in result.plans:
            for method in plan.methods:
                print(
                    f"{plan.building} ({plan.tag.cls}): {method.name} input {method.cost:.2f} labour {method.labour:g} "
                    f"-> {method.output:g} {'(improved)' if method.improved else ''}"
                )
    if args.action == "check":
        for plan in result.changed:
            print(f"{plan.blueprint.name}: off its logistics class")
        if result.urgency_stale:
            print(f"{logistics.URGENCY_RELATIVE}: differs from [logistics] (run ppc logistics apply)")
        _print_logistics_zones(repo, project)
        print(
            f"logistics: {len(result.plans)} buildings, {len(result.changed)} off their class, "
            f"urgency value {'stale' if result.urgency_stale else 'current'}, {len(result.problems)} problems"
        )
        return 1 if result.problems or result.changed or result.urgency_stale else 0
    if result.problems:
        print(f"logistics: {len(result.problems)} problems, nothing written")
        return 1
    print(
        f"logistics: {len(result.changed)} blueprints rewritten ({result.files_changed} files); "
        f"report {logistics.REPORT_RELATIVE_PATH}."
    )
    return 0


def _print_logistics_zones(repo: Path, project: Path) -> None:
    from prosper_or_perish_constructor import logistics

    mod_root = _project_mod_root(repo, project)
    triggers = logistics.load_zone_triggers(mod_root / logistics.ZONE_TRIGGERS_RELATIVE)
    zones = logistics.zone_membership(logistics.load_locations(repo, project), triggers)
    print("logistics zones (land locations): " + ", ".join(f"{zone.removeprefix(logistics.ZONE_PREFIX)} {len(tags)}" for zone, tags in zones.items()))


def _normalize_interface_dds(mod_root: Path) -> None:
    """Every interface DDS in the game format (DXT, full mip chain, icons at vanilla size); runs last, after every
    step that writes icons (interface_dds.py)."""
    from prosper_or_perish_constructor import interface_dds

    print(interface_dds.summary(interface_dds.apply(mod_root)), flush=True)


def _install_good_icons(repo: Path, project: Path, mod_root: Path) -> None:
    """DDS icons of the internal goods whose art lives in assets/icons/trade_goods (logistics so far) and the market
    illustration of every good that has one there."""
    from prosper_or_perish_constructor import good_icons, logistics

    result = good_icons.install(repo, mod_root, [logistics.load_config(project).good, "pp_alms", "pp_tavern_fare", "pp_tavern_sales"])
    pictures = good_icons.install(repo, mod_root, good_icons.illustration_goods(repo), illustrations_only=True)
    missing = f"; missing art {', '.join(str(p) for p in result.missing)}" if result.missing else ""
    print(f"Internal good icons: {len(result.written) + len(pictures.written)} DDS written{missing}.", flush=True)


def _legacy(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("legacy does not accept extra arguments.")
    from prosper_or_perish_constructor import legacy_methods

    prices = legacy_methods.load_prices(repo, project)
    result = legacy_methods.apply(repo, project, prices, write=args.action == "apply")
    for problem in result.problems:
        print(problem)
    if args.verbose:
        for method in result.methods:
            cost = method.cost(prices)
            print(
                f"{method.building}: {method.name} from {method.recipe.origin} ({method.recipe.steps} up) share "
                f"{method.share:.3f} output {method.output:g} {method.produced} margin "
                f"{method.value(prices) / cost if cost else 0:.2f}"
            )
    summary = f"legacy methods: {len(result.methods)} in {len({m.building for m in result.methods})} buildings"
    if args.action == "check":
        for plan in result.changed:
            print(f"{plan.tier.path.name}: legacy methods differ (run ppc legacy apply)")
        print(f"{summary}, {len(result.changed)} blueprints to write, {len(result.problems)} problems")
        return 1 if result.problems or result.changed else 0
    if result.problems:
        print(f"legacy methods: {len(result.problems)} problems, nothing written")
        return 1
    print(f"{summary}; {result.files_changed} blueprints written; report {legacy_methods.REPORT_RELATIVE_PATH}.")
    return 0


def _print_legacy_check(repo: Path, project: Path) -> None:
    """Build-time summary; problems are printed, not fatal (run ppc legacy apply)."""
    from prosper_or_perish_constructor import legacy_methods

    try:
        result = legacy_methods.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - the build must not fail on the advisory check
        print(f"Legacy methods check skipped: {exc}", flush=True)
        return
    for problem in result.problems:
        print(f"Legacy methods: {problem}", flush=True)
    print(
        f"Legacy methods: {len(result.methods)} methods, {len(result.changed)} blueprints off "
        f"(run ppc legacy apply), {len(result.problems)} problems.",
        flush=True,
    )


def _print_logistics_check(repo: Path, project: Path) -> None:
    """Build-time summary; problems are printed, not fatal (run ppc logistics apply)."""
    from prosper_or_perish_constructor import logistics

    try:
        result = logistics.apply(repo, project, write=False)
    except Exception as exc:  # noqa: BLE001 - the build must not fail on the advisory check
        print(f"Logistics check skipped: {exc}", flush=True)
        return
    for problem in result.problems:
        print(f"Logistics: {problem}", flush=True)
    print(
        f"Logistics: {len(result.plans)} buildings tagged, {len(result.changed)} off their class"
        f"{', urgency value stale' if result.urgency_stale else ''} (run ppc logistics apply), "
        f"{len(result.problems)} problems.",
        flush=True,
    )


def _apply_building_footprint(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor import building_footprint
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = building_footprint.apply(repo, mod_root, project, vanilla_root(repo, project))
    print(
        f"Building footprint: population capacity written for {result.buildings_written} buildings "
        f"({result.buildings_ignored} ignored, {len(result.not_in_mod)} not in the mod) across "
        f"{result.files_changed} changed files; report {building_footprint.REPORT_RELATIVE_PATH}.",
        flush=True,
    )


def _apply_building_shutdown(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor import building_shutdown
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = building_shutdown.apply(repo, mod_root, project, vanilla_root(repo, project))
    print(
        f"Building shutdown: {len(result.locked)} buildings without goods output locked open, "
        f"{len(result.producers)} production buildings nobody may close (the AI still subsidises them), "
        f"{result.kept} closable by class, across {result.files_changed} changed files.",
        flush=True,
    )


def _apply_employment_cut(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor.building_scaling import apply_employment_cut
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = apply_employment_cut(mod_root, project, vanilla_root(repo, project))
    counts = ", ".join(f"{pop} {n}" for pop, n in result.buildings.items())
    print(f"Employment cut ([building_scaling.employment_cut]): {counts} buildings across {result.files_changed} changed files.",
          flush=True)


def _apply_job_room(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor import job_room
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    print(job_room.summary(job_room.apply(repo, mod_root, project, vanilla_root(repo, project))), flush=True)


def _apply_labour_threshold(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor import labour_threshold
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = labour_threshold.apply(repo, mod_root, project, vanilla_root(repo, project))
    missing = f"; not in the mod: {', '.join(result.not_in_mod)}" if result.not_in_mod else ""
    print(f"Labour thresholds ([labour_threshold]): Hired Hands slot in {len(result.written)} peasant buildings, "
          f"{result.files_changed} files changed{missing}.", flush=True)


def _apply_tier_lines(repo: Path, project: Path, mod_root: Path) -> None:
    from prosper_or_perish_constructor import tier_lines
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    result = tier_lines.apply(repo, project, mod_root, vanilla_root(repo, project))
    missing = f"; not in the mod: {', '.join(result.not_in_mod)}" if result.not_in_mod else ""
    print(f"Tier lines ([tier_lines]): {result.buildings} buildings in {result.lines} lines, "
          f"{result.files_changed} files changed{missing}.", flush=True)


def _level_scaling_result(repo: Path, project: Path, mod_root: Path, write: bool):
    from prosper_or_perish_constructor import level_scaling
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return level_scaling.apply(repo, project, mod_root, vanilla_root(repo, project), write=write)


def _apply_level_scaling(repo: Path, project: Path, mod_root: Path) -> None:
    result = _level_scaling_result(repo, project, mod_root, write=True)
    if result.problems:
        raise SystemExit("level scaling (config/level_scaling.toml):\n" + "\n".join(f"- {p}" for p in result.problems))
    print(f"Level scaling (config/level_scaling.toml): {len(result.written)} producers with a per-level line on their good, "
          f"{len(result.zero)} at 0, {len(result.kept)} kept, {result.files_changed} files changed.", flush=True)


def _great_sites_results(repo: Path, project: Path, mod_root: Path, write: bool):
    """The sites (modifiers, markers, texts, map mode) and what they do to their goods' buildings (gates, caps)."""
    from prosper_or_perish_constructor import great_site_buildings, great_sites
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    vanilla = vanilla_root(repo, project)
    sites = great_sites.apply(repo, project, mod_root, vanilla, write=write)
    buildings = great_site_buildings.apply(repo, project, mod_root, vanilla, write=write)
    return (great_sites.summary(sites), great_site_buildings.summary(buildings),
            [*sites.problems, *buildings.problems], sites.files_changed + buildings.files_changed)


def _apply_great_sites(repo: Path, project: Path, mod_root: Path) -> None:
    sites, buildings, problems, _ = _great_sites_results(repo, project, mod_root, write=True)
    if problems:
        raise SystemExit("great sites (config/great_sites.csv):\n" + "\n".join(f"- {p}" for p in problems))
    print(f"Great Sites: {sites}.", flush=True)
    print(buildings, flush=True)


def _trade_missions_result(repo: Path, project: Path, write: bool):
    from prosper_or_perish_constructor import trade_missions
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return trade_missions.apply(repo, vanilla_root(repo, project), write=write)


def _apply_trade_missions(repo: Path, project: Path) -> None:
    from prosper_or_perish_constructor import trade_missions

    result = _trade_missions_result(repo, project, write=True)
    if result.problems:
        raise SystemExit("trade missions (config/trade_missions.toml):\n" + "\n".join(f"- {p}" for p in result.problems))
    print(f"{trade_missions.summary(result)}.", flush=True)


def _trade_missions(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("trade-missions does not accept extra arguments.")
    from prosper_or_perish_constructor import trade_missions

    result = _trade_missions_result(repo, project, write=args.action == "apply")
    print(trade_missions.summary(result))
    for problem in result.problems:
        print(f"- {problem}")
    off = result.files_changed if args.action == "check" else 0
    print(f"trade missions: {len(result.problems)} problems, {off} files off.")
    return 1 if result.problems or off else 0


def _great_sites(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("great-sites does not accept extra arguments.")
    sites, buildings, problems, changed = _great_sites_results(repo, project, _project_mod_root(repo, project),
                                                               write=args.action == "apply")
    print(sites)
    print(buildings)
    off = changed if args.action == "check" else 0
    print(f"great sites: {len(problems)} problems, {off} files off.")
    return 1 if problems or off else 0


def _level_scaling(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("level-scaling does not accept extra arguments.")
    result = _level_scaling_result(repo, project, _project_mod_root(repo, project), write=args.action == "apply")
    for problem in result.problems:
        print(f"problem: {problem}")
    off = result.files_changed if args.action == "check" else 0
    print(f"level scaling: {len(result.written)} written, {len(result.zero)} at 0, {len(result.kept)} kept, "
          f"{len(result.problems)} problems, {off} files off.")
    return 1 if result.problems or off else 0


def _build(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    clock = _StageClock("ppc build")
    try:
        return _build_stages(clock, extra, repo, project)
    finally:
        clock.report()


def _build_stages(clock: "_StageClock", extra: Sequence[str], repo: Path, project: Path) -> int:
    if _worldbuilder_apply_on_build(project):
        clock.run("worldbuilder", _worldbuilder_apply, repo, project)
    if _has_crop_farm_table(repo):
        crop_code = clock.run(
            "crop farm check",
            _crop_farms,
            argparse.Namespace(write=False, check=True),
            (),
            repo,
            project,
        )
        if crop_code != 0:
            return crop_code
    build_code = clock.run(
        "render", _render_and_record, ["eu5-orchestrator", "build", "--project", project, "--overwrite", *extra], repo, project
    )
    if build_code != 0:
        return build_code
    clock.run("finalize", _finalize_constructor_mod, repo, project)
    blank_code = clock.run("blank effect check", _check_blank_effects, repo)
    if blank_code != 0:
        return blank_code
    for label, check in (
        ("age food check", _print_age_food_check),
        ("stockpile check", _print_stockpile_check),
        ("labour check", _print_labour_check),
        ("legacy check", _print_legacy_check),
        ("logistics check", _print_logistics_check),
        ("gate check", _print_gate_check),
    ):
        clock.run(label, check, repo, project)
    _print_food_sim(repo)
    _print_start_granaries(repo)
    _print_start_investment(repo)
    return 0


def _check_blank_effects(repo: Path) -> int:
    """Fatal, unlike the summaries above: what would show nothing in game never builds or deploys."""
    from prosper_or_perish_constructor.blank_effects import dead_advance_lines, dead_modifier_blocks, empty_advances
    from prosper_or_perish_constructor.effect_proof import effects_without_proof

    empty = empty_advances(repo / CONSTRUCTOR_LOAD_ORDER)
    lines = dead_advance_lines(repo / CONSTRUCTOR_LOAD_ORDER)
    dead = dead_modifier_blocks(repo / CONSTRUCTOR_LOAD_ORDER)
    unproven = effects_without_proof(repo / CONSTRUCTOR_LOAD_ORDER)
    for line in empty:
        print(f"Empty advance: {line}", flush=True)
    for line in lines:
        print(f"Dead line on an advance: {line}", flush=True)
    for line in dead:
        print(f"Dead modifier block: {line}", flush=True)
    for line in unproven:
        print(f"Effect without proof: {line}", flush=True)
    if empty or lines or dead or unproven:
        print(f"{len(empty) + len(lines) + len(dead) + len(unproven)} show or do nothing in game: give each a live effect "
              "line (a pure_tooltip_entry does not show on an advance's card); what counts as proof: effect_proof.py.",
              flush=True)
        return 1
    print("Blank effects: none.", flush=True)
    return 0


def _print_food_sim(repo: Path) -> None:
    """Build-time report of the start-food validator (written by the World Builder stage); never fatal."""
    from prosper_or_perish_constructor.worldbuilder.food_sim import OUTPUT_RELATIVE_PATH

    path = repo / OUTPUT_RELATIVE_PATH / "summary.json"
    if not path.is_file():
        print("Start food validator: no report (run ppc worldbuilder apply).", flush=True)
        return
    s = json.loads(path.read_text(encoding="utf-8"))
    print(
        f"Start food validator ({s.get('months')} months): {s.get('collapsing_food_pools')} of {s.get('food_pools')} food pools "
        f"lose >= 25 % ({s.get('collapsing_pools')} of all {s.get('pools')}), {s.get('pinned_pools')} pinned at the storage "
        f"cap, world population {100 * (s.get('world_pop_change') or 0):+.2f} %, tribesmen owned "
        f"{100 * (s.get('owned_tribesmen_change') or 0):+.2f} % / unowned {100 * (s.get('unowned_tribesmen_change') or 0):+.2f} %; "
        f"report {OUTPUT_RELATIVE_PATH / 'pools.csv'}.",
        flush=True,
    )


def _print_start_granaries(repo: Path) -> None:
    """Build-time line of the start Granaries (both rules of ``place_granaries``, 2026-12-02); never fatal."""
    from prosper_or_perish_constructor.worldbuilder.start_placement import REPORT_RELATIVE_PATH

    path = repo / REPORT_RELATIVE_PATH
    if not path.is_file():
        return
    g = json.loads(path.read_text(encoding="utf-8")).get("granary_start") or {}
    if not g:
        return
    line = (
        f"Start Granaries: deficit rule {g.get('levels', 0)} levels in {g.get('pools_given', 0)} of "
        f"{g.get('pools_short', 0)} short pools ({g.get('store_months')} months, {g.get('pools_still_short', 0)} still short)"
    )
    if g.get("capacity_months"):
        reasons = ", ".join(f"{k} {n}" for k, n in (g.get("capacity_still_below_reasons") or {}).items()) or "none"
        line += (
            f"; capacity rule ({g.get('capacity_months')} months, capitals of {g.get('capacity_min_people') or 0:g}k+ "
            f"people; {g.get('capacity_pools_small_capital', 0)} pools left to the AI) {g.get('capacity_levels', 0)} levels in "
            f"{g.get('capacity_pools_given', 0)} pools: pools below {g.get('capacity_pools_below_before', 0)} -> "
            f"{g.get('capacity_pools_below_after', 0)}, people below "
            f"{100 * (g.get('capacity_pop_share_below_before') or 0):.1f} % -> "
            f"{100 * (g.get('capacity_pop_share_below_after') or 0):.1f} % (stopped by: {reasons})"
        )
    print(line + ".", flush=True)


def _print_start_investment(repo: Path) -> None:
    """Build-time lines of the start investment report (written by the World Builder stage); never fatal."""
    from prosper_or_perish_constructor.worldbuilder.start_investment import FOLDER

    path = repo / FOLDER / "summary.json"
    if not path.is_file():
        print("Start investment: no report (run ppc worldbuilder start-investment).", flush=True)
        return
    for line in json.loads(path.read_text(encoding="utf-8")).get("lines", []):
        print(line, flush=True)


def _has_crop_farm_table(repo: Path) -> bool:
    from prosper_or_perish_constructor.crop_farms import TABLE_RELATIVE_PATH

    return (repo / TABLE_RELATIVE_PATH).is_file()


def _render_and_record(command: Sequence[object], repo: Path, project: Path) -> int:
    """Runs a render command and keeps the text files it wrote (render_snapshot.py), for every later finalize."""
    from prosper_or_perish_constructor import render_snapshot

    try:
        mod_root = _project_mod_root(repo, project)
    except SystemExit:  # a project without a mod folder: nothing to keep
        return _run(command, repo)
    before = render_snapshot.tree_hashes(mod_root)
    code = _run(command, repo)
    if code == 0:
        kept = render_snapshot.record(mod_root, render_snapshot.store_dir(repo), before)
        print(f"Render output recorded: {kept} files written by this render.", flush=True)
    return code


def _finalize_constructor_mod(repo: Path, project: Path) -> None:
    from prosper_or_perish_constructor.building_scaling import (
        apply_increase_per_level_cost_multiplier,
    )
    from prosper_or_perish_constructor.free_building_levels import (
        compile_free_building_level_modifiers,
        local_free_building_levels_sheet_csv_path,
    )
    from prosper_or_perish_constructor.food_storage_gui import (
        FOOD_STORAGE_GUI_DIVISOR_COUNTS,
        compile_food_storage_gui,
    )
    from prosper_or_perish_constructor.rgo_cost_redirects import write_rgo_cost_redirects

    from prosper_or_perish_constructor import profit_margins

    mod_root = _project_mod_root(repo, project)
    from prosper_or_perish_constructor import estate_copay as _estate_copay
    from prosper_or_perish_constructor import render_snapshot

    # One direction only: render output -> finalize passes -> mod (render_snapshot.py). The passes below never run on
    # their own earlier output.
    restored = render_snapshot.restore(mod_root, render_snapshot.store_dir(repo))
    if restored is None:
        raise SystemExit("Finalize needs the render output: run `uv run ppc build` (a finalize never runs on its own "
                         "earlier output, render_snapshot.py).")
    print(f"Finalize starts from the render output: {restored} files put back.", flush=True)
    from prosper_or_perish_constructor import construct_weight

    weights = construct_weight.Ledger()  # every AI weight term of the passes below; written once, by construct_weight
    _estate_copay.strip_all(mod_root)  # its price copies come back at the end; the passes below read the real keys
    increase_cost_result = apply_increase_per_level_cost_multiplier(repo, mod_root, project)
    print(
        "Applied increase_per_level_cost multiplier "
        f"{increase_cost_result.multiplier} to {increase_cost_result.entries_scaled} "
        f"building entries across {increase_cost_result.files_changed} changed files.",
        flush=True,
    )
    _apply_building_footprint(repo, project, mod_root)
    _apply_building_shutdown(repo, project, mod_root)
    _apply_employment_cut(repo, project, mod_root)
    _apply_job_room(repo, project, mod_root)  # after the cut: it reads the final employment_size
    _apply_tier_lines(repo, project, mod_root)
    _apply_level_scaling(repo, project, mod_root)
    _apply_great_sites(repo, project, mod_root)  # after level scaling; before the cap tooltips, the plan and the languages
    _apply_trade_missions(repo, project)  # its text is English; the languages pass below copies it
    _apply_labour_threshold(repo, project, mod_root)  # after the tier prices: they are worked out from the real methods
    if local_free_building_levels_sheet_csv_path(repo).is_file():
        compile_free_building_level_modifiers(repo, mod_root)
    _ensure_farming_capacity_raw_modifier_bridges(repo, mod_root)
    load_order_path = repo / CONSTRUCTOR_LOAD_ORDER
    if load_order_path.is_file():
        redirect_result = write_rgo_cost_redirects(
            repo=repo,
            mod_root=mod_root,
            load_order_path=load_order_path,
            profile_name=CONSTRUCTOR_PROFILE,
        )
        print(
            "Generated RGO cost redirects for "
            f"{len(redirect_result.assignments)} active expand_rgo cost entries, "
            f"{len(redirect_result.classification.priced_targets)} priced building targets, "
            f"and {len(redirect_result.classification.unpriced_buildings)} unpriced classified buildings.",
            flush=True,
        )
    from prosper_or_perish_constructor import estate_copay
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root as _copay_vanilla_root

    copay = estate_copay.apply(repo, project, mod_root, _copay_vanilla_root(repo, project), weights)
    print(estate_copay.summary(copay), flush=True)
    from prosper_or_perish_constructor import improvement_price  # before the location window, which lists the climates' lines

    print(improvement_price.summary(improvement_price.apply(project, mod_root, _copay_vanilla_root(repo, project), copay.local_keys),
                                    copay.local_keys), flush=True)
    from prosper_or_perish_constructor import estate_power

    power = estate_power.apply(repo, mod_root, _copay_vanilla_root(repo, project))  # reads the co-payment's group table
    if power.problems:
        raise SystemExit("estate power (config/estate_power.toml):\n" + "\n".join(f"- {p}" for p in power.problems))
    print(estate_power.summary(power), flush=True)
    _ensure_price_cost_modifier_assets(mod_root)
    _install_good_icons(repo, project, mod_root)
    from prosper_or_perish_constructor import cap_tooltips, stored_food
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    stored = stored_food.apply(project, mod_root, vanilla_game=cap_tooltips.game_root(vanilla_root(repo, project)))
    print(
        f"Stored food: step modifiers, icons, refresh effect, display values and localization "
        f"({stored.files_changed} files changed).",
        flush=True,
    )

    caps = cap_tooltips.apply(mod_root, vanilla_root(repo, project))
    print(
        f"Max-level tooltips: {caps.rows_fixed} multi-step rows read through this. (one clean row each), "
        f"{len(caps.changed)} files changed.",
        flush=True,
    )
    from prosper_or_perish_constructor import gui_compat, location_view

    # view only, so here and not in the World Builder stage: a GUI edit does not rerun the start setup
    view = location_view.apply(repo, project, mod_root, vanilla_root(repo, project))
    print("Location view: " + ("skipped, no geography export." if view.get("skipped") else
                               "location window and geography chip tooltips rebuilt."), flush=True)
    from prosper_or_perish_constructor import arable_land_bar

    land_bar = arable_land_bar.write(mod_root, cap_tooltips.game_root(vanilla_root(repo, project)))
    print("Arable Land bar: " + ", ".join(f"{n} {what}" for what, n in land_bar.counts.items())
          + (f" ({len(land_bar.changed)} files rewritten)." if land_bar.changed else " (unchanged)."), flush=True)
    gui_compat.strip(mod_root)   # the food-storage compile counts its gauge lines per file
    food_storage_gui_result = compile_food_storage_gui(
        repo=repo,
        mod_root=mod_root,
        profile=CONSTRUCTOR_PROFILE,
        load_order_path=repo / CONSTRUCTOR_LOAD_ORDER,
    )
    if not food_storage_gui_result.skipped:
        localization_status = (
            "updated" if food_storage_gui_result.localization_changed else "unchanged"
        )
        print(
            "Compiled "
            f"{food_storage_gui_result.replacements} province-food GUI divisors "
            f"across {len(FOOD_STORAGE_GUI_DIVISOR_COUNTS)} files to "
            f"{food_storage_gui_result.divisor_literal} months from "
            f"{food_storage_gui_result.max_years:g} configured years; "
            f"{food_storage_gui_result.files_changed} GUI files changed and "
            "the food-storage map scale was "
            f"{'updated' if food_storage_gui_result.map_mode_changed else 'unchanged'}, "
            "while "
            "the food-storage localization was "
            f"{localization_status}.",
            flush=True,
        )
    protected = gui_compat.protect(mod_root)
    print(f"Protected GUI types from other mods' vanilla copies: {protected}.", flush=True)
    if load_order_path.is_file():
        from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

        margins = profit_margins.apply(
            mod_root, vanilla_root(repo, project), profit_margins.goods_prices(load_order_path, CONSTRUCTOR_PROFILE)
        )
        print(
            f"Profit margins: debug_max_profit kept at the base-price profit on {margins.methods_written} production "
            f"methods ({margins.files_changed} mod files changed, {len(margins.vanilla_replaced)} vanilla shared "
            f"methods replaced); still flagged: {len(margins.mod_losing)} mod methods that lose money at base "
            f"prices and {len(margins.vanilla_unchanged)} vanilla methods (see profit_margins.py).",
            flush=True,
        )
        from prosper_or_perish_constructor import method_icons

        icons = method_icons.apply(mod_root, vanilla_root(repo, project))
        print(
            f"Production method icons (EU5 1.4): icon_type/icon written on {icons.methods_written} mod methods across "
            f"{icons.files_changed} files ({', '.join(f'{rule} {count}' for rule, count in sorted(icons.by_rule.items())) or 'none'}).",
            flush=True,
        )
        _apply_text_formats(mod_root, vanilla_root(repo, project))
        from prosper_or_perish_constructor import vanilla_food_productivity

        nil = vanilla_food_productivity.write_nil_script_values(mod_root, vanilla_root(repo, project) / "game")
        print(
            f"No vanilla food productivity: {nil.zeroed} monthly_food_productivity_* script values set to 0 in the "
            f"same-name copies of {', '.join(nil.files)}, building ramp targets 0 there ({nil.files_changed} files changed"
            f"{'; removed ' + ', '.join(nil.removed) if nil.removed else ''}).",
            flush=True,
        )
    from prosper_or_perish_constructor import food_level_counts

    counts = food_level_counts.write(mod_root)
    print(
        "Cookshop cap counts whole levels: "
        + ", ".join(f"{name} {n} building types" for name, n in counts.counted.items())
        + (" (rewritten)." if counts.changed else " (unchanged)."),
        flush=True,
    )
    from prosper_or_perish_constructor import line_level_counts

    lines = line_level_counts.write(mod_root)
    print(
        f"Specialization rights count whole line levels: {len(lines.lines)} lines, "
        f"{sum(lines.lines.values())} building types" + (" (rewritten)." if lines.changed else " (unchanged)."),
        flush=True,
    )
    from prosper_or_perish_constructor import market_short_weight
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    short = market_short_weight.apply(project, mod_root, vanilla_root(repo, project), weights)
    print(f"Short market weight: {short.producers} producers of {short.goods} goods ({short.files_changed} files changed).",
          flush=True)
    from prosper_or_perish_constructor import workshop_hands  # no more levels where the places stay empty

    print(workshop_hands.summary(workshop_hands.apply(project, mod_root, vanilla_root(repo, project), weights)), flush=True)
    # the one writer of ai_construct_weight: after the last pass that hands it a term, before any pass that reads weights
    try:
        written = construct_weight.write(mod_root, vanilla_root(repo, project), weights, render_snapshot.store_dir(repo))
    except construct_weight.WeightError as error:
        raise SystemExit(str(error)) from error
    print(construct_weight.summary(written), flush=True)
    weights_written = construct_weight.weights_now(mod_root)
    payback_written = {name: row for name, row in copay.payback.items()
                       if name in written.written_for(estate_copay.WEIGHT_SOURCE)}
    from prosper_or_perish_constructor import town_plans  # the plan rights: before construction_plan_country reads them

    print(town_plans.summary(town_plans.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import location_plan

    lplan = location_plan.apply(repo, project, mod_root, vanilla_root(repo, project))
    print(
        f"Location plan (player plans): {len(lplan.items)} items, {lplan.files_changed} files changed"
        + (f"; no icon for: {', '.join(lplan.missing_icons)}." if lplan.missing_icons else "."),
        flush=True,
    )
    from prosper_or_perish_constructor import town_plan_settings_gui  # the Construction Plan window's Plans tab

    print(town_plan_settings_gui.summary(
        town_plan_settings_gui.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import location_profiles  # the plan engine (targets, the plans' turn)

    changed = location_profiles.apply(repo, project, mod_root, vanilla_root(repo, project))
    print(f"Location plan engine: {changed} files changed.", flush=True)
    from prosper_or_perish_constructor import construction_plan

    plan = construction_plan.apply(repo, project, mod_root, vanilla_root(repo, project))
    print(
        f"Construction Plan (player rules): {len(plan.businesses)} business types, {len(plan.farm_lines)} farm lines, "
        f"{len(plan.logistics)} logistics buildings, {plan.files_changed} files changed"
        + (f"; UNKNOWN buildings: {', '.join(plan.missing)}." if plan.missing else "."),
        flush=True,
    )
    from prosper_or_perish_constructor import best_maker  # the workshops' comparison the payback terms end in

    print(best_maker.summary(best_maker.apply(project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import payback_weight  # after the last pass that rewrites methods

    print(payback_weight.summary(payback_weight.apply(project, mod_root, vanilla_root(repo, project), payback_written)), flush=True)
    from prosper_or_perish_constructor import construction_plan_country

    print(construction_plan_country.summary(
        construction_plan_country.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import plan_closer  # plans free their workers: the lists the rule reads

    print(plan_closer.summary(plan_closer.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import start_technology  # after every step that writes advances

    print(start_technology.summary(start_technology.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import literacy_sources  # after the ladder and the RGO redirects: it checks theirs

    print(literacy_sources.summary(literacy_sources.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import institution_trees  # after every pass that writes advances: it replaces last

    print(institution_trees.summary(institution_trees.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import disaster_growing_pain

    print(disaster_growing_pain.summary(
        disaster_growing_pain.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import little_ice_age  # writes text: before loc_replace and loc_languages

    print(little_ice_age.summary(little_ice_age.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import advance_research_cost  # after the ladder: it reads the ladder's costs

    print(advance_research_cost.summary(*advance_research_cost.apply(repo, project, mod_root, vanilla_root(repo, project))),
          flush=True)
    _apply_pop_demand(repo, project, mod_root)   # last writer of goods demand; before the start stock, which reads it
    _apply_industries(repo, project, mod_root)   # writes text: before loc_replace and loc_languages
    shown = estate_copay.apply_show(repo, project, mod_root, _copay_vanilla_root(repo, project))  # after the passes that write its sources
    print(f"Estate co-payment: display lines on {shown} sources.", flush=True)
    _apply_art_works(repo, project, mod_root)    # writes text: before loc_replace and loc_languages
    _apply_event_demand(repo, project, mod_root)
    _apply_slider_demand(repo, project, mod_root)  # writes text: before loc_replace and loc_languages
    from prosper_or_perish_constructor import start_market_stock

    print(_start_stock_line(start_market_stock.apply(repo, project, mod_root, vanilla_root(repo, project))), flush=True)
    from prosper_or_perish_constructor import loc_replace

    overrides = loc_replace.apply(mod_root, cap_tooltips.game_root(vanilla_root(repo, project)))
    print(
        f"Vanilla text overrides: moved {overrides.moved_count} keys vanilla also defines from "
        f"{len(overrides.moved)} English files into {loc_replace.GENERATED_RELATIVE_PATH.name} "
        f"({overrides.kept} kept, {len(overrides.dropped_equal)} dropped as word-for-word vanilla).",
        flush=True,
    )
    from prosper_or_perish_constructor import loc_languages   # last text pass: copies every English file

    print(loc_languages.summary({"main mod": loc_languages.apply(mod_root)}), flush=True)
    _normalize_interface_dds(mod_root)
    _ensure_constructor_text_boms(mod_root)
    touched = construct_weight.changed_since(mod_root, weights_written)
    if touched:
        raise SystemExit("A pass after construct_weight.write changed ai_construct_weight in: " + ", ".join(touched)
                         + ". Hand the term to the Ledger instead (construct_weight.py).")


def _apply_text_formats(mod_root: Path, vanilla: Path) -> None:
    from prosper_or_perish_constructor import text_formats

    text_formats.write_aliases(mod_root)
    unknown = text_formats.check(vanilla / "game", mod_root)
    for item in unknown:
        print(f"Unknown formatting tag '#{item.tag}' in {item.path}:{item.line}", flush=True)
    print(
        f"Text formats: aliased {', '.join(sorted(text_formats.ALIASES))} for vanilla; "
        f"{len(unknown)} unknown tags in the mod's GUI and localization.",
        flush=True,
    )


def _project_mod_root(repo: Path, project: Path) -> Path:
    with project.open("rb") as handle:
        config = tomllib.load(handle)
    try:
        configured = config["project"]["mod_root"]
    except KeyError as error:
        raise SystemExit(f"Missing [project].mod_root in {project}") from error
    if not isinstance(configured, str):
        raise SystemExit(f"[project].mod_root must be a string in {project}")
    mod_root = Path(configured)
    return mod_root if mod_root.is_absolute() else repo / mod_root


def _resolve_repo_relative_path(repo: Path, path: Path) -> Path:
    return path if path.is_absolute() else repo / path


def _ensure_farming_capacity_raw_modifier_bridges(repo: Path, mod_root: Path) -> None:
    from eu5gameparser.domain.building_types import load_building_type_data

    from prosper_or_perish_constructor.rural_capacity import (
        LAND_FARM_BUILDINGS,
        farm_level_counter_for_building,
    )

    accepted_blueprint_keys = {
        path.stem
        for path in (repo / "blueprints" / "accepted" / "buildings").glob("*.yml")
    }
    # Accepted blueprints own their level counter; the fallback file exists only while a land farm has no blueprint
    # (never written header-only; the game data is parsed only then).
    fallback_building_keys: list[str] = []
    if any(building not in accepted_blueprint_keys for building in LAND_FARM_BUILDINGS):
        data = load_building_type_data(
            profile=CONSTRUCTOR_PROFILE,
            load_order_path=repo / CONSTRUCTOR_LOAD_ORDER,
        )
        building_keys = {str(key) for key in data.building_types["name"].to_list()}
        fallback_building_keys = sorted(
            building
            for building in LAND_FARM_BUILDINGS
            if building in building_keys and building not in accepted_blueprint_keys
        )

    bridge_lines = [
        "# Prosper or Perish - generated farming-capacity raw modifier fallbacks.",
        "# Accepted building blueprints own their raw_modifier entries directly.",
        "# Generated by ppc finalize; do not edit by hand.",
        "",
    ]
    for building in fallback_building_keys:
        bridge_lines.append(f"TRY_INJECT:{building} = {{")
        bridge_lines.append("\traw_modifier = {")
        bridge_lines.append(f"\t\t{farm_level_counter_for_building(building)} = 1")
        bridge_lines.append("\t}")
        bridge_lines.append("}")
        bridge_lines.append("")
    generated_bridge_count = len(fallback_building_keys)

    bridge_path = mod_root / FARMING_CAPACITY_RAW_MODIFIER_BRIDGES
    if generated_bridge_count:
        _write_text_if_changed(bridge_path, "\n".join(bridge_lines).rstrip() + "\n", encoding="utf-8-sig")
    elif bridge_path.is_file():
        bridge_path.unlink()

    counters = {farm_level_counter_for_building(building): building for building in LAND_FARM_BUILDINGS}
    _write_farming_capacity_modifier_types(mod_root, list(counters))
    _write_farming_capacity_modifier_icons(mod_root, building_modifiers=counters)
    _write_farming_capacity_modifier_localization(mod_root, building_modifiers=counters)
    print(
        "Generated farming capacity raw modifier fallbacks for "
        f"{generated_bridge_count} non-blueprint building types.",
        flush=True,
    )


def _write_farming_capacity_modifier_types(mod_root: Path, modifier_keys: Sequence[str]) -> None:
    lines = [
        "# Prosper or Perish - generated farm level counters: raw_modifier pp_levels_<farm> = 1 per level; the farm's",
        "# max level adds its own (and its replaceable lower tiers') levels back (generate_rural_capacity_values.py).",
        "# Generated by ppc finalize; do not edit by hand.",
        "",
    ]
    for key in modifier_keys:
        lines.extend(
            (
                f"{key} = {{",
                "\tdecimals = 0",
                "\tcolor = neutral",
                "\tgame_data = {",
                "\t\tcategory = location",
                "\t}",
                "}",
                "",
            )
        )
    _write_text_if_changed(
        mod_root / FARMING_CAPACITY_MODIFIER_TYPES,
        "\n".join(lines).rstrip() + "\n",
        encoding="utf-8-sig",
    )


def _write_farming_capacity_modifier_icons(
    mod_root: Path,
    *,
    building_modifiers: Mapping[str, str],
) -> None:
    lines = [
        "# Prosper or Perish - generated farm level counter icons.",
        "# Generated by ppc finalize; do not edit by hand.",
        "",
    ]
    for modifier_key, building in building_modifiers.items():
        icon = f"gfx/interface/icons/buildings/{building}.dds"
        lines.extend(
            (
                f"{modifier_key} = {{",
                f'\tpositive = "{icon}"',
                f'\tnegative = "{icon}"',
                "}",
                "",
            )
        )
    _write_text_if_changed(
        mod_root / FARMING_CAPACITY_MODIFIER_ICONS,
        "\n".join(lines).rstrip() + "\n",
        encoding="utf-8-sig",
    )


def _write_farming_capacity_modifier_localization(
    mod_root: Path,
    *,
    building_modifiers: Mapping[str, str],
) -> None:
    lines = [
        "l_english:",
        "  # Farm level counters (generated by ppc finalize)",
    ]
    for modifier_key, building in building_modifiers.items():
        link = f"[ShowBuildingTypeName('{building}')|e]"   # every building a text names is a link
        lines.append(f'  MODIFIER_TYPE_NAME_{modifier_key}: "{link} levels"')
        lines.append(
            f'  MODIFIER_TYPE_DESC_{modifier_key}: "Levels of {link} in this [location|e]. Its maximum level counts them back in on top of the free [population_capacity|e]."'
        )
    _write_text_if_changed(
        mod_root / FARMING_CAPACITY_MODIFIER_LOCALIZATION,
        "\n".join(lines).rstrip() + "\n",
        encoding="utf-8-sig",
    )


def _ensure_price_cost_modifier_assets(mod_root: Path) -> None:
    modifier_keys = [f"{price_key}_cost_modifier" for price_key in _pp_price_keys(mod_root)]
    if not modifier_keys:
        return

    _upsert_price_cost_modifier_types(mod_root, modifier_keys)
    _prune_stale_price_cost_modifier_icons(mod_root, set(modifier_keys))
    _write_price_cost_modifier_icons(mod_root, modifier_keys)
    _append_missing_price_cost_modifier_localization(mod_root, modifier_keys)


def _pp_price_keys(mod_root: Path) -> list[str]:
    prices_root = mod_root / "in_game" / "common" / "prices"
    if not prices_root.is_dir():
        return []

    keys: set[str] = set()
    pattern = re.compile(r"(?m)^\s*(pp_[A-Za-z0-9_]+_price)\s*=\s*\{")
    for path in sorted(prices_root.glob("pp_*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        keys.update(pattern.findall(text))
    return sorted(keys)


def _upsert_price_cost_modifier_types(mod_root: Path, modifier_keys: Sequence[str]) -> None:
    path = mod_root / PRICE_MODIFIER_TYPE_DEFINITIONS
    if path.is_file():
        text = path.read_text(encoding="utf-8-sig").rstrip()
    else:
        text = ""
        path.parent.mkdir(parents=True, exist_ok=True)

    text = _prune_stale_price_cost_modifier_blocks(text, set(modifier_keys)).rstrip()
    existing = _top_level_keys(text)
    missing = [key for key in modifier_keys if key not in existing]
    blocks = [_price_cost_modifier_type_block(key) for key in missing]
    updated = "\n\n".join(part for part in (text, "\n\n".join(blocks)) if part).rstrip() + "\n"
    _write_text_if_changed(path, updated, encoding="utf-8-sig")


def _prune_stale_price_cost_modifier_blocks(text: str, allowed_keys: set[str]) -> str:
    if not text:
        return text

    parts: list[str] = []
    last = 0
    pattern = re.compile(
        r"(?m)^\ufeff?(?P<key>pp_[A-Za-z0-9_]+_price_cost_modifier)\s*=\s*\{"
    )
    for match in pattern.finditer(text):
        block_end = _balanced_clausewitz_block_end(text, match.end() - 1)
        if block_end is None:
            continue
        if match.group("key") in allowed_keys:
            continue
        parts.append(text[last : match.start()])
        last = block_end

    if last == 0:
        return text

    parts.append(text[last:])
    return re.sub(r"\n{3,}", "\n\n", "".join(parts)).strip()


def _balanced_clausewitz_block_end(text: str, open_brace_index: int) -> int | None:
    depth = 0
    in_string = False
    index = open_brace_index
    while index < len(text):
        char = text[index]
        if in_string:
            if char == '"' and (index == 0 or text[index - 1] != "\\"):
                in_string = False
            index += 1
            continue
        if char == "#":
            next_newline = text.find("\n", index)
            if next_newline == -1:
                return None
            index = next_newline + 1
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return index + 1
        index += 1
    return None


def _price_cost_modifier_type_block(modifier_key: str) -> str:
    return "\n".join(
        (
            f"{modifier_key}={{",
            "\tcolor=bad",
            "\tpercent=yes",
            "\tgame_data={",
            "\t\tcategory=country",
            "\t}",
            "}",
        )
    )


def _write_price_cost_modifier_icons(mod_root: Path, modifier_keys: Sequence[str]) -> None:
    path = mod_root / PRICE_MODIFIER_ICONS
    path.parent.mkdir(parents=True, exist_ok=True)
    keys_defined_elsewhere = _modifier_icon_keys(mod_root, exclude=path)
    keys = [key for key in modifier_keys if key not in keys_defined_elsewhere]
    if not keys and not path.exists():
        return

    lines = [
        "# Prosper or Perish - generated building price cost modifier icons.",
        "# Generated from in_game/common/prices/pp_*.txt by the ppc finalizer.",
        "",
    ]
    for key in keys:
        lines.extend(
            (
                f"{key} = {{",
                '\tpositive = "gfx/interface/icons/modifier_types/_default.dds"',
                "}",
            )
        )
    _write_text_if_changed(path, "\n".join(lines).rstrip() + "\n", encoding="utf-8-sig")


def _prune_stale_price_cost_modifier_icons(mod_root: Path, allowed_keys: set[str]) -> None:
    icons_root = mod_root / "main_menu" / "common" / "modifier_icons"
    if not icons_root.is_dir():
        return

    for path in sorted(icons_root.glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        had_price_cost_modifier_asset = _has_price_cost_modifier_reference(text)
        updated = _prune_stale_price_cost_modifier_blocks(text, allowed_keys)
        if (
            had_price_cost_modifier_asset
            and not _top_level_keys(updated)
            and not _has_non_comment_text(updated)
        ):
            path.unlink()
            continue
        if updated != text:
            _write_text_if_changed(path, updated.rstrip() + "\n", encoding="utf-8-sig")


def _has_price_cost_modifier_reference(text: str) -> bool:
    return "price cost modifier" in text.lower() or bool(
        re.search(r"pp_[A-Za-z0-9_]+_price_cost_modifier", text)
    )


def _has_non_comment_text(text: str) -> bool:
    return any(
        stripped and not stripped.startswith("#")
        for stripped in (line.strip() for line in text.splitlines())
    )


def _modifier_icon_keys(mod_root: Path, *, exclude: Path) -> set[str]:
    icons_root = mod_root / "main_menu" / "common" / "modifier_icons"
    if not icons_root.is_dir():
        return set()

    keys: set[str] = set()
    for path in sorted(icons_root.glob("*.txt")):
        if path == exclude:
            continue
        keys.update(_top_level_keys(path.read_text(encoding="utf-8-sig")))
    return keys


def _append_missing_price_cost_modifier_localization(
    mod_root: Path,
    modifier_keys: Sequence[str],
) -> None:
    localization_root = mod_root / "main_menu" / "localization" / "english"
    localization_root.mkdir(parents=True, exist_ok=True)
    existing_name_keys: set[str] = set()
    existing_desc_keys: set[str] = set()
    for path in sorted(localization_root.glob("*.yml")):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        existing_name_keys.update(re.findall(r"(?m)^\s*MODIFIER_TYPE_NAME_([A-Za-z0-9_]+):", text))
        existing_desc_keys.update(re.findall(r"(?m)^\s*MODIFIER_TYPE_DESC_([A-Za-z0-9_]+):", text))

    target = mod_root / PRICE_MODIFIER_LOCALIZATION
    if target.is_file():
        text = _prune_stale_price_cost_modifier_localization_lines(
            target.read_text(encoding="utf-8-sig"),
            set(modifier_keys),
        ).rstrip()
        # the names this file holds are rewritten every build: a name typed by hand ("Tavern Cost") becomes the link
        text = re.sub(
            r'(?m)^(?P<lead>\s*MODIFIER_TYPE_NAME_(?P<key>pp_[A-Za-z0-9_]+_price_cost_modifier):).*$',
            lambda m: f'{m["lead"]} "{_price_cost_modifier_name(m["key"])}"' if m["key"] in modifier_keys else m[0],
            text,
        )
    else:
        text = "l_english:"

    lines: list[str] = []
    for modifier_key in modifier_keys:
        building_key = _price_cost_modifier_building(modifier_key)
        if modifier_key not in existing_desc_keys:
            lines.append(
                f'  MODIFIER_TYPE_DESC_{modifier_key}: "Affects the cost of building [ShowBuildingTypeName(\'{building_key}\')|e]."'
            )
        if modifier_key not in existing_name_keys:
            lines.append(f'  MODIFIER_TYPE_NAME_{modifier_key}: "{_price_cost_modifier_name(modifier_key)}"')

    if not lines:
        if target.is_file():
            _write_text_if_changed(target, text.rstrip() + "\n", encoding="utf-8-sig")
        return
    updated = text + "\n" + "\n".join(lines) + "\n"
    _write_text_if_changed(target, updated, encoding="utf-8-sig")


def _prune_stale_price_cost_modifier_localization_lines(text: str, allowed_keys: set[str]) -> str:
    if not text:
        return text

    pattern = re.compile(
        r"(?m)^\s*MODIFIER_TYPE_(?:DESC|NAME)_"
        r"(?P<key>pp_[A-Za-z0-9_]+_price_cost_modifier):.*(?:\n|$)"
    )
    updated = pattern.sub(
        lambda match: match.group(0) if match.group("key") in allowed_keys else "",
        text,
    )
    return re.sub(r"\n{3,}", "\n\n", updated).rstrip()


def _price_cost_modifier_building(modifier_key: str) -> str:
    return modifier_key.removeprefix("pp_").removesuffix("_price_cost_modifier")


def _price_cost_modifier_name(modifier_key: str) -> str:
    """``pp_<building>_price_cost_modifier`` -> "<building link> Cost": every building a text names is a link."""
    return f"[ShowBuildingTypeName('{_price_cost_modifier_building(modifier_key)}')|e] Cost"


def _top_level_keys(text: str) -> set[str]:
    return set(re.findall(r"(?m)^\ufeff?([A-Za-z0-9_]+)\s*=\s*\{", text))


def _ensure_constructor_text_boms(mod_root: Path) -> None:
    explicit_paths = {mod_root / relative_path for relative_path in BOM_TEXT_RELATIVE_PATHS}
    for path in sorted({*_iter_game_loaded_text_files(mod_root), *explicit_paths}):
        if path.is_file():
            if _is_setup_start_file(mod_root, path):
                _ensure_utf8_without_bom(path)
            else:
                _ensure_utf8_bom(path)


def _is_setup_start_file(mod_root: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(mod_root)
    except ValueError:
        return False
    parts = relative.parts
    from prosper_or_perish_constructor.setup_layout import SETUP_DIR

    return len(parts) > len(SETUP_DIR.parts) and parts[: len(SETUP_DIR.parts)] == SETUP_DIR.parts


def _iter_game_loaded_text_files(mod_root: Path) -> list[Path]:
    paths: list[Path] = []
    for root_name in GAME_LOADED_TEXT_ROOTS:
        root = mod_root / root_name
        if not root.is_dir():
            continue
        paths.extend(
            path
            for path in root.rglob("*")
            if path.is_file() and path.suffix.lower() in GAME_LOADED_TEXT_SUFFIXES
        )
    return paths


def _ensure_utf8_bom(path: Path) -> bool:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        payload = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
        text = payload.decode("cp1252", errors="replace")
    if raw.startswith(b"\xef\xbb\xbf") and text.encode("utf-8") == raw[3:]:
        return False
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        handle.write(text)
    return True


def _ensure_utf8_without_bom(path: Path) -> bool:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        payload = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
        text = payload.decode("cp1252", errors="replace")
    if not raw.startswith(b"\xef\xbb\xbf") and text.encode("utf-8") == raw:
        return False
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return True


def _mod_game_rule_setting_keys(mod_root: Path) -> set[str]:
    game_rules_root = mod_root / "main_menu" / "common" / "game_rules"
    if not game_rules_root.is_dir():
        return set()

    keys: set[str] = set()
    key_block = re.compile(r"^\s*(?P<key>[A-Za-z0-9_]+)\s*=\s*\{")
    for path in sorted(game_rules_root.glob("*.txt")):
        depth = 0
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            match = key_block.match(line)
            if match and depth == 1:
                keys.add(match.group("key"))
            depth += line.count("{") - line.count("}")
    return keys


def _default_eu5_user_data_root() -> Path:
    candidates: list[Path] = []
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        candidates.append(Path(user_profile) / "Documents" / "Paradox Interactive" / "Europa Universalis V")
    candidates.append(Path.home() / EU5_USER_DATA_SUFFIX)
    users_root = Path("/mnt/c/Users")
    if users_root.is_dir():
        candidates.extend(path / EU5_USER_DATA_SUFFIX for path in sorted(users_root.iterdir()))

    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def _remove_game_rule_settings_from_preset(preset: Path, setting_keys: set[str]) -> int:
    with preset.open("r", encoding="utf-8-sig", newline="") as handle:
        text = handle.read()

    removed = 0

    def replace_setting(match: re.Match[str]) -> str:
        nonlocal removed
        tokens = match.group("body").split()
        kept = [token for token in tokens if token not in setting_keys]
        removed += len(tokens) - len(kept)
        return f"{match.group('prefix')}{' '.join(kept)}{match.group('suffix')}"

    updated = re.sub(
        r"(?P<prefix>\bsetting\s*=\s*\{\s*)(?P<body>[^}]*)"
        r"(?P<suffix>\s*\})",
        replace_setting,
        text,
    )
    if updated != text:
        with preset.open("w", encoding="utf-8-sig", newline="") as handle:
            handle.write(updated)
    return removed


def _read_text_preserving_newlines(path: Path, *, encoding: str = "utf-8") -> str:
    with path.open("r", encoding=encoding, newline="") as handle:
        return handle.read()


def _write_text_if_changed(
    path: Path,
    text: str,
    *,
    encoding: str = "utf-8",
    newline: str | None = None,
) -> bool:
    wants_bom = encoding.replace("_", "-").lower() == "utf-8-sig"
    if path.exists():
        with path.open("r", encoding=encoding, newline=newline) as handle:
            existing = handle.read()
        has_required_bom = not wants_bom or path.read_bytes().startswith(b"\xef\xbb\xbf")
        if existing == text and has_required_bom:
            return False
    with path.open("w", encoding=encoding, newline=newline) as handle:
        handle.write(text)
    return True


def _analyze(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    result = _run(["eu5-orchestrator", "analyze", "--project", project, *extra], repo)
    if result != 0:
        return result
    return _publish_graph_examples(repo, [GOODS_FLOW_EXPLORER.name])


def _update_audit(
    args: argparse.Namespace,
    extra: Sequence[str],
    repo: Path,
    project: Path,
) -> int:
    if extra:
        raise SystemExit("update-audit does not accept extra arguments.")

    from prosper_or_perish_constructor.update_audit import run_update_audit

    output_dir = None if args.output_dir is None else _resolve_repo_relative_path(repo, args.output_dir)
    summary = run_update_audit(
        repo=repo,
        project=project,
        load_order_path=_resolve_repo_relative_path(repo, args.load_order),
        old_ref=args.old_ref,
        new_ref=args.new_ref,
        output_dir=output_dir,
    )
    print(f"dependencies={summary.dependency_count}", flush=True)
    print(
        "impacted="
        f"{summary.changed_count + summary.added_count + summary.removed_count} "
        f"(changed={summary.changed_count}, added={summary.added_count}, removed={summary.removed_count})",
        flush=True,
    )
    print(f"unchanged={summary.unchanged_count}", flush=True)
    if summary.missing_both_count:
        print(f"missing_both={summary.missing_both_count}", flush=True)
    if summary.warning_count:
        print(f"warnings={summary.warning_count}", flush=True)
    print(f"html={summary.index_html}", flush=True)
    print(f"changed_csv={summary.changed_csv}", flush=True)
    print(f"all_csv={summary.all_csv}", flush=True)
    print(f"changed_json={summary.changed_json}", flush=True)
    return 0


def _vanilla_pins(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("vanilla-pins does not accept extra arguments.")
    from eu5gameparser.load_order import LoadOrderConfig
    from prosper_or_perish_constructor import vanilla_pins
    from prosper_or_perish_constructor.update_audit import _project_mod_root

    load_order = _resolve_repo_relative_path(repo, args.load_order)
    game_root = LoadOrderConfig.load(load_order).vanilla_root / "game"
    current = vanilla_pins.current_pins(_project_mod_root(repo, project), game_root)
    pins_path = repo / vanilla_pins.PINS_PATH
    problems = vanilla_pins.pin_problems(current, vanilla_pins.load_pins(pins_path))
    for problem in problems:
        print(problem)
    if args.action == "record":
        vanilla_pins.write_pins(pins_path, current)
        print(f"vanilla pins: {len(current)} replaced blocks recorded in {pins_path}")
        return 0
    print(f"vanilla pins: {len(current)} replaced blocks, {len(problems)} to review")
    return 1 if problems else 0


def _output_modifiers(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("output-modifiers does not accept extra arguments.")

    goods, modifiers, ages = _load_output_modifier_inputs(
        profile=args.profile,
        load_order_path=_repo_path(repo, args.load_order),
    )
    rows = _cumulative_output_modifier_rows(
        goods,
        modifiers,
        ages,
        include_specific=args.include_specific,
    )
    print(_format_output_modifier_table(rows, ages), flush=True)
    return 0


def _province_food_sales_check(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("province-food-sales-check does not accept extra arguments.")
    if args.tolerance < 0:
        raise SystemExit("--tolerance must be >= 0.")

    inputs = _load_province_food_sales_check_inputs(
        profile=args.profile,
        load_order_path=_repo_path(repo, args.load_order),
        project=project,
    )
    report = _province_food_sales_check_report(inputs, tolerance=args.tolerance)
    print(_format_province_food_sales_check_report(report), flush=True)
    return 0 if not report["failures"] else 1


def _load_province_food_sales_check_inputs(
    *,
    profile: str,
    load_order_path: Path,
    project: Path,
) -> dict[str, Any]:
    from eu5gameparser.domain.defines import load_define_data
    from eu5gameparser.domain.location_ranks import load_location_rank_data
    from eu5gameparser.domain.static_modifiers import load_static_modifier_data

    static_data = load_static_modifier_data(profile=profile, load_order_path=load_order_path)
    rank_data = load_location_rank_data(profile=profile, load_order_path=load_order_path)
    define_data = load_define_data(profile=profile, load_order_path=load_order_path)
    growth_cap = define_data.numeric_value("NEconomy", "GROWTH_FROM_FOOD_MULTIPLIER_MAX")
    if growth_cap is None:
        raise SystemExit("Missing parsed define NEconomy.GROWTH_FROM_FOOD_MULTIPLIER_MAX.")

    static_values = {
        name: static_data.modifier_baseline(name, None, PROVINCE_FOOD_SALES_MODIFIER_KEY)
        for name in (
            "cheap_food_in_location",
            "expensive_food_in_location",
            "province_starving",
        )
    }
    # EU5 1.4 deleted the engine-scaled positive_province_food_growth modifier; the Surplus Sales leg rides the store
    # lever (stored_food.py): the Full Stores payload of [stored_food.full], applied at size = years above the pivot.
    static_values["stored_food"] = _province_food_sales_stored_food_per_year(project)
    rank_values = {
        name: rank_data.modifier_baseline(name, "rank_modifier", PROVINCE_FOOD_SALES_MODIFIER_KEY)
        for name in PROVINCE_FOOD_SALES_RANK_TARGETS
    }
    return {
        "growth_cap": float(growth_cap),
        "static": static_values,
        "ranks": rank_values,
        "profitability_rows": _load_province_food_sales_profitability_rows(
            project=project,
            profile=profile,
            load_order_path=load_order_path,
        ),
        "warnings": [
            *static_data.warnings,
            *rank_data.warnings,
            *define_data.warnings,
        ],
    }


def _province_food_sales_stored_food_per_year(project: Path) -> float:
    from prosper_or_perish_constructor import stored_food

    return dict(stored_food.load_config(project).full).get(PROVINCE_FOOD_SALES_MODIFIER_KEY, 0.0)


def _load_province_food_sales_profitability_rows(
    *,
    project: Path,
    profile: str,
    load_order_path: Path,
) -> list[dict[str, Any]]:
    from eu5_mod_orchestrator.adapters.building_pipeline import evaluate_building_blueprint_data
    from eu5_mod_orchestrator.adapters.parser import (
        load_balance_prices,
        load_food_cost_context,
        load_global_building_unlock_ages,
        load_global_unlock_ages,
        load_raw_material_goods,
        load_script_values,
    )
    from eu5_mod_orchestrator.config import load_project_config

    from prosper_or_perish_constructor import production_labour

    config = load_project_config(project)
    blueprint_path = config.accepted_blueprints_dir / PROVINCE_FOOD_SALES_PROFITABILITY_BLUEPRINT
    if not blueprint_path.is_file():
        raise SystemExit(f"Missing Province Food Sales profitability blueprint: {blueprint_path}")

    evaluation = evaluate_building_blueprint_data(
        blueprint_path,
        config,
        price_by_good={
            **production_labour.stockpile_base_prices(project, load_balance_prices(profile=profile, load_order_path=load_order_path)),
            **config.blueprint_evaluation.price_overrides,
        },
        raw_material_goods=load_raw_material_goods(
            profile=profile,
            load_order_path=load_order_path,
        ),
        script_values=load_script_values(profile=profile, load_order_path=load_order_path),
        global_unlock_age_by_method=load_global_unlock_ages(
            profile=profile,
            load_order_path=load_order_path,
        ),
        global_unlock_age_by_building=load_global_building_unlock_ages(
            profile=profile,
            load_order_path=load_order_path,
        ),
        food_cost_context=load_food_cost_context(profile=profile, load_order_path=load_order_path),
    )
    for method in evaluation.methods:
        if method.name == PROVINCE_FOOD_SALES_PROFITABILITY_METHOD:
            return _province_food_sales_profitability_rows_from_method(method)
    raise SystemExit(
        f"Missing Province Food Sales profitability method {PROVINCE_FOOD_SALES_PROFITABILITY_METHOD} "
        f"in {blueprint_path}"
    )


def _province_food_sales_profitability_rows_from_method(method: object) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for scenario in getattr(method, "food_cost_scenarios", ()):
        scenario_name = str(getattr(scenario, "scenario", ""))
        input_gold = _province_food_sales_float(getattr(scenario, "input_gold", None))
        output_gold = _province_food_sales_float(getattr(scenario, "output_gold", None))
        output_multiplier = _province_food_sales_float(getattr(scenario, "output_multiplier", None))
        actual_output_modifier = (
            output_multiplier - 1.0 if math.isfinite(output_multiplier) else math.nan
        )
        profit_gold = _province_food_sales_float(getattr(scenario, "profit_gold", None))
        worker_food_gold = _province_food_sales_float(getattr(scenario, "worker_food_gold", None))
        goods_input_gold = input_gold - worker_food_gold if math.isfinite(worker_food_gold) else math.nan
        base_output_gold = (
            output_gold / output_multiplier
            if math.isfinite(output_gold)
            and math.isfinite(output_multiplier)
            and output_multiplier > 0.0
            else math.nan
        )
        required_output_multiplier = (
            input_gold / base_output_gold
            if math.isfinite(input_gold)
            and math.isfinite(base_output_gold)
            and base_output_gold > 0.0
            else math.nan
        )
        required_output_modifier = required_output_multiplier - 1.0
        rows.append(
            {
                "scenario": scenario_name,
                "food_price": _province_food_sales_scenario_price_label(scenario_name),
                "input_gold": input_gold,
                "goods_input_gold": goods_input_gold,
                "worker_food_gold": worker_food_gold,
                "base_output_gold": base_output_gold,
                "required_output_modifier": required_output_modifier,
                "actual_output_modifier": actual_output_modifier,
                "modifier_margin": actual_output_modifier - required_output_modifier,
                "output_gold": output_gold,
                "profit_gold": profit_gold,
                "profitable": math.isfinite(profit_gold) and profit_gold >= 0.0,
            }
        )
    return rows


def _province_food_sales_rank_profitability_rows(
    rank_rows: Sequence[Mapping[str, Any]],
    profitability_rows: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    base_row = next(
        (row for row in profitability_rows if row.get("scenario") == "base_100"),
        None,
    )
    if base_row is None:
        return []

    input_gold = _province_food_sales_float(base_row.get("input_gold"))
    goods_input_gold = _province_food_sales_float(base_row.get("goods_input_gold"))
    base_output_gold = _province_food_sales_float(base_row.get("base_output_gold"))
    if not math.isfinite(base_output_gold):
        return []

    rows: list[dict[str, Any]] = []
    for row in rank_rows:
        modifier = _province_food_sales_float(row.get("base_full_storage"))
        output_gold = base_output_gold * (1.0 + modifier)
        profit_gold = output_gold - input_gold if math.isfinite(input_gold) else math.nan
        profit_ex_food = (
            output_gold - goods_input_gold
            if math.isfinite(goods_input_gold)
            else math.nan
        )
        rows.append(
            {
                "rank": row.get("rank"),
                "modifier": modifier,
                "output_gold": output_gold,
                "profit_gold": profit_gold,
                "profit_ex_food": profit_ex_food,
                "profitable": math.isfinite(profit_gold) and profit_gold >= 0.0,
            }
        )
    return rows


def _province_food_sales_scenario_price_label(scenario: str) -> str:
    return {
        "cheap_50": "50%",
        "base_100": "100%",
        "expensive_150": "150%",
    }.get(scenario, scenario)


def _province_food_sales_solve_component_target(
    *,
    total_modifier: float,
    known_modifiers: Sequence[float],
) -> float:
    total = _province_food_sales_float(total_modifier)
    if not math.isfinite(total):
        return math.nan

    known_total = 0.0
    for modifier in known_modifiers:
        value = _province_food_sales_float(modifier)
        if not math.isfinite(value):
            return math.nan
        known_total += value
    return total - known_total


def _province_food_sales_storage_full_target_for_edge(
    edge: tuple[str, str, str, str],
    *,
    matrix_targets: Mapping[tuple[str, str, str, str], float],
    rank_targets: Mapping[str, float],
    price_targets: Mapping[str, float],
    starving_targets: Mapping[str, float],
) -> float:
    rank, price, storage, starving = edge
    if storage != "full":
        raise ValueError("storage target edge must use full storage")
    return _province_food_sales_solve_component_target(
        total_modifier=_province_food_sales_float(matrix_targets.get(edge)),
        known_modifiers=(
            _province_food_sales_float(rank_targets.get(rank)),
            _province_food_sales_float(price_targets.get(price)),
            _province_food_sales_float(starving_targets.get(starving)),
        ),
    )


def _province_food_sales_storage_raw_target_for_edge(
    edge: tuple[str, str, str, str],
    *,
    growth_cap: float,
    matrix_targets: Mapping[tuple[str, str, str, str], float],
    rank_targets: Mapping[str, float],
    price_targets: Mapping[str, float],
    starving_targets: Mapping[str, float],
) -> float:
    cap = _province_food_sales_float(growth_cap)
    if not math.isfinite(cap) or cap == 0.0:
        return math.nan
    return _province_food_sales_storage_full_target_for_edge(
        edge,
        matrix_targets=matrix_targets,
        rank_targets=rank_targets,
        price_targets=price_targets,
        starving_targets=starving_targets,
    ) / cap


def _province_food_sales_check_report(
    inputs: Mapping[str, Any],
    *,
    tolerance: float,
) -> dict[str, Any]:
    static_values = dict(inputs.get("static") or {})
    rank_values = dict(inputs.get("ranks") or {})
    growth_cap = _province_food_sales_float(inputs.get("growth_cap"))
    storage_raw = _province_food_sales_float(static_values.get("stored_food"))
    cheap_raw = _province_food_sales_float(static_values.get("cheap_food_in_location"))
    expensive_raw = _province_food_sales_float(static_values.get("expensive_food_in_location"))
    starving = _province_food_sales_float(static_values.get("province_starving"))

    component_rows: list[dict[str, Any]] = []
    component_rows.append(
        _province_food_sales_check_row(
            "growth storage cap",
            growth_cap,
            PROVINCE_FOOD_SALES_GROWTH_CAP_TARGET,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "cheap raw modifier",
            cheap_raw,
            PROVINCE_FOOD_SALES_STATIC_TARGETS["cheap_food_in_location"],
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "cheap cap effect (food price 0x)",
            cheap_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE,
            PROVINCE_FOOD_SALES_CHEAP_CAP_TARGET,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "cheap scenario effect (food price 50%)",
            cheap_raw * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
            PROVINCE_FOOD_SALES_STATIC_TARGETS["cheap_food_in_location"]
            * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row("base scenario effect (food price 100%)", 0.0, 0.0, tolerance)
    )
    component_rows.append(
        _province_food_sales_check_row(
            "expensive scenario effect (food price 150%)",
            expensive_raw * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
            PROVINCE_FOOD_SALES_STATIC_TARGETS["expensive_food_in_location"]
            * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "expensive cap effect (food price 2x)",
            expensive_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE,
            PROVINCE_FOOD_SALES_EXPENSIVE_CAP_TARGET,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "expensive raw modifier",
            expensive_raw,
            PROVINCE_FOOD_SALES_STATIC_TARGETS["expensive_food_in_location"],
            tolerance,
        )
    )
    storage_full_target = _province_food_sales_storage_full_target_for_edge(
        PROVINCE_FOOD_SALES_STORAGE_TARGET_EDGE,
        matrix_targets=PROVINCE_FOOD_SALES_MATRIX_TARGETS,
        rank_targets=PROVINCE_FOOD_SALES_RANK_TARGETS,
        price_targets=PROVINCE_FOOD_SALES_EDGE_PRICE_TARGETS,
        starving_targets=PROVINCE_FOOD_SALES_EDGE_STARVING_TARGETS,
    )
    storage_raw_target = _province_food_sales_storage_raw_target_for_edge(
        PROVINCE_FOOD_SALES_STORAGE_TARGET_EDGE,
        growth_cap=growth_cap,
        matrix_targets=PROVINCE_FOOD_SALES_MATRIX_TARGETS,
        rank_targets=PROVINCE_FOOD_SALES_RANK_TARGETS,
        price_targets=PROVINCE_FOOD_SALES_EDGE_PRICE_TARGETS,
        starving_targets=PROVINCE_FOOD_SALES_EDGE_STARVING_TARGETS,
    )
    component_rows.append(
        _province_food_sales_check_row(
            "stored-food raw modifier",
            storage_raw,
            storage_raw_target,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "stored-food full effect",
            storage_raw * growth_cap,
            storage_full_target,
            tolerance,
        )
    )
    component_rows.append(
        _province_food_sales_check_row(
            "starving boost",
            starving,
            PROVINCE_FOOD_SALES_STARVING_TARGET,
            tolerance,
        )
    )
    for rank, target in PROVINCE_FOOD_SALES_RANK_TARGETS.items():
        component_rows.append(
            _province_food_sales_check_row(
                f"rank baseline {rank}",
                _province_food_sales_float(rank_values.get(rank)),
                target,
                tolerance,
            )
        )

    price_rows = [
        {
            "scenario": "cheap_50",
            "modifier": cheap_raw * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
        },
        {"scenario": "base_100", "modifier": 0.0},
        {
            "scenario": "expensive_150",
            "modifier": expensive_raw * PROVINCE_FOOD_SALES_PRICE_SCENARIO_SCALE,
        },
        {"scenario": "cheap_cap_0x", "modifier": cheap_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE},
        {
            "scenario": "expensive_cap_2x",
            "modifier": expensive_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE,
        },
    ]
    for row in price_rows:
        row["output_multiplier"] = 1.0 + row["modifier"]

    storage_full = storage_raw * growth_cap
    cheap_cap = cheap_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE
    expensive_cap = expensive_raw * PROVINCE_FOOD_SALES_PRICE_CAP_SCALE
    profitability_rows = list(inputs.get("profitability_rows") or [])
    rank_rows = []
    for rank in PROVINCE_FOOD_SALES_RANK_TARGETS:
        baseline = _province_food_sales_float(rank_values.get(rank))
        rank_rows.append(
            {
                "rank": rank,
                "base_full_storage": baseline + storage_full,
                "cheap_cap_full_storage": baseline + cheap_cap + storage_full,
                "expensive_cap_empty": baseline + expensive_cap,
                "expensive_cap_starving": baseline + expensive_cap + starving,
            }
        )

    edge_price_rows = [
        {"price": "cheap_cap_0x", "modifier": cheap_cap},
        {"price": "base_100", "modifier": 0.0},
        {"price": "expensive_cap_2x", "modifier": expensive_cap},
    ]
    edge_storage_rows = [
        {"storage": "empty", "modifier": 0.0},
        {"storage": "full", "modifier": storage_full},
    ]
    edge_starving_rows = [
        {"starving": "no", "modifier": 0.0},
        {"starving": "yes", "modifier": starving},
    ]
    matrix_rows = []
    for rank in PROVINCE_FOOD_SALES_RANK_TARGETS:
        rank_modifier = _province_food_sales_float(rank_values.get(rank))
        for price_row in edge_price_rows:
            for storage_row in edge_storage_rows:
                for starving_row in edge_starving_rows:
                    total_modifier = (
                        rank_modifier
                        + price_row["modifier"]
                        + storage_row["modifier"]
                        + starving_row["modifier"]
                    )
                    matrix_rows.append(
                        {
                            "rank": rank,
                            "price": price_row["price"],
                            "storage": storage_row["storage"],
                            "starving": starving_row["starving"],
                            "rank_modifier": rank_modifier,
                            "price_modifier": price_row["modifier"],
                            "storage_modifier": storage_row["modifier"],
                            "starving_modifier": starving_row["modifier"],
                            "total_modifier": total_modifier,
                            "in_band": (
                                PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MIN - tolerance
                                <= total_modifier
                                <= PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MAX + tolerance
                            ),
                            "output_multiplier": 1.0 + total_modifier,
                        }
                    )

    matrix_by_key = {
        (
            str(row["rank"]),
            str(row["price"]),
            str(row["storage"]),
            str(row["starving"]),
        ): row
        for row in matrix_rows
    }
    for key, target in PROVINCE_FOOD_SALES_MATRIX_TARGETS.items():
        row = matrix_by_key.get(key)
        parsed = math.nan if row is None else _province_food_sales_float(row["total_modifier"])
        component_rows.append(
            _province_food_sales_check_row(
                f"matrix {' '.join(key)} total",
                parsed,
                target,
                tolerance,
            )
        )

    matrix_band_failures = [row for row in matrix_rows if not row["in_band"]]
    failures = [
        *[row for row in component_rows if not row["ok"]],
        *matrix_band_failures,
    ]
    return {
        "growth_cap": growth_cap,
        "component_rows": component_rows,
        "price_rows": price_rows,
        "rank_rows": rank_rows,
        "matrix_rows": matrix_rows,
        "profitability_rows": profitability_rows,
        "rank_profitability_rows": _province_food_sales_rank_profitability_rows(
            rank_rows,
            profitability_rows,
        ),
        "matrix_band_failures": matrix_band_failures,
        "failures": failures,
        "warnings": list(inputs.get("warnings") or []),
    }


def _province_food_sales_check_row(
    name: str,
    parsed: float,
    target: float,
    tolerance: float,
) -> dict[str, Any]:
    delta = parsed - target
    ok = math.isfinite(parsed) and math.isfinite(target) and abs(delta) <= tolerance
    return {
        "name": name,
        "parsed": parsed,
        "target": target,
        "delta": delta,
        "ok": ok,
    }


def _province_food_sales_float(value: object) -> float:
    if isinstance(value, bool) or value is None:
        return math.nan
    try:
        number = float(value)
    except (TypeError, ValueError):
        return math.nan
    return number if math.isfinite(number) else math.nan


def _format_province_food_sales_check_report(report: Mapping[str, Any]) -> str:
    lines = ["Province Food Sales parsed edge check"]
    warnings = list(report.get("warnings") or [])
    if warnings:
        lines.append(f"parser_warnings={len(warnings)}")
    lines.append("")
    lines.append("component checks:")
    component_rows = list(report.get("component_rows") or [])
    name_width = max(len("check"), *(len(str(row["name"])) for row in component_rows))
    lines.append(
        "  ".join(
            [
                "check".ljust(name_width),
                "parsed".rjust(8),
                "target".rjust(8),
                "delta".rjust(8),
                "status",
            ]
        )
    )
    lines.append(
        "  ".join(
            [
                "-" * name_width,
                "-" * 8,
                "-" * 8,
                "-" * 8,
                "------",
            ]
        )
    )
    for row in component_rows:
        lines.append(
            "  ".join(
                [
                    str(row["name"]).ljust(name_width),
                    _format_province_food_sales_value(row["parsed"]).rjust(8),
                    _format_province_food_sales_value(row["target"]).rjust(8),
                    _format_province_food_sales_value(row["delta"]).rjust(8),
                    "ok" if row["ok"] else "FAIL",
                ]
            )
        )

    lines.append("")
    lines.append("price scenario output modifiers and multipliers:")
    lines.append("scenario           modifier  output_mult")
    lines.append("-----------------  --------  -------------")
    for row in report.get("price_rows") or []:
        lines.append(
            "  ".join(
                [
                    str(row["scenario"]).ljust(17),
                    _format_province_food_sales_value(row["modifier"]).rjust(8),
                    f"{row['output_multiplier']:.3f}".rjust(11),
                ]
            )
        )

    lines.append("")
    lines.append("rank edge totals:")
    lines.append(
        "rank              base+stored  cheap_cap+stored  expensive_cap  expensive_cap+starving"
    )
    lines.append(
        "----------------  -----------  ----------------  -------------  ----------------------"
    )
    for row in report.get("rank_rows") or []:
        lines.append(
            "  ".join(
                [
                    str(row["rank"]).ljust(16),
                    _format_province_food_sales_value(row["base_full_storage"]).rjust(11),
                    _format_province_food_sales_value(row["cheap_cap_full_storage"]).rjust(16),
                    _format_province_food_sales_value(row["expensive_cap_empty"]).rjust(13),
                    _format_province_food_sales_value(row["expensive_cap_starving"]).rjust(22),
                ]
            )
        )

    profitability_rows = list(report.get("profitability_rows") or [])
    if profitability_rows:
        lines.append("")
        lines.append("Tavern/Victualling Yard base-condition profitability:")
        lines.append(
            "scenario       food_price  input  base_out  req_mod  actual_mod  margin_mod  output  profit  status"
        )
        lines.append(
            "-------------  ----------  -----  --------  -------  ----------  ----------  ------  ------  ------"
        )
        for row in profitability_rows:
            lines.append(
                "  ".join(
                    [
                        str(row["scenario"]).ljust(13),
                        str(row["food_price"]).rjust(10),
                        _format_province_food_sales_unsigned(row["input_gold"]).rjust(5),
                        _format_province_food_sales_unsigned(row["base_output_gold"]).rjust(8),
                        _format_province_food_sales_value(row["required_output_modifier"]).rjust(7),
                        _format_province_food_sales_value(row["actual_output_modifier"]).rjust(10),
                        _format_province_food_sales_value(row["modifier_margin"]).rjust(10),
                        _format_province_food_sales_unsigned(row["output_gold"]).rjust(6),
                        _format_province_food_sales_value(row["profit_gold"]).rjust(6),
                        "profit" if row["profitable"] else "loss",
                    ]
                )
            )

    rank_profitability_rows = list(report.get("rank_profitability_rows") or [])
    if rank_profitability_rows:
        lines.append("")
        lines.append("Tavern/Victualling Yard base price + full storage profitability by rank:")
        lines.append("rank              total_mod  output  profit  profit_ex_food  status")
        lines.append("----------------  ---------  ------  ------  --------------  ------")
        for row in rank_profitability_rows:
            lines.append(
                "  ".join(
                    [
                        str(row["rank"]).ljust(16),
                        _format_province_food_sales_value(row["modifier"]).rjust(9),
                        _format_province_food_sales_unsigned(row["output_gold"]).rjust(6),
                        _format_province_food_sales_value(row["profit_gold"]).rjust(6),
                        _format_province_food_sales_value(row["profit_ex_food"]).rjust(14),
                        "profit" if row["profitable"] else "loss",
                    ]
                )
            )

    matrix_rows = list(report.get("matrix_rows") or [])
    lines.append("")
    lines.append(f"full edge matrix ({len(matrix_rows)} rows):")
    lines.append(
        "rank              price             storage  starving  rank_mod  price_mod  storage_mod  starving_mod  total_mod  output_mult  status"
    )
    lines.append(
        "----------------  ----------------  -------  --------  --------  ---------  -----------  ------------  ---------  -----------  ------"
    )
    for row in matrix_rows:
        lines.append(
            "  ".join(
                [
                    str(row["rank"]).ljust(16),
                    str(row["price"]).ljust(16),
                    str(row["storage"]).ljust(7),
                    str(row["starving"]).ljust(8),
                    _format_province_food_sales_value(row["rank_modifier"]).rjust(8),
                    _format_province_food_sales_value(row["price_modifier"]).rjust(9),
                    _format_province_food_sales_value(row["storage_modifier"]).rjust(11),
                    _format_province_food_sales_value(row["starving_modifier"]).rjust(12),
                    _format_province_food_sales_value(row["total_modifier"]).rjust(9),
                    f"{row['output_multiplier']:.3f}".rjust(11),
                    "ok" if row["in_band"] else "FAIL",
                ]
            )
        )

    matrix_band_failures = list(report.get("matrix_band_failures") or [])
    if matrix_band_failures:
        lines.append("")
        lines.append(
            "matrix band failures: "
            f"{len(matrix_band_failures)} rows outside "
            f"[{PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MIN:+.3f}, "
            f"{PROVINCE_FOOD_SALES_TOTAL_MODIFIER_MAX:+.3f}]"
        )

    failures = list(report.get("failures") or [])
    lines.append("")
    if failures:
        lines.append(f"result=fail failures={len(failures)}")
    else:
        lines.append("result=ok")
    return "\n".join(lines)


def _format_province_food_sales_value(value: object) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "nan"
    if not math.isfinite(number):
        return "nan"
    if abs(number) < 0.0000000001:
        number = 0.0
    return f"{number:+.3f}"


def _format_province_food_sales_unsigned(value: object) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "nan"
    if not math.isfinite(number):
        return "nan"
    if abs(number) < 0.0000000001:
        number = 0.0
    return f"{number:.3f}"


def _load_output_modifier_inputs(
    *,
    profile: str,
    load_order_path: Path,
) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    from eu5gameparser.domain.advancements import load_advancement_data
    from eu5gameparser.domain.availability import AGE_ORDER
    from eu5gameparser.domain.goods import load_goods_data

    goods_data = load_goods_data(profile=profile, load_order_path=load_order_path)
    advancement_data = load_advancement_data(profile=profile, load_order_path=load_order_path)
    goods = sorted(str(row["name"]) for row in goods_data.goods.to_dicts())
    modifiers = _output_modifier_entries(advancement_data.advancements.to_dicts(), list(AGE_ORDER))
    return goods, modifiers, list(AGE_ORDER)


def _output_modifier_entries(
    advancement_rows: Sequence[dict[str, Any]],
    ages: Sequence[str],
) -> list[dict[str, Any]]:
    age_set = set(ages)
    entries: list[dict[str, Any]] = []
    for row in advancement_rows:
        age = row.get("age")
        if age not in age_set:
            continue
        try:
            modifiers = json.loads(row.get("modifiers") or "{}")
        except json.JSONDecodeError:
            continue
        for key, value in modifiers.items():
            if not key.startswith("global_") or not key.endswith("_output_modifier"):
                continue
            if not isinstance(value, int | float) or isinstance(value, bool):
                continue
            entries.append(
                {
                    "good": key.removeprefix("global_").removesuffix("_output_modifier"),
                    "age": age,
                    "value": float(value),
                    "has_potential": bool(row.get("has_potential")),
                }
            )
    return entries


def _cumulative_output_modifier_rows(
    goods: Sequence[str],
    modifiers: Sequence[dict[str, Any]],
    ages: Sequence[str],
    *,
    include_specific: bool,
) -> list[dict[str, Any]]:
    totals = {good: {age: 0.0 for age in ages} for good in goods}
    known_goods = set(goods)
    age_set = set(ages)
    for modifier in modifiers:
        good = str(modifier.get("good") or "")
        age = str(modifier.get("age") or "")
        if not good or age not in age_set:
            continue
        if modifier.get("has_potential") and not include_specific:
            continue
        if good not in totals:
            totals[good] = {known_age: 0.0 for known_age in ages}
            known_goods.add(good)
        totals[good][age] += float(modifier.get("value") or 0.0)

    rows: list[dict[str, Any]] = []
    for good in sorted(known_goods):
        cumulative = 0.0
        row_values: dict[str, float] = {}
        for age in ages:
            cumulative += totals[good][age]
            row_values[age] = cumulative
        rows.append({"good": good, "values": row_values})

    last_age = ages[-1]
    return sorted(rows, key=lambda row: (-row["values"][last_age], row["good"]))


def _format_output_modifier_table(rows: Sequence[dict[str, Any]], ages: Sequence[str]) -> str:
    headers = ["good", *ages]
    formatted_rows = [
        [str(row["good"]), *[_format_modifier_total(row["values"][age]) for age in ages]]
        for row in rows
    ]
    widths = [
        max(len(header), *(len(row[index]) for row in formatted_rows))
        for index, header in enumerate(headers)
    ]
    lines = [
        "  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)),
        "  ".join("-" * width for width in widths),
    ]
    lines.extend(
        "  ".join(value.ljust(widths[index]) for index, value in enumerate(row))
        for row in formatted_rows
    )
    return "\n".join(lines)


def _format_modifier_total(value: float) -> str:
    if abs(value) < 0.0000000001:
        value = 0.0
    return f"{value:.2f}"


def _production_throughput(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("production-throughput does not accept extra arguments.")

    goods, methods, ages = _load_production_throughput_inputs(
        profile=args.profile,
        load_order_path=_repo_path(repo, args.load_order),
        include_specific=args.include_specific,
    )
    rows = _production_throughput_rows(
        goods,
        methods,
        ages,
        include_specific=args.include_specific,
    )
    print(_format_production_throughput_table(rows, ages), flush=True)
    return 0


def _load_production_throughput_inputs(
    *,
    profile: str,
    load_order_path: Path,
    include_specific: bool,
) -> tuple[list[str], list[dict[str, Any]], list[str]]:
    from eu5gameparser.domain.availability import AGE_ORDER, annotate_building_data_availability
    from eu5gameparser.domain.eu5 import load_eu5_data

    data = load_eu5_data(profile=profile, load_order_path=load_order_path)
    annotated = annotate_building_data_availability(
        data.building_data,
        data.advancements,
        include_specific_unlocks=include_specific,
    )
    from prosper_or_perish_constructor.location_methods import gated_method_names

    goods = sorted(str(row["name"]) for row in data.goods.to_dicts())
    # a location-gated method runs only where its gate holds (location_methods.py): throughput outside every gate
    gated = gated_method_names(profile, load_order_path)
    methods = [row for row in annotated.production_methods.to_dicts() if row["name"] not in gated]
    return goods, methods, list(AGE_ORDER)


def _production_throughput_rows(
    goods: Sequence[str],
    methods: Sequence[dict[str, Any]],
    ages: Sequence[str],
    *,
    include_specific: bool,
) -> list[dict[str, Any]]:
    age_index = {age: index for index, age in enumerate(ages)}
    known_goods = {str(good) for good in goods if str(good)}
    values = {good: {age: 0.0 for age in ages} for good in known_goods}

    for age in ages:
        building_slots: dict[tuple[str, str], dict[object, tuple[float, str]]] = {}
        for method in methods:
            good = str(method.get("produced") or "")
            building = str(method.get("building") or "")
            if not good or not building:
                continue
            if not _production_method_available_by_age(
                method,
                age,
                age_index,
                include_specific=include_specific,
            ):
                continue
            throughput = _production_method_throughput(method)
            if throughput is None:
                continue

            known_goods.add(good)
            values.setdefault(good, {known_age: 0.0 for known_age in ages})
            slot = _production_method_slot(method)
            method_name = str(method.get("name") or "")
            slots = building_slots.setdefault((good, building), {})
            existing = slots.get(slot)
            if (
                existing is None
                or throughput > existing[0]
                or (throughput == existing[0] and method_name < existing[1])
            ):
                slots[slot] = (throughput, method_name)

        best_by_good: dict[str, tuple[float, str]] = {}
        for (good, building), slots in building_slots.items():
            total = sum(throughput for throughput, _name in slots.values())
            existing = best_by_good.get(good)
            if (
                existing is None
                or total > existing[0]
                or (total == existing[0] and building < existing[1])
            ):
                best_by_good[good] = (total, building)

        for good, (total, _building) in best_by_good.items():
            values[good][age] = total

    rows = [{"good": good, "values": values[good]} for good in sorted(known_goods)]
    last_age = ages[-1]
    return sorted(rows, key=lambda row: (-row["values"][last_age], row["good"]))


def _production_method_available_by_age(
    method: dict[str, Any],
    age: str,
    age_index: dict[str, int],
    *,
    include_specific: bool,
) -> bool:
    kind = str(
        method.get("effective_availability_kind")
        or method.get("availability_kind")
        or ""
    )
    if kind == "available_by_default":
        return True
    if kind == "specific_only" and not include_specific:
        return False

    unlock_age = method.get("effective_unlock_age")
    if unlock_age is None:
        unlock_age = method.get("unlock_age")
    unlock_index = age_index.get(str(unlock_age))
    current_index = age_index.get(age)
    return unlock_index is not None and current_index is not None and unlock_index <= current_index


def _production_method_throughput(method: dict[str, Any]) -> float | None:
    if not method.get("input_goods") or not method.get("input_amounts"):
        return None

    input_cost = _positive_float(method.get("input_cost"))
    output_value = _positive_float(method.get("output_value"))
    if input_cost is None or output_value is None:
        return None
    return input_cost + output_value


def _positive_float(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number <= 0.0:
        return None
    return number


def _production_method_slot(method: dict[str, Any]) -> object:
    slot = method.get("production_method_group_index")
    if slot is not None:
        return slot
    return method.get("production_method_group") or "__slotless__"


def _format_production_throughput_table(
    rows: Sequence[dict[str, Any]], ages: Sequence[str]
) -> str:
    return _format_output_modifier_table(rows, ages)


def _production_profit(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("production-profit does not accept extra arguments.")

    from prosper_or_perish_constructor.production_profit import (
        convert_vanilla_production_stubs,
        import_missing_production_buildings,
        production_profit_report,
    )

    load_order_path = _repo_path(repo, args.load_order)
    if args.write_blueprints or getattr(args, "import_missing", False):
        from prosper_or_perish_constructor.building_scaling import load_building_scaling_config

        scaling = load_building_scaling_config(project)
        burgher_employment_size = float(scaling.burgher_building_employment_size)
        if getattr(args, "import_missing", False):
            results = import_missing_production_buildings(
                repo,
                profile=args.profile,
                vanilla_profile=args.vanilla_profile,
                load_order_path=load_order_path,
                dry_run=args.dry_run,
                burgher_employment_size=burgher_employment_size,
            )
            changed = sum(1 for result in results if result.changed)
            mode = "dry_run" if args.dry_run else "written"
            print(
                f"imported_blueprints={len(results)} changed={changed} mode={mode}",
                flush=True,
            )
            if not results:
                print("  none", flush=True)
            for result in results:
                relative = result.path.relative_to(repo)
                state = "changed" if result.changed else "unchanged"
                print(
                    f"  {result.building}: {relative} "
                    f"slots={result.slot_count} methods={result.method_count} {state}",
                    flush=True,
                )
            if not args.write_blueprints:
                return 0
        results = convert_vanilla_production_stubs(
            repo,
            profile=args.profile,
            vanilla_profile=args.vanilla_profile,
            load_order_path=load_order_path,
            dry_run=args.dry_run,
            burgher_employment_size=burgher_employment_size,
        )
        changed = sum(1 for result in results if result.changed)
        mode = "dry_run" if args.dry_run else "written"
        print(
            f"converted_blueprints={len(results)} changed={changed} mode={mode}",
            flush=True,
        )
        for result in results:
            relative = result.path.relative_to(repo)
            state = "changed" if result.changed else "unchanged"
            print(
                f"  {result.building}: {relative} "
                f"slots={result.slot_count} methods={result.method_count} {state}",
                flush=True,
            )
        return 0

    print(
        production_profit_report(
            repo,
            profile=args.profile,
            vanilla_profile=args.vanilla_profile,
            load_order_path=load_order_path,
            include_specific=args.include_specific,
        ),
        flush=True,
    )
    return 0


def _savegame(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    save_args: list[str | os.PathLike[str]] = []
    if not _has_option(extra, "--save") and not _has_option(extra, "--save-dir"):
        save_args.extend(["--save-dir", _resolve_save_dir(repo, None)])
    result = _run(["eu5-orchestrator", "savegame", "--project", project, *save_args, *extra], repo)
    if result != 0:
        return result
    return _publish_graph_examples(repo, [SAVEGAME_EXPLORER.name])


def _report(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("report does not accept extra arguments.")
    if (args.pin is not None or args.unpin) and not args.publish:
        raise SystemExit("--pin and --unpin need --publish.")
    pin = args.pin.strip() if args.pin is not None else None
    if pin == "":
        raise SystemExit("--pin needs a label, e.g. --pin 0.10.")
    from prosper_or_perish_constructor import run_report

    with project.open("rb") as handle:
        settings = tomllib.load(handle).get("report", {})
    # the latest-run site takes every publish; the preview site only the kept ones (a pin, its removal, a keep count)
    latest = pin is None and not args.unpin and args.keep is None
    preview_repo = settings.get("site_repo", run_report.DEFAULT_SITE_REPO)
    if latest:
        site_repo = args.site_repo or settings.get("latest_site_repo", run_report.DEFAULT_LATEST_SITE_REPO)
    else:
        site_repo = args.site_repo or preview_repo
    keep = args.keep if args.keep is not None else int(settings.get("keep", 0))
    if args.create_site:
        if latest:
            run_report.create_site_repo(site_repo, description="Prosper or Perish: the latest observer-run report")
        else:
            run_report.create_site_repo(site_repo)
        owner, name = site_repo.split("/", 1)
        print(f"created {site_repo}; GitHub Pages will serve https://{owner.lower()}.github.io/{name}/", flush=True)
        if not args.publish:
            return 0

    dataset = _repo_path(repo, args.dataset)
    out_root = _repo_path(repo, args.out)
    playthrough = args.playthrough or run_report.latest_playthrough(dataset)
    report_dir = out_root / playthrough
    if args.no_build:
        if not (report_dir / "report.json").is_file():
            raise SystemExit(f"no report in {report_dir}; run `ppc report` first")
    else:
        page = run_report.build_report(
            repo, project, dataset=dataset, out_root=out_root, playthrough=playthrough, width=args.width, fps=args.fps
        )
        print(f"open: {page}", flush=True)
    if not args.publish:
        return 0

    work_root = repo / "artifacts" / "report_site"
    if latest:
        owner, name = preview_repo.split("/", 1)
        plan = run_report.prepare_latest_publish(
            report_dir, site_repo=site_repo, work_root=work_root, examples_url=f"https://{owner.lower()}.github.io/{name}/runs/"
        )
        print(f"site {site_repo} -> {plan.url} (this run only)", flush=True)
        if not args.yes:
            print("dry run: nothing was pushed. Add --yes to make this public.", flush=True)
            return 0
        run_report.push_publish(plan)
        print(f"published: {plan.url}{plan.added}/ (GitHub Pages needs about a minute)", flush=True)
        return 0
    latest_repo = settings.get("latest_site_repo", run_report.DEFAULT_LATEST_SITE_REPO)
    owner, name = latest_repo.split("/", 1)
    plan = run_report.prepare_publish(
        report_dir, site_repo=site_repo, work_root=work_root, keep=keep, pin=pin, unpin=args.unpin,
        latest_url=f"https://{owner.lower()}.github.io/{name}/",
    )
    print(f"site {site_repo} -> {plan.url}", flush=True)
    for run in plan.runs:
        marker = "+" if run["playthrough_id"] == plan.added else " "
        pinned = f" [pinned {run['pinned']}]" if run.get("pinned") else ""
        print(f"  {marker} {run['name']} ({run['years'][0]}-{run['years'][1]}, {run['saves']} saves){pinned}", flush=True)
    for dropped in plan.dropped:
        print(f"  - {dropped} (removed: only the newest {keep} unpinned runs stay online)", flush=True)
    if not args.yes:
        print("dry run: nothing was pushed. Add --yes to make this public.", flush=True)
        return 0
    run_report.push_publish(plan)
    print(f"published: {plan.url}runs/{plan.added}/ (GitHub Pages may take a minute to update)", flush=True)
    return 0


def _plan_report(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("plan-report does not accept extra arguments.")
    from datetime import date

    from prosper_or_perish_constructor import construction_plan
    from prosper_or_perish_constructor import plan_test_report as ptr
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    save_dir = _resolve_save_dir(repo, None)

    def resolve(name: str) -> Path:
        path = Path(name).expanduser()
        if path.is_file():
            return path
        candidate = save_dir / (name if name.endswith(".eu5") else f"{name}.eu5")
        if not candidate.is_file():
            raise SystemExit(f"no save {name!r} (looked for {candidate})")
        return candidate

    run_paths = [resolve(name) for name in args.save]
    if args.glob:
        run_paths += sorted(p for p in save_dir.glob(args.glob) if p.suffix == ".eu5")
    run_paths = list(dict.fromkeys(run_paths))
    if not run_paths:
        raise SystemExit("plan-report needs --save or --glob (the run's saves).")
    base_paths = list(dict.fromkeys(resolve(name) for name in args.baseline))
    load_order = repo / "constructor.load_order.toml"
    run = [ptr.load_snapshot(path, load_order) for path in run_paths]
    baseline = [ptr.load_snapshot(path, load_order) for path in base_paths]

    logs = save_dir.parent / "logs"
    debug = _repo_path(repo, args.debug_log) if args.debug_log else logs / "debug.log"
    debug_lines = ptr.read_lines(debug) if debug.is_file() else None
    if debug_lines is None:
        print(f"plan-report: no debug log at {debug}", flush=True)
    error_paths = [_repo_path(repo, p) for p in args.error_log] if args.error_log else [logs / "error.log"]
    error_lines: list[str] | None = None
    for path in error_paths:
        if path.is_file():
            error_lines = (error_lines or []) + ptr.read_lines(path)
        else:
            print(f"plan-report: no error log at {path}", flush=True)

    kinds = ptr.building_kinds(repo, project, _project_mod_root(repo, project), vanilla_root(repo, project))
    out = _repo_path(repo, args.out) if args.out else repo / "artifacts" / "plan_test" / date.today().isoformat() / "report"
    page = ptr.build_report(
        run, out, baseline=baseline, country=args.country, debug_lines=debug_lines, debug_source=str(debug),
        error_lines=error_lines, error_source=", ".join(str(p) for p in error_paths), kinds=kinds,
        settings=ptr.settings_from_config(project),
        improve_fill_pct=float(construction_plan.load_config(project).improve_fill_pct),
    )
    print(f"open: {page}", flush=True)
    return 0


def _plan_run_report(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("plan-run-report does not accept extra arguments.")
    from datetime import date

    from prosper_or_perish_constructor import plan_run_report as prr
    from prosper_or_perish_constructor import plan_test_report as ptr
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    save_dir = _resolve_save_dir(repo, None)

    def saves(names: Sequence[str], pattern: str | None, folder: Path | None) -> list[Path]:
        paths = []
        for name in names:
            path = Path(name).expanduser()
            if not path.is_file():
                path = save_dir / (name if name.endswith(".eu5") else f"{name}.eu5")
            if not path.is_file():
                raise SystemExit(f"no save {name!r} (looked for {path})")
            paths.append(path)
        if pattern:
            paths += sorted(p for p in save_dir.glob(pattern) if p.suffix == ".eu5")
        if folder is not None:
            paths += sorted(folder.expanduser().glob("*.eu5"))
        return list(dict.fromkeys(paths))

    plan_paths = saves(args.plan, args.plan_glob, args.plan_dir)
    if not plan_paths:
        raise SystemExit("plan-run-report needs the plan run's saves (--plan, --plan-glob or --plan-dir).")
    control_paths = saves(args.control, args.control_glob, args.control_dir)
    load_order = repo / "constructor.load_order.toml"
    plan = [ptr.load_snapshot(path, load_order) for path in plan_paths]
    control = [ptr.load_snapshot(path, load_order) for path in control_paths]

    # the logs: given, else the ones pp_run_loop.ps1 copied beside the plan run's saves, else the game's own
    run_dir = args.plan_dir.expanduser() if args.plan_dir is not None else None
    game_logs = save_dir.parent / "logs"
    kept = run_dir / "logs" if run_dir is not None and (run_dir / "logs" / "debug.log").is_file() else None
    debug = args.debug_log.expanduser() if args.debug_log else (kept or game_logs) / "debug.log"
    debug_lines = ptr.read_lines(debug) if debug.is_file() else None
    if debug_lines is None:
        print(f"plan-run-report: no debug log at {debug}", flush=True)
    if args.error_log:
        error_paths = [p.expanduser() for p in args.error_log]
    elif kept is not None:
        error_paths = sorted(kept.glob("error*.log"))
    else:
        error_paths = [game_logs / "error.log"]
    error_lines: list[str] | None = None
    for path in error_paths:
        if path.is_file():
            error_lines = (error_lines or []) + ptr.read_lines(path)
    run_log = args.run_log.expanduser() if args.run_log else (run_dir / "run.log" if run_dir is not None else None)
    run_log_lines = ptr.read_lines(run_log) if run_log is not None and run_log.is_file() else None

    kinds = ptr.building_kinds(repo, project, _project_mod_root(repo, project), vanilla_root(repo, project))
    out = _repo_path(repo, args.out) if args.out else repo / "artifacts" / "plan_test" / date.today().isoformat() / "run_report"
    page = prr.build_run_report(
        plan, out, control_saves=control, country=args.country, debug_lines=debug_lines, debug_source=str(debug),
        error_lines=error_lines, error_source=", ".join(str(p) for p in error_paths), run_log_lines=run_log_lines,
        kinds=kinds, settings=ptr.settings_from_config(project),
    )
    print(f"open: {page}", flush=True)
    return 0


def _publish_wip(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("publish-wip does not accept extra arguments.")
    from prosper_or_perish_constructor import run_report

    with project.open("rb") as handle:
        settings = tomllib.load(handle).get("report", {})
    site_repo = args.site_repo or settings.get("site_repo", run_report.DEFAULT_SITE_REPO)
    if args.create_site:
        run_report.create_site_repo(site_repo)
        print(f"created {site_repo}", flush=True)

    def git(*command: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *command], capture_output=True, text=True, check=True).stdout.strip()

    branch, commit = git("rev-parse", "--abbrev-ref", "HEAD"), git("rev-parse", "--short", "HEAD")
    dirty = bool(git("status", "--porcelain", "--", "docs"))
    plan = run_report.prepare_wip(
        repo / "docs", site_repo=site_repo, work_root=repo / "artifacts" / "report_site",
        branch=branch, commit=commit, dirty=dirty,
    )
    print(f"site {site_repo} -> {plan.url}", flush=True)
    print(f"  root: docs/ from {branch} @ {commit}{' (with uncommitted changes)' if dirty else ''}", flush=True)
    print(f"  runs/: {len(plan.runs)} run report(s) kept", flush=True)
    if not args.yes:
        print("dry run: nothing was pushed. Add --yes to make this public.", flush=True)
        return 0
    run_report.push_publish(plan)
    print(f"published: {plan.url} (GitHub Pages may take a minute to update)", flush=True)
    return 0


def _europedia(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("europedia does not accept extra arguments.")

    from prosper_or_perish_constructor.europedia import (
        EuropediaExportError,
        write_europedia_export,
    )

    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    mod_root = _project_mod_root(repo, project)
    try:   # cards may show vanilla keys (a vanilla concept's name and text)
        vanilla = game_root(vanilla_root(repo, project))
    except (OSError, KeyError):
        vanilla = None   # no load order: the mod's own keys only
    try:
        html_path, json_path = write_europedia_export(
            mod_root,
            repo / EUROPEDIA_EXPORT,
            repo / EUROPEDIA_ENTRIES,
            vanilla,
        )
    except EuropediaExportError as error:
        raise SystemExit(str(error)) from error

    print(f"Exported Europedia HTML: {html_path}", flush=True)
    print(f"Exported Europedia JSON: {json_path}", flush=True)
    return _publish_graph_examples(repo, [EUROPEDIA_EXPORT.name, EUROPEDIA_ENTRIES.name])


def _has_option(args: Sequence[str], option: str) -> bool:
    return any(arg == option or arg.startswith(f"{option}=") for arg in args)


def _savegame_purge(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("savegame-purge does not accept extra arguments.")

    for path in SAVEGAME_PURGE_PATHS:
        target = _repo_path(repo, path)
        if args.dry_run:
            print(f"Would delete: {target}", flush=True)
            continue
        if target.is_dir():
            shutil.rmtree(target)
            print(f"Deleted directory: {target}", flush=True)
        elif target.exists():
            target.unlink()
            print(f"Deleted file: {target}", flush=True)
        else:
            print(f"Already absent: {target}", flush=True)
    return 0


def _publish_docs(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("publish-docs accepts examples as positional arguments, not extra args.")

    return _publish_graph_examples(repo, args.examples or PUBLISHED_GRAPH_EXAMPLES)


def _publish_graph_examples(repo: Path, examples: Sequence[str]) -> int:
    graphs_dir = repo / "graphs"
    examples_dir = repo / "docs" / "examples"
    examples_dir.mkdir(parents=True, exist_ok=True)

    for example in examples:
        source = graphs_dir / example
        destination = examples_dir / example
        if not source.is_file():
            raise SystemExit(f"Missing generated docs output: {source}")
        _copy_published_example(source, destination, repo)
        print(f"Updated docs/examples/{example}", flush=True)

    graph_assets_dir = graphs_dir / "assets"
    if graph_assets_dir.is_dir():
        example_assets_dir = examples_dir / "assets"
        shutil.copytree(graph_assets_dir, example_assets_dir, dirs_exist_ok=True)
        print("Updated docs/examples/assets", flush=True)
    return 0


def _copy_published_example(source: Path, destination: Path, repo: Path) -> None:
    if source.suffix not in {".html", ".json"}:
        shutil.copy2(source, destination)
        return

    text = _portable_published_text(source.read_text(encoding="utf-8"), repo)
    if source.suffix == ".html":
        text = _compress_inline_payload(text)
    destination.write_text(text, encoding="utf-8")


# Inline data above this size is shipped gzipped: the savegame explorer's payload alone passed GitHub's 50 MB
# file warning (82 MB) and heads for its 100 MB hard limit; gzip + base64 makes it about a twelfth.
COMPRESS_PAYLOAD_ABOVE = 1_000_000
FFLATE_SCRIPT = '<script src="https://unpkg.com/fflate@0.8.2/umd/index.js"></script>'
_INLINE_PAYLOAD = re.compile(r"(?m)^([ \t]*)const payload = (.*);[ \t]*$")


def _compress_inline_payload(text: str) -> str:
    """Ship a large inline `const payload = <json>;` as gzip + base64, unpacked synchronously in the page by fflate."""
    match = _INLINE_PAYLOAD.search(text)
    if not match or len(match.group(2)) <= COMPRESS_PAYLOAD_ABOVE:
        return text
    import base64
    import gzip

    packed = base64.b64encode(gzip.compress(match.group(2).encode("utf-8"), 9, mtime=0)).decode("ascii")
    line = (
        f'{match.group(1)}const payload = JSON.parse(fflate.strFromU8(fflate.gunzipSync('
        f'Uint8Array.from(atob("{packed}"), (c) => c.charCodeAt(0)))));'
    )
    text = text[: match.start()] + line + text[match.end():]
    script = text.rfind("<script>", 0, match.start())
    if script < 0:
        raise SystemExit("publish-docs: the inline payload is not inside a <script> block")
    return text[:script] + FFLATE_SCRIPT + "\n  " + text[script:]


def _portable_published_text(text: str, repo: Path) -> str:
    resolved = repo.resolve()
    replacements = {
        resolved.as_posix(),
        str(resolved),
        str(resolved).replace("\\", "\\\\"),
    }
    for raw in sorted(replacements, key=len, reverse=True):
        if not raw:
            continue
        text = text.replace(f"{raw}/", "<constructor-repo>/")
        text = text.replace(raw, "<constructor-repo>")
    return text


def _extract_report_count(output: str, key: str) -> int | None:
    match = re.search(rf"(?m)^{re.escape(key)}:\s*(\d+)\s*$", output)
    return int(match.group(1)) if match else None


def _native_temp_subprocess_env(repo: Path) -> dict[str, str]:
    """Return an env with temp files on native Linux storage for worker sockets."""

    temp_dir = repo / "artifacts" / "tmp"
    temp_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    temp_text = str(temp_dir)
    env["TMPDIR"] = temp_text
    env["TMP"] = temp_text
    env["TEMP"] = temp_text
    return env


def _update_building_investment(
    repo: Path, project: Path, dataset: Path, *, profile: str | None = None, load_order: Path | None = None
) -> None:
    """Derived dataset table `building_investment` (list-price investment per building, see building_investment.py)."""
    from prosper_or_perish_constructor import building_investment

    if not any((dataset / "tables" / "buildings").glob("playthrough_id=*/*.parquet")):
        return
    catalog = building_investment.load_price_catalog(repo, project, profile=profile, load_order=load_order)
    cost_model = building_investment.load_location_cost_model(repo, project, profile=profile, load_order=load_order)
    # only runs with new snapshots: a price change rebuilds the other runs when they are reported (run_report)
    building_investment.update_dataset(
        dataset, catalog, cost_model=cost_model, playthroughs=(), log=lambda message: print(message, flush=True)
    )


def _build_run_report(*, repo: Path, project: Path, dataset: Path) -> None:
    from prosper_or_perish_constructor.run_report import build_report

    page = build_report(repo, project, dataset=dataset, out_root=repo / "graphs" / "report")
    print(f"run report: {_display_path(repo, page)}", flush=True)


def _display_path(repo: Path, path: Path) -> Path:
    try:
        return path.relative_to(repo)
    except ValueError:
        return path


def _format_file_size(path: Path) -> str:
    try:
        size = path.stat().st_size
    except OSError:
        return "size unknown"
    if size >= 1_000_000:
        return f"{size / 1_000_000:.1f} MB"
    if size >= 1_000:
        return f"{size / 1_000:.1f} KB"
    return f"{size} B"


def _format_elapsed_seconds(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    minutes, remainder = divmod(total, 60)
    if minutes:
        return f"{minutes}m {remainder:02d}s"
    return f"{remainder}s"


def _print_savegame_notebook_dataset_status(
    repo: Path,
    dataset: Path,
    *,
    output: Path,
    force: bool,
    active_save_dir: Path | None,
    require_manifest: bool,
) -> None:
    manifest = dataset / "manifest.parquet"
    if force:
        print("--force ignored: notebooks now read the raw dataset directly.", flush=True)
    if output != repo / SAVEGAME_NOTEBOOK_DATA:
        print(f"--output ignored: notebooks now read {dataset}", flush=True)
    print(f"raw dataset: {dataset}", flush=True)
    print(f"notebook data: {dataset}", flush=True)
    print("notebook rewrite: skipped (not required)", flush=True)
    if not manifest.is_file():
        message = f"raw dataset manifest not found: {manifest}"
        if require_manifest:
            raise SystemExit(message)
        print(message, flush=True)
        return

    try:
        import polars as pl
    except ModuleNotFoundError as exc:
        raise SystemExit(f"Cannot read raw dataset status; missing dependency: {exc.name}") from exc

    frame = pl.read_parquet(manifest)
    total = frame.height
    active = total
    if active_save_dir is not None and not frame.is_empty():
        path_column = (
            "path"
            if "path" in frame.columns
            else "source_path"
            if "source_path" in frame.columns
            else None
        )
        if path_column is not None:
            active = sum(
                1
                for value in frame.get_column(path_column).to_list()
                if _save_path_is_under_active_dir(value, active_save_dir)
            )
    print(f"snapshots: {active}", flush=True)
    if active != total:
        print(f"stale_snapshots_ignored: {total - active}", flush=True)
    table_root = dataset / "tables"
    if table_root.is_dir():
        for table_dir in sorted(path for path in table_root.iterdir() if path.is_dir()):
            count = len(list(table_dir.rglob("*.parquet")))
            if count:
                print(f"{table_dir.name}: {count} parquet file(s)", flush=True)


def _save_path_is_under_active_dir(value: object, active_save_dir: Path) -> bool:
    if value is None:
        return False
    path = Path(str(value)).expanduser()
    try:
        resolved = path.resolve()
    except OSError:
        return False
    if not resolved.is_file():
        return False
    try:
        resolved.relative_to(active_save_dir.expanduser().resolve())
    except ValueError:
        return False
    return True


def _repo_path(repo: Path, path: Path) -> Path:
    return path if path.is_absolute() else repo / path


def _resolve_save_dir(repo: Path, explicit: Path | None) -> Path:
    if explicit is not None:
        return _repo_path(repo, explicit).expanduser()

    checked: list[Path] = []
    for candidate in _savegame_dir_candidates():
        expanded = candidate.expanduser()
        if expanded in checked:
            continue
        checked.append(expanded)
        if expanded.is_dir() and any(expanded.glob("*.eu5")):
            return expanded

    checked_text = "\n".join(f"  - {path}" for path in checked)
    raise SystemExit(
        "Could not auto-detect an EU5 save folder containing .eu5 files. Checked:\n"
        f"{checked_text}\n"
        "Pass --save-dir /path/to/save-games if the save folder is somewhere else."
    )


def _savegame_dir_candidates() -> list[Path]:
    candidates: list[Path] = []
    suffix = Path("Documents/Paradox Interactive/Europa Universalis V/save games")

    for value in (
        os.environ.get("USERPROFILE"),
        _windows_userprofile_from_cmd(),
        Path.home(),
    ):
        if value:
            candidates.append(Path(value) / suffix)

    for base in _wsl_windows_user_dirs():
        candidates.append(base / suffix)
        candidates.append(base / "OneDrive" / suffix)

    return candidates


def _wsl_windows_user_dirs() -> list[Path]:
    users = Path("/mnt/c/Users")
    if not users.is_dir():
        return []
    ignored = {"All Users", "Default", "Default User", "Public", "desktop.ini"}
    return sorted(path for path in users.iterdir() if path.is_dir() and path.name not in ignored)


def _windows_userprofile_from_cmd() -> str | None:
    if shutil.which("cmd.exe") is None:
        return None
    # /u makes cmd write piped output as UTF-16LE; without it the output is in the OEM codepage
    # (cp850 on German hosts), which is not UTF-8 and garbles non-ASCII user names.
    completed = subprocess.run(
        ["cmd.exe", "/d", "/u", "/c", "echo %USERPROFILE%"],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    if completed.returncode != 0:
        return None
    value = completed.stdout.decode("utf-16-le").strip()
    if not value or "%" in value:
        return None
    if shutil.which("wslpath") is None:
        return value
    converted = subprocess.run(
        ["wslpath", "-u", value],
        check=False,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if converted.returncode != 0:
        return value
    return converted.stdout.strip()


def _sync_stage_fingerprints(repo: Path, project: Path) -> dict[str, str]:
    prints = {stage: _sync_stage_fingerprint(repo, project, stage) for stage in SYNC_STAGES}
    prints.update({f"{WB_PART}{label}": digest for label, digest in _worldbuilder_parts(repo, project).items()})
    return prints


WB_PART = "worldbuilder|"


def _worldbuilder_parts(repo: Path, project: Path, reach: "_DefinitionReach | None" = None) -> dict[str, str]:
    """One digest per World Builder input (file or folder), so a rerun can say which input changed. ``reach``: filled
    with what counts of the definition folders (tests)."""
    from eu5gameparser.load_order import local_load_order_path

    from prosper_or_perish_constructor.vanilla_mirror import installed_build_id

    config = _project_config(project)
    load_order = repo / CONSTRUCTOR_LOAD_ORDER
    paths = [
        *_worldbuilder_fingerprint_paths(repo, project, config),
        *_blueprint_fingerprint_paths(repo, project, config),
        load_order,
        local_load_order_path(load_order),
    ]
    mod_root = _project_mod_root(repo, project).resolve()
    definition_roots = {(mod_root / folder).resolve(): folder for folder in WB_DEFINITION_FOLDERS}
    reach = _DefinitionReach() if reach is None else reach

    def collect(path: Path, data: bytes) -> bytes:
        out = _worldbuilder_view(path, data)
        reach.add_root(path, out)
        return out

    labelled: dict[Path, str] = {}
    for path in sorted({item.resolve() if item.exists() else item for item in paths}, key=str):
        try:
            labelled[path] = str(path.relative_to(repo.resolve()))
        except ValueError:
            labelled[path] = str(path)
    digests: dict[str, str] = {}
    # Every other input first: what they name decides which definitions count (_DefinitionReach).
    for path, label in labelled.items():
        if path not in definition_roots:
            # Compared without comments, AI weights and blueprint localization/icon/evaluation (_worldbuilder_view): the
            # stage never reads them, and a weight or comment edit used to rerun the whole start setup (about two minutes).
            digests[label] = _fingerprint_paths([path], file_filter=_is_fingerprint_input, view=collect)
    reach.add_stage_names(config, repo)
    reach.add_vanilla(_vanilla_game_root(load_order))
    reach.index(definition_roots)
    for path, label in labelled.items():
        if path in definition_roots:
            digests[label] = _fingerprint_paths([path], file_filter=_is_fingerprint_input, view=reach.view)
    parts = {label: digests[label] for label in labelled.values()}
    # The game data itself is too large to hash; its Steam build stands in for it.
    parts["game build"] = str(installed_build_id(load_order))
    return parts


def _vanilla_game_root(load_order: Path) -> Path | None:
    from eu5gameparser.load_order import read_load_order

    from prosper_or_perish_constructor.location_baseline import resolve_load_order_path

    try:
        raw = read_load_order(load_order)["paths"]["vanilla_root"]
    except (OSError, KeyError, TypeError):
        return None
    return resolve_load_order_path(str(raw), load_order.parent) / "game"


# Folders of named definitions (2026-10-15, Jan: a one-line edit to the enclave triggers reran the start setup, 73 s).
# The stage loads them whole but reads a definition only by name: start_rules.Rules evaluates the scripted triggers and
# script values the buildings, static modifiers, ranks, goods and classes reach, and compat.mod_overrides reads only the
# REPLACE/INJECT names of a folder it patches (the stage never evaluates a generic action or a decision; 2026-12-03: it
# read pp_russia_decisions.txt, which no input listed, for its TRY_REPLACE). So a file here counts whole
# only when the stage names it (stage code, config, geography export) or it replaces the vanilla file of that name;
# elsewhere only the definitions an input reaches by name count (True below), and of the rest only their override names.
# tests/test_sync_fingerprint.py checks the stage reads these folders no other way.
WB_DEFINITION_FOLDERS = {
    "in_game/common/scripted_triggers": True,
    "in_game/common/script_values": True,
    "main_menu/common/script_values": True,
    "in_game/common/generic_actions": False,
    "in_game/common/decisions": False,
}
# The vanilla folders whose definitions the stage evaluates, so what they name is reached like what a mod input names
# (2026-12-03, Jan: an edit to the mod's REPLACE of an institution spread value reran the start setup, 119 s, because
# every vanilla name counted): start_rules.Rules (buildings, static modifiers, town setups, cultures, ranks, goods,
# location classes), the plain-number script values of the class modifiers (worldbuilder/modifiers.py), the parser's
# building prices and employment sizes (eu5gameparser domain/buildings.py, food_economics.py), pop types (start
# placement). Vanilla triggers and values count only as far as these, the mod inputs, the stage code and config reach
# them; a mod override of any other vanilla name (institutions, AI, events) counts by its name only.
WB_VANILLA_EVALUATED_FOLDERS = (
    "in_game/common/building_types",
    "in_game/common/static_modifiers",
    "main_menu/common/static_modifiers",
    "in_game/common/town_setups",
    "in_game/common/cultures",
    "in_game/common/location_ranks",
    "in_game/common/goods",
    "in_game/common/pop_types",
    "in_game/common/climates",
    "in_game/common/vegetation",
    "in_game/common/topography",
    "in_game/common/prices",
    "in_game/common/production_methods",
)
_ROOT_SUFFIXES = {".txt", ".yml", ".yaml", ".toml", ".py", ".json", ".csv"}
_WORD_BYTES = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_$")
_WORDS = bytes(c if c in _WORD_BYTES else 0x20 for c in range(256))
_PARAM = re.compile(rb"\$[A-Za-z0-9_]*\$")
_TXT_NAME = re.compile(r"[A-Za-z0-9_.-]+\.txt")
_TOP_ENTRY = re.compile(rb"\s*(?:([A-Z_]+):)?([A-Za-z0-9_@.$-]+)\s*\??=\s*")
_SCALAR = re.compile(rb'"[^"]*"|[^\s{}]+')
_CODE_LINE = re.compile(rb'(?:"[^"\n]*"|[^"#\n])*')   # a line up to its comment (a # inside a string is text)


def _top_level_entries(raw: bytes) -> list[tuple[bytes | None, bytes, bytes]] | None:
    """(override prefix, name, entry text without comments) of every top-level entry of a script file; None when it
    does not parse (the file then counts whole)."""
    data = b"\n".join(_CODE_LINE.match(line)[0].rstrip() for line in raw.removeprefix(b"\xef\xbb\xbf").split(b"\n"))
    out: list[tuple[bytes | None, bytes, bytes]] = []
    i, n = 0, len(data)
    while True:
        m = _TOP_ENTRY.match(data, i)
        if not m:
            return out if not data[i:].strip() else None
        j = m.end()
        if j < n and data[j] == 0x7B:
            depth, k, quoted = 0, j, False
            while k < n:
                c = data[k]
                if c == 0x22:
                    quoted = not quoted
                elif not quoted and c == 0x7B:
                    depth += 1
                elif not quoted and c == 0x7D:
                    depth -= 1
                    if not depth:
                        break
                k += 1
            if depth:
                return None
            end = k + 1
        else:
            value = _SCALAR.match(data, j)
            if not value:
                return None
            end = value.end()
        out.append((m[1], m[2], data[m.start():end].strip()))
        i = end


class _DefinitionReach:
    """Which definitions of WB_DEFINITION_FOLDERS the World Builder stage can read: the closure of the names its other
    inputs, the stage-named and vanilla-replacing files and the vanilla definitions it evaluates
    (WB_VANILLA_EVALUATED_FOLDERS) mention, over the mod's and vanilla's triggers and values."""

    def __init__(self) -> None:
        self.words: set[bytes] = set()
        self.patterns: list[re.Pattern[bytes]] = []
        self.whole_names: set[str] = set()        # file names the stage reads by name
        self.vanilla_files: set[tuple[str, str]] = set()   # (folder, file) a mod copy of which replaces vanilla's file
        self.vanilla: dict[bytes, list[bytes]] = {}   # vanilla trigger / value name -> its definitions' text
        self.kept: set[bytes] = set()             # reached names (mod and vanilla)
        self.folders: dict[Path, str] = {}        # mod folder -> its WB_DEFINITION_FOLDERS key

    def add_root(self, path: Path, data: bytes) -> None:
        if path.suffix.lower() not in _ROOT_SUFFIXES:
            return
        if path.suffix in {".py", ".toml", ".json"}:
            self.whole_names.update(_TXT_NAME.findall(data.decode("utf-8", errors="replace")))
        self._add_words(data)

    def _add_words(self, data: bytes) -> None:
        for word in set(data.translate(_WORDS).split()) - self.words:
            self.words.add(word)
            if b"$" in word:
                parts = _PARAM.split(word)
                if any(parts):
                    self.patterns.append(re.compile(rb"\w*".join(re.escape(p) for p in parts)))

    def add_stage_names(self, config: dict[str, Any], repo: Path) -> None:
        """The geography export's files (the stage copies and compares them) count whole."""
        raw = _mapping(config.get("worldbuilder", {})).get("geography_export")
        build = (_resolve_config_path(repo, raw) / "ha1300-build.json") if raw else None
        if build is not None and build.is_file():
            files = json.loads(build.read_text(encoding="utf-8-sig")).get("files") or {}
            self.whole_names.update(Path(rel).name for rel in files if rel.endswith(".txt"))

    def add_vanilla(self, game: Path | None) -> None:
        """Vanilla: what the definitions the stage evaluates mention (WB_VANILLA_EVALUATED_FOLDERS), the triggers and
        values by name (reached ones add what they mention, ``index``), and their file names."""
        if game is None:
            return
        for folder in WB_VANILLA_EVALUATED_FOLDERS:
            for path in sorted((game / folder).rglob("*.txt")):
                self._add_words(_worldbuilder_view(path, path.read_bytes()))
        for folder, bodies in WB_DEFINITION_FOLDERS.items():
            for path in sorted((game / folder).glob("*.txt")) if bodies else ():
                data = path.read_bytes()
                self.vanilla_files.add((folder, path.name))
                entries = _top_level_entries(data)
                if entries is None:   # unreadable: everything it mentions counts
                    self._add_words(_worldbuilder_view(path, data))
                for _, name, text in entries or ():
                    self.vanilla.setdefault(name, []).append(text)

    def _entries(self, path: Path, data: bytes) -> list[tuple[bytes | None, bytes, bytes]] | None:
        folder = self.folders.get(path.parent)
        if folder is None or path.name in self.whole_names or (folder, path.name) in self.vanilla_files:
            return None
        if path.suffix.lower() != ".txt":
            return None
        return _top_level_entries(data)

    def index(self, roots: Mapping[Path, str]) -> None:
        """Read the mod's definition folders (``roots``: mod folder -> WB_DEFINITION_FOLDERS key) and close the kept
        names over what kept definitions mention."""
        pending: dict[bytes, list[bytes]] = {name: list(texts) for name, texts in self.vanilla.items()}
        for root, folder in roots.items():
            for path in sorted(root.rglob("*")) if root.is_dir() else ():
                if not path.is_file():
                    continue
                self.folders[path.parent] = folder
                data = path.read_bytes()
                entries = self._entries(path, data)
                if entries is None:
                    self._add_words(_worldbuilder_view(path, data))
                elif WB_DEFINITION_FOLDERS[folder]:
                    for _, name, text in entries:
                        pending.setdefault(name, []).append(text)
        open_names = [n for n in pending if n not in self.kept]
        checked = 0   # patterns only grow: each name meets each pattern once
        while open_names:
            fresh = self.patterns[checked:]
            checked = len(self.patterns)
            reached = [n for n in open_names if n in self.words or n.startswith(b"@") or any(
                p.fullmatch(n) for p in fresh)]
            if not reached:   # nothing new was mentioned
                break
            for name in reached:
                self.kept.add(name)
                for text in pending[name]:
                    self._add_words(text)
            open_names = [n for n in open_names if n not in self.kept]

    def view(self, path: Path, data: bytes) -> bytes | None:
        """A definition file as the stage can read it; None (left out) when nothing in it can be read."""
        entries = self._entries(path, data)
        if entries is None:
            return _worldbuilder_view(path, data)
        bodies = WB_DEFINITION_FOLDERS[self.folders[path.parent]]
        out = [text if bodies and name in self.kept else prefix + b":" + name
               for prefix, name, text in entries if (bodies and name in self.kept) or prefix]
        return b"\n".join(out) or None


def _worldbuilder_rerun_reason(repo: Path, project: Path, state: dict[str, str]) -> str:
    """The inputs whose digest moved since the last recorded sync, and up to eight files in them edited since then."""
    parts = _worldbuilder_parts(repo, project)
    changed = [label for label, digest in parts.items() if state.get(f"{WB_PART}{label}") != digest]
    if not changed:
        return "no recorded input changed (first sync with per-input records)"
    state_file = repo / SYNC_STATE_PATH
    since = state_file.stat().st_mtime if state_file.is_file() else 0.0
    files: list[str] = []
    for label in changed:
        root = Path(label) if Path(label).is_absolute() else repo / label
        candidates = [root] if root.is_file() else (sorted(root.rglob("*")) if root.is_dir() else [])
        for candidate in candidates:
            if candidate.is_file() and _is_fingerprint_input(candidate) and candidate.stat().st_mtime > since:
                files.append(str(candidate.relative_to(repo)) if candidate.is_relative_to(repo) else str(candidate))
                if len(files) >= 8:
                    break
    detail = f"; edited since the last sync: {', '.join(files)}" if files else ""
    return f"changed: {', '.join(changed[:8])}{detail}"


def _sync_stage_fingerprint(repo: Path, project: Path, stage: str) -> str:
    config = _project_config(project)
    if stage == "blueprints":
        return _fingerprint_paths(_blueprint_fingerprint_paths(repo, project, config))
    from eu5gameparser.load_order import local_load_order_path

    from prosper_or_perish_constructor.vanilla_mirror import installed_build_id

    parts = _worldbuilder_parts(repo, project)
    return hashlib.sha256("".join(f"{label}={digest}\n" for label, digest in parts.items()).encode()).hexdigest()


def _worldbuilder_fingerprint_paths(repo: Path, project: Path, config: dict[str, Any]) -> list[Path]:
    section = _mapping(config.get("worldbuilder", {}))
    paths: list[Path] = [project]
    for key in ("handover", "geography_export"):
        raw = section.get(key)
        if not raw:
            continue
        root = Path(str(raw))
        root = root if root.is_absolute() else (repo / root)
        # contract.json pins every handover file by SHA-256.
        for name in ("contract.json", "ha1300-build.json"):
            candidate = root / name
            if candidate.is_file():
                paths.append(candidate)
    paths.extend(repo / relative for relative in WORLDBUILDER_CODE_AND_DATA)
    mod_root = _project_mod_root(repo, project)
    paths.extend(mod_root / relative for relative in WORLDBUILDER_MOD_INPUTS)
    return paths


def _is_fingerprint_input(path: Path) -> bool:
    return "__pycache__" not in path.parts and path.suffix != ".pyc"


def _blueprint_fingerprint_paths(repo: Path, project: Path, config: dict[str, Any]) -> list[Path]:
    blueprints = _mapping(config.get("building_blueprints", {}))
    manifest = _config_path(repo, blueprints.get("manifest")) or repo / "blueprints" / "buildings.manifest.yml"
    return [project, manifest, repo / "blueprints" / "accepted"]


def _validation_fingerprint(repo: Path, project: Path) -> str:
    mod_root = _project_mod_root(repo, project)
    return _fingerprint_paths(
        [project, repo / CONSTRUCTOR_LOAD_ORDER, mod_root],
        file_filter=_is_validation_input,
    )


def _is_validation_input(path: Path) -> bool:
    return path.suffix.lower() in {".txt", ".yml", ".yaml", ".gui"}


def _fingerprint_paths(paths: Sequence[Path], *, file_filter=None, view=None) -> str:
    digest = hashlib.sha256()
    for path in sorted({item.resolve() if item.exists() else item for item in paths}, key=str):
        _fingerprint_path(digest, path, path, file_filter=file_filter, view=view)
    return digest.hexdigest()


_WEIGHT_BLOCK = re.compile(rb"ai_(?:construct|destroy)_weight\s*=\s*\{")
_BLUEPRINT_SKIPPED_SECTIONS = (b"localization:", b"icon:", b"evaluation:")
# Static modifier keys the World Builder stage never reads: no script reads them as modifier:<key> and the start
# setup sums only river, setup-attribute and cap rows into its location modifiers (2026-10-05, Jan: a market_center
# market access edit reran the whole start setup, 94 s). tests/test_sync_fingerprint.py checks nothing reads them.
WB_BLIND_STATIC_KEYS = (
    "local_market_access",
    "local_merchant_capacity",
    "local_merchant_power",
    "local_institution_growth_modifier",
    # maximum_stockpile_capacity left this list 2026-12-04: the start food model reads the start market stock, which
    # is capped by the markets' stock ceilings (start_market_stock.py), so a change of it must rerun the stage
    "local_trade_center_power",
)
_WB_BLIND_STATIC_LINE = re.compile(rb"\s*(?:" + "|".join(WB_BLIND_STATIC_KEYS).encode() + rb")\s*=\s*[-+]?[0-9.]+")


def _worldbuilder_view(path: Path, data: bytes) -> bytes:
    """What the World Builder stage can read of a text input: no comments, no AI weight blocks, no stage-blind static
    modifier lines (WB_BLIND_STATIC_KEYS) and, in a blueprint, no localization/icon/evaluation section. A line holding a quote keeps its comment (a # inside a string is text)."""
    suffix = path.suffix.lower()
    if suffix not in {".txt", ".yml", ".yaml", ".toml"}:
        return data
    if suffix in {".yml", ".yaml"}:
        kept, skipping = [], False
        for line in data.split(b"\n"):
            if line[:1] not in (b" ", b"\t", b"") and not line.startswith(b"-"):
                skipping = line.startswith(_BLUEPRINT_SKIPPED_SECTIONS)
            if not skipping:
                kept.append(line)
        data = b"\n".join(kept)
    static = "static_modifiers" in path.parts
    out = []
    for line in data.split(b"\n"):
        cut = line.find(b"#")
        if cut >= 0 and b'"' not in line:
            line = line[:cut]
        line = line.rstrip()
        if line and not (static and _WB_BLIND_STATIC_LINE.fullmatch(line)):
            out.append(line)
    data = b"\n".join(out)
    while True:
        match = _WEIGHT_BLOCK.search(data)
        if not match:
            return data
        i, depth = match.end(), 1
        while i < len(data) and depth:
            depth += (data[i] == 0x7B) - (data[i] == 0x7D)
            i += 1
        data = data[: match.start()] + data[i:]


def _fingerprint_path(digest, path: Path, root: Path, *, file_filter=None, view=None) -> None:
    if path.is_dir():
        files = sorted(candidate for candidate in path.rglob("*") if candidate.is_file())
        for candidate in files:
            if file_filter is not None and not file_filter(candidate):
                continue
            _fingerprint_file(digest, candidate, candidate.relative_to(root), view=view)
        return
    if not path.is_file():
        digest.update(f"missing:{path}\n".encode("utf-8", errors="surrogateescape"))
        return
    if file_filter is None or file_filter(path):
        _fingerprint_file(digest, path, Path(path.name), view=view)


def _fingerprint_file(digest, path: Path, label: Path, *, view=None) -> None:
    data = path.read_bytes()
    if view is not None:
        data = view(path, data)
        if data is None:   # nothing the reader can read (_DefinitionReach.view): the file does not count
            return
    digest.update(str(label).replace(os.sep, "/").encode("utf-8", errors="surrogateescape"))
    digest.update(b"\0")
    digest.update(data)
    digest.update(b"\0")


def _project_config(project: Path) -> dict[str, Any]:
    with project.open("rb") as handle:
        return tomllib.load(handle)


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _config_path(repo: Path, value: object) -> Path | None:
    if value in (None, ""):
        return None
    return _resolve_config_path(repo, value)


def _resolve_config_path(base: Path, value: object) -> Path:
    path = Path(str(value))
    return path if path.is_absolute() else (base / path).resolve()


def _load_sync_state(repo: Path) -> dict[str, str]:
    path = repo / SYNC_STATE_PATH
    if not path.is_file():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return {}
    return {str(key): str(value) for key, value in raw.items() if isinstance(value, str)}


def _save_sync_state(repo: Path, state: dict[str, str]) -> None:
    path = repo / SYNC_STATE_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _record_current_sync_state(repo: Path, project: Path) -> None:
    state = _sync_stage_fingerprints(repo, project)
    state["validation"] = _validation_fingerprint(repo, project)
    _save_sync_state(repo, state)


GAME_PROCESS = "eu5.exe"


def _game_running() -> bool:
    """Whether EU5 runs on the Windows host (checked through tasklist.exe from WSL)."""
    try:
        result = subprocess.run(
            ["tasklist.exe", "/FI", f"IMAGENAME eq {GAME_PROCESS}", "/FO", "CSV", "/NH"],
            capture_output=True, timeout=20, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    # tasklist prints localized text in the OEM codepage (not UTF-8); the image name is ASCII, so match the raw bytes.
    return GAME_PROCESS.lower().encode("ascii") in result.stdout.lower()


# Folders the running game hot-reloads safely: interface, text and graphics (the GUI work of 2026-10-17 reloaded
# into a running game all day). Everything else is game data: on 2026-10-18 a `--while-running` sync reloaded
# building_types into Jan's running game, the next autosave held 141 broken constructions (SaveRepair_FixConstructions
# on every load) and the game crashed in CCancelSpecificConstructionCommand within seconds of play.
LIVE_SAFE_FOLDERS = frozenset({"gui", "localization", "gfx", "fonts", "music", "sound"})


def live_safe(rel: Path) -> bool:
    """A mod file the running game may hot-reload (its second path part is an interface/text/graphics folder)."""
    return len(rel.parts) > 2 and rel.parts[1] in LIVE_SAFE_FOLDERS


def _unsafe_live_changes(project: Path) -> list[str]:
    """Files outside LIVE_SAFE_FOLDERS that the deploy (the orchestrator's own dry run: same file comparison,
    `--clean` deletes included) would copy into or delete from the live target: what it would hot-reload into game
    data."""
    from eu5_mod_orchestrator.config import load_project_config
    from eu5_mod_orchestrator.deploy import deploy as plan_deploy

    plan = plan_deploy(load_project_config(project), dry_run=True, clean=True)
    changed = [(p, "") for p in plan.planned_copies] + [(p, " (removed)") for p in plan.planned_deletes]
    out = [f"{rel}{note}" for path, note in changed if not live_safe(rel := path.relative_to(plan.target))]
    return sorted(out)


def _deploy_built_mod(repo: Path, project: Path, *, force: bool, while_running: bool = False,
                      reload_game_data: bool = False) -> int:
    if while_running and not reload_game_data and _game_running():
        unsafe = _unsafe_live_changes(project)
        if unsafe:
            listed = "\n  ".join(unsafe[:12]) + ("\n  ..." if len(unsafe) > 12 else "")
            print(
                f"EU5 is running and this deploy would hot-reload {len(unsafe)} game-data file(s):\n  {listed}\n"
                "NOT deployed: a hot reload of game data corrupts the running game and its next saves (2026-10-18: "
                "broken constructions, crash). Interface, text and graphics deploy while the game runs; close the "
                "game and re-run `uv run ppc sync --yes`, or pass --reload-game-data if the running game may break.",
                flush=True,
            )
            return 3
    # With -debug_mode the game's filewatcher reloads changed script files. Reloading building types that
    # the mod REPLACEs re-adds vanilla's production methods, so error.log fills with thousands of false
    # "duplicated production method name" and "Unexpected token" lines and the running game is left
    # in a mixed state. Deploy only while the game is closed.
    if not while_running and _game_running():
        print(
            "EU5 is running: the build is ready but NOT deployed, because the game would hot-reload the mod "
            "and log false duplicate/unexpected-token errors. Close the game and re-run `uv run ppc sync --yes` "
            "(the smart sync then only deploys), or pass --while-running.",
            flush=True,
        )
        return 3
    command: list[str | os.PathLike[str]] = ["eu5-orchestrator", "deploy", "--project", project, "--clean"]
    if force:
        command.append("--force")
    result = _run(command, repo)
    if result == 0:
        _apply_debug_overlay(repo, project)
        _log_deploy(repo, project)
    return result


def _log_deploy(repo: Path, project: Path) -> None:
    """One line per live deploy in the machine's sync log (sync_log.py): the run report names its build from it."""
    from eu5_mod_orchestrator.config import load_project_config

    from prosper_or_perish_constructor import debug_overlay, sync_log

    try:
        entry = sync_log.record(repo, load_project_config(project).deploy_target, debug_overlay.enabled(repo))
    except OSError as error:  # the deploy itself succeeded; a missing log line must not fail it
        print(f"Sync log not written ({error}).", flush=True)
        return
    dirty = f", {entry['dirty_sources']} uncommitted source file(s)" if entry["dirty_sources"] else ""
    print(f"Sync log: {entry['branch'] or 'detached'} {entry['commit'][:9]}{dirty} -> {sync_log.log_path()}", flush=True)


def _apply_debug_overlay(repo: Path, project: Path) -> None:
    """Debug overlays ([debug_overlay] enabled) go over the live folder only, after the mirror."""
    from eu5_mod_orchestrator.config import load_project_config

    from prosper_or_perish_constructor import debug_overlay

    if not debug_overlay.enabled(repo):
        return
    config = load_project_config(project)
    if config.deploy_target is None:
        return
    result = debug_overlay.apply(repo, config.mod_root, config.deploy_target)
    print(
        f"DEBUG OVERLAY live: {", ".join(result.overlays)} ({len(result.copied)} files, not part of the mod; "
        "take it off [debug_overlay] enabled and sync to remove it).",
        flush=True,
    )


def _smart_sync(args: argparse.Namespace, repo: Path, project: Path, clock: "_StageClock") -> int:
    state = _load_sync_state(repo)
    ran_generator = False
    clock.run("start building table", _refresh_start_building_table, repo, project)   # a World Builder input
    for stage in SYNC_STAGES:
        # Taken when the stage is reached: the World Builder stage patches blueprints the render stage reads.
        fingerprint = clock.run(f"{stage} fingerprint", _sync_stage_fingerprint, repo, project, stage)
        if not args.force_build and state.get(stage) == fingerprint:
            print(f"Smart sync: {stage} inputs unchanged; skipping.", flush=True)
            continue
        if stage == "worldbuilder":
            reason = "--force-build" if args.force_build else _worldbuilder_rerun_reason(repo, project, state)
            print(f"Smart sync: worldbuilder (start setup) RERUNS, {reason}.", flush=True)
            clock.run("worldbuilder", _worldbuilder_apply, repo, project)
        else:
            result = clock.run(
                "render", _render_and_record, ["eu5-orchestrator", "render", "--project", project, "--overwrite"], repo, project
            )
            if result != 0:
                return result
        ran_generator = True
    clock.run("finalize", _finalize_constructor_mod, repo, project)
    # The stages rewrite blueprints and mod files they also read, so the inputs are recorded as this sync
    # leaves them; the next sync reruns a stage only if something changed them since.
    state.update(clock.run("record fingerprints", _sync_stage_fingerprints, repo, project))
    validation_before = clock.run("validation fingerprint", _validation_fingerprint, repo, project)
    if ran_generator or args.force_build or state.get("validation") != validation_before:
        result = clock.run("validate", _run, ["eu5-orchestrator", "validate", "--project", project], repo)
        if result != 0:
            return result
        result = clock.run("blank effect check", _check_blank_effects, repo)
        if result != 0:
            return result
        state["validation"] = clock.run("validation fingerprint", _validation_fingerprint, repo, project)
    else:
        print("Smart sync: validation inputs unchanged; skipping validation.", flush=True)
    _save_sync_state(repo, state)
    return clock.run(
        "deploy", _deploy_built_mod, repo, project, force=args.force_deploy, while_running=args.while_running,
        reload_game_data=args.reload_game_data,
    )


def _sync(args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path) -> int:
    if extra:
        raise SystemExit("sync does not accept extra arguments.")
    if not args.yes:
        raise SystemExit(
            "Refusing to mirror into the live Paradox mod folder without explicit confirmation. "
            "Re-run `uv run ppc sync --yes` only when you intend to update the live mod."
        )
    if not (repo / "constructor.local.toml").is_file():
        raise SystemExit(
            "Refusing to sync: constructor.local.toml is missing. Configure [deploy].target first."
        )
    if args.full_build:
        build_result = _build(args, (), repo, project)
        if build_result != 0:
            return build_result
        _record_current_sync_state(repo, project)
        return _deploy_built_mod(repo, project, force=args.force_deploy, while_running=args.while_running,
                                 reload_game_data=args.reload_game_data)
    clock = _StageClock("ppc sync")
    try:
        return _smart_sync(args, repo, project, clock)
    finally:
        clock.report()




if __name__ == "__main__":
    raise SystemExit(main())


def _add_savegame_notebooks_command(
    subcommands: argparse._SubParsersAction[argparse.ArgumentParser],
    name: str,
    help_text: str,
    handler,
) -> argparse.ArgumentParser:
    command = subcommands.add_parser(name, help=help_text, description=help_text)
    command.add_argument(
        "--dataset",
        type=Path,
        default=SAVEGAME_DATASET,
        help="Raw savegame parquet dataset directory relative to --repo. Defaults to graphs/dataset.",
    )
    command.add_argument(
        "--output",
        type=Path,
        default=SAVEGAME_NOTEBOOK_DATA,
        help=(
            "Deprecated. Notebooks now read the raw --dataset parquet directory directly; "
            "this option is ignored."
        ),
    )
    command.add_argument(
        "--load-order",
        type=Path,
        default=CONSTRUCTOR_LOAD_ORDER,
        help="Load-order TOML path relative to --repo. Defaults to constructor.load_order.toml.",
    )
    command.add_argument(
        "--profile",
        default=CONSTRUCTOR_PROFILE,
        help="Parser profile from the load-order TOML. Defaults to constructor.",
    )
    command.set_defaults(handler=handler)
    return command


def _savegame_notebooks_build(
    args: argparse.Namespace, extra: Sequence[str], repo: Path, project: Path
) -> int:
    if extra:
        raise SystemExit("savegame-notebooks build does not accept extra arguments.")

    active_save_dir: Path | None = None
    if not args.no_ingest:
        save_dir = _resolve_save_dir(repo, args.save_dir)
        active_save_dir = save_dir
        saves = sorted(save_dir.glob("*.eu5")) if save_dir.is_dir() else []
        if not saves:
            raise SystemExit(
                f"No .eu5 saves found in {save_dir}. "
                "Pass --save-dir /path/to/save-games if the EU5 save folder is somewhere else."
            )
        print(f"Found {len(saves)} .eu5 saves in {save_dir}", flush=True)
        ingest_code, ingest_output = _run_collecting_output(
            [
                "uv",
                "run",
                "eu5parse",
                "savegame",
                "ingest",
                "--save-dir",
                save_dir,
                "--output",
                _repo_path(repo, args.dataset),
                "--profile",
                args.profile,
                "--load-order",
                _repo_path(repo, args.load_order),
                *(["--workers", str(args.workers)] if args.workers else []),
            ],
            repo,
            env=_native_temp_subprocess_env(repo),
        )
        if ingest_code != 0:
            return ingest_code
        processed = _extract_report_count(ingest_output, "processed")
        skipped = _extract_report_count(ingest_output, "skipped")
        if processed == 0:
            suffix = f" ({skipped} already digested)" if skipped is not None else ""
            print(f"raw ingest skipped: no new saves processed{suffix}", flush=True)
        elif processed is not None:
            print(f"raw ingest processed: {processed} new save(s)", flush=True)
    elif args.save_dir is not None:
        active_save_dir = _repo_path(repo, args.save_dir).expanduser()

    dataset = _repo_path(repo, args.dataset)
    _print_savegame_notebook_dataset_status(
        repo,
        dataset,
        output=_repo_path(repo, args.output),
        force=args.force,
        active_save_dir=active_save_dir,
        require_manifest=args.no_ingest,
    )
    if (dataset / "manifest.parquet").is_file():
        _update_building_investment(
            repo, project, dataset, profile=args.profile, load_order=_repo_path(repo, args.load_order)
        )
    if (dataset / "manifest.parquet").is_file():
        from prosper_or_perish_constructor.run_setup import record_dataset

        record_dataset(dataset, log=lambda text: print(text, flush=True))
    if not args.no_report:
        if (dataset / "manifest.parquet").is_file():
            _build_run_report(repo=repo, project=project, dataset=dataset)
        else:
            print("run report: skipped (raw dataset manifest missing)", flush=True)
    return 0
