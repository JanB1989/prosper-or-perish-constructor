"""Trade health (run_report_trade): where traded goods land, which way the price runs, and the navigation bar."""

from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_nav as nav
from prosper_or_perish_constructor import run_report_trade as rt


def _row(market: int, good: str, price: float, demand: float, stock: float, **flows: float) -> dict:
    return {"snapshot_id": "s1", "market_id": market, "good_id": good, "group": "produced", "price": price, "default_price": 2.0,
            "supply": demand, "demand": demand, "stockpile": stock,
            **{k: flows.get(k, 0.0) for k in ("imports", "exports", "burgher_imports", "burgher_trade")}}


def _goods() -> pl.DataFrame:
    return pl.DataFrame([
        # market 1 makes cloth: cheap, a year and a half of its own use in stock; it sends 4 by merchants and 2 by burghers
        _row(1, "cloth", 1.0, 16.0, 180.0, exports=4.0, burgher_trade=2.0),
        # market 2 is short (a month in stock, dear): the merchants' 4 land here
        _row(2, "cloth", 3.0, 10.0, 14.0, imports=4.0),
        # market 3 sits on a glut (two years in stock, cheaper than the source): the burghers' 2 land here
        _row(3, "cloth", 0.8, 5.0, 122.0, burgher_imports=2.0),
    ])


def test_health_tells_shortage_from_glut_and_the_price_direction() -> None:
    table = rt.health(_goods())
    by = {r["kind"]: r for r in table.to_dicts()}
    country, burgher = by["country"], by["burgher"]
    # values are units x the base price
    assert country["units"] == 4.0 and country["value"] == 8.0 and burgher["units"] == 2.0 and burgher["value"] == 4.0
    assert country["short"] == 8.0 and country["glut"] == 0.0  # 10 in stock before the imports = a month of its use
    assert burgher["glut"] == 4.0 and burgher["short"] == 0.0  # 120 before the imports = 24 months at 0.4x base
    assert country["in_price"] == pytest.approx(1.5) and country["out_price"] == pytest.approx(0.5)
    assert burgher["in_price"] == pytest.approx(0.4) and burgher["out_price"] == pytest.approx(0.5)
    assert country["out_short"] == 0.0  # the source keeps 18 months of its own use (10 a month)

    world = {r["kind"]: r for r in rt.world(table).to_dicts()}
    assert world["burgher"]["glut_share"] == 100.0 and world["burgher"]["against_share"] == 100.0
    assert world["country"]["short_share"] == 100.0 and world["country"]["against_share"] == 0.0


def test_a_full_store_at_a_normal_price_is_no_glut_and_a_dear_market_is_short() -> None:
    goods = pl.DataFrame([
        _row(1, "cloth", 1.0, 12.0, 200.0, exports=4.0),
        _row(2, "cloth", 1.6, 5.0, 104.0, imports=2.0),  # 20 months, but 0.8x base: it passes goods on
        _row(3, "cloth", 2.2, 5.0, 102.0, imports=2.0),  # 20 months, yet above the base price: short
    ])
    row = rt.health(goods).filter(pl.col("kind") == "country").to_dicts()[0]
    assert row["glut"] == 0.0 and row["short"] == 4.0 and row["value"] == 8.0


def test_good_series_and_measures_follow_the_saves() -> None:
    from types import SimpleNamespace

    run = SimpleNamespace(market_goods=_goods(), snapshots=pl.DataFrame({"snapshot_id": ["s0", "s1"]}), price_scale=None)
    series = rt.good_series(run)["cloth"]
    assert series["c"] == [None, 4.0] and series["b"] == [None, 2.0]
    assert series["bg"] == [None, 1.0] and series["cs"] == [None, 1.0] and series["ci"] == [None, 1.5]
    measures = rt.measures(run, {"s0": 1337.0, "s1": 1347.0})
    assert measures["trade_glut_share:burgher"] == {"series": [(1347.0, 1.0)]}
    assert measures["trade_against_price:country"] == {"series": [(1347.0, 0.0)]}
    # a run without the stock and burgher columns (old datasets) has no trade health
    old = SimpleNamespace(market_goods=_goods().drop("stockpile"), snapshots=run.snapshots)
    assert not rt.has_data(old) and rt.good_series(old) == {} and rt.measures(old, {}) == {}


def test_the_navigation_bar_goes_into_every_page_once(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("<html><body><main>x</main></body></html>", encoding="utf-8")
    (tmp_path / "trade.html").write_text('<html><body><main><p><a href="index.html">← Run report</a></p>t</main></body></html>',
                                         encoding="utf-8")
    (tmp_path / "goods.html").write_text('<html><body><div class=side><a class=back href="index.html">← Run report</a></div></body></html>',
                                         encoding="utf-8")
    assert sorted(nav.apply(tmp_path)) == ["goods.html", "index.html", "trade.html"]
    trade = (tmp_path / "trade.html").read_text(encoding="utf-8")
    assert "← Run report" not in trade and "<a href='trade.html' class='on'>Trade</a>" in trade
    assert "<a href='goods.html'>Goods</a>" in trade and "budget.html" not in trade  # only the pages that exist
    assert "← Run report" not in (tmp_path / "goods.html").read_text(encoding="utf-8")
    assert nav.apply(tmp_path) == []  # a second pass changes nothing
