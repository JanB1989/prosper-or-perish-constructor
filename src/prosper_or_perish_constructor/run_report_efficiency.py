"""Production efficiency of every building, worked back from the save (goods page of the run report).

The save does not store production efficiency. It stores what each building earned last month, and that follows from it:

    profit = level x staffing x market access x (Σ output x price x (1 + efficiency) - Σ input x price)

each method counted at its access to input goods (dataset table `building_method_inputs`; a method without a row has all
its inputs). Prices are the market's, output and input per level the recipes', market access the save's field plus the
logistics buildings' bonus, which the field leaves out. So every building gives its average efficiency over what it makes.
Efficiency here is everything that raises a method's output per level: the general production efficiency of the place and
the country and the output modifiers of the good (town rights, specialization, sites, neighbouring farms, level scaling).

A building that makes several goods (a farm: its crop and Province Food) has one profit for all of them. The market's
exact production total of a good says how far the good lies from its makers' averages: one shift per market and good, split
over the makers by how much of their output is something else, so the rebuilt total meets the save's.

How good it is (run 6d57cfbe, seven saves 1342-1837): the rebuilt output of the world is within 0.5 % of the save's, half of
all markets and goods within 1 %, nine tenths within about 5 %; two kinds of building that make the same good in the same
location, which share their modifiers, come out within 4-5 points of each other in the later saves (8 in 1342).
"""

from __future__ import annotations

from typing import Any, Callable, Iterable

import polars as pl

ACCESS_PER_LOGISTICS_LEVEL = 0.15  # local_market_access of the logistics buildings' raw_modifier (tests check the blueprints)
LOGISTICS_GOOD = "logistics"
MIN_WORK = 0.02  # level x staffing x market access: below it the profit is rounding noise
SHARED_OUTPUT = 0.15  # a market's makers must have this share of other products before its total shifts the good
MAX_RGO_SHARE = 0.2  # a market's total says nothing about the buildings where an RGO makes more of the good than this
SHIFT_LIMITS = (-1.5, 3.0)
BAND_SHARES = (0.1, 0.25, 0.5, 0.75, 0.9)
TOP_SHARE = 0.99
# Efficiency of all goods together (weighted by value at the default price), by the category of config/goods_categories.csv
ALL, RAW, MANUFACTURED = "_all", "_raw", "_manufactured"
KEYS = ["market_id", "good_id"]
SITE_SCHEMA = {"building_id": pl.Int64, "good_id": pl.String, "location_id": pl.Int64, "base": pl.Float64, "efficiency": pl.Float64}


def building_efficiency(read: Callable[[str, list[str]], pl.DataFrame], recipes: Any, actual: pl.DataFrame) -> pl.DataFrame:
    """One row per working building and good it makes: `base` = its output without any efficiency (goods per month),
    `efficiency` = what is added to it (0.5 = +50 %). `actual`: market_id, good_id, made = what the market's buildings made of
    the good according to the save, rgo_share = the part of the good's production there that its RGOs made."""
    prices = read("market_goods", ["market_id", "good_id", "price"])  # every good, the bookkeeping goods too
    locations = read("locations", ["location_id", "market_id", "market_access"])
    buildings = read("buildings", ["building_id", "building_type", "location_id", "level", "employed", "open", "last_months_profit"])
    methods = read("building_methods", ["building_id", "production_method"]).rename({"production_method": "method"})
    if buildings["last_months_profit"].null_count() == buildings.height or not methods.height:
        return pl.DataFrame(schema=SITE_SCHEMA)
    access_to_inputs = read("building_method_inputs", ["building_id", "method", "input"])
    centres = read("markets", ["center_location_id"])["center_location_id"].drop_nulls().to_list()

    staffed = buildings.filter(pl.col("level") > 0).join(recipes.workers.filter(pl.col("workers_per_level") > 0), on="building_type").with_columns(
        (pl.col("employed").fill_null(0.0) / (pl.col("level") * pl.col("workers_per_level"))).clip(0.0, 1.0).alias("staffing"))
    # at least half of a logistics level's bonus stands without workers (its network slot)
    carriers = {recipes.method_building.get(m) for m in recipes.outputs.filter(pl.col("good_id") == LOGISTICS_GOOD)["method"]}
    bonus = staffed.filter(pl.col("building_type").is_in(sorted(c for c in carriers if c))).group_by("location_id").agg(
        (ACCESS_PER_LOGISTICS_LEVEL * pl.col("level") * (0.5 + 0.5 * pl.col("staffing"))).sum().alias("bonus"))
    working = (
        staffed.filter(pl.col("open").cast(pl.Boolean).fill_null(True))  # the save writes the flag only when closed
        .join(locations.filter(pl.col("market_id").is_not_null()), on="location_id")
        .join(bonus, on="location_id", how="left")
        # a market's centre has full access; a dataset without the field: full access everywhere
        .with_columns(pl.when(pl.col("location_id").is_in(centres)).then(1.0).otherwise(
            (pl.col("market_access").cast(pl.Float64).fill_null(1.0) + pl.col("bonus").fill_null(0.0)).clip(0.0, 1.0)).alias("access"))
        .with_columns((pl.col("level") * pl.col("staffing") * pl.col("access")).alias("work"))
        .filter(pl.col("work") > MIN_WORK)
        .select("building_id", "location_id", "market_id", "work", pl.col("last_months_profit").cast(pl.Float64).fill_null(0.0).alias("profit"))
    )
    active = methods.join(working.select("building_id", "market_id"), on="building_id")
    if access_to_inputs.height:
        active = active.join(access_to_inputs.with_columns(pl.col("input").cast(pl.Float64)).unique(["building_id", "method"]),
                             on=["building_id", "method"], how="left")
    else:
        active = active.with_columns(pl.lit(None, dtype=pl.Float64).alias("input"))
    active = active.with_columns(pl.col("input").fill_null(1.0))
    units = pl.col("input") * pl.col("per_level")
    made = active.join(recipes.outputs, on="method").join(prices, on=KEYS, how="left").with_columns(
        units.alias("units"), (units * pl.col("price").fill_null(0.0)).alias("value"))
    # a method without an output (upkeep) is no part of the profit
    cost = active.join(recipes.inputs, on="method").join(recipes.outputs.select("method").unique(), on="method", how="semi").join(
        prices, on=KEYS, how="left").group_by("building_id").agg((units * pl.col("price").fill_null(0.0)).sum().alias("cost"))
    sites = (
        made.group_by("building_id", "good_id").agg(pl.col("units", "value").sum())
        .with_columns(pl.col("value").sum().over("building_id").alias("revenue"))
        .filter((pl.col("revenue") > 0) & (pl.col("value") > 0))
        .join(working, on="building_id").join(cost, on="building_id", how="left")
        .with_columns(
            ((pl.col("profit") / pl.col("work") + pl.col("cost").fill_null(0.0)) / pl.col("revenue") - 1.0).alias("average"),
            (1.0 - pl.col("value") / pl.col("revenue")).alias("other"), (pl.col("units") * pl.col("work")).alias("base"))
    )
    shift = (
        sites.group_by(KEYS).agg((pl.col("base") * (1.0 + pl.col("average"))).sum().alias("rebuilt"), pl.col("base").sum(),
                                 (pl.col("base") * pl.col("other")).sum().alias("shared"))
        .join(actual, on=KEYS)
        .filter((pl.col("rgo_share") < MAX_RGO_SHARE) & (pl.col("shared") > SHARED_OUTPUT * pl.col("base")))
        .select(*KEYS, ((pl.col("made") - pl.col("rebuilt")) / pl.col("shared")).clip(*SHIFT_LIMITS).alias("shift"))
    )
    return sites.join(shift, on=KEYS, how="left").with_columns(
        (pl.col("average") + pl.col("other") * pl.col("shift").fill_null(0.0)).clip(lower_bound=-1.0).alias("efficiency")).select(*SITE_SCHEMA)


def efficiency_bands(sites: pl.DataFrame, default_price: pl.DataFrame, manufactured: Iterable[str]) -> pl.DataFrame:
    """Per good, and for all goods, the raw and the manufactured ones together: how efficiency spreads over the
    buildings. q0..q4 = BAND_SHARES of the output lies below, `top` = TOP_SHARE, `mean`. Every building weighs what it
    would make without efficiency (`base`; goods together: at the default price). [good_id, q0, ..., q4, top, mean, base]"""
    valued = sites.join(default_price, on="good_id").with_columns((pl.col("base") * pl.col("default_price")).alias("worth"))
    manufactured = sorted(manufactured)
    parts = [sites.select("good_id", "efficiency", pl.col("base").alias("w")),
             valued.select(pl.lit(ALL).alias("good_id"), "efficiency", pl.col("worth").alias("w"))]
    if manufactured:
        kind = pl.when(pl.col("good_id").is_in(manufactured)).then(pl.lit(MANUFACTURED)).otherwise(pl.lit(RAW))
        parts.append(valued.select(kind.alias("good_id"), "efficiency", pl.col("worth").alias("w")))
    ranked = pl.concat(parts).filter(pl.col("w") > 0).sort("good_id", "efficiency").with_columns(
        (pl.col("w").cum_sum().over("good_id") / pl.col("w").sum().over("good_id")).alias("share"))

    def at(share: float) -> pl.Expr:
        return pl.col("efficiency").filter(pl.col("share") >= share - 1e-9).first()

    return ranked.group_by("good_id").agg(
        *[at(q).alias(f"q{i}") for i, q in enumerate(BAND_SHARES)], at(TOP_SHARE).alias("top"),
        ((pl.col("efficiency") * pl.col("w")).sum() / pl.col("w").sum()).alias("mean"), pl.col("w").sum().alias("base"))
