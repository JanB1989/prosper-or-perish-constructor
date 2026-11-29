"""Literacy conditions (2026-11-28, Jan; AGENTS.md "Literacy Conditions and Sources 2026-11-28").

Vanilla conditions compared the country's average literacy with numbers the mod's literacy never reaches (the Royal
Society, the revolution, Aspiration for Liberty, Sola Scriptura, the scholars' zeal, the peasants' Local Schools, the
imperial examination candidates). Each copy now reads one pop type in the capital (or the capital's learned classes);
the timing in the runs is ``tools/literacy_condition_timing.py``. These tests check that every copy reads what it
should, that no old comparison is left, that each trigger the copies call exists, and the Reformation movements.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
TRIGGERS = MOD / "in_game/common/scripted_triggers/pp_literacy_condition_triggers.txt"
VALUES = MOD / "in_game/common/script_values/pp_literacy_condition_values.txt"

# copy -> (texts it must hold, vanilla comparisons it must not hold)
COPIES = {
    "in_game/common/decisions/flavor_decisions_eng.txt": (
        ["pp_royal_society_literacy_trigger = yes"], ["average_location_literacy > 50"]),
    "in_game/events/religion/church_aspects.txt": (
        ["pp_literate_reformed_realm_trigger = yes", "pp_literate_reformed_realm_trigger = no"],
        ["average_country_literacy > 30", "average_country_literacy < 30"]),
    "in_game/events/imperial_examination_events.txt": (
        ["value = root.capital.pp_learned_literacy"] * 18, ["root.average_country_literacy"]),
    "in_game/common/building_types/estate_buildings.txt": (
        ["pp_local_schools_literacy_trigger = yes"], ["average_country_literacy > 20"]),
    "in_game/common/religious_order_zeal_modifiers/00_catholic.txt": (
        ["capital ?= { pp_learned_literacy > 0 }", "value = capital.pp_learned_literacy"], ["= average_country_literacy"]),
    "in_game/common/disasters/revolution_disaster.txt": (
        ["pp_revolution_literacy_trigger = yes"], ["average_country_literacy > 55"]),
    "in_game/common/disasters/aspiration_for_liberty.txt": (
        ["pp_aspiration_literacy_trigger = yes"], ["average_country_literacy > 50"]),
}


def _code(path: Path) -> str:
    """The file without comments."""
    return "\n".join(line.split("#", 1)[0] for line in path.read_text(encoding="utf-8-sig").splitlines())


def _triggers() -> dict[str, str]:
    text = TRIGGERS.read_text(encoding="utf-8-sig")
    return {name: body for name, body in re.findall(r"^(pp_\w+_trigger) = \{(.*?)^\}", text, re.S | re.M)}


def test_every_copy_reads_the_new_condition_and_not_the_old() -> None:
    for rel, (wanted, gone) in COPIES.items():
        code = _code(MOD / rel)
        for text in set(wanted):
            assert code.count(text) == wanted.count(text), (rel, text, code.count(text))
        for text in gone:
            assert text not in code, (rel, text)


def test_the_copies_come_from_one_writer_each() -> None:
    """Compat copies (worldbuilder), the navigation patch of 00_catholic.txt and the disaster pass: each file has one
    writer, and its literacy replacements are in that writer's config."""
    raw = tomllib.loads((ROOT / "constructor.toml").read_text(encoding="utf-8"))
    compat = {e["file"] for e in raw["worldbuilder"]["compat"]["replacements"]}
    nav = {e["file"] for e in raw["worldbuilder"]["navigation_scripts"]["patches"]}
    from prosper_or_perish_constructor import disaster_growing_pain as dgp
    disasters = {f"in_game/common/disasters/{k}.txt" for k in dgp.CONDITIONS}
    for rel in COPIES:
        writers = [rel in compat, rel in nav, rel in disasters]
        assert sum(writers) == 1, (rel, writers)


def test_triggers_read_one_pop_type_in_the_capital() -> None:
    """Jan: "check for the literacy of a specific pop type". The thresholds, chosen on runs 2ae8dd7a and bd7d9616 for
    historic timing; a change here means a new timing run (tools/literacy_condition_timing.py) and the AGENTS table."""
    t = _triggers()
    pairs = {name: re.findall(r"pop_type = pop_type:(\w+)\s+pop_literacy >= ([0-9.]+)", body) for name, body in t.items()}
    assert pairs["pp_royal_society_literacy_trigger"] == [("burghers", "55")]
    assert pairs["pp_literate_reformed_realm_trigger"] == [("burghers", "40")]
    assert pairs["pp_revolution_literacy_trigger"] == [("burghers", "80"), ("laborers", "35")]
    assert pairs["pp_aspiration_literacy_trigger"] == [("burghers", "85"), ("laborers", "40")]
    assert re.sub(r"\s+", " ", t["pp_local_schools_literacy_trigger"]).strip() == "average_country_literacy > 8"
    for name in ("pp_literate_reformed_realm_trigger", "pp_revolution_literacy_trigger", "pp_aspiration_literacy_trigger"):
        assert t[name].strip().startswith("capital ?= {"), name   # country scope: through the capital
    # revolution first, the national aspiration one step later
    rev = dict(pairs["pp_revolution_literacy_trigger"])
    asp = dict(pairs["pp_aspiration_literacy_trigger"])
    assert all(float(asp[k]) > float(rev[k]) for k in rev)


def test_every_called_literacy_trigger_and_value_exists() -> None:
    defined = set(_triggers())
    values = set(re.findall(r"^(pp_\w+) = \{", VALUES.read_text(encoding="utf-8-sig"), re.M))
    assert values == {"pp_learned_literacy"}
    spread = (MOD / "in_game/common/script_values/pp_institution_spread.txt").read_text(encoding="utf-8-sig")
    for name in ("pp_upper_class_literate", "pp_upper_class_share", "pp_institution_reading"):
        assert re.search(rf"^{name} = \{{", spread, re.M), name
    used: set[str] = set()
    for rel in COPIES:
        used |= set(re.findall(r"\b(pp_\w+_trigger) = (?:yes|no)\b", _code(MOD / rel)))
    assert used == defined, (used ^ defined)


def test_learned_literacy_reads_the_estates() -> None:
    body = _code(VALUES)
    assert "pp_upper_class_literate" in body and "divide = pp_upper_class_share" in body and "multiply = 100" in body
    assert "limit = { pp_upper_class_share > 0 }" in body   # no division by zero where no estate lives


def test_reformation_movements_count_literacy_through_r0() -> None:
    """2026-11-28: the engine's per-pop literacy multiplier is off (commoners read little since the rework); R0 reads
    the place's reading instead (0.75 .. 1.25), and every phase spreads faster than vanilla."""
    # boom, Trent and fallthrough +65 %, after Trent +40 % (2026-11-28, Jan: a little stronger again)
    phases = {"lutheranism_movement.txt": [("0.0495", "0.030", 1.65), ("0.0198", "0.012", 1.65), ("0.0056", "0.004", 1.4),
                                           ("0.0028", "0.002", 1.4)],
              "calvinism_movement.txt": [("0.0363", "0.022", 1.65), ("0.0165", "0.010", 1.65), ("0.0042", "0.003", 1.4),
                                         ("0.0021", "0.0015", 1.4)]}
    for name, rows in phases.items():
        code = _code(MOD / "in_game/common/movements" / name)
        assert "literacy = neutral" in code and "literacy = positive" not in code, name
        assert re.search(r"multiply = \{\s*value = pp_institution_reading\s*multiply = 0\.005\s*add = 0\.75\s*\}", code), name
        for value, vanilla, factor in rows:
            assert f"value = {{ 0.0 {value} }}" in code, (name, value)
            assert abs(float(value) / float(vanilla) - factor) < 1e-9, (name, value)
