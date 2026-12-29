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


def test_the_goods_gold_is_split_over_the_proximity_sources() -> None:
    """Each proximity source buys its share (its strength / the country's total) of the country's own baskets in its own
    market. The sources are kept on the country: rebuilt every month for players, once a year for the AI, when the capital
    moves and when a source changed hands; the capital stands in for a country without one."""
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    on_action = (MOD / slider_demand.ON_ACTION).read_text(encoding="utf-8-sig")
    country = effects[effects.index("pp_slider_demand_country = {"):effects.index("pp_slider_demand_sources = {")]
    assert "every_in_list = {\n\t\tvariable = pp_sd_sources" in country
    assert '"prev.variable_map(pp_sd_weights|scope:pp_sd_source)" divide = prev.var:pp_sd_weight_total' in country
    assert "capital.market.location" not in country and "\t\tmarket.location ?= {" in country
    assert "is_ai = no" in country and "NOT = { owner ?= scope:pp_sd_country }" in country
    for index, variant in enumerate(slider_demand.COURT_VARIANTS, start=1):
        assert f"scope:pp_sd_country.var:pp_sd_court_variant = {index} }}" in country   # the country's basket, not the source's
        assert (f"name = pp_sd_court_{variant} add = {{ value = scope:pp_sd_country.var:pp_sd_court_goods "
                "multiply = local_var:pp_sd_f }") in country
    sources = effects[effects.index("pp_slider_demand_sources = {"):]
    assert "limit = { modifier:local_proximity_source > 0 }" in sources and "capital ?= {" in sources
    for hook in ("yearly_country_pulse = {", "on_capital_moved = {", "monthly_country_pulse = {"):
        assert hook in on_action
    assert on_action.count("pp_slider_demand_sources = yes") == 2
