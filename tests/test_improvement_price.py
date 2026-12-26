"""Land improvements that cost more where the land is hard to work (improvement_price.py, 2026-12-26)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import improvement_price as ip

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
VALUES = MOD / "in_game/common/script_values"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


@pytest.fixture(scope="module")
def config() -> ip.Config:
    return ip.load_config(PROJECT)


@pytest.fixture(scope="module")
def keys() -> dict[str, tuple[str, ...]]:
    """price key -> the buildings that carry it, from the compiled values."""
    found = {}
    for match in re.finditer(r"(?m)^pp_ip_(\w+) = .*# price of: (.+)$", _read(MOD / ip.VALUE_FILE)):
        found[f"{match[1]}_price"] = tuple(name.strip() for name in match[2].split(","))
    return found


def test_every_building_of_a_family_has_a_price_key_no_other_building_uses(config, keys) -> None:
    """The engine looks the local modifier up by the price key: a key shared with a building outside the family would
    make that one dearer too."""
    assert sorted(b for bs in keys.values() for b in bs) == sorted(config.family_of)
    users: dict[str, set[str]] = {}
    for path in (MOD / "in_game/common/building_types").glob("*.txt"):
        name = ""
        depth = 0
        for line in _read(path).splitlines():
            code = line.split("#", 1)[0]
            head = re.match(r"^(?:[A-Z_]+:)?([A-Za-z0-9_]+)\s*=\s*\{", code) if depth == 0 else None
            if head:
                name = head[1]
            price = re.match(r"^\s*price\s*=\s*(\w+)", code) if depth == 1 else None
            if price:
                users.setdefault(price[1], set()).add(name)
            depth += code.count("{") - code.count("}")
    for key, buildings in keys.items():
        assert users.get(key) == set(buildings), key


def test_the_climates_carry_the_configured_price(config, keys) -> None:
    text = _read(MOD / ip.CLIMATE_FILE)
    for climate, shares in config.climate.items():
        block = re.search(rf"(?ms)^TRY_INJECT:{climate} = \{{(.*?)^\}}", text)
        assert block, climate
        lines = {m[1]: float(m[2]) for m in re.finditer(r"(local_\w+) = (-?[0-9.]+)", block[1])}
        assert lines == {ip.local_modifier(key): shares[config.family_of[bs[0]]] for key, bs in keys.items()
                         if shares.get(config.family_of[bs[0]])}


def test_the_game_knows_every_modifier_and_it_has_a_name(keys) -> None:
    types, icons, loc = _read(MOD / ip.TYPES_FILE), _read(MOD / ip.ICONS_FILE), _read(MOD / ip.LOC_FILE)
    for key in keys:
        name = ip.local_modifier(key)
        assert re.search(rf"(?ms)^{name} = \{{.*?category = location", types), name
        assert f"{name} = {{" in icons
        assert f" MODIFIER_TYPE_NAME_{name}:" in loc and f" MODIFIER_TYPE_DESC_{name}:" in loc


def test_whoever_reads_the_price_reads_the_places_part_too(keys) -> None:
    """The estates' full price, the AI's payback and the Construction Plan would all count on a third of the price."""
    copay, payback = _read(VALUES / "pp_estate_copay.txt"), _read(VALUES / "pp_payback_weight.txt")
    assert f"multiply = {ip.PLAN_VALUE} " in _read(VALUES / "pp_construction_plan.txt")
    plan = "".join(_read(path) for path in VALUES.glob("pp_construction_plan*.txt"))
    for key, buildings in keys.items():
        value = ip.value_name(key)
        assert f"multiply = {value}\n" in copay, key
        for building in buildings:
            assert re.search(rf"(?ms)^pp_pb_{building} = \{{.*?multiply = {value}\n.*?^\}}", payback), building
            assert f"building_type:{building} }} multiply = {value} }}" in _read(MOD / ip.VALUE_FILE), building
            assert re.search(rf"(?ms)^pp_cplan_imp_{building} = \{{.*?multiply = {value}\n.*?^\}}", plan), building


def test_only_the_climates_the_config_names_and_no_place_by_name(config) -> None:
    """Systemic: a class of land, never a region, a country or a location."""
    assert set(config.climate) <= ip.known_climates(MOD, _vanilla())
    assert set(re.findall(r"(?m)^TRY_INJECT:(\w+)", _read(MOD / ip.CLIMATE_FILE))) == set(config.climate)


def test_config_errors_are_caught(tmp_path: Path) -> None:
    bad = tmp_path / "constructor.toml"
    bad.write_text("[worldbuilder.improvement_price.buildings]\na = [\"x\"]\n[worldbuilder.improvement_price.climate]\n"
                   "arid = { b = 1.0 }\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown families"):
        ip.load_config(bad)
    bad.write_text("[worldbuilder.improvement_price.buildings]\na = [\"x\"]\nb = [\"x\"]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="two families"):
        ip.load_config(bad)


def _vanilla() -> Path:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return vanilla_root(ROOT, PROJECT)
