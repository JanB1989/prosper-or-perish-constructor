from __future__ import annotations

import json
from pathlib import Path
import re

import polars as pl

from eu5gameparser.domain.eu5 import load_eu5_data
from eu5_mod_orchestrator.blueprints import enabled_manifest_entries
from eu5_mod_orchestrator.config import load_project_config
from prosper_or_perish_constructor.great_site_buildings import unapply as great_site_unapply  # the site alternative names each tier's age
from prosper_or_perish_constructor.production_gate import is_leg
from prosper_or_perish_constructor import yaml_io
from prosper_or_perish_constructor.crop_farms import load_crop_table


ROOT = Path(__file__).resolve().parents[1]
BLUEPRINT_ROOT = ROOT / "blueprints" / "accepted"
MANIFEST_PATH = ROOT / "blueprints" / "buildings.manifest.yml"


def _enabled_manifest_entries(manifest: dict | None = None) -> list[str]:
    raw = manifest if manifest is not None else yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    return enabled_manifest_entries(raw.get("enabled", []), source=MANIFEST_PATH)


def _enabled_manifest_set(manifest: dict | None = None) -> set[str]:
    return set(_enabled_manifest_entries(manifest))


VANILLA_LOCATIONS = (
    ROOT / "data" / "vanilla" / "locations_with_raw_material.parquet"
)
ADVANCES_PATH = (
    ROOT
    / "mod"
    / "pp"
    / "in_game"
    / "common"
    / "advances"
    / "pp_local_resource_productivity_advances.txt"
)
ADVANCE_ROOT = ADVANCES_PATH.parent
FISHING_ADVANCES_PATH = (
    ROOT
    / "mod"
    / "pp"
    / "in_game"
    / "common"
    / "advances"
    / "pp_fishing_village.txt"
)
DRIFT_NET_ADVANCES_PATH = (
    ROOT
    / "mod"
    / "pp"
    / "in_game"
    / "common"
    / "advances"
    / "pp_ocean_fishery_drift_net_fishery.txt"
)
GAME_START_PATH = (
    ROOT
    / "mod"
    / "pp"
    / "in_game"
    / "common"
    / "on_action"
    / "pp_game_start.txt"
)
BUILDING_TYPES_ROOT = (
    ROOT
    / "mod"
    / "pp"
    / "in_game"
    / "common"
    / "building_types"
)
LOCALIZATION_ROOT = (
    ROOT
    / "mod"
    / "pp"
    / "main_menu"
    / "localization"
    / "english"
)
LOCATION_MODIFIER_ADJUSTMENTS_PATH = (
    ROOT
    / "mod"
    / "pp"
    / "main_menu"
    / "common"
    / "static_modifiers"
    / "pp_location_modifier_adjustments.txt"
)
RAW_MATERIAL_OUTPUT_TO_RGO_ADVANCES = {
    "arabia_felix": 0.10,
    "otm_lord_of_bungo": 0.10,
    "sba_multiple_shugo": 0.10,
    "cultivate_the_land": 0.05,
    "llama_michis": 0.10,
    "por_estimulate_rural_areas": 0.20,   # EU5 1.4 raised it from +10 % to +20 % raw-material output
    "hyanyak_system": 0.10,
    "wealth_of_mesoamerica": 0.10,
    "free_subjects": 0.10,
    "gra_modernized_economy": 0.20,
    "bur_rich_soil_of_burgundy": 0.20,
    "neapolitan_industrialization": 0.20,
    "produktplakatet": 0.10,
    "tre_trapezuntine_endurance": 0.10,
}

EXPECTED_CHAINS = {
    "alum_quarry": [
        ("alum_quarry", "advanced_mining"),
        ("alum_works", "green_vitriol"),
    ],
    "coal_mine": [
        ("coal_mine", None),
        ("coal_mine_improved", "coal_improvements_absolutism"),
        ("coal_mine_revolutions", "coal_improvements_revolutions"),
    ],
    "mercury_mine": [
        ("cinnabar_pit", None),
        ("quicksilver_retort", "pp_pan_amalgamation_mines"),
    ],
    "copper_mine": [
        ("copper_mine", None),
        ("copper_mine_adit", "new_currency_demands"),
        ("copper_mine_deep", "pp_reverberatory_copper"),
    ],
    "silver_mine": [
        ("silver_mine", None),
        ("silver_mine_improved", "saiger_process_discovery"),
    ],
    "lead_mine": [
        ("lead_mine", None),
        ("lead_mine_bole_smelting", "bole_smelting"),
        ("lead_mine_cupola_smelting", "cupola_smelting"),
    ],
    "marble_quarry": [
        ("marble_quarry", None),
        ("marble_saw_yard", "renaissance_sculptures"),
    ],
    "tin_mine": [
        ("tin_streamworks", None),
        ("tin_stamping_mill", "new_currency_demands"),
    ],
    "gold_mine": [
        ("gold_diggings", None),
        ("gold_stamp_mill", "pp_pan_amalgamation_mines"),
    ],
    "gem_mine": [
        ("gem_gravel_pit", None),
        ("gem_sluice", "foreign_mining_techniques"),
    ],
    "iron_mine": [
        ("iron_mine", None),
        ("iron_mine_improved", "rgo_size_advance_discovery"),
        ("iron_mine_deep", "slitting_mills"),
    ],
    "bog_iron_smelter": [
        ("bog_iron_smelter", None),
        ("bog_iron_smelter_blast_furnace", "blast_furnace"),
        ("bog_iron_smelter_coke_blast_furnace", "coke_blast_furnace"),
    ],
    "amber": [
        ("amber_collector", None),
        ("amber_diggings", "pp_amber_diggings"),
    ],
    "cookshop": [
        ("cookshop", None),
        ("public_kitchen", "pp_public_kitchen"),
    ],
    "purveyors_store": [
        ("purveyors_store", None),
        ("victualling_yard", "pp_victualling_yard"),
    ],
}

ADDED_MINE_BUILDING_GOODS = {
    "alum_quarry": "alum",
    "coal_mine": "coal",
    "coal_mine_improved": "coal",
    "coal_mine_revolutions": "coal",
    "cinnabar_pit": "mercury",
    "quicksilver_retort": "mercury",
    "copper_mine": "copper",
    "copper_mine_adit": "copper",
    "copper_mine_deep": "copper",
    "gem_gravel_pit": "gems",
    "gem_sluice": "gems",
    "gold_diggings": "goods_gold",
    "gold_stamp_mill": "goods_gold",
    "iron_mine": "iron",
    "iron_mine_improved": "iron",
    "iron_mine_deep": "iron",
    "silver_mine": "silver",
    "silver_mine_improved": "silver",
    "lead_mine": "lead",
    "lead_mine_bole_smelting": "lead",
    "lead_mine_cupola_smelting": "lead",
    "marble_quarry": "marble",
    "marble_saw_yard": "marble",
    "salt_mine": "salt",
    "salt_mine_improved": "salt",
    "tin_streamworks": "tin",
    "tin_stamping_mill": "tin",
    "stone_quarry_improved": "stone",
}
ADDED_MINE_BUILDING_TAG = "pp_mine_building"

DEACTIVATED_MINING_VILLAGE_BLUEPRINTS = {
    "buildings/mining_village.yml",
    "buildings/mining_village_blast_furnace.yml",
    "buildings/mining_village_slitting_mills.yml",
    "buildings/mining_village_coke_blast_furnace.yml",
    "buildings/mining_village_hot_blast_furnace.yml",
}
RAW_MATERIAL_BASE_PRODUCERS = {
    "horse_breeders": ("horses", "pp_horse_breeders_base_horses"),
    "camel_herders": ("camels", "pp_camel_herders_base_camels"),
    "sand_pit": ("sand", "pp_sand_pit_base_sand"),
    "stone_quarry": ("stone", "pp_stone_quarry_base_stone"),
    "incense_grove": ("incense", "pp_incense_grove_base_incense"),
    "fiber_crops_farm": ("fiber_crops", "pp_fiber_crops_farm_base_fiber_crops"),
    "fiber_dressing_yard": ("fiber_crops", "pp_fiber_dressing_yard_base_fiber_crops"),
    "ivory_hunting_camp": ("ivory", "pp_ivory_hunting_camp_base_ivory"),
    "salt_collector": ("salt", "pp_coastal_saltern_base_salt"),
    "salt_mine": ("salt", "pp_salt_mine_base_salt"),
    "inland_saltworks": ("salt", "pp_inland_saltworks_base_salt"),
    "saltpeter_beds": ("saltpeter", "pp_saltpeter_beds_base_saltpeter"),
    "vineyard_estate": ("wine", "pp_vineyard_estate_base_wine"),
    "cotton_plantation": ("cotton", "pp_cotton_plantation_base_cotton"),
    "cotton_farm": ("cotton", "pp_cotton_farm_base_cotton"),
    "sugar_plantation": ("sugar", "pp_sugar_plantation_base_sugar"),
    "sugarcane_farm": ("sugar", "pp_sugarcane_farm_base_sugar"),
    "tobacco_plantation": ("tobacco", "pp_tobacco_plantation_base_tobacco"),
    "tobacco_farm": ("tobacco", "pp_tobacco_farm_base_tobacco"),
}
LABOUR_GOOD = "manual_labor"
SLAVE_PLANTATION_REPLACEMENTS = {
    "cotton_plantation": "cotton",
    "sugar_plantation": "sugar",
    "tobacco_plantation": "tobacco",
}
PEASANT_CROP_FARMS = {"cotton_farm", "market_cotton_farm", "sugarcane_farm", "trapiche_sugarcane_farm", "tobacco_farm",
                      "market_tobacco_farm"}
NON_SLAVE_CROP_FARMS = {
    "cotton_farm": {
        "good": "cotton",
        "base_method": "pp_cotton_farm_base_cotton",
        "worked_method": "pp_cotton_farm_gin_house",
        "worked_output": "0.619",  # breaks even at 0.6x base (2026-09-26)
        "inputs": {
            "lumber": "0.27",
            "fiber_crops": "0.12",
            "tools": "0.032",
            "manual_labor": "0.3",
        },
        "removed_inputs": {"leather", "slaves_goods"},
    },
    "sugarcane_farm": {
        "good": "sugar",
        "base_method": "pp_sugarcane_farm_base_sugar",
        "worked_method": "pp_sugarcane_farm_boiling_house",
        "worked_output": "0.618",
        "inputs": {
            "lumber": "0.24",
            "pottery": "0.29",
            "tools": "0.029",
            "manual_labor": "0.31",
        },
        "removed_inputs": {"coal", "slaves_goods"},
    },
    "tobacco_farm": {
        "good": "tobacco",
        "base_method": "pp_tobacco_farm_base_tobacco",
        "worked_method": "pp_tobacco_farm_curing_barns",
        "worked_output": "0.641",
        "inputs": {
            "lumber": "0.34",
            "fiber_crops": "0.069",
            "tools": "0.031",
            "manual_labor": "0.32",
        },
        "removed_inputs": {"pottery", "slaves_goods"},
    },
}
CASH_CROP_UPGRADE_CHAINS = {
    "cotton_farm": [
        ("cotton_farm", None, "cotton"),
        ("market_cotton_farm", "pp_market_cotton_farm", "cotton"),
    ],
    "sugarcane_farm": [
        ("sugarcane_farm", None, "sugar"),
        ("trapiche_sugarcane_farm", "pp_trapiche_sugarcane_farm", "sugar"),
    ],
    "tobacco_farm": [
        ("tobacco_farm", None, "tobacco"),
        ("market_tobacco_farm", "pp_market_tobacco_farm", "tobacco"),
    ],
    "coffee_grove": [
        ("coffee_grove", None, "coffee"),
        ("terraced_coffee_grove", "pp_terraced_coffee_grove", "coffee"),
    ],
    "cocoa_grove": [
        ("cocoa_grove", None, "cocoa"),
        ("managed_cocoa_grove", "pp_managed_cocoa_grove", "cocoa"),
    ],
    "tea_garden": [
        ("tea_garden", None, "tea"),
        ("tea_sorting_garden", "pp_tea_sorting_garden", "tea"),
    ],
    "saffron_croft": [
        ("saffron_croft", None, "saffron"),
        ("saffron_kiln_croft", "pp_saffron_kiln_croft", "saffron"),
    ],
    "pepper_garden": [
        ("pepper_garden", None, "pepper"),
        ("managed_pepper_garden", "pp_managed_pepper_garden", "pepper"),
    ],
    "sericulture_farm": [
        ("sericulture_farm", None, "silk"),
        ("regulated_sericulture_farm", "pp_regulated_sericulture_farm", "silk"),
    ],
}
CASH_CROP_UPGRADE_INPUTS = {
    "market_cotton_farm": {
        "allowed": {"furniture", "fiber_crops", "tools"},
        "required": {"furniture", "fiber_crops"},
    },
    "trapiche_sugarcane_farm": {
        "allowed": {"pottery", "furniture", "tools"},
        "required": {"pottery", "furniture"},
    },
    "market_tobacco_farm": {
        "allowed": {"furniture", "fiber_crops", "paper"},
        "required": {"furniture", "fiber_crops"},
    },
    "terraced_coffee_grove": {
        "allowed": {"fiber_crops", "pottery", "furniture"},
        "required": {"fiber_crops", "pottery", "furniture"},
    },
    "managed_cocoa_grove": {
        "allowed": {"fiber_crops", "furniture"},
        "required": {"fiber_crops", "furniture"},
    },
    "tea_sorting_garden": {
        "allowed": {"furniture", "fiber_crops", "pottery", "paper"},
        "required": {"furniture", "fiber_crops", "pottery", "paper"},
    },
    "saffron_kiln_croft": {
        "allowed": {"livestock", "pottery", "coal"},
        "required": {"livestock", "pottery", "coal"},
    },
    "managed_pepper_garden": {
        "allowed": {"fiber_crops", "pottery", "furniture"},
        "required": {"fiber_crops", "pottery"},
    },
    "regulated_sericulture_farm": {
        "allowed": {"furniture", "fiber_crops", "pottery", "coal"},
        "required": {"furniture", "fiber_crops", "pottery"},
    },
}
FORBIDDEN_CASH_CROP_UPGRADE_INPUT_GOODS = {"slaves_goods", "horses", "lumber"}
FORBIDDEN_CASH_CROP_UPGRADE_TERMS = {
    "is_overseas_for_owner",
    "is_colonial_subject",
}
CASH_CROP_UPGRADE_REQUIREMENTS = {
    "market_cotton_farm": "plantation_buildings_advance",
    "trapiche_sugarcane_farm": "plantation_buildings_advance",
    "market_tobacco_farm": "plantation_buildings_advance",
    "managed_cocoa_grove": "plantation_buildings_advance",
    "terraced_coffee_grove": "plantation_buildings_advance",
    "tea_sorting_garden": "trade_range_advance_age_3",
    "saffron_kiln_croft": "trade_range_advance_age_3",
    "managed_pepper_garden": "trade_range_advance_age_3",
    "regulated_sericulture_farm": "trade_range_advance_age_3",
}
RAW_PROCESSOR_EXCLUSIONS = {
    "perfumery": "incense",
    "saltpeter_guild": "saltpeter",
    "saltpeter_workshop": "saltpeter",
    "putrefaction_works": "saltpeter",
    "putrefaction_mill": "saltpeter",
}
PM_PRECISION_RE = re.compile(
    r"^\s*(?P<key>[A-Za-z][A-Za-z0-9_]*)\s*=\s*(?P<value>-?\d+\.\d{4,})\b"
)
PM_PRECISION_SKIP_KEYS = {"debug_max_profit"}

DEACTIVATED_BOG_IRON_BLUEPRINTS = {
    "buildings/bog_iron_smelter_slitting_mills.yml",
    "buildings/bog_iron_smelter_hot_blast_furnace.yml",
}
SALT_MINE_TOPOGRAPHIES = {"hills", "mountains", "plateau"}
SALT_MINE_CLIMATES = {"continental", "mediterranean", "oceanic"}
SALT_MINE_VEGETATION = {"farmland", "forest", "grasslands", "woods"}
SALT_MINE_MODIFIERS = {"sahara_salt_mines_base", "turda_salt_mines_base"}
SALT_MINE_DIRECT_LOCATIONS = {
    "cardona",
    "chicaquicha",
    "dina",
    "dinkot",
    "hallein",
    "khewra",
    "khushab",
    "salzburg",
    "wieliczka",
}
SALT_MINE_EXCLUDED_LOCATIONS = {"anana", "hall", "moutiers", "salins_les_bains"}
SALT_MINE_EXCLUDED_REGIONS = {
    "south_china_region",
    "tibet_region",
    "west_china_region",
    "xinjiang_region",
}


def _crop_farm_chains() -> dict[str, list[tuple[str, str | None]]]:
    """family -> [(building, unlock advance)] of the crop farm chains, from config/crop_farms.toml."""
    table = load_crop_table(ROOT)
    return {
        f"{crop.stem}_farm": [(table.building(crop, tier), table.tier_advance(tier)) for tier in range(4)]
        for crop in table.crops
    }


def _load_blueprint(key: str) -> dict:
    with (BLUEPRINT_ROOT / "buildings" / f"{key}.yml").open("r", encoding="utf-8") as stream:
        raw = yaml_io.safe_load(stream)
    assert isinstance(raw, dict)
    return raw


GENERIC_BUILDING_NAME_WORDS = {
    "bed",
    "building",
    "camp",
    "center",
    "deposit",
    "estate",
    "farm",
    "farmstead",
    "field",
    "garden",
    "grove",
    "hall",
    "house",
    "mill",
    "mine",
    "orchard",
    "pasture",
    "pit",
    "quarry",
    "shop",
    "station",
    "village",
    "work",
    "workshop",
    "works",
    "yard",
}


def _localized_name_tokens(value: object) -> frozenset[str]:
    tokens: list[str] = []
    for word in re.findall(r"[a-z]+", str(value).lower().replace("_", " ")):
        if word.endswith("ies"):
            word = f"{word[:-3]}y"
        elif word.endswith("s") and len(word) > 3:
            word = word[:-1]
        if word not in GENERIC_BUILDING_NAME_WORDS and len(word) > 2:
            tokens.append(word)
    return frozenset(tokens)


def _produced_good_name_tokens(raw: dict) -> set[str]:
    tokens: set[str] = set()
    for good in re.findall(r"(?m)^\s*produced\s*=\s*([A-Za-z0-9_]+)\s*$", raw["building"]["body"]):
        tokens.update(_localized_name_tokens(good))
    return tokens


def _predecessor_method_label_tokens(raw: dict, predecessor_key: str) -> list[tuple[str, object, frozenset[str]]]:
    entries = (raw.get("localization") or {}).get("entries") or {}
    labels: list[tuple[str, object, frozenset[str]]] = []
    for key, value in entries.items():
        if key.endswith("_desc"):
            continue
        if "_slot_" not in key and not key.startswith(f"pp_{predecessor_key}_"):
            continue
        tokens = _localized_name_tokens(value)
        if tokens:
            labels.append((key, value, tokens))
    return labels


def _body_custom_tags(body: str) -> set[str]:
    match = re.search(r"^\s*custom_tags\s*=\s*\{(?P<tags>[^}]*)\}", body, flags=re.M)
    if match is None:
        return set()
    return set(match.group("tags").split())


def _obsolete_entries(body: str) -> list[str]:
    return re.findall(r"^\s*obsolete\s*=\s*([A-Za-z0-9_]+)\s*$", body, flags=re.M)


def _managed_building_output_paths_by_key() -> dict[str, Path]:
    paths_by_key: dict[str, Path] = {}
    for path in sorted(BUILDING_TYPES_ROOT.glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        for key in re.findall(r"^# >>> eu5-building-pipeline:([a-z0-9_]+):building$", text, flags=re.M):
            if key in paths_by_key:
                raise AssertionError(f"duplicate managed building output for {key}: {paths_by_key[key]} and {path}")
            paths_by_key[key] = path
    return paths_by_key


def _has_salt_mine_marker(row: dict) -> bool:
    modifier = str(row.get("modifier") or "")
    if any(marker in modifier for marker in SALT_MINE_MODIFIERS):
        return True
    if row.get("location_tag") in SALT_MINE_DIRECT_LOCATIONS:
        return True
    if row.get("location_tag") in SALT_MINE_EXCLUDED_LOCATIONS:
        return False
    if row.get("region") in SALT_MINE_EXCLUDED_REGIONS:
        return False
    return (
        row.get("topography") in SALT_MINE_TOPOGRAPHIES
        and row.get("climate") in SALT_MINE_CLIMATES
        and row.get("vegetation") in SALT_MINE_VEGETATION
    )


def _salt_location_families(row: dict) -> list[str]:
    raw_salt = row.get("raw_material") == "salt"
    coastal = row.get("is_coastal") is True
    mine_marker = _has_salt_mine_marker(row)

    families: list[str] = []
    if raw_salt and coastal:
        families.append("coastal_saltern")
    if raw_salt and not coastal and mine_marker:
        families.append("salt_mine")
    if raw_salt and not coastal and not mine_marker:
        families.append("inland_saltworks")
    return families


def _advance_block(advance: str, text: str) -> str:
    match = re.search(
        rf"(?:(?:REPLACE|TRY_INJECT):)?{re.escape(advance)}\s*=\s*\{{(?P<body>.*?)\n\}}",
        text,
        flags=re.S,
    )
    assert match is not None, f"{advance} block missing"
    return match.group("body")


def _active_advancement_modifiers() -> dict[str, dict[str, float]]:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    rows = data.advancements.to_dicts()
    return {row["name"]: json.loads(row.get("modifiers") or "{}") for row in rows}


def _production_method_precision_offenders(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    depth = 0
    production_method_depths: list[int] = []
    offenders: list[str] = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if re.search(r"\bunique_production_methods\s*=\s*\{", line):
            production_method_depths.append(depth + line.count("{") - line.count("}"))
        if production_method_depths:
            match = PM_PRECISION_RE.match(line)
            if match and match.group("key") not in PM_PRECISION_SKIP_KEYS:
                relative = path.relative_to(ROOT)
                offenders.append(f"{relative}:{line_number}: {line.strip()}")
        depth += line.count("{") - line.count("}")
        while production_method_depths and depth < production_method_depths[-1]:
            production_method_depths.pop()

    return offenders


def _base_production_method_input_offenders(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    offenders: list[str] = []

    for index, line in enumerate(lines):
        match = re.match(
            r"\s*(?P<method>pp_[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*_base_[A-Za-z0-9_]+)\s*=\s*\{\s*$",
            line,
        )
        if match is None:
            continue
        method = match.group("method")
        if method.endswith("_base_maintenance"):
            continue
        block_lines: list[str] = []
        depth = line.count("{") - line.count("}")
        for block_line in lines[index + 1 :]:
            depth += block_line.count("{") - block_line.count("}")
            if depth < 1:
                break
            block_lines.append(block_line)
        for block_line in block_lines:
            key_match = re.match(r"\s*(?P<key>[A-Za-z][A-Za-z0-9_]*)\s*=", block_line)
            # base methods pay only a token labour cost (production labour, base class); debug_max_profit is
            # the load-check target the finalize step keeps at the method's profit (profit_margins.py); icon_type/icon
            # are the EU5 1.4 method icons the finalize step writes (method_icons.py), display keys, not inputs
            if key_match and key_match.group("key") not in {"produced", "output", "category", LABOUR_GOOD, "debug_max_profit",
                                                            "icon_type", "icon"}:
                relative = path.relative_to(ROOT)
                offenders.append(f"{relative}:{index + 1}: {method} has input {key_match.group('key')}")

    return offenders


def _production_method_has_inputs_or_outputs(row: dict) -> bool:
    return bool(row["input_goods"]) or (row["produced"] is not None and row["output"] is not None)


def _material_inputs(row: dict) -> list[str]:
    """Input goods other than labour (base methods pay a token labour cost and still count as input-free)."""
    return [good for good in row["input_goods"] or [] if good != LABOUR_GOOD]


def _production_method_outputs_without_inputs(row: dict) -> bool:
    return not _material_inputs(row) and row["produced"] is not None and row["output"] is not None


def _is_provisioning_sale_method(row: dict) -> bool:
    return row["produced"] == "province_food_sales" and str(row["name"]).endswith("_sell_surplus")


def _matching_brace_index(text: str, opening_index: int) -> int:
    depth = 0
    for index in range(opening_index, len(text)):
        character = text[index]
        if character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                return index
    raise AssertionError(f"unclosed script block starting at {opening_index}")


def _iter_script_blocks(text: str, name: str) -> list[tuple[int, int, str]]:
    blocks: list[tuple[int, int, str]] = []
    pattern = re.compile(rf"(?m)^[ \t]*{re.escape(name)}\s*=\s*\{{")
    position = 0
    while match := pattern.search(text, position):
        opening_index = text.find("{", match.start(), match.end())
        closing_index = _matching_brace_index(text, opening_index)
        blocks.append((match.start(), closing_index + 1, text[match.start() : closing_index + 1]))
        position = match.end()
    return blocks


def _first_script_block(text: str, name: str) -> str:
    blocks = _iter_script_blocks(text, name)
    assert blocks, f"{name} block missing"
    return blocks[0][2]


def _normalized_first_script_block(text: str, name: str) -> str:
    blocks = _iter_script_blocks(text, name)
    if not blocks:
        return "<none>"
    assert len(blocks) == 1, f"expected one {name} block, found {len(blocks)}"
    lines = []
    for line in blocks[0][2].splitlines():
        stripped = line.split("#", 1)[0].strip()
        if stripped:
            lines.append(re.sub(r"\s+", " ", stripped))
    return "\n".join(lines)


_NEW_SITES_LINE = re.compile(r"pp_\w+_new_sites = yes")


def _without_own_land(requirement: str) -> str:
    """The first tier's rule without the own-land condition only basic farms carry (tests/test_own_farm_land.py)."""
    return re.sub(r"(?m)^pp_farm_land_for_\w+ = yes\n", "", requirement)


def _widened_by_new_sites(requirement: str, initial: str) -> bool:
    """Staple sites (2026-12-01, Jan): an upgrade of a staple food line may add sites to its line's first rule, as an
    OR of that rule and ``pp_<building>_new_sites`` triggers (tests/test_staple_sites.py proves the superset)."""
    lines = requirement.splitlines()[1:-1]   # inside `location_potential = { ... }`
    kept = [line for line in lines if not _NEW_SITES_LINE.fullmatch(line)]
    if len(kept) == len(lines):
        return False
    base = initial.splitlines()[1:-1]
    inner = base[1:-1] if base and base[0] == "OR = {" and base[-1] == "}" else base
    return kept == ["OR = {", *inner, "}"]


def _inline_production_method_blocks(body: str) -> dict[str, str]:
    blocks: dict[str, str] = {}
    pattern = re.compile(r"(?m)^[ \t]*(pp_[A-Za-z0-9_]+)\s*=\s*\{")
    for _, _, group_block in _iter_script_blocks(body, "unique_production_methods"):
        position = 0
        while match := pattern.search(group_block, position):
            opening_index = group_block.find("{", match.start(), match.end())
            closing_index = _matching_brace_index(group_block, opening_index)
            blocks[match.group(1)] = group_block[opening_index + 1 : closing_index]
            position = closing_index + 1
    return blocks


def _inline_production_method_inputs(body: str) -> dict[str, set[str]]:
    non_input_keys = {"produced", "output", "category", "debug_max_profit", LABOUR_GOOD}
    inputs: dict[str, set[str]] = {}
    for method, block in _inline_production_method_blocks(body).items():
        keys = set(re.findall(r"(?m)^\s*([A-Za-z][A-Za-z0-9_]*)\s*=", block))
        inputs[method] = keys - non_input_keys
    return inputs


def _inline_production_method_input_amounts(body: str, input_good: str) -> list[float]:
    amounts: list[float] = []
    for block in _inline_production_method_blocks(body).values():
        for match in re.finditer(rf"(?m)^\s*{re.escape(input_good)}\s*=\s*(-?\d+(?:\.\d+)?)\b", block):
            amounts.append(float(match.group(1)))
    return amounts

def test_metal_building_upgrade_chains_are_explicit_and_unlockable() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    advances = "\n".join(
        path.read_text(encoding="utf-8-sig")
        for path in sorted(ADVANCE_ROOT.glob("*.txt"))
    )

    for family, chain in EXPECTED_CHAINS.items():
        for tier, (key, unlock_advance) in enumerate(chain):
            raw = _load_blueprint(key)

            assert f"buildings/{key}.yml" in enabled
            assert raw["tag"] == key
            assert raw["building"]["key"] == key

            upgrade_chain = raw.get("upgrade_chain")
            assert upgrade_chain == {
                "family": family,
                "tier": tier,
                "previous": chain[tier - 1][0] if tier > 0 else None,
                "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
                "unlock_advance": unlock_advance,
            }

            body = raw["building"]["body"]
            obsolete_entries = _obsolete_entries(body)
            if tier == 0:
                assert obsolete_entries == []
            else:
                assert obsolete_entries == [chain[tier - 1][0]]
                assert "icon" in raw, f"{key} must provide its own icon"
                assert raw["icon"]["output_dds"] == f"{key}.dds"

            if unlock_advance is not None:
                block = _advance_block(unlock_advance, advances)
                assert re.search(rf"^\s*unlock_building\s*=\s*{re.escape(key)}\s*$", block, flags=re.M)


def test_ocean_fishery_upgrade_chain_is_explicit_and_globally_unlockable() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    advances = "\n".join(
        (
            FISHING_ADVANCES_PATH.read_text(encoding="utf-8"),
            DRIFT_NET_ADVANCES_PATH.read_text(encoding="utf-8"),
        )
    )

    chain = [
        ("ocean_fishery", None),
        ("drift_net_fishery", "pp_coastal_drift_nets"),
        ("offshore_fishery", "pp_herring_buss"),
    ]
    for tier, (key, unlock_advance) in enumerate(chain):
        raw = _load_blueprint(key)

        assert f"buildings/{key}.yml" in enabled
        assert raw["tag"] == key
        assert raw["building"]["key"] == key
        assert raw.get("upgrade_chain") == {
            "family": "ocean_fishery",
            "tier": tier,
            "previous": chain[tier - 1][0] if tier > 0 else None,
            "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
            "unlock_advance": unlock_advance,
        }

    drift_body = _load_blueprint("drift_net_fishery")["building"]["body"]
    assert re.search(r"^\s*obsolete\s*=\s*ocean_fishery\s*$", drift_body, flags=re.M)
    assert not re.search(r"^\s*obsolete\s*=\s*net_curing_yard\s*$", drift_body, flags=re.M)
    assert re.search(r"location_potential\s*=\s*\{\s*pp_is_sea_coast\s*=\s*yes\s*\}", drift_body)
    drift_block = _advance_block("pp_coastal_drift_nets", advances)
    assert re.search(r"^\s*age\s*=\s*age_3_discovery\s*$", drift_block, flags=re.M)
    assert re.search(r"^\s*requires\s*=\s*maritime_advance_age_3\s*$", drift_block, flags=re.M)

    offshore_body = _load_blueprint("offshore_fishery")["building"]["body"]
    assert re.search(r"^\s*obsolete\s*=\s*drift_net_fishery\s*$", offshore_body, flags=re.M)
    assert re.search(r"location_potential\s*=\s*\{\s*pp_is_sea_coast\s*=\s*yes\s*\}", offshore_body)

    herring_block = _advance_block("pp_herring_buss", advances)
    assert re.search(r"^\s*age\s*=\s*age_4_reformation\s*$", herring_block, flags=re.M)
    assert re.search(r"^\s*requires\s*=\s*maritime_advance_age_4\s*$", herring_block, flags=re.M)
    assert re.search(r"^\s*unlock_building\s*=\s*offshore_fishery\s*$", herring_block, flags=re.M)
    assert "potential =" not in herring_block

    distant_water_block = _advance_block("pp_distant_water_fishing", advances)
    assert re.search(r"^\s*age\s*=\s*age_5_absolutism\s*$", distant_water_block, flags=re.M)
    assert re.search(r"^\s*requires\s*=\s*maritime_advance_age_5\s*$", distant_water_block, flags=re.M)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_offshore_fishery_distant_water_schooners\s*$",
        distant_water_block,
        flags=re.M,
    )
    assert "potential =" not in distant_water_block

    steam_block = _advance_block("pp_steam_trawling", advances)
    assert re.search(r"^\s*age\s*=\s*age_6_revolutions\s*$", steam_block, flags=re.M)
    assert re.search(r"^\s*requires\s*=\s*industrialization_advance\s*$", steam_block, flags=re.M)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_offshore_fishery_steam_trawlers\s*$",
        steam_block,
        flags=re.M,
    )
    assert "potential =" not in steam_block

    wattle_block = _advance_block("pp_wattle_fish_weirs", advances)
    assert re.search(r"^\s*requires\s*=\s*maritime_advance_age_2\s*$", wattle_block, flags=re.M)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_net_curing_yard_wattle_weirs\s*$",
        wattle_block,
        flags=re.M,
    )

    fishpond_block = _advance_block("pp_managed_fishponds", advances)
    assert re.search(r"^\s*requires\s*=\s*global_trade_advance\s*$", fishpond_block, flags=re.M)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_net_curing_yard_stew_ponds\s*$",
        fishpond_block,
        flags=re.M,
    )


def test_coastal_fishery_chain_adds_at_least_one_sailor_per_month() -> None:
    expected_monthly_sailors = {
        "ocean_fishery": "0.0015",
        "drift_net_fishery": "0.0017",
        "offshore_fishery": "0.002",
    }

    for key, value in expected_monthly_sailors.items():
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(rf"^\s*local_sailors\s*=\s*{re.escape(value)}\s*$", body, flags=re.M)


def test_offshore_fishery_output_tuning_and_evaluation_bands_are_locked() -> None:
    raw = _load_blueprint("offshore_fishery")
    body = raw["building"]["body"]
    expected_outputs = {
        # x1.35 since [age_food] (2026-10-03): was 1.185 / 1.55 / 1.80; x1.3 since 2026-11-06 (it earned less per level
        # than the drift net fishery it replaces, tests/test_upgrade_not_worse.py): was 1.6 / 2.09 / 2.43
        # 2026-12-07 (Jan, fish gear cut: fish was the staple in glut everywhere): was 2.08 / 2.717 / 3.159
        "pp_offshore_fishery_herring_busses": "0.94",
        "pp_offshore_fishery_distant_water_schooners": "1.14",
        "pp_offshore_fishery_steam_trawlers": "1.33",
    }

    for method, output in expected_outputs.items():
        assert re.search(
            rf"{method}\s*=\s*\{{.*?\bproduced\s*=\s*fish\b.*?\boutput\s*=\s*{re.escape(output)}\b",
            body,
            flags=re.S,
        )

    # production labour (2026-09-23) folded the small cloth input into labour
    assert re.search(
        r"pp_offshore_fishery_herring_busses\s*=\s*\{.*?\bfiber_crops\s*=\s*0\.11\b.*?\bmanual_labor\s*=\s*0\.08\b",
        body,
        flags=re.S,
    )
    assert raw["evaluation"]["bands"] == {
        "output_gold_per_1k": {"max": 3.33},   # 1.90 x1.35 [age_food] x1.3 (upgrade not worse)
        "amortization_months": {"max": 900},
    }


def test_salt_production_families_are_explicit_and_unlockable() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    advances = ADVANCES_PATH.read_text(encoding="utf-8")

    assert "buildings/salt_collector.yml" not in enabled
    coastal = _load_blueprint("coastal_saltern")
    assert coastal["building"]["key"] == "salt_collector"
    assert coastal["building"]["mode"] == "REPLACE"

    expected_chains = {
        "salt_mine": [
            ("salt_mine", None),
            ("salt_mine_improved", "rgo_size_advance_discovery"),
        ],
        "inland_saltworks": [
            ("inland_saltworks", None),
            ("engineered_brine_saltworks", "pp_engineered_brine_saltworks"),
        ],
    }
    for family, chain in expected_chains.items():
        for tier, (key, unlock_advance) in enumerate(chain):
            raw = _load_blueprint(key)
            assert f"buildings/{key}.yml" in enabled
            assert raw["tag"] == key
            assert raw["building"]["key"] == key
            assert raw.get("upgrade_chain") == {
                "family": family,
                "tier": tier,
                "previous": chain[tier - 1][0] if tier > 0 else None,
                "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
                "unlock_advance": unlock_advance,
            }

            body = raw["building"]["body"]
            if tier == 0:
                assert "obsolete =" not in body
            else:
                previous = chain[tier - 1][0]
                assert re.search(rf"^\s*obsolete\s*=\s*{re.escape(previous)}\s*$", body, flags=re.M)
                assert raw["icon"]["output_dds"] == f"{key}.dds"

    rgo_size_discovery = _advance_block("rgo_size_advance_discovery", advances)
    assert re.search(
        r"^\s*unlock_building\s*=\s*salt_mine_improved\s*$",
        rgo_size_discovery,
        flags=re.M,
    )

    engineered = _load_blueprint("engineered_brine_saltworks")
    advancements = engineered.get("advancements")
    assert isinstance(advancements, list)
    advancement = next(item for item in advancements if item["key"] == "pp_engineered_brine_saltworks")
    assert re.search(r"^\s*requires\s*=\s*manufactories_advance\s*$", advancement["body"], flags=re.M)
    assert re.search(r"^\s*unlock_building\s*=\s*engineered_brine_saltworks\s*$", advancement["body"], flags=re.M)

    coal = _advance_block("coal_improvements_absolutism", advances)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_engineered_brine_saltworks_mineral_fired_pans\s*$",
        coal,
        flags=re.M,
    )


def test_salt_building_location_potentials_are_mutually_exclusive() -> None:
    bodies = {
        key: _load_blueprint(key)["building"]["body"]
        for key in (
            "coastal_saltern",
            "salt_mine",
            "salt_mine_improved",
            "inland_saltworks",
            "engineered_brine_saltworks",
        )
    }
    combined = "\n".join(bodies.values())

    assert "vegetation = desert" not in combined
    assert re.search(
        r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:salt\s*pp_is_sea_coast\s*=\s*yes\s*\}",
        bodies["coastal_saltern"],
    )
    for key in ("salt_mine", "salt_mine_improved"):
        body = bodies[key]
        assert "raw_material = goods:salt" in body
        assert "NOT = { pp_is_sea_coast = yes }" in body
        assert "topography = salt_pans" not in body
        for topography in SALT_MINE_TOPOGRAPHIES:
            assert f"topography = {topography}" in body
        for climate in SALT_MINE_CLIMATES:
            assert f"climate = {climate}" in body
        for vegetation in SALT_MINE_VEGETATION:
            assert f"vegetation = {vegetation}" in body
        for modifier in SALT_MINE_MODIFIERS:
            assert f"has_location_modifier = {modifier}" in body
        for location in SALT_MINE_DIRECT_LOCATIONS | SALT_MINE_EXCLUDED_LOCATIONS:
            assert f"this = location:{location}" in body
        for region in SALT_MINE_EXCLUDED_REGIONS:
            assert f"region = region:{region}" in body

    for key in ("inland_saltworks", "engineered_brine_saltworks"):
        body = bodies[key]
        assert "NOT = { pp_is_sea_coast = yes }" in body
        assert "raw_material = goods:salt" in body
        assert "topography = salt_pans" not in body
        for modifier in SALT_MINE_MODIFIERS:
            assert f"has_location_modifier = {modifier}" in body
        for location in SALT_MINE_DIRECT_LOCATIONS | SALT_MINE_EXCLUDED_LOCATIONS:
            assert f"this = location:{location}" in body
        for region in SALT_MINE_EXCLUDED_REGIONS:
            assert f"region = region:{region}" in body


def test_salt_location_split_matches_current_location_data() -> None:
    baseline = pl.read_parquet(VANILLA_LOCATIONS).select(
        [
            "location_tag",
            "region",
            "is_coastal",
            "topography",
            "vegetation",
            "climate",
            "raw_material",
            "modifier",
        ]
    )
    salt_rows = baseline.filter(pl.col("raw_material") == "salt").to_dicts()

    counts = {"coastal_saltern": 0, "salt_mine": 0, "inland_saltworks": 0}
    offenders: list[str] = []
    for row in salt_rows:
        families = _salt_location_families(row)
        if len(families) != 1:
            offenders.append(f"{row['location_tag']}: {families}")
            continue
        counts[families[0]] += 1

    assert offenders == []
    assert counts == {"coastal_saltern": 233, "salt_mine": 31, "inland_saltworks": 148}

    rows_by_location = {row["location_tag"]: row for row in salt_rows}
    expected_mines = {
        "cardona",
        "chicaquicha",
        "hallein",
        "taghaza",
        "taoudenni",
        "turda",
        "wieliczka",
    }
    expected_inland_saltworks = {
        "anana",
        "hall",
        "luneburg",
        "makgadikgadi",
        "nantwich",
        "salins_les_bains",
        "sambhar",
        "uyuni",
        "worcester",
        "xiexian",
    }
    for location in expected_mines:
        assert _salt_location_families(rows_by_location[location]) == ["salt_mine"]
    for location in expected_inland_saltworks:
        assert _salt_location_families(rows_by_location[location]) == ["inland_saltworks"]

    generic_coastal = baseline.filter(
        (pl.col("raw_material").fill_null("") != "salt")
        & pl.col("is_coastal")
        & (pl.col("topography").fill_null("") != "salt_pans")
    ).head(500)
    generic_desert = baseline.filter(
        (pl.col("raw_material").fill_null("") != "salt")
        & (pl.col("vegetation") == "desert")
        & (pl.col("topography").fill_null("") != "salt_pans")
    ).head(500)
    assert all(_salt_location_families(row) == [] for row in generic_coastal.to_dicts())
    assert all(_salt_location_families(row) == [] for row in generic_desert.to_dicts())
    assert _salt_location_families(
        {
            "raw_material": None,
            "is_coastal": False,
            "topography": "salt_pans",
            "modifier": None,
        }
    ) == []


def test_clay_sand_and_stone_quarry_upgrade_chains_are_explicit_and_unlockable() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    expected_chains = {
        "clay_pit": [
            ("clay_pit", None),
            ("clay_washmill", "pp_clay_washmill"),
        ],
        "sand_pit": [
            ("sand_pit", None),
            ("sand_washery", "pp_sand_washery"),
        ],
        "stone_quarry": [
            ("stone_quarry", None),
            ("stone_quarry_improved", "pp_stone_quarry_improvements"),
        ],
    }

    for family, chain in expected_chains.items():
        for tier, (key, unlock_advance) in enumerate(chain):
            raw = _load_blueprint(key)

            assert f"buildings/{key}.yml" in enabled
            assert raw["tag"] == key
            assert raw["building"]["key"] == key
            assert raw.get("upgrade_chain") == {
                "family": family,
                "tier": tier,
                "previous": chain[tier - 1][0] if tier > 0 else None,
                "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
                "unlock_advance": unlock_advance,
            }

            body = raw["building"]["body"]
            if tier == 0:
                assert "obsolete =" not in body
            else:
                obsolete_entries = _obsolete_entries(body)
                assert obsolete_entries == [chain[tier - 1][0]]
                assert raw["icon"]["output_dds"] == f"{key}.dds"
                advancements = raw.get("advancements")
                assert isinstance(advancements, list)
                advancement = next(item for item in advancements if item["key"] == unlock_advance)
                assert re.search(rf"^\s*unlock_building\s*=\s*{re.escape(key)}\s*$", advancement["body"], flags=re.M)


def test_lumber_mill_upgrade_chain_is_explicit_and_unlockable() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    chain = [
        ("lumber_mill", None),
        ("water_sawmill", "lumber_improvements_reformation"),
        ("lumber_mill_improved", "lumber_improvements_absolutism"),
    ]

    for tier, (key, unlock_advance) in enumerate(chain):
        raw = _load_blueprint(key)

        assert f"buildings/{key}.yml" in enabled
        assert raw["tag"] == key
        assert raw["building"]["key"] == key
        assert raw.get("upgrade_chain") == {
            "family": "lumber_mill",
            "tier": tier,
            "previous": chain[tier - 1][0] if tier > 0 else None,
            "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
            "unlock_advance": unlock_advance,
        }

        body = raw["building"]["body"]
        if tier == 0:
            assert "obsolete =" not in body
        else:
            obsolete_entries = _obsolete_entries(body)
            assert obsolete_entries == [chain[tier - 1][0]]
            assert raw["icon"]["output_dds"] == f"{key}.dds"
            advancements = raw.get("advancements")
            assert isinstance(advancements, list)
            advancement = next(item for item in advancements if item["key"].split(":")[-1] == unlock_advance)
            assert re.search(rf"^\s*unlock_building\s*=\s*{re.escape(key)}\s*$", advancement["body"], flags=re.M)
            if key == "water_sawmill":
                assert re.search(r"^\s*requires\s*=\s*global_trade_advance\s*$", advancement["body"], flags=re.M)


def test_rural_food_building_upgrade_chains_are_explicit() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    expected_chains = {
        "horse_breeders": [
            ("horse_breeders", None),
            ("stud_farm", "pp_stud_farm"),
        ],
        "camel_herders": [
            ("camel_herders", None),
            ("camel_stud", "pp_camel_stud"),
        ],
        "fiber_crops_farm": [
            ("fiber_crops_farm", None),
            ("fiber_dressing_yard", "pp_fiber_dressing_yard"),
        ],
        "sheep_farms": [
            ("sheep_farms", None),
            ("hurdled_sheepcotes", "pp_foldcourse_husbandry"),
            ("enclosed_sheep_walks", "pp_enclosed_sheep_walks"),
        ],
        **_crop_farm_chains(),
        "fishing_village": [
            ("fishing_village", None),
            ("net_curing_yard", "pp_net_curing_yards"),
        ],
        "forest_village": [
            ("forest_village", None),
            ("managed_forest_village", "pp_managed_forest_village"),
        ],
        "fruit_orchard": [
            ("fruit_orchard", None),
            ("nursery_orchard", "pp_orchard_nurseries"),
            ("pomological_orchard", "pp_pomological_orchard"),
        ],
    }

    for family, chain in expected_chains.items():
        for tier, (key, unlock_advance) in enumerate(chain):
            raw = _load_blueprint(key)

            assert f"buildings/{key}.yml" in enabled
            assert raw["tag"] == key
            assert raw["building"]["key"] == key
            assert raw.get("upgrade_chain") == {
                "family": family,
                "tier": tier,
                "previous": chain[tier - 1][0] if tier > 0 else None,
                "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
                "unlock_advance": unlock_advance,
            }

            body = raw["building"]["body"]
            if tier == 0:
                assert "obsolete =" not in body
            else:
                previous = chain[tier - 1][0]
                assert re.search(rf"^\s*obsolete\s*=\s*{re.escape(previous)}\s*$", body, flags=re.M)


def test_upgrade_building_names_do_not_reuse_predecessor_method_names() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = {
        (BLUEPRINT_ROOT / entry).stem
        for entry in _enabled_manifest_entries(manifest)
        if str(entry).startswith("buildings/")
    }

    offenders: list[str] = []
    for key in sorted(enabled):
        raw = _load_blueprint(key)
        upgrade_chain = raw.get("upgrade_chain") or {}
        previous = upgrade_chain.get("previous")
        if not previous or previous not in enabled:
            continue

        building_key = raw["building"]["key"]
        display_name = ((raw.get("localization") or {}).get("entries") or {}).get(building_key)
        display_tokens = _localized_name_tokens(display_name)
        if not display_tokens or display_tokens <= _produced_good_name_tokens(raw):
            continue

        predecessor = _load_blueprint(previous)
        for label_key, label, label_tokens in _predecessor_method_label_tokens(predecessor, previous):
            if display_tokens == label_tokens:
                offenders.append(
                    f"{key}: display name {display_name!r} reuses {previous}.{label_key} "
                    f"label {label!r} after generic building words are removed"
                )

    assert not offenders, "\n".join(offenders)


def test_crop_farmsteads_keep_crop_specific_worked_methods() -> None:
    table = load_crop_table(ROOT)
    signatures: dict[str, tuple] = {}
    outputs: dict[str, float] = {}

    for crop in table.crops:
        building = table.building(crop, 1)
        body = _load_blueprint(building)["building"]["body"]
        blocks = _inline_production_method_blocks(body)
        inputs = _inline_production_method_inputs(body)
        worked_methods = [f"pp_{building}_{method.key}" for method in crop.tier_methods(1)]
        assert worked_methods
        for method in worked_methods:
            assert inputs[method], method
            signatures[method] = tuple(
                re.findall(
                    r"(?m)^\s*(horses|livestock|legumes|fiber_crops|clay|pottery|lumber|tools)\s*=\s*(-?\d+(?:\.\d+)?)\b",
                    blocks[method],
                )
            )
            outputs[method] = float(re.search(r"(?m)^\s*output\s*=\s*(\d+(?:\.\d+)?)\b", blocks[method]).group(1))

    assert len(set(signatures.values())) == len(signatures)   # every crop works its fields differently
    # [age_food] age 3 throughput x1.15; x the tier's tier_output_scale since 2026-11-28 (farm tiers, 0.64 at tier 1)
    from prosper_or_perish_constructor.crop_farms import output_scale

    scale = output_scale(table, 1)
    assert max(outputs.values()) < 0.70 * 1.15 * scale
    assert min(outputs.values()) > 0.40 * scale


def test_blueprint_upgrade_successors_load_after_obsolete_predecessors() -> None:
    config = load_project_config(ROOT / "constructor.toml")
    mod_root = BUILDING_TYPES_ROOT.parents[2]
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = {
        (BLUEPRINT_ROOT / entry).stem
        for entry in _enabled_manifest_entries(manifest)
        if str(entry).startswith("buildings/")
    }
    blueprints = {
        path.stem: yaml_io.safe_load(path.read_text(encoding="utf-8"))
        for path in sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml"))
        if path.stem in enabled
    }
    actual_paths_by_building_key = _managed_building_output_paths_by_key()

    offenders: list[str] = []
    for key, raw in blueprints.items():
        building_key = raw["building"]["key"]
        output_tag = raw.get("output_tag", raw["tag"])
        expected_path = mod_root / config.building_outputs.building_types.format(
            prefix=config.building_outputs.prefix,
            tag=output_tag,
            key=building_key,
        )
        actual_path = actual_paths_by_building_key.get(building_key)
        if actual_path != expected_path:
            offenders.append(f"{key}: expected generated building output {expected_path}, found {actual_path}")

        legacy_path = mod_root / config.building_outputs.building_types.format(
            prefix=config.building_outputs.prefix,
            tag=raw["tag"],
            key=building_key,
        )
        if output_tag != raw["tag"] and legacy_path.exists():
            offenders.append(f"{key}: stale tag-named managed output still exists: {legacy_path}")

        upgrade_chain = raw.get("upgrade_chain")
        if not upgrade_chain or upgrade_chain.get("previous") is None:
            continue

        previous = upgrade_chain["previous"]
        if previous not in blueprints:
            continue

        previous_building_key = blueprints[previous]["building"]["key"]
        previous_path = actual_paths_by_building_key.get(previous_building_key)
        current_path = actual_paths_by_building_key.get(building_key)
        if previous_path is None or current_path is None:
            continue
        previous_sort_key = previous_path.relative_to(mod_root).as_posix()
        current_sort_key = current_path.relative_to(mod_root).as_posix()
        if previous_sort_key >= current_sort_key:
            offenders.append(f"{key}: {current_path} loads before {previous}: {previous_path}")

    assert not offenders, "\n".join(offenders)


def test_accepted_building_upgrade_chains_obsolete_only_direct_predecessor() -> None:
    offenders: list[str] = []
    for path in sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml")):
        raw = yaml_io.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(raw, dict)

        upgrade_chain = raw.get("upgrade_chain")
        if not upgrade_chain:
            continue

        body = raw["building"]["body"]
        previous = upgrade_chain.get("previous")
        expected = [] if previous is None else [previous]
        actual = _obsolete_entries(body)
        if actual == expected:
            continue

        key = raw.get("tag", path.stem)
        offenders.append(f"{key}: expected obsolete {expected}, found {actual}")

    assert not offenders


def test_enabled_upgrade_chain_location_requirements_match_initial_building() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = {
        (BLUEPRINT_ROOT / entry).stem
        for entry in _enabled_manifest_entries(manifest)
        if str(entry).startswith("buildings/")
    }
    blueprints = {
        path.stem: yaml_io.safe_load(path.read_text(encoding="utf-8-sig"))
        for path in sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml"))
        if path.stem in enabled
    }
    chains: dict[str, list[tuple[int, str]]] = {}
    for key, raw in blueprints.items():
        upgrade_chain = raw.get("upgrade_chain")
        if upgrade_chain:
            chains.setdefault(upgrade_chain["family"], []).append((upgrade_chain["tier"], key))

    offenders: list[str] = []
    generated_paths_by_key = _managed_building_output_paths_by_key()
    for family, members in sorted(chains.items()):
        members = sorted(members)
        initial_tier, initial_key = members[0]
        if initial_tier != 0:
            offenders.append(f"{family}: first enabled tier is {initial_tier} ({initial_key}), expected 0")
            continue
        initial_body = blueprints[initial_key]["building"]["body"]
        initial_requirement = _without_own_land(_normalized_first_script_block(initial_body, "location_potential"))
        initial_building_key = blueprints[initial_key]["building"]["key"]
        initial_generated_path = generated_paths_by_key.get(initial_building_key)
        if initial_generated_path is None:
            offenders.append(f"{family}: missing generated building output for {initial_building_key}")
            continue
        initial_generated_requirement = _without_own_land(_normalized_first_script_block(
            great_site_unapply(initial_generated_path.read_text(encoding="utf-8-sig")),
            "location_potential",
        ))
        for tier, key in members[1:]:
            body = blueprints[key]["building"]["body"]
            requirement = _normalized_first_script_block(body, "location_potential")
            if requirement != initial_requirement and not _widened_by_new_sites(requirement, initial_requirement):
                offenders.append(
                    f"{family}: {key} tier {tier} location_potential differs from initial {initial_key}"
                )
            building_key = blueprints[key]["building"]["key"]
            generated_path = generated_paths_by_key.get(building_key)
            if generated_path is None:
                offenders.append(f"{family}: missing generated building output for {building_key}")
                continue
            generated_requirement = _normalized_first_script_block(
                great_site_unapply(generated_path.read_text(encoding="utf-8-sig")),
                "location_potential",
            )
            if generated_requirement != initial_generated_requirement and not _widened_by_new_sites(
                generated_requirement, initial_generated_requirement
            ):
                offenders.append(
                    f"{family}: generated {building_key} tier {tier} location_potential "
                    f"differs from initial {initial_building_key}"
                )

    assert not offenders, "\n".join(offenders)


def test_food_upgrade_successors_use_obsolete_instead_of_manual_building_gates() -> None:
    affected_families = {
        *_crop_farm_chains(),
        "fishing_village",
        "fruit_orchard",
        "ocean_fishery",
        "sheep_farms",
    }
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = {
        (BLUEPRINT_ROOT / entry).stem
        for entry in _enabled_manifest_entries(manifest)
        if str(entry).startswith("buildings/")
    }
    blueprints = {
        path.stem: yaml_io.safe_load(path.read_text(encoding="utf-8-sig"))
        for path in sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml"))
        if path.stem in enabled
    }
    generated_paths_by_key = _managed_building_output_paths_by_key()
    offenders: list[str] = []

    for key, raw in sorted(blueprints.items()):
        upgrade_chain = raw.get("upgrade_chain")
        if not upgrade_chain or upgrade_chain.get("family") not in affected_families:
            continue
        previous_key = upgrade_chain.get("previous")
        if previous_key is None:
            continue
        if previous_key not in blueprints:
            offenders.append(f"{key}: previous tier {previous_key} is not enabled")
            continue

        previous_building_key = blueprints[previous_key]["building"]["key"]
        building_key = raw["building"]["key"]
        for source_name, body in (
            ("blueprint", raw["building"]["body"]),
            (
                "generated",
                generated_paths_by_key[building_key].read_text(encoding="utf-8-sig")
                if building_key in generated_paths_by_key
                else "",
            ),
        ):
            if not body:
                offenders.append(f"{key}: missing generated building output for {building_key}")
                continue
            obsolete_entries = _obsolete_entries(body)
            # the tier-line pass names every older tier in the build (farm set 2026-12-08: the food lines are tier lines)
            older, step = [], previous_key
            while step in blueprints:
                older.append(blueprints[step]["building"]["key"])
                step = (blueprints[step].get("upgrade_chain") or {}).get("previous")
            allowed = [older[:count] for count in range(1, len(older) + 1)] if source_name == "generated" else [[previous_building_key]]
            if obsolete_entries not in allowed:
                offenders.append(
                    f"{key}: {source_name} must obsolete only previous tier "
                    f"{previous_building_key}, found {obsolete_entries}"
                )
            for _, _, allow in _iter_script_blocks(body, "allow"):
                if re.search(r"(?m)^\s*has_building\s*=\s*building_type:", allow):
                    offenders.append(
                        f"{key}: {source_name} allow block manually gates on building ownership"
                    )

    assert not offenders, "\n".join(offenders)


def test_manpower_building_blueprints_do_not_copy_invalid_owner_culture_gate() -> None:
    for key in ("armory", "training_fields", "barracks", "regimental_camp", "conscription_center"):
        body = _load_blueprint(key)["building"]["body"]

        assert "has_primary_or_accepted_culture" not in body
        assert "prev.dominant_culture" not in body
        assert "prev.location.dominant_culture" not in body


def test_game_start_never_places_offshore_fishery_directly() -> None:
    # setup offshore fisheries off the sea coast are removed from the setup (start_simulation drop_invalid), not culled
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    assert "building_type:offshore_fishery" not in text


def test_lake_shores_get_their_modifier_from_the_setup() -> None:
    # the World Builder setup places pp_wb_lake on every lake shore; the old game-start lake script is gone (2026-10-24)
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    assert "pp_apply_adjacent_to_lake_modifier" not in text
    setup = (GAME_START_PATH.parents[3] / "main_menu/setup/1337/21_pp_wb_attribute_modifiers.txt").read_text(encoding="utf-8-sig")
    assert setup.count("pp_wb_lake") > 1000


def test_game_start_carries_no_dead_cleanup_blocks() -> None:
    """The never-called RGO cut, lake marker and invalid-building cull were removed before release."""
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    modifier_text = LOCATION_MODIFIER_ADJUSTMENTS_PATH.read_text(encoding="utf-8-sig")

    for name in ("pp_reduce_specific_rgo", "pp_apply_adjacent_to_lake_modifier", "pp_remove_invalid_buildings"):
        assert name not in text
    assert "is_adjacent_to_lake" not in text
    assert re.search(r"^is_adjacent_to_lake\s*=\s*\{", modifier_text, flags=re.M) is None


def test_game_start_places_no_buildings_at_runtime() -> None:
    """Game-start buildings are setup data (14_pp_start_buildings.txt), never on_action effects."""
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    game_start = _first_script_block(text, "pp_game_start_effect")
    on_game_start = _first_script_block(text, "on_game_start")

    assert re.search(r"(?m)^[ \t]*pp_game_start_effect[ \t]*$", on_game_start)
    assert "pp_food_building_startup" not in on_game_start
    assert not GAME_START_PATH.with_name("pp_food_building_startup_generated.txt").exists()
    assert "construct_building" not in game_start
    assert "change_building_level_in_location" not in game_start
    assert "can_build_building" not in game_start
    assert "num_pop_type" not in game_start
    assert "location_building_level" not in game_start
    assert "NOT = { has_building" not in game_start
    start_setup = GAME_START_PATH.parents[3] / "main_menu" / "setup" / "1337" / "14_pp_start_buildings.txt"
    assert "building_manager = {" in start_setup.read_text(encoding="utf-8-sig")


def test_game_start_raises_zero_rgo_max_workers_and_reduces_none() -> None:
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    assert "pp_reset_rgo_max_workers" not in text
    assert "pp_reduce_specific_rgo" not in text   # the dead RGO cut is deleted (2026-10-24)

    floor = _first_script_block(text, "pp_raise_zero_rgo_max_workers")
    assert "exists = raw_material" in floor
    assert re.search(r"NOT\s*=\s*\{\s*max_rgo_workers\s*>=\s*1\s*\}", floor)
    assert re.search(
        r"change_max_raw_material_workers\s*=\s*\{\s*"
        r"value\s*=\s*max_rgo_workers\s*"
        r"multiply\s*=\s*-1\s*"
        r"add\s*=\s*1\s*"
        r"\}",
        floor,
    )


def test_game_start_destroys_no_buildings() -> None:
    """No start culls (2026-10-24, Jan): the setup holds only buildings their rules allow (start_simulation
    drop_invalid), so nothing removes buildings at game start."""
    text = GAME_START_PATH.read_text(encoding="utf-8-sig")
    for name in ("pp_remove_invalid_buildings", "pp_remove_invalid_fiber_and_stud_farms", "pp_cull_setup_estate_buildings",
                 "destroy_all_buildings_of_type", "destroy_building"):
        assert name not in text, name


def _is_generated_vanilla_copy(path: Path) -> bool:
    with path.open(encoding="utf-8-sig") as handle:
        return "Generated by ppc worldbuilder: vanilla file" in handle.readline()


def test_building_production_method_quantities_use_at_most_three_decimals() -> None:
    offenders: list[str] = []
    paths = sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml")) + sorted(BUILDING_TYPES_ROOT.glob("*.txt"))
    for path in paths:
        if path.suffix == ".txt" and _is_generated_vanilla_copy(path):
            continue   # vanilla copies with widened attribute tests keep vanilla's own quantities
        offenders.extend(_production_method_precision_offenders(path))

    assert not offenders


def test_base_production_methods_are_output_only() -> None:
    offenders: list[str] = []
    paths = sorted((BLUEPRINT_ROOT / "buildings").glob("*.yml")) + sorted(BUILDING_TYPES_ROOT.glob("*.txt"))
    for path in paths:
        offenders.extend(_base_production_method_input_offenders(path))

    assert not offenders


def test_non_base_production_method_slots_have_inputs_or_outputs() -> None:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    groups: dict[tuple[str, int], list[dict]] = {}
    for row in data.building_data.production_methods.select(
        [
            "name",
            "building",
            "produced",
            "output",
            "input_goods",
            "source_kind",
            "source_layer",
            "source_file",
            "source_line",
            "production_method_group_index",
        ]
    ).to_dicts():
        group_index = row["production_method_group_index"]
        building = row["building"]
        if row["source_kind"] != "inline" or row["source_layer"] != "constructor":
            continue
        if not isinstance(building, str) or not isinstance(group_index, int) or group_index == 0:
            continue
        groups.setdefault((building, group_index), []).append(row)

    offenders: list[str] = []
    for (building, group_index), rows in sorted(groups.items()):
        if any(_production_method_has_inputs_or_outputs(row) for row in rows):
            continue
        methods = ", ".join(str(row["name"]) for row in rows)
        locations = ", ".join(
            f"{Path(str(row['source_file'])).relative_to(ROOT)}:{row['source_line']}"
            for row in rows
        )
        offenders.append(f"{building} slot {group_index}: {methods} ({locations})")

    assert offenders == []


# Tier 0 gates (2026-12-10, Jan): labour-only traditional methods beside a method behind a first-age advance, the
# alternative of societies without the advance (labour is always in the market, so they never sit on the empty one)
TIER0_TRADITIONAL = frozenset({"pp_cocoa_grove_heap_fermentation", "pp_coffee_grove_sun_dried_cherries", "pp_tobacco_farm_sun_air_curing", "pp_cotton_farm_hand_ginning", "pp_sugarcane_farm_jaggery_pans", "pp_dye_plantation_dye_cakes", "pp_pepper_garden_sun_dried_berries", "pp_clove_grove_drying_mats", "pp_tea_garden_sun_dried_leaf", "pp_sericulture_farm_wild_cocoon_spinning", "pp_cinnabar_pit_surface_digging", "pp_lumber_mill_hand_felling"})


def test_buildings_have_at_most_one_free_output_slot_except_provisioning_sales() -> None:
    from prosper_or_perish_constructor import location_methods

    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    # A location-gated method (location_allow) sits in a slot of its own on purpose and may pay in labour only
    # (Sun Pans on the Coastal Saltern): it is an add-on where the land allows it, not a second free base slot.
    gated = location_methods.gated_method_names("constructor", ROOT / "constructor.load_order.toml")
    from prosper_or_perish_constructor import labour_threshold

    hired_hands = labour_threshold.load_config(ROOT / "constructor.toml").method
    slots_by_building: dict[str, dict[int, list[str]]] = {}
    for row in data.building_data.production_methods.select(
        [
            "name",
            "building",
            "produced",
            "output",
            "input_goods",
            "source_kind",
            "source_layer",
            "source_file",
            "source_line",
            "production_method_group_index",
        ]
    ).to_dicts():
        group_index = row["production_method_group_index"]
        building = row["building"]
        if row["source_kind"] != "inline" or row["source_layer"] != "constructor":
            continue
        if not isinstance(building, str) or not isinstance(group_index, int):
            continue
        if not _production_method_outputs_without_inputs(row):
            continue
        if _is_provisioning_sale_method(row) or row["name"] in gated or row["name"] in TIER0_TRADITIONAL:
            continue
        # The Hired Hands slot of the peasant buildings (labour_threshold.py) buys labour and is paid in the dummy
        # good: a wage that follows the labour price, no second free base slot.
        if row["name"].endswith("_" + hired_hands):
            continue

        source_file = Path(str(row["source_file"]))
        try:
            source = source_file.relative_to(ROOT)
        except ValueError:
            source = source_file
        slot_methods = slots_by_building.setdefault(building, {}).setdefault(group_index, [])
        slot_methods.append(
            f"{row['name']} produces {row['produced']} at {source}:{row['source_line']}"
        )

    offenders: list[str] = []
    for building, slots in sorted(slots_by_building.items()):
        if len(slots) <= 1:
            continue
        slot_details = "; ".join(
            f"slot {group_index}: {', '.join(methods)}"
            for group_index, methods in sorted(slots.items())
        )
        offenders.append(f"{building}: {slot_details}")

    assert offenders == []


def test_target_raw_material_producers_have_no_input_base_methods() -> None:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    methods = {
        row["name"]: row
        for row in data.building_data.production_methods.select(
            ["name", "building", "produced", "input_goods"]
        ).to_dicts()
    }

    for building, (good, method) in RAW_MATERIAL_BASE_PRODUCERS.items():
        assert method in methods
        row = methods[method]
        assert row["building"] == building
        assert row["produced"] == good
        assert _material_inputs(row) == []


def test_slave_plantation_replacements_keep_site_trigger_owner_allow_and_farm_capacity() -> None:
    # 2026-11-27 (Jan): the site is the crop's RGO or its climate gate (scripted trigger). Since 2026-12-10 (Jan: no
    # owner rule, location attributes only) the plantation has no allow block.
    for building, good in SLAVE_PLANTATION_REPLACEMENTS.items():
        blueprint = _load_blueprint(building)
        body = blueprint["building"]["body"]

        assert blueprint["building"]["mode"] == "REPLACE"
        potential = body.split("location_potential = {", 1)[1].split("\n}", 1)[0]
        assert potential.strip() == f"pp_{good}_plantation_site = yes"
        assert "allow = {" not in body and "pp_plantation_owner_allowed" not in body
        assert "pop_type = slaves" in body
        assert "slaves_goods" in body
        assert f"max_levels = farm_capacity_max_{building}" in body
        assert "farm_capacity > 0" not in body


def test_plantation_site_triggers_keep_the_rgo_and_carry_no_owner_term() -> None:
    text = (ROOT / "mod" / "pp" / "in_game" / "common" / "scripted_triggers" / "pp_plantation_site_triggers.txt").read_text(
        encoding="utf-8-sig"
    )
    text = re.sub(r"#[^\n]*", "", text)
    assert "pp_plantation_owner_allowed" not in text  # the Settlement lost its owner rule too (2026-12-10)
    for good in SLAVE_PLANTATION_REPLACEMENTS.values():
        site = text.split(f"pp_{good}_plantation_site = {{", 1)[1].split("\npp_", 1)[0]
        assert f"raw_material = goods:{good}" in site  # every RGO site of the crop stays a site
        for term in ("owner", "is_overseas_for_owner", "is_colonial_subject", "country", "is_capital"):
            assert term not in site, (good, term)  # static location classes only


# Cash-crop sites (2026-12-10, Jan: location attributes only, no region and no owner rule): a farm stands on its raw
# material (Resource Sites come with it) and on the sites its tier and the tiers below it add
# (pp_<building>_new_sites, config/crop_farms.toml [[site_lines]]; tests/test_staple_sites.py checks the rules).
def _has_crop_gate(building: str, body: str, good: str) -> bool:
    if re.search(r"is_overseas_for_owner|pp_plantation_owner_allowed|continent\s*=", body):
        return False
    return bool(
        re.search(rf"location_potential\s*=\s*\{{\s*raw_material\s*=\s*goods:{good}\s*\}}", body)
        or re.search(rf"location_potential\s*=\s*\{{\s*OR\s*=\s*\{{\s*raw_material\s*=\s*goods:{good}\s*(pp_\w+_new_sites\s*=\s*yes\s*)+\}}", body)
    )


def test_non_slave_crop_farms_are_default_rgo_laborer_buildings() -> None:
    for building, expected in NON_SLAVE_CROP_FARMS.items():
        blueprint = _load_blueprint(building)
        body = blueprint["building"]["body"]
        good = expected["good"]
        base_method = expected["base_method"]
        worked_method = expected["worked_method"]

        assert blueprint["building"]["mode"] == "CREATE"
        assert blueprint["building"]["source"] == "pp_new_buildings.txt"
        # the sugar, cotton and tobacco farms are worked by peasants since 2026-12-04 (Jan; test_atlantic_supply.py)
        assert ("pop_type = peasants" if building in PEASANT_CROP_FARMS else "pop_type = laborers") in body
        assert f"max_levels = farm_capacity_max_{building}" in body
        assert "farm_capacity > 0" not in body
        assert _has_crop_gate(building, body, good), building
        assert "slaves_goods" not in body
        assert "is_overseas_for_owner" not in body
        assert "is_colonial_subject" not in body
        assert "plantation_buildings_advance" not in body
        assert re.search(
            rf"{base_method}\s*=\s*\{{.*?\bproduced\s*=\s*{good}\b.*?\boutput\s*=\s*0\.16\b",
            body,
            flags=re.S,
        )
        assert re.search(
            rf"{worked_method}\s*=\s*\{{.*?\bproduced\s*=\s*{good}\b.*?\boutput\s*=\s*{re.escape(expected['worked_output'])}\b",
            body,
            flags=re.S,
        )
        worked_match = re.search(rf"{worked_method}\s*=\s*\{{(?P<block>.*?)\n    \}}", body, flags=re.S)
        assert worked_match
        worked_block = worked_match.group("block")
        for input_good, amount in expected["inputs"].items():
            assert re.search(rf"\b{input_good}\s*=\s*{re.escape(amount)}\b", worked_block)
        for removed_input in expected["removed_inputs"]:
            assert removed_input not in worked_block

        evaluation = blueprint["evaluation"]
        assert set(evaluation["allow_rules"]) == {
            "input_throughput",
            "output_throughput",
            "amortization_months",
        }
        assert (
            evaluation["production_methods"][base_method]["allow_rules"].keys()
            == {"base_output_per_1k"}
        )
        assert evaluation["production_methods"][worked_method]["production_efficiency"] == 1.05


def test_cash_crop_upgrade_chains_use_dedicated_discovery_advances_and_clean_inputs() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)

    for family, chain in CASH_CROP_UPGRADE_CHAINS.items():
        for tier, (key, unlock_advance, good) in enumerate(chain):
            raw = _load_blueprint(key)
            body = raw["building"]["body"]

            assert f"buildings/{key}.yml" in enabled
            assert raw["tag"] == key
            assert raw["building"]["key"] == key
            assert raw["building"]["mode"] == "CREATE"
            assert raw["building"]["source"] == "pp_new_buildings.txt"
            assert f"max_levels = farm_capacity_max_{key}" in body
            assert f"pp_levels_{key} = 1" in body
            assert _has_crop_gate(key, body, good), key
            assert not any(term in body for term in FORBIDDEN_CASH_CROP_UPGRADE_TERMS)
            assert raw.get("upgrade_chain") == {
                "family": family,
                "tier": tier,
                "previous": chain[tier - 1][0] if tier > 0 else None,
                "next": chain[tier + 1][0] if tier + 1 < len(chain) else None,
                "unlock_advance": unlock_advance,
            }

            obsolete_entries = _obsolete_entries(body)
            if tier == 0:
                assert obsolete_entries == []
                continue

            assert obsolete_entries == [chain[tier - 1][0]]
            assert raw["icon"]["source_png"] == f"../assets/icons/{key}.png"
            assert raw["icon"]["output_dds"] == f"{key}.dds"

            advancements = raw.get("advancements")
            assert isinstance(advancements, list)
            advancement = next(item for item in advancements if item["key"] == unlock_advance)
            advancement_body = advancement["body"]
            assert re.search(r"^\s*age\s*=\s*age_3_discovery\s*$", advancement_body, flags=re.M)
            assert re.search(
                rf"^\s*requires\s*=\s*{re.escape(CASH_CROP_UPGRADE_REQUIREMENTS[key])}\s*$",
                advancement_body,
                flags=re.M,
            )
            assert re.search(rf"^\s*unlock_building\s*=\s*{re.escape(key)}\s*$", advancement_body, flags=re.M)
            assert not re.search(r"^\s*focus\s*=", advancement_body, flags=re.M)

            expected_inputs = CASH_CROP_UPGRADE_INPUTS[key]
            # the Market gate leg pays a floor-pinned dummy; it is a technical method, not part of the recipe
            actual_inputs = set().union(
                *(inputs for method, inputs in _inline_production_method_inputs(body).items()
              if not is_leg(method) and not method.endswith("_great_site"))
            )
            assert actual_inputs <= expected_inputs["allowed"]
            assert expected_inputs["required"] <= actual_inputs
            assert actual_inputs.isdisjoint(FORBIDDEN_CASH_CROP_UPGRADE_INPUT_GOODS)

            tools_amounts = _inline_production_method_input_amounts(body, "tools")
            if tools_amounts:
                assert key in {"market_cotton_farm", "trapiche_sugarcane_farm"}
                assert max(tools_amounts) <= 0.040  # cash-crop methods scaled x4 on 2026-09-26


def test_raw_processor_replacements_exclude_matching_raw_materials() -> None:
    for building, good in RAW_PROCESSOR_EXCLUSIONS.items():
        body = _load_blueprint(building)["building"]["body"]
        assert "location_potential = {" in body
        assert f"raw_material = goods:{good}" in body
        assert re.search(rf"NOT\s*=\s*\{{\s*raw_material\s*=\s*goods:{good}\s*\}}", body)


def test_mining_village_chain_is_deactivated() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    advances = ADVANCES_PATH.read_text(encoding="utf-8")

    assert DEACTIVATED_MINING_VILLAGE_BLUEPRINTS.isdisjoint(enabled)
    assert "unlock_building = mining_village" not in advances


def test_old_bog_iron_extra_tiers_are_deactivated() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    advances = ADVANCES_PATH.read_text(encoding="utf-8")

    assert DEACTIVATED_BOG_IRON_BLUEPRINTS.isdisjoint(enabled)
    assert "unlock_building = bog_iron_smelter_slitting_mills" not in advances
    assert "unlock_building = bog_iron_smelter_hot_blast_furnace" not in advances


def test_coal_mine_tiers_are_coal_deposit_only() -> None:
    for key in ("coal_mine", "coal_mine_improved", "coal_mine_revolutions"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:coal\s*\}", body)


def test_alum_quarry_tiers_are_alum_deposit_only() -> None:
    for key in ("alum_quarry", "alum_works"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:alum\s*\}", body)


def test_mercury_mine_tiers_are_mercury_deposit_only() -> None:
    for key in ("cinnabar_pit", "quicksilver_retort"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:mercury\s*\}", body)


def test_later_alum_modifier_advances_do_not_unlock_alum_buildings() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    for advance in ("shared_products_procedures", "ostentatious_clothing"):
        assert f"REPLACE:{advance}" not in advances


def test_raw_material_output_advances_convert_to_rgo_size() -> None:
    modifiers_by_advance = _active_advancement_modifiers()
    positive_raw_material_output = {
        advance: modifiers["global_raw_material_output"]
        for advance, modifiers in modifiers_by_advance.items()
        if modifiers.get("global_raw_material_output", 0.0) > 0.0
    }

    assert positive_raw_material_output == {}

    for advance, expected_value in RAW_MATERIAL_OUTPUT_TO_RGO_ADVANCES.items():
        modifiers = modifiers_by_advance[advance]
        assert abs(modifiers.get("global_raw_material_output", 0.0)) < 0.000000001
        assert modifiers.get("global_max_rgo_size_modifier") == expected_value


def test_added_mine_buildings_are_tagged_and_have_site_modifiers() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)
    tagged_buildings: set[str] = set()

    for entry in enabled:
        if not str(entry).startswith("buildings/"):
            continue
        key = Path(str(entry)).stem
        body = _load_blueprint(key)["building"]["body"]
        if ADDED_MINE_BUILDING_TAG in _body_custom_tags(body):
            tagged_buildings.add(key)

    assert tagged_buildings == set(ADDED_MINE_BUILDING_GOODS)

    for building, good in ADDED_MINE_BUILDING_GOODS.items():
        raw = _load_blueprint(building)
        body = raw["building"]["body"]
        assert raw["building"]["mode"] == "CREATE"
        assert f"buildings/{building}.yml" in enabled
        assert ADDED_MINE_BUILDING_TAG in _body_custom_tags(body)
        assert re.search(r"^\s*local_population_growth\s*=\s*-0\.00015\s*$", body, flags=re.M)   # -0.0002 until 2026-10-14
        assert re.search(r"^\s*local_migration_attraction\s*=\s*0\.010\s*$", body, flags=re.M)
        # The per-level line on the mine's own good is config/level_scaling.toml's (2026-12-04; a site bonus by tier
        # before): the blueprint carries none.
        assert not re.search(rf"^\s*local_{good}_output_modifier\s*=", body, flags=re.M), building


def test_iron_mine_tiers_are_iron_deposit_only() -> None:
    for key in ("iron_mine", "iron_mine_improved", "iron_mine_deep"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:iron\s*\}", body)


def test_silver_mine_tiers_are_silver_deposit_only_and_have_unique_icons() -> None:
    for key in ("silver_mine", "silver_mine_improved"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:silver\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_lead_mine_tiers_are_lead_deposit_only_and_have_unique_icons() -> None:
    for key in ("lead_mine", "lead_mine_bole_smelting", "lead_mine_cupola_smelting"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:lead\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_lead_and_coal_late_modifier_advances_unlock_buildings_instead_of_global_output() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    expected_unlocks = {
        "bole_smelting": "lead_mine_bole_smelting",
        "cupola_smelting": "lead_mine_cupola_smelting",
        "coal_improvements_revolutions": "coal_mine_revolutions",
    }

    for advance, building in expected_unlocks.items():
        block = _advance_block(advance, advances)
        assert re.search(rf"^\s*unlock_building\s*=\s*{building}\s*$", block, flags=re.M)
        assert not re.search(r"global_(lead|coal)_output_modifier\s*=", block)


def test_tin_mine_tiers_are_tin_deposit_only_and_have_unique_icons() -> None:
    for key in ("tin_streamworks", "tin_stamping_mill"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:tin\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_copper_mine_tiers_are_copper_deposit_only() -> None:
    for key in ("copper_mine", "copper_mine_adit", "copper_mine_deep"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:copper\s*\}", body)


def test_gold_mine_tiers_are_gold_deposit_only() -> None:
    for key in ("gold_diggings", "gold_stamp_mill"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:goods_gold\s*\}", body)


def test_gem_mine_tiers_are_gem_deposit_only_and_have_unique_icons() -> None:
    for key in ("gem_gravel_pit", "gem_sluice"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:gems\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_amber_tiers_are_amber_deposit_only_and_have_unique_icons() -> None:
    for key in ("amber_collector", "amber_diggings"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:amber\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_marble_quarry_tiers_are_marble_deposit_only_and_have_unique_icons() -> None:
    for key in ("marble_quarry", "marble_saw_yard"):
        raw = _load_blueprint(key)
        body = raw["building"]["body"]
        assert re.search(r"location_potential\s*=\s*\{\s*raw_material\s*=\s*goods:marble\s*\}", body)
        assert raw["icon"]["output_dds"] == f"{key}.dds"


def test_manifest_uses_dedicated_gold_mines_not_mining_village() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)

    assert "buildings/gold_diggings.yml" in enabled
    assert "buildings/gold_stamp_mill.yml" in enabled
    assert all("mining_village" not in entry for entry in enabled)


def test_manifest_uses_dedicated_tin_mines_not_mining_village() -> None:
    manifest = yaml_io.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    enabled = _enabled_manifest_set(manifest)

    assert "buildings/tin_streamworks.yml" in enabled
    assert "buildings/tin_stamping_mill.yml" in enabled
    assert all("mining_village" not in entry for entry in enabled)


def test_bog_iron_smelters_exclude_true_metal_and_coal_deposits() -> None:
    for key, _unlock_advance in EXPECTED_CHAINS["bog_iron_smelter"]:
        body = _load_blueprint(key)["building"]["body"]
        nor_match = re.search(r"NOR\s*=\s*\{(?P<body>.*?)\n\s*\}", body, flags=re.S)
        assert nor_match is not None
        nor_body = nor_match.group("body")
        assert re.search(r"raw_material\s*=\s*goods:iron", nor_body)
        assert re.search(r"raw_material\s*=\s*goods:coal", nor_body)
        assert re.search(r"raw_material\s*=\s*goods:copper", nor_body)
        assert re.search(r"raw_material\s*=\s*goods:gems", nor_body)
        assert re.search(r"raw_material\s*=\s*goods:mercury", nor_body)
        assert re.search(r"raw_material\s*=\s*goods:marble", nor_body)


def test_pan_amalgamation_unlocks_gold_and_mercury_upgrades() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    block = _advance_block("pp_pan_amalgamation_mines", advances)
    assert re.search(r"^\s*unlock_building\s*=\s*gold_stamp_mill\s*$", block, flags=re.M)
    assert re.search(r"^\s*unlock_building\s*=\s*quicksilver_retort\s*$", block, flags=re.M)


def test_smelting_advances_do_not_unlock_iron_mines() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    for advance in ("blast_furnace", "coke_blast_furnace", "hot_blast_furnace"):
        block = _advance_block(advance, advances)
        assert "unlock_building = iron_mine" not in block
        assert "unlock_building = iron_mine_improved" not in block


def test_slitting_mills_advances_iron_methods_and_deep_mine() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    block = _advance_block("slitting_mills", advances)

    assert re.search(r"^\s*unlock_building\s*=\s*iron_mine_deep\s*$", block, flags=re.M)
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_iron_mine_improved_slitting_dressed_ore\s*$",
        block,
        flags=re.M,
    )
    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_bog_iron_smelter_blast_furnace_finery\s*$",
        block,
        flags=re.M,
    )
    assert "unlock_building = bog_iron_smelter" not in block


def test_hot_blast_unlocks_final_bog_iron_method_not_building() -> None:
    advances = ADVANCES_PATH.read_text(encoding="utf-8")
    block = _advance_block("hot_blast_furnace", advances)

    assert re.search(
        r"^\s*unlock_production_method\s*=\s*pp_bog_iron_smelter_hot_blast_refining_maintenance\s*$",
        block,
        flags=re.M,
    )
    assert "unlock_building = bog_iron_smelter_hot_blast_furnace" not in block


def test_charcoal_buildings_exclude_coal_deposits() -> None:
    for key in ("charcoal_maker", "improved_charcoal_maker"):
        body = _load_blueprint(key)["building"]["body"]
        assert re.search(
            r"location_potential\s*=\s*\{\s*NOT\s*=\s*\{\s*raw_material\s*=\s*goods:coal\s*\}\s*\}",
            body,
        )


def test_marble_output_localization_uses_dedicated_quarry_chain() -> None:
    text = (
        (LOCALIZATION_ROOT / "pp_goods_output_map_modes_l_english.yml").read_text(encoding="utf-8")
        + "\n"
        + (LOCALIZATION_ROOT / "pp_rgo_modifiers_l_english.yml").read_text(encoding="utf-8")
    )

    marble_lines = [line for line in text.splitlines() if "marble" in line.lower()]
    assert any("marble_quarry" in line for line in marble_lines)
    assert any("marble_saw_yard" in line for line in marble_lines)
    assert not any("mining_village" in line for line in marble_lines)


def test_settlement_has_no_region_or_owner_rule() -> None:
    """Jan 2026-12-10: the Settlement stands wherever a location is that empty, no continent and no owner rule."""
    body = (ROOT / "mod" / "pp" / "in_game" / "common" / "building_types" / "zz_pp_settlement_building.txt").read_text(
        encoding="utf-8-sig"
    )
    body = re.sub(r"#[^\n]*", "", body)
    assert "location_population_percentage < 0.1" in body
    for term in ("continent", "is_overseas_for_owner", "is_colonial_subject", "pp_plantation_owner_allowed", "allow = {"):
        assert term not in body, term
