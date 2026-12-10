"""Great Sites: the shared table, numbers and names (config/great_sites.csv, config/great_sites.toml).

One place for what great_sites.py (sites, modifiers, markers, texts, map mode), great_site_buildings.py (gates, caps,
methods) and the expedition files agree on. Script names (all location scope unless noted):

- static modifier ``pp_site_<id>``: the named site, on its location once known; carries the output bonus.
- variable ``pp_site_<good>`` = tier (1..3): a KNOWN site of that good is here.
- variable ``pp_site_age_<good>`` = min_age (1..6), set with it: buildings unlocked in that age or later work it at depth.
- variable ``pp_site_levels_<good>`` = extra levels, set with it when above 0.
- variable ``pp_site_known`` = number of known sites here.
- variable ``pp_hs_<id>``: this HIDDEN site is here; ``pp_site_hidden_<family>`` = number of hidden sites of the family.
- variables ``pp_hsite_<good>`` = tier and ``pp_hsite_levels_<good>`` = extra levels (when above 0): a HIDDEN site of that
  good is here. Display only (the Resource Sites map mode draws hidden sites from them); nothing else reads them, so a
  hidden site still gives nothing, opens no gate and stays hidden for the expeditions. Removed when the site is found.
- variable ``pp_surveyed_<family>``: an expedition of that family has surveyed this location.
- effect ``pp_reveal_great_sites_<family>``: every hidden site of the family here becomes known.
- trigger ``pp_has_hidden_great_site_<family>``; trigger ``pp_great_site_allows_<good>_age_<a>``: a known site of the
  good is here and a building unlocked in age a may work it.
"""

from __future__ import annotations

import csv
import tomllib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

TABLE = Path("config/great_sites.csv")
CONFIG = Path("config/great_sites.toml")
LEVEL_SCALING = Path("config/level_scaling.toml")
FAMILIES = ("minerals", "coastal", "land")
TIERS = (1, 2, 3)
AGES = (1, 2, 3, 4, 5, 6)
TIER_NAMES = {1: "notable", 2: "major", 3: "legendary"}


@dataclass(frozen=True)
class Site:
    id: str
    good: str
    location: str
    tier: int  # 1 notable, 2 major, 3 legendary
    state: str  # known (at game start) | hidden
    min_age: int  # 1..6
    family: str  # minerals | coastal | land
    title: str
    desc: str
    vanilla_modifier: str = ""  # vanilla's historical base modifier that is this site (the location template attaches it)
    keep_value: bool = False  # its value is set elsewhere in the mod (the Nile delta): the site joins, the number stays
    # 2026-12-10 (Jan): the world age from which its works may stand, when history starts later than min_age (which is
    # capped at the good's latest building age: every chili and clove site opened in age 1); 1 = from the start
    open_age: int = 1

    @property
    def known(self) -> bool:
        return self.state == "known"

    @property
    def vanilla(self) -> bool:
        return bool(self.vanilla_modifier)

    @property
    def modifier(self) -> str:
        """The location modifier that is the site: vanilla's own key for a vanilla site (already on the location from
        the map's location template, so never added by script), else ``pp_site_<id>``."""
        return self.vanilla_modifier or f"pp_site_{self.id}"

    @property
    def hidden_variable(self) -> str:
        return f"pp_hs_{self.id}"


@dataclass(frozen=True)
class Config:
    output: dict[int, Decimal]  # tier -> local_<good>_output_modifier
    levels: dict[int, Decimal]  # tier -> share of the good group's deep_stack
    method_add_on: Decimal
    expedition: dict[str, float]
    map_shows_hidden: bool = False  # [map_mode] shows_hidden: the map mode also draws the sites not found yet


def known_variable(good: str) -> str:
    return f"pp_site_{good}"


def age_variable(good: str) -> str:
    return f"pp_site_age_{good}"


def open_variable(good: str) -> str:
    """The world age from which a known site's works may stand (set only when above 1)."""
    return f"pp_site_open_{good}"


def levels_variable(good: str) -> str:
    return f"pp_site_levels_{good}"


def hidden_family_variable(family: str) -> str:
    return f"pp_site_hidden_{family}"


def hidden_display_variable(good: str) -> str:
    return f"pp_hsite_{good}"


def hidden_levels_variable(good: str) -> str:
    return f"pp_hsite_levels_{good}"


def surveyed_variable(family: str) -> str:
    return f"pp_surveyed_{family}"


def reveal_effect(family: str) -> str:
    return f"pp_reveal_great_sites_{family}"


def hidden_trigger(family: str) -> str:
    return f"pp_has_hidden_great_site_{family}"


def allows_trigger(good: str, age: int) -> str:
    return f"pp_great_site_allows_{good}_age_{age}"


def load_sites(repo: Path) -> list[Site]:
    with (Path(repo) / TABLE).open(encoding="utf-8", newline="") as handle:
        sites = [Site(r["id"], r["good"], r["location"], int(r["tier"]), r["state"], int(r["min_age"]), r["family"],
                      r["title"], r["desc"], r.get("modifier", ""), bool(r.get("keep")), int(r.get("open_age") or 1))
                 for r in csv.DictReader(handle)]
    ids = [site.id for site in sites]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{TABLE}: duplicate site ids")
    pairs = [(site.location, site.good) for site in sites]
    if len(pairs) != len(set(pairs)):
        raise ValueError(f"{TABLE}: two sites of one good on one location")
    for site in sites:
        if (site.tier not in TIERS or site.state not in ("known", "hidden") or site.min_age not in AGES
                or site.family not in FAMILIES or site.open_age not in AGES):
            raise ValueError(f"{TABLE}: {site.id} has a value outside its range")
        if site.vanilla and not site.known:
            raise ValueError(f"{TABLE}: {site.id} is a vanilla site (always on its location) and cannot be hidden")
    return sites


def load_config(repo: Path) -> Config:
    raw = tomllib.loads((Path(repo) / CONFIG).read_text(encoding="utf-8"))
    return Config({int(k): Decimal(str(v)) for k, v in raw["output"].items()},
                  {int(k): Decimal(str(v)) for k, v in raw["levels"].items()},
                  Decimal(str(raw["method"]["add_on"])), dict(raw["expedition"]),
                  bool(raw["map_mode"]["shows_hidden"]))


def deep_stacks(repo: Path) -> dict[str, int]:
    """good -> the deep_stack of its level-scaling group (goods without a producing building are not in it)."""
    raw = tomllib.loads((Path(repo) / LEVEL_SCALING).read_text(encoding="utf-8"))
    return {good: int(group["deep_stack"]) for group in raw["groups"].values() for good in group["goods"]}


def extra_levels(site: Site, config: Config, stacks: dict[str, int]) -> int:
    """Extra levels of the good's buildings on this site once known (0 for a notable site or a good without buildings)."""
    share = config.levels.get(site.tier)
    if share is None or site.good not in stacks:
        return 0
    return int((share * stacks[site.good]).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def building_ages(mod_root: Path, vanilla_root: Path) -> dict[str, int]:
    """building -> the age (1..6) of the earliest advance that unlocks it; a building no advance unlocks is not listed
    (it is there from the start: age 1)."""
    from prosper_or_perish_constructor import start_technology as st

    ages: dict[str, int] = {}
    for advance in st.effective_advances(vanilla_root, mod_root, skip=(), mod_last=True).values():
        parts = advance.age.split("_")
        if len(parts) < 2 or not parts[1].isdigit():
            continue
        for value in st._values(advance.body, "unlock_building"):
            if isinstance(value, str):
                ages[value] = min(ages.get(value, 6), int(parts[1]))
    return ages
