"""The run report's societal values page (`society.html`): how the countries' societal values spread and move.

Data: the dataset's `country_ai` table has one `sv_<left>_vs_<right>` column per societal value, country and save. The
value runs from -100 (the left pole, e.g. centralization) to +100 (the right pole, decentralization), as the game's
slider: France starts at +100 centralization_vs_decentralization (feudal, decentralized), Yuan at -60, Venice at +60
land_vs_naval (naval). Values outside -100..100 (the save writes -999 where a country has none) and missing columns
are null. Land owners only (a dead country keeps its row).

Per save (`save_society`, cached as parquet): one row per land owner with its people, locations, capital region, size
class and every value. The page (`build_society_data`): per scope (world, world regions by the capital, size classes by
locations) and value the 2.5 / 16 / 50 / 84 / 97.5 % quantiles over the countries, weighted by people and with every
country counting once (`society/summary.js`), the largest countries' own lines, and per save every country's values
(`society/<n>.js`, loaded for the distribution at the chosen save).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import numpy as np
import polars as pl

from prosper_or_perish_constructor.run_report_charts import land_region_expr, region_palette, titleize
from prosper_or_perish_constructor.run_report_data import write_data

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

CACHE_VERSION = "society-1"
PREFIX = "sv_"
QUANTILES = ((0.025, "q025"), (0.16, "q16"), (0.5, "q50"), (0.84, "q84"), (0.975, "q975"))
SIZES: tuple[tuple[str, str, int, int], ...] = (  # key, label, locations from, to
    ("s1", "1-3 locations", 1, 3), ("s2", "4-20 locations", 4, 20), ("s3", "21-100 locations", 21, 100), ("s4", "over 100 locations", 101, 10**9))
TOP_COUNTRIES = 20  # countries of each save with lines of their own (by people)
MIN_COUNTRIES = 3  # a scope needs at least this many countries with the value for a band
OTHER_REGION = "other"
# the order of the page: centralization first, then the rest by name
FIRST = "centralization_vs_decentralization"


def value_keys(columns: list[str]) -> list[str]:
    keys = sorted({c[len(PREFIX):] for c in columns if c.startswith(PREFIX) and "_vs_" in c})
    return sorted(keys, key=lambda k: (k != FIRST, k))


def size_class(locations: float | None) -> str | None:
    if not locations:
        return None
    return next((key for key, _, low, high in SIZES if low <= locations <= high), None)


def save_society(dataset: Path, playthrough: str, snapshot: str) -> pl.DataFrame | None:
    """country_id, tag, name, people, locations, region, size, and every value (null outside -100..100); land owners only."""
    from prosper_or_perish_constructor.run_report_goods import _read

    path = dataset / "tables" / "country_ai" / f"playthrough_id={playthrough}" / f"{snapshot}.parquet"
    if not path.is_file():
        return None
    keys = value_keys(list(pl.read_parquet_schema(path)))
    ai = _read(dataset, "country_ai", playthrough, snapshot, ["country_id", *[PREFIX + k for k in keys]])
    locations = _read(dataset, "locations", playthrough, snapshot, ["location_id", "owner_country_id", "total_population", "macro_region", "super_region"])
    if ai.is_empty() or locations.is_empty():
        return None
    locations = locations.with_columns(pl.when(land_region_expr()).then(pl.col("macro_region")).otherwise(pl.lit(OTHER_REGION)).alias("region"))
    owners = (locations.filter(pl.col("owner_country_id").is_not_null())
              .group_by(pl.col("owner_country_id").cast(pl.Int64).alias("country_id"))
              .agg(pl.col("total_population").cast(pl.Float64).fill_null(0.0).sum().alias("people"), pl.len().cast(pl.Float64).alias("locations")))
    meta = _read(dataset, "countries", playthrough, snapshot, ["country_id", "country_tag", "country_name", "capital"])
    capitals = locations.select(pl.col("location_id").cast(pl.Int64).alias("capital"), pl.col("region").alias("capital_region"))
    largest = (locations.filter(pl.col("owner_country_id").is_not_null()).sort("total_population", descending=True)
               .unique("owner_country_id", keep="first").select(pl.col("owner_country_id").cast(pl.Int64).alias("country_id"), pl.col("region").alias("largest_region")))
    values = ai.select(pl.col("country_id").cast(pl.Int64), *[
        pl.when(pl.col(PREFIX + k).cast(pl.Float64).is_between(-100.0, 100.0)).then(pl.col(PREFIX + k).cast(pl.Float64)).alias(k) for k in keys]
    ).unique("country_id")
    frame = (owners.join(values, on="country_id", how="inner")
             .join(meta.select(pl.col("country_id").cast(pl.Int64), pl.col("country_tag").alias("tag"), pl.col("country_name").alias("name"),
                               pl.col("capital").cast(pl.Int64)).unique("country_id"), on="country_id", how="left")
             .join(capitals, on="capital", how="left").join(largest, on="country_id", how="left")
             .with_columns(pl.coalesce("capital_region", "largest_region", pl.lit(OTHER_REGION)).alias("region")))
    frame = frame.with_columns(pl.col("locations").map_elements(size_class, return_dtype=pl.String).alias("size"))
    frame = frame.join(realm_measures(dataset, playthrough, snapshot, locations), on="country_id", how="left")
    return frame.select("country_id", "tag", "name", "people", "locations", "region", "size", *keys, *[m[0] for m in REALM])


# the state of the realms: id (column), label, unit, kind (band: quantiles; mean: one line), axis min, axis max
REALM: tuple[tuple[str, str, str, str, float | None, float | None], ...] = (
    ("m_stability", "Stability", "num", "band", -100.0, 100.0),
    ("m_prestige", "Prestige", "num", "band", 0.0, 100.0),
    ("m_government_power", "Government power", "num", "band", 0.0, 100.0),
    ("m_pi_balance", "Political influence a month", "num", "band", 0.0, None),
    ("m_ri_balance", "Religious influence a month", "num", "band", None, None),
    ("m_war_exhaustion", "War exhaustion", "num", "band", 0.0, None),
    ("m_control", "Control (people-weighted)", "pct", "band", 0.0, 100.0),
    ("m_control_low", "People at control under 25 %", "pct", "band", 0.0, 100.0),
    ("m_control_high", "People at control over 75 %", "pct", "band", 0.0, 100.0),
    ("m_treasury_months", "Treasury in months of income", "months", "band", 0.0, None),
    ("m_debt_months", "Debt in months of income", "months", "band", 0.0, None),
    ("m_deficit", "Countries in deficit", "pct", "mean", 0.0, 100.0),
    ("m_literacy", "Literacy (all people)", "pct", "band", 0.0, 100.0),
)
LOW_CONTROL, HIGH_CONTROL = 0.25, 0.75


def realm_measures(dataset: Path, playthrough: str, snapshot: str, locations: pl.DataFrame) -> pl.DataFrame:
    """country_id and the REALM columns: stability, prestige and government power (countries; government power is the
    government's own currency, legitimacy and its kin), the political and religious influence a country gains a month
    (country_ai pi_balance / ri_balance: the stocks saturate at their caps, so the balances say more), war exhaustion
    (null = none = 0), control (people-weighted over the owned locations, and the share of people under / over
    LOW_CONTROL / HIGH_CONTROL), treasury and debt in months of income, deficit (expense above income, 0 / 100), and the
    literacy of all people (size-weighted pops). Percent measures are 0..100."""
    from prosper_or_perish_constructor.run_report_goods import _read

    countries = _read(dataset, "countries", playthrough, snapshot, ["country_id", "stability", "prestige", "government_power"])
    ai = _read(dataset, "country_ai", playthrough, snapshot, ["country_id", "war_exhaustion", "gold", "income", "expense", "total_debt",
                                                               "pi_balance", "ri_balance"])
    owned = locations.filter(pl.col("owner_country_id").is_not_null())
    control = _read(dataset, "locations", playthrough, snapshot, ["location_id", "control"])
    places = owned.join(control.select(pl.col("location_id"), pl.col("control").cast(pl.Float64)), on="location_id", how="left").with_columns(
        pl.col("total_population").cast(pl.Float64).fill_null(0.0).alias("w"))
    by_control = places.filter(pl.col("control").is_not_null()).group_by(pl.col("owner_country_id").cast(pl.Int64).alias("country_id")).agg(
        ((pl.col("control") * pl.col("w")).sum() / pl.col("w").sum() * 100).alias("m_control"),
        (pl.col("w").filter(pl.col("control") < LOW_CONTROL).sum() / pl.col("w").sum() * 100).alias("m_control_low"),
        (pl.col("w").filter(pl.col("control") > HIGH_CONTROL).sum() / pl.col("w").sum() * 100).alias("m_control_high"))
    pops = _read(dataset, "population", playthrough, snapshot, ["location_id", "size", "literacy"])
    literacy = (pops.join(owned.select("location_id", pl.col("owner_country_id").cast(pl.Int64).alias("country_id")), on="location_id")
                .group_by("country_id").agg(((pl.col("size") * pl.col("literacy")).sum() / pl.col("size").sum()).alias("m_literacy")))
    num = lambda c: pl.col(c).cast(pl.Float64)  # noqa: E731
    income = num("income")
    money = ai.select(
        pl.col("country_id").cast(pl.Int64), num("war_exhaustion").fill_null(0.0).alias("m_war_exhaustion"),
        num("pi_balance").alias("m_pi_balance"), num("ri_balance").alias("m_ri_balance"),
        pl.when(income > 0).then(num("gold") / income).alias("m_treasury_months"),
        pl.when(income > 0).then(num("total_debt").fill_null(0.0) / income).alias("m_debt_months"),
        pl.when(income.is_not_null() & num("expense").is_not_null()).then(pl.when(num("expense") > income).then(100.0).otherwise(0.0)).alias("m_deficit"),
    ).unique("country_id")
    state = countries.select(pl.col("country_id").cast(pl.Int64), num("stability").alias("m_stability"), num("prestige").alias("m_prestige"),
                             num("government_power").alias("m_government_power")).unique("country_id")
    out = state.join(money, on="country_id", how="full", coalesce=True)
    for part in (by_control, literacy):
        out = out.join(part, on="country_id", how="full", coalesce=True)
    return out.select("country_id", *[pl.col(m[0]).cast(pl.Float64) if m[0] in out.columns else pl.lit(None, dtype=pl.Float64).alias(m[0]) for m in REALM])


def weighted_quantiles(values: np.ndarray, weights: np.ndarray) -> dict[str, float | None]:
    """The QUANTILES of values (NaN left out) by weights: the first value whose cumulative weight share reaches q."""
    ok = ~np.isnan(values) & (weights > 0)
    if ok.sum() < MIN_COUNTRIES:
        return {key: None for _, key in QUANTILES}
    v, w = values[ok], weights[ok]
    order = np.argsort(v, kind="stable")
    v, cum = v[order], np.cumsum(w[order]) / w.sum()
    return {key: float(v[min(int(np.searchsorted(cum, q - 1e-12)), len(v) - 1)]) for q, key in QUANTILES}


def _r(v: float | None) -> float | None:
    if v is None or not np.isfinite(v):
        return None
    return round(float(v), 1) if abs(v) >= 10 else float(f"{float(v):.3g}")


def build_society_data(run: RunData, dataset: Path, out: Path, *, cache: Path | None = None,
                       log: Callable[[str], None] = print) -> dict[str, Any] | None:
    started = time.perf_counter()
    (out / "society").mkdir(parents=True, exist_ok=True)
    snapshots = run.snapshots.select("snapshot_id", "year", "date").to_dicts()
    frames: list[pl.DataFrame | None] = []
    for snap in snapshots:
        target = cache / f"{snap['snapshot_id']}.{CACHE_VERSION}.parquet" if cache else None
        frame = None
        if target is not None and target.is_file():
            try:
                frame = pl.read_parquet(target)
            except (OSError, pl.exceptions.PolarsError):
                frame = None
        if frame is None:
            frame = save_society(dataset, run.playthrough_id, snap["snapshot_id"])
            if frame is not None and target is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                frame.write_parquet(target)
        frames.append(frame)
    if not any(f is not None and f.height for f in frames):
        return None
    slider_keys = value_keys([PREFIX + c for f in frames if f is not None for c in f.columns])
    kinds = {m[0]: m[3] for m in REALM}
    keys = [*slider_keys, *[m[0] for m in REALM]]
    palette = region_palette(run)
    scopes: list[dict[str, Any]] = [{"id": "world", "name": "World", "kind": "world"}]
    scopes += [{"id": f"r:{k}", "name": label, "kind": "region", "color": colour, "key": k} for k, label, colour in palette]
    scopes += [{"id": f"s:{k}", "name": label, "kind": "size", "key": k} for k, label, _, _ in SIZES]
    tops: list[list[int]] = []
    names: dict[int, tuple[Any, Any]] = {}
    for f in frames:
        top = f.sort("people", descending=True).head(TOP_COUNTRIES) if f is not None else None
        tops.append([] if top is None else top["country_id"].to_list())
        for cid, tag, name in ([] if top is None else top.select("country_id", "tag", "name").iter_rows()):
            names[cid] = (tag, name)
    known = sorted({c for t in tops for c in t})
    first_country = len(scopes)
    scopes += [{"id": f"c:{c}", "name": run.labels.country(*names[c]), "kind": "country"} for c in known]
    position = {s["id"]: i for i, s in enumerate(scopes)}
    count = len(snapshots)
    summary: dict[str, dict[str, Any]] = {}

    def put(scope: int, key: str, n: int, mode: str, qs: dict[str, float | None]) -> None:
        entry = summary.setdefault(str(scope), {}).setdefault(key, {}).setdefault(mode, {q: [None] * count for _, q in QUANTILES})
        for q, v in qs.items():
            entry[q][n] = _r(v)

    region_index = {s["key"]: i for i, s in enumerate(scopes) if s["kind"] == "region"}
    size_index = {s["key"]: i for i, s in enumerate(scopes) if s["kind"] == "size"}
    saves = []
    for n, (snap, f) in enumerate(zip(snapshots, frames)):
        name = f"society/{n:03d}.js"
        saves.append({"id": snap["snapshot_id"], "label": str(snap.get("year") or snap.get("date")), "date": snap.get("date"), "file": name,
                      "top": [position[f"c:{c}"] for c in tops[n]]})
        if f is None or not f.height:
            write_data(out, name, {"rows": []})
            continue
        people = f["people"].to_numpy().astype(float)
        regions = f["region"].to_list()
        sizes = f["size"].to_list()
        groups = [(0, np.ones(f.height, dtype=bool))]
        groups += [(i, np.array([r == k for r in regions])) for k, i in region_index.items()]
        groups += [(i, np.array([s == k for s in sizes])) for k, i in size_index.items()]
        for key in keys:
            values = f[key].cast(pl.Float64).fill_null(np.nan).to_numpy() if key in f.columns else np.full(f.height, np.nan)
            for scope, mask in groups:
                if not mask.any():
                    continue
                if kinds.get(key) == "mean":  # a yes / no per country: the share, one line
                    for mode, weights in (("w", people[mask]), ("n", np.ones(int(mask.sum())))):
                        ok = ~np.isnan(values[mask]) & (weights > 0)
                        share = float((values[mask][ok] * weights[ok]).sum() / weights[ok].sum()) if ok.sum() >= MIN_COUNTRIES else None
                        entry = summary.setdefault(str(scope), {}).setdefault(key, {}).setdefault(mode, {"mean": [None] * count})
                        entry["mean"][n] = _r(share)
                    continue
                put(scope, key, n, "w", weighted_quantiles(values[mask], people[mask]))
                put(scope, key, n, "n", weighted_quantiles(values[mask], np.ones(int(mask.sum()))))
        for row in f.filter(pl.col("country_id").is_in(known)).iter_rows(named=True):
            entry = summary.setdefault(str(position[f"c:{row['country_id']}"]), {})
            for key in keys:
                entry.setdefault(key, {"own": [None] * count})["own"][n] = _r(row.get(key))
        region_of = {k: i for k, i in region_index.items()}
        write_data(out, name, {"rows": [
            [position.get(f"c:{r['country_id']}", -1), _r(r["people"]), region_of.get(r["region"], -1), size_index.get(r["size"] or "", -1),
             *[_r(r.get(k)) for k in keys]] for r in f.iter_rows(named=True)]})
    write_data(out, "society/summary.js", summary)
    labels = run.labels

    def poles(key: str) -> tuple[str, str]:
        """The slider's two ends from the game's own name of the whole value ("Land vs Naval"). Never look a pole's word
        up by itself: "naval" is also the key of the good Naval Supplies (2026-11-28, the page read "Land vs Naval
        Supplies")."""
        name = labels._text(key) or ""
        if " vs " in name:
            left, right = name.split(" vs ", 1)
            return left.strip(), right.strip()
        left, right = key.split("_vs_", 1)
        return titleize(left), titleize(right)

    values_meta = []
    for key in slider_keys:
        left, right = poles(key)
        values_meta.append({"id": key, "block": "values", "kind": "band", "min": -100, "max": 100, "unit": "num",
                            "left": left, "right": right, "name": f"{left} vs {right}"})
    for key, label, unit, kind, low, high in REALM:
        values_meta.append({"id": key, "block": "realm", "kind": kind, "min": low, "max": high, "unit": unit, "name": label})
    log(f"society page: {count} saves, {len(keys)} values, {len(known)} countries, {time.perf_counter() - started:.1f}s")
    return {"run": run.name, "years": list(run.years), "saves": saves, "scopes": scopes, "values": values_meta,
            "quantiles": [{"id": key, "q": q} for q, key in QUANTILES], "firstCountry": first_country, "minCountries": MIN_COUNTRIES}


def write_society_page(run: RunData, out: Path, *, dataset: Path, cache: Path | None = None, log: Callable[[str], None] = print) -> Path | None:
    built = build_society_data(run, dataset, out, cache=cache, log=log)
    if built is None:
        log("society page: no societal values in the dataset; skipped")
        return None
    write_data(out, "society/index.js", built)
    from prosper_or_perish_constructor.run_report_society_page import society_page_html

    path = out / "society.html"
    path.write_text(society_page_html(run.name, run.years), encoding="utf-8")
    return path
