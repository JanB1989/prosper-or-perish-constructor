"""Pop goods demand from one table (src/prosper_or_perish_constructor/pop_demand.py): config/pop_demand.csv,
config/pop_demand_regions.csv, [pop_demand] pops_pay.

Judged by what the compiled mod evaluates to: the goods folder in the game's order (vanilla, DLC folders, the mod;
same-name files replace, injects append), adds and multiplies per pop type in file order in fixed point (pop_demand.effective)."""

from __future__ import annotations

import re
import textwrap
from decimal import Decimal
from functools import cache
from pathlib import Path

import pytest

from prosper_or_perish_constructor import literacy_sources as ls
from prosper_or_perish_constructor import pop_demand as pd
from prosper_or_perish_constructor import pop_demand_groups as pdg
from prosper_or_perish_constructor.worldbuilder import raw_material_placement as rmp
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
_LONG = re.compile(r"(?<![\w.])-?\d+\.\d{6,}(?![\w.])")


@cache
def _vanilla() -> Path:
    return vanilla_root(ROOT, PROJECT)


@cache
def _table() -> pd.Table:
    return pd.load_table(ROOT, PROJECT)


@cache
def _compiled() -> dict[str, pd.Demand]:
    return pd.effective(_vanilla(), MOD)


@cache
def _upper() -> dict[str, bool]:
    return pd.upper_types(pd.game_root(_vanilla()), MOD)


# ------------------------------------------------------------------------------------------------- the mod as built


def test_files_are_in_step_and_without_problems() -> None:
    result = pd.apply(ROOT, PROJECT, MOD, _vanilla(), write=False)
    assert result.problems == []
    assert result.files_changed == [], "run uv run ppc pop-demand apply"
    assert result.owned > 40 and result.kept >= 12


def test_every_set_good_evaluates_to_the_table() -> None:
    compiled = _compiled()
    for good, row in _table().owned.items():
        assert compiled[good].base == row.base_units(), good
        assert compiled[good].threshold == row.threshold_units(_upper()), good


def test_a_set_good_has_one_add_per_pop_type_and_no_multiply_anywhere() -> None:
    """The write form: one plain demand_add (all eight pop types) and nothing else writes base or gate, so the result does
    not depend on how the engine orders adds and multiplies."""
    owned = _table().owned
    seen: dict[str, list[str]] = {g: [] for g in owned}
    for name, text in pd.merged_files(pd.game_root(_vanilla()), MOD, pd.GOODS_DIR):
        for key, _, _, value in pd.statements(text):
            if key is None or not isinstance(value, tuple):
                continue
            good = pd._split_prefix(key)[1]
            if good in owned:
                seen[good] += [f"{name}:{k}" for k, _, _, _ in pd.statements(text, *value) if k in pd.BASE_KEYS]
    for good, keys in seen.items():
        adds = [k for k in keys if k.endswith(":demand_add")]
        assert len(adds) == 1 and not any(k.endswith(":demand_multiply") for k in keys), (good, keys)
        assert sum(k.endswith(":wealth_impact_threshold") for k in keys) <= 1, (good, keys)


def test_keep_goods_are_what_vanilla_and_the_other_layers_make_them() -> None:
    """The same goods folder with every vanilla goods file as plain vanilla (no table lines): the keep goods (staple
    foods) and the goods outside the table come out the same, location keys included."""
    plain = {name: text for name, (text, _) in rmp.goods_copies(_vanilla()).items()}
    for path in sorted((pd.game_root(_vanilla()) / pd.GOODS_DIR).glob("*.txt")):
        plain.setdefault(path.name, path.read_text(encoding="utf-8-sig"))
    without = pd.effective(_vanilla(), MOD, overrides=plain)
    compiled = _compiled()
    keep = [g for g in compiled if g not in _table().owned]
    assert {"wheat", "rice", "fish", "camels"} <= set(keep) and len(keep) > 20
    for good in keep:
        assert compiled[good] == without[good], good


def test_food_goods_are_keep() -> None:
    """Staple foods keep their base (SPEC principle 1): the table lists them as `keep`."""
    from prosper_or_perish_constructor.staple_foods import staple_foods

    for good in set(staple_foods()) & set(_compiled()):
        if _compiled()[good].has_demand:
            assert _table().rows[good].mode == "keep", good


def test_set_goods_have_regions_from_the_table() -> None:
    compiled = _compiled()
    for good in _table().owned:
        for key, factors in _table().regions_of(good).items():
            for name, factor in factors.items():
                assert Decimal(compiled[good].maps[key][name]) == factor, (good, key, name)


def test_region_keys_and_goods_exist() -> None:
    assert pd.validate(_table(), _vanilla(), MOD) == []


def test_pop_demand_list_has_one_for_every_set_good() -> None:
    listed = pd.pop_demand_list(_vanilla(), MOD)
    for good, row in _table().owned.items():
        if any(v > 0 for v in row.values.values()):
            assert listed.get(good) == "1", good


def test_pops_pay_is_the_define() -> None:
    text = (MOD / pd.DEFINES).read_text(encoding="utf-8-sig")
    values = re.findall(rf"^\s*{pd.DEFINE_KEY}\s*=\s*([0-9.]+)", text, re.M)
    assert values == [pd.fmt_units(int(_table().pops_pay * pd.UNIT))]


def test_no_number_in_the_table_or_the_goods_copies_has_more_than_five_decimals() -> None:
    for row in _table().owned.values():
        for value in [*row.values.values(), row.threshold_upper, row.threshold_lower]:
            if value is not None:
                exponent = value.normalize().as_tuple().exponent
                assert not isinstance(exponent, int) or exponent >= -5, row.good
    for path in sorted((MOD / pd.GOODS_DIR).glob("*.txt")):
        for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            assert not _LONG.search(line.split("#", 1)[0]), f"{path.name}:{n}"


# ------------------------------------------------------------------------------------------------------------ unit

_GOODS = textwrap.dedent("""\
    coal = {
    \tmethod = mining
    \tdemand_add = { all = 0.0001 } # vanilla
    \tdemand_multiply = {
    \t\tupper = 25
    \t\ttribesmen = 0
    \t}
    \twealth_impact_threshold = { all = 1 }
    \tregion_demand_modifier = { iberia_region = 2 }
    \twinter_demand_modifier = { none = 0 severe = 2 }
    \tregion_demand_modifier = { italy_region = 3 }
    }
    salt = {
    \tdemand_add = { all = 0.001 }
    }
    """)


def _row(good: str, **values: str) -> pd.Row:
    base = {t: Decimal(values.get(t, "0")) for t in pd.POP_TYPES}
    return pd.Row(good, "set", base, Decimal(values["up"]) if "up" in values else None,
                  Decimal(values["low"]) if "low" in values else None)


def test_rewrite_replaces_every_line_and_owns_the_scopes_it_names() -> None:
    """A regions row owns its scope: every block of that scope goes (vanilla's iberia and italy entries too), one block
    with exactly the table's keys is written; a scope the table does not name (winter here) stays as it was."""
    upper = {t: t in ("nobles", "clergy", "burghers") for t in pd.POP_TYPES}
    table = pd.Table({"coal": _row("coal", nobles="0.0025", laborers="0.0001", up="0.75", low="0.8")},
                     (pd.RegionRow("coal", "region", "east_asia_region", Decimal("1.5")),), Decimal("1"))
    text, done = pd.rewrite_goods_text(_GOODS, table, upper)
    assert done == ["coal"]
    d = pd.evaluate([(k, v, text) for k, _, _, v in pd.statements(text, *pd.statements(text)[0][3])], upper)
    assert d.base["nobles"] == 250 and d.base["laborers"] == 10 and d.base["clergy"] == 0
    assert d.threshold["clergy"] == 75000 and d.threshold["peasants"] == 80000
    assert d.maps["region_demand_modifier"] == {"east_asia_region": "1.5"}
    assert text.count("region_demand_modifier") == 1
    assert d.maps["winter_demand_modifier"] == {"none": "0", "severe": "2"}
    assert "demand_multiply" not in text.split("salt =")[0] and "salt = {\n\tdemand_add = { all = 0.001 }\n}" in text
    assert pd.rewrite_goods_text(text, table, upper)[0] == text   # idempotent


def test_fixed_point_like_the_engine() -> None:
    assert pd.units("0.00125") == 125 and pd.units("0.0000025") is None   # six decimals: dropped
    assert pd.fixed_mul(125, pd.units("0.65")) == 81                       # 0.0008125 truncated
    assert pd.fmt_units(81) == "0.00081" and pd.fmt_units(0) == "0"


@pytest.mark.parametrize("bad, match", [("0.000001", "five decimals"), ("-0.1", "negative"), ("x", "no number")])
def test_table_numbers_are_checked(tmp_path: Path, bad: str, match: str) -> None:
    (tmp_path / "config").mkdir()
    head = ",".join(pd.COLUMNS)
    (tmp_path / pd.TABLE).write_text(f"{head}\ncoal,set,{bad},0,0,0,0,0,0,0,,,\n", encoding="utf-8")
    (tmp_path / pd.REGIONS).write_text(",".join(pd.REGION_COLUMNS) + "\n", encoding="utf-8")
    with pytest.raises(pd.PopDemandError, match=match):
        pd.load_table(tmp_path, None)


def test_regions_only_for_set_goods_and_known_scopes(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    head = ",".join(pd.COLUMNS)
    (tmp_path / pd.TABLE).write_text(f"{head}\ncoal,set,0,0,0,0,0,0,0,0,,,\nwheat,keep,,,,,,,,,,,\n", encoding="utf-8")
    regions = tmp_path / pd.REGIONS
    regions.write_text("good,scope,key,factor\nwheat,region,iberia_region,2\n", encoding="utf-8")
    with pytest.raises(pd.PopDemandError, match="only for a `set` good"):
        pd.load_table(tmp_path, None)
    regions.write_text("good,scope,key,factor\ncoal,area,x,2\n", encoding="utf-8")
    with pytest.raises(pd.PopDemandError, match="scope"):
        pd.load_table(tmp_path, None)


def test_unknown_region_key_is_an_error() -> None:
    table = pd.Table(_table().rows, (pd.RegionRow("coal", "region", "atlantis_region", Decimal(2)),
                                     pd.RegionRow("coal", "topography", "volcano_rim", Decimal(2)),
                                     pd.RegionRow("coal", "topography", "flatland", Decimal(2)),
                                     pd.RegionRow("coal", "topography", "ha1300_topo_deltas", Decimal(2))), Decimal(1))
    problems = pd.validate(table, _vanilla(), MOD)
    assert any("atlantis_region" in p for p in problems) and any("volcano_rim" in p for p in problems)
    assert not any("flatland" in p or "ha1300_topo_deltas" in p for p in problems), problems   # vanilla and mod keys


def test_topography_is_a_scope_and_note_columns_are_optional(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    head = ",".join(pd.COLUMNS)
    (tmp_path / pd.TABLE).write_text(f"{head}\ncoal,set,0,0,0,0,0,0,0,0,,,\n", encoding="utf-8")
    regions = tmp_path / pd.REGIONS
    regions.write_text('good,scope,key,factor,note,source\ncoal,topography,mountains,1.2,"cold, high",https://x\n',
                       encoding="utf-8")
    table = pd.load_table(tmp_path, None)
    assert table.regions_of("coal") == {"topography_demand_modifier": {"mountains": Decimal("1.2")}}
    regions.write_text("good,scope,key,factor\ncoal,topography,mountains,1.2\n", encoding="utf-8")
    assert pd.load_table(tmp_path, None).regions == table.regions
    for header in ("good,scope,key,factor,source,note", "good,scope,key,factor,comment", "good,scope,factor,key"):
        regions.write_text(f"{header}\n", encoding="utf-8")
        with pytest.raises(pd.PopDemandError, match="columns"):
            pd.load_table(tmp_path, None)


def test_a_scope_the_table_owns_has_one_block_with_exactly_its_keys() -> None:
    """For every `set` good and every scope its regions rows name: across the whole goods folder (vanilla, DLC, the mod)
    exactly one block of that scope survives, and it holds exactly the table's keys."""
    owned = _table().owned
    blocks: dict[tuple[str, str], list[dict[str, str]]] = {}
    for _, text in pd.merged_files(pd.game_root(_vanilla()), MOD, pd.GOODS_DIR):
        for key, _, _, value in pd.statements(text):
            if key is None or not isinstance(value, tuple):
                continue
            good = pd._split_prefix(key)[1]
            if good not in owned:
                continue
            for k, _, _, v in pd.statements(text, *value):
                if k in pd.MAP_KEYS and isinstance(v, tuple):
                    blocks.setdefault((good, k), []).append(
                        {s: x for s, _, _, x in pd.statements(text, *v) if s and isinstance(x, str)})
    named = 0
    for good in owned:
        for scope_key, factors in _table().regions_of(good).items():
            named += 1
            found = blocks.get((good, scope_key), [])
            assert len(found) == 1, (good, scope_key, found)
            assert {k: Decimal(v) for k, v in found[0].items()} == factors, (good, scope_key)
    assert named >= 40


def test_a_hand_written_block_of_an_owned_scope_is_reported(tmp_path: Path) -> None:
    goods = tmp_path / pd.GOODS_DIR
    goods.mkdir(parents=True)
    (goods / "pp_hand.txt").write_text("TRY_INJECT:coal = {\n\twinter_demand_modifier = { none = 1 }\n"
                                       "\tclimate_demand_modifier = { arid = 1 }\n}\n", encoding="utf-8")
    table = pd.Table({"coal": _row("coal")}, (pd.RegionRow("coal", "winter", "none", Decimal("0.5")),), Decimal(1))
    problems = pd.other_layers(table, tmp_path, set())
    assert len(problems) == 1 and "winter_demand_modifier" in problems[0]   # climate is not owned: no problem


# ------------------------------------------------------------------------------------------ the cultural layer (groups)


@cache
def _groups() -> tuple[pdg.GroupRow, ...]:
    return pdg.load_groups(ROOT)


def _merged(blocks: list[dict[str, str]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for entries in blocks:
        out.update(entries)
    return out


def test_group_table_is_valid_and_covers_every_scope() -> None:
    rows = _groups()
    assert pdg.validate(rows, set(_table().owned), _vanilla()) == []
    assert {r.scope for r in rows} == {*pdg.SCOPES, pdg.COUNTRY}


def test_every_group_row_is_in_the_compiled_mod_at_its_value() -> None:
    """One block of the key per object, holding the table's value (the final value whatever order the engine reads)."""
    assert pdg.landed(_groups(), _vanilla(), MOD) == []
    countries = pdg.by_country(_groups())
    text = (MOD / pdg.MODIFIER_FILE).read_text(encoding="utf-8-sig") if countries else ""
    for tag, goods in countries.items():
        block = text.split(f"{pdg.MODIFIER_PREFIX}{tag} = {{", 1)[1].split("\n}", 1)[0]
        for good, value in goods.items():
            assert re.findall(rf"^\s*global_{good}_pop_demand\s*=\s*(\S+)", block, re.M) == [pdg.fmt(value)], (tag, good)
    if not countries:
        assert not (MOD / pdg.MODIFIER_FILE).exists() and not (MOD / pdg.ON_ACTION_FILE).exists()


def test_vanilla_group_lines_the_table_does_not_name_survive() -> None:
    named = pdg.by_object(_groups())
    vanilla = pdg.compiled_entries(_vanilla(), None)
    compiled = pdg.compiled_entries(_vanilla(), MOD)
    assert vanilla.keys() <= compiled.keys()
    for obj, blocks in vanilla.items():
        for block, copies in blocks.items():
            mine = named.get(obj, {}).get(block, {})
            want = {g: v for g, v in _merged(copies).items() if g not in mine}
            have = {g: v for g, v in _merged(compiled[obj][block]).items() if g not in mine}
            assert have == want, (obj, block)


def test_no_group_object_is_replaced_twice() -> None:
    for folder in pdg.FOLDERS:
        seen: dict[str, list[str]] = {}
        for path in sorted((MOD / folder).glob("*.txt")):
            for key, _, _, value in pd.statements(path.read_text(encoding="utf-8-sig")):
                if key and isinstance(value, tuple):
                    mode, name = pd._split_prefix(key)
                    if mode in ("REPLACE", "TRY_REPLACE", "REPLACE_OR_CREATE"):
                        seen.setdefault(name, []).append(path.name)
        assert {k: v for k, v in seen.items() if len(v) > 1} == {}, folder


def test_country_modifiers_are_added_once_at_game_start() -> None:
    countries = {"TUR": {"tea": Decimal("1.5")}, "CAS": {"wine": Decimal("-0.2"), "sugar": Decimal("0.25")}}
    text = pdg.render_on_action(countries)
    assert text.count("on_game_start") == 1
    assert not re.search(r"pulse|monthly|yearly|on_\w*_tick", text)
    for tag in countries:
        assert text.count(f"modifier = {pdg.MODIFIER_PREFIX}{tag} ") == 1
        assert text.count(f"c:{tag} ?= {{") == 1
    modifiers = pdg.render_modifiers(countries)
    assert "global_wine_pop_demand = -0.2" in modifiers and "global_sugar_pop_demand = 0.25" in modifiers
    if (MOD / pdg.ON_ACTION_FILE).exists():
        live = (MOD / pdg.ON_ACTION_FILE).read_text(encoding="utf-8-sig")
        assert live.count("on_game_start") == 1
        for tag in pdg.by_country(_groups()):
            assert live.count(f"modifier = {pdg.MODIFIER_PREFIX}{tag} ") == 1


def test_national_tastes_text_names_no_numbers() -> None:
    texts = [pdg.render_loc({"TUR": {"tea": Decimal(1)}})]
    if (MOD / pdg.LOC_FILE).exists():
        texts.append((MOD / pdg.LOC_FILE).read_text(encoding="utf-8-sig"))
    for text in texts:
        for line in text.splitlines()[1:]:
            assert not re.search(r"\d", line.split(":", 1)[1]), line


def test_literacy_pass_carries_the_rows_into_the_religions_it_replaces() -> None:
    rows = (pdg.GroupRow("liquor", "religion", "jain", Decimal("0.5")),
            pdg.GroupRow("tea", "clergy_religion", "orthodox", Decimal("1.5")))
    result = ls.plan(ls.load_rule(ROOT), _vanilla(), MOD, pdg.carry(ROOT, rows))
    written = {k: body for k, (_, body) in result.written["religions"].items()}
    jain = _merged(pdg.block_entries(written["jain"], "goods_demand_modifier"))
    assert jain["liquor"] == "0.5" and jain["wine"] == "0" and jain["firearms"] == "0"
    orthodox = _merged(pdg.block_entries(written["orthodox"], "clergy_goods_demand_modifier"))
    assert orthodox == {"incense": "2", "tea": "1.5"}
    # and the groups pass leaves them to the literacy pass
    plan = pdg.plan(ROOT, MOD, _vanilla(), set(_table().owned), rows)
    assert plan.problems == []
    assert all(how.startswith("carried by zz_pp_literacy_sources") for how in plan.written.values())


def test_written_value_per_scope() -> None:
    assert pdg.GroupRow("tea", "culture", "x", Decimal("2")).written() == 2
    assert pdg.GroupRow("tea", "clergy_religion", "x", Decimal("0.5")).written() == Decimal("0.5")
    assert pdg.GroupRow("tea", "country", "TUR", Decimal("2.5")).written() == Decimal("1.5")
    assert pdg.GroupRow("tea", "country", "TUR", Decimal("0.8")).written() == Decimal("-0.2")
    assert pdg.by_country((pdg.GroupRow("tea", "country", "TUR", Decimal(1)),)) == {}


def test_set_entries_replaces_one_good_and_keeps_the_others() -> None:
    from prosper_or_perish_constructor.start_technology import parse_statements

    body = parse_statements("a = 1\ngoods_demand_modifier = { wine = 0 beer = 0 }\ngoods_demand_modifier = { tea = 2 }")
    out = pdg.set_entries(body, {"goods_demand_modifier": {"beer": Decimal("0.5")},
                                 "clergy_goods_demand_modifier": {"incense": Decimal(2)}})
    assert pdg.block_entries(out, "goods_demand_modifier") == [{"wine": "0", "beer": "0.5", "tea": "2"}]
    assert pdg.block_entries(out, "clergy_goods_demand_modifier") == [{"incense": "2"}]


@pytest.mark.parametrize("line, match", [
    ("tea,culture,turkish_culture,6,,,", "outside"),
    ("tea,culture,turkish_culture,-1,,,", "outside"),
    ("wine,clergy_religion_group,christian,10.5,,,", "outside"),
    ("tea,culture,turkish_culture,1.000001,,,", "five decimals"),
    ("tea,country,TUR,1.0000005,,,", "five decimals"),
    ("tea,area,x,1,,,", "scope"),
    ("tea,culture,turkish_culture,x,,,", "no number"),
])
def test_group_table_format_errors(tmp_path: Path, line: str, match: str) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / pdg.GROUPS).write_text(",".join(pdg.GROUP_COLUMNS) + "\n" + line + "\n", encoding="utf-8")
    with pytest.raises(pdg.PopDemandGroupsError, match=match):
        pdg.load_groups(tmp_path)


def test_clergy_scopes_take_vanillas_ten(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / pdg.GROUPS).write_text(",".join(pdg.GROUP_COLUMNS) + "\nwine,clergy_religion_group,christian,10,,,\n",
                                       encoding="utf-8")
    assert pdg.load_groups(tmp_path)[0].written() == 10


def test_group_table_duplicate_is_an_error(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    row = "tea,culture,turkish_culture,2,,,"
    (tmp_path / pdg.GROUPS).write_text(",".join(pdg.GROUP_COLUMNS) + f"\n{row}\n{row}\n", encoding="utf-8")
    with pytest.raises(pdg.PopDemandGroupsError, match="twice"):
        pdg.load_groups(tmp_path)


def test_unknown_group_good_or_key_is_an_error() -> None:
    rows = (pdg.GroupRow("wheat", "culture", "turkish_culture", Decimal(2)),       # a keep good
            pdg.GroupRow("tea", "culture", "atlantean_culture", Decimal(2)),
            pdg.GroupRow("tea", "clergy_religion_group", "turkish_culture", Decimal(2)),
            pdg.GroupRow("tea", "country", "XXX", Decimal(2)))
    problems = pdg.validate(rows, set(_table().owned), _vanilla())
    assert len(problems) == 4, problems
