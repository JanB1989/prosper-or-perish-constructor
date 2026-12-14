"""Great Sites expeditions: the three surveys that find hidden great sites (pp_workspace/deposits/PLAN.md section 3).

Hand-authored files: expedition_types/pp_great_site_expeditions.txt (+ pp_vanilla_surveys_off.txt), the scripted
effects, triggers and script values named pp_great_site_expedition_*, events/pp_great_site_expedition_events.txt and
pp_great_site_expeditions_l_english.yml. The engine fails an expedition that is left without a next waypoint
(expedition_types/readme.txt, "no idle state"), so every hook and event option is checked to end it, add a waypoint,
wait on a construction or hold it (stall) until an event lets it go again.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from prosper_or_perish_constructor import great_sites_data as gsd
from prosper_or_perish_constructor.loc_replace import read_entries

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
COMMON = MOD / "in_game" / "common"
TYPES = COMMON / "expedition_types" / "pp_great_site_expeditions.txt"
VANILLA_OFF = COMMON / "expedition_types" / "pp_vanilla_surveys_off.txt"
EFFECTS = COMMON / "scripted_effects" / "pp_great_site_expedition_effects.txt"
TRIGGERS = COMMON / "scripted_triggers" / "pp_great_site_expedition_triggers.txt"
VALUES = COMMON / "script_values" / "pp_great_site_expedition_values.txt"
EVENTS = MOD / "in_game" / "events" / "pp_great_site_expedition_events.txt"
LOC = MOD / "main_menu" / "localization" / "english" / "pp_great_site_expeditions_l_english.yml"
ART = MOD / "main_menu" / "gfx" / "interface" / "illustrations" / "expeditions"
FILES = (TYPES, VANILLA_OFF, EFFECTS, TRIGGERS, VALUES, EVENTS, LOC)

FAMILY_OF = {
    "pp_prospecting_expedition": "minerals",
    "pp_coastal_survey_expedition": "coastal",
    "pp_botanical_expedition": "land",
}
VARIABLES = ("pp_exp_purse", "pp_exp_areas", "pp_exp_finds")
HOOKS = ("on_start", "on_arrive_to_waypoint", "on_construction_finished", "on_end", "on_fail")
# what leaves the expedition in a valid state: over, a next waypoint, waiting on a construction, or held for an event
RESOLVING = {"end_expedition", "fail_expedition", "add_new_waypoint", "start_expedition_wait_construction",
             "stall_expedition"}
NAMESPACE = "pp_great_site_expeditions"


def _parse(path: Path) -> list:
    return parse_text(path.read_text(encoding="utf-8-sig")).entries


def _blocks(path: Path) -> dict[str, CList]:
    return {entry.key: entry.value for entry in _parse(path) if isinstance(entry.value, CList)}


def _walk(value):
    if isinstance(value, CList):
        for entry in value.entries:
            yield entry
            yield from _walk(entry.value)
        for item in value.items:
            yield from _walk(item)


def _calls(body: CList) -> set[str]:
    """Scripted effects and triggers called with `= yes` anywhere in the block."""
    return {entry.key for entry in _walk(body) if entry.value is True and entry.key.startswith("pp_")}


@pytest.fixture(scope="module")
def types() -> dict[str, CList]:
    return _blocks(TYPES)


@pytest.fixture(scope="module")
def effects() -> dict[str, CList]:
    return _blocks(EFFECTS)


@pytest.fixture(scope="module")
def events() -> dict[str, CList]:
    return {key: value for key, value in _blocks(EVENTS).items() if key.startswith(NAMESPACE + ".")}


@pytest.fixture(scope="module")
def loc() -> dict[str, str]:
    return read_entries(LOC)


def _resolves(body: CList, effects: dict[str, CList], seen: frozenset[str] = frozenset()) -> bool:
    """True when every path through the block leaves the expedition valid (RESOLVING at this level, a called effect that
    resolves, or an if / else_if / else chain with an else whose branches all resolve)."""
    keys = [entry.key for entry in body.entries]
    if RESOLVING & set(keys):
        return True
    for entry in body.entries:
        if entry.value is True and entry.key in effects and entry.key not in seen:
            if _resolves(effects[entry.key], effects, seen | {entry.key}):
                return True
        if entry.key == "scope:expedition" and isinstance(entry.value, CList) and _resolves(entry.value, effects, seen):
            return True
    # if / else_if / else chains
    chain: list[CList] = []
    for entry in body.entries:
        if entry.key == "if":
            chain = [entry.value]
        elif entry.key == "else_if" and chain:
            chain.append(entry.value)
        elif entry.key == "else" and chain:
            chain.append(entry.value)
            if all(_resolves(branch, effects, seen) for branch in chain):
                return True
            chain = []
    return False


def test_the_three_types_exist_with_the_fields_the_design_needs(types: dict[str, CList]) -> None:
    assert set(FAMILY_OF) <= set(types)
    for key in FAMILY_OF:
        block = types[key]
        assert block.first("unique") is True, key
        assert block.first("dynamic_first_waypoint") is True and block.first("origin") == "capital", key
        assert block.first("should_end_at_last_waypoint") is False, key
        assert block.first("show_start_message") is False, key
        assert all(isinstance(block.first(hook), CList) for hook in HOOKS), key
        assert isinstance(block.first("leader"), CList) and isinstance(block.first("can_start"), CList), key
        variables = block.first("variables")
        assert isinstance(variables, CList) and set(VARIABLES) <= {e.key for e in variables.entries}, key
        assert block.first("ai") is None, key  # the AI may use them


def test_the_families_match_the_shared_table(types: dict[str, CList]) -> None:
    assert sorted(FAMILY_OF.values()) == sorted(gsd.FAMILIES)
    for key, family in FAMILY_OF.items():
        calls = _calls(types[key])
        assert {f"pp_exp_survey_area_{family}", f"pp_exp_start_work_{family}", f"pp_exp_end_{family}",
                f"pp_exp_has_unsurveyed_{family}"} <= calls, key
        others = {f for f in gsd.FAMILIES if f != family}
        assert not any(call.endswith(f"_{other}") for call in calls for other in others), key


def test_the_core_effect_and_trigger_names_are_the_shared_ones(effects: dict[str, CList]) -> None:
    for family in gsd.FAMILIES:
        survey = effects[f"pp_exp_survey_area_{family}"]
        calls = _calls(survey)
        assert gsd.reveal_effect(family) in calls and gsd.hidden_trigger(family) in calls, family
        text = EFFECTS.read_text(encoding="utf-8-sig")
        assert f"set_variable = {gsd.surveyed_variable(family)}" in text, family
        assert "save_scope_as = pp_surveyor" in text
    core = {folder: COMMON / folder / "pp_great_sites_generated.txt" for folder in ("scripted_effects", "scripted_triggers")}
    if not all(path.is_file() for path in core.values()):
        pytest.skip("the core's generated files are not written yet")
    for family in gsd.FAMILIES:
        assert gsd.reveal_effect(family) in _blocks(core["scripted_effects"])
        assert gsd.hidden_trigger(family) in _blocks(core["scripted_triggers"])


def test_vanilla_surveys_cannot_start() -> None:
    blocks = _blocks(VANILLA_OFF)
    for key in ("mining_survey_expedition", "cartographic_survey_expedition"):
        block = blocks[f"REPLACE:{key}"]
        assert block.first("ai") is False
        for gate in ("potential", "can_start"):
            assert block.first(gate).first("always") is False, (key, gate)


def test_the_ai_fields_are_there(types: dict[str, CList]) -> None:
    values = _blocks(VALUES)
    for key in FAMILY_OF:
        block = types[key]
        assert block.first("ai_chance_to_check").first("value") == "pp_exp_ai_chance_to_check"
        assert block.first("utility").first("value") == "pp_exp_utility"
    assert values["pp_exp_utility"].first("value") > 0


def test_the_numbers_are_the_config_numbers() -> None:
    cfg = gsd.load_config(ROOT).expedition
    values = _blocks(VALUES)
    assert values["pp_exp_cost"].first("multiply") == pytest.approx(cfg["years_of_income"])
    assert values["pp_exp_cost"].first("min") == pytest.approx(cfg["min_gold"])
    # the Botanical Expedition costs a share of the others (2026-12-14, Jan), at the gate and at the start
    assert values["pp_exp_cost_botanical"].first("multiply") == pytest.approx(cfg["botanical_cost_factor"])
    assert cfg["botanical_cost_factor"] < 1
    botanical = _blocks(TYPES)["pp_botanical_expedition"]
    assert botanical.first("can_start").first("gold") == "pp_exp_cost_botanical"
    paid = [e.value.first("value") for e in botanical.first("on_start").entries if e.key == "set_variable"]
    assert paid == ["pp_exp_cost_botanical"]
    for key in ("pp_prospecting_expedition", "pp_coastal_survey_expedition"):
        assert _blocks(TYPES)[key].first("can_start").first("gold") == "pp_exp_cost"
    assert values["pp_exp_leg_cost"].first("max") == pytest.approx(cfg["areas_per_purse"])
    assert values["pp_exp_ai_chance_to_check"].first("value") == pytest.approx(cfg["ai_chance_to_check"])
    depart = _blocks(EFFECTS)["pp_exp_depart"]
    divides = [entry.value for entry in _walk(depart) if entry.key == "divide"]
    assert divides == [cfg["areas_per_purse"]]
    for key, block in _blocks(TYPES).items():
        if key in FAMILY_OF:
            years = [entry.value for entry in _walk(block.first("on_start")) if entry.key == "years"]
            assert years == [cfg["cooldown_years"]], key


def test_every_hook_leaves_the_expedition_valid(types: dict[str, CList], effects: dict[str, CList]) -> None:
    for key in FAMILY_OF:
        block = types[key]
        assert _resolves(block.first("on_start"), effects), key
        assert _resolves(block.first("on_construction_finished"), effects), key
        # arrival: home -> end; at the target -> work (construction) or survey at once (stall + event); any other
        # waypoint (the capital it sets out from) already has its next waypoint
        arrive = block.first("on_arrive_to_waypoint")
        branches = [entry.value for entry in arrive.entries if entry.key in ("if", "else_if")]
        assert len(branches) == 2 and all(_resolves(branch, effects) for branch in branches), key


def _count(body, key: str) -> int:
    return sum(1 for e in _walk(body) if e.key == key)


def test_every_hold_has_exactly_one_release(types: dict[str, CList], events: dict[str, CList],
                                            effects: dict[str, CList]) -> None:
    """Since EU5 build 27086590 stalls nest: each stall_expedition adds one, each resume_expedition removes one, and the
    expedition stays stalled until all are resumed (vanilla expedition_types/readme.txt). So every stall is placed right
    before the one event it waits for, and that event's after block resumes once (pp_exp_continue): on every path one
    stall, one resume. Before the fix (two or three stalls, one resume) 1,219 expeditions of run c1778a60 never moved
    again and blocked their type for the rest of the game."""
    # nothing else holds the expedition: not the departure, not an event's immediate block
    assert _count(effects["pp_exp_depart"], "stall_expedition") == 0
    held = 0
    for key, event in events.items():
        immediate = event.first("immediate")
        if isinstance(immediate, CList):
            assert _count(immediate, "stall_expedition") == 0, key
        options = [entry.value for entry in event.entries if entry.key == "option"]
        assert options, key
        after = event.first("after")
        if not (isinstance(after, CList) and _calls(after) == {"pp_exp_continue"}):
            assert "resume_expedition" not in {e.key for e in _walk(event)}, key
            continue
        held += 1
        for option in options:
            calls = _calls(option)
            ends = any(e.key == "set_variable" and e.value == "pp_exp_end_now" for e in _walk(option))
            assert ends or calls & {"pp_exp_go_next", "pp_exp_go_home"}, (key, option)
    assert held == 6
    # the release: one resume, or the end
    cont = effects["pp_exp_continue"]
    assert _count(cont, "resume_expedition") == 1 and _count(cont, "end_expedition") == 1
    assert "add_new_waypoint" in {e.key for e in _walk(effects["pp_exp_go_next"])}
    go_home = {e.key for e in _walk(effects["pp_exp_go_home"])}
    assert "add_new_waypoint" in go_home and "pp_exp_end_now" in EFFECTS.read_text(encoding="utf-8-sig")
    # the holds: every area survey, and the start when the capital is already surveyed, stall once right before the event
    stalls = 0
    for family in gsd.FAMILIES:
        survey = effects[f"pp_exp_survey_area_{family}"]
        keys = [entry.key for entry in survey.entries]
        assert keys[-2:] == ["stall_expedition", "trigger_event_non_silently"], family
        assert keys.count("stall_expedition") == 1, family
        assert survey.entries[-1].value in events, family
        stalls += 1
    for key in FAMILY_OF:
        start = types[key].first("on_start")
        assert _count(start, "stall_expedition") == 1, key
        branch = next(e.value for e in start.entries if e.key == "else")
        keys = [entry.key for entry in branch.entries]
        assert keys == ["stall_expedition", "trigger_event_non_silently"], key
        assert branch.entries[-1].value in events, key
        stalls += 1
    assert stalls == held


def test_every_event_referenced_exists(events: dict[str, CList]) -> None:
    referenced = set()
    for path in (TYPES, EFFECTS, EVENTS):
        for entry in _walk(CList(entries=_parse(path))):
            if entry.key in ("trigger_event_non_silently", "trigger_event_silently", "id") and isinstance(entry.value, str):
                referenced.add(entry.value)
    assert {f"{NAMESPACE}.{n}" for n in (1, 2, 3, 11, 12, 13, 20)} <= referenced
    assert referenced <= set(events), sorted(referenced - set(events))


def test_every_loc_key_exists(types: dict[str, CList], events: dict[str, CList], loc: dict[str, str]) -> None:
    wanted = {"pp_exp_stalled_status"}
    for key in FAMILY_OF:
        wanted |= {key, f"{key}_desc", f"{key}_outcome_overview", f"{key}_historical_info", f"{key}_cooldown"}
        wanted |= {entry.value for entry in _walk(types[key].first("can_start")) if entry.key == "text"}
    wanted |= {name for name in VARIABLES} | {f"{name}_desc" for name in VARIABLES}
    for event in events.values():
        wanted.add(event.first("title"))
        desc = event.first("desc")
        if isinstance(desc, str):
            wanted.add(desc)
        else:
            wanted |= {e.value for e in _walk(desc) if e.key == "desc" and isinstance(e.value, str)}
        wanted |= {option.first("name") for option in event.values("option")}
    missing = sorted(wanted - set(loc))
    assert not missing, missing
    blank = sorted(key for key in wanted if not loc[key].strip())
    assert not blank, blank


def test_the_loc_names_only_scopes_the_script_saves(loc: dict[str, str]) -> None:
    script = "".join(path.read_text(encoding="utf-8-sig") for path in (EFFECTS, EVENTS, TYPES))
    saved = set(re.findall(r"save_scope_as = (\w+)", script))
    used = set()
    for text in loc.values():
        used |= {name for name in re.findall(r"\[(\w+)\.", text) if name.startswith("pp_")}
    assert used and used <= saved, sorted(used - saved)
    assert "Custom('pp_great_site_name')" in loc[f"{NAMESPACE}.20.title"]
    assert "Custom('pp_great_site_text')" in loc[f"{NAMESPACE}.20.desc"]


def test_every_script_piece_called_is_defined() -> None:
    defined = set(_blocks(EFFECTS)) | set(_blocks(TRIGGERS)) | set(_blocks(VALUES))
    core = {f"pp_reveal_great_sites_{f}" for f in gsd.FAMILIES} | {f"pp_has_hidden_great_site_{f}" for f in gsd.FAMILIES}
    called = set()
    for path in (TYPES, EFFECTS, TRIGGERS, EVENTS):
        for entry in _walk(CList(entries=_parse(path))):
            if entry.value is True and entry.key.startswith("pp_"):
                called.add(entry.key)
            if isinstance(entry.value, str) and entry.value.startswith("pp_exp_") and entry.key in (
                    "value", "order_by", "gold"):
                called.add(entry.value)
    assert called - core <= defined, sorted(called - core - defined)
    assert core <= called


def test_no_balance_numbers_in_player_text(loc: dict[str, str]) -> None:
    # historical notes may name years (vanilla's do); everything else carries no numbers
    assert not [key for key, text in loc.items() if not key.endswith("_historical_info")
                and re.search(r"(?<![\w'])\d", re.sub(r"\[[^\]]*\]", "", text))]


def test_art_and_path_budget() -> None:
    for key in FAMILY_OF:
        assert (ART / f"{key}.dds").is_file(), key
    for path in (*FILES, *(ART / f"{key}.dds" for key in FAMILY_OF)):
        relative = path.relative_to(ROOT).as_posix()
        assert len(relative) <= 109 and re.fullmatch(r"[A-Za-z0-9._/-]+", relative), relative
