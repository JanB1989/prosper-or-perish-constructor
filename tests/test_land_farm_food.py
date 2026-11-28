"""Every land farm that makes food makes more than its workers did as subsistence peasants (2026-11-28, Jan).

Subsistence peasants are the labour price: a thousand idle peasants make SUBSISTENCE_AGRICULTURE food a month on their
own land. A farm level takes its workers out of that (laborers too: they are promoted out of the peasants), so a land
farm level is worth building for food only while it makes more. Run 2ae8dd7a's sheep farms (1.09 food for 1.25
thousand peasants, 1.75 as subsistence) and hurdled sheepcotes (1.30) did not.

Rule: per level, its flat food (``modifier local_monthly_food``) + its Province Food (each slot's largest
``local_food`` output, at 12 stored months) - its workers (``employment_size``, thousands) x the subsistence define
>= MIN_NET_FOOD. Land farms: every building of the compiled mod that takes land (``raw_modifier
local_population_capacity`` < 0) and counts its own levels (``pp_levels_<farm>``), every tier, crop farms included; a
land farm without food (horses, elephants, plantations) is not a food maker and is left out.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
BUILDING_TYPES = MOD / "in_game" / "common" / "building_types"
DEFINES = MOD / "loading_screen" / "common" / "defines" / "pp_defines_adjustments.txt"
MIN_NET_FOOD = 0.2
_PREFIX = re.compile(r"^(?:REPLACE_OR_CREATE|INJECT_OR_CREATE|TRY_REPLACE|TRY_INJECT|REPLACE|INJECT):")


def subsistence() -> float:
    match = re.search(r"^\s*SUBSISTENCE_AGRICULTURE\s*=\s*([0-9.]+)", DEFINES.read_text(encoding="utf-8-sig"), re.M)
    assert match, f"SUBSISTENCE_AGRICULTURE not found in {DEFINES}"
    return float(match.group(1))


def _number(value: object) -> float | None:
    try:
        return float(str(value))
    except ValueError:
        return None


def _first(block: CList, key: str) -> object:
    return next((e.value for e in block.entries if str(e.key) == key), None)


def land_farms() -> dict[str, dict[str, float]]:
    """building -> workers, food per level, land, for every land farm of the compiled mod (last definition wins)."""
    found: dict[str, dict[str, float]] = {}
    for path in sorted(BUILDING_TYPES.glob("*.txt")):
        for entry in parse_file(path).entries:
            if not isinstance(entry.value, CList):
                continue
            key = _PREFIX.sub("", str(entry.key))
            block = entry.value
            raw = _first(block, "raw_modifier")
            if not isinstance(raw, CList):
                continue
            land = sum(_number(e.value) or 0.0 for e in raw.entries if str(e.key) == "local_population_capacity")
            counted = any(str(e.key).startswith("pp_levels_") for e in raw.entries)
            if land >= 0 or not counted:
                continue
            food = 0.0
            for modifier in (e.value for e in block.entries if str(e.key) == "modifier"):
                if isinstance(modifier, CList):
                    food += sum(_number(e.value) or 0.0 for e in modifier.entries if str(e.key) == "local_monthly_food")
            for slot in (e.value for e in block.entries if str(e.key) == "unique_production_methods"):
                if not isinstance(slot, CList):
                    continue
                outputs = [_number(_first(m.value, "output")) or 0.0 for m in slot.entries
                           if isinstance(m.value, CList) and str(_first(m.value, "produced")) == "local_food"]
                food += max(outputs, default=0.0)
            found[key] = {"workers": _number(_first(block, "employment_size")) or 0.0, "food": food, "land": -land}
    return found


FARMS = land_farms()


def test_the_rule_sees_the_land_farms() -> None:
    for key in ("wheat_farm", "wheat_model_farm", "cattle_model_farm", "sheep_farms", "hurdled_sheepcotes",
                "enclosed_sheep_walks", "fruit_orchard", "pomological_orchard"):
        assert key in FARMS and FARMS[key]["food"] > 0, key
    assert FARMS["wheat_farm"]["land"] == 5 and FARMS["wheat_model_farm"]["land"] == 2


@pytest.mark.parametrize("building", sorted(b for b, row in FARMS.items() if row["food"] > 0))
def test_a_land_farm_makes_more_food_than_its_workers_as_subsistence(building: str) -> None:
    row = FARMS[building]
    labour_price = row["workers"] * subsistence()
    net = row["food"] - labour_price
    assert net >= MIN_NET_FOOD - 1e-9, (
        f"{building}: {row['food']:.3f} food a level for {row['workers']:g} thousand workers, who made "
        f"{labour_price:.3f} as subsistence peasants: net {net:+.3f} < {MIN_NET_FOOD}")
