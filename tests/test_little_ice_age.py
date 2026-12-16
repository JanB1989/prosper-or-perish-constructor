"""Little Ice Age per location (2026-12-16, Jan; AGENTS.md "Little Ice Age per Location").

The situation is a same-path copy of vanilla's; its start gives every location its own loss from
``config/little_ice_age_locations.csv`` (tools/little_ice_age_climate.py). A game update that changes vanilla's file
fails here until it is ported (``little_ice_age.replacements``), the copy rewritten (``ppc little-ice-age apply``) and
the pin recorded (``ppc little-ice-age pin``).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor import little_ice_age as lia

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"


@pytest.fixture(scope="module")
def game() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


@pytest.fixture(scope="module")
def config() -> lia.Config:
    return lia.load(ROOT)


def test_vanilla_file_matches_the_pin(game: Path) -> None:
    assert lia.read_pin(ROOT) == lia.current_pin(game), (
        "vanilla's situations/little_ice_age.txt changed: port it, then ppc little-ice-age apply and pin")


def test_generated_files_are_current(game: Path) -> None:
    result = lia.plan(ROOT, game)
    stale = [str(rel) for rel, data in result.generated.items()
             if not (MOD / rel).is_file() or (MOD / rel).read_bytes() != data]
    assert not stale, f"run uv run ppc little-ice-age apply: {stale}"


def test_locations_and_areas_exist(game: Path, config: lia.Config) -> None:
    definitions = (game / "in_game/map_data/definitions.txt").read_text(encoding="utf-8-sig")
    areas = set(re.findall(r"\b(\w+)_area\s*=\s*\{", definitions))
    names = set(re.findall(r"\b(\w+)\b", definitions))
    missing = [loc.tag for loc in config.locations if loc.tag not in names]
    assert not missing, f"locations not in the map: {missing[:10]} (rerun tools/little_ice_age_climate.py)"
    assert set(lia.winter_areas(config)) <= areas


def test_goods_exist_and_have_a_measured_multiplier(game: Path, config: lia.Config) -> None:
    goods = set()
    for path in (game / "in_game/common/goods").glob("*.txt"):
        goods |= set(re.findall(r"^(\w+)\s*=\s*\{", path.read_text(encoding="utf-8-sig"), flags=re.M))
    assert set(config.goods) <= goods
    missing = [g for g in config.goods if g not in config.multiplier]
    assert not missing, f"run uv run python tools/little_ice_age_multipliers.py: {missing}"


def test_lines_take_the_location_loss(config: lia.Config) -> None:
    """Summed over the modifiers a location takes, each good's line is -loss / 100 x the good's multiplier."""
    lines = {name: dict(lia.modifier_lines(config, t, g, m)) for name, t, g, m in lia.modifiers(config)}
    for loc in config.locations[::37]:
        total: dict[str, float] = {}
        for name, size in lia.applied(config, loc):
            for good, value in lines[name].items():
                total[good] = total.get(good, 0.0) + value * size
        for good in config.goods:
            want = -lia.good_loss(config, loc, good) / 100 * config.multiplier[good]
            assert total.get(good, 0.0) == pytest.approx(want, abs=1e-4), (loc.tag, good)


def test_losses_stay_in_the_historical_range(config: lia.Config) -> None:
    # no place lost more than a fifth of its grain or gained more than a tenth on average over the 70 years
    assert all(-10 <= loc.grain <= 20 for loc in config.locations)
    assert all(-0.6 <= lia.good_loss(config, loc, g) / 100 * config.multiplier[g] <= 0.6
               for loc in config.locations for g in config.goods)


def test_no_harsh_winters_and_every_modifier_removed(config: lia.Config) -> None:
    text = (MOD / lia.SITUATION).read_text(encoding="utf-8-sig")
    # vanilla's blanket food cut is never added; the end only clears it from saves started on vanilla's rule
    assert re.search(r"(?<!remove_location_)modifier = harsh_winters_modifier", text) is None
    assert f"{lia.EFFECT} = yes" in text
    for name, *_ in lia.modifiers(config):
        assert f"remove_location_modifier = {name}" in text, name
    assert f"remove_variable ?= {lia.HIT}" in text
