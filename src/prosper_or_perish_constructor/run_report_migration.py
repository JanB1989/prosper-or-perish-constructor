"""Migration page of the run report (migration.html): how many people move between locations, where to, and who.

Source: the dataset table `migrations` (eu5-game-parser `DATASET_ENGINE_TABLES`; the engine reads each location's
`population.last_months_migrations`): one row per pop that moved in the month before the save, with its source location,
destination, pop type and amount (k people). A save holds one month, so every rate here is that month x 12, as a share
of the people of the world or region in the same save. Source and destination are joined to the save's locations for
their rank (rural settlement, town, city, megalopolis), world region and owner.

Historical yardsticks (pp_workspace/migration_study/migration_history_vs_game.md): moves between communities in Europe
0.23-0.35 % of people a year 1500-1750, about 0.42 % in 1800-50 (Lucassen & Lucassen 2009); net moves into cities at
least 0.06-0.12 % for all of Europe, 0.10-0.25 % for Western Europe. Short village moves stay inside one game location.

Runs whose saves have no `migrations` rows (read by an older save engine) get the page with a short note instead.
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import polars as pl

PAGE = "migration.html"
TABLE = "migrations"
TOP = 20
TOWN_RANKS = ("town", "city", "megalopolis")
SCHEMA = {"snapshot_id": pl.String, "location_id": pl.Int64, "destination": pl.Int64, "pop_type": pl.String,
          "amount": pl.Float64}
# flows by the rank of where people leave and where they arrive (label, colour)
FLOWS: tuple[tuple[str, str, str], ...] = (
    ("rural_rural", "Rural to rural", "#1baf7a"),
    ("rural_town", "Rural to town", "#2a78d6"),
    ("rural_city", "Rural to city or megalopolis", "#eb6834"),
    ("town_town", "Between towns and cities", "#a05ad0"),
    ("town_rural", "Town or city to rural", "#8a8f98"),
)
POP_COLOURS = {"peasants": "#1baf7a", "laborers": "#c58a2b", "burghers": "#2a78d6", "clergy": "#a05ad0",
               "nobles": "#d04a7a", "soldiers": "#6b7280", "tribesmen": "#8f6a3a", "slaves": "#3fb0c0"}
# Europe, moves between communities, % of people a year: 0.23 at 1500 rising to 0.42 at 1825 (Lucassen & Lucassen 2009)
HISTORY_MOVES = ((1500, 0.23, 0.30), (1650, 0.28, 0.35), (1825, 0.38, 0.45))
# Western Europe, net moves into towns and cities, % of all people a year
HISTORY_URBAN = (0.10, 0.25)


def _read(dataset: Path, playthrough: str) -> pl.DataFrame:
    root = dataset / "tables" / TABLE / f"playthrough_id={playthrough}"
    files = sorted(root.glob("*.parquet"))
    if not files:
        return pl.DataFrame(schema=SCHEMA)
    frame = pl.scan_parquet([str(f) for f in files], missing_columns="insert", extra_columns="ignore")
    have = frame.collect_schema().names()
    return frame.select([pl.col(c).cast(t) if c in have else pl.lit(None, dtype=t).alias(c) for c, t in SCHEMA.items()]).collect()


def _kind(rank: pl.Expr) -> pl.Expr:
    return pl.when(rank.is_in(TOWN_RANKS)).then(pl.lit("town")).otherwise(pl.lit("rural"))


def migration_flows(moves: pl.DataFrame, locations: pl.DataFrame) -> pl.DataFrame:
    """One row per moving pop with the source's and destination's rank, region and owner in that save: snapshot_id,
    pop_type, amount, src_rank, dst_rank, src_region, dst_region, abroad, flow (FLOWS key)."""
    loc = locations.select("snapshot_id", pl.col("location_id").cast(pl.Int64), "rank", "macro_region",
                           pl.col("owner_country_id").cast(pl.Int64))
    src = loc.rename({"location_id": "location_id", "rank": "src_rank", "macro_region": "src_region", "owner_country_id": "src_owner"})
    dst = loc.rename({"location_id": "destination", "rank": "dst_rank", "macro_region": "dst_region", "owner_country_id": "dst_owner"})
    out = moves.filter(pl.col("amount").fill_null(0) > 0).join(src, on=["snapshot_id", "location_id"], how="left").join(
        dst, on=["snapshot_id", "destination"], how="left")
    s, d = _kind(pl.col("src_rank")), _kind(pl.col("dst_rank"))
    flow = (pl.when((s == "rural") & (d == "rural")).then(pl.lit("rural_rural"))
            .when((s == "rural") & (pl.col("dst_rank") == "town")).then(pl.lit("rural_town"))
            .when(s == "rural").then(pl.lit("rural_city"))
            .when(d == "town").then(pl.lit("town_town"))
            .otherwise(pl.lit("town_rural")))
    return out.with_columns(flow.alias("flow"),
                            (pl.col("src_owner").is_not_null() & pl.col("dst_owner").is_not_null()
                             & (pl.col("src_owner") != pl.col("dst_owner"))).alias("abroad"))


def net_into_towns(flows: pl.DataFrame, by: list[str]) -> pl.DataFrame:
    """Net people a month into towns, cities and megalopolises (k): arrivals there from rural places minus departures
    from there to rural places, counted at the destination's region for arrivals and the source's for departures."""
    into = flows.filter(pl.col("flow").is_in(["rural_town", "rural_city"]))
    out = flows.filter(pl.col("flow") == "town_rural")
    a = into.rename({"dst_region": "region"}).group_by(by).agg(pl.col("amount").sum().alias("in"))
    b = out.rename({"src_region": "region"}).group_by(by).agg(pl.col("amount").sum().alias("out"))
    return a.join(b, on=by, how="full", coalesce=True).fill_null(0).with_columns((pl.col("in") - pl.col("out")).alias("net"))


def migration_figures(run: Any, dataset: Path) -> dict[str, Any]:
    moves = _read(dataset, run.playthrough_id)
    flows = migration_flows(moves, run.locations) if not moves.is_empty() else moves
    pop = run.locations.group_by("snapshot_id").agg(pl.col("total_population").sum().alias("pop"))
    region_pop = run.locations.group_by("snapshot_id", pl.col("macro_region").alias("region")).agg(
        pl.col("total_population").sum().alias("pop"))
    return {"flows": flows, "pop": pop, "region_pop": region_pop, "saves": set(moves["snapshot_id"].unique().to_list())}


# --------------------------------------------------------------------------------------------------------
# charts


def _pct_year(k_month: float, pop_k: float) -> float:
    return k_month * 12 / pop_k * 100 if pop_k else 0.0


def migration_charts(run: Any, fig: dict[str, Any]) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import band_series, chart, line_option, region_palette, view, xaxis

    flows = fig["flows"]
    if flows.is_empty():
        return []
    x = xaxis(run).filter(pl.col("snapshot_id").is_in(sorted(fig["saves"]))).sort("x")
    snaps, xs, years = x["snapshot_id"].to_list(), x["x"].to_list(), x["year"].to_list()
    pop = dict(fig["pop"].iter_rows())
    rpop = {(s, r): p for s, r, p in fig["region_pop"].iter_rows()}

    def world(values: dict[str, float]) -> list[float]:
        return [_pct_year(values.get(s, 0.0), pop.get(s, 0.0)) for s in snaps]

    total = dict(flows.group_by("snapshot_id").agg(pl.col("amount").sum()).iter_rows())
    abroad = dict(flows.filter(pl.col("abroad")).group_by("snapshot_id").agg(pl.col("amount").sum()).iter_rows())
    palette = [(k, label, c) for k, label, c in region_palette(run)]
    by_region = {(s, r): v for s, r, v in flows.group_by("snapshot_id", "src_region").agg(pl.col("amount").sum()).iter_rows()}
    region_series = [{"name": label, "color": c, "values": [_pct_year(by_region.get((s, k), 0.0), rpop.get((s, k), 0.0)) for s in snaps]}
                     for k, label, c in palette if any(by_region.get((s, k), 0.0) for s in snaps)]
    lows = [_history(y, 1) for y in years]
    highs = [_history(y, 2) for y in years]
    moves_world = line_option(xs, [{"name": "World", "values": world(total), "color": "#2a78d6"},
                                   {"name": "Abroad (another country's location)", "values": world(abroad), "color": "#eb6834"}],
                              unit="%")
    moves_world["series"] += band_series(xs, lows, highs, name="Europe, history")
    moves_region = line_option(xs, region_series, unit="%")
    moves_region["series"] += band_series(xs, lows, highs, name="Europe, history")
    k_month = line_option(xs, [{"name": "People a month (k)", "values": [total.get(s, 0.0) for s in snaps], "color": "#2a78d6"}],
                          unit="k")
    charts = [chart(
        "migration_moves", "migration", "People moving between locations",
        "People who moved to another location in the month before each save, as a share of all people a year (that month "
        "x 12). By region: counted where they left. The band is Europe's moves between communities in history, 0.23-0.35 "
        "% a year 1500-1750 and about 0.42 % in 1800-50 (Lucassen & Lucassen 2009); short village moves stay inside one "
        "location and are not in it.",
        [view("World", "%", moves_world), view("By region", "%", moves_region), view("People a month", "k", k_month)], height=420)]

    by_flow = {(s, f): v for s, f, v in flows.group_by("snapshot_id", "flow").agg(pl.col("amount").sum()).iter_rows()}
    flow_series = [{"name": label, "color": c, "values": [_pct_year(by_flow.get((s, k), 0.0), pop.get(s, 0.0)) for s in snaps]}
                   for k, label, c in FLOWS]
    net = net_into_towns(flows, ["snapshot_id", "region"])
    net_map = {(s, r): v for s, r, v in net.select("snapshot_id", "region", "net").iter_rows()}
    net_world = {s: v for s, v in net.group_by("snapshot_id").agg(pl.col("net").sum()).iter_rows()}
    net_series = [{"name": "World", "color": "#111827", "values": world(net_world)}] + [
        {"name": label, "color": c, "values": [_pct_year(net_map.get((s, k), 0.0), rpop.get((s, k), 0.0)) for s in snaps]}
        for k, label, c in palette if any(net_map.get((s, k), 0.0) for s in snaps)]
    net_option = line_option(xs, net_series, unit="%", y_min=None)
    net_option["series"] += band_series(xs, [HISTORY_URBAN[0]] * len(xs), [HISTORY_URBAN[1]] * len(xs), name="Western Europe, history")
    charts.append(chart(
        "migration_urban", "migration", "From the countryside to the towns",
        "Moves by the rank of the place people leave and the place they reach, as a share of all people a year. Net into "
        "towns: people who moved from a rural settlement to a town, city or megalopolis minus those who moved the other "
        "way, as a share of the region's people a year (arrivals counted in the destination's region, departures in the "
        "source's). The band is Western Europe in history, 0.10-0.25 % a year.",
        [view("By kind of move", "%", line_option(xs, flow_series, unit="%", stack=True)),
         view("Net into towns", "%", net_option)], height=420))

    by_type = {(s, t): v for s, t, v in flows.group_by("snapshot_id", "pop_type").agg(pl.col("amount").sum()).iter_rows()}
    types = [t for t in POP_COLOURS if any(by_type.get((s, t), 0.0) for s in snaps)]
    charts.append(chart(
        "migration_types", "migration", "Who moves",
        "People who moved in the month before each save, by pop type (k a month). Peasants and laborers may move only where "
        "the country allows it or their province starves.",
        [view("By pop type", "k", line_option(xs, [{"name": t.title(), "color": POP_COLOURS[t],
                                                    "values": [by_type.get((s, t), 0.0) for s in snaps]} for t in types],
                                               unit="k", stack=True))], height=380))
    return charts


def _history(year: float, col: int) -> float | None:
    if year < HISTORY_MOVES[0][0]:
        return None
    for (y0, *a), (y1, *b) in zip(HISTORY_MOVES, HISTORY_MOVES[1:]):
        if y0 <= year <= y1:
            t = (year - y0) / (y1 - y0)
            return a[col - 1] + t * (b[col - 1] - a[col - 1])
    return HISTORY_MOVES[-1][col]


# --------------------------------------------------------------------------------------------------------
# tables and tiles


def _table(key: str, title: str, head: list[tuple[str, bool]], rows: list[list[str]], caption: str) -> str:
    th = "".join(f"<th{' class=num' if num else ''}>{html.escape(h)}</th>" for h, num in head)
    body = "".join("<tr>" + "".join(f"<td{' class=num' if head[i][1] else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return (f"<section class=card id=table-{key}><header><h3>{html.escape(title)}</h3></header><div class=table-wrap><table>"
            f"<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div><p class=caption>{html.escape(caption)}</p></section>")


def destination_table(run: Any, fig: dict[str, Any], snapshot: str | None, key: str, title: str, caption: str) -> str:
    flows = fig["flows"] if snapshot is None else fig["flows"].filter(pl.col("snapshot_id") == snapshot)
    if flows.is_empty():
        return ""
    top = (flows.group_by("destination").agg(pl.col("amount").sum().alias("k"), pl.col("snapshot_id").n_unique().alias("saves"),
                                              pl.col("abroad").mean().alias("abroad"),
                                              (pl.col("amount").filter(pl.col("pop_type").is_in(["peasants", "laborers"])).sum()).alias("pl"))
           .sort("k", descending=True).head(TOP))
    last = run.snapshots.sort("date_sort")["snapshot_id"][-1] if snapshot is None else snapshot
    info = run.locations.filter(pl.col("snapshot_id") == last).select(pl.col("location_id").cast(pl.Int64), "slug", "rank", "country_tag")
    names = {lid: (slug, rank, tag) for lid, slug, rank, tag in info.iter_rows()}
    labels = getattr(run, "labels", None)
    rows = []
    for dest, k, saves, ab, pl_k in top.iter_rows():
        slug, rank, tag = names.get(dest, (str(dest), "?", "?"))
        place = labels.location(slug) if labels is not None and slug else slug
        rows.append([html.escape(str(place)), html.escape(str(rank or "?").replace("_", " ")), html.escape(str(tag or "–")),
                     f"{k * 1000:,.0f}", f"{pl_k / k * 100:.0f}%" if k else "–", f"{(ab or 0) * 100:.0f}%", f"{saves:,}"])
    return _table(key, title, [("Location", False), ("Rank", False), ("Owner", False), ("People", True),
                               ("Peasants and laborers", True), ("From abroad", True), ("Saves", True)], rows, caption)


def tiles(run: Any, fig: dict[str, Any]) -> list[tuple[str, str, str]]:
    flows = fig["flows"]
    if flows.is_empty():
        return []
    order = [s for s in run.snapshots.sort("date_sort")["snapshot_id"].to_list() if s in fig["saves"]]
    first, last = order[0], order[-1]
    pop = dict(fig["pop"].iter_rows())
    years = dict(run.snapshots.select("snapshot_id", "year").iter_rows())

    def rate(snap: str) -> float:
        return _pct_year(flows.filter(pl.col("snapshot_id") == snap)["amount"].sum(), pop.get(snap, 0.0))

    def net(snap: str) -> float:
        n = net_into_towns(flows.filter(pl.col("snapshot_id") == snap), ["snapshot_id"])
        return _pct_year(n["net"].sum() if not n.is_empty() else 0.0, pop.get(snap, 0.0))

    k = flows.filter(pl.col("snapshot_id") == last)["amount"].sum()
    return [("Moving, a year", f"{rate(last):.3f} %", f"of all people, {years[last]} (first save {years[first]}: {rate(first):.3f} %)"),
            ("Net into towns, a year", f"{net(last):.3f} %", f"of all people, {years[last]} (first save: {net(first):.3f} %)"),
            ("People last month", f"{k * 1000:,.0f}", f"moved to another location before the save of {years[last]}")]


# --------------------------------------------------------------------------------------------------------
# the page


def migration_page_html(run: Any, fig: dict[str, Any]) -> tuple[str, int]:
    from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS, PAGE_JS, _chart_card

    esc = html.escape
    charts = migration_charts(run, fig)
    payload = {"charts": charts, "tables": [], "goods": {}, "groups": []}
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    tile_html = "".join(f"<div class=tile><div class=label>{esc(a)}</div><div class=value>{esc(b)}</div><div class=sub>{esc(c)}</div></div>"
                        for a, b, c in tiles(run, fig))
    if charts:
        order = [s for s in run.snapshots.sort("date_sort")["snapshot_id"].to_list() if s in fig["saves"]]
        body = ("".join(_chart_card(c, payload) for c in charts)
                + destination_table(run, fig, order[-1], "migration-last", "Where people moved, last save",
                                    f"The {TOP} locations that received the most people in the month before the last save.")
                + destination_table(run, fig, None, "migration-run", "Where people moved, the whole run",
                                    f"The {TOP} locations that received the most people over the sampled months (one month "
                                    "before each save, summed); rank and owner as in the last save."))
    else:
        body = ("<p class=lead id=migration-empty>No save of this run holds the migration records in the dataset: its "
                "saves were read by an older save engine.</p>")
    start, end = run.years
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Migration · {esc(run.name)} · {start}–{end} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Migration</h1>
<div class=muted>{esc(run.name)} · {start}–{end} · from each save's record of last month's migrations</div>
<p class=lead style="margin-top:12px">People move between the locations of a market, from places below the market's
average attraction to the most attractive place of their own country, abroad only when their country has none. Each
save keeps the month before it; the rates are that month a year.</p>
<div class=tiles>{tile_html}</div>
{body}
<footer>Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by <code>ppc report</code>. Charts: Apache ECharts.</footer>
</main>
<script id=report-data type="application/json">{data}</script>
<script src="{ECHARTS_URL}"></script>
<script>{PAGE_JS}</script>
</body></html>
"""
    return page, len(charts)


def write_migration_page(run: Any, out: Path, *, dataset: Path, log: Callable[[str], None] = print) -> Path:
    fig = migration_figures(run, dataset)
    page, charts = migration_page_html(run, fig)
    path = out / PAGE
    path.write_text(page, encoding="utf-8")
    log(f"migration page: {charts} charts, {len(fig['saves'])} saves with migration records, {fig['flows'].height} moving pops")
    return path
