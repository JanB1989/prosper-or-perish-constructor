"""The run report's estates page (`estates.html`): how the estates of the countries fare, earn, spend and build.

Data per save (`save_estates`, cached as parquet per save):
- `estate_ledger` (engine table `estates`): per country and estate its gold, satisfaction, Wealth Impact (income /
  expense of its ledger: the number the goods' `wealth_impact_threshold` gates read), last month's ledger and the building
  it plans next. Land owners only (a dead country keeps its estates in the save).
- `population`: the estate's people (an estate without people in a country is left out there; the crown has none).
- `country_government`: the implemented privileges, each counted for its estate (`estate = ...` of the privilege in
  the game's `estate_privileges`).
- `constructions`: the civil constructions running at the save, by the estate paying for them (none = the crown), named
  by the building they raise (`building_id` in the save's `buildings`; the price key is shared by many buildings) or
  by their kind (roads, RGO expansion, settlement rank), grouped by the building's `category`. Gold: estates store none
  on a construction, they pay through their ledger (constructions and roads, investment; with their price multiplier),
  split here by the constructions they have running; the crown's constructions hold the gold paid at their start,
  spread over their build time as gold a month.
- `location_estate_tax` + the locations' people: the commoners' part of the tax base, what the peasants estate keeps of it
  (peasant enfranchisement, which the save does not store) and what is booked to the nobles (`commoners_split`).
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

CACHE_VERSION = "estates-3"
OTHER_REGION = "other"
TOP_COUNTRIES = 20  # countries of each save with lines of their own (by people)
TOP_BUILDINGS = 20  # buildings per scope and estate in the "most built" bars
TOP_UNDER_WAY = 25  # buildings per scope and estate in the save's table of constructions running
DAYS_A_MONTH = 30.4
# constructions without a building: their kind (price key prefix) -> category id; explorations are no construction of a building
OTHER_KINDS = (("build_", "pp_roads"), ("expand_rgo_", "pp_rgo_expansion"), ("town_upgrade", "pp_settlement_rank"), ("city_upgrade", "pp_settlement_rank"),
               ("megalopolis_upgrade", "pp_settlement_rank"))
# the building categories as the game names them (main_menu buildings_l_english), and the kinds without a building
CATEGORY_NAMES = {"colonial_category": "Colonial Buildings", "cultural_category": "Cultural Buildings", "defense_category": "Defensive Buildings",
                  "government_category": "Government Buildings", "infrastructure_category": "Infrastructure Buildings",
                  "military_category": "Military Buildings", "naval_category": "Naval Buildings", "rgo_building_category": "Raw Material Production",
                  "rgo_enhancement_category": "Raw Material Enhancement", "basic_industry_category": "Basic Industry",
                  "weapons_industry_category": "Weapons Industry", "consumer_goods_category": "Consumer Goods", "estate_category": "Estate Buildings",
                  "religious_category": "Religious Buildings", "trade_category": "Trade Buildings", "village_category": "Villages",
                  "pp_roads": "Roads", "pp_rgo_expansion": "RGO expansion", "pp_settlement_rank": "Settlement rank", "pp_other": "Other"}
TOP_PRIVILEGES = 30  # privileges per scope and estate in the save's table
ESTATE_ORDER = ("nobles_estate", "clergy_estate", "burghers_estate", "peasants_estate", "tribes_estate", "dhimmi_estate",
                "cossacks_estate", "crown_estate")
CROWN = "crown_estate"
UPPER = ("nobles", "clergy", "burghers")  # the pop types with `upper = yes` (a goods block's `upper` key)
POP_TYPES = ("nobles", "clergy", "burghers", "laborers", "soldiers", "peasants", "tribesmen", "slaves")
# the ledger lines summed per scope: in, out, gold, people
SUM_FIELDS = (*ESTATE_IN, *ESTATE_OUT, "gold", "people")
CATEGORY_PALETTE = ("#2a78d6", "#e34948", "#eda100", "#1baf7a", "#e87ba4", "#4a3aa7", "#008300", "#a0522d", "#5fb8c4", "#eb6834",
                    "#7d8b2a", "#9a9a96", "#c9a227", "#6b4c9a", "#b3b3ad", "#3c6e71", "#d1495b", "#66a182")

# id, label, unit, kind (band: quantiles; mean: one line, the share of countries / people), axis min, axis max, block
MEASURES: tuple[tuple[str, str, str, str, float | None, float | None, str], ...] = (
    ("satisfaction", "Satisfaction", "pct", "band", 0.0, 100.0, "standing"),
    ("privileges", "Privileges held", "num", "band", 0.0, None, "standing"),
    ("people_share", "Share of the country's people", "pct", "band", 0.0, None, "standing"),
    ("income_share", "Share of all estate income in the country", "pct", "band", 0.0, None, "standing"),
    ("wealth_impact", "Wealth Impact (income / expenses)", "num", "band", 0.0, None, "wealth"),
    ("gates_open", "Wealth-gated goods it may buy", "pct", "band", 0.0, 100.0, "wealth"),
    ("gold_months", "Gold in months of its income", "months", "band", 0.0, None, "wealth"),
    ("saving", "Kept of its income (balance)", "pct", "band", None, None, "wealth"),
    ("deficit", "Estates spending above their income", "pct", "mean", 0.0, None, "wealth"),
    ("income_head", "Income a month per 1,000 of its people", "num", "band", 0.0, None, "money"),
    ("spend_head", "Spending a month per 1,000 of its people", "num", "band", 0.0, None, "money"),
    ("tax_rate", "Taxes paid, share of its income", "pct", "band", 0.0, None, "money"),
    ("needs_share", "Pop needs, share of its spending", "pct", "band", 0.0, None, "money"),
    ("build_share", "Buildings and roads, share of its spending", "pct", "band", 0.0, None, "money"),
    ("building", "Estates with a construction running", "pct", "mean", 0.0, None, "money"),
    ("commoners_kept", "Commoners' share of the tax base the peasants estate keeps", "pct", "band", 0.0, 100.0, "split"),
    ("commoners_passed", "Commoners' share passed to the nobles, against the estate's own taxable income", "pct", "band", 0.0, None, "split"),
)
# The engine splits a location's tax base between the estates by the wealth of their people: people x a weight per pop
# type (fitted on the per-location estate tax of three saves, r2 0.998-1.0: nobles 2.5 x a burgher, clergy 0.625 x,
# a peasant, laborer or soldier 0.025 x, slaves nothing). Of the commoners' part the peasants estate keeps the
# location's peasant enfranchisement; the rest is booked to the nobles (`disenfranchise_to`).
WEALTH_WEIGHT_NOBLES = 10.0
WEALTH_WEIGHT_COMMONERS = 0.1
COMMONERS = ("peasants", "laborers", "soldiers")


def commoners_split(estate_tax: pl.DataFrame, locations: pl.DataFrame) -> pl.DataFrame:
    """Per country: `kept` (taxable income the peasants estate has), `passed` (the commoners' part booked to the
    nobles), `nobles` (the nobles' taxable income, that part included). Gold a month, controlled tax."""
    schema = {"country_id": pl.Int64, "kept": pl.Float64, "passed": pl.Float64, "nobles": pl.Float64}
    if estate_tax.is_empty() or locations.is_empty():
        return pl.DataFrame(schema=schema)
    tax = (estate_tax.filter(pl.col("estate").is_in(["nobles_estate", "peasants_estate"]))
           .with_columns(pl.col("location_id").cast(pl.Int64), pl.col("tax").cast(pl.Float64).fill_null(0.0))
           .group_by("location_id").agg(pl.col("tax").filter(pl.col("estate") == "nobles_estate").sum().alias("n"),
                                        pl.col("tax").filter(pl.col("estate") == "peasants_estate").sum().alias("p")))
    common = pl.sum_horizontal(*[pl.col(f"population_{c}").cast(pl.Float64).fill_null(0.0) for c in COMMONERS]) * WEALTH_WEIGHT_COMMONERS
    noble = pl.col("population_nobles").cast(pl.Float64).fill_null(0.0) * WEALTH_WEIGHT_NOBLES
    frame = (locations.filter(pl.col("owner_country_id").is_not_null())
             .select(pl.col("location_id").cast(pl.Int64), pl.col("owner_country_id").cast(pl.Int64).alias("country_id"),
                     common.alias("cw"), noble.alias("nw"))
             .join(tax, on="location_id", how="inner")
             .with_columns(pl.when(pl.col("cw") + pl.col("nw") > 0)
                           .then((pl.col("n") + pl.col("p")) * pl.col("cw") / (pl.col("cw") + pl.col("nw"))).otherwise(pl.col("p")).alias("full")))
    return frame.group_by("country_id").agg(pl.col("p").sum().alias("kept"),
                                            (pl.col("full") - pl.col("p")).clip(lower_bound=0.0).sum().alias("passed"),
                                            pl.col("n").sum().alias("nobles")).cast(schema)


# --------------------------------------------------------------------------------------------------------
# game data: privileges -> estate, wealth gates per pop type

def load_game_data(repo: Path, project: Path) -> dict[str, Any]:
    """{"privileges": privilege -> estate, "gates": pop type -> [(good, threshold), ...], "categories": building -> its
    `category`} of the built game."""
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
    categories: dict[str, str] = {}
    for entry in load_merged_directory(profile, "building_types", scope="in_game").entries:
        category = entry.value.first("category") if isinstance(entry.value, CList) else None
        if isinstance(category, str):
            categories[entry.key.split(":")[-1]] = category
    return {"privileges": privileges, "gates": {t: sorted(g, key=lambda x: x[1]) for t, g in gates.items()}, "categories": categories}


def construction_name(price: object, building_type: object = None) -> str | None:
    """A civil construction's building: the type of the building it raises (`building_id` in the save's buildings),
    else its kind from the price key (roads `build_<kind>_road` -> `<kind>_road`, `expand_rgo_<kind>`, `town_upgrade`);
    None for explorations."""
    if isinstance(building_type, str) and building_type:
        return building_type
    if not isinstance(price, str) or not price or price.startswith("start_exploration"):
        return None
    if price.startswith("build_") and price.endswith("_road"):
        return price.removeprefix("build_")
    return price.removesuffix("_price")


def construction_label(building: str, text: Callable[[str], str]) -> str:
    """A construction's name on the page: the building's own name, or its kind for the ones without a building."""
    if building.startswith("expand_rgo_"):
        return f"RGO expansion ({building.removeprefix('expand_rgo_').replace('_', ' ')})"
    if building.endswith("_upgrade") and building.split("_")[0] in ("town", "city", "megalopolis"):
        return f"Rank: {building.split('_')[0]}"
    return text(building)


def construction_category(building: str, categories: dict[str, str]) -> str:
    """The building's `category`, or the kind of a construction without a building (roads, RGO expansion, rank)."""
    if building in categories:
        return categories[building]
    if building.endswith("_road"):
        return "pp_roads"
    for prefix, category in OTHER_KINDS:
        if building.startswith(prefix):
            return category
    return "pp_other"


# --------------------------------------------------------------------------------------------------------
# one save

def save_estates(dataset: Path, playthrough: str, snapshot: str, game: dict[str, Any]) -> dict[str, pl.DataFrame] | None:
    """The save's tables: `rows` (country x estate, measures and ledger), `build` (constructions by country, estate and
    building), `plans` (country, estate, planned building), `privileges` (country, estate, privilege). None without a
    ledger."""
    from prosper_or_perish_constructor.run_report_goods import _read

    ledger = _read(dataset, "estate_ledger", playthrough, snapshot,
                   ["country_id", "estate_type", "gold", "balance", "wealth_impact", "satisfaction", "planned_building", *ESTATE_IN, *ESTATE_OUT])
    locations = _read(dataset, "locations", playthrough, snapshot, ["location_id", "owner_country_id", "total_population", "macro_region", "super_region",
                                                                    "population_nobles", *[f"population_{c}" for c in COMMONERS]])
    split = commoners_split(_read(dataset, "location_estate_tax", playthrough, snapshot, ["location_id", "estate", "tax"]), locations)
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

    # constructions running: the building they raise (buildings table) or their kind; the crown's paid gold (paid when
    # the construction starts) spread over its build time is its gold a month; estates book theirs in the ledger
    cons = _read(dataset, "constructions", playthrough, snapshot, ["type", "country_id", "estate", "price", "building_id", "total", "gold_spent"])
    build = pl.DataFrame(schema={"country_id": pl.Int64, "estate_type": pl.String, "building": pl.String, "category": pl.String,
                                 "n": pl.Float64, "gold_month": pl.Float64})
    if not cons.is_empty():
        categories = game.get("categories") or {}
        cons = cons.filter(pl.col("type") == "CIVIL").with_columns(pl.col("building_id").cast(pl.Int64))
        types = _read(dataset, "buildings", playthrough, snapshot, ["building_id", "building_type"])
        if not types.is_empty():
            cons = cons.join(types.select(pl.col("building_id").cast(pl.Int64), "building_type").unique("building_id"), on="building_id", how="left")
        else:
            cons = cons.with_columns(pl.lit(None, dtype=pl.String).alias("building_type"))
        named = [construction_name(p, b) for p, b in zip(cons["price"].to_list(), cons["building_type"].to_list())]
        cons = cons.with_columns(pl.Series("building", named, dtype=pl.String)).filter(pl.col("building").is_not_null())
        cons = cons.with_columns(pl.Series("category", [construction_category(b, categories) for b in cons["building"].to_list()], dtype=pl.String))
        build = (cons.with_columns(pl.col("country_id").cast(pl.Int64), pl.col("estate").fill_null(CROWN).alias("estate_type"),
                                   pl.when(pl.col("total").cast(pl.Float64) > 0)
                                   .then(pl.col("gold_spent").cast(pl.Float64) * DAYS_A_MONTH / pl.col("total").cast(pl.Float64)).alias("gold_month"))
                 .group_by("country_id", "estate_type", "building", "category")
                 .agg(pl.len().cast(pl.Float64).alias("n"), pl.col("gold_month").sum().alias("gold_month")))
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
    pair = pl.col("estate_type").is_in(["peasants_estate", "nobles_estate"])
    own = pl.when(pl.col("estate_type") == "nobles_estate").then(pl.col("nobles")).otherwise(pl.col("kept"))
    rows = rows.join(split, on="country_id", how="left").with_columns(
        pl.when(pair & (pl.col("kept") + pl.col("passed") > 0)).then(pl.col("kept") / (pl.col("kept") + pl.col("passed")) * 100).alias("commoners_kept"),
        pl.when(pair & (own > 0)).then(pl.col("passed") / own * 100).alias("commoners_passed"))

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


def _scoped(frame: pl.DataFrame, region_of: dict[int, str], region_index: dict[str, int]) -> pl.DataFrame:
    """frame twice over: once for the world (scope "0"), once for the world region of each row's country (its scope id)."""
    regional = {cid: str(region_index[r]) for cid, r in region_of.items() if r in region_index}
    world = frame.with_columns(pl.lit("0").alias("scope"))
    by_region = frame.with_columns(pl.col("country_id").replace_strict(regional, default=None, return_dtype=pl.String).alias("scope"))
    return pl.concat([world, by_region.filter(pl.col("scope").is_not_null())])


def _top_per_scope(frame: pl.DataFrame, region_of: dict[int, str], region_index: dict[str, int], e_index: dict[str, int], item: str,
                   value: str, limit: int, row: Callable[[dict[str, Any]], list[Any]], extra: list[str] | None = None,
                   extra_sum: list[str] | None = None) -> dict[str, dict[str, list[list[Any]]]]:
    """{scope: {estate index: [row(...) for the `limit` items with the largest summed `value`]}} for the world and the
    regions: one group-by over the save, not a filter per scope and estate."""
    out: dict[str, dict[str, list[list[Any]]]] = {}
    if not frame.height:
        return out
    keys = ["scope", "estate_type", item, *(extra or [])]
    grouped = (_scoped(frame, region_of, region_index).group_by(keys)
               .agg(pl.col(value).sum(), *[pl.col(c).sum() for c in extra_sum or []])
               .sort(["scope", "estate_type", value, item], descending=[False, False, True, False])
               .group_by("scope", "estate_type", maintain_order=True).head(limit))
    for r in grouped.iter_rows(named=True):
        if r["estate_type"] in e_index:
            out.setdefault(r["scope"], {}).setdefault(str(e_index[r["estate_type"]]), []).append(row(r))
    return out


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
    build_by: dict[str, dict[str, dict[str, list[float]]]] = {}  # scope -> estate -> building -> constructions per save
    cat_n: dict[str, dict[str, dict[str, list[float]]]] = {}  # scope -> estate -> category -> constructions per save
    cat_gold: dict[str, dict[str, dict[str, list[float]]]] = {}  # scope -> estate -> category -> gold a month (crown only)
    building_category: dict[str, str] = {}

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
        # constructions running, per scope, estate, building and category
        for cid, e, building, category, k, gold in d["build"].select("country_id", "estate_type", "building", "category", "n", "gold_month").iter_rows():
            if e not in e_index or cid not in region_of:
                continue
            building_category[building] = category
            for sid in scope_ids(cid):
                key = str(e_index[e])
                build_by.setdefault(str(sid), {}).setdefault(key, {}).setdefault(building, [0.0] * count)[n] += k
                cat_n.setdefault(str(sid), {}).setdefault(key, {}).setdefault(category, [0.0] * count)[n] += k
                if e == CROWN:
                    cat_gold.setdefault(str(sid), {}).setdefault(key, {}).setdefault(category, [0.0] * count)[n] += gold or 0.0
        underway = _top_per_scope(d["build"].rename({"n": "k"}), region_of, region_index, e_index, "building", "k", TOP_UNDER_WAY,
                                  lambda r: [construction_label(r["building"], text), r["category"], int(r["k"])], extra=["category"])
        # the save's file: every country x estate with its measures; the privileges held and the plans per scope
        estates_here = rows.select("country_id", "estate_type", "people")
        held_by = d["privileges"].join(estates_here, on=["country_id", "estate_type"], how="inner").with_columns(pl.lit(1.0).alias("k"))
        bases = _scoped(estates_here, region_of, region_index).group_by("scope", "estate_type").agg(
            pl.len().alias("countries"), pl.col("people").sum().alias("people_all"))
        base_of = {(s, e): (c, pa) for s, e, c, pa in bases.iter_rows()}

        def privilege_row(r: dict[str, Any]) -> list[Any]:
            c, pa = base_of.get((r["scope"], r["estate_type"]), (0, 0.0))
            return [text(r["privilege"]), int(r["k"]), _r(100.0 * r["k"] / c if c else None), _r(100.0 * r["people"] / pa if pa else None)]

        privileges = _top_per_scope(held_by, region_of, region_index, e_index, "privilege", "k", TOP_PRIVILEGES, privilege_row, extra_sum=["people"])
        plans = _top_per_scope(d["plans"].with_columns(pl.lit(1.0).alias("k")), region_of, region_index, e_index, "building", "k", 15,
                               lambda r: [text(r["building"]), int(r["k"])])
        write_data(out, name, {
            "rows": [[position.get(f"c:{r['country_id']}", -1), _r(r["people"]), region_index.get(r["region"], -1), size_index.get(r["size"] or "", -1),
                      e_index[r["estate_type"]], *[_r(r.get(m)) for m in measure_ids]] for r in rows.iter_rows(named=True)],
            "privileges": privileges, "plans": plans, "underway": underway})

    # what each estate builds: constructions and gold a month by category per save, the buildings it built most.
    # Gold: an estate's ledger lines for constructions and investment, split by its constructions running at the save;
    # the crown's from the gold its running constructions paid, spread over their build time
    totals_by_category: dict[str, float] = {}
    for by_estate in cat_n.get("0", {}).values():
        for c, vals in by_estate.items():
            totals_by_category[c] = totals_by_category.get(c, 0.0) + sum(vals)
    category_ids = sorted(totals_by_category, key=lambda c: -totals_by_category[c])
    c_index = {c: i for i, c in enumerate(category_ids)}
    categories_meta = [{"id": c, "name": CATEGORY_NAMES.get(c) or titleize(c.removesuffix("_category")), "color": CATEGORY_PALETTE[i % len(CATEGORY_PALETTE)]}
                       for i, c in enumerate(category_ids)]
    crown_key = str(e_index[CROWN]) if CROWN in e_index else None
    build_out: dict[str, dict[str, dict[str, Any]]] = {}
    for sid, by_estate in cat_n.items():
        for e, by_cat in by_estate.items():
            if e == crown_key:
                gold = {c: [_r(v) for v in vals] for c, vals in (cat_gold.get(sid, {}).get(e) or {}).items()}
            else:
                ledger_sum = sums.get(sid, {}).get(e) or {}
                spend = [(ledger_sum.get("infra_expense", [None] * count)[j] or 0.0) + (ledger_sum.get("invest_expense", [None] * count)[j] or 0.0)
                         for j in range(count)]
                running = [sum(vals[j] for vals in by_cat.values()) for j in range(count)]
                gold = {c: [_r(spend[j] * vals[j] / running[j]) if running[j] else (0.0 if spend[j] == 0 else None) for j in range(count)]
                        for c, vals in by_cat.items()}
            most = sorted((build_by.get(sid, {}).get(e) or {}).items(), key=lambda kv: -sum(kv[1]))[:TOP_BUILDINGS]
            build_out.setdefault(sid, {})[e] = {
                "n": {str(c_index[c]): [_r(v) for v in vals] for c, vals in by_cat.items()},
                "gold": {str(c_index[c]): vals for c, vals in gold.items() if c in c_index},
                "top": [[construction_label(b, text), c_index.get(building_category.get(b, "pp_other"), -1), _r(sum(vals))] for b, vals in most],
            }
    write_data(out, "estates/summary.js", {"q": summary, "sums": sums, "build": build_out})
    measures_meta = [{"id": m, "name": label, "unit": unit, "kind": kind, "min": low, "max": high, "block": block}
                     for m, label, unit, kind, low, high, block in MEASURES]
    log(f"estates page: {count} saves, {len(estates)} estates, {len(known)} countries, {time.perf_counter() - started:.1f}s")
    return {"run": run.name, "years": list(run.years), "saves": saves, "scopes": scopes, "estates": estates_meta, "measures": measures_meta,
            "categories": categories_meta, "categoryIndex": {c: i for i, c in enumerate(category_ids)}, "sumFields": list(SUM_FIELDS), "in": list(ESTATE_IN), "out": list(ESTATE_OUT),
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
