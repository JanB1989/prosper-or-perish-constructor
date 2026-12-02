"""Mamluk aims (docs/country_finetunes.md, 2026-12-02, Jan): never north or east; the Maghreb, Arabia and Nubia.

The peace AI keeps every location whose desire is above zero, so the blocked lands need a preference far below zero,
and the war planner needs its own rule for rulers seated there. Both must name the same lands.
"""

from __future__ import annotations

import re
from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "mod" / "pp"
PREFERENCES = MOD / "in_game/common/area_preferences/pp_conquest_preferences.txt"
SCORES = MOD / "in_game/common/ai_scripted_expansion_score/pp_mamluk_aims.txt"
ON_ACTION = MOD / "in_game/common/on_action/pp_country_finetunes.txt"

BLOCKED = {"anatolia_region", "caucasus_region", "balkan_region", "persia_region", "iraq_arabi_area"}
AIMS = {"maghreb_region", "arabia_region", "nubia_region"}


def _block(text: str, name: str) -> str:
    start = re.search(rf"^{name} = \{{", text, re.M)
    assert start, name
    depth = 0
    for i in range(start.end() - 1, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start.end() : i]
    raise AssertionError(name)


def _places(block: str) -> set[str]:
    return set(re.findall(r"\b(?:region|area)(?::|\s*=\s*)(?:region:|area:)?(\w+_(?:region|area))\b", block))


def test_blocked_lands_are_far_below_zero_and_aims_are_positive() -> None:
    text = PREFERENCES.read_text(encoding="utf-8")
    north = _block(text, "pp_mamluk_no_north")
    assert float(re.search(r"modifier = (-?[\d.]+)", north).group(1)) <= -2
    assert _places(north) == BLOCKED
    west = _block(text, "pp_mamluk_west_south")
    assert float(re.search(r"modifier = (-?[\d.]+)", west).group(1)) > 0
    assert _places(west) == AIMS


def test_the_war_planner_follows_the_same_lands() -> None:
    text = SCORES.read_text(encoding="utf-8")
    north = _block(text, "pp_mamluk_no_north")
    assert "never_attack" in north and "has_area_preference = pp_mamluk_no_north" in north
    assert _places(north) == BLOCKED
    west = _block(text, "pp_mamluk_west_south_focus")
    assert "never_attack" not in west and "has_area_preference = pp_mamluk_west_south" in west
    assert _places(west) == AIMS


def test_the_mamluks_get_both_preferences_at_start() -> None:
    mam = re.search(r"c:MAM \?= \{(.*?)\}", ON_ACTION.read_text(encoding="utf-8"), re.S).group(1)
    assert "add_area_preference = pp_mamluk_no_north" in mam
    assert "add_area_preference = pp_mamluk_west_south" in mam
