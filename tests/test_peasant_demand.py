"""Peasants buy less of every good (src/prosper_or_perish_constructor/peasant_demand.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from eu5gameparser.domain.eu5 import load_eu5_data

from prosper_or_perish_constructor import peasant_demand

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"


@pytest.fixture(scope="module")
def goods() -> list[peasant_demand.Good]:
    return peasant_demand.plan(REPO, PROJECT)


def test_file_is_current() -> None:
    _, changed = peasant_demand.apply(REPO, PROJECT, write=False)
    assert not changed, "run uv run ppc peasant-demand apply"


def test_every_good_peasants_buy_is_cut_by_the_configured_share(goods: list[peasant_demand.Good]) -> None:
    cut = peasant_demand.load_cut(PROJECT)
    assert 0 < cut < 1 and len(goods) > 10
    for good in goods:
        assert good.cut == pytest.approx(good.base * cut, abs=1e-6), good.name


def test_the_compiled_mod_carries_the_cut(goods: list[peasant_demand.Good]) -> None:
    """What the parser reads from the mod (this pass's file included): the `all` line less the pass's peasants line."""
    cut = peasant_demand.load_cut(PROJECT)
    data = load_eu5_data(profile="constructor", load_order_path=REPO / "constructor.load_order.toml")
    now = {row["name"]: json.loads(row["demand_add"] or "{}") for row in data.goods.select("name", "demand_add").to_dicts()}
    for good in goods:
        add = now[good.name]
        assert add["all"] + add["peasants"] == pytest.approx(good.base * (1 - cut), abs=2e-6), good.name
        assert add["all"] + add["peasants"] >= 0, good.name


def test_goods_with_their_own_peasants_line_are_listed_not_cut(goods: list[peasant_demand.Good]) -> None:
    skipped = peasant_demand.skipped(REPO, PROJECT)
    assert skipped and not set(skipped) & {g.name for g in goods}
