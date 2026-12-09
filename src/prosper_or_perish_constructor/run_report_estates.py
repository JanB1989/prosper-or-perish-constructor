"""The run report's estates page (`estates.html`): how the estates of the countries fare, earn, spend and build.

Data per save (`save_estates`, cached as parquet per save):
- `estate_ledger` (engine table `estates`): per country and estate its gold, satisfaction, Wealth Impact (income /
  expense of its ledger: the number the goods' `wealth_impact_threshold` gates read), last month's ledger and the building
  it plans next. Land owners only (a dead country keeps its estates in the save).
- `population`: the estate's people (an estate without people in a country is left out there; the crown has none).
- `country_government`: the implemented privileges, each counted for its estate (`estate = ...` of the privilege in
  the game's `estate_privileges`).
- `constructions`: the civil constructions running at the save, by the estate paying for them (none = the crown). A
  construction's building is its price key (`pp_trade_school_price`), roads are `build_<kind>_road`.
- Wealth gates: each estate's largest pop type and every good with a `wealth_impact_threshold` for that pop type in
  the built game; "gated goods it may buy" = the share of those gates its Wealth Impact reaches.

Estate power is not in the save (the game computes it when it is shown), so the page has no power line; the estate's
share of all estate income in its country stands next to its share of the people instead.

The page (`build_estates_data`): per scope (world, world regions by the capital, size classes by locations, the largest
countries) and estate the 2.5 / 16 / 50 / 84 / 97.5 % quantiles of every measure over the countries, weighted by people
or each counting once (`estates/summary.js`); the scope sums of every ledger line per save (`sums`); the constructions
running per save by building (`build`); per save every country's measures, the privileges held and the plans
(`estates/<n>.js`).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import numpy as np
import polars as pl

from prosper_or_perish_constructor.run_report_budget import ESTATE_IN, ESTATE_NAMES, ESTATE_OUT
from prosper_or_perish_constructor.run_report_charts import land_region_expr, region_palette, titleize
from prosper_or_perish_constructor.run_report_data import write_data
from prosper_or_perish_constructor.run_report_society import (MIN_COUNTRIES, QUANTILES, SIZES, _r, size_class,
                                                              weighted_quantiles)

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

CACHE_VERSION = "estates-1"
OTHER_REGION = "other"
TOP_COUNTRIES = 20  # countries of each save with lines of their own (by people)
TOP_BUILDINGS = 14  # buildings per scope and estate in the constructions chart; the rest is "Other"
TOP_PRIVILEGES = 30  # privileges per scope and estate in the save's table
ESTATE_ORDER = ("nobles_estate", "clergy_estate", "burghers_estate", "peasants_estate", "tribes_estate", "dhimmi_estate",
                "cossacks_estate", "crown_estate")
CROWN = "crown_estate"
UPPER = ("nobles", "clergy", "burghers")  # the pop types with `upper = yes` (a goods block's `upper` key)
POP_TYPES = ("nobles", "clergy", "burghers", "laborers", "soldiers", "peasants", "tribesmen", "slaves")
# the ledger lines summed per scope: in, out, gold, people
SUM_FIELDS = (*ESTATE_IN, *ESTATE_OUT, "gold", "people")

# id, label, unit, kind (band: quantiles; mean: one line, the share of countries / people), axis min, axis max, block
MEASURES: tuple[tuple[str, str, str, str, float | None, float | None, str], ...] = (
    ("satisfaction", "Satisfaction", "pct", "band", 0.0, 100.0, "standing"),
    ("privileges", "Privileges held", "num", "band", 0.0, None, "standing"),
    ("people_share", "Share of the country's people", "pct", "band", 0.0, 100.0, "standing"),
    ("income_share", "Share of all estate income in the country", "pct", "band", 0.0, 100.0, "standing"),
    ("wealth_impact", "Wealth Impact (income / expenses)", "num", "band", 0.0, None, "wealth"),
    ("gates_open", "Wealth-gated goods it may buy", "pct", "band", 0.0, 100.0, "wealth"),
    ("gold_months", "Gold in months of its income", "months", "band", 0.0, None, "wealth"),
    ("saving", "Kept of its income (balance)", "pct", "band", None, None, "wealth"),
    ("deficit", "Estates spending above their income", "pct", "mean", 0.0, 100.0, "wealth"),
    ("income_head", "Income a month per 1,000 of its people", "num", "band", 0.0, None, "money"),
    ("spend_head", "Spending a month per 1,000 of its people", "num", "band", 0.0, None, "money"),
    ("tax_rate", "Taxes paid, share of its income", "pct", "band", 0.0, 100.0, "money"),
    ("needs_share", "Pop needs, share of its spending", "pct", "band", 0.0, 100.0, "money"),
    ("build_share", "Buildings and roads, share of its spending", "pct", "band", 0.0, 100.0, "money"),
    ("building", "Estates with a construction running", "pct", "mean", 0.0, 100.0, "money"),
)


# --------------------------------------------------------------------------------------------------------
# game data: privileges -> estate, wealth gates per pop type

def load_game_data(repo: Path, project: Path) -> dict[str, Any]:
    """{"privileges": privilege -> estate, "gates": pop type -> [(good, threshold), ...]} of the built game."""
    from eu5gameparser.clausewitz.syntax import CList
    from eu5gameparser.load_order import load_merged_directory, load_profile

    from prosper_or_perish_constructor.free_building_levels import resolve_parser_config

    config = resolve_parser_config(repo, project)
    profile = load_profile(str(config.get("profile") or "constructor"), repo / str(config.get("load_order") or "constructor.load_order.toml"))
    privileges: dict[str, str] = {}
    for entry in load_merged_directory(profile, "estate_privileges", scope="in_game").entries:
        estate = entry.value.first("estate") if isinstance(entry.value, CList) else None
        if isinstance(estate, str):
            privileges[entry.key] = estate
    gates: dict[str, list[tuple[str, float]]] = {t: [] for t in POP_TYPES}
    for entry in load_merged_directory(profile, "goods", scope="in_game").entries:
        block = entry.value.first("wealth_impact_threshold") if isinstance(entry.value, CList) else None
        if not isinstance(block, CList):
            continue
        per: dict[str, float] = {}
        for item in block.entries:
            if not isinstance(item.value, (int, float)) or isinstance(item.value, bool):
                continue
            targets = POP_TYPES if item.key == "all" else UPPER if item.key == "upper" else (item.key,)
            for t in targets:
                per[t] = per.get(t, 0.0) + float(item.value)  # additive per pop type, as the game reads it
        for t, v in per.items():
            if v > 0 and t in gates:
                gates[t].append((entry.key, v))
    return {"privileges": privileges, "gates": {t: sorted(g, key=lambda x: x[1]) for t, g in gates.items()}}


def construction_name(price: object) -> str | None:
    """A civil construction's building (its price key without `_price`; roads `build_<kind>_road` -> `<kind>_road`)."""
    if not isinstance(price, str) or not price:
        return None
    if price.startswith("build_") and price.endswith("_road"):
        return price.removeprefix("build_")
    return price.removesuffix("_price")


# --------------------------------------------------------------------------------------------------------
# one save

def save_estates(dataset: Path, playthrough: str, snapshot: str, game: dict[str, Any]) -> dict[str, pl.DataFrame] | None:
    """The save's tables: `rows` (country x estate, measures and ledger), `build` (constructions by country, estate and
    building), `plans` (country, estate, planned building), `privileges` (country, estate, privilege). None without a
    ledger."""
    from prosper_or_perish_constructor.run_report_goods import _read

    ledger = _read(dataset, "estate_ledger", playthrough, snapshot,
                   ["country_id", "estate_type", "gold", "balance", "wealth_impact", "satisfaction", "planned_building", *ESTATE_IN, *ESTATE_OUT])
    locations = _read(dataset, "locations", playthrough, snapshot, ["location_id", "owner_country_id", "total_population", "macro_region", "super_region"])
    if ledger.is_empty() or locations.is_empty():
        return None
    num = [c for c in ("gold", "balance", "wealth_impact", "satisfaction", *ESTATE_IN, *ESTATE_OUT)]
    ledger = ledger.with_columns(pl.col("country_id").cast(pl.Int64), *[pl.col(c).cast(pl.Float64) for c in num])
    locations = locations.with_columns(pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit(OTHER_REGION)).alias("region"))
    owned = locations.filter(pl.col("owner_country_id").is_not_null()).with_columns(pl.col("owner_country_id").cast(pl.Int64).alias("country_id"))
    owners = owned.group_by("country_id").agg(pl.col("total_population").cast(pl.Float64).fill_null(0.0).sum().alias("people"),
                                              pl.len().cast(pl.Float64).alias("locations"))
    meta = _read(dataset, "countries", playthrough, snapshot, ["country_id", "country_tag", "country_name", "capital"])
    capitals = locations.select(pl.col("location_id").cast(pl.Int64).alias("capital"), pl.col("region").alias("capital_region"))
    largest = (owned.sort("total_population", descending=True).unique("country_id", keep="first")
               .select("country_id", pl.col("region").alias("largest_region")))
    countries = (owners.join(meta.select(pl.col("country_id").cast(pl.Int64), pl.col("country_tag").alias("tag"), pl.col("country_name").alias("name"),
                                         pl.col("capital").cast(pl.Int64)).unique("country_id"), on="country_id", how="left")
                 .join(capitals, on="capital", how="left").join(largest, on="country_id", how="left")
                 .with_columns(pl.coalesce("capital_region", "largest_region", pl.lit(OTHER_REGION)).alias("region"))
                 .with_columns(pl.col("locations").map_elements(size_class, return_dtype=pl.String).alias("size"))
                 .select("country_id", "tag", "name", "people", "locations", "region", "size"))

    # the estate's people in its country, and each estate's largest pop type (the world over) for its wealth gates
    pops = _read(dataset, "population", playthrough, snapshot, ["location_id", "pop_type", "size", "estate"])
    pops = pops.join(owned.select("location_id", "country_id"), on="location_id", how="inner").with_columns(pl.col("size").cast(pl.Float64))
    estate_people = pops.group_by("country_id", pl.col("estate").alias("estate_type")).agg(pl.col("size").sum().alias("estate_people"))
    main_type = (pops.group_by("estate", "pop_type").agg(pl.col("size").sum()).sort("size", descending=True)
                 .unique("estate", keep="first").select(pl.col("estate").alias("estate_type"), "pop_type"))

    privilege_estate = game.get("privileges") or {}
    gov = _read(dataset, "country_government", playthrough, snapshot, ["country_id", "kind", "object"])
    privileges = pl.DataFrame(schema={"country_id": pl.Int64, "estate_type": pl.String, "privilege": pl.String})
    if not gov.is_empty():
        privileges = (gov.filter(pl.col("kind") == "privilege")
                      .select(pl.col("country_id").cast(pl.Int64), pl.col("object").alias("privilege"))
                      .with_columns(pl.col("privilege").replace_strict(privilege_estate, default=None).alias("estate_type"))
                      .filter(pl.col("estate_type").is_not_null()).select("country_id", "estate_type", "privilege"))
    held = privileges.group_by("country_id", "estate_type").agg(pl.len().cast(pl.Float64).alias("privileges"))

    cons = _read(dataset, "constructions", playthrough, snapshot, ["type", "country_id", "estate", "price"])
    build = pl.DataFrame(schema={"country_id": pl.Int64, "estate_type": pl.String, "building": pl.String, "n": pl.Float64})
    if not cons.is_empty():
        build = (cons.filter(pl.col("type") == "CIVIL")
                 .with_columns(pl.col("country_id").cast(pl.Int64), pl.col("estate").fill_null(CROWN).alias("estate_type"),
                               pl.col("price").map_elements(construction_name, return_dtype=pl.String).alias("building"))
                 .filter(pl.col("building").is_not_null())
                 .group_by("country_id", "estate_type", "building").agg(pl.len().cast(pl.Float64).alias("n")))
    building_now = build.group_by("country_id", "estate_type").agg(pl.col("n").sum().alias("constructions"))

    income = pl.sum_horizontal(*[pl.col(c).fill_null(0.0) for c in ESTATE_IN])
    spending = pl.sum_horizontal(*[pl.col(c).fill_null(0.0) for c in ESTATE_OUT])
    rows = (ledger.join(countries.select("country_id"), on="country_id", how="semi")
            .join(estate_people, on=["country_id", "estate_type"], how="left")
            .with_columns(pl.col("estate_people").fill_null(0.0))
            .filter((pl.col("estate_people") > 0) | (pl.col("estate_type") == CROWN))
            .with_columns(income.alias("income"), spending.alias("spending"))
            .join(held, on=["country_id", "estate_type"], how="left").join(building_now, on=["country_id", "estate_type"], how="left")
            .join(main_type, on="estate_type", how="left")
            .join(countries, on="country_id", how="inner"))
    total_income = rows.group_by("country_id").agg(pl.col("income").sum().alias("all_income"))
    rows = rows.join(total_income, on="country_id", how="left")

    # the share of its pop type's wealth gates an estate's Wealth Impact reaches
    gates = game.get("gates") or {}

    def open_share(pop_type: str | None, w: float | None) -> float | None:
        g = gates.get(pop_type or "") or []
        if not g or w is None or not np.isfinite(w):
            return None
        return 100.0 * sum(1 for _, t in g if w >= t) / len(g)

    opened = [open_share(t, w) for t, w in zip(rows["pop_type"].to_list(), rows["wealth_impact"].to_list())]
    per_head = pl.col("estate_people") > 0
    rows = rows.with_columns(
        pl.Series("gates_open", opened, dtype=pl.Float64),
        (pl.col("satisfaction") * 100).alias("satisfaction_pct"),
        pl.col("privileges").fill_null(0.0),
        pl.when(pl.col("people") > 0).then(pl.col("estate_people") / pl.col("people") * 100).alias("people_share"),
        pl.when(pl.col("all_income") > 0).then(pl.col("income") / pl.col("all_income") * 100).alias("income_share"),
        pl.when(pl.col("income") > 0).then(pl.col("gold") / pl.col("income")).alias("gold_months"),
        pl.when(pl.col("income") > 0).then(pl.col("balance") / pl.col("income") * 100).alias("saving"),
        pl.when(pl.col("income") > 0).then(pl.when(pl.col("spending") > pl.col("income")).then(100.0).otherwise(0.0)).alias("deficit"),
        pl.when(per_head).then(pl.col("income") / pl.col("estate_people")).alias("income_head"),
        pl.when(per_head).then(pl.col("spending") / pl.col("estate_people")).alias("spend_head"),
        pl.when(pl.col("income") > 0).then(pl.col("paid_taxes").fill_null(0.0) / pl.col("income") * 100).alias("tax_rate"),
        pl.when(pl.col("spending") > 0).then(pl.col("pop_expense").fill_null(0.0) / pl.col("spending") * 100).alias("needs_share"),
        pl.when(pl.col("spending") > 0).then((pl.col("building_expense").fill_null(0.0) + pl.col("invest_expense").fill_null(0.0)
                                              + pl.col("infra_expense").fill_null(0.0)) / pl.col("spending") * 100).alias("build_share"),
        pl.when(pl.col("constructions").fill_null(0.0) > 0).then(100.0).otherwise(0.0).alias("building"),
    )
    measure_cols = [m[0] for m in MEASURES]
    rows = rows.select(
        "country_id", "tag", "name", "people", "locations", "region", "size", "estate_type", "pop_type",
        pl.col("estate_people").alias("people_of_estate"),
        *[pl.col("satisfaction_pct").alias("satisfaction") if m == "satisfaction" else pl.col(m).cast(pl.Float64) for m in measure_cols],
        *[pl.col(c).fill_null(0.0).alias(f"l_{c}") for c in (*ESTATE_IN, *ESTATE_OUT, "gold")],
        pl.col("planned_building"),
    )
    plans = (rows.filter(pl.col("planned_building").is_not_null() & (pl.col("planned_building") != ""))
             .select("country_id", "estate_type", pl.col("planned_building").alias("building")))
    return {"rows": rows.drop("planned_building"), "build": build, "plans": plans, "privileges": privileges}


TABLES = ("rows", "build", "plans", "privileges")


def _cached(cache: Path | None, snapshot: str, make: Callable[[], dict[str, pl.DataFrame] | None]) -> dict[str, pl.DataFrame] | None:
    folder = cache / f"{snapshot}.{CACHE_VERSION}" if cache else None
    if folder is not None and all((folder / f"{t}.parquet").is_file() for t in TABLES):
        try:
            return {t: pl.read_parquet(folder / f"{t}.parquet") for t in TABLES}
        except (OSError, pl.exceptions.PolarsError):
            pass
    built = make()
    if built is not None and folder is not None:
        folder.mkdir(parents=True, exist_ok=True)
        for t in TABLES:
            built[t].write_parquet(folder / f"{t}.parquet")
    return built


# --------------------------------------------------------------------------------------------------------
# the page's data

def build_estates_data(run: RunData, dataset: Path, out: Path, game: dict[str, Any], *, cache: Path | None = None,
                       log: Callable[[str], None] = print) -> dict[str, Any] | None:
    started = time.perf_counter()
    (out / "estates").mkdir(parents=True, exist_ok=True)
    snapshots = run.snapshots.select("snapshot_id", "year", "date").to_dicts()
    saves_data = [_cached(cache, s["snapshot_id"], lambda s=s: save_estates(dataset, run.playthrough_id, s["snapshot_id"], game)) for s in snapshots]
    if not any(d is not None and d["rows"].height for d in saves_data):
        return None
    labels = run.labels

    def text(key: str) -> str:
        return labels._text(key) or titleize(key)

    present = {e for d in saves_data if d is not None for e in d["rows"]["estate_type"].unique().to_list()}
    estates = [e for e in ESTATE_ORDER if e in present] + sorted(present - set(ESTATE_ORDER))
    e_index = {e: i for i, e in enumerate(estates)}
    # each estate's pop type at the last save that has it, and that type's gates
    pop_type: dict[str, str] = {}
    for d in saves_data:
        if d is None:
            continue
        for e, t in d["rows"].select("estate_type", "pop_type").unique("estate_type").iter_rows():
            if t:
                pop_type[e] = t
    gates = game.get("gates") or {}
    estates_meta = []
    for e in estates:
        name, colour = ESTATE_NAMES.get(e, (text(e), "#9a9a96"))
        g = gates.get(pop_type.get(e, ""), [])
        estates_meta.append({"id": e, "name": name, "color": colour, "popType": pop_type.get(e), "popName": text(pop_type[e]) if e in pop_type else None,
                             "gates": [[labels.good(k), _r(t)] for k, t in g]})

    palette = region_palette(run)
    scopes: list[dict[str, Any]] = [{"id": "world", "name": "World", "kind": "world"}]
    scopes += [{"id": f"r:{k}", "name": label, "kind": "region", "color": colour, "key": k} for k, label, colour in palette]
    scopes += [{"id": f"s:{k}", "name": label, "kind": "size", "key": k} for k, label, _, _ in SIZES]
    tops: list[list[int]] = []
    names: dict[int, tuple[Any, Any]] = {}
    for d in saves_data:
        if d is None:
            tops.append([])
            continue
        countries = d["rows"].unique("country_id").sort("people", descending=True).head(TOP_COUNTRIES)
        tops.append(countries["country_id"].to_list())
        for cid, tag, name in countries.select("country_id", "tag", "name").iter_rows():
            names[cid] = (tag, name)
    known = sorted({c for t in tops for c in t})
    first_country = len(scopes)
    scopes += [{"id": f"c:{c}", "name": labels.country(*names[c]), "kind": "country"} for c in known]
    position = {s["id"]: i for i, s in enumerate(scopes)}
    region_index = {s["key"]: i for i, s in enumerate(scopes) if s["kind"] == "region"}
    size_index = {s["key"]: i for i, s in enumerate(scopes) if s["kind"] == "size"}
    count = len(snapshots)
    measure_ids = [m[0] for m in MEASURES]
    kinds = {m[0]: m[3] for m in MEASURES}
    summary: dict[str, dict[str, Any]] = {}
    sums: dict[str, dict[str, dict[str, list[float | None]]]] = {}
    build_by: dict[str, dict[str, dict[str, list[float]]]] = {}  # scope -> estate -> building -> per save
    buildings_seen: dict[str, str] = {}

    def put(scope: int, key: str, n: int, mode: str, qs: dict[str, float | None]) -> None:
        entry = summary.setdefault(str(scope), {}).setdefault(key, {}).setdefault(mode, {q: [None] * count for _, q in QUANTILES})
        for q, v in qs.items():
            entry[q][n] = _r(v)

    saves = []
    for n, (snap, d) in enumerate(zip(snapshots, saves_data)):
        name = f"estates/{n:03d}.js"
        saves.append({"id": snap["snapshot_id"], "label": str(snap.get("year") or snap.get("date")), "date": snap.get("date"), "file": name,
                      "top": [position[f"c:{c}"] for c in tops[n]]})
        if d is None or not d["rows"].height:
            write_data(out, name, {"rows": [], "privileges": {}, "plans": {}})
            continue
        rows = d["rows"]
        region_of = dict(rows.select("country_id", "region").unique("country_id").iter_rows())
        size_of = dict(rows.select("country_id", "size").unique("country_id").iter_rows())

        def scope_ids(cid: int) -> list[int]:
            ids = [0]
            if region_of.get(cid) in region_index:
                ids.append(region_index[region_of[cid]])
            if size_of.get(cid) in size_index:
                ids.append(size_index[size_of[cid]])
            if f"c:{cid}" in position:
                ids.append(position[f"c:{cid}"])
            return ids

        for e in estates:
            part = rows.filter(pl.col("estate_type") == e)
            if not part.height:
                continue
            people = part["people"].to_numpy().astype(float)
            regions = part["region"].to_list()
            sizes = part["size"].to_list()
            groups = [(0, np.ones(part.height, dtype=bool))]
            groups += [(i, np.array([r == k for r in regions])) for k, i in region_index.items()]
            groups += [(i, np.array([s == k for s in sizes])) for k, i in size_index.items()]
            for m in measure_ids:
                values = part[m].fill_null(np.nan).to_numpy().astype(float)
                key = f"{e_index[e]}|{m}"
                for scope, mask in groups:
                    if not mask.any():
                        continue
                    if kinds[m] == "mean":
                        for mode, weights in (("w", people[mask]), ("n", np.ones(int(mask.sum())))):
                            ok = ~np.isnan(values[mask]) & (weights > 0)
                            share = float((values[mask][ok] * weights[ok]).sum() / weights[ok].sum()) if ok.sum() >= MIN_COUNTRIES else None
                            entry = summary.setdefault(str(scope), {}).setdefault(key, {}).setdefault(mode, {"mean": [None] * count})
                            entry["mean"][n] = _r(share)
                        continue
                    put(scope, key, n, "w", weighted_quantiles(values[mask], people[mask]))
                    put(scope, key, n, "n", weighted_quantiles(values[mask], np.ones(int(mask.sum()))))
            for row in part.filter(pl.col("country_id").is_in(known)).iter_rows(named=True):
                entry = summary.setdefault(str(position[f"c:{row['country_id']}"]), {})
                for m in measure_ids:
                    entry.setdefault(f"{e_index[e]}|{m}", {"own": [None] * count})["own"][n] = _r(row.get(m))
            # the scope sums of the ledger
            totals: dict[int, dict[str, float]] = {}
            for row in part.select("country_id", "people_of_estate", *[f"l_{c}" for c in (*ESTATE_IN, *ESTATE_OUT, "gold")]).iter_rows(named=True):
                for sid in scope_ids(row["country_id"]):
                    t = totals.setdefault(sid, dict.fromkeys(SUM_FIELDS, 0.0))
                    for c in (*ESTATE_IN, *ESTATE_OUT, "gold"):
                        t[c] += row[f"l_{c}"] or 0.0
                    t["people"] += row["people_of_estate"] or 0.0
            for sid, t in totals.items():
                entry = sums.setdefault(str(sid), {}).setdefault(str(e_index[e]), {c: [None] * count for c in SUM_FIELDS})
                for c in SUM_FIELDS:
                    entry[c][n] = _r(t[c])
        # constructions running, per scope, estate and building
        for cid, e, building, k in d["build"].iter_rows():
            if e not in e_index or cid not in region_of:
                continue
            buildings_seen[building] = text(building)
            for sid in scope_ids(cid):
                series = build_by.setdefault(str(sid), {}).setdefault(str(e_index[e]), {}).setdefault(building, [0.0] * count)
                series[n] += k

        # the save's file: every country x estate with its measures; the privileges held and the plans per scope
        privileges: dict[str, dict[str, list[list[Any]]]] = {}
        estates_here = rows.select("country_id", "estate_type", "people", "region")
        for scope_key, scope_filter in (("0", None), *[(str(i), k) for k, i in region_index.items()]):
            part = estates_here if scope_filter is None else estates_here.filter(pl.col("region") == scope_filter)
            if not part.height:
                continue
            base = part.group_by("estate_type").agg(pl.len().alias("countries"), pl.col("people").sum().alias("people_all"))
            have = (d["privileges"].join(part.drop("region"), on=["country_id", "estate_type"], how="inner")
                    .group_by("estate_type", "privilege").agg(pl.len().alias("n"), pl.col("people").sum().alias("people"))
                    .join(base, on="estate_type", how="left"))
            for e in estates:
                top = have.filter(pl.col("estate_type") == e).sort("n", descending=True).head(TOP_PRIVILEGES)
                if top.height:
                    privileges.setdefault(scope_key, {})[str(e_index[e])] = [
                        [text(p), int(k), _r(100.0 * k / c), _r(100.0 * pp / pa if pa else None)]
                        for p, k, pp, c, pa in top.select("privilege", "n", "people", "countries", "people_all").iter_rows()]
        plans: dict[str, dict[str, list[list[Any]]]] = {}
        if d["plans"].height:
            planned = d["plans"].with_columns(pl.col("country_id").replace_strict(region_of, default=None).alias("region"))
            for scope_key, scope_filter in (("0", None), *[(str(i), k) for k, i in region_index.items()]):
                part = planned if scope_filter is None else planned.filter(pl.col("region") == scope_filter)
                grouped = part.group_by("estate_type", "building").agg(pl.len().alias("n"))
                for e in estates:
                    top = grouped.filter(pl.col("estate_type") == e).sort("n", descending=True).head(15)
                    if top.height:
                        plans.setdefault(scope_key, {})[str(e_index[e])] = [[text(b), int(k)] for b, k in top.select("building", "n").iter_rows()]
        write_data(out, name, {
            "rows": [[position.get(f"c:{r['country_id']}", -1), _r(r["people"]), region_index.get(r["region"], -1), size_index.get(r["size"] or "", -1),
                      e_index[r["estate_type"]], *[_r(r.get(m)) for m in measure_ids]] for r in rows.iter_rows(named=True)],
            "privileges": privileges, "plans": plans})

    # the constructions chart: per scope and estate its TOP_BUILDINGS buildings by total, the rest summed
    build_out: dict[str, dict[str, list[list[Any]]]] = {}
    for sid, by_estate in build_by.items():
        for e, by_building in by_estate.items():
            ordered = sorted(by_building.items(), key=lambda kv: -sum(kv[1]))
            top, rest = ordered[:TOP_BUILDINGS], ordered[TOP_BUILDINGS:]
            series = [[buildings_seen.get(b, b), [_r(v) for v in vals]] for b, vals in top]
            if rest:
                series.append(["Other", [_r(sum(v[j] for _, v in rest)) for j in range(count)]])
            build_out.setdefault(sid, {})[e] = series
    write_data(out, "estates/summary.js", {"q": summary, "sums": sums, "build": build_out})
    measures_meta = [{"id": m, "name": label, "unit": unit, "kind": kind, "min": low, "max": high, "block": block}
                     for m, label, unit, kind, low, high, block in MEASURES]
    log(f"estates page: {count} saves, {len(estates)} estates, {len(known)} countries, {time.perf_counter() - started:.1f}s")
    return {"run": run.name, "years": list(run.years), "saves": saves, "scopes": scopes, "estates": estates_meta, "measures": measures_meta,
            "sumFields": list(SUM_FIELDS), "in": list(ESTATE_IN), "out": list(ESTATE_OUT),
            "quantiles": [{"id": key, "q": q} for q, key in QUANTILES], "firstCountry": first_country, "minCountries": MIN_COUNTRIES}


def write_estates_page(run: RunData, out: Path, *, repo: Path, project: Path, dataset: Path, cache: Path | None = None,
                       log: Callable[[str], None] = print) -> Path | None:
    try:
        game = load_game_data(repo, project)
    except Exception as err:  # the page still shows everything but the gates and the privileges' estates
        log(f"estates page: game data not loaded ({err}); privileges and wealth gates left out")
        game = {"privileges": {}, "gates": {}}
    built = build_estates_data(run, dataset, out, game, cache=cache, log=log)
    if built is None:
        log("estates page: no estate ledger in the dataset; skipped")
        return None
    write_data(out, "estates/index.js", built)
    from prosper_or_perish_constructor.run_report_estates_page import estates_page_html

    path = out / "estates.html"
    path.write_text(estates_page_html(run.name, run.years), encoding="utf-8")
    return path
