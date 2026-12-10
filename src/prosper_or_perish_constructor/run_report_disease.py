"""Disease page of the run report (disease.html): who died of which disease, where and when.

Sources (engine tables, eu5-game-parser): `disease_deaths` (each country's deaths per outbreak, k people, cumulative:
the save keeps every outbreak since game start, also after it died out and after the country died) and
`disease_location_state` (each disease's state per location; its resistance rises where the disease passed: Black
Death 1347-1352 in Western Europe from about 0.06 to 1.0, correlation with the location's population change -0.94).
The game's monthly population records never book disease deaths, and the outbreaks' own location lists miss most of
the places they struck.

Placing the deaths: the deaths of a window are the difference of two saves, per outbreak shared among the countries
whose count rose (a country's records can pass to another country, which would count them twice: 51 M of 499 M in
run 884e49e6), so every window adds up to what the save adds. They go to the
country's locations where that disease's resistance rose since the save before, weighted by people x the rise (owner
at the window's end, else at its start); a country without such a location spreads them over its land by people;
a country without land at either end leaves them unplaced. The first window has no save before it: there the rise is
over the disease's most common resistance in that save (the setup value most locations still hold).
"""

from __future__ import annotations

import html
import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

GAME_START = 1337.25  # 1337.4.1, the start of the first window
UNATTRIBUTED = "unattributed"
PAGE = "disease.html"
VIDEO_KEY = "disease"
# disease groups: (key, label, colour on the page, colour on the dark map, members). Three hues and a neutral grey:
# the map shows every pair side by side, so more hues would not stay apart (validated, dataviz skill).
GROUPS: tuple[tuple[str, str, str, tuple[int, int, int], tuple[str, ...]], ...] = (
    ("plague", "Plague", "#2a78d6", (57, 135, 229), ("bubonic_plague",)),
    ("smallpox", "Smallpox", "#eb6834", (217, 89, 38), ("smallpox",)),
    ("great_pestilence", "Great Pestilence", "#1baf7a", (25, 158, 112), ("great_pestilence",)),
    ("other", "Other diseases", "#8a8f98", (196, 200, 207), ()),
)
OTHER = "other"
DISEASE_NAMES = {"bubonic_plague": "plague", "egyptian_plague": "Egyptian plague", "great_pestilence": "Great Pestilence"}
MAP_FLOOR, MAP_FULL = 0.3, 30.0  # deaths per 1,000 people a year: faintest tint and full colour on the map
WAVES = 15  # rows of the largest waves table


def group_of(disease: str) -> str:
    return next((key for key, _, _, _, members in GROUPS if disease in members), OTHER)


def group_expr(column: str = "disease") -> pl.Expr:
    mapping = {d: key for key, _, _, _, members in GROUPS for d in members}
    return pl.col(column).replace_strict(mapping, default=OTHER, return_dtype=pl.String)


def disease_name(disease: str) -> str:
    return DISEASE_NAMES.get(disease, disease.replace("_", " "))


# --------------------------------------------------------------------------------------------------------
# placing the deaths


KEYS = ["country_id", "disease"]


def _share(frame: pl.DataFrame, weight: str) -> pl.DataFrame:
    return frame.with_columns((pl.col("new") * pl.col(weight) / pl.col(weight).sum().over(KEYS)).alias("deaths"))


def place_window(new: pl.DataFrame, rise: pl.DataFrame | None, end: pl.DataFrame, start: pl.DataFrame | None) -> pl.DataFrame:
    """One window. new: country_id, disease, new (k people); rise: disease, location_id, rise (> 0: the disease's
    resistance there went up since the save before; None for the first window); end / start: location_id, owner,
    people at the window's end / start. Returns location_id (null: unplaced), disease, deaths."""
    end = end.filter(pl.col("people") > 0)
    pieces = []
    rest = new
    steps: list[tuple[pl.DataFrame, str]] = []
    if rise is not None:
        struck = rise.join(end, on="location_id").with_columns((pl.col("people") * pl.col("rise")).alias("w"))
        steps.append((struck.rename({"owner": "country_id"}), "w"))
        if start is not None:
            steps.append((struck.drop("owner").join(start.select("location_id", pl.col("owner").alias("country_id")), on="location_id"), "w"))
    steps.append((end.rename({"owner": "country_id"}), "people"))
    if start is not None:
        steps.append((start.filter(pl.col("people") > 0).rename({"owner": "country_id"}), "people"))
    for candidates, weight in steps:
        on = KEYS if "disease" in candidates.columns else ["country_id"]
        hit = rest.join(candidates, on=on)
        pieces.append(_share(hit, weight))
        rest = rest.join(hit.select(KEYS).unique(), on=KEYS, how="anti")
    columns = [pl.col("location_id").cast(pl.Int64), pl.col("disease"), pl.col("deaths").cast(pl.Float64)]
    placed = [piece.select(columns) for piece in pieces if not piece.is_empty()]
    placed.append(rest.select(pl.lit(None, dtype=pl.Int64).alias("location_id"), "disease", pl.col("new").cast(pl.Float64).alias("deaths")))
    return pl.concat(placed).group_by("location_id", "disease").agg(pl.col("deaths").sum())


def new_deaths(cum: pl.DataFrame, previous: pl.DataFrame | None) -> pl.DataFrame:
    """cum / previous: outbreak_id, country_id, disease, deaths (cumulative at the window's end / start). Returns
    country_id, disease, new: per outbreak the net rise (the sum of every country's change, at least 0) shared among
    the countries whose count rose, by their rise."""
    keys = ["outbreak_id", "country_id", "disease"]
    if previous is None:
        change = cum.rename({"deaths": "d"})
    else:
        change = (cum.join(previous, on=keys, how="full", suffix="_0", coalesce=True)
                  .select(*keys, (pl.col("deaths").fill_null(0.0) - pl.col("deaths_0").fill_null(0.0)).alias("d")))
    change = change.with_columns(pl.col("d").clip(lower_bound=0.0).alias("up"))
    change = change.with_columns((pl.col("d").sum().over("outbreak_id").clip(lower_bound=0.0)
                                  / pl.col("up").sum().over("outbreak_id")).fill_nan(0.0).alias("scale"))
    return (change.filter(pl.col("up") > 0).with_columns((pl.col("up") * pl.col("scale")).alias("new"))
            .group_by(KEYS).agg(pl.col("new").sum()).filter(pl.col("new") > 1e-9))


def place_deaths(deaths: dict[str, pl.DataFrame], states: dict[str, pl.DataFrame], order: list[str],
                 locations: pl.DataFrame) -> pl.DataFrame:
    """deaths / states: per snapshot the engine tables (outbreak_id, country_id, disease, deaths cumulative / disease, location_id,
    resistance); order: the run's snapshots by date; locations: snapshot_id, location_id, owner_country_id,
    total_population. Returns snapshot_id, location_id (null: unplaced), disease, deaths (k people in the window
    ending at that save; the first save with the tables: since game start)."""
    out = []
    previous: pl.DataFrame | None = None
    start: pl.DataFrame | None = None
    resistance: pl.DataFrame | None = None
    by_snapshot = locations.partition_by("snapshot_id", as_dict=True)
    for snap in order:
        if snap not in deaths:
            continue
        cum = (deaths[snap].filter(pl.col("country_id").is_not_null() & pl.col("outbreak_id").is_not_null())
               .group_by("outbreak_id", "country_id", "disease").agg(pl.col("deaths").sum()))
        new = new_deaths(cum, previous)
        state = states.get(snap)
        rise = None
        if state is not None and resistance is None and previous is None:
            # the first window: over the setup value (the most common resistance of the disease)
            resistance = state.join(state.group_by("disease").agg(pl.col("resistance").mode().min().alias("setup")), on="disease").select(
                "disease", "location_id", pl.col("setup").alias("resistance"))
        if state is not None and resistance is not None:
            rise = (state.join(resistance.rename({"resistance": "before"}), on=["disease", "location_id"], how="left")
                    .select("disease", "location_id", (pl.col("resistance") - pl.col("before").fill_null(0)).cast(pl.Float64).alias("rise"))
                    .filter(pl.col("rise") > 0))
        locs = by_snapshot.get((snap,), pl.DataFrame(schema={"location_id": pl.Int64, "owner_country_id": pl.Int64, "total_population": pl.Float64}))
        end = locs.select(pl.col("location_id").cast(pl.Int64), pl.col("owner_country_id").cast(pl.Int64).alias("owner"),
                          pl.col("total_population").fill_null(0.0).alias("people")).filter(pl.col("owner").is_not_null())
        if not new.is_empty():
            placed = place_window(new.with_columns(pl.col("country_id").cast(pl.Int64)), rise, end, start)
            out.append(placed.with_columns(pl.lit(snap).alias("snapshot_id")))
        previous, start = cum, end
        resistance = state  # a save without the state: the next window spreads over the land
    if not out:
        return pl.DataFrame(schema={"snapshot_id": pl.String, "location_id": pl.Int64, "disease": pl.String, "deaths": pl.Float64})
    return pl.concat(out).select("snapshot_id", "location_id", "disease", "deaths")


def region_deaths(placed: pl.DataFrame, locations: pl.DataFrame) -> pl.DataFrame:
    """snapshot_id, disease, macro_region, super_region, deaths: the placed deaths per world region (unplaced and
    regionless locations as UNATTRIBUTED)."""
    regions = locations.select(pl.col("location_id").cast(pl.Int64), "macro_region", "super_region").unique("location_id")
    return (placed.join(regions, on="location_id", how="left")
            .with_columns(pl.col("macro_region").fill_null(UNATTRIBUTED), pl.col("super_region").fill_null(UNATTRIBUTED))
            .group_by("snapshot_id", "disease", "macro_region", "super_region").agg(pl.col("deaths").sum()))


def load_disease(dataset: Path, playthrough: str, order: list[str], locations: pl.DataFrame) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(placed deaths per location, deaths per region) of a run; both empty when no snapshot has the tables."""
    root = dataset / "tables"
    deaths: dict[str, pl.DataFrame] = {}
    states: dict[str, pl.DataFrame] = {}
    for snap in order:
        path = root / "disease_deaths" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        if not path.is_file():
            continue
        deaths[snap] = pl.read_parquet(path, columns=["outbreak_id", "country_id", "disease", "deaths"]).with_columns(
            pl.col("outbreak_id").cast(pl.Int64), pl.col("country_id").cast(pl.Int64), pl.col("deaths").cast(pl.Float64))
        where = root / "disease_location_state" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        if where.is_file():
            states[snap] = (pl.read_parquet(where, columns=["disease", "location_id", "resistance"])
                            .filter(pl.col("location_id").is_not_null() & pl.col("resistance").is_not_null())
                            .with_columns(pl.col("location_id").cast(pl.Int64), pl.col("resistance").cast(pl.Int64))
                            .unique(["disease", "location_id"]))
    placed = place_deaths(deaths, states, order, locations.select("snapshot_id", "location_id", "owner_country_id", "total_population"))
    return placed, region_deaths(placed, locations)


# --------------------------------------------------------------------------------------------------------
# figures shared by the page and the map


def _windows(run: Any) -> pl.DataFrame:
    """snapshot_id, x, year, label (end year), span ("1347–1352"), years: the saves with deaths, in order."""
    from prosper_or_perish_constructor.run_report_charts import xaxis

    saves = set(run.disease["snapshot_id"].unique().to_list()) if not run.disease.is_empty() else set()
    x = xaxis(run).filter(pl.col("snapshot_id").is_in(sorted(saves))).sort("x")
    xs = x["x"].to_list()
    starts = [GAME_START] + xs[:-1]
    years = x["year"].to_list()
    first = [1337] + years[:-1]
    return x.select("snapshot_id", "x", "year").with_columns(
        pl.Series("years", [max(b - a, 1e-6) for a, b in zip(starts, xs)]),
        pl.Series("label", [str(y) for y in years]),
        pl.Series("span", [f"{a}–{b}" for a, b in zip(first, years)]))


def _people(run: Any, windows: pl.DataFrame) -> pl.DataFrame:
    """snapshot_id, macro_region, people (k): each region's people over the window ending at the save (the mean of
    the window's two ends; the first window: its end), plus macro_region "world"."""
    from prosper_or_perish_constructor.run_report_charts import land_region_expr

    per = (run.locations.filter(land_region_expr()).group_by("snapshot_id", "macro_region")
           .agg(pl.col("total_population").sum().alias("p")))
    per = pl.concat([per, per.group_by("snapshot_id").agg(pl.col("p").sum()).with_columns(pl.lit("world").alias("macro_region"))
                     .select("snapshot_id", "macro_region", "p")])
    order = windows.select("snapshot_id", pl.int_range(pl.len()).alias("i"))
    per = per.join(order, on="snapshot_id")
    before = per.select(pl.col("i") + 1, "macro_region", pl.col("p").alias("p0"))
    return (per.join(before, on=["i", "macro_region"], how="left")
            .with_columns(pl.when(pl.col("p0").is_null()).then(pl.col("p")).otherwise((pl.col("p") + pl.col("p0")) / 2).alias("people"))
            .select("snapshot_id", "macro_region", "people"))


# --------------------------------------------------------------------------------------------------------
# charts


def _cat_bars(labels: list[str], series: list[dict[str, Any]], unit: str, spans: list[str]) -> dict[str, Any]:
    """Stacked bars on a category axis; a window far above the rest (the Black Death) is cut off at the scale's top
    with its value written next to it, so the other windows stay readable."""
    totals = [sum(s["values"][i] or 0.0 for s in series) for i in range(len(labels))]
    ranked = sorted(totals, reverse=True)
    y_axis: dict[str, Any] = {"type": "value", "axisLabel": {"formatter": f"fn:unit:{unit}"}, "splitLine": {"lineStyle": {"opacity": 0.4}}}
    marks: list[dict[str, Any]] = []
    if len(ranked) > 2 and ranked[1] > 0 and ranked[0] > 2.2 * ranked[1]:
        top = ranked[1] * 1.3
        y_axis["max"] = float(f"{top:.2g}")
        for i, total in enumerate(totals):
            if total > y_axis["max"]:
                shown = f"{total:.0f}‰ a year" if unit == "permille" else f"{total:.0f}M"
                marks.append({"coord": [i, y_axis["max"] * 0.94], "value": total, "label": {"formatter": f"{spans[i]}: {shown}, off the scale"}})
    out = []
    for s in series:
        out.append({"type": "bar", "name": s["name"], "stack": "deaths", "clip": True, "barCategoryGap": "18%",
                    "data": [None if v is None else round(v, 5) for v in s["values"]], "emphasis": {"focus": "series"}})
    if marks and out:
        out[-1]["markPoint"] = {"symbol": "triangle", "symbolSize": 9, "symbolRotate": 0, "itemStyle": {"color": "#8a8f98"},
                                "label": {"show": True, "position": "right", "fontSize": 11, "color": "#8a8f98"}, "data": marks}
    return {
        "color": [s["color"] for s in series],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "formatter": f"fn:cat:{unit}", "confine": True},
        "legend": {"top": 0, "left": 0},
        "grid": {"left": 8, "right": 20, "top": 40, "bottom": 10, "containLabel": True},
        "xAxis": {"type": "category", "data": labels, "axisLabel": {"hideOverlap": True}, "axisTick": {"alignWithLabel": True}},
        "yAxis": y_axis,
        "series": out,
    }


def disease_figures(run: Any) -> dict[str, Any]:
    """Everything the page draws: windows, people, deaths per window x region x group."""
    windows = _windows(run)
    frame = run.disease.with_columns(group_expr().alias("group"))
    people = _people(run, windows)
    return {"windows": windows, "frame": frame, "people": people}


def disease_charts(run: Any, figures: dict[str, Any]) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import SEQUENTIAL_HEAT, chart, heat_option, region_palette, view

    windows, frame, people = figures["windows"], figures["frame"], figures["people"]
    if windows.is_empty():
        return []
    snaps = windows["snapshot_id"].to_list()
    labels, spans, years = windows["label"].to_list(), windows["span"].to_list(), windows["years"].to_list()
    world_people = dict(people.filter(pl.col("macro_region") == "world").select("snapshot_id", "people").iter_rows())

    def per_window(sub: pl.DataFrame) -> list[float]:
        got = dict(sub.group_by("snapshot_id").agg(pl.col("deaths").sum()).iter_rows())
        return [float(got.get(s, 0.0)) for s in snaps]

    by_group = {key: per_window(frame.filter(pl.col("group") == key)) for key, *_ in GROUPS}
    shown = [g for g in GROUPS if sum(by_group[g[0]]) > 0]
    rate = [_series(label, [v / y / world_people[s] * 1000 if world_people.get(s) else None
                            for v, y, s in zip(by_group[key], years, snaps)], colour) for key, label, colour, _, _ in shown]
    count = [_series(label, [v / 1000 for v in by_group[key]], colour) for key, label, colour, _, _ in shown]
    charts = [chart(
        "disease_waves", "disease", "Disease deaths every five years",
        "Each bar is the time since the save before (about five years), split by disease. Per 1,000 people a year is "
        "against the world's people over those years. A window far above the others is cut off at the top of the scale "
        "and named, so the later waves stay readable; its full value is in the tooltip. Other diseases: typhus, measles, "
        "influenza, malaria and the Egyptian plague.",
        [view("Per 1,000 people a year", "permille", _cat_bars(labels, rate, "permille", spans), labels=spans),
         view("Deaths", "mpeople", _cat_bars(labels, count, "mpeople", spans), labels=spans)], height=420)]

    palette = [p for p in region_palette(run)]
    region_people = {(s, r): v for s, r, v in people.iter_rows()}
    views = []
    for key, title in [("all", "All diseases"), *[(g[0], g[1]) for g in shown]]:
        sub = frame if key == "all" else frame.filter(pl.col("group") == key)
        cells = dict(((s, r), d) for s, r, d in sub.group_by("snapshot_id", "macro_region").agg(pl.col("deaths").sum()).iter_rows())
        main = {}
        if key == "all":
            top = (frame.group_by("snapshot_id", "macro_region", "disease").agg(pl.col("deaths").sum())
                   .sort("deaths", descending=True).unique(["snapshot_id", "macro_region"], keep="first"))
            main = {(s, r): disease_name(d) for s, r, d, _ in top.iter_rows()}
        data, rates = [], []
        for yi, (region, _, _) in enumerate(palette):
            for xi, s in enumerate(snaps):
                deaths = cells.get((s, region), 0.0)
                p = region_people.get((s, region))
                value = deaths / years[xi] / p * 1000 if p else None
                if value is None:
                    continue
                rates.append(value)
                row = [xi, yi, value, value, deaths / 1000]
                if key == "all":
                    row.append(main.get((s, region), "–"))
                data.append(row)
        positive = sorted(v for v in rates if v > 0)
        cap = max(1.0, float(f"{positive[int(0.97 * (len(positive) - 1))]:.1g}")) if positive else 1.0
        for row in data:
            row[2] = min(row[2], cap)
        fields = [["Deaths per 1,000 people a year", 3, "permille"], ["Deaths in the window", 4, "mpeople"]]
        if key == "all":
            fields.append(["Deadliest disease", 5, "text"])
        option = heat_option(spans, [label for _, label, _ in palette], data, vmin=0.0, vmax=cap, colors=SEQUENTIAL_HEAT,
                             scale_label="fn:unit:permille")
        views.append(view(title, "permille", option, fields=fields))
    charts.append(chart(
        "disease_regions", "disease", "Where the deaths fell: world regions every five years",
        "Deaths per 1,000 people a year in each world region (rows) over the years up to each save (columns). The save "
        "books deaths per country; they are placed on the country's locations where that disease's resistance rose since "
        "the save before (the mark it leaves where it passed), weighted by people. The colour scale stops at the 97th percentile, so the Black Death and the worst waves show at full "
        "colour; the tooltip has the exact figure.", views, height=150 + 22 * len(palette)))
    return charts


def _series(name: str, values: list[float | None], colour: str) -> dict[str, Any]:
    return {"name": name, "values": values, "color": colour}


# --------------------------------------------------------------------------------------------------------
# tables and tiles (plain HTML: one table for the whole run, nothing to pick)


def _m(v: float) -> str:
    """k people -> millions as text."""
    if v < 0.5:
        return "–"
    m = v / 1000
    return f"{m:.0f}M" if m >= 100 else f"{m:.1f}M" if m >= 1 else f"{m * 1000:.0f}k"


def _pm(v: float | None) -> str:
    return "–" if v is None else f"{v:.0f}‰" if v >= 10 else f"{v:.1f}‰" if v >= 1 else f"{v:.2f}‰"


def region_table(run: Any, figures: dict[str, Any]) -> str:
    from prosper_or_perish_constructor.run_report_charts import region_palette

    windows, frame, people = figures["windows"], figures["frame"], figures["people"]
    years = dict(windows.select("snapshot_id", "years").iter_rows())
    person_years = (people.with_columns(pl.col("snapshot_id").replace_strict(years, default=0.0, return_dtype=pl.Float64).alias("y"))
                    .group_by("macro_region").agg((pl.col("people") * pl.col("y")).sum().alias("py")))
    py = dict(person_years.iter_rows())
    last = run.snapshots["snapshot_id"][-1]
    now = dict(run.locations.filter(pl.col("snapshot_id") == last).group_by("macro_region").agg(pl.col("total_population").sum()).iter_rows())
    deaths = frame.group_by("macro_region", "group").agg(pl.col("deaths").sum())
    cell = {(r, g): d for r, g, d in deaths.iter_rows()}
    shown = [g for g in GROUPS if any(k[1] == g[0] for k in cell)]
    rows = []
    for key, label, _ in [*region_palette(run), ("world", "World", None)]:
        total = sum(d for (r, _), d in cell.items() if r == key or key == "world")
        if key != "world" and total <= 0:
            continue
        p = py.get(key)
        rate = total / p * 1000 if p else None
        rows.append((key == "world", rate or 0.0, f"<tr{' style=font-weight:600' if key == 'world' else ''}><td>{html.escape(label)}</td>"
                     f"<td class=num>{_m(sum(now.values()) if key == 'world' else now.get(key, 0.0))}</td><td class=num>{_m(total)}</td>"
                     f"<td class=num>{_pm(rate)}</td>"
                     + "".join(f"<td class=num>{_m(sum(d for (r, gg), d in cell.items() if gg == g and (r == key or key == 'world')))}</td>"
                               for g, *_ in shown) + "</tr>"))
    rows.sort(key=lambda r: (r[0], -r[1]))
    unplaced = sum(d for (r, _), d in cell.items() if r == UNATTRIBUTED)
    head = "".join(f"<th class=num>{html.escape(label)}</th>" for _, label, *_ in shown)
    note = f" {_m(unplaced)} deaths could not be placed (countries without land at both ends of their window)." if unplaced >= 50 else ""
    return (f"<section class=card id=table-disease-regions><header><h3>Deaths by world region, 1337–{run.years[1]}</h3></header>"
            f"<div class=table-wrap><table><thead><tr><th>Region</th><th class=num>People {run.years[1]}</th><th class=num>Deaths</th>"
            f"<th class=num>Per 1,000 a year</th>{head}</tr></thead><tbody>{''.join(r[2] for r in rows)}</tbody></table></div>"
            f"<p class=caption>All deaths since the game start; per 1,000 a year is against the region's people over the run. "
            f"Regions with the highest rate first.{note}</p></section>")


def waves_table(run: Any, figures: dict[str, Any]) -> str:
    from prosper_or_perish_constructor.run_report_charts import region_palette

    windows, frame, people = figures["windows"], figures["frame"], figures["people"]
    info = {s: (span, y) for s, span, y in windows.select("snapshot_id", "span", "years").iter_rows()}
    names = {key: label for key, label, _ in region_palette(run)}
    region_people = {(s, r): v for s, r, v in people.iter_rows()}
    waves = frame.group_by("snapshot_id", "group").agg(pl.col("deaths").sum()).sort("deaths", descending=True).head(WAVES)
    rows = []
    for snap, group, deaths in waves.iter_rows():
        span, years = info.get(snap, ("?", 5.0))
        world = region_people.get((snap, "world"))
        hit = (frame.filter((pl.col("snapshot_id") == snap) & (pl.col("group") == group) & (pl.col("macro_region") != UNATTRIBUTED))
               .group_by("macro_region").agg(pl.col("deaths").sum()))
        ranked = sorted(((d / years / region_people[(snap, r)] * 1000, r) for r, d in hit.iter_rows() if region_people.get((snap, r))),
                        reverse=True)[:3]
        hardest = ", ".join(f"{html.escape(names.get(r, r))} {_pm(v)}" for v, r in ranked)
        label = next(lab for key, lab, *_ in GROUPS if key == group)
        rows.append(f"<tr><td>{span}</td><td>{html.escape(label)}</td><td class=num>{_m(deaths)}</td>"
                    f"<td class=num>{_pm(deaths / years / world * 1000 if world else None)}</td><td class=wide>{hardest}</td></tr>")
    return (f"<section class=card id=table-disease-waves><header><h3>The {WAVES} deadliest windows</h3></header>"
            f"<div class=table-wrap><table><thead><tr><th>Years</th><th>Disease</th><th class=num>Deaths</th>"
            f"<th class=num>World, per 1,000 a year</th><th>Hardest hit, per 1,000 a year</th></tr></thead><tbody>{''.join(rows)}</tbody></table></div>"
            f"<p class=caption>The windows between two saves with the most deaths of one disease group. A wave that lasts "
            f"longer than one window shows up in each of them.</p></section>")


def tiles(run: Any, figures: dict[str, Any]) -> list[tuple[str, str, str]]:
    windows, frame, people = figures["windows"], figures["frame"], figures["people"]
    total = float(frame["deaths"].sum())
    by_group = dict(frame.group_by("group").agg(pl.col("deaths").sum()).iter_rows())
    years = dict(windows.select("snapshot_id", "years").iter_rows())
    world = people.filter(pl.col("macro_region") == "world")
    py = sum(p * years.get(s, 0.0) for s, _, p in world.iter_rows())
    xs = dict(windows.select("snapshot_id", "x").iter_rows())
    black = float(frame.filter(pl.col("group") == "plague", pl.col("snapshot_id").is_in([s for s, x in xs.items() if 1346 < x < 1363]))["deaths"].sum())
    before = run.locations.join(run.snapshots.select("snapshot_id", "year"), on="snapshot_id").filter(pl.col("year") < 1348)
    base = float(before.filter(pl.col("snapshot_id") == before.sort("year")["snapshot_id"][-1])["total_population"].sum()) if not before.is_empty() else 0.0
    later = (frame.filter(pl.col("snapshot_id").is_in([s for s, x in xs.items() if x >= 1363]))
             .group_by("snapshot_id", "group").agg(pl.col("deaths").sum()).sort("deaths", descending=True).head(1))
    out = [("Disease deaths", _m(total), f"1337–{run.years[1]}"),
           ("Per 1,000 people a year", _pm(total / py * 1000 if py else None), "world, over the whole run")]
    for key, label, *_ in GROUPS[:2]:
        if by_group.get(key):
            out.append((label, _m(by_group[key]), f"{by_group[key] / total * 100:.0f}% of disease deaths"))
    if black:
        out.append(("Black Death", _m(black), f"plague 1347–1362, {black / base * 100:.0f}% of the people" if base else "plague 1347–1362"))
    if not later.is_empty():
        snap, group, deaths = later.row(0)
        span = dict(windows.select("snapshot_id", "span").iter_rows()).get(snap, "")
        label = next(lab for key, lab, *_ in GROUPS if key == group)
        out.append(("Deadliest later window", _m(deaths), f"{label.lower()}, {span}"))
    return out


# --------------------------------------------------------------------------------------------------------
# the map video


def render_disease_map(run: Any, canvas: Any, out: Path, *, fps: int, log: Callable[[str], None] = print) -> list[dict[str, str]]:
    """One frame per save: every location in the colour of the disease group that killed most there since the save
    before, brighter the more deaths per 1,000 people a year (log scale from MAP_FLOOR to MAP_FULL)."""
    from PIL import Image

    from prosper_or_perish_constructor.run_report import (
        MAX_VIDEO_BYTES, TRADE_LAND, FrameComposer, VideoWriter, _format_number, _paint,
    )

    placed: pl.DataFrame = getattr(run, "disease_locations", pl.DataFrame())
    if placed is None or placed.is_empty():
        return []
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    windows = _windows(run)
    info = {s: (y, span) for s, y, span in windows.select("snapshot_id", "years", "span").iter_rows()}
    group_index = {key: i for i, (key, *_) in enumerate(GROUPS)}
    hues = np.array([rgb for _, _, _, rgb, _ in GROUPS], dtype=np.float64)
    land = np.array(TRADE_LAND, dtype=np.float64)
    slugs = run.locations.select(pl.col("location_id").cast(pl.Int64), "slug").unique("location_id")
    located = (placed.filter(pl.col("location_id").is_not_null()).with_columns(group_expr().alias("group"))
               .group_by("snapshot_id", "location_id", "group").agg(pl.col("deaths").sum())
               .join(slugs, on="location_id", how="left"))
    by_snapshot = located.partition_by("snapshot_id", as_dict=True)
    people = run.locations.select("snapshot_id", "slug", "total_population").partition_by("snapshot_id", as_dict=True)
    legend = [(label, rgb) for _, label, _, rgb, _ in GROUPS]
    composer = FrameComposer(canvas, "Disease deaths",
                             f"The deadliest disease since the save before; brighter = more deaths per 1,000 people a year "
                             f"(faint {MAP_FLOOR:g}, full {MAP_FULL:g} and more)", None, legend=legend)
    duration = run.snapshots.height / fps
    video = out / f"{VIDEO_KEY}.mp4"
    writer = VideoWriter(video, composer.width, composer.height, fps, int(MAX_VIDEO_BYTES * 8 / 1000 / (duration + 2.0)))
    world_people = dict(run.locations.group_by("snapshot_id").agg(pl.col("total_population").sum()).iter_rows())
    last = None
    for snap in run.snapshots.to_dicts():
        sid = snap["snapshot_id"]
        location_rgb = np.full((len(canvas.tags), 3), np.array(TRADE_LAND, dtype=np.uint8), dtype=np.uint8)
        figures: list[tuple[str, str]] = [("deaths", "–"), ("per 1,000 a year", "–")]
        frame = by_snapshot.get((sid,))
        if frame is not None and sid in info:
            years, span = info[sid]
            pop = people.get((sid,), pl.DataFrame(schema={"slug": pl.String, "total_population": pl.Float64})).select(
                "slug", pl.col("total_population").alias("p"))
            cells = (frame.group_by("slug").agg(pl.col("deaths").sum().alias("total"),
                                                pl.col("group").sort_by("deaths", descending=True).first().alias("main"))
                     .join(pop, on="slug", how="left").filter(pl.col("p") > 0))
            rate = (cells["total"] / years / cells["p"] * 1000).to_numpy()
            t = np.clip(np.log10(np.maximum(rate, 1e-9) / MAP_FLOOR) / np.log10(MAP_FULL / MAP_FLOOR), 0.0, 1.0)
            show = rate >= MAP_FLOOR
            index = cells["slug"].replace_strict(canvas.tag_index, default=-1, return_dtype=pl.Int64).to_numpy()
            groups = cells["main"].replace_strict(group_index, default=group_index[OTHER], return_dtype=pl.Int64).to_numpy()
            keep = (index >= 0) & show
            alpha = (0.18 + 0.82 * t[keep])[:, None]
            location_rgb[index[keep]] = np.round(land + (hues[groups[keep]] - land) * alpha).astype(np.uint8)
            total = float(frame["deaths"].sum())
            world = float(world_people.get(sid) or 0.0)
            figures = [(f"deaths {span}", _format_number(total * 1000)),
                       ("per 1,000 a year", f"{total / years / world * 1000:.1f}" if world else "–")]
        rendered = composer.compose(_paint(canvas, location_rgb), str(snap.get("year") or snap.get("date") or ""), figures)
        writer.write(rendered)
        last = rendered
    if last is not None:
        writer.write(last, repeat=2 * fps)
        Image.frombytes("RGB", (composer.width, composer.height), last).save(out / f"{VIDEO_KEY}.png", optimize=True)
    writer.close()
    size = video.stat().st_size
    log(f"map {VIDEO_KEY}: {run.snapshots.height} frames, {size / 1e6:.1f} MB, {time.perf_counter() - started:.1f}s")
    return [{"key": VIDEO_KEY, "title": "Disease deaths",
             "subtitle": "Each location in the colour of the disease that killed most there since the save before; "
                         "brighter = more deaths per 1,000 people a year",
             "video": f"maps/{VIDEO_KEY}.mp4", "poster": f"maps/{VIDEO_KEY}.png", "bytes": str(size)}]


# --------------------------------------------------------------------------------------------------------
# the page


def disease_benchmark_ids(run: Any) -> set[str]:
    return {b.id for b in getattr(run, "benchmarks", []) or [] if str(b.measure).split(":")[0] in ("disease_deaths", "disease_share")}


def write_disease_page(run: Any, out: Path, video: list[dict[str, str]], log: Callable[[str], None] = print) -> Path | None:
    from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS, PAGE_JS, _benchmark_panel, _chart_card, _video_card

    if run.disease.is_empty():
        log("disease page: left out (no save of the run has the outbreak records)")
        return None
    esc = html.escape
    figures = disease_figures(run)
    charts = disease_charts(run, figures)
    from prosper_or_perish_constructor.run_report_war import deaths_chart, largest_wars_table, war_history_table, war_tiles, war_windows

    war = war_windows(run, figures["windows"])
    cause_chart = deaths_chart(run, figures, war)
    if cause_chart is not None:
        charts.insert(1, cause_chart)
    payload = {"charts": charts, "tables": [], "goods": {}, "groups": []}
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    tile_html = "".join(f"<div class=tile><div class=label>{esc(a)}</div><div class=value>{esc(b)}</div><div class=sub>{esc(c)}</div></div>"
                        for a, b, c in [*tiles(run, figures), *war_tiles(run, figures, war)])
    rows = [r for r in run.benchmark_rows if r["id"] in disease_benchmark_ids(run)]
    videos = "".join(_video_card(m) for m in video)
    start, end = run.years
    first = int(figures["windows"]["year"][0])
    late = (f"<p class=lead>The first save with the outbreak records is from {first}: its window holds every death since "
            f"1337.</p>" if first > 1347 else "")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Disease · {esc(run.name)} · {start}–{end} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}
.vgrid{{display:grid;grid-template-columns:1fr;gap:16px}} .vgrid video{{width:100%;display:block}}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Disease and war</h1>
<div class=muted>{esc(run.name)} · {start}–{end} · from the save's outbreak records</div>
<p class=lead style="margin-top:12px">How many people the game's diseases killed, where and when. The save keeps every
outbreak since the start of the game and each country's deaths in it. The deaths between two saves go to the country's
locations where that disease's resistance rose (the mark a disease leaves where it passed), by people; a country without
such a location spreads them over its land. The game's monthly population records never list disease deaths. War
deaths (soldiers killed in battle and by attrition, civilians lost to sieges and occupations, each country once) come from the wars each save holds;
how they are estimated is under the chart.</p>
{late}<div class=tiles>{tile_html}</div>
{_benchmark_panel(rows) if rows else ''}
<h2 id=map>Where the deaths fell</h2><p class=lead>One frame per save.</p><div class=vgrid>{videos}</div>
<h2 id=time>When</h2><p class=lead>Every five years, by disease and by world region.</p>
{''.join(_chart_card(c, payload) for c in charts)}
<h2 id=tables>Totals</h2>
{region_table(run, figures)}
{waves_table(run, figures)}
{war_history_table(run, figures, war)}
{largest_wars_table(run)}
<footer>Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by <code>ppc report</code>. Charts: Apache ECharts.</footer>
</main>
<script id=report-data type="application/json">{data}</script>
<script src="{ECHARTS_URL}"></script>
<script>{PAGE_JS}</script>
</body></html>
"""
    path = out / PAGE
    path.write_text(page, encoding="utf-8")
    log(f"disease page: {len(charts)} charts, {len(rows)} benchmarks")
    return path
