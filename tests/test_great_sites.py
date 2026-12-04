"""config/great_sites.csv -> the sites' modifiers, markers, texts, map mode and chip (src/prosper_or_perish_constructor/great_sites.py)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from prosper_or_perish_constructor import great_sites as gs
from prosper_or_perish_constructor import great_sites_data as gsd
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"


def _read(rel: Path) -> str:
    return (MOD / rel).read_text(encoding="utf-8-sig")


def _block(text: str, name: str) -> str:
    start = text.index(f"\n{name} = {{") + 1
    depth = 0
    for index in range(text.index("{", start), len(text)):
        depth += {"{": 1, "}": -1}.get(text[index], 0)
        if depth == 0:
            return text[start:index + 1]
    raise AssertionError(f"{name}: unclosed block")


def _locations(setup: str) -> dict[str, str]:
    """location -> its block in the setup effect."""
    return dict(re.findall(r"(?m)^\tlocation:(\w+) = \{\n(.*?)^\t\}", setup, flags=re.S))


def _sites() -> list[gsd.Site]:
    return gsd.load_sites(ROOT)


def test_the_mod_is_in_step_and_the_table_has_no_problems() -> None:
    result = gs.apply(ROOT, PROJECT, MOD, vanilla_root(ROOT, PROJECT), write=False)
    assert result.problems == []
    assert result.files_changed == 0, f"run ppc great-sites apply (or ppc finalize): {result.changed}"
    assert result.sites == len(_sites()) > 1000


def test_every_site_has_its_modifier_with_the_tier_bonus_and_both_texts() -> None:
    config = gsd.load_config(ROOT)
    modifiers = _read(gs.MODIFIERS)
    loc = _read(gs.LOCALIZATION)
    for site in (s for s in _sites() if not s.vanilla):
        block = _block(modifiers, site.modifier)
        assert re.search(rf"\b{gs.output_type(site.good)} = {gs.fmt(config.output[site.tier])}\n", block), site.id
        assert f"  {gs.name_key(site)}: \"" in loc and f"  {gs.desc_key(site)}: \"" in loc, site.id


def test_vanilla_sites_are_vanillas_modifiers_at_our_tier_values() -> None:
    config = gsd.load_config(ROOT)
    sites = _sites()
    vanilla = [s for s in sites if s.vanilla]
    assert vanilla, "the table has vanilla sites"
    ours = _read(gs.MODIFIERS)
    replaces = _read(gs.VANILLA_MODIFIERS)
    setup = _block(_read(gs.EFFECTS), gs.SETUP_EFFECT)
    blocks = _locations(setup)
    for site in vanilla:
        assert f"pp_site_{site.id}" not in ours, site.id
        assert f"modifier = {site.modifier} " not in setup, site.id  # the location template puts it there
        location = blocks[site.location]
        assert f"name = {gsd.known_variable(site.good)} value = {site.tier} " in location, site.id
        assert "name = pp_site_known value = " in location and f"name = {gs.TOP_TIER} value = " in location, site.id
    for key, rows in gs.vanilla_keys(sites).items():
        count = replaces.count(f"TRY_REPLACE:{key} = {{")
        if rows[0].keep_value:
            assert count == 0, f"{key}: kept by pp_nile_delta_adjustments.txt"
            continue
        assert count == 1, key
        block = _block(replaces, f"TRY_REPLACE:{key}")
        lines = re.findall(r"(local_\w+_output_modifier) = ([\d.]+)", block)
        assert sorted(lines) == sorted({(gs.output_type(r.good), gs.fmt(config.output[r.tier])) for r in rows}), key
    # our name and text under vanilla's keys only where they differ, in the replace folder
    override = _read(gs.VANILLA_LOC)
    vanilla_loc = gs.vanilla_loc_texts(vanilla_root(ROOT, PROJECT))
    for key, rows in gs.vanilla_keys(sites).items():
        for loc_key, text in ((gs.name_key(rows[0]), rows[0].title), (gs.desc_key(rows[0]), rows[0].desc)):
            assert (f"  {loc_key}: " in override) == (vanilla_loc.get(loc_key) != gs._yml(text)), loc_key


def test_each_site_has_exactly_one_start_entry_known_with_modifier_hidden_without() -> None:
    effects = _read(gs.EFFECTS)
    setup = _block(effects, gs.SETUP_EFFECT)
    blocks = _locations(setup)
    for site in _sites():
        location = blocks[site.location]
        adds = setup.count(f"modifier = {site.modifier} ")
        hidden = setup.count(f"name = {site.hidden_variable} ")
        if site.known:
            assert (adds, hidden) == (0 if site.vanilla else 1, 0), site.id
            assert f"name = {gsd.known_variable(site.good)} value = {site.tier} " in location, site.id
            assert f"name = {gsd.age_variable(site.good)} value = {site.min_age} " in location, site.id
        else:
            assert (adds, hidden) == (0, 1), site.id
            assert f"name = {gsd.hidden_family_variable(site.family)} value = " in location, site.id
    # the game-start hook calls the setup once
    on_action = _read(gs.ON_ACTION)
    assert "on_game_start = {" in on_action and on_action.count(f"{gs.SETUP_EFFECT} = yes") == 1


def test_extra_levels_are_set_where_the_tier_gives_some() -> None:
    config, stacks = gsd.load_config(ROOT), gsd.deep_stacks(ROOT)
    blocks = _locations(_block(_read(gs.EFFECTS), gs.SETUP_EFFECT))
    for site in (s for s in _sites() if s.known):
        levels = gsd.extra_levels(site, config, stacks)
        location = blocks[site.location]
        assert (f"name = {gsd.levels_variable(site.good)} value = {levels} " in location) == (levels > 0), site.id


def test_reveal_effects_cover_every_hidden_site_once_in_its_own_family() -> None:
    effects = _read(gs.EFFECTS)
    blocks = {family: _block(effects, gsd.reveal_effect(family)) for family in gsd.FAMILIES}
    for family, block in blocks.items():
        # cheap: the family counter guards everything, and is removed once the family is revealed here
        assert block.index(f"limit = {{ has_variable = {gsd.hidden_family_variable(family)} }}") < block.index("pp_hs_")
        assert f"remove_variable = {gsd.hidden_family_variable(family)}" in block
    for site in _sites():
        found = {family for family, block in blocks.items() if f"has_variable = {site.hidden_variable} " in block}
        if site.known:
            assert not found, site.id
            continue
        assert found == {site.family}, site.id
        block = blocks[site.family]
        assert block.count(f"limit = {{ has_variable = {site.hidden_variable} }}") == 1, site.id
        assert block.count(f"modifier = {site.modifier} days = -1") == 1, site.id
        assert f"remove_variable = {site.hidden_variable}" in block, site.id
    assert all(f"exists = scope:{gs.SURVEYOR}" in block for block in blocks.values())


def test_triggers_exist_for_every_family_good_and_age() -> None:
    triggers = _read(gs.TRIGGERS)
    defined = Counter(re.findall(r"(?m)^(\w+) = \{", triggers))
    assert all(n == 1 for n in defined.values())
    for family in gsd.FAMILIES:
        assert gsd.hidden_trigger(family) in defined
    for good in {s.good for s in _sites()}:
        for age in gsd.AGES:
            line = next(l for l in triggers.splitlines() if l.startswith(f"{gsd.allows_trigger(good, age)} = "))
            assert f"has_variable = {gsd.known_variable(good)}" in line and f"var:{gsd.age_variable(good)} <= {age} }}" in line


def test_texts_carry_no_balance_numbers_and_nothing_is_blank() -> None:
    loc = _read(gs.LOCALIZATION)
    lines = loc.splitlines()
    assert lines[0] == "l_english:"
    for line in lines[1:]:
        if line.strip().startswith("#"):
            continue
        key, _, value = line.strip().partition(": ")
        assert value.startswith('"') and value.endswith('"') and len(value) > 2, key
        assert not re.search(r"\d\s*%", value), key
    assert len(Counter(l.split(":")[0] for l in lines[1:] if not l.strip().startswith("#"))) == len(lines) - 2


def test_custom_localization_names_the_strongest_known_site_first() -> None:
    custom = _read(gs.CUSTOM_LOC)
    for key, prefix in ((gs.NAME_CUSTOM, "STATIC_MODIFIER_NAME_"), (gs.TEXT_CUSTOM, "STATIC_MODIFIER_DESC_")):
        block = _block("\n" + custom, key)
        assert "type = location" in block and block.count("fallback = yes") == 1
        order = re.findall(rf"localization_key = {prefix}(\w+) trigger = \{{ has_location_modifier = (\w+) \}}", block)
        assert all(a == b for a, b in order) and len(order) == len({s.modifier for s in _sites()})
        tiers: dict[str, int] = {}
        for s in _sites():  # a vanilla key on several locations and goods: its strongest row
            tiers[s.modifier] = max(tiers.get(s.modifier, 0), s.tier)
        assert [tiers[m] for m, _ in order] == sorted((tiers[m] for m, _ in order), reverse=True)


def test_the_map_mode_has_its_concept_texts_and_icon() -> None:
    mode = _read(gs.MAP_MODE)
    key = gs.MAP_MODE_KEY
    assert re.search(rf"(?m)^{key} = \{{", mode) and "category = economy" in mode
    assert re.search(r"index = [0-3]\b", mode), "economy rows 0-3 only show"
    # hidden sites carry no known marker: colour and tooltip read only the known markers
    assert "pp_hs_" not in mode and "pp_site_hidden" not in mode
    assert f'texture = "map_modes/{key}"' in _read(gs.CONCEPT)
    assert (MOD / "main_menu/gfx/interface/icons/map_modes" / f"{key}.dds").is_file()
    loc = _read(gs.LOCALIZATION)
    for needed in (f"mapmode_{key}_name", f"MAPMODE_{key.upper()}", f"game_concept_{key}", f"game_concept_{key}_desc",
                   *re.findall(r'desc = "(\w+)"', mode), *re.findall(r"value = (PP_\w+)", mode)):
        assert f"  {needed}: " in loc, needed


def test_the_location_window_carries_the_chip_once() -> None:
    window = _read(gs.WINDOW)
    assert window.count(f'name = "{gs.CHIP_NAME}"') == 1
    assert gs.add_location_chip(window) == window
    chip = window[window.index(gs.CHIP_MARK):window.index("### IS BLOCKADED by ice")]
    assert gs.KNOWN_COUNT_VALUE in chip and gs.NAME_CUSTOM in chip and gs.TEXT_CUSTOM in chip
    assert f"{gs.KNOWN_COUNT_VALUE} = {{" in _read(gs.VALUES)


def test_problems_are_reported_not_raised() -> None:
    sites = _sites()[:3]
    odd = [gsd.Site("x_nowhere", sites[0].good, "no_such_location", 1, "known", 1, "minerals", "T", "D"),
           gsd.Site("x_badgood", "no_such_good", sites[1].location, 1, "known", 1, "minerals", "T", "D")]
    locations = gs.location_names(MOD, vanilla_root(ROOT, PROJECT))
    types = gs.modifier_types(MOD, vanilla_root(ROOT, PROJECT))
    usable, problems = gs.check_sites(sites + odd, locations, types)
    assert [s.id for s in usable] == [s.id for s in sites]
    assert any("no_such_location" in p for p in problems) and any("local_no_such_good_output_modifier" in p for p in problems)
