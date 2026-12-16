"""Is the pool growing faster than the mouths? Four charts on the food page (section `food_transition`).

The transition out of subsistence needs food that travels and stores that are neither wasted nor empty, so the panel
reads four series over the run:

- victuals per million people, supply and demand (the only food that moves between provinces);
- unmet victuals demand, (demand - supply) / demand;
- the two store tails: the share of people in provinces at 18 stored months or more (food that buys no growth, the
  growth law is flat up there) and under 6 (where a bad harvest bites);
- out of subsistence: the share of people who are neither idle peasants nor tribesmen.

Victuals come from `run.market_goods` (the good is on the report's counted list), the people from
`run.locations.total_population` (thousands), the stored months per province from the dataset table `province_food`
(`food_current / base_food_consumption`, as the food page's `save_food` reads it), scanned in one pass over the
partition.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import polars as pl

from prosper_or_perish_constructor.run_report_charts import (
    WORLD,
    _aligned,
    _by_key,
    _series,
    chart,
    land_region_expr,
    line_option,
    region_palette,
    view,
)

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

SECTION = "food_transition"
VICTUALS = "victuals"
FULL_MONTHS = 18.0  # stored months above which the growth law is flat: food that buys no growth
SHORT_MONTHS = 6.0  # stored months under which a bad harvest bites


def _people(run: RunData) -> pl.DataFrame:
    """snapshot_id, people (thousands) over the land regions."""
    return (run.locations.filter(land_region_expr())
            .group_by("snapshot_id").agg(pl.col("total_population").sum().alias("people")))


def victuals_series(run: RunData, x: pl.DataFrame) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """(supply per million people, demand per million people, unmet share in %) aligned with the saves of x."""
    rows = run.market_goods.filter(pl.col("good_id") == VICTUALS)
    if rows.is_empty():
        return [], [], []
    world = (rows.group_by("snapshot_id").agg(pl.col("supply").sum(), pl.col("demand").sum())
             .join(_people(run), on="snapshot_id", how="inner")
             .with_columns((pl.col("supply") / (pl.col("people") / 1000)).alias("supply_per_m"),
                           (pl.col("demand") / (pl.col("people") / 1000)).alias("demand_per_m"),
                           pl.when(pl.col("demand") > 0)
                           .then((pl.col("demand") - pl.col("supply")) / pl.col("demand") * 100)
                           .alias("unmet")))
    return (_aligned(world, "supply_per_m", x), _aligned(world, "demand_per_m", x), _aligned(world, "unmet", x))


def store_tails(run: RunData, dataset: Path, x: pl.DataFrame) -> pl.DataFrame | None:
    """snapshot_id, region, people, full (18+ stored months), short (under 6) - one pass over the partition."""
    from prosper_or_perish_constructor.run_report import _scan_optional

    food = _scan_optional(dataset, "province_food", run.playthrough_id)
    places = _scan_optional(dataset, "locations", run.playthrough_id)
    if food is None or places is None:
        return None
    wanted = x["snapshot_id"].to_list()
    months = (food.filter(pl.col("snapshot_id").is_in(wanted) & (pl.col("base_food_consumption") > 0))
              .select("snapshot_id", "province_id",
                      (pl.col("food_current") / pl.col("base_food_consumption")).alias("months")))
    people = (places.filter(pl.col("snapshot_id").is_in(wanted) & pl.col("province").is_not_null() & land_region_expr())
              .select("snapshot_id", pl.col("province").alias("province_id"), pl.col("macro_region").alias("region"),
                      pl.col("total_population").fill_null(0.0).alias("people")))
    out = (people.join(months, on=["snapshot_id", "province_id"], how="inner")
           .group_by("snapshot_id", "region")
           .agg(pl.col("people").sum(),
                pl.col("people").filter(pl.col("months") >= FULL_MONTHS).sum().alias("full"),
                pl.col("people").filter(pl.col("months") < SHORT_MONTHS).sum().alias("short"))
           .collect())
    return None if out.is_empty() else out


def _share_lines(run: RunData, frame: pl.DataFrame, value: str, total: str, x: pl.DataFrame) -> list[dict[str, Any]]:
    """World line plus one line per world region: value ÷ total in %."""
    scaled = frame.with_columns(pl.when(pl.col(total) > 0).then(pl.col(value) / pl.col(total) * 100).alias("_share"))
    world = (frame.group_by("snapshot_id").agg(pl.col(value).sum(), pl.col(total).sum())
             .with_columns(pl.when(pl.col(total) > 0).then(pl.col(value) / pl.col(total) * 100).alias("_share")))
    by_region = _by_key(scaled, "region", "_share", x)
    return [_series("World", _aligned(world, "_share", x), WORLD, width=3)] + [
        _series(label, by_region[key], colour, width=1.4) for key, label, colour in region_palette(run) if key in by_region]


def subsistence_frame(run: RunData) -> pl.DataFrame:
    """snapshot_id, region, people, working (people who are neither idle peasants nor tribesmen; idle slaves too where
    the locations table carries them)."""
    idle = pl.col("unemployed_peasants").fill_null(0.0) + pl.col("population_tribesmen").fill_null(0.0)
    if "unemployed_slaves" in run.locations.columns:
        idle = idle + pl.col("unemployed_slaves").fill_null(0.0)
    return (run.locations.filter(land_region_expr())
            .group_by("snapshot_id", pl.col("macro_region").alias("region"))
            .agg(pl.col("total_population").sum().alias("people"),
                 (pl.col("total_population") - idle).sum().alias("working")))


def transition_charts(run: RunData, x: pl.DataFrame, dataset: Path | None = None) -> list[dict[str, Any]]:
    """The four charts of the food page's transition panel."""
    if run.locations.is_empty() or x.is_empty():
        return []
    xs = x["x"].to_list()
    out: list[dict[str, Any]] = []

    supply, demand, unmet = victuals_series(run, x)
    if supply:
        out.append(chart(
            "victuals_per_person", SECTION, "Victuals per million people",
            "Victuals supplied and demanded in all markets together, per million people alive. Victuals are the only "
            "food that travels between provinces, so this is the pool the towns live off. Rising faster than the "
            "people is better; a flat line means the pool grows only with the mouths.",
            [view("Per million people", "ratio", line_option(
                xs, [_series("Supply", supply, WORLD, width=3), _series("Demand", demand, "#eb6834", width=2)],
                unit="ratio"))], height=400))
        out.append(chart(
            "victuals_unmet", SECTION, "Unmet victuals demand",
            "What the markets wanted and did not get, as a share of the demand. Falling is better: it means the "
            "packing (Purveyor's Stores, Victualling Yards, Granges) keeps up with the Taverns that buy.",
            [view("Unmet", "pct", line_option(xs, [_series("World", unmet, WORLD, width=3)], unit="pct"))],
            height=360))

    tails = store_tails(run, dataset, x) if dataset is not None else None
    if tails is not None:
        full = _share_lines(run, tails, "full", "people", x)
        short = _share_lines(run, tails, "short", "people", x)
        out.append(chart(
            "store_tails", SECTION, "The two store tails",
            f"People living in a province whose store holds {FULL_MONTHS:.0f} months of its own eating or more (food "
            f"that buys no growth: the growth law is flat up there) and people under {SHORT_MONTHS:.0f} months (where "
            "a bad harvest bites). Both tails smaller is better: the food should sit where it still buys growth.",
            [view(f"{FULL_MONTHS:.0f}+ months", "pct", line_option(xs, full, unit="pct")),
             view(f"Under {SHORT_MONTHS:.0f} months", "pct", line_option(xs, short, unit="pct"))]))

    people = subsistence_frame(run)
    if not people.is_empty():
        out.append(chart(
            "out_of_subsistence", SECTION, "Out of subsistence",
            "The share of people who are neither idle peasants nor tribesmen: everyone who works in a building, an RGO "
            "or a farm, plus the classes above them. This is the transition itself - the mod's aim is that it rises "
            "step by step over the game, so rising is better and a fall back is the thing to watch.",
            [view("At work or above", "pct",
                  line_option(xs, _share_lines(run, people, "working", "people", x), unit="pct"))]))
    return out
