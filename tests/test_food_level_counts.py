"""The Cookshop cap counts whole building levels (food_level_counts.py, 2026-10-24).

The engine scales raw_modifier by input fulfilment, so the level counters the farms and Yards carry read under a level
whenever an input is short; the cap then floored below the kitchens the start setup placed at it.
"""

from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import food_level_counts

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"


def test_generated_counts_are_current_and_cover_every_counter_building():
    found = food_level_counts.counters(MOD_ROOT)
    tags = food_level_counts.tags(MOD_ROOT)
    text, counted = food_level_counts.render(found, tags)
    assert (MOD_ROOT / food_level_counts.OUTPUT).read_text(encoding="utf-8") == text
    assert counted["pp_location_farm_building_levels"] >= 40
    assert counted["pp_location_victualling_yard_building_levels"] >= 1
    # every counted type is read: by the one tag pass (it carries the tag) or by its own line
    tag = food_level_counts.TAGGED["pp_location_farm_building_levels"]
    farm = text[text.index("pp_location_farm_building_levels = {"):text.index("pp_location_victualling_yard_building_levels")]
    for key in found:
        if tags.get(key) and tag in tags[key] and f"has_tag = {tag}" in farm:
            assert f"has_building = building_type:{key} }}" not in text
        else:
            assert f"has_building = building_type:{key} }}" in text


def test_farm_count_walks_the_buildings_once_and_the_tag_marks_exactly_the_counted_types():
    """2026-12-17 (script cost): the farm count is one walk over the location's buildings by tag instead of a
    has_building line per type; the same sum only while the tag marks exactly the counted types at weight 1."""
    text = (MOD_ROOT / food_level_counts.OUTPUT).read_text(encoding="utf-8")
    farm = text[text.index("pp_location_farm_building_levels = {"):text.index("pp_location_victualling_yard_building_levels")]
    tag = food_level_counts.TAGGED["pp_location_farm_building_levels"]
    assert farm.count("every_buildings_in_location") == 1
    assert f"every_buildings_in_location = {{ limit = {{ has_tag = {tag} }} add = building_level }}" in farm
    found = food_level_counts.counters(MOD_ROOT)
    tags = food_level_counts.tags(MOD_ROOT)
    carriers = {key for key, held in tags.items() if held and tag in held}
    members = {key for key, per in found.items()
               if sum(per.get(name, 0.0) for name in food_level_counts.VALUES["pp_location_farm_building_levels"])}
    assert carriers <= members
    assert all(sum(found[key].values()) == 1 for key in carriers)
    for key in members - carriers:
        assert f"has_building = building_type:{key} }}" in farm


def test_tag_pass_falls_back_to_a_line_per_type_when_the_tags_do_not_line_up():
    found = {"a_farm": {"local_pp_farm_levels": 1.0}, "b_flock": {"local_pp_staple_levels": 1.0}}
    tag = food_level_counts.TAGGED["pp_location_farm_building_levels"]
    # one counted type without the tag: the pass plus its own line
    text, _ = food_level_counts.render(found, {"a_farm": frozenset({tag}), "b_flock": frozenset()})
    assert f"has_tag = {tag}" in text and "has_building = building_type:b_flock }" in text
    assert "has_building = building_type:a_farm }" not in text
    # a type that is not counted carries the tag: lines per type
    text, _ = food_level_counts.render(found, {"a_farm": frozenset({tag}), "b_flock": frozenset({tag}),
                                               "c_mill": frozenset({tag})})
    assert "has_tag" not in text and "has_building = building_type:a_farm }" in text
    # a tagged type counted at another weight: lines per type
    text, _ = food_level_counts.render({**found, "b_flock": {"local_pp_staple_levels": 2.0}},
                                       {"a_farm": frozenset({tag}), "b_flock": frozenset({tag})})
    assert "has_tag" not in text
    # an INJECT that writes tags on a type the tag appears on: lines per type
    text, _ = food_level_counts.render(found, {"a_farm": frozenset({tag}), "b_flock": None})
    assert "has_tag" not in text


def test_province_sums_read_whole_levels_never_the_scaled_counters():
    values = (MOD_ROOT / "in_game/common/script_values/pp_food_building_values.txt").read_text(encoding="utf-8-sig")
    for name in ("pp_province_farm_levels", "pp_province_victualling_yard_levels"):
        block = values[values.index(f"{name} = {{"):]
        block = block[:block.index("\n}\n")]
        assert "modifier:" not in block, name
        assert "_building_levels" in block, name


def test_render_weights_and_skips(tmp_path: Path):
    text, counted = food_level_counts.render({
        "a_farm": {"local_pp_farm_levels": 1.0},
        "b_flock": {"local_pp_staple_levels": 2.0},
        "c_yard": {"local_pp_victualling_yard_levels": 1.0},
    })
    assert counted == {"pp_location_farm_building_levels": 2, "pp_location_victualling_yard_building_levels": 1}
    assert 'add = "location_building_level(building_type:a_farm)"' in text
    assert 'add = { value = "location_building_level(building_type:b_flock)" multiply = 2 }' in text
    farm = text[text.index("pp_location_farm_building_levels"):text.index("pp_location_victualling_yard_building_levels")]
    assert "c_yard" not in farm
