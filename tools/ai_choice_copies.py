"""The AI's own judgement (``ai_will_do``) in whole copies of vanilla blocks: ``python tools/ai_choice_copies.py [check]``.

Where vanilla gives an action, a law or a cabinet seat a flat weight or none, the AI repeats what costs it or never takes
what pays (2026-12-24, AGENTS.md "AI Judgement"). The game cannot inject a second ``ai_will_do`` into a block that has one,
so these blocks are copied whole from the vanilla mirror with that one entry changed. Run the tool again after a game
update; tests/test_ai_choices.py fails when a copy is stale."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VANILLA = Path.home() / ".cache/eu5-vanilla/game/in_game/common"
MOD = ROOT / "mod/pp/in_game/common"
FLAT = re.compile(r"\n\tai_will_do = \{\s*add = 20\s*\}")
NEVER = "\n\tai_will_do = {\n\t\tvalue = 0\n\t}"


def when(limit: str, points: int = 20) -> str:
    return f"\n\tai_will_do = {{\n\t\tvalue = 0\n\t\tif = {{\n\t\t\tlimit = {{ {limit} }}\n\t\t\tadd = {points}\n\t\t}}\n\t}}"


def block(path: str, key: str) -> str:
    text = (VANILLA / path).read_text(encoding="utf-8-sig")
    found = re.search(rf"(?ms)^{key} = \{{.*?^\}}", text)
    if not found:
        raise ValueError(f"{key} is not in vanilla's {path}")
    return found[0]


def once(text: str, old: str, new: str, key: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"{key}: vanilla changed, {old.strip()[:60]!r} occurs {text.count(old)} times")
    return text.replace(old, new)


REVOLUTION = {
    "institute_governmental_purges": NEVER,
    "demote_local_aristocracy": NEVER,
    "elevate_local_aristocracy": NEVER,
    "suppress_foreign_revolutionaries": when("exists = scope:target scope:actor = { is_neighbor_of = scope:target }"),
    "reestablish_the_parliament": when("scope:actor = { estate_satisfaction:burghers_estate < 0.35 estate_satisfaction:peasants_estate < 0.35 }"),
}


def revolution() -> str:
    out = [
        "# The Revolution's actions: vanilla's blocks (generic_actions/the_revolution.txt), only ai_will_do changed\n"
        "# (tools/ai_choice_copies.py). Vanilla gives each a flat 20, so every AI country paid them again and again as soon as\n"
        "# they were open: government power and stability for purges and for raising and lowering the same nobles, and its court\n"
        "# bill rose with it (a tenth of the world's crown income in the games that had the situation). Players keep every action.\n"
    ]
    for key, will in REVOLUTION.items():
        text, count = FLAT.subn(lambda _m: will, block("generic_actions/the_revolution.txt", key))
        if count != 1:
            raise ValueError(f"{key}: vanilla's flat ai_will_do is gone")
        out.append(f"TRY_REPLACE:{text}\n")
    return "\n".join(out)


def control_seat() -> str:
    text = block("cabinet_actions/increase_control.txt", "increase_control_province")
    if "ai_will_do" in text:
        raise ValueError("increase_control_province: vanilla has its own ai_will_do now")
    return (
        "# Raise control in a province: vanilla's block (cabinet_actions/increase_control.txt) with a weight for the AI\n"
        "# (tools/ai_choice_copies.py). Culture seats carry 2 to 6 and integration 8, this one nothing, so most large countries\n"
        "# left it empty; it raises a province from control 0.50 to 0.64 in ten years. 5 lies above culture, below integration.\n"
        f"TRY_REPLACE:{text[:-1].rstrip()}\n\n\tai_will_do = {{\n\t\tadd = 5\n\t}}\n}}\n")


def mint() -> str:
    text = block("laws/01_common.txt", "economical_policies_law")
    text = once(text, "monthly_inflation = -0.0005\n\t\t}\n\t\testate_preferences = {\n\t\t\tburghers_estate\n\t\t}\n\t\tyears = 2\n",
                "monthly_inflation = -0.0005\n\t\t}\n\t\testate_preferences = {\n\t\t\tburghers_estate\n\t\t}\n\t\tyears = 2\n"
                "\t\tai_will_do = {\n\t\t\tadd = 100 # PP\n\t\t}\n", "embrace_the_economic_theory_policy")
    return (
        "# The law on economic policy: vanilla's block (laws/01_common.txt) with a weight for the AI on one policy\n"
        "# (tools/ai_choice_copies.py; a policy inside a law cannot be injected into). The AI sets its mint to the highest rate\n"
        "# without inflation; this policy allows a higher one, which its own scoring of laws does not see. Countries that took\n"
        "# it had 5 % more income per head after ten years than those that stayed.\n"
        f"TRY_REPLACE:{text}\n")


FILES = {
    "laws/pp_economical_policies_law.txt": mint,
    "generic_actions/pp_the_revolution_adjustments.txt": revolution,
    "cabinet_actions/pp_control_seat_adjustments.txt": control_seat,
}


def main(argv: list[str]) -> int:
    stale = 0
    for name, make in FILES.items():
        path, text = MOD / name, "﻿" + make()
        if path.is_file() and path.read_text(encoding="utf-8") == text:
            continue
        stale += 1
        if "check" in argv:
            print(f"stale: {name}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"written: {name}")
    return 1 if stale and "check" in argv else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
