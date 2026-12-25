"""Staple sites (2026-12-01, Jan): an upgrade tier of a staple food line may stand on more locations than the tier below
it, never on fewer ("the same set of locations plus more").

The engine checks an ``obsolete`` successor against its own ``location_potential`` and refuses the old tier
country-wide once the successor is researched, so a narrower successor would lock locations out of the line. The proof
here is structural: every tier's ``location_potential`` is an OR whose disjuncts include every disjunct of the tier
below it, so whatever a location's climate, vegetation, topography, soil, river, coast, lake, raw material or geography,
a location the lower tier allows is allowed by the upgrade. The sites a tier adds (``pp_<building>_new_sites``) name
only what never changes for a location; owner conditions belong in ``allow``.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor import crop_farms, provisioning, yaml_io

ROOT = Path(__file__).resolve().parents[1]
BLUEPRINTS = ROOT / "blueprints" / "accepted" / "buildings"
TRIGGERS = ROOT / "mod" / "pp" / crop_farms.TRIGGERS_RELATIVE_PATH
# the hand-kept lines of the staple foods in scope (fish, wild game and camels keep one site rule)
HAND_LINES = {
    "fruit": ("fruit_orchard", "nursery_orchard", "pomological_orchard"),
    "wool": ("sheep_farms", "hurdled_sheepcotes", "enclosed_sheep_walks"),
}
# first-tier rules that must not move (the start placement reads them)
FIRST_TIER_ENTRIES = {
    "fruit_orchard": {
        "AND = { has_variable = pp_fruit_orchard_eligible var:pp_fruit_orchard_eligible > 0 }",
        "AND = { NOT = { has_variable = pp_fruit_orchard_eligible } pp_fruit_orchard_location_potential = yes }",
    },
    "sheep_farms": {"pp_pasture_friendly_location_potential = yes"},
}
# what a site rule may test: the location's lasting attributes and the shared raw-material gates
SITE_KEYS = frozenset({
    "AND", "OR", "NOT", "NOR", "is_ownable", "climate", "vegetation", "topography", "has_river", "is_coastal",
    "is_adjacent_to_lake", "raw_material", "region", "continent", "sub_continent", "area", "has_location_modifier",
    "pp_general_farmable_food_location_potential", "pp_pasture_friendly_location_potential",
    # cash-crop sites (2026-12-10): rivers by size
    "pp_navigation_has_river", *(f"pp_navigation_river_level_{n}" for n in range(1, 6)),
})
# cash-crop lines in [[site_lines]] (2026-12-10, Jan: by location attributes only; not staples, so no store sentence)
CASH_CROP_LINES = frozenset({"coffee", "cotton", "silk", "sugar", "tea", "tobacco", "wine"})


@pytest.fixture(scope="module")
def table() -> crop_farms.CropTable:
    return crop_farms.load_crop_table(ROOT)


def _blueprint(building: str) -> dict:
    return yaml_io.safe_load((BLUEPRINTS / f"{building}.yml").read_text(encoding="utf-8-sig"))


def _statements(text: str) -> list[str]:
    """Top-level statements of a trigger block's inside, comments dropped and whitespace collapsed."""
    tokens = re.findall(r"\{|\}|[^\s{}]+", re.sub(r"#[^\n]*", "", text))
    out: list[str] = []
    index = 0
    while index < len(tokens):
        key, op = tokens[index], tokens[index + 1]   # every statement is `key op value`
        assert op in ("=", ">", "<", ">=", "<=", "!=", "?="), (text, key, op)
        end = index + 2
        if tokens[end] == "{":
            depth = 0
            while True:
                depth += {"{": 1, "}": -1}.get(tokens[end], 0)
                if depth == 0:
                    break
                end += 1
        out.append(" ".join(tokens[index:end + 1]))
        index = end + 1
    return out


def _potential(building: str) -> str:
    body = _blueprint(building)["building"]["body"]
    match = re.search(r"(?m)^(?P<indent>[ \t]*)location_potential\s*=\s*\{\n(?P<inside>.*?)\n(?P=indent)\}", body, re.DOTALL)
    assert match, building
    return match.group("inside")


def _disjuncts(building: str) -> set[str]:
    """The location rule as a set of alternatives: the children of a lone OR, else the whole rule as one. The basic
    farms' own-land condition only narrows them, so it is left out (tests/test_own_farm_land.py)."""
    statements = [s for s in _statements(_potential(building)) if not s.startswith("pp_farm_land_for_")]
    if len(statements) == 1 and statements[0].startswith("OR = {"):
        return set(_statements(statements[0][len("OR = {"):-1]))
    return {" ".join(statements)}


def _chains(table: crop_farms.CropTable) -> dict[str, tuple[str, ...]]:
    chains = {crop.stem: tuple(table.building(crop, tier) for tier in crop_farms.TIERS) for crop in table.crops}
    return chains | HAND_LINES


def _triggers() -> dict[str, CList]:
    return {entry.key: entry.value for entry in parse_text(TRIGGERS.read_text(encoding="utf-8-sig")).entries}


def _keys(node: CList) -> set[str]:
    keys: set[str] = set()
    for entry in node.entries:
        keys.add(entry.key)
        if isinstance(entry.value, CList):
            keys |= _keys(entry.value)
    return keys


def test_every_tier_keeps_the_sites_of_the_tier_below(table: crop_farms.CropTable) -> None:
    for line, chain in _chains(table).items():
        for lower, upper in zip(chain, chain[1:]):
            assert re.search(rf"(?m)^\s*obsolete\s*=\s*{lower}\s*$", _blueprint(upper)["building"]["body"]), (line, upper)
            missing = _disjuncts(lower) - _disjuncts(upper)
            assert not missing, f"{upper} is narrower than {lower}: {sorted(missing)}"


def test_first_tiers_keep_their_rule(table: crop_farms.CropTable) -> None:
    for crop in table.crops:
        assert _disjuncts(table.building(crop, 0)) == {f"{crop_farms.location_trigger(crop)} = yes"}
    for building, entries in FIRST_TIER_ENTRIES.items():
        assert _disjuncts(building) == entries, building


def test_site_rules_name_only_lasting_location_attributes(table: crop_farms.CropTable) -> None:
    triggers = _triggers()
    stages = [crop.sites[tier] for crop in table.crops for tier in crop.sites] + crop_farms.site_lines(table)
    assert stages
    for stage in stages:
        name = crop_farms.site_trigger(stage.building)
        body = triggers.get(name)
        assert isinstance(body, CList), name
        assert body.entries[0].key == "is_ownable", name
        assert _keys(body) <= SITE_KEYS, f"{name}: {sorted(_keys(body) - SITE_KEYS)}"
        modifiers = re.findall(r"has_location_modifier\s*=\s*(\S+)", TRIGGERS.read_text(encoding="utf-8-sig"))
        assert all(key.startswith(("pp_wb_soil_", "pp_wb_fertility_")) for key in modifiers)


def test_every_new_sites_trigger_is_used_from_its_tier_on(table: crop_farms.CropTable) -> None:
    stages = [crop.sites[tier] for crop in table.crops for tier in crop.sites] + crop_farms.site_lines(table)
    for chain in _chains(table).values():
        for stage in stages:
            if stage.building not in chain:
                continue
            entry = f"{crop_farms.site_trigger(stage.building)} = yes"
            for index, building in enumerate(chain):
                used = entry in _disjuncts(building)
                assert used == (index >= chain.index(stage.building)), (building, entry)


def test_wider_tiers_say_where_they_can_be_built(table: crop_farms.CropTable) -> None:
    stages = [crop.sites[tier] for crop in table.crops for tier in crop.sites] + crop_farms.site_lines(table)
    cash = {str(item["building"]) for item in table.raw.get("site_lines", []) if item.get("line") in CASH_CROP_LINES}
    for stage in stages:
        desc = _blueprint(stage.building)["localization"]["entries"][f"{stage.building}_desc"]
        assert "It can also be built" in desc, stage.building
        assert stage.building in cash or desc.endswith(provisioning.STORE_DESC), stage.building
        assert not re.search(r"\d", re.sub(r"\[[^\]]*\]", "", desc)), stage.building   # no numbers outside links
