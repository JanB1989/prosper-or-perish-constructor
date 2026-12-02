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
- Placed through ``Simulation.add`` after the rural start buildings and before the food chain, so every existing rule
  holds: the owner's starting technology group (ladder advances), rank, ``location_potential`` and ``allow``, max levels,
  land and population capacity, and the location's workers. A building whose every unlocking advance is of a later age
  is held by nobody at the start. The levels add to what the start placement already places there.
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


@dataclass
class Plan:
    levels: dict[str, int]                 # owned location -> RGO level at game start
    candidates: dict[str, list[str]]       # raw material -> buildings in the order they are tried
    later_only: frozenset[str]             # buildings only advances of a later age unlock


def rgo_levels(repo: Path) -> dict[str, int]:
    from prosper_or_perish_constructor.job_room import START_LABORERS

    path = Path(repo) / START_LABORERS
    if not path.is_file():
        raise ValueError(f"rgo buildings: {START_LABORERS} is missing (tools/start_laborers.py)")
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["location"]: int(float(row["rgo_level"])) for row in csv.DictReader(handle)}


CANDIDATES_CSV = Path("config/rgo_building_candidates.csv")
_CANDIDATES_HEADER = ("raw_material", "building", "later_age_only")




def prepare(*, repo: Path, known: set[str] | frozenset[str]) -> Plan:
    path = Path(repo) / CANDIDATES_CSV
    if not path.is_file():
        raise ValueError(f"rgo buildings: {CANDIDATES_CSV} is missing (written before the stage by ppc build / ppc sync)")
    candidates: dict[str, list[str]] = defaultdict(list)
    later: set[str] = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["building"] in known:
                candidates[row["raw_material"]].append(row["building"])
            if row["later_age_only"] == "yes":
                later.add(row["building"])
    return Plan(levels=rgo_levels(repo), candidates=dict(candidates), later_only=frozenset(later))


def raw_material(loc: Mapping[str, Any]) -> str:
    return str(loc.get("raw_material") or "").split(":")[-1]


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
        row["rgo_levels"] += want
        names = plan.candidates.get(good) or []
        if not names:
            row["missing"][REASON_NONE] += want
            continue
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
