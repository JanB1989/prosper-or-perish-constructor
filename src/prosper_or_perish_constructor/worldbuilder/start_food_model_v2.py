"""Start food model v2: the province food budget as the engine computes it at game start.

Fitted 2026-09-25 on the day-0 save of a fresh campaign (nb.eu5, 1337.4.1, 4,018 province-owner pools; production =
``base_food_consumption + cached_structural_food_change``):

* **Subsistence** is the define ``NLocation.SUBSISTENCE_AGRICULTURE`` per 1,000 jobless **peasants and slaves**,
  scaled by the location's static ``local_monthly_food_modifier`` stack (rank, climate/vegetation/topography classes,
  setup modifiers: all read from the game files; the World Builder class rows cancel the vanilla ones, so the stack is
  near zero). The fitted factors per rank and climate (``yield_rank`` / ``yield_climate``) are 1 since 2026-12-04:
  they had absorbed the consumption modifiers the budget now counts (start_food_terms.py). Jobless laborers
  produce nothing (their fitted coefficient is -0.03), so the engine's ~40 M setup laborers eat without farming.
* **Overpopulation** (the mod's ``overpopulation`` static modifier, scaled by pop / capacity - 1) adds
  ``local_peasants_food_consumption = +0.5`` per unit: a location at twice its capacity eats 50 % more peasant food.
  ``base_food_consumption`` leaves it out, the structural change carries it (fitted -0.47..-0.51 per peasant-unit).
  This, not the land, is why deserts and very-low-fertility land looked barren in the pre-plague analysis.
* **Building food** per staffed level: ``local_monthly_food`` (scaled by the stack) plus the Province Food good
  (``local_food``) of the method that runs. Farms, fishing and forest villages and orchards run Provisioning once
  stores are low; the Cookshop (and its upgrade, the Public Kitchen) serves every dish to the province
  (``cookshop_serve_share`` = 1: it has no victuals recipes since 2026-09-25); Taverns add +60 food per staffed level
  (buying 2 victuals), Victualling Yards take -60 (packing 1.5 victuals).

At day 0 the engine has not switched any farm to Provisioning nor any cookshop to Serve yet (the setup reads full
stores), so ``day0`` in the budget leaves the Province Food out.

``[worldbuilder.start.food_model]`` in constructor.toml holds the numbers; ``ppc worldbuilder food-check`` refits the
yields from a save.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

import numpy as np

RANKS = ("rural_settlement", "town", "city", "megalopolis")
RANK_ORDER = {"megalopolis": 0, "city": 1, "town": 2, "rural_settlement": 3}

# food per 1,000 jobless peasants/slaves = define x (1 + static stack) x rank factor x climate factor; no factor since
# 2026-12-04 (the save shows the flat define once the consumption modifiers are counted, start_food_terms.py)
DEFAULT_YIELD_RANK: dict[str, float] = {}
DEFAULT_YIELD_CLIMATE: dict[str, float] = {}
DEFAULT_CAPACITY = {
    # province food capacity (max_food_value) per pool, fitted on nb.eu5: R2 0.968; moved with the 2026-10-06 capacity
    # change (development 30 -> 2, population 2.5 -> 10 per 1,000, location base 50 -> 10), see constructor.toml
    "per_development": 2.13,
    "per_population_k": 11.64,
    "per_location": 57.3,
    "rank": {"town": 521.3, "city": 815.2, "megalopolis": 1240.8},
}


@dataclass(frozen=True)
class FoodModelConfig:
    """``[worldbuilder.start.food_model]``."""

    subsistence_pop_types: tuple[str, ...] = ("peasants", "slaves")
    yield_rank: Mapping[str, float] = field(default_factory=lambda: dict(DEFAULT_YIELD_RANK))
    yield_climate: Mapping[str, float] = field(default_factory=lambda: dict(DEFAULT_YIELD_CLIMATE))
    overpopulation_consumption: float = 0.25         # local_peasants_food_consumption per unit of pop / capacity - 1
    overpopulation_pop_types: tuple[str, ...] = ("peasants",)
    capacity: Mapping[str, Any] = field(default_factory=lambda: {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CAPACITY.items()})
    start_food_share: float = 1.0                    # engine fills every province store at setup
    # the start store cut ([stored_food] start_store_months, stored_food.py): a day into a new game every store above
    # this many months of its consumption is cut to it; 0 = no cut. Set by the stage from that section, not from here.
    start_store_months: float = 0.0

    def start_store(self, capacity: float, consumption: float, balance: float = 0.0) -> float:
        """The province store a new game starts with: the engine's fill, then the start store cut, which only
        touches provinces that gain food each month (``balance`` > 0)."""
        store = self.start_food_share * capacity
        if self.start_store_months > 0 and consumption > 0 and balance > 0:
            store = min(store, self.start_store_months * consumption)
        return store
    # Taverns run as far as the game staffs them (third round, 2026-12-04, start_food_europe_gap.md section 4.1):
    # staffed levels / standing levels; 1.0 = every standing level (test fixtures)
    tavern_staffed_share_settled: float = 1.0
    tavern_staffed_share_day0: float = 1.0
    # the settled store: the start store (after the start store cut) refilled month by month at the pool's settled
    # balance for this many months (the validator's own store rule, food_sim: no decay); 0 = the full store
    settled_refill_months: float = 0.0
    tribal_share_food: float = 2.0                   # tribesmen pop_percentage_impact local_monthly_food: food of a fully
                                                     # tribal location, scaled by the tribal share (pp_pop_adjustments.txt)
    # placement v2
    tavern_victuals_per_level: float = 0.8           # victuals a staffed Tavern buys per month (24 food)
    yard_victuals_per_level: float = 0.6             # victuals a staffed Grange packs per month (24 food, loose)
    harbor_yard_victuals_per_level: float = 0.45     # victuals a staffed harbour packer makes at the start (Purveyor's Store)
    grange_at_start: bool = True                     # place Granges at game start (off: the AI builds them later)
    # food deficits at game start (2026-10-03, Jan: farms almost always where they make sense, Taverns only rarely):
    # crop farm levels in short pools, one at a time, wherever a level adds at least this much food per month after
    # the subsistence its peasants gave up
    deficit_farm_min_net_food: float = 0.25
    # start Granaries (2026-10-06, Jan): a pool in deficit at game start gets Granary levels until its start store
    # lasts this many months at its start deficit (0 = none); free capacity is about a year of consumption
    granary_store_months: float = 60.0
    # 2026-12-02 (Jan): then every pool, in deficit or not, gets Granary levels until its food capacity holds this many
    # months of its consumption (0 = none; new rule, before only the deficit pools got Granaries)
    granary_capacity_months: float = 24.0
    # 2026-12-02 (Jan: sparsely settled regions start without Granaries): the capacity rule serves only pools whose
    # province capital holds at least this many thousand people (0 = every capital)
    granary_capacity_min_people: float = 30.0
    cookshop_serve_share: float = 1.0                # share of cookshop levels whose dish slot runs Serve (all: no Preserve)
    cookshop_drink_food: float = 12.0                # Province Food of the drink slot per level (estimate: ~0.4 of the
                                                     # 0.67 victuals drinks + packing made per level on nb.eu5, x30)
    victuals_target: float = 1.1                     # victuals supply >= demand x this per market
    yard_surplus_share: float = 0.25                 # a pool packs victuals only above this surplus (share of its demand)
    yard_min_capacity_months: float = 20.0           # ... and only if its store can reach the Grange's band (20 months)
    harbor_yard_min_capacity_months: float = 12.0    # the harbour Yard's band (it breaks even at about 12 months stored)
    yard_min_level_share: float = 0.3                # a pool gets a Yard level once its spare food fills this share of one
                                                     # (the engine staffs levels partly, so a level need not be full)
    serve_raw_goods_share: float = 0.2               # share of a market's raw food output new Serve Cookshops may use
    raw_goods_per_rgo_k: float = 1.5                 # raw food goods per 1,000 RGO workers (nb.eu5: 1.50 median)
    serve_fallback_raw_goods_share: float = 0.5      # raw goods share allowed when the market cannot afford imports
    import_priority_coverage: float = 0.85           # pools fed below this share come first for the market's victuals

    @classmethod
    def from_raw(cls, raw: Mapping[str, Any] | None) -> "FoodModelConfig":
        raw = dict(raw or {})
        kwargs: dict[str, Any] = {}
        if "grange_at_start" in raw:
            kwargs["grange_at_start"] = bool(raw["grange_at_start"])
        for name in ("subsistence_pop_types", "overpopulation_pop_types"):
            if name in raw:
                kwargs[name] = tuple(str(v) for v in raw[name])
        for name in ("yield_rank", "yield_climate"):
            if isinstance(raw.get(name), Mapping):
                kwargs[name] = {str(k): float(v) for k, v in raw[name].items()}
        if isinstance(raw.get("capacity"), Mapping):
            cap = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_CAPACITY.items()}
            for k, v in raw["capacity"].items():
                cap[str(k)] = {str(a): float(b) for a, b in v.items()} if isinstance(v, Mapping) else float(v)
            kwargs["capacity"] = cap
        for name in ("overpopulation_consumption", "start_food_share", "tribal_share_food", "tavern_victuals_per_level", "yard_victuals_per_level",
                     "harbor_yard_victuals_per_level", "cookshop_serve_share", "cookshop_drink_food",
                     "victuals_target", "yard_surplus_share", "yard_min_capacity_months", "harbor_yard_min_capacity_months",
                     "yard_min_level_share", "serve_raw_goods_share", "deficit_farm_min_net_food", "granary_store_months", "granary_capacity_months", "granary_capacity_min_people",
                     "raw_goods_per_rgo_k", "serve_fallback_raw_goods_share", "import_priority_coverage",
                     "tavern_staffed_share_settled", "tavern_staffed_share_day0", "settled_refill_months"):
            if name in raw:
                kwargs[name] = float(raw[name])
        return cls(**kwargs)


# --------------------------------------------------------------------------------------------- terms
def static_food_modifier(rules, rank: str, classes: Mapping[str, Any], static_keys: Iterable[str] = ()) -> float:
    """The location's static ``local_monthly_food_modifier`` stack: rank and location classes (``Rules.food_modifier``)
    plus the static modifiers the setup places on it (fertility, soil, coast, lake, river level)."""
    total = float(rules.food_modifier(rank, classes)) if hasattr(rules, "food_modifier") else 0.0
    return total + statics_food_modifier(getattr(rules, "statics", {}) or {}, static_keys)


def statics_food_modifier(statics: Mapping[str, Any], keys: Iterable[str]) -> float:
    """Sum of ``local_monthly_food_modifier`` over the named static modifiers."""
    total = 0.0
    for key in keys:
        for entry in getattr(statics.get(key), "entries", []) or []:
            if entry.key == "local_monthly_food_modifier" and isinstance(entry.value, (int, float)):
                total += float(entry.value)
    return total


def location_yield(define: float, stack: float, rank: str | None, climate: str | None, cfg: FoodModelConfig) -> float:
    """Food per 1,000 jobless peasants/slaves per month."""
    return (
        float(define)
        * max(0.0, 1.0 + float(stack))
        * float(cfg.yield_rank.get(str(rank or "rural_settlement"), 1.0))
        * float(cfg.yield_climate.get(str(climate or ""), 1.0))
    )


def overpopulation_food(peasants_k: float, pop_k: float, capacity_k: float, cfg: FoodModelConfig) -> float:
    """Extra food the location's peasants eat under the ``overpopulation`` modifier (per month)."""
    if capacity_k <= 0 or pop_k <= capacity_k:
        return 0.0
    return float(cfg.overpopulation_consumption) * max(0.0, peasants_k) * (pop_k / capacity_k - 1.0)


def food_capacity(rows: Iterable[tuple[float, float, str]], cfg: FoodModelConfig) -> float:
    """Province food capacity (the engine's ``max_food_value``) of a pool from its locations' (development, pop k,
    rank)."""
    c = cfg.capacity
    rank_bonus = c.get("rank", {}) or {}
    total = 0.0
    for dev, pop_k, rank in rows:
        total += (
            float(c.get("per_development", 0.0)) * float(dev or 0.0)
            + float(c.get("per_population_k", 0.0)) * float(pop_k or 0.0)
            + float(c.get("per_location", 0.0))
            + float(rank_bonus.get(str(rank), 0.0))
        )
    return total


def structural_ratio(supply: float, demand: float) -> float:
    """R = what the pool feeds itself with (subsistence + building food, no trade) / what it eats."""
    return supply / demand if demand > 1e-9 else math.inf


# --------------------------------------------------------------------------------------------- fit
def r2(actual, predicted) -> float | None:
    a = np.asarray(actual, dtype=float)
    p = np.asarray(predicted, dtype=float)
    ss = float(((a - a.mean()) ** 2).sum())
    return round(1.0 - float(((a - p) ** 2).sum()) / ss, 4) if ss else None


def fit_yields(
    pool_index: np.ndarray,
    jobless: np.ndarray,
    stack: np.ndarray,
    ranks: list[str],
    climates: list[str],
    overpop: np.ndarray,
    fixed: np.ndarray,
    production: np.ndarray,
    *,
    define: float,
    overpopulation_consumption: float = 0.25,
    min_weight_k: float = 500.0,
    iterations: int = 40,
) -> dict[str, Any]:
    """Fit the rank and climate yield factors so that per pool

        production = sum_loc define x (1 + stack) x f_rank x f_climate x jobless  +  fixed  -  overpop

    (``overpop`` already multiplied by the overpopulation consumption). Arrays are per location except ``production``
    (per pool; ``pool_index`` maps a location to its pool). Classes with fewer than ``min_weight_k`` thousand jobless
    workers keep factor 1. Alternating least squares; the climate factors are normalised to a jobless-weighted mean
    of 1."""
    n = len(production)
    base = define * np.clip(1.0 + stack, 0.0, None) * jobless
    R = sorted(set(ranks))
    C = sorted(set(climates))
    ri = np.array([R.index(r) for r in ranks])
    ci = np.array([C.index(c) for c in climates])
    wc = np.array([jobless[ci == j].sum() for j in range(len(C))])
    wr = np.array([jobless[ri == j].sum() for j in range(len(R))])
    fr = np.ones(len(R))
    fc = np.ones(len(C))
    target = production - fixed + overpop

    def solve(groups, idx, other, weights):
        free = [j for j in range(len(groups)) if weights[j] >= min_weight_k]
        cols = [np.bincount(pool_index, base * other * (idx == j), n) for j in free]
        fixed_part = np.zeros(n)
        for j in range(len(groups)):
            if j not in free:
                fixed_part += np.bincount(pool_index, base * other * (idx == j), n)
        out = np.ones(len(groups))
        if cols:
            sol, *_ = np.linalg.lstsq(np.column_stack(cols), target - fixed_part, rcond=None)
            out[free] = sol
        return out

    for _ in range(iterations):
        fr = solve(R, ri, fc[ci], wr)
        fc = solve(C, ci, fr[ri], wc)
        free = wc >= min_weight_k
        if free.any():
            s = float((fc[free] * wc[free]).sum() / wc[free].sum())
            fc[free] /= s
            fr *= s
    pred = np.bincount(pool_index, base * fr[ri] * fc[ci], n) + fixed - overpop
    plain = np.bincount(pool_index, base, n) + fixed - overpop
    return {
        "yield_rank": {r: round(float(v), 3) for r, v in zip(R, fr)},
        "yield_climate": {c: round(float(v), 3) for c, v in zip(C, fc) if wc[C.index(c)] >= min_weight_k},
        "yield_per_1000_jobless_by_rank": {r: round(define * float(v), 3) for r, v in zip(R, fr)},
        "jobless_k_by_climate": {c: round(float(w)) for c, w in zip(C, wc)},
        "r2_production": r2(production, pred),
        "aggregate_model": round(float(pred.sum())),
        "aggregate_engine": round(float(production.sum())),
        "aggregate_error": round(float(pred.sum() / production.sum() - 1.0), 4) if production.sum() else None,
        "plain_define": {"r2_production": r2(production, plain), "aggregate_model": round(float(plain.sum()))},
        "overpopulation_consumption": overpopulation_consumption,
    }
