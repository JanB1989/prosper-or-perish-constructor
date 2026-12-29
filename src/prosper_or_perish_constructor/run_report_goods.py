"""Goods page of the run report: what makes every good and what uses it, per save and world region.

`write_goods_page` writes `goods.html` next to the run report and its data under `goods/`:

- `goods/index.js`: saves, world regions, goods (display order, group, icon, base price), buildings, production
  methods (name, building, recipe per level) and the demand types;
- `goods/<n>.js`, one per save: producers ``p`` [good, building, method, region, amount, levels, buildings, workers,
  recipe, output without efficiency, output with it (production efficiency, run_report_efficiency)], building inputs ``c`` [good, building, method, region, wanted, received, recipe], other demand ``d``
  [good, bucket, region, wanted, received], trade and other supply ``s`` [good, bucket, region, amount], market
  figures ``m`` [good, region, price x volume, volume, supply, demand, stockpile, markets short, markets in surplus,
  markets, months stored], months stored in the world ``w`` [good, months], trade between world regions ``x`` [good,
  region, imports, exports] (the trade routes that ran and cross the region's border) and the workforce ``f`` [good or
  -1 = no goods output, building, region, workers] (`save_workforce`); amounts are goods per month,
  indices point into the index lists (-1 = none); months stored = the typical market's stock ÷ its demand (`_weighted_median`);
- `goods/summary.js`: per good and save the world production, use and price, production / use by building type,
  the spread over markets of the price, the months stored and the stock fill (`market_bands`), and what merchants and
  burghers moved, where it landed and at which prices (`trade`, run_report_trade.good_series), for the charts over the run;
  `eff` = the spread of production efficiency over the good's buildings, and under `_all`, `_raw` and `_manufactured` that
  of all goods together.

How production is split. A market's totals per good are exact (`supplied_Production`, `demanded_Building`,
`taken_Building`). A good's `base_production` x the market's idle peasants (thousands) is part of that production
and comes off first ("Idle peasants (base production)"; the saves match it to the fifth digit). The save does not
say which building made how much of the rest, so every producer gets a recipe estimate =
its active method's output per level x level x staffing (workers / (workers per level x level)); RGOs get their
workers (one unit per 1,000 workers). The recipe misses production efficiency, output modifiers, throughput, input
shortages and market access, so per good one factor for buildings and one for RGOs is fitted over all markets
(least squares of market production on the two recipe totals) and each market's exact total is split by recipe x
factor. "Output vs recipe" (amount / recipe) is that rough efficiency. Building inputs are split the same way over
the recipe's input amounts, scaled to what the market's buildings wanted and received.

Crown spending (slider demand, slider_demand.py). The court, diplomatic and cultural sliders buy goods in the markets
of each country's proximity sources. The game books that as temporary demand, in one figure with the demand of events. The save also
keeps, on every market's centre location, the gold of goods each demand basket asked for this month (dataset table
`slider_demand_markets`, at base prices), and one gold of a basket is a fixed list of goods (`goods_demand/pp_slider_demand.txt` of the
mod the game ran). So per market and good the slider's part = gold x the basket's amount of the good, never more than
the market's temporary demand for it, and it received the same share of what it wanted as all temporary demand there.
The three sliders are demand types of their own (`SLIDER_BUCKETS`); what is left of the temporary demand is events.
Checked on run 22958ba6 (1352, 1442, 1572): the typical market and good is within 2 % of the save's temporary demand.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import numpy as np
import polars as pl

from prosper_or_perish_constructor.run_report_data import write_data
from prosper_or_perish_constructor.run_report_efficiency import ALL, MANUFACTURED, RAW, building_efficiency, efficiency_bands
from prosper_or_perish_constructor.run_report_charts import (
    COUNTED_GOODS,
    LABOUR_GOOD,
    OTHER_GREY,
    land_region_expr,
    region_palette,
    titleize,
)

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

CACHE_VERSION = "goods-13"
# What the goods page shows: the counted goods and labour, which it lists as a good of its own (what makes it, which
# buildings buy it, its price over the markets).
SHOWN_GOODS = COUNTED_GOODS | {LABOUR_GOOD}
RGO = "rgo"  # pseudo building of the RGO rows
OTHER = "_other"  # pseudo building for market totals no recipe explains
IDLE = "_idle"  # pseudo building of the goods' base production by idle peasants
# demand that is not a building input: market bucket, label, colour
DEMAND_BUCKETS: tuple[tuple[str, str, str], ...] = (
    ("Pops", "Pops", "#1baf7a"),
    ("Construction", "Construction", "#a0522d"),
    ("Units", "Armies & navies", "#e34948"),
    ("Roads", "Roads", "#7d8b2a"),
    ("Minting", "Minting", "#c9a227"),
    ("SlaveRgos", "Slave RGOs", "#8a4f7d"),
    ("Consumption", "Religious orders & government", "#4a3aa7"),
    ("SliderCourt", "Crown: court spending", "#f08c2e"),
    ("SliderDiplomatic", "Crown: diplomatic spending", "#2a78d6"),
    ("SliderCultural", "Crown: cultural spending", "#e87ba4"),
    ("Temporary", "Events (temporary)", "#9a9a96"),
    ("Trade", "Exports", "#5fb8c4"),
    ("BurgherTrades", "Burgher trade out", "#00a3a3"),
)
# The market's demanded_Consumption is three things, told apart by the good: the coin laws' metals are minted (vanilla
# laws: <good>_used_for_minting; no other demand in that bucket names them, event demands are Temporary), slaves go to
# the slave RGOs (slave_rgo_demands), and the rest is religious orders, bureaucracy and colonial charters.
MINTED_GOODS = frozenset({"goods_gold", "silver", "copper"})
SPLIT_BUCKETS = frozenset({"Minting", "SlaveRgos"})  # not columns of market_goods: taken out of Consumption per good
# The crown sliders' goods, taken out of Temporary per market and good (module docstring): slider -> demand bucket. A
# demand basket of the mod is `pp_sd_<slider>` or `pp_sd_<slider>_<variant>` (the court has one per court culture).
SLIDER_BUCKETS = {"court": "SliderCourt", "diplomatic": "SliderDiplomatic", "cultural": "SliderCultural"}
SLIDER_BASKETS = Path("in_game/common/goods_demand/pp_slider_demand.txt")
SLIDER_MARKETS = "slider_demand_markets"
_BASKET_SCHEMA = {"name": pl.String, "bucket": pl.String, "good_id": pl.String, "per_gold": pl.Float64}
SUPPLY_BUCKETS: tuple[tuple[str, str, str], ...] = (
    ("Trade", "Imports", "#5fb8c4"),
    ("BurgherTrades", "Burgher trade in", "#00a3a3"),
)
OTHER_REGION = "other"
# Goods page groups (display order): key, label, colour. A good's group comes from config/goods_categories.csv:
# its staple_group first (staple foods), else its subcategory, else its category.
PAGE_GROUPS: tuple[tuple[str, str, str], ...] = (
    ("staple", "Staple foods", "#1baf7a"),
    ("cash", "Cash crops", "#eda100"),
    ("beasts", "Horses & beasts", "#a0522d"),
    ("prepared", "Prepared food & drink", "#7d8b2a"),
    ("building", "Building materials", "#8c8c88"),
    ("minerals", "Metals, ores & minerals", "#4a3aa7"),
    ("precious", "Precious & rare", "#e87ba4"),
    ("textiles", "Textiles & leather", "#2a78d6"),
    ("crafts", "Crafts & luxuries", "#00a3a3"),
    ("industry", "Tools, arms & ships", "#e34948"),
    ("other", "Other", "#9a9a96"),
)
PAGE_GROUP_BY_SUBCATEGORY = {
    "industrial_crops": "cash", "plant_fibers": "cash", "spices": "cash", "stimulants": "cash", "sweeteners": "cash",
    "tree_crops": "cash", "apiary": "cash",
    "animal_husbandry": "beasts",
    "prepared_food": "prepared", "beverages": "prepared",
    "timber": "building", "earth_materials": "building", "construction_stone": "building", "construction_materials": "building",
    "metal_ores": "minerals", "fuel": "minerals", "industrial_minerals": "minerals", "surface_minerals": "minerals",
    "precious_minerals": "precious", "aquatic_resources": "precious", "wild_luxuries": "precious", "animal_products": "precious",
    "textiles_and_leather": "textiles",
    "luxury_crafts": "crafts", "books_and_paper": "crafts", "medicinals": "crafts",
    "metal_goods": "industry", "military_goods": "industry", "naval_goods": "industry", "industrial_inputs": "industry",
}
FLOW_TABLES = ("producers", "consumers", "demand", "supply", "market", "stock_months", "trade", "workforce", "efficiency")
FACTOR_LIMITS = (0.02, 50.0)


# --------------------------------------------------------------------------------------------------------
# Game data


class Recipes:
    """Production methods (output and inputs per level) and workers per building level, from the parser profile."""

    def __init__(self, repo: Path, project: Path):
        from eu5gameparser.domain.buildings import load_building_data
        from eu5gameparser.domain.goods import load_goods_data

        from prosper_or_perish_constructor.free_building_levels import resolve_parser_config
        from prosper_or_perish_constructor.pp_production_sheet import _base_production

        config = resolve_parser_config(repo, project)
        profile = str(config.get("profile") or "constructor")
        load_order = repo / str(config.get("load_order") or "constructor.load_order.toml")
        data = load_building_data(profile=profile, load_order_path=load_order)
        methods = data.production_methods
        self.outputs = methods.filter(pl.col("produced").is_not_null() & (pl.col("output") > 0)).select(
            pl.col("name").alias("method"), pl.col("produced").alias("good_id"), pl.col("output").alias("per_level"))
        self.inputs = (
            methods.select(pl.col("name").alias("method"), "input_goods", "input_amounts")
            .explode("input_goods", "input_amounts")
            .rename({"input_goods": "good_id", "input_amounts": "per_level"})
            .filter(pl.col("good_id").is_not_null() & (pl.col("per_level") > 0))
        )
        self.method_building = dict(methods.select("name", "building").iter_rows())
        self.workers = data.buildings.select(pl.col("name").alias("building_type"), pl.col("employment_size").alias("workers_per_level"))
        self.categories = dict(data.buildings.select("name", "category").iter_rows())
        # goods' base_production: what every 1,000 idle peasants of a market add to its production
        goods = load_goods_data(profile=profile, load_order_path=load_order).goods
        self.base_production = {name: value for name, raw in goods.select("name", "data").iter_rows()
                                if (value := _base_production(raw))}
        digest = hashlib.sha1()
        for frame in (self.outputs.sort("method", "good_id"), self.inputs.sort("method", "good_id"), self.workers.sort("building_type")):
            digest.update(frame.write_csv().encode())
        digest.update(json.dumps(self.base_production, sort_keys=True).encode())
        self.manufactured = manufactured_goods(repo)
        digest.update(",".join(sorted(self.manufactured)).encode())
        self.slider_baskets = load_slider_baskets(project)
        if self.slider_baskets.height:
            digest.update(self.slider_baskets.sort("name", "good_id").write_csv().encode())
        self.digest = digest.hexdigest()[:12]

    def recipe(self, method: str) -> dict[str, list[list[Any]]]:
        out = self.outputs.filter(pl.col("method") == method).select("good_id", "per_level").rows()
        inp = self.inputs.filter(pl.col("method") == method).select("good_id", "per_level").rows()
        return {"out": [list(r) for r in out], "in": [list(r) for r in inp]}


def manufactured_goods(repo: Path) -> frozenset[str]:
    """The goods made from other goods: category `manufactured` of config/goods_categories.csv."""
    path = repo / "config" / "goods_categories.csv"
    if not path.is_file():
        return frozenset()
    return frozenset(pl.read_csv(path, infer_schema=False).filter(pl.col("category") == "manufactured")["good"])


def parse_slider_baskets(text: str) -> pl.DataFrame:
    """The demand baskets of `goods_demand/pp_slider_demand.txt`: name, demand bucket, good, goods per gold."""
    rows = []
    for name, body in re.findall(r"^(pp_sd_\w+)\s*=\s*\{(.*?)^\}", text, re.S | re.M):
        slider = next((k for k in SLIDER_BUCKETS if name == f"pp_sd_{k}" or name.startswith(f"pp_sd_{k}_")), None)
        if slider is None:
            continue
        rows += [{"name": name, "bucket": SLIDER_BUCKETS[slider], "good_id": good, "per_gold": float(amount)}
                 for good, amount in re.findall(r"^\s*(\w+)\s*=\s*(-?[\d.]+)\s*$", body, re.M)]
    return pl.DataFrame(rows, schema=_BASKET_SCHEMA)


def load_slider_baskets(project: Path) -> pl.DataFrame:
    """The slider demand baskets of the built mod or, when this checkout does not build them, of the deployed mod (the
    one the game ran). Empty when neither has slider demand."""
    from eu5_mod_orchestrator.config import load_project_config

    try:
        config = load_project_config(project)
    except Exception:  # noqa: BLE001 - no project config, no baskets: the page shows temporary demand whole
        return pl.DataFrame(schema=_BASKET_SCHEMA)
    for base in (config.mod_root, config.deploy_target):
        path = base / SLIDER_BASKETS if base is not None else None
        if path is not None and path.is_file():
            return parse_slider_baskets(path.read_text(encoding="utf-8-sig"))
    return pl.DataFrame(schema=_BASKET_SCHEMA)


# --------------------------------------------------------------------------------------------------------
# One save


def split_slider_demand(goods: pl.DataFrame, centres: pl.DataFrame, gold: pl.DataFrame, baskets: pl.DataFrame | None) -> pl.DataFrame:
    """`goods` (per market and good, with demanded_/taken_Temporary) with the crown sliders' part moved from Temporary
    into the SLIDER_BUCKETS columns. `centres`: market_id, center_location_id. `gold`: the save's
    `slider_demand_markets` rows (location_id, name = basket, value = gold of goods this month)."""
    columns = [f"{side}_{b}" for b in SLIDER_BUCKETS.values() for side in ("demanded", "taken")]
    goods = goods.with_columns([pl.lit(0.0).alias(c) for c in columns])
    if baskets is None or baskets.is_empty() or gold.is_empty():
        return goods
    asked = (
        gold.join(centres, left_on="location_id", right_on="center_location_id").join(baskets, on="name")
        .group_by("market_id", "good_id", "bucket").agg((pl.col("value") * pl.col("per_gold")).sum().alias("asked"))
        .filter(pl.col("asked") > 0)
    )
    if asked.is_empty():
        return goods
    wide = asked.pivot(on="bucket", index=["market_id", "good_id"], values="asked").with_columns(
        [pl.lit(0.0).alias(b) for b in SLIDER_BUCKETS.values() if b not in asked["bucket"].unique()])
    total = pl.sum_horizontal(list(SLIDER_BUCKETS.values()))
    wanted_all, taken_all = pl.col("demanded_Temporary").clip(lower_bound=0.0), pl.col("taken_Temporary").clip(lower_bound=0.0)
    out = goods.drop(columns).join(wide, on=["market_id", "good_id"], how="left").with_columns(
        pl.col(list(SLIDER_BUCKETS.values())).fill_null(0.0)).with_columns(
        # never more than the market's temporary demand for the good; received at the same rate as all of it
        pl.when(total > 0).then(pl.min_horizontal(pl.lit(1.0), wanted_all / total)).otherwise(0.0).alias("_fit"),
        pl.when(wanted_all > 0).then((taken_all / wanted_all).clip(upper_bound=1.0)).otherwise(0.0).alias("_got"))
    out = out.with_columns([(pl.col(b) * pl.col("_fit")).alias(f"demanded_{b}") for b in SLIDER_BUCKETS.values()]).with_columns(
        [(pl.col(f"demanded_{b}") * pl.col("_got")).alias(f"taken_{b}") for b in SLIDER_BUCKETS.values()])
    return out.with_columns(
        (pl.col("demanded_Temporary") - pl.sum_horizontal([f"demanded_{b}" for b in SLIDER_BUCKETS.values()])).alias("demanded_Temporary"),
        (pl.col("taken_Temporary") - pl.sum_horizontal([f"taken_{b}" for b in SLIDER_BUCKETS.values()])).alias("taken_Temporary"),
    ).drop("_fit", "_got", *SLIDER_BUCKETS.values())


def _read(dataset: Path, table: str, playthrough: str, snapshot: str, columns: list[str]) -> pl.DataFrame:
    path = dataset / "tables" / table / f"playthrough_id={playthrough}" / f"{snapshot}.parquet"
    if not path.is_file():
        return pl.DataFrame()
    have = set(pl.read_parquet_schema(path))
    frame = pl.read_parquet(path, columns=[c for c in columns if c in have])
    return frame.with_columns([pl.lit(None).alias(c) for c in columns if c not in have])


def fit_factors(actual: np.ndarray, buildings: np.ndarray, rgos: np.ndarray) -> tuple[float, float]:
    """Factors (buildings, RGOs) so that actual ~ fb x buildings + fr x rgos over the markets (least squares, both
    positive); a kind without markets of its own falls back to its single-kind ratio, else 1."""

    def ratio(mask: np.ndarray, nominal: np.ndarray) -> float | None:
        total = nominal[mask].sum()
        return float(actual[mask].sum() / total) if total > 0 else None

    only_b, only_r = (buildings > 0) & (rgos == 0), (rgos > 0) & (buildings == 0)
    fb, fr = ratio(only_b, buildings), ratio(only_r, rgos)
    both = (buildings > 0) & (rgos > 0)
    if both.any():
        a = np.stack([buildings, rgos], axis=1)
        solution, *_ = np.linalg.lstsq(a, actual, rcond=None)
        if np.all(np.isfinite(solution)) and solution[0] > 0 and solution[1] > 0:
            fb, fr = float(solution[0]), float(solution[1])
        elif fb is None and fr is not None:
            fb = max(0.0, float((actual[both] - fr * rgos[both]).sum() / buildings[both].sum()))
        elif fr is None and fb is not None:
            fr = max(0.0, float((actual[both] - fb * buildings[both]).sum() / rgos[both].sum()))
    low, high = FACTOR_LIMITS
    return (min(high, max(low, fb if fb else 1.0)), min(high, max(low, fr if fr else 1.0)))


def _weighted_median(frame: pl.DataFrame, by: list[str], value: str, weight: str) -> pl.DataFrame:
    """Per group the value that half of the group's weight lies under: the typical market of a good, not the sum of them."""
    ranked = frame.sort([*by, value]).with_columns((pl.col(weight).cum_sum().over(by) / pl.col(weight).sum().over(by)).alias("_share"))
    return ranked.group_by(by).agg(pl.col(value).filter(pl.col("_share") >= 0.5 - 1e-9).first())


def save_flows(dataset: Path, playthrough: str, snapshot: str, recipes: Recipes) -> dict[str, Any]:
    """Producers, building inputs, other demand and supply and market figures of one save, keyed by name (the
    caller turns names into indices)."""
    def read(table: str, columns: list[str]) -> pl.DataFrame:
        return _read(dataset, table, playthrough, snapshot, columns)

    sliders = list(SLIDER_BUCKETS.values())
    buckets = [b for b, _, _ in DEMAND_BUCKETS if b not in SPLIT_BUCKETS and b not in sliders]
    supplies = [b for b, _, _ in SUPPLY_BUCKETS]
    goods = read("market_goods", [
        "market_id", "good_id", "price", "default_price", "supply", "demand", "stockpile", "supplied_Production",
        "demanded_Building", "taken_Building", *[f"demanded_{b}" for b in buckets], *[f"taken_{b}" for b in buckets],
        *[f"supplied_{b}" for b in supplies]])
    goods = goods.filter(pl.col("good_id").is_in(sorted(SHOWN_GOODS)) & (pl.col("default_price") > 0)).with_columns(
        pl.exclude("market_id", "good_id").cast(pl.Float64).fill_null(0.0))
    locations = read("locations", ["location_id", "slug", "market_id", "raw_material", "rgo_employed", "macro_region",
                                   "super_region", "unemployed_peasants"])
    locations = locations.with_columns(pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit(OTHER_REGION)).alias("region"))
    region_of_location = locations.select("location_id", "region")
    centres = read("markets", ["market_id", "center_location_id"])
    markets = centres.join(
        region_of_location.rename({"location_id": "center_location_id"}), on="center_location_id", how="left").select(
        "market_id", pl.col("region").fill_null(OTHER_REGION))
    goods = split_slider_demand(goods, centres, read(SLIDER_MARKETS, ["location_id", "name", "value"]), getattr(recipes, "slider_baskets", None))
    buckets = [b for b, _, _ in DEMAND_BUCKETS if b not in SPLIT_BUCKETS]  # the sliders' columns exist from here on
    buildings = read("buildings", ["building_id", "building_type", "location_id", "market_id", "level", "employed"])
    methods = read("building_methods", ["building_id", "production_method"]).rename({"production_method": "method"})

    staffed = (
        buildings.filter(pl.col("market_id").is_not_null() & (pl.col("level") > 0))
        .join(recipes.workers, on="building_type", how="left")
        .join(region_of_location, on="location_id", how="left")
        .with_columns(
            pl.col("region").fill_null(OTHER_REGION),
            pl.when(pl.col("workers_per_level") > 0)
            .then((pl.col("employed").fill_null(0.0) / (pl.col("level") * pl.col("workers_per_level"))).clip(0.0, 1.0))
            .otherwise(1.0).alias("staffing"))
    )
    active = methods.join(staffed, on="building_id")
    recipe = (pl.col("per_level") * pl.col("level") * pl.col("staffing")).alias("recipe")
    made = active.join(recipes.outputs, on="method").with_columns(recipe)
    used = active.join(recipes.inputs, on="method").with_columns(recipe)
    # a building with several methods making (or using) the same good: its levels, workers and count are split
    # evenly over them, so method rows add up to the building
    share = 1.0 / pl.len().over("building_id", "good_id")
    made = made.with_columns((pl.col("level") * share).alias("levels"), (pl.col("employed").fill_null(0.0) * share).alias("workers"),
                             share.alias("count"))
    rgo = locations.filter(pl.col("raw_material").is_not_null() & (pl.col("rgo_employed") > 0) & pl.col("market_id").is_not_null()).select(
        "market_id", pl.col("raw_material").alias("good_id"), "region", pl.lit(RGO).alias("building_type"),
        pl.lit(None, dtype=pl.String).alias("method"), pl.col("rgo_employed").alias("recipe"), pl.lit(0.0).alias("levels"),
        pl.col("rgo_employed").alias("workers"), pl.lit(1.0).alias("count"))

    # -- base production: a good's base_production per 1,000 idle peasants of the market comes first (exact in the
    # saves, e.g. 0.003 victuals); the buildings and RGOs share the rest
    keys = ["market_id", "good_id"]
    rates = pl.DataFrame({"good_id": list(recipes.base_production), "rate": list(recipes.base_production.values())},
                         schema={"good_id": pl.String, "rate": pl.Float64})
    idle = locations.filter(pl.col("market_id").is_not_null()).group_by("market_id", "region").agg(
        pl.col("unemployed_peasants").cast(pl.Float64).fill_null(0.0).sum().alias("workers"))
    base = (
        idle.join(rates, how="cross").with_columns((pl.col("rate") * pl.col("workers")).alias("recipe"))
        .filter(pl.col("recipe") > 0)
        .join(goods.select(*keys, "supplied_Production"), on=keys, how="inner")
        .with_columns((pl.col("supplied_Production") / pl.col("recipe").sum().over(keys)).clip(upper_bound=1.0).alias("cover"))
        .with_columns((pl.col("recipe") * pl.col("cover")).alias("amount"))
    )
    base_total = base.group_by(keys).agg(pl.col("amount").sum().alias("base"))

    # -- producers: fit building / RGO factors per good, split each market's production
    nominal = (
        goods.select(*keys, "supplied_Production").join(base_total, on=keys, how="left")
        .select(*keys, (pl.col("supplied_Production") - pl.col("base").fill_null(0.0)).clip(lower_bound=0.0).alias("actual"))
        .join(made.group_by(keys).agg(pl.col("recipe").sum().alias("b")), on=keys, how="full", coalesce=True)
        .join(rgo.group_by(keys).agg(pl.col("recipe").sum().alias("r")), on=keys, how="full", coalesce=True)
        .with_columns(pl.col("actual", "b", "r").fill_null(0.0))
        .filter(pl.col("good_id").is_in(sorted(SHOWN_GOODS)))
    )
    factors = {}
    for (good,), part in nominal.partition_by("good_id", as_dict=True).items():
        factors[good] = fit_factors(part["actual"].to_numpy(), part["b"].to_numpy(), part["r"].to_numpy())
    factor_frame = pl.DataFrame({"good_id": list(factors), "fb": [f[0] for f in factors.values()], "fr": [f[1] for f in factors.values()]},
                                schema={"good_id": pl.String, "fb": pl.Float64, "fr": pl.Float64})
    scale = nominal.join(factor_frame, on="good_id", how="left").with_columns(
        (pl.col("b") * pl.col("fb") + pl.col("r") * pl.col("fr")).alias("weighted")).with_columns(
        pl.when(pl.col("weighted") > 0).then(pl.col("actual") / pl.col("weighted")).otherwise(0.0).alias("s"))
    producer_columns = ["market_id", "good_id", "region", "building_type", "method", "recipe", "levels", "workers", "count"]
    producers = (
        pl.concat([made.select(producer_columns).with_columns(pl.lit("b").alias("kind")),
                   rgo.select(producer_columns).with_columns(pl.lit("r").alias("kind"))])
        .join(scale.select(*keys, "fb", "fr", "s"), on=keys, how="inner")
        .with_columns((pl.col("recipe") * pl.when(pl.col("kind") == "b").then(pl.col("fb")).otherwise(pl.col("fr")) * pl.col("s")).alias("amount"))
    )
    # -- production efficiency: worked back from every building's profit, checked against what the market's buildings made
    by_rgo = pl.col("r") * pl.col("fr") * pl.col("s")
    sites = building_efficiency(read, recipes, scale.filter(pl.col("actual") > 0).select(
        *keys, (pl.col("actual") - by_rgo).alias("made"), (by_rgo / pl.col("actual")).alias("rgo_share")))
    sites = sites.filter(pl.col("good_id").is_in(sorted(SHOWN_GOODS)))
    efficiency = efficiency_bands(sites.filter(pl.col("good_id").is_in(sorted(COUNTED_GOODS))),
                                  goods.group_by("good_id").agg(pl.col("default_price").max()), getattr(recipes, "manufactured", ()))
    # per method row: the building's output without and with its efficiency, split over its methods by their recipe
    by_method = (
        made.join(sites.select("building_id", "good_id", "base", "efficiency"), on=["building_id", "good_id"])
        .with_columns((pl.col("base") * pl.col("per_level") / pl.col("per_level").sum().over("building_id", "good_id")).alias("plain"))
        .group_by("good_id", "building_type", "method", "region")
        .agg(pl.col("plain").sum(), (pl.col("plain") * (1.0 + pl.col("efficiency"))).sum().alias("efficient"))
    )
    # above rounding noise: production minus base production leaves ~1e-15 in markets where the idle peasants make it all
    unexplained = scale.filter((pl.col("weighted") <= 0) & (pl.col("actual") > 1e-6)).join(markets, on="market_id", how="left").select(
        "good_id", pl.col("region").fill_null(OTHER_REGION), pl.lit(OTHER).alias("building_type"), pl.lit(None, dtype=pl.String).alias("method"),
        pl.col("actual").alias("amount"), pl.lit(0.0).alias("recipe"), pl.lit(0.0).alias("levels"), pl.lit(0.0).alias("workers"), pl.lit(0.0).alias("count"))
    idle_rows = base.select("good_id", "region", pl.lit(IDLE).alias("building_type"), pl.lit(None, dtype=pl.String).alias("method"),
                            "amount", "recipe", pl.lit(0.0).alias("levels"), "workers", pl.lit(0.0).alias("count"))
    group = ["good_id", "building_type", "method", "region"]
    producers = pl.concat([
        producers.group_by(group).agg(pl.col("amount", "levels", "workers", "count", "recipe").sum()),
        unexplained.group_by(group).agg(pl.col("amount", "levels", "workers", "count", "recipe").sum()),
        idle_rows.group_by(group).agg(pl.col("amount", "levels", "workers", "count", "recipe").sum()),
    ], how="diagonal_relaxed").filter(pl.col("amount") > 0).join(by_method, on=group, how="left")

    # -- building inputs: split what the market's buildings wanted and received over the recipe inputs
    need = used.group_by(keys).agg(pl.col("recipe").sum().alias("total"))
    consumers = (
        used.join(need, on=keys).join(goods.select(*keys, "demanded_Building", "taken_Building"), on=keys, how="inner")
        # every user of the good in the market unstaffed (recipe 0): split evenly
        .with_columns(pl.when(pl.col("total") > 0).then(pl.col("recipe") / pl.col("total")).otherwise(1.0 / pl.len().over(keys)).alias("w"))
        .with_columns((pl.col("w") * pl.col("demanded_Building")).alias("wanted"), (pl.col("w") * pl.col("taken_Building")).alias("received"))
        .group_by(group).agg(pl.col("wanted", "received", "recipe").sum())
    )
    orphan = goods.join(need, on=keys, how="anti").filter(pl.col("demanded_Building") > 0).join(markets, on="market_id", how="left").group_by(
        "good_id", pl.col("region").fill_null(OTHER_REGION)).agg(pl.col("demanded_Building").sum().alias("wanted"), pl.col("taken_Building").sum().alias("received")).with_columns(
        pl.lit(OTHER).alias("building_type"), pl.lit(None, dtype=pl.String).alias("method"), pl.lit(0.0).alias("recipe"))
    consumers = pl.concat([consumers, orphan.select(consumers.columns)]).filter(pl.col("wanted") + pl.col("received") > 0)

    # -- other demand, trade and market figures per region of the market centre
    regional = goods.join(markets, on="market_id", how="left").with_columns(pl.col("region").fill_null(OTHER_REGION))
    demand = pl.concat([
        regional.group_by("good_id", "region").agg(pl.col(f"demanded_{b}").sum().alias("wanted"), pl.col(f"taken_{b}").sum().alias("received")).with_columns(pl.lit(b).alias("bucket"))
        for b in buckets]).filter(pl.col("wanted") + pl.col("received") > 0).with_columns(
        pl.when(pl.col("bucket") != "Consumption").then(pl.col("bucket"))
        .when(pl.col("good_id").is_in(sorted(MINTED_GOODS))).then(pl.lit("Minting"))
        .when(pl.col("good_id") == "slaves_goods").then(pl.lit("SlaveRgos"))
        .otherwise(pl.col("bucket")).alias("bucket"))
    supply = pl.concat([
        regional.group_by("good_id", "region").agg(pl.col(f"supplied_{b}").sum().alias("amount")).with_columns(pl.lit(b).alias("bucket"))
        for b in supplies]).filter(pl.col("amount") > 0)
    stocked = regional.filter(pl.col("demand") > 0).with_columns((pl.col("stockpile") / pl.col("demand")).alias("months"))
    market = regional.with_columns((pl.col("supply") + pl.col("demand")).alias("volume")).group_by("good_id", "region").agg(
        (pl.col("price") * pl.col("volume")).sum().alias("pv"), pl.col("volume").sum(), pl.col("supply").sum(), pl.col("demand").sum(),
        pl.col("stockpile").sum(),
        ((pl.col("demand") > 0.01) & (pl.col("supply") < 0.9 * pl.col("demand"))).sum().alias("short"),
        ((pl.col("supplied_Production") > 0.01) & (pl.col("supply") > 1.1 * pl.col("demand"))).sum().alias("surplus"),
        ((pl.col("supply") + pl.col("demand")) > 0).sum().alias("markets"),
    ).join(_weighted_median(stocked, ["good_id", "region"], "months", "demand"), on=["good_id", "region"], how="left")
    stock_months = _weighted_median(stocked, ["good_id"], "months", "demand")
    # trade between world regions: the routes that ran, by the regions of their two markets
    routes = read("trades", ["good_id", "from_market", "to_market", "cached", "happened"])
    trade = pl.DataFrame(schema={"good_id": pl.String, "region": pl.String, "imports": pl.Float64, "exports": pl.Float64})
    if routes.height:
        ran = (
            routes.filter((pl.col("happened") == "yes") & pl.col("good_id").is_in(sorted(SHOWN_GOODS)))
            .join(markets.rename({"market_id": "from_market", "region": "from_region"}), on="from_market", how="left")
            .join(markets.rename({"market_id": "to_market", "region": "to_region"}), on="to_market", how="left")
            .with_columns(pl.col("from_region", "to_region").fill_null(OTHER_REGION), pl.col("cached").cast(pl.Float64).fill_null(0.0))
            .filter(pl.col("from_region") != pl.col("to_region"))
        )
        imports = ran.group_by("good_id", pl.col("to_region").alias("region")).agg(pl.col("cached").sum().alias("imports"))
        exports = ran.group_by("good_id", pl.col("from_region").alias("region")).agg(pl.col("cached").sum().alias("exports"))
        trade = imports.join(exports, on=["good_id", "region"], how="full", coalesce=True).with_columns(
            pl.col("imports", "exports").fill_null(0.0)).filter(pl.col("imports") + pl.col("exports") > 0)
    workforce = save_workforce(buildings, methods, locations, goods, recipes)
    return {"producers": producers, "consumers": consumers, "demand": demand, "supply": supply, "market": market, "stock_months": stock_months,
            "trade": trade, "workforce": workforce, "efficiency": efficiency}


def save_workforce(buildings: pl.DataFrame, methods: pl.DataFrame, locations: pl.DataFrame, goods: pl.DataFrame,
                   recipes: Recipes) -> pl.DataFrame:
    """Every employed worker of the save by the good they make: [good_id, building_type, region, workers] (thousands).

    RGO workers (`locations.rgo_employed`) all make the location's raw material. A building's workers
    (`buildings.employed`) are split over the goods its active methods make by their value at the default price (output
    per level x default price, summed over the building's slots); the save does not say more. Dummy goods (offset,
    logistics, Province Food, ...; not labour) count as no output, so a building that makes only those (Taverns, Cookshops, logistics
    buildings) or has no producing method (government, forts, ...) is a row with good_id null: "no goods output". Idle
    peasants are not employed and never count. The workers sum to the world's employed people (RGO + building jobs)."""
    region_of_location = locations.select("location_id", "region")
    price = goods.group_by("good_id").agg(pl.col("default_price").max().alias("dp"))  # tradeable goods only
    jobs = (
        buildings.filter(pl.col("employed").fill_null(0.0) > 0)
        .join(region_of_location, on="location_id", how="left")
        .select("building_id", "building_type", pl.col("region").fill_null(OTHER_REGION), pl.col("employed").cast(pl.Float64))
    )
    value = (
        methods.join(recipes.outputs, on="method").join(price, on="good_id", how="inner")
        .group_by("building_id", "good_id").agg((pl.col("per_level") * pl.col("dp")).sum().alias("v"))
        .filter(pl.col("v") > 0)
    )
    made = jobs.join(value, on="building_id", how="left").with_columns(
        pl.when(pl.col("v").is_null()).then(pl.col("employed"))
        .otherwise(pl.col("employed") * pl.col("v") / pl.col("v").sum().over("building_id")).alias("workers"))
    rgo = locations.filter(pl.col("raw_material").is_not_null() & (pl.col("rgo_employed").fill_null(0.0) > 0)).select(
        pl.col("raw_material").alias("good_id"), pl.lit(RGO).alias("building_type"), "region", pl.col("rgo_employed").cast(pl.Float64).alias("workers"))
    return pl.concat([made.select("good_id", "building_type", "region", "workers"), rgo]).group_by(
        "good_id", "building_type", "region").agg(pl.col("workers").sum()).filter(pl.col("workers") > 0)


# --------------------------------------------------------------------------------------------------------
# Page data


def page_market_goods(run: RunData) -> pl.DataFrame:
    """RunData.market_goods plus the labour good's rows: the goods the page lists."""
    if run.labour.is_empty():
        return run.market_goods
    if run.market_goods.is_empty():
        return run.labour
    return pl.concat([run.market_goods, run.labour], how="diagonal_relaxed")


def _sig(value: float | None, digits: int = 4) -> float | int | None:
    if value is None or not math.isfinite(value):
        return None
    if value == 0:
        return 0
    rounded = float(f"{value:.{digits}g}")
    return int(rounded) if rounded.is_integer() else rounded


class Index:
    """Name -> index lists shared by every save file."""

    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {"good": [], "building": [], "method": [], "region": []}
        self.maps: dict[str, dict[str, int]] = {k: {} for k in self.lists}

    def of(self, kind: str, key: str | None) -> int:
        if key is None:
            return -1
        found = self.maps[kind].get(key)
        if found is None:
            found = self.maps[kind][key] = len(self.lists[kind])
            self.lists[kind].append(key)
        return found


def encode_save(flows: dict[str, Any], index: Index) -> dict[str, list[list[Any]]]:
    of = index.of
    buckets = {b: i for i, (b, _, _) in enumerate(DEMAND_BUCKETS)}
    supplies = {b: i for i, (b, _, _) in enumerate(SUPPLY_BUCKETS)}
    p = [[of("good", r["good_id"]), of("building", r["building_type"]), of("method", r["method"]), of("region", r["region"]),
          _sig(r["amount"]), _sig(r["levels"], 3), _sig(r["count"], 3), _sig(r["workers"], 3), _sig(r["recipe"]),
          *([_sig(r["plain"]), _sig(r["efficient"])] if r["plain"] else [])]
         for r in flows["producers"].sort("amount", descending=True).iter_rows(named=True)]
    c = [[of("good", r["good_id"]), of("building", r["building_type"]), of("method", r["method"]), of("region", r["region"]),
          _sig(r["wanted"]), _sig(r["received"]), _sig(r["recipe"])]
         for r in flows["consumers"].sort("received", descending=True).iter_rows(named=True)]
    d = [[of("good", r["good_id"]), buckets[r["bucket"]], of("region", r["region"]), _sig(r["wanted"]), _sig(r["received"])]
         for r in flows["demand"].iter_rows(named=True)]
    s = [[of("good", r["good_id"]), supplies[r["bucket"]], of("region", r["region"]), _sig(r["amount"])]
         for r in flows["supply"].iter_rows(named=True)]
    m = [[of("good", r["good_id"]), of("region", r["region"]), _sig(r["pv"]), _sig(r["volume"]), _sig(r["supply"]), _sig(r["demand"]),
          _sig(r["stockpile"]), r["short"], r["surplus"], r["markets"], _sig(r["months"], 3)]
         for r in flows["market"].iter_rows(named=True)]
    w = [[of("good", r["good_id"]), _sig(r["months"], 3)] for r in flows["stock_months"].iter_rows(named=True)]
    x = [[of("good", r["good_id"]), of("region", r["region"]), _sig(r["imports"]), _sig(r["exports"])]
         for r in flows["trade"].iter_rows(named=True)]
    # workforce: [good (-1 = no goods output), building, region, workers (thousands)]
    f = [[of("good", r["good_id"]), of("building", r["building_type"]), of("region", r["region"]), _sig(r["workers"])]
         for r in flows["workforce"].sort("workers", descending=True).iter_rows(named=True)]
    return {"p": p, "c": c, "d": d, "s": s, "m": m, "w": w, "x": x, "f": f}


def _summary_rows(flows: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per good: world production, use (received), price x volume / volume, production by building type and use by
    building type or demand bucket."""
    out: dict[str, dict[str, Any]] = {}
    for good, building, amount in flows["producers"].group_by("good_id", "building_type").agg(pl.col("amount").sum()).iter_rows():
        out.setdefault(good, {"made": {}, "used": {}})["made"][building] = amount
    for good, building, amount in flows["consumers"].group_by("good_id", "building_type").agg(pl.col("received").sum()).iter_rows():
        out.setdefault(good, {"made": {}, "used": {}})["used"][building] = amount
    for good, bucket, amount in flows["demand"].filter(~pl.col("bucket").is_in(["Trade", "BurgherTrades"])).group_by("good_id", "bucket").agg(
            pl.col("received").sum()).iter_rows():
        out.setdefault(good, {"made": {}, "used": {}})["used"][f"@{bucket}"] = amount
    for good, pv, volume in flows["market"].group_by("good_id").agg(pl.col("pv").sum(), pl.col("volume").sum()).iter_rows():
        out.setdefault(good, {"made": {}, "used": {}})["price"] = pv / volume if volume else None
    return out


BAND_SHARES = (0.1, 0.25, 0.5, 0.75, 0.9)
BAND_MONTHS_MAX = 24.0  # months stored in the charts over the run: a glut reads as this, so the normal range stays readable


def market_bands(market_goods: pl.DataFrame, snapshots: list[str]) -> dict[str, dict[str, list[Any]]]:
    """Per good: {"price": [...], "months": [...], "fill": [...]} with one entry per save, [10, 25, 50, 75, 90 %] of the
    markets that trade the good or None. Price ÷ the good's default price and fill = the market's stock of the good ÷ its
    stockpile cap (RunData.market_goods.stock_cap), each market weighted by its supply + demand of the good; months =
    the market's stock ÷ its demand, up to BAND_MONTHS_MAX, each market weighted by its demand."""
    if market_goods.is_empty() or "stock_cap" not in market_goods.columns:
        return {}
    by = ["snapshot_id", "good_id"]
    frame = market_goods.select(
        *by, (pl.col("supply") + pl.col("demand")).alias("w"), pl.col("demand").alias("d"), (pl.col("price") / pl.col("default_price")).alias("price"),
        pl.when(pl.col("demand") > 0).then((pl.col("stockpile") / pl.col("demand")).clip(upper_bound=BAND_MONTHS_MAX)).alias("months"),
        pl.when(pl.col("stock_cap") > 0).then((pl.col("stockpile") / pl.col("stock_cap")).clip(0.0, 1.0)).alias("fill"))
    at = {s: i for i, s in enumerate(snapshots)}
    out: dict[str, dict[str, list[Any]]] = {}
    for value, weight in (("price", "w"), ("months", "d"), ("fill", "w")):
        ranked = frame.filter((pl.col(weight) > 0) & pl.col(value).is_finite()).sort([*by, value]).with_columns(
            (pl.col(weight).cum_sum().over(by) / pl.col(weight).sum().over(by)).alias("share"))
        bands = ranked.group_by(by).agg(
            *[pl.col(value).filter(pl.col("share") >= q - 1e-9).first().alias(f"q{i}") for i, q in enumerate(BAND_SHARES)])
        for snapshot, good, *values in bands.iter_rows():
            if snapshot in at:
                entry = out.setdefault(good, {k: [None] * len(snapshots) for k in ("price", "months", "fill")})
                entry[value][at[snapshot]] = [_sig(round(v, 3), 3) if value == "fill" else _sig(v, 3) for v in values]
    return out


def efficiency_series(tables: list[pl.DataFrame]) -> dict[str, dict[str, list[Any]]]:
    """Per good (and ALL, RAW, MANUFACTURED) the spread of production efficiency over the run, one entry per save or None:
    `bands` [10, 25, 50, 75, 90 % of the output below], `top` (99 %) and `mean`; 0.5 = +50 %."""
    out: dict[str, dict[str, list[Any]]] = {}
    for n, table in enumerate(tables):
        for r in table.iter_rows(named=True):
            entry = out.setdefault(r["good_id"], {k: [None] * len(tables) for k in ("bands", "top", "mean")})
            entry["bands"][n] = [round(r[f"q{i}"], 3) for i in range(len(BAND_SHARES))]
            entry["top"][n], entry["mean"][n] = round(r["top"], 3), round(r["mean"], 3)
    return out


# --------------------------------------------------------------------------------------------------------
# Per-save flows in parallel: each save is independent, and one save's queries are many small polars calls that use
# few cores, so worker processes fill the per-save caches and the page builders below only read them.

PARALLEL_WORKERS = 8
WORKER_POLARS_THREADS = 4
_worker_state: dict[str, Any] = {}


def _init_worker(recipes: Recipes, food: Any) -> None:
    _worker_state["recipes"], _worker_state["food"] = recipes, food


def _write_flows(folder: Path, flows: dict[str, pl.DataFrame], tables: tuple[str, ...]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for k in tables:
        flows[k].write_parquet(folder / f"{k}.parquet")
    (folder / "done").write_text("", encoding="utf-8")


def _fill_save(job: tuple[Path, str, str, Path | None, Path | None]) -> str:
    from prosper_or_perish_constructor import run_report_food as rf

    dataset, playthrough, snapshot, goods_dir, food_dir = job
    if goods_dir is not None:
        _write_flows(goods_dir, save_flows(dataset, playthrough, snapshot, _worker_state["recipes"]), FLOW_TABLES)
    if food_dir is not None:
        flows = rf.save_food(dataset, playthrough, snapshot, _worker_state["food"])
        if flows is not None:
            _write_flows(food_dir, flows, rf.FLOW_TABLES)
    return snapshot


def fill_caches(playthrough: str, snapshots: list[str], dataset: Path, recipes: Recipes, food: Any, *, goods_cache: Path,
                food_cache: Path | None, workers: int = PARALLEL_WORKERS, log: Callable[[str], None] = print) -> None:
    """Compute the goods (and food) flows of every save that has no cache yet, in worker processes. A save a worker
    could not do stays uncached and the page builders compute it themselves."""
    import os
    import time
    from concurrent.futures import ProcessPoolExecutor, as_completed
    from multiprocessing import get_context

    from prosper_or_perish_constructor import run_report_food as rf

    jobs = []
    for snapshot in snapshots:
        goods_dir = goods_cache / f"{snapshot}.{recipes.digest}.{CACHE_VERSION}"
        food_dir = food_cache / f"{snapshot}.{food.digest}.{rf.CACHE_VERSION}" if food_cache is not None and food is not None else None
        goods_dir = None if (goods_dir / "done").is_file() else goods_dir
        food_dir = None if food_dir is None or (food_dir / "done").is_file() else food_dir
        if goods_dir is not None or food_dir is not None:
            jobs.append((dataset, playthrough, snapshot, goods_dir, food_dir))
    workers = min(workers, len(jobs), max(1, (os.cpu_count() or 1) // WORKER_POLARS_THREADS))
    if workers <= 1:
        return
    started = time.perf_counter()
    previous = os.environ.get("POLARS_MAX_THREADS")
    os.environ["POLARS_MAX_THREADS"] = str(WORKER_POLARS_THREADS)  # read by polars when a spawned worker imports it
    failed = 0
    try:
        with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_init_worker, initargs=(recipes, food)) as pool:
            for future in as_completed([pool.submit(_fill_save, job) for job in jobs]):
                try:
                    future.result()
                except Exception as error:  # noqa: BLE001 - the page builders redo the save serially
                    failed += 1
                    log(f"goods/food flows: a worker failed ({type(error).__name__}: {error}); computed serially instead")
    finally:
        if previous is None:
            os.environ.pop("POLARS_MAX_THREADS", None)
        else:
            os.environ["POLARS_MAX_THREADS"] = previous
    log(f"goods/food flows: {len(jobs) - failed} saves in {workers} workers, {time.perf_counter() - started:.1f}s")


def build_goods_data(run: RunData, dataset: Path, out: Path, recipes: Recipes, *, cache: Path | None = None,
                     log: Callable[[str], None] = print) -> dict[str, Any]:
    """Write goods/<n>.js per save and goods/summary.js; returns the index payload (written by the caller)."""
    folder = out / "goods"
    folder.mkdir(parents=True, exist_ok=True)
    index = Index()
    # regions first, in the report's palette order, so their indices are stable
    palette = region_palette(run)
    for key, _, _ in palette:
        index.of("region", key)
    index.of("region", OTHER_REGION)
    saves, summaries, spreads = [], [], []
    snapshots = run.snapshots.select("snapshot_id", "year", "date").to_dicts()
    for n, snap in enumerate(snapshots):
        snapshot = snap["snapshot_id"]
        # the flows of a save never change while the recipes stay the same: cached per save as parquet
        cached = cache / f"{snapshot}.{recipes.digest}.{CACHE_VERSION}" if cache else None
        flows = None
        if cached and (cached / "done").is_file():
            try:
                flows = {k: pl.read_parquet(cached / f"{k}.parquet") for k in FLOW_TABLES}
            except (OSError, pl.exceptions.PolarsError):
                flows = None
        if flows is None:
            flows = save_flows(dataset, run.playthrough_id, snapshot, recipes)
            if cached:
                _write_flows(cached, flows, FLOW_TABLES)
        name = f"goods/{n:03d}.js"
        write_data(out, name, encode_save(flows, index))
        summaries.append(_summary_rows(flows))
        spreads.append(flows["efficiency"])
        saves.append({"id": snapshot, "label": str(snap.get("year") or snap.get("date") or snapshot), "date": snap.get("date"), "file": name})
    log(f"goods page: {len(saves)} saves")

    # over the run: production by building type and use by building type / bucket (top 8 + other) per good
    summary: dict[str, Any] = {}
    efficiency = efficiency_series(spreads)
    bands = market_bands(page_market_goods(run), [s["snapshot_id"] for s in snapshots])
    from prosper_or_perish_constructor.run_report_trade import good_series

    traded = good_series(run)  # merchants against burghers, per save (the page's trade card)
    goods = sorted({g for s in summaries for g in s})
    for good in goods:
        rows = [s.get(good, {"made": {}, "used": {}}) for s in summaries]
        entry: dict[str, Any] = {
            "made": [_sig(sum(r["made"].values())) for r in rows],
            "used": [_sig(sum(r["used"].values())) for r in rows],
            "price": [_sig(r.get("price")) for r in rows],
        }
        if good in bands:
            entry["bands"] = bands[good]
        if good in efficiency:
            entry["eff"] = efficiency[good]
        if good in traded:
            entry["trade"] = traded[good]
        for side in ("made", "used"):
            peak: dict[str, float] = {}
            for r in rows:
                for k, v in r[side].items():
                    peak[k] = max(peak.get(k, 0.0), v)
            top = [k for k, _ in sorted(peak.items(), key=lambda kv: -kv[1])[:8]]
            # the crown sliders are small next to pops and buildings: always lines of their own, never "Other"
            top += [k for k in (f"@{b}" for b in SLIDER_BUCKETS.values()) if peak.get(k, 0.0) > 0 and k not in top]
            series = {k: [_sig(r[side].get(k, 0.0)) for r in rows] for k in top}
            rest = [_sig(sum(v for k, v in r[side].items() if k not in top)) for r in rows]
            if any(rest):
                series["_rest"] = rest
            entry[f"{side}_by"] = series
        summary[good] = entry
        for side in ("made_by", "used_by"):
            for key in entry[side]:
                if not key.startswith("@") and key != "_rest":
                    index.of("building", key)
    summary.update({key: {"eff": efficiency[key]} for key in (ALL, RAW, MANUFACTURED) if key in efficiency})
    write_data(out, "goods/summary.js", summary)
    return {"saves": saves, "index": index, "palette": palette}


def page_groups(repo: Path) -> dict[str, str]:
    """good -> goods page group (PAGE_GROUPS) from config/goods_categories.csv."""
    path = repo / "config" / "goods_categories.csv"
    if not path.is_file():
        return {}
    out = {}
    for good, subcategory, staple in pl.read_csv(path, infer_schema=False).select("good", "subcategory", "staple_group").iter_rows():
        out[good] = "staple" if staple else PAGE_GROUP_BY_SUBCATEGORY.get(subcategory or "", "other")
    return out


def index_payload(run: RunData, built: dict[str, Any], recipes: Recipes, dataset: Path, repo: Path | None = None) -> dict[str, Any]:
    from prosper_or_perish_constructor.run_report_urban import LOC_NAME_CALL

    index: Index = built["index"]
    labels = run.labels

    def clean(text: str | None, key: str) -> str:
        text = text or labels._text(key) or titleize(key)
        return LOC_NAME_CALL.sub(lambda m: labels._text(m.group(1)) or titleize(m.group(1)), text)

    last = run.snapshots["snapshot_id"][-1]
    root = dataset / "tables"

    def catalog(table: str, key: str, name: str) -> dict[str, str]:
        path = root / table / f"playthrough_id={run.playthrough_id}" / f"{last}.parquet"
        if not path.is_file():
            return {}
        return {k: v for k, v in pl.read_parquet(path, columns=[key, name]).iter_rows() if k}

    building_names = catalog("building_catalog", "building_type", "building_name")
    method_names = catalog("production_method_catalog", "production_method", "production_method_name")
    # goods: every good any save has, in the report's order (group, then the most produced at the last save)
    groups = page_groups(repo) if repo else {}
    listed = page_market_goods(run)
    prices = {g: p for g, p in listed.select("good_id", "default_price").unique("good_id").iter_rows()} if not listed.is_empty() else {}
    order = {k: i for i, (k, _, _) in enumerate(PAGE_GROUPS)}
    made_last = listed.filter(pl.col("snapshot_id") == last).group_by("good_id").agg(
        (pl.col("production") * pl.col("default_price")).sum().alias("v")) if not listed.is_empty() else pl.DataFrame()
    value = dict(made_last.iter_rows()) if made_last.height else {}
    goods = []
    for good in index.lists["good"]:
        # labour stays in the list (its makers, buyers and price matter) but out of the output shares: idle peasants
        # make so much of it that it read as nine tenths of the economy (Jan, 2026-11-28)
        goods.append({"id": good, "name": labels.good(good), "group": groups.get(good, "other"),
                      "price": prices.get(good), "icon": run.good_icons.get(good), "noshare": good == LABOUR_GOOD})
    good_order = sorted(range(len(goods)), key=lambda i: (order.get(goods[i]["group"], 99), -(value.get(goods[i]["id"]) or 0.0), goods[i]["name"]))
    buildings = []
    for key in index.lists["building"]:
        if key == RGO:
            buildings.append({"id": key, "name": "RGO", "cat": "rgo"})
        elif key == OTHER:
            buildings.append({"id": key, "name": "Other sources (no recipe)", "cat": "other"})
        elif key == IDLE:
            buildings.append({"id": key, "name": "Idle peasants (base production)", "cat": "base"})
        else:
            buildings.append({"id": key, "name": clean(building_names.get(key), key),
                              "cat": (recipes.categories.get(key) or "").replace("_category", "")})
    methods = []
    for key in index.lists["method"]:
        recipe = recipes.recipe(key)
        methods.append({"id": key, "name": clean(method_names.get(key), key), "b": recipes.method_building.get(key), **recipe})
    regions = [{"id": k, "name": label, "color": colour} for k, label, colour in built["palette"]]
    known = {r["id"] for r in regions}
    for key in index.lists["region"]:
        if key not in known:
            regions.append({"id": key, "name": "Seas and other" if key == OTHER_REGION else titleize(key), "color": OTHER_GREY})
    return {
        "run": run.name, "years": list(run.years), "saves": built["saves"], "regions": regions, "goods": goods,
        "priceScale": {"cheap": run.price_scale.cheap, "normal": run.price_scale.normal, "dear": run.price_scale.dear, "note": run.price_scale.note,
                       "normalMonths": run.price_scale.normal_months, "cheapMonths": run.price_scale.cheap_months},
        "goodOrder": good_order, "groups": [{"key": k, "label": label, "color": colour} for k, label, colour in PAGE_GROUPS],
        "buildings": buildings, "methods": methods,
        "demand": [{"id": b, "name": label, "color": colour} for b, label, colour in DEMAND_BUCKETS],
        "supply": [{"id": b, "name": label, "color": colour} for b, label, colour in SUPPLY_BUCKETS],
    }


def _food_cache(cache: Path | None) -> Path | None:
    return cache.parent / f"{cache.name}.food" if cache else None


def prepare_goods_flows(playthrough: str, snapshots: list[str], *, repo: Path, project: Path, dataset: Path,
                        cache: Path | None = None, log: Callable[[str], None] = print) -> tuple[Recipes, Any]:
    """The goods and food recipes, with every save's flows computed into the caches (worker processes). Needs only
    the dataset, so the report runs it before it loads the run: the workers' memory never adds to the run's."""
    from prosper_or_perish_constructor.run_report_food import FoodRecipes

    recipes = Recipes(repo, project)
    food = FoodRecipes(recipes, repo, project)
    if cache is not None and (dataset / "tables" / "market_goods" / f"playthrough_id={playthrough}").is_dir():
        fill_caches(playthrough, snapshots, dataset, recipes, food, goods_cache=cache, food_cache=_food_cache(cache), log=log)
    return recipes, food


def write_goods_page(run: RunData, out: Path, *, repo: Path, project: Path, dataset: Path, cache: Path | None = None,
                     canvas: Any = None, fps: int = 6, prepared: tuple[Recipes, Any] | None = None,
                     log: Callable[[str], None] = print) -> Path | None:
    """The goods page and, when the dataset has province food, the food page (run_report_food), which shares the
    goods page's index of buildings, methods and regions. `prepared` is prepare_goods_flows' result, if it ran."""
    if run.market_goods.is_empty():
        return None
    from prosper_or_perish_constructor.run_report_food import write_food

    recipes, food = prepared or prepare_goods_flows(run.playthrough_id, run.snapshots["snapshot_id"].to_list(), repo=repo,
                                                    project=project, dataset=dataset, cache=cache, log=log)
    food_cache = _food_cache(cache)
    built = build_goods_data(run, dataset, out, recipes, cache=cache, log=log)
    write_food(run, out, repo=repo, project=project, dataset=dataset, recipes=recipes, index=built["index"], canvas=canvas,
               fps=fps, cache=food_cache, food=food, log=log)
    payload = index_payload(run, built, recipes, dataset, repo)
    write_data(out, "goods/index.js", payload)
    from prosper_or_perish_constructor.run_report_goods_page import goods_page_html

    path = out / "goods.html"
    path.write_text(goods_page_html(run.name, run.years), encoding="utf-8")
    return path
