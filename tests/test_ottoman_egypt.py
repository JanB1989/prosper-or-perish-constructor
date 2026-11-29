"""Ottoman aim at Egypt (docs/country_finetunes.md): the AI Ottomans declare the war for Egypt themselves once the power
base stands, and every other planned target counts next to nothing while Egypt stands."""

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


def test_egypt_war_events_are_ai_only_and_chained():
    # The engine logs an error for a dynamic historical event without fire_only_once, so one event per war.
    # Forty of them: six ran out in 1642 in run 669f8e8e and Cairo stayed Mamluk. Wars come ten years apart at the
    # closest (a war and its truce), so forty last from the earliest power base (1447) to the end of the game.
    text = EVENTS.read_text(encoding="utf-8-sig")
    event_ids = re.findall(r"^(pp_ottoman\.\d+) = \{", text, re.M)
    war_events = [i for i in event_ids if "pp_ottoman_declare_egypt_war" in _code(_block(text, i))]
    assert war_events == [f"pp_ottoman.{i}" for i in range(3, 43)]
    for n, event_id in enumerate(war_events):
        event = _code(_block(text, event_id))
        assert "fire_only_once = yes" in event and "dynamic_historical_event" in event
        assert "is_ai = yes" in event, f"{event_id}: a player decides his own wars"
        assert "pp_ottoman_egypt_war_ready = yes" in event
        assert "pp_ottoman_declare_egypt_war = yes" in event
        if n:
            assert re.search(rf"var:pp_ottoman_egypt_wars \?= {n}\n", event)
    effect = _code(_block(EFFECTS.read_text(encoding="utf-8-sig"), "pp_ottoman_declare_egypt_war"))
    assert "declare_war_with_cb" in effect and "location:cairo.owner" in effect
    assert "change_variable = { name = pp_ottoman_egypt_wars add = 1 }" in effect
    assert "set_variable = { name = pp_ottoman_egypt_wars value = 1 }" in effect, "change_variable fails on an unset variable"
    assert "annul_all_treaties_with" in effect and "add_historical_rival" in effect


def test_egypt_war_ready_needs_no_truce_no_lost_war_and_a_larger_army():
    triggers = _code(TRIGGERS.read_text(encoding="utf-8-sig"))
    ready = _block(triggers, "pp_ottoman_egypt_war_ready")
    for line in ("pp_ottoman_egypt_stands = yes", "is_in_losing_war = no", "is_at_war_with = root",
                 "has_truce_with = root", "army_size >= pp_ottoman_egypt_army_needed"):
        assert line in ready, line
    stands = _block(triggers, "pp_ottoman_egypt_stands")
    assert "pp_ottoman_power_base = yes" in stands and "owns = location:cairo" in stands


def test_other_targets_count_little_while_egypt_stands():
    score = _code(_block(SCORE.read_text(encoding="utf-8-sig"), "pp_ottoman_egypt_first"))
    assert "pp_ottoman_egypt_stands = yes" in score
    assert re.search(r"add = -0\.9\d*", score)
