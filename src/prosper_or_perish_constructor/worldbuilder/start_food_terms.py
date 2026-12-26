"""The food terms the engine applies at game start besides the pops' own rates (2026-12-04, Jan: "your initial game
calculations are off ... They need to be adjusted until you get the numbers right").

The start food model was reconciled term by term with the first save of run bb34ce62 (zero-RGO build, 1342.4.1;
``pp_workspace/demand_study/start_food_reconciliation.md``). The model left out consumption modifiers the game applies
from the first day and fitted subsistence yields that absorbed them. Every term here is read from the mod's own files
(no copies of balance numbers):

* the free-land modifiers (``abundant_free_land`` / ``available_free_land``: peasant food and foraging) and the
  ``overpopulation`` modifier, scaled per location by the engine on its population capacity, which is the land plus
  everyone but the subsistence peasants (``pp_subsistence_land`` takes one place per idle peasant);
* the RGO bonus statics ``pp_rgo_bonus_<raw material>`` (their pop food lines);
* the pop types' ``literacy_impact`` food lines at the pops' start literacy (the general first-age advances a
  country's starting technology group holds, plus the country base value);
* the serfdom societal value's ``global_<pop>_food_consumption`` at the setup's serfdom position;
* the staffed buildings' own ``local_<pop>_food_consumption`` lines (Cookshops);
* the ``prosperity`` static's food lines (per unit of prosperity);
* the country's start privileges, law policies, government reforms and government type (the setup gives a country
  no religion of its own, so the folk religions' line is not counted; under 0.2 % of world eating by the residual study)
  (``global_<pop>_food_consumption`` of their country modifier; 2026-12-04, second round: ``noble_serfdom_rights`` and
  ``partial_yield`` take 0.1 off peasant and laborer eating in 531 and 863 countries) and the Province Food output lines
  (``global_local_food_output_modifier``) of those objects and of every societal value at the setup's positions;
* winter: the ``winter_<level>`` statics' food lines at the location climate's winter level, as a yearly average over
  the months a winter lasts (the season length is not in the game files: the validator's ``winter_months`` and
  ``winter_scale``, reported with the budget).

``REGION6`` groups macro regions the way the reconciliation reports them (W Europe, E Europe, MENA, South Asia,
East Asia, SE Asia, Other).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from eu5gameparser.clausewitz.syntax import CList

POP_TYPES = ("nobles", "clergy", "burghers", "laborers", "soldiers", "peasants", "slaves", "tribesmen")
FREE_LAND = ("abundant_free_land", "available_free_land")
OVERPOPULATION = "overpopulation"
PROSPERITY = "prosperity"
RGO_BONUS_PREFIX = "pp_rgo_bonus_"
SERFDOM = "serfdom_vs_free_subjects"
# the macro regions of the reconciliation's tables (a reporting grouping, not a balance number)
REGION6 = {
    "western_europe": "W Europe", "eastern_europe": "E Europe",
    "middle_east": "MENA", "north_africa": "MENA", "central_asia": "MENA",
    "south_asia": "South Asia", "east_asia": "East Asia", "south_east_asia": "SE Asia",
}
REGIONS = ("W Europe", "E Europe", "MENA", "South Asia", "East Asia", "SE Asia", "Other")
# advance files whose blocks carry the literacy lines of the general first-age advances (generated whole by the
# start technology and literacy passes; every other advance keeps no peasant literacy line at the start)
LITERACY_ADVANCE_FILES = (
    Path("in_game/common/advances/zz_pp_start_technology.txt"),
    Path("in_game/common/advances/zz_pp_literacy_sources.txt"),
)
COUNTRY_BASE_VALUES = Path("in_game/common/auto_modifiers/pp_country_base_values.txt")
IN_GAME_STATICS = Path("in_game/common/static_modifiers")
SOCIETAL_VALUES_FILE = Path("in_game/common/societal_values/pp_societal_value_adjustments.txt")
LOCAL_FOOD_OUTPUT = "global_local_food_output_modifier"   # the Province Food good's country-wide output modifier
WINTER_LEVELS = ("mild", "normal", "severe")
CLIMATE_PREFIX = "ha1300_climate_"                         # the World Builder's climates (attributes drop the prefix)
# where a country's start objects keep their country-wide lines (folder, modifier block)
COUNTRY_OBJECTS = {
    "privilege": (Path("in_game/common/estate_privileges"), "country_modifier"),
    "policy": (Path("in_game/common/laws"), "country_modifier"),
    "reform": (Path("in_game/common/government_reforms"), "country_modifier"),
    "government": (Path("in_game/common/government_types"), "modifier"),
}


def region6(macro_region: str | None) -> str:
    return REGION6.get(str(macro_region or ""), "Other")


def _numbers(block: Any) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    if isinstance(block, CList):
        for e in block.entries:
            if isinstance(e.value, (int, float)) and not isinstance(e.value, bool):
                out[e.key] += float(e.value)
    return out


def pop_food_lines(block: Any, scope: str = "local") -> dict[str, float]:
    """pop type -> summed ``<scope>_<pop>_food_consumption`` of a modifier block or a {key: value} mapping
    (``<scope>_pop_food_consumption`` counts for every pop type)."""
    values = _numbers(block) if isinstance(block, CList) else {str(k): float(v) for k, v in dict(block or {}).items()
                                                               if isinstance(v, (int, float)) and not isinstance(v, bool)}
    every = values.get(f"{scope}_pop_food_consumption", 0.0)
    out = {}
    for t in POP_TYPES:
        v = values.get(f"{scope}_{t}_food_consumption", 0.0) + every
        if v:
            out[t] = v
    return out


@dataclass
class FoodTerms:
    """The modifier lines, by source. Empty mappings switch a term off (test fixtures)."""

    free_land: dict[str, dict[str, float]] = field(default_factory=dict)   # modifier -> pop type -> consumption
    forage: dict[str, float] = field(default_factory=dict)                  # modifier -> local_monthly_food
    overpopulation: dict[str, float] = field(default_factory=dict)          # pop type -> consumption per unit over
    prosperity: dict[str, float] = field(default_factory=dict)              # pop type -> consumption per unit
    rgo_statics: dict[str, dict[str, float]] = field(default_factory=dict)  # raw material -> pop type -> consumption
    buildings: dict[str, dict[str, float]] = field(default_factory=dict)    # building -> pop type -> per staffed level
    literacy: dict[str, float] = field(default_factory=dict)                # pop type -> consumption at full literacy
    serfdom: dict[str, float] = field(default_factory=dict)                 # pop type -> consumption at full serfdom
    literacy_by_owner: dict[str, float] = field(default_factory=dict)       # country -> peasant literacy 0..1
    serfdom_by_owner: dict[str, float] = field(default_factory=dict)        # country -> serfdom share 0..1
    country_lines: dict[str, dict[str, float]] = field(default_factory=dict)  # country -> pop type -> consumption
    food_output_by_owner: dict[str, float] = field(default_factory=dict)    # country -> Province Food output modifier
    winter: dict[str, dict[str, float]] = field(default_factory=dict)       # winter level -> pop type -> consumption
    winter_by_climate: dict[str, str] = field(default_factory=dict)         # climate -> its winter level
    winter_share: float = 0.0          # share of the year the winter lines apply (months / 12 x scale)
    climate_lines: dict[str, dict[str, float]] = field(default_factory=dict)  # climate -> pop type -> consumption
    # the food privileges and law policies the AI enacts in its first years (third round, 2026-12-04;
    # config/start_food_ai_adoptions.csv, ``ai_adoptions``): the settled budget counts all of them, the day-0 budget
    # those enacted in the first month
    adopted_lines: dict[str, dict[str, float]] = field(default_factory=dict)        # country -> pop type -> consumption
    adopted_lines_day0: dict[str, dict[str, float]] = field(default_factory=dict)

    def winter_level(self, climate: str | None) -> str:
        key = str(climate or "")
        return self.winter_by_climate.get(f"{CLIMATE_PREFIX}{key}", self.winter_by_climate.get(key, "none"))

    def climate_eating(self, climate: str | None) -> dict[str, float]:
        """The climate class's own consumption lines (the deserts' peasants eat more, 2026-12-26), all year round."""
        key = str(climate or "")
        return self.climate_lines.get(f"{CLIMATE_PREFIX}{key}", self.climate_lines.get(key, {}))

    def scales(self, pop_k: float, capacity_k: float) -> tuple[float, float, float]:
        """(abundant_free_land, available_free_land, overpopulation) scales on the engine capacity (migration.py)."""
        from .migration import free_land_scales

        return free_land_scales(pop_k, capacity_k)

    def location(self, types: Mapping[str, float], rates: Mapping[str, float], *, pop_k: float, capacity_k: float,
                 raw_material: str | None, owner: str | None, staffed: Mapping[str, float] = (),
                 prosperity: float = 0.0, climate: str | None = None, settled: bool = False) -> dict[str, float]:
        """Consumption change (food a month, + eats more) of one location by term, and its foraging food. ``types``
        are the pops (thousands), ``rates`` the pop types' own food per 1,000 (the modifiers multiply the base rate).
        ``settled``: the privileges include all the AI enacts in its first years (``adopted_lines``), else those of
        the first month (``adopted_lines_day0``)."""

        def eat(lines: Mapping[str, float]) -> float:
            return sum(max(0.0, types.get(t, 0.0)) * float(rates.get(t, 0.0)) * v for t, v in lines.items())

        ab, av, op = self.scales(pop_k, capacity_k)
        good = str(raw_material or "").split(":")[-1]
        owner = owner or ""
        kitchens: dict[str, float] = defaultdict(float)
        for key, n in dict(staffed).items():
            for t, v in self.buildings.get(key, {}).items():
                kitchens[t] += float(n) * v
        return {
            "free_land": ab * eat(self.free_land.get(FREE_LAND[0], {})) + av * eat(self.free_land.get(FREE_LAND[1], {})),
            "forage": ab * self.forage.get(FREE_LAND[0], 0.0) + av * self.forage.get(FREE_LAND[1], 0.0),
            "overpopulation": op * eat(self.overpopulation),
            "rgo_statics": eat(self.rgo_statics.get(good, {})) if good else 0.0,
            "literacy": self.literacy_by_owner.get(owner, 0.0) * eat(self.literacy),
            "serfdom": self.serfdom_by_owner.get(owner, 0.0) * eat(self.serfdom),
            "kitchens": eat(kitchens),
            "prosperity": max(0.0, prosperity) * eat(self.prosperity),
            "privileges": eat(self.country_lines.get(owner, {}))
            + eat((self.adopted_lines if settled else self.adopted_lines_day0).get(owner, {})),
            "winter": self.winter_share * eat(self.winter.get(self.winter_level(climate), {})) if self.winter_share else 0.0,
            "climate": eat(self.climate_eating(climate)),
        }


def engine_capacity(land_k: float, pop_k: float, idle_peasants_k: float) -> float:
    """The engine's population capacity of a location under the mod's townsfolk rule: every person gives a place
    (``total_population``), every subsistence peasant takes one back (``pp_subsistence_land``), plus the arable land."""
    return max(0.0, float(land_k) + float(pop_k) - float(idle_peasants_k))


# --------------------------------------------------------------------------------------------- readers
def load_terms(rules, *, buildings: Iterable[str] = (), mod_root: Path | None = None) -> FoodTerms:
    """The modifier lines from the rules' merged static modifiers, pop types and societal values, and the staffed
    buildings' ``modifier`` blocks."""
    statics = getattr(rules, "statics", {}) or {}
    terms = FoodTerms()
    for key in FREE_LAND:
        if key in statics:
            terms.free_land[key] = pop_food_lines(statics[key])
            terms.forage[key] = _numbers(statics[key]).get("local_monthly_food", 0.0)
    if OVERPOPULATION in statics:
        terms.overpopulation = pop_food_lines(statics[OVERPOPULATION])
    if PROSPERITY in statics:
        terms.prosperity = pop_food_lines(statics[PROSPERITY])
    # the mod adds the prosperity and winter food lines by an inject in in_game, which the rules' per-scope merge does
    # not join to vanilla's main_menu definition: add the injects' lines here
    if mod_root is not None:
        for t, v in inject_pop_lines(mod_root, PROSPERITY).items():
            terms.prosperity[t] = terms.prosperity.get(t, 0.0) + v
    for level in WINTER_LEVELS:
        name = f"winter_{level}"
        lines = dict(pop_food_lines(statics[name])) if name in statics else {}
        if mod_root is not None:
            for t, v in inject_pop_lines(mod_root, name).items():
                lines[t] = lines.get(t, 0.0) + v
        if lines:
            terms.winter[level] = lines
    for key, body in (getattr(rules, "classes", {}) or {}).get("climate", {}).items():
        if isinstance(body, CList):
            level = body.first("winter")
            if isinstance(level, str):
                terms.winter_by_climate[str(key)] = level
            lines: dict[str, float] = {}
            for block in body.values("location_modifier"):
                for t, v in pop_food_lines(block).items():
                    lines[t] = lines.get(t, 0.0) + v
            if lines:
                terms.climate_lines[str(key)] = lines
    for key, body in statics.items():
        if key.startswith(RGO_BONUS_PREFIX):
            lines = pop_food_lines(body)
            if lines:
                terms.rgo_statics[key[len(RGO_BONUS_PREFIX):]] = lines
    for key, body in (getattr(rules, "pop_types", {}) or {}).items():
        if key in POP_TYPES and isinstance(body, CList):
            for block in body.values("literacy_impact"):
                for t, v in pop_food_lines(block).items():
                    terms.literacy[t] = terms.literacy.get(t, 0.0) + v
    societal = (getattr(rules, "societal_values", {}) or {}).get(SERFDOM)
    if isinstance(societal, CList):
        for block in societal.values("left_modifier"):
            for t, v in pop_food_lines(block, "global").items():
                terms.serfdom[t] = terms.serfdom.get(t, 0.0) + v
    modifiers = getattr(rules, "modifiers", None)
    for key in buildings:
        try:
            lines = pop_food_lines(modifiers(key)) if callable(modifiers) else {}
        except Exception:  # noqa: BLE001 - a building without a readable modifier block changes nothing
            lines = {}
        if lines:
            terms.buildings[key] = lines
    return terms


def inject_pop_lines(mod_root: Path, name: str) -> dict[str, float]:
    """pop type -> the ``local_<pop>_food_consumption`` lines the mod's in_game static modifier files inject into
    ``name``."""
    out: dict[str, float] = {}
    for path in sorted((Path(mod_root) / IN_GAME_STATICS).glob("*.txt")):
        text = _uncommented(path)
        for m in re.finditer(rf"(?m)^\s*(?:TRY_INJECT|INJECT):{name}\s*=\s*\{{", text):
            body = _blocks(text[m.start():]).get(name, "")
            for t in POP_TYPES:
                v = _sum_lines(body, (f"local_{t}_food_consumption",))
                if v:
                    out[t] = out.get(t, 0.0) + v
    return out


_BLOCK_RE = re.compile(r"(?m)^\s*(?:INJECT:|TRY_INJECT:|REPLACE:|TRY_REPLACE:|REPLACE_OR_CREATE:)?([A-Za-z0-9_]+)\s*=\s*\{")


def _uncommented(path: Path) -> str:
    if not path.is_file():
        return ""
    return "\n".join(line.split("#", 1)[0] for line in path.read_text(encoding="utf-8-sig").splitlines())


def _blocks(text: str) -> dict[str, str]:
    """Top-level ``name = { ... }`` bodies of a script file (a later block of the same name replaces the earlier)."""
    out: dict[str, str] = {}
    pos = 0
    while (m := _BLOCK_RE.search(text, pos)) is not None:
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out[m.group(1)] = text[m.end(): i - 1]
        pos = i
    return out


def _sum_lines(body: str, keys: Iterable[str]) -> float:
    total = 0.0
    for key in keys:
        total += sum(float(v) for v in re.findall(rf"(?m)^\s*{key}\s*=\s*(-?\d+(?:\.\d+)?)", body))
    return total


def peasant_literacy_by_owner(mod_root: Path, levels: Mapping[str, int], groups: Mapping[str, int],
                              pop_type: str = "peasants", held: Mapping[str, set[str]] | None = None) -> dict[str, float]:
    """country -> the pop type's start literacy (0..1): its ``global_max_literacy`` and ``global_<pop>_max_literacy``
    from the country base values and the general first-age advances it holds (``held``: start_technology.start_holdings;
    without it every advance at or below its group; pops start at their maximum literacy). Specific, cultural and
    religious sources are not counted, so this errs low."""
    keys = ("global_max_literacy", f"global_{pop_type}_max_literacy")
    base = _sum_lines(_uncommented(Path(mod_root) / COUNTRY_BASE_VALUES), keys)
    per_advance: dict[str, float] = {}
    for rel in LITERACY_ADVANCE_FILES:
        for name, body in _blocks(_uncommented(Path(mod_root) / rel)).items():
            if name in levels:
                value = _sum_lines(body, keys)
                if value or name not in per_advance:
                    per_advance[name] = value
    out = {}
    for tag, group in groups.items():
        if held is not None:
            value = sum(v for adv, v in per_advance.items() if adv in held.get(tag, set()))
        else:
            value = sum(v for adv, v in per_advance.items() if levels.get(adv, 99) <= group)
        out[tag] = max(0.0, min(100.0, base + value)) / 100.0
    return out


def setup_serfdom(vanilla_root: Path, mod_root: Path) -> dict[str, float]:
    """country -> serfdom share 0..1 at game start: the setup's ``serfdom_vs_free_subjects`` (negative = serfdom),
    from the country block's government or else its templates (``include``; the last include that sets it wins)."""
    from eu5gameparser.clausewitz.parser import parse_file

    def setup_root() -> list[Path]:
        return [Path(mod_root) / "main_menu/setup", Path(vanilla_root) / "game/main_menu/setup"]

    countries = next((root / "1337/10_countries.txt" for root in setup_root() if (root / "1337/10_countries.txt").is_file()), None)
    if countries is None:
        return {}
    cache: dict[str, float | None] = {}

    def own_value(block) -> float | None:
        value = None
        for gov in block.values("government") if hasattr(block, "values") else []:
            if isinstance(gov, CList):
                for e in gov.entries:
                    if e.key == SERFDOM and isinstance(e.value, (int, float)):
                        value = float(e.value)
        return value

    def from_includes(block, depth=0) -> float | None:
        value = None
        for name in block.values("include") if hasattr(block, "values") else []:
            v = template(str(name).strip('"'), depth + 1)
            if v is not None:
                value = v
        return value

    def template(name: str, depth: int) -> float | None:
        if name in cache or depth > 8:
            return cache.get(name)
        path = next((root / "templates" / f"{name}.txt" for root in setup_root() if (root / "templates" / f"{name}.txt").is_file()), None)
        cache[name] = None
        if path is None:
            return None
        body = parse_file(path)
        value = own_value(body)
        if value is None:
            value = from_includes(body, depth)
        cache[name] = value
        return value

    out = {}
    top = parse_file(countries)
    for outer in top.values("countries"):
        for inner in outer.values("countries") if isinstance(outer, CList) else []:
            for entry in inner.entries if isinstance(inner, CList) else []:
                if not isinstance(entry.value, CList):
                    continue
                value = own_value(entry.value)
                if value is None:
                    value = from_includes(entry.value)
                if value is not None:
                    out[entry.key] = max(0.0, min(1.0, -value / 100.0))
    return out


# --------------------------------------------------------------------------------------------- the country's start
def _stmt_numbers(body, block: str) -> dict[str, float]:
    """key -> summed numeric value of the ``block = { ... }`` statements of a parsed definition (start_technology
    statements; script value names are left out: every ``monthly_food_productivity_*`` value is 0 in the mod)."""
    out: dict[str, float] = defaultdict(float)
    for stmt in body or ():
        if stmt.key == block and isinstance(stmt.value, tuple):
            for line in stmt.value:
                if line.key and isinstance(line.value, str):
                    try:
                        out[line.key] += float(line.value)
                    except ValueError:
                        continue
    return out


def object_lines(vanilla_root: Path, mod_root: Path) -> dict[str, dict[str, dict[str, float]]]:
    """kind (``COUNTRY_OBJECTS``) -> object -> its country modifier's numeric lines, from the game's and the mod's
    definitions as the game merges them (law policies are the blocks inside each law)."""
    from prosper_or_perish_constructor import start_technology as st

    out: dict[str, dict[str, dict[str, float]]] = {}
    for kind, (folder, block) in COUNTRY_OBJECTS.items():
        defs = st._definitions(Path(vanilla_root), Path(mod_root), folder)
        found: dict[str, dict[str, float]] = {}
        if kind == "policy":
            for body in defs.values():
                for stmt in body:
                    if stmt.is_block and stmt.key and st._is_policy(stmt):
                        lines = _stmt_numbers(stmt.value, block)
                        if lines:
                            found[str(stmt.key)] = dict(lines)
        else:
            for name, body in defs.items():
                lines = _stmt_numbers(body, block)
                if lines:
                    found[name] = dict(lines)
        out[kind] = found
    return out


def food_lines_of(numbers: Mapping[str, float]) -> tuple[dict[str, float], float]:
    """(pop type -> ``global_<pop>_food_consumption``, ``global_local_food_output_modifier``) of a modifier's lines."""
    return pop_food_lines(numbers, "global"), float(numbers.get(LOCAL_FOOD_OUTPUT, 0.0))


def societal_food(rules) -> dict[str, tuple[dict[str, float], float, dict[str, float], float]]:
    """societal value -> (left consumption lines, left Province Food output, right lines, right output), the game's and
    the mod's lines merged (``rules.societal_values``)."""
    out = {}
    for key, body in (getattr(rules, "societal_values", {}) or {}).items():
        if not isinstance(body, CList):
            continue
        sides = []
        for side in ("left_modifier", "right_modifier"):
            numbers: dict[str, float] = defaultdict(float)
            for block in body.values(side):
                for k, v in _numbers(block).items():
                    numbers[k] += v
            sides.append(food_lines_of(numbers))
        out[str(key)] = (sides[0][0], sides[0][1], sides[1][0], sides[1][1])
    return out


def societal_scale(value: float) -> tuple[float, float]:
    """(left share, right share) of a societal value at ``value`` (-100..100): the left modifier at -value / 100 when
    negative, the right at value / 100 when positive (the convention of ``setup_serfdom``)."""
    v = max(-100.0, min(100.0, float(value)))
    return max(0.0, -v) / 100.0, max(0.0, v) / 100.0


@dataclass
class CountryFood:
    """The country's start objects and societal values, read from the setup and the game's and the mod's files."""

    lines: dict[str, dict[str, float]] = field(default_factory=dict)        # country -> pop type -> consumption
    food_output: dict[str, float] = field(default_factory=dict)             # country -> Province Food output modifier
    sources: dict[str, int] = field(default_factory=dict)                   # "kind:object" -> countries holding it
    societal_output: dict[str, float] = field(default_factory=dict)         # country -> of it from societal values


def country_food(rules, vanilla_root: Path, mod_root: Path, countries=None) -> CountryFood:
    """Per country of the 1337 setup: the food consumption lines of its start privileges, law policies, government
    reforms and government type (serfdom's slave line stays in its own term), and the Province Food output modifier of
    those objects plus every societal value at its setup position (serfdom's included). Script values (the vanilla
    ``monthly_food_productivity_*`` lines) are left out: every one of them is 0 in the mod."""
    from prosper_or_perish_constructor import start_technology as st

    countries = countries if countries is not None else st.country_blocks(Path(vanilla_root), Path(mod_root))
    objects = object_lines(vanilla_root, mod_root)
    values = societal_food(rules)
    out = CountryFood()
    used: dict[str, int] = defaultdict(int)
    for c in countries:
        held = [("privilege", x) for x in c.privileges] + [("policy", pol) for _, pol in c.laws]
        held += [("reform", x) for x in c.reforms]
        if c.government_type:
            held.append(("government", c.government_type))
        lines: dict[str, float] = defaultdict(float)
        output = 0.0
        for kind, name in held:
            numbers = objects.get(kind, {}).get(name)
            if not numbers:
                continue
            eat, food = food_lines_of(numbers)
            if eat or food:
                used[f"{kind}:{name}"] += 1
            for t, v in eat.items():
                lines[t] += v
            output += food
        sv_output = 0.0
        for key, value in c.societal_values:
            if key not in values:
                continue
            left, right = societal_scale(value)
            left_eat, left_food, right_eat, right_food = values[key]
            sv_output += left * left_food + right * right_food
            if key != SERFDOM:      # serfdom's consumption is its own term
                for t, v in left_eat.items():
                    lines[t] += left * v
                for t, v in right_eat.items():
                    lines[t] += right * v
        if any(abs(v) > 1e-12 for v in lines.values()):
            out.lines[c.tag] = {t: v for t, v in lines.items() if abs(v) > 1e-12}
        if abs(output + sv_output) > 1e-12:
            out.food_output[c.tag] = output + sv_output
        if abs(sv_output) > 1e-12:
            out.societal_output[c.tag] = sv_output
    out.sources = dict(sorted(used.items(), key=lambda kv: -kv[1]))
    return out


# --------------------------------------------------------------------------------------------- the first five years
# Measured from the game's own saves (third round, 2026-12-04; tools/start_food_game_rates.py,
# pp_workspace/demand_study/start_food_europe_gap.md): what the AI enacts and researches in its first years, and the
# peasants' start literacy.
AI_ADOPTIONS = Path("config/start_food_ai_adoptions.csv")
AI_ADVANCES = Path("config/start_food_ai_advances.csv")
PEASANT_LITERACY = Path("config/start_peasant_literacy.csv")
DAY0_ADOPTION_DATE = 13370501      # enacted in the first month (China's noble_serfdom_rights of 1337.5.1): day 0


def _rows(path: Path) -> list[dict[str, str]]:
    import csv

    if not Path(path).is_file():
        return []
    with Path(path).open(encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def _date_number(text: str) -> int:
    parts = [int(v) for v in str(text).split(".")[:3]]
    return parts[0] * 10000 + parts[1] * 100 + parts[2]


def policy_laws(vanilla_root: Path, mod_root: Path) -> dict[str, str]:
    """law policy -> the law it belongs to (the law blocks of the game's and the mod's files, as ``object_lines``)."""
    from prosper_or_perish_constructor import start_technology as st

    folder, _ = COUNTRY_OBJECTS["policy"]
    out = {}
    for law, body in st._definitions(Path(vanilla_root), Path(mod_root), folder).items():
        for stmt in body:
            if stmt.is_block and stmt.key and st._is_policy(stmt):
                out[str(stmt.key)] = str(law)
    return out


def ai_adoptions(repo: Path, objects: Mapping[str, Mapping[str, Mapping[str, float]]], countries=(),
                 laws: Mapping[str, str] | None = None) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """(settled lines, day-0 lines) per country: the consumption lines of the food privileges and
    law policies the AI enacted after the start in every reference run (``AI_ADOPTIONS``). The rule: the two food
    privileges (noble_serfdom_rights, partial_yield) have empty ``potential`` and ``allow`` blocks, so any country can
    enact them at once; which countries the AI makes enact them is its choice, the same in both runs for the large
    ones (Castile, England, Naples, Bohemia, China yes; France, the Mamluks, the Hafsids no), so the model takes what
    every run did. An object the country's setup already holds is not counted twice (``countries``:
    start_technology.country_blocks); a new policy replaces its law's setup policy (``laws``: ``policy_laws``), whose
    lines then go. None of the enacted objects carries a Province Food output line (checked in the tests)."""
    setup = {c.tag: c for c in countries}
    laws = dict(laws or {})
    lines: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    lines0: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for row in _rows(Path(repo) / AI_ADOPTIONS):
        tag, kind, obj = row["tag"], row["kind"], row["object"]
        c = setup.get(tag)
        if c is not None and (obj in c.privileges or obj in {pol for _, pol in c.laws}):
            continue
        eat, _ = food_lines_of(objects.get(kind, {}).get(obj, {}))
        eat = dict(eat)
        if kind == "policy" and c is not None and obj in laws:
            for law, old in c.laws:
                if laws.get(old) == laws[obj] or law == laws[obj]:
                    old_eat, _ = food_lines_of(objects.get("policy", {}).get(old, {}))
                    for t, v in old_eat.items():
                        eat[t] = eat.get(t, 0.0) - v
        day0 = _date_number(row["date"]) <= DAY0_ADOPTION_DATE
        for t, v in eat.items():
            lines[tag][t] += v
            if day0:
                lines0[tag][t] += v

    def clean(d):
        return {k: {t: v for t, v in x.items() if abs(v) > 1e-12} for k, x in d.items()
                if any(abs(v) > 1e-12 for v in x.values())}

    return clean(lines), clean(lines0)


def ai_advances(repo: Path) -> dict[str, set[str]]:
    """country -> the peasant food advances it held in every reference run five years in (``AI_ADVANCES``)."""
    out: dict[str, set[str]] = defaultdict(set)
    for row in _rows(Path(repo) / AI_ADVANCES):
        out[row["tag"]].add(row["advance"])
    return dict(out)


def peasant_literacy_from_game(repo: Path) -> dict[str, float]:
    """country -> the peasants' literacy (0..1) in the month-1 reference save (``PEASANT_LITERACY``): the game's own
    start literacy, cultural and religious sources included, which ``peasant_literacy_by_owner`` leaves out."""
    return {row["tag"]: float(row["literacy"]) for row in _rows(Path(repo) / PEASANT_LITERACY)}
