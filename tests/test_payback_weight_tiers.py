"""Payback weight per tier: every tier of every upgrade line (``obsolete = <predecessor>``) is scored by its own numbers.

Reads the compiled mod (building_types, script_values/pp_payback_weight.txt, prices) and the pass's own inputs
(constructor.toml [payback_weight], config/estate_copay.toml, artifacts/data/estate_copay/groups.csv). For every
building with a term it checks that the term exists, is the last thing in the builder's weight, reads that tier's own
methods, its own price and its own Province Food. The second half holds the defects found in the audit of 2026-12-14
(land food per tier, food alone only where the weight follows the price, one reading per line, upgrades at the upgrade
price and by their gain, the price of the next level, the Tavern's food), fixed the same day; they stay as regression
tests and two of them evaluate the generated script.
"""

from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

import pytest

from prosper_or_perish_constructor import best_maker
from prosper_or_perish_constructor import construction_plan as cp
from prosper_or_perish_constructor import estate_copay as ec
from prosper_or_perish_constructor import payback_weight as pw
from prosper_or_perish_constructor import production_gate as pg

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"
VALUES = MOD / pw.OUTPUT
GROUPS = REPO / "artifacts" / "data" / "estate_copay" / "groups.csv"
HELPERS = ("now_", "est_", "s_", "m_", "staffed_", "food_worth", "people_worth", "site_factor", "price_")

pytestmark = pytest.mark.skipif(not VALUES.is_file() or not GROUPS.is_file(), reason="mod not built")


# ---------------------------------------------------------------------------------------------------------- inputs


@lru_cache(maxsize=1)
def _vanilla() -> Path:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return vanilla_root(REPO, PROJECT)


@pytest.fixture(scope="module")
def db() -> dict[str, tuple[dict[str, str], str]]:
    if not (_vanilla() / "game").is_dir():
        pytest.skip("no vanilla game copy")
    return cp._database(MOD, _vanilla(), cp.BUILDING_TYPES)


@pytest.fixture(scope="module")
def prices() -> dict[str, tuple[dict[str, str], str]]:
    return cp._database(MOD, _vanilla(), ec.PRICES)


@pytest.fixture(scope="module")
def config() -> pw.Config:
    return pw.load_config(PROJECT)


@pytest.fixture(scope="module")
def text() -> str:
    return VALUES.read_text(encoding="utf-8-sig")


@pytest.fixture(scope="module")
def blocks(text) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in re.finditer(r"^(pp_pb_\w+) = \{\n(.*?)^\}", text, re.M | re.S)}


@pytest.fixture(scope="module")
def terms(blocks) -> dict[str, str]:
    """building -> its term block (pp_pb_<building>)."""
    return {name[len(pw.PREFIX):]: body for name, body in blocks.items() if not name[len(pw.PREFIX):].startswith(HELPERS)}


@pytest.fixture(scope="module")
def groups() -> dict[str, dict[str, str]]:
    return {row["building"]: row for row in csv.DictReader(GROUPS.open(encoding="utf-8"))}


@pytest.fixture(scope="module")
def chains(db) -> list[tuple[str, str]]:
    """(predecessor, upgrade) for every top-level ``obsolete`` line of a compiled building."""
    return [(old, name) for name, (_keys, body) in sorted(db.items()) for old in _obsolete(body) if old in db]


@pytest.fixture(scope="module")
def steps(db) -> list[tuple[str, str, int]]:
    """(earlier tier, upgrade, old levels one new level takes away) down the whole chain, whatever the type names."""
    direct = {name: tuple(p for p in _obsolete(body) if p in db) for name, (_keys, body) in db.items()}
    return [(old, name, pw.replaced_levels(name, old, direct)) for name in sorted(db) for old in pw.earlier_tiers(name, direct)]


def _obsolete(body: str) -> list[str]:
    found, depth = [], 0
    for line in cp._strip_comments(body).splitlines():
        if depth == 0:
            match = re.match(r"\s*obsolete\s*=\s*(\w+)", line)
            if match:
                found.append(match.group(1))
        depth += line.count("{") - line.count("}")
    return found


def _weight(body: str) -> str | None:
    """The effective (last top-level) ai_construct_weight block of a merged building body."""
    clean = cp._strip_comments(body)
    found = None
    for match in re.finditer(r"(?m)^\s*ai_construct_weight\s*=\s*\{", clean):
        head = clean[:match.start()]
        if head.count("{") != head.count("}"):
            continue
        depth, index = 1, match.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(clean[index], 0)
            index += 1
        found = clean[match.end():index - 1]
    return found


def _names(text: str, ref: str) -> bool:
    return re.search(rf"{re.escape(ref)}\b", text) is not None


def _gold(term: str) -> float:
    return float(re.search(r"multiply = ([0-9.]+)\n(?:\t\t\tmultiply = pp_pb_price_\w+\n)?(?:\t\t\tmultiply = pp_ip_\w+\n)?\t\t\}", term).group(1))


def _food(term: str) -> float:
    found = re.search(r"add = \{ value = ([0-9.]+) multiply = pp_pb_food_worth(?: multiply = pp_crowd_food_factor)? \}", term)
    return float(found.group(1)) if found else 0.0


def _food_only(name: str, term: str) -> bool:
    return f"add = {pw.PREFIX}now_{name}" not in term


def _sum_flat(body: str, key: str) -> float:
    return sum(float(x) for x in re.findall(rf"\b{key}\s*=\s*(-?[0-9.]+)", cp._strip_comments(body)))


def _slots(db, name: str) -> list[pg.Slot]:
    return pg.body_slots(db[name][1], name)[0]


# ------------------------------------------------------------------------------------------- what is correct today


def test_every_grouped_producer_and_every_tier_of_its_line_has_the_term(db, terms, groups, chains):
    copay = ec.load_config(REPO, PROJECT)
    missing = sorted(name for name, row in groups.items()
                     if row["group"] and (row["good"] or row["group"] in copay.payback_groups)
                     and name not in copay.no_weight and name not in terms)
    assert not missing, f"grouped producers without a payback term: {missing}"
    # a line is scored whole: an upgrade of a scored building (and the predecessor of a scored upgrade) is scored too
    split = sorted((old, new) for old, new in chains if (old in terms) != (new in terms))
    assert not split, f"upgrade lines with a term on one tier only: {split}"
    # and the building names the term in its weight
    unnamed = sorted(name for name in terms if f"add = {pw.PREFIX}{name}" not in (_weight(db[name][1]) or ""))
    assert not unnamed, f"terms no building weight reads: {unnamed}"


def test_the_term_is_last_in_the_weight_after_any_divide(db, terms):
    """Only plain adds may follow (the short-market term, written after it by construct_weight.py) and the farms'
    veto (a top-level if that multiplies by 0, which must zero the term too); nothing else that multiplies or divides."""
    wrong = {}
    for name in terms:
        weight = _weight(db[name][1]) or ""
        index = weight.find(f"add = {pw.PREFIX}{name}")
        rest = re.sub(r"add = pp_(?:market_short|wh_stop)_\w+", "", weight[index + len(f"add = {pw.PREFIX}{name}"):])
        rest = re.sub(r"#[^\n]*", "", rest)
        rest = re.sub(r"if = \{ limit = \{[^\n]*\} multiply = 0 subtract = 10000 \}", "", rest).strip()
        if index < 0 or rest:
            wrong[name] = rest[:80] or "term missing"
    assert not wrong, f"something other than a plain add follows the term: {wrong}"


def test_the_term_reads_the_tiers_own_list_price(db, prices, terms):
    wrong = {}
    for name, term in terms.items():
        key = db[name][0].get("price", "")
        gold = float(prices[key][0]["gold"]) if key in prices and "gold" in prices[key][0] else None
        if gold is None or abs(gold - _gold(term)) > 1e-6:
            wrong[name] = (key, gold, _gold(term))
    assert not wrong, f"term gold is not the building's own price key gold: {wrong}"


def test_the_estimate_reads_the_tiers_own_methods_slot_by_slot(db, blocks, terms):
    """pp_pb_m_<b>_<slot>_<n> are exactly the building's own producing methods (good, output, inputs, gate) in that
    slot, a slot with an empty method floors at 0, and the estimate adds every slot (all slots run)."""
    wrong: list[str] = []
    for name, term in terms.items():
        if _food_only(name, term):
            assert f"{pw.PREFIX}est_{name}" not in blocks, name
            continue
        est = blocks.get(f"{pw.PREFIX}est_{name}", "")
        added = re.findall(rf"add = {pw.PREFIX}s_{name}_(\d+)", est)
        for s_index, slot in enumerate(_slots(db, name), 1):
            producing = [m for m in slot.methods if m.produced or m.inputs]
            if not producing:
                continue
            if str(s_index) not in added:
                wrong.append(f"{name} slot {s_index} not added")
            slot_block = blocks.get(f"{pw.PREFIX}s_{name}_{s_index}", "")
            if ("min = 0" in slot_block) != (len(producing) < len(slot.methods)):
                wrong.append(f"{name} slot {s_index}: empty-method floor wrong")
            for m_index, method in enumerate(producing, 1):
                body = blocks.get(f"{pw.PREFIX}m_{name}_{s_index}_{m_index}")
                if body is None:
                    wrong.append(f"{name} {method.name}: no method value")
                    continue
                made = re.search(r'goods:(\w+)\)" multiply = \{ .*? min = 0 \} multiply = ([0-9.e-]+) \}', body)
                if method.produced:
                    if not made or made.group(1) != method.produced or abs(float(made.group(2)) - (method.output or 0)) > 1e-4:
                        wrong.append(f"{name} {method.name}: output {made and made.groups()} vs {method.produced} {method.output}")
                inputs = {g: float(a) for g, a in re.findall(r'subtract = \{ value = "market.market_price\(goods:(\w+)\)" multiply = ([0-9.e-]+) \}', body)}
                own = {g: a for g, a in method.inputs.items()}
                if set(inputs) != set(own) or any(abs(inputs[g] - own[g]) > 1e-4 for g in own):
                    wrong.append(f"{name} {method.name}: inputs {inputs} vs {own}")
                if (method.location_allow is not None) != ("limit = {" in body):
                    wrong.append(f"{name} {method.name}: location gate not carried")
    assert not wrong, "\n".join(wrong[:30])


def test_no_legacy_method_and_no_market_leg_is_read_in_place_of_the_tiers_own_method(db, terms):
    """Old Ways (pp_<b>_legacy_*) sit in the same slot as the tier's own methods: the slot's best at a normal price set
    (goods at default, labour at a quarter of default, where 80 % of markets sit) must be an own method. The Market leg
    is its own one-method slot, which always runs, so counting it is right."""
    goods = cp._database(MOD, _vanilla(), Path("in_game/common/goods"))
    price = {g: float(k["default_market_price"]) for g, (k, _b) in goods.items() if "default_market_price" in k}
    price["manual_labor"] = price.get("manual_labor", 5.0) * 0.25
    legacy, mixed_leg = [], []
    for name, term in terms.items():
        if _food_only(name, term):
            continue
        for slot in _slots(db, name):
            names = [m.name for m in slot.methods]
            if any(n.endswith("_market_sales") for n in names) and len(names) > 1:
                mixed_leg.append(name)
            best = max(((price.get(m.produced, 0.0) * (m.output or 0.0) if m.produced else 0.0)
                        - sum(price.get(g, 0.0) * a for g, a in m.inputs.items()), m.name)
                       for m in slot.methods if (m.produced or m.inputs) and m.location_allow is None) if any(
                (m.produced or m.inputs) and m.location_allow is None for m in slot.methods) else (0, "")
            if "_legacy_" in best[1]:
                legacy.append((name, best[1]))
    assert not legacy, f"an Old Ways method is the slot's best: {legacy}"
    assert not mixed_leg, f"a Market leg shares a slot with other methods: {mixed_leg}"


def _unpacks_victuals(db, name: str) -> bool:
    return any(m.produced in (pw.FOOD_GOOD, "pp_tavern_fare") and "victuals" in m.inputs  # Tavern Fare since 2026-12-15
               for slot in _slots(db, name) for m in slot.methods)


def test_the_term_reads_the_tiers_own_province_food(db, terms, config, groups):
    """Food = each slot's best Province Food method (no gate) + every flat local_monthly_food line of that tier. A
    building that makes its Province Food out of victuals (the Tavern) counts none: test_the_tavern_counts_no_food."""
    wrong = {}
    for name, term in terms.items():
        if groups.get(name, {}).get("group") in config.land_groups or _unpacks_victuals(db, name):
            continue
        own = sum(max(((m.output or 0.0) for m in slot.methods if m.produced == pw.FOOD_GOOD and m.location_allow is None),
                      default=0.0) for slot in _slots(db, name))
        own += max(_sum_flat(db[name][1], "local_monthly_food"), 0.0)
        if abs(own - _food(term)) > 1e-3:
            wrong[name] = (round(own, 4), _food(term))
    assert not wrong, f"term food is not the tier's own Province Food (own, term): {wrong}"


def test_a_standing_tier_counts_its_own_building_only(blocks, terms):
    for name, term in terms.items():
        if _food_only(name, term):
            continue
        now = blocks[f"{pw.PREFIX}now_{name}"]
        assert set(re.findall(r"building_type:(\w+)", now)) == {name}, name


# ------------------------------------------------------------------------------- the audit's defects, fixed 2026-12-14


def _upgrade() -> float:
    return pw.upgrade_price_modifier(MOD, _vanilla())


def test_land_improvement_value_follows_its_own_land(db, terms, config, groups):
    """Every land_works term is the two parts for the tier's own land (2026-12-16, Jan): what the level changes for the
    location's people (pp_land_food_<land>: overpopulation eating removed, free-land relief gained) at the food worth,
    plus the farm levels it opens where farms wait for land and idle peasants live (pp_land_farms_<land> x what a farm
    level returns there). Never dimmed by crowding. Windmill, terraces and the aqueduct system give no arable land
    (crop output and food percentages): they carry no term (no_weight_buildings), so the game's own score values their
    output lines."""
    copay = ec.load_config(REPO, PROJECT)
    wrong = {}
    for name, term in terms.items():
        if groups.get(name, {}).get("group") not in config.land_groups:
            continue
        land = _sum_flat(db[name][1], "local_population_capacity")
        key = f"{land:g}".replace(".", "_")
        want = (f"add = {{ value = pp_land_food_{key} multiply = pp_pb_food_worth }} "
                f"add = {{ value = pp_land_farms_{key} multiply = pp_land_farm_gold }}")
        if land <= 0 or want not in term or "pp_crowd_food_factor" in term:
            wrong[name] = f"land {land:g}k people"
    assert not wrong, "land term is not the tier's own land: " + "; ".join(f"{k}: {v}" for k, v in sorted(wrong.items()))
    for name in ("windmill", "terraces", "aqueduct_system"):
        assert name in copay.no_weight and name not in terms, name
        assert _sum_flat(db[name][1], "local_population_capacity") == 0, name


def test_food_only_buildings_have_a_weight_that_follows_their_goods_price(db, terms, groups):
    """Food worth alone only for buildings whose own weight follows their main good's price (the eight crop lines, all
    four tiers); fishing, sheep, camel, orchard, palm and forest lines are scored by profit + food like any producer."""
    wrong, food_only = [], []
    for name, term in terms.items():
        if not _food_only(name, term) or groups.get(name, {}).get("group") != "farms":
            continue
        food_only.append(name)
        good = groups[name]["good"]
        if f"market_price(goods:{good})" not in (_weight(db[name][1]) or ""):
            wrong.append(f"{name} ({good})")
    assert not wrong, f"scored by food alone, but its weight ignores its good's price: {sorted(wrong)}"
    assert len(food_only) == 32, sorted(food_only)
    for name in ("fishing_village", "sheep_farms", "camel_herders", "fruit_orchard", "forest_village", "ocean_fishery"):
        assert not _food_only(name, terms[name]), name


def test_food_only_is_the_same_along_an_upgrade_line(terms, chains):
    """One line is judged one way, decided at its first tier (forest_village and managed_forest_village: by profit)."""
    wrong = sorted((old, new) for old, new in chains if old in terms and new in terms
                   and _food_only(old, terms[old]) != _food_only(new, terms[new]))
    assert not wrong, f"lines scored by food alone on one tier and by profit on another: {wrong}"


def _limited(term: str, old: str) -> list[str]:
    """The one-line branches of a term that run where ``old`` stands."""
    return [line for line in term.splitlines() if f"limit = {{ has_building = building_type:{old} }}" in line]


def test_an_upgrade_that_skips_tiers_takes_more_levels(steps):
    """Run f934fde2 (2026-12-22), one level gained in five years: 1 old level gone for the tier below, 2 over one skipped
    tier, 4 over two (14,200 / 1,181 / 111 cases, exceptions under 1 %), whether the type names every tier or the one below only."""
    found = {(old, new): k for old, new, k in steps}
    for pair, k in {("wheat_farm", "wheat_farmstead"): 1, ("wheat_farm", "wheat_rotations"): 2, ("wheat_farm", "wheat_model_farm"): 4,
                    ("wheat_farmstead", "wheat_model_farm"): 2, ("field_management", "field_management_improved"): 2,
                    ("ocean_fishery", "offshore_fishery"): 2, ("iron_mine", "iron_mine_deep"): 2, ("cloth_workshop", "cloth_manufactory"): 1}.items():
        assert found.get(pair) == k, (pair, found.get(pair))


def test_an_upgrade_is_priced_at_the_upgrade_price(db, terms, steps):
    """Where the predecessor stands the engine charges (1 + increase_per_level_cost x levels + UPGRADE_PRICE_MODIFIER) x
    the list price (BUILDING_UPGRADE_COST, "Upgrading from <building>: -40%"); the term adds the define to the price
    factor in that branch, a k-th of it where one new level takes k old ones (k - 1 of them are paid in full later)."""
    upgrade = _upgrade()
    assert upgrade < 0
    wrong = sorted({new for old, new, k in steps if new in terms and old in terms
                    and not any(f"add = {pw._n(round(upgrade / k, 5))} }}" in line for line in _limited(terms[new], old))})
    assert not wrong, f"{len(wrong)} upgrades priced at the full list price where the predecessor stands: {wrong}"


def test_an_upgrade_counts_its_gain_over_the_level_it_replaces(db, terms, steps):
    """An upgrade level replaces a predecessor level: where it stands the term takes off the predecessor's recipe as far
    as it is staffed (its own profit where both tiers stand) and its food; never a recipe less a real profit."""
    wrong = set()
    for old, new, _k in steps:
        if new not in terms or old not in terms:
            continue
        lines = " ".join(_limited(terms[new], old))
        if not _food_only(new, terms[new]):
            both = f"add = {pw.PREFIX}now_{new} subtract = {pw.PREFIX}now_{old} }}"
            if both not in lines or f"{pw.PREFIX}est_{old} " not in lines or f"add = {pw.PREFIX}est_{new} }} subtract = {pw.PREFIX}now_{old}" in lines:
                wrong.add(new)
        if _food(terms[old]) and f"subtract = {{ value = {pw._n(_food(terms[old]))} multiply = {pw.PREFIX}food_worth" not in lines:
            wrong.add(new)
    assert not wrong, f"{len(wrong)} upgrades scored by their full return, not the gain over the replaced level: {sorted(wrong)}"


def test_the_price_counts_the_cost_growth_per_level(db, terms):
    """The engine charges a level list price x (1 + increase_per_level_cost x levels): the term divides by that price of
    the next level, reading the levels standing with location_building_level."""
    wrong = {}
    for name, term in terms.items():
        try:
            growth = float(db[name][0].get("increase_per_level_cost", "0"))
        except ValueError:
            growth = 0.0
        own = f'add = {{ value = "location_building_level(building_type:{name})" multiply = {pw._n(growth)} }}'
        if growth > 0 and own not in term:
            wrong[name] = growth
    assert not wrong, f"{len(wrong)} terms ignore increase_per_level_cost: {wrong}"


def test_the_tavern_counts_no_food(terms, db):
    """The Tavern's Province Food is victuals unpacked: food the farms made and the market priced, not new food."""
    assert _unpacks_victuals(db, "tavern")
    assert _food(terms["tavern"]) == 0 and "pp_pb_food_worth" not in terms["tavern"]
    assert not _food_only("tavern", terms["tavern"])


# ---------------------------------------------------------------------------------- the generated script, evaluated


@pytest.fixture(scope="module")
def ev():
    from test_trade_payback_weight import TradeEval

    return TradeEval(MOD)


def _ctx(buildings: dict[str, tuple[int, float]], stored: float = 12.0, control: float = 1.0) -> dict:
    """A location with a market and an owner, everyone at work (people worth at its maximum share), the given standing
    buildings as (levels, monthly profit of the whole building), at the given control."""
    return {"market": {}, "owner": {"modifiers": {}}, "booked": True, "builder": {}, "price_here": 1.0,
            "game": {"pp_location_stored_months": stored, "pp_land_bar_population": 10.0, "pp_subsistence_peasants": 0.0, "population": 10.0, "local_control": control},
            "modifiers": {},
            "buildings": {name: {"level": levels, "game": {"building_profit": profit, "building_level": levels}}
                          for name, (levels, profit) in buildings.items()}}


def _worth(config, stored: float) -> float:
    people = config.work_floor + (1 - config.work_floor) * min(1 / config.work_ref, config.work_max)
    return config.food_worth * max(0.0, 1 - stored / config.food_months) * people


def _score(config, gain: float, gold: float, factor: float) -> float:
    return config.weight * min(max(12 * gain / factor / gold, 0.0), config.cap)


def test_a_profit_upgrade_scores_its_gain_at_the_upgrade_price_and_the_next_levels_price(ev, config, terms, db):
    """net_curing_yard over a standing fishing_village: (its profit a level - the village's + (its food - the village's)
    x food worth) over list price x (1 + growth x levels standing + the upgrade term); fresh: its own return over the
    price of its next level."""
    new, old = "net_curing_yard", "fishing_village"
    gold, growth = _gold(terms[new]), float(db[new][0]["increase_per_level_cost"])
    fw = _worth(config, 12.0)
    ctx = _ctx({new: (2, 0.4), old: (3, 0.3)})  # 0.2 a level here, 0.1 a level for the village
    got = ev.value(f"pp_pb_{new}", ctx)
    k = config.control_scale
    gain = (0.2 - 0.1) * k + (_food(terms[new]) - _food(terms[old])) * fw
    assert got == pytest.approx(_score(config, gain, gold, 1 + growth * (2 + 3) + _upgrade()), rel=1e-6)
    alone = ev.value(f"pp_pb_{new}", _ctx({new: (2, 0.4)}))
    assert alone == pytest.approx(_score(config, 0.2 * k + _food(terms[new]) * fw, gold, 1 + growth * 2), rel=1e-6)


def test_an_improvement_over_a_skipped_tier_counts_the_land_it_adds(ev, config, terms, db):
    """Improved fields over first-step fields: one level of 20 for two of 10, so no land until the free room is built up
    again. Never the full land of a fresh level (the score before 2026-12-22 took it for a new site)."""
    new, old, mid = "field_management_improved", "field_management", "field_management_convertible"
    limited = {name: " ".join(_limited(terms[new], name)) for name in (old, mid)}
    assert "pp_land_food_10 " in limited[old] and "pp_land_food_20 " not in limited[old]
    assert "pp_land_food_5 " in limited[mid]
    lines = [line for line in terms[new].splitlines() if "pp_land_food_" in line]
    assert mid in lines[0] and old in lines[1] and lines[1].strip().startswith("else_if") and "pp_land_food_20 " in lines[2]


def test_a_crop_tier_scores_its_food_gain_only(ev, config, terms, db):
    """wheat_farmstead over standing wheat farms: the food gain alone, at the upgrade price; fresh: all its food."""
    new, old = "wheat_farmstead", "wheat_farm"
    gold, growth = _gold(terms[new]), float(db[new][0]["increase_per_level_cost"])
    fw = _worth(config, 6.0)
    got = ev.value(f"pp_pb_{new}", _ctx({old: (4, 1.0)}, 6.0))
    gain = (_food(terms[new]) - _food(terms[old])) * fw
    assert 0 < got == pytest.approx(_score(config, gain, gold, 1 + growth * 4 + _upgrade()), rel=1e-6)
    fresh = ev.value(f"pp_pb_{new}", _ctx({}, 6.0))
    assert fresh == pytest.approx(_score(config, _food(terms[new]) * fw, gold, 1.0), rel=1e-6)
    assert got < fresh


def test_a_gold_of_profit_counts_by_the_control_of_its_location(ev, config, terms, db):
    """2026-12-21: the crown taxes the controlled share. A capital at control 1 with six cloth guilds outscores a town
    at 0.3 with one, at the same profit a level, although its next level is dearer; without control it lost."""
    name, gold = "cloth_guild", _gold(terms["cloth_guild"])
    growth = float(db[name][0]["increase_per_level_cost"])
    capital = ev.value(f"pp_pb_{name}", _ctx({name: (6, 6 * 0.6)}, control=1.0))
    town = ev.value(f"pp_pb_{name}", _ctx({name: (1, 0.6)}, control=0.3))
    alone = best_maker.load_config(PROJECT).scale  # no best maker known in these markets
    assert capital == pytest.approx(alone * _score(config, 0.6 * config.control_scale, gold, 1 + growth * 6), rel=1e-6)
    assert town == pytest.approx(alone * _score(config, 0.6 * 0.3 * config.control_scale, gold, 1 + growth), rel=1e-6)
    assert capital > town
    assert 0.6 / (1 + growth * 6) < 0.6 / (1 + growth)


def test_a_loss_counts_in_full_and_food_reads_no_control(ev, config, terms):
    """A food maker's loss is not made smaller by low control, and its food is worth the same at any control."""
    name = "fishing_village"
    gold, food = _gold(terms[name]), _food(terms[name]) * _worth(config, 12.0)
    for control in (0.2, 1.0):
        got = ev.value(f"pp_pb_{name}", _ctx({name: (1, -0.5 * food)}, control=control))
        growth = float(re.search(r'location_building_level\(building_type:fishing_village\)" multiply = ([\d.]+)', terms[name]).group(1))
        assert got == pytest.approx(_score(config, 0.5 * food, gold, 1 + growth), rel=1e-5)


def test_control_is_read_where_profit_is_and_nowhere_else(terms):
    for name, term in terms.items():
        assert (f"multiply = {pw.PREFIX}control" in term) == (f"{pw.PREFIX}now_{name}" in term), name


# ----------------------------------------------------------------- the audit of 2026-12-22: what a recipe really makes


def _recipe_ctx(buildings=None, local: float = 0.0, country: float = 0.0, advances=(), **game) -> dict:
    """_ctx with every good at price 1, the location's and the owner's production efficiency and the owner's advances."""
    ctx = _ctx(buildings or {})

    class One(dict):
        def __missing__(self, _key):
            return 1.0

    ctx["market"] = One()
    ctx["modifiers"] = {"local_production_efficiency": local}
    ctx["owner"] = {"modifiers": {"global_production_efficiency": country}, "advances": set(advances)}
    ctx["game"].update(game)
    return ctx


def test_a_recipe_counts_production_efficiency_on_its_output_alone(ev, db):
    """The engine makes output x (1 + the good's lines + the location's and the owner's production efficiency) and takes
    the inputs whole. Left out until 2026-12-22, so a new site or upgrade was promised about half of what it earns."""
    slots = [slot for slot in _slots(db, "cloth_guild") if any(m.produced for m in slot.methods)]
    methods = [m for slot in slots for m in slot.methods if m.produced and m.location_allow is None]
    assert methods
    plain = ev.value("pp_pb_m_cloth_guild_1_1", _recipe_ctx())
    more = ev.value("pp_pb_m_cloth_guild_1_1", _recipe_ctx(local=0.2, country=0.15))
    first = next(m for m in slots[0].methods if m.produced or m.inputs)
    assert plain == pytest.approx(first.output - sum(first.inputs.values()), rel=1e-4)
    assert more == pytest.approx(1.35 * first.output - sum(first.inputs.values()), rel=1e-4)


def test_a_method_an_advance_unlocks_counts_only_for_an_owner_with_the_advance(db, terms, blocks):
    """The engine lets a building run a locked method only where the owner holds the advance; the estimate took it for
    everybody (three in four new sites of the 27 buildings concerned were scored on a method the owner lacked)."""
    unlocks = cp.method_unlocks(MOD, _vanilla())
    seen, wrong = 0, []
    for name, term in terms.items():
        if _food_only(name, term):
            continue
        for s_index, slot in enumerate(_slots(db, name), 1):
            body = blocks.get(f"{pw.PREFIX}s_{name}_{s_index}", "")
            for m_index, method in enumerate((m for m in slot.methods if m.produced or m.inputs), 1):
                key = f"{pw.PREFIX}m_{name}_{s_index}_{m_index}"
                line = next(x for x in body.splitlines() if re.search(rf"\b{key}\b", x))
                needs = unlocks.get(method.name, ())
                seen += bool(needs)
                if [a in line for a in needs] != [True] * len(needs) or (not needs and "has_advance" in line):
                    wrong.append(f"{name} {method.name}: needs {needs}, line {line.strip()}")
    assert seen > 40 and not wrong, wrong[:10]


def test_a_standing_line_is_upgraded_by_what_the_better_recipe_adds(ev, terms, db, config):
    """Recipe against recipe, as far as the old building is staffed: a badly run old building is no reason to upgrade,
    a well run one no reason against it. Until 2026-12-22 the old building's own profit stood against the new recipe."""
    new, old = "cloth_workshop", "cloth_guild"
    assert old in _obsolete(db[new][1])
    size = float(re.search(rf"location_building_level\(building_type:{old}\)\" multiply = ([\d.]+) min = 0.001",
                           VALUES.read_text(encoding="utf-8-sig")).group(1))

    def gain(profit: float, staffed: float) -> float:
        ctx = _recipe_ctx({old: (2, profit)}, local_control=0.5)
        ctx["market"]["cloth"] = 4.0
        ctx["buildings"][old]["game"]["building_employed_amount"] = 2 * size * staffed
        return ev.value(f"pp_pb_{new}", ctx)

    ctx = _recipe_ctx()
    ctx["market"]["cloth"] = 4.0
    step = ev.value(f"pp_pb_est_{new}", ctx) - ev.value(f"pp_pb_est_{old}", ctx)
    assert step > 0
    growth = float(db[new][0]["increase_per_level_cost"])
    want = _score(config, step * 0.5 * config.control_scale, _gold(terms[new]), 1 + growth * 2 + _upgrade())
    want *= best_maker.load_config(PROJECT).scale  # no best maker known in this market
    assert gain(1.0, 1.0) == pytest.approx(want, rel=1e-3)
    assert gain(-3.0, 1.0) == pytest.approx(gain(3.0, 1.0), rel=1e-9)      # its own good or bad year does not matter
    assert gain(1.0, 0.5) == pytest.approx(0.5 * gain(1.0, 1.0), rel=1e-3)  # half the hands, half the gain


def test_the_price_is_the_one_the_engine_charges_here(ev, terms, db, config):
    """Until 2026-12-22 the term read the list price; the orders of run f934fde2 cost 0.16-0.6 of it: the construction
    goods' prices and the build efficiency (terrain, river, port, advances) were missing."""
    costs, _demands = cp.building_costs(MOD, _vanilla(), db)
    for name, term in terms.items():
        value = f"{pw.PREFIX}price_{costs[name].category}_{costs[name].demand}"
        assert term.count(f"multiply = {value}\n") == 1 and term.count(f"{pw.PREFIX}price_") == 1, name
    trade = (MOD / pw.TRADE_OUTPUT).read_text(encoding="utf-8-sig")
    assert trade.count(f"multiply = {pw.PREFIX}price_std_") == len(config.trade_buildings)

    def price(terrain: float, country: float, rural: float = 0.0) -> float:
        ctx = _recipe_ctx({})  # every good at its default price
        del ctx["price_here"]
        ctx["game"]["is_city"] = "False"  # a rural settlement: the evaluator compares a trigger's text with yes / no
        ctx["modifiers"]["local_build_buildings_efficiency"] = terrain
        ctx["owner"]["modifiers"].update({"global_build_buildings_efficiency": country, "global_rural_build_buildings_efficiency": rural})
        return ev.value(f"{pw.PREFIX}price_std_village_construction", ctx)

    plain = price(0.0, 0.0)
    assert plain == pytest.approx(1 / config.price_usual, rel=1e-3)
    assert price(-0.35, 0.4) == pytest.approx(plain / 1.05, rel=1e-3)   # mountains
    assert price(0.3, 0.4) == pytest.approx(plain / 1.7, rel=1e-3)      # a great river
    assert price(0.0, 0.2, 0.2) == pytest.approx(plain / 1.4, rel=1e-3)
    assert price(-0.9, 0.0) == pytest.approx(plain / 0.5, rel=1e-3)     # never below half


def test_land_reads_the_profit_of_every_crop_farm_tier_and_the_control(ev, config):
    """The land term's farm profit read first-tier farms only: 0 at half the farm sites of the late game."""
    base = _ctx({}, stored=24.0)
    assert ev.value("pp_land_farm_gold", base) == 0
    for name in ("wheat_farm", "wheat_farmstead", "rice_rotations", "maize_model_farm"):
        got = ev.value("pp_land_farm_gold", _ctx({name: (4, 2.0)}, stored=24.0, control=0.5))
        assert got == pytest.approx(0.5 * 0.5 * config.control_scale, rel=1e-6), name
