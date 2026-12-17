"""Promote Industry from one table (src/prosper_or_perish_constructor/industries.py): config/industries.csv."""

from __future__ import annotations

import dataclasses
import re
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from prosper_or_perish_constructor import estate_copay as ec
from prosper_or_perish_constructor import industries as ind
from prosper_or_perish_constructor import loc_replace
from prosper_or_perish_constructor import pop_demand as pd
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"


@cache
def _vanilla() -> Path:
    return vanilla_root(ROOT, PROJECT)


@cache
def _table() -> tuple[ind.Industry, ...]:
    return ind.load_table(ROOT)


def _written() -> dict[str, dict[str, object]]:
    """Industry -> {key: value or block entries} as written in the mod's file."""
    text = ec.without_show((MOD / ind.INDUSTRY_FILE).read_text(encoding="utf-8-sig"))
    out: dict[str, dict[str, object]] = {}
    for key, _, _, value in pd.statements(text):
        assert key and isinstance(value, tuple), key
        body: dict[str, object] = {}
        for k, a, b, v in pd.statements(text, *value):
            assert k not in body, (key, k)
            body[k] = v if isinstance(v, str) else text[v[0]:v[1]]
        out[key] = body
    return out


# ------------------------------------------------------------------------------------------------- the mod as built


def test_files_are_in_step_and_without_problems() -> None:
    result = ind.apply(ROOT, MOD, _vanilla(), write=False)
    assert result.problems == []
    assert result.files_changed == [], "run uv run ppc industries apply"
    assert result.industries == 22


def test_the_file_holds_exactly_the_tables_industries() -> None:
    written = _written()
    assert list(written) == [i.key for i in _table()]
    assert "luxury" not in written and "beverages" not in written


def _flat(text: object) -> str:
    return re.sub(r"\s+", " ", str(text)).strip()


def test_every_industry_has_vanillas_potential_and_the_one_gate_rule() -> None:
    """One rule for every industry (2026-12-08, Jan): promotable when the country holds the industry's advance OR one of
    its goods is produced in a market present in the country; the advance alone without goods. Nothing is hidden: the
    gate stands whole in allow, next to the once-per-country rule."""
    for i in _table():
        body = _written()[i.key]
        assert _flat(body["potential"]) == "num_locations > 0", i.key
        assert i.advance, i.key
        if i.goods:
            produced = " ".join(f"is_produced_in_market = goods:{g}" for g in i.goods)
            gate = f"OR = {{ has_advance = {i.advance} any_market_present_in_country = {{ OR = {{ {produced} }} }} }}"
        else:
            gate = f"has_advance = {i.advance}"
        once = f"NOT = {{ has_industry_promotion = industry_type:{i.key} }} " if i.once_per_country else ""
        assert _flat(body["allow"]) == once + gate, i.key
        assert "is_traded_in_market" not in str(body["allow"]), i.key


ADVANCES_2026_12_08 = {
    # existing first-age advances that open the craft (its guild building, its town charters, its law or its farming)
    "textiles": "city_building_advance", "crafts": "city_building_advance", "glassmaking": "city_building_advance",
    "brewing": "city_building_advance", "viticulture": "city_building_advance", "metalwork": "metallurgy",
    "arms": "weapon_guild_advance", "paper_goods": "paper_guild_advance", "naval": "ship_building_advance",
    "apothecaries": "apothecary_advance", "horse_breeding": "ranching", "mines_and_smelters": "mining_law_advance",
    "agrarian_improvement": "pp_heavy_plough", "land_reclamation": "windmills_advance",
    # existing later advances of the craft or its trade, under an institution
    "silks": "pp_regulated_sericulture_farm", "sugar_refining": "pp_trapiche_sugarcane_farm",
    "stimulants": "global_trade_advance", "spices": "chartered_companies",
    # the mod's three industry advances
    "managed_forests": "pp_forest_reserves", "tobacco_monopoly": "pp_tobacco_estanco",
    "furnishings": "pp_royal_manufactures", "fine_ceramics": "pp_royal_manufactures",
}
ADVANCE_AGES = {"pp_forest_reserves": ("age_2_renaissance", "banking_advance"),
                "pp_tobacco_estanco": ("age_4_reformation", "global_trade_advance"),
                "pp_royal_manufactures": ("age_5_absolutism", "manufactories_advance")}


def test_advances_of_2026_12_08() -> None:
    assert {i.key: i.advance for i in _table()} == ADVANCES_2026_12_08


def test_every_gate_advance_exists_and_hangs_under_an_institution_root() -> None:
    """Every named advance exists and every country may research it; a first-age one may sit anywhere in the first
    age's tree, a later one hangs under an institution. The mod's three industry advances sit directly under the
    production root of their age."""
    from prosper_or_perish_constructor import institution_trees as it
    from prosper_or_perish_constructor import start_technology as st

    after = st.effective_advances(_vanilla(), MOD, skip=(), mod_last=True)
    roots = it.institution_roots(after)
    inside = it.inside_institutions(after)
    for key in {i.advance for i in _table()}:
        assert key in after, key
        assert after[key].age == ind.FIRST_AGE or key in inside, key
        assert "potential" not in {s.key for s in after[key].body}, key
    for key, (age, root) in ADVANCE_AGES.items():
        adv = after[key]
        assert adv.age == age and adv.requires == [root] and root in roots and key in inside, key
        assert [st._flat(s) for s in adv.body if s.key == "ai_weight"] == ["ai_weight = { add = 100 }"], key
        assert "allow" not in {s.key for s in adv.body}, key


def test_resized_lines_of_2026_12_08() -> None:
    """The AI values a country tax line above everything, literacy in small countries and development in one-location
    countries: those lines are small."""
    table = {i.key: i for i in _table()}
    assert dict(table["tobacco_monopoly"].country_modifier) == {"tax_income_efficiency": "0.0005"}
    assert dict(table["paper_goods"].location_modifier) == {"local_max_literacy": "0.2"}
    assert dict(table["land_reclamation"].location_modifier) == {"local_monthly_development": "0.0001"}


def test_goods_numbers_and_blocks_are_the_tables() -> None:
    for i in _table():
        body = _written()[i.key]
        if i.goods:
            assert str(body["goods"]).split() == list(i.goods), i.key
            assert Decimal(str(body["output"])) == i.output and Decimal(str(body["pop_demand"])) == i.pop_demand, i.key
        else:
            assert not {"goods", "output", "pop_demand"} & body.keys(), i.key
        for block, entries in (("location_modifier", i.location_modifier), ("country_modifier", i.country_modifier)):
            if entries:
                lines = dict(re.findall(r"(\w+)\s*=\s*(\S+)", str(body[block])))
                assert lines == dict(entries), (i.key, block)
            else:
                assert block not in body, (i.key, block)


def test_decisions_of_2026_12_08() -> None:
    table = {i.key: i for i in _table()}
    assert all(i.output == Decimal("0.05") for i in table.values() if i.goods)    # vanilla's value
    assert not table["agrarian_improvement"].goods and not table["land_reclamation"].goods
    assert "local_merchant_capacity" not in dict(table["textiles"].location_modifier)
    assert all(i.once_per_country for i in table.values())


def test_every_good_is_in_at_most_one_industry_and_every_vanilla_good_in_one() -> None:
    goods = [g for i in _table() for g in i.goods]
    assert len(goods) == len(set(goods))
    written = [g for body in _written().values() for g in str(body.get("goods", "")).split()]
    assert sorted(written) == sorted(goods)
    for vgoods in ind.vanilla_industries(pd.game_root(_vanilla())).values():
        assert set(vgoods) <= set(goods)


def test_every_industry_has_its_name_and_description() -> None:
    new = loc_replace.read_entries(MOD / ind.LOC_NEW)
    replace = loc_replace.read_entries(MOD / ind.LOC_REPLACE)
    vanilla = loc_replace.vanilla_english(pd.game_root(_vanilla()))
    assert not new.keys() & replace.keys()
    assert not new.keys() & vanilla.keys(), "a new key that vanilla defines loads twice"
    assert replace.keys() <= vanilla.keys()
    both = {**vanilla, **new, **replace}   # a text that is vanilla's word for word is not written (Furnishings)
    for i in _table():
        assert both[i.key] == i.name and both[f"{i.key}_desc"] == ind.full_description(i), i.key
    assert replace[ind.CONCEPT_KEY] == ind.CONCEPT_DESC


def test_player_text_has_no_numbers() -> None:
    for i in _table():
        assert not re.search(r"\d", i.name + i.description), i.key
    assert not re.search(r"\d", ind.CONCEPT_DESC)


def test_vanilla_files_match_the_pins() -> None:
    """A game update changed a vanilla file this pass replaces or reads: port the change into config/industries.csv
    (new industry, new goods, new text), then `uv run ppc industries pin`."""
    assert ind.current_pins(_vanilla()) == ind.read_pins(ROOT)


# ------------------------------------------------------------------------------------------------------------ unit


def test_check_detects_drift(tmp_path: Path) -> None:
    import shutil

    advances = Path("in_game/common/advances")    # the gate advances the table names are the mod's
    shutil.copytree(MOD / advances, tmp_path / advances)
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=True).problems == []
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=False).files_changed == []
    path = tmp_path / ind.INDUSTRY_FILE
    path.write_text(path.read_text(encoding="utf-8-sig").replace("output = 0.05", "output = 0.1", 1), encoding="utf-8")
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=False).files_changed == [str(ind.INDUSTRY_FILE)]


def test_render_without_goods_gates_on_the_advance_alone() -> None:
    one = ind.Industry("x_test", (), None, None, False, (("local_monthly_development", "0.0005"),), (), "X", "Y",
                       ("0.1", "0.2", "0.3"), advance="x_adv")
    text = ind.render((one,))
    assert "goods" not in text and "output" not in text and "pop_demand" not in text and "market" not in text
    assert "allow = {\n\t\thas_advance = x_adv\n\t}" in text
    assert "location_modifier = {\n\t\tlocal_monthly_development = 0.0005\n\t}" in text
    assert ind.full_description(one) == "Y It can be promoted once we have researched [advance_icon][ShowAdvanceName('x_adv')]."


_HEAD = ",".join(ind.COLUMNS)
_GOOD = "a_ind,cloth,0.05,0.2,yes,,,x_adv,Name A,Text a.,,0.1 0.2 0.3"


@pytest.mark.parametrize("line, match", [
    ("b_ind,cloth,0.05,0.2,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "one industry"),
    ("b_ind,,0.05,,yes,local_monthly_development = 0.1,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "need a goods list"),
    ("b_ind,tea,,0.2,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "needs output and pop_demand"),
    ("b_ind,,,,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "without goods needs"),
    ("b_ind,tea,0.05,0.2,yes,local_merchant_capacity = 0.25,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "not allowed"),
    ("b_ind,tea,0.05,0.2,maybe,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "once_per_country"),
    ("b_ind,tea,0.000001,0.2,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "five decimals"),
    ("b_ind,tea,0.05,-0.2,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "negative"),
    ("b_ind,tea,0.05,0.2,yes,,,x_adv,Name A,Text b.,,0.2 0.2 0.3", "used twice"),
    ("b_ind,tea,0.05,0.2,yes,,,x_adv,Name 2,Text b.,,0.2 0.2 0.3", "without numbers"),
    ("b_ind,tea,0.05,0.2,yes,,,x_adv,Name B,Text b.,,0.1 0.2 0.3", "color"),
    ("b_ind,tea,0.05,0.2,yes,oops,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "key = value"),
    ("a_ind,tea,0.05,0.2,yes,,,x_adv,Name B,Text b.,,0.2 0.2 0.3", "listed twice"),
    ("b_ind,tea,0.05,0.2,yes,,,,Name B,Text b.,,0.2 0.2 0.3", "advance key"),
    ("b_ind,tea,0.05,0.2,yes,,,X Adv,Name B,Text b.,,0.2 0.2 0.3", "advance key"),
])
def test_table_format_errors(tmp_path: Path, line: str, match: str) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / ind.TABLE).write_text(f"{_HEAD}\n{_GOOD}\n{line}\n", encoding="utf-8")
    with pytest.raises(ind.IndustriesError, match=match):
        ind.load_table(tmp_path)


def test_validation_against_the_game() -> None:
    table = list(_table())
    first = table[0]
    table[0] = dataclasses.replace(first, goods=(*first.goods, "unobtainium"),
                                   location_modifier=(("local_atlantis_bonus", "1"), ("tax_income_efficiency", "0.1")),
                                   country_modifier=(("local_monthly_development", "0.1"),))
    table.append(dataclasses.replace(first, key="tobacco", goods=()))         # the good's text key
    problems = ind.validate(tuple(table), _vanilla(), MOD)
    assert any("unobtainium is no good" in p for p in problems)
    assert any("local_atlantis_bonus is no modifier type" in p for p in problems)
    assert any("tax_income_efficiency is a country modifier" in p for p in problems)
    assert any("local_monthly_development is a location modifier" in p for p in problems)
    assert any("text key tobacco " in p for p in problems)
    assert len(problems) == 6, problems   # and the vanilla goods check stays quiet
    dropped = tuple(i for i in _table() if i.key != "naval")
    assert any("naval_supplies (vanilla naval) is in no industry" in p for p in ind.validate(dropped, _vanilla(), MOD))
