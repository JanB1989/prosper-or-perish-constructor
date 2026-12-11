"""Free movement: where peasants and laborers may leave, and the serfdom brake on how fast (Jan, 2026-12-11)."""

import re
from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "mod" / "pp"
GATE = MOD / "in_game/common/auto_modifiers/pp_free_movement.txt"
VALUES = MOD / "in_game/common/societal_values/pp_societal_value_adjustments.txt"


def _block(text: str, head: str) -> str:
    start = text.index(head)
    depth = 0
    for i in range(text.index("{", start), len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[start:i + 1]
    raise AssertionError(head)


def _code(text: str) -> str:
    return "\n".join(line.split("#")[0] for line in text.splitlines())


def test_gate_sits_on_the_serfdom_side_and_allows_both_classes() -> None:
    text = _code(GATE.read_text(encoding="utf-8-sig"))
    gate = re.search(r"societal_value:serfdom_vs_free_subjects\s*>\s*(-?[\d.]+)", text)
    assert gate, "the gate reads the serfdom societal value"
    assert -50 < float(gate.group(1)) < 0, "moderate serfdom may still move; deep serfdom may not"
    for pop in ("peasants", "laborers"):
        assert text.count(f"global_{pop}_migration_allowed = yes") == 1


def test_serfdom_slows_leaving_and_never_turns_the_speed_negative() -> None:
    text = _code(VALUES.read_text(encoding="utf-8-sig"))
    value = _block(text, "serfdom_vs_free_subjects")
    left = _block(value, "left_modifier")
    right = _block(value, "right_modifier")
    brake = re.findall(r"global_migration_speed_modifier\s*=\s*(-?[\d.]+)", left)
    assert len(brake) == 1, "one brake line on the serfdom side"
    # above -1 so that flight from a starving province still works under full serfdom
    assert -1 < float(brake[0]) < 0
    assert "global_migration_speed_modifier" not in right, "free subjects give no bonus: the brake is the lever"
