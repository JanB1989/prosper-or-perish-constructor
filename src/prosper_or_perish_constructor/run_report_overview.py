"""The run report's main page as an overview (Jan, 2026-11-28): the benchmarks and their headline charts, the game's
speed, the great powers ledger; every other section of the old main page is drawn on the sub page it belongs to
(`MOVED`, `move_sections`), with the old anchors forwarded there. Sections the main build draws for a sub page from the
start (`OWN`: the budget page's unfilled jobs) go the same way, before the moved ones.

- `literacy_chart`: the world's literacy (all people, from the knowledge page's tables) against its target band;
- `ledger_tables`: the great powers in the game's rank order and the largest countries by people, per save, from the
  knowledge page's per-save tables (land owners only, so dead countries never appear);
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping

import polars as pl

from prosper_or_perish_constructor.run_report_charts import (
    BAND_COLOUR, WORLD, _ms, _r, band_series, benchmark, chart, line_option, region_palette, speed_average, speed_segments,
    titleize, view, xaxis,
)

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

LEDGER_POPS = ("nobles", "clergy", "burghers", "laborers", "soldiers", "peasants", "slaves", "tribesmen")
COMMONERS = ("peasants", "laborers", "soldiers")
LARGE_COUNTRIES = 40
GREAT_POWER_ROWS = 20  # the dataset has the game's ranking but not its great power flag (save: great_power, great_power_points)
# old main page section -> (page, title, lead); the sections stay whole, anchors included
MOVED: dict[str, tuple[str, str, str]] = {
    "population": ("knowledge.html", "Population", "Who lives where, and how many have work."),
    "institutions": ("knowledge.html", "Institutions", "How far the institutions have spread: a location has an institution "
                                                         "once its spread reaches 100 %."),
    "buildings": ("budget.html", "Buildings", "Building levels, what they cost to build, and how much of the possible land "
                                              "improvement stands."),
    "countries": ("budget.html", "Countries", "The largest countries by population and by income."),
}
# sections drawn by the main build that belong to a sub page from the start (never on the old main page): they go
# before the moved ones, without the "moved here" line; a page that is missing leaves them on the main page
OWN: dict[str, tuple[str, str, str]] = {
    "jobs": ("budget.html", "Jobs left unfilled", "Building jobs nobody fills, save by save: production buildings and the "
                                                  "others, by class, world region and building type, and whether idle people "
                                                  "of the job's class live where the job is."),
    "food_transition": ("food.html", "Is the pool growing faster than the mouths?",
                        "Victuals per head, the demand they leave unmet, the two store tails and the share of people "
                        "out of subsistence: whether the food pool grows faster than the people eating from it."),
    "crown_spending": ("budget.html", "Crown spending in the markets",
                       "The goods the court, diplomatic and cultural budget sliders buy in the market of each country's capital: "
                       "how much, from which slider, in which part of the world and which goods."),
    "bankruptcies": ("budget.html", "Bankruptcies and debt",
                     "How many countries went bankrupt between two saves, how much debt they carried, and the debt of all countries."),
    "art": ("knowledge.html", "Art", "The works of art of the world: how many stand, of which kind, where, how good, and who holds them."),
}
# the world trade page and the towns page (Jan, 2026-12-10: the goods page is per good; what is about all goods together has
# its own pages): sections of the main build, drawn on a page made for them (PAGE_SHELLS)
TRADE_PAGE, PRICES_PAGE, TOWNS_PAGE = "trade.html", "prices.html", "towns.html"
OWN.update({
    "trade": (TRADE_PAGE, "World trade", "What moved between markets: country trade and burgher trade, trade per goods group "
                                         "and between world regions."),
    "trade_health": (TRADE_PAGE, "Does trade go where goods are short?",
                     "Country trade (merchant capacity) and burgher trade, each by where its goods land, which way the price "
                     "runs and where they leave."),
    "trade_tables": (TRADE_PAGE, "Regions, markets, goods and routes", "The chosen save in tables."),
    "prices": (PRICES_PAGE, "Goods prices and the price of labour",
               "Every good's price against its base price, and whether the world uses more than it makes."),
    "towns": (TOWNS_PAGE, "Town rights and industry", "Which town rights and industry promotions the AI grants, where, and "
                                                      "whether they sit where their goods are made."),
})
# page -> (title, lead): pages that hold nothing but their sections
PAGE_SHELLS: dict[str, tuple[str, str]] = {
    TRADE_PAGE: ("Trade", "All goods together. One good at a time: the goods page."),
    PRICES_PAGE: ("Prices", "All goods together. One good at a time: the goods page."),
    TOWNS_PAGE: ("Towns and industry", "Town rights and industry promotions."),
}
SECTIONS = {**OWN, **MOVED}
MAPS_PAGE = "maps.html"
# the maps page: every video of the report, by topic (keys of the videos; any other video goes last)
MAP_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("World", ("political", "population", "population_change", "development", "unemployment")),
    ("Economy", ("buildings", "investment", "investment_change", "unfilled_jobs", "industry_promotions")),
    ("Trade", ("trade_regions", "trade_routes", "trade_balance")),
    ("Food and disease", ("food_months", "disease")),
    ("Knowledge", ("institutions", "research")),
)
MOVED_MARK = "<!--pp-moved-sections-->"


def literacy_chart(run: RunData, knowledge: Mapping[str, Any]) -> dict[str, Any] | None:
    world = (knowledge or {}).get("world") or {}
    values = world.get("lit_all")
    if not values:
        return None
    x = xaxis(run)
    xs = x["x"].to_list()
    by_year = dict(zip(knowledge["years"], values))
    line = [by_year.get(v) for v in xs]
    option = line_option(xs, [{"name": "World, all people", "values": line, "color": WORLD, "width": 3}], unit="pct", y_max=None)
    target = benchmark(run, "world_literacy")
    colours = [WORLD]
    if target is not None:
        from prosper_or_perish_constructor.run_report_benchmarks import band_values

        lows, highs = band_values(target, xs)
        option["series"] += band_series(xs, [None if v is None else v * 100 for v in lows], [None if v is None else v * 100 for v in highs])
        colours += [BAND_COLOUR, BAND_COLOUR]
    option["color"] = colours
    return chart("world_literacy", "overview", "World literacy against its target band",
                 "The literacy of every pop, weighted by its size (the share of people who can read); the shaded band is where "
                 "historical reconstructions put the world (target band). By pop type and region: the knowledge and work page.",
                 [view("Literacy", "pct", option)], height=380)


PLAGUE_UNTIL = 1600.0  # the recovery chart's last year
PLAGUE_COLOURS = {"western_europe": "#2a78d6", "europe": "#eb6834", "world": WORLD}


def plague_series(run: RunData, area: tuple[str, str] | None) -> list[tuple[float, float]]:
    """(year, people) of an area (None: the world) up to PLAGUE_UNTIL."""
    from prosper_or_perish_constructor.run_report_benchmarks import area_population

    xs = dict(xaxis(run).select("snapshot_id", "x").iter_rows())
    spec = ["world"] if area is None else [area[0], area[1]]
    columns = [c for c in ("snapshot_id", "total_population", "macro_region", "super_region") if c in run.locations.columns]
    return [(x, v) for x, v in area_population(run.locations.select(columns), xs, spec) if x <= PLAGUE_UNTIL]


def plague_chart(run: RunData) -> dict[str, Any] | None:
    """Europe and the world after the Black Death as an index (last save before 1348 = 100): the recovery target years
    shaded upright, the loss target as a flat band, the run's trough and recovery year marked on each line."""
    from prosper_or_perish_constructor.run_report_benchmarks import PLAGUE_START, plague_loss, recovery_year

    def indexed(series: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
        before = [v for x, v in series if x < PLAGUE_START]
        return [(x, v / before[-1] * 100) for x, v in series] if before and before[-1] else None

    def build(areas: list[tuple[str, str, tuple[str, str] | None]], loss_key: str, recovery: bool) -> dict[str, Any] | None:
        series, xs_all = [], []
        for name, colour_key, area in areas:
            raw = plague_series(run, area)
            line = indexed(raw)
            if not line:
                continue
            xs_all = [x for x, _ in line]
            year, _ = recovery_year(raw)
            loss = plague_loss(raw)
            trough = min((p for p in line if PLAGUE_START <= p[0] <= 1362), key=lambda p: p[1], default=None)
            points = []
            if trough is not None and loss is not None:
                points.append({"coord": [_ms(trough[0]), _r(trough[1])], "value": f"-{loss * 100:.0f} %",
                               "label": {"position": "bottom", "fontSize": 11}})
            if recovery and year is not None:
                points.append({"coord": [_ms(year), 100], "value": f"{year:.0f}",
                               "label": {"position": "top" if not series else "bottom", "fontSize": 11}})
            series.append({"type": "line", "name": f"{name}", "color": PLAGUE_COLOURS[colour_key], "showSymbol": False,
                           "lineStyle": {"width": 2.5}, "data": [[_ms(x), _r(v)] for x, v in line],
                           "markPoint": {"symbol": "circle", "symbolSize": 8, "data": points,
                                         "label": {"formatter": "{c}", "color": PLAGUE_COLOURS[colour_key], "fontWeight": "bold"}}})
        if not series:
            return None
        option = line_option(xs_all, [], unit="index", y_min=None)
        option["series"] = series
        option["color"] = [s["color"] for s in series]
        first = series[0]
        first["markLine"] = {"silent": True, "symbol": "none", "label": {"show": False},
                             "lineStyle": {"type": "dashed", "color": "#8a8a86", "width": 1}, "data": [{"yAxis": 100}]}
        areas_ = []
        target = benchmark(run, loss_key)
        if target is not None and target.low is not None and target.high is not None:
            areas_.append([{"yAxis": 100 - target.high * 100, "name": "loss target"}, {"yAxis": 100 - target.low * 100}])
        rec = benchmark(run, "recovery_western_europe") if recovery else None
        if rec is not None and rec.low is not None and rec.high is not None:
            areas_.append([{"xAxis": _ms(rec.low), "name": "back at 100: target years"}, {"xAxis": _ms(rec.high)}])
        if areas_:
            first["markArea"] = {"silent": True, "itemStyle": {"color": BAND_COLOUR, "opacity": 0.13},
                                 "label": {"show": True, "position": "insideTopLeft", "fontSize": 10, "color": BAND_COLOUR}, "data": areas_}
        return option

    europe = build([("Western Europe", "western_europe", ("macro_region", "western_europe")), ("Europe", "europe", ("super_region", "europe"))],
                   "plague_depth_europe", True)
    world = build([("World", "world", None)], "plague_depth_world", False)
    views = [view(label, "index", option) for label, option in (("Europe", europe), ("World", world)) if option is not None]
    if not views:
        return None
    return chart("plague", "overview", "After the Black Death",
                 "People as an index, the last save before 1348 = 100, until 1600. Shaded upright: the years by which Europe should "
                 "be back at 100; shaded flat: how deep the plague should cut (loss target). The dots mark the run's trough "
                 "(with its loss) and the year each line is back at 100.", views, height=420)


def economy_chart(run: RunData) -> dict[str, Any] | None:
    """World output and output per head as an index (the first save = 1) against Maddison's world GDP band; log scale
    when the run leaves the band far behind, so the band stays visible."""
    from prosper_or_perish_constructor.run_report import economy_of
    from prosper_or_perish_constructor.run_report_benchmarks import band_values

    series = economy_of(run)
    if not series:
        return None
    xs = xaxis(run)["x"].to_list()

    def aligned(key: str) -> list[float | None]:
        by = dict(series.get(key) or [])
        return [by.get(x) for x in xs]

    views = []
    for label, main, cross, key in (("Output", "output_index", "tax_index", "world_output"),
                                    ("Per head", "output_per_head_index", "tax_per_head_index", "world_output_per_head")):
        values, nominal = aligned(main), aligned(cross)
        option = line_option(xs, [{"name": "Goods made, constant prices", "values": values, "color": WORLD, "width": 3},
                                  {"name": "Tax base (nominal)", "values": nominal, "color": "#eb6834", "dashed": True}], unit="ratio", y_min=None)
        colours = [WORLD, "#eb6834"]
        target = benchmark(run, key)
        top = max([v for v in values + nominal if v is not None] or [1.0])
        if target is not None:
            lows, highs = band_values(target, xs)
            option["series"] += band_series(xs, lows, highs)
            colours += [BAND_COLOUR, BAND_COLOUR]
            if top > 2 * max(hi for _, _, hi in target.points):
                option["yAxis"] = {"type": "log", "logBase": 2, "axisLabel": {"formatter": "fn:unit:ratio"}}
        option["color"] = colours
        views.append(view(label, "ratio", option))
    return chart("economy", "overview", "World economy against game start",
                 "Goods made in every market at constant default prices, the first save = 1 (no gold amounts), with the "
                 "tax base as a nominal cross-check; the shaded band is world GDP (Maddison) on the same base year, generous. "
                 "A log scale when the run runs far above the band.", views, height=400)


def ledger_tables(run: RunData, knowledge: Mapping[str, Any]) -> list[dict[str, Any]]:
    loaded = (knowledge or {}).get("loaded") or []
    totals = (knowledge or {}).get("totals") or {}
    if not loaded or not any(loaded):
        return []
    regions = {key: label for key, label, _ in region_palette(run)}
    tree = totals.get("points") or 0.0
    columns = [
        {"key": "rank", "label": "Rank", "kind": "num", "unit": "count", "title": "the game's great power rank"},
        {"key": "country", "label": "Country", "kind": "text"},
        {"key": "locations", "label": "Locations", "kind": "num", "unit": "count"},
        {"key": "people", "label": "People", "kind": "num", "unit": "kpeople"},
        {"key": "share", "label": "Share", "kind": "num", "unit": "pct", "title": "share of the world's people"},
        *[{"key": p, "label": titleize(p), "kind": "num", "unit": "kpeople"} for p in LEDGER_POPS],
        {"key": "literacy", "label": "Literacy", "kind": "num", "unit": "pct", "title": "all people, size-weighted"},
        {"key": "commoners", "label": "Commoner literacy", "kind": "num", "unit": "pct", "title": "peasants, laborers and soldiers"},
        {"key": "tax_base", "label": "Tax base", "kind": "num", "unit": "gold", "title": "possible tax of the owned locations, a month"},
        {"key": "tax", "label": "Tax", "kind": "num", "unit": "gold", "title": "tax collected in the owned locations, a month"},
        {"key": "income", "label": "Income", "kind": "num", "unit": "gold", "title": "last month"},
        {"key": "gold", "label": "Treasury", "kind": "num", "unit": "gold"},
        {"key": "levels", "label": "Building levels", "kind": "num", "unit": "count"},
        {"key": "tree", "label": "Tree", "kind": "num", "unit": "pct", "title": "share of the technology tree held (research points)"},
        {"key": "region", "label": "Capital region", "kind": "text"},
    ]
    great, large = [], []
    for flows in loaded:
        if flows is None:
            great.append([])
            large.append([])
            continue
        cells = flows["cells"].filter(pl.col("owner_country_id").is_not_null())
        world = float(flows["cells"]["people"].sum()) or 1.0
        pops = cells.group_by("owner_country_id").agg(
            *[pl.col(f"size_{p}").sum() for p in LEDGER_POPS], *[pl.col(f"lit_{p}").sum() for p in LEDGER_POPS]
        ).rename({"owner_country_id": "country_id"})
        frame = flows["countries"].join(pops, on="country_id", how="left")

        def row(r: dict[str, Any]) -> list[Any]:
            size = sum(r.get(f"size_{p}") or 0.0 for p in LEDGER_POPS)
            lit = sum(r.get(f"lit_{p}") or 0.0 for p in LEDGER_POPS)
            csize = sum(r.get(f"size_{p}") or 0.0 for p in COMMONERS)
            clit = sum(r.get(f"lit_{p}") or 0.0 for p in COMMONERS)
            return [r.get("gp_rank"), run.labels.country(r["tag"], r["name"]), r.get("locations"), _r(r["people"]), _r(r["people"] / world * 100),
                    *[_r(r.get(f"size_{p}")) for p in LEDGER_POPS], _r(lit / size) if size else None, _r(clit / csize) if csize else None,
                    _r(r.get("possible_tax")), _r(r.get("tax")), _r(r.get("income")), _r(r.get("gold")), _r(r.get("levels")),
                    _r(r["tree_points"] / tree * 100) if tree and r.get("tree_points") is not None else None,
                    regions.get(r.get("capital_region") or "", titleize(r.get("capital_region") or ""))]

        great.append([row(r) for r in frame.filter(pl.col("gp_rank").is_not_null() & (pl.col("gp_rank") <= GREAT_POWER_ROWS))
                      .sort("gp_rank").iter_rows(named=True)])
        large.append([row(r) for r in frame.sort("people", descending=True).head(LARGE_COUNTRIES).iter_rows(named=True)])
    labels = xaxis(run)["label"].to_list()
    return [
        {"key": "great_powers", "section": "powers", "title": "Great powers",
         "caption": f"The first {GREAT_POWER_ROWS} countries of the game's great power ranking (country_ai.great_power_rank), in its order. "
                    "The game ranks every country; which of them count as great powers (40 great power points) the save keeps "
                    "but the dataset does not yet, so the cut is ours. Land owners only; people by class in people; tax and income gold a month.",
         "columns": columns, "snapshots": labels, "rows": great, "sort": "rank", "limit": 30, "ascending": True},
        {"key": "large_countries", "section": "powers", "title": f"The {LARGE_COUNTRIES} largest countries",
         "caption": "The same columns for the most populous countries of the save; rank is empty for countries that are no great power.",
         "columns": columns, "snapshots": labels, "rows": large, "sort": "people", "limit": LARGE_COUNTRIES, "collapsed": True},
    ]


# --------------------------------------------------------------------------------------------------------
# moving the old main page sections to their sub pages


def sections_html(payload: dict[str, Any], keys: list[str], maps: list[dict[str, str]], section_videos: Mapping[str, tuple[str, ...]],
                  intros: Mapping[str, str] | None = None) -> str:
    """intros: HTML a section opens with after its lead (tiles, how it counts)."""
    from prosper_or_perish_constructor.run_report import _chart_card, _table_card

    esc = html.escape
    parts = []
    for key in keys:
        _, title, lead = SECTIONS[key]
        charts = [c for c in payload["charts"] if c["section"] == key]
        tables = [t for t in payload["tables"] if t["section"] == key]
        # the videos are on the maps page (Jan, 2026-12-10: every video in one place); the section links to its own
        videos = " · ".join(f"<a href='{MAPS_PAGE}#video-{esc(m['key'])}'>{esc(m['title'])}</a>"
                            for m in maps if m["key"] in section_videos.get(key, ()))
        if not (charts or tables or videos):
            continue
        body = (f"<p class=lead>On the maps page as video: {videos}</p>" if videos else "") + "".join(
            _chart_card(c, payload) for c in charts) + "".join(_table_card(t) for t in tables)
        parts.append(f"<h2 id={key}>{esc(title)}</h2><p class=lead>{esc(lead)}</p>{(intros or {}).get(key, '')}{body}")
    return "".join(parts)


def append_to_page(path: Path, block: str, payload: dict[str, Any], own: str = "") -> bool:
    """Put the page's own sections (`own`) and the moved sections (`block`) at the end of a sub page's main column, with
    their data and the main page's chart script."""
    from prosper_or_perish_constructor.run_report import PAGE_JS

    if not (block or own) or not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    if MOVED_MARK not in text:
        return False
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    moved = f"<div class=moved><p class=lead style='margin-top:40px'>From the run report's overview, moved here:</p>{block}</div>" if block else ""
    text = text.replace(MOVED_MARK, f"{own}{moved}")
    text = text.replace("</body>", f"<script id=report-data type=\"application/json\">{data}</script>\n<script>{PAGE_JS}</script>\n</body>", 1)
    path.write_text(text, encoding="utf-8")
    return True


def page_payload(payload: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    return {**payload, "charts": [c for c in payload["charts"] if c["section"] in keys],
            "tables": [t for t in payload["tables"] if t["section"] in keys]}


def move_sections(out: Path, payload: dict[str, Any], maps: list[dict[str, str]], section_videos: Mapping[str, tuple[str, ...]],
                  intros: Mapping[str, str] | None = None, run_name: str = "") -> dict[str, str]:
    """Every OWN and MOVED section onto its page (when that page is missing it stays on the main page); returns
    section -> the page it went to."""
    by_page: dict[str, list[str]] = {}
    for key, (page, _, _) in SECTIONS.items():
        by_page.setdefault(page, []).append(key)
    placed: dict[str, str] = {}
    esc = html.escape
    for page, keys in by_page.items():
        have = [k for k in keys if sections_html(payload, [k], maps, section_videos)]
        own = sections_html(payload, [k for k in have if k in OWN], maps, section_videos, intros)
        moved = sections_html(payload, [k for k in have if k not in OWN], maps, section_videos, intros)
        shell = bool(page in PAGE_SHELLS and have and not (out / page).is_file())
        if shell:
            (out / page).write_text(shell_page(run_name, *PAGE_SHELLS[page]), encoding="utf-8")
            if len(have) > 1:  # the page's sections as links
                own = "<div class=toc>" + "".join(f"<a href='#{k}'>{esc(SECTIONS[k][1])}</a>" for k in have) + "</div>" + own
        if append_to_page(out / page, moved, page_payload(payload, have), own=own):
            placed.update({k: page for k in have})
        elif shell:
            (out / page).unlink()
    return placed


def shell_page(run_name: str, title: str, lead: str) -> str:
    """A page that holds only sections of the main build (trade, towns): the sections and their data go in at MOVED_MARK."""
    from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS

    esc = html.escape
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · {esc(run_name)} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>{esc(title)}</h1><div class=muted>{esc(run_name)} · {esc(lead)}</div>
{MOVED_MARK}
</main>
<script src="{ECHARTS_URL}"></script>
</body></html>
"""


def redirect_js(placed: Mapping[str, str]) -> str:
    """Old links to a main page section (index.html#trade) go on to its new page."""
    return ("(() => { const M = " + json.dumps({k: f"{v}#{k}" for k, v in placed.items()})
            + "; const h = location.hash.slice(1); if (M[h]) location.replace(M[h]); })();")


def maps_page(run_name: str, years: tuple[int, int], maps: list[dict[str, str]]) -> str:
    """Every video of the report on one page, by topic (MAP_GROUPS)."""
    from prosper_or_perish_constructor.run_report import PAGE_CSS, _video_card

    esc = html.escape
    by_key = {m["key"]: m for m in maps}
    grouped = {k for _, keys in MAP_GROUPS for k in keys}
    groups = [(title, [by_key[k] for k in keys if k in by_key]) for title, keys in MAP_GROUPS]
    groups.append(("Other", [m for m in by_key.values() if m["key"] not in grouped]))
    groups = [(title, items) for title, items in groups if items]
    toc = "<div class=toc>" + "".join(f"<a href='#maps-{i}'>{esc(t)}</a>" for i, (t, _) in enumerate(groups)) + "</div>" if len(groups) > 1 else ""
    body = "".join(f"<h2 id=maps-{i}>{esc(title)}</h2><div class=grid>{''.join(_video_card(m) for m in items)}</div>"
                   for i, (title, items) in enumerate(groups))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Maps · {esc(run_name)} · {years[0]}–{years[1]} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Maps</h1><div class=muted>{esc(run_name)} · {years[0]}–{years[1]} · every video of the report, one frame per save</div>
{toc}{body}
</main></body></html>
"""
