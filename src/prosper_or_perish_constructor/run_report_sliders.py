"""The run report's crown spending section (on the budget page): the goods the crown's budget sliders buy.

The mod turns every country's court, diplomatic, cultural and stability bill into goods bought in the markets of its
proximity sources, each its region's basket at that market's prices (slider_demand.py). Data, per save:
- `slider_demand_markets` (dataset table, the `pp_sd_*` variables on each market's centre location): the gold of goods
  every demand basket asked for in that market this month. One gold of a basket is a fixed list of goods
  (run_report_goods.load_slider_baskets), so gold x the basket's amount of a good is the units asked for, and x the
  good's base price it is gold again.
- `slider_demand_countries` (the `pp_sd_*` variables of the countries): each country's bill on the four sliders.
- `market_goods`: base prices and, for the share column, everything the world's markets wanted of a good without the
  trade that only moves it on.

These are the amounts asked for. What the markets handed over is on the goods page, where every slider is a demand type
of its own in a good's users.

Charts: the goods gold by slider and by world region of the market, next to the bills; the goods it is spent on. Table:
per good the gold of each slider and its share of all the world wanted of the good.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl

from prosper_or_perish_constructor.run_report_charts import OTHER_GREY, _r, chart, land_region_expr, line_option, region_palette, view, xaxis
from prosper_or_perish_constructor.run_report_goods import DEMAND_BUCKETS, SLIDER_BUCKETS, SLIDER_MARKETS, _read

if TYPE_CHECKING:
    from pathlib import Path

    from prosper_or_perish_constructor.run_report import RunData

SECTION = "crown_spending"
PAGE = "budget.html"
TITLE = "Crown spending in the markets"
LEAD = ("The goods the court, diplomatic, cultural and stability spending buys in the markets of each country's proximity sources: how much, "
        "from which slider, in which part of the world and which goods.")
COUNTRIES = "slider_demand_countries"
BILLS = {"SliderCourt": "pp_sd_court_bill", "SliderDiplomatic": "pp_sd_dipl_bill", "SliderCultural": "pp_sd_cult_bill",
         "SliderStability": "pp_sd_stab_bill"}
SHORT = {"SliderCourt": "Court", "SliderDiplomatic": "Diplomatic", "SliderCultural": "Cultural", "SliderStability": "Stability"}
TOP_GOODS = 12
PALETTE = ("#2a78d6", "#e34948", "#eda100", "#1baf7a", "#e87ba4", "#4a3aa7", "#008300", "#a0522d", "#5fb8c4", "#eb6834",
           "#7d8b2a", "#c9a227", "#6b4c9a", "#00a3a3", "#b3b3ad")
OTHER_REGION = "other"
_COLOUR = {b: colour for b, _, colour in DEMAND_BUCKETS}


def save_slider_goods(dataset: Path, playthrough: str, snapshot: str, baskets: pl.DataFrame) -> dict[str, pl.DataFrame] | None:
    """One save: `gold` (bucket, region, gold of goods asked for), `goods` (good_id, bucket, units, gold at base prices),
    `use` (good_id, everything the markets wanted of it but trade) and `bills` (bucket, the countries' bills). None when
    the save has no slider demand."""
    marks = _read(dataset, SLIDER_MARKETS, playthrough, snapshot, ["location_id", "name", "value"])
    if marks.is_empty():
        return None
    marks = marks.join(baskets.select("name", "bucket").unique(), on="name").filter(pl.col("value") > 0)
    if marks.is_empty():
        return None
    locations = _read(dataset, "locations", playthrough, snapshot, ["location_id", "macro_region", "super_region"]).with_columns(
        pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit(OTHER_REGION)).alias("region"))
    marks = marks.join(locations.select("location_id", "region"), on="location_id", how="left").with_columns(pl.col("region").fill_null(OTHER_REGION))
    market = _read(dataset, "market_goods", playthrough, snapshot, ["good_id", "default_price", "demand", "demanded_Trade", "demanded_BurgherTrades"])
    market = market.with_columns(pl.exclude("good_id").cast(pl.Float64).fill_null(0.0))
    prices = market.group_by("good_id").agg(pl.col("default_price").max().alias("price"))
    goods = (
        marks.join(baskets.select("name", "good_id", "per_gold"), on="name")
        .group_by("good_id", "bucket").agg((pl.col("value") * pl.col("per_gold")).sum().alias("units"))
        .join(prices, on="good_id", how="left").with_columns((pl.col("units") * pl.col("price").fill_null(0.0)).alias("gold"))
    )
    use = market.group_by("good_id").agg((pl.col("demand") - pl.col("demanded_Trade") - pl.col("demanded_BurgherTrades")).sum().alias("use"))
    countries = _read(dataset, COUNTRIES, playthrough, snapshot, ["name", "value"])
    bills = pl.DataFrame({"bucket": list(BILLS), "bill": [
        float(countries.filter(pl.col("name") == name)["value"].sum() or 0.0) if countries.height else 0.0 for name in BILLS.values()]})
    return {"gold": marks.group_by("bucket", "region").agg(pl.col("value").sum().alias("gold")), "goods": goods, "use": use, "bills": bills}


def build_slider_section(run: RunData, dataset: Path, baskets: pl.DataFrame | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(charts, tables) of the crown spending section; empty when the mod of the run has no slider demand."""
    if baskets is None or baskets.is_empty():
        return [], []
    x = xaxis(run)
    saves, xs = x["snapshot_id"].to_list(), x["x"].to_list()
    per_save = {s: save_slider_goods(dataset, run.playthrough_id, s, baskets) for s in saves}
    if not any(per_save.values()):
        return [], []
    buckets = [b for b in SLIDER_BUCKETS.values()]
    name = {b: label for b, label, _ in DEMAND_BUCKETS}

    def series(table: str, key: str, value: str, keys: list[str], where: pl.Expr | None = None) -> dict[str, list[float | None]]:
        out: dict[str, list[float | None]] = {k: [] for k in keys}
        for s in saves:
            data = per_save[s]
            if data is None:
                for k in keys:
                    out[k].append(None)
                continue
            frame = data[table] if where is None else data[table].filter(where)
            found = dict(frame.group_by(key).agg(pl.col(value).sum()).iter_rows())
            for k in keys:
                out[k].append(float(found.get(k) or 0.0))
        return out

    regions = region_palette(run)
    region_keys = [k for k, _, _ in regions] + [OTHER_REGION]
    by_slider = series("gold", "bucket", "gold", buckets)
    by_region = series("gold", "region", "gold", region_keys)
    bills = series("bills", "bucket", "bill", buckets)
    total = [None if per_save[s] is None else sum(by_slider[b][i] or 0.0 for b in buckets) for i, s in enumerate(saves)]
    bill = [None if per_save[s] is None else sum(bills[b][i] or 0.0 for b in buckets) for i, s in enumerate(saves)]
    region_series = [{"name": label, "values": by_region[k], "color": c} for k, label, c in regions if any(by_region[k])]
    if any(by_region[OTHER_REGION]):
        region_series.append({"name": "Seas and other", "values": by_region[OTHER_REGION], "color": OTHER_GREY})
    charts = [chart(
        "crown_goods", SECTION, "Goods the crown buys",
        "Gold of goods a month, at base prices, that the countries' court, diplomatic, cultural and stability spending asks for in the "
        "markets of their proximity sources: by slider, by the world region of the market, and next to the bills. The bill is what the "
        "countries pay on the four sliders; a big spender's bill buys less than its whole as goods, and dear markets buy fewer units.",
        [view("By slider", "gold", line_option(xs, [{"name": name[b], "values": by_slider[b], "color": _COLOUR[b]} for b in buckets], unit="gold", stack=True)),
         view("By world region", "gold", line_option(xs, region_series, unit="gold", stack=True)),
         view("Bills and goods", "gold", line_option(xs, [
             {"name": "Bills on the four sliders", "values": bill, "color": "#9a9a96", "width": 2},
             {"name": "Goods bought", "values": total, "color": "#f08c2e", "width": 3},
             *[{"name": f"{SHORT[b]} bill", "values": bills[b], "color": _COLOUR[b], "width": 1.2} for b in buckets]], unit="gold"))],
        height=400)]

    # which goods: the largest by their peak over the run, the rest as one line
    def goods_view(label: str, where: pl.Expr | None) -> dict[str, Any] | None:
        peak: dict[str, float] = {}
        for data in per_save.values():
            if data is None:
                continue
            frame = data["goods"] if where is None else data["goods"].filter(where)
            for good, gold in frame.group_by("good_id").agg(pl.col("gold").sum()).iter_rows():
                peak[good] = max(peak.get(good, 0.0), gold or 0.0)
        ranked = [g for g, v in sorted(peak.items(), key=lambda kv: -kv[1]) if v > 0]
        if not ranked:
            return None
        top = ranked[:TOP_GOODS]
        values = series("goods", "good_id", "gold", ranked, where)
        lines = [{"name": run.labels.good(g), "values": values[g], "color": PALETTE[i % len(PALETTE)]} for i, g in enumerate(top)]
        if len(ranked) > len(top):
            rest = [None if per_save[s] is None else sum(values[g][i] or 0.0 for g in ranked[len(top):]) for i, s in enumerate(saves)]
            lines.append({"name": "Other goods", "values": rest, "color": OTHER_GREY})
        return view(label, "gold", line_option(xs, lines, unit="gold", stack=True))

    views = [v for v in [goods_view("All sliders", None), *[goods_view(SHORT[b], pl.col("bucket") == b) for b in buckets]] if v]
    charts.append(chart(
        "crown_goods_which", SECTION, "Which goods the sliders buy",
        f"The same gold by good: the {TOP_GOODS} goods the sliders spend the most on over the run, and the rest. Every slider buys a "
        "basket per gold of its source's region; half of the court's buys its religion's basket.", views, height=440))

    columns = [
        {"key": "good", "label": "Good", "kind": "text"},
        *[{"key": b, "label": SHORT[b], "kind": "num", "unit": "gold", "title": f"{name[b]}: gold a month at base prices"} for b in buckets],
        {"key": "total", "label": "All sliders", "kind": "num", "unit": "gold"},
        {"key": "units", "label": "Units", "kind": "num", "unit": "num", "title": "goods a month the sliders ask for"},
        {"key": "share", "label": "Share of use", "kind": "num", "unit": "pct",
         "title": "of everything the world's markets wanted of the good that month (pops, buildings, armies, construction and the rest; no trade)"},
    ]
    rows: list[list[list[Any]]] = []
    for s in saves:
        data = per_save[s]
        if data is None:
            rows.append([])
            continue
        use = dict(data["use"].iter_rows())
        gold = {(g, b): v for g, b, v in data["goods"].select("good_id", "bucket", "gold").iter_rows()}
        units = dict(data["goods"].group_by("good_id").agg(pl.col("units").sum()).iter_rows())
        out = []
        for good in units:
            parts = [gold.get((good, b), 0.0) for b in buckets]
            wanted = use.get(good) or 0.0
            out.append([run.labels.good(good), *[_r(p) for p in parts], _r(sum(parts)), _r(units[good]),
                        _r(100.0 * units[good] / wanted) if wanted > 0 else None])
        rows.append(sorted(out, key=lambda r: -(r[len(buckets) + 1] or 0.0)))
    tables = [{"key": "crown_goods_table", "section": SECTION, "title": "The sliders' goods at each save",
               "caption": "Per good the gold a month each slider asks for (base prices), the units, and how much that is of everything "
                          "the world's markets wanted of the good. What the sliders received is on the goods page, in each good's users.",
               "columns": columns, "snapshots": x["label"].to_list(), "rows": rows, "sort": "total", "limit": 80}]
    return charts, tables
