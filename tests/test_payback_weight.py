"""Payback weight: the term every goods producer's builder score ends in (payback_weight.py)."""

from pathlib import Path
import re

import pytest

from prosper_or_perish_constructor import payback_weight as pw

REPO = Path(__file__).resolve().parents[1]
MOD = REPO / "mod" / "pp"
VALUES = MOD / pw.OUTPUT

pytestmark = pytest.mark.skipif(not VALUES.is_file(), reason="mod not built")


@pytest.fixture(scope="module")
def text() -> str:
    return VALUES.read_text(encoding="utf-8-sig")


@pytest.fixture(scope="module")
def config() -> pw.Config:
    return pw.load_config(REPO / "constructor.toml")


def _block(text: str, name: str) -> str:
    found = re.search(rf"^{name} = \{{.*?^\}}", text, re.MULTILINE | re.DOTALL)
    assert found, name
    return found.group(0)


def test_every_term_a_building_names_is_written(text):
    named = {m.group(1) for path in (MOD / "in_game/common/building_types").glob("*.txt")
             for m in re.finditer(r"add = (pp_pb_\w+)", path.read_text(encoding="utf-8-sig"))}
    written = set(re.findall(r"^(pp_pb_\w+) = \{", text, re.MULTILINE))
    assert len(named) > 200
    assert named <= written, sorted(named - written)[:5]
    # and every value a term reads is written here or by the co-payment pass
    copay = (MOD / "in_game/common/script_values/pp_estate_copay.txt").read_text(encoding="utf-8-sig")
    known = written | set(re.findall(r"^(pp_cg_cut_\w+) = \{", copay, re.MULTILINE))
    for ref in set(re.findall(r"(?:add|subtract|min|value) = (pp_(?:pb|cg)_\w+)", text)):
        assert ref in known, ref


def test_a_term_is_the_yearly_return_on_the_crowns_price_capped(text, config):
    block = _block(text, "pp_pb_furniture_guild")
    lines = [line.strip() for line in block.splitlines()]
    order = [lines.index(x) for x in ("add = pp_pb_now_furniture_guild", "multiply = 12", "divide = {", "min = 0",
                                      f"max = {pw._n(config.cap)}", f"multiply = {pw._n(config.weight)}")]
    assert order == sorted(order), block
    assert re.search(r"owner \?= \{ subtract = pp_cg_cut_pp_cg_\w+ \}", block)  # a cut shortens the payback
    assert f"min = {pw._n(config.min_price_share)}" in block


def test_a_standing_building_counts_by_its_own_profit_a_new_one_by_its_recipe_and_hands(text, config):
    block = _block(text, "pp_pb_now_furniture_guild")
    assert "add = building_profit" in block
    assert 'divide = { value = "location_building_level(building_type:furniture_guild)" min = 1 }' in block
    assert "has_building = building_type:furniture_guild" in block  # a lookup, not a walk of the location's buildings
    assert "add = pp_pb_est_furniture_guild" in block
    assert f"min = {pw._n(config.hands_floor)} max = 1" in block
    assert "pop_type:burghers" in block
    est = _block(text, "pp_pb_est_furniture_guild")
    assert "pp_pb_s_furniture_guild_1" in est
    assert "scope:" not in text  # nothing here needs a caller to set a scope value


def test_farms_count_by_food_worth_alone_and_food_makers_add_it(text, config):
    assert "farms" in config.food_only
    farm = _block(text, "pp_pb_wheat_farm")
    assert "pp_pb_now_" not in farm and "multiply = pp_pb_food_worth" in farm
    assert "pp_pb_now_wheat_farm" not in text
    # a farm whose own weight does not follow its good's price sells by profit too (2026-12-14)
    fish = _block(text, "pp_pb_fishing_village")
    assert "add = pp_pb_now_fishing_village" in fish and "multiply = pp_pb_food_worth" in fish
    # the Tavern's food is victuals unpacked, not new food
    assert "pp_pb_food_worth" not in _block(text, "pp_pb_tavern")
    kitchen = _block(text, "pp_pb_cookshop")
    assert "add = pp_pb_now_cookshop" in kitchen and "multiply = pp_pb_food_worth" in kitchen
    worth = _block(text, "pp_pb_food_worth")
    assert f"divide = {pw._n(config.food_months)}" in worth and f"multiply = {pw._n(config.food_worth)}" in worth
    assert "multiply = pp_pb_people_worth" in worth
    people = _block(text, "pp_pb_people_worth")
    # never zero: a location of subsistence peasants alone still counts its food at the floor
    assert 0 < config.work_floor < 1 and people.rstrip().rstrip("}").rstrip().endswith(f"add = {pw._n(config.work_floor)}")
    assert "pp_subsistence_peasants" in people and f"divide = {pw._n(config.work_ref)}" in people
    assert "pp_location_stored_months" in worth


def test_numbers_keep_to_five_decimals(text):
    assert not re.search(r"\d\.\d{6,}", text)
