"""The sawmill only raises the lumber output of its location, so it stands exactly where a lumber mill may stand."""

import re
from pathlib import Path

BUILDINGS = Path(__file__).resolve().parents[1] / "mod/pp/in_game/common/building_types"


def _site_conditions(text: str, key: str) -> set[str]:
    """The alternatives of the building's ``location_potential = { OR = { ... } }``, nested ORs flattened."""
    body = re.sub(r"#[^\n]*", "", text)
    body = body[re.search(rf"(?m)^(?:REPLACE:)?{key}\s*=\s*\{{", body).end():]
    start = re.search(r"location_potential\s*=\s*\{", body).end()
    depth, end = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(body[end], 0)
        end += 1
    potential = body[start:end - 1]
    assert re.fullmatch(r"\s*OR\s*=\s*\{.*\}\s*", potential, re.S), f"{key}: not one OR: {potential}"
    assert not re.search(r"\b(?:AND|NOT|NOR|NAND)\b", potential), f"{key}: not a plain list of alternatives"
    return {f"{k} = {v}" for k, v in re.findall(r"([\w:]+)\s*=\s*([\w:]+)", potential) if k != "OR"}


def test_sawmill_stands_exactly_where_a_lumber_mill_may_stand():
    sawmill = _site_conditions((BUILDINGS / "rural_buildings.txt").read_text(encoding="utf-8-sig"), "sawmill")
    mill = _site_conditions((BUILDINGS / "zz_pp_lumber_mill.txt").read_text(encoding="utf-8-sig"), "lumber_mill")
    assert sawmill == mill
    assert "vegetation = farmland" not in sawmill and "raw_material = goods:lumber" in sawmill
