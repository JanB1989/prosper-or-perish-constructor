"""The burghers' road privilege (2026-12-19, Jan): a quarter off every road price for the crown, no road right."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "mod/pp/in_game/common/estate_privileges/pp_estate_privilege_adjustments.txt").read_text(encoding="utf-8-sig")
ROADS = ("gravel_road", "paved_road", "modern_road", "railroad")


def _block() -> str:
    start = TEXT.index("TRY_REPLACE:building_roads_rights")
    return TEXT[start : TEXT.index("\n}", start)]


def test_road_privilege_cuts_every_road_type_alike() -> None:
    block = _block()
    cuts = {road: float(re.search(rf"build_{road}_cost_modifier\s*=\s*(-?[0-9.]+)", block).group(1)) for road in ROADS}
    assert len(set(cuts.values())) == 1 and -0.5 <= cuts["gravel_road"] < 0


def test_road_privilege_has_a_price() -> None:
    block = _block()
    assert float(re.search(r"global_burghers_estate_power\s*=\s*([0-9.]+)", block).group(1)) > 0.33
    assert float(re.search(r"burghers_estate_max_tax\s*=\s*(-?[0-9.]+)", block).group(1)) < 0
    assert "allowed_to_build_roads = yes" not in block
