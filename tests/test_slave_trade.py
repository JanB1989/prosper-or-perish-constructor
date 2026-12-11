"""The slave trade (2026-11-27, Jan): a traded unit of slaves goods moves people only when the selling market holds
slaves at its slave market or slave centre sites. Old World slave markets make a quarter of vanilla's goods (margin
kept), the West African slave centres twice vanilla's goods and enslave more, and the slave plantations ask a third
of their old slaves goods with the input cost kept. AGENTS.md "Slave Trade"."""

from __future__ import annotations

from pathlib import Path

from eu5_building_pipeline.template import load_template
from eu5gameparser.clausewitz.parser import parse_file, parse_text
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"
PRICES = ROOT / "mod" / "pp" / "in_game" / "common" / "goods" / "zz_pp_goods_stockpile_prices.txt"
DEFINES = ROOT / "mod" / "pp" / "loading_screen" / "common" / "defines"


def _vanilla_buildings() -> dict[str, CList]:
    profile = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").profile("vanilla")
    return {entry.key: entry.value for entry in load_merged_directory(profile, "building_types").entries}


def _mod_body(key: str) -> CList:
    template = load_template(BLUEPRINTS / f"{key}.yml")
    body = parse_text(f"{template.key} = {{\n{template.building_body}\n}}\n", path=BLUEPRINTS / f"{key}.yml").entries[0].value
    assert isinstance(body, CList)
    return body


def _methods(body: CList) -> dict[str, dict[str, float]]:
    found: dict[str, dict[str, float]] = {}
    for block in body.values("unique_production_methods"):
        assert isinstance(block, CList)
        for entry in block.entries:
            if isinstance(entry.value, CList):
                found[entry.key] = {
                    e.key: float(e.value) for e in entry.value.entries if isinstance(e.value, (int, float))
                }
    return found


def _modifier(body: CList, key: str) -> float:
    return sum(float(e.value) for block in body.values("modifier") for e in block.entries if e.key == key)


def _prices() -> dict[str, float]:
    prices = {"manual_labor": 1.0}
    for entry in parse_file(PRICES).entries:
        if isinstance(entry.value, CList):
            for e in entry.value.entries:
                if e.key == "default_market_price":
                    prices[entry.key.split(":")[-1]] = float(e.value)
    return prices


def _cost(method: dict[str, float], prices: dict[str, float]) -> float:
    skip = {"output", "debug_max_profit"}
    return sum(amount * prices[good] for good, amount in method.items() if good not in skip)


def test_slave_market_makes_a_quarter_of_vanilla_at_the_same_margin() -> None:
    vanilla = _vanilla_buildings()["slave_market"]
    vanilla_method = _methods(vanilla)["slave_market_maintenance"]
    assert vanilla_method["output"] == 2.0
    assert _modifier(vanilla, "building_enslavement_power") == 0.1

    body = _mod_body("slave_market")
    method = _methods(body)["pp_slave_market_slave_market_maintenance"]
    assert method["output"] == 0.075  # 0.5 x 0.15: the base of a site without slaves (2026-12-11)
    assert _modifier(body, "building_enslavement_power") == 0.1  # vanilla, kept
    # the margin of the 2026-10-05 recipe (output 2.0, input cost 8.57 at default prices) stays
    prices = _prices()
    margin = method["output"] * prices["slaves_goods"] / _cost(method, prices)
    assert abs(margin - 2.0 * 4.65 / (0.64 * 4.65 + 0.16 * 5.0375 + 0.38 * 5.115 + 0.54 * 3.41 + 1.4)) < 0.03


def test_slave_center_makes_three_times_vanilla_and_enslaves_more() -> None:
    vanilla = _vanilla_buildings()["slave_center"]
    assert _methods(vanilla)["slave_center_maintenance"]["output"] == 1.0
    assert _modifier(vanilla, "building_enslavement_power") == 0.2

    body = _mod_body("slave_center")
    method = _methods(body)["pp_slave_center_slave_center_maintenance"]
    assert method["output"] == 0.45  # 3.0 x 0.15: the base of a site without slaves (2026-12-11)
    assert _modifier(body, "building_enslavement_power") == 0.3
    assert body.values("max_levels") == [1]  # one centre per site, as in vanilla
    # it pays where West African prices sit (about half the default price)
    prices = _prices()
    assert 0.5 * method["output"] * prices["slaves_goods"] > _cost(method, prices)


def test_slave_plantations_ask_a_third_of_the_slaves_goods_at_the_old_input_cost() -> None:
    old_cost = {  # the worked method's input cost at default prices before 2026-11-27 (slaves_goods 0.3)
        "sugar_plantation": ("pp_sugar_plantation_boiling_house", 2.721),
        "cotton_plantation": ("pp_cotton_plantation_gin_house", 2.737),
        "tobacco_plantation": ("pp_tobacco_plantation_curing_barns", 2.779),
    }
    prices = _prices()
    for building, (method_key, cost) in old_cost.items():
        method = _methods(_mod_body(building))[method_key]
        assert method["slaves_goods"] == 0.1, building
        assert method["output"] == 0.934, building  # 0.667 x 1.4 since 2026-12-04 (tests/test_atlantic_supply.py)
        assert abs(_cost(method, prices) - cost) < 0.01, (building, _cost(method, prices))


def test_trade_slave_factor_stays_vanilla() -> None:
    paths = list(DEFINES.rglob("*.txt"))
    assert paths
    for path in paths:
        assert "TRADE_SLAVE_FACTOR" not in path.read_text(encoding="utf-8-sig"), path


def test_slave_market_is_staffed_by_laborers() -> None:
    """2026-12-04 (Jan): inland West African slave market towns had almost no burghers, so their slave markets stood
    empty and 0.36-1.0 M slaves sat unsold (pp_workspace/trade_benchmark/americas_labour.md C3). Same workers per level
    as the burghers had after the employment cut (0.25), same recipe; the job room give-back moves to laborers."""
    import re

    text = (ROOT / "mod" / "pp" / "in_game" / "common" / "building_types" / "zz_pp_slave_market.txt").read_text(encoding="utf-8-sig")
    assert re.search(r"^\s*pop_type = laborers\s*$", text, re.M)
    assert re.search(r"^\s*employment_size = 0\.25\s*$", text, re.M)
    assert re.search(r"local_laborers_desired_pop = 1 # job_room", text)   # 4 x 0.25
    assert "local_burghers_desired_pop" not in text


def test_slave_center_is_staffed_by_laborers() -> None:
    """2026-12-11 (Jan): West African centre sites held about 80 burghers and 1-5k laborers, so the centres ran a third
    staffed (run 7d32cb7a, 1802: 1.3k of 4.0k jobs) and West Africa made 13 units a month with 1.46 M slaves at its sites."""
    import re

    text = (ROOT / "mod" / "pp" / "in_game" / "common" / "building_types" / "zz_pp_slave_center.txt").read_text(encoding="utf-8-sig")
    assert re.search(r"^\s*pop_type = laborers\s*$", text, re.M)
    assert re.search(r"^\s*employment_size = 0\.25\s*$", text, re.M)
    assert "local_burghers_desired_pop" not in text


def test_slave_conversion_law_does_not_convert_slaves() -> None:
    """2026-12-11 (Jan): the engine frees a slave pop that shares its owner's religion, so vanilla's force_slave_conversion
    turned slaves into free peasants (run 7d32cb7a: colonies under it freed 1,400-1,600 a month, 200 arrived)."""
    text = (ROOT / "mod" / "pp" / "in_game" / "common" / "laws" / "pp_law_adjustments.txt").read_text(encoding="utf-8-sig")
    block = text.split("TRY_REPLACE:slave_conversion = {", 1)[1]
    assert "force_slave_conversion = {" in block and "allow_slave_religion = {" in block
    assert "allow_slave_conversion" not in block


def test_slaves_goods_output_follows_the_slaves_at_the_site() -> None:
    """2026-12-11 (Jan): a slave market or slave centre sells the slaves that are there. Both make 0.15 of their output
    at a site without slaves; the slaves pop type's share line brings the full output where nine in ten people are
    slaves. Run 7d32cb7a: Asian markets held months of slaves goods made at sites without slaves, nobody arrived with
    them, and their plantations stood empty."""
    import re

    pops = (ROOT / "mod" / "pp" / "in_game" / "common" / "pop_types" / "pp_pop_adjustments.txt").read_text(encoding="utf-8-sig")
    block = pops.split("TRY_INJECT:slaves = {", 1)[1].split("TRY_INJECT:", 1)[0]
    share_line = float(re.search(r"local_slaves_goods_output_modifier = ([0-9.]+)", block).group(1))
    assert abs(0.15 * (1 + share_line * 0.9) - 1.0) < 0.01
    # a new centre pays before it holds any slaves, at the price West Africa shows (0.55 of default)
    prices = _prices()
    method = _methods(_mod_body("slave_center"))["pp_slave_center_slave_center_maintenance"]
    assert 0.55 * method["output"] * prices["slaves_goods"] > _cost(method, prices)


def test_ai_adds_no_slave_plantation_where_slaves_cannot_be_had() -> None:
    values = (ROOT / "mod" / "pp" / "in_game" / "common" / "script_values" / "pp_slave_trade_values.txt").read_text(encoding="utf-8-sig")
    assert "pp_slave_supply_weight = {" in values and "add = -10000" in values
    for building in ("cotton_plantation", "sugar_plantation", "tobacco_plantation"):
        text = (ROOT / "mod" / "pp" / "in_game" / "common" / "building_types" / f"zz_pp_{building}.txt").read_text(encoding="utf-8-sig")
        weight = text.split("ai_construct_weight = {", 1)[1].split("}", 1)[0]
        assert "add = pp_slave_supply_weight" in weight, building
        assert "pp_slave_supply_weight" not in text.split("ai_construct_weight = {", 1)[0], building  # no build rule


def test_colonizers_research_the_slave_centre() -> None:
    text = (ROOT / "mod" / "pp" / "in_game" / "common" / "advances" / "pp_colonial_advances_adjustments.txt").read_text(encoding="utf-8-sig")
    block = text.split("TRY_INJECT:slave_center_advance = {", 1)[1]
    assert "has_advance = new_world_advance" in block.split("TRY_INJECT:", 1)[0]


def test_slave_centre_is_its_owners_trading_post() -> None:
    """2026-12-11 (Jan): goods reach the Americas on the merchant capacity of whoever holds some where they are made.
    The centre gives its owner capacity in the West African market it stands in; slaves take 0.6 capacity a unit."""
    body = (ROOT / "mod" / "pp" / "in_game" / "common" / "building_types" / "zz_pp_slave_center.txt").read_text(encoding="utf-8-sig")
    assert "merchant_capacity_from_building = 3" in body and "merchant_power_from_building = 1" in body
    goods = (ROOT / "mod" / "pp" / "in_game" / "common" / "goods" / "pp_goods_adjustments.txt").read_text(encoding="utf-8-sig")
    assert "transport_cost = 0.6" in goods.split("TRY_INJECT:slaves_goods = {", 1)[1].split("}", 1)[0]
