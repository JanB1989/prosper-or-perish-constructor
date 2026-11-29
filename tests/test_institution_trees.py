"""No economy in the institution-free advance trees from the second age on (institution_trees.py, Jan 2026-11-29)."""
from __future__ import annotations

from collections import defaultdict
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
def before(vanilla: Path) -> dict[str, st.Advance]:
    return st.effective_advances(vanilla, MOD, skip=(it.OUTPUT_NAME,), mod_last=True)


@pytest.fixture(scope="module")
def after(vanilla: Path) -> dict[str, st.Advance]:
    return st.effective_advances(vanilla, MOD, skip=(), mod_last=True)   # every file, the ladder's too


def test_the_file_touches_no_first_age_advance(vanilla: Path, before: dict[str, st.Advance]) -> None:
    """The starting technology ladder writes the first age and must have the last word there; this file sorts after
    it and stays out of that age."""
    result = it.plan(it.load_config(REPO), vanilla, MOD)
    assert not [key for key in result.blocks if before[key].age == it.FIRST_AGE]
    ladder = set(st.output_blocks(MOD))
    assert not ladder & set(result.blocks)


def test_the_file_is_current(vanilla: Path) -> None:
    result = it.apply(REPO, PROJECT, MOD, vanilla, write=False)
    assert not result.changed, "run uv run ppc institution-trees apply"


def test_every_free_advance_from_the_second_age_is_listed_once(config: it.Config, before: dict[str, st.Advance]) -> None:
    free = it.free_advances(before)
    assert not set(config.moves) & config.keep
    assert free == set(config.moves) | config.keep


def test_the_free_trees_carry_no_economy(config: it.Config, after: dict[str, st.Advance]) -> None:
    """The rule itself: what is left without an institution improves no output, trade, tax, building, food, control or
    literacy."""
    free = it.free_advances(after)
    assert free == config.keep
    offenders = {key: config.economy_of(after[key]) for key in sorted(free) if config.economy_of(after[key])}
    assert not offenders


def test_moved_advances_hang_under_an_institution_root_of_their_age(config: it.Config, after: dict[str, st.Advance]) -> None:
    roots = it.institution_roots(after)
    gate = st.gate_classes(after)
    for key, target in config.moves.items():
        assert after[key].requires == [target], key
        assert target in roots and after[target].age == after[key].age, key
        assert gate[key] in ("institution", "institution_or_geo"), (key, gate[key])


def test_only_the_requires_of_a_block_change(vanilla: Path, before: dict[str, st.Advance], after: dict[str, st.Advance]) -> None:
    result = it.plan(it.load_config(REPO), vanilla, MOD)
    assert not result.problems

    def without_requires(adv: st.Advance) -> list[str]:
        return [st._flat(s) if s.is_block else f"{s.key} {s.op} {s.value}" for s in adv.body if s.key not in ("requires", "depth")]

    for key in result.blocks:
        assert without_requires(after[key]) == without_requires(before[key]), key


def test_the_file_defines_every_constant_its_blocks_use(vanilla: Path) -> None:
    """An ``@name`` is a constant of the file that defines it. A block copied here must find it here: in game the
    re-attached fort limit advance logged "Failed to find a valid event target link '@fort_limit_modifier_increase'"
    and lost its value (2026-11-29)."""
    import re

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


def test_every_other_advance_is_as_reachable_as_before(vanilla: Path, before: dict[str, st.Advance],
                                                        after: dict[str, st.Advance]) -> None:
    """An advance that required a moved one hangs under that advance's nearest kept ancestor: its gate (free, an
    institution, a country) is what it was. Only the moved advances changed, and the few the RGO cost redirects own,
    which stay under a moved advance, with what hangs below them."""
    result = it.plan(it.load_config(REPO), vanilla, MOD)
    children: dict[str, list[str]] = defaultdict(list)
    for key, adv in after.items():
        for parent in adv.requires:
            children[parent].append(key)
    allowed = set(result.moved)
    stack = [key for key, _parent in result.left_under]
    while stack:
        key = stack.pop()
        if key not in allowed:
            allowed.add(key)
            stack.extend(children.get(key, []))
    gate_before, gate_after = st.gate_classes(before), st.gate_classes(after)
    changed = {key for key in before if gate_before.get(key) != gate_after.get(key)}
    assert changed <= allowed, sorted(changed - allowed)[:20]
    assert len(result.left_under) <= 10, result.left_under
