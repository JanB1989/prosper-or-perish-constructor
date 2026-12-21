"""Conditions a player reads never compare a bare script value.

The game writes a condition's text from its trigger's own localization. A script value on the left of a comparison has
none and shows as "location_named_script_value_greater_or_equal has no localization" (the University's Library
condition, 2026-12-21). Such a comparison belongs in a ``custom_tooltip`` with a text of its own."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "mod" / "pp" / "in_game" / "common"

# Blocks whose conditions the game lists for the player. Visibility blocks (potential, visible, limit, ...) are not.
SHOWN = {"allow", "enabled", "locked", "location_allow", "decision_allow"}
SHOWN_PATTERN = re.compile(r"^(can_\w+|\w+_enabled)$")
# Inside these the game shows another text, or nothing.
COVERED = {"custom_tooltip", "custom_description", "hidden_trigger", "limit"}
# Definitions, not conditions: their own blocks are read where a condition calls them. AI-only and hidden folders too.
SKIPPED_FOLDERS = {"scripted_triggers", "scripted_effects", "script_values", "on_action", "customizable_localization"}
OPERATORS = {"=", "?=", "==", "!=", "<", ">", "<=", ">="}
TOKEN = re.compile(r'"[^"]*"|[{}]|[<>!?=]=|[=<>]|[^\s{}=<>!?"]+')


def _tokens(text: str) -> list[str]:
    return TOKEN.findall(re.sub(r"#.*", "", text))


def _definitions(folder: Path) -> dict[str, list[str]]:
    """Top-level ``key = ...`` of every file in ``folder``, with the tokens of its body."""
    found: dict[str, list[str]] = {}
    for path in sorted(folder.glob("*.txt")):
        tokens, depth, key = _tokens(path.read_text(encoding="utf-8-sig")), 0, None
        for i, token in enumerate(tokens):
            if depth == 0 and i + 1 < len(tokens) and tokens[i + 1] == "=":
                key = token.split(":")[-1]
                found[key] = []
            if token == "}":
                depth -= 1
            if depth > 0 and key:
                found[key].append(token)
            if token == "{":
                depth += 1
    return found


def _bare(tokens: list[str], values: set[str], triggers: dict[str, list[str]], shown: bool,
          seen: frozenset[str] = frozenset()) -> list[str]:
    """Bare comparisons in the shown parts of ``tokens``, following the scripted triggers they call."""
    hits: list[str] = []
    stack: list[str] = []
    for i, token in enumerate(tokens):
        if token == "{":
            stack.append(tokens[i - 2] if i >= 2 and tokens[i - 1] in OPERATORS else "")
        elif token == "}":
            if stack:
                stack.pop()
        elif i + 1 < len(tokens) and tokens[i + 1] in OPERATORS:
            visible = shown or any(key in SHOWN or SHOWN_PATTERN.match(key) for key in stack)
            if not visible or COVERED & set(stack):
                continue
            name = token.strip('"')
            if name in values:
                hits.append(" ".join(tokens[i : i + 3]))
            elif name in triggers and name not in seen:
                hits += [f"{name}: {hit}" for hit in _bare(triggers[name], values, triggers, True, seen | {name})]
    return hits


def test_scan_finds_bare_values_and_accepts_covered_ones() -> None:
    values = {"my_value"}
    triggers = {"my_trigger": _tokens("my_value > 1")}
    assert _bare(_tokens("b = { allow = { OR = { my_value >= 4 } } }"), values, triggers, False) == ["my_value >= 4"]
    assert _bare(_tokens("b = { allow = { my_trigger = yes } }"), values, triggers, False) == ["my_trigger: my_value > 1"]
    assert not _bare(_tokens("b = { allow = { custom_tooltip = { text = t my_value >= 4 } } }"), values, triggers, False)
    assert not _bare(_tokens("b = { potential = { my_value >= 4 } }"), values, triggers, False)


def test_no_shown_condition_compares_a_bare_script_value() -> None:
    values = set(_definitions(COMMON / "script_values"))
    triggers = _definitions(COMMON / "scripted_triggers")
    assert "pp_library_levels" in values and triggers
    bad = [
        f"{path.relative_to(COMMON).as_posix()}: {hit}"
        for path in sorted(COMMON.rglob("*.txt"))
        if path.relative_to(COMMON).parts[0] not in SKIPPED_FOLDERS
        for hit in _bare(_tokens(path.read_text(encoding="utf-8-sig")), values, triggers, False)
    ]
    assert not bad, "wrap these in a custom_tooltip with its own text:\n" + "\n".join(bad)
