"""Nothing the player can look at comes out blank in game, whatever emptied it (blank_effects.py)."""

from __future__ import annotations

from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory, load_profile
from prosper_or_perish_constructor.blank_effects import (
    WITHOUT_FUNCTION,
    ZEUS_OMEN_LINES,
    UnlockTargets,
    card_lines,
    dead_advance_lines,
    dead_lines,
    dead_modifier_blocks,
    empty_advances,
    is_dead_block,
    switched_off,
)
from prosper_or_perish_constructor import start_technology as st

ROOT = Path(__file__).resolve().parents[1]
LOAD_ORDER = ROOT / "constructor.load_order.toml"
MOD_ROOT = ROOT / "mod" / "pp"


def test_no_advance_shows_a_bare_title_in_game() -> None:
    empty = empty_advances(LOAD_ORDER)
    assert not empty, f"{len(empty)} advances have nothing on their card:\n" + "\n".join(empty)


def test_no_line_of_an_advance_gives_nothing() -> None:
    """Every single unlock and modifier, not one live line per card: Borough Privileges passed with nine switched-off town
    rights because two of its eleven worked (2026-12-30)."""
    dead = dead_advance_lines(LOAD_ORDER)
    assert not dead, f"{len(dead)} lines on advances give nothing:\n" + "\n".join(dead)


def test_every_kind_of_unlock_is_looked_up() -> None:
    """No advance of vanilla or the mod carries an unlock the check cannot follow, and the check does follow each kind."""
    targets = UnlockTargets(load_profile("constructor", LOAD_ORDER))
    kinds: dict[str, str] = {}
    for profile in ("vanilla", "constructor"):
        for entry in load_merged_directory(load_profile(profile, LOAD_ORDER), "advances", scope="in_game").entries:
            for item in entry.value.entries:
                if item.key.startswith("unlock_"):
                    kinds.setdefault(item.key, entry.key)
    assert len(kinds) >= 19, sorted(kinds)
    for kind in kinds:
        reason = targets.fault(kind, "no_such_thing_anywhere")
        assert reason and "nobody checks yet" not in reason, (kind, reason)
    assert "nobody checks yet" in str(targets.fault("unlock_something_new", "x"))


def test_the_check_sees_what_players_reported() -> None:
    """The states of 2026-12-30, on the real game data: each of these passed the old check."""
    targets = UnlockTargets(load_profile("constructor", LOAD_ORDER))

    def lines(body: str) -> list[str]:
        return list(dead_lines(parse_text(f"x = {{ {body} }}").entries[0].value, targets.fault))

    assert lines("unlock_town_rights = royal_tooling_rights") == ["unlock_town_rights = royal_tooling_rights is switched off"]
    assert lines("unlock_town_rights = tooling_charter unlock_town_rights = royal_market_rights") == [
        "unlock_town_rights = tooling_charter is switched off"
    ]
    assert lines("unlock_production_method = copper_base") == [
        "unlock_production_method = copper_base is a method no building runs"
    ]
    assert lines("unlock_policy = no_such_policy") == ["unlock_policy = no_such_policy does not exist"]
    assert lines("unlock_diplomacy = { supportrebels }") == []
    assert lines("unlock_diplomacy = { no_such_action }")
    assert lines("global_rgo_build_time = -0.1 discipline = 0.05") == ["global_rgo_build_time = -0.1 does nothing in the mod"]
    assert lines("expand_rgo_mining_cost_modifier = -0.1 expand_rgo_mining_cost_modifier = 0.1") == []


def test_switched_off_means_nobody_can_have_it() -> None:
    def off(body: str) -> bool:
        return switched_off(parse_text(f"x = {{ {body} }}").entries[0].value)

    assert off("potential = { always = no }")
    assert off("allow = { always = no } location_modifier = { discipline = 0.05 }")
    assert not off("potential = { always = yes }")
    assert not off("allow = { OR = { always = no is_port = yes } }")
    assert not off("location_modifier = { }")


def test_the_modifiers_without_a_function_have_none() -> None:
    """Nobody can expand an RGO: every raw good blocks it (the price: tests/test_rgo_expansion_price.py). If expansion
    comes back, its building time counts again and leaves WITHOUT_FUNCTION."""
    goods = load_merged_directory(load_profile("constructor", LOAD_ORDER), "goods", scope="in_game").entries
    raw = [good for good in goods if str(good.value.first("category")) == "raw_material"]
    assert len(raw) > 40
    assert not [good.key for good in raw if good.value.first("block_rgo_upgrade") is not True]
    types = {entry.key for entry in load_merged_directory(
        load_profile("constructor", LOAD_ORDER), "modifier_type_definitions", scope="main_menu").entries}
    assert WITHOUT_FUNCTION <= types


def test_advances_the_passes_write_lose_their_dead_lines() -> None:
    config = LoadOrderConfig.load(LOAD_ORDER)
    advances = {
        "a": st.Advance("a", st.parse_statements(
            "age = age_1_traditions unlock_town_rights = tooling_charter unlock_town_rights = royal_market_rights "
            "global_rgo_build_time = -0.1 discipline = 0.05")),
        "b": st.Advance("b", st.parse_statements("age = age_1_traditions expand_rgo_mining_cost_modifier = -0.1")),
    }
    clean = st.without_dead_lines(advances, config.vanilla_root, MOD_ROOT)
    assert [s.key for s in clean["a"].body] == ["age", "unlock_town_rights", "discipline"]
    assert clean["a"].dropped == ("unlock_town_rights = tooling_charter", "global_rgo_build_time = -0.1")
    assert clean["b"] is advances["b"]   # the RGO cost redirects keep their own pairs


def test_no_modifier_block_comes_to_nothing() -> None:
    dead = dead_modifier_blocks(LOAD_ORDER)
    assert not dead, f"{len(dead)} modifier blocks show nothing in game:\n" + "\n".join(dead)


def test_card_lines_list_what_the_game_lists() -> None:
    values = {"zeroed_food": 0.0, "live_value": 0.05, "a_formula": float("nan")}
    known = {"real_building", "real_policy"}

    def lines(body: str) -> list[str]:
        advance = parse_text(f"x = {{ age = age_1_traditions requires = y icon = z {body} }}").entries[0].value
        return list(card_lines(advance, values, lambda key, target: target in known))

    assert lines("") == []
    assert lines("potential = { has_or_had_tag = SMO } allow_children = no") == []
    assert lines("global_monthly_food_modifier = zeroed_food") == []     # Tamed Steppes: vanilla's line, valued 0 by the mod
    assert lines("discipline = 0.05 discipline = -0.05") == []           # an inject cancels the vanilla line
    assert lines("discipline = 0") == []
    assert lines("discipline = no_such_value") == []
    assert lines("unlock_building = removed_building") == []
    assert lines("can_colonize = no") == []
    assert lines("modifier_while_progressing = { discipline = 0.05 }") == []
    assert lines("discipline = 0.05") == ["discipline"]
    assert lines("discipline = live_value") == ["discipline"]
    assert lines("discipline = a_formula") == ["discipline"]
    assert lines("fort_limit_modifier = @fort_limit_modifier_increase") == ["fort_limit_modifier"]
    assert lines("global_monthly_food_modifier = zeroed_food discipline = 0.05") == ["discipline"]
    assert lines("unlock_building = real_building") == ["unlock_building"]
    assert lines("unlock_policy = real_policy") == ["unlock_policy"]
    assert lines("unlock_policy = no_policy") == []
    assert lines("unlock_diplomacy = { real_policy }") == ["unlock_diplomacy"]
    assert lines("global_rgo_build_time = -0.1") == []                   # nothing to act on (Renaissance Building Methods)
    assert lines("can_colonize = yes") == ["can_colonize"]
    # the tooltip's header only: Potato Cultivation showed a blank card and "None." with nothing else (2026-11-14)
    assert lines("pure_tooltip_entry = some_text_tt") == []
    assert lines("pure_tooltip_entry = some_text_tt discipline = 0.05") == ["discipline"]


def test_dead_blocks_are_the_ones_where_all_that_is_written_comes_to_nothing() -> None:
    values = {"zeroed_food": 0.0, "live_value": 0.05, "a_formula": float("nan")}
    types = {"food", "discipline", "can_raid", "local_rgo_build_time"}

    def dead(body: str) -> bool:
        block = parse_text(f"x = {{ {body} }}").entries[0].value
        assert isinstance(block, CList)
        return is_dead_block(block, values, types)

    assert dead("food = zeroed_food")                                    # Green Thumb, Freyr
    assert dead("scale = { value = 2 add = 1 } food = zeroed_food")      # Zeus's omen: the scale is no line
    assert dead("discipline = 0.05 discipline = -0.05")
    assert dead("food = no_such_value")
    assert dead("can_raid = no")
    assert dead("local_rgo_build_time = -0.25 food = zeroed_food")       # Volcanic Soil
    assert not dead("")                                                  # empty on purpose: nothing was written
    assert not dead("factor = 0")                                        # a chance block: no modifier type
    assert not dead("food = zeroed_food discipline = 0.05")
    assert not dead("food = live_value")
    assert not dead("food = a_formula")
    assert not dead("food = @a_constant")
    assert not dead("can_raid = yes")


def test_tooltip_lines_of_the_mods_advances_have_text() -> None:
    english = MOD_ROOT / "main_menu" / "localization" / "english"
    text = "\n".join(path.read_text(encoding="utf-8-sig") for path in english.glob("*.yml"))
    advances = load_merged_directory(load_profile("constructor", LOAD_ORDER), "advances", scope="in_game").entries
    missing = sorted(
        f"{entry.key}: {tooltip}"
        for entry in advances
        for tooltip in map(str, entry.value.values("pure_tooltip_entry"))
        if tooltip.startswith("pp_") and f" {tooltip}:" not in text
    )
    assert not missing, "\n".join(missing)


def test_the_hellenism_copy_is_vanillas_file_plus_zeus_omen_lines() -> None:
    """A same-path copy replaces vanilla's file: a game update that changes it fails here, then copy it again."""
    relative = Path("in_game/common/gods/hellenism.txt")
    vanilla = (LoadOrderConfig.load(LOAD_ORDER).vanilla_root / "game" / relative).read_bytes()
    assert (MOD_ROOT / relative).read_bytes().replace(ZEUS_OMEN_LINES, b"") == vanilla
