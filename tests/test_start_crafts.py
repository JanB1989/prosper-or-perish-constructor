"""Start crafts placement (worldbuilder/start_crafts.py): the allocation rule and the config tables."""
import csv
import tomllib
from pathlib import Path

from prosper_or_perish_constructor.worldbuilder import start_crafts

ROOT = Path(__file__).resolve().parents[1]


def _rows(name):
    with (ROOT / "config" / name).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(line for line in f if not line.startswith("#")))


def test_levels_go_by_weight_and_never_past_a_cap() -> None:
    got, left = start_crafts.dhondt(10, {"a": 25, "b": 9, "c": 1}, {"a": 4, "b": 8, "c": 8})
    assert got["a"] == 4 and got["b"] > got["c"] and sum(got.values()) + left == 10
    got, left = start_crafts.dhondt(5, {"a": 1}, {"a": 2})
    assert got == {"a": 2} and left == 3


def test_every_craft_building_has_demand_centres_and_region_rows() -> None:
    cfg = tomllib.loads((ROOT / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]["start"]["crafts"]
    goods = {r["good"] for r in _rows("start_craft_demand.csv")}
    centres = {r["building"] for r in _rows("start_craft_centres.csv")}
    regions = _rows("start_craft_regions.csv")
    demand_regions = {r["region"] for r in _rows("start_craft_demand.csv")}
    for key, spec in cfg["buildings"].items():
        assert spec["good"] in goods, key
        assert spec["output"] > 0, key
        assert key in centres, key
        assert {r["region"] for r in regions if r["building"] == key} <= demand_regions, key
    assert all(1 <= int(r["weight"]) <= 5 for r in _rows("start_craft_centres.csv"))
    assert all(0 <= int(r["intensity"]) <= 3 for r in regions)
