"""Army cost on the regiments (2026-11-29): the manpower buildings take no arms as upkeep, the regiments pay and consume."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "mod" / "pp" / "in_game"
BUILDINGS = ("armory", "training_fields", "barracks", "regimental_camp", "conscription_center")
ARMS = ("firearms", "weaponry", "leather")
VANILLA_GOLD = {"army_heavy_infantry": 0.5, "army_light_infantry": 0.4, "army_heavy_cavalry": 1.5, "army_light_cavalry": 1.0,
                "army_artillery": 2.0, "army_auxiliary": 1.0}
VANILLA_MANPOWER = {"army_heavy_infantry": 0.02, "army_light_infantry": 0.02, "army_heavy_cavalry": 0.04, "army_light_cavalry": 0.04,
                    "army_artillery": 0.04, "army_auxiliary": 0.02}


def _code(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def test_manpower_buildings_take_no_arms_as_upkeep() -> None:
    for building in BUILDINGS:
        blueprint = _code((ROOT / "blueprints" / "accepted" / "buildings" / f"{building}.yml").read_text(encoding="utf-8-sig"))
        method = blueprint[blueprint.index(f"pp_{building}_maintenance = {{"):]
        method = method[: method.index("}")]
        for good in ARMS:
            assert not re.search(rf"\b{good}\s*=", method), f"{building}: {good} belongs on the regiments"
        for good in ("cloth", "paper", "victuals"):
            assert re.search(rf"\b{good}\s*=", method), f"{building}: {good} stays"
        compiled = GAME / "common" / "building_types" / f"zz_pp_{building}.txt"
        if compiled.exists():
            for good in ARMS:
                assert not re.search(rf"^\s*{good}\s*=", _code(compiled.read_text(encoding="utf-8-sig")), re.M), f"compiled {building}: {good}"


def test_regiments_pay_twice_the_gold_and_the_same_manpower() -> None:
    text = _code((GAME / "common" / "prices" / "pp_army_upkeep.txt").read_text(encoding="utf-8-sig"))
    found = dict()
    for name, gold, manpower in re.findall(r"TRY_REPLACE:(army_\w+)_maintenance = \{\s*gold = ([\d.]+)\s*manpower = ([\d.]+)\s*\}", text):
        found[name] = (float(gold), float(manpower))
    assert set(found) == set(VANILLA_GOLD)
    for name, (gold, manpower) in found.items():
        assert gold == 2 * VANILLA_GOLD[name], name
        # Halving the manpower maintenance let the AI raise 40 % more regiments in twenty years (it sizes its army
        # by manpower, not gold): the manpower price stays vanilla's.
        assert manpower == VANILLA_MANPOWER[name], name


def test_regiments_consume_the_arms() -> None:
    text = _code((GAME / "common" / "goods_demand" / "pp_army_maintenance_demands.txt").read_text(encoding="utf-8-sig"))
    blocks = re.findall(r"TRY_REPLACE:(\w+) = \{(.*?)\}", text, re.S)
    assert len(blocks) >= 20
    names = [name for name, _ in blocks]
    assert "infantry_maintenance" in names and "heavy_infantry_maintenance" in names
    for name, body in blocks:
        assert "category = regiment_maintenance" in body, name
    infantry = dict(blocks)["infantry_maintenance"]
    assert re.search(r"firearms = 0\.6\b", infantry) and re.search(r"weaponry = 0\.6\b", infantry) and re.search(r"leather = 0\.36\b", infantry)


def test_ai_keeps_a_larger_manpower_reserve_and_a_small_army_budget() -> None:
    defines = _code((ROOT / "mod" / "pp" / "loading_screen" / "common" / "defines" / "pp_defines_adjustments.txt").read_text(encoding="utf-8-sig"))
    for name, value in (("AI_REQUIRED_MANPOWER_SURPLUS_MARGIN", "0.5"), ("MAXIMUM_MANPOWER_MAXIMUM_VALUE", "0.4"),
                        ("AI_ESSENTIAL_MANPOWER_UTILITY_VALUE", "0.125"), ("AI_DESIRED_ARMY_MANPOWER_RECOVERY_MONTHS", "180"),
                        ("AI_MAINTENANCE_BUDGET_RATIO", "0.05"), ("AI_MAINTENANCE_BUDGET_RATIO_AGE_INCREASE", "0.005")):
        assert re.search(rf"^\s*{name} = {re.escape(value)}\s*$", defines, re.M), name


PORT_UPKEEP = {"dock": {"tar": 0.06, "naval_supplies": 0.025, "tools": 0.03, "lumber": 0.07, "victuals": 0.1},
               "dry_dock": {"tar": 0.125, "naval_supplies": 0.05, "tools": 0.065, "lumber": 0.14, "victuals": 0.2},
               "shipyard": {"tar": 0.25, "naval_supplies": 0.1, "tools": 0.13, "lumber": 0.28, "victuals": 0.4},
               "grand_shipyard": {"tar": 0.5, "naval_supplies": 0.2, "tools": 0.26, "lumber": 0.55, "victuals": 0.8},
               "naval_base": {"tar": 0.95, "naval_supplies": 0.375, "tools": 0.46, "lumber": 1.05, "victuals": 1.25}}


def test_port_buildings_take_a_quarter_of_their_old_upkeep() -> None:
    """Run 9c48e8ee: once armories were cheap the AI's freed upkeep went into Shipyards (the navy's armory: sailors),
    5.6 % of a large European country's income. The port line takes a quarter of its old goods, each tier still
    twice the one below it."""
    for building, goods in PORT_UPKEEP.items():
        blueprint = _code((ROOT / "blueprints" / "accepted" / "buildings" / f"{building}.yml").read_text(encoding="utf-8-sig"))
        method = blueprint[blueprint.index(f"pp_{building}_maintenance = {{"):]
        method = method[: method.index("}")]
        found = {name: float(value) for name, value in re.findall(r"(\w+)\s*=\s*([\d.]+)", method)}
        assert found == goods, building
        compiled = GAME / "common" / "building_types" / f"zz_pp_{building}.txt"
        if compiled.exists():
            text = _code(compiled.read_text(encoding="utf-8-sig"))
            block = text[text.index(f"pp_{building}_maintenance = {{"):]
            block = block[: block.index("}")]
            assert {name: float(value) for name, value in re.findall(r"(\w+)\s*=\s*([\d.]+)", block)} == goods, f"compiled {building}"
    assert PORT_UPKEEP["shipyard"]["tar"] == 2 * PORT_UPKEEP["dry_dock"]["tar"] == PORT_UPKEEP["grand_shipyard"]["tar"] / 2
