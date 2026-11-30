"""What the game-start setup is worth in gold, and where it sits.

The start stage places buildings that nobody paid for: the start script's raw-material buildings, farms, food chain
and construction-material makers (``14_pp_start_buildings.txt``), the land improvements
(``14_pp_worldbuilder_buildings.txt``) and the cities setup (``07_cities_and_buildings.txt``, vanilla's start
buildings). This values every level at list price (``building_investment``: level n costs price x (1 + increase per
level x (n - 1)), today's mod prices, no location cost modifiers) and reports where the gold lands: per location,
country, game region and building, per 1,000 people, with a map. It runs at the end of every start placement
(``start_simulation.run``) and on its own with ``ppc worldbuilder start-investment``.

Sources (column ``source``): ``script`` = the start script, ``improvements``, ``setup`` = the cities setup.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import polars as pl

from . import start_placement as sp

FOLDER = Path("artifacts/data/worldbuilder/start_investment")
SOURCES = ("script", "improvements", "setup")
FOOD_CATEGORIES = ("food_farms", "food_service")
_ENTRY = re.compile(r"^\s*([A-Za-z0-9_]+)\s*=\s*\{([^{}]*)\}", re.MULTILINE)
_FIELD = {name: re.compile(rf"\b{name}\s*=\s*([A-Za-z0-9_]+)") for name in ("tag", "level", "location")}


def parse_buildings(text: str) -> list[dict[str, Any]]:
    """Rows of a setup file's ``building_manager`` block: building, owner tag, level, location."""
    body = sp._top_level_block(re.sub(r"#.*", "", text), "building_manager")
    rows = []
    for building, fields in _ENTRY.findall(body):
        found = {name: pattern.search(fields) for name, pattern in _FIELD.items()}
        if not found["location"]:
            continue
        rows.append({
            "building_type": building,
            "owner": found["tag"].group(1) if found["tag"] else None,
            "level": float(found["level"].group(1)) if found["level"] else 1.0,
            "location_tag": found["location"].group(1),
        })
    return rows


def setup_rows(mod_root: Path, vanilla_root: Path) -> pl.DataFrame:
    """Every start building level with its source."""
    files = {
        "script": [mod_root / sp.START_SETUP_PATH],
        "improvements": [mod_root / sp.IMPROVEMENT_SETUP_PATH],
        "setup": sp.setup_files(vanilla_root, mod_root, "07_cities_and_buildings.txt")[:1],
    }
    rows = []
    for source, paths in files.items():
        for path in paths:
            if path.is_file():
                rows += [{**row, "source": source} for row in parse_buildings(path.read_text(encoding="utf-8-sig"))]
    schema = {"building_type": pl.String, "owner": pl.String, "level": pl.Float64, "location_tag": pl.String, "source": pl.String}
    return pl.DataFrame(rows, schema=schema)


def valued(rows: pl.DataFrame, catalog: pl.DataFrame) -> pl.DataFrame:
    """``rows`` with the gold of their levels at list price and the investment category."""
    from prosper_or_perish_constructor.building_investment import investment_expr, unknown_type_price

    fallback = unknown_type_price(catalog)
    return (
        rows.join(catalog.select("building_type", "base_price", "increase_per_level_cost", "investment_category"),
                  on="building_type", how="left")
        .with_columns(
            pl.col("base_price").is_null().alias("unknown_type"),
            pl.col("base_price").fill_null(fallback),
            pl.col("investment_category").fill_null("other"),
        )
        .with_columns(investment_expr().alias("gold"))
        .with_columns(pl.col("investment_category").is_in(FOOD_CATEGORIES).alias("food"))
    )


def _per_head(gold: str, people: str = "population_k") -> pl.Expr:
    return pl.when(pl.col(people) > 0).then(pl.col(gold) / pl.col(people)).otherwise(None)


def location_table(buildings: pl.DataFrame, locations: pl.DataFrame) -> pl.DataFrame:
    """One row per location: gold by source, the start script's food part, per 1,000 people."""
    sums = buildings.group_by("location_tag").agg(
        *[pl.col("gold").filter(pl.col("source") == source).sum().alias(f"gold_{source}") for source in SOURCES],
        pl.col("gold").filter((pl.col("source") == "script") & pl.col("food")).sum().alias("gold_script_food"),
        pl.col("gold").sum().alias("gold_total"),
        pl.col("level").filter(pl.col("source") == "script").sum().alias("levels_script"),
    )
    return (
        locations.join(sums, on="location_tag", how="left")
        .with_columns(pl.col("^gold_.*$", "levels_script").fill_null(0.0))
        .with_columns(
            _per_head("gold_script").alias("script_per_1000"),
            _per_head("gold_script_food").alias("script_food_per_1000"),
            _per_head("gold_total").alias("total_per_1000"),
        )
    )


def grouped(table: pl.DataFrame, by: str) -> pl.DataFrame:
    """``location_table`` summed by a column (region, owner), with per-1,000-people values and the script's share."""
    gold = [c for c in table.columns if c.startswith("gold_")]
    return (
        table.filter(pl.col(by).is_not_null())
        .group_by(by)
        .agg(pl.len().alias("locations"), pl.col("population_k").sum(), *[pl.col(c).sum() for c in gold])
        .with_columns(
            _per_head("gold_script").alias("script_per_1000"),
            _per_head("gold_script_food").alias("script_food_per_1000"),
            _per_head("gold_total").alias("total_per_1000"),
            pl.when(pl.col("gold_total") > 0).then(pl.col("gold_script") / pl.col("gold_total")).otherwise(None).alias("script_share"),
        )
        .sort("gold_script", descending=True)
    )


def concentration(table: pl.DataFrame, column: str = "gold_script") -> dict[str, float]:
    """How unevenly ``column`` is spread over the people: the share of it held by the locations with the highest
    value per head that together hold 1 %, 10 % and 50 % of the people, and the Gini coefficient over people."""
    rows = table.filter(pl.col("population_k") > 0).select("population_k", column).with_columns(
        (pl.col(column) / pl.col("population_k")).alias("per_head")
    ).sort("per_head", descending=True)
    people, gold = rows["population_k"].sum(), rows[column].sum()
    if not people or not gold:
        return {}
    cum_people = (rows["population_k"].cum_sum() / people).to_list()
    cum_gold = (rows[column].cum_sum() / gold).to_list()
    result = {}
    for share in (0.01, 0.10, 0.50):
        index = next((i for i, value in enumerate(cum_people) if value >= share), len(cum_people) - 1)
        result[f"top_{round(share * 100)}pct_people_hold"] = round(cum_gold[index], 4)
    # Gini from the Lorenz curve, poorest first
    area, last_people, last_gold = 0.0, 1.0, 1.0
    for at_people, at_gold in zip(cum_people, cum_gold):
        low_people, low_gold = 1.0 - at_people, 1.0 - at_gold
        area += (last_people - low_people) * (last_gold + low_gold) / 2
        last_people, last_gold = low_people, low_gold
    result["gini_over_people"] = round(1.0 - 2.0 * area, 4)
    return result


def summarize(buildings: pl.DataFrame, table: pl.DataFrame, regions: pl.DataFrame, countries: pl.DataFrame) -> dict[str, Any]:
    by_source = {row["source"]: round(row["gold"]) for row in buildings.group_by("source").agg(pl.col("gold").sum()).to_dicts()}
    by_category = {
        f"{row['source']}:{row['investment_category']}": round(row["gold"])
        for row in buildings.group_by("source", "investment_category").agg(pl.col("gold").sum()).sort("gold", descending=True).to_dicts()
    }
    people = table["population_k"].sum()
    total = sum(by_source.values())
    script = by_source.get("script", 0)
    script_food = round(buildings.filter((pl.col("source") == "script") & pl.col("food"))["gold"].sum())
    world = {
        "people_k": round(people),
        "gold_total": total,
        "gold_by_source": by_source,
        "gold_script_food": script_food,
        "script_share_of_all_start_gold": round(script / total, 4) if total else None,
        "script_per_1000_people": round(script / people, 2) if people else None,
        "script_food_per_1000_people": round(script_food / people, 2) if people else None,
        "total_per_1000_people": round(total / people, 2) if people else None,
    }

    def top(frame: pl.DataFrame, key: str, sort: str, n: int = 15, min_people: float = 0.0) -> list[dict[str, Any]]:
        rows = frame.filter(pl.col("population_k") >= min_people).sort(sort, descending=True, nulls_last=True).head(n)
        keep = [key, "population_k", "gold_script", "gold_script_food", "gold_total", "script_per_1000", "total_per_1000"]
        return [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in row.items()} for row in rows.select(keep).to_dicts()]

    return {
        "world": world,
        "gold_by_source_and_category": by_category,
        "concentration_of_script_gold": concentration(table),
        "concentration_of_all_start_gold": concentration(table, "gold_total"),
        "regions": top(regions, "region", "script_per_1000", n=200),
        "countries_by_script_gold": top(countries, "owner", "gold_script", n=25),
        "countries_by_script_gold_per_1000": top(countries, "owner", "script_per_1000", n=25, min_people=200.0),
        "locations_by_script_gold": top(table, "location_tag", "gold_script", n=25),
        "unknown_building_types": sorted(set(buildings.filter(pl.col("unknown_type"))["building_type"].to_list())),
    }


def summary_lines(summary: dict[str, Any]) -> list[str]:
    world = summary["world"]
    sources = world["gold_by_source"]
    spread = summary["concentration_of_script_gold"]
    regions = [row for row in summary["regions"] if row["population_k"] >= 1000 and row["script_per_1000"] is not None]
    high = ", ".join(f"{row['region']} {row['script_per_1000']:.0f}" for row in regions[:5])
    low = ", ".join(f"{row['region']} {row['script_per_1000']:.0f}" for row in regions[-5:])
    return [
        f"Start investment: {world['gold_total']:,} gold of buildings at list price; start script {sources.get('script', 0):,}"
        f" ({(world['script_share_of_all_start_gold'] or 0):.0%}; food {world['gold_script_food']:,}), improvements"
        f" {sources.get('improvements', 0):,}, cities setup {sources.get('setup', 0):,}.",
        f"Start script per 1,000 people: world {world['script_per_1000_people']}; highest regions {high}; lowest {low}.",
        f"Spread of the start script's gold: the best-served 1 % / 10 % / 50 % of people hold"
        f" {spread.get('top_1pct_people_hold', 0):.0%} / {spread.get('top_10pct_people_hold', 0):.0%} /"
        f" {spread.get('top_50pct_people_hold', 0):.0%}; Gini {spread.get('gini_over_people', 0):.2f}"
        f" (report {FOLDER}).",
    ]


def write_map(table: pl.DataFrame, path: Path) -> None:
    """Two world panels: the start script's gold and all start gold per 1,000 people, one dot per location."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm

    rows = table.filter(pl.col("longitude").is_not_null() & (pl.col("population_k") > 0))
    panels = (("script_per_1000", "Start script: gold of placed buildings per 1,000 people"),
              ("total_per_1000", "All start buildings: gold per 1,000 people"))
    figure, axes = plt.subplots(2, 1, figsize=(16, 15), dpi=110)
    for axis, (column, title) in zip(axes, panels):
        part = rows.filter(pl.col(column) > 0).sort(column)
        none = rows.filter(pl.col(column).fill_null(0) <= 0)
        axis.scatter(none["longitude"], none["latitude"], s=3, color="#d9d9d9", linewidths=0, label="none")
        high = max(float(rows[column].quantile(0.99) or 1.0), 2.0)
        dots = axis.scatter(part["longitude"], part["latitude"], s=5, c=part[column], cmap="viridis_r",
                            norm=LogNorm(vmin=max(high / 200, 0.5), vmax=high), linewidths=0)
        figure.colorbar(dots, ax=axis, fraction=0.025, pad=0.01, label="gold per 1,000 people (log scale)")
        axis.set_title(title, loc="left", fontsize=13)
        axis.set_aspect("equal")
        axis.set_xticks([])
        axis.set_yticks([])
        for side in axis.spines.values():
            side.set_visible(False)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)


def location_frame(contract, table_path: Path) -> pl.DataFrame:
    """Location facts for the report: region, owner, people (the start placement's table) and map position."""
    placed = pl.read_csv(table_path, columns=["location_tag", "region", "owner", "rank", "population_k"],
                         schema_overrides={"owner": pl.String, "population_k": pl.Float64})
    attrs = contract.location_attributes.select(
        "location_tag",
        pl.col("calibrated_lon").cast(pl.Float64, strict=False).alias("longitude"),
        pl.col("calibrated_lat").cast(pl.Float64, strict=False).alias("latitude"),
    )
    return placed.join(attrs, on="location_tag", how="left")


def write(*, repo: Path, project: Path, mod_root: Path, vanilla_root: Path, contract, catalog: pl.DataFrame | None = None) -> dict[str, Any]:
    """Write the report folder and return the summary (``summary['lines']`` are the lines for the build log)."""
    if catalog is None:
        from prosper_or_perish_constructor.building_investment import load_price_catalog

        catalog = load_price_catalog(repo, project)
    buildings = valued(setup_rows(mod_root, Path(vanilla_root)), catalog)
    table = location_table(buildings, location_frame(contract, repo / sp.TABLE_RELATIVE_PATH))
    regions, countries = grouped(table, "region"), grouped(table, "owner")
    summary = summarize(buildings, table, regions, countries)
    summary["lines"] = summary_lines(summary)
    folder = repo / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    table.sort("gold_script", descending=True).write_csv(folder / "locations.csv")
    regions.write_csv(folder / "regions.csv")
    countries.write_csv(folder / "countries.csv")
    (
        buildings.group_by("source", "building_type", "investment_category")
        .agg(pl.col("level").sum().alias("levels"), pl.col("gold").sum())
        .sort("gold", descending=True)
        .write_csv(folder / "buildings.csv")
    )
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    write_map(table, folder / "map.png")
    return summary
