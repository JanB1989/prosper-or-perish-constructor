"""Own farm on farm land (2026-12-25): on a farm raw material only the land's own basic farm may be built; upgrades keep
their sites ([own_land] in config/crop_farms.toml, crop_farms.py)."""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor import building_footprint as bf
from prosper_or_perish_constructor import crop_farms
from prosper_or_perish_constructor import great_site_buildings as gsb
from prosper_or_perish_constructor import great_sites_data as gsd
from prosper_or_perish_constructor.location_baseline import load_current_location_frame
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root
from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
TABLE = crop_farms.load_crop_table(ROOT)
OWN = TABLE.own_land_buildings
START_ROW = re.compile(r"(?m)^\s*(\w+) = \{\s*tag = \w+\s+level = \d+\s+location = (\w+)")   # on one line or several
CONDITION = re.compile(r"\bpp_(?:gs_age\d_\w+?__pp_)?(?:farm_land_for_\w+|exclusive_farm_rgo)\b")


@pytest.fixture(scope="module")
def potentials() -> dict[str, str]:
    """Building -> the inside of its compiled location_potential, comments dropped."""
    out = {}
    for name, block in bf.owner_blocks(MOD, vanilla_root(ROOT, ROOT / "constructor.toml")).items():
        body = bf._read(block.path)[block.open + 1: block.close]
        span = gsb._block(body, "location_potential")
        out[name] = re.sub(r"#[^\n]*", "", body[span[0] + 1: span[1]]) if span else ""
    return out


@pytest.fixture(scope="module")
def basic() -> dict[str, str]:
    """Farm raw material -> its basic farm."""
    with (ROOT / "config/rgo_building_candidates.csv").open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r["later_age_only"] != "yes"]
    return {good: next(r["building"] for r in rows if r["raw_material"] == good) for good in TABLE.own_land_goods}


@pytest.fixture(scope="module")
def rules() -> Rules:
    """The World Builder's own rule reader on the mod's compiled triggers."""
    reader = object.__new__(Rules)
    reader.triggers, reader.values, reader.geographies, reader.unsupported = {}, {}, {}, Counter()
    for path in sorted((MOD / gsb.TRIGGER_DIR).glob("*.txt")):
        for entry in parse_text(path.read_text(encoding="utf-8-sig")).entries:
            if isinstance(entry.value, CList):
                reader.triggers[entry.key] = entry.value
    return reader


def test_the_list_is_the_27_farm_raw_materials() -> None:
    assert len(TABLE.own_land_goods) == 27 and len(OWN) == 12
    assert not {"beeswax", "wine"} & set(TABLE.own_land_goods)


def test_the_twelve_basic_farms_carry_the_condition_for_every_branch(potentials, basic) -> None:
    for building, good in OWN.items():
        assert basic[good] == building
        top = parse_text(potentials[building]).entries   # beside the site rule, never inside one branch of an OR
        assert [e.value for e in top if e.key == f"pp_gs_age1_{good}__pp_farm_land_for_{good}"] == [True], building


def test_nothing_else_carries_it(potentials) -> None:
    assert {name for name, text in potentials.items() if CONDITION.search(text)} == set(OWN)
    shared = [e for e in parse_text((MOD / crop_farms.TRIGGERS_RELATIVE_PATH).read_text(encoding="utf-8-sig")).entries]
    text = (MOD / "in_game/common/scripted_triggers/pp_startup_building_compatibility.txt").read_text(encoding="utf-8-sig")
    assert not CONDITION.search(text)   # the site triggers the upgrades share
    for entry in shared:
        if entry.key.endswith(("_location_potential", "_new_sites")):
            assert not any(CONDITION.search(str(e.key)) for e in entry.value.entries), entry.key


def test_the_other_fifteen_already_need_their_own_land(potentials, basic) -> None:
    others = {good: building for good, building in basic.items() if good not in OWN.values()}
    assert len(others) == 15
    for good, building in others.items():
        gate = f"OR = {{ raw_material = goods:{good} pp_great_site_allows_{good}_age_1 = yes }}"
        flat = " ".join(potentials[building].split())
        assert flat.startswith(gate), (building, flat)   # a top-level condition: no other raw material passes


def test_the_world_builder_reads_the_condition(rules) -> None:
    for good in OWN.values():
        for name in (f"pp_farm_land_for_{good}", f"pp_gs_age1_{good}__pp_farm_land_for_{good}"):
            def open_on(raw: str) -> bool:
                return rules.test(rules.triggers[name], {"raw_material": raw, "variables": {}})

            assert [raw for raw in TABLE.own_land_goods if open_on(raw)] == [good], name
            assert all(open_on(raw) for raw in ("lumber", "iron", "fish", "beeswax", "wine", "clay")), name


def test_a_resource_site_opens_its_farm_on_other_farm_land(rules) -> None:
    for good in OWN.values():
        name = f"pp_gs_age1_{good}__pp_farm_land_for_{good}"
        other = "wheat" if good != "wheat" else "rice"

        def on_site(age: int) -> bool:
            return rules.test(rules.triggers[name], {"raw_material": other, "variables": {
                f"pp_site_{good}": 1, f"pp_site_age_{good}": age}})

        assert on_site(1), good
        assert not on_site(3), good   # a site of a later age waits for its age


def test_no_start_farm_stands_on_another_farms_land() -> None:
    raw = dict(load_current_location_frame(ROOT, ROOT / "constructor.toml").select("location_tag", "raw_material").rows())
    open_sites = {(s.location, s.good) for s in gsd.load_sites(ROOT) if s.known and s.min_age == 1 and s.open_age == 1}
    seen, wrong = 0, []
    for path in sorted((MOD / "main_menu/setup/1337").glob("*.txt")):
        for building, tag in START_ROW.findall(path.read_text(encoding="utf-8-sig")):
            if building in OWN:
                seen += 1
                if raw[tag] in TABLE.own_land_goods and raw[tag] != OWN[building] and (tag, OWN[building]) not in open_sites:
                    wrong.append((path.name, building, tag, raw[tag]))
    assert seen > 1000 and not wrong, wrong[:10]


def test_the_river_topup_adds_no_basic_farm_on_another_farms_land() -> None:
    """The start topup's guards are copies of the buildings' own rules (start_simulation.write_topup)."""
    text = (MOD / "in_game/common/scripted_triggers/pp_start_river_topup_potentials.txt").read_text(encoding="utf-8-sig")
    guards = {entry.key: entry.value for entry in parse_text(text).entries}
    found = 0
    for building, good in OWN.items():
        guard = guards.get(f"pp_start_topup_{building}_potential")
        if guard is not None:
            found += 1
            assert f"pp_farm_land_for_{good}" in {entry.key for entry in guard.entries}, building
    assert found
