"""The store lever (store_lever.py): where the Tavern, the Cookshop and the Grange stop, read from the mod's sources.

The province store moves the Province Food output (Low Stores / Full Stores, [stored_food] in constructor.toml), so
every maker of Province Food stops where its recipe stops paying, and the Grange earns Surplus Sales from a full
store only. These tests pin the properties the design rests on, not single numbers.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import store_lever

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
DEFINES = MOD_ROOT / "loading_screen/common/defines/pp_defines_adjustments.txt"
VICTUALS = 2.7          # the mean victuals price the start model uses ([worldbuilder.start.food_sim])
PRICES = (1.5, 2.0, 2.7, 3.5, 4.5, 6.0)


@pytest.fixture(scope="module")
def design() -> store_lever.Design:
    return store_lever.load_design(ROOT)


def _margin_threshold() -> float:
    text = DEFINES.read_text(encoding="utf-8-sig")
    return float(re.search(r"^\s*AI_BUILDING_PROFIT_MARGIN_THRESHOLD\s*=\s*([\d.]+)", text, flags=re.M).group(1))


def test_design_is_read_from_the_blueprints_and_the_config(design: store_lever.Design) -> None:
    assert design.pivot == 12
    assert design.tavern_food == 32 and design.tavern_victuals == 0.8 and design.tavern_takings == 2.55   # 40 food per victual
    assert design.grange_food == 24.0 and design.grange_victuals == 0.6       # 1 victual = 40 food
    assert design.tavern_fixed > 0 and design.grange_fixed > design.grange_gate_cost > 0
    assert design.tavern_sales_cut == 0 and design.starving_victuals <= -2 and design.starving_food > 0


def test_province_food_is_worth_more_below_the_pivot_and_less_above(design: store_lever.Design) -> None:
    assert design.food_modifier(12) == 1.0
    values = [design.food_modifier(months) for months in range(25)]
    assert values == sorted(values, reverse=True) and values[0] > 1 > values[-1] > 0
    assert design.food_modifier(40) == design.food_modifier(24)                # the lever stops at 24 months
    # Jan's shares of an empty store's output (2026-10-03): 100 / 80 / 65 / 50 / 40 % at 0 / 6 / 12 / 18 / 24 months
    shares = [design.food_modifier(months) / design.food_modifier(0) for months in (0, 6, 12, 18, 24)]
    assert shares == pytest.approx([1.0, 0.8, 0.65, 0.5, 0.4])
    # staples move the other way (the farm trade-off): less crop for the market while the store is low, more while it is
    # full, by -0.40 x the Province Food line; the farms' ai_construct_weight takes the line out (pp_stored_food_staple_line)
    assert design.staple_modifier(0) < 1.0 == design.staple_modifier(12) < design.staple_modifier(24)
    for months in range(25):
        assert design.staple_line(months) == pytest.approx(-0.40 * design.food_line(months)), months


def test_tavern_fills_the_store_from_below_and_follows_the_victuals_price(design: store_lever.Design) -> None:
    fill = [design.tavern_fill(price) for price in PRICES]
    assert fill == sorted(fill, reverse=True)                                  # dearer victuals: fills less
    assert 5.0 <= design.tavern_fill(VICTUALS) <= 9.0                          # the fallback: well below the pivot
    assert design.tavern_fill(2.0) < design.pivot                              # never fills into the Full Stores range
    assert design.tavern_fill(4.5) == 0.0                                      # too dear for a merely empty store
    assert design.tavern_profit(0, 6.0, starving=True) > 0                     # but a starving province still buys


def test_grange_packs_a_full_store_and_never_a_lean_one(design: store_lever.Design) -> None:
    """2026-12-17 (the Grange on employment): its staffing follows its profit, and the pay of Surplus Sales makes
    that profit zero at the line (26 stored months) at the runs' median victuals price, 2 months lower per gold of
    victuals, never below the floor (18) (tests/test_grange_pay.py evaluates the script values themselves)."""
    dig = [design.grange_dig(price) for price in PRICES]
    assert dig == sorted(dig, reverse=True)                                    # dearer victuals: packs deeper
    assert design.grange_dig(2.30) == pytest.approx(26.0, abs=0.15)
    assert design.grange_dig(2.97) == pytest.approx(24.7, abs=0.15)
    assert design.grange_dig(20.0) == 18                                       # never below the floor
    assert design.grange_dig(0.93) > 28
    # no store lever on Surplus Sales: the pay is the only thing that moves them
    assert design.sales_low == 0 and design.sales_full == 0
    for price in PRICES:
        dig = design.grange_dig(price)
        assert design.grange_profit(dig + 0.5, price) > 0 > design.grange_profit(max(dig, design.grange_floor) - 0.5, price)
    # below the floor no victuals price of the runs pays (highest seen 4.65)
    for months in (0, 6, 12, 17.9):
        assert design.grange_profit(months, 4.65) < 0, months
    # a starving province packs no victuals and sells no surplus
    assert design.grange_profit(0, 20.0, starving=True) == pytest.approx(-design.grange_fixed)


def test_tavern_and_grange_never_pay_at_the_same_store(design: store_lever.Design) -> None:
    for price in PRICES:
        assert design.grange_dig(price) - design.tavern_fill(price) >= 4.0, price          # a quiet band between them
    # the Tavern's controller stops pp_grange_tavern_gap months below the Grange's line (2026-12-17)
    assert design.tavern_sales_cut == 0
    values = (MOD_ROOT / "in_game/common/script_values/pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    assert "pp_tavern_grange_line = { value = pp_grange_line }" in values
    assert "subtract = pp_grange_tavern_gap" in values


def test_ai_gate_passes_where_the_surplus_pays(design: store_lever.Design) -> None:
    # the gate method (Surplus Sales) passes from the line up and fails below the floor
    threshold = _margin_threshold()
    assert all(design.grange_gate_margin(months) >= threshold for months in range(26, 40))
    assert all(design.grange_gate_margin(months) < threshold for months in range(18))


def test_grange_ai_weight_has_no_price_line(design: store_lever.Design) -> None:
    """The Grange's ai_construct_weight is the build rule (pp_grange_ai_weight, pp_grange_build_open): no victuals
    price, no date, no veto on this month's store."""
    text = (ROOT / "blueprints/accepted/buildings/grange.yml").read_text(encoding="utf-8-sig")
    weight = text[text.index("ai_construct_weight"):text.index("# slot 0")]
    assert "add = pp_grange_ai_weight" in weight
    assert "market_price" not in weight and "pp_location_stored_months" not in weight


