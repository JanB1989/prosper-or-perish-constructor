"""Little Ice Age by region and good (2026-12-16, Jan: "hit the regions that were historically hit, and by roughly the
magnitude they deserve").

Vanilla's situation ``little_ice_age`` (1645 to 1715, the Maunder Minimum) gives ``harsh_winters_modifier`` to every
location of 38 regions, from Iberia to Japan and Mesoamerica; PP had turned that modifier into flat crop output cuts
(wheat and millet -0.38, rice -0.30 ...), the same everywhere. Measured on run 606e3392 (5-year saves, market supply
against the recipes' nominal output): -25 % to -37 % wheat, about -27 % rice for 70 years, in Normandy as in Jiangnan.
East Asia's growth stopped for the whole window (+0.2 %/yr before and after, 0.0 during), Europe's did not move: the cut
reaches food only through the staple market (kitchens, Yards, Taverns buy the crop), and Asian stores are thinner.

This pass writes a same-path copy of vanilla's ``situations/little_ice_age.txt`` that gives each location the modifier
of its ZONE instead (``config/little_ice_age.toml``): a zone is a list of game regions, optionally narrowed to
climates, with the average share of each good's output the period cost there (``loss``, percent, from the historical
research in ``pp_workspace/little_ice_age/research``). A location takes the first zone in file order that matches it.

A goods output modifier adds to the location's other output modifiers (raw material bonus, World Builder climate rows,
level scaling, store curve, sites, advances), so a line L takes L / (1 + S) of the output. 1 + S per zone and good is
MEASURED (``config/little_ice_age_multipliers.csv``, written by ``tools/little_ice_age_multipliers.py``): until
2026-12-16 every location of vanilla's 38 regions had the same lines for the 70 years, so the runs show the cut each
line really made per zone (5-year saves, market output against the recipes' output, trend plus a step inside the
window), and 1 + S = old line / cut; zones the old rule did not reach, and noisy ones, lean on the good's pooled value.
Line = loss / 100 x that multiplier, so the zone loses its researched share in the game.

Timing stays vanilla's (the situation's start and end are the historical Maunder Minimum, not a date the run decides).
Zones with ``cold = true`` get vanilla's extended winter on their regions' areas: the engine's winter, vanilla's
winter events and the three situation actions read it. Drought zones get the modifier only. ``harsh_winters_modifier``
is no longer given. Vanilla's events and actions run as before.

``tests/little_ice_age_vanilla_pins.csv`` holds a hash of the vanilla file; a test fails when vanilla changes it
(``ppc little-ice-age pin`` after review).
"""

from __future__ import annotations

import csv
import hashlib
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

MOD_FOLDER = "pp"
CONFIG = Path("config") / "little_ice_age.toml"
MULTIPLIERS = Path("config") / "little_ice_age_multipliers.csv"
VANILLA = Path("in_game/common/situations/little_ice_age.txt")
SITUATION = VANILLA  # same-path copy
MODIFIERS = Path("main_menu/common/static_modifiers/pp_little_ice_age_modifiers.txt")
TRIGGERS = Path("in_game/common/scripted_triggers/pp_little_ice_age_triggers.txt")
LOC = Path("main_menu/localization/english/pp_little_ice_age_l_english.yml")
PINS_PATH = Path("tests") / "little_ice_age_vanilla_pins.csv"
HEADER = ("# PP: written by `uv run ppc little-ice-age apply` (src/prosper_or_perish_constructor/little_ice_age.py) "
          "from config/little_ice_age.toml; do not edit.")
DECIMALS = 3
TRIGGER = "pp_lia_affected_location"


class LiaError(ValueError):
    pass


@dataclass(frozen=True)
class Zone:
    key: str
    name: str
    desc: str
    regions: tuple[str, ...]
    areas: tuple[str, ...]
    climates: tuple[str, ...]
    cold: bool
    loss: dict[str, float]

    @property
    def modifier(self) -> str:
        return f"pp_lia_{self.key}"

    def lines(self, multipliers: dict[tuple[str, str], float]) -> list[tuple[str, float]]:
        out = []
        for good, loss in self.loss.items():
            value = round(-loss / 100 * factor(multipliers, self.key, good), DECIMALS)
            if value:
                out.append((good, value))
        return out


def factor(multipliers: dict[tuple[str, str], float], zone: str, good: str) -> float:
    try:
        return multipliers[(zone, good)]
    except KeyError:
        raise LiaError(f"no measured multiplier for {zone} / {good}: run uv run python tools/little_ice_age_multipliers.py") from None


@dataclass
class Config:
    zones: list[Zone]
    multiplier: dict[tuple[str, str], float]


@dataclass
class Result:
    zones: list[Zone] = field(default_factory=list)
    changed: list[Path] = field(default_factory=list)
    generated: dict[Path, bytes] = field(default_factory=dict)


def load(repo: Path) -> Config:
    with (Path(repo) / CONFIG).open("rb") as handle:
        raw = tomllib.load(handle)
    zones = []
    for key, z in raw.get("zones", {}).items():
        zone = Zone(
            key=key, name=z["name"], desc=z["desc"], regions=tuple(z.get("regions", ())), areas=tuple(z.get("areas", ())),
            climates=tuple(z.get("climates", ())), cold=bool(z.get("cold", False)),
            loss={g: float(v) for g, v in z.get("loss", {}).items()})
        if not zone.regions and not zone.areas:
            raise LiaError(f"zone {key}: no regions and no areas")
        zones.append(zone)
    return Config(zones=zones, multiplier=read_multipliers(repo))


def read_multipliers(repo: Path) -> dict[tuple[str, str], float]:
    """``config/little_ice_age_multipliers.csv`` (tools/little_ice_age_multipliers.py): 1 + the location's other
    output modifiers of the good, as the zone's old cut in the runs measured it; empty before the tool first ran."""
    path = Path(repo) / MULTIPLIERS
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {(r["zone"], r["good"]): float(r["multiplier"]) for r in rows}


# ------------------------------------------------------------------------------------------------------- the text

def _fmt(value: float) -> str:
    return f"{value:.{DECIMALS}f}".rstrip("0").rstrip(".")


def zone_of(config: Config, area: str, region: str, climate: str | None) -> str | None:
    """The zone a location takes: the first in file order whose regions or areas hold it (and climates, if set)."""
    for zone in config.zones:
        if (region in zone.regions or area in zone.areas) and (not zone.climates or climate in zone.climates):
            return zone.key
    return None

def modifiers_text(config: Config) -> str:
    out = [HEADER, ""]
    for zone in config.zones:
        out.append(f"{zone.modifier} = {{")
        out.append("\tgame_data = {")
        out.append("\t\tcategory = location")
        out.append("\t}")
        for good, value in zone.lines(config.multiplier):
            out.append(f"\tlocal_{good}_output_modifier = {_fmt(value)}"
                       f" # {zone.loss[good]:g} % of output x {factor(config.multiplier, zone.key, good):g}")
        out.append("}")
        out.append("")
    return "\n".join(out)


def triggers_text(config: Config) -> str:
    body = "\n".join(f"\t\thas_location_modifier = {zone.modifier}" for zone in config.zones)
    return (f"{HEADER}\n\n# A location the Little Ice Age hits (any zone's modifier).\n{TRIGGER} = {{\n\tOR = {{\n{body}\n"
            "\t}\n}\n")


def on_start_block(config: Config) -> str:
    """Zones in file order; a location an earlier zone took is skipped (first zone that matches wins)."""
    lines = []
    winter: list[str] = []
    for zone in config.zones:
        lines.append(f"\t\t# {zone.name}")
        cond = ["is_ownable = yes"]
        if zone.climates:
            cond.append("OR = { " + " ".join(f"climate = {c}" for c in zone.climates) + " }")
        cond.append(f"NOT = {{ {TRIGGER} = yes }}")
        body = (f"every_location_in_area = {{ limit = {{ {' '.join(cond)} }} "
                f"add_location_modifier = {{ modifier = {zone.modifier} mode = add_and_extend years = -1 }} }}")
        for area in zone.areas:
            lines.append(f"\t\tarea:{area}_area = {{ {body} }}")
        for region in zone.regions:
            lines.append(f"\t\tregion:{region}_region = {{ every_area_in_region = {{ {body} }} }}")
        if zone.cold:
            winter += [f"\t\tarea:{a}_area = {{ add_extended_winter = this }}" for a in zone.areas]
            winter += [f"\t\tregion:{r}_region = {{ every_area_in_region = {{ add_extended_winter = this }} }}"
                       for r in zone.regions]
    winter = list(dict.fromkeys(winter))
    return ("\t\t# PP: extended winter where the zone is a cold one (config/little_ice_age.toml, cold = true)\n"
            + "\n".join(winter) + "\n\t\t# PP: each location its zone's modifier (first zone that matches)\n" + "\n".join(lines))


def on_ended_block(config: Config) -> str:
    removes = "\n".join(f"\t\t\t\tremove_location_modifier = {zone.modifier}" for zone in config.zones)
    return ("\t\tevery_area = {\n\t\t\tevery_location_in_area = {\n" + removes
            + "\n\t\t\t\tremove_location_modifier = harsh_winters_modifier # saves started on vanilla's rule\n"
            "\t\t\t}\n\t\t\tremove_extended_winter = this \n\t\t} ")


# Exact pieces of vanilla's file and what replaces them (each must occur once: else vanilla changed, review).
def replacements(config: Config, vanilla: str) -> list[tuple[str, str]]:
    start_lo = vanilla.index("\t\tregion:scandinavian_region")
    start_hi = vanilla.index("\t\tevery_country = {", start_lo)
    old_start = vanilla[start_lo:start_hi]
    if "harsh_winters_modifier" not in old_start or "every_area = {" not in old_start:
        raise LiaError("vanilla on_start changed: no region list / harsh_winters_modifier block; review little_ice_age.py")
    end_lo = vanilla.index("\t\tevery_area = {\n\t\t\tevery_location_in_area = {\n\t\t\t\tremove_location_modifier")
    end_hi = vanilla.index("} ", vanilla.index("remove_extended_winter = this", end_lo)) + 2
    return [
        (old_start, on_start_block(config) + "\n\n\t\t# vanilla: winter events for countries whose capital lies in an "
                                             "extended winter area\n"),
        (vanilla[end_lo:end_hi], on_ended_block(config)),
        ("\tvisible = {\n\t\tcapital ?= {\n\t\t\tarea = {\n\t\t\t\thas_extended_winter = yes\n\t\t\t}\n\t\t}\n\t}",
         "\tvisible = {\n\t\tcapital ?= {\n\t\t\tOR = {\n\t\t\t\tarea = { has_extended_winter = yes }\n"
         f"\t\t\t\t{TRIGGER} = yes\n\t\t\t}}\n\t\t}}\n\t}}"),
        ("\t\t\tlimit = {\t\n\t\t\t\tarea = {\n\t\t\t\t\thas_extended_winter = yes\n\t\t\t\t}\n\t\t\t}\n"
         "\t\t\tcustom_tooltip = affected_by_extended_winters_tt",
         f"\t\t\tlimit = {{ {TRIGGER} = yes }}\n\t\t\tcustom_tooltip = pp_lia_affected_tt"),
        ("\t\telse_if = {\n\t\t\tlimit = {\t\n\t\t\t\tarea = {\n\t\t\t\t\thas_extended_winter = yes\n\t\t\t\t}\n\t\t\t}\n"
         "\t\t\tvalue = define:NMapColors|MAP_COLOR_HIGH",
         f"\t\telse_if = {{\n\t\t\tlimit = {{ {TRIGGER} = yes }}\n\t\t\tvalue = define:NMapColors|MAP_COLOR_HIGH"),
        ('desc = "STATIC_MODIFIER_NAME_harsh_winters_modifier"', 'desc = "PP_LIA_LEGEND"'),
    ]


def situation_text(config: Config, vanilla: str) -> str:
    text = vanilla.lstrip("﻿").replace("\r\n", "\n")
    for old, new in replacements(config, text):
        found = text.count(old)
        if found != 1:
            raise LiaError(f"expected one {old[:60]!r} in vanilla's little_ice_age.txt, found {found}; vanilla changed")
        text = text.replace(old, new)
    return ("﻿# PP: same-path copy of vanilla's situation, written by `uv run ppc little-ice-age apply` "
            "(src/prosper_or_perish_constructor/little_ice_age.py, config/little_ice_age.toml); do not edit.\n" + text)


def _yml(value: str) -> str:
    return value.replace('"', '\\"')


def loc_text(config: Config) -> str:
    out = ["﻿l_english:"]
    for zone in config.zones:
        out.append(f' {zone.modifier}: "{_yml(zone.name)}"')
        out.append(f' {zone.modifier}_desc: "{_yml(zone.desc)}"')
    out.append(' pp_lia_affected_tt: "This location suffers the colder, less reliable seasons of the Little Ice Age."')
    out.append(' PP_LIA_LEGEND: "Little Ice Age"')
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------------- apply

def _game_root(repo: Path, project: Path, vanilla_root: Path | None) -> Path:
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root as configured

    return game_root(Path(vanilla_root) if vanilla_root is not None else configured(repo, project))


def plan(repo: Path, game_root: Path) -> Result:
    config = load(repo)
    vanilla = (game_root / VANILLA).read_text(encoding="utf-8-sig")
    result = Result(zones=config.zones)
    result.generated = {
        SITUATION: situation_text(config, vanilla).encode("utf-8"),
        MODIFIERS: ("﻿" + modifiers_text(config)).encode("utf-8"),
        TRIGGERS: ("﻿" + triggers_text(config)).encode("utf-8"),
        LOC: loc_text(config).encode("utf-8"),
    }
    return result


def apply(repo: Path, project: Path, mod_root: Path | None = None, vanilla_root: Path | None = None, *,
          write: bool = True) -> Result:
    repo = Path(repo)
    mod_root = Path(mod_root) if mod_root is not None else repo / "mod" / MOD_FOLDER
    result = plan(repo, _game_root(repo, project, vanilla_root))
    for rel, data in result.generated.items():
        path = mod_root / rel
        if not path.is_file() or path.read_bytes() != data:
            result.changed.append(rel)
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
    return result


def file_hash(path: Path) -> str:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def current_pin(game_root: Path) -> str:
    return file_hash(Path(game_root) / VANILLA)


def read_pin(repo: Path) -> str | None:
    path = Path(repo) / PINS_PATH
    if not path.is_file():
        return None
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return rows[0]["vanilla_hash"] if rows else None


def write_pin(repo: Path, project: Path, vanilla_root: Path | None = None) -> str:
    pin = current_pin(_game_root(Path(repo), project, vanilla_root))
    with (Path(repo) / PINS_PATH).open("w", encoding="utf-8", newline="") as handle:
        handle.write(f"file,vanilla_hash\n{VANILLA.name},{pin}\n")
    return pin


def summary(result: Result, *, check: bool = False) -> str:
    if check:
        state = "current" if not result.changed else (
            "OFF (run uv run ppc little-ice-age apply): " + ", ".join(str(p) for p in result.changed))
    else:
        state = f"{len(result.changed)} files rewritten" if result.changed else "unchanged"
    cold = sum(z.cold for z in result.zones)
    return f"Little Ice Age: {len(result.zones)} zones ({cold} cold), same-path situation copy; {state}."
