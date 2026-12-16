"""Measure the Little Ice Age multiplier per zone and good from an observer run (2026-12-16, Jan: "normalized against
the production efficiency values these regions have at that time frame in our game ... we can't have random guesses").

A goods output modifier adds to every other output modifier of the good in the location, so a line L takes
L / (1 + S) of the output, S = the sum of the others (World Builder climate rows, raw material bonus, level scaling,
store curve, sites, advances, harvests). The multiplier is that 1 + S, the factor that turns a wanted share into a line.

The run's saves have no per-location output, only each market's real production of a good (``supplied_Production``)
next to the recipes' output at the buildings' staffing (``nominal``). Their ratio F carries 1 + S, but also staffing
and unit scales that are not output modifiers, so F alone is not the multiplier. What the run does show cleanly is
the cut the OLD rule made: until 2026-12-16 every location of vanilla's 38 regions had the same lines from 1645 to
1715 (``OLD_LINES``). Per zone and good: log F over 1602-1757 (5-year saves) = trend (quadratic) + a step inside the
window; the step is the real cut c, and the multiplier is old line / c (realised in the game, the store curve's
answer included). Zones the old rule did not hit, and noisy measurements, lean on the good's pooled value (random
effects, DerSimonian-Laird); goods the old rule had no line for take the pool over all goods.

    uv run python tools/little_ice_age_multipliers.py [--run 606e3392 09e2dc7e] [--check 28166d52]

writes ``config/little_ice_age_multipliers.csv``. ``--check`` reports how well the multipliers predict the old rule's
cut in another run (hold-out).
"""

from __future__ import annotations

import argparse
import csv
import glob
import re
import sys
from pathlib import Path

import numpy as np
import polars as pl

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from prosper_or_perish_constructor import little_ice_age as lia  # noqa: E402

DATASET = REPO / "graphs" / "dataset"
OUT = REPO / "config" / "little_ice_age_multipliers.csv"
# the lines PP put on vanilla's harsh_winters_modifier until 2026-12-16 (pp_location_modifier_adjustments.txt)
OLD_LINES = {"wheat": 0.38, "millet": 0.38, "rice": 0.30, "maize": 0.30, "fruit": 0.30, "wine": 0.30, "olives": 0.23,
             "legumes": 0.23, "fiber_crops": 0.15, "cotton": 0.15, "potato": 0.15, "livestock": 0.12, "wool": 0.12,
             "beeswax": 0.08}
YEARS = list(range(1602, 1758, 5))
WINDOW = (1647, 1712)  # saves inside the situation (it started 1642-1647 and ended 1712-1717 in the runs)
MIN_HIT_SHARE = 0.9    # a zone counts as hit by the old rule when this share of its output lay in vanilla's regions


def playthrough(prefix: str) -> str:
    hits = [p.name.split("=", 1)[1] for p in (DATASET / "tables" / "locations").glob(f"playthrough_id={prefix}*")]
    if len(hits) != 1:
        raise SystemExit(f"run {prefix}: {len(hits)} matches")
    return hits[0]


def table(name: str, pid: str, year: int, columns: list[str]) -> pl.DataFrame:
    files = glob.glob(str(DATASET / "tables" / name / f"playthrough_id={pid}" / f"{year}_*.parquet"))
    return pl.read_parquet(sorted(files)[0], columns=columns)


def vanilla_regions(vanilla_root: Path) -> set[str]:
    text = (vanilla_root / lia.VANILLA).read_text(encoding="utf-8-sig")
    start = text[text.index("on_start"):text.index("on_ended")]
    return set(re.findall(r"region:(\w+)_region", start))


def location_zones(config: lia.Config, pid: str) -> pl.DataFrame:
    templates = (REPO / "mod" / lia.MOD_FOLDER / "in_game/map_data/location_templates.txt").read_text(encoding="utf-8-sig")
    climate = dict(re.findall(r"^(\w+)\s*=\s*\{[^}]*?climate\s*=\s*(\w+)", templates, flags=re.M))
    loc = table("locations", pid, 1642, ["location_id", "slug", "area", "region"])
    rows = []
    for lid, slug, area, region in loc.iter_rows():
        area = (area or "").removesuffix("_area")
        region = (region or "").removesuffix("_region")
        rows.append((lid, region, lia.zone_of(config, area, region, climate.get(slug))))
    return pl.DataFrame(rows, schema=["location_id", "region", "zone"], orient="row")


def zone_ratios(pid: str, zones: pl.DataFrame) -> pl.DataFrame:
    """Per zone, good and year: F = real output / recipe output, the market's ratio weighted by the zone's recipe
    output in each market."""
    out = []
    for year in YEARS:
        flows = (table("production_method_good_flows", pid, year, ["market_id", "location_id", "good_id", "direction",
                                                                  "nominal_amount"])
                 .filter(pl.col("direction") == "output").join(zones, on="location_id", how="inner"))
        market = flows.group_by(["market_id", "good_id"]).agg(pl.col("nominal_amount").sum().alias("market_nominal"))
        goods = table("market_goods", pid, year, ["market_id", "good_id", "supplied_Production", "default_price"])
        market = market.join(goods, on=["market_id", "good_id"]).with_columns(
            (pl.col("supplied_Production") / pl.col("market_nominal")).alias("F"))
        z = (flows.join(market.select(["market_id", "good_id", "F", "default_price"]), on=["market_id", "good_id"])
             .filter(pl.col("F").is_finite() & (pl.col("F") > 0)))
        out.append(z.group_by(["zone", "region", "good_id"]).agg(
            pl.col("nominal_amount").sum().alias("nominal"),
            (pl.col("nominal_amount") * pl.col("F")).sum().alias("real"),
            (pl.col("nominal_amount") * pl.col("F") * pl.col("default_price")).sum().alias("value"),
        ).with_columns(pl.lit(year).alias("year")))
    return pl.concat(out)


def step_cut(years: np.ndarray, ratio: np.ndarray) -> tuple[float, float] | None:
    """log ratio = a + b t + c t^2 + d [inside window]; returns (cut = e^d - 1, standard error of d)."""
    if len(years) < 20 or (ratio <= 0).any():
        return None
    t = (years - 1680) / 100
    inside = ((years >= WINDOW[0]) & (years <= WINDOW[1])).astype(float)
    if inside.sum() < 6 or (1 - inside).sum() < 8:
        return None
    x = np.c_[np.ones_like(t), t, t * t, inside]
    y = np.log(ratio)
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    s2 = resid @ resid / (len(y) - x.shape[1])
    se = float(np.sqrt(s2 * np.linalg.inv(x.T @ x)[3, 3]))
    return float(np.exp(beta[3]) - 1), se


def measure(pid: str, config: lia.Config, hit_regions: set[str]) -> pl.DataFrame:
    zones = location_zones(config, pid).filter(pl.col("zone").is_not_null())
    data = zone_ratios(pid, zones)
    hit_share = (data.with_columns(pl.col("region").is_in(sorted(hit_regions)).alias("hit"))
                 .group_by(["zone", "good_id"]).agg(((pl.col("nominal") * pl.col("hit")).sum() / pl.col("nominal").sum())
                                                     .alias("hit_share")))
    per_year = data.group_by(["zone", "good_id", "year"]).agg(pl.col("nominal").sum(), pl.col("real").sum(),
                                                              pl.col("value").sum())
    rows = []
    for (zone, good), g in per_year.group_by(["zone", "good_id"]):
        g = g.sort("year")
        share = hit_share.filter((pl.col("zone") == zone) & (pl.col("good_id") == good))["hit_share"][0]
        fit = step_cut(g["year"].to_numpy(), (g["real"] / g["nominal"]).to_numpy())
        rows.append(dict(zone=zone, good=good, hit_share=round(share, 3), value=float(g["value"].mean()),
                         cut=None if fit is None else fit[0], cut_se=None if fit is None else fit[1]))
    return pl.DataFrame(rows, infer_schema_length=None)


def pooled(ms: np.ndarray, ses: np.ndarray) -> tuple[float, float]:
    """DerSimonian-Laird random-effects mean and between-zone variance."""
    w = 1 / ses**2
    mean = (w * ms).sum() / w.sum()
    q = (w * (ms - mean) ** 2).sum()
    tau2 = max(0.0, (q - (len(ms) - 1)) / (w.sum() - (w**2).sum() / w.sum())) if len(ms) > 1 else 0.0
    w2 = 1 / (ses**2 + tau2)
    return float((w2 * ms).sum() / w2.sum()), tau2


def multipliers(measured: pl.DataFrame, config: lia.Config) -> pl.DataFrame:
    m = measured.with_columns(
        (pl.col("good").map_elements(lambda g: OLD_LINES.get(g, 0.0), return_dtype=pl.Float64)).alias("old"))
    usable = m.filter((pl.col("old") > 0) & (pl.col("hit_share") >= MIN_HIT_SHARE) & pl.col("cut").is_not_null()
                      & (pl.col("cut") < 0))
    usable = usable.with_columns((pl.col("old") / -pl.col("cut")).alias("M"),
                                 (pl.col("old") / -pl.col("cut") * pl.col("cut_se")).alias("M_se"))
    # a cut smaller than its own noise says nothing about the multiplier: those zones take the pool
    usable = usable.filter(pl.col("cut_se") < -pl.col("cut") / 2)
    # several runs: one inverse-variance mean per zone and good
    usable = usable.with_columns((1 / pl.col("M_se") ** 2).alias("w")).group_by(["zone", "good"]).agg(
        ((pl.col("M") * pl.col("w")).sum() / pl.col("w").sum()).alias("M"), (1 / pl.col("w").sum().sqrt()).alias("M_se"),
        pl.len().alias("runs"))
    m = m.group_by(["zone", "good"]).agg(pl.col("hit_share").mean(), pl.col("value").mean(), pl.col("cut").mean(),
                                         (pl.col("cut_se") ** 2).mean().sqrt().alias("cut_se"), pl.col("old").first())
    pools: dict[str, tuple[float, float]] = {}
    for good, g in usable.group_by("good"):
        pools[good[0]] = pooled(g["M"].to_numpy(), g["M_se"].to_numpy())
    every = pooled(usable["M"].to_numpy(), usable["M_se"].to_numpy())
    out = []
    by_key = {(r["zone"], r["good"]): r for r in usable.iter_rows(named=True)}
    for r in m.iter_rows(named=True):
        mean, tau2 = pools.get(r["good"], every)
        own = by_key.get((r["zone"], r["good"]))
        if own is None:
            value, source = mean, "pool" if r["good"] in pools else "pool_all"
        else:
            w = tau2 / (tau2 + own["M_se"] ** 2) if tau2 > 0 else 0.0
            value, source = w * own["M"] + (1 - w) * mean, f"measured (weight {w:.2f})"
        out.append(dict(zone=r["zone"], good=r["good"], multiplier=round(value, 3), source=source,
                        runs=0 if own is None else own["runs"],
                        measured_M=None if own is None else round(own["M"], 3),
                        measured_M_se=None if own is None else round(own["M_se"], 3),
                        old_cut=None if r["cut"] is None else round(r["cut"], 4),
                        old_cut_se=None if r["cut_se"] is None else round(r["cut_se"], 4),
                        hit_share=r["hit_share"], value=round(r["value"], 1)))
    # a zone line on a good the zone does not make in the runs (yet) takes the good's pool
    have = {(r["zone"], r["good"]) for r in out}
    for zone in config.zones:
        for good in zone.loss:
            if (zone.key, good) not in have:
                mean, _ = pools.get(good, every)
                out.append(dict(zone=zone.key, good=good, multiplier=round(mean, 3),
                                source="pool" if good in pools else "pool_all", runs=0))
    return pl.DataFrame(out, infer_schema_length=None).sort(["zone", "good"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", nargs="+", default=["606e3392", "09e2dc7e"])
    parser.add_argument("--check", default=None, help="another run: how well these multipliers predict its old cut")
    args = parser.parse_args()
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root
    config = lia.load(REPO)
    hit = vanilla_regions(game_root(vanilla_root(REPO, REPO / "constructor.toml")))
    pids = [playthrough(run) for run in args.run]
    result = multipliers(pl.concat([measure(pid, config, hit) for pid in pids], how="diagonal_relaxed"), config)
    with OUT.open("w", newline="", encoding="utf-8") as handle:
        handle.write(f"# written by tools/little_ice_age_multipliers.py from runs {' '.join(pids)}; do not edit\n")
        writer = csv.writer(handle)
        writer.writerow(result.columns)
        writer.writerows(result.iter_rows())
    print(f"{OUT.relative_to(REPO)}: {result.height} zone x good rows, "
          f"{result.filter(pl.col('source').str.starts_with('measured')).height} measured")
    if args.check:
        other = measure(playthrough(args.check), config, hit).filter(pl.col("cut").is_not_null() & pl.col("cut").is_finite())
        joined = other.join(result.select(["zone", "good", "multiplier"]), on=["zone", "good"]).with_columns(
            (pl.col("good").map_elements(lambda g: OLD_LINES.get(g, 0.0), return_dtype=pl.Float64)).alias("old"))
        joined = joined.filter((pl.col("old") > 0) & (pl.col("hit_share") >= MIN_HIT_SHARE)).with_columns(
            (-pl.col("old") / pl.col("multiplier")).alias("predicted")).filter(pl.col("predicted").is_finite())
        print(f"mean cut (value-weighted) measured {np.average(joined['cut'], weights=joined['value']):.3f}, "
              f"predicted {np.average(joined['predicted'], weights=joined['value']):.3f}")
        err = (joined["cut"] - joined["predicted"]).to_numpy()
        weights = joined["value"].to_numpy()
        naive = (joined["cut"] + joined["old"]).to_numpy()  # multiplier 1 everywhere
        print(f"hold-out {args.check}: {joined.height} zone x good, value-weighted mean absolute error of the cut "
              f"{np.average(np.abs(err), weights=weights):.3f} (multiplier 1: {np.average(np.abs(naive), weights=weights):.3f}),"
              f" correlation measured / predicted {np.corrcoef(joined['cut'], joined['predicted'])[0, 1]:.2f}")
        joined.select(["zone", "good", "cut", "cut_se", "predicted", "value"]).sort("value", descending=True).write_csv(
            REPO / "artifacts" / "little_ice_age_holdout.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
