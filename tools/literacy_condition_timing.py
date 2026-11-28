"""When would the literacy conditions be met? Offline, from observer runs (AGENTS.md "Literacy Conditions and Sources").

Reads the thresholds from mod/pp/in_game/common/scripted_triggers/pp_literacy_condition_triggers.txt and evaluates them
on every snapshot of the given runs (graphs/dataset/tables/{population,locations,countries}): a capital meets
``any_pop = { pop_type = X pop_literacy >= T }`` when one pop of type X there reads at T or more (the largest pop
literacy of the type, as the engine's any_pop), ``average_country_literacy > T`` by the country's size-weighted
average. Prints one row per condition and run: from when it may be met (the age that opens it), the first country,
England, the ten most populous states (first year one of them meets it, how many by 1777), the median first year of
states with 20 or more locations (and the share that ever meets it), the last of the twenty most populous states of
1777; and the old vanilla condition for comparison.

    uv run python tools/literacy_condition_timing.py 2ae8dd7a bd7d9616
"""

from __future__ import annotations

import glob
import re
import sys
from pathlib import Path

import polars as pl

REPO = Path(__file__).resolve().parents[1]
TABLES = REPO / "graphs" / "dataset" / "tables"
TRIGGERS = REPO / "mod/pp/in_game/common/scripted_triggers/pp_literacy_condition_triggers.txt"
# condition -> (trigger, the year it may first be met, vanilla's condition as (column, threshold), country filter)
CONDITIONS = {
    "Royal Society (ENG/GBR, age 5)": ("pp_royal_society_literacy_trigger", 1637, ("cap_avg", 50), ["ENG", "GBR"]),
    "Sola Scriptura literate realm (reformed)": ("pp_literate_reformed_realm_trigger", 1517, ("avg", 30), "reformed"),
    "Revolution (age 6, literacy branch)": ("pp_revolution_literacy_trigger", 1737, ("avg", 55), None),
    "Aspiration for Liberty (age 6, literacy branch)": ("pp_aspiration_literacy_trigger", 1737, ("avg", 50), None),
    "Local Schools (peasants)": ("pp_local_schools_literacy_trigger", 1337, ("avg", 20), None),
}
REFORMED = ["lutheran", "calvinist", "anglican"]


def thresholds() -> dict[str, list[tuple[str, float]]]:
    """trigger -> [(pop type or 'average', threshold)] (an OR of them)."""
    text = TRIGGERS.read_text(encoding="utf-8-sig")
    out: dict[str, list[tuple[str, float]]] = {}
    for name, body in re.findall(r"^(pp_\w+_trigger) = \{(.*?)^\}", text, re.S | re.M):
        pairs = [(t, float(v)) for t, v in re.findall(r"pop_type = pop_type:(\w+)\s+pop_literacy >= ([0-9.]+)", body)]
        pairs += [("average", float(v)) for v in re.findall(r"average_country_literacy > ([0-9.]+)", body)]
        out[name] = pairs
    return out


def run_dir(run: str) -> str:
    dirs = [Path(d).name for d in glob.glob(str(TABLES / "population" / f"playthrough_id={run}*"))
            if not re.search(r"_r\d{4}_", Path(d).name)]
    if not dirs:
        raise SystemExit(f"no dataset for run {run}")
    return dirs[0]


def capital_table(run: str) -> pl.DataFrame:
    p = run_dir(run)

    def files(table: str) -> dict[str, str]:
        return {Path(f).name[:10]: f for f in sorted(glob.glob(str(TABLES / table / p / "*.parquet")))}

    pf, lf, cf, rf = files("population"), files("locations"), files("countries"), files("religions")
    rows = []
    for snap in sorted(pf):
        pop = pl.read_parquet(pf[snap], columns=["location_id", "pop_type", "size", "literacy"])
        loc = pl.read_parquet(lf[snap], columns=["location_id", "country_tag"])
        cn = pl.read_parquet(cf[snap], columns=["country_tag", "capital", "primary_religion", "owned_locations_count"])
        if snap in rf:
            rel = pl.read_parquet(rf[snap])
            rid = next(c for c in rel.columns if c.endswith("id"))
            rname = next(c for c in rel.columns if c in ("religion", "name", "key", "slug"))
            cn = cn.join(rel.select(pl.col(rid).alias("primary_religion"), pl.col(rname).alias("religion")),
                         on="primary_religion", how="left")
        weighted = pop.with_columns((pl.col("size") * pl.col("literacy")).alias("sl"))
        avg = weighted.join(loc, on="location_id").group_by("country_tag").agg(
            (pl.col("sl").sum() / pl.col("size").sum()).alias("avg"), pl.col("size").sum().alias("pop"))
        cap_avg = weighted.group_by("location_id").agg((pl.col("sl").sum() / pl.col("size").sum()).alias("cap_avg"))
        top = pop.filter(pl.col("size") > 0).group_by("location_id", "pop_type").agg(pl.col("literacy").max()).pivot(
            on="pop_type", index="location_id", values="literacy")
        t = (cn.join(top, left_on="capital", right_on="location_id", how="left")
             .join(cap_avg, left_on="capital", right_on="location_id", how="left")
             .join(avg, on="country_tag", how="left").with_columns(pl.lit(int(snap[:4])).alias("year")))
        rows.append(t.filter(pl.col("pop").is_not_null() & (pl.col("pop") > 0)))
    return pl.concat(rows, how="diagonal")


def condition(pairs: list[tuple[str, float]]) -> pl.Expr:
    expr = pl.lit(False)
    for kind, value in pairs:
        expr = expr | (pl.col("avg") > value if kind == "average" else pl.col(kind) >= value)
    return expr.fill_null(False)


def timing(df: pl.DataFrame, expr: pl.Expr, start: int) -> dict[str, object]:
    d = df.filter(pl.col("year") >= start).with_columns(expr.alias("ok"))
    first = dict(d.filter("ok").group_by("country_tag").agg(pl.col("year").min()).rows())
    d = d.with_columns(pl.col("pop").rank("ordinal", descending=True).over("year").alias("rank"))
    top10 = d.filter((pl.col("rank") <= 10) & pl.col("ok"))
    t1777 = d.filter(pl.col("year") == d.filter(pl.col("year") <= 1777)["year"].max())
    top20 = t1777.sort("pop", descending=True).head(20)["country_tag"].to_list()
    met20 = [first[t] for t in top20 if t in first]
    mid = t1777.filter(pl.col("owned_locations_count") >= 20)["country_tag"].to_list()
    met_mid = sorted(first[t] for t in mid if t in first)
    eng = [first[t] for t in ("ENG", "GBR") if t in first]
    return {
        "first": min(first.values()) if first else "never",
        "England": min(eng) if eng else "never",
        "top10 first": top10["year"].min() if top10.height else "never",
        "top10 by 1777": top10.filter(pl.col("year") == t1777["year"].max()).height,
        "20+ locations median": met_mid[len(met_mid) // 2] if met_mid else "never",
        "20+ locations met": f"{len(met_mid)}/{len(mid)}",
        "last of top 20 (1777)": max(met20) if len(met20) == len(top20) else f"never ({len(met20)}/20 met)",
    }


def main(runs: list[str]) -> None:
    triggers = thresholds()
    for run in runs:
        df = capital_table(run)
        print(f"\n## run {run}")
        for name, (trigger, start, (vcol, vval), only) in CONDITIONS.items():
            d = df
            if only == "reformed":
                d = df.filter(pl.col("religion").cast(pl.Utf8).is_in(REFORMED))
            elif only:
                d = df.filter(pl.col("country_tag").is_in(only))
            new = timing(d, condition(triggers[trigger]), start)
            old = timing(d, (pl.col(vcol) > vval).fill_null(False), start)
            print(f"- {name}: new {triggers[trigger]}: {new}")
            print(f"  old {vcol} > {vval}: {old}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["2ae8dd7a", "bd7d9616"])
