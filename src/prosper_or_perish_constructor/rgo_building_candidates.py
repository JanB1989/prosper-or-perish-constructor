"""The Zero RGO Output experiment's candidate table (2026-12-02): per raw material the buildings the start step
tries in place of the RGO (``worldbuilder/rgo_buildings.py``), written to ``config/rgo_building_candidates.csv``
before the World Builder stage of ``ppc build`` / ``ppc sync``. It reads the building, method and advance files and
the blueprints; the stage reads only the table, so an advance or method edit does not rerun the start setup, and
this module stays out of the stage's imports and fingerprint."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from prosper_or_perish_constructor.worldbuilder.rgo_buildings import CANDIDATES_CSV, _CANDIDATES_HEADER, RgoBuildingsConfig

_LABOUR_CLASS = re.compile(r"^labour:\s*\n\s+class:\s*(\S+)\s*$", re.M)
_TAG = re.compile(r"^tag:\s*(\S+)", re.M)


def labour_classes(repo: Path) -> dict[str, str]:
    """building -> its blueprint's labour class (production_labour.py)."""
    out: dict[str, str] = {}
    for path in sorted((Path(repo) / "blueprints/accepted/buildings").glob("*.yml")):
        text = path.read_text(encoding="utf-8-sig")
        tag, labour = _TAG.search(text), _LABOUR_CLASS.search(text)
        if tag and labour:
            out[tag.group(1)] = labour.group(1)
    return out


def main_good_producers(repo: Path, project: Path, mod_root: Path, vanilla_root: Path) -> dict[str, list[str]]:
    """raw material -> tier-0, player-buildable, primary-labour buildings whose main good it is."""
    from prosper_or_perish_constructor import construction_plan as cp
    from prosper_or_perish_constructor import market_short_weight
    from prosper_or_perish_constructor.location_profiles import _player_buildable, tier_depths

    main_good = market_short_weight.apply(Path(project), Path(mod_root), Path(vanilla_root), write=False).main_good
    database = cp._database(Path(mod_root), Path(vanilla_root), cp.BUILDING_TYPES)
    depths = tier_depths(database)
    classes = labour_classes(repo)
    out: dict[str, list[str]] = defaultdict(list)
    for building, good in sorted(main_good.items()):
        keys, body = database.get(building, ({}, ""))
        if depths.get(building, 1) != 0 or not _player_buildable(keys, body):
            continue
        labour = classes.get(building)
        if labour is not None and not labour.startswith("primary"):
            continue
        out[good].append(building)
    return dict(out)


def later_age_only(mod_root: Path, vanilla_root: Path) -> frozenset[str]:
    """Buildings that advances unlock, none of them a first-age advance: no country holds them at game start."""
    from prosper_or_perish_constructor import start_technology as st

    ages: dict[str, set[str]] = defaultdict(set)
    for advance in st.effective_advances(Path(vanilla_root), Path(mod_root)).values():
        for value in st._values(advance.body, "unlock_building"):
            if isinstance(value, str):
                ages[value].add(advance.age)
    return frozenset(b for b, found in ages.items() if st.AGE1 not in found)


def site_gated(repo: Path, project: Path, mod_root: Path, vanilla_root: Path) -> dict[str, str]:
    """building -> the good whose known first-age Great Site opens its gate off the RGO (great_site_buildings.py: the
    producers bound to their raw material, of the first age). Empty without the sites table."""
    from prosper_or_perish_constructor import great_site_buildings
    from prosper_or_perish_constructor import great_sites_data as gsd

    if not (Path(repo) / gsd.TABLE).is_file():
        return {}
    bound = great_site_buildings.bound_buildings(Path(repo), Path(project), Path(mod_root), Path(vanilla_root))
    return {building: good for building, (good, age) in bound.items() if age <= 1}


def render_candidates(repo: Path, project: Path) -> str:
    """The candidate table: per raw material the buildings in the order the start step tries them, whether only
    later-age advances unlock the building, and whether a known first-age Great Site of the good opens its gate. Built from the building, method and advance files, so the World Builder
    stage reads this table instead (an advance or method edit does not rerun the start setup)."""
    import tomllib

    from prosper_or_perish_constructor.start_technology import MOD_FOLDER

    from prosper_or_perish_constructor.worldbuilder import crop_allocation as ca
    from prosper_or_perish_constructor.worldbuilder import start_placement as sp
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root as find_vanilla

    raw = tomllib.loads(Path(project).read_text(encoding="utf-8-sig"))
    section = raw.get("worldbuilder") or {}
    start = sp.StartConfig.from_raw(section.get("start"))
    config = RgoBuildingsConfig.from_raw((section.get("start") or {}).get("rgo_buildings"))
    crop_buildings = ca.load_crop_config({"worldbuilder": section}, repo=repo).buildings
    mod_root, vanilla = Path(repo) / "mod" / MOD_FOLDER, find_vanilla(Path(repo), Path(project))
    producers = main_good_producers(repo, project, mod_root, vanilla)
    later = later_age_only(mod_root, vanilla)
    site_bound = site_gated(repo, project, mod_root, vanilla)
    rows = []
    for good in sorted(set(producers) | set(start.processors) | set(crop_buildings) | set(config.buildings)):
        names: list[str] = list(config.buildings.get(good, ()))
        spec = start.processors.get(good) or {}
        names += [str(spec[k]) for k in ("building", "coastal_building") if spec.get(k)]
        if good in crop_buildings:
            names.append(str(crop_buildings[good]))
        names += producers.get(good, [])
        rows += [(good, name, "yes" if name in later else "no", "yes" if site_bound.get(name) == good else "no")
                 for name in dict.fromkeys(names)]
    return "".join(",".join(row) + "\n" for row in [_CANDIDATES_HEADER, *rows])


def refresh_candidates(repo: Path, project: Path) -> bool:
    """Rewrite the candidate table when the step is switched on and the table changed; True if it was rewritten.
    Runs before the World Builder stage of ``ppc build`` / ``ppc sync`` (cli ``_refresh_start_building_table``)."""
    if not RgoBuildingsConfig.from_project(project).enabled:
        return False
    path = Path(repo) / CANDIDATES_CSV
    text = render_candidates(repo, project)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.write_text(text, encoding="utf-8", newline="\n")
    return True
