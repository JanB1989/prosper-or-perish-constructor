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
    assert "add = { value = scope:pp_sd_country.var:pp_sd_stab_goods multiply = local_var:pp_sd_f }" in effects


def test_every_slider_buys_the_basket_of_the_sources_sub_continent() -> None:
    """Regions: each slider names its basket per sub-continent (the rest buy
    the default); each source picks its basket by its own sub-continent (pp_sd_<slider>_variant_here), the budget
    card by the capital's (pp_sd_<slider>_variant_value), both numbered in the config's order. Every basket is bought
    by one slider only, and every name is a real sub-continent."""
    config = slider_demand.load_config(REPO)
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    seen: set[str] = set()
    for slider in slider_demand.SLIDERS:
        sh = slider_demand.SHORT[slider]
        names = slider_demand.slider_baskets(config, slider)
        assert not seen & set(names)
        seen |= set(names)
        regions = slider_demand.slider_regions(config, slider)
        assert set(regions) <= slider_demand.SUB_CONTINENTS
        for index, name in enumerate(names[1:], start=2):
            for region in (r for r, n in regions.items() if n == name):
                assert f"capital.sub_continent ?= sub_continent:{region}" in values
                here = values[values.index(f"pp_sd_{sh}_variant_here = {{"):]
                here = here[:here.index("\n}\n")]
                assert f" sub_continent ?= sub_continent:{region}" in here
        source = "pp_sd_court_reg_goods" if slider == "court" else f"pp_sd_{sh}_goods"
        for index, name in enumerate(names, start=1):
            assert f"local_var:pp_sd_{sh}_here = {index} }}" in effects
            assert f"name = pp_sd_{name} add = {{ value = scope:pp_sd_country.var:{source} multiply = local_var:pp_sd_f }}" in effects


def test_the_court_splits_its_goods_between_the_regional_and_the_religion_basket() -> None:
    """Religion: religion_share of the court's goods gold buys the basket
    of the country's religion group, the rest the regional basket; a group without a basket buys the regional basket
    alone. The goods gold itself does not change."""
    config = slider_demand.load_config(REPO)
    share = slider_demand.religion_share(config)
    baskets = slider_demand.religion_baskets(config)
    assert baskets and 0 < share < 1
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    assert f"pp_sd_court_rel_share_value = {slider_demand._fmt(share)}" in values
    assert "value = { value = var:pp_sd_court_goods multiply = pp_sd_court_rel_share_value }" in effects
    assert "value = { value = var:pp_sd_court_goods subtract = var:pp_sd_court_rel_goods }" in effects
    for index, basket in enumerate(baskets, start=1):
        assert f"scope:pp_sd_country.var:pp_sd_court_rel = {index} }}" in effects
        assert f"name = pp_sd_{basket} add = {{ value = scope:pp_sd_country.var:pp_sd_court_rel_goods" in effects
    for group, basket in config["sliders"]["court"]["religions"].items():
        assert f"religion.group ?= religion_group:{group}" in values and basket in baskets


def test_the_baskets_mix_the_sourced_and_the_regional_baskets() -> None:
    """Every basket is its [mix]: sourced shares and regional goods weights at the default prices, weights summing
    to 1. The court's regional half leaves the table out (`:nofood`): its religion half buys bread, wine and oil."""
    config = slider_demand.load_config(REPO)
    prices = slider_demand.engine_prices(REPO, PROJECT)
    shares, problems = slider_demand.basket_shares(config, prices)
    assert not problems, problems
    food = set(config["general"]["food_goods"])
    for name, goods in shares.items():
        assert abs(sum(goods.values()) - 1) < 1e-9, name
        if name in slider_demand.slider_baskets(config, "court"):
            # the household half brings no food: what food there is is a regional luxury (cocoa at an American court)
            household = [s for s in config["mix"][name] if s.endswith(":nofood")]
            assert household, name
            regional_sources = [s for s in config["mix"][name] if s.startswith("regional.")]
            regional = {g for s in regional_sources for g in config["regional"][s.removeprefix("regional.")]}
            assert food & set(goods) <= regional, name
    weights = config["regional"]["court_we"]
    gold = {g: float(w) * prices[g] for g, w in weights.items()}
    mix = {s: float(w) for s, w in config["mix"]["court_we"].items()}
    for good, g in gold.items():
        assert shares["court_we"][good] >= mix["regional.court_we"] * g / sum(gold.values()) - 1e-9


def test_every_religion_group_of_the_config_exists() -> None:
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    groups = slider_demand.religion_groups(game_root(vanilla_root(REPO, PROJECT)), MOD)
    if not groups:
        import pytest

        pytest.skip("no religion groups found (no vanilla game files)")
    assert set(slider_demand.load_config(REPO)["sliders"]["court"]["religions"]) <= groups


def test_all_of_the_bill_buys_goods_less_for_big_spenders() -> None:
    """Every slider's whole bill buys goods (the engine takes the gold either way). Above the baseline each doubling of
    a slider's bill buys loss_per_doubling less per gold (x0.75): the power is
    log(1 - loss) / log(1/2), so 2 x baseline buys 1.5 x baseline of goods."""
    import math

    config = slider_demand.load_config(REPO)
    for slider in slider_demand.SLIDERS:
        assert config["sliders"][slider]["goods_share"] == 1, slider
    base, power = slider_demand.spending_scale(config)
    loss = config["spending"]["loss_per_doubling"]
    assert base == config["spending"]["baseline"] and 0 < loss < 1
    assert math.isclose(0.5 ** power, 1 - loss, rel_tol=1e-4)
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    for sh in slider_demand.SHORT.values():
        scaled = (f"set_variable = {{ name = pp_sd_{sh}_share value = {{ value = pp_sd_{sh}_share_value multiply = {{ value = "
                  f"{slider_demand._fmt(base)} divide = {{ value = var:pp_sd_{sh}_bill min = {slider_demand._fmt(base)} }} "
                  f"pow = {slider_demand._fmt(power)} }} }} }}")
        assert scaled in effects, sh
        assert f"set_variable = {{ name = pp_sd_{sh}_goods value = {{ value = var:pp_sd_{sh}_bill multiply = var:pp_sd_{sh}_share }} }}" in effects


def test_each_market_buys_at_its_own_prices() -> None:
    """Prices: a basket's gold buys gold / its price in that market (the basket
    at the market's prices, 1 at default prices), so dear goods buy fewer units. The total is left holding the units
    (in default-price gold), what the run report reads."""
    config = slider_demand.load_config(REPO)
    prices = slider_demand.engine_prices(REPO, PROJECT)
    units, _ = slider_demand.basket_units(config, prices)
    values = (MOD / slider_demand.SHARES).read_text(encoding="utf-8-sig")
    effects = (MOD / slider_demand.EFFECTS).read_text(encoding="utf-8-sig")
    floor = slider_demand._fmt(slider_demand.PRICE_FLOOR)
    for name, goods in units.items():
        price = values[values.index(f"pp_sd_price_{name} = {{"):]
        price = price[:price.index("\n}\n")]
        assert sorted(price.count(f"market.market_price(goods:{g})") for g in goods) == [1] * len(goods), name
        assert abs(sum(a * prices[g] for g, a in goods.items()) - 1) < 0.001, name   # 1 at default prices
        assert (f"set_variable = {{ name = pp_sd_{name} value = {{ value = var:pp_sd_{name} divide = "
                f"{{ value = pp_sd_price_{name} min = {floor} }} }} }}") in effects
    world = effects[:effects.index("pp_slider_demand_country = {")]
    assert world.index("pp_slider_demand_country = yes") < world.index("divide = { value = pp_sd_price_")
