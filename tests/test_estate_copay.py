"""Estate co-payment (estate_copay.py, config/estate_copay.toml): the groups, the cuts and what the build carries."""

from __future__ import annotations

import csv
import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import estate_copay as ec

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"


@pytest.fixture(scope="module")
def config() -> ec.Config:
    return ec.load_config(REPO, PROJECT)


def _mod_text(relative: Path) -> str:
    return (MOD / relative).read_text(encoding="utf-8-sig")


def test_every_group_has_a_payer_and_a_name(config):
    for group in config.groups:
        assert group.estate in ec.ESTATES, group.key
        assert group.name, group.key


def test_cuts_on_one_group_never_exceed_the_cap(config):
    # load_config raises when they do; this states the rule and checks the numbers it worked with
    for group in config.groups:
        worst: dict[str, float] = {}
        for tool in config.tools:
            cut = dict(tool.cuts).get(group.key, 0.0)
            assert 0.0 <= cut <= config.max_cut
            axis = tool.axis or tool.key
            worst[axis] = max(worst.get(axis, 0.0), cut)
        assert sum(worst.values()) <= config.max_cut + 1e-9, group.key


def test_the_two_sides_of_a_societal_value_share_an_axis(config):
    sides: dict[str, set[str]] = {}
    for tool in config.tools:
        if tool.societal:
            sides.setdefault(tool.societal[0], set()).add(tool.societal[1])
            assert tool.axis == tool.societal[0]
    for value, found in sides.items():
        assert found <= {"left", "right"}, value


def test_group_price_keys_keep_each_buildings_gold():
    """A grouped building is charged on its group's key; that key holds the same gold as the key it replaced."""
    from prosper_or_perish_constructor import construction_plan as cp
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    prices = cp._database(MOD, vanilla_root(REPO, PROJECT), ec.PRICES)
    changed = 0
    for path in ec._mod_building_files(MOD):
        for new, old in re.findall(r"price\s*=\s*(pp_cg_\w+_price)\s*# estate_copay was (\S+)", path.read_text(encoding="utf-8-sig")):
            assert ec._gold_only(prices[new][0]) == pytest.approx(ec._gold_only(prices[old][0])), (path.name, new, old)
            changed += 1
    assert changed > 100


def test_every_group_key_has_a_cut_reader_and_a_name():
    keys = re.findall(r"^(pp_cg_\w+_price)\s*=", _mod_text(ec.PRICE_FILE), re.M)
    assert keys
    values = _mod_text(ec.VALUE_FILE)
    triggers = _mod_text(ec.TRIGGER_FILE)
    loc = _mod_text(ec.LOC_FILE)
    for key in keys:
        stem = key.removesuffix("_price")
        assert f"pp_cg_cut_{stem} = " in values, key
        assert f"pp_cg_on_{stem} = " in triggers, key
        assert f"MODIFIER_TYPE_NAME_{key}_cost_modifier:" in loc, key


def test_cut_lines_only_name_group_keys(config):
    keys = set(re.findall(r"^(pp_cg_\w+_price)\s*=", _mod_text(ec.PRICE_FILE), re.M))
    auto = _mod_text(ec.AUTO_FILE)
    used = set(re.findall(r"(pp_cg_\w+_price)_cost_modifier\s*=\s*-[0-9.]+", auto))
    assert used and used <= keys
    for tool in config.tools:
        if not tool.privilege and tool.cuts:
            for estate in config.payers(tool):  # one modifier per estate that pays part of the tool's cuts
                key = ec.auto_key(tool, estate, config)
                assert f"{key} = {{" in auto, key
                assert f"AUTO_MODIFIER_NAME_{key}:" in _mod_text(ec.LOC_FILE), key


def test_nothing_runs_on_a_schedule_and_no_gold_is_created():
    actions = _mod_text(ec.ON_ACTION_FILE)
    assert "on_building_construction_started" in actions
    assert not re.search(r"\b(monthly|yearly|daily|pulse|on_game_start)\b", actions.split("\n", 1)[1])
    effects = _mod_text(ec.EFFECT_FILE)
    # the estate's share leaves its purse; what it cannot cover leaves the owner's
    assert effects.count("multiply = -1") == len(ec.ESTATES)
    assert effects.count("subtract = $AMOUNT$") == len(ec.ESTATES)
    assert "add_gold = {" in effects and "add_gold_to_estate" in effects
    # what the crown pays on top is counted, so a run shows how often a cut ran ahead of the purse
    for estate in ec.ESTATES:
        assert f"name = pp_cp_topup_{estate}" in effects
    assert '"$' not in effects and "$\"" not in effects  # no argument inside a quoted value


def test_estates_build_again_what_the_mod_leaves_open():
    """2026-12-13 (Jan): the co-payment closes nothing; no production building is open to estates (building_shutdown)."""
    for path in sorted((MOD / "in_game/common/building_types").glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        assert "forbidden_for_estates = yes # estate_copay" not in text, path.name
    assert "forbidden_for_estates" not in _mod_text(ec.BUILDING_FILE)
    assert "forbidden_for_estates = yes # building_shutdown" in (MOD / "in_game/common/building_types/zz_pp_iron_mine.txt").read_text(encoding="utf-8-sig")


def test_a_cut_is_in_the_price_only_as_far_as_its_estate_stands_behind_it(config):
    """Every price cut is scaled by its payer's factor: satisfaction x purse, both 0..1."""
    values = _mod_text(ec.VALUE_FILE)
    for estate in ec.ESTATES:
        block = re.search(rf"^pp_cp_{estate}_factor = \{{.*?^\}}", values, re.S | re.M).group(0)
        assert f'"estate_satisfaction:{estate}_estate"' in block
        assert f"value = pp_cp_{estate}_gold" in block and block.count("max = 1") == 2
        # the purse is full at the months of taxable income from which the engine lets the estate build on its own
        assert f'"estate(estate_type:{estate}_estate).estate_taxable_income"' in block and "multiply = 12" in block
    auto = _mod_text(ec.AUTO_FILE)
    blocks = re.findall(r"^(pp_cg_\w+) = \{(.*?)^\}", auto, re.S | re.M)
    assert len(blocks) >= len(config.tools)
    for key, body in blocks:
        scale = re.search(r"scales_with = (pp_cg_scale_\w+)", body)
        assert scale, key
        line = re.search(rf"^{scale.group(1)} = \{{[^\n]*\}}", values, re.M).group(0)
        assert re.search(r"= pp_cp_(nobles|clergy|burghers|peasants)_share \}", line), line
    assert config.satisfaction_zero < config.satisfaction_full <= 0.5  # the AI holds its estates at 0.5
    assert config.purse_full > config.reserve


def test_the_cuts_read_the_factor_the_monthly_refresh_kept(config):
    """2026-12-17 (Jan): the engine re-evaluates every auto modifier at every country modifier rebuild (about three a
    month per country), so the factor (satisfaction, purse, taxable income) is worked out once a month in the existing
    stored-food refresh and kept as a country variable (+100: a variable at 0 reads as unset). Before the first refresh
    the cut reads the live factor. No auto modifier and no scale reads the live factor any more."""
    values = _mod_text(ec.VALUE_FILE)
    auto = _mod_text(ec.AUTO_FILE)
    effects = _mod_text(ec.EFFECT_FILE)
    refresh = re.search(rf"^{ec.REFRESH_EFFECT} = \{{.*?^\}}", effects, re.S | re.M).group(0)
    for estate in ec.ESTATES:
        var = ec.share_var(estate)
        assert (f"set_variable = {{ name = {var} value = {{ value = pp_cp_{estate}_factor add = {ec.SHARE_OFFSET} }} }}"
                in refresh), estate
        share = re.search(rf"^{ec.share_value(estate)} = \{{.*?^\}}", values, re.S | re.M).group(0)
        assert f"limit = {{ has_variable = {var} }}" in share and f"value = var:{var}" in share
        assert f"subtract = {ec.SHARE_OFFSET}" in share
        assert re.search(rf"else = \{{\s*value = pp_cp_{estate}_factor\s*\}}", share), share
        assert f"pp_cp_{estate}_factor" not in auto
    # the scales read the share only: the live factor is read by the share's fallback, the refresh and the hover alone
    for line in re.findall(r"^pp_cg_scale_\w+ = \{[^\n]*\}", values, re.M):
        assert "_factor" not in line, line
    # both monthly country refreshes (AI and played country) keep the shares; no pulse of its own
    hook = (MOD / ec.REFRESH_HOOK_FILE).read_text(encoding="utf-8-sig")
    for name in ec.REFRESH_HOOKS:
        body = re.search(rf"^{name} = \{{.*?^\}}", hook, re.S | re.M).group(0)
        assert f"{ec.REFRESH_EFFECT} = yes" in body, name
    assert hook.count(f"{ec.REFRESH_EFFECT} = yes") == len(ec.REFRESH_HOOKS)
    assert ec.REFRESH_EFFECT not in _mod_text(ec.ON_ACTION_FILE)


def test_a_second_payer_pays_only_its_own_part(config):
    sides = config.side_payers()
    assert sides == {"food_stores": "peasants"}
    values, effects = _mod_text(ec.VALUE_FILE), _mod_text(ec.EFFECT_FILE)
    for group, estate in sides.items():
        part = re.search(rf"^pp_cg_part_{group}_{estate} = \{{.*?^\}}", values, re.S | re.M).group(0)
        tools = [tool for tool in config.tools if tool.payer == estate and group in dict(tool.cuts)]
        assert part.count("add = {") == len(tools) >= 1
        assert f"pp_cg_in_{group} = " in _mod_text(ec.TRIGGER_FILE)
        owner = config.estate_of(group)
        pay = re.search(rf"^pp_cp_pay_{owner} = \{{.*?^\}}", effects, re.S | re.M).group(0)
        # the side payer's part is capped by the cut in force and taken off what the group's own estate pays
        assert f"pp_cp_take_{estate} = {{ AMOUNT = scope:pp_cp_side_{estate} }}" in pay
        assert f"subtract = scope:pp_cp_side_{estate}" in pay
        assert "max = scope:pp_cp_cut_now" in re.search(rf"^pp_cp_side_cut_{estate} = \{{.*?^\}}", values, re.S | re.M).group(0)


def _groups() -> list[dict[str, str]]:
    with (REPO / "artifacts/data/estate_copay/groups.csv").open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_the_score_term_stands_only_on_goods_producers(config):
    """The builder scores a producer below the profit margin stop at zero before any script term, so a term on a
    producer re-orders buildings that pay; on a building without goods output nothing would hold it back. The term is
    the payback weight (tests/test_payback_weight.py): a cut shortens the payback, so no tool has a weight of its own.
    The one exception are the groups in ``payback_groups`` (land improvements): their term is the food worth alone,
    which is nothing at a full province store, and their levels are capped by the land."""
    assert config.payback
    values = _mod_text(ec.VALUE_FILE)
    assert "pp_cg_weight" not in values
    rows = {row["building"]: row for row in _groups()}
    names = [m.group(1) for path in (MOD / ec.BUILDING_TYPES_RELATIVE).glob("*.txt")
             for m in re.finditer(r"add = pp_pb_(\w+)", path.read_text(encoding="utf-8-sig"))]
    assert len(names) > 200 and len(names) == len(set(names))
    assert config.payback_groups == {"land_works"}
    for name in names:
        assert rows[name]["good"] or rows[name]["group"] in config.payback_groups, name
    values_pb = _mod_text(Path("in_game/common/script_values/pp_payback_weight.txt"))
    for name in (n for n in names if not rows[n]["good"]):
        block = values_pb[values_pb.index(f"pp_pb_{name} = {{"):]
        block = block[: block.index("\n}\n")]
        assert "pp_pb_now_" not in block and "multiply = pp_pb_food_worth" in block, name
    schools = _mod_text(Path("in_game/common/building_types/pp_school_buildings.txt"))
    society = schools[schools.index("pp_academy_of_sciences = {"):]
    society = society[: society.index("\n}\n")]
    assert "pp_pb_" not in society and "pp_cg_weight" not in society  # its own weight is zero until the treasury covers the next level
    for name in config.no_weight:
        assert rows[name]["group"]  # it still gets the price cut


def test_the_labour_yards_have_the_term_on_their_own_price(config):
    """Producers of no group: the term all the same, no estate pays a part, so their price key stays their own."""
    values = _mod_text(Path("in_game/common/script_values/pp_payback_weight.txt"))
    buildings = "".join(p.read_text(encoding="utf-8-sig") for p in sorted((MOD / ec.BUILDING_TYPES_RELATIVE).glob("*.txt")))
    assert set(config.payback_alone) == {"hired_labor_yard", "rural_daywork_yard", "slave_labor_yard"}
    for name in config.payback_alone:
        block = values[values.index(f"\npp_pb_{name} = {{"):]
        block = block[: block.index("\n}\n")]
        assert "pp_cg_cut_" not in block and f"add = pp_pb_now_{name}" in block, name
        assert buildings.count(f"add = pp_pb_{name}\n") == 1, name
        assert not any(row["building"] == name and row["group"] for row in _groups()), name


def test_a_law_policy_is_named_without_a_prefix(config):
    """In game 2026-12-13: ``has_policy = policy:nobles_mining_law`` is an invalid database object, and a trigger the
    game cannot resolve reads true for every country (London, Prague, Paris, Venice and Kyoto all held the cut). The
    policies of a law are named bare, as vanilla names them."""
    for relative in (ec.AUTO_FILE, ec.VALUE_FILE):
        assert "has_policy = policy:" not in _mod_text(relative), relative
    for tool in config.tools:
        assert "has_policy = policy:" not in tool.condition, tool.key


def test_the_score_term_is_gone_in_a_normal_or_glutted_market(config):
    """Run f8dec246: with the factor as plain price / default price the term kept half its size while mine goods sold at
    half their default price, and the world built twice the mines. The factor is 0 up to the zero point."""
    assert config.price_zero >= 0.6
    assert config.price_full > config.price_zero
    slope = 1.0 / (config.price_full - config.price_zero)
    for ratio, low, high in ((0.5, 0.0, 0.0), (0.6, 0.0, 0.0), (1.0, 1.0, 1.0), (3.0, 2.0, 2.0)):
        factor = min(2.0, max(0.0, (ratio - config.price_zero) * slope))
        assert low - 1e-9 <= factor <= high + 1e-9, ratio


def test_the_pass_writes_no_weight_it_hands_its_terms_over(config):
    """2026-12-14: the payback term stood twice on 123 producers after a finalize on finalized output. The pass no longer
    edits ai_construct_weight at all; construct_weight.py writes and checks it (tests/test_construct_weight.py)."""
    code = (Path(ec.__file__)).read_text(encoding="utf-8")
    assert "ai_construct_weight = {" not in code and "__weight__" not in code
    found = ec.Plan(assigned={"mine": ("mines", "k"), "school": ("schools", "k2")}, keys={}, group_keys={}, skipped={},
                    ungrouped=[], obsolete={}, open_to_estates=[], rows=[{"building": "mine", "good": "iron"},
                                                                          {"building": "school", "good": ""}])
    assert ec.weight_terms(found, set(), payback={"mine": ("mines", "k", 1.0, "iron")}) == {"mine": "pp_pb_mine"}
    assert all(key != "__weight__" for lines in ec.building_lines(found).values() for key, _ in lines)
