"""The start food model against the game's own first save (2026-12-04, Jan: the model must reproduce the game).

``config/start_food_reference.csv`` holds the game's food budget of a save rebuilt term by term from its pops,
buildings, running methods and modifiers, per region (``start_food_terms.REGIONS``) and world-wide, in food a month
and thousands of people. ``tools/start_food_reference.py`` writes it from a save; the reference in the repo came from
run bb34ce62 (zero-RGO build, 1342.4.1, five years in; reconciliation
``pp_workspace/demand_study/start_food_reconciliation.md``). ``compare`` puts the last build's budgets next to it
(``artifacts/data/worldbuilder/food_simulation/start_food_vs_game.csv``, the report's ``versus_game``).

What the comparison covers: the consumption modifiers per person (free land, RGO statics, literacy, serfdom), the
subsistence per jobless worker, and the food balance as a share of the pops' base consumption at prosperity 0 and
without the harvest roll (the game's 1342 prosperity and harvest rows are listed apart). The class mix depends on
the RGO mode: on the zero-RGO build the RGO's laborers went back to the peasants, on branch 0.11 (normal RGOs) the
laborers keep the RGO's room, so there the class rows and the balance are indicative only.

The game ate less than its files add up to: the rebuild leaves a residual (``closure_residual``: the save's structural
change - (rebuilt production - rebuilt consumption), + = the game eats less; 7 to 8 % of base consumption world-wide in
1342) that no term explains. The
model leaves it out on purpose; ``UNEXPLAINED`` names it in the report.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from .start_food_terms import POP_TYPES, REGIONS, engine_capacity, pop_food_lines, region6

REFERENCE = Path("config/start_food_reference.csv")
OUTPUT = Path("artifacts/data/worldbuilder/food_simulation/start_food_vs_game.csv")
UNEXPLAINED = ("The game eats about 7.8 % of its base consumption less than the mod's files add up to (run bb34ce62, "
               "1342; 12.7 % in 1347): a residual on the consumption side of about -0.11 food per 1,000 peasants that no "
               "term explains. The model leaves it out; one location's food consumption tooltip in game settles it "
               "(docs/game_start_food.md).")
# reference columns: people (thousands), consumption terms and production terms (food a month)
PEOPLE = ("pop_k", "peasants_k", "laborers_k", "burghers_k", "slaves_k", "idle_k")
CONSUMPTION = ("base", "country_modifier", "overpopulation", "free_land", "rgo_statics", "literacy", "serfdom",
               "kitchens", "prosperity", "harvest", "other_modifiers")
PRODUCTION = ("subsistence", "flat_food", "provision_food", "tavern_food", "tribal_food", "forage")
COLUMNS = ("region", *PEOPLE, *CONSUMPTION, "eats", *PRODUCTION, "makes", "structural", "closure_residual",
           "base_food_consumption")


# --------------------------------------------------------------------------------------------- the game side
def rebuild(save: str | Path, *, rules, rates: dict[str, float], terms, capacity_people: dict[str, float],
            peasant_food_base: float, peasant_food_advances: dict[str, float], tribal_share_food: float) -> list[dict[str, Any]]:
    """The game's food budget of ``save`` per region and world-wide (``COLUMNS``), rebuilt from the save's tables
    (eu5gameparser's quick reader) and the mod's files (``rules``, ``terms``); ``capacity_people``: location -> arable
    land in people (the build's start_placement.csv), for the free-land and overpopulation scales."""
    import polars as pl
    from eu5gameparser.savegame import quick

    from .start_simulation import method_output

    x = quick.load(str(save))
    loc = x._read("locations").filter(pl.col("owner_country_id").is_not_null() & (pl.col("total_population") > 0))
    pools = x._read("provinces_raw").select(pl.col("province_id").alias("pool"), pl.col("province_definition").alias("province_slug"), "owner_country_id")
    food = x._read("province_food").select(pl.col("province_id").alias("pool"), "base_food_consumption", "cached_structural_food_change")
    loc = loc.join(pools, on=["province_slug", "owner_country_id"], how="left")
    prosperity = dict(x._read("location_state").select("location_id", "prosperity").iter_rows())
    pops = x._read("pops").filter(pl.col("pop_type") == "peasants")
    literacy = {r[0]: r[1] for r in pops.group_by("location_id").agg(
        ((pl.col("literacy") * pl.col("size")).sum() / pl.col("size").sum()).alias("lit")).iter_rows()}
    timed = x._read("timed_modifiers")
    statics = getattr(rules, "statics", {}) or {}
    lines_of: dict[str, dict[str, float]] = {}

    def lines(name: str, scope: str = "local") -> dict[str, float]:
        key = f"{scope}:{name}"
        if key not in lines_of:
            lines_of[key] = pop_food_lines(statics.get(name), scope) if name in statics else {}
        return lines_of[key]

    by_location: dict[int, list[tuple[str, float]]] = defaultdict(list)
    subsistence_land: dict[int, float] = {}
    for scope, ident, name, size in timed.select("scope", "id", "modifier", "size").iter_rows():
        if scope == "location":
            if name == "pp_subsistence_land":
                subsistence_land[ident] = float(size or 0.0)
            by_location[ident].append((name, float(size or 0.0)))
    store_steps: dict[int, float] = defaultdict(float)
    for ident, name, size in timed.filter(pl.col("scope") == "province").select("id", "modifier", "size").iter_rows():
        body = statics.get(name)
        if body is not None:
            from .start_food_terms import _numbers

            store_steps[ident] += _numbers(body).get("local_local_food_output_modifier", 0.0) * float(size or 1.0)
    country_mod: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for cid, adv in x._read("country_advances").iter_rows():
        country_mod[cid]["peasants"] += peasant_food_advances.get(adv, 0.0)
    for ident, name, size in timed.filter(pl.col("scope") == "country").select("id", "modifier", "size").iter_rows():
        for t, v in lines(name, "global").items():
            country_mod[ident][t] += v * float(size or 1.0)
    serfdom = {cid: max(0.0, -float(sv or 0.0)) / 100.0 for cid, sv in x._read("country_ai").select("country_id", "sv_serfdom_vs_free_subjects").iter_rows()}
    serf_food = 0.0
    societal = (getattr(rules, "societal_values", {}) or {}).get("serfdom_vs_free_subjects")
    from eu5gameparser.clausewitz.syntax import CList

    from .start_food_terms import _numbers

    if isinstance(societal, CList):
        for block in societal.values("left_modifier"):
            serf_food += _numbers(block).get("global_local_food_output_modifier", 0.0)
    # buildings: flat food, Province Food of the running methods, kitchens' lines (staffed levels)
    numbers: dict[str, dict | None] = {}
    outputs: dict[tuple[str, str], float] = {}
    flat: Counter = Counter()
    provision: Counter = Counter()
    tavern: Counter = Counter()
    kitchen: dict[int, Counter] = defaultdict(Counter)
    for key, lid, level, employed, methods in x._read("buildings").select("building_type", "location_id", "level", "employed", "active_method_ids").iter_rows():
        if key not in numbers:
            numbers[key] = rules.numbers(key) if key in rules.buildings else None
        num = numbers[key]
        if not num:
            continue
        emp = float(num["employment_size"] or 0.0)
        staffed = min(float(level or 0.0), float(employed or 0.0) / emp) if emp > 0 else float(level or 0.0)
        if employed is None:
            staffed = 0.0
        flat[lid] += staffed * float(num["local_monthly_food"] or 0.0)
        for t, v in terms.buildings.get(key, {}).items():
            kitchen[lid][t] += staffed * v
        for method in methods or []:
            if (key, method) not in outputs:
                outputs[key, method] = method_output(rules.buildings.get(key), str(method))
            out = staffed * outputs[key, method]
            (tavern if key == "tavern" else provision)[lid] += out
    rows: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    pool_region: dict[int, str] = {}
    abundant, available = terms.free_land.get("abundant_free_land", {}), terms.free_land.get("available_free_land", {})
    for r in loc.iter_rows(named=True):
        if r["pool"] is None:
            continue
        reg = region6(r["macro_region"])
        pool_region.setdefault(r["pool"], reg)
        lid = r["location_id"]
        types = {t: max(0.0, float(r.get(f"population_{t}") or 0.0)) for t in POP_TYPES}
        idle = max(0.0, float(r.get("unemployed_peasants") or 0.0)) + max(0.0, float(r.get("unemployed_slaves") or 0.0))
        pop = float(r["total_population"] or 0.0)

        def eat(term_lines: dict[str, float]) -> float:
            return sum(types.get(t, 0.0) * float(rates.get(t, 0.0)) * v for t, v in term_lines.items())

        cap = engine_capacity(capacity_people.get(r["slug"], 0.0) / 1000.0, pop, subsistence_land.get(lid, 0.0))
        ab, av, op = terms.scales(pop, cap) if cap > 0 else (0.0, 0.0, 0.0)
        cid = r["owner_country_id"]
        country = dict(country_mod.get(cid, {}))
        country["peasants"] = country.get("peasants", 0.0) + peasant_food_base
        harvest = rgo = other = 0.0
        for name, size in by_location.get(lid, []):
            value = eat(lines(name)) * size
            if name.startswith("pp_harvest_"):
                harvest += value
            elif name.startswith("pp_rgo_bonus_"):
                rgo += value
            elif name not in ("pp_subsistence_land",):
                other += value
        out = rows[reg]
        out["pop_k"] += pop
        for t in ("peasants", "laborers", "burghers", "slaves"):
            out[f"{t}_k"] += types[t]
        out["idle_k"] += idle
        out["base"] += eat({t: 1.0 for t in POP_TYPES})
        out["country_modifier"] += eat(country)
        out["overpopulation"] += op * eat(terms.overpopulation)
        out["free_land"] += ab * eat(abundant) + av * eat(available)
        out["rgo_statics"] += rgo
        out["literacy"] += (literacy.get(lid, 0.0) or 0.0) / 100.0 * eat(terms.literacy)
        out["serfdom"] += serfdom.get(cid, 0.0) * eat(terms.serfdom)
        out["kitchens"] += eat(dict(kitchen.get(lid, {})))
        out["prosperity"] += max(0.0, min(1.0, float(prosperity.get(lid) or 0.0))) * eat(terms.prosperity)
        out["harvest"] += harvest
        out["other_modifiers"] += other
        out["subsistence"] += float(rules.subsistence) * idle
        out["flat_food"] += flat.get(lid, 0.0)
        mult = max(0.0, 1.0 + store_steps.get(r["pool"], 0.0) + serfdom.get(cid, 0.0) * serf_food)
        out["provision_food"] += provision.get(lid, 0.0) * mult
        out["tavern_food"] += tavern.get(lid, 0.0) * mult
        out["tribal_food"] += tribal_share_food * types["tribesmen"] / pop if pop > 0 else 0.0
        out["forage"] += ab * terms.forage.get("abundant_free_land", 0.0) + av * terms.forage.get("available_free_land", 0.0)
    for pool, base, structural in food.iter_rows():
        reg = pool_region.get(pool)
        if reg is not None:
            rows[reg]["structural"] += float(structural or 0.0)
            rows[reg]["base_food_consumption"] += float(base or 0.0)
    out_rows = []
    world: dict[str, float] = defaultdict(float)
    for reg in REGIONS:
        row = rows.get(reg)
        if not row:
            continue
        row["eats"] = sum(row[c] for c in CONSUMPTION)
        row["makes"] = sum(row[c] for c in PRODUCTION)
        row["closure_residual"] = row["structural"] - (row["makes"] - row["eats"])   # + = the game eats less than rebuilt
        for c in COLUMNS[1:]:
            world[c] += row[c]
        out_rows.append({"region": reg, **{c: row[c] for c in COLUMNS[1:]}})
    out_rows.append({"region": "World", **{c: world[c] for c in COLUMNS[1:]}})
    return out_rows


def write_reference(rows: list[dict[str, Any]], path: Path, source: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(f"# Generated by tools/start_food_reference.py from {source}; food a month, people in thousands.\n")
        handle.write("# The game's food budget rebuilt term by term (start_food_reference.py). Not committed: the save.\n")
        writer = csv.DictWriter(handle, fieldnames=list(COLUMNS), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (row[k] if k == "region" else f"{float(row[k]):.1f}") for k in COLUMNS})


def load_reference(repo: Path) -> dict[str, dict[str, float]]:
    path = Path(repo) / REFERENCE
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        rows = csv.DictReader(line for line in handle if not line.startswith("#"))
        return {r["region"]: {k: float(v) for k, v in r.items() if k != "region"} for r in rows}


# --------------------------------------------------------------------------------------------- the model side
MODEL_SUMS = {
    "pop_k": "pop_k", "peasants_k": "peasants_k", "laborers_k": "laborers_k", "burghers_k": "burghers_k",
    "slaves_k": "slaves_k", "idle_k": "subsistence_workers_k", "base": "demand_raw",
    "country_modifier": "country_modifier", "overpopulation": "overpopulation", "free_land": "free_land",
    "rgo_statics": "rgo_statics", "literacy": "literacy", "serfdom": "serfdom", "kitchens": "kitchens",
    "prosperity": "prosperity", "eats": "demand", "subsistence": "subsistence", "flat_food": "flat_food",
    "provision_food": "provision_food", "tavern_food": "tavern_food", "forage": "forage", "makes": "supply",
}


def model_regions(budgets: dict) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for b in budgets.values():
        for reg in (b.get("region6") or "Other", "World"):
            for col, key in MODEL_SUMS.items():
                out[reg][col] += float(b.get(key) or 0.0)
    return out


def balance_share(row: dict[str, float], *, game: bool) -> float | None:
    """(makes - eats) at prosperity 0 and without the harvest roll, in % of the pops' base consumption."""
    base = row.get("base", 0.0)
    if base <= 0:
        return None
    eats = row.get("eats", 0.0) - row.get("prosperity", 0.0) - (row.get("harvest", 0.0) if game else 0.0)
    return round(100.0 * (row.get("makes", 0.0) - eats) / base, 1)


def compare(repo: Path, settled: dict, day0: dict, store_rules=None) -> dict[str, Any]:
    """The build's day-0 and settled budgets against the reference (``REFERENCE``), per region; writes ``OUTPUT``.
    Shares are in % of each side's base consumption (pops x rates)."""
    reference = load_reference(repo)
    s, d = model_regions(settled), model_regions(day0)
    rows = []
    for reg in (*REGIONS, "World"):
        game = reference.get(reg)
        if reg not in s and not game:
            continue
        row: dict[str, Any] = {"region": reg}
        for label, side in (("day0", d.get(reg, {})), ("settled", s.get(reg, {}))):
            row[f"model_{label}_base"] = round(side.get("base", 0.0))
            row[f"model_{label}_balance_pct"] = balance_share(side, game=False)
            for col in ("laborers_k", "burghers_k", "idle_k"):
                row[f"model_{label}_{col}"] = round(side.get(col, 0.0))
        side = s.get(reg, {})
        for term in ("free_land", "rgo_statics", "literacy", "serfdom", "overpopulation", "kitchens"):
            row[f"model_{term}_pct"] = round(100.0 * side.get(term, 0.0) / side["base"], 2) if side.get("base") else None
        row["model_subsistence_per_idle"] = round(side["subsistence"] / side["idle_k"], 3) if side.get("idle_k") else None
        if game:
            row["game_base"] = round(game["base"])
            row["game_balance_pct"] = balance_share(game, game=True)
            row["game_structural_pct"] = round(100.0 * game["structural"] / game["base"], 1) if game["base"] else None
            row["game_residual_pct"] = round(100.0 * game["closure_residual"] / game["base"], 1) if game["base"] else None
            row["game_prosperity_pct"] = round(100.0 * game["prosperity"] / game["base"], 1) if game["base"] else None
            row["game_harvest_pct"] = round(100.0 * game["harvest"] / game["base"], 1) if game["base"] else None
            for col in ("laborers_k", "burghers_k", "idle_k"):
                row[f"game_{col}"] = round(game.get(col, 0.0))
            for term in ("free_land", "rgo_statics", "literacy", "serfdom", "overpopulation", "kitchens"):
                row[f"game_{term}_pct"] = round(100.0 * game[term] / game["base"], 2) if game["base"] else None
            row["game_subsistence_per_idle"] = round(game["subsistence"] / game["idle_k"], 3) if game["idle_k"] else None
            if row["model_settled_balance_pct"] is not None and row["game_balance_pct"] is not None:
                row["settled_minus_game_pct"] = round(row["model_settled_balance_pct"] - row["game_balance_pct"], 1)
                # diagnostic: the settled model at the game's share of jobless workers (the class mix depends on the RGO
                # mode and on the game's staffing, which no offline rule gives): subsistence per jobless worker x the
                # difference in jobless workers per unit of base consumption
                per_idle = row["model_subsistence_per_idle"] or 0.0
                if side.get("base") and game["base"]:
                    shift = 100.0 * per_idle * (game["idle_k"] / game["base"] - side["idle_k"] / side["base"])
                    row["model_settled_at_game_mix_pct"] = round(row["model_settled_balance_pct"] + shift, 1)
                    row["at_game_mix_minus_game_pct"] = round(row["model_settled_at_game_mix_pct"] - row["game_balance_pct"], 1)
        rows.append(row)
    out = Path(repo) / OUTPUT
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for r in rows for k in r}, key=lambda k: (k != "region", k))
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    world = next((r for r in rows if r["region"] == "World"), {})
    return {
        "reference": str(REFERENCE) if reference else None,
        "table": str(OUTPUT),
        "note": "balance = production - consumption at prosperity 0, without the harvest roll, in % of the pops' base "
                "consumption; game = the reference save rebuilt from the mod's files (its residual apart)",
        "unexplained": UNEXPLAINED,
        "world": world,
        "regions": {r["region"]: {k: r.get(k) for k in ("model_day0_balance_pct", "model_settled_balance_pct",
                                                         "game_balance_pct", "game_structural_pct", "game_residual_pct",
                                                         "settled_minus_game_pct", "model_settled_at_game_mix_pct",
                                                         "at_game_mix_minus_game_pct")} for r in rows},
    }

