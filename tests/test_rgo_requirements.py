"""Vanilla requirements on RGO size read what the location produces (Zero RGO Output; rgo_requirements.py). The event
copies are checked in test_event_rgo_requirement_adjustments.py."""

from __future__ import annotations

import csv
import re
from pathlib import Path

from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor import rgo_requirements as rr

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"


def _game() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


def test_mission_and_town_right_copies_are_vanilla_with_the_rules() -> None:
    game = _game()
    town_right = (MOD_ROOT / rr.TOWN_RIGHT_FILE).read_text(encoding="utf-8-sig")
    assert town_right == rr.render_town_right(game)
    assert "is_full_expanded_rgo" not in town_right and "goods:silk" in town_right
    for folder in ("in_game/common/missions",):
        for name in rr.GROUPS[folder]:
            copy = (MOD_ROOT / folder / name).read_text(encoding="utf-8-sig")
            assert copy == rr.render(game, folder, name), f"{folder}/{name}: rerun python -m prosper_or_perish_constructor.rgo_requirements"
            assert "is_full_expanded_rgo = yes" not in copy
            assert "raw_material_output >=" not in copy


def test_trigger_file_is_rendered_from_the_table() -> None:
    assert (MOD_ROOT / rr.TRIGGERS).read_text(encoding="utf-8-sig") == rr.render_triggers(ROOT)


def test_every_raw_material_has_an_output_per_level() -> None:
    with (ROOT / "config/rgo_building_candidates.csv").open(newline="") as fh:
        goods = {row["raw_material"] for row in csv.DictReader(fh)}
    table = rr.per_level(ROOT)
    assert goods <= set(table)
    assert all(v > 0 for v in table.values())


def test_thresholds_have_at_most_five_decimals() -> None:
    text = (MOD_ROOT / rr.TRIGGERS).read_text(encoding="utf-8-sig")
    for value in re.findall(r"value >= ([\d.]+)", text):
        assert len(value.partition(".")[2]) <= 5, value


def test_event_modifiers_are_defined_and_named() -> None:
    statics = (MOD_ROOT / "main_menu/common/static_modifiers/pp_rgo_event_modifiers.txt").read_text(encoding="utf-8-sig")
    loc = (MOD_ROOT / "main_menu/localization/english/pp_rgo_event_modifiers_l_english.yml").read_text(encoding="utf-8-sig")
    named = set(re.findall(r"modifier = (pp_\w+) years", "".join(r.replacement for rules in rr.EVENTS.values() for r in rules)))
    assert named == {"pp_falun_great_pit_collapse", "pp_cash_crop_fields_returned", "pp_elephant_herds_thinned"}
    for name in named:
        assert f"\n{name} = {{" in statics and f" {name}:" in loc and f" {name}_desc:" in loc


def test_building_levels_effect_takes_its_argument() -> None:
    # A scripted effect call with an argument the body never uses is a silent no-op (memory unknown-arguments-noop).
    effects = (MOD_ROOT / "in_game/common/scripted_effects/pp_colonial_town_effects.txt").read_text(encoding="utf-8-sig")
    body = effects[effects.index("pp_raw_material_building_levels = {"):]
    assert body.count("value = $LEVELS$") == len(rr.per_level(ROOT))
    assert "value = 1 }" not in body
