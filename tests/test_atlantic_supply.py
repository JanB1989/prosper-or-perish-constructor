"""Atlantic supply (2026-12-04, Jan; AGENTS.md "Atlantic Supply: Plantation Edge and Wide Sugar and Cotton Farms"):
the slave plantations make 1.4x their old crop with the same goods inputs and earn more per level than the best
free-labour farm of their crop; the free sugar and cotton farms take twice the plantation land per level, the
plantations and the tobacco farms keep it. Study: pp_workspace/trade_benchmark/atlantic_supply_design.md."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from eu5_building_pipeline.template import load_template
from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor.production_gate import load_prices

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"
CROPS = {  # crop -> (plantation, its worked method, free farm tiers)
    "sugar": ("sugar_plantation", "pp_sugar_plantation_boiling_house", ("sugarcane_farm", "trapiche_sugarcane_farm")),
    "cotton": ("cotton_plantation", "pp_cotton_plantation_gin_house", ("cotton_farm", "market_cotton_farm")),
    "tobacco": ("tobacco_plantation", "pp_tobacco_plantation_curing_barns", ("tobacco_farm", "market_tobacco_farm")),
}
OLD_OUTPUT = {"base": 0.300, "worked": 0.667}  # before 2026-12-04
OLD_GOODS = {  # the worked method's goods before 2026-12-04, which stay
    "sugar_plantation": {"slaves_goods": 0.1, "lumber": 0.422, "coal": 0.246, "tools": 0.049},
    "cotton_plantation": {"slaves_goods": 0.1, "lumber": 0.471, "leather": 0.133, "tools": 0.056},
    "tobacco_plantation": {"slaves_goods": 0.1, "lumber": 0.571, "pottery": 0.164, "tools": 0.074},
}


def _slots(key: str) -> list[dict[str, tuple[str | None, float, dict[str, float]]]]:
    template = load_template(BLUEPRINTS / f"{key}.yml")
    body = parse_text(f"{template.key} = {{\n{template.building_body}\n}}\n", path=BLUEPRINTS / f"{key}.yml").entries[0].value
    assert isinstance(body, CList)
    slots = []
    for block in body.values("unique_production_methods"):
        assert isinstance(block, CList)
        methods = {}
        for entry in block.entries:
            if isinstance(entry.value, CList):
                produced = next((str(e.value) for e in entry.value.entries if e.key == "produced"), None)
                amounts = {e.key: float(e.value) for e in entry.value.entries if isinstance(e.value, (int, float))}
                methods[entry.key] = (produced, amounts.pop("output", 0.0), amounts)
        slots.append(methods)
    return slots


def _net_per_level(key: str, prices: dict[str, float]) -> float:
    """Each slot's most profitable method at base prices, summed (output value - input cost)."""
    total = 0.0
    for slot in _slots(key):
        total += max(out * prices.get(prod or "", 0.0) - sum(a * prices[g] for g, a in ins.items() if g != "debug_max_profit")
                     for prod, out, ins in slot.values())
    return total


def test_plantation_outputs_are_1_4_times_the_old_with_the_goods_kept() -> None:
    for crop, (plantation, worked, _) in CROPS.items():
        methods = {name: m for slot in _slots(plantation) for name, m in slot.items()}
        base = methods[f"pp_{plantation}_base_{crop}"]
        assert base[0] == crop and abs(base[1] - 1.4 * OLD_OUTPUT["base"]) < 0.001, plantation
        produced, output, inputs = methods[worked]
        assert produced == crop and abs(output - 1.4 * OLD_OUTPUT["worked"]) < 0.001, plantation
        assert {g: a for g, a in inputs.items() if g != "manual_labor"} == OLD_GOODS[plantation], plantation


def test_plantation_out_earns_every_free_farm_of_its_crop() -> None:
    """At base prices a plantation level nets 1.25-1.75x the best free-labour tier of its crop (the study's 1.25x and
    1.5x targets bracket one factor for all three crops)."""
    prices = load_prices(ROOT, ROOT / "constructor.toml")
    for crop, (plantation, _, farms) in CROPS.items():
        best_free = max(_net_per_level(farm, prices) for farm in farms)
        ratio = _net_per_level(plantation, prices) / best_free
        assert 1.25 <= ratio <= 1.75, (crop, round(ratio, 3))


def test_sugar_and_cotton_farms_take_twice_the_plantation_land() -> None:
    farm_land = tomllib.loads((ROOT / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]["farm_land"]
    classes = farm_land["classes"]
    assert farm_land["wide_cash_crop"]["land"] == 2 * farm_land["plantation"]["land"] == 20
    wide = {"sugarcane_farm", "trapiche_sugarcane_farm", "cotton_farm", "market_cotton_farm"}
    assert set(classes["wide_cash_crop"]) == wide
    kept = {"sugar_plantation", "cotton_plantation", "tobacco_plantation", "tobacco_farm", "market_tobacco_farm"}
    assert kept <= set(classes["plantation"])
    for key in wide | kept:
        land = 20 if key in wide else 10
        text = (BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8")
        assert re.search(rf"local_population_capacity = -{land}\b", text), key
