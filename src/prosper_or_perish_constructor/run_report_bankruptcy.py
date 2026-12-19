"""The run report's bankruptcy section (on the budget page): how many countries went bankrupt, how much debt they
carried, and the debt of the world.

Data, from the dataset tables of a run (one lazy scan each, no per-save work):
- `country_ai.bankrupt`: the start date of a country's current or last bankruptcy. The field stays after the bankruptcy
  ends and on countries that are gone, so one declaration is one distinct (country, date); dates before the game's start
  come from the setup and do not count.
- A bankruptcy lasts 60 months and a country often declares the next one on the day it ends. A declaration that follows
  the same country's previous one within `CHAIN_MONTHS` is the same episode going on; the others open a new episode.
- `country_ai.total_debt` = `country_budget.bond_debt + estate_debt + foreign_debt`. The save does not hold the debt a
  bankruptcy wiped, so the size of a bankruptcy is the debt the country carried at the last save before it declared.

A declaration belongs to the save that follows it: the point of a save is the window since the save before (five years
in an observer run; the first window starts with the game).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl

from prosper_or_perish_constructor.run_report_charts import _series, chart, line_option, view, xaxis

if TYPE_CHECKING:
    from pathlib import Path

    from prosper_or_perish_constructor.run_report import RunData

SECTION = "bankruptcies"
PAGE = "budget.html"
TITLE = "Bankruptcies and debt"
LEAD = "How many countries went bankrupt between two saves, how much debt they carried, and the debt of all countries."
GAME_START = 13370401  # date_sort of the game's first day
BANKRUPTCY_MONTHS = 60  # how long a bankruptcy lasts
CHAIN_MONTHS = 62  # a declaration this soon after the country's previous one is the same episode
DEBTS = (("bond_debt", "Bonds", "#2a78d6"), ("estate_debt", "Loans from the estates", "#eda100"),
         ("foreign_debt", "Loans from abroad", "#e34948"))
DECLARED_COLOUR, EPISODE_COLOUR, IN_DEBT_COLOUR = "#9a9a96", "#e34948", "#2a78d6"
WINDOW_SUMS = ("declarations", "episodes", *(k for k, _, _ in DEBTS))


def _scan(dataset: Path, table: str, playthrough: str, columns: list[str]) -> pl.LazyFrame | None:
    files = sorted((dataset / "tables" / table / f"playthrough_id={playthrough}").glob("*.parquet"))
    if not files:
        return None
    return pl.scan_parquet([str(f) for f in files], missing_columns="insert", extra_columns="ignore").select(columns)


def _date_parts(column: str) -> tuple[pl.Expr, pl.Expr, pl.Expr]:
    parts = pl.col(column).str.split(".")
    return tuple(parts.list.get(i, null_on_oob=True).cast(pl.Int64, strict=False) for i in range(3))  # type: ignore[return-value]


def country_debts(dataset: Path, playthrough: str) -> pl.DataFrame | None:
    """Every country of every save: snapshot_id, country_id, date_sort, bankrupt, the three kinds of debt, total_debt and
    `alive` (it owns land; true where the run has no country table). None without the `country_ai` table."""
    ai = _scan(dataset, "country_ai", playthrough, ["snapshot_id", "country_id", "date_sort", "bankrupt", "total_debt"])
    if ai is None:
        return None
    keys = ["snapshot_id", "country_id"]
    budget = _scan(dataset, "country_budget", playthrough, [*keys, *(k for k, _, _ in DEBTS)])
    countries = _scan(dataset, "countries", playthrough, [*keys, "owned_locations_count"])
    frame = ai.with_columns(pl.col("bankrupt").cast(pl.String), pl.col("total_debt").cast(pl.Float64).fill_null(0.0))
    frame = frame.join(budget, on=keys, how="left") if budget is not None else frame.with_columns(
        *(pl.lit(None, dtype=pl.Float64).alias(k) for k, _, _ in DEBTS))
    frame = frame.join(countries, on=keys, how="left") if countries is not None else frame.with_columns(
        pl.lit(1, dtype=pl.Int64).alias("owned_locations_count"))
    return frame.with_columns(*(pl.col(k).cast(pl.Float64).fill_null(0.0) for k, _, _ in DEBTS),
                              (pl.col("owned_locations_count").fill_null(0) > 0).alias("alive")).drop("owned_locations_count").collect()


def declarations(rows: pl.DataFrame) -> pl.DataFrame:
    """One row per bankruptcy declared in the game: country_id, bankrupt, b_sort, new_episode, and the country's debts at
    the last save before the declaration (0 when no save comes before it)."""
    year, month, day = _date_parts("bankrupt")
    found = (
        rows.filter(pl.col("bankrupt").is_not_null()).select("country_id", "bankrupt").unique()
        .with_columns((year * 10000 + month * 100 + day).alias("b_sort"), (year * 12 + month).alias("b_month"))
        .filter(pl.col("b_sort") >= GAME_START)
        .sort("country_id", "b_sort")
        .with_columns((pl.col("b_month") - pl.col("b_month").shift(1).over("country_id")).alias("gap"))
        .with_columns((pl.col("gap").is_null() | (pl.col("gap") > CHAIN_MONTHS)).alias("new_episode"))
    )
    before = rows.select("country_id", "date_sort", *(k for k, _, _ in DEBTS)).sort("date_sort")
    return (
        found.sort("b_sort")
        .join_asof(before, left_on="b_sort", right_on="date_sort", by="country_id", strategy="backward", allow_exact_matches=False,
                   check_sortedness=False)
        .with_columns(*(pl.col(k).fill_null(0.0) for k, _, _ in DEBTS))
        .select("country_id", "bankrupt", "b_sort", "new_episode", *(k for k, _, _ in DEBTS))
    )


def by_window(found: pl.DataFrame, saves: pl.DataFrame) -> pl.DataFrame:
    """Per save (snapshot_id, date_sort) the declarations since the save before: declarations, episodes (new ones) and the
    debts the declaring countries carried. Declarations after the last save are left out."""
    saves = saves.select("snapshot_id", "date_sort").sort("date_sort")
    sums = (
        found.sort("b_sort")
        .join_asof(saves, left_on="b_sort", right_on="date_sort", strategy="forward")
        .filter(pl.col("snapshot_id").is_not_null())
        .group_by("snapshot_id")
        .agg(pl.len().alias("declarations"), pl.col("new_episode").sum().alias("episodes"), *(pl.col(k).sum() for k, _, _ in DEBTS))
    )
    return saves.join(sums, on="snapshot_id", how="left").with_columns(pl.col(WINDOW_SUMS).fill_null(0).cast(pl.Float64))


def by_save(rows: pl.DataFrame) -> pl.DataFrame:
    """Per save, over the countries that own land: the three kinds of debt, the countries that owe anything (`in_debt`)
    and those in a bankruptcy on the day of the save (`bankrupt_now`)."""
    year, month, _ = _date_parts("bankrupt")
    save_month = (pl.col("date_sort") // 10000) * 12 + (pl.col("date_sort") // 100) % 100
    age = save_month - (year * 12 + month)
    return rows.group_by("snapshot_id").agg(
        *(pl.col(k).filter(pl.col("alive")).sum() for k, _, _ in DEBTS),
        (pl.col("alive") & (pl.col("total_debt") > 0)).sum().alias("in_debt"),
        (pl.col("alive") & age.is_between(0, BANKRUPTCY_MONTHS - 1)).fill_null(False).sum().alias("bankrupt_now"),
    )


def bankruptcy_figures(run: RunData, dataset: Path) -> dict[str, Any] | None:
    """The section's series, aligned with the saves of the run; None when the run has no country finances."""
    rows = country_debts(dataset, run.playthrough_id)
    if rows is None or rows.is_empty():
        return None
    x = xaxis(run)
    windows = x.select("snapshot_id").join(by_window(declarations(rows), x), on="snapshot_id", how="left")
    saves = x.select("snapshot_id").join(by_save(rows), on="snapshot_id", how="left")
    return {"x": x, "windows": {c: windows[c].to_list() for c in WINDOW_SUMS},
            "saves": {c: saves[c].to_list() for c in (*(k for k, _, _ in DEBTS), "in_debt", "bankrupt_now")}}


def build_bankruptcy_section(run: RunData, dataset: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(charts, tables) of the bankruptcy section; empty when the run has no country finances."""
    fig = bankruptcy_figures(run, dataset)
    if fig is None:
        return [], []
    xs = fig["x"]["x"].to_list()
    w, s = fig["windows"], fig["saves"]
    charts = [chart(
        "bankruptcies", SECTION, "Bankruptcies and debt",
        "Bankruptcies: every point counts the time since the save before it. Declared: countries that declared a bankruptcy. A "
        "bankruptcy lasts five years and many countries declare the next one the day it ends; new bankruptcies leaves those "
        "follow-ups out. Debt of the bankrupt: what the countries that declared owed at the last save before they did, so a large "
        "country counts for more than a village state. It misses debt taken up after that save, and the save does not say how much "
        "a bankruptcy cancelled. World debt: what all countries owe at each save, by lender. Countries: those that owe anything, "
        "and those in a bankruptcy on the day of the save. A save keeps only each country's latest bankruptcy, so one that began "
        "and was replaced between two saves is not seen.",
        [view("Bankruptcies", "count", line_option(xs, [
            _series("Declared", w["declarations"], DECLARED_COLOUR),
            _series("New bankruptcies", w["episodes"], EPISODE_COLOUR, width=3)], unit="count")),
         view("Debt of the bankrupt", "gold", line_option(xs, [_series(label, w[k], colour) for k, label, colour in DEBTS],
                                                         unit="gold", stack=True)),
         view("World debt", "gold", line_option(xs, [_series(label, s[k], colour) for k, label, colour in DEBTS], unit="gold", stack=True)),
         view("Countries", "count", line_option(xs, [
             _series("In debt", s["in_debt"], IN_DEBT_COLOUR),
             _series("In a bankruptcy", s["bankrupt_now"], EPISODE_COLOUR)], unit="count"))],
        height=400)]
    return charts, []
