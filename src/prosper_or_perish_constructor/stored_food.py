"""Stored-food effect carrier (EU5 1.4): one province modifier per whole month of stored food.

EU5 1.4 deleted the engine-scaled static modifier ``positive_province_food_growth``. Its per-stored-year effects,
growth included, come back through this carrier; the engine's own storage growth term is off
(``NPop.FOOD_STORAGE_POP_GROWTH = 0`` in pp_defines_adjustments.txt), so growth from stored food is the
``local_population_growth`` of the Stored Food modifier:

- ``pp_food_store_<s>`` ("Stored Food: s months", s = 0 to 26; 25 and 26 since 2026-12-16 carry step 24's lines, the
  24-month cap of growth and every effect stays): since 2026-10-03 one province modifier
  per whole month, so a province carries exactly one and it shows with its true values in the location view's
  province modifier list (Jan: one food storage modifier in its rightful place; the size-scaled carriers did not show
  their scaled values). Step s holds every stored-food effect at that store, worked out exactly and rounded once to
  five decimals (``step_payload``): population growth from ``growth_by_month`` (linear between the knots; 2026-10-06,
  Jan: a slight taper above 18 months to a round value at the cap), ``[stored_food.per_year]`` x s / 12 (prosperity,
  migration, devastation recovery), the store lever, ``[stored_food.low]`` x the years short of ``pivot_months`` or ``[stored_food.full]``
  x the years above (the Grange's Surplus Sales), and the store curve ``[stored_food.curve]`` (2026-10-03, Jan's farm
  trade-off): the Province Food output of every maker follows ``province_food_share`` (its output as a share of the
  output at an empty store, linear between the knots, 0 at the pivot) and every staple food's output (``staple_foods.py``:
  staple crops, animals and fruits, 2026-10-04) follows its factor x that line (``staple_per_province_food``, own
  factors in ``staple_per_province_food_by_good``), so every staple food maker feeds the province while its store is
  low and sends its goods to market while it is full. The pivot step carries no lever or curve line, so no country
  base value belongs to the lever.
- the province-scope scripted effect ``pp_refresh_stored_food``: works out the province's consumption once (the
  location loop is the expensive part) and the stored months from it. The step is the months rounded to the nearest
  whole month (half rounds up), re-picked only when the store moved more than half a month + ``deadband_months``
  away from the carried step, so a store on a boundary does not flip. A province nobody eats in carries no step. The
  stored months themselves stay in ``pp_stored_food_months`` (re-set past the deadband) for the AI weights; variables
  carry +100 (a variable at 0 counts as unset); a province never refreshed starts below every store. A step change
  removes only the carried step's modifier and finds both steps by halving the 25 steps (5 comparisons each).
  No old-save support (Jan, 2026-10-06: the shipped mod is not save compatible across versions).
- display helpers (view only, location scope): ``pp_stored_food_step`` (the carried step, -1 without one; the location
  view's food chip shows that step modifier, location_status.py) and ``pp_province_food_storage_growth`` (the carried
  step's growth).
- ``pp_stored_food_staple_line`` (location scope): the crop line of the carried step; the crop farms'
  ``ai_construct_weight`` takes it out of the crop output modifier it reads as land quality (crop_farms.py).

The refresh runs from ``in_game/common/on_action/pp_stored_food.txt`` (monthly country pulse, staggered over the month)
and once at game start (pp_game_start.txt).

Start store cut (2026-12-04, Jan: a new game starts with stores near full, world 31 stored months at the first save):
``start_store_months`` in ``[stored_food]``. Once, 32 days into a new game (after the first monthly pass) (``on_game_start`` with a delay, generated
``in_game/common/on_action/pp_start_food_store.txt``; never on a pulse, a loaded save never runs it), every province
store (per province and owner) above that many months of its own consumption is cut to it with the vanilla effect
``change_province_food`` (negative amounts are vanilla's own use: black_death.txt, little_ice_age_actions.txt), and the
province's Stored Food step is refreshed at once. Only provinces that gain food each month are cut (a province in
deficit lives off its store: the start validator lost a fifth of its food pools when every store was cut). Stores
below it and provinces nobody eats in stay as they are; the
same for player and AI. 0 switches the cut off (no on_action is written). ``ppc build`` / ``ppc sync`` write the generated files in their finalize
step; ``check`` reports files that differ from the configuration.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
import tomllib

CONFIG_SECTION = "stored_food"
CURVE_SECTION = "curve"
FOOD_KEY = "local_local_food_output_modifier"    # Province Food output of every maker (the store curve's main line)
STAPLE_LINE_VALUE = "pp_stored_food_staple_line"  # location scope: the carried step's crop line (crop farm AI weights)
STAPLE_KEY = "staple_output"   # in [stored_food.low] / [stored_food.full]: one line per provisioned good
REFRESH_EFFECT = "pp_refresh_stored_food"
MONTHS_VALUE = "pp_stored_food_province_months"
CONSUMPTION_VALUE = "pp_stored_food_province_consumption"
# The refresh sums the province's locations once and keeps the sums for the month in province variables; the plain
# values read them (pp_province_food_storage.txt, pp_food_building_values.txt), so the Tavern and Grange controllers, AI
# weights and displays stop summing the locations again (2026-12-17, about 2 s a game year). The refresh walks the
# locations once for both sums (one effect loop, locals + 100 that never reach 0); the _now values sum the same for a
# province never refreshed.
CONSUMPTION_NOW_VALUE = "pp_stored_food_province_consumption_now"
PRODUCTION_LOCAL = "pp_stored_food_production"
CONSUMPTION_VARIABLE = "pp_sf_cons"
BALANCE_NOW_VALUE = "pp_province_food_balance_now"
BALANCE_VARIABLE = "pp_sf_bal"
SIZE_VARIABLE = "pp_stored_food_months"         # stored months + 100 (AI weights: pp_location_stored_months)
STEP_PREFIX = "pp_food_store_"                  # pp_food_store_0 .. pp_food_store_26
STEP_VARIABLE = "pp_food_store_step"            # carried step + 100
STEP_LOCAL = "pp_food_store_new"
STEP_CHANGE_LOCAL = "pp_food_store_change"
CURVE_MONTHS = 24                               # the cap of the growth law and the store curve:
                                                # NEconomy.GROWTH_FROM_FOOD_MULTIPLIER_MAX x 12 months
# The top step (2026-12-16, Jan: "we add a 25th month of storage where population growth is the same, but above 24
# months the Grange turns on ... or we could even make it 26"): steps 25 and 26 carry step 24's lines exactly, so the
# growth maximum and every other effect stay where they are; they only let the store be read past 24 months (the
# Grange controller, script_values/pp_grange_throughput.txt, holds a full province at 25 by default).
STEPS = 26
NO_STEP = 99                                    # a province nobody eats in: no step
UNSET_VALUE = 50                                # "never refreshed": below every store (0 months = 100)
CONSUMPTION_LOCAL = "pp_stored_food_consumption"
TARGET_LOCAL = "pp_stored_food_target"
CHANGE_LOCAL = "pp_stored_food_change"
VARIABLE_OFFSET = 100
DECIMALS = 5   # EU5 1.4 rejects six-decimal static-modifier values ("Badly read script value")
MONTHS_PER_YEAR = 12
READING_LOCAL = "pp_stored_food_reading"        # the stored months the AI weights read, capped at CURVE_MONTHS
EPSILON = 0.00001   # the engine's fixed-point step

STATIC_MODIFIERS = Path("in_game/common/static_modifiers/pp_stored_food.txt")
SCRIPT_VALUES = Path("in_game/common/script_values/pp_stored_food.txt")
SCRIPTED_EFFECTS = Path("in_game/common/scripted_effects/pp_stored_food.txt")
LOCALIZATION = Path("main_menu/localization/english/pp_stored_food_l_english.yml")
START_ON_ACTION = Path("in_game/common/on_action/pp_start_food_store.txt")
GENERATED_FILES = (STATIC_MODIFIERS, SCRIPT_VALUES, SCRIPTED_EFFECTS, LOCALIZATION, START_ON_ACTION)
START_EFFECT = "pp_cut_start_food_store"        # province scope: cut the store to start_store_months
START_ACTION = "pp_start_food_store"            # the on_action run once, START_DELAY_DAYS into a new game
START_DELAY_DAYS = 32                           # after the first monthly pass: the food balance is the game's own then
BALANCE_VALUE = "pp_province_food_balance"      # province scope, food gained a month (pp_food_building_values.txt)
START_CONSUMPTION_LOCAL = "pp_start_store_consumption"
START_EXCESS_LOCAL = "pp_start_store_excess"
# The engine draws a static modifier with gfx/interface/icons/modifiers/<key>.dds (vanilla: overpopulation, looted) and
# falls back to a generic icon; each step gets the location view's Stored Food chip icon.
STEP_ICONS = Path("main_menu/gfx/interface/icons/modifiers")
STEP_ICON_SOURCE = Path("main_menu/gfx/interface/icons/flat_icons/trade_market/food_stockpile.dds")


GROWTH_KEY = "local_population_growth"
GROWTH_VALUE = "pp_province_food_storage_growth"
STEP_VALUE = "pp_stored_food_step"               # the carried step, -1 without one (the location view's food chip)

HEADER = "# Generated by ppc build from [stored_food] in constructor.toml (stored_food.py); do not edit by hand.\n"

# Player-facing plain text (generated static-modifier descriptions take no concept links); no balance numbers, the
# modifier tooltip shows them.
DESCRIPTION = (
    "The food this province holds in storage, counted in months of its own consumption. Full stores let its people grow "
    "faster, and they help the province recover from devastation, draw settlers and prosper. While the store is low, "
    "food is worth more here: the farms, flocks, fisheries and orchards keep more of their harvest to feed the province, "
    "the taverns serve more and the granges find little to pack. While it is full, food is worth less: they send more of "
    "their staple foods to market and the surplus is left to the granges. The effects follow the store month by month, "
    "up to a cap."
)


@dataclass(frozen=True)
class StoredFoodConfig:
    deadband_months: float
    per_year: tuple[tuple[str, float], ...]
    pivot_months: float = 12.0
    low: tuple[tuple[str, float], ...] = ()    # Low Stores: per year short of the pivot, staple lines expanded
    full: tuple[tuple[str, float], ...] = ()   # Full Stores: per year above the pivot, staple lines expanded
    # the store curve ([stored_food.curve]): (months, Province Food output as a share of the output at an empty store)
    food_curve: tuple[tuple[float, float], ...] = ()
    staple_factor: float = 0.0                 # a staple food's line = this x the Province Food line (the crop farm goods)
    staple_goods: tuple[str, ...] = ()         # the staple foods (staple_foods.py), every one on the curve
    staple_factor_by_good: tuple[tuple[str, float], ...] = ()   # goods with their own factor (fish, fruit, game, wool)
    # growth_by_month: (stored months, local_population_growth); empty = the per_year growth x stored years
    growth_curve: tuple[tuple[float, float], ...] = ()
    # once at the start of a new game, every store above this many months of its consumption is cut to it; 0 = off
    start_store_months: float = 0.0
    # goods whose output carries the Province Food line itself ([stored_food.curve] province_food_line_goods; 2026-12-15:
    # the Tavern's Takings, so the Tavern's money follows the store while its food, Tavern Fare, stays fixed)
    line_goods: tuple[str, ...] = ()
    # province-scope scripted effects called at the end of every refresh ([stored_food] after_refresh; 2026-12-15:
    # the Tavern throughput controller)
    after_refresh: tuple[str, ...] = ()
    # further sums the refresh's walk keeps in locals (+ the offset) for the after_refresh effects: local -> value
    walk_sums: tuple[tuple[str, str], ...] = ()

    def factor(self, good: str) -> float:
        """The store curve factor of a staple food: its own, else ``staple_factor``."""
        return dict(self.staple_factor_by_good).get(good, self.staple_factor)


@dataclass(frozen=True)
class StoredFoodResult:
    files_changed: int
    changed: tuple[Path, ...]


def load_config(project: Path) -> StoredFoodConfig:
    raw = tomllib.loads(project.read_text(encoding="utf-8-sig"))
    section = raw.get(CONFIG_SECTION)
    if not isinstance(section, dict) or not isinstance(section.get("per_year"), dict):
        raise ValueError(f"{project}: [{CONFIG_SECTION}] with a [{CONFIG_SECTION}.per_year] table is required")
    deadband = float(section.get("deadband_months", 0.05))
    if not 0 <= deadband < 1:
        raise ValueError(f"{project}: [{CONFIG_SECTION}] deadband_months must be in [0, 1)")
    per_year = tuple((str(key), float(value)) for key, value in section["per_year"].items())
    if not per_year:
        raise ValueError(f"{project}: [{CONFIG_SECTION}.per_year] is empty")
    pivot = float(section.get("pivot_months", 12))
    if not 0 < pivot < 24:
        raise ValueError(f"{project}: [{CONFIG_SECTION}] pivot_months must be between 0 and 24")
    start_months = float(section.get("start_store_months", 0))
    if not 0 <= start_months <= 24 or round(start_months, DECIMALS) != start_months:
        raise ValueError(f"{project}: [{CONFIG_SECTION}] start_store_months must be in [0, 24] with at most "
                         f"{DECIMALS} decimals")
    curve_table = dict(section.get(CURVE_SECTION, {}))
    line_goods = tuple(str(g) for g in curve_table.pop("province_food_line_goods", []))
    food_curve, staple_factor, staple_goods_, by_good = _curve(curve_table, pivot,
                                                               f"{project}: [{CONFIG_SECTION}.{CURVE_SECTION}]")
    return StoredFoodConfig(
        deadband_months=deadband,
        per_year=per_year,
        pivot_months=pivot,
        low=_lever_payload(section.get("low", {}), f"{project}: [{CONFIG_SECTION}.low]"),
        full=_lever_payload(section.get("full", {}), f"{project}: [{CONFIG_SECTION}.full]"),
        food_curve=food_curve,
        staple_factor=staple_factor,
        staple_goods=staple_goods_,
        staple_factor_by_good=by_good,
        growth_curve=_growth_curve(section.get("growth_by_month"), per_year, f"{project}: [{CONFIG_SECTION}]"),
        start_store_months=start_months,
        line_goods=line_goods,
        after_refresh=tuple(str(e) for e in section.get("after_refresh", [])),
        walk_sums=tuple((str(k), str(v)) for k, v in dict(section.get("walk_sums") or {}).items()),
    )


def _growth_curve(table: object, per_year: tuple[tuple[str, float], ...], where: str) -> tuple[tuple[float, float], ...]:
    """``growth_by_month``: stored months -> the step's population growth (linear between the knots, 0 to the cap,
    never falling). It replaces the per-year growth line, so ``[stored_food.per_year]`` must not carry one too."""
    if table is None:
        return ()
    if not isinstance(table, dict) or len(table) < 2:
        raise ValueError(f"{where} growth_by_month needs at least two knots (stored months = growth)")
    if GROWTH_KEY in dict(per_year):
        raise ValueError(f"{where} growth_by_month replaces [{CONFIG_SECTION}.per_year] {GROWTH_KEY}; keep one")
    knots = tuple(sorted((float(months), float(growth)) for months, growth in table.items()))
    if knots[0] != (0.0, 0.0) or knots[-1][0] != CURVE_MONTHS:
        raise ValueError(f"{where} growth_by_month must run from 0 (= 0) to {CURVE_MONTHS} stored months")
    if any(b[1] < a[1] for a, b in zip(knots, knots[1:])):
        raise ValueError(f"{where} growth_by_month must never fall with the store")
    return knots


def growth_at(config: StoredFoodConfig, months: float | Decimal) -> Decimal:
    """Population growth from Stored Food at ``months`` stored, exact: ``growth_by_month`` (linear between the knots)
    or, without it, the per-year growth x stored years."""
    months = Decimal(repr(float(months))) if not isinstance(months, Decimal) else months
    if not config.growth_curve:
        return Decimal(repr(dict(config.per_year).get(GROWTH_KEY, 0.0))) * months / MONTHS_PER_YEAR
    knots = [(Decimal(repr(m)), Decimal(repr(g))) for m, g in config.growth_curve]
    for (m0, g0), (m1, g1) in zip(knots, knots[1:]):
        if months <= m1:
            return g0 + (g1 - g0) * (max(months, m0) - m0) / (m1 - m0)
    return knots[-1][1]


def _curve(
    table: object, pivot: float, where: str
) -> tuple[tuple[tuple[float, float], ...], float, tuple[str, ...], tuple[tuple[str, float], ...]]:
    """``[stored_food.curve]``: the knots of ``province_food_share`` (stored months -> Province Food output as a share
    of the output at an empty store), ``staple_per_province_food`` (every staple food's factor) and
    ``staple_per_province_food_by_good`` (goods with their own). The goods are the staple foods (``staple_foods.py``,
    the ``staple_group`` column of config/goods_categories.csv), never a list of the curve's own. Empty: no curve."""
    from prosper_or_perish_constructor import staple_foods

    if not isinstance(table, dict):
        raise ValueError(f"{where} must be a table")
    if not table:
        return (), 0.0, (), ()
    shares = table.get("province_food_share")
    if not isinstance(shares, dict) or len(shares) < 2:
        raise ValueError(f"{where} province_food_share needs at least two knots (stored months = share)")
    knots = tuple(sorted((float(months), float(share)) for months, share in shares.items()))
    if knots[0][0] != 0 or knots[-1][0] != CURVE_MONTHS:
        raise ValueError(f"{where} province_food_share must run from 0 to {CURVE_MONTHS} stored months")
    if any(share <= 0 for _, share in knots) or any(b[1] > a[1] for a, b in zip(knots, knots[1:])):
        raise ValueError(f"{where} province_food_share must be positive and never rise with the store")
    if not knots[0][0] < pivot < knots[-1][0]:
        raise ValueError(f"{where} the pivot ({pivot} months) must lie inside the curve")
    if "staple_goods" in table:
        raise ValueError(f"{where} staple_goods is gone: the curve takes every staple food (staple_group column of "
                         "config/goods_categories.csv)")
    factor = float(table.get("staple_per_province_food", 0.0))
    goods = staple_foods.staple_foods() if factor else ()
    own = table.get("staple_per_province_food_by_good", {})
    if not isinstance(own, dict):
        raise ValueError(f"{where} staple_per_province_food_by_good must be a table (good = factor)")
    unknown = sorted(set(own) - set(goods))
    if unknown:
        raise ValueError(f"{where} staple_per_province_food_by_good names goods that are not staple foods: {unknown}")
    by_good = tuple((str(good), float(value)) for good, value in own.items())
    if any(value * factor <= 0 for _, value in by_good):
        raise ValueError(f"{where} staple_per_province_food_by_good must have the sign of staple_per_province_food")
    return knots, factor, goods, by_good


def _curve_share(config: StoredFoodConfig, months: Decimal) -> Decimal:
    """The curve's Province Food share at ``months`` (linear between the knots, flat beyond the ends)."""
    knots = [(Decimal(repr(m)), Decimal(repr(s))) for m, s in config.food_curve]
    if months <= knots[0][0]:
        return knots[0][1]
    for (m0, s0), (m1, s1) in zip(knots, knots[1:]):
        if months <= m1:
            return s0 + (s1 - s0) * (months - m0) / (m1 - m0)
    return knots[-1][1]


def curve_lines(config: StoredFoodConfig, months: float | Decimal) -> dict[str, Decimal]:
    """The store curve at ``months`` stored, exact: the Province Food output line (the share over the pivot's share,
    minus 1: 0 at the pivot) and each staple food's line (its factor x the Province Food line)."""
    if not config.food_curve:
        return {}
    months = Decimal(repr(float(months))) if not isinstance(months, Decimal) else months
    food = _curve_share(config, months) / _curve_share(config, Decimal(repr(config.pivot_months))) - 1
    lines = {FOOD_KEY: food}
    lines.update({f"local_{good}_output_modifier": food for good in config.line_goods})
    if config.staple_factor:
        lines.update({f"local_{good}_output_modifier": Decimal(repr(config.factor(good))) * food
                      for good in config.staple_goods})
    return lines


def province_food_line(config: StoredFoodConfig, months: float) -> float:
    """Province Food output line of the store curve at ``months`` (0 at the pivot; 0 without a curve)."""
    return float(curve_lines(config, months).get(FOOD_KEY, 0))


def staple_line(config: StoredFoodConfig, months: float, good: str | None = None) -> float:
    """A staple food's line of the store curve at ``months`` (0 without one); without ``good`` the line of
    ``staple_factor`` (every crop farm good)."""
    factor = config.factor(good) if good else config.staple_factor
    return float(Decimal(repr(factor)) * Decimal(repr(province_food_line(config, months))))


def staple_goods() -> tuple[str, ...]:
    """The goods the Provisioning methods buy back (provisioning.py), each once, in building order."""
    from prosper_or_perish_constructor import provisioning

    return tuple(dict.fromkeys(provisioning.PROVISIONED_GOOD_BY_BUILDING.values()))


def _lever_payload(table: object, where: str) -> tuple[tuple[str, float], ...]:
    """A Low / Full Stores table as modifier lines: ``staple_output`` becomes one line per provisioned good (none at 0)."""
    if not isinstance(table, dict):
        raise ValueError(f"{where} must be a table")
    lines: list[tuple[str, float]] = []
    for key, value in table.items():
        if str(key) == STAPLE_KEY:
            if float(value) != 0:
                lines += [(f"local_{good}_output_modifier", float(value)) for good in staple_goods()]
        else:
            lines.append((str(key), float(value)))
    return tuple(lines)


def _rounded(lines: tuple[tuple[str, float], ...]) -> dict[str, float]:
    quantum = Decimal(1).scaleb(-DECIMALS)
    return {key: float(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP)) for key, value in lines}


def payload(config: StoredFoodConfig) -> dict[str, float]:
    """The Stored Food modifier's effects (one stored year), rounded to five decimals."""
    return _rounded(config.per_year)


def low_payload(config: StoredFoodConfig) -> dict[str, float]:
    """The Low Stores modifier's effects (one year short of the pivot), rounded to five decimals."""
    return _rounded(config.low)


def full_payload(config: StoredFoodConfig) -> dict[str, float]:
    """The Full Stores modifier's effects (one year above the pivot), rounded to five decimals."""
    return _rounded(config.full)


def format_value(value: float) -> str:
    text = f"{value:.{DECIMALS}f}".rstrip("0")
    if text.endswith("."):
        text += "0"
    return "0.0" if text in {"-0.0", "0.0"} else text


def growth_by_step(config: StoredFoodConfig) -> list[float]:
    """The population growth each step modifier carries (as written, five decimals)."""
    return [step_payload(config, step).get(GROWTH_KEY, 0.0) for step in range(STEPS + 1)]


def step_name(step: int) -> str:
    return f"{STEP_PREFIX}{step}"


def step_payload(config: StoredFoodConfig, step: int) -> dict[str, float]:
    """The Stored Food modifier at ``step`` whole stored months: Stored Food x step / 12, plus Low Stores x the years
    short of the pivot or Full Stores x the years above it, plus the store curve at ``step`` months. Every line is
    worked out exactly (Decimal) and rounded once to five decimals; lines that round to 0 are left out, so the pivot
    step carries no store-lever or curve line at all. The steps above ``CURVE_MONTHS`` (25, 26) carry the cap step's
    lines exactly (2026-12-16: the growth maximum is fixed)."""
    if not 0 <= step <= STEPS:
        raise ValueError(f"step {step} outside 0..{STEPS}")
    pivot = Decimal(repr(config.pivot_months))
    months = Decimal(min(step, CURVE_MONTHS))
    total: dict[str, Decimal] = {}

    def add(lines: tuple[tuple[str, float], ...], years: Decimal) -> None:
        for key, value in lines:
            total[key] = total.get(key, Decimal(0)) + Decimal(repr(value)) * years

    add(config.per_year, months / MONTHS_PER_YEAR)
    if config.growth_curve:
        total[GROWTH_KEY] = growth_at(config, months)
    if months < pivot:
        add(config.low, (pivot - months) / MONTHS_PER_YEAR)
    elif months > pivot:
        add(config.full, (months - pivot) / MONTHS_PER_YEAR)
    for key, value in curve_lines(config, months).items():
        total[key] = total.get(key, Decimal(0)) + value
    quantum = Decimal(1).scaleb(-DECIMALS)
    out = {}
    for key, value in total.items():
        rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
        if rounded != 0:
            out[key] = float(rounded)
    return out


def step_label(step: int) -> str:
    # 2026-12-16 (Jan): the steps from the growth cap up (24, 25, 26) read the same, "24+ months": 25 and 26 exist only
    # for the Grange, the player sees one full store
    if step == 0:
        return "almost empty"
    if step >= CURVE_MONTHS:
        return f"{CURVE_MONTHS}+ months"
    return "1 month" if step == 1 else f"{step} months"


def render_static_modifiers(config: StoredFoodConfig) -> str:
    pivot = format_value(config.pivot_months)
    lines = [
        HEADER,
        "# Stored Food (2026-10-03): one province modifier per whole month of stored food, 0 to 26 months, so the",
        "# province carries exactly one and it shows with its true values in the location view's province modifier list.",
        "# Each step holds every stored-food effect at that store: population growth (growth_by_month; the engine's storage",
        "# growth term is off, NPop.FOOD_STORAGE_POP_GROWTH = 0), Stored Food ([stored_food.per_year]) x months / 12, the store lever:",
        f"# Low Stores ([stored_food.low]) x the years short of {pivot} months, Full Stores ([stored_food.full]) x the years",
        "# above, and the store curve ([stored_food.curve]): Province Food output of every maker by stored month, and the",
        "# crop farm goods' output moving the other way (farms feed a lean province, sell from a full one).",
        "# pp_refresh_stored_food picks the step: the stored months rounded to the nearest whole month, kept while",
        "# the store stays within half a month plus the deadband of it. Values are rounded once, to five decimals.",
        f"# Steps 25 and 26 (2026-12-16) carry step {CURVE_MONTHS}'s lines exactly: growth and every effect stop rising at",
        f"# {CURVE_MONTHS} months; the two steps only show a store the Grange controller keeps past it.",
    ]
    for step in range(STEPS + 1):
        lines += [f"{step_name(step)} = {{", "\tgame_data = { category = province }"]
        lines += [f"\t{key} = {format_value(value)}" for key, value in step_payload(config, step).items()]
        lines.append("}")
    return "\n".join(lines) + "\n"


def render_script_values(config: StoredFoodConfig) -> str:
    offset = VARIABLE_OFFSET
    return (
        f"{HEADER}\n"
        "# Location scope (display only): the Stored Food step (pp_food_store_<s>) the province carries, -1 without one; the\n"
        f"# location view's food chip shows that step modifier itself ({STEP_VARIABLE} holds the step + {offset}).\n"
        f"{STEP_VALUE} = {{\n"
        "\tvalue = -1\n"
        "\tprovince ?= {\n"
        "\t\tif = {\n"
        f"\t\t\tlimit = {{ has_variable = {STEP_VARIABLE} var:{STEP_VARIABLE} > {format_value(offset - 0.5)} }}\n"
        f"\t\t\tadd = var:{STEP_VARIABLE}\n"
        f"\t\t\tsubtract = {format_value(offset - 1)}\n"
        "\t\t}\n"
        "\t}\n"
        "}\n"
        + _render_step_value(
            GROWTH_VALUE,
            [f"# Location scope (display only): yearly population growth from the province's Stored Food step, its {GROWTH_KEY}",
             f"# (growth_by_month); 0 without a step. It is part of modifier:{GROWTH_KEY}; the engine adds no storage term."],
            growth_by_step(config),
        )
        + render_staple_line_value(config)
    )


def _render_step_value(name: str, comment: list[str], values: list[float]) -> str:
    """Location scope: ``values[s]`` for the Stored Food step s the province carries, 0 without a step. One branch per
    step (``var:x = n`` compares scopes, so only < ranges), the values exactly as the steps carry them."""
    offset = VARIABLE_OFFSET
    lines = [
        "",
        *comment,
        f"{name} = {{",
        "\tvalue = 0",
        "\tprovince ?= {",
        "\t\tif = {",
        f"\t\t\tlimit = {{ has_variable = {STEP_VARIABLE} var:{STEP_VARIABLE} > {format_value(offset - 0.5)} }}",
    ]
    for step, value in enumerate(values):
        if step < STEPS:
            keyword = "if" if step == 0 else "else_if"
            lines.append(f"\t\t\t{keyword} = {{ limit = {{ var:{STEP_VARIABLE} < {format_value(offset + step + 0.5)} }} "
                         f"add = {format_value(value)} }}")
        else:
            lines.append(f"\t\t\telse = {{ add = {format_value(value)} }}")
    lines += ["\t\t}", "\t}", "}"]
    return "\n".join(lines) + "\n"


def staple_line_by_step(config: StoredFoodConfig) -> list[float]:
    """The crop line each step modifier carries (as written, five decimals; 0 at the pivot or without a curve): the line
    of the crop farm goods, which share ``staple_factor`` (the crop farms' AI weight reads it for every crop)."""
    from prosper_or_perish_constructor import provisioning

    if not config.staple_goods:
        return [0.0] * (STEPS + 1)
    farm_goods = tuple(dict.fromkeys(provisioning.CROP_FARM_GOODS.values()))
    own = sorted(good for good in farm_goods if config.factor(good) != config.staple_factor)
    if own:
        raise ValueError(f"the crop farm goods share one store curve factor (pp_stored_food_staple_line); own: {own}")
    key = f"local_{farm_goods[0]}_output_modifier"
    return [step_payload(config, step).get(key, 0.0) for step in range(STEPS + 1)]


def render_staple_line_value(config: StoredFoodConfig) -> str:
    """Location scope: the staple goods' crop line of the Stored Food step the province carries, 0 without a step.
    One branch per step, the values exactly as the steps carry them."""
    return _render_step_value(
        STAPLE_LINE_VALUE,
        ["# Location scope: the crop line of the Stored Food step the province carries ([stored_food.curve], the same value",
         "# as the step's local_<staple>_output_modifier); 0 without a step. The crop farms' ai_construct_weight takes it out",
         "# of the crop output modifier it reads as land quality (crop_farms.py): the store is not the land."],
        staple_line_by_step(config),
    )


def _step_split(key: str, indent: str, leaf, low: int = 0, high: int = STEPS) -> list[str]:
    """Picks step ``low`` .. ``high`` from ``key`` (a step + 100, whole numbers) by halving: about five comparisons
    instead of a chain of up to 25. ``leaf(step)`` gives the line for one step."""
    if low == high:
        return [f"{indent}{leaf(low)}"]
    middle = (low + high) // 2
    return [
        f"{indent}if = {{",
        f"{indent}\tlimit = {{ {key} < {format_value(VARIABLE_OFFSET + middle + 0.5)} }}",
        *_step_split(key, indent + "\t", leaf, low, middle),
        f"{indent}}}",
        f"{indent}else = {{",
        *_step_split(key, indent + "\t", leaf, middle + 1, high),
        f"{indent}}}",
    ]


def _remove_carried_step(indent: str) -> list[str]:
    """Removes the step modifier the province carries: the one ``STEP_VARIABLE`` names (a province carries exactly
    one, or none while the variable is below every step)."""
    return [
        f"{indent}if = {{",
        f"{indent}\tlimit = {{ var:{STEP_VARIABLE} > {format_value(VARIABLE_OFFSET - 0.5)} }}",
        *_step_split(f"var:{STEP_VARIABLE}", indent + "\t",
                     lambda s: f"remove_province_modifier = {step_name(s)}"),
        f"{indent}}}",
    ]


def render_scripted_effects(config: StoredFoodConfig) -> str:
    offset = VARIABLE_OFFSET
    high = format_value(offset + config.deadband_months)
    low = format_value(offset - config.deadband_months)
    zero = format_value(offset + EPSILON)
    step_high = format_value(offset + 0.5 + config.deadband_months)
    step_low = format_value(offset - 0.5 - config.deadband_months)
    lines = [
        HEADER,
        "# Province scope. Keeps the province on the Stored Food step of its store: the stored months rounded to the nearest",
        f"# whole month (half a month rounds up), re-picked only when the store moved more than half a month + {format_value(config.deadband_months)}",
        "# away from the carried step, so a store sitting on a boundary does not flip back and forth. The consumption (a loop",
        "# over the province's locations) is worked out once. A province nobody eats in carries no step.",
        f"# The month's consumption and food balance are kept in {CONSUMPTION_VARIABLE} and {BALANCE_VARIABLE} for every other reader; one walk",
        f"# over the locations sums both ({CONSUMPTION_LOCAL} = {offset} - their food_consumption, which is negative;",
        f"# {PRODUCTION_LOCAL} = {offset} + their food_production; neither reaches 0).",
        f"# {SIZE_VARIABLE} keeps the stored months themselves (re-set when they moved by more than {format_value(config.deadband_months)}) for",
        f"# the AI weights and displays that read pp_location_stored_months; {STEP_VARIABLE} keeps the carried step.",
        f"# Variables and locals carry + {offset} (a variable at 0 counts as unset); `var:x = n` compares scopes, so only < / >",
        f"# ranges are used. A province never refreshed starts at {UNSET_VALUE}, below every store, so its first refresh applies;",
        f"# {NO_STEP} marks a province without a step.",
        f"# A step change removes only the carried step's modifier; both steps are found by halving the {STEPS + 1} steps.",
        f"# The store is read up to {STEPS} months for the step (2026-12-16: steps 25 and 26 for the Grange controller) and",
        f"# up to {CURVE_MONTHS} months for {SIZE_VARIABLE} ({READING_LOCAL}), so every weight that reads it stays as it was.",
        f"{REFRESH_EFFECT} = {{",
        f"\tset_local_variable = {{ name = {CONSUMPTION_LOCAL} value = {offset} }}",
        f"\tset_local_variable = {{ name = {PRODUCTION_LOCAL} value = {offset} }}",
        *(f"\tset_local_variable = {{ name = {name} value = {offset} }}" for name, _ in config.walk_sums),
        "\tevery_location_in_province = {",
        f"\t\tchange_local_variable = {{ name = {CONSUMPTION_LOCAL} subtract = food_consumption }}",
        f"\t\tchange_local_variable = {{ name = {PRODUCTION_LOCAL} add = food_production }}",
        *(f"\t\tchange_local_variable = {{ name = {name} add = {expr} }}" for name, expr in config.walk_sums),
        "\t}",
        f"\tset_variable = {{ name = {CONSUMPTION_VARIABLE} value = {{ value = local_var:{CONSUMPTION_LOCAL} subtract = {offset} }} }}",
        f"\tset_variable = {{ name = {BALANCE_VARIABLE} value = {{ value = local_var:{PRODUCTION_LOCAL} "
        f"subtract = local_var:{CONSUMPTION_LOCAL} }} }}",
        f"\tset_local_variable = {{ name = {TARGET_LOCAL} value = {offset} }}",
        "\tif = {",
        f"\t\tlimit = {{ local_var:{CONSUMPTION_LOCAL} > {offset} }}",
        "\t\tset_local_variable = {",
        f"\t\t\tname = {TARGET_LOCAL}",
        "\t\t\tvalue = {",
        "\t\t\t\tvalue = province_food",
        f"\t\t\t\tdivide = {{ value = local_var:{CONSUMPTION_LOCAL} subtract = {offset} }}",
        "\t\t\t\tmin = 0",
        f"\t\t\t\tmax = {STEPS}",
        f"\t\t\t\tadd = {offset}",
        "\t\t\t}",
        "\t\t}",
        "\t}",
        "\t# the stored months (AI weights, displays), read up to the curve cap",
        f"\tset_local_variable = {{ name = {READING_LOCAL} value = {{ value = local_var:{TARGET_LOCAL} max = {offset + CURVE_MONTHS} }} }}",
        "\tif = {",
        f"\t\tlimit = {{ NOT = {{ has_variable = {SIZE_VARIABLE} }} }}",
        f"\t\tset_variable = {{ name = {SIZE_VARIABLE} value = {UNSET_VALUE} }}",
        "\t}",
        f"\tset_local_variable = {{ name = {CHANGE_LOCAL} value = {{ value = local_var:{READING_LOCAL} "
        f"subtract = var:{SIZE_VARIABLE} add = {offset} }} }}",
        "\tif = {",
        "\t\tlimit = {",
        "\t\t\tOR = {",
        f"\t\t\t\tlocal_var:{CHANGE_LOCAL} > {high}",
        f"\t\t\t\tlocal_var:{CHANGE_LOCAL} < {low}",
        f"\t\t\t\tAND = {{ local_var:{READING_LOCAL} < {zero} var:{SIZE_VARIABLE} > {zero} }}",
        "\t\t\t}",
        "\t\t}",
        f"\t\tset_variable = {{ name = {SIZE_VARIABLE} value = local_var:{READING_LOCAL} }}",
        "\t}",
        "\t# the Stored Food step",
        "\tif = {",
        f"\t\tlimit = {{ NOT = {{ has_variable = {STEP_VARIABLE} }} }}",
        f"\t\tset_variable = {{ name = {STEP_VARIABLE} value = {UNSET_VALUE} }}",
        "\t}",
        "\tif = {",
        f"\t\tlimit = {{ local_var:{CONSUMPTION_LOCAL} > {offset} }}",
        f"\t\tset_local_variable = {{ name = {STEP_CHANGE_LOCAL} value = {{ value = local_var:{TARGET_LOCAL} "
        f"subtract = var:{STEP_VARIABLE} add = {offset} }} }}",
        "\t\tif = {",
        f"\t\t\tlimit = {{ OR = {{ local_var:{STEP_CHANGE_LOCAL} > {step_high} local_var:{STEP_CHANGE_LOCAL} < {step_low} }} }}",
        f"\t\t\tset_local_variable = {{ name = {STEP_LOCAL} value = {{ value = local_var:{TARGET_LOCAL} add = 0.5 floor = yes "
        f"max = {offset + STEPS} }} }}",
    ]
    lines += _remove_carried_step("\t\t\t")
    lines += _step_split(f"local_var:{STEP_LOCAL}", "\t\t\t",
                         lambda s: f"add_province_modifier = {{ modifier = {step_name(s)} }}")
    lines += [
        f"\t\t\tset_variable = {{ name = {STEP_VARIABLE} value = local_var:{STEP_LOCAL} }}",
        "\t\t}",
        "\t}",
        "\t# nobody eats here: no step",
        "\telse_if = {",
        f"\t\tlimit = {{ var:{STEP_VARIABLE} > {format_value(NO_STEP + 0.5)} }}",
    ]
    lines += _remove_carried_step("\t\t")
    lines += [
        f"\t\tset_variable = {{ name = {STEP_VARIABLE} value = {NO_STEP} }}",
        "\t}",
    ]
    lines += [f"\t{effect} = yes" for effect in config.after_refresh]
    lines.append("}")
    lines += render_start_cut_effect(config)
    return "\n".join(lines) + "\n"


def render_start_cut_effect(config: StoredFoodConfig) -> list[str]:
    """Province scope, once at the start of a new game (START_ON_ACTION): a store above ``start_store_months`` of the
    province's consumption is cut to it, then the Stored Food step follows at once. Locals carry + 100."""
    offset = VARIABLE_OFFSET
    months = format_value(config.start_store_months)
    return [
        "",
        f"# Province scope, once 32 days into a new game ({START_ON_ACTION.as_posix()}): a store holding more than {months} months",
        "# of the province's own consumption is cut down to that many months (start_store_months in [stored_food]); a store",
        "# below it and a province nobody eats in stay as they are. The Stored Food step is re-picked at once.",
        f"# {START_EXCESS_LOCAL} = food above the target + {offset}.",
        f"{START_EFFECT} = {{",
        f"\tset_local_variable = {{ name = {START_CONSUMPTION_LOCAL} value = {{ value = {CONSUMPTION_VALUE} add = {offset} }} }}",
        "\tif = {",
        f"\t\tlimit = {{ local_var:{START_CONSUMPTION_LOCAL} > {offset} {BALANCE_NOW_VALUE} > 0 }}",
        "\t\tset_local_variable = {",
        f"\t\t\tname = {START_EXCESS_LOCAL}",
        "\t\t\tvalue = {",
        f"\t\t\t\tvalue = local_var:{START_CONSUMPTION_LOCAL}",
        f"\t\t\t\tsubtract = {offset}",
        f"\t\t\t\tmultiply = -{months}",
        "\t\t\t\tadd = province_food",
        f"\t\t\t\tadd = {offset}",
        "\t\t\t}",
        "\t\t}",
        "\t\tif = {",
        f"\t\t\tlimit = {{ local_var:{START_EXCESS_LOCAL} > {offset} }}",
        f"\t\t\tchange_province_food = {{ value = local_var:{START_EXCESS_LOCAL} subtract = {offset} multiply = -1 }}",
        f"\t\t\t{REFRESH_EFFECT} = yes",
        "\t\t}",
        "\t}",
        "}",
    ]


def render_start_on_action(config: StoredFoodConfig) -> str:
    lines = [
        HEADER.rstrip("\n"),
        "# Start store cut: once, 32 days into a new game, in provinces that gain food (after the first monthly pass and the Stored Food",
        "# refresh in pp_game_start.txt), every province store above start_store_months of its own consumption is cut to",
        f"# it ({START_EFFECT}, scripted_effects/pp_stored_food.txt). on_game_start fires only for a new game, never for a",
        "# loaded save, and nothing repeats it.",
    ]
    if config.start_store_months <= 0:
        lines.append("# start_store_months = 0: switched off.")
        return "\n".join(lines) + "\n"
    lines += [
        "on_game_start = {",
        "\ton_actions = {",
        f"\t\tdelay = {{ days = {START_DELAY_DAYS} }}",
        f"\t\t{START_ACTION}",
        "\t}",
        "}",
        "",
        f"{START_ACTION} = {{",
        "\teffect = {",
        "\t\tevery_country = {",
        "\t\t\tevery_province = {",
        f"\t\t\t\t{START_EFFECT} = yes",
        "\t\t\t}",
        "\t\t}",
        "\t}",
        "}",
    ]
    return "\n".join(lines) + "\n"


def render_localization(config: StoredFoodConfig) -> str:
    lines = ["l_english:", f"  {HEADER.strip()}"]
    for step in range(STEPS + 1):
        lines.append(f'  STATIC_MODIFIER_NAME_{step_name(step)}: "Stored Food: {step_label(step)}"')
        lines.append(f'  STATIC_MODIFIER_DESC_{step_name(step)}: "{DESCRIPTION}"')
    return "\n".join(lines) + "\n"


def render(config: StoredFoodConfig) -> dict[Path, str]:
    return {
        STATIC_MODIFIERS: render_static_modifiers(config),
        SCRIPT_VALUES: render_script_values(config),
        SCRIPTED_EFFECTS: render_scripted_effects(config),
        LOCALIZATION: render_localization(config),
        START_ON_ACTION: render_start_on_action(config),
    }


def configured_payload(project: Path) -> tuple[tuple[str, float], ...]:
    """The per-stored-year payload ``project`` configures (empty without ``[stored_food]``); the location view uses it."""
    try:
        return load_config(project).per_year
    except (OSError, ValueError, KeyError):
        return ()


def _read(path: Path) -> str | None:
    if not path.is_file():
        return None
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return handle.read()


def step_icon(step: int) -> Path:
    return STEP_ICONS / f"{step_name(step)}.dds"


def apply(project: Path, mod_root: Path, *, write: bool = True, vanilla_game: Path | None = None) -> StoredFoodResult:
    """Write (or with ``write=False`` only compare) the generated stored-food files, UTF-8 with BOM.
    With ``vanilla_game`` (the folder holding main_menu/) each step modifier also gets the
    food stockpile icon as its own icon file."""
    config = load_config(project)
    changed: list[Path] = []
    for relative, text in render(config).items():
        path = mod_root / relative
        if _read(path) == text:
            continue
        changed.append(relative)
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("w", encoding="utf-8-sig", newline="") as handle:
                handle.write(text)
    if vanilla_game is not None:
        icon = (vanilla_game / STEP_ICON_SOURCE).read_bytes()
        for step in range(STEPS + 1):
            path = mod_root / step_icon(step)
            if path.is_file() and path.read_bytes() == icon:
                continue
            changed.append(step_icon(step))
            if write:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(icon)
    return StoredFoodResult(files_changed=len(changed), changed=tuple(changed))
