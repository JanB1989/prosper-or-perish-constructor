"""Little Ice Age by region and good (2026-12-16, Jan; AGENTS.md "Little Ice Age by Region and Good").

The situation is a same-path copy of vanilla's with each location given its zone's modifier
(``config/little_ice_age.toml``). A game update that changes vanilla's file fails here until it is ported
(``little_ice_age.replacements``), the copy rewritten (``ppc little-ice-age apply``) and the pin recorded
(``ppc little-ice-age pin``).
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


def test_regions_and_climates_exist(game: Path, config: lia.Config) -> None:
    definitions = (game / "in_game/map_data/definitions.txt").read_text(encoding="utf-8-sig")
    regions = set(re.findall(r"\b(\w+)_region\s*=\s*\{", definitions))
    areas = set(re.findall(r"\b(\w+)_area\s*=\s*\{", definitions))
    climates = set()
    for path in (MOD / "in_game/common/climates").glob("*.txt"):
        climates |= set(re.findall(r"^(\w+)\s*=\s*\{", path.read_text(encoding="utf-8-sig"), flags=re.M))
    for zone in config.zones:
        assert set(zone.regions) <= regions, f"{zone.key}: unknown regions {set(zone.regions) - regions}"
        assert set(zone.areas) <= areas, f"{zone.key}: unknown areas {set(zone.areas) - areas}"
        assert set(zone.climates) <= climates, f"{zone.key}: unknown climates {set(zone.climates) - climates}"


def test_goods_exist(game: Path, config: lia.Config) -> None:
    goods = set()
    for path in (game / "in_game/common/goods").glob("*.txt"):
        goods |= set(re.findall(r"^(\w+)\s*=\s*\{", path.read_text(encoding="utf-8-sig"), flags=re.M))
    for zone in config.zones:
        assert set(zone.loss) <= goods, f"{zone.key}: unknown goods {set(zone.loss) - goods}"


def test_lines_are_loss_times_multiplier(config: lia.Config) -> None:
    for zone in config.zones:
        for good, value in zone.lines(config.multiplier):
            m = lia.factor(config.multiplier, zone.key, good)
            assert value == pytest.approx(-zone.loss[good] / 100 * m, abs=0.0006)
            # a zone cuts at most half of a good's output on average over the 70 years: no region lost more
            assert -0.5 <= value / m <= 0.1, f"{zone.key} {good}: {value}"


def test_no_harsh_winters_and_every_zone_applied(config: lia.Config) -> None:
    text = (MOD / lia.SITUATION).read_text(encoding="utf-8-sig")
    # vanilla's blanket food cut is never added; the end only clears it from saves started on vanilla's rule
    assert re.search(r"(?<!remove_location_)modifier = harsh_winters_modifier", text) is None
    for zone in config.zones:
        assert f"modifier = {zone.modifier} " in text, zone.key
        assert f"remove_location_modifier = {zone.modifier}" in text, zone.key


def test_every_line_has_a_measured_multiplier(config: lia.Config) -> None:
    missing = [f"{zone.key} / {good}" for zone in config.zones for good in zone.loss
               if (zone.key, good) not in config.multiplier]
    assert not missing, f"run uv run python tools/little_ice_age_multipliers.py: {missing}"
