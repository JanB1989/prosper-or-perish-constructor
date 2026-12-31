"""Nobody expands an RGO (2026-12-31, Jan).

An estate has one slot for its next project. The price of 999,000 gold alone left a third to two thirds of the noble estates
saving for an RGO expansion forever, with no building planned meanwhile. The game refuses an expansion while the market cannot
supply its goods and re-checks a planned one every month, so goods no market holds stop the wish and drop what is planned.
The estates' right to expand is gone from every vanilla object that grants it; the game never re-checks that right.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory, load_profile
from prosper_or_perish_constructor.blank_effects import WITHOUT_FUNCTION

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
LOAD_ORDER = ROOT / "constructor.load_order.toml"
CATEGORIES = {"farming", "mining", "hunting", "gathering", "forestry"}
OUT_OF_REACH = 1_000_000   # the largest market held about 14,000 lumber in three full games
RIGHT = re.compile(r"^\s*(\w+_allowed_to_build_rgo)\s*=\s*yes", re.M)
BLOCK = re.compile(r"^(?:(?:TRY_)?(?:REPLACE|INJECT):)?([A-Za-z_0-9]+)\s*=\s*\{", re.M)
DEFINITIONS = {"modifier_type_definitions", "modifier_icons"}


def _texts(root: Path) -> list[tuple[Path, str]]:
    return [
        (path, re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig", errors="replace")))
        for part in ("in_game", "main_menu")
        for path in sorted((root / part).rglob("*.txt"))
        if not DEFINITIONS & set(path.parts)
    ]


@cache
def _vanilla() -> list[tuple[Path, str]]:
    return _texts(LoadOrderConfig.load(LOAD_ORDER).vanilla_root / "game")


@cache
def _mod() -> list[tuple[Path, str]]:
    return _texts(MOD)


def test_no_market_holds_the_goods_of_an_rgo_expansion() -> None:
    demands = {e.key: e.value for e in load_merged_directory(load_profile("constructor", LOAD_ORDER), "goods_demand").entries}
    found = {key.removeprefix("upgrade_rgo_demand_") for key in demands if key.startswith("upgrade_rgo_demand_")}
    assert found == CATEGORIES, f"the game's RGO expansion goods changed: {sorted(found)}"
    for category in sorted(CATEGORIES):
        block = demands[f"upgrade_rgo_demand_{category}"]
        assert isinstance(block, CList)
        amounts = {e.key: float(e.value) for e in block.entries if e.key not in ("category", "hidden")}
        assert amounts and min(amounts.values()) >= OUT_OF_REACH, (category, amounts)


def test_nothing_else_uses_the_goods_of_an_rgo_expansion() -> None:
    # an expedition's camp on one of these would never finish its work
    users = [path.name for path, text in _mod() if re.search(r"demand:upgrade_rgo_demand_|=\s*upgrade_rgo_demand_", text)]
    assert not users, users


def test_the_mod_grants_no_estate_the_right() -> None:
    granting = {(path.name, right) for path, text in _mod() for right in RIGHT.findall(text)}
    assert not granting, granting


def test_every_vanilla_grant_of_the_right_is_replaced() -> None:
    grants = {
        [m for m in BLOCK.finditer(text, 0, grant.start())][-1].group(1)
        for _, text in _vanilla() for grant in RIGHT.finditer(text)
    }
    assert grants, "no vanilla grant found: the game root is wrong"
    mod_text = "\n".join(text for _, text in _mod())
    missing = sorted(name for name in grants if not re.search(rf"^(?:TRY_)?REPLACE:{name}\s*=", mod_text, re.M))
    assert not missing, f"vanilla lets an estate expand RGOs in {missing}; replace each without that line"


def test_every_right_of_the_game_counts_as_a_line_without_a_function() -> None:
    types = LoadOrderConfig.load(LOAD_ORDER).vanilla_root / "game" / "main_menu" / "common" / "modifier_type_definitions"
    text = "\n".join(path.read_text(encoding="utf-8-sig", errors="replace") for path in types.glob("*.txt"))
    rights = set(re.findall(r"^(\w+_allowed_to_build_rgo|overlord_blocked_from_building_rgos)\s*=", text, re.M))
    assert rights and rights <= WITHOUT_FUNCTION, rights - WITHOUT_FUNCTION
