"""Workshops need hands (workshop_hands.py): the AI stops at places that stay empty, run on the generated script itself."""

from __future__ import annotations

from pathlib import Path
import re

import pytest
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor import construct_weight as cw
from prosper_or_perish_constructor import construction_plan as cp
from prosper_or_perish_constructor import workshop_hands as wh
from prosper_or_perish_constructor.script_eval import _entries, _read
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"
STOP = -wh.load_config(PROJECT).stop

pytestmark = pytest.mark.skipif(not (MOD / wh.OUTPUT).is_file(), reason="mod not built")


@pytest.fixture(scope="module")
def staff() -> dict[str, tuple[str, float]]:
    vanilla = vanilla_root(REPO, PROJECT)
    return cp.staffing(cp._database(MOD, vanilla, cp.BUILDING_TYPES), cp.script_value_numbers(MOD, vanilla))


@pytest.fixture(scope="module")
def result() -> wh.Result:
    return wh.apply(PROJECT, MOD, vanilla_root(REPO, PROJECT), write=False)


class Town:
    """One location: its buildings {type: (levels, levels under construction, workers)}, idle people by class, open jobs."""

    values = None

    def __init__(self, staff, buildings: dict[str, tuple[float, float, float]], idle: dict[str, float] | None = None, pull: float = 1.0):
        Town.values = Town.values or _read([MOD / wh.OUTPUT])
        self.staff, self.buildings, self.idle, self.pull = staff, buildings, idle or {}, pull

    def num(self, v, building) -> float:
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, CList):
            return self.block(v, building)
        text = str(v).strip('"')
        if text in self.values:
            return self.block(self.values[text], building)
        if text == "modifier:local_pp_surplus_laborer_jobs":
            return self.pull
        if text.startswith("unemployed_pops_of_pop_type_in_location"):
            return self.idle.get(text[text.index(":") + 1: -1], 0.0)
        levels, queued, workers = self.buildings[building]
        return {"building_employment_size_amount": levels * self.staff[building][1], "building_levels_under_construction": queued,
                "building_employed_amount": workers}[text]

    def block(self, node, building, result: float = 0.0) -> float:
        done = False
        for key, _op, v, _safe in _entries(node):
            if key in ("if", "else_if", "else"):
                if key != "if" and done:
                    continue
                done = key == "else" or self.test(v.first("limit"), building)
                result = self.block(v, building, result) if done else result
            elif key == "every_buildings_in_location":
                for name in self.buildings:
                    if v.first("limit") is None or self.test(v.first("limit"), name):
                        result = self.block(v, name, result)
            elif key != "limit":
                n = self.num(v, building)
                result = {"value": n, "add": result + n, "subtract": result - n, "multiply": result * n}[key]
        return result

    def test(self, node, building) -> bool:
        def one(key, op, v) -> bool:
            if key == "OR":
                return any(one(k, o, x) for k, o, x, _s in _entries(v))
            if key == "building_type":
                return str(v).split(":")[1] == building
            if key == "has_building":
                return str(v).split(":")[1] in self.buildings
            a, b = self.num(key, building), self.num(v, building)
            return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]
        return all(one(k, o, x) for k, o, x, _s in _entries(node))

    def stop(self, name: str) -> float:
        return self.block(self.values[f"pp_wh_stop_{name}"], None)


def test_a_full_workshop_grows_even_where_the_town_is_short_of_people(staff):
    size = staff["textile_mill"][1]
    town = Town(staff, {"textile_mill": (10, 0, 10 * size), "iron_mill": (20, 0, 0)})
    assert town.stop("textile_mill") == 0
    town.buildings["textile_mill"] = (10, 2, 10 * size)  # two levels on the way: still under a fifth empty
    assert town.stop("textile_mill") == 0


def test_an_emptying_workshop_stops_two_levels_beyond_its_hands(staff):
    size = staff["textile_mill"][1]
    assert Town(staff, {"textile_mill": (4, 0, 2.5 * size)}).stop("textile_mill") == 0       # 1.5 levels empty
    assert Town(staff, {"textile_mill": (5, 0, 2.5 * size)}).stop("textile_mill") == STOP
    assert Town(staff, {"textile_mill": (4, 1, 2.5 * size)}).stop("textile_mill") == STOP    # the one on the way counts
    assert Town(staff, {"textile_mill": (5, 0, 2.5 * size)}, {"laborers": size}).stop("textile_mill") == 0
    assert Town(staff, {"textile_mill": (5, 0, 2.5 * size)}, {"peasants": 20}).stop("textile_mill") == 0  # they move up
    assert Town(staff, {"textile_mill": (5, 0, 2.5 * size)}, {"burghers": 20}).stop("textile_mill") == STOP


def test_an_upgrade_moves_the_workers_of_its_line_but_not_of_another_class(staff):
    assert staff["cloth_workshop"][0] == staff["cloth_guild"][0] == "burghers" and staff["textile_mill"][0] == "laborers"
    guild, shop, mill = (staff[n][1] for n in ("cloth_guild", "cloth_workshop", "textile_mill"))
    assert Town(staff, {"cloth_guild": (10, 0, 10 * guild), "cloth_workshop": (4, 0, 0)}).stop("cloth_workshop") == 0
    assert Town(staff, {"cloth_workshop": (10, 0, 10 * shop), "textile_mill": (4, 0, 0)}).stop("textile_mill") == STOP
    assert Town(staff, {"cloth_workshop": (10, 0, 10 * shop), "textile_mill": (1, 0, 0)}).stop("textile_mill") == 0


def test_a_new_line_waits_only_in_a_town_that_is_mostly_empty_and_pulls_at_its_most(staff):
    size = staff["iron_mill"][1]
    empty = {"iron_mill": (10, 0, 5 * size)}
    assert Town(staff, empty).stop("textile_mill") == STOP
    assert Town(staff, empty, pull=0.9).stop("textile_mill") == 0
    assert Town(staff, empty, {"laborers": 2}).stop("textile_mill") == 0
    assert Town(staff, {"iron_mill": (10, 0, 7 * size)}).stop("textile_mill") == 0
    assert Town(staff, {}, pull=0).stop("textile_mill") == 0


def test_every_covered_building_carries_the_term_last_and_the_file_is_current(result, staff):
    assert not result.changed and len(result.buildings) > 130
    text = "".join(p.read_text(encoding="utf-8-sig") for p in (MOD / cw.BUILDING_TYPES).glob("*.txt"))
    assert sorted(re.findall(r"add = pp_wh_stop_(\w+)", text)) == result.buildings
    assert {staff[name][0] for name in result.buildings} == set(wh.CLASSES)
    assert not {"tavern", "cookshop", "victualling_yard", "slave_market", "wheat_farm", "drift_net_fishery"} & set(result.buildings)


def test_a_line_is_one_class(result, staff):
    vanilla = vanilla_root(REPO, PROJECT)
    lines = wh.lines_of(result.buildings, cp._database(MOD, vanilla, cp.BUILDING_TYPES), staff)
    assert set(lines["cloth_workshop"]) == {"cloth_guild", "cloth_workshop", "cloth_manufactory"}
    assert lines["textile_mill"] == ("textile_mill",)
    assert all(name in line and len({staff[n][0] for n in line}) == 1 for name, line in lines.items())
