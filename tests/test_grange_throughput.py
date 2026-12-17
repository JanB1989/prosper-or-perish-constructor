"""The throughput Grange (2026-12-16, Jan's design): a controller holds a full province store at the Grange target,
the Tavern's way, evaluated offline (script_eval.py) from script_values/pp_grange_throughput.txt.

Target: 49 - 10.4 x the averaged victuals price stored months, between 18 and 26 (25 at the runs' median price 2.30,
18 at their 90th percentile 2.97), a player's months instead where set, never above the store's capacity less a month.
Step: half of (the months above the target / 12 + the months gained last month), in throughput of the Granges here,
at most 10 % a month. The recipe keeps a working Grange in profit at any victuals price, so the engine's full-staffing
check never fires.
"""

from __future__ import annotations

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
STATIC = MOD_ROOT / "in_game/common/static_modifiers/pp_grange_throughput.txt"
EFFECT = MOD_ROOT / "in_game/common/scripted_effects/pp_grange_throughput.txt"
TAVERN_EFFECT = MOD_ROOT / "in_game/common/scripted_effects/pp_tavern_throughput.txt"

CONS = 50.0          # the province eats 50 food a month


def place(*, months: float = 25.0, cap_months: float = 40.0, price: float = 2.3, levels: int = 1,
          throughput: float = 0.5, change: float = 0.0, owner_target: float | None = None,
          balance_avg: float | None = None, months_avg: float | None = None, queued: int = 0) -> dict:
    """A province capital with a Grange: store, capacity and change in months of its eating, the averaged price."""
    province = {"game": {"pp_stored_food_province_consumption": CONS, "province_food": months * CONS,
                         "province_max_food": cap_months * CONS},
                "vars": {"pp_tav_store_chg": change * CONS}}
    if balance_avg is not None:
        province["vars"]["pp_gr_bal_avg"] = balance_avg
    if months_avg is not None:
        province["vars"]["pp_gr_mon_avg"] = months_avg
    owner = {"vars": {}, "modifiers": {}}
    if owner_target is not None:
        owner["vars"]["pp_grange_target_months"] = owner_target + 100
    buildings = {"grange": {"level": levels, "queued": queued}} if levels or queued else {}
    return {"game": {"market_access": 1.0}, "modifiers": {}, "buildings": buildings, "province": province,
            "owner": owner, "vars": {"pp_gr_vp": price + 100, "pp_gr_t": throughput + 100},
            "prices": {"victuals": price}}


def value(name: str, ctx: dict) -> float:
    return EVAL.value(name, ctx)


# --- target -------------------------------------------------------------------------------------------------------

def test_target_is_25_at_the_median_price_and_18_at_the_90th_percentile() -> None:
    assert value("pp_grange_target_eff", place(price=2.30)) == pytest.approx(25.08)
    assert value("pp_grange_target_eff", place(price=2.97)) == pytest.approx(18.112)
    assert value("pp_grange_target_eff", place(price=1.0)) == 26          # never above 26
    assert value("pp_grange_target_eff", place(price=4.0)) == 18          # never below 18
    targets = [value("pp_grange_target_eff", place(price=p / 10)) for p in range(5, 50)]
    assert targets == sorted(targets, reverse=True)                        # dearer victuals: fewer months
    # the averaged price, not today's (the variable the controller keeps); today's only until it exists
    ctx = place(price=2.30)
    ctx["prices"]["victuals"] = 3.5
    assert value("pp_grange_target_eff", ctx) == pytest.approx(25.08)
    del ctx["vars"]["pp_gr_vp"]
    assert value("pp_grange_target_eff", ctx) == 18


def test_the_model_reads_the_same_target() -> None:
    design = store_lever.load_design(ROOT)
    for price in (1.0, 2.0, 2.3, 2.6, 2.97, 3.5):
        assert design.grange_target(price) == pytest.approx(value("pp_grange_target_eff", place(price=price))), price


def test_capacity_guard_keeps_the_target_a_month_under_the_cap() -> None:
    assert value("pp_grange_target_eff", place(price=2.3, cap_months=20.0)) == pytest.approx(19.0)
    assert value("pp_grange_target_eff", place(price=2.3, cap_months=26.0)) == pytest.approx(25.0)
    assert value("pp_grange_target_eff", place(price=2.3, cap_months=30.0)) == pytest.approx(25.08)
    # it may go below 18: food over a small cap would spill, so it is packed
    assert value("pp_grange_target_eff", place(price=2.3, cap_months=12.0)) == pytest.approx(11.0)


def test_a_player_sets_the_target_in_months() -> None:
    assert value("pp_grange_target_eff", place(price=2.3, owner_target=20)) == pytest.approx(20)
    assert value("pp_grange_target_eff", place(price=1.0, owner_target=14)) == pytest.approx(14)
    assert value("pp_grange_target_eff", place(price=2.3, owner_target=5)) == pytest.approx(12)       # floor 12
    assert value("pp_grange_target_eff", place(price=2.3, owner_target=30)) == pytest.approx(26)
    assert value("pp_grange_target_eff", place(price=2.3, owner_target=22, cap_months=18)) == pytest.approx(17)
    country = {"vars": {}, "modifiers": {}}
    assert EVAL.value("pp_grange_country_target", country) == 25                                      # the default


def test_the_tavern_fills_to_a_month_under_the_grange_target() -> None:
    for price in (1.0, 2.3, 3.5):
        ctx = place(price=price)
        assert value("pp_tavern_grange_line", ctx) == pytest.approx(value("pp_grange_target_eff", ctx))


# --- step law -----------------------------------------------------------------------------------------------------

def _law(months: float, target: float, change: float, levels: int) -> float:
    step = 0.5 * ((max(-12, min(12, months - target))) / 12 + change) * CONS / (24 * levels)
    return max(-0.1, min(0.1, step))


@pytest.mark.parametrize("months,change,levels", [
    (25.08, 0.0, 1), (26.0, 0.0, 1), (24.0, 0.0, 1), (30.0, -0.2, 1), (26.0, 0.1, 2), (20.0, 0.3, 1), (40.0, 0.0, 3),
    (25.5, -0.05, 1),
])
def test_step_is_the_tavern_law(months: float, change: float, levels: int) -> None:
    ctx = place(months=months, change=change, levels=levels, price=2.3)
    assert value("pp_grange_step", ctx) == pytest.approx(_law(months, 25.08, change, levels))


def test_step_is_zero_on_a_flat_store_at_the_target_and_bounded() -> None:
    assert value("pp_grange_step", place(months=25.08, change=0.0)) == pytest.approx(0.0, abs=1e-9)
    assert value("pp_grange_step", place(months=48.0, change=1.0)) == pytest.approx(0.1)
    assert value("pp_grange_step", place(months=0.0, change=-1.0)) == pytest.approx(-0.1)
    # above the target and still gaining: pack more; above it but already falling fast: pack less
    assert value("pp_grange_step", place(months=26.0, change=0.2)) > 0
    assert value("pp_grange_step", place(months=26.0, change=-0.5)) < 0


def test_take_follows_the_controllers_throughput() -> None:
    assert value("pp_grange_take_food", place(levels=3, throughput=0.5)) == pytest.approx(36.0)
    assert value("pp_grange_take_food", place(levels=1, throughput=1.0)) == pytest.approx(24.0)
    ctx = place(levels=2)
    del ctx["vars"]["pp_gr_t"]
    assert value("pp_grange_take_food", ctx) == 0.0
    # 24 food a level at full throughput is 40 food per victual of the Porters' 0.6, what the Tavern serves per victual
    design = store_lever.load_design(ROOT)
    assert design.grange_food == 24 and design.grange_food / design.grange_victuals == 40
    assert design.tavern_food / design.tavern_victuals == 40


def test_service_size_asks_the_engine_for_the_step() -> None:
    ctx = place(months=27.0, change=0.0)
    ctx["game"]["market_access"] = 0.5
    base = value("pp_tavern_base_speed", ctx)
    assert base == pytest.approx(0.5)
    assert base * (1 + value("pp_grange_service_size", ctx)) == pytest.approx(value("pp_grange_step", ctx))


# --- AI build rule ------------------------------------------------------------------------------------------------

def test_build_rule_reads_the_averaged_store_and_gain() -> None:
    open_ = lambda **kw: value("pp_grange_build_open", place(**kw))                  # noqa: E731
    # a first Grange: the store stood above the target for two years and the gain covers half a level
    assert open_(levels=0, months_avg=26.0, balance_avg=12.0) == 1
    assert open_(levels=0, months_avg=24.0, balance_avg=30.0) == 0       # store not above the target
    assert open_(levels=0, months_avg=26.0, balance_avg=11.0) == 0       # less than half a level of gain
    assert open_(levels=0, months_avg=26.0, balance_avg=12.0, queued=1) == 0
    # a further level only while the standing ones run at 90 % or more
    assert open_(levels=1, throughput=0.95, months_avg=26.0, balance_avg=20.0) == 1
    assert open_(levels=1, throughput=0.6, months_avg=26.0, balance_avg=20.0) == 0
    # a small store: the capacity guard lowers the bar with the target
    assert open_(levels=0, cap_months=15.0, months_avg=14.5, balance_avg=24.0) == 1
    # no averages yet: closed
    assert open_(levels=0) == 0
    w = value("pp_grange_ai_weight", place(levels=0, months_avg=26.0, balance_avg=18.0))
    assert w == pytest.approx(150 * 18 / 24)


def test_blueprint_weight_vetoes_where_the_rule_is_closed() -> None:
    text = GRANGE.read_text(encoding="utf-8")
    # the rule is read once (2026-12-17): open -> the weight, closed -> a flat -10000, as open x weight - (1 - open) x 10000
    assert "if = { limit = { pp_grange_build_open > 0 } add = pp_grange_ai_weight }" in text
    assert "else = { subtract = 10000 }" in text
    weight = text[text.index("ai_construct_weight"):text.index("# slot 0")]
    assert weight.count("pp_grange_build_open") == 1
    weight = text[text.index("ai_construct_weight"):text.index("# slot 0")]
    assert "market_price" not in weight and "pp_location_province_food_balance" not in weight


# --- recipe -------------------------------------------------------------------------------------------------------

def _method(name: str) -> dict[str, float]:
    return store_lever._method(GRANGE.read_text(encoding="utf-8"), name)


def test_profit_at_full_throughput_never_negative() -> None:
    """The engine's full-staffing check is scaled by throughput on both sides: the sign at full throughput is the sign
    at any throughput. Lowest victuals price of the runs 16.12. 04:49 / 16.12. 15:10 0.944 (the floor 0.93), dearest
    labour 2.72; dummy goods at their 1 gold floor."""
    porters, sales = _method("pp_grange_porters"), _method("pp_grange_surplus_sales")
    for victuals in (0.93, 0.944, 1.5, 2.3, 4.65):
        for labour in (1.0, 1.23, 1.85, 2.72):
            profit = (porters["output"] * victuals - porters["manual_labor"] * labour - porters["offset"]
                      + sales["output"] - sales["offset"])
            assert profit > 0, (victuals, labour)
    # and the AI's gate passes at every store: the weight alone decides where a Grange goes
    assert sales["output"] / sales["offset"] > 1.05


def test_no_store_lever_and_no_food_line_on_the_grange() -> None:
    config = stored_food.load_config(ROOT / "constructor.toml")
    assert "local_province_food_sales_output_modifier" not in dict(config.low)
    assert "local_province_food_sales_output_modifier" not in dict(config.full)
    built = BUILT.read_text(encoding="utf-8-sig")
    code = "\n".join(line.split("#")[0] for line in built.splitlines())
    assert "local_monthly_food" not in code                    # the take is the controller's location modifier
    assert re.search(r"^\s*startup_ramp_target = 1\s*$", built, re.M)
    # the packing rungs priced to pay (the study's numbers)
    assert _method("pp_grange_pottery_jars")["pottery"] == 0.12
    assert _method("pp_grange_coopered_barrels")["furniture"] == 0.1
    assert _method("pp_grange_tin_cans")["steel"] == 0.085


def test_establishment_speed_line_names_the_granges_first_output_good() -> None:
    """The engine reads local_<good>_establishment_speed of the first method with an output: Pottery Jars (victuals)."""
    static = STATIC.read_text(encoding="utf-8-sig")
    block = static[static.index("pp_grange_service = {"):static.index("pp_grange_take = {")]
    assert "local_victuals_establishment_speed = 1" in block
    built = BUILT.read_text(encoding="utf-8-sig")
    first = re.search(r"produced = (\w+)", built)
    assert first and first.group(1) == "victuals"


def test_controller_runs_from_the_store_refresh_and_keeps_the_averages() -> None:
    config = stored_food.load_config(ROOT / "constructor.toml")
    assert config.after_refresh == ("pp_tavern_throughput", "pp_grange_throughput", "pp_payback_province")
    effect = EFFECT.read_text(encoding="utf-8-sig")
    for needed in ("modifier = pp_grange_service", "modifier = pp_grange_take", "pp_gr_vp", "pp_gr_t",
                   "controller ?= owner", "remove_location_modifier = pp_grange_take"):
        assert needed in effect, needed
    assert "name = pp_gr_bal_avg" in effect and "name = pp_gr_mon_avg" in effect and "divide = var:pp_tav_bal_n" in effect
    tavern = TAVERN_EFFECT.read_text(encoding="utf-8-sig")     # the Tavern's first refresh starts them over
    assert "remove_variable = pp_gr_bal_avg" in tavern and "remove_variable = pp_gr_mon_avg" in tavern
