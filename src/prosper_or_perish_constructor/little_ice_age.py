"""Little Ice Age per location (2026-12-16, Jan: "hit the regions that were historically hit, by roughly the magnitude
they deserve"; then "why do you directly target regions ... the cause was obviously distance to equator or winter").

Vanilla's situation ``little_ice_age`` (1645 to after 1715, the Maunder Minimum) gave ``harsh_winters_modifier`` to every
location of 38 regions; PP had made that a flat crop cut (wheat -0.38 ...), which cost 13 % of staple output in W Europe
and China and 20 % in Korea for 70 years (runs 606e3392, 09e2dc7e).

Now every location has its own two numbers in ``config/little_ice_age_locations.csv`` (written by
``tools/little_ice_age_climate.py`` from climate reconstructions; method and sources in ``config/little_ice_age.toml``
and the tool): ``cold`` and ``dry``, the % of grain output the window cost there from extra cold-crisis years and from
drought, negative = a gain. Each good's loss is a mix of the two (``[goods.<good>]``: grain 1 / 1, frost crops 5.25 x
the cold term, cold-water fish 3.46 x it at the cold margin only).

The mod holds the lines for ONE percent of each term in a few location modifiers (``pp_lia_cold``, ``pp_lia_cold_gain``,
``pp_lia_dry``, ``pp_lia_dry_gain``, and ``_margin`` twins for goods only the cold margin loses); the situation's start
gives each location the ones it needs at its own ``size`` (``add_location_modifier`` with ``size``, as
``pp_subsistence_land``), once, from the scripted effect ``pp_lia_apply_locations``. A goods output modifier adds to the
location's other output modifiers, so a line L takes L / (1 + S) of the output; 1 + S per good is MEASURED
(``config/little_ice_age_multipliers.csv``, ``*`` rows, ``tools/little_ice_age_multipliers.py``), and a line per one
percent is -0.01 x that. Locations whose loss reaches ``hit_from`` carry the variable ``pp_lia_hit`` (tooltip, map
colour, the situation's visibility); areas whose mean cold term reaches ``winter_from`` get vanilla's extended winter
(the engine's winter, vanilla's winter events and the three situation actions read it).

``tests/little_ice_age_vanilla_pins.csv`` holds a hash of the vanilla file; a test fails when vanilla changes it
(``ppc little-ice-age pin`` after review).
"""

from __future__ import annotations

import csv
import hashlib
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

MOD_FOLDER = "pp"
CONFIG = Path("config") / "little_ice_age.toml"
LOCATIONS = Path("config") / "little_ice_age_locations.csv"
MULTIPLIERS = Path("config") / "little_ice_age_multipliers.csv"
VANILLA = Path("in_game/common/situations/little_ice_age.txt")
SITUATION = VANILLA  # same-path copy
MODIFIERS = Path("main_menu/common/static_modifiers/pp_little_ice_age_modifiers.txt")
TRIGGERS = Path("in_game/common/scripted_triggers/pp_little_ice_age_triggers.txt")
EFFECTS = Path("in_game/common/scripted_effects/pp_little_ice_age_effects.txt")
LOC = Path("main_menu/localization/english/pp_little_ice_age_l_english.yml")
PINS_PATH = Path("tests") / "little_ice_age_vanilla_pins.csv"
HEADER = ("# PP: written by `uv run ppc little-ice-age apply` (src/prosper_or_perish_constructor/little_ice_age.py) "
          "from config/little_ice_age.toml and config/little_ice_age_locations.csv; do not edit.")
DECIMALS = 5
TRIGGER = "pp_lia_affected_location"
EFFECT = "pp_lia_apply_locations"
HIT = "pp_lia_hit"
TERMS = ("cold", "cold_temperate", "dry")


class LiaError(ValueError):
    pass


@dataclass(frozen=True)
class Good:
    key: str
    weights: dict[str, float]
    only_cold_margin: bool


@dataclass(frozen=True)
class Location:
    tag: str
    area: str
    cold: float
    cold_temperate: float
    dry: float
    cold_margin: bool

    @property
    def grain(self) -> float:
        return self.cold + self.dry


@dataclass
class Config:
    goods: dict[str, Good]
    multiplier: dict[str, float]
    locations: list[Location]
    round: float
    hit_from: float
    winter_from: float


@dataclass
class Result:
    config: Config | None = None
    changed: list[Path] = field(default_factory=list)
    generated: dict[Path, bytes] = field(default_factory=dict)


def load(repo: Path) -> Config:
    repo = Path(repo)
    with (repo / CONFIG).open("rb") as handle:
        raw = tomllib.load(handle)
    goods = {}
    for k, g in raw.get("goods", {}).items():
        unknown = set(g) - set(TERMS) - {"only_cold_margin"}
        if unknown:
            raise LiaError(f"goods.{k}: unknown keys {sorted(unknown)}")
        goods[k] = Good(k, {t: float(g[t]) for t in TERMS if g.get(t)}, bool(g.get("only_cold_margin", False)))
    mod = raw["mod"]
    return Config(goods=goods, multiplier=read_multipliers(repo), locations=read_locations(repo, float(mod["round"])),
                  round=float(mod["round"]), hit_from=float(mod["hit_from"]), winter_from=float(mod["winter_from"]))


def read_multipliers(repo: Path) -> dict[str, float]:
    """The ``*`` rows of ``config/little_ice_age_multipliers.csv``: 1 + the location's other output modifiers of the
    good, as the old flat lines' real cut in the runs measured it, pooled over the regions they hit."""
    path = Path(repo) / MULTIPLIERS
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {r["good"]: float(r["multiplier"]) for r in rows if r["zone"] == "*"}


def _step(value: float, step: float) -> float:
    return round(round(value / step) * step, 4)


def read_locations(repo: Path, step: float) -> list[Location]:
    path = Path(repo) / LOCATIONS
    with path.open(encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return [Location(r["location"], r["area"], _step(float(r["cold"]), step),
                         _step(float(r["cold_temperate"]), step), _step(float(r["dry"]), step),
                         r["cold_margin"] == "true") for r in rows]


def factor(config: Config, good: str) -> float:
    try:
        return config.multiplier[good]
    except KeyError:
        raise LiaError(f"no measured multiplier for {good}: run uv run python tools/little_ice_age_multipliers.py") from None


def modifier_name(term: str, gain: bool, margin: bool) -> str:
    return f"pp_lia_{term}{'_margin' if margin else ''}{'_gain' if gain else ''}"


def modifier_lines(config: Config, term: str, gain: bool, margin: bool) -> list[tuple[str, float]]:
    """Lines of one modifier: for one percent of the term, the goods whose margin flag matches."""
    out = []
    for good in config.goods.values():
        weight = good.weights.get(term, 0.0)
        if not weight or good.only_cold_margin != margin:
            continue
        out.append((good.key, round((1 if gain else -1) * weight / 100 * factor(config, good.key), DECIMALS)))
    return out


def modifiers(config: Config) -> list[tuple[str, str, bool, bool]]:
    """(name, term, gain, margin) of every modifier that has lines."""
    return [(modifier_name(t, g, m), t, g, m) for t in TERMS for m in (False, True) for g in (False, True)
            if modifier_lines(config, t, g, m)]


def applied(config: Config, loc: Location) -> list[tuple[str, float]]:
    """The modifiers a location takes and their sizes (percent of the term)."""
    out = []
    for name, term, gain, margin in modifiers(config):
        value = getattr(loc, term)
        if margin and not loc.cold_margin:
            continue
        if value and (value < 0) == gain:
            out.append((name, abs(value)))
    return out


def good_loss(config: Config, loc: Location, good: str) -> float:
    """The share (%) of the good's output the location loses in the game (what the lines aim at)."""
    g = config.goods[good]
    if g.only_cold_margin and not loc.cold_margin:
        return 0.0
    return sum(w * getattr(loc, t) for t, w in g.weights.items())


def winter_areas(config: Config) -> list[str]:
    cold = defaultdict(list)
    for loc in config.locations:
        if loc.area:
            cold[loc.area].append(loc.cold)
    return sorted(a for a, v in cold.items() if sum(v) / len(v) >= config.winter_from)


# ------------------------------------------------------------------------------------------------------- the text

def _fmt(value: float, decimals: int = DECIMALS) -> str:
    return f"{value:.{decimals}f}".rstrip("0").rstrip(".")


TITLES = {  # (loss, gain)
    "cold": ("Bitter Years", "Milder Years"),
    "cold_temperate": ("Killing Frosts", "Milder Winters"),
    "dry": ("Droughts", "Wetter Summers"),
}
DESCRIPTIONS = {
    "cold": ("More bitter years than in the centuries around them: late springs, early frosts and long winters",
             "Fewer bitter years than in the centuries around them"),
    "cold_temperate": ("Hard winters and late frosts kill vines and orchard trees more often than in the centuries "
                       "around them", "Fewer killing frosts than in the centuries around them"),
    "dry": ("Drier summers than in the centuries around them", "Wetter summers than in the centuries around them"),
}


def modifiers_text(config: Config) -> str:
    out = [HEADER, "# Lines for ONE percent of the term; each location takes the modifier at its own size.", ""]
    for name, term, gain, margin in modifiers(config):
        out += [f"{name} = {{", "\tgame_data = {", "\t\tcategory = location", "\t}"]
        for good, value in modifier_lines(config, term, gain, margin):
            weight = config.goods[good].weights[term]
            out.append(f"\tlocal_{good}_output_modifier = {_fmt(value)} # {weight:g} % x {factor(config, good):g}")
        out += ["}", ""]
    return "\n".join(out)


def triggers_text(config: Config) -> str:
    return (f"{HEADER}\n\n# A location the Little Ice Age hits (its grain loss reaches [mod] hit_from).\n"
            f"{TRIGGER} = {{\n\thas_variable = {HIT}\n}}\n")


def effects_text(config: Config) -> str:
    out = [HEADER, "# Once, at the situation's start: each location its modifiers at its own size.", f"{EFFECT} = {{"]
    for loc in sorted(config.locations, key=lambda l: l.tag):
        parts = [f"add_location_modifier = {{ modifier = {name} mode = replace years = -1 size = {_fmt(size, 4)} }}"
                 for name, size in applied(config, loc)]
        if loc.grain >= config.hit_from:
            parts.append(f"set_variable = {HIT}")
        if parts:
            out.append(f"\tlocation:{loc.tag} ?= {{ {' '.join(parts)} }}")
    out.append("}")
    return "\n".join(out) + "\n"


def on_start_block(config: Config) -> str:
    winter = "\n".join(f"\t\tarea:{a}_area ?= {{ add_extended_winter = this }}" for a in winter_areas(config))
    return ("\t\t# PP: extended winter where the area's mean cold term reaches [mod] winter_from "
            "(config/little_ice_age.toml)\n" + winter
            + f"\n\t\t# PP: each location its own loss (config/little_ice_age_locations.csv)\n\t\t{EFFECT} = yes")


def on_ended_block(config: Config) -> str:
    removes = "\n".join(f"\t\t\t\tremove_location_modifier = {name}" for name, *_ in modifiers(config))
    return ("\t\tevery_area = {\n\t\t\tevery_location_in_area = {\n" + removes
            + f"\n\t\t\t\tremove_variable ?= {HIT}"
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
    for name, term, gain, margin in modifiers(config):
        title = "Little Ice Age: " + TITLES[term][gain] + (" at Sea" if margin else "")
        desc = DESCRIPTIONS[term][gain]
        out.append(f' {name}: "{_yml(title)}"')
        out.append(f' {name}_desc: "{_yml(desc)}."')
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
    result = Result(config=config)
    result.generated = {
        SITUATION: situation_text(config, vanilla).encode("utf-8"),
        MODIFIERS: ("﻿" + modifiers_text(config)).encode("utf-8"),
        TRIGGERS: ("﻿" + triggers_text(config)).encode("utf-8"),
        EFFECTS: ("﻿" + effects_text(config)).encode("utf-8"),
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
    config = result.config
    hit = sum(loc.grain >= config.hit_from for loc in config.locations) if config else 0
    winter = len(winter_areas(config)) if config else 0
    return f"Little Ice Age: {hit} locations hit, {winter} areas with extended winter, same-path situation copy; {state}."
