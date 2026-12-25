from __future__ import annotations

from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList, Value
from eu5gameparser.load_order import LoadOrderConfig, load_merged_directory, load_profile
from prosper_or_perish_constructor.rgo_cost_redirects import (
    RGO_BUILDING_COST_GROUPS,
    RGO_COST_MODIFIERS,
    RGO_COST_REDIRECT_COLLECTIONS,
    RGO_COST_REDIRECT_FALLBACK_MODIFIER,
    RGO_COST_REDIRECT_FILE,
    RGO_COST_REDIRECT_REPLACE_COLLECTIONS,
    RGO_REDIRECT_COMPENSATIONS,
    RGO_METHODS,
    RGO_REDIRECT_OBJECTIVE,
    classify_pop_rgo_building_cost_targets,
    collect_active_rgo_cost_assignments,
    _fallback_rural_efficiency_value,
    _mod_replaced_keys,
)


ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
LOAD_ORDER = ROOT / "constructor.load_order.toml"
EXPECTED_NO_EFFECT_RGO_REDIRECT_ADVANCES: set[str] = set()


def test_pop_rgo_building_cost_classification_uses_raw_material_methods() -> None:
    profile = load_profile("constructor", LOAD_ORDER)

    classification = classify_pop_rgo_building_cost_targets(profile, MOD_ROOT)
    modifiers_by_method = classification.modifiers_by_method()

    assert RGO_BUILDING_COST_GROUPS == {
        "farming": "pp_rgo_farming_building_cost_group",
        "mining": "pp_rgo_mining_building_cost_group",
        "hunting": "pp_rgo_hunting_building_cost_group",
        "gathering": "pp_rgo_gathering_building_cost_group",
        "forestry": "pp_rgo_forestry_building_cost_group",
    }
    assert set(modifiers_by_method) == set(RGO_METHODS)
    # Improvement buildings are gated by World Builder attributes, not by the RGO, so no priced targets remain.
    assert all(not values for values in modifiers_by_method.values())

    # Objective: classify PoP raw-material buildings even when they are not
    # price-modifier targets yet, so a future price pass can wire them in.
    assert {method for methods in classification.unpriced_buildings.values() for method in methods} == set(
        RGO_METHODS
    )
    assert classification.unpriced_buildings["alum_works"] == ("gathering", "mining")
    assert classification.unpriced_buildings["cocoa_grove"] == ("farming",)
    assert classification.unpriced_buildings["ivory_hunting_camp"] == ("hunting",)
    assert classification.unpriced_buildings["lumber_mill"] == ("forestry",)
    assert classification.unpriced_buildings["clay_pit"] == ("gathering",)
    assert classification.unclassified_price_buildings == {
        "bund": "pp_bund_price",

        "field_drainage": "pp_field_drainage_price",
        "field_management": "pp_field_management_price",
        "field_management_convertible": "pp_field_management_convertible_price",
        "field_management_improved": "pp_field_management_improved_price",
        "incamisana": "pp_incamisana_price",
        "irrigated_fields": "pp_irrigated_fields_price",
        "settlement_building": "pp_settlement_building_price",
        "paddy_water_control": "pp_paddy_water_control_price",
        "double_cropped_fields": "pp_double_cropped_fields_price",
        "garden_fields": "pp_garden_fields_price",
        "winter_cropped_paddies": "pp_winter_cropped_paddies_price",
        "double_rice_paddies": "pp_double_rice_paddies_price",
        "land_clearance": "pp_land_clearance_price",
        "qanats": "pp_qanats_price",
        "irrigation_systems": "pp_irrigation_systems_price",
        "jiangnan_canal_network": "pp_jiangnan_canal_network_price",
        "jiangnan_hill_terraces": "pp_jiangnan_hill_terraces_price",
        "khmer_baray": "pp_khmer_baray_price",
        "polders": "pp_polders_price",
        "terraces": "pp_terraces_price",
        "victualling_yard": "pp_victualling_yard_price",
        "purveyors_store": "pp_purveyors_store_price",
        "grange": "pp_grange_price",
        "tavern": "pp_tavern_price",
        "pp_alms_kitchen": "pp_alms_kitchen_price",  # clergy estate kitchen (2026-12-09)
        "granary": "pp_granary_price",   # own price since 2026-10-06 (af413ddc: 75 gold, province capitals only)

        "hired_labor_yard": "pp_hired_labor_yard_price",
        "rural_daywork_yard": "pp_rural_daywork_yard_price",
        "slave_labor_yard": "pp_slave_labor_yard_price",

        # Society of Sciences (2026-11-28, Jan): its own price, rising with every level
        "pp_academy_of_sciences": "pp_academy_of_sciences_price",
        # education buildings in half steps (2026-11-29, Jan): a cheap first level, +25 % per level standing
        "pp_village_school": "pp_village_school_price",
        "pp_trade_school": "pp_trade_school_price",
        "library": "pp_library_price",
        "university": "pp_university_price",

        # merchant houses (2026-11-24, Jan): one step = 10 vanilla Fondaco levels of price
        "trade_office": "pp_trade_office_price",
        "fondaco": "pp_fondaco_price",
        "hanseatic_kontor": "pp_hanseatic_kontor_price",

        # the Hansa's buildings in its member towns (2026-11-25, Jan)
        "hanseatic_shipwright_guild": "pp_hanseatic_shipwright_guild_price",
        "hsa_burgtor": "pp_hsa_burgtor_price",
    }


def test_active_rgo_cost_assignments_are_generated_redirect_dependencies() -> None:
    profile = load_profile("constructor", LOAD_ORDER)
    assignments = collect_active_rgo_cost_assignments(profile)
    classification = classify_pop_rgo_building_cost_targets(profile, MOD_ROOT)
    modifiers_by_method = classification.modifiers_by_method()
    generated = _generated_redirect_blocks()

    # EU5 1.4 added 15 country/culture advances and two static modifiers that cut RGO expansion cost.
    # Pasture Access is redirected by hand since 2026-10-11 (pp_estate_privilege_adjustments.txt), Efficient Mining
    # since 2026-10-24 (pp_local_resource_productivity_advances.txt): blocks the mod replaces keep one owner.
    # Zero RGO branch (2026-12-03): the five expand-operations parliament issues are replaced (chance 0) and carry their
    # redirect by hand (pp_expand_operations_off.txt), one per method.
    assert len(assignments) == 68
    assert Counter(assignment.method for assignment in assignments) == {
        "farming": 34,
        "mining": 22,
        "forestry": 5,
        "hunting": 4,
        "gathering": 3,
    }

    # The engine ignores an inject into a block the mod replaces; those entries are rewritten whole (TRY_REPLACE).
    mod_replaced = {
        (scope, collection, key)
        for scope, collection in RGO_COST_REDIRECT_COLLECTIONS
        for key in _mod_replaced_keys(profile, scope, collection)
    }
    assert ("in_game", "advances", "efficient_mining") in mod_replaced
    for patch, expected_values in _expected_patch_values(assignments, modifiers_by_method, mod_replaced).items():
        scope, collection, top_key, nested_path = patch
        leaf = _generated_leaf(generated, scope, collection, top_key, nested_path)
        actual_values = _numeric_values(leaf)
        for key, expected_value in expected_values.items():
            assert abs(actual_values[key] - expected_value) < 1e-9, (
                f"{scope}/{collection}/{top_key}/{'/'.join(nested_path)} {key}"
            )


def test_generated_rgo_cost_redirects_net_vanilla_rgo_expansion_cost_to_zero() -> None:
    profile = load_profile("constructor", LOAD_ORDER)
    assignments = collect_active_rgo_cost_assignments(profile)
    expected_expand_keys = {
        (assignment.scope, assignment.collection, assignment.path[0], assignment.path[1:-1], assignment.modifier)
        for assignment in assignments
    }

    for scope, collection, top_key, nested_path, modifier in sorted(expected_expand_keys):
        merged_entry = _merged_entry(profile, scope, collection, top_key)
        assert isinstance(merged_entry.value, CList)
        leaf = _nested_block(merged_entry.value, nested_path)
        assert leaf is not None, f"missing merged path {scope}/{collection}/{top_key}/{nested_path}"
        assert abs(_numeric_values(leaf)[modifier]) < 1e-9, (
            f"{scope}/{collection}/{top_key}/{'/'.join(nested_path)} {modifier}"
        )


def test_rgo_redirect_compensations_remain_effective_in_merged_data() -> None:
    profile = load_profile("constructor", LOAD_ORDER)

    for (scope, collection, top_key, nested_path), expected_modifiers in RGO_REDIRECT_COMPENSATIONS.items():
        merged_entry = _merged_entry(profile, scope, collection, top_key)
        assert isinstance(merged_entry.value, CList)
        leaf = _nested_block(merged_entry.value, nested_path)
        assert leaf is not None, f"missing merged path {scope}/{collection}/{top_key}/{nested_path}"
        actual_values = _numeric_values(leaf)
        for modifier, expected_value in expected_modifiers:
            assert abs(actual_values[modifier] - expected_value) < 1e-9, (
                f"{scope}/{collection}/{top_key}/{'/'.join(nested_path)} {modifier}"
            )


def test_no_effect_rgo_redirect_advances_are_explicitly_catalogued() -> None:
    profile = load_profile("constructor", LOAD_ORDER)
    assignments = collect_active_rgo_cost_assignments(profile)
    redirected_advances = {
        assignment.path[0]
        for assignment in assignments
        if assignment.scope == "in_game" and assignment.collection == "advances"
    }
    merged_advances = {
        entry.key: entry
        for entry in load_merged_directory(profile, "advances", scope="in_game").entries
    }
    cost_modifiers = set(RGO_COST_MODIFIERS.values())
    no_effect_advances = set()

    for key in redirected_advances:
        entry = merged_advances[key]
        assert isinstance(entry.value, CList)
        active_non_cost_effects = {
            modifier: value
            for modifier, value in _numeric_values(entry.value).items()
            if modifier not in cost_modifiers and abs(value) > 1e-9
        }
        if not active_non_cost_effects:
            no_effect_advances.add(key)

    assert no_effect_advances == EXPECTED_NO_EFFECT_RGO_REDIRECT_ADVANCES


def test_generated_rgo_cost_redirect_files_state_objective_and_do_not_define_fake_groups() -> None:
    redirect_files = _generated_redirect_files()
    assert redirect_files
    fake_group_keys = set(RGO_BUILDING_COST_GROUPS.values())

    for path in redirect_files:
        text = path.read_text(encoding="utf-8-sig")
        assert f"# Objective: {RGO_REDIRECT_OBJECTIVE}." in text
        assert "TRY_INJECT:" in text or "TRY_REPLACE:" in text
        assert fake_group_keys.isdisjoint(set(_top_level_patch_keys(path)))
        for fake_group_key in fake_group_keys:
            assert fake_group_key not in text


def test_generated_law_rgo_cost_redirects_replace_law_groups_instead_of_injecting_options() -> None:
    path = MOD_ROOT / "in_game" / "common" / "laws" / RGO_COST_REDIRECT_FILE
    text = path.read_text(encoding="utf-8-sig")

    assert "TRY_INJECT:" not in text
    assert {entry.key for entry in parse_file(path).entries} == {
        "TRY_REPLACE:legal_code_law",
        "TRY_REPLACE:mesta_council_law",
        "TRY_REPLACE:mining_law",
    }
    assert "german_mining_law" in text
    assert "novo_brdo_mining_law" in text
    assert "burghers_mining_law" in text
    assert "zimbabwe_mining_law" in text
    assert "expand_rgo_mining_cost_modifier" not in text
    assert "expand_rgo_farming_cost_modifier" not in text
    assert RGO_COST_REDIRECT_FALLBACK_MODIFIER in text


def test_generated_estate_privilege_rgo_cost_redirects_replace_instead_of_injecting() -> None:
    path = MOD_ROOT / "in_game" / "common" / "estate_privileges" / RGO_COST_REDIRECT_FILE
    text = path.read_text(encoding="utf-8-sig")

    assert "TRY_INJECT:" not in text
    assert {entry.key for entry in parse_file(path).entries} == {
        "TRY_REPLACE:hab_tractatus_incorporalibus",
    }
    assert "estate = peasants_estate" in text
    assert "global_peasants_estate_power" in text
    assert "expand_rgo_farming_cost_modifier" not in text
    assert "pp_irrigated_fields_price_cost_modifier" not in text
    assert RGO_COST_REDIRECT_REPLACE_COLLECTIONS == frozenset({"estate_privileges", "laws"})


def test_pasture_access_is_redirected_by_hand() -> None:
    # Tribes privileges carry a research row that an inject cannot add to a replaced block, so Pasture Access is
    # replaced by hand with the redirect already applied; the generator must find no cost modifier left in it.
    path = MOD_ROOT / "in_game" / "common" / "estate_privileges" / "pp_estate_privilege_adjustments.txt"
    text = path.read_text(encoding="utf-8-sig")
    block = text[text.index("TRY_REPLACE:tribes_pasture_access"):]
    block = block[: block.index("\n}") + 2]
    assert "expand_rgo_farming_cost_modifier" not in block
    assert "global_rural_build_buildings_efficiency = 0.01" in block
    assert "research_speed = -0.075" in block


def test_efficient_mining_is_redirected_by_hand_and_never_replaced_twice() -> None:
    # The mod REPLACEs efficient_mining by hand; a generated TRY_REPLACE of the same block would be a second owner.
    path = MOD_ROOT / "in_game" / "common" / "advances" / "pp_local_resource_productivity_advances.txt"
    block = {entry.key: entry.value for entry in parse_file(path).entries}["REPLACE:efficient_mining"]
    values = _numeric_values(block)
    assert "expand_rgo_mining_cost_modifier" not in values
    assert values[RGO_COST_REDIRECT_FALLBACK_MODIFIER] == _fallback_rural_efficiency_value(-0.1)
    assert values["global_copper_output_modifier"] == 0.1

    profile = load_profile("constructor", LOAD_ORDER)
    generated = _generated_redirect_blocks()
    for scope, collection in RGO_COST_REDIRECT_COLLECTIONS:
        replaced = _mod_replaced_keys(profile, scope, collection)
        assert replaced.isdisjoint(generated.get((scope, collection), {})), (scope, collection)


def test_mod_replaces_keep_what_dlcs_inject() -> None:
    # DLC folders load before the mod and INJECT into vanilla blocks (Across the Pillars adds legal code policies); a
    # (TRY_)REPLACE of such a block, by hand or generated, drops them unless it carries every injected entry itself.
    dlc_root = LoadOrderConfig.load(LOAD_ORDER).vanilla_root / "game" / "dlc"
    injected: dict[tuple[str, str], set[str]] = defaultdict(set)
    for path in dlc_root.glob("*/*/common/*/*.txt"):
        folder = path.parent.relative_to(path.parents[3]).as_posix()
        for entry in parse_file(path).entries:
            prefix, _, key = entry.key.rpartition(":")
            if prefix in {"INJECT", "TRY_INJECT"} and isinstance(entry.value, CList):
                injected[(folder, key)].update(child.key for child in entry.value.entries)
    assert injected, f"no DLC injects found under {dlc_root}"

    dropped = []
    for path in MOD_ROOT.glob("*/common/*/*.txt"):
        folder = path.parent.relative_to(MOD_ROOT).as_posix()
        for entry in parse_file(path).entries:
            prefix, _, key = entry.key.rpartition(":")
            if prefix in {"REPLACE", "TRY_REPLACE"} and (folder, key) in injected:
                carried = {child.key for child in entry.value.entries}
                dropped += [f"{folder}/{key}: {child}" for child in sorted(injected[(folder, key)] - carried)]
    assert not dropped


def test_generated_redirects_write_each_modifier_once_per_block() -> None:
    # Two redirected lines in one block (parl_rural_crafts_mod, laws_of_burgos) sum into one line.
    written = {RGO_COST_REDIRECT_FALLBACK_MODIFIER, *RGO_COST_MODIFIERS.values()}

    def duplicates(block: CList, where: str) -> list[str]:
        found = [
            f"{where}: {key}"
            for key, count in Counter(entry.key for entry in block.entries if not isinstance(entry.value, CList)).items()
            if count > 1 and key in written
        ]
        for entry in block.entries:
            if isinstance(entry.value, CList):
                found.extend(duplicates(entry.value, f"{where}/{entry.key}"))
        for item in block.items:
            if isinstance(item, CList):
                found.extend(duplicates(item, where))
        return found

    offenders = [
        offender
        for (scope, collection), blocks in _generated_redirect_blocks().items()
        for top_key, block in blocks.items()
        for offender in duplicates(block, f"{scope}/{collection}/{top_key}")
    ]
    assert offenders == []
    laws = (MOD_ROOT / "in_game" / "common" / "laws" / RGO_COST_REDIRECT_FILE).read_text(encoding="utf-8-sig")
    assert f"{RGO_COST_REDIRECT_FALLBACK_MODIFIER} = 0.2" in laws


def test_rural_efficiency_fallback_is_half_magnitude_rounded_to_two_decimals() -> None:
    assert _fallback_rural_efficiency_value(-0.025) == 0.01
    assert _fallback_rural_efficiency_value(0.2) == -0.1
    assert _fallback_rural_efficiency_value(0.15) == -0.08
    assert _fallback_rural_efficiency_value(0.33) == -0.17


def _expected_patch_values(
    assignments,
    modifiers_by_method: dict[str, tuple[str, ...]],
    mod_replaced: set[tuple[str, str, str]] = frozenset(),
) -> dict[tuple[str, str, str, tuple[str, ...]], dict[str, float]]:
    expected: dict[tuple[str, str, str, tuple[str, ...]], dict[str, float]] = defaultdict(
        lambda: defaultdict(float)
    )
    for assignment in assignments:
        patch = (
            assignment.scope,
            assignment.collection,
            assignment.path[0],
            assignment.path[1:-1],
        )
        if (
            assignment.collection not in RGO_COST_REDIRECT_REPLACE_COLLECTIONS
            and patch[:3] not in mod_replaced
        ):
            expected[patch][RGO_COST_MODIFIERS[assignment.method]] += -assignment.value
        priced = modifiers_by_method[assignment.method]
        if priced:
            for modifier_key in priced:
                expected[patch][modifier_key] += assignment.value
        else:
            expected[patch][RGO_COST_REDIRECT_FALLBACK_MODIFIER] += (
                _fallback_rural_efficiency_value(assignment.value)
            )
    for patch, compensations in RGO_REDIRECT_COMPENSATIONS.items():
        for modifier_key, value in compensations:
            expected[patch][modifier_key] += value
    return {patch: dict(values) for patch, values in expected.items()}


def _generated_redirect_blocks() -> dict[tuple[str, str], dict[str, CList]]:
    generated: dict[tuple[str, str], dict[str, CList]] = {}
    for scope, collection in RGO_COST_REDIRECT_COLLECTIONS:
        path = MOD_ROOT / scope / "common" / collection / RGO_COST_REDIRECT_FILE
        if not path.is_file():
            continue
        blocks: dict[str, CList] = {}
        for entry in parse_file(path).entries:
            top_key = _top_level_key(entry.key)
            assert isinstance(entry.value, CList)
            blocks[top_key] = entry.value
        generated[(scope, collection)] = blocks
    return generated


def _generated_redirect_files() -> list[Path]:
    return [
        MOD_ROOT / scope / "common" / collection / RGO_COST_REDIRECT_FILE
        for scope, collection in RGO_COST_REDIRECT_COLLECTIONS
        if (MOD_ROOT / scope / "common" / collection / RGO_COST_REDIRECT_FILE).is_file()
    ]


def _generated_leaf(
    generated: dict[tuple[str, str], dict[str, CList]],
    scope: str,
    collection: str,
    top_key: str,
    nested_path: tuple[str, ...],
) -> CList:
    try:
        top = generated[(scope, collection)][top_key]
    except KeyError as error:
        raise AssertionError(f"missing generated patch for {scope}/{collection}/{top_key}") from error
    leaf = _nested_block(top, nested_path)
    if leaf is None:
        raise AssertionError(f"missing generated nested path {scope}/{collection}/{top_key}/{nested_path}")
    return leaf


def _merged_entry(profile, scope: str, collection: str, top_key: str):
    entry = _merged_index(profile, scope, collection).get(top_key)
    if entry is None:
        raise AssertionError(f"missing merged entry {scope}/{collection}/{top_key}")
    return entry


@cache
def _merged_index(profile, scope: str, collection: str):
    # The assertions look up hundreds of keys; merge each directory once.
    return {entry.key: entry for entry in load_merged_directory(profile, collection, scope=scope).entries}


def _nested_block(block: CList, nested_path: tuple[str, ...]) -> CList | None:
    current = block
    for key in nested_path:
        next_value = None
        for entry in current.entries:
            if entry.key == key and isinstance(entry.value, CList):
                next_value = entry.value
        if next_value is None:
            return None
        current = next_value
    return current


def _numeric_values(block: CList) -> defaultdict[str, float]:
    values: defaultdict[str, float] = defaultdict(float)
    for entry in block.entries:
        value = _scalar_float(entry.value)
        if value is not None:
            values[entry.key] += value
    return values


def _scalar_float(value: Value | None) -> float | None:
    if isinstance(value, bool) or isinstance(value, CList) or value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def _top_level_patch_keys(path: Path) -> list[str]:
    return [_top_level_key(entry.key) for entry in parse_file(path).entries]


def _top_level_key(raw_key: str) -> str:
    if ":" not in raw_key:
        return raw_key
    return raw_key.split(":", 1)[1]
