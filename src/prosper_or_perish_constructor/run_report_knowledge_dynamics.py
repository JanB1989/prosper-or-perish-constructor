"""How fast things change on the knowledge and work page: shortages and surpluses of a class followed over the saves,
and the literacy that follows a new school level (an event study). Both read the per-location table `locs` that
`run_report_knowledge.save_knowledge` caches per save, and are drawn for the world and the world regions only (per
country the samples are too small and owners change).

Shortages (`cohort_curves`): a location has a shortage of a class at a save when its unfilled jobs of the class minus
its idle people of the class are at least SHARE of the class's jobs there and at least MIN_PEOPLE; it counts once, at
the save it starts (no shortage at the save before). Its size is that gap. N years later the gap left (unfilled - idle,
at least 0, at most the starting gap) over the starting gap is what is still open; the curve is the gap-weighted mean
over all starts, with weighted quartiles. Jobs and people change in the meantime: the curve follows the remaining gap,
not the original jobs. A surplus is the same the other way round (idle - unfilled, against the class's people). A start
whose N years reach past the run's last save is left out of that point; a location that is gone is left out too.

Schools (`event_curves`): an event is a location whose level of a school is higher at a save than at the save before.
Its gain N years later is the literacy (size-weighted, of the pop types the school teaches) at the save nearest to N
years after minus that at the save before the event, divided by the levels added. Comparable locations: in the same
world region and window, the locations whose level of that school did not rise; their mean gain is matched to each
event and averaged like the events.
"""

from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import polars as pl

COHORT_LAGS = (0, 5, 10, 15, 20, 25, 30, 40, 50)
EVENT_LAGS = (0, 5, 10, 15, 20, 25, 30, 40, 50, 60)
MIN_PEOPLE = 0.1  # thousands: a gap below 100 people is no shortage
SHARE = 0.1  # of the class's jobs (shortage) or people (surplus) in the location
LAG_TOLERANCE = 3.0  # years between the wanted date and the save used
ERAS: tuple[tuple[str, str, float, float], ...] = (
    ("all", "All", -1e9, 1e9), ("e1", "Before 1450", -1e9, 1450), ("e2", "1450-1600", 1450, 1600),
    ("e3", "1600-1750", 1600, 1750), ("e4", "After 1750", 1750, 1e9))
EVENTS: tuple[tuple[str, str, str], ...] = (  # building, literacy group (locs columns lit_/size_<group>), pop types taught
    ("pp_village_school", "com", "peasants, laborers, soldiers"),
    ("pp_trade_school", "burghers", "burghers"),
    ("library", "est", "nobles, clergy, burghers"),
    ("university", "est", "nobles, clergy, burghers"),
)
SHARE_BINS = 50  # histogram of the share still open, 0..1
GAIN_RANGE = (-20.0, 80.0)  # literacy points per level, histogram range
GAIN_BINS = 200


def era_of(year: float) -> int:
    return next(i for i, (_, _, low, high) in enumerate(ERAS) if i and low <= year < high)


def stack(frames: list[pl.DataFrame | None], columns: list[str]) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray]:
    """Per-save location tables -> {column: (locations x saves) array, NaN where a location is missing}, the location
    ids and each location's region (its last one)."""
    ids = np.unique(np.concatenate([f["location_id"].to_numpy() for f in frames if f is not None and f.height]))
    count = len(frames)
    out = {c: np.full((len(ids), count), np.nan, dtype=np.float32) for c in columns}
    regions = np.full(len(ids), None, dtype=object)
    for n, frame in enumerate(frames):
        if frame is None or not frame.height:
            continue
        pos = np.searchsorted(ids, frame["location_id"].to_numpy())
        for c in columns:
            out[c][pos, n] = frame[c].fill_null(np.nan).to_numpy().astype(np.float32)
        regions[pos] = frame["region"].to_numpy()
    return out, ids, regions


def lag_targets(years: list[float], lags: tuple[int, ...]) -> list[list[int | None]]:
    """[t][lag] -> the save nearest to years[t] + lag (within LAG_TOLERANCE), None past the run's end."""
    arr = np.asarray(years, dtype=float)
    out = []
    for t, year in enumerate(arr):
        row: list[int | None] = []
        for lag in lags:
            j = int(np.argmin(np.abs(arr - (year + lag))))
            row.append(j if abs(arr[j] - (year + lag)) <= LAG_TOLERANCE and j >= t else None)
        out.append(row)
    return out


class _Hist:
    """Weighted histograms per (scope, era, lag): sums for the mean and bins for the quartiles."""

    def __init__(self, scopes: int, lags: int, bins: int, low: float, high: float):
        self.shape = (scopes, len(ERAS), lags)
        self.bins, self.low, self.high = bins, low, high
        self.h = np.zeros((*self.shape, bins))
        self.w = np.zeros(self.shape)
        self.wv = np.zeros(self.shape)
        self.extra = np.zeros(self.shape)  # matched control (event study)
        self.extra_n = np.zeros(self.shape)

    def add(self, scope: np.ndarray, era: int, lag: int, values: np.ndarray, weights: np.ndarray) -> None:
        b = np.clip(((values - self.low) / (self.high - self.low) * self.bins).astype(int), 0, self.bins - 1)
        for e in (0, era):
            np.add.at(self.h, (scope, e, lag, b), weights)
            np.add.at(self.w, (scope, e, lag), weights)
            np.add.at(self.wv, (scope, e, lag), weights * values)

    def add_extra(self, scope: np.ndarray, era: int, lag: int, values: np.ndarray) -> None:
        for e in (0, era):
            np.add.at(self.extra, (scope, e, lag), values)
            np.add.at(self.extra_n, (scope, e, lag), 1.0)

    def finish(self) -> None:
        """Scope 0 is the world: the sum of the regions."""
        for arr in (self.h, self.w, self.wv, self.extra, self.extra_n):
            arr[0] = arr[1:].sum(axis=0)

    def quantile(self, s: int, e: int, lag: int, q: float) -> float | None:
        h = self.h[s, e, lag]
        total = h.sum()
        if total <= 0:
            return None
        i = int(np.searchsorted(np.cumsum(h) / total, q - 1e-12))
        return self.low + (i + 0.5) * (self.high - self.low) / self.bins

    def mean(self, s: int, e: int, lag: int) -> float | None:
        return float(self.wv[s, e, lag] / self.w[s, e, lag]) if self.w[s, e, lag] > 0 else None


def years_to(lags: tuple[int, ...], values: list[float | None], target: float, falling: bool) -> float | None:
    """The first year (linear between the lags) at which the curve reaches the target; None if it never does."""
    prev = None
    for lag, v in zip(lags, values):
        if v is None:
            prev = None
            continue
        if (v <= target) if falling else (v >= target):
            if prev is None or prev[1] == v:
                return float(lag)
            return prev[0] + (target - prev[1]) / (v - prev[1]) * (lag - prev[0])
        prev = (lag, v)
    return None


def _r(v: float | None, digits: int = 3) -> float | None:
    return None if v is None or not np.isfinite(v) else float(f"{v:.{digits}g}")


def cohort_curves(gap: np.ndarray, denom: np.ndarray, scope: np.ndarray, years: list[float], scopes: int,
                  surplus: bool = False) -> _Hist:
    """Shares of the shortage (surplus) still open per scope, era and lag. gap = unfilled - idle per location x save;
    denom = the class's jobs (shortage) or people (surplus); scope = each location's scope index (1.. for regions)."""
    sign = -1.0 if surplus else 1.0
    size = sign * gap
    open_ = (size >= MIN_PEOPLE) & (size >= SHARE * np.nan_to_num(denom))
    hist = _Hist(scopes, len(COHORT_LAGS), SHARE_BINS, 0.0, 1.0)
    targets = lag_targets(years, COHORT_LAGS)
    for t in range(gap.shape[1]):
        start = open_[:, t] & ~(open_[:, t - 1] if t else np.zeros(len(gap), dtype=bool))
        if t:  # a location new at this save does not start a shortage there
            start &= ~np.isnan(gap[:, t - 1])
        rows = np.flatnonzero(start)
        if not len(rows):
            continue
        era = era_of(years[t])
        size0 = size[rows, t].astype(float)
        for k, j in enumerate(targets[t]):
            if j is None:
                continue
            later = size[rows, j].astype(float)
            ok = ~np.isnan(later)
            share = np.clip(later[ok], 0.0, None) / size0[ok]
            hist.add(scope[rows[ok]], era, k, np.minimum(share, 1.0), size0[ok])
    hist.finish()
    return hist


def event_curves(levels: np.ndarray, lit: np.ndarray, size: np.ndarray, scope: np.ndarray, years: list[float],
                 scopes: int) -> _Hist:
    """Literacy gained per level added after a school level rises, per scope, era and lag, with the matched gain
    of comparable locations (same scope, no rise in the window)."""
    hist = _Hist(scopes, len(EVENT_LAGS), GAIN_BINS, *GAIN_RANGE)
    targets = lag_targets(years, EVENT_LAGS)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_lit = np.where(size > 0, lit / size, np.nan)
    for t in range(1, levels.shape[1]):
        added = levels[:, t] - levels[:, t - 1]
        base = mean_lit[:, t - 1]
        event = (added > 0) & ~np.isnan(base)
        rows = np.flatnonzero(event)
        if not len(rows):
            continue
        era = era_of(years[t])
        for k, j in enumerate(targets[t]):
            if j is None:
                continue
            gain = mean_lit[:, j] - base
            ok = ~np.isnan(gain[rows])
            hist.add(scope[rows[ok]], era, k, gain[rows[ok]] / added[rows[ok]], np.ones(int(ok.sum())))
            # comparable: no rise of this school between the save before and the save at the lag
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # locations missing over the whole window
                peak = np.nanmax(levels[:, t - 1: j + 1], axis=1)
            steady = (peak <= levels[:, t - 1]) & ~np.isnan(gain)
            sums = np.bincount(scope[steady], weights=gain[steady], minlength=scopes)
            counts = np.bincount(scope[steady], minlength=scopes)
            have = rows[ok][counts[scope[rows[ok]]] > 0]
            if len(have):
                hist.add_extra(scope[have], era, k, sums[scope[have]] / counts[scope[have]])
    hist.finish()
    return hist


def cohort_payload(hist: _Hist, s: int) -> dict[str, Any]:
    out = {}
    for e, (key, _, _, _) in enumerate(ERAS):
        lags = range(len(COHORT_LAGS))
        mean = [_r(hist.mean(s, e, k)) for k in lags]
        n = float(hist.w[s, e, 0])
        if not n:
            continue
        out[key] = {"weight": _r(n), "mean": mean, **{f"q{int(q * 100)}": [_r(hist.quantile(s, e, k, q)) for k in lags] for q in (0.25, 0.5, 0.75)},
                    "half": _r(years_to(COHORT_LAGS, mean, 0.5, falling=True))}
    return out


def event_payload(hist: _Hist, s: int) -> dict[str, Any]:
    out = {}
    for e, (key, _, _, _) in enumerate(ERAS):
        lags = range(len(EVENT_LAGS))
        n = float(hist.w[s, e, 0])
        if not n:
            continue
        mean = [_r(hist.mean(s, e, k)) for k in lags]
        control = [_r(hist.extra[s, e, k] / hist.extra_n[s, e, k]) if hist.extra_n[s, e, k] else None for k in lags]
        at = dict(zip(EVENT_LAGS, mean))
        g50 = at.get(50)
        out[key] = {
            "n": int(n), "mean": mean, "control": control,
            **{f"q{int(q * 100)}": [_r(hist.quantile(s, e, k, q)) for k in lags] for q in (0.25, 0.5, 0.75)},
            "g10": at.get(10), "g25": at.get(25), "g50": g50,
            "half": _r(years_to(EVENT_LAGS, mean, 0.5 * g50, falling=False)) if g50 and g50 > 0 else None,
            "ninety": _r(years_to(EVENT_LAGS, mean, 0.9 * g50, falling=False)) if g50 and g50 > 0 else None,
            "rate10": _r(at[10] / 10) if at.get(10) is not None else None,
        }
    return out


def dynamics(frames: list[pl.DataFrame | None], years: list[float], region_scope: dict[str, int], scopes: list[int],
             classes: tuple[str, ...]) -> dict[str, Any]:
    """The page's dynamics file: per scope (world 0 and the regions) the shortage / surplus curves per class and era and
    the school event curves per building and era. region_scope: region key -> scope index (1..)."""
    if not any(f is not None and f.height for f in frames):
        return {}
    columns = [f"{k}_{c}" for c in classes for k in ("gap", "jobs", "pop")]
    columns += [f"{k}_{g}" for g in sorted({g for _, g, _ in EVENTS}) for k in ("lit", "size")] + [f"lv_{b}" for b, _, _ in EVENTS]
    arrays, _, regions = stack(frames, columns)
    other = max(region_scope.values()) if region_scope else 1
    scope = np.array([region_scope.get(r, other) for r in regions], dtype=np.int64)
    width = max(scopes) + 1
    short = {c: cohort_curves(arrays[f"gap_{c}"], arrays[f"jobs_{c}"], scope, years, width) for c in classes}
    surplus = {c: cohort_curves(arrays[f"gap_{c}"], arrays[f"pop_{c}"], scope, years, width, surplus=True) for c in classes}
    events = {b: event_curves(arrays[f"lv_{b}"], arrays[f"lit_{g}"], arrays[f"size_{g}"], scope, years, width) for b, g, _ in EVENTS}
    out: dict[str, Any] = {}
    for s in scopes:
        out[str(s)] = {"short": {c: cohort_payload(short[c], s) for c in classes},
                       "surplus": {c: cohort_payload(surplus[c], s) for c in classes},
                       "events": {b: event_payload(events[b], s) for b, _, _ in EVENTS}}
    return out


def meta() -> dict[str, Any]:
    return {"cohortLags": list(COHORT_LAGS), "eventLags": list(EVENT_LAGS), "eras": [{"id": k, "name": n} for k, n, _, _ in ERAS],
            "events": [{"id": b, "taught": taught} for b, _, taught in EVENTS], "minPeople": MIN_PEOPLE, "share": SHARE}
