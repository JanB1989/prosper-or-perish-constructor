"""Upgrades are upgrades (2026-12-10, Jan): an upgrade makes more per worker than the building it replaces, and where
that leaves room it employs a few more people ("each higher tier of a previous tier should have a bit higher amount of
employment"; "throughput per person must increase for each upgrade, period").

- every upgrade of the same pop type makes at least PROGRESSION x the output value per worker of the building it
  replaces, at base prices, in every age from its unlock and inside every location gate of the old building (the
  measure of test_upgrade_not_worse.py, divided by the compiled employment_size);
- the worker steps sit in the blueprints as "tier step"; upgrades on the cut reference scale carry "tier step, cut at
  finalize" and the cut pass scales them in proportion (laborers 1.05 .. 1.3 -> 0.84 .. 1.04, burghers 0.35 / 0.4 ->
  0.292 / 0.333).
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.domain.availability import AGE_ORDER

import test_upgrade_not_worse as u

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINTS = ROOT / "blueprints/accepted/buildings"
PROGRESSION = 1.05


@pytest.fixture(scope="module")
def world() -> u.World:
    return u.load_world()


def test_an_upgrade_makes_more_per_worker(world: u.World) -> None:
    rows = []
    for tag, old in world.pairs():
        new_row, old_row = world.buildings[tag], world.buildings[old]
        if new_row["pop_type"] != old_row["pop_type"]:
            continue
        new_jobs, old_jobs = float(new_row["employment_size"]), float(old_row["employment_size"])
        for gate in (None, *world.building_gates(old)):
            for age in range(u.age_index(new_row), len(AGE_ORDER)):
                made_old = world.makes(old, age, gate) / old_jobs
                made_new = world.makes(tag, age, gate) / new_jobs
                if made_old > 0 and made_new < PROGRESSION * made_old - u.TOLERANCE:
                    rows.append(f"{old} -> {tag} in {AGE_ORDER[age]}: {made_old:.3f} -> {made_new:.3f} per 1,000 workers")
                    break
    assert not rows, "output value per worker does not rise by 5 %:\n" + "\n".join(rows)


def test_worker_steps_are_small_and_cut_in_proportion(world: u.World) -> None:
    marked = [p.stem for p in BLUEPRINTS.glob("*.yml") if "tier step" in p.read_text(encoding="utf-8")]
    assert len(marked) >= 30
    for key in marked:
        row = world.buildings[key]
        old = [o for o in row["obsolete_buildings"] or [] if o in world.buildings][0]
        size, old_size = float(row["employment_size"]), float(world.buildings[old]["employment_size"])
        assert old_size < size <= old_size * 1.17 + 1e-9, f"{key}: {size} against {old} {old_size}"
    sizes = {k: float(world.buildings[k]["employment_size"]) for k in ("iron_mine", "iron_mine_improved", "iron_mine_deep",
                                                                      "dyes_guild", "dyes_workshop", "dyesworks")}
    assert sizes == {"iron_mine": 0.8, "iron_mine_improved": 0.92, "iron_mine_deep": 0.96,
                     "dyes_guild": 0.25, "dyes_workshop": 0.292, "dyesworks": 0.333}
    text = (ROOT / "mod/pp/in_game/common/building_types/zz_pp_iron_mine_improved.txt").read_text(encoding="utf-8-sig")
    assert re.search(r"(?m)^employment_size = 0\.92   # \[building_scaling\.employment_cut\] reference 1\.15$", text)
