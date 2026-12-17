"""Little Ice Age: failed harvests by place and year (2026-12-16, Jan: "hit the regions that were historically hit, by
roughly the magnitude they deserve"; "the cause was obviously distance to equator or winter"; then: random crisis
years, "its own design", "some randomness for the regions but not absolutely giga crazy").

Vanilla's situation ``little_ice_age`` (1645 to after 1715, the Maunder Minimum) gave ``harsh_winters_modifier`` to every
location of 38 regions; PP had made that a flat crop cut for 70 years.

Now every location has its own climate numbers in ``config/little_ice_age_locations.csv`` (written by
``tools/little_ice_age_climate.py`` from climate reconstructions; method and sources in ``config/little_ice_age.toml``):
``cold`` and ``dry`` = the % of grain output the window cost there on average, ``cold_year_loss`` = the harvest one
bitter year cost there. History put the harm into a few years, so the mod does too:

- Each August of the situation the WORLD rolls its weather (mild, hard, terrible; a hard or terrible year often
  repeats), each REGION rolls its luck (spared or exposed), and each AREA rolls a bitter year and a drought year at its
  own chance x both factors. The area's chance is its locations' average loss over the loss of one such year, so over
  the 70 years every location still loses its ``cold`` and ``dry`` on average.
- A bitter year gives the area's locations ``pp_lia_bitter_year`` for a year at the size of their ``cold_year_loss``
  (grain), ``pp_lia_killing_frost`` for several years (vines, olives, orchards: the trees die and regrow) and, at the
  cold margin, ``pp_lia_cold_seas`` (fish). A drought year gives ``pp_lia_drought`` for a year. Each modifier holds the
  lines for ONE percent of loss and is applied with ``size`` (as ``pp_subsistence_land``); a line takes line / (1 + S)
  of the output, and 1 + S per good is MEASURED (``config/little_ice_age_multipliers.csv``, ``*`` rows).
- Locations whose term is negative (fewer bitter years, wetter summers) keep a lasting gain modifier.

The yearly pass is the situation's own ``on_monthly`` hook in one month (about 800 rolls a year, no pulse outside the
situation). Areas whose mean cold term reaches ``winter_from`` get vanilla's extended winter (vanilla's winter events
read it). ``simulate`` replays the rolls in Python: the test holds the long-run average to the climate table.

Hand-kept beside the generated files: the panel (``in_game/gui/panels/situation/little_ice_age.gui``), the remedies
(``generic_actions/pp_little_ice_age_actions.txt``), the event (``events/pp_little_ice_age_events.txt``) and their
texts. ``tests/little_ice_age_vanilla_pins.csv`` holds a hash of vanilla's situation file.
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
VALUES = Path("in_game/common/script_values/pp_little_ice_age_values.txt")
LOC = Path("main_menu/localization/english/pp_little_ice_age_l_english.yml")
PINS_PATH = Path("tests") / "little_ice_age_vanilla_pins.csv"
HEADER = ("# PP: written by `uv run ppc little-ice-age apply` (src/prosper_or_perish_constructor/little_ice_age.py) "
          "from config/little_ice_age.toml and config/little_ice_age_locations.csv; do not edit.")
DECIMALS = 5
TRIGGER = "pp_lia_affected_location"
EFFECT = "pp_lia_apply_locations"
RISK = "pp_lia_at_risk_location"
YEAR = "pp_lia_year"
BITTER, DRY, SEA = "pp_lia_bitter", "pp_lia_dry", "pp_lia_sea"
TERMS = ("cold", "cold_temperate", "dry")
KINDS = ("mild", "hard", "terrible")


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
    cold_year_loss: float

    @property
    def grain(self) -> float:
        return self.cold + self.dry


@dataclass(frozen=True)
class Crisis:
    month: int
    drought_year_loss: float
    frost_years: int
    frost_year_cap: float
    sea_years: int
    weather: dict[str, tuple[float, float]]   # kind -> (weight of a fresh roll, factor on every area's chance)
    weather_repeat: float                      # chance (%) that a hard or terrible year repeats
    region: tuple[float, float]                # spared / exposed factor, even odds
    store_low: float = 6.0                     # remedies: stored months below which a struck province may be helped
    aid_taker: float = 3.0                     # food aid: the receiver's store is below this many months
    aid_giver: float = 12.0                    # food aid: the giver's store is above this many months
    peasant_food_per_loss: float = 0.0         # extra peasant food consumption per percent of harvest lost (failed year)


@dataclass
class Config:
    goods: dict[str, Good]
    multiplier: dict[str, float]
    locations: list[Location]
    round: float
    winter_from: float
    crisis: Crisis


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
    mod, c = raw["mod"], raw["crisis"]
    crisis = Crisis(month=int(c["month"]), drought_year_loss=float(c["drought_year_loss"]), frost_years=int(c["frost_years"]),
                    frost_year_cap=float(raw["method"]["cold_temperate_cap"]), sea_years=int(c["sea_years"]),
                    weather={k: (float(v["weight"]), float(v["factor"])) for k, v in c["weather"].items()},
                    weather_repeat=float(c["weather_repeat"]), region=(float(c["region"][0]), float(c["region"][1])),
                    store_low=float(raw["remedies"]["store_low_months"]), aid_taker=float(raw["remedies"]["aid_taker_months"]),
                    aid_giver=float(raw["remedies"]["aid_giver_months"]),
                    peasant_food_per_loss=float(c.get("peasant_food_per_loss", 0.0)))
    if tuple(crisis.weather) != KINDS:
        raise LiaError(f"[crisis.weather] must be {KINDS} in this order")
    return Config(goods=goods, multiplier=read_multipliers(repo), locations=read_locations(repo, float(mod["round"])),
                  round=float(mod["round"]), winter_from=float(mod["winter_from"]), crisis=crisis)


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
                         r["cold_margin"] == "true", float(r["cold_year_loss"])) for r in rows]


def factor(config: Config, good: str) -> float:
    try:
        return config.multiplier[good]
    except KeyError:
        raise LiaError(f"no measured multiplier for {good}: run uv run python tools/little_ice_age_multipliers.py") from None


def gain_name(term: str, margin: bool) -> str:
    return f"pp_lia_{term}{'_margin' if margin else ''}_gain"


def term_lines(config: Config, term: str, margin: bool, sign: int) -> list[tuple[str, float]]:
    """Lines for one percent of a term: the goods that carry it and whose margin flag matches."""
    out = []
    for good in config.goods.values():
        weight = good.weights.get(term, 0.0)
        if weight and good.only_cold_margin == margin:
            out.append((good.key, round(sign * weight / 100 * factor(config, good.key), DECIMALS)))
    return out


# crisis modifier -> (term whose goods it carries, margin goods only)
CRISIS = {
    "pp_lia_bitter_year": ("cold", False),
    "pp_lia_killing_frost": ("cold_temperate", False),
    "pp_lia_cold_seas": ("cold", True),
    "pp_lia_drought": ("dry", False),
}


# the one-year crisis modifiers that are a failed harvest: their peasants eat more that year
FAILED_YEAR = ("pp_lia_bitter_year", "pp_lia_drought")


def modifiers(config: Config) -> dict[str, list[tuple[str, float]]]:
    """Every modifier and its lines: the four crisis modifiers (one percent of loss), then the lasting gains."""
    out = {name: term_lines(config, term, margin, -1) for name, (term, margin) in CRISIS.items()}
    for term in TERMS:
        for margin in (False, True):
            lines = term_lines(config, term, margin, 1)
            if lines:
                out[gain_name(term, margin)] = lines
    return out


def bitter(loc: Location) -> bool:
    """A bitter year can strike here: the place loses to the cold on average, and a bitter year costs it something."""
    return loc.cold > 0 and loc.cold_year_loss > 0


def droughty(loc: Location) -> bool:
    return loc.dry > 0


def gains(config: Config, loc: Location) -> list[tuple[str, float]]:
    """The lasting gain modifiers of a location (its negative terms) and their sizes."""
    out = []
    for term in TERMS:
        value = getattr(loc, term)
        if value < 0:
            for margin in (False, True):
                if term_lines(config, term, margin, 1) and (loc.cold_margin or not margin):
                    out.append((gain_name(term, margin), -value))
    return out


def crisis_sizes(config: Config, loc: Location, kind: str) -> dict[str, tuple[float, int]]:
    """Modifier -> (size in percent, years) a strike of ``kind`` ("cold" or "dry") gives the location."""
    c = config.crisis
    if kind == "dry":
        return {"pp_lia_drought": (c.drought_year_loss, 1)} if droughty(loc) else {}
    if not bitter(loc):
        return {}
    out = {"pp_lia_bitter_year": (loc.cold_year_loss, 1),
           "pp_lia_killing_frost": (min(loc.cold_year_loss, c.frost_year_cap) / c.frost_years, c.frost_years)}
    if loc.cold_margin:
        out["pp_lia_cold_seas"] = (loc.cold_year_loss / c.sea_years, c.sea_years)
    return out


def area_chances(config: Config) -> dict[str, tuple[float, float]]:
    """Area -> (bitter year chance, drought year chance) in percent a year at neutral weather: the locations' summed
    average loss over what one such year costs them, so the long-run mean is the climate table's."""
    cold, cold_year, dry, dry_n = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(int)
    for loc in config.locations:
        if not loc.area:
            continue
        if bitter(loc):
            cold[loc.area] += loc.cold
            cold_year[loc.area] += loc.cold_year_loss
        if droughty(loc):
            dry[loc.area] += loc.dry
            dry_n[loc.area] += 1
    out = {}
    for area in sorted(set(cold) | set(dry)):
        pc = 100 * cold[area] / cold_year[area] if cold_year[area] else 0.0
        pd = 100 * dry[area] / (config.crisis.drought_year_loss * dry_n[area]) if dry_n[area] else 0.0
        out[area] = (round(uncapped(config, pc), 2), round(uncapped(config, pd), 2))
    return out


def expected_chance(config: Config, base: float) -> float:
    """The long-run yearly chance (%) of an area whose base chance is ``base``: a roll never passes 100 %."""
    shares = weather_shares(config)
    return sum(shares[k] * 0.5 * min(100.0, base * config.crisis.weather[k][1] * luck)
               for k in KINDS for luck in config.crisis.region)


def uncapped(config: Config, want: float) -> float:
    """The base chance whose long-run chance is ``want`` (the cap at 100 % in terrible years eats a little of the
    highest ones, so they are raised by that much)."""
    lo, hi = want, 100.0
    if want <= 0 or expected_chance(config, hi) <= want:
        return max(want, 0.0)
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if expected_chance(config, mid) < want else (lo, mid)
    return hi


def weather_shares(config: Config) -> dict[str, float]:
    """Long-run share of years of each weather kind (a hard or terrible year repeats with ``weather_repeat``)."""
    c = config.crisis
    total = sum(w for w, _ in c.weather.values())
    fresh = {k: w / total for k, (w, _) in c.weather.items()}
    stay = c.weather_repeat / 100
    raw = {k: fresh[k] / (1 - stay) if k != "mild" else fresh[k] for k in KINDS}
    norm = sum(raw.values())
    return {k: v / norm for k, v in raw.items()}


def mean_weather_factor(config: Config) -> float:
    shares = weather_shares(config)
    return sum(shares[k] * config.crisis.weather[k][1] for k in KINDS)


def good_loss(config: Config, loc: Location, good: str) -> float:
    """The average share (%) of the good's output the location loses over the situation (what the rolls aim at)."""
    g = config.goods[good]
    if g.only_cold_margin and not loc.cold_margin:
        return 0.0
    return sum(w * getattr(loc, t) for t, w in g.weights.items())


def simulate(config: Config, regions: dict[str, str], years: int, seed: int) -> dict[str, tuple[int, int]]:
    """One replay of the game's rolls: area -> (bitter years, drought years)."""
    import random

    rng = random.Random(seed)
    c = config.crisis
    chances = area_chances(config)
    weights = [c.weather[k][0] for k in KINDS]
    kind = "mild"
    counts = {a: [0, 0] for a in chances}
    for _ in range(years):
        if not (kind != "mild" and rng.random() < c.weather_repeat / 100):
            kind = rng.choices(KINDS, weights)[0]
        w = c.weather[kind][1]
        luck = {r: rng.choice(c.region) for r in sorted(set(regions.values()) | {""})}
        for area, (pc, pd) in chances.items():
            f = w * luck[regions.get(area, "")]
            counts[area][0] += rng.random() * 100 < min(100.0, pc * f)
            counts[area][1] += rng.random() * 100 < min(100.0, pd * f)
    return {a: (v[0], v[1]) for a, v in counts.items()}


def location_regions(definitions: Path) -> dict[str, str]:
    """Area -> region (both without suffix) from the map's definitions.txt."""
    import re

    out: dict[str, str] = {}
    stack: list[str] = []
    for block, close in re.findall(r"(\w+)\s*=\s*\{|(\})", definitions.read_text(encoding="utf-8-sig")):
        if close:
            stack.pop()
            continue
        if block.endswith("_area"):
            region = next((s for s in reversed(stack) if s.endswith("_region")), "")
            out[block.removesuffix("_area")] = region.removesuffix("_region")
        stack.append(block)
    return out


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
def modifiers_text(config: Config) -> str:
    out = [HEADER, "# Lines for ONE percent of loss (or gain); a location takes the modifier at its own size.", ""]
    for name, lines in modifiers(config).items():
        out += [f"{name} = {{", "\tgame_data = {", "\t\tcategory = location", "\t}"]
        out += [f"\tlocal_{good}_output_modifier = {_fmt(value)}" for good, value in lines]
        if name in FAILED_YEAR and config.crisis.peasant_food_per_loss:
            out.append(f"\tlocal_peasants_food_consumption = {_fmt(config.crisis.peasant_food_per_loss)}")
        out += ["}", ""]
    return "\n".join(out)


def triggers_text(config: Config) -> str:
    return (f"{HEADER}\n\n# A location whose harvest failed this year (a bitter year or a drought year struck its area).\n"
            f"{TRIGGER} = {{\n\tOR = {{\n\t\thas_location_modifier = pp_lia_bitter_year\n"
            "\t\thas_location_modifier = pp_lia_drought\n\t}\n}\n\n"
            "# A location the Little Ice Age can strike.\n"
            f"{RISK} = {{\n\tOR = {{\n\t\thas_variable = {BITTER}\n\t\thas_variable = {DRY}\n\t}}\n}}\n\n"
            "# A province with a failed harvest this year (province scope; the remedies read it).\n"
f"pp_lia_failed_province = {{\n\tany_location_in_province = {{ {TRIGGER} = yes }}\n}}\n\n"
            "# The province's store in stored months, as the player sees it (province variable pp_stored_food_months =\n"
            "# months + 100, kept by the monthly store refresh). Province scope; [remedies] in config/little_ice_age.toml.\n"
            + "".join(f"{name} = {{\n\thas_variable = pp_stored_food_months\n\tvar:pp_stored_food_months {op} "
                      f"{_fmt(100 + months, 2)}\n}}\n"
                      for name, op, months in (("pp_lia_store_low", "<", config.crisis.store_low),
                                               ("pp_lia_store_empty", "<", config.crisis.aid_taker),
                                               ("pp_lia_store_full", ">", config.crisis.aid_giver))))


def values_text(config: Config) -> str:
    c = config.crisis
    return (f"{HEADER}\n\n# Sizes of the crisis modifiers (location scope): the harvest one bitter year costs here.\n"
            f"pp_lia_bitter_size = {{ value = var:{BITTER} }}\n"
            f"pp_lia_frost_size = {{ value = var:{BITTER} max = {_fmt(c.frost_year_cap)} divide = {c.frost_years} }}\n"
            f"pp_lia_sea_size = {{ value = var:{BITTER} divide = {c.sea_years} }}\n")


def effects_text(config: Config, regions: dict[str, str]) -> str:
    c = config.crisis
    out = [HEADER, "", "# Once, at the situation's start: what a bitter year costs each location, and the lasting gains.",
           f"{EFFECT} = {{"]
    for loc in sorted(config.locations, key=lambda l: l.tag):
        parts = []
        if bitter(loc):
            parts.append(f"set_variable = {{ name = {BITTER} value = {_fmt(loc.cold_year_loss, 2)} }}")
            if loc.cold_margin:
                parts.append(f"set_variable = {SEA}")
        if droughty(loc):
            parts.append(f"set_variable = {DRY}")
        parts += [f"add_location_modifier = {{ modifier = {name} mode = replace years = -1 size = {_fmt(size, 4)} }}"
                  for name, size in gains(config, loc)]
        if parts:
            out.append(f"\tlocation:{loc.tag} ?= {{ {' '.join(parts)} }}")
    out += ["}", "", "# A bitter year strikes an area (area scope).", "pp_lia_strike_cold = {",
            f"\tevery_location_in_area = {{\n\t\tlimit = {{ has_variable = {BITTER} }}",
            "\t\tadd_location_modifier = { modifier = pp_lia_bitter_year mode = replace years = 1 size = pp_lia_bitter_size }",
            f"\t\tadd_location_modifier = {{ modifier = pp_lia_killing_frost mode = replace years = {c.frost_years} "
            "size = pp_lia_frost_size }",
            f"\t\tif = {{\n\t\t\tlimit = {{ has_variable = {SEA} }}",
            f"\t\t\tadd_location_modifier = {{ modifier = pp_lia_cold_seas mode = replace years = {c.sea_years} "
            "size = pp_lia_sea_size }\n\t\t}\n\t}",
            "\tset_global_variable = { name = pp_lia_struck value = { value = global_var:pp_lia_struck add = 1 } }", "}", "",
            "# A drought year strikes an area (area scope).", "pp_lia_strike_dry = {",
            f"\tevery_location_in_area = {{\n\t\tlimit = {{ has_variable = {DRY} }}",
            f"\t\tadd_location_modifier = {{ modifier = pp_lia_drought mode = replace years = 1 "
            f"size = {_fmt(c.drought_year_loss)} }}\n\t}}",
            "\tset_global_variable = { name = pp_lia_struck value = { value = global_var:pp_lia_struck add = 1 } }", "}", "",
            "# One area's rolls: its own chance x the world's weather x its region's luck.",
            "pp_lia_roll_cold = {\n\tarea:$AREA$_area ?= {\n\t\trandom = {\n\t\t\tchance = { value = $CHANCE$ "
            "multiply = global_var:pp_lia_weather multiply = global_var:pp_lia_luck max = 100 }\n"
            "\t\t\tpp_lia_strike_cold = yes\n\t\t}\n\t}\n}",
            "pp_lia_roll_dry = {\n\tarea:$AREA$_area ?= {\n\t\trandom = {\n\t\t\tchance = { value = $CHANCE$ "
            "multiply = global_var:pp_lia_weather multiply = global_var:pp_lia_luck max = 100 }\n"
            "\t\t\tpp_lia_strike_dry = yes\n\t\t}\n\t}\n}", "",
            "# The year's rolls, once a year from the situation: the world's weather (a hard or terrible year often",
            "# repeats), each region's luck, each area's bitter year and drought year.", f"{YEAR} = {{",
            "\tif = {\n\t\tlimit = { has_global_variable = pp_lia_kind global_var:pp_lia_kind >= 2 }",
            f"\t\trandom = {{ chance = {_fmt(c.weather_repeat)} set_global_variable = pp_lia_repeat }}\n\t}}",
            "\tif = {\n\t\tlimit = { NOT = { has_global_variable = pp_lia_repeat } }\n\t\trandom_list = {"]
    for i, kind in enumerate(KINDS, 1):
        weight, f = c.weather[kind]
        out.append(f"\t\t\t{_fmt(weight)} = {{ set_global_variable = {{ name = pp_lia_kind value = {i} }} "
                   f"set_global_variable = {{ name = pp_lia_weather value = {_fmt(f)} }} }} # {kind}")
    out += ["\t\t}\n\t}", "\tremove_global_variable = pp_lia_repeat",
            "\tset_global_variable = { name = pp_lia_struck value = 0 }"]
    by_region: dict[str, list[str]] = defaultdict(list)
    chances = area_chances(config)
    for area in chances:
        by_region[regions.get(area, "")].append(area)
    for region in sorted(by_region):
        out.append(f"\t# {region or 'no region'}")
        out.append(f"\trandom_list = {{ 1 = {{ set_global_variable = {{ name = pp_lia_luck value = {_fmt(c.region[0])} }} }} "
                   f"1 = {{ set_global_variable = {{ name = pp_lia_luck value = {_fmt(c.region[1])} }} }} }}")
        for area in by_region[region]:
            pc, pd = chances[area]
            if pc:
                out.append(f"\tpp_lia_roll_cold = {{ AREA = {area} CHANCE = {_fmt(pc, 2)} }}")
            if pd:
                out.append(f"\tpp_lia_roll_dry = {{ AREA = {area} CHANCE = {_fmt(pd, 2)} }}")
    out += ["\t# the player hears of failed harvests in the realm",
            f"\tevery_country = {{\n\t\tlimit = {{ is_human = yes any_owned_location = {{ {TRIGGER} = yes }} }}",
            "\t\ttrigger_event_non_silently = pp_lia.1\n\t}", "}"]
    return "\n".join(out) + "\n"


def on_start_block(config: Config) -> str:
    winter = "\n".join(f"\t\tarea:{a}_area ?= {{ add_extended_winter = this }}" for a in winter_areas(config))
    return ("\t\t# PP: extended winter where the area's mean cold term reaches [mod] winter_from "
            "(config/little_ice_age.toml)\n" + winter
            + f"\n\t\t# PP: what a bitter year costs each location (config/little_ice_age_locations.csv)\n\t\t{EFFECT} = yes"
            "\n\t\tset_global_variable = { name = pp_lia_kind value = 1 }"
            "\n\t\tset_global_variable = { name = pp_lia_struck value = 0 }")


def on_ended_block(config: Config) -> str:
    removes = "\n".join(f"\t\t\t\tremove_location_modifier = {name}" for name in modifiers(config))
    variables = "\n".join(f"\t\t\t\tremove_variable ?= {v}" for v in (BITTER, DRY, SEA))
    return ("\t\tremove_global_variable = pp_lia_kind\n\t\tremove_global_variable = pp_lia_weather\n"
            "\t\tremove_global_variable = pp_lia_luck\n\t\tremove_global_variable = pp_lia_struck\n"
            "\t\tevery_area = {\n\t\t\tevery_location_in_area = {\n" + removes + "\n" + variables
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
         f"\t\t\t\t{RISK} = yes\n\t\t\t}}\n\t\t}}\n\t}}"),
        ("\t\t\tlimit = {\t\n\t\t\t\tarea = {\n\t\t\t\t\thas_extended_winter = yes\n\t\t\t\t}\n\t\t\t}\n"
         "\t\t\tcustom_tooltip = affected_by_extended_winters_tt",
         f"\t\t\tlimit = {{ {TRIGGER} = yes }}\n\t\t\tcustom_tooltip = pp_lia_affected_tt\n\t\t}}\n"
         f"\t\tif = {{\n\t\t\tlimit = {{ {RISK} = yes NOT = {{ {TRIGGER} = yes }} }}\n"
         "\t\t\tcustom_tooltip = pp_lia_risk_tt"),
        ("\t\telse_if = {\n\t\t\tlimit = {\t\n\t\t\t\tarea = {\n\t\t\t\t\thas_extended_winter = yes\n\t\t\t\t}\n\t\t\t}\n"
         "\t\t\tvalue = define:NMapColors|MAP_COLOR_HIGH",
         f"\t\telse_if = {{\n\t\t\tlimit = {{ {TRIGGER} = yes }}\n\t\t\tvalue = define:NMapColors|MAP_COLOR_LOW\n\t\t}}\n"
         f"\t\telse_if = {{\n\t\t\tlimit = {{ {RISK} = yes }}\n\t\t\tvalue = define:NMapColors|MAP_COLOR_MID"),
        ('\tlegend_key = { \n\t\tdesc = "STATIC_MODIFIER_NAME_harsh_winters_modifier"\n\t\tcolor = define:NMapColors|MAP_COLOR_HIGH\n\t}',
         '\tlegend_key = { \n\t\tdesc = "PP_LIA_LEGEND"\n\t\tcolor = define:NMapColors|MAP_COLOR_LOW\n\t}\n'
         '\tlegend_key = { \n\t\tdesc = "PP_LIA_LEGEND_RISK"\n\t\tcolor = define:NMapColors|MAP_COLOR_MID\n\t}'),
        ("\ton_monthly = {\n", "\ton_monthly = {\n\t\t# PP: the year's weather and failed harvests, once a year\n"
         f"\t\tif = {{\n\t\t\tlimit = {{ current_month = {config.crisis.month} }}\n\t\t\t{YEAR} = yes\n\t\t}}\n"),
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


NAMES = {
    "pp_lia_bitter_year": ("Failed Harvest: Bitter Year", "A late spring, a cold summer and early frosts: the grain did "
                           "not ripen this year"),
    "pp_lia_killing_frost": ("Killing Frost", "The winter killed vines and orchard trees. New ones take years to bear"),
    "pp_lia_cold_seas": ("Cold Seas", "Ice and cold water have driven the fish from the coast for some years"),
    "pp_lia_drought": ("Failed Harvest: Drought", "The rains failed and the fields burnt this year"),
    "cold": ("Milder Years", "Fewer bitter years here than in the centuries around them"),
    "cold_temperate": ("Milder Winters", "Fewer killing frosts here than in the centuries around them"),
    "dry": ("Wetter Summers", "Wetter summers here than in the centuries around them"),
}


def loc_text(config: Config) -> str:
    out = ["﻿l_english:"]
    for name in modifiers(config):
        key = name if name in NAMES else next(t for t in sorted(TERMS, key=len, reverse=True) if name.startswith(f"pp_lia_{t}"))
        title, desc = NAMES[key]
        if name.endswith("_margin_gain"):
            title = "Warmer Seas"
        out.append(f' STATIC_MODIFIER_NAME_{name}: "{_yml(title)}"')
        out.append(f' STATIC_MODIFIER_DESC_{name}: "{_yml(desc)}."')
    out.append(' pp_lia_affected_tt: "The harvest failed here this year."')
    out.append(' pp_lia_risk_tt: "The bitter years and droughts of the Little Ice Age can strike here."')
    out.append(' PP_LIA_LEGEND: "Failed harvest this year"')
    out.append(' PP_LIA_LEGEND_RISK: "Can be struck"')
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------------------- apply

def _game_root(repo: Path, project: Path, vanilla_root: Path | None) -> Path:
    from prosper_or_perish_constructor.cap_tooltips import game_root
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root as configured

    return game_root(Path(vanilla_root) if vanilla_root is not None else configured(repo, project))


def plan(repo: Path, game_root: Path) -> Result:
    config = load(repo)
    vanilla = (game_root / VANILLA).read_text(encoding="utf-8-sig")
    regions = location_regions(game_root / "in_game/map_data/definitions.txt")
    result = Result(config=config)
    result.generated = {
        SITUATION: situation_text(config, vanilla).encode("utf-8"),
        MODIFIERS: ("﻿" + modifiers_text(config)).encode("utf-8"),
        TRIGGERS: ("﻿" + triggers_text(config)).encode("utf-8"),
        EFFECTS: ("﻿" + effects_text(config, regions)).encode("utf-8"),
        VALUES: ("\ufeff" + values_text(config)).encode("utf-8"),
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
    chances = area_chances(config)
    cold = sum(1 for pc, _ in chances.values() if pc)
    dry = sum(1 for _, pd in chances.values() if pd)
    return (f"Little Ice Age: bitter years can strike {cold} areas, droughts {dry}; mean weather factor "
            f"{mean_weather_factor(config):.3f}; {len(winter_areas(config))} areas with extended winter; {state}.")
