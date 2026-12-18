"""Slider demand (branch slider-demand): the generated files follow config/slider_demand.toml and the game's defines."""

from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import slider_demand

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"


def test_generated_files_are_current_and_clean() -> None:
    result = slider_demand.apply(REPO, PROJECT, MOD, write=False)
    assert not result.problems, result.problems
    assert not result.files_changed, f"run `uv run ppc slider-demand apply`: {result.files_changed}"


def test_every_basket_is_one_gold_at_default_prices() -> None:
    config = slider_demand.load_config(REPO)
    prices = slider_demand.engine_prices(REPO, PROJECT)
    units, problems = slider_demand.basket_units(config, prices)
    assert not problems, problems
    for name, goods in units.items():
        gold = sum(amount * prices[good] for good, amount in goods.items())
        assert abs(gold - 1.0) < 0.001, (name, gold)


def test_each_market_record_applies_once_a_month() -> None:
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    assert "months = 1 }" in effects and "months = 2" not in effects
    assert "remove_temporary_demand" not in effects  # it would delete every country's record in the market


def test_the_goods_gold_is_spread_over_the_proximity_sources() -> None:
    """Each proximity source buys its share (its strength / the country's total) in its own market, the basket of its own sub-continent. The sources are kept on the country: rebuilt every
    month for players, once a year for the AI, when the capital moves and when a source changed hands; the capital
    stands in for a country without one."""
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    on_action = (MOD / slider_demand.ON_ACTION).read_text(encoding="utf-8-sig")
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    country = effects[effects.index("pp_slider_demand_country = {"):effects.index("pp_slider_demand_sources = {")]
    assert "every_in_list = {\n\t\tvariable = pp_sd_sources" in country
    assert '"prev.variable_map(pp_sd_weights|scope:pp_sd_source)"' in country and "prev.var:pp_sd_weight_total" in country
    assert "capital.market.location" not in country and "\t\tmarket.location ?= {" in country
    assert "multiply = local_var:pp_sd_f" in country
    assert "is_ai = no" in country and "NOT = { owner ?= scope:pp_sd_country }" in country
    assert "set_local_variable = { name = pp_sd_court_here value = pp_sd_court_variant_here }" in country
    assert "pp_sd_court_variant_here = {" in values and "\tif = { limit = { OR = { sub_continent ?= " in values
    sources = effects[effects.index("pp_slider_demand_sources = {"):]
    assert "limit = { modifier:local_proximity_source > 0 }" in sources and "capital ?= {" in sources
    for hook in ("yearly_country_pulse = {", "on_capital_moved = {", "monthly_country_pulse = {"):
        assert hook in on_action
    assert on_action.count("pp_slider_demand_sources = yes") == 2


def test_stability_is_measured_from_what_the_slider_gave_last_month() -> None:
    """The stability slider is not readable from script (only the interface sees it), so its bill comes from a
    measurement: this month's stability - last month's - investment - decay, / the most
    the slider gives a month (the game's define); outside that range the last reading stays; at the top the slider
    only covers the drain. The bill then follows the engine's rule like the court's, with the game's expense factor."""
    config = slider_demand.load_config(REPO)
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    k = slider_demand.engine_constants(config, game_root(vanilla_root(REPO, PROJECT)), MOD)
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    bill = values[values.index("pp_sd_stab_bill_value = {"):]
    bill = bill[:bill.index("\n}\n")]
    assert f"multiply = {slider_demand._fmt(k['stability_expense'])}" in bill and "var:pp_sd_stab_slider" in bill
    assert "modifier:stability_cost_efficiency min = -0.5 add = 1" in bill
    measure = effects[effects.index("pp_slider_demand_measure_stability = {"):]
    invest = slider_demand._fmt(k["stability_invest"])
    assert f"divide = {invest} min = 0 max = 1" in measure and "subtract = modifier:stability_investment" in measure
    assert "set_variable = { name = pp_sd_last_stability value = stability }" in measure
    country = effects[effects.index("pp_slider_demand_country = {"):]
    assert country.index("pp_slider_demand_measure_stability = yes") < country.index("pp_sd_stab_bill_value")
    assert "name = pp_sd_stability add = { value = scope:pp_sd_country.var:pp_sd_stab_goods" in effects
