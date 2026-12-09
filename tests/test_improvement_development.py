"""Development from land improvements (2026-11-28, Jan): every land improvement level carries a flat
local_monthly_development in raw_modifier = its land x base x the weight of its kind; nothing else in the mod adds a
flat development line by accident; the config's arithmetic holds against the development static modifier's decay."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from prosper_or_perish_constructor import yaml_io
from prosper_or_perish_constructor.worldbuilder import buildings as wb_buildings
from prosper_or_perish_constructor.worldbuilder.contract import WorldBuilderConfig

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod/pp"
CONFIG = tomllib.loads((ROOT / "constructor.toml").read_text(encoding="utf-8"))["worldbuilder"]
SECTION = CONFIG["improvement_development"]
WEIGHTS = SECTION["weights"]
# buildings with a flat development line of their own in `modifier` (scaled by staffing), on purpose
FLAT_IN_MODIFIER_ALLOWED = {"hanseatic_shipwright_guild"}   # 2026-11-25, Jan: the League's shipwrights


def _improvement_keys() -> set[str]:
    return set(CONFIG["buildings"]["map"].values()) | set(CONFIG["buildings"]["niche"])


def _cfg() -> WorldBuilderConfig:
    return WorldBuilderConfig(handover=ROOT, geography_export=ROOT, building_map={}, farm_land={}, farm_classes={},
                              level_scale={}, level_limit=15, sync_geography=False, raw=CONFIG)


def _raw_lines(body: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for _, _, _, inner in wb_buildings._raw_modifier_blocks(body):
        for line in inner:
            key, _, value = line.split("#")[0].partition("=")
            try:
                out[key.strip()] = float(value.strip())
            except ValueError:
                pass
    return out


def test_config_arithmetic_and_decay_match_the_static_modifier():
    base, decay = float(SECTION["base_per_1000_people"]), float(SECTION["decay_per_point"])
    # one 10k level (10 capacity units) at weight 1: 2.5 points in the long run (monthly gain / decay per point), with a
    # time constant of about 1,040 years; inside 500 years about a quarter of a point per century (base 0.00002 since the
    # night of 2026-11-28, Jan after run b46dfe26; 3 points and 0.36 at 0.00003 before; decay 0.00008 since 2026-12-09,
    # 2 points and 830 years at 0.0001 before)
    assert base * 10 / decay == pytest.approx(2.5)
    assert 1 / (decay * 12) == pytest.approx(1042, abs=5)
    assert base * 10 * 12 * 100 == pytest.approx(0.24)
    text = (MOD_ROOT / "main_menu/common/static_modifiers/pp_location_modifier_adjustments.txt").read_text(encoding="utf-8-sig")
    block = text.split("TRY_REPLACE:development = {", 1)[1].split("\n}", 1)[0]
    found = re.search(r"^\s*local_monthly_development\s*=\s*(-?[0-9.]+)", block, re.MULTILINE)
    assert found and float(found.group(1)) == pytest.approx(-decay)


def test_every_improvement_has_a_weight_within_the_band():
    assert set(WEIGHTS) == _improvement_keys()
    assert all(0.5 <= float(w) <= 1.5 for w in WEIGHTS.values())
    assert WEIGHTS["land_clearance"] == 1.0
    # works that reshape the land for good weigh more than clearance, the field-management tiers less
    assert min(WEIGHTS[k] for k in ("field_drainage", "polders", "bund", "irrigation_systems", "paddy_water_control", "qanats",
                                    "jiangnan_hill_terraces", "jiangnan_canal_network", "khmer_baray", "incamisana")) > 1.0
    assert max(WEIGHTS[k] for k in ("field_management", "field_management_convertible", "field_management_improved")) < 1.0


@pytest.mark.parametrize("key", sorted(_improvement_keys()))
def test_improvement_blueprint_carries_the_line_proportional_to_land_and_weight(key):
    body = str(yaml_io.safe_load((ROOT / wb_buildings.BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8"))["building"]["body"])
    raw = _raw_lines(body)
    land = raw["local_population_capacity"]
    expected = wb_buildings.improvement_development_value(float(SECTION["base_per_1000_people"]), land, float(WEIGHTS[key]))
    assert raw.get(wb_buildings.DEVELOPMENT_KEY) == pytest.approx(expected, abs=1e-9)
    assert expected == pytest.approx(float(SECTION["base_per_1000_people"]) * land * float(WEIGHTS[key]), abs=0.5 * 10 ** -wb_buildings.DEVELOPMENT_DECIMALS)
    # only in raw_modifier: the `modifier` block is scaled by staffing
    modifier = re.search(r"(?ms)^\s*modifier\s*=\s*\{(.*?)^\s*\}", body)
    assert not modifier or not re.search(r"\blocal_monthly_development\s*=", modifier.group(1))


def test_the_generator_writes_the_line_and_needs_a_weight():
    cfg = _cfg()
    assert wb_buildings.improvement_development(cfg, "land_clearance", 10.0) == "0.0002"
    with pytest.raises(ValueError, match="weight"):
        wb_buildings.improvement_development(cfg, "not_an_improvement", 10.0)
    import dataclasses

    raw = {k: v for k, v in CONFIG.items() if k != "improvement_development"}
    assert wb_buildings.improvement_development(dataclasses.replace(cfg, raw=raw), "land_clearance", 10.0) is None
    body = "    raw_modifier = {\n      local_population_capacity = 10\n      local_monthly_development = 0.9\n    }\n"
    assert "local_monthly_development" not in wb_buildings._replace_raw_modifier(body, {"x": "1"}, drop_keys=("local_monthly_development",))


def _building_blocks(text: str):
    """(key, body) of every top-level block of a building_types file, found by brace depth (some files do not indent)."""
    depth, i = 0, 0
    head = re.compile(r"(?:[A-Z_]+:)?(?P<key>[A-Za-z0-9_]+)\s*=\s*\{")
    while i < len(text):
        if depth == 0:
            match = head.match(text, i)
            if match:
                start, depth, i = match.end(), 1, match.end()
                while i < len(text) and depth:
                    depth += {"{": 1, "}": -1}.get(text[i], 0)
                    i += 1
                yield match.group("key"), text[start: i - 1]
                continue
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1


def test_no_other_building_carries_a_flat_development_line():
    improvements = _improvement_keys()
    found_raw, found_modifier = set(), set()
    for path in sorted((MOD_ROOT / "in_game/common/building_types").glob("*.txt")):
        text = re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig"))
        for key, body in _building_blocks(text):
            if wb_buildings.DEVELOPMENT_KEY in _raw_lines(body):
                found_raw.add(key)
            stripped = "".join(body[s:e] for s, e in _spans_outside_raw(body))
            if re.search(r"\blocal_monthly_development\s*=", stripped):
                found_modifier.add(key)
    assert found_raw == improvements
    assert found_modifier <= FLAT_IN_MODIFIER_ALLOWED


def _spans_outside_raw(body: str):
    pos = 0
    for start, end, _, _ in wb_buildings._raw_modifier_blocks(body):
        yield pos, start
        pos = end
    yield pos, len(body)


# Cap factors (2026-11-28, Jan: polders, some by default and more from their advances)
CAP_FACTORS = CONFIG.get("improvement_cap_factor", {})
POLDER_STEPS = {"polders_advance": 0.5, "an_early_urbanization": 1.0, "fla_prospering_agriculture": 1.0,
                "netherlandish_ship_building": 1.0, "a_trading_hub": 1.0}
VANILLA_ADVANCES = Path("/home/jan/.cache/eu5-vanilla/game/in_game/common/advances")


def test_polder_base_factor_and_advance_steps():
    assert set(CAP_FACTORS) == {"polders"}
    spec = wb_buildings.cap_factor_spec(_cfg(), "polders")
    assert spec["base"] == 1.5 and spec["modifier"] == "pp_polders_cap_factor" and spec["advances"] == POLDER_STEPS
    # Holland with every step: 1.5 + 4.5 = 6; another Netherlandish realm 5 (no Flanders-only step) or 4 (neither tag step)
    assert spec["base"] + sum(POLDER_STEPS.values()) == 6.0
    assert wb_buildings.cap_factor(_cfg(), "polders") == 1.5 and wb_buildings.cap_factor(_cfg(), "land_clearance") == 1.0


def test_compiled_polder_cap_reads_the_factor_and_no_other_cap_carries_one():
    text = (MOD_ROOT / wb_buildings.CAPS_PATH).read_text(encoding="utf-8-sig")
    blocks = dict(re.findall(r"(?ms)^(pp_wb_[a-z_]+) = \{\n(.*?)^\}", text))
    with_factor = {name for name, body in blocks.items() if f'"{wb_buildings.CAP_FACTOR_LABEL}"' in body}
    assert with_factor == {"pp_wb_cap_polders"}
    body = blocks["pp_wb_cap_polders"]
    # the max-level tooltip pass (cap_tooltips.py) reads each row through a helper of the same value
    helper = re.search(rf'multiply = \{{\s*desc = "{wb_buildings.CAP_FACTOR_LABEL}"\s*value = this\.(\w+)\s*\}}', body)
    assert helper and blocks[helper.group(1)].strip() == "value = pp_wb_cap_factor_polders"
    # the factor comes after the clamps and before the other water works' levels come off
    assert body.index("BUILDING_LEVEL_WB_MAXIMUM") < body.index(wb_buildings.CAP_FACTOR_LABEL) < body.index("BUILDING_LEVEL_WB_SHARED_")
    assert "\tmultiply = pp_wb_cap_factor_polders\n" in blocks["pp_wb_cap_polders_open"]
    factor = blocks["pp_wb_cap_factor_polders"]
    assert "value = 1.5" in factor and "value = owner.modifier:pp_polders_cap_factor" in factor


@pytest.mark.parametrize("advance,step", sorted(POLDER_STEPS.items()))
def test_each_polder_advance_raises_the_country_modifier(advance, step):
    text = (MOD_ROOT / wb_buildings.CAP_FACTOR_ADVANCES_PATH).read_text(encoding="utf-8-sig")
    assert f"TRY_INJECT:{advance} = {{\n\tpp_polders_cap_factor = {wb_buildings._fmt(step)}\n}}" in text
    # the advance exists in the game and belongs to the Low Countries (their culture group or one of their tags)
    source = "\n".join(p.read_text(encoding="utf-8-sig") for p in VANILLA_ADVANCES.glob("*netherland*.txt")) + \
        (VANILLA_ADVANCES / "country_ned.txt").read_text(encoding="utf-8-sig")
    block = source.split(f"{advance} = {{", 1)[1].split("\n}", 1)[0]
    assert re.search(r"netherlandish_group|has_or_had_tag = (HOL|NED|FLA)", block)
    types = (MOD_ROOT / wb_buildings.CAP_FACTOR_TYPES_PATH).read_text(encoding="utf-8-sig")
    assert "pp_polders_cap_factor = {" in types and "category = country" in types


def test_run_report_room_counts_the_polder_factor_where_polders_stand():
    import polars as pl
    from types import SimpleNamespace
    from prosper_or_perish_constructor.improvement_room import member_factors

    model = SimpleNamespace(factors={"polders": (1.5, {"polders_advance": 0.5, "a_trading_hub": 1.0})})
    owned = pl.DataFrame({"snapshot_id": ["s", "s"], "slug": ["a", "b"], "owner": [1, 2]})
    advances = pl.DataFrame({"snapshot_id": ["s", "s"], "country_id": [1, 1], "advance": ["polders_advance", "a_trading_hub"]})
    got = dict(member_factors(model, owned, advances).select("slug", "factor").iter_rows())
    assert got == {"a": 3.0, "b": 1.5}
    assert dict(member_factors(model, owned, None).select("slug", "factor").iter_rows()) == {"a": 1.5, "b": 1.5}


def test_cap_levels_with_a_factor_doubles_the_clamped_sum():
    eq = {"base_levels": 3.0, "class_terms": [], "levels_per_development_point": 0.1}
    assert wb_buildings.cap_levels(eq, {"development": 10}, 1.0, 15) == 4
    assert wb_buildings.cap_levels(eq, {"development": 10}, 1.0, 15, factor=2.0) == 8
    assert wb_buildings.cap_levels(eq, {"development": 200}, 1.0, 15, factor=2.0) == 30   # the limit doubles with it
    assert wb_buildings.cap_levels(eq, {"development": 10}, 0.5, 8, offset=0.3, factor=2.0) == 4


def test_no_country_wide_development_from_the_burgher_share():
    text = (MOD_ROOT / "in_game/common/auto_modifiers/pp_pop_distribution_modifiers.txt").read_text(encoding="utf-8-sig")
    block = text.split("TRY_INJECT:burghers_percentage_in_country = {", 1)[1].split("\n}", 1)[0]
    assert not re.search(r"^\s*global_monthly_development\s*=", block, re.MULTILINE)
