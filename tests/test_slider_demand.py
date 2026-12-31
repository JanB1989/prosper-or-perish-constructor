"""Slider demand (branch slider-demand): the generated files follow config/slider_demand.toml and the game's defines."""

from __future__ import annotations

import re
from decimal import Decimal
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
    """Each proximity source buys its share (its strength / the sum over the list itself) of the country's own baskets in
    its own market. The sources are looked up every month for players, once a year for the AI, when the capital moves and
    when a source changed hands. A country whose only source is its capital keeps no list and buys in the capital's market."""
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    on_action = (MOD / slider_demand.ON_ACTION).read_text(encoding="utf-8-sig")
    country = effects[effects.index("pp_slider_demand_country = {"):effects.index("pp_slider_demand_sources = {")]
    split, direct = country[country.index("limit = { has_variable_list = pp_sd_sources }"):].split("\telse = {\n\t\tcapital.market.location ?= {")
    assert '"prev.variable_map(pp_sd_weights|scope:pp_sd_source)" divide = local_var:pp_sd_total' in split
    assert split.count("every_in_list = {") == 2 and "\t\t\tmarket.location ?= {" in split
    assert "pp_sd_weight_total" not in effects   # a stored total goes stale when a listed source is lost
    assert "is_ai = no" in country and "NOT = { owner ?= scope:pp_sd_country }" in country
    for index, variant in enumerate(slider_demand.COURT_VARIANTS, start=1):
        for body in (split, direct):   # the country's basket, not the source's
            assert body.count(f"scope:pp_sd_country.var:pp_sd_court_variant = {index} }}") == 1
        assert (f"name = pp_sd_in_court_{variant} add = {{ value = scope:pp_sd_country.var:pp_sd_court_goods "
                "multiply = local_var:pp_sd_f }") in split
        assert f"name = pp_sd_in_court_{variant} add = scope:pp_sd_country.var:pp_sd_court_goods }}" in direct
    assert "local_var:pp_sd_f" not in direct
    sources = effects[effects.index("pp_slider_demand_sources = {"):]
    assert "limit = { modifier:local_proximity_source > 0 }" in sources and "is_capital = no" in sources
    assert sources.index("clear_variable_list = pp_sd_sources") < sources.index("any_owned_location = {")
    for hook in ("yearly_country_pulse = {", "on_capital_moved = {", "monthly_country_pulse = {"):
        assert hook in on_action
    assert on_action.count("pp_slider_demand_sources = yes") == 2


def test_each_market_buys_at_its_own_prices() -> None:
    """A basket's gold buys gold / the basket's price in that market. That price is exactly 1 at default prices, so there
    the pass asks for what a plain goods gold would."""
    config = slider_demand.load_config(REPO)
    prices = slider_demand.engine_prices(REPO, PROJECT)
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    line = re.compile(r'add = \{ value = "market\.market_price\(goods:(\w+)\)" divide = ([\d.]+) multiply = ([\d.]+) \}')
    for name in slider_demand.basket_names(config):
        price = values[values.index(f"pp_sd_price_{name} = {{"):]
        terms = line.findall(price[:price.index("\n}\n")])
        assert {good: float(share) for good, _, share in terms} == config["baskets"][name], name
        assert all(Decimal(default) == Decimal(str(prices[good])) for good, default, _ in terms), name
        assert sum(Decimal(share) for _, _, share in terms) == 1, name
        assert f"value = {{ value = var:pp_sd_in_{name} divide = pp_sd_price_{name} }}" in effects
    world = effects[:effects.index("pp_slider_demand_country = {")]
    assert world.index("pp_slider_demand_country = yes") < world.index("divide = pp_sd_price_")


def test_a_market_never_jumps() -> None:
    """A market's demand closes a twelfth of the gap to what the countries ask for each month (Jan: a delay is fine, jumps
    are not). Only the first month of a game starts at the full figure; what nobody buys any more fades out. The kept
    figure is what the market is asked for (the run report reads it), the month's gold is gone when the pass ends."""
    config = slider_demand.load_config(REPO)
    assert config["general"]["smoothing_months"] == 12
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    world = effects[:effects.index("pp_slider_demand_country = {")]
    for name in slider_demand.basket_names(config):
        now, new = f"pp_sd_{name}", f"pp_sd_in_{name}"
        assert f"change_variable = {{ name = {now} add = {{ value = local_var:pp_sd_to subtract = var:{now} divide = 12 }} }}" in world
        assert (f"limit = {{ has_global_variable = pp_sd_started }} set_variable = {{ name = {now} "
                "value = { value = local_var:pp_sd_to divide = 12 } }") in world
        assert f"save_temporary_scope_value_as = {{ name = pp_sd_v value = var:{now} }}" in world
        assert world.count(f"remove_variable = {new}\n") == 1 and f"location = {{ remove_variable = {now} }}" in world
        assert f"name = {now} " not in effects[len(world):]   # the countries bring gold, only the market moves its demand
    assert world.index("set_global_variable = { name = pp_sd_started") > world.rindex("add_temporary_demand")
