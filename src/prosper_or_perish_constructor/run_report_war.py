"""War deaths for the disease page of the run report: soldiers killed and civilians killed in sieges, next to the
disease deaths.

Source: the engine table `wars` (eu5-game-parser), one row per war the save keeps, with each side's losses so far:
army men lost in battle and to attrition (`*_battle`, `*_attrition`, men), levy pops lost (`*_levy_pop_losses`, k
people, part of the soldiers) and civilians killed in sieges (`*_siege_pop_losses`, k people). A save keeps the wars
that are running and drops an ended war a few months after its peace, so a save every five years sees only the wars
running on its date.

The world's war death rate on a save's date is therefore estimated from the wars running then: each running war's
losses so far divided by its age (at least a quarter of a year) give the war's yearly rate, and the running wars'
rates add up to the world's. That counts every war in proportion to its length, also the many short wars no save
sees. The deaths of a window between two saves are the mean of the rates at its two ends times its years (the first
window: the rate at its end). The deadliest wars table lists the wars as the last save that held them saw them.
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

import polars as pl

MIN_AGE = 0.25  # years: a war a few days old would otherwise give a huge rate from its first battle
SIDES = ("attacker", "defender")
LARGEST = 15  # rows of the deadliest wars table
# (key, label, colour): the war series on the page, after the disease total
WAR_SERIES = (("soldiers", "War: soldiers", "#c63b3b"), ("civilians", "War: civilians in sieges", "#e8a33a"))
DISEASE_COLOUR = "#2a78d6"


def _decimal_date(column: str) -> pl.Expr:
    parts = pl.col(column).str.split(".")
    return (parts.list.get(0, null_on_oob=True).cast(pl.Float64, strict=False)
            + (parts.list.get(1, null_on_oob=True).cast(pl.Float64, strict=False) - 1) / 12
            + (parts.list.get(2, null_on_oob=True).cast(pl.Float64, strict=False) - 1) / 365)


def load_wars(dataset: Path, playthrough: str, order: list[str]) -> pl.DataFrame:
    """snapshot_id, war_id, start, end, previous, attacker / defender tag and per war the losses so far summed over
    both sides: soldiers (k men: battle + attrition), levies (k people), civilians (k people). Empty when no snapshot
    has the table or the table has no loss columns (an engine build before 2026-12-10)."""
    root = dataset / "tables"
    frames = []
    for snap in order:
        path = root / "wars" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        if not path.is_file():
            continue
        wars = pl.read_parquet(path)
        if "attacker_battle" not in wars.columns or wars.is_empty():
            continue
        tags = root / "countries" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        names = (pl.read_parquet(tags, columns=["country_id", "country_tag"]).with_columns(pl.col("country_id").cast(pl.Int64))
                 if tags.is_file() else pl.DataFrame(schema={"country_id": pl.Int64, "country_tag": pl.String}))
        soldiers = sum(pl.col(f"{s}_battle").fill_null(0) + pl.col(f"{s}_attrition").fill_null(0) for s in SIDES) / 1000
        frame = (wars.with_columns(pl.col("original_attacker").cast(pl.Int64), pl.col("original_attacker_target").cast(pl.Int64))
                 .select(pl.lit(snap).alias("snapshot_id"), pl.col("war_id").cast(pl.Int64), _decimal_date("start_date").alias("start"),
                         _decimal_date("end_date").alias("end"), pl.col("previous").fill_null(False), "goal",
                         "original_attacker", "original_attacker_target",
                         soldiers.alias("soldiers"),
                         sum(pl.col(f"{s}_levy_pop_losses").fill_null(0) for s in SIDES).alias("levies"),
                         sum(pl.col(f"{s}_siege_pop_losses").fill_null(0) for s in SIDES).alias("civilians"))
                 .join(names.rename({"country_id": "original_attacker", "country_tag": "attacker"}), on="original_attacker", how="left")
                 .join(names.rename({"country_id": "original_attacker_target", "country_tag": "defender"}), on="original_attacker_target", how="left")
                 .drop("original_attacker", "original_attacker_target"))
        frames.append(frame)
    if not frames:
        return pl.DataFrame()
    return pl.concat(frames, how="diagonal_relaxed")


def war_windows(run: Any, windows: pl.DataFrame) -> pl.DataFrame:
    """snapshot_id (the window's end), soldiers, levies, civilians: estimated deaths in the window (k people), from the
    running wars' yearly rates at the window's two ends; plus rate_<kind> at the save (k a year)."""
    from prosper_or_perish_constructor.run_report_charts import xaxis

    wars: pl.DataFrame = getattr(run, "wars", pl.DataFrame())
    kinds = ["soldiers", "levies", "civilians"]
    if wars is None or wars.is_empty() or windows.is_empty():
        return pl.DataFrame()
    x = xaxis(run).select("snapshot_id", "x")
    running = (wars.filter(~pl.col("previous")).join(x, on="snapshot_id")
               .with_columns((pl.col("x") - pl.col("start")).clip(lower_bound=MIN_AGE).alias("age")))
    rates = (running.group_by("snapshot_id").agg(*[(pl.col(k) / pl.col("age")).sum().alias(f"rate_{k}") for k in kinds],
                                                 pl.len().alias("running")))
    order = x.join(rates, on="snapshot_id", how="left").fill_null(0).sort("x")
    previous = order.select(*[pl.col(f"rate_{k}").shift(1).alias(f"prev_{k}") for k in kinds])
    order = pl.concat([order, previous], how="horizontal")
    years = windows.select("snapshot_id", "years")
    out = order.join(years, on="snapshot_id")
    return out.select("snapshot_id", "running", *[f"rate_{k}" for k in kinds],
                      *[(pl.when(pl.col(f"prev_{k}").is_null()).then(pl.col(f"rate_{k}"))
                         .otherwise((pl.col(f"rate_{k}") + pl.col(f"prev_{k}")) / 2) * pl.col("years")).alias(k) for k in kinds])


def deaths_chart(run: Any, figures: dict[str, Any], war: pl.DataFrame) -> dict[str, Any] | None:
    """Disease and war deaths side by side every five years."""
    from prosper_or_perish_constructor.run_report_charts import chart, view
    from prosper_or_perish_constructor.run_report_disease import _cat_bars, _series

    windows, frame, people = figures["windows"], figures["frame"], figures["people"]
    if war.is_empty():
        return None
    snaps = windows["snapshot_id"].to_list()
    labels, spans, years = windows["label"].to_list(), windows["span"].to_list(), windows["years"].to_list()
    world = dict(people.filter(pl.col("macro_region") == "world").select("snapshot_id", "people").iter_rows())
    disease = dict(frame.group_by("snapshot_id").agg(pl.col("deaths").sum()).iter_rows())
    by = {k: dict(war.select("snapshot_id", k).iter_rows()) for k, *_ in WAR_SERIES}
    columns = [("Disease (all)", [float(disease.get(s, 0.0)) for s in snaps], DISEASE_COLOUR)]
    columns += [(label, [float(by[key].get(s, 0.0)) for s in snaps], colour) for key, label, colour in WAR_SERIES]
    rate = [_series(label, [v / y / world[s] * 1000 if world.get(s) else None for v, y, s in zip(values, years, snaps)], colour)
            for label, values, colour in columns]
    count = [_series(label, [v / 1000 for v in values], colour) for label, values, colour in columns]
    return chart(
        "deaths_by_cause", "disease", "Disease and war deaths every five years",
        "Each bar is the time since the save before (about five years). Soldiers: army men killed in battle and by "
        "attrition, levies included. Civilians: people killed in sieges. A save holds only the wars running on its date "
        "(an ended war drops out a few months after the peace), so the war deaths are estimated: every running war's "
        "losses so far divided by its age give its yearly rate, and the window gets the mean of the rates at its two "
        "ends. That counts the short wars no save sees in proportion to their length. Per 1,000 people a year is against "
        "the world's people over those years.",
        [view("Per 1,000 people a year", "permille", _cat_bars(labels, rate, "permille", spans), labels=spans),
         view("Deaths", "mpeople", _cat_bars(labels, count, "mpeople", spans), labels=spans)], height=420)


def war_tiles(run: Any, figures: dict[str, Any], war: pl.DataFrame) -> list[tuple[str, str, str]]:
    from prosper_or_perish_constructor.run_report_disease import _m

    if war.is_empty():
        return []
    soldiers, levies, civilians = (float(war[k].sum()) for k in ("soldiers", "levies", "civilians"))
    disease = float(figures["frame"]["deaths"].sum())
    total = soldiers + civilians
    return [("War deaths (estimate)", _m(total), f"{total / (total + disease) * 100:.0f}% of disease + war deaths" if disease + total else ""),
            ("Soldiers killed", _m(soldiers), f"levies {_m(levies)} of them" if levies >= 0.5 else "battle and attrition"),
            ("Civilians killed in sieges", _m(civilians), f"1337–{run.years[1]}")]


def largest_wars_table(run: Any) -> str:
    from prosper_or_perish_constructor.run_report_disease import _m

    wars: pl.DataFrame = getattr(run, "wars", pl.DataFrame())
    if wars is None or wars.is_empty():
        return ""
    last = (wars.with_columns((pl.col("soldiers") + pl.col("civilians")).alias("total"))
            .sort("total").unique("war_id", keep="last").sort("total", descending=True).head(LARGEST))
    final_year = run.years[1]

    def year(v: float | None) -> str:
        return "–" if v is None else str(int(v))

    rows = []
    for r in last.iter_rows(named=True):
        end = year(r["end"]) if r["previous"] else ("running" if r["snapshot_id"] == run.snapshots["snapshot_id"][-1] else f"after {year_of(run, r['snapshot_id'])}")
        goal = (r.get("goal") or "").replace("_", " ")
        rows.append(f"<tr><td>{html.escape(r.get('attacker') or '?')} – {html.escape(r.get('defender') or '?')}</td><td>{html.escape(goal)}</td>"
                    f"<td class=num>{year(r['start'])}</td><td class=num>{html.escape(end)}</td><td class=num>{_m(r['soldiers'])}</td>"
                    f"<td class=num>{_m(r['levies'])}</td><td class=num>{_m(r['civilians'])}</td></tr>")
    return (f"<section class=card id=table-wars><header><h3>The {LARGEST} deadliest wars the saves saw, 1337–{final_year}</h3></header>"
            f"<div class=table-wrap><table><thead><tr><th>Attacker – defender</th><th>War goal</th><th class=num>Start</th><th class=num>End</th>"
            f"<th class=num>Soldiers</th><th class=num>of them levies</th><th class=num>Civilians in sieges</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            f"<p class=caption>Losses of both sides as the last save that held the war saw them; a war that went on after "
            f"that save lost more. Wars that began and ended between two saves are not in this table (they are in the "
            f"estimate above).</p></section>")


def year_of(run: Any, snapshot_id: str) -> int:
    row = run.snapshots.filter(pl.col("snapshot_id") == snapshot_id)
    return int(row["year"][0]) if not row.is_empty() else 0
