"""Payback weight of the Marketplace line (payback_weight.py, [payback_weight.trade]): the trade buildings sell no goods,
so their levels are scored by their merchants' earnings on the producers' payback scale."""

from pathlib import Path
import re

import pytest

from prosper_or_perish_constructor import construction_plan as cp
from prosper_or_perish_constructor import market_short_weight as msw
from prosper_or_perish_constructor import payback_weight as pw
from prosper_or_perish_constructor.script_eval import ScriptEval, _entries
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
MOD = REPO / "mod" / "pp"
VALUES = MOD / pw.TRADE_OUTPUT

pytestmark = pytest.mark.skipif(not (MOD / pw.OUTPUT).is_file(), reason="mod not built")

INCOME = 0.8  # late-game trade income a month per point of merchant capacity


class TradeEval(ScriptEval):
    """ScriptEval plus the few scope links the trade terms use: the builder (scope:owner), the market's booked check,
    exists, the market's prices and the building list trigger of the producers' term. ``price_here`` in the context
    stands for what the engine charges of a list price there (pp_pb_price_*), 1 = the usual order."""

    def value(self, expr, ctx):
        name = str(expr).strip('"')
        if name.startswith("scope:owner."):
            return float(ctx["builder"][name.split(".", 1)[1]])
        if name.startswith(f"{pw.PREFIX}price_") and "price_here" in ctx:
            return float(ctx["price_here"])
        if name.startswith("default_price(goods:"):
            return 1.0
        found = re.fullmatch(r"market\.market_price\(goods:(\w+)\)", name)
        if found:
            return float(ctx["market"][found[1]])
        return super().value(expr, ctx)

    def single(self, key, op, v, safe, ctx):
        if key == "exists":
            return ctx.get(str(v)) is not None
        if key == "scope:owner":
            return all(self.compare(float(ctx["builder"][k]), o, self.value(x, ctx)) for k, o, x, _s in _entries(v))
        if key == "market" and safe:
            return bool(ctx.get("booked"))
        if key == "has_advance":
            return str(v) in ctx.get("advances", ())
        if key == "any_buildings_in_location":
            return any(self.test(v, {"building_type": b, **state}) for b, state in ctx.get("buildings", {}).items())
        return super().single(key, op, v, safe, ctx)


@pytest.fixture(scope="module")
def config() -> pw.Config:
    return pw.load_config(REPO / "constructor.toml")


@pytest.fixture(scope="module")
def data(config):
    vr = vanilla_root(REPO, REPO / "constructor.toml")
    database = cp._database(MOD, vr, cp.BUILDING_TYPES)
    prices_db = cp._database(MOD, vr, pw.PRICES)
    return database, prices_db, msw._goods_prices(MOD, vr)


@pytest.fixture(scope="module")
def tiers(config, data):
    return pw.trade_tiers(data[0], data[1], config)


@pytest.fixture(scope="module")
def ev() -> TradeEval:
    return TradeEval(MOD)


@pytest.fixture(scope="module")
def text() -> str:
    return VALUES.read_text(encoding="utf-8-sig")


def _block(text: str, name: str) -> str:
    found = re.search(rf"^{name} = \{{.*?^\}}", text, re.MULTILINE | re.DOTALL)
    assert found, name
    return found.group(0)


def _ctx(prices: dict[str, float], income: float, capacity: float = 100.0, booked: bool = True, cut: float = 0.0,
         price_factor: float = 1.0) -> dict:
    return {"market": {g: p * price_factor for g, p in prices.items()}, "booked": booked,
            "builder": {"monthly_trade_income": income * capacity, "total_merchant_capacity": capacity},
            "owner": {"modifiers": {f"pp_cg_trade_{n}_price_cost_modifier": -cut for n in range(1, 7)}},
            "game": {}, "modifiers": {}, "buildings": {}, "price_here": 1.0}


def _expected(building: str, data, config, income: float, price_factor: float = 1.0) -> float:
    """From the compiled building alone: weight x clamp(12 x (capacity x (income - merchant upkeep) - upkeep at the
    market's prices) / the gold of its price key, 0, cap)."""
    database, prices_db, prices = data
    keys, body = database[building]
    capacity = cp._modifier_number(body, "local_merchant_capacity")
    upkeep = sum(a * prices[g] * price_factor for slot in cp.built_recipes(database, [building])[building]
                 for m in slot for g, a in m.inputs)
    gold = float(prices_db[keys["price"]][0]["gold"])
    ret = 12 * (capacity * max(income - config.merchant_upkeep, 0) - upkeep) / gold
    return config.weight * min(max(ret, 0.0), config.cap)


def test_the_line_is_the_four_trade_buildings_each_with_its_own_numbers(tiers, data, text, config):
    database, prices_db, _prices = data
    assert [t.name for t in tiers] == ["marketplace", "merchants_quarters", "grand_marketplace", "commerce_center"]
    assert len({t.price_key for t in tiers}) == 4 and len({t.capacity for t in tiers}) == 4
    for tier in tiers:
        keys, body = database[tier.name]
        assert tier.capacity == cp._modifier_number(body, "local_merchant_capacity") > 0
        assert tier.price_key == keys["price"] and tier.price_key.startswith("pp_cg_trade_")
        assert tier.gold == float(prices_db[tier.price_key][0]["gold"])
        term = _block(text, f"{pw.TRADE_PREFIX}{tier.name}")
        assert f"multiply = {pw._n(tier.capacity)} }}" in term
        assert f"subtract = {pw.TRADE_UPKEEP}{tier.name}" in term
        assert f"multiply = {pw._n(tier.gold)}\n" in term
        assert f"subtract = pp_cg_cut_{tier.price_key.removesuffix('_price')} }}" in term
        assert term.rstrip("}\n ").endswith("multiply = pp_merchant_capacity_booked")
        upkeep = _block(text, f"{pw.TRADE_UPKEEP}{tier.name}")
        assert set(re.findall(r"goods:(\w+)\)\" multiply = ([\d.]+)", upkeep)) == {
            (g, pw._n(a)) for g, a in tier.upkeep}
    # the blueprints name these terms
    named = {m for path in (MOD / "in_game/common/building_types").glob("*.txt")
             for m in re.findall(r"(pp_merchant_level_weight_\w+)", path.read_text(encoding="utf-8-sig"))}
    assert named == {f"{pw.TRADE_PREFIX}{t.name}" for t in tiers}


@pytest.mark.parametrize("price_factor", [1.0, 0.4])
@pytest.mark.parametrize("income", [0.25, 0.5, 0.8, 1.1])
def test_the_term_computes_the_payback_on_the_tiers_own_price(ev, tiers, data, config, income, price_factor):
    for tier in tiers:
        got = ev.value(f"{pw.TRADE_PREFIX}{tier.name}", _ctx(data[2], income, price_factor=price_factor))
        assert got == pytest.approx(_expected(tier.name, data, config, income, price_factor), abs=1e-6), tier.name
        assert got == pytest.approx(pw.trade_score(tier, income, tier.upkeep_at(data[2], price_factor), config))


def test_at_late_game_income_the_commerce_center_leads_and_its_upkeep_counts(ev, tiers, data, config):
    scores = {t.name: ev.value(f"{pw.TRADE_PREFIX}{t.name}", _ctx(data[2], INCOME)) for t in tiers}
    exact = {t.name: _expected(t.name, data, config, INCOME) for t in tiers}
    assert scores == pytest.approx(exact)
    assert scores["commerce_center"] == max(scores.values()) > 0
    # at the market's late prices (about 0.4 of default) the upkeep is smaller and every tier above the first pays
    late = {t.name: ev.value(f"{pw.TRADE_PREFIX}{t.name}", _ctx(data[2], INCOME, price_factor=0.4)) for t in tiers}
    assert late == pytest.approx({t.name: _expected(t.name, data, config, INCOME, 0.4) for t in tiers})
    assert late["commerce_center"] > late["grand_marketplace"] > late["merchants_quarters"] > 0
    # a cut the estates pay shortens the payback like a producer's
    cut = ev.value(f"{pw.TRADE_PREFIX}commerce_center", _ctx(data[2], INCOME, cut=0.5, price_factor=0.4))
    assert cut == pytest.approx(min(2 * late["commerce_center"], config.weight * config.cap))


def test_an_owner_whose_merchants_are_not_booked_scores_nothing(ev, tiers, data):
    for tier in tiers:
        assert ev.value(f"{pw.TRADE_PREFIX}{tier.name}", _ctx(data[2], 1.1, booked=False, price_factor=0.4)) == 0
        assert ev.value(f"{pw.TRADE_PREFIX}{tier.name}", _ctx(data[2], 1.1, capacity=0.5, booked=False)) == 0


def test_an_owner_without_merchants_gets_the_small_first_marketplace_score(ev, tiers, data, config):
    first = config.weight * config.first_return
    assert 0 < first < config.weight * config.cap / 4
    for tier in tiers:
        got = ev.value(f"{pw.TRADE_PREFIX}{tier.name}", _ctx(data[2], 0.0, capacity=0.0))
        assert got == (pytest.approx(first) if tier.name == config.first_building else 0), tier.name


def test_a_percent_of_yearly_return_scores_the_same_as_a_producers(ev, tiers, data, config, text):
    producers = (MOD / pw.OUTPUT).read_text(encoding="utf-8-sig")
    building = "furniture_guild"
    keys = data[0][building][0]
    # the price of its next level: one level stands (increase_per_level_cost x 1)
    gold = float(data[1][keys["price"]][0]["gold"]) * (1 + float(keys.get("increase_per_level_cost", 0)))
    for ret in (0.005, 0.01, 0.03):
        # the producer, standing, earning ret a year on the price of its next level
        ctx = _ctx(data[2], INCOME)
        ctx["buildings"] = {building: {"level": 1, "game": {"building_profit": ret * gold / 12, "building_level": 1}}}
        # at the control where a gold of profit counts as one (pp_pb_control; the merchants' earnings read no control)
        ctx["game"] = {"pp_location_stored_months": 24.0, "local_control": 1 / config.control_scale}
        # without its comparison with the market's best maker, which holds the workshops' share (best_maker.py)
        producer = ev.value(f"pp_pb_{building}", ctx) / ev.value("pp_bm_factor_furniture", ctx)
        # a trade tier at the income that earns ret a year on its price
        tier = tiers[-1]
        upkeep = tier.upkeep_at(data[2])
        income = (ret * tier.gold / 12 + upkeep) / tier.capacity + config.merchant_upkeep
        trade = ev.value(f"{pw.TRADE_PREFIX}{tier.name}", _ctx(data[2], income))
        assert producer == pytest.approx(config.weight * ret)
        assert trade == pytest.approx(producer)
    # same weight, cap and price floor in both files
    for line in (f"max = {pw._n(config.cap)}", f"multiply = {pw._n(config.weight)}",
                 f"min = {pw._n(config.min_price_share)}"):
        assert line in producers and line in text


@pytest.mark.parametrize("income", [0.8, 1.1])
def test_an_upgrade_over_the_standing_tier_scores_its_gain_at_the_upgrade_price(ev, tiers, data, config, income):
    """Where the tier below stands (the engine replaces one of its levels at list price x (1 + UPGRADE_PRICE_MODIFIER)),
    a tier counts the capacity and upkeep it adds over that tier, as a producer's upgrade counts its gain."""
    upgrade = pw.upgrade_price_modifier(MOD, vanilla_root(REPO, REPO / "constructor.toml"))
    by_name = {t.name: t for t in tiers}
    for tier in tiers[1:]:
        pred = by_name[tier.predecessor]
        ctx = _ctx(data[2], income, price_factor=0.4)
        ctx["buildings"] = {pred.name: {"level": 2}}
        got = ev.value(f"{pw.TRADE_PREFIX}{tier.name}", ctx)
        want = pw.trade_score(tier, income, tier.upkeep_at(data[2], 0.4), config, pred=pred,
                              pred_upkeep=pred.upkeep_at(data[2], 0.4), upgrade=upgrade, pred_levels=2)
        assert got == pytest.approx(want, abs=1e-6), tier.name
        gain = tier.earnings(income, tier.upkeep_at(data[2], 0.4), config.merchant_upkeep) - pred.earnings(
            income, pred.upkeep_at(data[2], 0.4), config.merchant_upkeep)
        ret = 12 * gain / (1 + upgrade) / tier.gold
        assert got == pytest.approx(config.weight * min(max(ret, 0), config.cap), abs=1e-6), tier.name
    assert tiers[0].predecessor == "" and [t.predecessor for t in tiers[1:]] == [t.name for t in tiers[:-1]]


def test_numbers_keep_to_five_decimals(text):
    assert not re.search(r"\d\.\d{6,}", text)
