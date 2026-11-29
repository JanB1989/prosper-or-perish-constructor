"""The realm keeps its seat: rebels who win a civil war rule from the capital the country had when the war began."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "mod" / "pp" / "in_game" / "common" / "on_action" / "pp_civil_war_seat.txt"


def _block(text: str, name: str) -> str:
    start = re.search(rf"^{re.escape(name)} = \{{", text, re.M)
    assert start, name
    depth = 0
    for index in range(start.end() - 1, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start.start() : index + 1]
    raise AssertionError(name)


def _code(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def test_rebels_are_marked_with_the_seat_when_the_civil_war_starts() -> None:
    text = _code(HOOK.read_text(encoding="utf-8-sig"))
    assert "pp_civil_war_seat_mark" in _block(text, "on_civil_war_start")
    mark = _block(text, "pp_civil_war_seat_mark")
    # root is the country risen against, scope:target the rebels: the rebels carry the capital of that day
    assert "capital = { save_scope_as = pp_civil_war_old_seat }" in mark
    assert re.search(r"scope:target = \{\s*set_variable = \{\s*name = pp_civil_war_seat\s*value = scope:pp_civil_war_old_seat", mark)


def test_the_winner_takes_the_seat_only_when_it_holds_it() -> None:
    text = _code(HOOK.read_text(encoding="utf-8-sig"))
    # the game does not call on_civil_war_annexed when rebels take a country over (in-game test 2026-11-29)
    assert "on_civil_war_annexed" not in text
    assert "pp_civil_war_seat_take" in _block(text, "on_civil_war_lost")
    take = _block(text, "pp_civil_war_seat_take")
    assert "scope:winner = { has_variable = pp_civil_war_seat }" in take
    assert re.search(
        r"limit = \{\s*scope:pp_civil_war_old_seat = \{ owner \?= scope:winner \}\s*\}\s*set_capital = scope:pp_civil_war_old_seat",
        take,
    )
    # the mark is spent with the war, whoever holds the seat
    assert take.count("remove_variable = pp_civil_war_seat") == 1
    assert take.index("set_capital") < take.index("remove_variable = pp_civil_war_seat")


def test_the_rule_is_the_same_for_players_and_the_ai() -> None:
    text = _code(HOOK.read_text(encoding="utf-8-sig"))
    assert "is_ai" not in text
    assert "pulse" not in text
