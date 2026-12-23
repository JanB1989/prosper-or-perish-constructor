"""Zero RGO Output experiment (2026-12-02, Jan): start buildings in place of the RGOs.

Branch ``zero-rgo-output``. The RGOs stop producing in one of two modes (``RgoBuildingsConfig``): ``tiny_rgo`` (default,
every RGO shrunk to one worker a day into the game, the province bonus kept) or ``zero_output`` (country base value
``global_raw_material_output = -10``, the province bonus lost). The location
keeps its RGO type (the produced-in-province bonus, where the deposits are); the goods come from buildings instead:
every owned location with an RGO gets levels of the main building of its raw material, as many as its RGO had at the
start. ``[worldbuilder.start.rgo_buildings] enabled`` switches the step on; off, the start is as before.

- RGO level at game start: the reference table ``config/start_laborers.csv`` (``rgo_level``, read from a save a month
  into a new game; the engine's rule is one level per 10,000 peasants, slaves and tribesmen of the setup, 1 to 5,
  AGENTS.md "Job Room"). The same table the job room's laborer plan reads.
- Main building of a raw material, tried in this order: ``[worldbuilder.start.rgo_buildings.buildings]`` overrides, the
  start processor of the good (``[worldbuilder.start.processors]``: fur and wild game -> forest village, salt -> inland
  saltworks or the coastal salt collector), the good's tier-0 crop farm (``[worldbuilder.start.crops] buildings``), then
  every building whose main good (``market_short_weight.main_good``) is the good, tier 0 (no ``obsolete``), player
  buildable (``location_profiles._player_buildable``: no unique, event, estate or foreign building) and of a primary
  labour class (a raw producer, not a craft that buys the good's inputs).
- The land's own farm first (2026-12-23): where that main building is a farm that takes land, its levels are placed
  before the location's mixed farms (``place_own_farms``), every other raw material's after the rural start buildings.
- Placed through ``Simulation.add`` before the food chain, so every existing rule holds: the owner's starting technology group (ladder advances), rank, ``location_potential`` and ``allow``, max levels,
  land and population capacity, and the location's workers. A building whose every unlocking advance is of a later age
  is held by nobody at the start. The levels add to what the start placement already places there.
- Great Sites known at game start (2026-12-04, Jan; config/great_sites.csv): their markers go into the start model
  (``mark_sites``), so the site gates and the "Great Site" cap rows read as in game, and a known site that sits on
  another RGO gets the site good's main building too, as many levels as the location's RGO had (``place_sites``;
  report ``great_site_buildings.csv``). Sites of a later age (``min_age`` above 1) and hidden sites get nothing.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

REPORT_NAME = "rgo_buildings.csv"
# Simulation.add's rejection keys -> the report's reasons
ADD_REASONS = {
    ": starting technology": "owner lacks the advance",
    ": cap or gate": "max levels",
    ": workers": "workers",
    ": shared cap or land": "land / capacity",
}
REASON_GATE = "gate (rank, potential or allow)"
REASON_TECH = "owner lacks the advance"
REASON_CAP = "max levels"
REASON_NONE = "no building for the good"
REASON_LEVEL = "no RGO level in the reference table"
REASON_AGE = "site of a later age"
SITES_REPORT_NAME = "great_site_buildings.csv"


MODES = ("tiny_rgo", "zero_output")
COUNTRY_VALUE = Path("in_game/common/auto_modifiers/pp_zero_rgo_output.txt")   # zero_output mode only
TINY_RGO_SIZE = "0.001"   # one worker; job_room.py writes the start shrink (pp_job_room_start)


@dataclass(frozen=True)
class RgoBuildingsConfig:
    """``[worldbuilder.start.rgo_buildings]`` of constructor.toml.

    ``mode`` is how the RGOs stop producing:
    - ``tiny_rgo`` (default): every RGO is set to size 0.001 (one worker) a day into a new game, after the engine's own
      start pass sized it (``pp_job_room_start``, job_room.py). The output multiplier stays positive, so the RGO still
      marks its good for the "raw material in province" bonus (the engine counts a good only while an RGO of the
      province has workers and an output multiplier above 0; private ``rgo_province_bonus_size_149.md``).
    - ``zero_output``: the country base value ``global_raw_material_output = -10`` (``COUNTRY_VALUE``); every RGO keeps
      its size and workers and makes nothing, and the province bonus is gone everywhere.
    """

    enabled: bool = False
    mode: str = "tiny_rgo"
    buildings: dict[str, tuple[str, ...]] = field(default_factory=dict)   # good -> buildings tried first

    @classmethod
    def from_raw(cls, raw: Mapping[str, Any] | None) -> "RgoBuildingsConfig":
        raw = dict(raw or {})
        buildings = raw.get("buildings") if isinstance(raw.get("buildings"), Mapping) else {}
        mode = str(raw.get("mode", "tiny_rgo"))
        if mode not in MODES:
            raise ValueError(f"[worldbuilder.start.rgo_buildings] mode must be one of {', '.join(MODES)}: {mode}")
        return cls(enabled=bool(raw.get("enabled", False)), mode=mode,
                   buildings={str(g): tuple(str(b) for b in (v if isinstance(v, list) else [v])) for g, v in buildings.items()})

    @classmethod
    def from_project(cls, project: Path) -> "RgoBuildingsConfig":
        import tomllib

        raw = tomllib.loads(Path(project).read_text(encoding="utf-8-sig"))
        return cls.from_raw(((raw.get("worldbuilder") or {}).get("start") or {}).get("rgo_buildings"))

    def active(self, mode: str) -> bool:
        return self.enabled and self.mode == mode


def write_country_value(mod_root: Path, config: RgoBuildingsConfig) -> bool:
    """The zero_output mode's country base value; removed in every other case. Returns whether the file stands."""
    path = Path(mod_root) / COUNTRY_VALUE
    if not config.active("zero_output"):
        if path.is_file():
            path.unlink()
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "﻿# Generated by ppc worldbuilder apply (worldbuilder/rgo_buildings.py); do not edit by hand.\n"
        "# Zero RGO Output experiment, mode zero_output (2026-12-02, Jan): RGOs make nothing. Output = RGO workers x (1 +\n"
        "# country and location raw material output + the good's output modifiers), so -10 puts every RGO at zero whatever\n"
        "# else stacks on it. The RGOs keep their workers; the raw material in province bonus is gone with the output.\n"
        "TRY_INJECT:country_base_values = {\n\tglobal_raw_material_output = -10\n}\n",
        encoding="utf-8", newline="\n")
    return True


@dataclass(frozen=True)
class StartSite:
    """A Great Site known at game start (config/great_sites.csv, state known)."""

    good: str
    tier: int       # 1 notable, 2 major, 3 legendary
    min_age: int    # the age of the technology that works the site
    levels: int     # extra levels the capped lines get on it (pp_site_levels_<good>)


@dataclass
class Plan:
    levels: dict[str, int]                 # owned location -> RGO level at game start
    candidates: dict[str, list[str]]       # raw material -> buildings in the order they are tried
    later_only: frozenset[str]             # buildings only advances of a later age unlock
    sites: dict[str, list[StartSite]] = field(default_factory=dict)   # location -> its sites known at game start
    # (raw material, building): the building's gate takes a known first-age site of the good in place of the RGO
    # (the finalize pass great_site_buildings.py writes that into the compiled gate; the table's site_gate column)
    site_bound: frozenset[tuple[str, str]] = frozenset()
    # start goods balance (start_goods_balance.py): raw material -> share of the RGO levels that become building levels
    scale: dict[str, float] = field(default_factory=dict)
    _carry: dict[str, float] = field(default_factory=dict)
    # raw material -> the locations of its native lands (native_lands); a good without an entry is native everywhere
    native: dict[str, frozenset[str]] = field(default_factory=dict)
    # what place_own_farms already placed: location -> (levels wanted, {"placed": Counter, "missing": Counter})
    own_farms: dict[str, tuple[int, dict[str, Counter]]] = field(default_factory=dict)

    def want(self, good: str, level: int) -> int:
        """The levels a location with ``level`` RGO levels of ``good`` gets: level x the good's scale, the fractions
        carried from location to location, so the world total fits and a larger RGO still gets more."""
        share = self.scale.get(good, 1.0)
        if share == 1.0:
            return level
        total = self._carry.get(good, 0.0) + level * share
        whole = int(total + 1e-9)
        self._carry[good] = total - whole
        return whole


SCALE_CSV = Path("config/start_rgo_scale.csv")


def load_scale(repo: Path) -> dict[str, float]:
    path = Path(repo) / SCALE_CSV
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["good"]: float(row["scale"]) for row in csv.DictReader(line for line in handle if not line.startswith("#"))}


def rgo_levels(repo: Path) -> dict[str, int]:
    from prosper_or_perish_constructor.job_room import START_LABORERS

    path = Path(repo) / START_LABORERS
    if not path.is_file():
        raise ValueError(f"rgo buildings: {START_LABORERS} is missing (tools/start_laborers.py)")
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["location"]: int(float(row["rgo_level"])) for row in csv.DictReader(handle)}


CANDIDATES_CSV = Path("config/rgo_building_candidates.csv")
_CANDIDATES_HEADER = ("raw_material", "building", "later_age_only", "site_gate")


def start_sites(repo: Path) -> dict[str, list[StartSite]]:
    """location -> the Great Sites known at game start (config/great_sites.csv), with the markers the game's setup
    effect gives them (great_sites.py ``_known_lines``). Empty where the table is missing."""
    from prosper_or_perish_constructor import great_sites_data as gsd

    if not (Path(repo) / gsd.TABLE).is_file():
        return {}
    config, stacks = gsd.load_config(repo), gsd.deep_stacks(repo)
    out: dict[str, list[StartSite]] = defaultdict(list)
    for site in gsd.load_sites(repo):
        if site.known:
            out[site.location].append(StartSite(site.good, site.tier, site.min_age, gsd.extra_levels(site, config, stacks)))
    return dict(out)


def native_lands(locations, goods, threshold: float) -> dict[str, frozenset[str]]:
    """raw material -> every location of its native lands, by the rule of the crop farms (``crop_farms.
    derive_rgo_unlock_gates``): the regions that have the good as a raw material, or the whole sub-continent where at
    least ``threshold`` of the regions have it."""
    from prosper_or_perish_constructor.crop_farms import derive_rgo_unlock_gates

    lands = locations.select("location_tag", "macro_region", "region").rows()
    return {gate.good: frozenset(str(tag) for tag, macro, region in lands if macro in gate.subcontinents or region in gate.regions)
            for gate in derive_rgo_unlock_gates(locations, sorted(goods), threshold)}


def prepare(*, repo: Path, known: set[str] | frozenset[str], locations=None, threshold: float = 0.0) -> Plan:
    path = Path(repo) / CANDIDATES_CSV
    if not path.is_file():
        raise ValueError(f"rgo buildings: {CANDIDATES_CSV} is missing (written before the stage by ppc build / ppc sync)")
    candidates: dict[str, list[str]] = defaultdict(list)
    later: set[str] = set()
    bound: set[tuple[str, str]] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["building"] in known:
                candidates[row["raw_material"]].append(row["building"])
            if row["later_age_only"] == "yes":
                later.add(row["building"])
            if row.get("site_gate") == "yes":
                bound.add((row["raw_material"], row["building"]))
    return Plan(levels=rgo_levels(repo), candidates=dict(candidates), later_only=frozenset(later), sites=start_sites(repo),
                site_bound=frozenset(bound), scale=load_scale(repo),
                native=native_lands(locations, candidates, threshold) if locations is not None else {})


def mark_sites(sim, plan: Plan) -> int:
    """Put the known sites' markers into the locations' rule contexts (``sim.base[tag]["variables"]``), as the game's
    setup effect sets them at the start of a new game, and name the gates they open (``sim.site_gates``: (location,
    building) -> the site's good). The stage reads the buildings as the blueprints render them, before the finalize
    pass writes the site into their gates, so ``Simulation.cap`` and the setup audit test such a gate as if the
    location's RGO were the site's good. Only first-age sites open a gate at the start. Returns the sites marked."""
    from prosper_or_perish_constructor import great_sites_data as gsd

    marked = 0
    gates: dict[tuple[str, str], str] = {}
    for tag, here in plan.sites.items():
        base = sim.base.get(tag)
        if base is None:
            continue
        variables = base.setdefault("variables", {})
        for site in here:
            variables[gsd.known_variable(site.good)] = site.tier
            variables[gsd.age_variable(site.good)] = site.min_age
            if site.levels > 0:
                variables[gsd.levels_variable(site.good)] = site.levels
            marked += 1
            if site.min_age <= 1:
                for key in plan.candidates.get(site.good) or []:
                    if (site.good, key) in plan.site_bound:
                        gates[(tag, key)] = site.good
    sim.site_gates = gates
    sim.__dict__["_caps"] = {}   # caps read before the markers stood are stale
    return marked


def raw_material(loc: Mapping[str, Any]) -> str:
    return str(loc.get("raw_material") or "").split(":")[-1]


def _take(sim, plan: Plan, tag: str, good: str, want: int, row: dict[str, Any]) -> None:
    """Place ``want`` levels of ``good``'s main building in ``tag``, candidate by candidate (``Simulation.add``); what
    stands goes into ``row["placed"]``, what does not into ``row["missing"]`` under the reason of the candidate that
    came furthest."""
    names = plan.candidates.get(good) or []
    if not names:
        row["missing"][REASON_NONE] += want
        return
    left = want
    tried: list[str] = []   # the reasons of the candidates that took no or too few levels, in order
    for key in names:
        if left <= 0:
            break
        if key in plan.later_only or sim.tech_locked(tag, key):
            tried.append(REASON_TECH)
            continue
        have = sim.counts[tag][key]
        if sim.cap(tag, key) <= have:
            tried.append(REASON_GATE if sim.cap(tag, key, gates=False) > have else REASON_CAP)
            continue
        before = Counter(sim.rejections)
        n = sim.add(tag, key, left)
        row["placed"][key] += n
        left -= n
        if left > 0:
            diff = Counter(sim.rejections)
            diff.subtract(before)
            reason = next((label for suffix, label in ADD_REASONS.items()
                           if any(k == key + suffix and v > 0 for k, v in diff.items())), REASON_CAP)
            tried.append("tried:" + reason)
    if left > 0:
        # the candidate that came furthest names the reason: one that tried to place, else the advance, else the gate
        placed_reasons = [r[6:] for r in tried if r.startswith("tried:")]
        reason = placed_reasons[0] if placed_reasons else (REASON_TECH if REASON_TECH in tried
                                                            else REASON_CAP if REASON_CAP in tried else REASON_GATE)
        row["missing"][reason] += left


def place_sites(sim, plan: Plan) -> dict[str, Any]:
    """Known sites that sit on another RGO (2026-12-04, Jan): the site good's main building, as many levels as the
    location's RGO had at the start, under the same rules as the RGO's own levels. A site on its own RGO has those
    levels already (``place``); a site whose technology is of a later age (``min_age`` above 1) waits for it, as its
    gate does in game. Call after ``mark_sites``. Returns the report (per good: sites, levels wanted, levels placed by
    building, levels not placed by reason)."""
    goods: dict[str, dict[str, Any]] = {}

    def entry(good: str) -> dict[str, Any]:
        return goods.setdefault(good, {"sites": 0, "on_rgo": 0, "unowned": 0, "site_levels": 0, "placed": Counter(), "missing": Counter()})

    for tag in sorted(plan.sites):
        for site in sorted(plan.sites[tag], key=lambda s: (-s.tier, s.good)):
            row = entry(site.good)
            row["sites"] += 1
            if tag not in sim.locations:
                row["unowned"] += 1
                continue
            if raw_material(sim.locations[tag]) == site.good:
                row["on_rgo"] += 1
                continue
            want = plan.levels.get(tag)
            if want is None:
                row["missing"][REASON_LEVEL] += 1   # locations, not levels: the level is unknown
                continue
            if site.min_age == 1:
                want = plan.want(site.good, want)
            row["site_levels"] += want
            if site.min_age > 1:
                row["missing"][REASON_AGE] += want
                continue
            _take(sim, plan, tag, site.good, want, row)
    jobs = Counter()   # thousands of jobs the placed levels bring, by pop type
    for r in goods.values():
        for key, n in r["placed"].items():
            num = sim.numbers.get(key) or {}
            jobs[str(num.get("pop_type"))] += n * float(num.get("employment_size") or 0.0)
    return {
        "known_sites": sum(r["sites"] for r in goods.values()),
        "on_their_rgo": sum(r["on_rgo"] for r in goods.values()),
        "on_unowned_land": sum(r["unowned"] for r in goods.values()),
        "site_levels": sum(r["site_levels"] for r in goods.values()),
        "placed_levels": sum(sum(r["placed"].values()) for r in goods.values()),
        "missing_by_reason": dict(sum((r["missing"] for r in goods.values()), Counter())),
        "jobs_k_by_pop_type": {k: round(v, 1) for k, v in sorted(jobs.items())},
        "goods": {g: {**r, "placed": dict(r["placed"]), "missing": dict(r["missing"])} for g, r in sorted(goods.items())},
    }


SPILL_REASONS = ("workers", "max levels", "land / capacity")


def spill(sim, plan: Plan, goods: dict[str, dict[str, Any]]) -> None:
    """Start goods balance: a good the start world makes too little of (scale above 1) and whose RGO locations could
    not take their levels (workers, max levels, land) gets the rest elsewhere: one level per owned location where the
    good's building may stand (its own gate: stone on hills, clay by water or on clay soil, ...) in the good's native
    lands (2026-12-23: horse breeders and bog iron had spilled into Mexico), most populous first, round after round.
    ``row["spilled"]`` counts them."""
    import hashlib

    def people(tag: str) -> float:
        return float(sum((getattr(sim, "est_pops", {}).get(tag) or {}).values()))

    order = sorted(sim.locations, key=lambda t: (-people(t), hashlib.md5(t.encode()).hexdigest()))
    for good in sorted(goods):
        row = goods[good]
        if plan.scale.get(good, 1.0) <= 1.0:
            continue
        left = sum(row["missing"].get(reason, 0) for reason in SPILL_REASONS)
        row["spilled"] = 0
        native = plan.native.get(good)
        for _ in range(2):
            if left <= 0:
                break
            for tag in order:
                if left <= 0:
                    break
                if raw_material(sim.locations[tag]) == good or (native is not None and tag not in native):
                    continue
                trial = {"placed": Counter(), "missing": Counter()}
                _take(sim, plan, tag, good, 1, trial)
                got = sum(trial["placed"].values())
                if got:
                    row["placed"].update(trial["placed"])
                    row["spilled"] += got
                    left -= got
        taken = row["spilled"]
        for reason in SPILL_REASONS:   # what was placed elsewhere is no longer missing
            cut = min(taken, row["missing"].get(reason, 0))
            if cut:
                row["missing"][reason] -= cut
                taken -= cut


def place_own_farms(sim, plan: Plan) -> None:
    """The land's own farm first (2026-12-23, Jan, after a player's suggestion): where the raw material's main building
    is a farm that takes land, the RGO's levels of it are placed before the location's mixed farms. Placed after them,
    464 farm-good locations (1337) held other crops' farms and none of their own: the mix had taken the peasants or
    the land. The land gives its own good the raw-material bonus, so its own farm is also the better one there. Kept in
    ``plan.own_farms``; ``place`` counts them in its report and does not place them again."""
    from prosper_or_perish_constructor.rural_capacity import LAND_FARM_BUILDINGS

    plan.own_farms = {}
    for tag in sorted(sim.locations):
        good = raw_material(sim.locations[tag])
        names = plan.candidates.get(good) or []
        level = plan.levels.get(tag)
        if not names or names[0] not in LAND_FARM_BUILDINGS or level is None:
            continue
        row: dict[str, Counter] = {"placed": Counter(), "missing": Counter()}
        want = plan.want(good, level)
        _take(sim, plan, tag, good, want, row)
        plan.own_farms[tag] = (want, row)


def place(sim, plan: Plan) -> dict[str, Any]:
    """Place the RGO's levels of its main building in every owned RGO location (``Simulation.add``). Returns the report
    (per raw material: locations, RGO levels, levels placed by building, levels not placed by reason)."""
    goods: dict[str, dict[str, Any]] = {}

    def entry(good: str) -> dict[str, Any]:
        return goods.setdefault(good, {"locations": 0, "rgo_levels": 0, "placed": Counter(), "missing": Counter()})

    for tag in sorted(sim.locations):
        good = raw_material(sim.locations[tag])
        if not good:
            continue
        row = entry(good)
        row["locations"] += 1
        want = plan.levels.get(tag)
        if want is None:
            row["missing"][REASON_LEVEL] += 1   # locations, not levels: the level is unknown
            continue
        if tag in plan.own_farms:   # placed before the mixed farms (place_own_farms)
            want, own = plan.own_farms[tag]
            row["rgo_levels"] += want
            row["placed"].update(own["placed"])
            row["missing"].update(own["missing"])
            continue
        want = plan.want(good, want)   # the start goods balance: the world makes about what it uses
        row["rgo_levels"] += want
        _take(sim, plan, tag, good, want, row)
    spill(sim, plan, goods)
    unowned = Counter()
    for tag, loc in getattr(sim, "unowned_locations", {}).items():
        if raw_material(loc):
            unowned[raw_material(loc)] += 1
    for good, n in unowned.items():
        entry(good)["unowned_locations"] = n
    rgo_total = sum(r["rgo_levels"] for r in goods.values())
    placed_total = sum(sum(r["placed"].values()) for r in goods.values())
    jobs = Counter()   # thousands of jobs the placed levels bring, by pop type
    for r in goods.values():
        for key, n in r["placed"].items():
            num = sim.numbers.get(key) or {}
            jobs[str(num.get("pop_type"))] += n * float(num.get("employment_size") or 0.0)
    return {
        "jobs_k_by_pop_type": {k: round(v, 1) for k, v in sorted(jobs.items())},
        "rgo_locations": sum(r["locations"] for r in goods.values()),
        "rgo_levels": rgo_total,
        "placed_levels": placed_total,
        "replaced_share": round(placed_total / rgo_total, 4) if rgo_total else None,
        "missing_by_reason": dict(sum((r["missing"] for r in goods.values()), Counter())),
        "unowned_rgo_locations": sum(unowned.values()),
        "goods_without_building": sorted(g for g, r in goods.items() if not plan.candidates.get(g)),
        "goods": {g: {**r, "placed": dict(r["placed"]), "missing": dict(r["missing"])} for g, r in sorted(goods.items())},
    }


def write_report(report: Mapping[str, Any], path: Path) -> None:
    reasons = sorted({k for r in report["goods"].values() for k in r["missing"]})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["raw_material", "buildings", "locations", "unowned_locations", "rgo_levels", "placed_levels", *reasons])
        for good, r in sorted(report["goods"].items(), key=lambda kv: -kv[1]["rgo_levels"]):
            writer.writerow([good, " ".join(f"{b}:{n}" for b, n in sorted(r["placed"].items(), key=lambda kv: -kv[1])),
                             r["locations"], r.get("unowned_locations", 0), r["rgo_levels"], sum(r["placed"].values()),
                             *(r["missing"].get(k, 0) for k in reasons)])
    sites = report.get("sites")
    sites_path = path.with_name(SITES_REPORT_NAME)
    if not sites:
        if sites_path.is_file():
            sites_path.unlink()
        return
    reasons = sorted({k for r in sites["goods"].values() for k in r["missing"]})
    with sites_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["good", "buildings", "known_sites", "on_their_rgo", "on_unowned_land", "site_levels", "placed_levels", *reasons])
        for good, r in sorted(sites["goods"].items(), key=lambda kv: (-sum(kv[1]["placed"].values()), kv[0])):
            writer.writerow([good, " ".join(f"{b}:{n}" for b, n in sorted(r["placed"].items(), key=lambda kv: -kv[1])),
                             r["sites"], r["on_rgo"], r["unowned"], r["site_levels"], sum(r["placed"].values()),
                             *(r["missing"].get(k, 0) for k in reasons)])
