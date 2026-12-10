"""The dishes of the kitchens and the shipments of the Victualling Yard line stay in balance (Jan, 2026-12-08).

A kitchen runs the dish that earns most and a Yard the shipment that earns most, so these recipes decide which staple
the two buildings buy. Run de4fb062 showed what happens when they drift: every dish cost the same at base prices, but
the goods' price factors and the weight of the side goods (beeswax, salt, sugar) decided the dish, so Asian kitchens
left their rice dishes for Honeyed Gruel. The rules checked here:

- a dish is its staple foods: one lead staple carries most of the value, staples together nearly all of it, the one
  flavour good a twentieth;
- every dish of a kitchen has the same plain value, where every good stands at its default price, the engine's real
  one (base price x the good's [stockpile_prices] price factor), and a weighted staple counts amount x weight;
- the staple weights are the only tilt: a dish or shipment takes 1 / weight of a staple's plain amount (rice goes
  further, fish and mutton take more), the same weight in every dish and every shipment;
- labour follows the goods value of the dish;
- every shipment of a Yard has the same plain value and makes the same victuals;
- both kitchens offer the same dishes with the same shares.

The amounts are written by `pp_workspace/class_sim/apply_recipes.py` from one table of shares and the weights below;
they were sized with `pp_workspace/invest_study/recipe_sim.py` (which dish each market's kitchens pick).
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from prosper_or_perish_constructor import production_labour as pl
from prosper_or_perish_constructor.staple_foods import is_staple_food

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"
KITCHENS = ("cookshop", "public_kitchen")
YARDS = ("purveyors_store", "victualling_yard")

# a dish or shipment takes 1 / weight of the staple's plain amount
STAPLE_WEIGHT = {"rice": 1.3, "fish": 0.85, "wool": 0.75}
COST_SPREAD = 0.03       # dishes of one kitchen: highest plain value / lowest - 1
LEAD_SHARE = 0.68        # the lead staple's share of a dish's plain value, at least
STAPLE_SHARE = 0.94      # all staple foods of a dish together, at least
FLAVOUR_SHARE = 0.06     # any one good that is no staple food, at most
SHARE_DRIFT = 0.03       # the same dish in the two kitchens: a good's share may differ by this much
LABOUR_SPREAD = 0.12     # labour per gold of goods, highest / lowest - 1 (labour is rounded to three decimals)


@pytest.fixture(scope="module")
def prices() -> dict[str, float]:
    raw = tomllib.loads(PROJECT.read_text(encoding="utf-8-sig"))
    mult = float(raw["stockpile_prices"]["base_price_mult"])
    base = pl.load_prices(ROOT, PROJECT)
    return {good: price * pl.stockpile_price_raise(raw, good) / mult for good, price in base.items()}


def methods(building: str, suffix: str) -> dict[str, pl.Method]:
    found = {m.name: m for m in pl.blueprint_methods(BLUEPRINTS / f"{building}.yml") if m.name.endswith(suffix)}
    assert found, f"{building}: no method ends in {suffix}"
    return found


def goods_of(method: pl.Method) -> dict[str, float]:
    return {good: amount for good, amount in method.inputs.items() if good != "manual_labor" and amount > 0}


def plain_value(method: pl.Method, prices: dict[str, float]) -> dict[str, float]:
    """Each good's value with the staple weights taken out again: what the dish would cost without a tilt."""
    return {good: amount * prices[good] * STAPLE_WEIGHT.get(good, 1.0) for good, amount in goods_of(method).items()}


def shares(method: pl.Method, prices: dict[str, float]) -> dict[str, float]:
    value = plain_value(method, prices)
    total = sum(value.values())
    return {good: v / total for good, v in value.items()}


@pytest.mark.parametrize("building", KITCHENS)
def test_every_dish_has_the_same_plain_value(building: str, prices: dict[str, float]) -> None:
    cost = {name: sum(plain_value(m, prices).values()) for name, m in methods(building, "_serve").items()}
    low, high = min(cost, key=cost.get), max(cost, key=cost.get)
    assert cost[high] / cost[low] - 1 <= COST_SPREAD, (
        f"{building}: {high} is worth {cost[high]:.3f} in goods at default prices, {low} {cost[low]:.3f}. A price factor "
        "or a recipe changed; run pp_workspace/class_sim/apply_recipes.py."
    )


@pytest.mark.parametrize("building", KITCHENS)
def test_every_dish_is_its_staple_foods(building: str, prices: dict[str, float]) -> None:
    problems = []
    for name, method in methods(building, "_serve").items():
        share = shares(method, prices)
        lead = max(share, key=share.get)
        staples = sum(s for good, s in share.items() if is_staple_food(good))
        if not is_staple_food(lead) or share[lead] < LEAD_SHARE:
            problems.append(f"{name}: its largest good is {lead} at {share[lead]:.0%}")
        if staples < STAPLE_SHARE:
            problems.append(f"{name}: staple foods are {staples:.0%} of its goods")
        problems += [f"{name}: {good} is {s:.0%} of its goods" for good, s in share.items() if not is_staple_food(good) and s > FLAVOUR_SHARE]
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("building", KITCHENS)
def test_labour_follows_the_goods_of_the_dish(building: str, prices: dict[str, float]) -> None:
    rate = {}
    for name, method in methods(building, "_serve").items():
        goods = sum(amount * prices[good] for good, amount in goods_of(method).items())
        rate[name] = method.inputs["manual_labor"] / goods
    low, high = min(rate, key=rate.get), max(rate, key=rate.get)
    assert rate[high] / rate[low] - 1 <= LABOUR_SPREAD, f"{building}: labour per gold of goods {high} {rate[high]:.3f}, {low} {rate[low]:.3f}"


def test_both_kitchens_cook_the_same_dishes(prices: dict[str, float]) -> None:
    small, large = (methods(b, "_serve") for b in KITCHENS)
    strip = lambda names, building: {n.removeprefix(f"pp_{building}_") for n in names}
    assert strip(small, KITCHENS[0]) == strip(large, KITCHENS[1])
    problems = []
    for name, method in small.items():
        twin = large[name.replace(f"pp_{KITCHENS[0]}_", f"pp_{KITCHENS[1]}_")]
        a, b = shares(method, prices), shares(twin, prices)
        if set(a) != set(b):
            problems.append(f"{name}: goods differ, {sorted(a)} against {sorted(b)}")
            continue
        problems += [f"{name}: {good} {a[good]:.0%} against {b[good]:.0%}" for good in a if abs(a[good] - b[good]) > SHARE_DRIFT]
    assert not problems, "\n".join(problems)


@pytest.mark.parametrize("building", YARDS)
def test_every_shipment_has_the_same_plain_value(building: str, prices: dict[str, float]) -> None:
    found = methods(building, "_shipment")
    cost = {name: sum(plain_value(m, prices).values()) for name, m in found.items()}
    low, high = min(cost, key=cost.get), max(cost, key=cost.get)
    assert cost[high] / cost[low] - 1 <= 0.005, f"{building}: {high} is worth {cost[high]:.3f}, {low} {cost[low]:.3f}"
    assert len({(m.produced, m.output) for m in found.values()}) == 1, f"{building}: the shipments do not make the same victuals"
    assert all(is_staple_food(g) for m in found.values() for g in goods_of(m)), f"{building}: a shipment takes a good that is no staple food"


def test_the_weighted_staples_are_weighted_in_the_yards_too(prices: dict[str, float]) -> None:
    """A weight that sat in the kitchens alone would send the staple to the other building."""
    for building in YARDS:
        found = methods(building, "_shipment")
        plain = goods_of(found[f"pp_{building}_grain_shipment"])["wheat"]
        for good, weight in STAPLE_WEIGHT.items():
            name = f"pp_{building}_{good}_shipment"
            if name in found:
                assert goods_of(found[name])[good] == pytest.approx(plain / weight, abs=0.002), name
