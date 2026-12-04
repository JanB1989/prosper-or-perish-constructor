"""config/level_scaling.toml -> each producer's per-level line on its own good (src/prosper_or_perish_constructor/level_scaling.py)."""

from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from prosper_or_perish_constructor import level_scaling as ls
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
DEFINES = MOD / "loading_screen/common/defines/pp_defines_adjustments.txt"


def test_every_producer_has_an_entry_and_the_mod_is_in_step() -> None:
    result = ls.apply(ROOT, PROJECT, MOD, vanilla_root(ROOT, PROJECT), write=False)
    assert result.problems == []
    assert result.files_changed == 0, "run ppc level-scaling apply (or ppc finalize)"
    assert len(result.written) + len(result.zero) > 200


def test_scores_are_normalised_and_the_group_scale_bounds_every_line() -> None:
    config = ls.load_config(ROOT)
    scores = [entry.score for entry in config.buildings.values()]
    assert max(scores) == 1 and min(scores) == -1, "normalised: the strongest effect each way is exactly 1"
    for name, entry in config.buildings.items():
        number = ls.value(entry, config)
        group = config.groups[config.group_of[entry.good]]
        assert abs(number) <= (group.positive if entry.score > 0 else group.negative), name
        assert number == number.quantize(ls.STEP), name


def test_every_good_is_in_exactly_one_group() -> None:
    config = ls.load_config(ROOT)
    listed = [good for group in config.groups.values() for good in group.goods]
    assert len(listed) == len(set(listed)), "a good in two groups"
    assert {entry.good for entry in config.buildings.values()} <= set(listed)


def test_an_extra_level_never_lowers_what_the_stack_makes() -> None:
    """The last level of a max_stack-deep stack adds (b + 2 k L) of a fresh level; with b = 0.8 it must keep a quarter."""
    for name, group in ls.load_config(ROOT).groups.items():
        assert group.negative * group.max_stack <= ls.MAX_LAST_LEVEL_LOSS, name
        assert group.positive <= ls.MAX_GAIN_PER_LEVEL, name
        assert group.deep_stack <= group.max_stack, name


def test_the_flat_stacking_bonus_is_off() -> None:
    text = DEFINES.read_text(encoding="utf-8-sig")
    assert re.search(r"(?m)^\s*PRODUCTION_EFFIENCY_BONUS_PER_LEVEL = 0\s*$", text)


def test_set_line_replaces_old_lines_and_runs_twice_the_same() -> None:
    body = (
        "\nraw_modifier = {\n    local_iron_output_modifier = 0.01\n    pp_levels_x = 1\n}\n"
        "modifier = {\n    local_iron_output_modifier = 0.035\n    local_copper_output_modifier = 0.2\n}\n"
    )
    once = ls.set_line(body, "iron", "-0.012")
    assert ls.set_line(once, "iron", "-0.012") == once
    assert once.count("local_iron_output_modifier") == 1
    assert "local_iron_output_modifier = -0.012 " + ls.MARK in once
    assert "local_copper_output_modifier = 0.2" in once and "pp_levels_x = 1" in once


def test_zero_removes_the_line_and_a_missing_modifier_is_created() -> None:
    body = "\nmodifier = {\n    local_iron_output_modifier = 0.035\n    local_population_growth = -0.00015\n}\n"
    assert "local_iron_output_modifier" not in ls.set_line(body, "iron", "0")
    created = ls.set_line("\nmax_levels = 1\n", "tools", "0.006")
    assert re.search(r"modifier = \{\n\s+local_tools_output_modifier = 0\.006 ", created)


def test_value_uses_its_groups_scale_of_its_sign() -> None:
    groups = {"mines": ls.Group(Decimal("0.012"), Decimal("0.013"), 9, 25, ("iron",)),
              "crafts": ls.Group(Decimal("0.025"), Decimal("0.03"), 4, 12, ("cloth",))}
    config = ls.Config(groups, frozenset(), {})
    assert ls.value(ls.Entry("iron", Decimal("-0.5"), Decimal("-0.3"), "high"), config) == Decimal("-0.006")
    assert ls.value(ls.Entry("cloth", Decimal("0.5"), Decimal("0.3"), "high"), config) == Decimal("0.015")
