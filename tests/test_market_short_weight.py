"""[market_short_weight] -> every producer's main good and its short-market term (market_short_weight.py); the term is
written by construct_weight.py (tests/test_construct_weight.py)."""

from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import market_short_weight as msw
from prosper_or_perish_constructor.construct_weight import Ledger
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
CONFIG = msw.Config(amount=20, demand_floor=1, tax_base_full=2000, not_goods=frozenset({"offset", "logistics", "local_food"}))
PRICES = {"iron": 3.0, "dyes": 8.0, "tools": 6.0}


def method(name: str, produced: str | None, output: float) -> msw.Method:
    return msw.Method(name, produced, output)


def test_built_mod_names_every_producer_by_its_main_good() -> None:
    result = msw.main_goods(PROJECT, MOD, vanilla_root(ROOT, PROJECT))
    assert result.producers > 200
    assert result.main_good["iron_mine"] == "iron"
    text = "".join(path.read_text(encoding="utf-8-sig") for path in (MOD / msw.BUILDING_TYPES).glob("*.txt"))
    for name, good in result.main_good.items():
        if f"{name} = {{" in text:
            assert f"add = {msw.VALUE_PREFIX}{good}" in text, name


def test_main_good_is_the_market_leg_else_the_largest_output_by_value() -> None:
    leg = [[method("a", "dyes", 5.0)], [method("pp_x_market_sales", "iron", 0.1)]]
    assert msw.main_good(leg, PRICES, CONFIG.not_goods) == "iron"
    no_leg = [[method("a", "iron", 2.0), method("b", "tools", 1.5)]]
    assert msw.main_good(no_leg, PRICES, CONFIG.not_goods) == "tools"


def test_dummy_outputs_make_no_producer() -> None:
    assert msw.main_good([[method("a", "offset", 1.0), method("b", "local_food", 9.0)]], PRICES, CONFIG.not_goods) is None
    assert msw.main_good([[method("a", None, 0.0)]], PRICES, CONFIG.not_goods) is None


def test_value_reads_stock_against_demand_and_the_owner_tax_base() -> None:
    text = msw.render_value("iron", CONFIG)
    assert text.startswith("pp_market_short_iron = {")
    assert '"goods_demand_in_market(goods:iron)" > 1' in text
    assert 'subtract = { value = "market.stockpile_in_market(goods:iron)" divide = "market.goods_demand_in_market(goods:iron)" }' in text
    assert "multiply = 20" in text
    assert "multiply = { value = owner.country_tax_base divide = 2000 max = 1 }" in text
    assert msw.parse(text)[0].key == "pp_market_short_iron"


def test_apply_hands_one_term_per_producer_to_the_writer(tmp_path: Path) -> None:
    (tmp_path / "game").mkdir()
    mod = tmp_path / "mod"
    for folder in (msw.GOODS, msw.PRODUCTION_METHODS, msw.BUILDING_TYPES):
        (mod / folder).mkdir(parents=True)
    (mod / msw.GOODS / "goods.txt").write_text("iron = { default_market_price = 3 }\n", encoding="utf-8")
    (mod / msw.BUILDING_TYPES / "b.txt").write_text(
        "mine = {\nunique_production_methods = { m = { produced = iron output = 1 } }\n}\nfort = {\nprice = x\n}\n",
        encoding="utf-8")
    project = tmp_path / "constructor.toml"
    project.write_text('[market_short_weight]\namount = 20\ndemand_floor = 1\ntax_base_full = 2000\nnot_goods = ["offset"]\n',
                       encoding="utf-8")
    before = (mod / msw.BUILDING_TYPES / "b.txt").read_text(encoding="utf-8")
    weights = Ledger()
    result = msw.apply(project, mod, tmp_path, weights)
    assert result.main_good == {"mine": "iron"} and weights.terms == {"mine": {"market_short": "pp_market_short_iron"}}
    assert (mod / msw.BUILDING_TYPES / "b.txt").read_text(encoding="utf-8") == before  # it writes no building
    assert (mod / msw.OUTPUT).read_text(encoding="utf-8").count("pp_market_short_iron = {") == 1
