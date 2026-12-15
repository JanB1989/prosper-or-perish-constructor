"""Benchmarks for observer runs: bands where the run's numbers should roughly be (config/run_benchmarks.toml).

`load_benchmarks` reads and checks the file, `run_measures` computes what the benchmarks apply to from a run,
`evaluate` gives one benchmark's status (inside, below, above, mixed: by how much and in which years it leaves the band).
The run report draws the bands behind its charts and lists `evaluate_all`'s rows in the main page's Benchmarks panel
and in report.json; a later check can call `evaluate_all` on any run.

Measures:
- world_population: the people of every location, in millions, per save;
- world_literacy: all people's literacy (size-weighted pop literacy, 0..1) per save (the knowledge page's figure);
- recovery_year:<macro_region|super_region>:<key>: the first save after 1348 at which the area's people reach the last
  save before 1348 again (the area as the locations' region; colonised land counts as it fills);
- plague_loss:world or plague_loss:<macro_region|super_region>:<key>: 1 - the lowest save from 1348 to PLAGUE_END over the
  last save before 1348;
- disease_deaths:<disease|all>:<area>:<from>:<to>: deaths from the disease in millions, summed over the windows between
  saves that end after <from> and before <to> + 1 (the save's outbreak records, run_report_disease); <area> is world or
  <macro_region|super_region>:<key>, a country's deaths going to the regions by where its people live;
- disease_share:<disease|all>:<area>:<from>:<to>: the same deaths over the area's people at the last save at or before <from>;
- trade_glut_share:<country|burgher>: the share of that trade's value landing in markets that already hold a glut of the
  good, per save; trade_against_price:<country|burgher>: the share in goods whose importers are cheaper than their
  exporters (run_report_trade).

A benchmark's `group` is the topic the main page lists it under (GROUPS by measure unless the file names one).
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl

BENCHMARKS = Path("config/run_benchmarks.toml")
PLAGUE_START = 1348.0  # the last save before this year is the pre-plague level
PLAGUE_END = 1362.0  # the trough is looked for until here (the first two waves)
MEASURES = ("world_population", "world_literacy", "recovery_year", "plague_loss", "output_index", "output_per_head_index",
            "tax_index", "tax_per_head_index", "disease_deaths", "disease_share", "trade_glut_share", "trade_against_price")
# measure -> the main page's topic
GROUPS = {"world_population": "People", "world_literacy": "Knowledge", "recovery_year": "Plague and disease",
          "plague_loss": "Plague and disease", "disease_deaths": "Plague and disease", "disease_share": "Plague and disease",
          "output_index": "Economy", "output_per_head_index": "Economy", "tax_index": "Economy", "tax_per_head_index": "Economy",
          "trade_glut_share": "Trade", "trade_against_price": "Trade"}
DISEASE_MEASURES = ("disease_deaths", "disease_share")
ECONOMY = ("output_index", "output_per_head_index", "tax_index", "tax_per_head_index")


@dataclass
class Benchmark:
    id: str
    title: str
    measure: str
    unit: str
    note: str
    sources: list[str]
    points: list[tuple[float, float, float]] = field(default_factory=list)  # (year, low, high), a band over time
    low: float | None = None  # a single value
    high: float | None = None
    show: bool = True  # false: kept in the file, left off the report (panel and chart)
    group: str = ""  # the main page's topic

    @property
    def banded(self) -> bool:
        return bool(self.points)

    def band(self, year: float) -> tuple[float, float] | None:
        """The band at a year (linear between the points); None outside the points' years. The last point holds for
        the whole of its year: a run's last save is dated 1 April 1837, a little after the point 1837."""
        pts = self.points
        if not pts or year < pts[0][0] or year >= pts[-1][0] + 1:
            return None
        if year > pts[-1][0]:
            return pts[-1][1], pts[-1][2]
        for (y0, l0, h0), (y1, l1, h1) in zip(pts, pts[1:]):
            if y0 <= year <= y1:
                f = 0.0 if y1 == y0 else (year - y0) / (y1 - y0)
                return l0 + f * (l1 - l0), h0 + f * (h1 - h0)
        return pts[-1][1], pts[-1][2]


class BenchmarkError(ValueError):
    pass


def load_benchmarks(repo: Path, path: Path | None = None) -> list[Benchmark]:
    """The benchmark file, checked: ids unique, a known measure, sources, years ascending, low <= high."""
    path = path or repo / BENCHMARKS
    if not path.is_file():
        return []
    raw = tomllib.loads(path.read_text(encoding="utf-8")).get("benchmark", [])
    out, seen, problems = [], set(), []
    for entry in raw:
        key = str(entry.get("id") or "")
        where = f"benchmark {key or '?'}"
        for name in ("id", "title", "measure", "unit", "note"):
            if not entry.get(name):
                problems.append(f"{where}: no {name}")
        if key in seen:
            problems.append(f"{where}: id used twice")
        seen.add(key)
        if str(entry.get("measure", "")).split(":")[0] not in MEASURES:
            problems.append(f"{where}: unknown measure {entry.get('measure')!r}")
        sources = [str(s) for s in entry.get("sources") or [] if str(s).strip()]
        if not sources:
            problems.append(f"{where}: no sources")
        points = [tuple(float(v) for v in p) for p in entry.get("points") or []]
        if any(len(p) != 3 for p in points):
            problems.append(f"{where}: a point is not [year, low, high]")
            points = []
        if points and any(b[0] <= a[0] for a, b in zip(points, points[1:])):
            problems.append(f"{where}: years not ascending")
        if any(p[1] > p[2] for p in points):
            problems.append(f"{where}: low above high")
        low, high = entry.get("low"), entry.get("high")
        if not points and (low is None or high is None):
            problems.append(f"{where}: neither points nor low / high")
        if low is not None and high is not None and float(low) > float(high):
            problems.append(f"{where}: low above high")
        out.append(Benchmark(key, str(entry.get("title", "")), str(entry.get("measure", "")), str(entry.get("unit", "")),
                             str(entry.get("note", "")), sources, points,  # type: ignore[arg-type]
                             None if low is None else float(low), None if high is None else float(high),
                             bool(entry.get("show", True)),
                             str(entry.get("group") or GROUPS.get(str(entry.get("measure", "")).split(":")[0], "Other"))))
    if problems:
        raise BenchmarkError("run benchmarks:\n" + "\n".join(f"- {p}" for p in problems))
    return out


# --------------------------------------------------------------------------------------------------------
# measures


def _area(frame: pl.DataFrame, spec: list[str]) -> pl.DataFrame:
    if spec[0] == "world":
        return frame
    kind, key = spec[0], spec[1]
    return frame.filter(pl.col(kind) == key)


def area_population(locations: pl.DataFrame, xs: dict[str, float], spec: list[str]) -> list[tuple[float, float]]:
    """(year, people in thousands) per save of an area, in save order."""
    rows = _area(locations, spec).group_by("snapshot_id").agg(pl.col("total_population").sum())
    return sorted((xs[s], float(v)) for s, v in rows.iter_rows() if s in xs)


def recovery_year(series: list[tuple[float, float]], start: float = PLAGUE_START) -> tuple[float | None, float | None]:
    """(year, level): the first save after `start` at which the series is back at its last value before `start`;
    year None if never (level is the pre-plague value, None when no save is before `start`)."""
    before = [v for x, v in series if x < start]
    if not before:
        return None, None
    level = before[-1]
    fallen = False
    for x, v in series:
        if x < start:
            continue
        if v < level:
            fallen = True
        elif fallen:
            return x, level
    return None, level


def plague_loss(series: list[tuple[float, float]], start: float = PLAGUE_START, end: float = PLAGUE_END) -> float | None:
    before = [v for x, v in series if x < start]
    during = [v for x, v in series if start <= x <= end]
    if not before or not during or not before[-1]:
        return None
    return 1.0 - min(during) / before[-1]


def economy_series(market_goods: pl.DataFrame, locations: pl.DataFrame, xs: dict[str, float]) -> dict[str, list[tuple[float, float]]]:
    """The economy as an index, the first save = 1 (no gold amounts: the game's units have no meaning outside it):
    output_index = every market's production of every real good x its default price (constant prices; the mod's
    bookkeeping goods left out), tax_index = the locations' possible tax (nominal, a cross-check), each also per head."""
    from prosper_or_perish_constructor.run_report_charts import COUNTED_GOODS

    if market_goods.is_empty() or locations.is_empty():
        return {}
    output = (market_goods.filter(pl.col("good_id").is_in(sorted(COUNTED_GOODS)) & (pl.col("default_price") > 0))
              .group_by("snapshot_id").agg((pl.col("production").fill_null(0.0) * pl.col("default_price")).sum().alias("output")))
    people = locations.group_by("snapshot_id").agg(pl.col("total_population").sum().alias("people"),
                                                   pl.col("possible_tax").fill_null(0.0).sum().alias("tax"))
    rows = sorted((xs[s], o, p, t) for s, o, p, t in output.join(people, on="snapshot_id").select("snapshot_id", "output", "people", "tax").iter_rows()
                  if s in xs and p)
    if not rows or not rows[0][1] or not rows[0][3]:
        return {}
    _, o0, p0, t0 = rows[0]
    return {
        "output_index": [(x, o / o0) for x, o, _, _ in rows],
        "output_per_head_index": [(x, (o / p) / (o0 / p0)) for x, o, p, _ in rows],
        "tax_index": [(x, t / t0) for x, _, _, t in rows],
        "tax_per_head_index": [(x, (t / p) / (t0 / p0)) for x, _, p, t in rows],
    }


def disease_measure(spec: str, disease: pl.DataFrame | None, locations: pl.DataFrame, xs: dict[str, float]) -> float | None:
    """One disease_deaths / disease_share measure (see the module doc); None without deaths records in the window."""
    parts = spec.split(":")
    if len(parts) < 5 or disease is None or disease.is_empty():
        return None
    kind, which = parts[0], parts[1]
    area, rest = (["world"], parts[3:]) if parts[2] == "world" else (parts[2:4], parts[4:])
    if len(rest) != 2:
        return None
    start, end = float(rest[0]), float(rest[1])
    saves = {s for s, x in xs.items() if start < x < end + 1}
    rows = disease.filter(pl.col("snapshot_id").is_in(sorted(saves)))
    if rows.is_empty():
        return None
    if which != "all":
        rows = rows.filter(pl.col("disease") == which)
    deaths = float(_area(rows, area)["deaths"].sum())  # k people
    if kind == "disease_deaths":
        return deaths / 1000
    before = [(x, v) for x, v in area_population(locations, xs, area) if x <= start]
    return deaths / before[-1][1] if before and before[-1][1] else None


def run_measures(locations: pl.DataFrame, xs: dict[str, float], literacy: list[tuple[float, float | None]] | None,
                 economy: dict[str, list[tuple[float, float]]] | None = None, *, disease: pl.DataFrame | None = None,
                 specs: list[str] | None = None) -> dict[str, Any]:
    """measure -> {"series": [(year, value)]} or {"value": v, "last": last year of the run}. locations: snapshot_id,
    total_population (thousands), macro_region, super_region; literacy: (year, all people's literacy 0..100);
    disease: run_report_disease.window_deaths; specs: the benchmarks' measures (the disease ones are computed per spec)."""
    out: dict[str, Any] = {}
    world = area_population(locations, xs, ["world"])
    out["world_population"] = {"series": [(x, v / 1000) for x, v in world]}
    if literacy:
        out["world_literacy"] = {"series": [(x, v / 100) for x, v in literacy if v is not None]}
    last = max(xs.values()) if xs else None
    for kind in ("macro_region", "super_region"):
        for key in locations[kind].drop_nulls().unique().to_list() if kind in locations.columns else []:
            series = area_population(locations, xs, [kind, key])
            year, _ = recovery_year(series)
            out[f"recovery_year:{kind}:{key}"] = {"value": year, "last": last}
            out[f"plague_loss:{kind}:{key}"] = {"value": plague_loss(series), "last": last}
    out["plague_loss:world"] = {"value": plague_loss(world), "last": last}
    for key, series in (economy or {}).items():
        out[key] = {"series": series}
    for spec in specs or []:
        if spec.split(":")[0] in DISEASE_MEASURES:
            out[spec] = {"value": disease_measure(spec, disease, locations, xs), "last": last}
    return out


# --------------------------------------------------------------------------------------------------------
# evaluation


def _fmt(value: float | None, unit: str) -> str:
    if value is None:
        return "–"
    if unit == "year":
        return f"{value:.0f}"
    if "share" in unit:
        return f"{value * 100:.1f} %"
    if unit == "million people":
        return f"{value:.1f} M"
    if unit.startswith("index"):
        return f"{value:.2f}×"
    return f"{value:,.0f}"


def _ranges(years: list[float]) -> str:
    return f"{years[0]:.0f}" if years[0] == years[-1] else f"{years[0]:.0f}-{years[-1]:.0f}"


def evaluate(benchmark: Benchmark, measure: dict[str, Any] | None) -> dict[str, Any]:
    """One row: id, title, unit, status (inside / below / above / mixed / not reached / no data), value, band, worst
    (relative distance to the band, below < 0), outside [[from, to, side]], summary."""
    row: dict[str, Any] = {"id": benchmark.id, "title": benchmark.title, "group": benchmark.group, "unit": benchmark.unit, "note": benchmark.note,
                           "sources": benchmark.sources, "status": "no data", "value": None, "worst": None, "outside": []}
    if benchmark.banded:
        row["band"] = " · ".join(f"{y:.0f}: {_fmt(lo, benchmark.unit)}-{_fmt(hi, benchmark.unit)}" for y, lo, hi in benchmark.points)
        series = (measure or {}).get("series") or []
        checked = [(x, v, benchmark.band(x)) for x, v in series if benchmark.band(x) is not None]
        if not checked:
            row["summary"] = "no saves in the band's years"
            return row
        sides: list[tuple[float, str, float]] = []
        for x, v, (lo, hi) in checked:
            if v < lo:
                sides.append((x, "below", (v - lo) / lo if lo else -1.0))
            elif v > hi:
                sides.append((x, "above", (v - hi) / hi if hi else 1.0))
            else:
                sides.append((x, "inside", 0.0))
        row["value"] = checked[-1][1]
        row["last_year"] = checked[-1][0]
        row["band_now"] = list(checked[-1][2])
        row["track"] = [[x, v, lo, hi] for x, v, (lo, hi) in checked]  # the panel's sparkline
        runs: list[list[Any]] = []  # [from, to, side, index of the last save]
        for i, (x, side, _) in enumerate(sides):
            if side == "inside":
                continue
            if runs and runs[-1][2] == side and runs[-1][3] == i - 1:
                runs[-1][1], runs[-1][3] = x, i
            else:
                runs.append([x, x, side, i])
        row["outside"] = [[a, b, side] for a, b, side, _ in runs]
        off = [s for s in sides if s[1] != "inside"]
        found = {s[1] for s in off}
        row["status"] = "inside" if not off else (found.pop() if len(found) == 1 else "mixed")
        if off:
            worst = max(off, key=lambda s: abs(s[2]))
            row["worst"] = worst[2]
            parts = [f"{side} {_ranges([a, b])}" for a, b, side in row["outside"]]
            row["summary"] = (f"{', '.join(parts)}; at most {abs(worst[2]) * 100:.0f} % {worst[1]} the band ({worst[0]:.0f})")
        else:
            row["summary"] = f"inside at all {len(sides)} saves"
        return row
    row["band"] = f"{_fmt(benchmark.low, benchmark.unit)}-{_fmt(benchmark.high, benchmark.unit)}"
    row["band_now"] = [benchmark.low, benchmark.high]
    value = (measure or {}).get("value")
    if measure is None:
        row["summary"] = "the run has no such measure"
        return row
    if value is None:
        last = measure.get("last")
        if benchmark.unit == "year" and last is not None and benchmark.high is not None and last > benchmark.high:
            row["status"], row["summary"] = "not reached", f"not reached by {last:.0f}, the band ends {benchmark.high:.0f}"
            row["worst"] = (last - benchmark.high) / max(1.0, benchmark.high - (benchmark.low or 0.0))
        else:
            row["summary"] = "not reached yet" if benchmark.unit == "year" else "no saves in the window"
        return row
    row["value"] = value
    low, high = benchmark.low, benchmark.high
    if low is not None and value < low:
        row["status"] = "below"
        row["worst"] = (value - low) / abs(low) if low else -1.0
        row["summary"] = (f"{low - value:.0f} years before the band" if benchmark.unit == "year"
                          else f"{_fmt(value, benchmark.unit)}, {_fmt(low - value, benchmark.unit)} below the band")
    elif high is not None and value > high:
        row["status"] = "above"
        row["worst"] = (value - high) / abs(high) if high else 1.0
        row["summary"] = (f"{value - high:.0f} years after the band" if benchmark.unit == "year"
                          else f"{_fmt(value, benchmark.unit)}, {_fmt(value - high, benchmark.unit)} above the band")
    else:
        row["status"], row["summary"] = "inside", f"{_fmt(value, benchmark.unit)}, inside"
    return row


def evaluate_all(benchmarks: list[Benchmark], measures: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for b in benchmarks:
        row = evaluate(b, measures.get(b.measure))
        row["display_value"] = _fmt(row["value"], b.unit)
        rows.append(row)
    return rows


def band_values(benchmark: Benchmark, years: list[float]) -> tuple[list[float | None], list[float | None]]:
    """The band's low and high at each year (None outside the band's years)."""
    lows, highs = [], []
    for x in years:
        band = benchmark.band(x)
        lows.append(None if band is None else band[0])
        highs.append(None if band is None else band[1])
    return lows, highs
