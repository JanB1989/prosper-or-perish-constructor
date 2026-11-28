"""Alliance offer rule (2026-11-28, Jan): the AI does not offer an alliance to a far weaker country whose land it wants,
unless it wants to make that country its subject peacefully.

The line sits only in the alliance's ``should_ai_offer_trigger`` (evaluated when the AI considers an offer, about 13
times a day in a 1617 profile). A scripted bar in ``alliance_can_exist`` / ``will_expire_trigger`` was tried and dropped:
the engine evaluates those daily for every alliance (about 8 % of script time).
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
RULE = MOD / "in_game" / "common" / "scripted_relations" / "pp_alliance_offer_rule.txt"


@cache
def _game() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


def _py(value: object) -> object:
    if isinstance(value, CList):
        return (tuple((e.key, e.op, _py(e.value)) for e in value.entries), tuple(_py(i) for i in value.items))
    return str(value)


def _alliance(path: Path, key: str) -> CList:
    return next(e.value for e in parse_file(path).entries if e.key == key)


def test_only_the_offer_condition_differs_from_vanilla() -> None:
    mod = _alliance(RULE, "REPLACE:alliance")
    vanilla = _alliance(_game() / "in_game" / "common" / "scripted_relations" / "alliance.txt", "alliance")
    rest = lambda block: CList([e for e in block.entries if e.key != "should_ai_offer_trigger"], block.items)  # noqa: E731
    assert _py(rest(mod)) == _py(rest(vanilla))
    mod_offer, vanilla_offer = mod.first("should_ai_offer_trigger"), vanilla.first("should_ai_offer_trigger")
    assert _py(CList(mod_offer.entries[: len(vanilla_offer.entries)], [])) == _py(vanilla_offer)
    assert len(mod_offer.entries) == len(vanilla_offer.entries) + 1


def test_the_rule_wants_the_land_of_a_far_weaker_country_and_spares_peaceful_subjugation() -> None:
    added = _alliance(RULE, "REPLACE:alliance").first("should_ai_offer_trigger").entries[-1]
    assert added.key == "NOT"
    text = str(_py(added.value))
    assert "scope:first.conquer_desire(scope:second)" in text
    strength = added.value.first("scope:second").first("relative_strength")
    assert str(strength.first("target")) == "scope:first"
    assert [(e.key, e.op, str(e.value)) for e in strength.entries if e.key == "value"] == [("value", "<", "0.33")]
    exception = added.value.first("scope:first").first("NOT")
    assert str(exception.first("wants_to_subjugate")) == "scope:second"


def test_nothing_scheduled_reads_the_rule() -> None:
    mod = _alliance(RULE, "REPLACE:alliance")
    for section in ("will_expire_trigger", "offer_enabled", "cancel_enabled"):
        assert "conquer_desire" not in str(_py(mod.first(section))), section
    assert not (MOD / "in_game" / "common" / "scripted_triggers" / "pp_alliance_can_exist.txt").exists()
