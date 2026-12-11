"""Literacy and disease resistance (2026-11-28, Jan).

The country's average literacy gives disease resistance (the average_literacy static modifier, strength = the average
0..1), and the bubonic plague's start resistance is cut by more than that gains at the start, so the Black Death comes
out slightly deadlier, not weaker. Run 2ae8dd7a: country average literacy 4.4 % world-wide in 1347 (Western Europe
4.5 %, East Asia 7.8 %, the best country 10.2 %), 19 % in 1837.
"""

from __future__ import annotations

import re
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
STATIC = MOD / "main_menu/common/static_modifiers/pp_country_modifiers.txt"
POPS = MOD / "in_game/common/pop_types/pp_pop_adjustments.txt"
SETUP = Path("main_menu/setup/1337/19_diseases.txt")
LINE = 0.5           # at full average literacy (0.25 until 2026-12-09)
BOUND = 0.5          # never more than this at full literacy (a Public Health advance gives 0.17 / 0.20)
BD_MORTALITY = 0.50  # mean of the Black Death's roll (constructor.toml), vanilla 0.45
START_LITERACY = {"europe": 0.06, "asia": 0.10}   # above every 1347 region average (4.5 % / 7.8 %) in run 2ae8dd7a


def _average_literacy() -> dict[str, float]:
    text = re.sub(r"#[^\n]*", "", STATIC.read_text(encoding="utf-8-sig"))
    block = re.search(r"(?s)TRY_REPLACE:average_literacy = \{(.*?)\n\}", text).group(1)
    return {k: float(v) for k, v in re.findall(r"(\w+) = (-?[\d.]+)\b", block)}


def test_average_literacy_gives_a_small_country_wide_resistance() -> None:
    lines = _average_literacy()
    assert lines["global_disease_resistance"] == LINE <= BOUND
    assert lines["research_speed_modifier"] == 2.0                       # the research line stays (2.0 since 2026-12-11)
    assert not [k for k in lines if k.startswith("local_") and "disease" in k]


def test_no_pop_type_carries_disease_resistance() -> None:
    """Jan: one line on the country's average, no per-class lines."""
    assert "disease_resistance" not in re.sub(r"#[^\n]*", "", POPS.read_text(encoding="utf-8-sig"))


def _setup_values(text: str) -> list[tuple[str, float]]:
    return [(t, float(r)) for t, r in re.findall(r"type = (\w+)\s+resistance = ([\d.]+)", re.sub(r"#[^\n]*", "", text))]


def test_bubonic_start_resistance_is_cut_by_more_than_literacy_gives_at_the_start() -> None:
    vanilla = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game" / SETUP
    vtext = vanilla.read_text(encoding="utf-8-sig")
    mtext = (MOD / SETUP).read_text(encoding="utf-8-sig")
    v, m = _setup_values(vtext), _setup_values(mtext)
    assert [t for t, _ in v] == [t for t, _ in m]
    changed = [(a, b) for a, b in zip(v, m) if a != b]
    # only the bubonic plague moves; vanilla 0.1 (Europe) and 0.4 (Asia, Africa); fails when vanilla's file changes
    assert changed == [(("bubonic_plague", 0.1), ("bubonic_plague", 0.08)),
                       (("bubonic_plague", 0.4), ("bubonic_plague", 0.37))]
    (_, (_, europe)), (_, (_, asia)) = changed
    # the Black Death never weaker than vanilla's: mortality x susceptible share at the start (2026-12-09: the higher
    # Black Death mortality carries the doubled literacy line)
    assert BD_MORTALITY * (1 - europe - LINE * START_LITERACY["europe"]) > 0.45 * (1 - 0.1)
    assert BD_MORTALITY * (1 - asia - LINE * START_LITERACY["asia"]) > 0.45 * (1 - 0.4)
    assert asia + LINE * START_LITERACY["asia"] < 0.5      # below the plague's stagnation / R0 threshold, as before
    # everything else is vanilla's text, line for line
    strip = lambda t: [ln.split("#")[0].rstrip() for ln in t.splitlines()]  # noqa: E731
    mod_lines = [ln for ln in strip(mtext) if ln.strip()]
    van_lines = [ln for ln in strip(vtext) if ln.strip()]
    diff = [(a, b) for a, b in zip(van_lines, mod_lines) if a != b]
    assert len(mod_lines) == len(van_lines) and [b.strip() for _, b in diff] == ["resistance = 0.08", "resistance = 0.37"]
