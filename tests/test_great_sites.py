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
            assert f"has_variable = {gsd.known_variable(good)}" in line and f"var:{gsd.age_variable(good)} <= {age}" in line
            # 2026-12-10: a good with a site whose history starts later waits for the world's age (open_age)
            opens = any(s.good == good and s.open_age > 1 for s in _sites())
            assert (f"has_variable = {gsd.open_variable(good)}" in line) == opens, (good, age)
            if opens:
                for world_age, trigger in gs.WORLD_AGE_TRIGGERS.items():
                    assert f"var:{gsd.open_variable(good)} <= {world_age} {trigger} = yes" in line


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
    # the goods icons are vanilla's raw goods marker, which the engine creates only with the raw_material colour mode
    # (in game 2026-11-07); that mode ignores map_color, tooltip_key and legend_key, so the mode carries none of them
    assert "color_mode = raw_material" in mode and "raw_goods_marker = yes" in mode
    code = re.sub(r"#[^\n]*", "", mode)
    assert "map_color" not in code and "tooltip_key" not in code and "legend_key" not in code
    assert f'texture = "map_modes/{key}"' in _read(gs.CONCEPT)
    loc = _read(gs.LOCALIZATION)
    for needed in (f"mapmode_{key}_name", f"mapmode_{key}_description", f"MAPMODE_{key.upper()}", f"game_concept_{key}",
                   f"game_concept_{key}_desc"):
        assert f"  {needed}: " in loc, needed


def test_the_map_mode_icon_is_its_own_not_the_raw_material_one() -> None:
    from prosper_or_perish_constructor import interface_dds

    game = gs._game(vanilla_root(ROOT, PROJECT))
    icon = MOD / gs.ICON
    assert icon.is_file()
    assert (ROOT / gs.ICON_ASSET).is_file()   # the mod's own drawing (2026-12-04, Jan)
    assert icon.read_bytes() == gs.icon_bytes(ROOT, vanilla_root(ROOT, PROJECT))
    # no vanilla map mode shows this picture (the picker icons all live in icons/map_modes)
    picker = game / "main_menu/gfx/interface/icons/map_modes"
    assert all(path.read_bytes() != icon.read_bytes() for path in picker.glob("*.dds"))
    # nor does another of the mod's map modes
    others = [p for p in (MOD / "main_menu/gfx/interface/icons/map_modes").glob("*.dds") if p.name != icon.name]
    assert all(p.read_bytes() != icon.read_bytes() for p in others)
    assert interface_dds.is_compliant(icon, gs.ICON)


def _marker(text: str) -> str:
    start = text.index(f'name = "{gs.MARKER_NAME}"')
    return text[start:text.index("# PP Location Plan: in its map mode", start)]


def test_the_map_markers_draw_every_sites_good_on_its_tier_tile() -> None:
    from prosper_or_perish_constructor import location_plan as lp

    marker = _marker(_read(lp.MARKERS))
    sites = _sites()
    config = gsd.load_config(ROOT)
    assert f"visible = \"[And({gs.MARKER_MODE}, " in marker
    for good in sorted({s.good for s in sites}):
        known = f"visible = \"[Location.MakeScope.Var('{gsd.known_variable(good)}').IsSet]\""
        hidden = f"visible = \"[Location.MakeScope.Var('{gsd.hidden_display_variable(good)}').IsSet]\""
        assert marker.count(known) == 1, good
        has_hidden = any(not s.known for s in sites if s.good == good)
        assert marker.count(hidden) == (1 if config.map_shows_hidden and has_hidden else 0), good
        assert gs.GOODS_ICON.format(good=good) in marker, good
        for part in ("title", "info", "fx", "text"):
            assert f"Location.Custom('pp_gs_{part}_{good}')" in marker, (good, part)
    # tooltips read the game's modifier itself, never a number written into the text
    custom = _read(gs.CUSTOM_LOC)
    loc = _read(gs.LOCALIZATION)
    for site in sites:
        assert f"localization_key = {gs.effects_key(site.modifier)} trigger = {{ this = location:{site.location} }}" in custom
        assert f"  {gs.effects_key(site.modifier)}: \"[GetModifier('{site.modifier}').GetDesc]\"" in loc, site.id
        assert f"  {gs.title_key(site.modifier)}: \"[GetModifier('{site.modifier}').GetNameWithTooltip]\"" in loc
        if not site.known:
            assert (f"localization_key = {gs.info_key(site, True)} trigger = {{ this = location:{site.location} "
                    f"has_variable = {site.hidden_variable} }}") in custom, site.id


def test_the_hidden_switch_draws_or_leaves_out_the_sites_not_found() -> None:
    sites = _sites()
    config, stacks = gsd.load_config(ROOT), gsd.deep_stacks(ROOT)
    levels = {s.id: gsd.extra_levels(s, config, stacks) for s in sites}
    shown, hidden_off = gs.marker_widget(sites, levels, True), gs.marker_widget(sites, levels, False)
    assert "pp_hsite_" in shown and "pp_site_hidden_" in shown
    assert "pp_hsite_" not in hidden_off and "pp_site_hidden_" not in hidden_off
    assert f"alpha = {gs.HIDDEN_ICON_ALPHA}" in shown and f"alpha = {gs.HIDDEN_ICON_ALPHA}" not in hidden_off
    # the map mode's own text follows the switch
    assert "not found yet show faded" in gs.render_localization(sites, levels, {}, True)
    assert "still hidden do not show" in gs.render_localization(sites, levels, {}, False)


def test_hidden_display_markers_are_set_at_start_removed_when_found_and_read_by_nothing_else() -> None:
    effects = _read(gs.EFFECTS)
    blocks = _locations(_block(effects, gs.SETUP_EFFECT))
    reveal = {family: _block(effects, gsd.reveal_effect(family)) for family in gsd.FAMILIES}
    for site in _sites():
        marker = f"name = {gsd.hidden_display_variable(site.good)} value = {site.tier} "
        assert (marker in blocks[site.location]) == (not site.known), site.id
        if not site.known:
            branch = reveal[site.family]
            branch = branch[branch.index(f"limit = {{ has_variable = {site.hidden_variable} }}"):]
            branch = branch[:branch.index("\t\t}\n")]
            assert f"remove_variable = {gsd.hidden_display_variable(site.good)}" in branch, site.id
    # nothing in the game's script reads them: no gate, no bonus, no expedition trigger (only the never-true list that
    # names every marker once, and the map icons in the GUI)
    readers = []
    for path in (MOD / "in_game").rglob("*.txt"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if "pp_hsite_" in text and path.name not in ("pp_great_sites_generated.txt",):
            readers.append(path.name)
    assert readers == []
    triggers = _read(gs.TRIGGERS)
    outside_names = triggers.replace(_block(triggers, gs.MARKER_NAMES), "")
    assert "pp_hsite_" not in outside_names
    assert "pp_hsite_" not in _read(gs.VALUES) and "pp_hsite_" not in _read(gs.CUSTOM_LOC)


def test_no_player_text_says_great_site() -> None:
    """2026-12-04, Jan: the player name is "Resource Sites"; keys, files and variables keep great_sites."""
    found = []
    for path in sorted((MOD / "main_menu" / "localization").rglob("*.yml")):
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            body = line.strip()
            if body.startswith("#") or ":" not in body:
                continue
            value = body.split(":", 1)[1]
            if re.search(r"great[ -]sites?\b", value, re.I):
                found.append(f"{path.relative_to(MOD)}:{number}")
    assert found == [], found[:10]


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
