"""The figures of the player's tooltip on the slider goods (slider_demand_view.py): which markets, how much, at what price."""

from __future__ import annotations

import re
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_text
from prosper_or_perish_constructor import slider_demand, slider_demand_view

REPO = Path(__file__).resolve().parents[1]
MOD = REPO / "mod" / "pp"
SHORTS = [slider_demand.SHORT[slider] for slider in slider_demand.SLIDERS]


def _view() -> str:
    return (MOD / slider_demand_view.EFFECTS).read_text(encoding="utf-8-sig")


def test_the_file_is_current_and_reads_as_script() -> None:
    text = _view()
    assert text == slider_demand_view.render_effects(), "run `uv run ppc slider-demand apply`"
    assert [entry.key for entry in parse_text(text).entries] == [slider_demand_view.EFFECT]


def test_only_played_countries_get_them_once_a_month() -> None:
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    assert effects.count(slider_demand_view.EFFECT) == 1
    country = effects[effects.index("pp_slider_demand_country = {"):]
    country = country[:country.index("\n}\n")]
    assert country.endswith(slider_demand_view.CALL)   # last: the goods gold, the sources and the court's basket are set
    assert "limit = { is_ai = no }" in slider_demand_view.CALL


def test_the_sources_of_one_market_are_one_row() -> None:
    """Strengths add up on the market's centre location; the location keeps nothing (two players can share a market)."""
    text = _view()
    assert 'variable = pp_sd_sources' in text and '"prev.variable_map(pp_sd_weights|scope:pp_sdv_source)"' in text
    assert "limit = { has_variable = pp_sdv_strength }" in text and "change_variable = { name = pp_sdv_strength add = local_var:pp_sdv_w }" in text
    assert text.count("remove_variable = pp_sdv_strength") == 1 and text.count("clear_variable_list = pp_sdv_found") == 2
    assert "pp_sd_weight_total" not in text   # the stored total can be older than the list


def test_a_country_without_a_source_buys_in_its_capitals_market() -> None:
    text = _view()
    fallback = text[text.index("\telse = {\n\t\t# no source"):text.index("# the markets, largest share first")]
    assert "limit = { has_variable_list = pp_sd_sources }" in text and "capital.market.location ?= {" in fallback
    assert "name = pp_sdv_total value = 1" in fallback and "name = pp_sdv_strength value = 1" in fallback


def test_shares_prices_and_amounts() -> None:
    """Largest share first; the price level is the same script value the pass buys at; the amount is gold / that price."""
    text = _view()
    rows = text[text.index("ordered_in_list = {"):]
    assert "order_by = { value = var:pp_sdv_strength }" in rows
    assert "name = pp_sdv_f value = { value = var:pp_sdv_strength divide = local_var:pp_sdv_total }" in rows
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    prices = re.findall(r"value = (pp_sd_price_\w+)", rows)
    assert prices == [f"pp_sd_price_{name}" for name in slider_demand.basket_names(slider_demand.load_config(REPO))]
    assert all(f"\n{price} = {{" in values for price in prices)
    for index, variant in enumerate(slider_demand.COURT_VARIANTS, start=1):
        assert (f"var:pp_sd_court_variant = {index} }} set_local_variable = {{ name = pp_sdv_court_p "
                f"value = pp_sd_price_court_{variant} }}") in rows
    for short in SHORTS:
        assert f"name = pp_sdv_{short}_d value = {{ value = local_var:pp_sdv_{short}_p subtract = 1 }}" in rows
        assert (f"name = pp_sdv_{short}_units add = {{ value = var:pp_sd_{short}_goods multiply = local_var:pp_sdv_f "
                f"divide = local_var:pp_sdv_{short}_p }}") in rows
        assert text.index(f"set_variable = {{ name = pp_sdv_{short}_units value = 0 }}") < text.index("ordered_in_list")
