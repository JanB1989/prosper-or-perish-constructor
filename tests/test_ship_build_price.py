"""A ship's build price follows its construction goods (src/prosper_or_perish_constructor/ship_build_price.py)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import ship_build_price

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / ship_build_price.MOD_FOLDER
TEMPLATE = re.compile(r"^n_age_(\d)_\w+?_(galley|light_ship|transport|heavy_ship)$")


@pytest.fixture(scope="module")
def ships() -> list[ship_build_price.Ship]:
    return ship_build_price.plan(REPO, PROJECT)


def test_price_file_is_current() -> None:
    _, changed = ship_build_price.apply(REPO, PROJECT, write=False)
    assert not changed, "run uv run ppc ship-build apply"


def test_every_new_price_has_modifier_type_icon_and_name(ships: list[ship_build_price.Ship]) -> None:
    """The engine logs "Missing modifier type for price" and a missing price name for every price without them."""
    prices = re.findall(r"(?m)^(n_\w+_build) = \{", (MOD / ship_build_price.OUTPUT).read_text(encoding="utf-8-sig"))
    assert len(prices) == sum(1 for s in ships if s.vanilla_entry is None) > 50
    types = (MOD / ship_build_price.MODIFIER_TYPES).read_text(encoding="utf-8-sig")
    icons = (MOD / ship_build_price.MODIFIER_ICONS).read_text(encoding="utf-8-sig")
    loc = (MOD / ship_build_price.LOCALIZATION).read_text(encoding="utf-8-sig")
    assert loc.startswith("l_english:")
    for price in prices:
        unit = price.removesuffix("_build")
        assert re.search(rf"(?m)^{price}_cost_modifier=\{{", types), price
        assert re.search(rf"(?m)^{price}_cost_modifier = \{{", icons), price
        assert f'  {price}: "${unit}$ Build Cost"' in loc, price
        assert f"MODIFIER_TYPE_NAME_{price}_cost_modifier:" in loc and f"MODIFIER_TYPE_DESC_{price}_cost_modifier:" in loc
    # vanilla already defines type, icon and name for the prices it has itself
    assert "n_panokseon" not in types + icons + loc
    text = re.sub(r"\$[^$]*\$|\[[^\]]*\]", "", "".join(re.findall(r'"([^"]*)"', loc)))
    assert not re.search(r"\d", text)  # player-facing text carries no numbers


def test_every_ship_costs_its_share_of_the_first_age_price(ships: list[ship_build_price.Ship]) -> None:
    assert len(ships) > 50
    off = [(s.unit, round(s.new_price, 2), round(s.target, 2)) for s in ships if abs(s.new_price - s.target) > 0.01 * max(1.0, s.target)]
    assert not off


def test_first_age_ships_cost_the_factor_of_vanillas_price(ships: list[ship_build_price.Ship]) -> None:
    first = [s for s in ships if s.unit.startswith(ship_build_price.REFERENCE_PREFIX)]
    assert len(first) == 4
    for ship in first:
        assert ship.new_price == pytest.approx(ship.category_gold * ship_build_price.price_factor(PROJECT)), ship.unit
        assert ship.old_price == ship.category_gold, ship.unit


def test_the_price_no_longer_doubles_every_age(ships: list[ship_build_price.Ship]) -> None:
    by_unit = {s.unit: s for s in ships}
    last = by_unit["n_age_6_revolutions_heavy_ship"]
    assert last.old_price == pytest.approx(6400)
    assert 300 < last.new_price < 540


def test_an_upgrade_is_an_upgrade(ships: list[ship_build_price.Ship]) -> None:
    """A newer generic ship is never dearer per hull point, gun or transport room than the first-age ship of its kind."""
    lines: dict[str, dict[int, ship_build_price.Ship]] = {}
    for ship in ships:
        match = TEMPLATE.match(ship.unit)
        if match:
            lines.setdefault(match.group(2), {})[int(match.group(1))] = ship
    assert set(lines) == {"galley", "light_ship", "transport", "heavy_ship"}
    for kind, tiers in lines.items():
        assert sorted(tiers) == [1, 2, 3, 4, 5, 6], kind
        first = tiers[1]
        for age in range(2, 7):
            ship = tiers[age]
            assert tiers[age - 1].new_price < ship.new_price, (kind, age)  # a better ship still costs more
            for stat, value in ship.stats.items():
                if first.stats.get(stat):
                    assert ship.new_price / value <= first.new_price / first.stats[stat] * 1.001, (kind, age, stat)


def test_age_doubling_define_left_at_vanilla() -> None:
    defines = MOD / "loading_screen" / "common" / "defines"
    for path in defines.glob("*.txt"):
        assert "BASE_SCALE_SHIP_DOUBLE_PER_AGE" not in path.read_text(encoding="utf-8-sig"), path.name


def test_construction_baskets_are_divided_by_the_build_months(ships: list[ship_build_price.Ship]) -> None:
    """The engine takes the basket every month of the build: the whole ship takes what vanilla lists (2026-12-12)."""
    text = (MOD / ship_build_price.CONSTRUCTION_DEMANDS).read_text(encoding="utf-8-sig")
    assert {s.build_months for s in ships if s.category == "navy_heavy_ship"} == {24}
    assert {s.build_months for s in ships if s.category != "navy_heavy_ship"} == {12}
    for ship in ships:
        block = re.search(rf"(?ms)^TRY_REPLACE:{ship.basket_key} = \{{(.*?)^\}}", text)
        assert block, ship.basket_key
        written = {good: float(value) for good, value in re.findall(r"(?m)^\t(\w+) = ([0-9.]+) #", block.group(1))}
        assert set(written) == {good for good, _ in ship.basket}
        for good, amount in ship.basket:
            assert written[good] * ship.build_months == pytest.approx(amount, rel=0.01, abs=0.001), (ship.basket_key, good)
        assert "category = ship_construction" in block.group(1)
