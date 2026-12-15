"""The staple foods: one list (2026-10-04, Jan) and every mechanic that reads it.

Staple crops, staple animals and staple fruits (the ``staple_group`` column of config/goods_categories.csv). Every
building that makes one provisions the province (so the store curve moves it), counts toward the Cookshop cap and is
staffed with the food makers; the store curve, the logistics bulk shares and the crop allocation read the same list.
"""

from __future__ import annotations

import re
import statistics
import tomllib
from pathlib import Path

import pytest
import yaml

from prosper_or_perish_constructor import logistics, provisioning, staple_foods, stored_food
from prosper_or_perish_constructor.worldbuilder import crop_allocation

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
BLUEPRINTS = ROOT / "blueprints/accepted/buildings"
MOD_ROOT = ROOT / "mod" / "pp"


def _body(name: str) -> str:
    raw = yaml.safe_load((BLUEPRINTS / f"{name}.yml").read_text(encoding="utf-8-sig"))
    return (raw.get("building") or {}).get("body") or ""


def _slots(body: str) -> list[dict[str, dict[str, object]]]:
    """The unique_production_methods blocks of a building body: method -> {good: amount, produced, output}."""
    slots = []
    for match in re.finditer(r"unique_production_methods = \{", body):
        i, depth = match.end(), 1
        while depth:
            depth += (body[i] == "{") - (body[i] == "}")
            i += 1
        methods = {}
        for method in re.finditer(r"(\w+) = \{([^{}]*)\}", body[match.end():i - 1]):
            values: dict[str, object] = {k: float(v) for k, v in re.findall(r"(\w+) = ([\d.]+)", method.group(2))}
            produced = re.search(r"produced = (\w+)", method.group(2))
            values["produced"] = produced.group(1) if produced else None
            methods[method.group(1)] = values
        slots.append(methods)
    return slots


def _staple_makers() -> dict[str, str]:
    """Accepted blueprint -> the staple food it makes (from its methods' outputs)."""
    staples = set(staple_foods.staple_foods())
    makers = {}
    for path in sorted(BLUEPRINTS.glob("*.yml")):
        made = set(re.findall(r"produced = (\w+)", _body(path.stem))) & staples
        if made:
            assert len(made) == 1, (path.stem, made)
            makers[path.stem] = made.pop()
    return makers


def test_one_list_in_three_groups() -> None:
    assert staple_foods.goods_in_group("crops") == ("legumes", "maize", "millet", "potato", "rice", "wheat")
    assert set(staple_foods.goods_in_group("animals")) == {"livestock", "fish", "wild_game", "wool", "camels"}
    assert set(staple_foods.goods_in_group("fruits")) == {"fruit", "olives"}
    assert len(staple_foods.staple_foods()) == 13
    # the category columns stay as they are: the staple crops are also the staple_crops subcategory
    assert {g for g in staple_foods.staple_foods() if staple_foods.staple_group(g) == "crops"} == set(
        staple_foods.goods_in_group("crops"))


def test_every_staple_food_maker_provisions_counts_and_is_staffed_as_food() -> None:
    makers = _staple_makers()
    assert set(makers) == set(provisioning.PROVISIONING_BUILDINGS)
    for building, good in makers.items():
        body = _body(building)
        assert provisioning.provisioned_good(building) == good, building
        assert provisioning.provision_method(building) in body, building
        assert "pp_staple_food_priority" in body, building
    # the Provision goods are staple foods
    assert set(provisioning.PROVISIONED_GOOD_BY_BUILDING.values()) == set(staple_foods.staple_foods())


def test_every_staple_food_maker_says_what_the_store_does() -> None:
    """Every staple food maker's description ends with the one store sentence (Jan, 2026-10-28): a high store means
    more goods for the market, a low one more Province Food."""
    for building in provisioning.PROVISIONING_BUILDINGS:
        raw = yaml.safe_load((BLUEPRINTS / f"{building}.yml").read_text(encoding="utf-8-sig"))
        assert raw["localization"]["entries"][f"{building}_desc"].endswith(f" {provisioning.STORE_DESC}"), building


def test_every_staple_food_is_on_the_store_curve() -> None:
    config = stored_food.load_config(PROJECT)
    assert config.staple_goods == staple_foods.staple_foods()
    lines = stored_food.curve_lines(config, 0)
    for good in config.staple_goods:
        assert float(lines[f"local_{good}_output_modifier"]) < 0, good   # a low store keeps the food at home
    raw = tomllib.loads(PROJECT.read_text(encoding="utf-8"))
    assert "staple_goods" not in raw["stored_food"]["curve"]


# Province Food / (12 x output value), median of the 32 crop farms; x0.9 on 2026-11-28 (was 0.2659): Jan's food set
# scaled every staple food maker's Province Food by 0.9, so the balance between the goods and their store lines stays
FARM_MEDIAN_BEFORE_AGE_FOOD_STEP = 0.2659 * 0.9


def test_staple_curve_factors_follow_the_crop_farm_balance() -> None:
    """A good's factor is 0.40 x the median over its provisioning buildings of Province Food / (12 x its output value
    at their best methods), over the crop farms' median of the same ratio (constructor.toml [stored_food.curve])."""
    config = stored_food.load_config(PROJECT)
    prices = {good: float(provisioning.provisioned_good_price(good)) for good in config.staple_goods}
    ratios: dict[str, list[float]] = {}
    for building, good in _staple_makers().items():
        food = output = 0.0
        for slot in _slots(_body(building)):
            if provisioning.provision_method(building) in slot:
                food = float(slot[provisioning.provision_method(building)]["output"])
            elif not any(name.endswith("_market_sales") for name in slot):
                output += max(float(m.get("output", 0)) if m.get("produced") == good else 0.0 for m in slot.values())
        ratios.setdefault(good, []).append(food / (12 * output * prices[good]))
    farm_goods = set(provisioning.CROP_FARM_GOODS.values())
    farm_median = statistics.median(r for good in farm_goods for r in ratios[good])
    for good in config.staple_goods:
        rule = config.staple_factor * statistics.median(ratios[good]) / farm_median
        if good in farm_goods:
            assert config.factor(good) == config.staple_factor, good
            assert rule == pytest.approx(config.staple_factor, abs=0.02), good
        else:
            # the other staples were balanced against the crop farms' median before the 2026-10-14 age 4/5 flat food
            # step (Jan: 4.5 / 6.0 -> 9.0 / 12.0); that relief is extra food on purpose and leaves their store lines
            rule = config.staple_factor * statistics.median(ratios[good]) / FARM_MEDIAN_BEFORE_AGE_FOOD_STEP
            assert config.factor(good) == pytest.approx(rule, abs=0.01), (good, round(rule, 3))


def test_logistics_bulk_shares_cover_every_staple_food() -> None:
    config = logistics.load_config(PROJECT)
    assert {good for good, _ in config.bulky_staples} == set(staple_foods.staple_foods())
    assert all(0 < share <= 1 for _, share in config.bulky_staples)


def test_crop_allocation_reads_the_staple_crops() -> None:
    raw = tomllib.loads(PROJECT.read_text(encoding="utf-8"))
    assert "grains" not in raw["worldbuilder"]["start"]["crops"]
    assert crop_allocation.load_crop_config(raw, ROOT).staple_crops == staple_foods.goods_in_group("crops")


def test_victualling_yard_ships_salt_beef_and_raises_the_cookshop_cap() -> None:
    body = _body("victualling_yard")
    methods = {name: m for slot in _slots(body) for name, m in slot.items()}
    beef = methods["pp_victualling_yard_salt_beef_shipment"]
    grain = methods["pp_victualling_yard_grain_shipment"]
    # the same gold of staple per victual as every other shipment (livestock at 1.5), so it stays food-neutral
    assert beef["livestock"] * float(provisioning.provisioned_good_price("livestock")) == pytest.approx(grain["wheat"], abs=0.002)
    assert beef["output"] == grain["output"]
    # sheep walked to their markets: no wool shipment
    assert not any(m.get("wool") for m in methods.values())
    raw_block = body[body.index("raw_modifier = {"):]
    assert "local_pp_victualling_yard_levels = 1" in raw_block[:raw_block.index("}")]
    caps = (MOD_ROOT / "in_game/common/script_values/pp_building_caps.txt").read_text(encoding="utf-8-sig")
    helper = caps[caps.index("cookshop_max_level_pp_building_level_province_victualling_yards = {"):]
    helper = helper[:helper.index("\n}")]
    assert "value = pp_location_province_victualling_yard_levels" in helper and "multiply = 0.5" in helper
    cap = caps[caps.index("cookshop_max_level = {"):]
    assert "this.cookshop_max_level_pp_building_level_province_victualling_yards" in cap[:cap.index("\n}")]
    values = (MOD_ROOT / "in_game/common/script_values/pp_food_building_values.txt").read_text(encoding="utf-8-sig")
    # whole Yard levels, not the input-scaled raw_modifier counter (food_level_counts.py, 2026-10-24)
    assert "add = pp_location_victualling_yard_building_levels" in values
    assert "add = modifier:local_pp_victualling_yard_levels" not in values
    counts = (MOD_ROOT / "in_game/common/script_values/pp_food_building_level_counts.txt").read_text(encoding="utf-8-sig")
    assert "location_building_level(building_type:victualling_yard)" in counts
    types = (MOD_ROOT / "main_menu/common/modifier_type_definitions/pp_food_building_modifier_types.txt").read_text(
        encoding="utf-8-sig")
    assert "local_pp_victualling_yard_levels = {" in types


def _tavern_weight() -> str:
    body = _body("tavern")
    start = body.index("ai_construct_weight = {")
    i, depth = body.index("{", start) + 1, 1
    while depth:
        depth += (body[i] == "{") - (body[i] == "}")
        i += 1
    return body[start:i]


def test_tavern_weight_has_no_cost_per_standing_level() -> None:
    """2026-12-15 (Jan, c00c41fed): the build rule replaced the cost of 100 per standing Tavern level (from 8 stored
    months) and the 14-16 month store veto; the weight reads neither the Tavern's levels nor a store-month veto."""
    weight = _tavern_weight()
    assert "location_building_level(building_type:tavern)" not in weight
    assert not re.search(r"subtract = \{ value = pp_location_stored_months subtract = \d+ divide = 2", weight)
    # what stays: the base, the store term per income, the food urgency
    assert "value = -60" in weight
    assert re.search(r"add = \{ value = 6 subtract = pp_location_stored_months divide = 6 min = 0 max = 1 "
                     r"multiply = 120 \}\s+divide = \{ value = scope:owner.monthly_income_total add = 10 \}", weight)
    assert "add = pp_food_urgency_weight" in weight


def test_tavern_veto_follows_the_build_rule() -> None:
    """2026-12-15 (Jan): a flat veto wherever the province's Taverns are not short (pp_tavern_build_open). Evening (Jan:
    London at 1.7 stored months never qualified): a level where a Tavern would serve, the store will still be short of
    that point in 24 months at its averaged REAL change (spoilage included), a further level would be at least half used,
    and none is under construction."""
    weight = _tavern_weight()
    assert re.search(r"subtract = \{ value = 1 subtract = pp_tavern_build_open multiply = 10000 \}", weight)
    # the veto comes after the food urgency, so no urgency can lift a closed province above zero
    assert weight.index("add = pp_food_urgency_weight") < weight.index("subtract = pp_tavern_build_open")
    values = (MOD_ROOT / "in_game/common/script_values/pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    rule = values[values.index("pp_tavern_build_open = {"):]
    rule = rule[:rule.index("\n}")]
    for condition in ("pp_tavern_working_gap > 0", "pp_tavern_build_gap > 0", "NOT = { has_building = building_type:tavern }",
                      "pp_tavern_build_levels >= 0.5", "building_levels_under_construction >= 1"):
        assert condition in rule, condition
    # the old sign test on made - eaten is gone: it left out spoilage and read +9 % of eating where stores stood still
    assert "pp_location_province_food_balance" not in rule and "pp_tavern_avg_balance < 0" not in rule
    gap = values[values.index("pp_tavern_build_gap = {"):]
    gap = gap[:gap.index("\n}")]
    assert "value = pp_tavern_working_gap" in gap and "multiply = 24" in gap
    # the average follows the store's real change, a month of eating at most per month
    effect = (MOD_ROOT / "in_game/common/scripted_effects/pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    # a plain mean of the months seen until 24 are in (Jan: it fits from the first month), a 24-month average after
    assert "subtract = var:pp_tav_store_last" in effect and "divide = var:pp_tav_bal_n" in effect
    assert "limit = { var:pp_tav_bal_n < 24 }" in effect
    assert "value = pp_province_food_balance" not in effect

