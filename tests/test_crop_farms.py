from __future__ import annotations

import re
from pathlib import Path

import polars as pl
import pytest
from eu5_building_pipeline.generator import render_advancements
from eu5_building_pipeline.template import load_template

from prosper_or_perish_constructor import crop_farms, provisioning, yaml_io
from prosper_or_perish_constructor.location_baseline import load_current_location_frame
from prosper_or_perish_constructor.rural_capacity import LAND_FARM_BUILDINGS


ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"
MOD_ROOT = ROOT / "mod" / "pp"
ADVANCES_ROOT = MOD_ROOT / "in_game" / "common" / "advances"
FARMING_CAPACITY_VALUES = MOD_ROOT / "in_game" / "common" / "script_values" / "pp_farming_capacity.txt"
ENGLISH_LOCALIZATION = MOD_ROOT / "main_menu" / "localization" / "english"
# The land farms after the crop chains, unchanged by the crop farm split.
LAND_FARM_TAIL = (
    "fruit_orchard",
    "nursery_orchard",
    "pomological_orchard",
    "sheep_farms",
    "hurdled_sheepcotes",
    "enclosed_sheep_walks",
    "horse_breeders",
    "stud_farm",
    "elephant_kraal",
    "elephant_hunting_grounds",
    "eng_royal_forest",
    "camel_herders",
    "camel_stud",
    "fiber_crops_farm",
    "fiber_dressing_yard",
    "cotton_plantation",
    "cotton_farm",
    "market_cotton_farm",
    "sugar_plantation",
    "sugarcane_farm",
    "trapiche_sugarcane_farm",
    "tobacco_plantation",
    "tobacco_farm",
    "market_tobacco_farm",
    "dye_plantation",
    "chili_plantation",
    "clove_grove",
    "cocoa_grove",
    "managed_cocoa_grove",
    "coffee_grove",
    "terraced_coffee_grove",
    "incense_grove",
    "pepper_garden",
    "managed_pepper_garden",
    "saffron_croft",
    "saffron_kiln_croft",
    "sericulture_farm",
    "regulated_sericulture_farm",
    "simplers_grove",
    "tea_garden",
    "tea_sorting_garden",
    "vineyard_estate",
)


@pytest.fixture(scope="module")
def table() -> crop_farms.CropTable:
    return crop_farms.load_crop_table(ROOT)


def _blueprint(key: str) -> dict:
    return yaml_io.safe_load((BLUEPRINTS / f"{key}.yml").read_text(encoding="utf-8-sig"))


def _block(body: str, name: str) -> str | None:
    """The text of the first top-level `name = { ... }` block of a body, braces matched."""
    match = re.search(rf"(?m)^{re.escape(name)}\s*=\s*\{{", body)
    if match is None:
        return None
    depth = 0
    for index in range(match.end() - 1, len(body)):
        depth += {"{": 1, "}": -1}.get(body[index], 0)
        if depth == 0:
            return body[match.start() : index + 1]
    raise AssertionError(f"unclosed {name} block")


def test_rgo_unlock_derivation_uses_per_good_region_threshold() -> None:
    rows = [
        {"raw_material": "rice", "macro_region": "alpha", "region": "alpha_1"},
        {"raw_material": "rice", "macro_region": "alpha", "region": "alpha_2"},
        {"raw_material": "rice", "macro_region": "alpha", "region": "alpha_3"},
        {"raw_material": "maize", "macro_region": "alpha", "region": "alpha_4"},
        {"raw_material": "wheat", "macro_region": "alpha", "region": "alpha_5"},
        {"raw_material": None, "macro_region": "alpha", "region": "alpha_sea"},
        {"raw_material": "rice", "macro_region": "beta", "region": "beta_1"},
        {"raw_material": "maize", "macro_region": "beta", "region": "beta_2"},
        {"raw_material": "maize", "macro_region": "beta", "region": "beta_3"},
    ]

    gates = {
        gate.good: gate
        for gate in crop_farms.derive_rgo_unlock_gates(pl.DataFrame(rows), goods=("rice", "maize"), threshold=0.60)
    }

    assert gates["rice"].subcontinents == ("alpha",)
    assert gates["rice"].regions == ("beta_1",)
    assert gates["maize"].subcontinents == ("beta",)
    assert gates["maize"].regions == ("alpha_4",)


def test_current_location_data_derives_expected_crop_gates(table: crop_farms.CropTable) -> None:
    gates = {
        gate.good: gate
        for gate in crop_farms.derive_rgo_unlock_gates(
            load_current_location_frame(ROOT, PROJECT), goods=table.gated_goods, threshold=table.threshold
        )
    }

    assert table.threshold == pytest.approx(0.60)
    assert table.gated_goods == ("rice", "maize", "potato", "olives")
    assert gates["rice"].subcontinents == ("east_asia", "middle_east", "south_asia", "south_east_asia", "west_africa")
    assert gates["rice"].regions == (
        "central_africa_region",
        "egypt_region",
        "great_lakes_region",
        "iberia_region",
        "italy_region",
        "madagascar_region",
        "swahili_coast_region",
        "zimbabwe_region",
    )
    assert gates["maize"].subcontinents == ("north_america", "south_america")
    assert gates["maize"].regions == ()
    assert gates["potato"].subcontinents == ()
    assert gates["potato"].regions == ("andes_region", "colombia_region")
    assert gates["olives"].subcontinents == ("middle_east", "north_africa")
    assert gates["olives"].regions == ("balkan_region", "france_region", "iberia_region", "italy_region")


def test_crop_farm_outputs_are_current() -> None:
    problems = crop_farms.check(ROOT, PROJECT)

    assert problems == [], "\n".join(problems) + "\nRun: uv run ppc crop-farms --write"


def test_crop_buildings_are_the_chains_in_table_order(table: crop_farms.CropTable) -> None:
    buildings = crop_farms.crop_buildings(table)

    assert len(buildings) == 32
    assert buildings[:4] == ("wheat_farm", "wheat_farmstead", "wheat_rotations", "wheat_model_farm")
    assert [crop.stem for crop in table.crops] == ["wheat", "rice", "millet", "maize", "legume", "potato", "olive", "cattle"]
    assert LAND_FARM_BUILDINGS == (*buildings, *LAND_FARM_TAIL)
    assert set(buildings) <= set(provisioning.PROVISIONING_BUILDINGS)
    for building, good in crop_farms.crop_building_goods(table).items():
        assert provisioning.provisioned_good(building) == good


def test_retired_farm_blueprints_are_gone_and_farming_village_is_deleted() -> None:
    for key in crop_farms.RETIRED_BLUEPRINTS:
        assert not (BLUEPRINTS / f"{key}.yml").exists()
    manifest = (ROOT / "blueprints" / "buildings.manifest.yml").read_text(encoding="utf-8")
    assert "buildings/farming_village.yml" not in manifest
    # deleted from the game: no definition and no reference anywhere in the mod (Jan, 2026-10-23)
    hits = [
        str(path.relative_to(MOD_ROOT))
        for path in MOD_ROOT.rglob("*.txt")
        if re.search(r"(?<![a-z_])farming_village(?![a-z_])", path.read_text(encoding="utf-8-sig", errors="replace"))
    ]
    assert hits == []
    for path in (MOD_ROOT / "main_menu" / "localization").rglob("*.yml"):
        assert not re.search(r"(?m)^\s*farming_village(_desc)?:", path.read_text(encoding="utf-8-sig", errors="replace")), path


def test_gated_chains_share_their_gates_on_every_tier(table: crop_farms.CropTable) -> None:
    for crop in table.crops:
        bodies = [_blueprint(table.building(crop, tier))["building"]["body"] for tier in crop_farms.TIERS]
        countries = {_block(body, "country_potential") for body in bodies}

        # the first tier keeps the crop's rule; the upgrades add their own sites to it (tests/test_staple_sites.py)
        # and it alone keeps to its own farm land (tests/test_own_farm_land.py)
        assert _block(bodies[0], "location_potential") == (
            f"location_potential = {{\n    pp_{crop.stem}_farm_location_potential = yes\n    pp_farm_land_for_{crop.good} = yes\n}}")
        for tier, body in zip(crop_farms.TIERS, bodies):
            potential = _block(body, "location_potential")
            for entry in crop_farms.location_potential_entries(table, crop, tier):
                assert f"{entry} = yes" in potential, (crop.stem, tier, entry)
        if crop.gated:
            assert len(countries) == 1
            country = countries.pop()
            assert f"pp_{crop.stem}_native_country = yes" in country
            assert f"has_advance = {table.general_advance(crop)}" in country
        else:
            assert countries == {None}


def test_general_crop_advances_have_configured_age_and_non_native_potential(table: crop_farms.CropTable) -> None:
    for crop in table.crops:
        if not crop.gated:
            continue
        key = table.general_advance(crop)
        spec = table.unlocks["general"][crop.good]
        advancements = {item["key"]: item["body"] for item in _blueprint(table.building(crop, 0)).get("advancements", [])}
        body = advancements[key]

        assert re.search(rf"(?m)^age = {spec['age']}$", body)
        assert re.search(rf"(?m)^requires = {spec['requires']}$", body)
        potential = _block(body, "potential")
        assert "exists = capital" in potential
        assert "NOT = {" in potential and "original_capital ?= {" in potential
        # the farms are gated by country_potential; only other buildings' configured methods are unlocked here
        assert re.findall(r"(?m)^unlock_production_method = (\S+)$", body) == list(spec.get("unlock_production_methods", ()))
        assert "unlock_building" not in body


def test_native_country_triggers_list_the_derived_gates(table: crop_farms.CropTable) -> None:
    text = (MOD_ROOT / crop_farms.TRIGGERS_RELATIVE_PATH).read_text(encoding="utf-8-sig")
    gates = crop_farms.current_gates(ROOT, PROJECT, table)

    for crop in table.crops:
        trigger = _block(text, crop_farms.location_trigger(crop))
        assert trigger is not None and "is_ownable = yes" in trigger
        top_level_base = re.search(r"(?m)^\tpp_general_farmable_food_location_potential = yes$", trigger) is not None
        assert top_level_base != crop.location_rule_standalone   # cattle carries its own pasture-or-farmable rule
        native = _block(text, crop_farms.native_trigger(crop))
        if not crop.gated:
            assert native is None
            continue
        gate = gates[crop.good]
        assert "original_capital ?= {" in native
        for subcontinent in gate.subcontinents:
            assert f"sub_continent = sub_continent:{subcontinent}" in native
        for region in gate.regions:
            assert f"region = region:{region}" in native


def test_every_crop_farm_has_base_cultivation_and_provisioning_slots(table: crop_farms.CropTable) -> None:
    for crop in table.crops:
        for tier in crop_farms.TIERS:
            building = table.building(crop, tier)
            slots = [slot["methods"] for slot in _blueprint(building)["building"]["production_method_slots"]]

            # production-gate order: base slot first, then cultivation, Provisioning last (farm v3: Provision takes a
            # token of the crop, so it is the gate and stays open at any crop price; no Market leg; the AI's price
            # response is ai_construct_weight)
            assert slots[0] == [f"pp_{building}_base"]
            cultivation = [f"pp_{building}_no_cultivation", *(f"pp_{building}_{m.key}" for m in crop.tier_methods(tier))]
            assert sorted(slots[-2]) == sorted(cultivation) and slots[-2][0] == cultivation[0]
            assert slots[-1] == [f"pp_{building}_provision"]
            assert _blueprint(building)["gate_method"] == f"pp_{building}_provision"
            assert len(slots) == (4 if crop_farms.has_beekeeping(table, crop, tier) else 3)


def test_every_crop_farm_carries_its_price_weight(table: crop_farms.CropTable) -> None:
    from types import SimpleNamespace

    from prosper_or_perish_constructor import age_food

    import tomllib

    from prosper_or_perish_constructor.production_labour import stockpile_price_raise

    # [stockpile_prices]: the engine's default prices are raised, the weight multiplies the raise back in
    raw = tomllib.loads(PROJECT.read_text(encoding="utf-8-sig"))
    raises = {crop.good: stockpile_price_raise(raw, crop.good) for crop in table.crops}
    context = SimpleNamespace(age_food=age_food.load_config(PROJECT), price_raise=raises)
    for crop in table.crops:
        for tier in crop_farms.TIERS:
            body = _blueprint(table.building(crop, tier))["building"]["body"]
            assert "\n".join(crop_farms.ai_construct_weight_lines(table, crop, tier, context)) in body
            rows = [row.strip() for row in body.splitlines()]
            after = rows[rows.index(f'divide = "default_price(goods:{crop.good})"') + 1]
            assert (after == f"multiply = {crop_farms._num(raises[crop.good])}") == (raises[crop.good] != 1.0)
            if tier:   # [age_food] upgrade weight where the previous tier stands
                assert f"has_building = building_type:{table.building(crop, tier - 1)}" in body
            assert f'"market.market_price(goods:{crop.good})"' in body
            assert f"modifier:local_{crop.good}_output_modifier" in body and "scope:owner.monthly_income_total" in body


def test_tier_advances_unlock_the_tier_of_every_chain(table: crop_farms.CropTable) -> None:
    for tier in (1, 2, 3):
        key = table.tier_advance(tier)
        host = _blueprint(table.building(table.crop("wheat"), tier))
        body = next(item["body"] for item in host["advancements"] if item["key"] == key)

        assert re.findall(r"(?m)^unlock_building = (\w+)$", body) == [table.building(crop, tier) for crop in table.crops]


def test_cultivation_advances_unlock_exactly_the_methods_that_name_them(table: crop_farms.CropTable) -> None:
    wheat = table.crop("wheat")
    advancements = {
        item["key"]: item["body"]
        for tier in crop_farms.TIERS
        for item in _blueprint(table.building(wheat, tier)).get("advancements", [])
    }
    expected = crop_farms.cultivation_advance_methods(table)

    assert set(expected) == {"pp_heavy_plough", "pp_improved_rotations", "pp_water_lifting"}
    for key, methods in expected.items():
        assert methods
        assert re.findall(r"(?m)^unlock_production_method = (\w+)$", advancements[key]) == methods
    named = {
        f"pp_{table.building(crop, m.tier)}_{m.key}" for crop in table.crops for m in crop.methods if m.advance
    }
    assert named == {method for methods in expected.values() for method in methods}


def test_cultivation_advances_load_after_the_advance_they_require(table: crop_farms.CropTable) -> None:
    # the game resolves `requires` in load order (advance files alphabetically, entries in file order)
    order: list[str] = []
    for path in sorted(ADVANCES_ROOT.glob("*.txt")):
        order.extend(re.findall(r"(?m)^(\w+) = \{", path.read_text(encoding="utf-8-sig")))
    for key, spec in table.raw["advances"].items():
        required = str(spec["requires"])
        if required in order:  # constructor advance; vanilla ones load before the mod
            assert order.index(required) < order.index(key), (key, required)


def test_generated_mod_advances_match_the_crop_blueprints(table: crop_farms.CropTable) -> None:
    for crop in table.crops:
        for tier in crop_farms.TIERS:
            template = load_template(BLUEPRINTS / f"{table.building(crop, tier)}.yml")
            if not template.advancements:
                continue
            generated = (ADVANCES_ROOT / f"pp_{template.output_tag}.txt").read_text(encoding="utf-8-sig")
            assert render_advancements(template).strip() in generated


def test_farm_capacity_tooltip_rows_have_localization() -> None:
    # 2026-10-23 (Jan): every farm max level reads in levels of that farm, "Free Arable Land" plus the farm's own
    # levels, each one row (read through this.)
    text = FARMING_CAPACITY_VALUES.read_text(encoding="utf-8-sig")
    keys = set(re.findall(r'desc = "((?:PP_)?BUILDING_LEVEL_\w+)"', text))
    localized: set[str] = set()
    for path in ENGLISH_LOCALIZATION.glob("*.yml"):
        localized.update(re.findall(r"(?m)^\s+((?:PP_)?BUILDING_LEVEL_\w+):", path.read_text(encoding="utf-8-sig")))

    assert {"BUILDING_LEVEL_WB_FREE_FARMLAND", "PP_BUILDING_LEVEL_FARM_OWN_LEVELS"} <= keys
    for key in crop_farms.crop_buildings(crop_farms.load_crop_table(ROOT)):
        assert f"value = this.farm_capacity_max_{key}_own_levels" in text, key
    assert sorted(keys - localized) == []


# ------------------------------------------------------------------------------------- farm trade-off (2026-10-03)
def _method_values(body: str) -> dict[str, dict[str, float | str]]:
    """Every production method block of a blueprint body: its goods amounts, produced good and output."""
    methods: dict[str, dict[str, float | str]] = {}
    for name, inner in re.findall(r"(?m)^\s*(pp_\w+) = \{\n(.*?)^\s*\}", body, flags=re.S):
        values: dict[str, float | str] = {}
        for key, value in re.findall(r"(?m)^\s*(\w+) = ([\w.]+)\s*$", inner):
            if key in {"category", "debug_max_profit", "icon_type", "icon"}:
                continue
            values[key] = value if key == "produced" else float(value)
        methods[name] = values
    return methods


def _flat_food(body: str) -> float:
    modifier = body[body.index("\nmodifier = {"):]
    return float(re.search(r"local_monthly_food = ([\d.]+)", modifier).group(1))


def test_late_tiers_make_part_of_their_food_as_province_food(table: crop_farms.CropTable) -> None:
    """tier_province_food_share: the late tiers make that share of their food per level at 12 stored months as Province
    Food, the total stays the age's flat food + the plain Provision; the other tiers keep the plain rule.
    2026-12-05 (food test set F2): tier_food_scale scales the total of each tier. 2026-12-08: with that cut 0.55 no
    longer paid the late tiers' crews in a poor harvest and an upgrade earned less than the farm it replaced, so the
    shares are 0.435 / 0.78 / 0.85 for tiers 1-3 (the same food, more of it as Province Food)."""
    shares = {tier: provisioning.crop_province_food_share(tier) for tier in crop_farms.TIERS}
    assert shares[0] is None and [float(shares[tier]) for tier in (1, 2, 3)] == [0.435, 0.78, 0.85]
    for crop in table.crops:
        for tier in crop_farms.TIERS:
            building = table.building(crop, tier)
            body = _blueprint(building)["building"]["body"]
            methods = _method_values(body)
            base = float(methods[f"pp_{building}_base"]["output"])
            provision = float(methods[f"pp_{building}_provision"]["output"])
            plain = float(provisioning.crop_provisioning_amounts(base, provisioning.provisioned_good_price(crop.good)).output)
            scale = float(provisioning.crop_tier_food_scale(tier))
            age_flat = float(provisioning.crop_tier_flat_food(tier)) * scale
            plain *= scale
            flat = _flat_food(body)
            assert flat + provision == pytest.approx(age_flat + plain, abs=0.002), building   # same food at 12 months
            if shares[tier] is None:
                assert provision == pytest.approx(plain, abs=0.001) and flat == pytest.approx(age_flat, abs=0.001), building
            else:
                assert provision / (flat + provision) == pytest.approx(float(shares[tier]), abs=0.001), building


def test_tier_advances_add_a_little_crop_farm_output(table: crop_farms.CropTable) -> None:
    """The late tier advances carry global_<good>_output_modifier of every crop farm good (farming advances: only the
    crop farms' goods, each a staple food on the store curve with the crop farms' one factor)."""
    from prosper_or_perish_constructor import stored_food

    goods = crop_farms.crop_farm_output_goods(table)
    config = stored_food.load_config(PROJECT)
    assert set(goods) < set(config.staple_goods)
    assert {config.factor(good) for good in goods} == {config.staple_factor}
    for tier in (1, 2, 3):
        key = table.tier_advance(tier)
        generated = (ADVANCES_ROOT / f"pp_wheat_farm_tier{tier}.txt").read_text(encoding="utf-8-sig")
        block = generated[generated.index(f"{key} = {{"):]
        block = block[: block.index("\n}")]
        lines = dict(re.findall(r"(?m)^global_(\w+)_output_modifier = ([\d.]+)$", block))
        expected = {1: {}, 2: {good: "0.05" for good in goods}, 3: {good: "0.05" for good in goods}}[tier]
        assert lines == expected, key


def test_crop_farm_weights_read_the_land_without_the_store_line(table: crop_farms.CropTable) -> None:
    """The store curve's crop line is part of modifier:local_<good>_output_modifier but is not land: every crop farm's
    ai_construct_weight takes the province's line out (pp_stored_food_staple_line, one branch per Stored Food step)."""
    from prosper_or_perish_constructor import stored_food

    for crop in table.crops:
        for tier in crop_farms.TIERS:
            body = _blueprint(table.building(crop, tier))["building"]["body"]
            assert (f"add = modifier:local_{crop.good}_output_modifier subtract = {stored_food.STAPLE_LINE_VALUE}" in body)
    text = (MOD_ROOT / stored_food.SCRIPT_VALUES).read_text(encoding="utf-8-sig")
    block = text[text.index(f"\n{stored_food.STAPLE_LINE_VALUE} = {{"):]
    adds = [float(v) for v in re.findall(r"add = (-?[\d.]+) \}", block[: block.index("\n}")])]
    assert adds == stored_food.staple_line_by_step(stored_food.load_config(PROJECT))
    assert adds[0] < 0 == adds[12] < adds[24]


def test_staple_farms_keep_their_crews_at_low_stores(table: crop_farms.CropTable) -> None:
    """The farm trade-off's promise (Jan, 2026-10-03): at 0-12 stored months, where the farms must feed the province,
    no crop farm loses money, so none lays off workers, on land 0 in a harvest of -0.5 or on land -0.10 in a harvest
    of -0.4, with the cultivation it runs held (the AI moves one building a month off a losing method). Default
    prices, labour at its floor, Province Food at 0.10, the tier advances' staple output counted. Worse land and worse
    harvests may lay off workers (Jan: fine), and so may a full store on bad land."""
    from prosper_or_perish_constructor import production_labour, store_lever, stored_food

    config = stored_food.load_config(PROJECT)
    prices = dict(production_labour.load_prices(ROOT, PROJECT))
    prices["manual_labor"] *= production_labour.load_config(PROJECT).price_floor_share
    tech = {tier: sum(float(table.raw["tier_advance"][table.tier_advance(t)].get("crop_farm_output", 0) or 0)
                      for t in range(1, tier + 1)) for tier in crop_farms.TIERS}
    worst = []
    for crop in table.crops:
        for tier in crop_farms.TIERS:
            building = table.building(crop, tier)
            methods = _method_values(_blueprint(building)["building"]["body"])
            base = methods[f"pp_{building}_base"]
            provision = methods[f"pp_{building}_provision"]
            worked = [m for name, m in methods.items() if m.get("produced") == crop.good and name != f"pp_{building}_base"
                      and not name.endswith("_provision")]
            assert worked, building
            price = prices[crop.good]

            def cost(method: dict) -> float:
                return sum(float(v) * prices[k] for k, v in method.items() if k not in {"produced", "output"})

            for land, harvest in ((0.0, -0.5), (-0.10, -0.4)):
                for months in range(13):
                    pool = max(0.0, 1 + land + harvest + tech[tier] + stored_food.staple_line(config, months))
                    food = float(provision["output"]) * max(0.0, 1 + stored_food.province_food_line(config, months))
                    fixed = (float(base["output"]) * pool * price - cost(base) + food * store_lever.FOOD_PRICE
                             - cost(provision))
                    for method in worked:
                        profit = fixed + float(method["output"]) * pool * price - cost(method)
                        worst.append((round(profit, 4), building, land, harvest, months))
    losing = [row for row in worst if row[0] < 0]
    assert losing == [], losing[:10]


def test_upper_tiers_stop_where_the_line_has_no_hands(table: crop_farms.CropTable) -> None:
    """2026-12-16 (Jan): the engine skips its worker check while a predecessor stands, so an upgrade line could stack
    levels nobody works (Venice 1832: model farms 7.6 M places, 1.7 M workers). Every tier above the first carries a
    veto on its staffing value, the value counts the whole line's workers and the tier's places with what is under
    construction, and the upgrade bonus needs the same room."""
    values = crop_farms.render_staffing_values(table)
    for crop in table.crops:
        line = [table.building(crop, tier) for tier in crop_farms.TIERS]
        for tier in crop_farms.TIERS[1:]:
            building = table.building(crop, tier)
            name = crop_farms.staffing_value(building)
            body = _blueprint(building)["building"]["body"]
            assert f"if = {{ limit = {{ {name} <= 0 }} multiply = 0 subtract = " in body
            assert f"{name} > 0 }} add = " in body
            block = values.split(f"\n{name} = {{\n", 1)[1].split("\n}\n", 1)[0]
            assert block.startswith("\tvalue = pp_subsistence_peasants\n")
            assert all(f"building_type = building_type:{other}" in block.split("\n")[1] for other in line)
            size = crop_farms._num(float(table.tier_value("tier_employment_size", tier)))
            assert f"limit = {{ building_type = building_type:{building} }}" in block
            assert f"subtract = {{ value = building_levels_under_construction multiply = {size} }}" in block
        assert f"\n{crop_farms.staffing_value(line[0])} = {{" not in values   # the first tier keeps the plain no-hands rule
