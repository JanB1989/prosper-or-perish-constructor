"""Jobs left unfilled: the budget page's section `jobs` (tiles, charts, the building types table) and its map video.

A building's jobs are its level x the workers one level of its type employs, for the one pop type it employs (the
built mod over vanilla and its DLC folders, `run_report_knowledge.job_sizes`; the save keeps only the workers,
`buildings.employed`, in thousands like every pop figure of the dataset). Filled = its workers, at most its jobs; a
closed building fills none. Unfilled = jobs - filled: 10 levels of 1,000 jobs with 4,500 workers miss 5,500.

Checked on run 884e49e6 (1837, 164,702 buildings): no building has more workers than jobs counted this way, and the
save's per-method population flows put every building's workers in the pop type it employs, so the class split
follows the building's pop type.

- Not counted: buildings without jobs (the land improvements that work at full strength with nobody) and the RGOs
  (their places are laborer jobs on the knowledge page).
- Production: a building with a goods output (`building_shutdown.has_output` over every building of the built mod,
  the test that marks every producer `can_close = no`); other: temples, schools, markets, ports, military buildings.
- Idle people there: a location's unfilled jobs of one class are covered by its idle people of that class
  (`unemployed_<class>`; for peasants the subsistence peasants) up to their number, shared over its buildings by
  their unfilled jobs; the rest stands where nobody of the class is idle.
- Nobody at work: unfilled jobs of open buildings without a single worker; closed: of closed buildings.
- Would the job pay (production buildings only; Jan, 2026-12-11: a building that pays and lacks people is not a building
  that loses and laid its people off): a building with workers by last month's profit (`last_months_profit` > 0: pays,
  short of people; else losing, laying off, exact). A building without a worker has no profit and the save holds no
  profit at full staffing, so it takes the profit per worker of the staffed buildings of its type in its market (an
  estimate): above zero it would pay, else it would lose; no staffed building of the type in the market: unknown.

No building type is left out of the totals; the counting rule and why are on the page (`intro_html`).
"""

from __future__ import annotations

import html
import time
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

SECTION = "jobs"
TITLE = "Jobs left unfilled"
LEAD = ("Building jobs nobody fills, save by save: production buildings and the others, by class, world region and "
        "building type, and whether idle people of the job's class live where the job is.")
VIDEO_KEY = "unfilled_jobs"
POP_TYPES = ("peasants", "laborers", "burghers", "soldiers", "clergy", "nobles", "slaves", "tribesmen")
# the classes drawn on their own (report colours, run_report_charts.POP_SERIES); slaves and tribesmen as one grey
CLASSES = ("peasants", "laborers", "burghers", "soldiers", "clergy", "nobles")
OTHER_CLASS = "other"
TOKEN_JOBS = 0.01  # employment of at most ten people a level (Tavern, Grange, estate and monument buildings)
TOP_TYPES = 50  # building types per save in the table, by unfilled jobs (100 saves x 80 rows: 840 kB of page data)
OTHER_REGION = "other"
# colours: production / other buildings; idle people of the class there / none idle there (validated pairs, the
# disease page's); nobody at work / closed / partly staffed
PRODUCTION_COLOUR, OTHER_COLOUR = "#2a78d6", "#9a9a96"
IDLE_COLOUR, MISSING_COLOUR = "#1baf7a", "#eb6834"
EMPTY_COLOUR, CLOSED_COLOUR, PARTLY_COLOUR = "#4a3aa7", "#9a9a96", "#e87ba4"
# the map (dark): the two hues of the idle split, every job filled, no building jobs
MAP_IDLE, MAP_MISSING = (25, 158, 112), (217, 89, 38)
MAP_FILLED = (96, 102, 112)
MAP_FLOOR = 0.02  # share unfilled below which a location counts as filled on the map

PAYS_COLOUR, LOSING_COLOUR, UNKNOWN_COLOUR = "#1baf7a", "#eb6834", "#9a9a96"

SUMS = ("jobs", "filled", "unfilled", "idle_there", "empty", "closed", "pays", "losing", "unknown")


# --------------------------------------------------------------------------------------------------------
# game data: jobs per level and production per building type


def _mod_root(repo: Path, project: Path) -> Path:
    setting = tomllib.loads(project.read_text(encoding="utf-8")).get("project", {}).get("mod_root") or "mod/pp"
    return Path(setting) if Path(setting).is_absolute() else repo / setting


def production_types(vanilla_root: Path, mod_root: Path) -> set[str]:
    """Every building of vanilla, its DLC folders and the mod with a goods output: `building_shutdown.has_output` over
    its owning definition (an INJECT over vanilla's body), the test `building_shutdown` marks producers with."""
    from prosper_or_perish_constructor import building_footprint as bf
    from prosper_or_perish_constructor import building_shutdown as bs

    shared = bs.producing_methods(vanilla_root, mod_root)
    vanilla = bf.vanilla_definitions(vanilla_root)
    owners = bf.owner_blocks(mod_root, vanilla_root)
    out = set()
    for key in set(vanilla) | set(owners):
        block = owners.get(key)
        if block is None:
            body = vanilla[key]
        else:
            text = bf._read(block.path)
            body = text[block.open + 1: block.close] + ("\n" + vanilla.get(key, "") if block.mode in bs._INJECT else "")
        if bs.has_output(body, shared):
            out.add(key)
    return out


def job_catalog(vanilla_root: Path, mod_root: Path) -> pl.DataFrame:
    """building_type, pop_type, per_level (workers one level employs, thousands), production: the buildings with jobs."""
    from prosper_or_perish_constructor.run_report_knowledge import job_sizes

    sizes, _ = job_sizes(vanilla_root, mod_root)
    producing = production_types(vanilla_root, mod_root)
    return sizes.with_columns(pl.col("building_type").is_in(sorted(producing)).alias("production"))


def load_job_catalog(repo: Path, project: Path) -> pl.DataFrame:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return job_catalog(vanilla_root(repo, project), _mod_root(repo, project))


# --------------------------------------------------------------------------------------------------------
# one save


def building_jobs(buildings: pl.DataFrame, catalog: pl.DataFrame) -> pl.DataFrame:
    """buildings: building_type, location_id, level, employed (thousands), open (false: closed; null: open). Returns
    the buildings with jobs: + pop_type, production, jobs, filled, unfilled, empty (unfilled jobs of an open building
    without a worker), closed (unfilled jobs of a closed one), pays / losing / unknown (`with_profit`). Buildings without
    jobs are dropped. market_id and last_months_profit are optional (without them every production job is unknown)."""
    buildings = buildings.with_columns([pl.lit(None, dtype=dtype).alias(name) for name, dtype in
                                        (("market_id", pl.Int64), ("last_months_profit", pl.Float64)) if name not in buildings.columns])
    return with_profit(
        buildings.join(catalog.select("building_type", "pop_type", "per_level", "production"), on="building_type", how="inner")
        .with_columns(pl.col("level").cast(pl.Float64).fill_null(0.0).clip(lower_bound=0.0).alias("level"),
                      pl.col("employed").cast(pl.Float64).fill_null(0.0).clip(lower_bound=0.0).alias("employed"),
                      (pl.col("open") == False).fill_null(False).alias("is_closed"))  # noqa: E712 - null open: open
        .with_columns((pl.col("level") * pl.col("per_level")).alias("jobs"))
        .filter(pl.col("jobs") > 0)
        .with_columns(pl.when(pl.col("is_closed")).then(0.0).otherwise(pl.min_horizontal("employed", "jobs")).alias("filled"))
        .with_columns((pl.col("jobs") - pl.col("filled")).alias("unfilled"))
        .with_columns(pl.when(pl.col("is_closed")).then(pl.col("unfilled")).otherwise(0.0).alias("closed"),
                      pl.when(~pl.col("is_closed") & (pl.col("filled") <= 0)).then(pl.col("unfilled")).otherwise(0.0).alias("empty"))
    )


def with_profit(rows: pl.DataFrame) -> pl.DataFrame:
    """rows + pays, losing, unknown: the unfilled jobs of each production building by whether the job would pay (the
    three sum to its unfilled jobs; other buildings get 0). Staffed: last month's profit. Without a worker (or closed):
    the profit per worker of the staffed buildings of its type in its market."""
    profit = pl.col("last_months_profit").cast(pl.Float64)
    staffed = ~pl.col("is_closed") & (pl.col("filled") > 0)
    reference = (rows.filter(staffed & profit.is_not_null() & pl.col("market_id").is_not_null())
                 .group_by("market_id", "building_type")
                 .agg((profit.sum() / pl.col("filled").sum()).alias("reference")))
    verdict = pl.when(staffed).then(profit).otherwise(pl.col("reference"))
    part = pl.when(pl.col("production")).then(pl.col("unfilled")).otherwise(0.0)
    return (rows.join(reference, on=["market_id", "building_type"], how="left")
            .with_columns(pl.when(verdict > 0).then(part).otherwise(0.0).alias("pays"),
                          pl.when(verdict <= 0).then(part).otherwise(0.0).alias("losing"),
                          pl.when(verdict.is_null()).then(part).otherwise(0.0).alias("unknown"))
            .drop("reference"))


def with_idle(rows: pl.DataFrame, locations: pl.DataFrame) -> pl.DataFrame:
    """rows (building_jobs) + idle_there: the part of each building's unfilled jobs that idle people of its class in
    its location could fill (they cover the location's unfilled jobs of the class up to their number, shared by
    unfilled jobs). locations: location_id, unemployed_<pop type> (thousands)."""
    idle_columns = [f"unemployed_{p}" for p in POP_TYPES if f"unemployed_{p}" in locations.columns]
    idle = (locations.select(pl.col("location_id").cast(pl.Int64), *[pl.col(c).cast(pl.Float64) for c in idle_columns])
            .unpivot(index="location_id", on=idle_columns, variable_name="pop_type", value_name="idle")
            .with_columns(pl.col("pop_type").str.strip_prefix("unemployed_"), pl.col("idle").fill_null(0.0).clip(lower_bound=0.0)))
    cover = (rows.group_by("location_id", "pop_type").agg(pl.col("unfilled").sum().alias("open_jobs"))
             .join(idle, on=["location_id", "pop_type"], how="left")
             .with_columns(pl.when(pl.col("open_jobs") > 0)
                           .then(pl.min_horizontal(pl.lit(1.0), pl.col("idle").fill_null(0.0) / pl.col("open_jobs")))
                           .otherwise(0.0).alias("cover"))
             .select("location_id", "pop_type", "cover"))
    return (rows.with_columns(pl.col("location_id").cast(pl.Int64))
            .join(cover, on=["location_id", "pop_type"], how="left")
            .with_columns((pl.col("unfilled") * pl.col("cover").fill_null(0.0)).alias("idle_there")).drop("cover"))


def _sums() -> list[pl.Expr]:
    return [pl.col(c).sum() for c in SUMS]


def save_jobs(buildings: pl.DataFrame, locations: pl.DataFrame, catalog: pl.DataFrame) -> dict[str, pl.DataFrame]:
    """One save: `types` (building_type, production, pop_type, buildings, levels + SUMS), `groups` (region, production,
    pop_type + SUMS) and `locations` (location_id + SUMS). locations: location_id, macro_region, super_region,
    unemployed_<pop type>; a location outside the land regions counts in region "other"."""
    from prosper_or_perish_constructor.run_report_charts import land_region_expr

    rows = with_idle(building_jobs(buildings, catalog), locations)
    regions = locations.select(
        pl.col("location_id").cast(pl.Int64),
        pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit(OTHER_REGION)).alias("region"))
    rows = rows.join(regions, on="location_id", how="left").with_columns(pl.col("region").fill_null(OTHER_REGION))
    return {
        "types": rows.group_by("building_type", "production", "pop_type").agg(
            pl.len().cast(pl.Float64).alias("buildings"), pl.col("level").sum().alias("levels"), *_sums()),
        "groups": rows.group_by("region", "production", "pop_type").agg(*_sums()),
        "locations": rows.group_by("location_id").agg(*_sums()),
    }


# --------------------------------------------------------------------------------------------------------
# the run


@dataclass
class JobsData:
    types: pl.DataFrame  # snapshot_id + save_jobs types
    groups: pl.DataFrame
    locations: pl.DataFrame
    names: dict[str, str] = field(default_factory=dict)  # building_type -> display name
    per_level: dict[str, float] = field(default_factory=dict)  # building_type -> workers a level (thousands)

    @property
    def empty(self) -> bool:
        return self.groups.is_empty()


def load_jobs(dataset: Path, playthrough: str, snapshots: list[str], catalog: pl.DataFrame,
              log: Callable[[str], None] = print) -> JobsData:
    from prosper_or_perish_constructor.run_report_goods import _read

    started = time.perf_counter()
    parts: dict[str, list[pl.DataFrame]] = {"types": [], "groups": [], "locations": []}
    loc_columns = ["location_id", "macro_region", "super_region", *[f"unemployed_{p}" for p in POP_TYPES]]
    for snap in snapshots:
        buildings = _read(dataset, "buildings", playthrough, snap, ["building_type", "location_id", "level", "employed", "open", "market_id", "last_months_profit"])
        locations = _read(dataset, "locations", playthrough, snap, loc_columns)
        if buildings.is_empty() or locations.is_empty():
            continue
        buildings = buildings.with_columns(pl.col("location_id").cast(pl.Int64), pl.col("open").cast(pl.Boolean),
                                           pl.col("market_id").cast(pl.Int64), pl.col("last_months_profit").cast(pl.Float64))
        locations = locations.with_columns(pl.col("location_id").cast(pl.Int64), pl.col("macro_region").cast(pl.String),
                                           pl.col("super_region").cast(pl.String),
                                           *[pl.col(f"unemployed_{p}").cast(pl.Float64) for p in POP_TYPES])
        for name, frame in save_jobs(buildings, locations, catalog).items():
            parts[name].append(frame.with_columns(pl.lit(snap).alias("snapshot_id")))
    names: dict[str, str] = {}
    if snapshots:
        names = {t: n for t, n in _read(dataset, "building_catalog", playthrough, snapshots[-1], ["building_type", "building_name"]).iter_rows() if t and n}
    out = JobsData(*[pl.concat(parts[k]) if parts[k] else pl.DataFrame() for k in ("types", "groups", "locations")], names=names,
                   per_level=dict(catalog.select("building_type", "per_level").iter_rows()))
    if not out.locations.is_empty():
        out.locations = out.locations.with_columns(pl.col(c).cast(pl.Float32) for c in SUMS)
    log(f"jobs: {len(parts['groups'])} saves, {catalog.height} building types with jobs ({time.perf_counter() - started:.1f}s)")
    return out


def world_series(jobs: JobsData, order: list[str], by: str | None = None) -> dict[Any, dict[str, list[float]]]:
    """{key: {sum: values per save}} of the groups; by None: one key "all"; else a column of the groups (production,
    pop_type, region). Thousands of people."""
    keys = ["snapshot_id"] + ([] if by is None else [by])
    summed = jobs.groups.group_by(keys).agg(*_sums())
    position = {s: i for i, s in enumerate(order)}
    out: dict[Any, dict[str, list[float]]] = {}
    for row in summed.iter_rows(named=True):
        i = position.get(row["snapshot_id"])
        if i is None:
            continue
        key = "all" if by is None else row[by]
        entry = out.setdefault(key, {c: [0.0] * len(order) for c in SUMS})
        for c in SUMS:
            entry[c][i] = float(row[c] or 0.0)
    return out


def class_of(pop_type: str) -> str:
    return pop_type if pop_type in CLASSES else OTHER_CLASS


# --------------------------------------------------------------------------------------------------------
# charts and the table


def _share(part: list[float], whole: list[float]) -> list[float | None]:
    return [p / w * 100 if w else None for p, w in zip(part, whole)]


def _m(values: list[float]) -> list[float]:
    return [v / 1000 for v in values]  # thousands -> millions of people


def _class_label(key: str) -> str:
    from prosper_or_perish_constructor.run_report_charts import titleize

    return "Slaves, tribesmen" if key == OTHER_CLASS else titleize(key)


def _class_colours() -> dict[str, str]:
    from prosper_or_perish_constructor.run_report_charts import OTHER_GREY, POP_SERIES

    colours = {key: colour for key, _, colour in POP_SERIES}
    return {**{c: colours.get(c, OTHER_GREY) for c in CLASSES}, OTHER_CLASS: OTHER_GREY}


def jobs_charts(run: Any, jobs: JobsData) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import (
        SEQUENTIAL_HEAT, WORLD, _series, chart, heat_option, line_option, region_palette, view, xaxis,
    )

    x = xaxis(run)
    order, xs = x["snapshot_id"].to_list(), x["x"].to_list()
    world = world_series(jobs, order)["all"]
    kind = world_series(jobs, order, "production")
    zero = {c: [0.0] * len(order) for c in SUMS}
    prod, other = kind.get(True, zero), kind.get(False, zero)
    by_pop = world_series(jobs, order, "pop_type")
    classes: dict[str, dict[str, list[float]]] = {}
    for pop, entry in by_pop.items():
        target = classes.setdefault(class_of(pop), {c: [0.0] * len(order) for c in SUMS})
        for c in SUMS:
            target[c] = [a + b for a, b in zip(target[c], entry[c])]
    colours = _class_colours()
    shown = [c for c in (*CLASSES, OTHER_CLASS) if c in classes and sum(classes[c]["jobs"]) > 0]

    charts = [chart(
        "jobs_unfilled", SECTION, "Unfilled building jobs over the run",
        "Every save: the jobs of all buildings with jobs (levels × the workers a level employs) that nobody fills, in "
        "people and as a share of the jobs. Production buildings have a goods output; other buildings are temples, schools, "
        "markets, ports and military buildings. By class: the pop type the building employs; slaves and tribesmen together.",
        [view("People", "mpeople", line_option(xs, [_series("Production buildings", _m(prod["unfilled"]), PRODUCTION_COLOUR),
                                                    _series("Other buildings", _m(other["unfilled"]), OTHER_COLOUR)],
                                               unit="mpeople", stack=True)),
         view("Share of jobs", "pct", line_option(xs, [_series("All buildings", _share(world["unfilled"], world["jobs"]), WORLD, width=3),
                                                       _series("Production buildings", _share(prod["unfilled"], prod["jobs"]), PRODUCTION_COLOUR),
                                                       _series("Other buildings", _share(other["unfilled"], other["jobs"]), OTHER_COLOUR)],
                                                  unit="pct")),
         view("By class", "mpeople", line_option(xs, [_series(_class_label(c), _m(classes[c]["unfilled"]), colours[c]) for c in shown],
                                                 unit="mpeople", stack=True)),
         view("Share by class", "pct", line_option(xs, [_series("All classes", _share(world["unfilled"], world["jobs"]), WORLD, width=3)]
                                                   + [_series(_class_label(c), _share(classes[c]["unfilled"], classes[c]["jobs"]), colours[c], width=1.6)
                                                      for c in shown], unit="pct", y_max=100))], height=440)]

    missing = [u - i for u, i in zip(world["unfilled"], world["idle_there"])]
    partly = [u - e - c for u, e, c in zip(world["unfilled"], world["empty"], world["closed"])]
    split = [_series("Idle people of its class there", _m(world["idle_there"]), IDLE_COLOUR),
             _series("Nobody of its class idle there", _m(missing), MISSING_COLOUR)]
    staffing = [_series("Buildings with nobody at work", _m(world["empty"]), EMPTY_COLOUR),
                _series("Partly staffed buildings", _m(partly), PARTLY_COLOUR)]
    if sum(world["closed"]) > 0:
        staffing.append(_series("Closed buildings", _m(world["closed"]), CLOSED_COLOUR))
    missing_share = [_series("All classes", _share(missing, world["unfilled"]), WORLD, width=3)] + [
        _series(_class_label(c), _share([u - i for u, i in zip(classes[c]["unfilled"], classes[c]["idle_there"])], classes[c]["unfilled"]),
                colours[c], width=1.6) for c in shown]
    charts.append(chart(
        "jobs_why", SECTION, "Is anyone there to take them?",
        "Idle people: the location has idle people of the class the building employs (for peasants the subsistence "
        "peasants); they cover its unfilled jobs of that class up to their number. Where they do, the building does not take "
        "them; where nobody of the class is idle, the workers are missing there. Nobody at work: open buildings without a "
        "single worker; a closed building fills no job.",
        [view("Idle people there?", "mpeople", line_option(xs, split, unit="mpeople", stack=True)),
         view("Nobody idle there, by class", "pct", line_option(xs, missing_share, unit="pct", y_max=100)),
         view("Staffing", "mpeople", line_option(xs, staffing, unit="mpeople", stack=True))], height=420))

    pay_share = [_series("Would pay, short of people", _share(prod["pays"], prod["unfilled"]), PAYS_COLOUR),
                 _series("Losing, laid off", _share(prod["losing"], prod["unfilled"]), LOSING_COLOUR),
                 _series("Unknown", _share(prod["unknown"], prod["unfilled"]), UNKNOWN_COLOUR)]
    pays_class = [_series(_class_label(c), _m(classes[c]["pays"]), colours[c]) for c in shown]
    losing_class = [_series(_class_label(c), _m(classes[c]["losing"]), colours[c]) for c in shown]
    charts.append(chart(
        "jobs_pay", SECTION, "Would the job pay?",
        "The unfilled jobs of production buildings. Would pay, short of people: the building has workers and made a profit "
        "last month, or it has none and the staffed buildings of its type in its market make a profit per worker. Losing, laid "
        "off: it has workers and made a loss, or it has none and its type loses in its market. Unknown: nobody at work and no "
        "staffed building of the type in the market. For buildings without a worker this is an estimate: the save holds no "
        "profit at full staffing.",
        [view("People", "mpeople", line_option(xs, [_series("Would pay, short of people", _m(prod["pays"]), PAYS_COLOUR),
                                                    _series("Losing, laid off", _m(prod["losing"]), LOSING_COLOUR),
                                                    _series("Unknown", _m(prod["unknown"]), UNKNOWN_COLOUR)], unit="mpeople", stack=True)),
         view("Share", "pct", line_option(xs, pay_share, unit="pct", y_max=100)),
         view("Would pay, by class", "mpeople", line_option(xs, pays_class, unit="mpeople", stack=True)),
         view("Losing, by class", "mpeople", line_option(xs, losing_class, unit="mpeople", stack=True))], height=420))

    palette = region_palette(run)
    labels = x["label"].to_list()
    per = jobs.groups.group_by("snapshot_id", "region", "production").agg(*_sums())
    views = []
    for key, title, flt in (("all", "All buildings", None), ("production", "Production", True), ("other", "Other buildings", False)):
        sub = per if flt is None else per.filter(pl.col("production") == flt)
        cells = {(s, r): (j, u, i) for s, r, j, u, i in sub.group_by("snapshot_id", "region").agg(
            pl.col("jobs").sum(), pl.col("unfilled").sum(), pl.col("idle_there").sum()).iter_rows()}
        data, shares = [], []
        for yi, (region, _, _) in enumerate(palette):
            for xi, snap in enumerate(order):
                j, u, i = cells.get((snap, region), (0.0, 0.0, 0.0))
                if j <= 0:
                    continue
                share = u / j * 100
                shares.append(share)
                data.append([xi, yi, share, round(share, 2), round(u, 3), round(j, 3), round((u - i) / u * 100, 1) if u > 0 else None])
        cap = 100.0
        if shares:
            top = sorted(shares)[int(0.97 * (len(shares) - 1))]
            cap = min(100.0, max(5.0, float(np.ceil(top / 5) * 5)))
        for row in data:
            row[2] = min(row[2], cap)
        option = heat_option(labels, [label for _, label, _ in palette], data, vmin=0.0, vmax=cap, colors=SEQUENTIAL_HEAT,
                             scale_label="fn:unit:pct0")
        views.append(view(title, "pct", option, fields=[["Share of jobs unfilled", 3, "pct"], ["Unfilled", 4, "kpeople"],
                                                         ["Jobs", 5, "kpeople"], ["Nobody of the class idle there", 6, "pct0"]]))
    if palette:
        charts.append(chart(
            "jobs_regions", SECTION, "Where: world regions every save",
            "The share of the building jobs left unfilled in each world region (rows) at each save (columns). The colour "
            "scale stops at the 97th percentile of the cells, so one region far above the rest does not wash out the others; "
            "the tooltip has the exact share, the people and how much of it stands where nobody of the class is idle.",
            views, height=150 + 22 * len(palette)))
    return charts


def type_table(run: Any, jobs: JobsData) -> dict[str, Any] | None:
    from prosper_or_perish_constructor.run_report_charts import _r, titleize, xaxis

    if jobs.types.is_empty():
        return None
    x = xaxis(run)
    order, labels = x["snapshot_id"].to_list(), x["label"].to_list()
    years = dict(x.select("snapshot_id", "year").iter_rows())
    peak = (jobs.types.sort("unfilled", descending=True).unique("building_type", keep="first")
            .select("building_type", pl.col("unfilled").alias("peak"), pl.col("snapshot_id").alias("peak_snap")))
    frame = jobs.types.join(peak, on="building_type", how="left")
    by_snap = frame.partition_by("snapshot_id", as_dict=True)
    columns = [
        {"key": "building", "label": "Building", "kind": "text"},
        {"key": "kind", "label": "Kind", "kind": "text", "title": "production: has a goods output"},
        {"key": "class", "label": "Works", "kind": "text", "title": "the pop type it employs"},
        {"key": "levels", "label": "Levels", "kind": "num", "unit": "count"},
        {"key": "jobs", "label": "Jobs", "kind": "num", "unit": "kpeople", "title": "levels × the workers a level employs"},
        {"key": "filled", "label": "Filled", "kind": "num", "unit": "kpeople"},
        {"key": "unfilled", "label": "Unfilled", "kind": "num", "unit": "kpeople"},
        {"key": "share", "label": "Share unfilled", "kind": "num", "unit": "pct"},
        {"key": "missing", "label": "Nobody idle there", "kind": "num", "unit": "pct",
         "title": "share of its unfilled jobs in locations where nobody of its class is idle"},
        {"key": "empty", "label": "Nobody at work", "kind": "num", "unit": "pct",
         "title": "share of its unfilled jobs in its buildings without a single worker"},
        {"key": "pays", "label": "Would pay", "kind": "num", "unit": "pct",
         "title": "share of its unfilled jobs in buildings that make a profit, or without a worker where its type pays in the market"},
        {"key": "losing", "label": "Losing", "kind": "num", "unit": "pct",
         "title": "share of its unfilled jobs in buildings that make a loss, or without a worker where its type loses in the market"},
        {"key": "peak", "label": "Peak unfilled", "kind": "num", "unit": "kpeople", "title": "most unfilled jobs in any save of the run"},
        {"key": "peak_year", "label": "Peak year", "kind": "num", "unit": "count"},
    ]
    rows = []
    for snap in order:
        part = by_snap.get((snap,))
        if part is None:
            rows.append([])
            continue
        part = part.sort("unfilled", descending=True).head(TOP_TYPES)
        out = []
        for r in part.iter_rows(named=True):
            u, j = r["unfilled"], r["jobs"]
            out.append([jobs.names.get(r["building_type"]) or titleize(r["building_type"]), "production" if r["production"] else "other",
                        titleize(r["pop_type"]), _r(r["levels"]), _r(j), _r(r["filled"]), _r(u), _r(u / j * 100) if j else None,
                        _r((u - r["idle_there"]) / u * 100) if u > 0 else None, _r(r["empty"] / u * 100) if u > 0 else None,
                        _r(r["pays"] / u * 100) if u > 0 and r["production"] else None,
                        _r(r["losing"] / u * 100) if u > 0 and r["production"] else None,
                        _r(r["peak"]), years.get(r["peak_snap"])])
        rows.append(out)
    return {"key": "jobs_types", "section": SECTION, "title": "Building types by unfilled jobs",
            "caption": f"The {TOP_TYPES} building types with the most unfilled jobs at the chosen save, in people. Levels: all its levels "
                       "standing; jobs: levels × the workers one level employs; nobody idle there and nobody at work: shares of its "
                       "unfilled jobs. Peak: the save of the run with the most unfilled jobs of that type. Click a column to sort, "
                       "type to filter.",
            "columns": columns, "snapshots": labels, "rows": rows, "sort": "unfilled", "limit": 25}


# --------------------------------------------------------------------------------------------------------
# tiles and the counting rule


def _people(thousands: float) -> str:
    from prosper_or_perish_constructor.run_report import _format_number

    return _format_number(thousands * 1000)


def _pct(part: float, whole: float) -> str:
    if not whole:
        return "–"
    v = part / whole * 100
    return f"{v:.1f}%" if v < 10 else f"{v:.0f}%"


def intro_html(run: Any, jobs: JobsData) -> str:
    """The tiles of the last save and the counting rule, with what was measured to settle it."""
    from prosper_or_perish_constructor.run_report_charts import titleize, xaxis

    esc = html.escape
    x = xaxis(run)
    order, years = x["snapshot_id"].to_list(), x["year"].to_list()
    have = [i for i, s in enumerate(order) if s in set(jobs.groups["snapshot_id"].unique().to_list())]
    if not have:
        return ""
    world = world_series(jobs, order)["all"]
    kind = world_series(jobs, order, "production")
    last, first = have[-1], have[0]
    share = [world["unfilled"][i] / world["jobs"][i] if world["jobs"][i] else None for i in range(len(order))]
    low = min((i for i in have if share[i] is not None), key=lambda i: share[i])  # type: ignore[arg-type,return-value]
    w = {c: world[c][last] for c in SUMS}
    prod = {c: kind.get(True, {}).get(c, [0.0] * len(order))[last] for c in SUMS}
    other = {c: kind.get(False, {}).get(c, [0.0] * len(order))[last] for c in SUMS}
    missing = w["unfilled"] - w["idle_there"]
    missing_first = world["unfilled"][first] - world["idle_there"][first]
    top = jobs.types.filter(pl.col("snapshot_id") == order[last]).sort("unfilled", descending=True).head(1)
    tiles = [
        ("Unfilled jobs", _people(w["unfilled"]), f"of {_people(w['jobs'])} building jobs, {years[last]}"),
        ("Share unfilled", _pct(w["unfilled"], w["jobs"]),
         f"{_pct(world['unfilled'][first], world['jobs'][first])} in {years[first]}, lowest {_pct(world['unfilled'][low], world['jobs'][low])} in {years[low]}"),
        ("Production buildings", _people(prod["unfilled"]), f"{_pct(prod['unfilled'], prod['jobs'])} of their jobs"),
        ("Other buildings", _people(other["unfilled"]), f"{_pct(other['unfilled'], other['jobs'])} of their jobs"),
        ("Nobody of the class idle there", _pct(missing, w["unfilled"]),
         f"of the unfilled jobs ({_people(missing)}); {_pct(missing_first, world['unfilled'][first])} in {years[first]}"),
        ("Nobody at work", _pct(w["empty"], w["unfilled"]), "of the unfilled jobs stand in buildings without a single worker"),
        ("Would pay, short of people", _pct(prod["pays"], prod["unfilled"]),
         f"of production's unfilled jobs ({_people(prod['pays'])}); estimated where nobody works"),
        ("Losing, laid off", _pct(prod["losing"], prod["unfilled"]),
         f"{_people(prod['losing'])} jobs; unknown {_pct(prod['unknown'], prod['unfilled'])}"),
    ]
    if not top.is_empty():
        r = top.row(0, named=True)
        tiles.append(("Most unfilled", jobs.names.get(r["building_type"]) or r["building_type"],
                      f"{_people(r['unfilled'])}, {_pct(r['unfilled'], r['jobs'])} of its jobs"))
    tile_html = "".join(f"<div class=tile><div class=label>{esc(a)}</div><div class=value>{esc(b)}</div><div class=sub>{esc(c)}</div></div>"
                        for a, b, c in tiles)
    # the suspects for a type to leave out: buildings with a token job (at most ten people a level)
    token_types = [t for t, v in jobs.per_level.items() if v <= TOKEN_JOBS]
    token = jobs.types.filter(pl.col("building_type").is_in(token_types))
    per_save = token.group_by("snapshot_id").agg(pl.col("unfilled").sum())
    all_unfilled = dict(zip(order, world["unfilled"]))
    worst = max(((u, u / all_unfilled[s] if all_unfilled.get(s) else 0.0) for s, u in per_save.iter_rows()), default=(0.0, 0.0),
                key=lambda p: p[1])
    standing = token.filter(pl.col("snapshot_id") == order[last]).sort("levels", descending=True)
    named = [jobs.names.get(t) or titleize(t) for t in standing["building_type"].head(3).to_list()]
    if standing.height > len(named):
        named.append(f"{standing.height - len(named)} more types")
    token_text = (f"({esc(', '.join(named))}): {_pct(float(standing['unfilled'].sum()), float(standing['jobs'].sum()))} of their jobs "
                  f"were open in {years[last]}, but at most {esc(_people(worst[0]))} jobs in any save ({worst[1] * 100:.2f}% of all "
                  "unfilled jobs), so leaving them out would change no total" if not standing.is_empty() else
                  "none stand in this run's last save")
    rule = (
        "<p class=lead><b>What counts.</b> Every building with jobs: its jobs are its levels × the workers one level employs "
        "(today's built mod, like every catalog of this report), filled are its workers, unfilled the rest; a closed building "
        "fills none. Ten levels of 1,000 jobs with 4,500 workers miss 5,500. Buildings without jobs never count, so the land "
        "improvements that work at full strength with nobody (land clearance, drainage, irrigation and the like) are in no "
        "total and on no map; neither are the RGOs (their places are on the knowledge page). Production: a building with a "
        "goods output, the same test that keeps every producer from closing.</p>"
        "<p class=lead><b>No building type is left out.</b> The candidates were the buildings with a token job of at most ten "
        f"people a level {token_text}. Whether a job lacks a worker or its building does not take one shows in whether idle "
        "people of the building's class live in the same location; the charts and the map keep the two apart.</p>")
    return f"<div class=tiles>{tile_html}</div>{rule}"


# --------------------------------------------------------------------------------------------------------
# the map video


def location_colours(frame: pl.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """frame: jobs, unfilled, idle_there per location. Returns (rgb per row, shown: has jobs). Brighter = more of the
    location's jobs unfilled; the hue says whether idle people of the class are there for most of them."""
    jobs = frame["jobs"].to_numpy().astype(np.float64)
    unfilled = frame["unfilled"].to_numpy().astype(np.float64)
    idle = frame["idle_there"].to_numpy().astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(jobs > 0, unfilled / jobs, 0.0)
    hue = np.where((idle >= unfilled - idle)[:, None], np.array(MAP_IDLE, dtype=np.float64), np.array(MAP_MISSING, dtype=np.float64))
    base = np.array(MAP_FILLED, dtype=np.float64)
    t = np.clip(share, 0.0, 1.0)
    alpha = np.where(share >= MAP_FLOOR, 0.2 + 0.8 * t, 0.0)[:, None]
    return np.round(base + (hue - base) * alpha).astype(np.uint8), jobs > 0


def render_jobs_map(run: Any, jobs: JobsData, canvas: Any, out: Path, *, fps: int,
                    log: Callable[[str], None] = print) -> list[dict[str, str]]:
    from PIL import Image

    from prosper_or_perish_constructor.run_report import MAX_VIDEO_BYTES, TRADE_LAND, FrameComposer, VideoWriter, _paint

    if jobs.locations.is_empty():
        return []
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=True)
    slugs = run.locations.select(pl.col("location_id").cast(pl.Int64), "slug").unique("location_id")
    by_snapshot = jobs.locations.join(slugs, on="location_id", how="left").partition_by("snapshot_id", as_dict=True)
    # short labels and two figures: the legend runs into the figures otherwise
    legend = [("idle people of the class there", MAP_IDLE), ("none of the class idle", MAP_MISSING),
              ("all filled", MAP_FILLED), ("no building jobs", TRADE_LAND)]
    composer = FrameComposer(canvas, "Unfilled building jobs",
                             "Brighter = more of the location's building jobs unfilled; the colour: are idle people of the class there?",
                             None, legend=legend)
    duration = run.snapshots.height / fps
    video = out / f"{VIDEO_KEY}.mp4"
    writer = VideoWriter(video, composer.width, composer.height, fps, int(MAX_VIDEO_BYTES * 8 / 1000 / (duration + 2.0)))
    last = None
    for snap in run.snapshots.to_dicts():
        sid = snap["snapshot_id"]
        location_rgb = np.full((len(canvas.tags), 3), np.array(TRADE_LAND, dtype=np.uint8), dtype=np.uint8)
        figures: list[tuple[str, str]] = [("unfilled jobs", "–"), ("share of jobs", "–")]
        frame = by_snapshot.get((sid,))
        if frame is not None and not frame.is_empty():
            rgb, shown = location_colours(frame)
            index = frame["slug"].replace_strict(canvas.tag_index, default=-1, return_dtype=pl.Int64).to_numpy()
            keep = (index >= 0) & shown
            location_rgb[index[keep]] = rgb[keep]
            u, j = (float(frame[c].sum()) for c in ("unfilled", "jobs"))
            figures = [("unfilled jobs", _people(u)), ("share of jobs", _pct(u, j))]
        rendered = composer.compose(_paint(canvas, location_rgb), str(snap.get("year") or snap.get("date") or ""), figures)
        writer.write(rendered)
        last = rendered
    if last is not None:
        writer.write(last, repeat=2 * fps)
        Image.frombytes("RGB", (composer.width, composer.height), last).save(out / f"{VIDEO_KEY}.png", optimize=True)
    writer.close()
    size = video.stat().st_size
    log(f"map {VIDEO_KEY}: {run.snapshots.height} frames, {size / 1e6:.1f} MB, {time.perf_counter() - started:.1f}s")
    return [{"key": VIDEO_KEY, "title": "Unfilled building jobs",
             "subtitle": "The share of each location's building jobs nobody fills (brighter = more); green where idle people "
                         "of the job's class live there, orange where nobody of the class is idle; grey: every job filled; "
                         "plain land: no building jobs. A share rather than people, so a small town's half-empty workshop "
                         "shows like a large one's and the map does not repeat the population map",
             "video": f"maps/{VIDEO_KEY}.mp4", "poster": f"maps/{VIDEO_KEY}.png", "bytes": str(size)}]


# --------------------------------------------------------------------------------------------------------
# the section


def display_names(run: Any, names: dict[str, str]) -> dict[str, str]:
    """The catalog's building names with their localization calls resolved, as the budget and goods pages show them."""
    from prosper_or_perish_constructor.run_report_urban import LOC_NAME_CALL

    labels = getattr(run, "labels", None)
    if labels is None:
        return names
    return {key: LOC_NAME_CALL.sub(lambda m: labels._text(m.group(1)) or m.group(1).replace("_", " ").title(), text)
            for key, text in names.items()}


@dataclass
class JobsSection:
    charts: list[dict[str, Any]]
    tables: list[dict[str, Any]]
    intro: str
    videos: list[dict[str, str]]


def build_jobs_section(run: Any, canvas: Any, maps: Path, *, dataset: Path, repo: Path, project: Path, fps: int,
                       catalog: pl.DataFrame | None = None, log: Callable[[str], None] = print) -> JobsSection | None:
    """The section's charts, table, tiles and map video; None when the built mod or the run gives no jobs."""
    if catalog is None:
        try:
            catalog = load_job_catalog(repo, project)
        except (OSError, KeyError, ValueError) as exc:
            log(f"jobs: left out ({exc})")
            return None
    jobs = load_jobs(dataset, run.playthrough_id, run.snapshots["snapshot_id"].to_list(), catalog, log)
    jobs.names = display_names(run, jobs.names)
    if jobs.empty:
        log("jobs: left out (no save with buildings)")
        return None
    table = type_table(run, jobs)
    return JobsSection(charts=jobs_charts(run, jobs), tables=[table] if table else [], intro=intro_html(run, jobs),
                       videos=render_jobs_map(run, jobs, canvas, maps, fps=fps, log=log))
