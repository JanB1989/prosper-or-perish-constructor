"""Country-wide literacy sources (src/prosper_or_perish_constructor/literacy_sources.py, 2026-11-25, Jan).

A game update that adds a file with literacy lines to a scanned folder, changes an object this pass replaces, or drops
one of the briefed sources fails here with the names in the message.
"""

from __future__ import annotations

import dataclasses
from decimal import Decimal
from pathlib import Path

import pytest

from prosper_or_perish_constructor import literacy_sources as ls
from prosper_or_perish_constructor import pop_demand_groups as pdg
from prosper_or_perish_constructor import start_technology as st
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / ls.MOD_FOLDER

# The sources Jan's brief named (2026-11-25); each must still be cut.
BRIEFED = {
    "advances": {"written_alphabet", "printing_press_advance", "humanism", "innovativeness",
                 "scientific_revolution_advance", "enlightened_court", "free_thinkers"},
    "societal_values": {"traditionalist_vs_innovative"},
    "laws": {"education_masses_law", "education_elites_law", "press_law", "legal_code_law", "divine_cause_law",
             "keju_examination", "sect_school_law", "factory_working_conditions_law", "monastic_reformation_movement",
             "guru_har_krishan_guruship"},
    "government_reforms": {"the_education_act", "visionary_thinkers", "peasant_labor_rights_reform"},
    "estate_privileges": {"freedom_of_interpretation"},
    "religions": {"anglican", "bon", "catharism", "judaism", "lollardy", "mahayana", "orthodox", "sanjiao", "shinto",
                  "strigolniki", "tibetan_buddhism", "waldensian"},
    "religious_aspects": {"pietism", "sola_scriptura", "translated_bibles", "worship_odin_god"},
    "religious_schools": {"mula_sangh_school", "vaisheshika_school"},
}
UPPER = {"global_nobles_max_literacy", "global_burghers_max_literacy", "global_clergy_max_literacy"}


@pytest.fixture(scope="module")
def vanilla() -> Path:
    return vanilla_root(REPO, PROJECT)


@pytest.fixture(scope="module")
def rule() -> ls.Rule:
    return ls.load_rule(REPO)


@pytest.fixture(scope="module")
def result(rule: ls.Rule, vanilla: Path) -> ls.Result:
    return ls.plan(rule, vanilla, MOD, pdg.carry(REPO))


def test_rule_gives_clean_numbers(rule: ls.Rule) -> None:
    cut = {v: rule.new_value("laws", "x", "global_peasants_max_literacy", v)
           for v in ("10", "5", "3", "2", "2.5", "1", "0", "-5")}
    assert cut == {"10": "4", "5": "2", "3": "1", "2": "1", "2.5": "1", "1": None, "0": None, "-5": None}
    # passive sources (advances, religions): the hard cut
    speed = {v: rule.new_value("religions", "x", "global_monthly_literacy", v)
             for v in ("0.1", "0.05", "0.25", "0.33", "0.03", "0.02", "0.01", "0.005")}
    assert speed == {"0.1": "0.008", "0.05": "0.004", "0.25": "0.02", "0.33": "0.026", "0.03": "0.004",
                     "0.02": "0.004", "0.01": "0.004", "0.005": "0.002"}
    # what a country chooses (laws, reforms, privileges, societal values, aspects, schools): a milder cut
    chosen = {v: rule.new_value("laws", "x", "global_monthly_literacy", v)
              for v in ("0.1", "0.05", "0.25", "0.33", "0.03", "0.02", "0.01", "0.005")}
    assert chosen == {"0.1": "0.04", "0.05": "0.02", "0.25": "0.1", "0.33": "0.13", "0.03": "0.01", "0.02": "0.01",
                      "0.01": None, "0.005": None}
    assert rule.speed_active_folders == {"societal_values", "laws", "government_reforms", "estate_privileges",
                                         "religious_aspects", "religious_schools"}
    for folder in ("laws", "religions"):
        assert rule.new_value(folder, "x", "global_monthly_literacy", "-0.02") is None
    assert rule.new_value("laws", "x", "global_nobles_max_literacy", "10") is None
    assert rule.new_value("laws", "x", "local_max_literacy", "10") is None


def _scope(rule: ls.Rule, folder: str) -> ls.FolderScope:
    return rule.folders[folder]


def test_all_class_cap_goes_to_the_estates(rule: ls.Rule) -> None:
    """Jan, 2026-11-26: a positive all-class cap becomes the three estate caps at vanilla's value, added to an estate
    line the block already has; zero and negative caps stay for everyone."""
    assert rule.split_key == "global_max_literacy" and set(rule.split_into) == UPPER
    body = st.parse_statements("country_modifier = { global_max_literacy = 10 global_clergy_max_literacy = 5 a = 1 }"
                               " other_modifier = { global_max_literacy = -5 } potential = { global_max_literacy = 3 }")
    out, changes = ls.cut_statements(rule, _scope(rule, "laws"), "x", body)
    assert st.flat_text(out) == (
        "country_modifier = { global_nobles_max_literacy = 10 global_burghers_max_literacy = 10 "
        "global_clergy_max_literacy = 15 a = 1 } other_modifier = { global_max_literacy = -5 } "
        "potential = { global_max_literacy = 3 }")
    assert {(c.key, c.old, c.new) for c in changes} == {
        ("global_max_literacy", "10", ""), ("global_nobles_max_literacy", "", "10"),
        ("global_burghers_max_literacy", "", "10"), ("global_clergy_max_literacy", "5", "15")}


def test_written_alphabet_keeps_the_commoners_base(rule: ls.Rule, vanilla: Path) -> None:
    """Written Alphabet: 2 for everyone, 3 more for each estate (vanilla's 5 for the estates); the halved base rate."""
    assert rule.split_exceptions == {("advances", "written_alphabet"): (Decimal(2), Decimal(3))}
    body = ls.effective_objects(vanilla, MOD, st.ADVANCES_DIR)["written_alphabet"].body
    lines = {s.key: s.value for s in body if s.key and "literacy" in s.key}
    assert lines == {"global_max_literacy": "2", "global_nobles_max_literacy": "3", "global_clergy_max_literacy": "3",
                     "global_burghers_max_literacy": "3", "global_monthly_literacy": "0.002"}


def test_estates_start_closer_to_history(rule: ls.Rule, vanilla: Path) -> None:
    """Jan, 2026-11-26: Guilds 5 -> 20 for burghers, Improved Religious Organization 5 -> 20 for clergy."""
    advances = ls.effective_objects(vanilla, MOD, st.ADVANCES_DIR)
    assert [s.value for s in advances["guilds"].body if s.key == "global_burghers_max_literacy"] == ["20"]
    assert [s.value for s in advances["organized_religion"].body if s.key == "global_clergy_max_literacy"] == ["20"]


def _general(result: ls.Result) -> list[ls.Change]:
    """The general rule's changes (the groups' are written by "literacy_sources [<group>]")."""
    return [c for c, by in result.changes if not by.startswith(f"{ls.OWN_WRITER} [")]


def test_no_positive_all_class_cap_is_left_in_scope(rule: ls.Rule, result: ls.Result, vanilla: Path) -> None:
    """Every cut object, as the game loads it now, gives a positive all-class cap only where an exception says so."""
    cut = {(c.folder, c.obj) for c in _general(result)}
    for folder, obj in cut:
        body = ls.effective_objects(vanilla, MOD, rule.folders[folder].path)[obj].body
        positive = [v for _b, k, v in ls.literacy_lines(body) if k == rule.split_key and Decimal(v) > 0]
        keep = rule.split_exceptions.get((folder, obj))
        assert positive == ([ls._number(keep[0])] if keep else []), (folder, obj, positive)


def test_local_caps_are_never_touched(rule: ls.Rule, result: ls.Result) -> None:
    assert not [k for k in rule.keys if k.startswith("local_") and "max_literacy" in k]
    assert {c.key for c in _general(result)} <= rule.keys | set(rule.split_into)
    # upper-class keys change only by the split or an explicit value
    explicit = {(f, o, k) for f, o, k in rule.values}
    for change in _general(result):
        if change.key in UPPER and (change.folder, change.obj, change.key) not in explicit:
            assert Decimal(change.new) - Decimal(change.old or 0) > 0, change


def test_base_rate_is_explicit_and_halved(rule: ls.Rule, vanilla: Path) -> None:
    """Jan, 2026-11-25: the base rate of literacy (Written Alphabet, Educated Bureaucrats) halved to 0.005 a month, then x0.4 with every other speed (2026-11-27)."""
    assert {k: v for k, v in rule.values.items() if k[2] == "global_monthly_literacy"} == {
        ("advances", "written_alphabet", "global_monthly_literacy"): Decimal("0.002"),
        ("advances", "educated_bureaucrats", "global_monthly_literacy"): Decimal("0.002")}
    advances = ls.effective_objects(vanilla, MOD, st.ADVANCES_DIR)
    for key in ("written_alphabet", "educated_bureaucrats"):
        assert [s.value for s in advances[key].body if s.key == "global_monthly_literacy"] == ["0.002"], key


def test_no_problems_and_every_file_is_classified(result: ls.Result) -> None:
    assert not result.problems, result.problems


def test_the_briefed_sources_are_cut(result: ls.Result) -> None:
    cut: dict[str, set[str]] = {}
    for change, _ in result.changes:
        cut.setdefault(change.folder, set()).add(change.obj)
    missing = {f: sorted(objs - cut.get(f, set())) for f, objs in BRIEFED.items() if objs - cut.get(f, set())}
    assert not missing, f"briefed literacy sources no longer cut (vanilla changed?): {missing}"


def test_files_are_current(vanilla: Path) -> None:
    result = ls.apply(REPO, PROJECT, MOD, vanilla, write=False)
    assert not result.changed, f"run uv run ppc literacy apply: {result.changed}"


def test_written_blocks_are_the_effective_objects_with_only_literacy_numbers_changed(
        rule: ls.Rule, result: ls.Result, vanilla: Path) -> None:
    carry = pdg.carry(REPO)
    for name, blocks in result.written.items():
        written = {}
        for file_name in ls.OUTPUTS:
            path = MOD / result.paths[name] / file_name
            if path.is_file():
                here = {st._mode(s.key)[1]: (st._mode(s.key)[0], s.value)
                        for s in st.parse_statements(ls.mod_text(path)) if s.key and s.is_block}
                assert all(ls.output_name(mode) == file_name for mode, _b in here.values()), (name, file_name)
                written |= here
        assert set(written) == set(blocks), name
        effective = ls.effective_objects(vanilla, MOD, result.paths[name], skip=ls.READ_SKIP)
        for key, (mode, body) in written.items():
            owner = result.owner[(name, key)]
            obj_rule = rule if owner == ls.GENERAL else rule.groups[owner].rule
            scope = result.scopes[(name, key)]
            cut = ls.cut_statements(obj_rule, scope, key, effective[key].body)[0]
            carried = carry(result.paths[name], key, cut)   # the pop demand groups table's lines (pop_demand_groups.py)
            if mode in ("INJECT", "TRY_INJECT"):
                assert rule.groups[owner].mode == "inject", key
                assert mode == ("INJECT" if effective[key].base_defined else "TRY_INJECT"), key
                assert body == ls.inject_delta(effective[key].body, cut), key
                assert all(ls.LITERACY_KEY.match(s.key) for b in body for s in b.value), f"{name}/{key}: non-literacy line"
                continue
            assert mode == ("REPLACE" if effective[key].base_defined else "TRY_REPLACE"), key
            # a copy of the whole object leaves out the modifiers that do nothing in the mod (blank_effects.py)
            assert body == st.without_dead_modifiers(carried), key

            def strip(stmts):
                return tuple(st.Stmt(s.key, s.op, strip(s.value)) if s.is_block else s
                             for s in stmts if s.is_block or not (s.key and ls.LITERACY_KEY.match(s.key)))

            whole = st.without_dead_modifiers(carry(result.paths[name], key, effective[key].body))
            assert strip(body) == strip(whole), \
                f"{name}/{key}: more than literacy numbers and the groups table's demand lines changed"


def test_one_replace_per_object(rule: ls.Rule, result: ls.Result, vanilla: Path) -> None:
    """The engine ignores injects into a replaced block, and two replaces make two owners: no object written here is
    replaced or injected by another mod file, and the file sorts after every vanilla and DLC file of its folder."""
    for name, blocks in result.written.items():
        effective = ls.effective_objects(vanilla, MOD, result.paths[name])
        for key, (mode, _body) in blocks.items():
            if mode in ("INJECT", "TRY_INJECT"):
                continue   # an inject adds to whatever defines the object (the building pipeline injects too)
            # institution_trees.py's file comes last and replaces an advance with the block this pass left, only its
            # requires changed (tests/test_institution_trees.py)
            mod_files = {f for _m, layer, f in effective[key].history if layer == "mod"} - {"zzz_pp_institution_trees.txt"}
            assert mod_files == {ls.OUTPUT_NAME}, f"{name}/{key}: also written by {mod_files - {ls.OUTPUT_NAME}}"
        names = [p.name for p in st.layered_files(vanilla, None, result.paths[name])]   # the definitions load first
        assert all(n < ls.INJECT_OUTPUT_NAME for n in names), (name, max(names))
        if name == "building_types":   # the building pipeline's injects stay each building's last inject
            pipeline = [p.name for p in (MOD / result.paths[name]).glob("zz_pp_*.txt")]
            assert pipeline and all(ls.INJECT_OUTPUT_NAME < n for n in pipeline)
        assert all(n < ls.OUTPUT_NAME for n in names), (name, max(names))


def test_other_owners_carry_the_cut(result: ls.Result) -> None:
    owners = {(c.folder, c.obj): by for c, by in result.changes if by != ls.OWN_WRITER}
    assert owners[("advances", "written_alphabet")].startswith("start_technology")
    assert owners[("advances", "educated_bureaucrats")].startswith("start_technology")
    assert owners[("advances", "guilds")].startswith("start_technology")
    assert owners[("advances", "organized_religion")].startswith("start_technology")
    assert owners[("laws", "legal_code_law")] == "pp_rgo_building_cost_redirects.txt"
    assert owners[("advances", "printing_press_advance")] == "pp_institution_advances_adjustments.txt"


def test_cut_lines_keeps_text_and_cuts_modifier_lines_only(rule: ls.Rule) -> None:
    lines = ["TRY_REPLACE:legal_code_law = {", "\tpolicy = {", "\t\tpotential = { global_max_literacy = 5 }",
             "\t\tcountry_modifier = {", "\t\t\tglobal_peasants_max_literacy = 10 # note",
             "\t\t\tglobal_nobles_max_literacy = 10", "\t\t}", "\t}", "}"]
    out = ls.cut_lines(rule, "laws", "legal_code_law", "01_legal_system.txt", lines)
    assert out[4] == "\t\t\tglobal_peasants_max_literacy = 4 # note"
    assert out[:4] == lines[:4] and out[5:] == lines[5:]
    assert ls.cut_lines(rule, "laws", "x", "02_country_specific.txt", lines) == lines
    # moving an all-class cap to the estates needs the whole block: cut_lines refuses rather than guess
    with pytest.raises(ls.LiteracySourcesError):
        ls.cut_lines(rule, "laws", "x", "01_common.txt", ["a = {", "\tcountry_modifier = {", "\t\tglobal_max_literacy = 5",
                                                          "\t}", "}"])


# ---------------------------------------------------------------------------------------------- groups (2026-11-28)
def test_every_vanilla_literacy_source_is_covered(rule: ls.Rule, result: ls.Result, vanilla: Path) -> None:
    """Jan, 2026-11-28: "catch everything at compilation time". Every vanilla and DLC object with a literacy line is
    covered by the general rule, a group or [exempt]; the pass (and so ppc build) fails on one that is not."""
    writers = ls.vanilla_writers(vanilla)
    assert len(writers) > 300
    assert set(writers) <= set(result.covered), sorted(set(writers) - set(result.covered))[:10]
    assert set(rule.groups) == {"specific", "events", "choices", "schools", "wonders"}


def test_an_uncovered_source_fails_the_pass(rule: ls.Rule, tmp_path: Path) -> None:
    """A game update that adds a literacy line in a folder no group reads: the coverage check names it."""
    folder = tmp_path / "game/in_game/common/new_things"
    folder.mkdir(parents=True)
    (folder / "00_new.txt").write_text("thing = { country_modifier = { global_monthly_literacy = 0.1 } }\n")
    res = ls.Result([], {}, [], [], [])
    ls._coverage(dataclasses.replace(rule, exempt={}), tmp_path, res)
    assert any("in_game/common/new_things/thing" in p for p in res.problems), res.problems


def test_group_factors_are_milder_than_the_general_rule(rule: ls.Rule) -> None:
    """Country and culture advances and the other groups: reined in, but less than the general cut (Jan)."""
    g = rule.groups
    # an all-class +10 of a culture advance: +6 for everyone, the estates keep 10
    body = st.parse_statements("global_max_literacy = 10 global_peasants_max_literacy = 10 global_monthly_literacy = 0.02")
    out, _ = ls.cut_statements(g["specific"].rule, ls.FolderScope("advances", st.ADVANCES_DIR, ("*",), top_level=True),
                               "x", body)
    assert st.flat_text(out) == ("global_max_literacy = 6 global_nobles_max_literacy = 4 global_clergy_max_literacy = 4 "
                                 "global_burghers_max_literacy = 4 global_peasants_max_literacy = 6 "
                                 "global_monthly_literacy = 0.004")
    # a penalty: x0.4, at most -1
    assert g["specific"].rule.negative_value(Decimal(-2)) == "-1"
    assert g["choices"].rule.negative_value(Decimal(-15)) == "-6"
    for name in ("specific", "events", "choices"):
        assert g[name].rule.split_keep_factor > rule.split_keep_factor
        assert g[name].rule.max_factor > rule.max_factor
    assert g["schools"].mode == g["wonders"].mode == "inject"


def _value(result: ls.Result, folder: str, obj: str, key: str) -> str:
    vals = [c.new for c, _ in result.changes if (c.folder, c.obj, c.key) == (folder, obj, key)]
    assert vals, (folder, obj, key)
    return vals[-1]


def test_the_largest_left_out_sources_are_reined_in(result: ls.Result) -> None:
    """The ones the audit named (2026-11-28): Invite Foreign Cleric to the chosen tier's top, the Jesuit College to the
    Library's speed, a wonder to about six Library levels, the scholars' calling and the university town right to the
    chosen tier."""
    assert _value(result, "static_modifiers", "invited_foreign_cleric_modifier", "global_monthly_literacy") == "0.04"
    assert _value(result, "static_modifiers", "literacy_drive", "global_monthly_literacy") == "0.04"
    assert _value(result, "building_types", "jesuit_college", "local_monthly_literacy") == "0.008"
    assert _value(result, "building_types", "globe_theatre", "local_monthly_literacy") == "0.05"
    assert _value(result, "religious_order_callings", "scholars_calling", "local_monthly_literacy") == "0.04"
    assert _value(result, "town_rights", "studium_privileges", "local_monthly_literacy") == "0.02"


def test_building_injects_hold_differences_only(result: ls.Result) -> None:
    jesuit = result.written["building_types"]["jesuit_college"]
    assert jesuit[0] == "INJECT"
    assert st.flat_text(jesuit[1]) == "modifier = { local_monthly_literacy = -0.092 }"


def test_culture_status_penalties_are_scaled(rule: ls.Rule, result: ls.Result) -> None:
    """Discriminated and ignored cultures: x0.4 (-15 -> -6, -5 -> -2), so a Village School level still teaches them."""
    assert result.defines["DISCRIMINATED_CULTURE_MAX_LITERACY"] == ("-15", "-6")
    assert result.defines["IGNORED_CULTURE_MAX_LITERACY"] == ("-5", "-2")
    text = (MOD / rule.culture_status.file).read_text(encoding="utf-8-sig")
    assert "\tDISCRIMINATED_CULTURE_MAX_LITERACY = -6 # vanilla -15" in text
    npop = text.split("NPop = {", 1)[1].split("\n}", 1)[0]
    assert "DISCRIMINATED_CULTURE_MAX_LITERACY = -6" in npop
