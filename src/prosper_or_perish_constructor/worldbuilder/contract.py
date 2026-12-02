"""Load and validate a World Builder handover directory (see EU5WorldBuilder handover.py).

All people values are physical people; 1 game capacity unit = 1,000 people.
"""

from __future__ import annotations

import json
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import polars as pl

PEOPLE_PER_UNIT = 1000.0
REQUIRED_FILES = (
    "contract.json",
    "attribute_rows.csv",
    "building_types.csv",
    "location_buildings.csv",
    "location_targets.csv",
    "location_attributes.csv",
    "goods_floor.csv",
)


@dataclass(frozen=True)
class WorldBuilderConfig:
    """``[worldbuilder]`` section of constructor.toml."""

    handover: Path
    geography_export: Path
    building_map: dict[str, str]
    farm_land: dict[str, dict[str, float]]
    farm_classes: dict[str, list[str]]
    level_scale: dict[str, float]
    level_limit: int
    sync_geography: bool
    raw: dict[str, Any] = field(default_factory=dict)
    niche: dict[str, dict[str, Any]] = field(default_factory=dict)
    compat_files: list[str] = field(default_factory=list)
    compat_removed: dict[str, list[str]] = field(default_factory=dict)
    compat_replacements: dict[str, list[tuple[str, str, int]]] = field(default_factory=dict)


def load_config(repo: Path, project: Path) -> WorldBuilderConfig:
    raw = tomllib.loads(project.read_text(encoding="utf-8"))
    section = raw.get("worldbuilder")
    if not isinstance(section, dict):
        raise ValueError(f"{project}: missing [worldbuilder] section")

    def path_of(key: str) -> Path:
        value = section.get(key)
        if not value:
            raise ValueError(f"{project}: [worldbuilder].{key} is required")
        path = Path(str(value)).expanduser()
        return path if path.is_absolute() else (repo / path).resolve()

    buildings = section.get("buildings") if isinstance(section.get("buildings"), dict) else {}
    farm = section.get("farm_land") if isinstance(section.get("farm_land"), dict) else {}
    farm_land = {k: {"land": float(v["land"]), "reserve": float(v["reserve"])} for k, v in farm.items() if isinstance(v, dict) and "land" in v}
    farm_classes = {k: [str(x) for x in v] for k, v in (farm.get("classes") or {}).items()} if isinstance(farm.get("classes"), dict) else {}
    scale = section.get("level_scale") if isinstance(section.get("level_scale"), dict) else {}
    compat = section.get("compat") if isinstance(section.get("compat"), dict) else {}
    niche_raw = buildings.get("niche") if isinstance(buildings.get("niche"), dict) else {}
    niche = {
        str(k): {"family": str(v["family"]), "strength": float(v.get("strength", 1.5)), "lock": [str(x) for x in (v.get("lock") or [])],
                 "gate": v.get("gate", []), "place_at_start": bool(v.get("place_at_start", False)),
                 "upgrades": str(v["upgrades"]) if v.get("upgrades") else None}
        for k, v in niche_raw.items() if isinstance(v, dict) and v.get("family")
    }
    return WorldBuilderConfig(
        handover=path_of("handover"),
        geography_export=path_of("geography_export"),
        building_map={str(k): str(v) for k, v in (buildings.get("map") or {}).items()},
        niche=niche,
        compat_files=[str(x) for x in (compat.get("vanilla_files") or [])],
        compat_removed={str(k): [str(x) for x in v] for k, v in (compat.get("removed_objects") or {}).items()},
        compat_replacements={str(e["file"]): [(str(r["find"]), str(r["with"]), int(r.get("count", 1))) for r in e.get("replace") or []]
                             for e in compat.get("replacements") or []},
        farm_land=farm_land,
        farm_classes=farm_classes,
        level_scale={str(k): float(v) for k, v in scale.items()},
        level_limit=int(section.get("level_limit", 20)),
        sync_geography=bool(section.get("sync_geography", True)),
        raw=section,
    )


@dataclass(frozen=True)
class Contract:
    root: Path
    meta: dict[str, Any]
    attribute_rows: pl.DataFrame
    building_types: pl.DataFrame
    location_buildings: pl.DataFrame
    location_targets: pl.DataFrame
    location_attributes: pl.DataFrame
    goods_floor: pl.DataFrame

    @property
    def features(self) -> list[str]:
        return [str(f) for f in self.meta["attributes"]["features"]]

    @property
    def goods(self) -> list[str]:
        return sorted(c.removeprefix("output_") for c in self.attribute_rows.columns if c.startswith("output_"))

    @property
    def version(self) -> str:
        return str(self.meta.get("version", self.root.name))

    @property
    def people_per_development_point(self) -> float:
        """Flat people of capacity per development point (a known term of the capacity model; 0 when absent)."""
        return float(self.meta.get("attributes", {}).get("capacity_people_per_development_point", 0.0))


def gate_matches(rules: list[dict[str, list[str]]], attributes: Mapping[str, object]) -> bool:
    """Evaluate the OR-of-ANDs gate written into location_potential (CSV booleans are lowercase)."""
    return not rules or any(all(str(attributes.get(key, "")).lower() in {str(v).lower() for v in values}
                               for key, values in rule.items()) for rule in rules)


def unreachable_cap_terms(building_types: pl.DataFrame, attributes: pl.DataFrame) -> dict[str, list[dict[str, Any]]]:
    """Building -> the class terms of its cap equation that no location can ever meet.

    The World Builder fit writes a term for every attribute class, also for classes the building's own gate rules
    out (irrigated fields in a mediterranean climate): nothing pins those numbers and no cap ever reads them, but
    the attribute tooltips listed them. A term is reachable when at least one location that passes the gate of the
    building, or of any building sharing its cap group, has the class. Niche members only narrow their family's gate,
    so they add no locations."""
    rows = list(building_types.iter_rows(named=True))
    locations = list(attributes.iter_rows(named=True))
    grouped = "cap_group" in building_types.columns
    present: dict[str, dict[str, set[str]]] = {}
    for row in rows:
        gate = json.loads(str(row["gate_json"])) if row.get("gate_json") else []
        pool = present.setdefault(str((grouped and row.get("cap_group")) or row["building"]), {})
        for location in locations:
            if gate_matches(gate, location):
                for attribute, value in location.items():
                    pool.setdefault(attribute, set()).add(str(value).lower())
    dead: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        pool = present[str((grouped and row.get("cap_group")) or row["building"])]
        terms = json.loads(str(row["cap_equation_json"]))["class_terms"]
        dead[str(row["building"])] = [t for t in terms if str(t["value"]).lower() not in pool.get(str(t["attribute"]), set())]
    return dead


def drop_unreachable_cap_terms(building_types: pl.DataFrame, attributes: pl.DataFrame) -> pl.DataFrame:
    """``building_types`` with every unreachable class term (``unreachable_cap_terms``) taken out of its cap equation.
    Computed from the handover on every load, so a changed gate or geography moves the rows with it."""
    dead = unreachable_cap_terms(building_types, attributes)
    equations = []
    for row in building_types.iter_rows(named=True):
        equation = json.loads(str(row["cap_equation_json"]))
        gone = {(str(t["attribute"]), str(t["value"])) for t in dead[str(row["building"])]}
        equation["class_terms"] = [t for t in equation["class_terms"] if (str(t["attribute"]), str(t["value"])) not in gone]
        equations.append(json.dumps(equation))
    return building_types.with_columns(pl.Series("cap_equation_json", equations, dtype=pl.String))


def load_contract(root: Path) -> Contract:
    root = Path(root)
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        raise FileNotFoundError(f"handover {root} is missing: {', '.join(missing)}")
    meta = json.loads((root / "contract.json").read_text(encoding="utf-8"))
    if str(meta.get("schema_version", "")).split(".")[0] != "1":
        raise ValueError(f"unsupported handover schema {meta.get('schema_version')!r}")
    read = lambda name, **kw: pl.read_csv(root / name, infer_schema_length=100000, **kw)  # noqa: E731
    rows = read("attribute_rows.csv").with_columns(pl.col("value").cast(pl.String))
    attrs = read("location_attributes.csv").with_columns([pl.col(c).cast(pl.String) for c in meta["attributes"]["features"]])
    return Contract(
        root=root,
        meta=meta,
        attribute_rows=rows,
        building_types=drop_unreachable_cap_terms(read("building_types.csv"), attrs),
        location_buildings=read("location_buildings.csv"),
        location_targets=read("location_targets.csv"),
        location_attributes=attrs,
        goods_floor=read("goods_floor.csv"),
    )


def units(people: float) -> float:
    """People to game capacity units, two decimals."""
    return round(float(people) / PEOPLE_PER_UNIT, 2)
