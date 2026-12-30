"""No economy outside the institution trees from the second age on (institution_trees.py, Jan 2026-11-29)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import institution_trees as it
from prosper_or_perish_constructor import start_technology as st

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"


@pytest.fixture(scope="module")
def vanilla() -> Path:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return vanilla_root(REPO, PROJECT)


@pytest.fixture(scope="module")
def config() -> it.Config:
    return it.load_config(REPO)


@pytest.fixture(scope="module")
def info(vanilla: Path) -> it.Buildings:
    return it.buildings(vanilla, MOD)


@pytest.fixture(scope="module")
def result(config: it.Config, vanilla: Path) -> it.Plan:
    plan = it.plan(config, vanilla, MOD)
    assert not plan.problems, plan.problems
    return plan


@pytest.fixture(scope="module")
def before(vanilla: Path) -> dict[str, st.Advance]:
    return st.without_dead_lines(st.effective_advances(vanilla, MOD, skip=(it.OUTPUT_NAME,), mod_last=True), vanilla, MOD)


@pytest.fixture(scope="module")
def after(vanilla: Path) -> dict[str, st.Advance]:
    return st.effective_advances(vanilla, MOD, skip=(), mod_last=True)   # every file, the ladder's too


def test_the_file_is_current(vanilla: Path) -> None:
    current = it.apply(REPO, PROJECT, MOD, vanilla, write=False)
    assert not current.changed, "run uv run ppc institution-trees apply"


def test_the_file_touches_no_first_age_advance(result: it.Plan, before: dict[str, st.Advance]) -> None:
    """The starting technology ladder writes the first age and must have the last word there; this file sorts after
    it and stays out of that age."""
    assert not [key for key in result.blocks if before[key].age == it.FIRST_AGE]
    assert not set(st.output_blocks(MOD)) & set(result.blocks)


def test_every_free_general_advance_from_the_second_age_is_listed_once(config: it.Config, before: dict[str, st.Advance]) -> None:
    free = it.free_advances(before)
    assert not set(config.moves) & config.keep
    assert not set(config.free_economy) & (set(config.moves) | config.keep)
    assert free == set(config.moves) | config.keep | set(config.free_economy)


def test_no_advance_outside_an_institution_carries_economy(config: it.Config, info: it.Buildings,
                                                          after: dict[str, st.Advance]) -> None:
    """The rule itself, on the tree the game loads: from the second age on, what needs no institution improves no
    output, trade, tax, money, building, food, people, control, literacy, town right or road. The general advances
    and the country, culture, religion and government advances alike."""
    free, specific = it.outside_institutions(after)
    assert free == config.keep | set(config.free_economy)
    offenders = {key: config.economy_of(after[key], info) for key in sorted((free | specific) - set(config.free_economy))
                 if config.economy_of(after[key], info)}
    assert not offenders, dict(list(offenders.items())[:10])


def test_free_economy_exceptions_hang_under_their_parent(config: it.Config, result: it.Plan,
                                                        after: dict[str, st.Advance]) -> None:
    """Jan's exceptions (2026-12-03): the Rotherham plough keeps its food relief in the free tree, four steps down under
    Crown Power, so every region gets it about 1750-1765 (behind the Enlightenment it never reached Asia). Each stays
    outside every institution, hangs under exactly its named parent and keeps its economy."""
    assert config.free_economy == {"rotherham_plough": "crown_power_advance_revolutions", **AGE_FARMING_ROOTS,
                                   "pp_poor_relief_advance": "surgery_advance"}  # the Alms Kitchen (2026-12-09)
    inside = it.inside_institutions(after)
    for key, parent in config.free_economy.items():
        assert result.free_economy[key] == parent
        assert after[key].requires == [parent], key
        assert key not in inside and parent not in inside, key
        assert after[key].age == after[parent].age, key
    plough = " ".join(st._flat(s) for s in after["rotherham_plough"].body)
    assert "global_peasants_food_consumption" in plough


# Early food set 2 (2026-12-04, Jan): one farming advance per age from the third on, at the start of the free tree
# (directly under the age's free root, the Public Health advance), with the top plain AI weight of the mod.
AGE_FARMING_ROOTS = {
    "pp_double_cropping_advance": "surgery_advance",
    "pp_green_manuring_advance": "pharmacology_advance",
    "pp_agricultural_manuals_advance": "sanitation_advance",
    "pp_selective_breeding_advance": "vaccination_advance",
}
AGE_FARMING = {   # advance -> (age, global_peasants_food_consumption)
    # 2026-12-05 (food test set F2, fitted on the class simulator): was -0.05 / -0.05 / -0.06 / -0.06
    "pp_double_cropping_advance": ("age_3_discovery", -0.013),
    "pp_green_manuring_advance": ("age_4_reformation", -0.013),
    "pp_agricultural_manuals_advance": ("age_5_absolutism", -0.015),
    "pp_selective_breeding_advance": ("age_6_revolutions", -0.015),
}
FIRST_AGE_PEASANT_FOOD = ("windmills_advance", "efficient_logistics", "more_merchants_age_of_trad", "meritocracy_advance")


def _scalars(adv: st.Advance, key: str) -> list[float]:
    return [float(s.value) for s in adv.body if s.key == key and not s.is_block]


def _peasant_food(adv: st.Advance) -> float:
    return round(sum(_scalars(adv, "global_peasants_food_consumption")), 5)


def test_age_farming_advances_open_each_free_tree_and_give_peasant_food_back(after: dict[str, st.Advance]) -> None:
    """Each of the four sits in its age, directly under that age's free root (vanilla's depth 0 advance outside every
    institution), needs no institution, has no potential or allow (every country may take it), keeps the age's normal
    research cost and carries the AI weight and its peasant food line."""
    inside = it.inside_institutions(after)
    free = it.free_advances(after)
    for key, (age, food) in AGE_FARMING.items():
        adv, root = after[key], after[AGE_FARMING_ROOTS[key]]
        assert adv.age == age, key
        assert adv.requires == [AGE_FARMING_ROOTS[key]], key
        assert root.age == age and not root.requires and st._last_scalar(root.body, "depth") == "0", key
        assert key in free and key not in inside and AGE_FARMING_ROOTS[key] not in inside, key
        assert not {"potential", "allow", "research_cost"} & {s.key for s in adv.body}, key
        weights = [s for s in adv.body if s.key == "ai_weight"]
        assert len(weights) == 1 and st._flat(weights[0]) == "ai_weight = { add = 300 }", key
        assert _peasant_food(adv) == food, key


def test_peasant_food_base_value_and_its_give_backs_add_up() -> None:
    """The country base value (+25 %; +35 % for a few hours of 2026-12-04, Start food set 3) against what the advances
    give back: the four first-age ones 5 % each (windmills, efficient logistics, merchant guilds, meritocracy), the four
    age advances 5 / 5 / 6 / 6 %. A country holding all eight eats 17 % less than the base before every other food
    advance. Food test set F2 (2026-12-05, fitted on the class simulator): base +39 %, the age advances 1.3 / 1.3 /
    1.5 / 1.5 %, so a country holding all eight still eats 13.4 % more than the base."""
    base = MOD / "in_game/common/auto_modifiers/pp_country_base_values.txt"
    text = re.sub(r"#[^\n]*", "", base.read_text(encoding="utf-8-sig"))
    found = re.findall(r"\bglobal_peasants_food_consumption\s*=\s*(-?[\d.]+)", text)
    assert found == ["0.45"]   # 0.39 until the eating set of 2026-12-16
    first = (MOD / "in_game/common/advances/pp_x_peasant_food_advances.txt").read_text(encoding="utf-8-sig")
    back_first = [float(re.search(rf"(?m)^INJECT:{key} = \{{ global_peasants_food_consumption = (-[\d.]+) \}}", first).group(1))
                  for key in FIRST_AGE_PEASANT_FOOD]
    assert back_first == [-0.05] * 4
    back_ages = sum(food for _, food in AGE_FARMING.values())
    assert round(back_ages, 5) == -0.056
    assert round(float(found[0]) + sum(back_first) + back_ages, 5) == 0.194


def test_the_rule_names_what_it_must(config: it.Config, info: it.Buildings, before: dict[str, st.Advance]) -> None:
    """A guard on the rule's reach: these stand for the kinds of economy it has to catch, and for what it leaves."""
    def economy(body: str) -> list[str]:
        return config.economy_of(st.Advance("x", st.parse_statements(body)), info)

    for line in ("global_wheat_output_modifier = 0.1", "global_production_efficiency = 0.05", "tax_income_efficiency = 0.1",
                 "global_merchant_capacity_modifier = 0.1", "global_monthly_food_modifier = 0.1", "global_nobles_max_literacy = 5",
                 "global_monthly_control = 0.001", "mountains_proximity_impact = -0.1", "unlock_road_type = paved_road",
                 "build_paved_road_cost_modifier = -0.1", "unlock_town_rights = royal_market_rights",
                 "unlock_production_method = any_method", "unlock_building = merchants_quarters",
                 "unlock_building = por_feitoria", "global_rural_build_buildings_efficiency = 0.05", "bank_interest = -0.01"):
        assert economy(line), line
    producer = sorted(info.producers)[0]
    assert economy(f"unlock_building = {producer}"), producer
    for line in ("government_size = 1", "country_cabinet_efficiency = 0.1", "discipline = 0.05", "global_manpower_modifier = 0.1",
                 "unlock_building = shipyard", "unlock_building = council_hall", "global_crown_estate_power = 0.1",
                 "diplomatic_capacity = 1", "food_consumption_modifier = -0.1", "global_disease_resistance = 0.05",
                 "unlock_unit = a_something", "fort_limit_modifier = 0.1"):
        assert not economy(line), line


def test_moved_advances_hang_under_an_institution_root_of_their_age(result: it.Plan, after: dict[str, st.Advance]) -> None:
    roots = it.institution_roots(after)
    inside = it.inside_institutions(after)
    assert result.moved_specific and len(result.moved) > len(result.moved_specific)
    for key, target in result.moved.items():
        assert after[key].requires == [target], key
        assert target in roots and after[target].age == after[key].age, key
        assert key in inside, key


def test_only_the_requires_of_a_block_change(result: it.Plan, before: dict[str, st.Advance], after: dict[str, st.Advance]) -> None:
    def without_requires(adv: st.Advance) -> list[str]:
        # an inject that sets its own potential stands alone: the block keeps only the last one (Fertile Lands, 2026-12-16)
        body = [s for i, s in enumerate(adv.body)
                if not (s.key == "potential" and any(later.key == "potential" for later in adv.body[i + 1:]))]
        return [st._flat(s) if s.is_block else f"{s.key} {s.op} {s.value}" for s in body if s.key not in ("requires", "depth")]

    for key in result.blocks:
        assert without_requires(after[key]) == without_requires(before[key]), key


def test_the_file_defines_every_constant_its_blocks_use(vanilla: Path) -> None:
    """An ``@name`` is a constant of the file that defines it. A block copied here must find it here: in game the
    re-attached fort limit advance logged "Failed to find a valid event target link '@fort_limit_modifier_increase'"
    and lost its value (2026-11-29)."""
    text = (MOD / it.OUTPUT).read_text(encoding="utf-8-sig")
    code = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    defined = dict(re.findall(r"(?m)^@(\w+)\s*=\s*(\S+)", code))
    used = set(re.findall(r"=\s*@(\w+)", code))
    assert used and used <= set(defined), used - set(defined)
    origin, clash = it.file_variables(vanilla, MOD)
    assert not clash & used
    assert all(origin[name] == defined[name] for name in used)
    # no other generated advance file copies a block with a constant it does not define
    for name in ("zz_pp_start_technology.txt", "zz_pp_literacy_sources.txt", "zz_a_pp_literacy_sources.txt",
                 "pp_rgo_building_cost_redirects.txt"):
        path = MOD / st.ADVANCES_DIR / name
        if path.is_file():
            other = "\n".join(line.split("#", 1)[0] for line in path.read_text(encoding="utf-8-sig").splitlines())
            missing = set(re.findall(r"=\s*@(\w+)", other)) - set(re.findall(r"(?m)^@(\w+)\s*=", other))
            assert not missing, (name, missing)


def test_redirect_owned_advances_are_gated_by_an_inject_never_replaced(result: it.Plan, before: dict[str, st.Advance],
                                                                       after: dict[str, st.Advance]) -> None:
    """The RGO cost redirects inject into these blocks and sum what they find there. A replace here fed them their own
    numbers back and the two files flipped between builds (2026-11-29): economy there takes the institution's allow by
    an inject, and one that only required a moved advance stays under it."""
    owned = {key for key, adv in before.items()
             if any(name == it.REDIRECTS_FILE for _, _, name in adv.history) or "expand_rgo_" in st.flat_text(adv.body)}
    assert not owned & set(result.blocks)
    assert set(result.gated) <= owned and {key for key, _parent in result.left_under} <= owned
    for key, (mode, institution) in result.gated.items():
        assert mode in ("INJECT", "TRY_INJECT")
        allow = " ".join(st._flat(s) for s in after[key].body if s.key == "allow")
        assert f"has_embraced_institution = institution:{institution}" in allow, key
        assert sum(1 for s in after[key].body if s.key == "allow") == 1, key
    assert len(result.gated) <= 30 and len(result.left_under) <= 15, (len(result.gated), len(result.left_under))


def test_every_other_advance_is_as_reachable_as_before(result: it.Plan, before: dict[str, st.Advance],
                                                        after: dict[str, st.Advance]) -> None:
    """An advance that required a moved one hangs under that advance's nearest kept ancestor: an institution gates it
    exactly if one did before. Only the moved and the gated advances changed, and what hangs below a gated one or
    below one the redirects keep under a moved advance."""
    children: dict[str, list[str]] = {}
    for key, adv in after.items():
        for parent in adv.requires:
            children.setdefault(parent, []).append(key)
    allowed = set(result.moved) | set(result.gated)
    stack = [*result.gated, *(key for key, _parent in result.left_under)]
    while stack:
        key = stack.pop()
        allowed.add(key)
        stack.extend(child for child in children.get(key, []) if child not in allowed)
    inside_before, inside_after = it.inside_institutions(before), it.inside_institutions(after)
    changed = {key for key in before if (key in inside_before) != (key in inside_after)}
    assert changed <= allowed, sorted(changed - allowed)[:20]
    assert not inside_before - inside_after   # nothing left an institution's tree
