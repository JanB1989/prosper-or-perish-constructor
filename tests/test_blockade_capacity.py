"""Blockade capacity x10 for every non-levy ship (src/prosper_or_perish_constructor/blockade_capacity.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

from prosper_or_perish_constructor import blockade_capacity

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"


@pytest.fixture(scope="module")
def ships() -> list[blockade_capacity.Ship]:
    return blockade_capacity.plan(REPO, PROJECT)


def test_unit_type_file_is_current() -> None:
    _, changed = blockade_capacity.apply(REPO, PROJECT, write=False)
    assert not changed, "run uv run ppc blockade apply"


def test_a_heavy_ship_blockades_twice_a_light_one_and_four_times_a_galley(ships: list[blockade_capacity.Ship]) -> None:
    """Jan, 2026-12-22: heavy ships most, light ships quite a bit less, galleys least, in every age."""
    by_unit = {s.unit: s.new for s in ships}
    for age in ("1_traditions", "2_renaissance", "3_discovery", "4_reformation", "5_absolutism", "6_revolutions"):
        galley, light, heavy = (by_unit[f"n_age_{age}_{kind}"] for kind in ("galley", "light_ship", "heavy_ship"))
        assert light == pytest.approx(2 * galley) and heavy == pytest.approx(2 * light), age


def test_no_galley_is_labelled_newer_than_the_age_before_the_pinnace(ships: list[blockade_capacity.Ship]) -> None:
    """The AI orders galleys until its best light ship is of a newer age than its best galley (AI recruiter)."""
    labels = {s.unit: s.age for s in ships if s.age}
    assert set(labels.values()) == {"age_3_discovery"}
    assert {"n_galleass", "n_xebec", "n_archipelago_frigate"} <= set(labels)
    assert {s.category for s in ships if s.age} == {"navy_galley"}
    from prosper_or_perish_constructor import ship_build_price, ship_upkeep

    for plan in (ship_build_price.plan, ship_upkeep.plan):  # the engine doubles prices by the label, so the passes read it
        assert not [s.unit for s in plan(REPO, PROJECT) if s.category == "navy_galley" and s.age_index > 2]


def test_non_levy_ships_scaled_levy_ships_kept(ships: list[blockade_capacity.Ship]) -> None:
    scale = blockade_capacity.factors(PROJECT)
    assert len(ships) > 30
    by_unit = {s.unit: s for s in ships}
    assert by_unit["n_age_1_traditions_galley"].new == pytest.approx(0.1 * scale["navy_galley"])
    assert by_unit["n_traditional_galley"].new == pytest.approx(0.1 * scale["navy_galley"])  # copy_from resolved
    assert not [s.unit for s in ships if not s.levy and s.new != pytest.approx(s.vanilla * scale[s.category])]
    assert not [s.unit for s in ships if s.levy and s.new != s.vanilla]
