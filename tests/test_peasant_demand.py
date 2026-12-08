"""Peasants buy less of every good (src/prosper_or_perish_constructor/peasant_demand.py)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from eu5gameparser.domain.eu5 import load_eu5_data

from prosper_or_perish_constructor import peasant_demand, pop_demand

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / peasant_demand.MOD_FOLDER
_LONG_NUMBER = re.compile(r"(?<![\w.])-?\d+\.\d{6,}(?![\w.])")


@pytest.fixture(scope="module")
def goods() -> list[peasant_demand.Good]:
    return peasant_demand.plan(REPO, PROJECT)


def test_file_is_current() -> None:
    _, changed = peasant_demand.apply(REPO, PROJECT, write=False)
    assert not changed, "run uv run ppc peasant-demand apply"


def test_the_compiled_mod_multiplies_every_good_peasants_buy(goods: list[peasant_demand.Good]) -> None:
    """What the parser reads from the mod: a peasants multiplier of 1 - cut on every good with peasant demand,
    the goods with a peasants line of their own included."""
    cut = peasant_demand.load_cut(PROJECT)
    assert 0 < cut < 1 and len(goods) >= 10
    # since 2026-12-08 only the goods the pop demand table keeps (staple foods); its `set` goods carry the cut in the table
    owned = pop_demand.owned_goods(REPO)
    assert {"wheat", "millet", "rice", "fish"} <= {g.name for g in goods} and not owned & {g.name for g in goods}
    data = load_eu5_data(profile="constructor", load_order_path=REPO / "constructor.load_order.toml")
    now = {row["name"]: json.loads(row["demand_multiply"] or "{}") for row in data.goods.select("name", "demand_multiply").to_dicts()}
    for good in goods:
        assert now[good.name].get("peasants") == pytest.approx(1 - cut), good.name


def test_the_table_carries_the_cut_for_its_goods() -> None:
    """The seed folded the cut into the `set` goods' peasant values (a sized table decides it per good): no `set` good is
    cut a second time here."""
    text = (MOD / peasant_demand.OUTPUT).read_text(encoding="utf-8-sig")
    assert not [g for g in pop_demand.owned_goods(REPO) if f"TRY_INJECT:{g} " in text]


def test_no_script_number_has_more_than_five_decimals() -> None:
    """The game silently drops a number with more than five decimals (tested in game 2026-11-30: the first version of
    the peasant demand file, seven decimals, did nothing and wrote no log line). Any number anywhere on a line counts,
    also inside a list."""
    bad = []
    for path in sorted(p for suffix in ("*.txt", "*.gui") for p in MOD.rglob(suffix)):
        if "gfx" in path.relative_to(MOD).parts:  # map object coordinates, another reader (vanilla writes six there)
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            if _LONG_NUMBER.search(line.split("#", 1)[0]):
                bad.append(f"{path.relative_to(REPO)}:{number}: {line.strip()[:80]}")
    assert not bad, "\n".join(bad[:20])
