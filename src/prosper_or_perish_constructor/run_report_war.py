"""War deaths for the disease page of the run report: soldiers killed and civilians killed in sieges and occupations,
next to the disease deaths.

Source: the engine table `wars` (eu5-game-parser), one row per war the save keeps, with each side's losses so far:
army men lost in battle and to attrition (`*_battle`, `*_attrition`, men), levy pops lost (`*_levy_pop_losses`, k
people, part of the soldiers) and civilians killed in sieges and occupations (`*_siege_pop_losses`, k people; the game's
war view shows it as "Sieges/Occupations"; it does not follow the disease deaths of the occupied land, run c1778a60:
correlation -0.03 over 99 five-year windows). The game books a country's siege losses into every war the country is
fighting, each war from its own start (run c1778a60, 1362: one Chinese realm leading eight wars showed 730k in each of
the five oldest), so a country's civilians count once per save: on its war with the most. Army and levy losses are
booked per war (the same check moves them by 0-2 %). A save keeps the wars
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
WAR_SERIES = (("soldiers", "War: soldiers", "#c63b3b"), ("civilians", "War: civilians (sieges and occupations)", "#e8a33a"))
DISEASE_COLOUR = "#2a78d6"


def _decimal_date(column: str) -> pl.Expr:
    parts = pl.col(column).str.split(".")
    return (parts.list.get(0, null_on_oob=True).cast(pl.Float64, strict=False)
            + (parts.list.get(1, null_on_oob=True).cast(pl.Float64, strict=False) - 1) / 12
            + (parts.list.get(2, null_on_oob=True).cast(pl.Float64, strict=False) - 1) / 365)


def load_wars(dataset: Path, playthrough: str, order: list[str]) -> pl.DataFrame:
    """snapshot_id, war_id, start, end, previous, goal (kind), goal_type, casus_belli, revolt, civil_war, attacker /
    defender (country id, tag and saved name of the original attacker and its target) and per war the losses so far
    summed over both sides: soldiers (k men: battle + attrition), levies (k people), civilians (k people, each country's
    once per save, see the module text). Empty when no snapshot has the table or the table has no loss columns (an
    engine build before 2026-12-10)."""
    root = dataset / "tables"
    frames = []
    for snap in order:
        path = root / "wars" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        if not path.is_file():
            continue
        wars = pl.read_parquet(path)
        if "attacker_battle" not in wars.columns or wars.is_empty():
            continue
        for column, dtype in (("goal_type", pl.String), ("casus_belli", pl.String), ("revolt", pl.Boolean), ("civil_war", pl.Boolean)):
            if column not in wars.columns:
                wars = wars.with_columns(pl.lit(None, dtype=dtype).alias(column))
        tags = root / "countries" / f"playthrough_id={playthrough}" / f"{snap}.parquet"
        names = (pl.read_parquet(tags, columns=["country_id", "country_tag", "country_name"]).with_columns(pl.col("country_id").cast(pl.Int64))
                 if tags.is_file() else pl.DataFrame(schema={"country_id": pl.Int64, "country_tag": pl.String, "country_name": pl.String}))
        wars = wars.with_columns(pl.col("war_id").cast(pl.Int64), pl.col("original_attacker").cast(pl.Int64),
                                 pl.col("original_attacker_target").cast(pl.Int64))
        # civilians: one country's siege losses stand in each of its wars; keep them on its war with the most
        sides = pl.concat([wars.select("war_id", pl.col(f"original_{lead}").alias("country"), pl.lit(side).alias("side"),
                                       pl.col(f"{side}_siege_pop_losses").fill_null(0).alias("civ"))
                           for side, lead in (("attacker", "attacker"), ("defender", "attacker_target"))])
        sides = (sides.with_columns(pl.col("civ").rank("ordinal", descending=True).over(pl.col("country").fill_null(-1)).alias("rank"))
                 .with_columns(pl.when(pl.col("country").is_null() | (pl.col("rank") == 1)).then(pl.col("civ")).otherwise(0.0).alias("civ")))
        civilians = sides.group_by("war_id").agg(pl.col("civ").sum().alias("civilians"))
        soldiers = sum(pl.col(f"{s}_battle").fill_null(0) + pl.col(f"{s}_attrition").fill_null(0) for s in SIDES) / 1000
        frame = (wars.select(pl.lit(snap).alias("snapshot_id"), "war_id", _decimal_date("start_date").alias("start"),
                             _decimal_date("end_date").alias("end"), pl.col("previous").fill_null(False), "goal", "goal_type",
                             "casus_belli", pl.col("revolt").fill_null(False), pl.col("civil_war").fill_null(False),
                             pl.col("original_attacker").alias("attacker_id"), pl.col("original_attacker_target").alias("defender_id"),
                             soldiers.alias("soldiers"),
                             sum(pl.col(f"{s}_levy_pop_losses").fill_null(0) for s in SIDES).alias("levies"))
                 .join(civilians, on="war_id", how="left").with_columns(pl.col("civilians").fill_null(0.0))
                 .join(names.rename({"country_id": "attacker_id", "country_tag": "attacker", "country_name": "attacker_name"}), on="attacker_id", how="left")
                 .join(names.rename({"country_id": "defender_id", "country_tag": "defender", "country_name": "defender_name"}), on="defender_id", how="left"))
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
        "attrition, levies included. Civilians: the people the game counts as lost to sieges and occupations; a country "
        "at several wars has them booked in each, so they count once per country. A save holds only the wars running on its date "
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
    return [("Soldiers killed (estimate)", _m(soldiers), f"levies {_m(levies)} of them" if levies >= 0.5 else "battle and attrition"),
            ("Civilians in sieges and occupations", _m(civilians), f"1337–{run.years[1]}"),
            ("War deaths, both", _m(total), f"{total / (total + disease) * 100:.0f}% of disease + war deaths" if disease + total else "")]


# World deaths in armed conflicts per 100,000 people a year, mean of each half century: Peter Brecke's Conflict Catalog
# via Our World in Data (https://ourworldindata.org/grapher/global-death-rate-in-violent-political-conflicts-over-the-long-run,
# CSV export, 2026-12-10). Soldiers and civilians, direct and indirect (disease, hunger) deaths together; thin before
# 1600 and outside Europe, so the early numbers are low bounds. No data before 1400.
HISTORY_RATE = {1400: 1.7, 1450: 1.5, 1500: 6.1, 1550: 4.0, 1600: 40.0, 1650: 8.7, 1700: 9.4, 1750: 12.1, 1800: 19.2}


def war_history_table(run: Any, figures: dict[str, Any], war: pl.DataFrame) -> str:
    """The run's war deaths per 100,000 people a year by half century next to the Conflict Catalog's."""
    if war.is_empty():
        return ""
    windows, people = figures["windows"], figures["people"]
    world = people.filter(pl.col("macro_region") == "world").select("snapshot_id", "people")
    frame = (windows.select("snapshot_id", "year", "years").join(world, on="snapshot_id")
             .join(war.select("snapshot_id", "soldiers", "civilians"), on="snapshot_id", how="left").fill_null(0.0)
             .with_columns(((pl.col("year") - pl.col("years") / 2) // 50 * 50).cast(pl.Int64).alias("half"),
                           (pl.col("people") * pl.col("years")).alias("py")))
    halves = (frame.group_by("half").agg(pl.col("soldiers").sum(), pl.col("civilians").sum(), pl.col("py").sum()).sort("half"))
    rows = []
    for half, soldiers, civilians, py in halves.iter_rows():
        if py <= 0:
            continue
        a, b = soldiers / py * 1e5, civilians / py * 1e5
        hist = HISTORY_RATE.get(half)
        rows.append(f"<tr><td>{half}–{half + 49}</td><td class=num>{a:.0f}</td><td class=num>{b:.0f}</td><td class=num>{a + b:.0f}</td>"
                    f"<td class=num>{'' if hist is None else f'{hist:g}'}</td>"
                    f"<td class=num>{'' if not hist else f'{(a + b) / hist:.0f}x'}</td></tr>")
    return ("<section class=card id=table-war-history><header><h3>War deaths per 100,000 people a year, against history</h3></header>"
            "<div class=table-wrap><table><thead><tr><th>Years</th><th class=num>Soldiers</th><th class=num>Civilians</th>"
            "<th class=num>Run, both</th><th class=num>History</th><th class=num>Run / history</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            "<p class=caption>Run: the estimate of the chart above against the world's people. History: deaths in armed "
            "conflicts in the whole world, Peter Brecke's Conflict Catalog as Our World in Data shows it, soldiers and "
            "civilians, deaths from war-borne disease and hunger included; it has no data before 1400 and its records are thin "
            "before 1600 and outside Europe, so its early numbers are low bounds. Its peak is 1600–1649 (the Thirty Years' War "
            "and the Ming–Qing transition).</p></section>")


def war_goal_label(run: Any, row: dict[str, Any]) -> str:
    """The casus belli as the game names it; rebels without one: revolt or civil war."""
    labels = getattr(run, "labels", None)
    cb = row.get("casus_belli")
    if cb:
        text = labels._text(cb) if labels is not None else None
        return text or cb.removeprefix("cb_").replace("_", " ").capitalize()
    if row.get("civil_war"):
        return "Civil war"
    if row.get("revolt"):
        return "Revolt"
    kind = row.get("goal_type") or row.get("goal")
    return kind.replace("_", " ").capitalize() if kind else "–"


def _name(run: Any, tag: object, name: object) -> str:
    labels = getattr(run, "labels", None)
    if labels is None:
        return str(name or tag or "?")
    return labels.country(tag, name) if (tag or name) else "?"


def largest_wars_table(run: Any) -> str:
    from prosper_or_perish_constructor.run_report_disease import _m

    wars: pl.DataFrame = getattr(run, "wars", pl.DataFrame())
    if wars is None or wars.is_empty():
        return ""
    last = (wars.sort("soldiers").unique("war_id", keep="last").sort("soldiers", descending=True).head(LARGEST))
    final_year = run.years[1]

    def year(v: float | None) -> str:
        return "–" if v is None else str(int(v))

    rows = []
    for r in last.iter_rows(named=True):
        end = year(r["end"]) if r["previous"] else ("running" if r["snapshot_id"] == run.snapshots["snapshot_id"][-1] else f"after {year_of(run, r['snapshot_id'])}")
        rows.append(f"<tr><td>{html.escape(_name(run, r.get('attacker'), r.get('attacker_name')))}</td>"
                    f"<td>{html.escape(_name(run, r.get('defender'), r.get('defender_name')))}</td>"
                    f"<td>{html.escape(war_goal_label(run, r))}</td>"
                    f"<td class=num>{year(r['start'])}</td><td class=num>{html.escape(end)}</td><td class=num>{_m(r['soldiers'])}</td>"
                    f"<td class=num>{_m(r['levies'])}</td><td class=num>{_m(r['civilians'])}</td></tr>")
    return (f"<section class=card id=table-wars><header><h3>The {LARGEST} wars that killed the most soldiers, as the saves saw "
            f"them, 1337–{final_year}</h3></header>"
            f"<div class=table-wrap><table><thead><tr><th>Attacker</th><th>Defender</th><th>Casus belli</th><th class=num>Start</th><th class=num>End</th>"
            f"<th class=num>Soldiers</th><th class=num>of them levies</th><th class=num>Civilians</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>"
            f"<p class=caption>Attacker: the country that declared the war; defender: the country it declared on (allies "
            f"not listed). Losses of both sides as the last save that held the war saw them; a war that went on after that "
            f"save lost more. Civilians: the game's sieges and occupations line; where a country fought several wars at "
            f"once its civilians stand in the war with the most. Wars that began and ended between two saves are not in "
            f"this table (they are in the estimate above).</p></section>")


def year_of(run: Any, snapshot_id: str) -> int:
    row = run.snapshots.filter(pl.col("snapshot_id") == snapshot_id)
    return int(row["year"][0]) if not row.is_empty() else 0
