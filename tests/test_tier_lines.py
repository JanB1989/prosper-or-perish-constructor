from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

import pytest
from eu5gameparser.domain.availability import annotate_building_data_availability
from eu5gameparser.domain.eu5 import load_eu5_data

from prosper_or_perish_constructor import tier_lines
from prosper_or_perish_constructor.great_site_buildings import base_cap

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
LINES = {
    "alum_quarry", "amber_collector", "cinnabar_pit", "clay_pit", "coal_mine", "cocoa_grove", "coffee_grove", "copper_mine", "cotton_farm",
    "fiber_crops_farm", "gem_gravel_pit", "gold_diggings", "horse_breeders", "inland_saltworks", "iron_mine", "lead_mine",
    "lumber_mill", "marble_quarry", "pepper_garden", "saffron_croft", "salt_mine", "sand_pit", "sericulture_farm",
    "silver_mine", "stone_quarry", "sugarcane_farm", "tea_garden", "tin_streamworks", "tobacco_farm",
    # farm set 2026-12-08 (Jan: farms and food upgrades cheaper): the food lines are priced like every other line
    "wheat_farm", "rice_farm", "millet_farm", "maize_farm", "legume_farm", "potato_farm", "olive_farm", "cattle_farm",
    "fruit_orchard", "sheep_farms", "fishing_village", "forest_village", "camel_herders",
}


@pytest.fixture(scope="module")
def tiers() -> dict[str, tier_lines.Tier]:
    return {tier.tag: tier for tier in tier_lines.plan(ROOT, PROJECT)}


@pytest.fixture(scope="module")
def compiled() -> dict[str, dict]:
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    annotated = annotate_building_data_availability(data.building_data, data.advancements)
    return {row["name"]: row for row in annotated.buildings.to_dicts()}


def test_price_rule_stays_inside_its_bounds() -> None:
    config = tier_lines.load_config(PROJECT)
    assert tier_lines.tier_price(0.1, None, config) == 75
    assert tier_lines.tier_price(0.55, None, config) == 100
    assert tier_lines.tier_price(2.0, None, config) == 100
    assert tier_lines.tier_price(0.1, 75, config) == 125  # 112.5 rounds up
    assert tier_lines.tier_price(0.77, 100, config) == 150
    assert tier_lines.tier_price(1.3, 100, config) == 200
    assert tier_lines.tier_price(9.0, 100, config) == 200


def test_final_gold_carries_the_rank_efficiency_factor() -> None:
    """[tier_lines] price_factor: 1.30 from 2026-11-06 (the flat -0.3 rank build efficiency moved into the prices), 1.50
    since 2026-11-28 (Jan: building prices up 15 %)."""
    config = tier_lines.load_config(PROJECT)
    # 1.40 since the farm set (2026-12-08, Jan: building prices down a little)
    assert config.price_factor == Decimal("1.40") and config.final_round_to == 5
    assert tier_lines.final_gold(75, config) == 105
    assert tier_lines.final_gold(125, config) == 175
    assert tier_lines.final_gold(225, config) == 315
    assert tier_lines.final_gold(600, config) == 840


def test_price_pass_carries_the_same_factor() -> None:
    """zz_pp_building_price_stockpile.txt: gold = the old value in its comment x 1.5 x price_factor, in steps of 5."""
    config = tier_lines.load_config(PROJECT)
    text = (MOD / "in_game/common/prices/zz_pp_building_price_stockpile.txt").read_text(encoding="utf-8-sig")
    rows = re.findall(r"(?m)^TRY_INJECT:(\w+) = \{ gold = (\d+) \} # ([\d.]+) (.*)$", text)
    assert len(rows) == 79
    for key, gold, old, rest in rows:
        # age steps x1.7 instead of x2 (2026-12-10): the age 3-6 keys name their extra factor after the old value
        step = re.search(r" x([\d.]+) age step$", rest.rstrip())
        factor = float(step.group(1)) if step else 1.0
        assert int(gold) == tier_lines.final_gold(float(old) * 1.5 * factor, config), key


def test_no_rank_build_efficiency() -> None:
    """The rank build efficiency (-0.3 on every rank until 2026-11-06) lives in the prices; the ranks carry none."""
    text = (MOD / "in_game/common/location_ranks/pp_location_rank_adjustments.txt").read_text(encoding="utf-8-sig")
    assert "build_buildings_efficiency" not in text


def test_scope_is_the_raw_material_lines_and_the_extras(tiers: dict[str, tier_lines.Tier]) -> None:
    overrides = tier_lines.load_config(PROJECT).price_overrides
    assert {tier.line for tier in tiers.values()} - set(overrides) == LINES
    assert not {"charcoal_maker", "bog_iron_smelter", "cloth_guild"} & set(tiers)


@pytest.mark.parametrize(("line", "prices"), [
    (("iron_mine", "iron_mine_improved", "iron_mine_deep"), (100, 150, 225)),
    (("copper_mine", "copper_mine_adit", "copper_mine_deep"), (75, 125, 200)),
    (("coal_mine", "coal_mine_improved", "coal_mine_revolutions"), (100, 200, 300)),
    (("lead_mine", "lead_mine_bole_smelting", "lead_mine_cupola_smelting"), (75, 125, 200)),
    (("lumber_mill", "water_sawmill", "lumber_mill_improved"), (100, 150, 225)),
    (("clay_pit", "clay_washmill"), (75, 125)),
    (("tea_garden", "tea_sorting_garden"), (100, 200)),
    (("amber_collector", "amber_diggings"), (75, 125)),
])
def test_ladders(tiers: dict[str, tier_lines.Tier], line: tuple[str, ...], prices: tuple[int, ...]) -> None:
    """`prices`: the tier prices before price_factor; the keys hold them x price_factor (final_gold)."""
    config = tier_lines.load_config(PROJECT)
    assert tuple(tiers[tag].price for tag in line) == tuple(tier_lines.final_gold(price, config) for price in prices)


def test_compiled_buildings_carry_the_plan(tiers: dict[str, tier_lines.Tier], compiled: dict[str, dict]) -> None:
    from prosper_or_perish_constructor.estate_copay import own_price_keys

    own = own_price_keys(MOD)  # the estate co-payment puts its group's key (same gold) in the building's block
    for tag, tier in tiers.items():
        assert own.get(tag, compiled[tag]["price"]) == f"pp_{tag}_price", tag
        assert compiled[tag]["effective_price_gold"] == tier.price, tag
        if tier.deepens:
            # a line bound to a Great Site's raw material reads its tier cap through its site cap (great_site_buildings.py)
            assert base_cap(compiled[tag]["max_levels"]) == tier_lines.cap_name(tier.tier), tag


def test_upper_tiers_replace_every_older_tier(compiled: dict[str, dict]) -> None:
    assert set(compiled["iron_mine_deep"]["obsolete_buildings"]) == {"iron_mine_improved", "iron_mine"}
    assert set(compiled["iron_mine_improved"]["obsolete_buildings"]) == {"iron_mine"}
    assert set(compiled["lumber_mill_improved"]["obsolete_buildings"]) == {"water_sawmill", "lumber_mill"}


def test_depth_caps_keep_the_base_tier_on_the_rural_cap(compiled: dict[str, dict]) -> None:
    assert base_cap(compiled["iron_mine"]["max_levels"]) == tier_lines.BASE_CAP
    assert base_cap(compiled["iron_mine_improved"]["max_levels"]) == "pp_rural_building_cap_tier_1"
    assert base_cap(compiled["iron_mine_deep"]["max_levels"]) == "pp_rural_building_cap_tier_2"
    text = (MOD / tier_lines.CAPS_OUTPUT).read_text(encoding="utf-8-sig")
    assert text.count(f'desc = "{tier_lines.DEPTH_ROW}"') == 2
    assert re.search(r"pp_rural_building_cap_tier_2_depth = \{\n\tvalue = rural_building_cap\n\tmultiply = 0\.5\n", text)


def test_price_keys_are_defined_once() -> None:
    prices = MOD / "in_game/common/prices"
    ours = set(re.findall(r"(?m)^(pp_\w+_price)\s*=", (prices / tier_lines.PRICES_OUTPUT.name).read_text(encoding="utf-8-sig")))
    for path in prices.glob("*.txt"):
        if path.name != tier_lines.PRICES_OUTPUT.name:
            assert not ours & set(re.findall(r"(?m)^(?:[A-Z_]+:)?(pp_\w+_price)\s*=", path.read_text(encoding="utf-8-sig"))), path


def test_rewrite_gives_the_same_body_on_a_second_run() -> None:
    config = tier_lines.load_config(PROJECT)
    body = (
        "\nincrease_per_level_cost = 0.19\nmax_levels = rural_building_cap\nobsolete = b\n"
        "modifier = {\n    local_iron_output_modifier = 0.035\n    local_population_growth = -0.00015\n}\n"
    )
    tier = tier_lines.Tier(tag="c", line="a", tier=2, price=225, previous="b", older=("a",), deepens=True)
    once = tier_lines.rewrite(body, tier, config)
    assert tier_lines.rewrite(once, tier, config) == once
    assert "price = pp_c_price\n" in once and "max_levels = pp_rural_building_cap_tier_2\n" in once
    # the own-good line is level_scaling.py's: tier lines leave it as it is
    assert "obsolete = b\nobsolete = a\n" in once and "local_iron_output_modifier = 0.035\n" in once
