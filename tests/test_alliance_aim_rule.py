"""Alliance aim rule (2026-11-28, Jan; src/prosper_or_perish_constructor/alliance_aim_rule.py) stays wired in.

A dominant realm (three times the locations of the other side, a third of the aimed area or region) does not ally or
guarantee the weak holder of land it aims at, in either direction; a standing alliance or guarantee ends without turning
into the other relation. The aim list is generated from the area preference files, so a new or changed aim in vanilla or
the mod fails here until the file is rewritten.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor.alliance_aim_rule import OUTPUT, explicit_aims, game_root, trigger_text

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
COMMON = MOD / "in_game" / "common"
CAN_EXIST = COMMON / "scripted_triggers" / "pp_alliance_can_exist.txt"
RULE = COMMON / "scripted_triggers" / "pp_alliance_aim_rule_triggers.txt"
VALUES = COMMON / "script_values" / "pp_alliance_aim_rule_values.txt"
RELATIONS = COMMON / "scripted_relations" / "pp_alliance_aim_rule_relations.txt"
LOC = MOD / "main_menu" / "localization" / "english" / "pp_alliance_aim_rule_l_english.yml"
BARS = "pp_alliance_aim_rule_bars"


@cache
def _game() -> Path:
    return game_root()


def _py(value: object) -> object:
    """A parsed value without source locations, comparable with ==."""
    if isinstance(value, CList):
        return (tuple((e.key, e.op, _py(e.value)) for e in value.entries), tuple(_py(i) for i in value.items))
    return str(value)


def _blocks(path: Path) -> dict[str, CList]:
    return {re.sub(r"^(TRY_)?REPLACE:", "", e.key): e.value for e in parse_file(path).entries if isinstance(e.value, CList)}


def _bars_calls(value: object) -> list[tuple[str, str]]:
    """(first, second) of every pp_alliance_aim_rule_bars call inside a block."""
    calls = []
    if isinstance(value, CList):
        for e in value.entries:
            if e.key == BARS and isinstance(e.value, CList):
                calls.append((str(e.value.first("first")), str(e.value.first("second"))))
            calls += _bars_calls(e.value)
    return calls


def _negated_bars(value: object) -> list[tuple[str, str]]:
    calls = []
    if isinstance(value, CList):
        for e in value.entries:
            if e.key == "NOT":
                calls += _bars_calls(e.value)
            else:
                calls += _negated_bars(e.value)
    return calls


def _without_pp(value: CList, drop: set[str]) -> CList:
    """The block with the PP additions (entries whose subtree calls the rule, plus `drop` wrappers) taken out."""
    return CList([e for e in value.entries if not _bars_calls(e.value) and e.key not in drop and e.key != BARS], value.items)


def test_generated_aim_triggers_are_current() -> None:
    expected = trigger_text(explicit_aims(_game(), MOD))
    assert (MOD / OUTPUT).read_text(encoding="utf-8-sig") == expected, (
        "rewrite with `uv run python -m prosper_or_perish_constructor.alliance_aim_rule`"
    )


def test_aim_list_is_the_explicit_positive_conquest_preferences() -> None:
    aims = {aim.name: aim for aim in explicit_aims(_game(), MOD)}
    assert "generic_conquer_home_region" not in aims  # capital region only, lists no land: out by construction
    assert "pp_portugal_no_castile_conquest" not in aims  # negative
    for name in ("castile_conquer_spain", "russia_conquer_region", "pp_muscovy_gather_russian_lands", "bohemia_core_region"):
        assert name in aims
    assert all(aim.modifier > 0 and (aim.areas or aim.regions) for aim in aims.values())


def test_every_aimed_area_and_region_exists() -> None:
    definitions = MOD / "in_game" / "map_data" / "definitions.txt"
    if not definitions.exists():
        definitions = _game() / "in_game" / "map_data" / "definitions.txt"
    text = definitions.read_text(encoding="utf-8-sig")
    names = set(re.findall(r"^\s*(\w+)\s*=\s*\{", text, flags=re.MULTILINE))
    missing = {unit for aim in explicit_aims(_game(), MOD) for unit in (*aim.areas, *aim.regions) if unit not in names}
    assert not missing


def test_alliance_can_exist_is_vanilla_plus_the_rule() -> None:
    mod = _blocks(CAN_EXIST)["alliance_can_exist"]
    vanilla = _blocks(_game() / "in_game" / "common" / "scripted_triggers" / "country_triggers.txt")["alliance_can_exist"]
    added = [e for e in mod.entries if _bars_calls(e.value)]
    assert len(added) == 1 and added[0].key == "custom_tooltip"
    assert str(added[0].value.first("text")) == "pp_alliance_aim_rule_tt"
    assert _negated_bars(added[0].value) == [("$first$", "$second$")]
    assert _py(_without_pp(mod, set())) == _py(vanilla)


def test_alliance_offer_and_expiry_read_alliance_can_exist() -> None:
    alliance = _blocks(RELATIONS)["alliance"]
    calls = lambda block: [(str(e.value.first("first")), str(e.value.first("second")))  # noqa: E731
                           for e in block.entries if e.key == "alliance_can_exist"]
    assert calls(alliance.first("offer_enabled")) == [("scope:actor", "scope:recipient")]
    will_expire = alliance.first("will_expire_trigger")
    assert calls(will_expire.first("not")) == [("scope:first", "scope:second")]


def test_alliance_expiry_by_the_rule_makes_no_guarantee() -> None:
    alliance = _blocks(RELATIONS)["alliance"]
    expire = alliance.first("expire_effect")
    wrapper = [e for e in expire.entries if e.key == "if"]
    assert len(wrapper) == 1
    assert _negated_bars(wrapper[0].value.first("limit")) == [("scope:first", "scope:second")]
    # everything vanilla's expire_effect does sits inside that wrapper
    vanilla = _blocks(_game() / "in_game" / "common" / "scripted_relations" / "alliance.txt")["alliance"]
    inner = CList([e for e in wrapper[0].value.entries if e.key != "limit"], [])
    assert _py(inner) == _py(vanilla.first("expire_effect"))
    rest = CList([e for e in alliance.entries if e.key != "expire_effect"], alliance.items)
    vanilla_rest = CList([e for e in vanilla.entries if e.key != "expire_effect"], vanilla.items)
    assert _py(rest) == _py(vanilla_rest)


def test_guarantee_offer_request_expiry_and_upgrade_read_the_rule() -> None:
    guarantee = _blocks(RELATIONS)["guarantee"]
    for section in ("offer_enabled", "request_enabled"):
        tips = [e for e in guarantee.first(section).entries if e.key == "custom_tooltip"]
        assert len(tips) == 1 and str(tips[0].value.first("text")) == "pp_alliance_aim_rule_tt", section
        assert _negated_bars(tips[0].value) == [("scope:actor", "scope:recipient")], section
    will_expire = guarantee.first("will_expire_trigger").first("OR")
    assert [e for e in will_expire.entries if e.key == BARS] and _bars_calls(will_expire) == [("scope:first", "scope:second")]
    upgrade = guarantee.first("expire_effect").first("if").first("limit")
    assert _negated_bars(upgrade) == [("scope:first", "scope:second")]
    vanilla = _blocks(_game() / "in_game" / "common" / "scripted_relations" / "guarantee.txt")["guarantee"]
    for section in ("offer_enabled", "request_enabled"):
        assert _py(_without_pp(guarantee.first(section), set())) == _py(vanilla.first(section)), section
    assert _py(_without_pp(will_expire, set())) == _py(vanilla.first("will_expire_trigger").first("OR"))
    changed = {"offer_enabled", "request_enabled", "will_expire_trigger", "expire_effect"}
    assert _py(CList([e for e in guarantee.entries if e.key not in changed], guarantee.items)) == _py(
        CList([e for e in vanilla.entries if e.key not in changed], vanilla.items)
    )


def test_rule_checks_both_directions_size_first() -> None:
    rule = _blocks(RULE)
    pairs = [(str(e.value.first("holder")), str(e.value.first("target")))
             for e in rule[BARS].first("OR").entries if e.key == "pp_alliance_aim_holder_dominates"]
    assert pairs == [("$first$", "$second$"), ("$second$", "$first$")]
    dominates = rule["pp_alliance_aim_holder_dominates"].entries
    assert dominates[0].key == "$holder$" and dominates[1].key == "pp_alliance_aim_land_dominated"
    assert "pp_alliance_aim_side_locations_x3" in str(_py(dominates[0].value))
    value = _blocks(VALUES)["pp_alliance_aim_side_locations_x3"]
    assert str(value.first("multiply")) == "3"


def test_tooltip_has_english_text_without_numbers() -> None:
    text = LOC.read_text(encoding="utf-8-sig")
    line = re.search(r"^ pp_alliance_aim_rule_tt: \"(.+)\"$", text, flags=re.MULTILINE)
    assert line and not re.search(r"\d", line.group(1))
