"""The Grange on employment (2026-12-17, Jan's design): every staffed level takes 24 food and packs 0.6 victuals, and
the pay of Surplus Sales makes its profit follow the province store and the victuals price. Evaluated offline
(script_eval.py) from script_values/pp_grange_pay.txt.

Profit per level = 0.6 x victuals + Surplus Sales x (1 + pay) - fixed cost. The pay adds 0.3 gold per stored month
above the line (26, never above the store's capacity less a month) and 1.2 per month gained last month, takes today's
victuals price back to its 60-month mean, and removes the sales below the floor (18). The maximum level is the
province's lowest lasting food surplus in levels, never below the levels standing.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import store_lever, stored_food
from prosper_or_perish_constructor.script_eval import ScriptEval

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
EVAL = ScriptEval(MOD_ROOT)
GRANGE = ROOT / "blueprints/accepted/buildings/grange.yml"
BUILT = MOD_ROOT / "in_game/common/building_types/zz_pp_grange.txt"
STATIC = MOD_ROOT / "in_game/common/static_modifiers/pp_grange_pay.txt"
EFFECT = MOD_ROOT / "in_game/common/scripted_effects/pp_grange_pay.txt"
TAVERN_EFFECT = MOD_ROOT / "in_game/common/scripted_effects/pp_tavern_throughput.txt"
CAPS = MOD_ROOT / "in_game/common/script_values/pp_victuals_logistics.txt"

CONS = 50.0          # the province eats 50 food a month


def place(*, months: float = 26.0, cap_months: float = 40.0, price: float = 2.3, mean: float | None = 2.3,
          levels: int = 1, staffing: float = 1.0, change: float = 0.0, balance_avg: float | None = None,
          months_avg: float | None = None, queued: int = 0, kept: float | None = None) -> dict:
    """A province capital with a Grange: store, capacity and change in months of its eating, the victuals price now
    and its kept mean."""
    province = {"game": {"pp_stored_food_province_consumption": CONS, "province_food": months * CONS,
                         "province_max_food": cap_months * CONS},
                "vars": {"pp_tav_store_chg": change * CONS}}
    if balance_avg is not None:
        province["vars"]["pp_gr_bal_avg"] = balance_avg
    if months_avg is not None:
        province["vars"]["pp_gr_mon_avg"] = months_avg
    buildings = {}
    if levels or queued:
        buildings["grange"] = {"level": levels, "queued": queued,
                               "game": {"building_employed_amount": staffing * levels * 0.001,
                                        "building_employment_size_amount": levels * 0.001}}
    variables = {}
    if mean is not None:
        variables["pp_gr_vp"] = mean + 100
    if kept is not None:
        variables["pp_gr_st"] = kept
    return {"game": {"market_access": 1.0}, "modifiers": {}, "buildings": buildings, "province": province,
            "owner": {"vars": {}, "modifiers": {}}, "vars": variables, "prices": {"victuals": price}}


def value(name: str, ctx: dict) -> float:
    return EVAL.value(name, ctx)


def _method(name: str) -> dict[str, float]:
    return store_lever._method(GRANGE.read_text(encoding="utf-8"), name)


def profit(ctx: dict, labour: float = 1.2) -> float:
    """The profit of a level at full staffing as the engine counts it: the recipe at today's prices, Surplus Sales
    scaled by the pay modifier (never below zero)."""
    porters, sales = _method("pp_grange_porters"), _method("pp_grange_surplus_sales")
    return (porters["output"] * ctx["prices"]["victuals"] - porters["manual_labor"] * labour - porters["offset"]
            + sales["output"] * max(0.0, 1 + value("pp_grange_pay_size", ctx)) - sales["offset"])


# --- line and floor -----------------------------------------------------------------------------------------------

def test_line_is_26_months_and_never_above_the_capacity_less_a_month() -> None:
    assert value("pp_grange_line", place(cap_months=40.0)) == 26
    assert value("pp_grange_line", place(cap_months=27.0)) == 26
    assert value("pp_grange_line", place(cap_months=26.0)) == pytest.approx(25.0)
    assert value("pp_grange_line", place(cap_months=12.0)) == pytest.approx(11.0)     # food over a small cap would spill
    assert value("pp_grange_floor", place(cap_months=40.0)) == 18
    assert value("pp_grange_floor", place(cap_months=15.0)) == pytest.approx(13.0)    # a month below the line


def test_the_tavern_stops_three_months_under_the_line() -> None:
    for cap in (40.0, 20.0):
        ctx = place(cap_months=cap)
        assert value("pp_tavern_grange_line", ctx) == pytest.approx(value("pp_grange_line", ctx))
    assert value("pp_grange_tavern_gap", place()) == 3


# --- the pay ------------------------------------------------------------------------------------------------------

def test_recipe_breaks_even_at_the_line_at_the_median_price_and_labour() -> None:
    assert profit(place(months=26.0, price=2.3), labour=1.2) == pytest.approx(0.0, abs=0.03)
    assert profit(place(months=27.0, price=2.3)) > 0 > profit(place(months=25.0, price=2.3))
    # the script's constants are the recipe's numbers
    assert value("pp_grange_sales", place()) == _method("pp_grange_surplus_sales")["output"]
    assert value("pp_grange_victuals_per_level", place()) == _method("pp_grange_porters")["output"]
    built = BUILT.read_text(encoding="utf-8-sig")
    assert re.search(r"^\s*local_monthly_food = -24\s*$", built, re.M)
    assert value("pp_grange_take_per_level", place()) == 24


def test_pay_is_linear_in_the_store_and_the_gain() -> None:
    gold = lambda **kw: value("pp_grange_pay_gold", place(**kw))                      # noqa: E731
    assert gold(months=26.0) == pytest.approx(0.0)
    assert gold(months=28.0) == pytest.approx(0.6)
    assert gold(months=24.0) == pytest.approx(-0.6)
    assert gold(months=26.0, change=0.5) == pytest.approx(0.6)                        # still filling: pays
    assert gold(months=27.0, change=-0.5) == pytest.approx(-0.3)                      # above the line but falling fast
    assert gold(months=48.0, change=1.0) == 3                                         # never more than 3 gold
    assert gold(months=18.0, change=-1.0) == pytest.approx(-3.6)
    # the capacity guard moves the line, the pay follows
    assert gold(months=19.5, cap_months=20.0) == pytest.approx(0.15)


def test_dear_victuals_pack_two_months_deeper_per_gold_on_the_mean_price() -> None:
    # at the runs' 90th percentile (2.97) the Grange works down to 24.7 months, at 3.5 to 23.6, at 0.94 only above 28.7
    for price, stop in ((2.97, 24.66), (3.5, 23.6), (0.94, 28.72)):
        assert profit(place(months=stop + 0.4, price=price, mean=price)) > 0, price
        assert profit(place(months=stop - 0.4, price=price, mean=price)) < 0, price
    # a price step moves nothing at once: today's price is taken back to the kept mean
    calm, spike = place(months=26.5, price=2.3, mean=2.3), place(months=26.5, price=4.0, mean=2.3)
    assert profit(spike) == pytest.approx(profit(calm))
    # until the mean exists today's price counts
    assert value("pp_grange_price_mean", place(price=3.1, mean=None)) == pytest.approx(3.1)


def test_nothing_pays_below_the_floor() -> None:
    assert value("pp_grange_pay_size", place(months=17.9)) == -2
    for price in (0.93, 2.3, 2.97, 4.65, 8.0):
        for months in (0.0, 9.0, 17.9):
            assert profit(place(months=months, price=price, mean=price, change=1.0), labour=1.0) < 0, (price, months)
    # just above the floor only dear victuals pay
    assert profit(place(months=18.5, price=2.3)) < 0


def test_take_follows_staffing() -> None:
    assert value("pp_grange_staffing", place(levels=2, staffing=0.5)) == pytest.approx(0.5)
    assert value("pp_grange_take_food", place(levels=3, staffing=0.5)) == pytest.approx(36.0)
    assert value("pp_grange_take_food", place(levels=1, staffing=1.0)) == pytest.approx(24.0)
    assert value("pp_grange_take_food", place(levels=2, staffing=0.0)) == 0.0
    # 24 food a level is 40 food per victual of the Porters' 0.6, what the Tavern serves per victual
    design = store_lever.load_design(ROOT)
    assert design.grange_food == 24 and design.grange_food / design.grange_victuals == 40
    assert design.tavern_food / design.tavern_victuals == 40


def test_the_model_reads_the_same_stop() -> None:
    design = store_lever.load_design(ROOT)
    assert design.grange_line == 26 and design.grange_floor == 18 and design.grange_pay_per_month == 0.3
    for price in (1.0, 2.3, 2.97, 3.5):
        stop = design.grange_target(price)
        assert profit(place(months=stop + 0.3, price=price, mean=price), labour=1.0) > 0, price
        assert profit(place(months=stop - 0.3, price=price, mean=price), labour=1.0) < 0, price


# --- the maximum level --------------------------------------------------------------------------------------------

def province(avg: float | None, *samples: float, balance: float = 0.0, take: float | None = None) -> dict:
    variables = {f"pp_gr_s{i + 1}": s for i, s in enumerate(samples)}
    if avg is not None:
        variables["pp_gr_sur_avg"] = avg
    if take is not None:
        variables["pp_gr_take"] = take
    return {"game": {"pp_province_food_balance": balance}, "vars": variables}


def test_cap_is_the_lowest_lasting_surplus_in_levels_rounded_up() -> None:
    cap = lambda *a, **kw: value("pp_grange_cap_levels", province(*a, **kw))          # noqa: E731
    assert cap(50.0, 50.0) == 3                               # 50 food a month: two levels and a part
    assert cap(50.0, 50.0, 20.0, 60.0) == 1                   # the lowest of the samples counts
    assert cap(10.0, 50.0, 50.0) == 1                         # ... and the running average
    assert cap(48.0, 48.0) == 2
    assert cap(-5.0, 30.0) == 0                               # a province that loses food has none
    assert cap(1000.0, 1000.0) == 12                          # never more than twelve
    assert cap(None) == 0
    # the surplus is the province's balance with the Granges' own take added back
    assert value("pp_grange_surplus_now", province(None, balance=6.0, take=48.0)) == pytest.approx(54.0)


def test_max_level_never_falls_below_the_levels_standing() -> None:
    caps = CAPS.read_text(encoding="utf-8-sig")
    block = caps[caps.index("grange_max_level = {"):]
    block = block[:block.index("\n}")]
    assert "has_variable = pp_gr_cap" in block and "var:pp_gr_cap" in block
    order = [block.index(part) for part in ("var:pp_gr_cap", "max = {", "location_building_level(building_type:grange)",
                                            "is_province_capital = no")]
    assert order == sorted(order)                              # surplus, upper limit, standing levels, then the site
    assert re.search(r"min = \{ desc = PP_VM_CAP_STANDING value = \"?location_building_level\(building_type:grange\)", block)
    config = json.loads((ROOT / "config/victuals_logistics.json").read_text(encoding="utf-8"))["grange"]
    assert config["maximum"] == value("pp_grange_cap_high", place()) == 12
    assert 1 <= config["start_maximum"] <= 3
    # the four-yearly cull keeps its line; with the standing levels as the cap's floor it only removes a Grange that
    # lost its site (a province capital that moved)
    assert "building = grange max_level = grange_max_level" in (
        MOD_ROOT / "in_game/common/scripted_effects/pp_capacity_culling_effects.txt").read_text(encoding="utf-8-sig")


# --- AI build rule ------------------------------------------------------------------------------------------------

def test_build_rule_reads_the_averaged_store_and_gain() -> None:
    open_ = lambda **kw: value("pp_grange_build_open", place(**kw))                  # noqa: E731
    # a first Grange: the store stood above the line for two years and the gain covers half a level
    assert open_(levels=0, months_avg=26.5, balance_avg=12.0) == 1
    assert open_(levels=0, months_avg=25.0, balance_avg=30.0) == 0       # store not above the line
    assert open_(levels=0, months_avg=26.5, balance_avg=11.0) == 0       # less than half a level of gain
    assert open_(levels=0, months_avg=26.5, balance_avg=12.0, queued=1) == 0
    # a further level only while the standing ones are 90 % staffed or more (the copy the refresh keeps)
    assert open_(levels=1, kept=0.95, months_avg=26.5, balance_avg=20.0) == 1
    assert open_(levels=1, kept=0.6, months_avg=26.5, balance_avg=20.0) == 0
    assert open_(levels=1, months_avg=26.5, balance_avg=20.0) == 0       # not read yet
    # a small store: the capacity guard lowers the bar with the line
    assert open_(levels=0, cap_months=15.0, months_avg=14.5, balance_avg=24.0) == 1
    # no averages yet: closed
    assert open_(levels=0) == 0
    w = value("pp_grange_ai_weight", place(levels=0, months_avg=26.5, balance_avg=18.0))
    assert w == pytest.approx(150 * 18 / 24)


def test_blueprint_weight_vetoes_where_the_rule_is_closed() -> None:
    text = GRANGE.read_text(encoding="utf-8")
    assert "if = { limit = { pp_grange_build_open > 0 } add = pp_grange_ai_weight }" in text
    assert "else = { subtract = 10000 }" in text
    weight = text[text.index("ai_construct_weight"):text.index("# slot 0")]
    assert weight.count("pp_grange_build_open") == 1
    assert "market_price" not in weight and "pp_location_province_food_balance" not in weight


# --- the building -------------------------------------------------------------------------------------------------

def test_no_ramp_no_store_lever_and_the_no_upkeep_mark() -> None:
    config = stored_food.load_config(ROOT / "constructor.toml")
    assert "local_province_food_sales_output_modifier" not in dict(config.low)
    assert "local_province_food_sales_output_modifier" not in dict(config.full)
    built = BUILT.read_text(encoding="utf-8-sig")
    assert not re.search(r"^\s*startup_ramp_target = 1\s*$", built, re.M)
    # a method without an output makes the building an upkeep type: its modifier block (the food it takes) would follow
    # the owner's upkeep slider without the mark
    loose = built[built.index("pp_grange_loose_stores = {"):built.index("pp_grange_pottery_jars = {")]
    assert "no_upkeep = yes" in loose and "produced" not in loose
    # the packing rungs priced to pay (the study's numbers)
    assert _method("pp_grange_pottery_jars")["pottery"] == 0.12
    assert _method("pp_grange_coopered_barrels")["furniture"] == 0.1
    assert _method("pp_grange_tin_cans")["steel"] == 0.085


def test_pay_modifier_moves_surplus_sales_only() -> None:
    static = STATIC.read_text(encoding="utf-8-sig")
    code = "\n".join(line.split("#")[0] for line in static.splitlines())
    assert "local_province_food_sales_output_modifier = 1" in code
    assert code.count("=") == 4                                # the block, game_data, category and the one line
    # only the Grange makes province_food_sales
    makers = [path.name for path in (MOD_ROOT / "in_game/common/building_types").glob("*.txt")
              if "produced = province_food_sales" in path.read_text(encoding="utf-8-sig")]
    assert makers == ["zz_pp_grange.txt"]


def test_refresh_keeps_the_pay_the_averages_and_the_cap() -> None:
    config = stored_food.load_config(ROOT / "constructor.toml")
    assert config.after_refresh == ("pp_tavern_throughput", "pp_payback_province")
    effect = EFFECT.read_text(encoding="utf-8-sig")
    for needed in ("modifier = pp_grange_pay", "remove_location_modifier = pp_grange_pay", "name = pp_gr_vp",
                   "divide = 60", "name = pp_gr_st", "name = pp_gr_cap", "name = pp_gr_take", "name = pp_gr_s5",
                   "name = pp_gr_bal_avg", "name = pp_gr_mon_avg", "name = pp_gr_sur_avg", "divide = var:pp_tav_bal_n"):
        assert needed in effect, needed
    assert "establishment" not in effect and "pp_gr_t " not in effect
    tavern = TAVERN_EFFECT.read_text(encoding="utf-8-sig")     # the Tavern's first refresh starts the averages over
    for name in ("pp_gr_bal_avg", "pp_gr_mon_avg", "pp_gr_sur_avg"):
        assert f"remove_variable = {name}" in tavern
    assert "pp_grange_pay = yes" in tavern and "pp_grange_pay_location = yes" in tavern
    # nothing of the throughput Grange is left in the mod's script
    for folder in ("script_values", "scripted_effects", "static_modifiers", "scripted_guis"):
        for path in (MOD_ROOT / "in_game/common" / folder).glob("*.txt"):
            text = path.read_text(encoding="utf-8-sig")
            for gone in ("pp_grange_service", "pp_grange_take ", "pp_grange_target", "pp_gr_on", "pp_grange_throughput"):
                assert gone not in text, (path.name, gone)
