"""RGOs stay at one worker (Zero RGO Output): no script may grow them.

Vanilla's colonial town setup and two Across the Pillars camel events gave +1 RGO size (281 of the 285 RGO steps of run
5587f7ce). The colonial town gets a level of its raw material's building instead, the camel events a location modifier.
"""

from __future__ import annotations

import csv
import hashlib
import re
from pathlib import Path

from eu5gameparser.load_order import LoadOrderConfig

ROOT = Path(__file__).resolve().parents[1]
MOD_ROOT = ROOT / "mod" / "pp"
EFFECTS = MOD_ROOT / "in_game/common/scripted_effects/pp_colonial_town_effects.txt"
CAMELS = Path("in_game/events/economy/d009_camels_goods.txt")
CAMELS_VANILLA = Path("dlc/D009_across_the_pillars") / CAMELS
# sha256[:12] of the DLC file the copy was made from; on a mismatch port the DLC's change into the copy.
CAMELS_VANILLA_HASH = "3a6c5507d530"


def _first_buildings() -> dict[str, str]:
    first: dict[str, str] = {}
    with (ROOT / "config/rgo_building_candidates.csv").open(newline="") as fh:
        for row in csv.DictReader(fh):
            if row["later_age_only"] == "no":
                first.setdefault(row["raw_material"], row["building"])
    return first


def test_colonial_town_setup_gives_a_building_level_not_rgo_size() -> None:
    text = EFFECTS.read_text(encoding="utf-8-sig")
    assert "REPLACE:cc_setup_new_town" in text
    assert "change_max_raw_material_workers" not in text
    pairs = dict(
        re.findall(r"raw_material = goods:(\w+) \}\s*change_building_level_in_location = \{ building = building_type:(\w+)", text)
    )
    assert pairs == _first_buildings()


def test_camel_events_copy_matches_the_dlc_file_but_the_rgo_steps() -> None:
    game = LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"
    vanilla = (game / CAMELS_VANILLA).read_bytes()
    assert hashlib.sha256(vanilla).hexdigest()[:12] == CAMELS_VANILLA_HASH, "the DLC changed the camel events: port it"
    copy = (MOD_ROOT / CAMELS).read_text(encoding="utf-8-sig")
    assert "change_max_raw_material_workers" not in copy
    assert copy.count("add_location_modifier") == 2
    statics = (MOD_ROOT / "main_menu/common/static_modifiers/pp_camel_event_modifiers.txt").read_text(encoding="utf-8-sig")
    for name in ("pp_caravan_staging_ground", "pp_camel_breeding_grounds"):
        assert f"modifier = {name} }}" in copy and f"{name} = {{" in statics
