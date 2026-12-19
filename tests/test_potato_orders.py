"""The Potato Orders of Brandenburg-Prussia (docs/country_finetunes.md "Potato Orders").

The decision and its two step events turn grain and pulse land to potatoes and swap that crop's farm levels for potato
farm levels of the same tier. The swap only keeps every farm in its place when each pair takes the same land, so a
change to a crop line's tiers or land fails here; so does a missing text, modifier or tooltip.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
COMMON = MOD / "in_game" / "common"
EFFECTS = COMMON / "scripted_effects" / "pp_potato_effects.txt"
DECISION = COMMON / "decisions" / "pp_brandenburg_decisions.txt"
EVENTS = MOD / "in_game" / "events" / "pp_potato_events.txt"
MODIFIERS = MOD / "main_menu" / "common" / "static_modifiers" / "pp_potato_modifiers.txt"
LOC = MOD / "main_menu" / "localization" / "english" / "pp_potato_l_english.yml"
CROPS = ("wheat", "millet", "legume")
TIERS = ("farm", "farmstead", "rotations", "model_farm")


def _building_land(name: str) -> float:
    for path in (COMMON / "building_types").glob("zz_pp_*_farm_tier*.txt"):
        text = path.read_text(encoding="utf-8-sig")
        if re.search(rf"^{name} = \{{", text, re.M):
            raw = re.search(r"^raw_modifier = \{(.*?)^\}", text, re.M | re.S)
            assert raw, f"{name}: no raw_modifier"
            assert re.search(rf"pp_levels_{name} = 1", raw.group(1)), f"{name}: no level counter"
            land = re.search(r"local_population_capacity = (-?[0-9.]+)", raw.group(1))
            return float(land.group(1)) if land else 0.0
    raise AssertionError(f"building {name} not found")


@pytest.mark.parametrize("crop", CROPS)
@pytest.mark.parametrize("tier", TIERS)
def test_each_swapped_farm_tier_takes_the_same_land(crop: str, tier: str) -> None:
    assert _building_land(f"{crop}_{tier}") == _building_land(f"potato_{tier}")


def test_the_swap_covers_every_tier_of_every_crop() -> None:
    text = EFFECTS.read_text(encoding="utf-8-sig")
    for tier in TIERS:
        assert f"building_type:potato_{tier} value = modifier:pp_levels_$CROP$_{tier}" in text
        assert f"building = building_type:$CROP$_{tier}" in text
    for crop in CROPS:
        assert f"CROP = {crop} }}" in text


def test_texts_modifiers_and_tooltips_exist() -> None:
    loc = set(re.findall(r"^ ([A-Za-z0-9_.]+):", LOC.read_text(encoding="utf-8-sig"), re.M))
    calls = DECISION.read_text(encoding="utf-8-sig") + EVENTS.read_text(encoding="utf-8-sig")
    keys = set(re.findall(r"(?:name|title|desc|historical_info) = ((?:pp_bra_potato|pp_potato)[A-Za-z0-9_.]+)", calls))
    keys |= set(re.findall(r"TT = ([a-z_]+)", calls))
    keys.discard("pp_potato_path")  # the variable, set_variable = { name = ... }
    assert keys - loc == set()
    steps = set(re.findall(r"STEP = ([0-9])", calls))
    assert steps == {"1", "2", "3"}
    modifiers = MODIFIERS.read_text(encoding="utf-8-sig")
    for step in steps:
        assert re.search(rf"^pp_potato_orders_{step} = \{{", modifiers, re.M)
        assert f"STATIC_MODIFIER_NAME_pp_potato_orders_{step}" in loc
        assert f"STATIC_MODIFIER_DESC_pp_potato_orders_{step}" in loc
    for call in re.findall(r"pp_potato_convert_locations = \{([^}]*)\}", calls):
        assert "COUNT =" in call and "TT =" in call
