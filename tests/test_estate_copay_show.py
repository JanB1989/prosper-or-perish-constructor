"""The co-payment's display lines on its sources (estate_copay.py, "display lines on the sources", 2026-12-17, Jan).

Every privilege, societal value side, industry and law policy that gives a cut shows it in its own tooltip as
``pp_cg_show_<group>_<estate>``. These lines are display only; the real cut is the auto modifier. The tests read the
BUILT mod and hold both to the same numbers, so a change to one cannot leave the other behind.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import estate_copay as ec

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"
COMMON = MOD / "in_game" / "common"
_CUT_RE = re.compile(r"\b(pp_cg_[a-z_]+?)_\d+_price_cost_modifier\s*=\s*(-?[\d.]+)")
_SHOW_RE = re.compile(r"\b(pp_cg_show_[a-z_]+)\s*=\s*(-?[\d.]+)")


@pytest.fixture(scope="module")
def config() -> ec.Config:
    return ec.load_config(REPO, PROJECT)


def _sub_blocks(text: str, name: str) -> list[str]:
    """The bodies of every ``name = { ... }`` in ``text`` (comments dropped)."""
    text = "\n".join(line.split("#", 1)[0] for line in text.splitlines())
    bodies = []
    for match in re.finditer(rf"(?<![\w:]){re.escape(name)}\s*=\s*\{{", text):
        depth, index = 1, match.end()
        while depth and index < len(text):
            depth += {"{": 1, "}": -1}.get(text[index], 0)
            index += 1
        bodies.append(text[match.end(): index - 1])
    return bodies


def _object_blocks(folder: str, name: str) -> list[str]:
    """Every block the mod has for an object in ``folder`` (any operation), a policy inside its law."""
    found = []
    for path in sorted((COMMON / folder).glob("*.txt")):
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        for _op, top, first, last in ec._blocks(lines, 0, len(lines), 0):
            body = "".join(lines[first: last + 1])
            if top == name:
                found.append(body)
            elif folder == "laws":
                found.extend(_sub_blocks(body, name))
    return found


def _auto_cuts(config: ec.Config) -> dict[str, dict[str, float]]:
    """tool -> {show key: -cut} as the auto modifiers in the build carry them. A family with price keys of its own
    (improvement_price.py) counts under its group: the same cut on more keys, one line on the source."""
    text = (MOD / ec.AUTO_FILE).read_text(encoding="utf-8-sig")
    groups = {group.key for group in config.groups}
    families = {family for _building, family in config.families}
    cuts: dict[str, dict[str, float]] = {}
    for tool in config.tools:
        if tool.privilege:
            continue
        for estate in config.payers(tool):
            for body in _sub_blocks(text, ec.auto_key(tool, estate, config)):
                for prefix, value in _CUT_RE.findall(body):
                    group = prefix.removeprefix("pp_cg_")
                    if group not in groups:
                        group, family = group.rsplit("_", 1)
                        assert group in groups and family in families, prefix
                    found = cuts.setdefault(tool.key, {})
                    assert found.setdefault(ec.show_key(group, estate), float(value)) == float(value), prefix
    return cuts


def test_every_source_shows_exactly_the_cut_its_auto_modifier_gives(config):
    auto = _auto_cuts(config)
    shown_tools = [tool for tool in config.tools if ec.show_target(tool)]
    assert len(shown_tools) >= 70, "sources without a target: the trigger forms in show_target changed"
    for tool in shown_tools:
        folder, name, sub = ec.show_target(tool)
        shown: dict[str, float] = {}
        for block in _object_blocks(folder, name):
            for body in _sub_blocks(block, sub):
                for key, value in _SHOW_RE.findall(body):
                    assert key not in shown, f"{tool.key}: {key} shown twice"
                    shown[key] = float(value)
        assert shown == auto.get(tool.key, {}), f"{tool.key} ({folder}/{name}/{sub}): shown {shown}, real {auto.get(tool.key)}"


def test_no_tool_is_left_without_a_place_to_show():
    # every non-privilege tool must map to a source the game shows (a new trigger form needs a target)
    config = ec.load_config(REPO, PROJECT)
    for tool in config.tools:
        if not tool.privilege:
            assert ec.show_target(tool), f"{tool.key}: trigger {tool.trigger!r} has no tooltip to show its cut in"


def test_every_display_type_is_defined_named_and_lists_its_buildings(config):
    types = (MOD / ec.SHOW_TYPES_FILE).read_text(encoding="utf-8-sig")
    icons = (MOD / ec.SHOW_ICONS_FILE).read_text(encoding="utf-8-sig")
    loc = (MOD / ec.LOC_FILE).read_text(encoding="utf-8-sig")
    values = (MOD / ec.VALUE_FILE).read_text(encoding="utf-8-sig")
    groups = {}
    for line in (REPO / "artifacts" / "data" / "estate_copay" / "groups.csv").read_text(encoding="utf-8").splitlines()[1:]:
        building, *_rest, group = line.split(",")
        if group:
            groups.setdefault(group, []).append(building)
    for group, estate in ec.show_types(config):
        key = ec.show_key(group, estate)
        assert re.search(rf"^{key} = \{{", types, re.M), key
        assert re.search(rf"^{key} = \{{", icons, re.M), key
        name = re.search(rf'^ MODIFIER_TYPE_NAME_{key}: "(.*)"$', loc, re.M)
        desc = re.search(rf'^ MODIFIER_TYPE_DESC_{key}: "(.*)"$', loc, re.M)
        assert name and ec.ESTATE_NAME[estate] in name.group(1), key
        assert desc, key
        for building in groups.get(group, []):
            assert f"ShowBuildingTypeName('{building}')" in desc.group(1), f"{key}: {building} missing from the tooltip"
        # the numbers in the hover: the paying estate's purse and satisfaction now, the share in force (monthly refresh)
        read = set(re.findall(r"ScriptValue\('(\w+)'\)", desc.group(1)))
        assert read == {f"pp_cp_{estate}_purse", f"pp_cp_{estate}_satisfaction", f"pp_cp_{estate}_share"}, key
        for value in read:
            assert re.search(rf"^{value} = \{{", values, re.M), f"{key}: script value {value} is not defined"


def test_display_types_are_read_by_no_rule():
    # display only: nothing but the sources' modifier blocks may name them
    for path in COMMON.rglob("*.txt"):
        if path.parent.name in ec.SHOW_FOLDERS:
            continue
        assert "pp_cg_show_" not in path.read_text(encoding="utf-8-sig"), path


def test_every_display_line_has_its_own_icon(config):
    # one drawn icon per group (assets/icons/estate_copay/<group>.png, 64 px), installed as the line's icon for a
    # positive and a negative value
    from PIL import Image

    icons = (MOD / ec.SHOW_ICONS_FILE).read_text(encoding="utf-8-sig")
    for group, estate in ec.show_types(config):
        png = REPO / ec.show_icon_png(group)
        assert png.is_file(), f"{group}: no icon drawn ({png.relative_to(REPO)})"
        with Image.open(png) as image:
            assert image.size == ec.ICON_SIZE and image.mode == "RGBA", group
        assert (MOD / ec.show_icon_dds(group)).is_file(), f"{group}: icon not installed"
        body = _sub_blocks(icons, ec.show_key(group, estate))
        path = f'"gfx/interface/icons/modifier_types/{ec.show_icon_dds(group).name}"'
        assert body and f"positive = {path}" in body[0] and f"negative = {path}" in body[0], group
