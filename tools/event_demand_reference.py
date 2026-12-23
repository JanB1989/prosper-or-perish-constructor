"""World production a month per good and people (thousands) by year, the mean of the given full runs, for
config/event_demand_reference.csv (event_demand.py). `uv run python tools/event_demand_reference.py <playthrough> ...`"""
from __future__ import annotations

import sys
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
YEARS = [1342, 1402, 1452, 1502, 1552, 1602, 1652, 1702, 1752, 1802, 1837]


def main(runs: list[str]) -> None:
    manifest = pl.read_parquet(ROOT / "graphs/dataset/manifest.parquet")
    frames = []
    for run in runs:
        pid = manifest.filter(pl.col("playthrough_id").str.starts_with(run))["playthrough_id"][0]
        table = lambda name: pl.scan_parquet(str(ROOT / f"graphs/dataset/tables/{name}/playthrough_id={pid}/*.parquet")).filter(pl.col("year").is_in(YEARS))  # noqa: E731
        frames.append(table("market_goods").group_by(pl.col("good_id").alias("good"), "year").agg(pl.col("supplied_Production").sum().alias("v")).collect())
        frames.append(table("locations").group_by("year").agg(pl.col("total_population").sum().alias("v")).with_columns(pl.lit("people_k").alias("good")).select("good", "year", "v").collect())
    out = (pl.concat(frames).group_by("good", "year").agg(pl.col("v").mean().round(3))
           .filter(~pl.col("good").str.starts_with("pp_") & pl.col("v").lt(5e6)).sort("year").pivot(on="year", index="good", values="v").fill_null(0).sort("good"))
    out.write_csv(ROOT / "config/event_demand_reference.csv")
    print(out.filter(pl.col("good").is_in(["people_k", "cloves", "pepper", "sugar"])))


if __name__ == "__main__":
    main(sys.argv[1:])
