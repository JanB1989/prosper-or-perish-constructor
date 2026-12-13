"""Estate power from production buildings (estate_power.py, config/estate_power.toml)."""

from __future__ import annotations

import csv
import re
from decimal import Decimal
from pathlib import Path

from prosper_or_perish_constructor import estate_power as ep

REPO = Path(__file__).resolve().parents[1]
BUILDINGS = REPO / "mod" / "pp" / "in_game" / "common" / "building_types"


def _table() -> list[dict[str, str]]:
    with (REPO / ep.TABLE).open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_a_first_tier_level_gives_the_base_size_and_later_tiers_move_it_to_the_workers():
    config = ep.load_config(REPO)
    assert ep.values(config, "mines", "laborers", Decimal("0.8"), 0) == {"nobles": "0.005"}
    assert ep.values(config, "textiles", "burghers", Decimal("0.25"), 3) == {"burghers": "0.005"}
    first = ep.values(config, "farms", "peasants", Decimal("1.25"), 0)
    last = ep.values(config, "farms", "peasants", Decimal("2.2"), 3)
    assert first == {"nobles": "0.005"}
    assert Decimal(last["peasants"]) > Decimal(last["nobles"]) and Decimal(last["nobles"]) < Decimal(first["nobles"])
    for steps in config.tiers.values():
        nobles = [step.get("nobles", Decimal(0)) for step in steps]
        assert nobles == sorted(nobles, reverse=True)  # the nobles' share never grows along an upgrade line


def test_lines_are_written_once_and_never_double_a_line_of_the_buildings_own():
    body = "\temployment_size = 0.8\n\tmodifier = {\n\t\tlocal_peasants_estate_power = 0.04\n\t}\n"
    assert ep.own_lines(body) == {"peasants"}
    once = ep.set_lines(body, {"nobles": "0.005"})
    assert once.count("local_nobles_estate_power = 0.005 " + ep.MARK) == 1
    assert ep.set_lines(once, {"nobles": "0.005"}) == once
    assert ep.own_lines(once) == {"peasants"}
    assert ep.set_lines(once, {}) == body
    bare = ep.set_lines("\temployment_size = 0.8\n", {"burghers": "0.005"})
    assert re.search(r"modifier = \{\n\t\tlocal_burghers_estate_power = 0\.005 # estate power", bare)


def test_the_build_carries_the_lines_in_modifier_and_they_stay_small():
    rows = _table()
    assert len(rows) > 200
    for row in rows:
        total = sum(Decimal(row[estate]) for estate in ep.ESTATES if row[estate])
        assert total <= Decimal("0.02"), row  # a level is a small step
    text = (BUILDINGS / "zz_pp_iron_mine.txt").read_text(encoding="utf-8-sig")
    modifier = re.search(r"^\s*modifier = \{(.*?)^\s*\}", text, re.S | re.M).group(1)
    assert "local_nobles_estate_power = 0.005 " + ep.MARK in modifier  # scaled by staffing: an idle level gives nothing
    raw = re.search(r"^\s*raw_modifier = \{(.*?)^\s*\}", text, re.S | re.M)
    assert not raw or "estate_power" not in raw.group(1)
    for path in BUILDINGS.glob("*.txt"):
        body = path.read_text(encoding="utf-8-sig")
        for estate in ep.ESTATES:
            assert len(re.findall(rf"^\s*local_{estate}_estate_power\s*=.*{re.escape(ep.MARK)}", body, re.M)) <= body.count("employment_size"), path.name
