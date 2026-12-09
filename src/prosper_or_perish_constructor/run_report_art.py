"""The run report's art section (on the knowledge and work page): the works of art of the world over the run.

Data: the dataset's `works_of_art` (engine table: every work the save knows, with its type, the location it stands in,
its quality 0..100, its creation date and, once it is gone, its destroyed date). A work stands at a save when it has no
destroyed date. Where: the location it stands in (its world region, the location's owner). New works: created after the
save before (the first save counts every work created since the game's start), destroyed likewise.

Charts: works standing by type and by world region, new and destroyed works per save interval by type, quality bands;
table: the countries holding the most works at each save.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import polars as pl

from prosper_or_perish_constructor.run_report_charts import _r, chart, land_region_expr, line_option, region_palette, titleize, view, xaxis

if TYPE_CHECKING:
    from pathlib import Path

    from prosper_or_perish_constructor.run_report import RunData

SECTION = "art"
TITLE = "Art"
LEAD = "The works of art of the world: how many stand, of which kind, where, how good, and who holds them."
GAME_START = 13370401
TOP_COUNTRIES = 30
QUALITY_BANDS = ((0, 20, "under 20"), (20, 40, "20 to 40"), (40, 60, "40 to 60"), (60, 80, "60 to 80"), (80, 1000, "80 and over"))
PALETTE = ("#2a78d6", "#e34948", "#eda100", "#1baf7a", "#e87ba4", "#4a3aa7", "#008300", "#a0522d", "#5fb8c4", "#eb6834",
           "#7d8b2a", "#9a9a96", "#c9a227", "#6b4c9a", "#b3b3ad")
QUALITY_COLOURS = ("#cde2fb", "#9ec5f4", "#3987e5", "#184f95", "#123055")


def _date_sort(text: object) -> int | None:
    if not isinstance(text, str) or not text:
        return None
    parts = text.split(".")
    try:
        y, m, d = int(parts[0]), int(parts[1]) if len(parts) > 1 else 1, int(parts[2]) if len(parts) > 2 else 1
    except ValueError:
        return None
    return y * 10000 + m * 100 + d


def load_art(run: RunData, dataset: Path) -> pl.DataFrame:
    """snapshot_id, type, quality, created, destroyed (date_sort ints), region, owner (country of the location)."""
    from prosper_or_perish_constructor.run_report_goods import _read

    frames = []
    for snap in run.snapshots["snapshot_id"].to_list():
        works = _read(dataset, "works_of_art", run.playthrough_id, snap, ["type", "location_id", "quality", "creation_date", "destroyed_date"])
        if works.is_empty():
            continue
        locations = _read(dataset, "locations", run.playthrough_id, snap, ["location_id", "owner_country_id", "macro_region", "super_region"])
        locations = locations.with_columns(pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit("other")).alias("region"))
        frames.append(works.join(locations.select("location_id", "region", pl.col("owner_country_id").cast(pl.Int64).alias("owner")), on="location_id", how="left")
                      .with_columns(pl.lit(snap).alias("snapshot_id"),
                                    pl.col("quality").cast(pl.Float64),
                                    pl.col("creation_date").map_elements(_date_sort, return_dtype=pl.Int64).alias("created"),
                                    pl.col("destroyed_date").map_elements(_date_sort, return_dtype=pl.Int64).alias("destroyed"))
                      .select("snapshot_id", "type", "quality", "created", "destroyed", "region", "owner"))
    return pl.concat(frames) if frames else pl.DataFrame()


def build_art_section(run: RunData, dataset: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(charts, tables) of the art section; empty when no save has the works of art."""
    art = load_art(run, dataset)
    if art.is_empty():
        return [], []
    x = xaxis(run)
    saves = x["snapshot_id"].to_list()
    xs = x["x"].to_list()
    have = set(art["snapshot_id"].unique().to_list())
    order = run.snapshots.sort("date_sort").select("snapshot_id", "date_sort")
    when = dict(order.iter_rows())
    labels = run.labels
    standing = art.filter(pl.col("destroyed").is_null())
    types = standing.group_by("type").len().sort("len", descending=True)["type"].to_list()
    type_name = {t: labels._text(t) or titleize(t) for t in types}
    colour = {t: PALETTE[i % len(PALETTE)] for i, t in enumerate(types)}

    def per_save(frame: pl.DataFrame, key: str, keys: list[str], value: pl.Expr = pl.len()) -> dict[str, list[float | None]]:
        grouped = frame.group_by("snapshot_id", key).agg(value.cast(pl.Float64).alias("v"))
        found = {(s, k): v for s, k, v in grouped.iter_rows()}
        return {k: [found.get((s, k), 0.0 if s in have else None) for s in saves] for k in keys}

    by_type = per_save(standing, "type", types)
    regions = region_palette(run)
    by_region = per_save(standing, "region", [k for k, _, _ in regions])
    quality = per_save(standing, "type", types, pl.col("quality").mean())
    world_quality = [None if s not in have else _r(standing.filter(pl.col("snapshot_id") == s)["quality"].mean()) for s in saves]
    stand_views = [
        view("By type", "count", line_option(xs, [{"name": type_name[t], "values": by_type[t], "color": colour[t]} for t in types], unit="count", stack=True)),
        view("By world region", "count", line_option(xs, [{"name": label, "values": by_region[k], "color": c} for k, label, c in regions
                                                         if any(v for v in by_region[k] if v)], unit="count", stack=True)),
        view("Mean quality", "num", line_option(xs, [{"name": "All works", "values": world_quality, "color": "#1d1d1b", "width": 3},
                                                     *[{"name": type_name[t], "values": quality[t], "color": colour[t], "width": 1.4} for t in types]],
                                                unit="num", y_min=None)),
    ]
    charts = [chart("art_standing", SECTION, "Works of art standing",
                    "Every work of art that stands at the save (made in the game or there from the start), stacked by kind and by the world "
                    "region of the location it stands in; mean quality is the game's 0 to 100 quality of the works standing.", stand_views, height=420)]

    # made and lost between one save and the one before
    made: dict[str, list[float | None]] = {t: [] for t in types}
    lost: dict[str, list[float | None]] = {t: [] for t in types}
    previous = GAME_START
    for s in saves:
        now = when[s]
        if s not in have:
            for t in types:
                made[t].append(None)
                lost[t].append(None)
            previous = now
            continue
        frame = art.filter(pl.col("snapshot_id") == s)
        new = frame.filter((pl.col("created") > previous) & (pl.col("created") <= now)).group_by("type").len()
        gone = frame.filter(pl.col("destroyed").is_not_null() & (pl.col("destroyed") > previous) & (pl.col("destroyed") <= now)).group_by("type").len()
        new_n, gone_n = dict(new.iter_rows()), dict(gone.iter_rows())
        for t in types:
            made[t].append(float(new_n.get(t, 0)))
            lost[t].append(float(gone_n.get(t, 0)))
        previous = now
    charts.append(chart("art_flow", SECTION, "Works made and lost",
                        "Works created since the save before (the first save: since the game's start) and works destroyed in the same span, "
                        "by kind. Saves are five years apart, so this is roughly works per five years.",
                        [view("Made", "count", line_option(xs, [{"name": type_name[t], "values": made[t], "color": colour[t]} for t in types], unit="count", stack=True)),
                         view("Lost", "count", line_option(xs, [{"name": type_name[t], "values": lost[t], "color": colour[t]} for t in types], unit="count", stack=True))],
                        height=380))

    banded = standing.with_columns(pl.col("quality").fill_null(0.0))
    band_values: dict[str, list[float | None]] = {}
    shares: dict[str, list[float | None]] = {}
    totals = per_save(standing, "type", types)
    total = [None if s not in have else sum(totals[t][i] or 0.0 for t in types) for i, s in enumerate(saves)]
    for low, high, label in QUALITY_BANDS:
        part = banded.filter((pl.col("quality") >= low) & (pl.col("quality") < high)).group_by("snapshot_id").len()
        found = dict(part.iter_rows())
        band_values[label] = [float(found.get(s, 0)) if s in have else None for s in saves]
        shares[label] = [None if total[i] in (None, 0) else 100.0 * band_values[label][i] / total[i] for i in range(len(saves))]
    charts.append(chart("art_quality", SECTION, "Quality of the works standing",
                        "The works standing at each save in bands of the game's quality (0 to 100): as counts and as shares of all works.",
                        [view("Works", "count", line_option(xs, [{"name": label, "values": band_values[label], "color": c}
                                                                 for (_, _, label), c in zip(QUALITY_BANDS, QUALITY_COLOURS)], unit="count", stack=True)),
                         view("Share", "pct", line_option(xs, [{"name": label, "values": shares[label], "color": c}
                                                               for (_, _, label), c in zip(QUALITY_BANDS, QUALITY_COLOURS)], unit="pct", stack=True, y_max=100.0))],
                        height=360))

    # the countries holding the most works (by the location's owner)
    names: dict[int, str] = {}
    from prosper_or_perish_constructor.run_report_goods import _read

    columns = [
        {"key": "country", "label": "Country", "kind": "text"},
        {"key": "works", "label": "Works", "kind": "num", "unit": "count"},
        {"key": "share", "label": "Share", "kind": "num", "unit": "pct", "title": "of all works standing"},
        {"key": "quality", "label": "Mean quality", "kind": "num", "unit": "num"},
        {"key": "best", "label": "Best", "kind": "num", "unit": "count", "title": "the highest quality it holds"},
        {"key": "top", "label": "Most of", "kind": "text", "title": "the kind it holds most of"},
    ]
    rows: list[list[list[Any]]] = []
    for i, s in enumerate(saves):
        if s not in have:
            rows.append([])
            continue
        meta = _read(dataset, "countries", run.playthrough_id, s, ["country_id", "country_tag", "country_name"])
        for cid, tag, name in meta.iter_rows():
            if cid is not None:
                names[int(cid)] = labels.country(tag, name)
        frame = standing.filter((pl.col("snapshot_id") == s) & pl.col("owner").is_not_null())
        held = (frame.group_by("owner").agg(pl.len().alias("n"), pl.col("quality").mean().alias("q"), pl.col("quality").max().alias("best"),
                                            pl.col("type").mode().first().alias("top"))
                .sort("n", descending=True).head(TOP_COUNTRIES))
        all_n = total[i] or 1.0
        rows.append([[names.get(int(o), str(o)), int(n), _r(100.0 * n / all_n), _r(q), _r(b), type_name.get(t, titleize(t or ""))]
                     for o, n, q, b, t in held.iter_rows()])
    tables = [{"key": "art_countries", "section": SECTION, "title": "Who holds the works",
               "caption": f"The {TOP_COUNTRIES} countries with the most works standing in their locations at each save; mean and best quality "
                          "of what they hold, and the kind they hold most of.",
               "columns": columns, "snapshots": x["label"].to_list(), "rows": rows, "sort": "works", "limit": TOP_COUNTRIES}]
    return charts, tables
