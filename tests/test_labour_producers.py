"""Labour yards do not pay at labour's floor price (2026-11-28, Jan).

Jan: "It should not be the case that at floor price the labour yard makes money. The entire point is: as subsistence
peasants vanish ... for this labour there needs to be payment. They should not make a profit at base price and should
make a profit once the price increases a little bit. And there need to be tests for this; this should have been caught
by tests."

Run 2ae8dd7a: labour was never short (idle peasants made 564k a month against 5.2k demanded in 1342) and its price sat
at the floor from 1342, yet Daywork Yards went from 230 to 2,280 levels by 1402. Their recipes broke even at 2.2-2.5
gold with inputs at default prices, but the inputs stood at 0.3-0.5 of default, and the Market leg (margin 1.06 at
labour's base price, which is its floor) passed the AI's gate at the floor. `ppc labour check` skips methods that make
labour, so nothing saw it.

Every production method of the compiled mod whose output is manual_labor (a new labour producer is covered without
editing this file), per level, labour at a share of its default price ([production_labour.producers]), every input at
its settled market price (start_market_stock.csv x the default price; pinned dummy goods at the floor share):

- at the floor (price_floor_share): profit <= 0 and margin below the AI's threshold;
- at open_share: profit > 0;
- the Market leg (the method the AI's gate reads) is below the threshold at the floor and at or above it at open_share.
"""

from __future__ import annotations

import csv
import tomllib
from pathlib import Path

import pytest
from eu5gameparser.domain.eu5 import load_eu5_data

from prosper_or_perish_constructor import production_gate as pg

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
LABOUR = "manual_labor"


def _settled_shares() -> dict[str, float]:
    with (ROOT / "start_market_stock.csv").open(encoding="utf-8") as handle:
        rows = [row for row in csv.reader(handle) if row and not row[0].startswith("#")]
    header = rows[0]
    return {row[0]: float(row[header.index("settled_price")]) for row in rows[1:]}


@pytest.fixture(scope="module")
def world() -> dict:
    raw = tomllib.loads(PROJECT.read_text(encoding="utf-8"))
    labour = raw["production_labour"]
    producers = labour["producers"]
    gate = pg.load_config(PROJECT)
    data = load_eu5_data(profile="constructor", load_order_path=ROOT / "constructor.load_order.toml")
    default = {row["name"]: row["default_market_price"] for row in data.goods.select("name", "default_market_price").to_dicts()}
    floor_share = float(labour["price_floor_share"])
    shares = _settled_shares()
    shares.update({good: floor_share for good in gate.pinned_goods})
    methods = [row for row in data.building_data.production_methods.to_dicts()
               if row["produced"] == LABOUR and row["building"] and (row["output"] or 0) > 0]
    return {
        "methods": methods,
        "default": default,
        "shares": shares,
        "floor": floor_share,
        "break_even": float(producers["break_even_share"]),
        "open": float(producers["open_share"]),
        "threshold": pg.load_threshold(PROJECT),
    }


def _cost(world: dict, method: dict) -> float:
    missing = [g for g in method["input_goods"] or [] if g not in world["shares"] or g not in world["default"]]
    assert not missing, f"{method['name']}: no settled price for {missing} (start_market_stock.csv)"
    return sum(a * world["default"][g] * world["shares"][g]
               for g, a in zip(method["input_goods"] or [], method["input_amounts"] or []) if a and a > 0)


def _at(world: dict, method: dict, share: float) -> tuple[float, float]:
    """(profit, margin) per level with labour at ``share`` of its default price."""
    revenue = method["output"] * world["default"][LABOUR] * share
    cost = _cost(world, method)
    return revenue - cost, (revenue / cost if cost > 0 else float("inf"))


def test_the_check_sees_the_labour_yards(world: dict) -> None:
    buildings = {m["building"] for m in world["methods"]}
    assert {"rural_daywork_yard", "hired_labor_yard", "slave_labor_yard"} <= buildings
    assert len(world["methods"]) >= 12
    assert world["floor"] < world["break_even"] < world["open"]


def test_no_labour_producer_pays_at_the_floor(world: dict) -> None:
    bad = []
    for method in world["methods"]:
        profit, margin = _at(world, method, world["floor"])
        if profit > 0 or margin >= world["threshold"]:
            bad.append(f"{method['building']} {method['name']}: profit {profit:+.3f}, margin {margin:.3f}")
    assert not bad, "labour producers that pay at the floor:\n" + "\n".join(bad)


def test_every_labour_producer_pays_a_little_above_the_floor(world: dict) -> None:
    bad = []
    for method in world["methods"]:
        profit, _ = _at(world, method, world["open"])
        if profit <= 0:
            bad.append(f"{method['building']} {method['name']}: profit {profit:+.3f} at {world['open']:.2f} of default")
    assert not bad, "labour producers that still lose money above their break-even:\n" + "\n".join(bad)


def test_main_methods_break_even_where_configured(world: dict) -> None:
    """Every real recipe (not the Market leg) breaks even at the configured share, to the 0.001 rounding of outputs."""
    bad = []
    for method in world["methods"]:
        if pg.is_leg(method["name"]):
            continue
        be = _cost(world, method) / (method["output"] * world["default"][LABOUR])
        if not world["break_even"] - 1e-9 <= be <= world["break_even"] + 0.005:
            bad.append(f"{method['name']}: break-even {be:.4f} of default")
    assert not bad, bad


def test_the_ai_gate_opens_only_above_the_floor(world: dict) -> None:
    legs = [m for m in world["methods"] if pg.is_leg(m["name"])]
    buildings = {m["building"] for m in world["methods"]}
    assert {m["building"] for m in legs} == buildings, "every labour producer needs its Market leg"
    for leg in legs:
        _, low = _at(world, leg, world["floor"])
        _, high = _at(world, leg, world["open"])
        assert low < world["threshold"] <= high, f"{leg['name']}: margin {low:.3f} at the floor, {high:.3f} at open"
