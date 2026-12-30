"""Every effect of the compiled mod shows that it does something (effect_proof.py)."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory, load_profile
from prosper_or_perish_constructor import effect_proof as proof
from prosper_or_perish_constructor.blank_effects import NO_EFFECT_ALONE, is_dead_block

ROOT = Path(__file__).resolve().parents[1]
LOAD_ORDER = ROOT / "constructor.load_order.toml"


@pytest.fixture(scope="module")
def games() -> tuple[proof.Game, proof.Game]:
    config = LoadOrderConfig.load(LOAD_ORDER)
    return proof.Game(config, with_mod=True), proof.Game(config, with_mod=False)


def test_every_effect_does_something(games) -> None:
    faults = proof.unproven_lines(*games)
    assert not faults, f"{len(faults)} effects do nothing:\n" + "\n".join(faults)


def test_script_hands_out_nothing_dead(games) -> None:
    """Event options, decisions, situations, missions: no empty modifier, nothing gone or switched off."""
    faults = proof.dead_gifts(*games)
    assert not faults, f"{len(faults)} things handed out do nothing:\n" + "\n".join(faults)


def test_the_check_reads_the_whole_game(games) -> None:
    """It must not pass because it looks at little: the folders, the events and the kinds of blocks it goes through."""
    merged, _vanilla = games
    blocks = list(merged.blocks())
    assert len(blocks) > 10_000, len(blocks)
    folders = {folder for folder, *_rest in blocks}
    assert {"advances", "building_types", "static_modifiers", "auto_modifiers", "estate_privileges", "government_reforms", "laws",
            "town_rights", "religious_aspects", "traits", "estates", "cabinet_actions", "parliament_issues"} <= folders
    assert sum(name.startswith("in_game/events/") for name in merged.files) > 300
    handed = {inside or plain for text in merged.script.values() for _holder, inside, plain in proof.ADDS_MODIFIER.findall(text)}
    assert len(handed & set(merged.objects("static_modifiers"))) > 2_000, len(handed)


def test_every_exemption_is_still_needed(games) -> None:
    merged, _vanilla = games
    values = merged.objects("auto_modifiers")
    for folder, key, line in proof.SWITCHES:
        assert folder == "auto_modifiers" and values[key].first(line) is not None
    statics = merged.objects("static_modifiers")
    for name in proof.NEUTRAL_MODIFIERS:
        assert not proof.lines_of(statics[name], merged.categories, merged.values), f"{name} has lines now"
    for pattern in proof.DISPLAY_LINES:
        assert any(proof.re.fullmatch(pattern, name) for name in merged.categories), f"{pattern}: no such modifier any more"


# --- small games: each state below reached players or would have -----------------------------------------------------------
@dataclass
class _Entry:
    key: str
    value: object
    source_file: str = "x.txt"


@dataclass
class _Small(proof.Game):
    content: dict[str, str]
    files: dict[str, str] = field(default_factory=dict)
    values: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._parsed = {
            name: [_Entry(item.key, item.value) for item in parse_text(text).entries] for name, text in self.content.items()
        }

    @cached_property
    def folders(self) -> list[tuple[str, str]]:
        return [("in_game", name) for name in self._parsed]

    def folder(self, scope: str, name: str) -> list:
        return self._parsed.get(name, [])


TYPES = "\n".join(
    f"{name} = {{ game_data = {{ category = {category} }} }}"
    for name, category in {
        "discipline": "country", "global_wheat_output_modifier": "country", "global_iron_output_modifier": "country",
        "local_unrest": "location", "local_rgo_build_time": "location", "global_raw_material_output": "country",
        "was_read_by_script": "country",
    }.items()
)
OWN = "\n".join(
    f"{name} = {{ game_data = {{ category = {category} }} }}"
    for name, category in {"pp_something": "country", "pp_cap": "location", "global_victuals_output_modifier": "country",
                           "global_nothing_output_modifier": "country"}.items()
)
VANILLA = {
    "modifier_type_definitions": TYPES,
    "goods": "wheat = { x = 1 }\niron = { x = 1 }",
    "static_modifiers": "a = { discipline = 0.1 local_unrest = 1 was_read_by_script = 1 }\ntimer = { }",
    "town_rights": "guild = { allow = { is_town = yes } }",
    "scripted_effects": "e = { if = { limit = { modifier:was_read_by_script > 0 } } }",
}


def _faults(change: dict[str, str], files: dict[str, str] | None = None) -> list[str]:
    merged = {**VANILLA, "modifier_type_definitions": TYPES + "\n" + OWN, "goods": VANILLA["goods"] + "\nvictuals = { x = 1 }"}
    merged.update({name: merged.get(name, "") + "\n" + text if not text.startswith("=") else text[1:] for name, text in change.items()})
    now, before = _Small(merged, files or {}), _Small(VANILLA, {})
    return [line.split(": ", 1)[1] for line in (*proof.unproven_lines(now, before), *proof.dead_gifts(now, before))]


def test_a_line_without_proof_is_a_fault() -> None:
    assert _faults({}) == []
    assert _faults({"static_modifiers": "b = { discipline = 0.05 }"}) == []                       # vanilla gives it
    assert _faults({"static_modifiers": "b = { global_victuals_output_modifier = 0.1 }"}) == []   # a good like wheat, iron
    unread = "is read by nothing: no script, no vanilla line, no family of the game"
    assert _faults({"static_modifiers": "b = { global_nothing_output_modifier = 0.1 }"}) == [     # no such good
        f"global_nothing_output_modifier {unread}"]
    assert _faults({"static_modifiers": "b = { pp_something = 1 }"}) == [f"pp_something {unread}"]
    assert _faults({"static_modifiers": "b = { pp_something = 1 pp_something = -1 }"}) == []      # cancels out: no line
    assert _faults({"static_modifiers": "b = { pp_something = 1 }", "script_values": "v = { value = modifier:pp_something }"}) == []
    # the mod replaced the script that read vanilla's own type
    assert _faults({"scripted_effects": "=e = { }"}) == ["was_read_by_script is read by vanilla's script only, which the mod replaced"]


def test_dead_and_unknown_lines_are_faults_beside_live_ones() -> None:
    assert _faults({"town_rights": "x = { location_modifier = { local_rgo_build_time = -0.1 local_unrest = -1 } }"}) == [
        "local_rgo_build_time = -0.1 does nothing in the mod"]
    assert _faults({"static_modifiers": "b = { discipline = 0.05 disciplin = 0.05 }"}) == ["disciplin is no modifier the game knows"]
    assert _faults({"advances": "a = { age = age_1_traditions discipline = 0.05 global_wheat_ouput_modifier = 0.1 }"}) == [
        "global_wheat_ouput_modifier is no modifier the game knows"]
    # nobody can have it
    assert _faults({"town_rights": "x = { potential = { always = no } location_modifier = { local_rgo_build_time = -0.1 } }"}) == []
    # a weight, not an effect
    assert _faults({"town_rights": "x = { ai_will_do = { modifier = { factor = 2 discipline > 1 } } }"}) == []


def test_what_events_hand_out_has_to_work() -> None:
    def option(effect: str, **change: str) -> list[str]:
        return _faults(change, {"in_game/events/e.txt": f"e.1 = {{ option = {{ {effect} }} }}"})

    assert option("add_country_modifier = { modifier = b years = 5 }", static_modifiers="b = { discipline = 0.1 }") == []
    assert option("add_country_modifier = { modifier = b years = 5 }", static_modifiers="b = { }") == [
        "hands out the modifier b, which is empty"]
    assert option("add_country_modifier = { modifier = b years = 5 }") == ["hands out the modifier b, which does not exist"]
    # a timer: some script asks for it
    assert option("add_country_modifier = { modifier = timer } trigger = { has_country_modifier = timer }") == []
    # the event of the Little Ice Age, until 2026-12-30: location lines on a country
    assert option("add_country_modifier = { modifier = b years = 10 }", static_modifiers="b = { local_unrest = 1 }") == [
        "local_unrest is a location modifier, script gives it to a country"]
    assert option("add_location_modifier = { modifier = b years = 10 }", static_modifiers="b = { local_unrest = 1 }") == []
    assert option("grant_town_rights = town_rights_type:guild") == []
    assert option("grant_town_rights = town_rights_type:guild", town_rights="=guild = { allow = { always = no } }") == [
        "grant_town_rights guild, which the mod switched off"]
    assert option("construct_building = { building_type = building_type:mill owner = root }") == [
        "construct_building mill, which does not exist"]


def test_raw_material_output_alone_is_no_effect(games) -> None:
    """It may stand beside live lines, never alone: every RGO keeps one worker. The advances that let a country's RGOs yield a
    good unlock the building that makes it."""
    merged, _vanilla = games
    assert NO_EFFECT_ALONE.fullmatch("local_raw_material_output") and NO_EFFECT_ALONE.fullmatch("can_extract_copper")
    block = parse_text("x = { local_raw_material_output = 0.33 }").entries[0].value
    assert isinstance(block, CList) and is_dead_block(block, {}, merged.categories)
    advances = {e.key: e.value for e in load_merged_directory(
        load_profile("constructor", LOAD_ORDER), "advances", scope="in_game").entries}
    methods_of = merged.objects("building_types")
    for key, advance in advances.items():
        goods = {item.key.removeprefix("can_extract_") for item in advance.entries if item.key.startswith("can_extract_")}
        if key in ("agriculture_advance", "mining_advance", "bronze_working", "fine_metals_mining"):
            made = {
                str(item.value) for name in map(str, advance.values("unlock_building"))
                for slot in methods_of[name].values("unique_production_methods") for method in slot.entries
                for item in method.value.entries if item.key == "produced"
            }
            assert goods <= made, f"{key}: no building it unlocks makes {goods - made}"
