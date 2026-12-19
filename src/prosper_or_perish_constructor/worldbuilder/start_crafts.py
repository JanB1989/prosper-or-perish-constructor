"""Start levels of the town crafts, sized to the start's demand and placed by historical accent
(``[worldbuilder.start.crafts]``, 2026-12-19, Jan).

Vanilla gives every town of a region the same guild list through its town presets (1,193 of 1,244 Fine Cloth Guild
levels come from regional presets), far more than demand can staff. This pass owns the start levels of the listed
craft buildings: every level the presets and setup rows give them is replaced.

Per building and zone (the game's macro regions):
  levels = max(min_share x demand, supply x demand - other supply) / output per level
  demand = pop demand + building, construction, unit and slider demand of the zone's regions
           (``config/start_craft_demand.csv``, written by ``tools/start_craft_demand.py``)
  centre_share of the levels stands in the researched production centres of the zone
           (``config/start_craft_centres.csv``, weight 1..5, points = weight squared)
  the rest is spread over the zone's other towns by the demand of their region x the region's craft intensity
           (``config/start_craft_regions.csv``, 0..3) x population, a level or two each.
So centres make more than their region wants and ordinary towns less: the difference is trade.

A level stands only where the owner holds the building's advance, the building's own rank and placement rules pass and
its cap allows it; the start's later trims may still cut a level (reported, not an error).
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

INTENSITY = {0: 0.0, 1: 0.4, 2: 1.0, 3: 1.6}
DEFAULTS = {
    "supply": 1.0,          # start supply aimed at, as a share of the zone's start demand
    "min_share": 0.0,       # the craft makes at least this share of demand whatever other buildings make
    "centre_share": 0.5,    # share of a zone's levels standing in researched centres
    "generic_max": {"town": 1, "city": 2, "megalopolis": 3},
    "centre_max": {1: 2, 2: 3, 3: 4, 4: 6, 5: 8},
}


def _rows(path):
    with Path(path).open(newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(line for line in f if not line.startswith("#"))]


def dhondt(total, weights, caps):
    """``total`` levels over the keys by weight, a level at a time to the key with the highest weight / (levels + 1),
    never above its cap. Returns key -> levels and the levels that found no room."""
    out = dict.fromkeys(weights, 0)
    open_ = {k for k, w in weights.items() if w > 0 and caps.get(k, 0) > 0}
    left = int(total)
    while left > 0 and open_:
        best = max(sorted(open_), key=lambda k: weights[k] / (out[k] + 1))
        out[best] += 1
        left -= 1
        if out[best] >= caps[best]:
            open_.discard(best)
    return out, left


def load_tables(repo, cfg):
    repo = Path(repo)
    demand = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))   # good -> region -> [demand, other supply]
    zone_of = {}
    for r in _rows(repo / cfg.get("demand", "config/start_craft_demand.csv")):
        zone_of[r["region"]] = r["macro_region"]
        cell = demand[r["good"]][r["region"]]
        cell[0] += float(r["pops"]) + float(r["other"])
        cell[1] += float(r["other_supply"])
    centres = defaultdict(dict)
    for r in _rows(repo / cfg.get("centres", "config/start_craft_centres.csv")):
        centres[r["building"]][r["location"]] = max(int(float(r["weight"])), centres[r["building"]].get(r["location"], 0))
    intensity = defaultdict(dict)
    for r in _rows(repo / cfg.get("regions", "config/start_craft_regions.csv")):
        intensity[r["building"]][r["region"]] = int(float(r["intensity"]))
    return demand, zone_of, centres, intensity


def place(sim, cfg, repo):
    """Replace the start levels of the configured craft buildings. Returns (report rows per location, summary rows per
    building and zone)."""
    if not cfg or not cfg.get("buildings"):
        return [], []
    demand, zone_of, centres, intensity = load_tables(repo, cfg)
    rows, summary = [], []
    keys = sorted(cfg["buildings"])
    for key in keys:
        if key not in sim.rules.buildings:
            raise ValueError(f"[worldbuilder.start.crafts] {key}: no such building")
    before = {key: {tag: sim.counts[tag].get(key, 0) for tag in sim.locations if sim.counts[tag].get(key, 0)} for key in keys}
    for key in keys:                      # caps are read with every craft level gone
        for tag in before[key]:
            sim.counts[tag][key] = 0

    def allowed(tag, key):
        if tag not in sim.owners or sim.tech_locked(tag, key):
            return 0
        try:
            if not sim.merchant_house_site(tag, key):
                return 0
        except Exception:   # a rule the evaluator cannot read: the engine decides, as in drop_invalid
            pass
        return max(0, int(sim.cap(tag, key, gates=False)))

    for key in keys:
        spec = {**DEFAULTS, **{k: v for k, v in cfg.items() if k in DEFAULTS}, **cfg["buildings"][key]}
        good, output = spec["good"], float(spec["output"])
        gen_max = {str(k): int(v) for k, v in spec["generic_max"].items()}
        cen_max = {int(k): int(v) for k, v in spec["centre_max"].items()}
        room = {}
        by_zone = defaultdict(list)
        for tag in sorted(sim.locations):
            region = sim.locations[tag].get("region")
            zone = zone_of.get(region)
            if zone is None:
                continue
            cap = allowed(tag, key)
            if cap > 0:
                room[tag] = cap
                by_zone[zone].append(tag)
        zones = sorted({zone_of[r] for r in demand[good]} | set(by_zone))
        placed = defaultdict(int)
        for zone in zones:
            regions = {r: v for r, v in demand[good].items() if zone_of[r] == zone}
            want = sum(v[0] for v in regions.values())
            other = sum(v[1] for v in regions.values())
            need = max(float(spec["min_share"]) * want, float(spec["supply"]) * want - other)
            total = int(round(need / output)) if output > 0 else 0
            tags = by_zone.get(zone, [])
            centre_tags = {t: centres[key][t] for t in tags if t in centres[key]}
            centre_levels = generic_levels = 0
            if total > 0 and tags:
                if centre_tags:
                    share = int(round(float(spec["centre_share"]) * total))
                    got, _left = dhondt(share, {t: w * w for t, w in centre_tags.items()},
                                        {t: min(room[t], cen_max.get(w, 2)) for t, w in centre_tags.items()})
                    for t, n in got.items():
                        placed[t] += n
                        centre_levels += n
                weights, caps = {}, {}
                town_w = defaultdict(dict)
                for t in tags:
                    if t in centre_tags:
                        continue
                    rank = sim.base[t].get("location_rank", "rural_settlement")
                    if gen_max.get(rank, 0) <= 0:
                        continue
                    region = sim.locations[t].get("region")
                    had = 1.5 if before[key].get(t) else 1.0
                    town_w[region][t] = max(1.0, float(sim.base[t].get("population", 0.0))) * had
                    caps[t] = min(room[t], gen_max[rank])
                for region, towns in town_w.items():
                    pull = regions.get(region, [0.0, 0.0])[0] * INTENSITY.get(intensity[key].get(region, 2), 1.0)
                    whole = sum(towns.values())
                    for t, w in towns.items():
                        weights[t] = pull * w / whole
                got, _left = dhondt(total - centre_levels, weights, caps)
                for t, n in got.items():
                    placed[t] += n
                    generic_levels += n
            summary.append({"building": key, "good": good, "zone": zone, "demand": round(want, 2), "other_supply": round(other, 2),
                            "target_levels": total, "centre_levels": centre_levels, "generic_levels": generic_levels,
                            "centres": len(centre_tags), "sites": len(tags),
                            "levels_before": sum(n for t, n in before[key].items()
                                                 if zone_of.get(sim.locations[t].get("region")) == zone)})
        for tag in sorted(set(before[key]) | set(placed)):
            was, now = before[key].get(tag, 0), placed.get(tag, 0)
            if was or now:
                sim.counts[tag][key] = now
                rows.append({"location": tag, "building": key, "before": was, "after": now})
    sim.__dict__["craft_rows"] = {(r["location"], r["building"]): r["after"] for r in rows if r["after"]}
    return rows, summary


def trimmed(sim):
    """Placed craft levels the start's later trims cut (location, building, placed, kept)."""
    return [{"location": tag, "building": key, "placed": n, "kept": sim.counts[tag].get(key, 0)}
            for (tag, key), n in sorted(sim.__dict__.get("craft_rows", {}).items()) if sim.counts[tag].get(key, 0) != n]
