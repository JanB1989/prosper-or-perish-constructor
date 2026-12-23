"""Trade Missions (2026-12-14, Jan): the expedition that opens a merchant house one coast further along the sea routes.

Hand-written: expedition_types/pp_trade_missions.txt, scripted_effects / scripted_triggers pp_trade_missions.txt,
events/pp_trade_missions.txt, pp_trade_missions_l_english.yml, static_modifiers/pp_trade_mission_modifiers.txt.
Generated from config/trade_missions.toml by trade_missions.py: the coast triggers and effects, the values, the arrival
event, the coast texts and the opinion. These tests catch what would break it in game without an error at load:
unknown regions, a broken graph, a missing script piece or text, a hold without its release, too many decimals.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from prosper_or_perish_constructor import trade_missions as tm
from prosper_or_perish_constructor.loc_replace import read_entries

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
COMMON = MOD / "in_game" / "common"
TYPES = COMMON / "expedition_types" / "pp_trade_missions.txt"
EFFECTS = COMMON / "scripted_effects" / "pp_trade_missions.txt"
TRIGGERS = COMMON / "scripted_triggers" / "pp_trade_missions.txt"
EVENTS = MOD / "in_game" / "events" / "pp_trade_missions.txt"
MODIFIERS = MOD / "main_menu" / "common" / "static_modifiers" / "pp_trade_mission_modifiers.txt"
LOC = MOD / "main_menu" / "localization" / "english" / "pp_trade_missions_l_english.yml"
GEN = {rel: MOD / rel for rel in tm.OUTPUTS}
GEN_TRIGGERS, GEN_EFFECTS, GEN_VALUES, GEN_EVENTS, GEN_LOC, GEN_BIASES = (MOD / rel for rel in tm.OUTPUTS)
SCRIPT = (TYPES, EFFECTS, TRIGGERS, EVENTS, GEN_TRIGGERS, GEN_EFFECTS, GEN_VALUES, GEN_EVENTS, GEN_BIASES, MODIFIERS)
ART = MOD / "main_menu" / "gfx" / "interface" / "illustrations" / "expeditions" / "pp_trade_mission_expedition.dds"
HOUSES = ("trade_office", "fondaco", "hanseatic_kontor")


def _parse(path: Path) -> list:
    return parse_text(path.read_text(encoding="utf-8-sig")).entries


def _blocks(*paths: Path) -> dict[str, CList]:
    out: dict[str, CList] = {}
    for path in paths:
        out.update({e.key: e.value for e in _parse(path) if isinstance(e.value, CList)})
    return out


def _walk(value):
    if isinstance(value, CList):
        for entry in value.entries:
            yield entry
            yield from _walk(entry.value)
        for item in value.items:
            yield from _walk(item)


def _count(body: CList, key: str) -> int:
    return sum(1 for e in _walk(body) if e.key == key)


@pytest.fixture(scope="module")
def plan() -> tm.Plan:
    return tm.load(ROOT)


@pytest.fixture(scope="module")
def events() -> dict[str, CList]:
    return {k: v for k, v in _blocks(EVENTS, GEN_EVENTS).items() if k.startswith(("pp_trade_missions.", tm.ARRIVAL + "."))}


@pytest.fixture(scope="module")
def loc() -> dict[str, str]:
    return {**read_entries(LOC), **read_entries(GEN_LOC)}


def _vanilla() -> Path:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    root = vanilla_root(ROOT, ROOT / "constructor.toml")
    if not (root / "game").is_dir() and not (root / "in_game").is_dir():
        pytest.skip("no vanilla game files")
    return root


def test_generated_files_are_current_and_every_region_exists() -> None:
    result = tm.apply(ROOT, _vanilla(), write=False)
    assert result.problems == []
    assert result.files_changed == 0, "run uv run ppc trade-missions apply"


def test_the_coast_graph_is_connected_symmetric_and_without_doubles(plan: tm.Plan) -> None:
    assert plan.problems == []
    keys = [c.key for c in plan.coasts]
    pairs = [frozenset(e) for e in plan.edges]
    assert len(pairs) == len(set(pairs)), "an edge is listed twice"
    for a in keys:
        for b in plan.neighbours(a):
            assert a in plan.neighbours(b)
    hops = plan.hops()
    assert all(d < len(keys) for row in hops.values() for d in row.values())
    # the chain the design asks for: Europe to Japan by sea, both ways round Africa or through the Levant
    assert hops["atlantic_europe"]["japan_korea"] == hops["japan_korea"]["atlantic_europe"]
    assert "east_africa" in plan.neighbours("west_africa") and "east_africa" in plan.neighbours("atlantic_europe")
    # no canal: the Levant does not reach the Red Sea, the Maghreb not Guinea (2026-12-16)
    assert "arabia_gulf" not in plan.neighbours("levant_egypt")
    assert "west_africa" not in plan.neighbours("maghreb")


def test_every_coast_has_regions_and_a_name_and_an_arrival_text(plan: tm.Plan, loc: dict[str, str]) -> None:
    for c in plan.coasts:
        assert c.regions and c.name and c.arrival
        assert f"{tm.ARRIVAL}.1.desc.{c.key}" in loc and f"pp_tm_coast_{c.key}" in loc


def test_every_script_piece_called_is_defined() -> None:
    defined = set(_blocks(EFFECTS, TRIGGERS, GEN_TRIGGERS, GEN_EFFECTS, GEN_VALUES))
    # the mod's reach values and great site values it reads
    for folder in ("script_values", "scripted_triggers"):
        for path in (COMMON / folder).glob("*.txt"):
            defined |= {e.key for e in _parse(path) if isinstance(e.value, CList)}
    called: set[str] = set()
    for path in (TYPES, EFFECTS, TRIGGERS, EVENTS, GEN_TRIGGERS, GEN_EFFECTS, GEN_VALUES, GEN_EVENTS):
        for entry in _walk(CList(entries=_parse(path))):
            if entry.value is True and entry.key.startswith("pp_"):
                called.add(entry.key)
            math = entry.key in ("value", "order_by", "add", "multiply", "min", "max", "subtract", "divide", "gold")
            if isinstance(entry.value, str) and entry.value.startswith("pp_") and (math or entry.op in ("<", ">", "<=", ">=")):
                called.add(entry.value)
    assert called <= defined, sorted(called - defined)


def test_every_event_referenced_exists_and_every_text_too(events: dict[str, CList], loc: dict[str, str]) -> None:
    text = "".join(p.read_text(encoding="utf-8-sig") for p in (TYPES, EFFECTS, EVENTS, GEN_EVENTS))
    for name in set(re.findall(r"trigger_event_non_silently = ([\w.]+)", text)):
        assert name in events, name
    for key, event in events.items():
        wanted = {str(event.first("title"))}
        desc = event.first("desc")
        wanted |= {str(e.value) for e in _walk(desc) if e.key == "desc"} if isinstance(desc, CList) else {str(desc)}
        options = [e.value for e in event.entries if e.key == "option"]
        assert options, key
        for option in options:
            wanted.add(str(option.first("name")))
        missing = sorted(k for k in wanted if not loc.get(k, "").strip())
        assert not missing, (key, missing)
    type_keys = ["pp_trade_mission_expedition", "pp_trade_mission_expedition_desc",
                 "pp_trade_mission_expedition_outcome_overview", "pp_trade_mission_cooldown", "pp_tm_stalled_status",
                 "pp_tm_favour", "pp_tm_favour_desc", "pp_tm_hazards", "pp_tm_hazards_desc",
                 "STATIC_MODIFIER_NAME_pp_trade_mission_charter", "pp_opinion_trade_agreement"]
    type_keys += re.findall(r"text = (pp_tm_\w+)", TYPES.read_text(encoding="utf-8-sig"))
    assert not [k for k in type_keys if not loc.get(k, "").strip()]


def test_the_loc_names_only_scopes_the_script_saves(loc: dict[str, str]) -> None:
    script = "".join(p.read_text(encoding="utf-8-sig") for p in (EFFECTS, EVENTS, GEN_EVENTS, GEN_EFFECTS))
    saved = set(re.findall(r"save_scope_as = (\w+)", script))
    used = {name for text in loc.values() for name in re.findall(r"\[(\w+)\.", text) if name.startswith("pp_")}
    assert used and used <= saved, sorted(used - saved)


def test_every_hold_has_exactly_one_release(events: dict[str, CList]) -> None:
    """Stalls nest since EU5 build 27086590: one stall right before each event that holds the fleet (the very next
    statement triggers it), and that event's after block resumes once (pp_tm_release); events that never hold the
    fleet (the voyage events) neither stall nor resume."""
    held: set[str] = set()
    stalls = 0
    for path in (TYPES, EFFECTS, EVENTS, GEN_EVENTS):
        for entry in _walk(CList(entries=_parse(path))):
            if not isinstance(entry.value, CList):
                continue
            body = entry.value.entries
            for i, e in enumerate(body):
                if e.key == "stall_expedition":
                    stalls += 1
                    nxt = body[i + 1] if i + 1 < len(body) else None
                    assert nxt is not None, entry.key
                    if nxt.key == "trigger_event_non_silently":
                        held.add(str(nxt.value))
                    else:  # scope:<country> = { trigger_event_non_silently = x }
                        inner = [x for x in nxt.value.entries] if isinstance(nxt.value, CList) else []
                        assert len(inner) == 1 and inner[0].key == "trigger_event_non_silently", entry.key
                        held.add(str(inner[0].value))
    assert stalls == 4  # arrival, a player host asked, a refusal, another court tried
    release = _blocks(EFFECTS)["pp_tm_release"]
    assert _count(release, "resume_expedition") == 1 and _count(release, "end_expedition") == 1
    for key, event in events.items():
        after = event.first("after")
        if key in held:
            assert isinstance(after, CList) and [e.key for e in after.entries] == ["pp_tm_release"], key
        else:
            assert after is None, key
        for part in (event.first("immediate"), *[e.value for e in event.entries if e.key == "option"]):
            if isinstance(part, CList):
                assert _count(part, "resume_expedition") == 0, key
    # nothing else resumes
    for name, block in _blocks(EFFECTS, GEN_EFFECTS).items():
        if name != "pp_tm_release":
            assert _count(block, "resume_expedition") == 0, name
    # every voyage event is fired without a hold
    voyage = _blocks(EFFECTS)["pp_tm_voyage"]
    fired = {str(e.value) for e in _walk(voyage) if e.key == "trigger_event_non_silently"}
    assert len(fired) >= 8 and not fired & held


def test_every_hook_leaves_the_mission_valid() -> None:
    mission = _blocks(TYPES)["pp_trade_mission_expedition"]
    depart = _blocks(EFFECTS)["pp_tm_depart"]
    assert _count(depart, "add_new_waypoint") == 2 and _count(depart, "end_expedition") == 1
    arrive = mission.first("on_arrive_to_waypoint")
    keys = [e.key for e in arrive.first("else_if").entries]
    assert keys[-2:] == ["stall_expedition", "trigger_event_non_silently"]
    assert _count(arrive.first("if"), "end_expedition") == 1
    assert mission.first("travel_mode") == "sea" and mission.first("origin") == "none"
    # the departure and the target are ports (a waypoint inland makes the fleet vanish)
    host = _blocks(TRIGGERS)["pp_tm_host_site"]
    assert host.first("is_port") is True and host.first("is_market_center") is True
    assert "limit = { is_port = yes }" in EFFECTS.read_text(encoding="utf-8-sig")


def test_numbers_have_at_most_five_decimals() -> None:
    for path in SCRIPT:
        for number in re.findall(r"(?<![\w.])-?\d+\.(\d+)", path.read_text(encoding="utf-8-sig")):
            assert len(number) <= 5, (path.name, number)


def test_no_digits_in_player_text(loc: dict[str, str]) -> None:
    bad = [k for k, v in loc.items() if not k.endswith("_historical_info") and re.search(r"\d", re.sub(r"\[[^\]]*\]", "", v))]
    assert not bad, bad


def test_the_houses_exist_and_need_good_relations() -> None:
    effects = EFFECTS.read_text(encoding="utf-8-sig")
    for house in HOUSES:
        assert f"building_type = building_type:{house}" in effects
        text = (COMMON / "building_types" / f"zz_pp_{house}.txt").read_text(encoding="utf-8-sig")
        assert re.search(rf"^REPLACE:{house} = \{{", text, re.M) and "need_good_relation = yes" in text, house
    # the house of a mission is owned by the mission's country and needs no price
    for block in re.findall(r"construct_building = \{[^}]*\}", effects):
        assert "owner = scope:pp_tm_sender" in block and "instant = yes" in block and "cost_multiplier = 0" in block
    assert "add = var:pp_tm_done" in (COMMON / "script_values" / "pp_trade_reach_values.txt").read_text(encoding="utf-8-sig")


def test_no_scripted_war_and_no_ai_only_gate() -> None:
    script = "".join(p.read_text(encoding="utf-8-sig") for p in SCRIPT)
    for word in ("declare_war", "create_war", "add_casus_belli", "is_rival_of = { target", "tag = ", "current_date"):
        assert word not in script, word
    # the expedition's own gate is the same for player and AI; is_ai only chooses who answers a host's question
    mission = TYPES.read_text(encoding="utf-8-sig")
    assert "is_ai" not in mission
    assert set(re.findall(r"is_ai = (?:yes|no)", script)) <= {"is_ai = no", "is_ai = yes"}
    assert script.count("is_ai") == 2


def test_the_numbers_are_the_config_numbers(plan: tm.Plan) -> None:
    m = plan.mission
    values = _blocks(GEN_VALUES)
    assert values["pp_tm_cost"].first("multiply") == pytest.approx(m["years_of_income"])
    assert values["pp_tm_cost"].first("min") == pytest.approx(m["min_gold"])
    assert values["pp_tm_ships_needed"].first("max") == pytest.approx(m["ships_cap"])
    end = _blocks(EFFECTS)["pp_tm_end"]
    years = [e.value for e in _walk(end) if e.key == "years"]
    assert m["cooldown_years"] in years
    mission = _blocks(TYPES)["pp_trade_mission_expedition"]
    assert mission.first("can_start").first("has_advance") is None
    assert mission.first("can_start").first("at_war") is None
    biases = _blocks(GEN_BIASES)["pp_opinion_trade_agreement"]
    assert biases.first("value") == pytest.approx(m["opinion_value"]) and biases.first("years") == pytest.approx(m["opinion_years"])


def test_ocean_legs_need_the_advance_and_an_own_port(plan: tm.Plan) -> None:
    """2026-12-16 (Jan): the ocean legs are sailed from a port of our own with the ocean advance; the monsoon and
    inner-sea legs need neither, and no advance gates the mission itself."""
    assert plan.ocean and plan.ocean <= {frozenset(e) for e in plan.edges}
    vanilla = _vanilla()
    game = vanilla / "game" if (vanilla / "game").is_dir() else vanilla
    text = "".join(p.read_text(encoding="utf-8-sig") for p in (game / "in_game/common/advances").glob("*.txt"))
    assert re.search(rf"^{plan.ocean_advance} = \{{", text, re.M)
    triggers = GEN_TRIGGERS.read_text(encoding="utf-8-sig")
    for leg in plan.ocean:
        a, b = sorted(leg)
        for here, there in ((a, b), (b, a)):
            block = triggers[triggers.index(f"pp_tm_frontier_{there} = {{"):]
            block = block[:block.index("\n}\n")]
            assert f"has_advance = {plan.ocean_advance} pp_tm_port_{here} = yes" in block
            assert f"pp_tm_present_{here} = yes" not in block


def test_the_agreement_is_one_way_and_ends_at_war() -> None:
    conclude = EFFECTS.read_text(encoding="utf-8-sig")
    body = conclude[conclude.index("pp_tm_conclude = {"):conclude.index("scope:pp_tm_host = { pp_tm_build_house = yes }")]
    assert body.count("modifier = pp_opinion_trade_agreement") == 1
    assert "scope:pp_tm_host_country = {" in body
    war = (ROOT / "mod/pp/in_game/common/on_action/pp_trade_mission_war.txt").read_text(encoding="utf-8-sig")
    assert "on_war_declared = {" in war and "on_join_war = {" in war
    assert "pp_tm_end_agreements_at_war = {" in conclude


def test_art_and_path_budget() -> None:
    assert ART.is_file()
    for path in (*SCRIPT, LOC, GEN_LOC, ART, ROOT / tm.CONFIG):
        relative = path.relative_to(ROOT).as_posix()
        assert len(relative) <= 109 and re.fullmatch(r"[A-Za-z0-9._/-]+", relative), relative


def test_only_large_naval_states_may_sail(plan: tm.Plan) -> None:
    """Jan, 2026-12-14: no small states; the gate is the country itself (full maritime reach, a standing navy), never a
    world rank, and no gold buys past it."""
    text = TYPES.read_text(encoding="utf-8-sig")
    can_start = text[text.index("can_start = {"):text.index("leader = {")]
    assert "navy_size >= pp_tm_ships_needed" in can_start
    assert "pp_maritime_reach >= pp_tm_maritime_reach_floor" in can_start
    assert plan.mission["maritime_reach_floor"] == 1
    assert plan.mission["ships_base"] >= 2
    assert "any_country" not in can_start
    assert "any_country" not in TRIGGERS.read_text(encoding="utf-8-sig")
    assert "navy_size" not in GEN_VALUES.read_text(encoding="utf-8-sig").split("pp_tm_ships_needed")[0]


def test_presence_counts_only_merchant_houses_abroad():
    """A foreign building counts as presence on a coast only if it is a merchant house (run 589c5242: the Papal
    State's missionary building in Dadu made it present in China, its first mission went to Japan in 1414)."""
    assert set(tm.MERCHANT_HOUSES) == set(HOUSES)
    blocks = _blocks(GEN_TRIGGERS)
    present = [k for k in blocks if k.startswith("pp_tm_present_")]
    assert present
    for key in present:
        foreign = [e.value for e in _walk(blocks[key]) if e.key == "any_owned_foreign_building_location"]
        assert len(foreign) == 1, key
        types = {e.value for e in _walk(foreign[0]) if e.key == "building_type"}
        assert types == {f"building_type:{h}" for h in HOUSES}, key


def test_the_mods_expeditions_end_with_their_country():
    """2026-12-23: the trade mission of a country that was gone kept calling its monthly effect without a country."""
    import re
    from pathlib import Path

    common = Path(__file__).resolve().parents[1] / "mod/pp/in_game/common"
    effect = (common / "scripted_effects/pp_expedition_owner_gone.txt").read_text(encoding="utf-8-sig")
    named = set(re.findall(r"expedition_type:(\w+)", effect))
    ours = {name for path in (common / "expedition_types").glob("pp_*.txt")
            for name in re.findall(r"(?m)^(pp_\w+_expedition) = \{", path.read_text(encoding="utf-8-sig"))}
    assert ours and named == ours
    calls = (common / "on_action/pp_expedition_owner_gone.txt").read_text(encoding="utf-8-sig")
    assert "on_annexed = {" in calls and "on_civil_war_lost = {" in calls
    assert calls.count("pp_fail_own_expeditions = yes") == 2
