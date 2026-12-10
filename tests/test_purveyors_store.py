"""Purveyor's Store (2026-11-30, Jan): the Victualling Yard's early tier. Fewer victuals enter the system early: the
Store has half the Yard's victuals per level for 0.6 x its staples, three quarters of its levels on the same sites, and
the Yard needs the second-age advance Victualling Yards in the Banking tree. AGENTS.md "Purveyor's Store"."""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path

import pytest

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from prosper_or_perish_constructor import yaml_io
from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINTS = ROOT / "blueprints/accepted/buildings"
MOD = ROOT / "mod/pp"
CAPS = MOD / "in_game/common/script_values/pp_victuals_logistics.txt"
SHIPMENTS = ("grain", "rice", "millet", "maize", "legumes", "fish", "salt_beef")


def _body(key: str) -> str:
    return yaml_io.safe_load((BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8-sig"))["building"]["body"]


def _method(body: str, name: str) -> dict[str, float]:
    match = re.search(rf"{name} = \{{(.*?)\}}", body, re.S)
    assert match is not None, name
    return {k: float(v) for k, v in re.findall(r"(\w+) = ([0-9.]+)", match.group(1))}


def test_store_makes_six_tenths_of_the_yards_victuals_at_the_yards_staples_per_victual() -> None:
    # half the victuals from 0.6 x the staples until 2026-12-02 (Jan: a little more throughput)
    store, yard = _body("purveyors_store"), _body("victualling_yard")
    for shipment in SHIPMENTS:
        s = _method(store, f"pp_purveyors_store_{shipment}_shipment")
        y = _method(yard, f"pp_victualling_yard_{shipment}_shipment")
        # Store x0.86 throughput on 2026-12-10 (Jan: the Yard makes more per worker than the Store it replaces)
        assert s.pop("output") == pytest.approx(0.387) and y.pop("output") == pytest.approx(0.825), shipment   # Yard +10 % 2026-12-09
        assert set(s) == set(y), shipment
        for good, amount in y.items():
            assert s[good] == pytest.approx(round(round(amount * 0.72, 3) * 0.86, 3)), (shipment, good)


def test_both_tiers_count_for_the_cookshop_cap_and_share_the_sites() -> None:
    for key in ("purveyors_store", "victualling_yard"):
        raw = _body(key)
        block = raw[raw.index("raw_modifier = {"):]
        assert "local_pp_victualling_yard_levels = 1" in block[:block.index("}")], key
    counts = (MOD / "in_game/common/script_values/pp_food_building_level_counts.txt").read_text(encoding="utf-8-sig")
    for key in ("purveyors_store", "victualling_yard"):
        assert f"location_building_level(building_type:{key})" in counts, key
    potential = [re.search(r"location_potential = \{.*?\n\}", _body(k), re.S).group(0) for k in ("purveyors_store", "victualling_yard")]
    assert re.sub(r"#.*", "", potential[0]).split() == re.sub(r"#.*", "", potential[1]).split()


def test_yard_is_the_banking_tree_upgrade_and_the_store_needs_no_advance() -> None:
    yard = yaml_io.safe_load((BLUEPRINTS / "victualling_yard.yml").read_text(encoding="utf-8-sig"))
    store = yaml_io.safe_load((BLUEPRINTS / "purveyors_store.yml").read_text(encoding="utf-8-sig"))
    assert re.search(r"(?m)^\s*obsolete = purveyors_store\s*$", yard["building"]["body"])
    assert yard["upgrade_chain"]["unlock_advance"] == "pp_victualling_yard"
    advance = next(a["body"] for a in yard["advancements"] if a["key"] == "pp_victualling_yard")
    assert "age = age_2_renaissance" in advance and "requires = banking_advance" in advance
    assert re.search(r"(?m)^\s*unlock_building = victualling_yard\s*$", advance)
    assert re.search(r"ai_weight = \{ add = \d+ \}", advance)
    assert (MOD / "main_menu/gfx/interface/advance/pp_victualling_yard.dds").is_file()
    # the Store is open from the start: no advance unlocks it, and it obsoletes nothing
    assert store["upgrade_chain"]["unlock_advance"] is None
    assert "obsolete" not in store["building"]["body"]
    advances = "\n".join(p.read_text(encoding="utf-8-sig") for p in (MOD / "in_game/common/advances").glob("*.txt"))
    assert not re.search(r"unlock_building\s*=\s*purveyors_store\b", advances)
    # the rice and maize shipments come with the same advances for both tiers
    for good in ("rice", "maize"):
        for key in ("pp_victualling_yard", "pp_purveyors_store"):
            assert len(re.findall(rf"unlock_production_method = {key}_{good}_shipment\b", advances)) >= 2, (key, good)


def test_yard_upgrade_weight_where_the_store_stands() -> None:
    body = _body("victualling_yard")
    weight = body[body.index("ai_construct_weight = {"):]
    weight = weight[:weight.index("\n}")]
    assert "has_building = building_type:purveyors_store" in weight
    assert "divide = { value = scope:owner.monthly_income_total add = 10 }" in weight


def _rules_with_yard_cap(value: float) -> Rules:
    r = Rules.__new__(Rules)
    r.triggers, r.buildings, r.unsupported = {}, {}, Counter()
    r.values = {e.key: e.value for e in parse_text(CAPS.read_text(encoding="utf-8-sig")).entries if isinstance(e.value, CList)}
    r.values["victualling_yard_max_level"] = CList(entries=parse_text(f"value = {value}").entries, items=[])
    return r


@pytest.mark.parametrize("yard", [0.0, 0.4, 1.0, 1.3, 2.0, 2.9, 3.0, 4.0, 5.5, 8.0, 11.2, 17.0])
def test_store_cap_is_the_yards_whole_levels(yard: float) -> None:
    r = _rules_with_yard_cap(yard)
    store = math.floor(r.value(r.values["purveyors_store_max_level"], {}) + 1e-8)
    whole = math.floor(yard)
    assert store <= whole
    assert store == (max(1, math.floor(1.0 * whole)) if whole >= 1 else 0)
