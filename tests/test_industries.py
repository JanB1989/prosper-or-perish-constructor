"""Promote Industry from one table (src/prosper_or_perish_constructor/industries.py): config/industries.csv."""

from __future__ import annotations

import dataclasses
import re
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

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
    text = (MOD / ind.INDUSTRY_FILE).read_text(encoding="utf-8-sig")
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


def test_every_industry_is_once_per_country_with_vanillas_potential() -> None:
    for i in _table():
        body = _written()[i.key]
        assert re.sub(r"\s+", " ", str(body["potential"])).strip() == "num_locations > 0", i.key
        if i.once_per_country:
            assert re.sub(r"\s+", " ", str(body["allow"])).strip() == (
                f"NOT = {{ has_industry_promotion = industry_type:{i.key} }}"), i.key
        else:
            assert "allow" not in body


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
        assert both[i.key] == i.name and both[f"{i.key}_desc"] == i.description, i.key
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
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=True).problems == []
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=False).files_changed == []
    path = tmp_path / ind.INDUSTRY_FILE
    path.write_text(path.read_text(encoding="utf-8-sig").replace("output = 0.05", "output = 0.1", 1), encoding="utf-8")
    assert ind.apply(ROOT, tmp_path, _vanilla(), write=False).files_changed == [str(ind.INDUSTRY_FILE)]


def test_render_without_goods_and_without_allow() -> None:
    one = ind.Industry("x_test", (), None, None, False, (("local_monthly_development", "0.0005"),), (), "X", "Y",
                       ("0.1", "0.2", "0.3"))
    text = ind.render((one,))
    assert "goods" not in text and "output" not in text and "pop_demand" not in text and "allow" not in text
    assert "location_modifier = {\n\t\tlocal_monthly_development = 0.0005\n\t}" in text


_HEAD = ",".join(ind.COLUMNS)
_GOOD = "a_ind,cloth,0.05,0.2,yes,,,Name A,Text a.,,0.1 0.2 0.3"


@pytest.mark.parametrize("line, match", [
    ("b_ind,cloth,0.05,0.2,yes,,,Name B,Text b.,,0.2 0.2 0.3", "one industry"),
    ("b_ind,,0.05,,yes,local_monthly_development = 0.1,,Name B,Text b.,,0.2 0.2 0.3", "need a goods list"),
    ("b_ind,tea,,0.2,yes,,,Name B,Text b.,,0.2 0.2 0.3", "needs output and pop_demand"),
    ("b_ind,,,,yes,,,Name B,Text b.,,0.2 0.2 0.3", "without goods needs"),
    ("b_ind,tea,0.05,0.2,yes,local_merchant_capacity = 0.25,,Name B,Text b.,,0.2 0.2 0.3", "not allowed"),
    ("b_ind,tea,0.05,0.2,maybe,,,Name B,Text b.,,0.2 0.2 0.3", "once_per_country"),
    ("b_ind,tea,0.000001,0.2,yes,,,Name B,Text b.,,0.2 0.2 0.3", "five decimals"),
    ("b_ind,tea,0.05,-0.2,yes,,,Name B,Text b.,,0.2 0.2 0.3", "negative"),
    ("b_ind,tea,0.05,0.2,yes,,,Name A,Text b.,,0.2 0.2 0.3", "used twice"),
    ("b_ind,tea,0.05,0.2,yes,,,Name 2,Text b.,,0.2 0.2 0.3", "without numbers"),
    ("b_ind,tea,0.05,0.2,yes,,,Name B,Text b.,,0.1 0.2 0.3", "color"),
    ("b_ind,tea,0.05,0.2,yes,oops,,Name B,Text b.,,0.2 0.2 0.3", "key = value"),
    ("a_ind,tea,0.05,0.2,yes,,,Name B,Text b.,,0.2 0.2 0.3", "listed twice"),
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
