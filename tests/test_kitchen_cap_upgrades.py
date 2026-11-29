"""An upgrade never moves the kitchen cap (2026-11-28, Jan: "if you upgrade a building, you can build the same amount of
kitchens. That shouldn't change, because it's weird when you're over the cap suddenly").

The Cookshop / Public Kitchen cap counts the province's farm and staple food levels and Victualling Yard levels through
level counters (food_level_counts.VALUES: the script values the cap reads and the counters behind each). Every building
type carrying one of those counters is found here, and for every upgrade pair (``obsolete``) touching one of them the
predecessor and the successor must carry exactly the same counters, per level, in the same block (staffing and input
fulfilment then treat both alike): an upgrade converts one level into one level, so the cap does not move. A building in
such a chain without the counter fails too. The weighted 1 / 0.8 / 0.6 / 0.4 crop tiers of cb5b8481 fail this test.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor import food_level_counts as flc
from prosper_or_perish_constructor import line_level_counts

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
CAP_VALUES = MOD / "in_game" / "common" / "script_values" / "pp_food_building_values.txt"
COUNTS = MOD / flc.OUTPUT
COUNTERS = {name for group in flc.VALUES.values() for name in group}
# the same kind of cap elsewhere: the specialization town rights count a line's levels (line_level_counts.py)
LINE = line_level_counts.COUNTER
BLOCKS = ("modifier", "raw_modifier", "capital_modifier", "market_center_modifier")
_REPLACE = ("REPLACE_OR_CREATE:", "TRY_REPLACE:", "REPLACE:")
_INJECT = ("INJECT_OR_CREATE:", "TRY_INJECT:", "INJECT:")


def _bare(key: str) -> tuple[str, str]:
    for prefix in _REPLACE:
        if key.startswith(prefix):
            return "replace", key[len(prefix):]
    for prefix in _INJECT:
        if key.startswith(prefix):
            return "inject", key[len(prefix):]
    return "define", key


def _read(paths: list[Path], types: dict[str, dict]) -> None:
    for path in paths:
        for entry in parse_file(path).entries:
            if not isinstance(entry.value, CList):
                continue
            kind, key = _bare(str(entry.key))
            if kind != "inject" or key not in types:
                types[key] = {"counters": {}, "obsolete": None}
            info = types[key]
            for block_name in BLOCKS:
                for block in entry.value.values(block_name):
                    if isinstance(block, CList):
                        for item in block.entries:
                            if str(item.key) in COUNTERS or LINE.match(str(item.key)):
                                slot = (block_name, str(item.key))
                                info["counters"][slot] = info["counters"].get(slot, 0.0) + float(str(item.value))
            obsolete = entry.value.first("obsolete")
            if isinstance(obsolete, str):
                info["obsolete"] = obsolete


@pytest.fixture(scope="module")
def building_types() -> dict[str, dict]:
    vanilla = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game" / "in_game" / "common"
    types: dict[str, dict] = {}
    _read(sorted((vanilla / "building_types").glob("*.txt")), types)
    _read(sorted((MOD / "in_game/common/building_types").glob("*.txt")), types)
    return types


def test_the_cap_reads_exactly_the_counted_script_values():
    """The cap's inputs are the script values food_level_counts writes; nothing else in the cap counts buildings."""
    text = CAP_VALUES.read_text(encoding="utf-8-sig")
    for name in flc.VALUES:
        assert name in text, name
    counts = COUNTS.read_text(encoding="utf-8-sig")
    for name in flc.VALUES:
        assert f"{name} = {{" in counts


def test_an_upgrade_counts_the_same_toward_the_kitchen_cap(building_types):
    """Kitchen cap counters and, of the same kind, the manufacturing line counters of the specialization rights."""
    counted = {key for key, info in building_types.items() if info["counters"]}
    assert len(counted) > 40          # crop farms of every tier, orchards, fisheries, flocks, Yards, line buildings
    pairs = [(info["obsolete"], key) for key, info in building_types.items()
             if info["obsolete"] in building_types and (key in counted or info["obsolete"] in counted)]
    assert len(pairs) > 20
    problems = []
    for old, new in pairs:
        a, b = building_types[old]["counters"], building_types[new]["counters"]
        if a != b:
            problems.append(f"{old} {a} -> {new} {b}")
    assert not problems, "\n".join(problems)


def test_every_counter_is_one_per_level_in_raw_modifier(building_types):
    """Whole levels (the cap divides levels; a fraction per level is what made an upgrade move it) in raw_modifier,
    so staffing does not move the cap (food_level_counts sums whole levels anyway)."""
    for key, info in building_types.items():
        for (block, name), value in info["counters"].items():
            assert block == "raw_modifier" and value == 1, (key, block, name, value)


def test_the_weighted_tiers_would_fail(building_types):
    """The rule catches the state it is written against (crop tiers 1 / 0.8 / 0.6 / 0.4 a level)."""
    import copy

    types = copy.deepcopy(building_types)
    for key, weight in (("wheat_farmstead", 0.8), ("wheat_rotations", 0.6), ("wheat_model_farm", 0.4)):
        types[key]["counters"] = {("raw_modifier", "local_pp_farm_levels"): weight}
    bad = [(info["obsolete"], key) for key, info in types.items() if info["obsolete"] in types
           and types[info["obsolete"]]["counters"] != info["counters"]
           and (info["counters"] or types[info["obsolete"]]["counters"])]
    assert ("wheat_farm", "wheat_farmstead") in bad
