"""The store lever's numbers, read from the mod's sources (2026-10-02; store curve 2026-10-03).

The province store moves three goods outputs through its Stored Food step modifier (``stored_food.py``): Province Food
(worth more while the store is low, less while it is full) and the staple foods (less for the market while the store
is low, more while it is full; this module models the crop farms, whose goods share ``staple_factor``) follow the store
curve ``[stored_food.curve]``. Every maker of Province Food stops where its own recipe stops paying, so the store
rests there; the Grange (on employment since 2026-12-17) works where its pay leaves it a profit:

* the Tavern (since 2026-12-15 the throughput Tavern): Serve Victuals makes 32 Tavern Fare (food, 40 per victual)
  from 0.8 victuals, and its Takings (``pp_tavern_takings``: 2.55 Tavern Takings at the 1 gold floor) follow the store
  curve; it fills the store up to the months where 2.55 x (1 + Takings output) = victuals + labour + offset, the old
  Tavern's money exactly (25.5 Province Food x 0.10);
* the Cookshop is off the lever since 2026-10-03: its meals sell for offset and it feeds by flat food;
* the farms' Provisioning: always on, the modifier scales what it yields;
* the Grange (Haulage + ``pp_grange_surplus_sales``): every staffed level takes 24 food and packs 0.6 victuals.
  Since 2026-12-17 its staffing follows its profit again: Surplus Sales carry a pay the Stored Food refresh sizes
  (script_values/pp_grange_pay.txt), 0.3 gold per stored month above the line (26 months) and nothing below the
  floor (18), so it packs down to ``grange_dig``: the line less 2 months per gold of victuals above 2.27; a working
  Tavern stops three months below the line, so the two never pass the same food round in a circle;
* a starving province (``province_starving``) makes no victuals and pays double for Province Food.

``load_design`` reads all of it from constructor.toml, the accepted Tavern and Grange blueprints and the mod's
``province_starving`` modifier, so the simulator (tools/province_store_sim.py), the start-food validator
(worldbuilder/food_sim.py) and the tests follow the mod. Prices are the floors: Province Food 0.10, dummy goods and
labour 1 gold.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOOD_PRICE = 0.10          # Province Food at its floor (20 % of 0.5)
CAP_MONTHS = 24.0          # NEconomy.GROWTH_FROM_FOOD_MULTIPLIER_MAX years

FOOD_KEY = "local_local_food_output_modifier"
SALES_KEY = "local_province_food_sales_output_modifier"
VICTUALS_KEY = "local_victuals_output_modifier"

TAVERN_BLUEPRINT = Path("blueprints/accepted/buildings/tavern.yml")
GRANGE_BLUEPRINT = Path("blueprints/accepted/buildings/grange.yml")
TAKINGS_PRICE = 1.0  # Tavern Takings at its price floor (default 5), like offset
TAKINGS_KEY = "local_pp_tavern_sales_output_modifier"
GRANGE_VALUES = Path("mod/pp/in_game/common/script_values/pp_grange_pay.txt")
STARVING_FILE = Path("main_menu/common/static_modifiers/pp_location_modifier_adjustments.txt")


@dataclass(frozen=True)
class Design:
    pivot: float             # stored months where neither Low Stores nor Full Stores is applied
    food_curve: tuple[tuple[float, float], ...]   # [stored_food.curve]: (months, Province Food share of an empty store's)
    staple_factor: float     # the staple goods' crop line = this x the Province Food line
    sales_low: float         # Surplus Sales output per year below the pivot (-)
    sales_full: float
    tavern_victuals: float
    tavern_food: float       # Tavern Fare per staffed level at full throughput: food, fixed per victual
    tavern_takings: float    # Tavern Takings per staffed level at the pivot (the house's money, on the store curve)
    tavern_fixed: float      # labour + offset per level
    tavern_sales_cut: float  # Surplus Sales output per staffed Tavern level in the location (-)
    grange_victuals: float
    grange_food: float       # food a staffed level takes
    grange_sales: float
    grange_fixed: float      # labour + offset per level (Haulage + Surplus Sales)
    grange_gate_cost: float  # the Surplus Sales method's own offset: the AI gate margin is sales x modifier / this
    starving_victuals: float # victuals output modifier of a starving province (-)
    starving_food: float     # Province Food output modifier of a starving province (+)
    starving_takings: float = 0.0  # Tavern Takings output modifier of a starving province (+)
    # the Grange's pay (2026-12-17, pp_grange_pay.txt): gold per stored month above the line, none below the floor
    grange_line: float = 26.0
    grange_floor: float = 18.0
    grange_pay_per_month: float = 0.3
    grange_pay_high: float = 3.0

    # ---- modifiers at a store
    def sizes(self, months: float) -> tuple[float, float]:
        """(Low Stores size, Full Stores size) at ``months`` stored (capped at 24)."""
        months = min(CAP_MONTHS, max(0.0, months))
        return max(0.0, self.pivot - months) / 12.0, max(0.0, months - self.pivot) / 12.0

    def food_line(self, months: float) -> float:
        """The store curve's Province Food output line at ``months`` stored (0 at the pivot, flat beyond 24)."""
        return _share(self.food_curve, months) / _share(self.food_curve, self.pivot) - 1.0

    def staple_line(self, months: float) -> float:
        """The staple goods' crop output line at ``months`` stored (0 at the pivot)."""
        return self.staple_factor * self.food_line(months)

    def food_modifier(self, months: float, starving: bool = False, efficiency: float = 0.0) -> float:
        """Province Food output multiplier (1 at the pivot)."""
        return max(0.0, 1.0 + efficiency + self.food_line(months) + (self.starving_food if starving else 0.0))

    def staple_modifier(self, months: float, land: float = 0.0, efficiency: float = 0.0) -> float:
        return max(0.0, 1.0 + land + efficiency + self.staple_line(months))

    def sales_modifier(self, months: float, staffed_taverns: float = 0.0, efficiency: float = 0.0) -> float:
        low, full = self.sizes(months)
        return max(0.0, 1.0 + efficiency + self.sales_low * low + self.sales_full * full
                   + self.tavern_sales_cut * staffed_taverns)

    # ---- profit per level at floor prices
    def tavern_profit(self, months: float, victuals: float, starving: bool = False, efficiency: float = 0.0) -> float:
        takings = max(0.0, 1.0 + efficiency + self.food_line(months) + (self.starving_takings if starving else 0.0))
        return self.tavern_takings * TAKINGS_PRICE * takings - self.tavern_victuals * victuals - self.tavern_fixed

    def grange_pay(self, months: float) -> float:
        """Surplus Sales per level at ``months`` stored on a store that stands still: the sales plus the pay, none
        below the floor (script value pp_grange_pay_size)."""
        if months < self.grange_floor:
            return 0.0
        pay = min(self.grange_pay_high, self.grange_pay_per_month * (months - self.grange_line))
        return max(0.0, self.grange_sales + pay)

    def grange_profit(self, months: float, victuals: float, starving: bool = False, staffed_taverns: float = 0.0,
                      efficiency: float = 0.0) -> float:
        packed = max(0.0, 1.0 + efficiency + (self.starving_victuals if starving else 0.0))
        return self.grange_victuals * victuals * packed + self.grange_pay(months) * (1.0 + efficiency) - self.grange_fixed

    def grange_target(self, victuals: float) -> float:
        """The store the Grange packs down to at ``victuals`` (the averaged price) with labour at its floor: where
        its profit crosses zero, never below the floor (before the capacity guard, which the model does not know)."""
        base = self.grange_victuals * victuals + self.grange_sales - self.grange_fixed
        return max(self.grange_floor, self.grange_line - base / self.grange_pay_per_month)

    def grange_gate_margin(self, months: float, efficiency: float = 0.0) -> float:
        """Revenue / cost of the Surplus Sales method, the margin the AI checks before it builds a new Grange."""
        return self.grange_pay(months) * (1.0 + efficiency) / self.grange_gate_cost

    # ---- where the buildings stop (stored months)
    def tavern_fill(self, victuals: float, efficiency: float = 0.0) -> float:
        """The store a Tavern fills up to: it pays below this many months (0 = never, 24 = at every store)."""
        return _threshold(lambda m: self.tavern_profit(m, victuals, efficiency=efficiency), rising=False)

    def grange_dig(self, victuals: float, efficiency: float = 0.0) -> float:
        """The store a Grange packs down to: where its profit crosses zero (``grange_target``)."""
        return self.grange_target(victuals)


def _share(knots: tuple[tuple[float, float], ...], months: float) -> float:
    """Linear interpolation over the curve's knots, flat beyond its ends (the store stops at 24 months)."""
    months = min(CAP_MONTHS, max(0.0, months))
    if months <= knots[0][0]:
        return knots[0][1]
    for (m0, s0), (m1, s1) in zip(knots, knots[1:]):
        if months <= m1:
            return s0 + (s1 - s0) * (months - m0) / (m1 - m0)
    return knots[-1][1]


def _threshold(profit, *, rising: bool) -> float:
    """The stored months where ``profit`` crosses zero (it is monotone in the store); the range end when it never does."""
    lo, hi = 0.0, CAP_MONTHS
    at_lo, at_hi = profit(lo) > 0, profit(hi) > 0
    if at_lo == at_hi:
        if rising:
            return 0.0 if at_lo else CAP_MONTHS
        return CAP_MONTHS if at_lo else 0.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if (profit(mid) > 0) == at_lo:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _method(body: str, name: str) -> dict[str, float]:
    match = re.search(rf"\b{re.escape(name)}\s*=\s*\{{(.*?)\}}", body, re.S)
    if not match:
        raise ValueError(f"production method {name} not found")
    return {key: float(value) for key, value in re.findall(r"(\w+)\s*=\s*(-?[\d.]+)", match.group(1))}


def _modifier(body: str, key: str) -> float:
    match = re.search(rf"^\s*{re.escape(key)}\s*=\s*(-?[\d.]+)", body, re.M)
    return float(match.group(1)) if match else 0.0


def _starving(root: Path, key: str) -> float:
    mod = root / "mod" / "pp"
    text = (mod / STARVING_FILE).read_text(encoding="utf-8-sig")
    block = text[text.index("province_starving"):]
    return _modifier(block[: block.index("\n}")], key)


def _constants(path: Path) -> dict[str, float]:
    """The plain-number script values of a script value file (``name = 24``)."""
    text = path.read_text(encoding="utf-8-sig")
    return {key: float(value) for key, value in re.findall(r"^(\w+)\s*=\s*(-?[\d.]+)\s*(?:#.*)?$", text, re.M)}


def load_design(root: Path = ROOT) -> Design:
    from prosper_or_perish_constructor import stored_food

    raw = tomllib.loads((root / "constructor.toml").read_text(encoding="utf-8-sig"))["stored_food"]
    low, full = raw["low"], raw["full"]
    if FOOD_KEY in low or FOOD_KEY in full:
        raise ValueError("[stored_food.low] / [stored_food.full]: Province Food output follows [stored_food.curve] only")
    config = stored_food.load_config(root / "constructor.toml")
    if not config.food_curve:
        raise ValueError("[stored_food.curve] is required: the Province Food output by stored month")
    tavern = (root / TAVERN_BLUEPRINT).read_text(encoding="utf-8-sig")
    grange = (root / GRANGE_BLUEPRINT).read_text(encoding="utf-8-sig")
    serve = _method(tavern, "pp_tavern_serve_victuals")
    takings = _method(tavern, "pp_tavern_takings")
    porters = _method(grange, "pp_grange_porters")
    sales = _method(grange, "pp_grange_surplus_sales")
    grange_values = _constants(root / GRANGE_VALUES)
    return Design(
        pivot=float(raw.get("pivot_months", 12)),
        food_curve=config.food_curve, staple_factor=config.staple_factor,
        sales_low=float(low.get(SALES_KEY, 0.0)), sales_full=float(full.get(SALES_KEY, 0.0)),
        tavern_victuals=serve["victuals"], tavern_food=serve["output"], tavern_takings=takings["output"],
        tavern_fixed=sum(m.get(k, 0.0) for m in (serve, takings) for k in ("manual_labor", "offset")),
        tavern_sales_cut=_modifier(tavern, SALES_KEY),
        grange_victuals=porters["output"], grange_food=grange_values["pp_grange_take_per_level"],
        grange_sales=sales["output"],
        grange_fixed=porters.get("manual_labor", 0.0) + porters.get("offset", 0.0) + sales.get("offset", 0.0),
        grange_gate_cost=sales.get("offset", 0.0),
        starving_victuals=_starving(root, VICTUALS_KEY),
        starving_food=_starving(root, FOOD_KEY),
        starving_takings=_starving(root, TAKINGS_KEY),
        grange_line=grange_values["pp_grange_line_high"], grange_floor=grange_values["pp_grange_floor_high"],
        grange_pay_per_month=grange_values["pp_grange_pay_per_month"],
        grange_pay_high=grange_values["pp_grange_pay_high"],
    )
