"""The run report's main page as an overview (Jan, 2026-11-28): the benchmarks and their headline charts, the game's
speed, the great powers ledger; every other section of the old main page is drawn on the sub page it belongs to
(`MOVED`, `move_sections`), with the old anchors forwarded there.

- `literacy_chart`: the world's literacy (all people, from the knowledge page's tables) against its target band;
- `ledger_tables`: the great powers in the game's rank order and the largest countries by people, per save, from the
  knowledge page's per-save tables (land owners only, so dead countries never appear);
- `speed_comparison`: game years per real minute of every run in the dataset (save file times kept in the manifest).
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
    "trade": ("goods.html", "Trade", "What moved between markets and what did not: the routes and the trade balance of every "
                                     "market as videos, then trade per goods group, per good and per market."),
    "prices": ("goods.html", "Prices", "Every good's price against its base price, and whether the world uses more than it makes."),
    "towns": ("goods.html", "Town rights & industry", "Which town rights and industry promotions the AI grants, where, and "
                                                      "whether they sit where their goods are made."),
    "buildings": ("budget.html", "Buildings", "Building levels, what they cost to build, and how much of the possible land "
                                              "improvement stands."),
    "countries": ("budget.html", "Countries", "The largest countries by population and by income."),
}
MAPS_PAGE = "maps.html"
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


def recovery_marks(run: RunData, option: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    """The Black Death recovery benchmarks on the world population chart: the target years shaded, the run's years as lines."""
    if not option.get("series"):
        return
    first = option["series"][0]
    marks, areas = [], []
    for key, label in (("recovery_western_europe", "Western Europe"), ("recovery_europe", "Europe")):
        target = benchmark(run, key)
        if target is None:
            continue
        if not areas and target.low is not None and target.high is not None:
            areas.append([{"xAxis": _ms(target.low), "name": "back at the 1347 level (target band)"}, {"xAxis": _ms(target.high)}])
        row = next((r for r in rows if r["id"] == key), None)
        if row and row.get("value"):
            marks.append({"xAxis": _ms(row["value"]), "label": {"formatter": f"{label} back {row['value']:.0f}", "fontSize": 10}})
    if areas:
        first["markArea"] = {"silent": True, "itemStyle": {"color": BAND_COLOUR, "opacity": 0.1},
                             "label": {"show": True, "position": "insideTop", "fontSize": 10}, "data": areas}
    if marks:
        first["markLine"] = {"silent": True, "symbol": "none", "lineStyle": {"type": "dotted", "color": "#8a8a86"}, "data": marks}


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


def speed_comparison(dataset: Path, current: str) -> list[dict[str, Any]]:
    """[{run, name, years_per_minute, hours, saves}] for every run in the dataset with at least 20 saves, oldest first."""
    manifest = pl.read_parquet(dataset / "manifest.parquet")
    out = []
    for (playthrough,), part in manifest.group_by("playthrough_id"):
        if part.height < 20 or part["mtime"].null_count() == part.height:
            continue
        snapshots = part.select("snapshot_id", "date", "year", "date_sort", "mtime").unique("snapshot_id").sort("date_sort")
        holder = type("Run", (), {"snapshots": snapshots})()
        segments = speed_segments(xaxis(holder), snapshots)
        average = speed_average(segments)
        if average is None:
            continue
        branch = playthrough[36:].lstrip("_")  # a reloaded older save: <id>_r<yyyy_mm_dd>
        name = playthrough[:8] + (f" ({branch[:5]})" if branch else "")
        out.append({"run": playthrough, "name": name, "current": playthrough == current,
                    "years_per_minute": 60.0 / average, "hours": (snapshots["mtime"].max() - snapshots["mtime"].min()) / 3600,
                    "started": float(snapshots["mtime"].min()), "saves": snapshots.height})
    return sorted(out, key=lambda r: r["started"])


def comparison_view(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if len(rows) < 2:
        return None
    option = {
        "tooltip": {"trigger": "axis", "confine": True}, "grid": {"left": 8, "right": 20, "top": 20, "bottom": 30, "containLabel": True},
        "xAxis": {"type": "category", "data": [r["name"] for r in rows], "axisLabel": {"interval": 0, "rotate": 30}},
        "yAxis": {"type": "value", "name": "game years per minute"},
        "series": [{"type": "bar", "name": "Game years per minute", "data": [
            {"value": _r(r["years_per_minute"]), "itemStyle": {"color": WORLD if r["current"] else "#6da7ec"}} for r in rows]}],
    }
    return view("Runs compared", "num", option)


# --------------------------------------------------------------------------------------------------------
# moving the old main page sections to their sub pages


def sections_html(payload: dict[str, Any], keys: list[str], maps: list[dict[str, str]], section_videos: Mapping[str, tuple[str, ...]]) -> str:
    from prosper_or_perish_constructor.run_report import _chart_card, _table_card, _video_card

    esc = html.escape
    parts = []
    for key in keys:
        _, title, lead = MOVED[key]
        charts = [c for c in payload["charts"] if c["section"] == key]
        tables = [t for t in payload["tables"] if t["section"] == key]
        videos = "".join(_video_card(m) for m in maps if m["key"] in section_videos.get(key, ()))
        if not (charts or tables or videos):
            continue
        body = (f"<div class=grid>{videos}</div>" if videos else "") + "".join(_chart_card(c, payload) for c in charts) + "".join(
            _table_card(t) for t in tables)
        parts.append(f"<h2 id={key}>{esc(title)}</h2><p class=lead>{esc(lead)}</p>{body}")
    return "".join(parts)


def append_to_page(path: Path, block: str, payload: dict[str, Any]) -> bool:
    """Put the moved sections at the end of a sub page's main column, with their data and the main page's chart script."""
    from prosper_or_perish_constructor.run_report import PAGE_JS

    if not block or not path.is_file():
        return False
    text = path.read_text(encoding="utf-8")
    if MOVED_MARK not in text:
        return False
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    text = text.replace(MOVED_MARK, f"<div class=moved><p class=lead style='margin-top:40px'>From the run report's overview, moved here:</p>{block}</div>")
    text = text.replace("</body>", f"<script id=report-data type=\"application/json\">{data}</script>\n<script>{PAGE_JS}</script>\n</body>", 1)
    path.write_text(text, encoding="utf-8")
    return True


def page_payload(payload: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    return {**payload, "charts": [c for c in payload["charts"] if c["section"] in keys],
            "tables": [t for t in payload["tables"] if t["section"] in keys]}


def move_sections(out: Path, payload: dict[str, Any], maps: list[dict[str, str]], section_videos: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    """Every MOVED section onto its page (or, when that page is missing, onto maps.html's sibling: it stays on the main
    page); returns section -> the page it went to."""
    by_page: dict[str, list[str]] = {}
    for key, (page, _, _) in MOVED.items():
        by_page.setdefault(page, []).append(key)
    placed: dict[str, str] = {}
    for page, keys in by_page.items():
        have = [k for k in keys if sections_html(payload, [k], maps, section_videos)]
        if append_to_page(out / page, sections_html(payload, have, maps, section_videos), page_payload(payload, have)):
            placed.update({k: page for k in have})
    return placed


def redirect_js(placed: Mapping[str, str]) -> str:
    """Old links to a main page section (index.html#trade) go on to its new page."""
    return ("(() => { const M = " + json.dumps({k: f"{v}#{k}" for k, v in placed.items()})
            + "; const h = location.hash.slice(1); if (M[h]) location.replace(M[h]); })();")


def maps_page(run_name: str, years: tuple[int, int], cards: str) -> str:
    from prosper_or_perish_constructor.run_report import PAGE_CSS

    esc = html.escape
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Maps · {esc(run_name)} · {years[0]}–{years[1]} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Maps</h1><div class=muted>{esc(run_name)} · {years[0]}–{years[1]} · one frame per save</div>
<div class=grid style="margin-top:20px">{cards}</div>
</main></body></html>
"""
