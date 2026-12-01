"""Disease deaths of a run: the save's outbreak records (engine table disease_deaths) per window between saves.

The save keeps every outbreak since game start and each country's deaths per outbreak (k people), also after the
outbreak died out and after the country died, so its totals only grow: the deaths between two saves are the
difference. Deaths are per country, not per location: a country's deaths of a window go to the world regions by the
share of its people living there at the window's end (at its start when the country has no land left; else
"unattributed"). The monthly population-change records of the save never book disease deaths.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import polars as pl

GAME_START = 1337.25  # 1337.4.1, the start of the first window
UNATTRIBUTED = "unattributed"
# the game's diseases, largest killers first (colours from the report's palette families)
DISEASES: tuple[tuple[str, str, str], ...] = (
    ("bubonic_plague", "Plague", "#8f1f1f"),
    ("smallpox", "Smallpox", "#e8692e"),
    ("typhus", "Typhus", "#256abf"),
    ("great_pestilence", "Great Pestilence (Americas)", "#6a3d9a"),
    ("measles", "Measles", "#1baf7a"),
    ("egyptian_plague", "Egyptian plague", "#c9a227"),
    ("influenza", "Influenza", "#6da7ec"),
    ("malaria", "Malaria", "#7a7a76"),
)
OTHER_COLOUR = "#a0a6b0"


def disease_label(key: str) -> str:
    return next((label for k, label, _ in DISEASES if k == key), key.replace("_", " ").capitalize())


def disease_colour(key: str) -> str:
    return next((colour for k, _, colour in DISEASES if k == key), OTHER_COLOUR)


def window_deaths(deaths: pl.DataFrame, order: list[str], locations: pl.DataFrame) -> pl.DataFrame:
    """deaths: snapshot_id, disease, country_id, deaths (cumulative, k people); order: the snapshots in date order;
    locations: snapshot_id, owner_country_id, macro_region, super_region, total_population.
    Returns snapshot_id, disease, macro_region, super_region, deaths (k people since the previous save in `order`
    that has the table; the first such save: since game start)."""
    empty = pl.DataFrame(schema={"snapshot_id": pl.String, "disease": pl.String, "macro_region": pl.String,
                                 "super_region": pl.String, "deaths": pl.Float64})
    have = set(deaths["snapshot_id"].unique().to_list()) if not deaths.is_empty() else set()
    seq = [s for s in order if s in have]
    if not seq:
        return empty
    index = pl.DataFrame({"snapshot_id": seq, "i": list(range(len(seq)))}, schema={"snapshot_id": pl.String, "i": pl.Int64})
    cum = (deaths.group_by("snapshot_id", "disease", "country_id").agg(pl.col("deaths").sum())
           .join(index, on="snapshot_id").sort("i"))
    new = cum.with_columns(
        (pl.col("deaths") - pl.col("deaths").shift(1).over("disease", "country_id").fill_null(0.0)).clip(lower_bound=0.0).alias("new")
    ).filter(pl.col("new") > 0)
    shares = (
        locations.filter(pl.col("owner_country_id").is_not_null() & pl.col("macro_region").is_not_null())
        .group_by("snapshot_id", "owner_country_id", "macro_region", "super_region")
        .agg(pl.col("total_population").sum().alias("p"))
        .with_columns((pl.col("p") / pl.col("p").sum().over("snapshot_id", "owner_country_id")).alias("share"))
        .filter(pl.col("share") > 0)
        .join(index, on="snapshot_id")
        .select("i", pl.col("owner_country_id").cast(pl.Int64).alias("country_id"), "macro_region", "super_region", "share")
    )
    new = new.with_columns(pl.col("country_id").cast(pl.Int64))
    landed = shares.select("i", "country_id").unique()
    # the window's end; a country without land then (died in the window) by its land at the window's start
    at_end = new.join(landed, on=["i", "country_id"], how="semi").with_columns(pl.col("i").alias("j"))
    rest = new.join(landed, on=["i", "country_id"], how="anti").with_columns((pl.col("i") - 1).alias("j"))
    at_start = rest.join(landed.rename({"i": "j"}), on=["j", "country_id"], how="semi")
    lost = rest.join(landed.rename({"i": "j"}), on=["j", "country_id"], how="anti")
    spread = (
        pl.concat([at_end, at_start])
        .join(shares.rename({"i": "j"}), on=["j", "country_id"])
        .with_columns((pl.col("new") * pl.col("share")).alias("deaths"))
        .select("snapshot_id", "disease", "macro_region", "super_region", "deaths")
    )
    lost = lost.select("snapshot_id", "disease", pl.lit(UNATTRIBUTED).alias("macro_region"),
                       pl.lit(UNATTRIBUTED).alias("super_region"), pl.col("new").alias("deaths"))
    return (pl.concat([spread, lost]).group_by("snapshot_id", "disease", "macro_region", "super_region")
            .agg(pl.col("deaths").sum()).cast(empty.schema))  # type: ignore[arg-type]


def load_disease(dataset: Path, playthrough: str, order: list[str], locations: pl.DataFrame) -> pl.DataFrame:
    """window_deaths of a run from its dataset (empty when no snapshot has the table)."""
    from prosper_or_perish_constructor.run_report import _scan_optional

    scan = _scan_optional(dataset, "disease_deaths", playthrough)
    if scan is None:
        return window_deaths(pl.DataFrame(), order, locations)
    deaths = (scan.filter(pl.col("snapshot_id").is_in(order))
              .select("snapshot_id", "disease", pl.col("country_id").cast(pl.Int64), pl.col("deaths").cast(pl.Float64))
              .filter(pl.col("country_id").is_not_null() & pl.col("deaths").is_not_null())
              .collect())
    columns = ["snapshot_id", "owner_country_id", "macro_region", "super_region", "total_population"]
    return window_deaths(deaths, order, locations.select(columns))


# --------------------------------------------------------------------------------------------------------
# charts


def _windows(x: pl.DataFrame, saves: set[str]) -> tuple[list[float], list[float | None]]:
    """The x of every save and the years of the window ending there (None where the save has no deaths table)."""
    xs = x["x"].to_list()
    years: list[float | None] = []
    previous = GAME_START
    for snap, value in zip(x["snapshot_id"].to_list(), xs):
        if snap in saves:
            years.append(max(value - previous, 1e-6))
            previous = value
        else:
            years.append(None)
    return xs, years


def disease_charts(run: Any, x: pl.DataFrame) -> list[dict[str, Any]]:
    from prosper_or_perish_constructor.run_report_charts import (
        WORLD, _by_key, _regions, _series, chart, line_option, region_palette, view,
    )

    frame: pl.DataFrame = getattr(run, "disease", pl.DataFrame())
    if frame is None or frame.is_empty():
        return []
    saves = set(frame["snapshot_id"].unique().to_list())
    xs, years = _windows(x, saves)
    snaps = x["snapshot_id"].to_list()
    regions = _regions(run)
    population = _by_key(regions, "region", "population", x)  # k people per save
    world_pop = [sum(v[i] or 0.0 for v in population.values()) or None for i in range(len(xs))]

    def mean_pop(values: list[float | None], i: int) -> float | None:
        """The area's people over the window ending at save i (mean of its ends)."""
        now = values[i]
        before = next((values[j] for j in range(i - 1, -1, -1) if years[j] is not None), None) if i else None
        if now is None:
            return before
        return now if before is None else (now + before) / 2

    def per_save(sub: pl.DataFrame) -> list[float | None]:
        totals = dict(sub.group_by("snapshot_id").agg(pl.col("deaths").sum()).iter_rows())
        return [None if years[i] is None else float(totals.get(s, 0.0)) for i, s in enumerate(snaps)]

    order = (frame.group_by("disease").agg(pl.col("deaths").sum()).sort("deaths", descending=True)["disease"].to_list())
    by_disease = {d: per_save(frame.filter(pl.col("disease") == d)) for d in order}
    total = per_save(frame)

    def rate(values: list[float | None], people: list[float | None], scale: float = 1.0) -> list[float | None]:
        out: list[float | None] = []
        for i, v in enumerate(values):
            p = mean_pop(people, i)
            out.append(None if v is None or years[i] is None or not p else v / years[i] / p * scale)
        return out

    def cumulative(values: list[float | None]) -> list[float | None]:
        out, run_sum = [], 0.0
        for v in values:
            if v is None:
                out.append(None)
                continue
            run_sum += v
            out.append(run_sum / 1000)
        return out

    per_year = [_series(disease_label(d), [None if v is None or years[i] is None else v / years[i] / 1000
                                           for i, v in enumerate(by_disease[d])], disease_colour(d)) for d in order]
    share = [_series(disease_label(d), rate(by_disease[d], world_pop, 1000), disease_colour(d)) for d in order]
    since = [_series(disease_label(d), cumulative(by_disease[d]), disease_colour(d)) for d in order]
    first_year = int(min(x.filter(pl.col("snapshot_id").is_in(sorted(saves)))["year"].to_list()))
    charts = [chart(
        "disease_world", "disease", "Disease deaths, world",
        "Deaths from every disease the game simulates, from the save's outbreak records (they keep each country's deaths "
        "per outbreak since the start of the game). Each point is the window since the save before, as deaths per year; "
        "per 1,000 people is against the world's people over the window. The game's monthly population records never "
        "list disease deaths, so the population charts cannot show them."
        + (f" The first save with the records is from {first_year}: its point holds every death since 1337." if first_year > 1347 else ""),
        [view("Deaths per year", "mpeople", line_option(xs, per_year, unit="mpeople", stack=True)),
         view("Per 1,000 people a year", "permille", line_option(xs, share, unit="permille", stack=True)),
         view("Deaths since 1337", "mpeople", line_option(xs, since, unit="mpeople", stack=True))], height=460)]

    palette = region_palette(run)
    regional = frame.filter(pl.col("macro_region") != UNATTRIBUTED)
    plague = regional.filter(pl.col("disease") == "bubonic_plague")
    all_rate = [_series("World", rate(total, world_pop, 1000), WORLD, width=3)] + [
        _series(label, rate(per_save(regional.filter(pl.col("macro_region") == key)), population.get(key, []), 1000), colour, width=1.6)
        for key, label, colour in palette]
    plague_rate = [_series("World", rate(per_save(frame.filter(pl.col("disease") == "bubonic_plague")), world_pop, 1000), WORLD, width=3)] + [
        _series(label, rate(per_save(plague.filter(pl.col("macro_region") == key)), population.get(key, []), 1000), colour, width=1.6)
        for key, label, colour in palette]
    region_since = [_series(label, cumulative(per_save(regional.filter(pl.col("macro_region") == key))), colour)
                    for key, label, colour in palette]
    lost = float(frame.filter(pl.col("macro_region") == UNATTRIBUTED)["deaths"].sum()) / 1000
    charts.append(chart(
        "disease_regions", "disease", "Disease deaths by world region",
        "The same deaths per world region: the save books them per country, so a country's deaths go to the regions by "
        "where its people live (at the window's end; at its start for a country that died in the window). Per 1,000 "
        "people a year is against the region's people over the window."
        + (f" {lost:.1f}M deaths of countries without land at both ends of their window are in no region." if lost >= 0.05 else ""),
        [view("All diseases, per 1,000 a year", "permille", line_option(xs, all_rate, unit="permille")),
         view("Plague, per 1,000 a year", "permille", line_option(xs, plague_rate, unit="permille")),
         view("Deaths since 1337", "mpeople", line_option(xs, region_since, unit="mpeople"))], height=500))
    return charts
