"""Great Sites page of the run report (sites.html): which great sites are known, what is still hidden, which locations
were surveyed and who sent which expeditions.

Sources (dataset tables kept per snapshot, eu5-game-parser `DATASET_ENGINE_TABLES`):
- `great_site_markers`: the Great Sites rows of the engine's `location_variables` (location_id, name, value). A known
  site of a good is `pp_site_<good>` = tier on its location, a hidden one `pp_hs_<site id>`, a surveyed location
  `pp_surveyed_<family>`. Joined to `config/great_sites.csv` (`great_sites_data.load_sites`) by location slug and good
  (one site per location and good) or by site id.
- `expeditions`: one row per completed expedition (the country's `completed_expeditions`, kept by the save for the
  whole run, so the rows of every save are merged) and per running one (`running`). Expedition types are read as they
  come; the mod's own ones start with `pp_` and are matched to a site family by their name (`type_family`).

Runs whose saves have neither table (older datasets or mod versions) get the page with a short note instead.
"""

from __future__ import annotations

import html
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import polars as pl

from prosper_or_perish_constructor.great_sites_data import FAMILIES, TIER_NAMES, load_sites

PAGE = "sites.html"
MARKERS = "great_site_markers"
EXPEDITIONS = "expeditions"
WINDOW = 25  # years per bar of the expeditions chart
TOP_COUNTRIES = 15
OWN_PREFIX = "pp_"
OTHER_TYPES = "other"  # the game's own expedition types, one bar
FAMILY_LABELS = {"minerals": "Minerals", "coastal": "Coastal", "land": "Land"}
FAMILY_COLOURS = {"minerals": "#eb6834", "coastal": "#3987e5", "land": "#1baf7a"}
TIER_COLOURS = {1: "#8a8f98", 2: "#3987e5", 3: "#e0a020"}
TYPE_COLOURS = ("#eb6834", "#3987e5", "#1baf7a", "#a05ad0", "#d04a7a", "#3fb0c0")
OTHER_COLOUR = "#b8bcc4"
# a mod expedition type's family, by a word in its key (the expeditions are named for what they look for)
FAMILY_WORDS = (("prospect", "minerals"), ("mineral", "minerals"), ("coast", "coastal"), ("botan", "land"), ("land", "land"))

MARKER_SCHEMA = {"snapshot_id": pl.String, "location_id": pl.Int64, "name": pl.String, "value": pl.Float64}
EXPEDITION_SCHEMA = {"snapshot_id": pl.String, "country_id": pl.Int64, "expedition_type": pl.String, "start": pl.String,
                     "end_date": pl.String, "failed": pl.Boolean, "location_id": pl.Int64, "leader": pl.Int64, "running": pl.Boolean}


def type_family(expedition_type: str | None) -> str | None:
    """The site family a mod expedition type surveys (None for the game's own types and unknown words)."""
    key = str(expedition_type or "")
    if not key.startswith(OWN_PREFIX):
        return None
    return next((family for word, family in FAMILY_WORDS if word in key), None)


def type_label(expedition_type: str | None) -> str:
    key = str(expedition_type or "")
    if key == OTHER_TYPES:
        return "Other expeditions (the game's own)"
    key = key[len(OWN_PREFIX):] if key.startswith(OWN_PREFIX) else key
    return " ".join(p for p in key.split("_") if p).title() or "?"


def _year(date: pl.Expr) -> pl.Expr:
    return date.str.split(".").list.first().cast(pl.Int64, strict=False)


def _read(dataset: Path, table: str, playthrough: str, schema: dict[str, Any]) -> pl.DataFrame:
    root = dataset / "tables" / table / f"playthrough_id={playthrough}"
    files = sorted(root.glob("*.parquet"))
    if not files:
        return pl.DataFrame(schema=schema)
    frame = pl.scan_parquet([str(f) for f in files], missing_columns="insert", extra_columns="ignore")
    have = frame.collect_schema().names()
    return frame.select([pl.col(c).cast(t) if c in have else pl.lit(None, dtype=t).alias(c) for c, t in schema.items()]).collect()


# --------------------------------------------------------------------------------------------------------
# data


def site_frame(repo: Path, run: Any) -> pl.DataFrame:
    """The sites of config/great_sites.csv with their location_id in this run (by slug)."""
    sites = load_sites(repo)
    frame = pl.DataFrame([{"id": s.id, "good": s.good, "slug": s.location, "tier": s.tier, "family": s.family, "title": s.title,
                           "start_known": s.known} for s in sites],
                         schema={"id": pl.String, "good": pl.String, "slug": pl.String, "tier": pl.Int64, "family": pl.String,
                                 "title": pl.String, "start_known": pl.Boolean})
    slugs = run.locations.select("slug", pl.col("location_id").cast(pl.Int64)).unique("slug") if not run.locations.is_empty() else (
        pl.DataFrame(schema={"slug": pl.String, "location_id": pl.Int64}))
    return frame.join(slugs, on="slug", how="left")


def site_states(markers: pl.DataFrame, sites: pl.DataFrame) -> dict[str, pl.DataFrame]:
    """known: snapshot_id, id (a site known in that save); hidden: snapshot_id, id; surveyed: snapshot_id, family,
    locations; saves: the snapshots whose markers name any site at all."""
    goods = set(sites["good"].to_list())
    rows = markers.filter(pl.col("value").fill_null(0.0) != 0.0)
    known_rows = (rows.filter(pl.col("name").str.starts_with("pp_site_"))
                  .with_columns(pl.col("name").str.slice(len("pp_site_")).alias("good"))
                  .filter(pl.col("good").is_in(list(goods))))
    located = sites.filter(pl.col("location_id").is_not_null()).select("id", "good", "location_id")
    known = known_rows.join(located, on=["location_id", "good"]).select("snapshot_id", "id").unique()
    hidden = (rows.filter(pl.col("name").str.starts_with("pp_hs_"))
              .select("snapshot_id", pl.col("name").str.slice(len("pp_hs_")).alias("id"))
              .join(sites.select("id"), on="id").unique())
    surveyed = (rows.filter(pl.col("name").str.starts_with("pp_surveyed_"))
                .select("snapshot_id", "location_id", pl.col("name").str.slice(len("pp_surveyed_")).alias("family"))
                .filter(pl.col("family").is_in(list(FAMILIES)))
                .group_by("snapshot_id", "family").agg(pl.col("location_id").n_unique().alias("locations")))
    saves = set(known["snapshot_id"].to_list()) | set(hidden["snapshot_id"].to_list())
    return {"known": known, "hidden": hidden, "surveyed": surveyed, "saves": saves}  # type: ignore[dict-item]


def expedition_records(expeditions: pl.DataFrame, last_snapshot: str | None) -> pl.DataFrame:
    """One row per expedition of the run: every completed one once (the saves repeat the country's history) and the
    ones still running in the last save. Columns: country_id, expedition_type, start, end_date, failed, running, year
    (start), family (type_family)."""
    keys = ["country_id", "expedition_type", "start", "leader"]
    done = expeditions.filter(~pl.col("running").fill_null(False)).unique(keys, keep="first")
    running = expeditions.filter(pl.col("running").fill_null(False) & (pl.col("snapshot_id") == last_snapshot))
    running = running.join(done.select(keys), on=keys, how="anti")
    out = pl.concat([done, running], how="vertical_relaxed").with_columns(
        _year(pl.col("start")).alias("year"),
        pl.col("expedition_type").map_elements(type_family, return_dtype=pl.String).alias("family"))
    return out.select("country_id", "expedition_type", "start", "end_date", pl.col("failed").fill_null(False), pl.col("running").fill_null(False),
                      "year", "family")


def great_sites_figures(run: Any, dataset: Path, repo: Path) -> dict[str, Any]:
    """Everything the page draws (see the module docstring)."""
    playthrough = run.playthrough_id
    markers = _read(dataset, MARKERS, playthrough, MARKER_SCHEMA)
    expeditions = _read(dataset, EXPEDITIONS, playthrough, EXPEDITION_SCHEMA)
    sites = site_frame(repo, run)
    states = site_states(markers, sites)
    order = run.snapshots.sort("date_sort")["snapshot_id"].to_list()
    last = order[-1] if order else None
    return {"sites": sites, "states": states, "records": expedition_records(expeditions, last),
            "expedition_saves": set(expeditions["snapshot_id"].unique().to_list()), "order": order}


# --------------------------------------------------------------------------------------------------------
# charts


def _site_x(run: Any, saves: set[str]) -> pl.DataFrame:
    from prosper_or_perish_constructor.run_report_charts import xaxis

    return xaxis(run).filter(pl.col("snapshot_id").is_in(sorted(saves))).sort("x")


def _counts(frame: pl.DataFrame, by: str, keys: list[Any], snaps: list[str], value: str = "n") -> dict[Any, list[float]]:
    got = {(s, k): v for s, k, v in frame.select("snapshot_id", by, value).iter_rows()}
    return {k: [float(got.get((s, k), 0)) for s in snaps] for k in keys}


def site_charts(run: Any, figures: dict[str, Any]) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import chart, line_option, view

    states, sites = figures["states"], figures["sites"]
    if not states["saves"]:
        return []
    x = _site_x(run, states["saves"])
    snaps, xs = x["snapshot_id"].to_list(), x["x"].to_list()
    known = states["known"].join(sites.select("id", "family", "tier"), on="id")
    hidden = states["hidden"].join(sites.select("id", "family", "tier"), on="id")
    by_family = _counts(known.group_by("snapshot_id", "family").agg(pl.len().alias("n")), "family", list(FAMILIES), snaps)
    by_tier = _counts(known.group_by("snapshot_id", "tier").agg(pl.len().alias("n")), "tier", [1, 2, 3], snaps)
    left = _counts(hidden.group_by("snapshot_id", "family").agg(pl.len().alias("n")), "family", list(FAMILIES), snaps)
    surveyed = _counts(states["surveyed"], "family", list(FAMILIES), snaps, "locations")
    fam = [(f, FAMILY_LABELS[f], FAMILY_COLOURS[f]) for f in FAMILIES]
    charts = [chart(
        "sites_known", "sites", "Great sites known",
        "Sites known in each save: those known from the start of the game and those an expedition found since. Hidden "
        "left: the sites of each family that nobody has found yet.",
        [view("By family", "count", line_option(xs, [{"name": label, "values": by_family[f], "color": c} for f, label, c in fam],
                                                unit="count", stack=True)),
         view("By tier", "count", line_option(xs, [{"name": TIER_NAMES[t].title(), "values": by_tier[t], "color": TIER_COLOURS[t]}
                                                   for t in (1, 2, 3)], unit="count", stack=True)),
         view("Hidden left", "count", line_option(xs, [{"name": label, "values": left[f], "color": c} for f, label, c in fam],
                                                  unit="count"))], height=380),
        chart("sites_surveyed", "sites", "Locations surveyed",
              "Locations an expedition of each family has surveyed, in each save. A location counts once per family.",
              [view("Locations", "count", line_option(xs, [{"name": label, "values": surveyed[f], "color": c} for f, label, c in fam],
                                                      unit="count"))], height=340)]
    return charts


def _bars(labels: list[str], series: list[dict[str, Any]], unit: str) -> dict[str, Any]:
    return {
        "color": [s["color"] for s in series],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}, "confine": True},
        "legend": {"type": "scroll", "top": 0, "left": 0, "right": 0},
        "grid": {"left": 8, "right": 20, "top": 40, "bottom": 10, "containLabel": True},
        "xAxis": {"type": "category", "data": labels, "axisLabel": {"hideOverlap": True}, "axisTick": {"alignWithLabel": True}},
        "yAxis": {"type": "value", "axisLabel": {"formatter": f"fn:unit:{unit}"}, "splitLine": {"lineStyle": {"opacity": 0.4}}},
        "series": [{"type": "bar", "name": s["name"], "stack": "all", "barCategoryGap": "18%", "data": s["values"],
                    "emphasis": {"focus": "series"}} for s in series],
    }


def type_groups(records: pl.DataFrame) -> pl.DataFrame:
    """records with `group`: the mod's own types as they are, the game's own as OTHER_TYPES."""
    return records.with_columns(pl.when(pl.col("expedition_type").str.starts_with(OWN_PREFIX)).then(pl.col("expedition_type"))
                                .otherwise(pl.lit(OTHER_TYPES)).alias("group"))


def expedition_charts(run: Any, figures: dict[str, Any]) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import chart, view

    records = type_groups(figures["records"].filter(pl.col("year").is_not_null()))
    if records.is_empty():
        return []
    first, last = int(records["year"].min() // WINDOW * WINDOW), int(records["year"].max() // WINDOW * WINDOW)
    windows = list(range(first, last + 1, WINDOW))
    labels = [f"{w}–{w + WINDOW - 1}" for w in windows]
    counts = records.with_columns((pl.col("year") // WINDOW * WINDOW).alias("w")).group_by("group", "w").agg(
        pl.len().alias("n"), pl.col("failed").sum().alias("f"))
    own = sorted(g for g in counts["group"].unique().to_list() if g != OTHER_TYPES)
    groups = own + ([OTHER_TYPES] if OTHER_TYPES in counts["group"].to_list() else [])
    cell = {(g, w): (n, f) for g, w, n, f in counts.iter_rows()}
    colours = {g: TYPE_COLOURS[i % len(TYPE_COLOURS)] for i, g in enumerate(own)} | {OTHER_TYPES: OTHER_COLOUR}
    sent = [{"name": type_label(g), "color": colours[g], "values": [cell.get((g, w), (0, 0))[0] for w in windows]} for g in groups]
    failed = [{"name": type_label(g), "color": colours[g], "values": [cell.get((g, w), (0, 0))[1] for w in windows]} for g in groups]
    return [chart("sites_expeditions", "sites", f"Expeditions sent every {WINDOW} years",
                  f"Expeditions by the year they set out, in windows of {WINDOW} years, by type; the game's own expedition "
                  "types (surveys before this mod replaced them, relic and treasure expeditions and the like) are one bar. "
                  "Expeditions still under way in the last save count in the window they set out in.",
                  [view("Sent", "count", _bars(labels, sent, "count")), view("Failed", "count", _bars(labels, failed, "count"))],
                  height=380)]


# --------------------------------------------------------------------------------------------------------
# tables (plain HTML: one table for the whole run)


def _table(key: str, title: str, head: list[tuple[str, bool]], rows: list[list[str]], caption: str) -> str:
    th = "".join(f"<th{' class=num' if num else ''}>{html.escape(h)}</th>" for h, num in head)
    body = "".join("<tr>" + "".join(f"<td{' class=num' if head[i][1] else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return (f"<section class=card id=table-{key}><header><h3>{html.escape(title)}</h3></header><div class=table-wrap><table>"
            f"<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div><p class=caption>{html.escape(caption)}</p></section>")


def _pct(part: float, whole: float) -> str:
    return f"{part / whole * 100:.0f}%" if whole else "–"


def _country_names(run: Any) -> dict[int, str]:
    """country_id -> display name, from the newest save that names the country."""
    if run.countries.is_empty():
        return {}
    labels = getattr(run, "labels", None)
    frame = run.countries.select("country_id", "country_tag", "country_name").drop_nulls("country_id").unique("country_id", keep="last")
    out = {}
    for cid, tag, name in frame.iter_rows():
        out[int(cid)] = labels.country(tag, name) if labels is not None else (name or tag or str(cid))
    return out


def type_table(figures: dict[str, Any]) -> str:
    records = figures["records"]
    stats = (records.group_by("expedition_type").agg(pl.len().alias("n"), pl.col("running").sum().alias("r"), pl.col("failed").sum().alias("f"))
             .sort(pl.col("expedition_type").str.starts_with(OWN_PREFIX), "n", descending=True))
    rows = []
    for kind, n, r, f in stats.iter_rows():
        done = n - r
        rows.append([html.escape(type_label(kind)) + (f" <span class=muted>({html.escape(kind)})</span>" if kind else ""),
                     f"{n:,}", f"{done:,}", f"{f:,}", _pct(f, done)])
    return _table("sites-types", "Expeditions by type", [("Type", False), ("Sent", True), ("Back", True), ("Failed", True),
                                                         ("Share failed", True)], rows,
                  "Every expedition of the run once. Back: returned by the last save; share failed is of those.")


def country_table(run: Any, figures: dict[str, Any]) -> str:
    records = figures["records"]
    own = records.filter(pl.col("expedition_type").str.starts_with(OWN_PREFIX))
    pick = own if not own.is_empty() else records
    kinds = sorted(pick["expedition_type"].drop_nulls().unique().to_list())
    per = pick.group_by("country_id", "expedition_type").agg(pl.len().alias("n"))
    cell = {(c, k): n for c, k, n in per.iter_rows()}
    totals = (pick.group_by("country_id").agg(pl.len().alias("n"), pl.col("failed").sum().alias("f"), (~pl.col("running")).sum().alias("d"))
              .sort("n", "country_id", descending=[True, False]).head(TOP_COUNTRIES))
    names = _country_names(run)
    rows = [[html.escape(names.get(int(c), str(c)) if c is not None else "?"), f"{n:,}",
             *[f"{cell.get((c, k), 0):,}" for k in kinds], _pct(f, d)] for c, n, f, d in totals.iter_rows()]
    which = "the mod's expeditions" if not own.is_empty() else "expeditions of any type (no save has the mod's own)"
    return _table("sites-countries", "Countries that sent the most expeditions",
                  [("Country", False), ("Sent", True), *[(type_label(k), True) for k in kinds], ("Share failed", True)], rows,
                  f"The {TOP_COUNTRIES} countries that sent the most {which}.")


def family_table(figures: dict[str, Any]) -> str:
    states, sites, records = figures["states"], figures["sites"], figures["records"]
    saves = [s for s in figures["order"] if s in states["saves"]]
    last = saves[-1] if saves else None
    known_last = set(states["known"].filter(pl.col("snapshot_id") == last)["id"].to_list())
    hidden_last = set(states["hidden"].filter(pl.col("snapshot_id") == last)["id"].to_list())
    surveyed_last = {f: n for s, f, n in states["surveyed"].iter_rows() if s == last}
    rows = []
    for family in FAMILIES:
        fam = sites.filter(pl.col("family") == family)
        found = fam.filter(~pl.col("start_known") & pl.col("id").is_in(list(known_last))).height
        sent = records.filter((pl.col("family") == family) & ~pl.col("running"))
        ok = sent.filter(~pl.col("failed")).height
        per = f"{found / sent.height:.2f}" if sent.height else "–"
        rows.append([FAMILY_LABELS[family], f"{fam.height:,}", f"{sent.height:,}", f"{ok:,}", f"{found:,}", per,
                     f"{fam.filter(pl.col('id').is_in(list(hidden_last))).height:,}", f"{surveyed_last.get(family, 0):,}"])
    return _table("sites-families", "Sites found per expedition, by family",
                  [("Family", False), ("Sites", True), ("Expeditions back", True), ("Not failed", True), ("Sites found", True),
                   ("Found per expedition", True), ("Hidden left", True), ("Locations surveyed", True)], rows,
                  "Sites found: sites hidden at the start of the game and known in the last save. Expeditions: the mod's "
                  "expeditions of that family that came back by the last save.")


def legendary_table(run: Any, figures: dict[str, Any]) -> str:
    states, sites = figures["states"], figures["sites"]
    saves = [s for s in figures["order"] if s in states["saves"]]
    rank = {s: i for i, s in enumerate(saves)}
    years = dict(run.snapshots.select("snapshot_id", "year").iter_rows())
    first = (states["known"].with_columns(pl.col("snapshot_id").replace_strict(rank, default=None, return_dtype=pl.Int64).alias("i"))
             .drop_nulls("i").sort("i").unique("id", keep="first"))
    when = {sid: saves[int(n)] for sid, n in first.select("id", "i").iter_rows()}
    owners = {(s, l): o for s, l, o in run.locations.select("snapshot_id", pl.col("location_id").cast(pl.Int64),
                                                            pl.col("owner_country_id").cast(pl.Int64)).iter_rows()} if not run.locations.is_empty() else {}
    names = _country_names(run)
    labels = getattr(run, "labels", None)
    rows = []
    for sid, good, slug, title, start_known, location_id in sites.filter(pl.col("tier") == 3).select(
            "id", "good", "slug", "title", "start_known", "location_id").iter_rows():
        snap = when.get(sid)
        place = labels.location(slug) if labels is not None else slug
        good_name = labels.good(good) if labels is not None else good
        if snap is None:  # a start site without its marker: the location is missing from the run or not set up
            year, owner, sort = "not seen" if start_known else "not found", "–", 9999
        else:
            year_n = int(years.get(snap, 0))
            year = "at start" if start_known and rank[snap] == 0 else str(year_n)
            o = owners.get((snap, location_id))
            owner = html.escape(names.get(int(o), str(o))) if o is not None else "nobody"
            sort = 0 if year == "at start" else year_n
        rows.append((sort, title, [html.escape(title), html.escape(good_name), html.escape(place), year, owner]))
    rows.sort(key=lambda r: (r[0], r[1]))
    return _table("sites-legendary", "Legendary sites", [("Site", False), ("Good", False), ("Location", False),
                                                         ("Known since", True), ("Owner then", False)], [r[2] for r in rows],
                  "Every legendary site, by the save it is first known in (the year of that save; at start: known from the "
                  "first save on) and the country that owned its location in that save. Not found: still hidden in the "
                  "last save; not seen: a site known from the start that no save marks.")


def tiles(figures: dict[str, Any]) -> list[tuple[str, str, str]]:
    states, sites, records = figures["states"], figures["sites"], figures["records"]
    saves = [s for s in figures["order"] if s in states["saves"]]
    out = []
    if saves:
        known = set(states["known"].filter(pl.col("snapshot_id") == saves[-1])["id"].to_list())
        found = sites.filter(~pl.col("start_known") & pl.col("id").is_in(list(known))).height
        legendary = sites.filter((pl.col("tier") == 3) & pl.col("id").is_in(list(known))).height
        out += [("Sites known", f"{len(known):,}", f"of {sites.height:,} in the last save"),
                ("Found by expeditions", f"{found:,}", f"of {sites.filter(~pl.col('start_known')).height:,} hidden at the start"),
                ("Legendary sites known", f"{legendary:,}", f"of {sites.filter(pl.col('tier') == 3).height:,}")]
    own = records.filter(pl.col("expedition_type").str.starts_with(OWN_PREFIX))
    if not own.is_empty():
        done = own.filter(~pl.col("running"))
        out.append(("Survey expeditions", f"{own.height:,}", f"{_pct(done['failed'].sum(), done.height)} of those back failed"))
    if not records.is_empty():
        out.append(("All expeditions", f"{records.height:,}", "every type, the whole run"))
    return out


# --------------------------------------------------------------------------------------------------------
# the page


def great_sites_page_html(run: Any, figures: dict[str, Any]) -> tuple[str, int]:
    """The page and the number of charts on it."""
    from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS, PAGE_JS, _chart_card

    esc = html.escape
    charts = site_charts(run, figures) + expedition_charts(run, figures)
    payload = {"charts": charts, "tables": [], "goods": {}, "groups": []}
    data = json.dumps(payload, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    tile_html = "".join(f"<div class=tile><div class=label>{esc(a)}</div><div class=value>{esc(b)}</div><div class=sub>{esc(c)}</div></div>"
                        for a, b, c in tiles(figures))
    have_sites = bool(figures["states"]["saves"])
    have_expeditions = not figures["records"].is_empty()
    site_cards = "".join(_chart_card(c, payload) for c in charts if c["key"] in ("sites_known", "sites_surveyed"))
    expedition_cards = "".join(_chart_card(c, payload) for c in charts if c["key"] == "sites_expeditions")
    if have_sites:
        sites_part = site_cards + family_table(figures) + legendary_table(run, figures)
    else:
        sites_part = ("<p class=lead id=sites-empty>No save of this run holds the great site markers: the run was made "
                      "before Great Sites, or its saves were read by an older save engine.</p>")
    if have_expeditions:
        expeditions_part = expedition_cards + type_table(figures) + country_table(run, figures)
    else:
        expeditions_part = ("<p class=lead id=expeditions-empty>No save of this run holds the expedition records in the "
                            "dataset: its saves were read by an older save engine.</p>")
    start, end = run.years
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Great Sites · {esc(run.name)} · {start}–{end} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Great Sites</h1>
<div class=muted>{esc(run.name)} · {start}–{end} · from the saves' site markers and expedition records</div>
<p class=lead style="margin-top:12px">The historically outstanding mines, fishing grounds, forests and growing districts.
Some are known from the start of the game, the rest stay hidden until an expedition of their family surveys the
location: prospecting for minerals, coastal surveys for the coasts, botanical expeditions for the land.</p>
<div class=tiles>{tile_html}</div>
<h2 id=sites>Sites</h2>
{sites_part}
<h2 id=expeditions>Expeditions</h2>
{expeditions_part}
<footer>Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by <code>ppc report</code>. Charts: Apache ECharts.</footer>
</main>
<script id=report-data type="application/json">{data}</script>
<script src="{ECHARTS_URL}"></script>
<script>{PAGE_JS}</script>
</body></html>
"""
    return page, len(charts)


def write_great_sites_page(run: Any, out: Path, *, dataset: Path, repo: Path, log: Callable[[str], None] = print) -> Path:
    figures = great_sites_figures(run, dataset, repo)
    page, charts = great_sites_page_html(run, figures)
    path = out / PAGE
    path.write_text(page, encoding="utf-8")
    log(f"great sites page: {charts} charts, {len(figures['states']['saves'])} saves with site markers, "
        f"{figures['records'].height} expeditions")
    return path
