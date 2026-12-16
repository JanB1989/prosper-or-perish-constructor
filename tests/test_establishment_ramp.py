"""The engine's establishment system is on for the Tavern alone (2026-12-15, Jan's throughput Tavern).

With ``ESTABLISHMENT_SYSTEM_ENABLED = yes`` every building with a ramp target > 0 starts each new level at a fraction
of its throughput. The Tavern carries its own literal ``startup_ramp_target``; vanilla's named targets
(``guild_/workshop_/manufactory_/mills_/rural_startup_ramp_target``) are 0 in the mod's copy of ``default_values.txt``
(``vanilla_food_productivity.zero_ramp_targets``, finalize). With vanilla's targets left in, 4-11 % of all other
building levels sat ramping at about 30 % throughput in the Tavern observer runs and the economy ended 30-40 % smaller.
"""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor.vanilla_food_productivity import (
    NIL_SCRIPT_VALUES_PATH,
    RAMP_TARGET_COMMENT,
    RAMP_TARGET_SUFFIX,
    script_values,
)

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
DEFINES = MOD_ROOT / "loading_screen/common/defines/pp_defines_adjustments.txt"
BUILDING_TYPES = Path("in_game/common/building_types")
RAMPING_BUILDINGS = {"tavern", "grange"}   # the Grange since 2026-12-16 (its throughput controller)


@cache
def _vanilla_game() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


def _establishment_on() -> bool:
    text = DEFINES.read_text(encoding="utf-8-sig")
    return bool(re.search(r"(?m)^\s*ESTABLISHMENT_SYSTEM_ENABLED\s*=\s*yes\b", text))


@cache
def _values() -> dict[str, float]:
    return script_values(_vanilla_game(), MOD_ROOT)


def _ramp_target(value: object) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        return _values().get(value, float("nan"))
    return float("nan")


def _building_ramp_targets(root: Path):
    """(file, building, target value) for every startup_ramp_target in a building_types folder."""
    folder = root / BUILDING_TYPES
    for path in sorted(folder.glob("*.txt")):
        for entry in parse_file(path).entries:
            if not isinstance(entry.value, CList):
                continue
            building = entry.key.rpartition(":")[2]
            for field in entry.value.entries:
                if field.key == "startup_ramp_target":
                    yield path.name, building, field.value


def test_establishment_is_on_for_the_tavern_alone() -> None:
    """The guard below only matters while the defines switch establishment on; it is on since 2026-12-15."""
    assert _establishment_on(), "establishment is off: this guard can go (or keep it for the next switch-on)"


def test_every_named_ramp_target_is_zero_while_establishment_is_on() -> None:
    if not _establishment_on():
        return
    names = {name: value for name, value in _values().items() if name.endswith(RAMP_TARGET_SUFFIX)}
    assert len(names) >= 5, f"vanilla's ramp target names are gone or renamed: {sorted(names)}"
    assert {name: value for name, value in names.items() if value != 0.0} == {}, "rebuild (ppc build)"
    copy = (MOD_ROOT / NIL_SCRIPT_VALUES_PATH).read_text(encoding="utf-8-sig")
    lines = [line for line in copy.splitlines() if re.match(rf"\s*\w+{RAMP_TARGET_SUFFIX}\s*=", line)]
    assert lines and all(RAMP_TARGET_COMMENT in line for line in lines)


def test_no_building_but_the_tavern_and_the_grange_ramps() -> None:
    """No building of the mod or of vanilla other than the Tavern and the Grange has a ramp target above 0 (names that resolve to
    0 are fine); the Tavern keeps its own literal target."""
    if not _establishment_on():
        return
    ramping, unresolved = [], []
    tavern = []
    for root in (_vanilla_game(), MOD_ROOT):
        for file, building, value in _building_ramp_targets(root):
            target = _ramp_target(value)
            if building in RAMPING_BUILDINGS:
                if root == MOD_ROOT:
                    tavern.append((value, target))
                continue
            if target != target:
                unresolved.append(f"{file}: {building} = {value}")
            elif target > 0:
                ramping.append(f"{file}: {building} = {value} ({target:g})")
    assert unresolved == []
    assert ramping == []
    assert tavern and all(isinstance(value, (int, float)) and target > 0 for value, target in tavern), tavern
