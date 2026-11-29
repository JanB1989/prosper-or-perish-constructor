"""Ottoman aim at Egypt (docs/country_finetunes.md): once the power base stands the Ottomans get a casus belli on Cairo's
owner (no scripted war), and every other planned target counts next to nothing while Egypt stands."""

import re
from pathlib import Path

GAME = Path(__file__).resolve().parents[1] / "mod" / "pp" / "in_game"
EVENTS = GAME / "events" / "pp_ottoman_events.txt"
TRIGGERS = GAME / "common" / "scripted_triggers" / "pp_ottoman_triggers.txt"
SCORE = GAME / "common" / "ai_scripted_expansion_score" / "pp_ottoman_anatolia.txt"


def _block(text: str, name: str) -> str:
    start = re.search(rf"^{re.escape(name)} = \{{", text, re.M)
    assert start, f"{name} missing"
    depth = 0
    for i in range(start.end() - 1, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start.start() : i + 1]
    raise AssertionError(f"{name} not closed")


def _code(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


EFFECTS = GAME / "common" / "scripted_effects" / "pp_ottoman_effects.txt"


def test_egypt_claim_events_give_a_casus_belli_and_declare_nothing():
    # 2026-11-29 (Jan): a script must not declare a war, break treaties or make rivals. Until then these events did all
    # three, also against a player holding Cairo. The engine logs an error for a dynamic historical event without
    # fire_only_once, so one event per claim, forty of them.
    text = EVENTS.read_text(encoding="utf-8-sig")
    event_ids = re.findall(r"^(pp_ottoman\.\d+) = \{", text, re.M)
    claim_events = [i for i in event_ids if "pp_ottoman_claim_egypt" in _code(_block(text, i))]
    assert claim_events == [f"pp_ottoman.{i}" for i in range(3, 43)]
    for n, event_id in enumerate(claim_events):
        event = _code(_block(text, event_id))
        assert "fire_only_once = yes" in event and "dynamic_historical_event" in event
        assert "is_ai" not in event, f"{event_id}: the same rule for the AI and a player"
        assert "pp_ottoman_egypt_claim_ready = yes" in event
        if n:
            assert re.search(rf"var:pp_ottoman_egypt_claims \?= {n}\n", event)
    effects = _code(EFFECTS.read_text(encoding="utf-8-sig"))
    effect = _block(effects, "pp_ottoman_claim_egypt")
    assert "add_casus_belli" in effect and "casus_belli:cb_annex" in effect and "location:cairo.owner" in effect
    assert "change_variable = { name = pp_ottoman_egypt_claims add = 1 }" in effect
    assert "set_variable = { name = pp_ottoman_egypt_claims value = 1 }" in effect, "change_variable fails on an unset variable"
    for forbidden in ("declare_war", "annul_all_treaties_with", "annul_treaty", "add_rival", "add_historical_rival"):
        assert forbidden not in effects, f"{forbidden}: no script forces a war, a treaty or a rivalry"
        assert forbidden not in _code(text)


def test_no_script_of_the_mod_declares_a_war():
    # The mod's own files (pp_*): wars, broken treaties and rivalries are the countries' own decisions.
    for path in sorted(GAME.rglob("pp_*.txt")):
        code = _code(path.read_text(encoding="utf-8-sig", errors="ignore"))
        for forbidden in ("declare_war_with_cb", "declare_war =", "annul_all_treaties_with", "add_rival =", "add_historical_rival"):
            assert forbidden not in code, f"{path.name}: {forbidden}"


def test_a_new_claim_needs_egypt_standing_no_war_no_truce_and_no_claim_held():
    triggers = _code(TRIGGERS.read_text(encoding="utf-8-sig"))
    ready = _block(triggers, "pp_ottoman_egypt_claim_ready")
    for line in ("pp_ottoman_egypt_stands = yes", "is_at_war_with = root", "has_truce_with = root",
                 "has_casus_belli_of_type_on = { type = casus_belli:cb_annex target = scope:pp_ottoman_cairo_owner }"):
        assert line in ready, line
    stands = _block(triggers, "pp_ottoman_egypt_stands")
    assert "pp_ottoman_power_base = yes" in stands and "owns = location:cairo" in stands


def test_other_targets_count_little_while_egypt_stands():
    score = _code(_block(SCORE.read_text(encoding="utf-8-sig"), "pp_ottoman_egypt_first"))
    assert "pp_ottoman_egypt_stands = yes" in score
    assert re.search(r"add = -0\.9\d*", score)
