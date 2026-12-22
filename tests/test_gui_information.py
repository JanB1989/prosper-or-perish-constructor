"""A replaced vanilla view or text drops no information unless tests/data/vanilla_information_removed.toml says why.

The coast chip had lost vanilla's blockade information without anyone deciding so (found by a player, 2026-12-22).
"""

from __future__ import annotations

import tomllib
from collections import Counter
from functools import cache
from pathlib import Path

from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor import gui_information

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
ACCEPTED = ROOT / "tests" / "data" / "vanilla_information_removed.toml"
HELP = "restore it, or list it with its reason in tests/data/vanilla_information_removed.toml"


@cache
def _vanilla() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


@cache
def _accepted() -> dict:
    return tomllib.loads(ACCEPTED.read_text(encoding="utf-8"))


def test_replaced_views_drop_only_what_is_listed():
    accepted = {(entry["view"], item) for entry in _accepted()["view"] for item in entry["removed"]}
    removed = {(view, item) for view, items in gui_information.removed_from_views(_vanilla(), MOD_ROOT).items() for item in items}
    assert not sorted(removed - accepted), HELP
    assert not sorted(accepted - removed), "no longer removed: take the entry out"


def test_replaced_texts_drop_only_what_is_listed():
    accepted = {(key, item) for entry in _accepted()["text"] for key, items in entry["removed"].items() for item in items}
    removed = {(key, item) for key, items in gui_information.removed_from_texts(_vanilla(), MOD_ROOT).items() for item in items}
    assert not sorted(removed - accepted), HELP
    assert not sorted(accepted - removed), "no longer removed: take the entry out"


def test_every_accepted_removal_has_a_reason():
    assert all(len(entry["why"]) > 20 for kind in ("view", "text") for entry in _accepted()[kind])


def test_the_comparison_covers_the_replaced_files_and_the_stand_ins():
    views = {view for view, _, _ in gui_information.view_pairs(_vanilla(), MOD_ROOT)}
    assert {"in_game/gui/location_window.gui", "in_game/gui/economy_lateralview.gui", "estate_satisfaction_tooltip"} <= views
    assert set(gui_information.COPIES) <= views


def test_a_dropped_list_and_a_thinned_one_are_reported():
    vanilla = '''icon = { tooltipwidget = { using = Port_tooltip }  # text = "COMMENT"
        TooltipStringPairList = { textcontext = "[Location.GetBlockadeImpact]" }
        TooltipStringPairList = { text = "A" } button = { onclick = "[Open( 'x' )]" } }'''
    mod = 'icon = { TooltipStringPairList = { text = "A" } }'
    shown = gui_information.shown(gui_information.without_comments(vanilla))
    assert "show COMMENT" not in shown
    assert gui_information.removed(shown, gui_information.shown(mod)) == [
        "act [Open('x')]", "show [Location.GetBlockadeImpact]", "tip Port_tooltip", "tip TooltipStringPairList (2 -> 1)",
        "tip tooltipwidget"]
    assert gui_information.removed(Counter(), shown) == []


def test_information_lost_by_accident_is_back():
    """2026-12-22: blockade information, the port's sea zone, the sources of food productivity, the links in cap lines."""
    window = (MOD_ROOT / "in_game/gui/location_window.gui").read_text(encoding="utf-8-sig")
    for shown in ("GetBlockadeImpact", "GetDescriptionFor('blockade_force_required')", "LOC_COASTAL_SEAZONE_PORT", "LANDLOCKED_LOCATION_DESC"):
        assert shown in window
    food = gui_information.shown(gui_information.read(MOD_ROOT / "in_game/gui/shared/zz_pp_location_food_tooltip_absolute_sources.gui"))
    assert food["show [Location.GetFoodsOutputModifiersTooltip]"] == 1
    assert "BUILDING_LEVEL_DEVELOPMENT" not in gui_information.removed_from_texts(_vanilla(), MOD_ROOT)
