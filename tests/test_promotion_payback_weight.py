"""Payback weight of the schools that speed up promotion (payback_weight.py, [payback_weight.promotion]): they sell no
goods, so a level is scored by the sum of what it does here, the open laborer jobs it fills and the literacy it gives, on
the producers' payback scale."""

from pathlib import Path
import re

import pytest

from prosper_or_perish_constructor import construction_plan as cp
from prosper_or_perish_constructor import market_short_weight as msw
from prosper_or_perish_constructor import payback_weight as pw
from prosper_or_perish_constructor.script_eval import ScriptEval
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
MOD = REPO / "mod" / "pp"
VALUES = MOD / pw.PROMOTION_OUTPUT

pytestmark = pytest.mark.skipif(not VALUES.is_file(), reason="mod not built")


class SchoolEval(ScriptEval):
    """ScriptEval plus the market's prices, what the engine charges of a list price (1 = the usual order) and exists."""

    def value(self, expr, ctx):
        name = str(expr).strip('"')
        if name.startswith(f"{pw.PREFIX}price_"):
            return 1.0
        found = re.fullmatch(r"market\.market_price\(goods:(\w+)\)", name)
        if found:
            return float(ctx["market"][found[1]])
        if name == f"{pw.PREFIX}food_worth":
            return float(ctx.get("food_worth", 0.0))
        found = re.fullmatch(r"num_pop_type:(\w+)", name)
        if found:
            return float(ctx["pops"].get(found[1], 0.0))
        return super().value(expr, ctx)

    def single(self, key, op, v, safe, ctx):
        if key == "exists":
            return ctx.get(str(v)) is not None
        if key == "building_pop_type":
            return ctx[key] == str(v)
        if key == "is_opened":
            return ctx[key]
        return super().single(key, op, v, safe, ctx)


@pytest.fixture(scope="module")
def config() -> pw.Config:
    return pw.load_config(REPO / "constructor.toml")


@pytest.fixture(scope="module")
def data():
    vr = vanilla_root(REPO, REPO / "constructor.toml")
    return (cp._database(MOD, vr, cp.BUILDING_TYPES), cp._database(MOD, vr, pw.PRICES),
            cp._database(MOD, vr, pw.PRODUCTION_METHODS), msw._goods_prices(MOD, vr))


@pytest.fixture(scope="module")
def schools(config, data) -> dict[str, pw.PromotionBuilding]:
    return {s.name: s for s in pw.promotion_buildings(data[0], data[1], config, methods=data[2])}


@pytest.fixture(scope="module")
def ev() -> SchoolEval:
    return SchoolEval(MOD)


def _ctx(prices, *, places=10.0, workers=4.0, idle_laborers=0.0, idle_peasants=60.0, control=0.8, school=0.0,
         building=0.0, university=0.0, cut=0.0, closed=0.0, people=0.0, peasants=0.0, food_worth=0.0) -> dict:
    """A place in thousands of people: laborer places and the workers in them, idle people, the schools standing; with
    ``people`` and ``peasants`` at 0 literacy is worth nothing."""
    def b(pop, size, employed, level=1.0, queue=0.0, opened=True):
        return {"level": level, "building_pop_type": pop, "is_opened": opened,
                "game": {"building_employment_size_amount": size, "building_employed_amount": employed,
                         "building_level": level, "building_levels_under_construction": queue}}
    buildings = {"mason": b("laborers", places, workers), "glass_guild": b("burghers", 5.0, 0.0)}
    if closed:
        buildings["tar_kiln"] = b("laborers", closed, 0.0, opened=False)
    if school or building:
        buildings["pp_village_school"] = b("clergy", 0.025 * school, 0.0, school, building)
    if university:
        buildings["university"] = b("clergy", 0.025 * university, 0.0, university)
    return {"market": dict(prices), "buildings": buildings, "pops": {"peasants": peasants}, "food_worth": food_worth,
            "owner": {"modifiers": {f"pp_cg_schools_{n}_price_cost_modifier": -cut for n in range(1, 9)}},
            "modifiers": {"local_pp_surplus_laborer_jobs": min(1.0, 0.25 * max(places - workers, 0.0))},
            "game": {"local_control": control, "population": people,
                     "unemployed_laborers": idle_laborers,
                     "unemployed_peasants": idle_peasants}}


@pytest.fixture(scope="module")
def literate() -> tuple[float, float]:
    return pw.peasant_literacy(cp._database(MOD, vanilla_root(REPO, REPO / "constructor.toml"), pw.POP_TYPES))


def _score(ev, name, ctx) -> float:
    return ev.value(f"{pw.PROMOTION_PREFIX}{name}", ctx)


def test_every_buildable_school_with_promotion_speed_but_the_society_is_scored(config, data):
    """The Society of Sciences keeps its own weight (pp_academy_ai_weight): one per country, bought for research."""
    files = [MOD / "in_game/common/building_types" / f for f in ("pp_school_buildings.txt", "pp_culture_building_adjustments.txt")]
    ours = {name for f in files for name in re.findall(r"(?m)^(?:REPLACE:)?(\w+) = \{", f.read_text(encoding="utf-8-sig"))}
    raised = {name for name in ours if cp._modifier_number(data[0][name][1], pw.PROMOTION_SPEED) > 0}
    assert raised == {*config.promotion_buildings, "pp_academy_of_sciences"}


def test_the_numbers_come_from_the_compiled_building(schools, data, config):
    text = VALUES.read_text(encoding="utf-8-sig")
    for name, school in schools.items():
        keys, body = data[0][name]
        assert school.speed == cp._modifier_number(body, pw.PROMOTION_SPEED) > 0
        assert school.gold == float(data[1][keys["price"]][0]["gold"]) and school.price_key == keys["price"]
        assert school.ipl == float(keys.get("increase_per_level_cost", 0))
        assert school.upkeep and all(good in data[3] for good, _ in school.upkeep)
        term = re.search(rf"^{pw.PROMOTION_PREFIX}{name} = \{{.*?^\}}", text, re.M | re.S).group(0)
        assert f"subtract = pp_cg_cut_{school.price_key.removesuffix('_price')} }}" in term
        # the building's weight ends in the term, after the income divide: a rich owner reads it in full
        weight = body[body.index("ai_construct_weight"):]
        assert weight.index("divide = {") < weight.index(f"add = {pw.PROMOTION_PREFIX}{name}")
    assert schools["university"].fills(config) == pytest.approx(2.5 * schools["pp_village_school"].fills(config))
    assert not re.search(r"\d\.\d{6,}", text)


@pytest.mark.parametrize("control", [0.3, 0.6, 1.0])
@pytest.mark.parametrize("factor", [1.0, 0.4])
@pytest.mark.parametrize("name", ["pp_village_school", "university"])
def test_the_term_is_the_jobs_filled_over_the_price_of_the_next_level(ev, schools, data, config, name, control, factor):
    school = schools[name]
    prices = {g: p * factor for g, p in data[3].items()}
    upkeep = sum(a * prices[g] for g, a in school.upkeep)
    got = _score(ev, name, _ctx(prices, control=control))
    gain = (school.fills(config) * config.promotion_worker_gold * control * config.control_scale
            - config.promotion_upkeep * upkeep)
    assert got == pytest.approx(config.weight * min(max(12 * gain / school.gold, 0), config.cap), abs=1e-3)
    assert got == pytest.approx(pw.promotion_score(school, 6.0, control, upkeep, config), abs=1e-3)


def test_no_open_job_no_idle_peasant_or_enough_schools_score_nothing(ev, data, config):
    late = {g: p * 0.4 for g, p in data[3].items()}
    name = "pp_village_school"
    assert _score(ev, name, _ctx(late)) > 0
    assert _score(ev, name, _ctx(late, workers=10.0)) == 0                      # every job taken
    assert _score(ev, name, _ctx(late, idle_laborers=6.5)) == 0                 # laborers wait for the jobs already
    assert _score(ev, name, _ctx(late, idle_peasants=1.0)) == 0                 # nobody to promote
    assert _score(ev, name, _ctx(late, workers=10.0, closed=8.0)) == 0          # a closed building asks for nobody
    # six thousand open jobs: the levels standing and under construction claim their share of them
    assert _score(ev, name, _ctx(late, school=8)) > 0
    assert _score(ev, name, _ctx(late, places=6.0, school=8)) == 0
    assert _score(ev, name, _ctx(late, places=6.0, school=4, building=4)) == 0
    assert _score(ev, name, _ctx(late, places=6.0, university=2)) == 0


def test_literacy_and_jobs_are_one_sum(ev, schools, data, config, literate):
    """2026-12-24, Jan: a building's utility is the sum of all its properties."""
    late = {g: p * 0.4 for g, p in data[3].items()}
    name, school = "pp_village_school", schools["pp_village_school"]
    upkeep = sum(a * late[g] for g, a in school.upkeep)
    place = dict(people=300.0, peasants=200.0, idle_peasants=140.0, food_worth=0.15, control=0.5)
    worth = pw.literacy_worth(200.0, 60.0, 300.0, 0.5, 0.15, config, *literate)
    assert ev.value(pw.PROMOTION_LITERACY, _ctx(late, **place)) == pytest.approx(worth, abs=1e-3)
    parts = {}
    for key, workers in (("jobs", 9.8), ("no jobs", 10.0)):
        ctx = _ctx(late, workers=workers, **place)
        parts[key] = _score(ev, name, ctx)
        assert parts[key] == pytest.approx(
            pw.promotion_score(school, 10.0 - workers, 0.5, upkeep, config, literacy=worth), abs=1e-2)
    unread = _score(ev, name, _ctx(late, workers=9.8, control=0.5, idle_peasants=140.0))
    assert parts["jobs"] > max(parts["no jobs"], unread)
    # the literacy of a small place does not carry the upkeep alone, that of a big one short of food does
    assert _score(ev, name, _ctx(late, workers=10.0, people=20.0, peasants=15.0, idle_peasants=10.0, food_worth=0.1)) == 0
    assert _score(ev, name, _ctx(late, workers=10.0, people=600.0, peasants=450.0, idle_peasants=300.0, food_worth=0.2)) > 0


def test_literacy_is_worth_the_same_to_a_rich_owner(data):
    """The term stands after the income divide and holds no owner's income (the flat literacy weight alone shrinks with it)."""
    text = re.sub(r"#[^\n]*", "", VALUES.read_text(encoding="utf-8-sig"))
    assert "income" not in text and text.count(f"value = {pw.PROMOTION_LITERACY} multiply") == 2


def test_the_peasants_literacy_comes_from_the_built_pop_type(literate):
    saved, crops = literate
    text = (MOD / "in_game/common/pop_types/pp_pop_adjustments.txt").read_text(encoding="utf-8-sig")
    block = text[text.index("REPLACE:peasants"):]
    assert saved == -float(re.search(r"local_peasants_food_consumption = (-[\d.]+)", block)[1]) > 0
    assert crops == float(re.search(r"local_wheat_output_modifier = ([\d.]+)", block)[1]) > 0


def test_a_level_there_a_cut_and_control_move_the_score_as_they_move_the_payback(ev, data):
    late = {g: p * 0.25 for g, p in data[3].items()}
    name = "pp_village_school"
    base = _score(ev, name, _ctx(late, control=0.6))
    assert 0 < _score(ev, name, _ctx(late, control=0.5)) < base < _score(ev, name, _ctx(late, control=0.7))
    assert _score(ev, name, _ctx(late, control=0.6, school=4)) == pytest.approx(base / 2)   # +25 % a level standing
    assert _score(ev, name, _ctx(late, control=0.6, school=4, cut=0.5)) == pytest.approx(base)   # an estate pays half


def test_a_school_that_pays_skips_the_upkeep_limit_one_for_literacy_alone_does_not():
    """The engine opens no new building without goods above 15 % building upkeep (ai_ignore_maintenance skips that): the
    literacy part of the weight waits for the owner's money instead, the payback part, last and outside it, does not."""
    text = (MOD / "in_game/common/building_types/pp_school_buildings.txt").read_text(encoding="utf-8-sig")
    code = re.sub(r"#[^\n]*", "", text)
    village, trade = code.split("pp_trade_school = {")
    assert "ai_ignore_maintenance = yes" in village and "ai_ignore_maintenance" not in trade
    weight = village[village.index("ai_construct_weight"):]
    order = [weight.index(x) for x in ("pp_village_school_ai_weight", "pp_capital_education_weight",
                                       "multiply = pp_village_school_budget",
                                       "add = pp_promotion_level_weight_pp_village_school")]
    assert order == sorted(order)


def test_the_old_promotion_push_is_gone_from_the_income_divided_weights():
    text = (MOD / "in_game/common/script_values/pp_school_values.txt").read_text(encoding="utf-8-sig")
    code = re.sub(r"#[^\n]*", "", text)
    assert "promotion" not in code and "surplus_laborer_jobs" not in code
