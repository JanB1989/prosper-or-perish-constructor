"""Does trade go where goods are short? Country trade (merchant capacity) against burgher trade (Jan, 2026-12-10).

A market's `imports` / `burgher_imports` are the goods the two kinds of trade brought in last month, `exports` /
`burgher_trade` what they took out (RunData.market_goods). For each kind this module asks, per save and good:

- where the goods landed: the importing market's stock of the good before the month's imports of that kind
  (stockpile - imports), in months of its own use (demand - both kinds of exports), and its price. Under
  `normal_months` of the report's price scale, or at the base price or above, the market was **short**; with
  `cheap_months` or more and a price under GLUT_PRICE x base it sat on a **glut** (a full store at a normal price is
  a market that passes goods on); the rest is normal;
- which way the price ran: the importers' price ÷ base against the exporters', each weighted by the value moved
  (a good "runs against the price" when its importers are the cheaper side);
- where the goods left: the share of exports out of markets that are short themselves after the export.

Values are goods × base price (gold a month). The engine's burgher import pass serves a market's monthly deficit and
reads neither its stock nor its price, so burgher trade can carry goods into gluts; country trade is profit-driven.

`health` is the table, `health_charts` the Trade page's section, `good_series` the goods page's per-good lines and
`measures` the benchmark series (run_report_benchmarks: trade_glut_share:<kind>, trade_against_price:<kind>).
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl

from prosper_or_perish_constructor.run_report_charts import (
    BURGHER_TRADE, COUNTRY_TRADE, WARM_HEAT, WORLD, _aligned, _goods_rows, _heat_height, _r, _series, chart,
    heat_option, line_option, view,
)

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

SECTION = "trade_health"
KINDS = (("country", "Country trade (merchants)", "imports", "exports", COUNTRY_TRADE),
         ("burgher", "Burgher trade", "burgher_imports", "burgher_trade", BURGHER_TRADE))
NEEDED = ("stockpile", "burgher_imports", "burgher_trade", "imports", "exports", "demand", "price", "default_price")
SHORT, NORMAL, GLUT = "#c63b3b", "#9a9a96", "#256abf"
MEASURES = ("trade_glut_share", "trade_against_price")
GLUT_PRICE = 0.7  # price ÷ base under which a full store counts as a glut
SHORT_PRICE = 1.0  # price ÷ base from which a market counts as short whatever it stores


def has_data(run: RunData) -> bool:
    goods = getattr(run, "market_goods", None)
    return goods is not None and not goods.is_empty() and all(c in goods.columns for c in NEEDED)


def health(market_goods: pl.DataFrame, normal_months: float = 3.0, cheap_months: float = 12.0) -> pl.DataFrame:
    """Per snapshot_id, good_id, kind: group, units and value moved in, the value landing in short / glutted markets,
    importers' and exporters' price ÷ base (value-weighted), value moved out and the part leaving short markets."""
    base = market_goods.with_columns(
        (pl.col("price") / pl.col("default_price")).alias("ratio"),
        (pl.col("demand") - pl.col("exports") - pl.col("burgher_trade")).clip(lower_bound=0.0).alias("use"),
    )
    frames = []
    for kind, _, inc, outc, _ in KINDS:
        months = lambda stock: pl.when(pl.col("use") > 0.01).then(stock / pl.col("use")).otherwise(float("inf"))  # noqa: E731
        f = base.with_columns(
            (pl.col(inc) * pl.col("default_price")).alias("vin"), (pl.col(outc) * pl.col("default_price")).alias("vout"),
            months((pl.col("stockpile") - pl.col(inc)).clip(lower_bound=0.0)).alias("before"), months(pl.col("stockpile")).alias("after"),
        )
        short = lambda stock: (pl.col(stock) < normal_months) | (pl.col("ratio") >= SHORT_PRICE)  # noqa: E731
        glut = (pl.col("before") >= cheap_months) & (pl.col("ratio") < GLUT_PRICE) & ~short("before")
        frames.append(f.group_by("snapshot_id", "good_id").agg(
            pl.col("group").first(), pl.col(inc).sum().alias("units"), pl.col("vin").sum().alias("value"),
            pl.col("vin").filter(short("before")).sum().alias("short"),
            pl.col("vin").filter(glut).sum().alias("glut"),
            (pl.col("ratio") * pl.col("vin")).sum().alias("ipv"),
            pl.col("vout").sum().alias("out"), (pl.col("ratio") * pl.col("vout")).sum().alias("epv"),
            pl.col("vout").filter(short("after")).sum().alias("out_short"),
        ).with_columns(pl.lit(kind).alias("kind")))
    return pl.concat(frames).with_columns(
        pl.when(pl.col("value") > 0).then(pl.col("ipv") / pl.col("value")).alias("in_price"),
        pl.when(pl.col("out") > 0).then(pl.col("epv") / pl.col("out")).alias("out_price"),
    )


def world(table: pl.DataFrame) -> pl.DataFrame:
    """Per snapshot_id and kind: the shares and prices of all goods together (percent; prices ÷ base)."""
    against = (pl.col("in_price") < pl.col("out_price")).fill_null(False)
    return table.group_by("snapshot_id", "kind").agg(
        pl.col("units").sum(), pl.col("value").sum(), pl.col("short").sum(), pl.col("glut").sum(), pl.col("ipv").sum(),
        pl.col("out").sum(), pl.col("epv").sum(), pl.col("out_short").sum(),
        pl.col("value").filter(against).sum().alias("against"),
    ).with_columns(
        (pl.col("glut") / pl.col("value") * 100).alias("glut_share"), (pl.col("short") / pl.col("value") * 100).alias("short_share"),
        ((pl.col("value") - pl.col("glut") - pl.col("short")) / pl.col("value") * 100).alias("normal_share"),
        (pl.col("ipv") / pl.col("value")).alias("in_price"), (pl.col("epv") / pl.col("out")).alias("out_price"),
        (pl.col("against") / pl.col("value") * 100).alias("against_share"),
        (pl.col("out_short") / pl.col("out") * 100).alias("drain_share"),
    )


def _table(run: RunData) -> pl.DataFrame:
    scale = getattr(run, "price_scale", None)
    return health(run.market_goods, getattr(scale, "normal_months", 3.0), getattr(scale, "cheap_months", 12.0))


def health_charts(run: RunData, x: pl.DataFrame, goods_world: pl.DataFrame, dataset: Path | None = None) -> list[dict[str, Any]]:
    if not has_data(run):
        return []
    xs = x["x"].to_list()
    scale = getattr(run, "price_scale", None)
    normal, cheap = getattr(scale, "normal_months", 3.0), getattr(scale, "cheap_months", 12.0)
    table = _table(run)
    w = world(table)
    of = {kind: w.filter(pl.col("kind") == kind) for kind, *_ in KINDS}
    both = lambda value: [_series(label, _aligned(of[kind], value, x), colour, width=3) for kind, label, _, _, colour in KINDS]  # noqa: E731
    stack = lambda kind: line_option(xs, [  # noqa: E731
        _series("Into shortages", _aligned(of[kind], "short_share", x), SHORT),
        _series("Normal", _aligned(of[kind], "normal_share", x), NORMAL),
        _series("Into gluts", _aligned(of[kind], "glut_share", x), GLUT)], unit="pct", stack=True, y_max=100)
    charts = [
        chart("trade_landing", SECTION, "Where traded goods land",
              f"The importing market before the month's imports. Shortage: under {normal:g} months of its own use in stock, or "
              f"a price at the base price or above. Glut: {cheap:g} months or more in stock and a price under {GLUT_PRICE:g}× "
              "base. Share of the value moved (goods × base price). Trade that fixes shortages lands in short markets; trade "
              "into gluts moves goods nobody was missing.",
              [view("Into gluts", "pct", line_option(xs, both("glut_share"), unit="pct")),
               view("Into shortages", "pct", line_option(xs, both("short_share"), unit="pct", y_max=100)),
               view("Burgher trade", "pct", stack("burgher")), view("Country trade", "pct", stack("country"))]),
        chart("trade_direction", SECTION, "Which way the price runs",
              "Price ÷ base of the markets the goods arrive in and of the markets they leave, each weighted by the value "
              "moved. Trade for profit goes from cheap to dear. Against the price: the share of the value in goods whose "
              "importers are, on average, cheaper than their exporters.",
              [view("Price where it lands and leaves", "ratio", line_option(xs, [
                  _series("Country trade: lands", _aligned(of["country"], "in_price", x), COUNTRY_TRADE, width=3),
                  _series("Country trade: leaves", _aligned(of["country"], "out_price", x), COUNTRY_TRADE, dashed=True),
                  _series("Burgher trade: lands", _aligned(of["burgher"], "in_price", x), BURGHER_TRADE, width=3),
                  _series("Burgher trade: leaves", _aligned(of["burgher"], "out_price", x), BURGHER_TRADE, dashed=True)],
                  unit="ratio", y_min=None)),
               view("Against the price", "pct", line_option(xs, both("against_share"), unit="pct", y_max=100))]),
        chart("trade_drain", SECTION, "Exports out of markets that are short themselves",
              f"Share of the exported value that leaves markets which, after the export, hold under {normal:g} months of the "
              "good or pay the base price or more for it. High values mean trade empties its own sources.",
              [view("Share of exports", "pct", line_option(xs, both("drain_share"), unit="pct", y_max=100))], height=380),
    ]
    capacity = capacity_chart(run, x, dataset)
    if capacity is not None:
        charts.insert(0, capacity)
    goods = _goods_rows(goods_world, run, x)
    ylabels = [good for good, _, _ in goods]
    xpos = {s: i for i, s in enumerate(x["snapshot_id"].to_list())}
    ypos = {g: i for i, g in enumerate(ylabels)}
    tip = [["Into gluts", 3, "pct"], ["Into shortages", 4, "pct"], ["Units moved", 5, "num"], ["Price where it lands", 6, "ratio"],
           ["Price where it leaves", 7, "ratio"]]

    def cells(kind: str) -> list[list[Any]]:
        out = []
        rows = table.filter((pl.col("kind") == kind) & (pl.col("value") > 0) & pl.col("good_id").is_in(ylabels))
        for snapshot, good, value, short, glut, units, pin, pout in rows.select(
                "snapshot_id", "good_id", "value", "short", "glut", "units", "in_price", "out_price").iter_rows():
            if snapshot in xpos:
                share = glut / value * 100
                out.append([xpos[snapshot], ypos[good], _r(min(60.0, share), 3), _r(share), _r(short / value * 100), _r(units), _r(pin), _r(pout)])
        return out

    labels = x["label"].to_list()
    charts.append(chart(
        "trade_glut_heatmap", SECTION, "Which goods are carried into gluts",
        "Per good and save: the share of the good's traded value that landed in markets with a glut of it "
        f"({cheap:g} months or more in stock, price under {GLUT_PRICE:g}× base). Click a good's icon for its own page.",
        [view(label, "pct", heat_option(labels, ylabels, cells(kind), vmin=0.0, vmax=60.0, colors=WARM_HEAT,
                                        scale_label="fn:unit:pct0", goods_axis=True), fields=tip)
         for kind, label in (("burgher", "Burgher trade"), ("country", "Country trade"))],
        height=_heat_height(goods), goods_legend="groups"))
    return charts


def capacity_chart(run: RunData, x: pl.DataFrame, dataset: Path | None) -> dict[str, Any] | None:
    """Merchant capacity of all countries in all markets and how much of it trade routes use."""
    if dataset is None:
        return None
    folder = Path(dataset) / "tables" / "merchants" / f"playthrough_id={run.playthrough_id}"
    if not folder.is_dir():
        return None
    wanted = x["snapshot_id"].to_list()
    rows = (pl.scan_parquet(str(folder / "*.parquet")).filter(pl.col("snapshot_id").is_in(wanted))
            .group_by("snapshot_id").agg(pl.col("capacity").fill_null(0.0).sum(), pl.col("used").fill_null(0.0).sum()).collect())
    if rows.is_empty():
        return None
    rows = rows.with_columns((pl.col("used") / pl.col("capacity") * 100).alias("share"))
    xs = x["x"].to_list()
    units = _table(run).group_by("snapshot_id", "kind").agg(pl.col("units").sum()) if has_data(run) else None
    moved = [_series("Merchant capacity", _aligned(rows, "capacity", x), WORLD, dashed=True),
             _series("Merchant capacity in use", _aligned(rows, "used", x), COUNTRY_TRADE, width=3)]
    if units is not None:
        moved.append(_series("Burgher trade, units moved", _aligned(units.filter(pl.col("kind") == "burgher"), "units", x), BURGHER_TRADE, width=3))
    return chart("trade_capacity", SECTION, "Merchant capacity and what moves",
                 "Country trade runs on merchant capacity: the capacity every country holds in every market, and how much of "
                 "it its routes use (a unit over a long route uses more than one). Burgher trade has its own capacity, which "
                 "the save does not keep; its line is the units the burghers moved.",
                 [view("Capacity and use", "num", line_option(xs, moved, unit="num")),
                  view("Share in use", "pct", line_option(xs, [_series("Merchant capacity in use", _aligned(rows, "share", x), COUNTRY_TRADE, width=3)],
                                                           unit="pct", y_max=100))], height=380)


def good_series(run: RunData) -> dict[str, dict[str, list[Any]]]:
    """Per good, one entry per save: {"c": country units, "b": burgher units, "cg" / "bg": share into gluts,
    "cs" / "bs": share into shortages, "ci" / "bi": price ÷ base where it lands, "co" / "bo": where it leaves}."""
    if not has_data(run):
        return {}
    saves = run.snapshots["snapshot_id"].to_list()
    at = {s: i for i, s in enumerate(saves)}
    out: dict[str, dict[str, list[Any]]] = {}
    for snapshot, good, kind, units, value, short, glut, pin, pout in _table(run).select(
            "snapshot_id", "good_id", "kind", "units", "value", "short", "glut", "in_price", "out_price").iter_rows():
        if snapshot not in at:
            continue
        k = kind[0]
        entry = out.setdefault(good, {key: [None] * len(saves) for key in ("c", "b", "cg", "bg", "cs", "bs", "ci", "bi", "co", "bo")})
        i = at[snapshot]
        entry[k][i] = _r(units)
        if value and value > 0:
            entry[f"{k}g"][i], entry[f"{k}s"][i] = _r(glut / value, 3), _r(short / value, 3)
        entry[f"{k}i"][i], entry[f"{k}o"][i] = _r(pin, 3), _r(pout, 3)
    return out


def measures(run: RunData, xs: dict[str, float]) -> dict[str, dict[str, Any]]:
    """Benchmark series (shares 0..1): trade_glut_share:<kind> and trade_against_price:<kind>."""
    if not has_data(run):
        return {}
    w = world(_table(run))
    out: dict[str, dict[str, Any]] = {}
    for kind, *_ in KINDS:
        rows = w.filter(pl.col("kind") == kind)
        for name, column in (("trade_glut_share", "glut_share"), ("trade_against_price", "against_share")):
            series = sorted((xs[s], v / 100) for s, v in rows.select("snapshot_id", column).iter_rows() if s in xs and v is not None)
            out[f"{name}:{kind}"] = {"series": series}
    return out

