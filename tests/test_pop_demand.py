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

from prosper_or_perish_constructor import pop_demand as pd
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
    }
    salt = {
    \tdemand_add = { all = 0.001 }
    }
    """)


def _row(good: str, **values: str) -> pd.Row:
    base = {t: Decimal(values.get(t, "0")) for t in pd.POP_TYPES}
    return pd.Row(good, "set", base, Decimal(values["up"]) if "up" in values else None,
                  Decimal(values["low"]) if "low" in values else None)


def test_rewrite_replaces_every_line_and_merges_regions() -> None:
    upper = {t: t in ("nobles", "clergy", "burghers") for t in pd.POP_TYPES}
    table = pd.Table({"coal": _row("coal", nobles="0.0025", laborers="0.0001", up="0.75", low="0.8")},
                     (pd.RegionRow("coal", "region", "east_asia_region", Decimal("1.5")),), Decimal("1"))
    text, done = pd.rewrite_goods_text(_GOODS, table, upper)
    assert done == ["coal"]
    d = pd.evaluate([(k, v, text) for k, _, _, v in pd.statements(text, *pd.statements(text)[0][3])], upper)
    assert d.base["nobles"] == 250 and d.base["laborers"] == 10 and d.base["clergy"] == 0
    assert d.threshold["clergy"] == 75000 and d.threshold["peasants"] == 80000
    assert d.maps["region_demand_modifier"] == {"iberia_region": "2", "east_asia_region": "1.5"}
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
    table = pd.Table(_table().rows, (pd.RegionRow("coal", "region", "atlantis_region", Decimal(2)),), Decimal(1))
    assert any("atlantis_region" in p for p in pd.validate(table, _vanilla(), MOD))
