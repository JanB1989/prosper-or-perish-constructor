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
