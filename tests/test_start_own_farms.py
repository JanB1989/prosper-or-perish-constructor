"""The land's own farm first and every start farm in its native lands (worldbuilder/rgo_buildings.py, 2026-12-23)."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import polars as pl
import pytest
from test_rgo_site_buildings import FakeSim
from test_start_simulation import crop_simulation

from prosper_or_perish_constructor.crop_farms import load_crop_table
from prosper_or_perish_constructor.location_baseline import load_current_location_frame
from prosper_or_perish_constructor.rural_capacity import LAND_FARM_BUILDINGS
from prosper_or_perish_constructor.worldbuilder import rgo_buildings as rb

REPO = Path(__file__).resolve().parents[1]
SETUP = REPO / "mod/pp/main_menu/setup/1337/14_pp_start_buildings.txt"


def test_own_farms_take_the_workers_before_anything_else_and_are_counted_once():
    sim = FakeSim({"adana": {"raw_material": "cotton"}, "truro": {"raw_material": "tin"}},
                  {"cotton_farm": ("cotton", 9), "tin_streamworks": ("tin", 9)}, workers=4)
    plan = rb.Plan(levels={"adana": 3, "truro": 2}, candidates={"cotton": ["cotton_farm"], "tin": ["tin_streamworks"]},
                   later_only=frozenset())
    rb.place_own_farms(sim, plan)
    assert sim.counts["adana"]["cotton_farm"] == 3
    assert not sim.counts["truro"]   # no farm: placed later, after the mixed farms
    report = rb.place(sim, plan)
    assert sim.counts["adana"]["cotton_farm"] == 3 and sim.counts["truro"]["tin_streamworks"] == 1
    assert report["rgo_levels"] == 5 and report["placed_levels"] == 4
    assert report["goods"]["cotton"]["placed"] == {"cotton_farm": 3}


def test_the_mixed_farms_start_with_the_locations_own_crop():
    sim = crop_simulation()
    sim.crop_weights["farm_a"].update({"wheat": 0.8, "millet": 3.0})   # more millet than wheat planned on wheat land
    sim.rules.buildings["millet_farm"] = sim.rules.buildings["wheat_farm"]
    sim.pops["farm_a"] = [type(sim.pops["farm_a"][0])("peasants", 5, "a", "r")]   # workers for three levels
    sim.workers()
    sim.place()
    plan = sim.crop_plan["farm_a"]
    assert plan["millet_farm"] > plan["wheat_farm"] > 0
    assert sim.counts["farm_a"]["wheat_farm"] == plan["wheat_farm"]


def test_levels_a_good_could_not_place_spill_only_into_its_native_lands():
    sim = FakeSim({"steppe": {"raw_material": "horses"}, "meadow": {"raw_material": "wheat"}, "mexico": {"raw_material": "wheat"}},
                  {"horse_breeders": ("horses", 1)})
    sim.cap = lambda tag, key, gates=True: 1   # the building may stand anywhere
    plan = rb.Plan(levels={"steppe": 3}, candidates={"horses": ["horse_breeders"]}, later_only=frozenset(),
                   scale={"horses": 1.5}, native={"horses": frozenset({"steppe", "meadow"})})
    rb.place(sim, plan)
    assert sim.counts["steppe"]["horse_breeders"] == 1 and sim.counts["meadow"]["horse_breeders"] == 1
    assert not sim.counts["mexico"]


@pytest.fixture(scope="module")
def farms():
    """(building, good, location, levels) of every land farm of the setup."""
    with (REPO / rb.CANDIDATES_CSV).open(encoding="utf-8", newline="") as handle:
        good = {r["building"]: r["raw_material"] for r in csv.DictReader(handle) if r["building"] in LAND_FARM_BUILDINGS}
    rows = re.findall(r"^\s*(\w+) = \{ tag = \w+ level = (\d+) location = (\w+)", SETUP.read_text(encoding="utf-8-sig"), re.M)
    return [(b, good[b], tag, int(level)) for b, level, tag in rows if b in good]


@pytest.fixture(scope="module")
def locations():
    return load_current_location_frame(REPO, REPO / "constructor.toml")


def test_no_start_farm_stands_outside_the_native_lands_of_its_good(farms, locations):
    native = rb.native_lands(locations, {good for _, good, _, _ in farms}, load_crop_table(REPO).threshold)
    sites = {(s.good, tag) for tag, here in rb.start_sites(REPO).items() for s in here}   # a known site names its own place
    foreign = sorted((good, tag) for _, good, tag, _ in farms if tag not in native[good] and (good, tag) not in sites)
    assert not foreign, foreign[:10]


def test_no_old_world_crop_or_horse_starts_in_america(farms, locations):
    america = set(locations.filter(pl.col("macro_region").is_in(["north_america", "south_america"]))["location_tag"].to_list())
    assert len(america) > 1000
    found = {good for _, good, tag, _ in farms if tag in america}
    assert not found & {"wheat", "millet", "rice", "horses", "camels", "olives", "wine", "silk", "sugar", "coffee", "tea"}, found
    assert "maize" in found


def test_most_farm_land_starts_with_its_own_farm(farms, locations):
    raw = dict(locations.select("location_tag", "raw_material").rows())
    goods = {good for _, good, _, _ in farms}
    own, farmed = set(), set()
    for _, good, tag, _ in farms:
        if raw.get(tag) in goods:
            farmed.add(tag)
            if raw[tag] == good:
                own.add(tag)
    assert len(farmed - own) / len(farmed) < 0.05   # 464 locations before the own farm went first, 168 since
