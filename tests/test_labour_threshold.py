"""Labour thresholds (labour_threshold.py): every peasant producer of the compiled mod carries the Hired Hands slot,
sized so the median building of its kind breaks even at its group's leave price."""

from __future__ import annotations

from pathlib import Path
import re

import pytest

from prosper_or_perish_constructor import labour_threshold as lt
from prosper_or_perish_constructor.building_footprint import _read, owner_blocks
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"
GOODS = MOD / "in_game" / "common" / "goods"


@pytest.fixture(scope="module")
def config() -> lt.ThresholdConfig:
    return lt.load_config(PROJECT)


@pytest.fixture(scope="module")
def owners():
    if not MOD.is_dir():
        pytest.skip("the mod is not built")
    return owner_blocks(MOD, vanilla_root(REPO, PROJECT))


def _slot(body: str, name: str) -> dict[str, float | str]:
    match = re.search(re.escape(name) + r"\s*=\s*\{(?P<body>[^{}]*)\}", body)
    assert match, f"{name} is not in the compiled mod (run ppc build)"
    pairs = dict(re.findall(r"(\w+)\s*=\s*([\w.]+)", match.group("body")))
    return pairs


def test_the_compiled_mod_has_no_problems(config) -> None:
    if not MOD.is_dir():
        pytest.skip("the mod is not built")
    assert lt.check(REPO, MOD, PROJECT, vanilla_root(REPO, PROJECT)) == []


def test_every_slot_buys_labour_and_is_paid_in_the_dummy_good(config, owners) -> None:
    for key, building in config.buildings.items():
        block = owners.get(key)
        if block is None:
            continue
        slot = _slot(_read(block.path)[block.open + 1: block.close], lt.method_name(config, key))
        labour, paid = lt.amounts(config, building)
        assert float(slot[config.good]) == pytest.approx(labour), key
        assert slot["produced"] == config.paid_in, key
        assert float(slot["output"]) == pytest.approx(paid), key


def test_the_slot_is_neutral_at_the_neutral_price_and_the_median_building_leaves_at_its_groups_price(config) -> None:
    for building in config.buildings.values():
        labour, paid = lt.amounts(config, building)
        assert labour > 0, building.key
        # dummy good at its floor, 1 gold: what the slot costs at the neutral price is what it is paid (rounding aside)
        assert paid - labour * config.neutral_price == pytest.approx(0, abs=0.001), building.key
        # the three-decimal amounts move the leave price a little
        assert lt.leave_price(config, building) == pytest.approx(config.groups[building.group], abs=0.03), building.key
        # a building with half the median profit leaves earlier, one with double later, both above the neutral price
        early, late = lt.leave_price(config, building, building.profit / 2), lt.leave_price(config, building, building.profit * 2)
        assert config.neutral_price < early < config.groups[building.group] < late, building.key


def test_higher_farm_tiers_leave_later(config) -> None:
    tiers = [config.groups[f"tier{n}"] for n in range(4)]
    assert tiers == sorted(tiers) and len(set(tiers)) == 4
    assert config.groups["base"] < config.groups["upgrade"]


def test_the_dummy_good_and_labour_start_and_end_at_the_same_prices() -> None:
    """The slot is neutral through the start of a game only while both goods share default price and floor."""
    def default(name: str) -> float:
        text = "".join(path.read_text(encoding="utf-8-sig", errors="replace") for path in GOODS.glob("*.txt"))
        block = re.search(rf"^{name}\s*=\s*\{{(.*?)^\}}", text, re.MULTILINE | re.DOTALL)
        assert block, name
        return float(re.search(r"default_market_price\s*=\s*([\d.]+)", block.group(1)).group(1))

    if not GOODS.is_dir():
        pytest.skip("the mod is not built")
    assert default("manual_labor") == default("offset")


def test_every_slot_of_a_building_with_a_hired_hands_slot_has_a_name(config, owners) -> None:
    """The slot goes before the last one, so the game's slot names (by position) move with it (2026-12-17, Discord:
    cattle_farm_slot_3 had no name and Hired Hands read "Provisioning")."""
    import re as _re
    game = Path(vanilla_root(REPO, PROJECT))
    # later wins: vanilla, the mod, the mod's replace folder
    folders = [game / "main_menu/localization/english", game / "game/main_menu/localization/english",
               MOD / "main_menu/localization/english", MOD / "main_menu/localization/replace/english"]
    texts = [q.read_text(encoding="utf-8-sig") for f in folders if f.is_dir() for q in sorted(f.glob("*_l_english.yml"))]
    names: dict[str, str] = {}
    for text in texts:
        for m in _re.finditer(r'^\s*([A-Za-z0-9_]+_slot_\d+):\d*\s*"(.*)"', text, _re.MULTILINE):
            names[m.group(1)] = m.group(2)
    checked = 0
    for key in config.buildings:
        block = owners.get(key)
        if block is None or block.mode in ("INJECT", "TRY_INJECT", "INJECT_OR_CREATE"):
            continue
        body = block.path.read_text(encoding="utf-8-sig")[block.open + 1: block.close]
        slots = lt.top_level_slots(body)
        hired = len(slots) - 2
        assert names.get(f"{key}_slot_{hired}") == lt.METHOD_NAME, key
        for i in range(len(slots)):
            assert f"{key}_slot_{i}" in names or i == hired, f"{key}_slot_{i} has no name"
        assert names.get(f"{key}_slot_{hired + 1}") != lt.METHOD_NAME
        checked += 1
    assert checked > 40
