"""Little Ice Age loss per location from climate reconstructions (2026-12-16, Jan: "the cause was obviously ...
distance to equator or ... winter"; no hand-drawn regions).

For every location, from its own coordinates, the share of its grain output the years 1645-1715 cost against the
game's span 1337-1837, in two parts:

- cold: the extra share of cold-crisis years (annual temperature below the cell's 1337-1837 mean - 1.5 sd, Last
  Millennium Reanalysis v2.1, Tardif et al. 2019, 20-run mean, 2 deg) x the loss of one such year at that location.
  The loss is sourced: French tithes fell to three quarters or four fifths of normal in the crisis years (Le Roy
  Ladurie 1986, 22.5 %); Ostrobothnian harvests fell more than 56 % in 1695-97 at the northern margin (Huhtamaa
  2022). Between them it follows the warmth margin: none up to 25 deg of latitude (cooling does not limit a warm
  climate), rising to 22.5 % at 35, flat to 55, rising to 56 % at 62 and beyond; mountains and plateaus count 10 deg
  higher; subpolar and arctic climates take the margin value.
- drought: the summer moisture of each year (PDSI) ranked within the cell's own record and turned into Mann's five
  Turkish wheat classes (Mann 1977: driest 10 % of years -25 %, next 27 % -10 %, middle 27 % 0, next 23 % +10 %,
  wettest 13 % +25 %); the 1645-1715 mean minus the 1337-1837 mean. Tree-ring drought atlases where they exist
  (Old World, Cook 2015; European Russia, Cook 2020; Monsoon Asia, Cook 2010; North America v2a, Cook 2008; South
  America, Morales 2020), averaged over about 1 deg; elsewhere the reanalysis PDSI anomaly x the slope the atlases
  give between the mean PDSI anomaly and the class result (about 7 % per PDSI unit; the reanalysis is smoothed, so its
  ranks would overstate). Only where water limits the harvest: the dry, Mediterranean, savanna, monsoon and humid
  subtropical climates, and continental climate on open land (steppe); in humid temperate land wet years, not dry
  ones, were the bad ones (Le Roy Ladurie; Ljungqvist 2023), so no drought term there.

Gains count the same way (fewer cold years, wetter years). Writes ``config/little_ice_age_locations.csv``; the
generator (``little_ice_age.py``) turns it into goods lines.

    uv run --with xarray --with netcdf4 --with scipy python tools/little_ice_age_climate.py [--data DIR]

``--data`` holds the downloaded files (default ``../pp_workspace/little_ice_age/climate_data``): owda.nc, ERDA.nc,
MADApdsi.nc, NADAv2-2008.nc, SADA_t.nc, lmr_air.nc (air_MCruns_ensemble_mean_LMRv2.1.nc), lmr_pdsi.nc
(pdsi_MCruns_ensemble_mean_LMRv2.1.nc), all from https://www.ncei.noaa.gov/pub/data/paleo/.
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

import netCDF4
import numpy as np
import polars as pl
import xarray as xr
from scipy.spatial import cKDTree

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "config" / "little_ice_age.toml"
OUT = REPO / "config" / "little_ice_age_locations.csv"
ATTRIBUTES = REPO.parent / "EU5WorldBuilder" / "artifacts" / "handover" / "latest" / "location_attributes.csv"
DATA = REPO.parent / "pp_workspace" / "little_ice_age" / "climate_data"
ATLASES = [  # later ones win where they overlap (regional detail over the wider grid)
    ("sada", "SADA_t.nc", ("Time", "latitude", "longitude")),
    ("nada", "NADAv2-2008.nc", ("time", "lat", "lon")),
    ("mada", "MADApdsi.nc", ("time", "lat", "lon")),
    ("owda", "owda.nc", ("time", "lat", "lon")),
    ("erda", "ERDA.nc", ("year", "lat", "lon")),
]


def xyz(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]


def grid(glat: np.ndarray, glon: np.ndarray, valid: np.ndarray) -> tuple[cKDTree, np.ndarray]:
    la, lo = np.meshgrid(glat, glon, indexing="ij")
    lo = np.where(lo > 180, lo - 360, lo)
    ok = valid.ravel()
    return cKDTree(xyz(la.ravel()[ok], lo.ravel()[ok])), np.flatnonzero(ok)


def lmr_years(path: Path, var: str, years: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Annual field (years, lat, lon), mean of the 20 Monte Carlo runs; the file's index is the year."""
    nc = netCDF4.Dataset(path)
    v = nc[var]
    a, b = int(years[0]), int(years[-1]) + 1
    data = np.concatenate([np.asarray(v[y:min(y + 50, b)], dtype="float32").mean(1) for y in range(a, b, 50)])
    return data, np.asarray(nc["lat"][:]), np.asarray(nc["lon"][:])


def location_areas(definitions: Path) -> dict[str, str]:
    """Location -> area (without ``_area``) from the map's definitions.txt (region > area > province > location)."""
    areas: dict[str, str] = {}
    stack: list[str] = []
    for block, close, word in re.findall(r"(\w+)\s*=\s*\{|(\})|(\w+)", definitions.read_text(encoding="utf-8-sig")):
        if block:
            stack.append(block)
        elif close:
            stack.pop()
        elif stack and stack[-1].endswith("_province"):
            area = next((s for s in reversed(stack) if s.endswith("_area")), "")
            areas[word] = area.removesuffix("_area")
    return areas


def mann(series: np.ndarray, window: np.ndarray, edges: np.ndarray, yields: np.ndarray, min_years: int) -> np.ndarray:
    out = np.full(series.shape[1], np.nan)
    for c in range(series.shape[1]):
        s = series[:, c]
        ok = np.isfinite(s)
        if ok.sum() < min_years:
            continue
        rank = s[ok].argsort().argsort() / (ok.sum() - 1)
        y = yields[np.searchsorted(edges, rank, side="right")]
        out[c] = y[window[ok]].mean() - y.mean()
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=DATA)
    parser.add_argument("--attributes", type=Path, default=ATTRIBUTES)
    args = parser.parse_args()
    sys.path.insert(0, str(REPO / "src"))
    from eu5gameparser.load_order import LoadOrderConfig
    m = tomllib.loads(CONFIG.read_text(encoding="utf-8"))["method"]
    years = np.arange(m["base"][0], m["base"][1] + 1)
    window = (years >= m["window"][0]) & (years <= m["window"][1])

    att = pl.read_csv(args.attributes)
    game = LoadOrderConfig.load(REPO / "constructor.load_order.toml").vanilla_root / "game"
    areas = location_areas(game / "in_game/map_data/definitions.txt")
    t = att.with_columns(pl.col("location_tag").replace_strict(areas, default=None).alias("area"))
    lat = t["calibrated_lat"].to_numpy()
    lon = t["calibrated_lon"].to_numpy()
    here = xyz(lat, lon)

    # ---- cold: extra share of cold-crisis years
    temp, glat, glon = lmr_years(args.data / "lmr_air.nc", "air", years)
    flat = temp.reshape(len(years), -1)
    crisis = flat < flat.mean(0) - m["cold_sd"] * flat.std(0)
    excess = crisis[window].mean(0) - crisis.mean(0)
    tree, ids = grid(glat, glon, np.ones((len(glat), len(glon)), bool))
    cold_excess = excess[ids[tree.query(here)[1]]]

    alat = np.abs(lat) + np.where(t["topography"].is_in(m["highland_topography"]).to_numpy(), m["highland_degrees"], 0.0)
    lat_pts, loss_pts = zip(*m["cold_loss_by_latitude"])  # (degrees, % of a cold-crisis year's harvest)
    loss_year = np.interp(alat, lat_pts, loss_pts)
    margin = t["climate"].is_in(m["cold_margin_climates"]).to_numpy()
    loss_year = np.where(margin, np.maximum(loss_year, max(loss_pts)), loss_year)
    cold = loss_year * cold_excess
    # frost crops: their sourced ratios to grain come from temperate places, so they take the crisis years at the
    # temperate year loss (never the margin's)
    cold_temperate = np.minimum(loss_year, m["cold_temperate_cap"]) * cold_excess

    # ---- drought: Mann's classes on PDSI rank; atlases first, the reanalysis elsewhere
    edges, yields = np.array(m["mann_edges"]), np.array(m["mann_yields"], dtype=float)
    dry = np.full(len(t), np.nan)
    source = np.array([""] * len(t), dtype=object)
    slope_x, slope_y = [], []
    for name, file, dims in ATLASES:
        ds = xr.open_dataset(args.data / file, decode_times=False)
        var = [v for v in ds.data_vars if ds[v].ndim == 3][0]
        da = ds[var].transpose(*dims).rename({dims[0]: "year", dims[1]: "lat", dims[2]: "lon"}).sortby("year").reindex(year=years)
        a = da.values.reshape(len(years), -1)
        enough = np.isfinite(a).sum(0) >= m["min_years"]
        tree, ids = grid(da.lat.values, da.lon.values, enough.reshape(len(da.lat), len(da.lon)))
        vals = mann(a[:, ids], window, edges, yields, m["min_years"])
        sub = a[:, ids]
        anomaly = np.nanmean(sub[window], 0) - np.nanmean(sub, 0)
        ok = np.isfinite(vals) & np.isfinite(anomaly)
        slope_x += list(anomaly[ok]); slope_y += list(vals[ok])
        step = float(np.abs(np.diff(da.lat.values)).min())
        d0, i0 = tree.query(here)
        near = tree.query_ball_point(here, r=np.radians(max(m["smooth_degrees"], 1.01 * step)))
        for j in np.flatnonzero(d0 <= np.radians(1.5 * step)):
            v = vals[near[j] or [i0[j]]]
            v = v[np.isfinite(v)]
            if len(v):
                dry[j] = v.mean()
                source[j] = name
    k = float(np.dot(slope_x, slope_y) / np.dot(slope_x, slope_x))
    pdsi, plat, plon = lmr_years(args.data / "lmr_pdsi.nc", "pdsi", years)
    flat = pdsi.reshape(len(years), -1)
    tree, ids = grid(plat, plon, np.ones((len(plat), len(plon)), bool))
    lmr_dry = (k * (flat[window].mean(0) - flat.mean(0)))[ids[tree.query(here)[1]]]
    gap = ~np.isfinite(dry)
    dry[gap] = lmr_dry[gap]
    source[gap] = "lmr"
    water = (t["climate"].is_in(m["water_limited_climates"])
             | (t["climate"].is_in(m["open_land_climates"]) & t["vegetation"].is_in(m["open_vegetation"]))).to_numpy()
    dry_loss = np.where(water, -dry, 0.0)

    out = pl.DataFrame({
        "location": t["location_tag"], "area": t["area"].fill_null(""),
        "cold": np.round(cold, 2), "cold_temperate": np.round(cold_temperate, 2), "dry": np.round(dry_loss, 2), "cold_margin": margin,
        "cold_years": np.round(cold_excess, 4), "cold_year_loss": np.round(loss_year, 1),
        "drought_class": np.round(dry, 2), "drought_source": source.astype(str), "water_limited": water,
    }).sort("location")
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        handle.write("# written by tools/little_ice_age_climate.py from the reconstructions in its docstring; do not edit."
                     " cold, cold_temperate, dry: % of grain output lost 1645-1715 against 1337-1837 (negative = gain)\n")
        out.write_csv(handle)
    print(f"{OUT.relative_to(REPO)}: {out.height} locations; reanalysis slope {k:.2f} % per PDSI unit; "
          f"grain loss mean {float(np.mean(cold + dry_loss)):.2f} %, range {float(np.min(cold + dry_loss)):.1f} .. "
          f"{float(np.max(cold + dry_loss)):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
