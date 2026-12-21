"""Schools (literacy rework 2026-11-25, Jan): literacy is earned through local buildings.

The Village School (clergy) gives peasants, laborers and soldiers their literacy cap, the Trade School (burghers) the
burghers'; three advances inside institution trees unlock them and a level; the Library keeps only the upper classes'
cap; clergy literacy teaches, peasant literacy brings estate power, laborer literacy no production efficiency.
Checks the hand-written files (building_types/pp_school_buildings.txt and friends) against vanilla.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import LoadOrderConfig

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"


def _own_price(name: str, body: dict) -> str:
    """The building's own price key: the estate co-payment (estate_copay.py) puts its group's key in its place."""
    from prosper_or_perish_constructor.estate_copay import own_price_keys

    own = own_price_keys(MOD)
    return str(own[name]) if name in own else str(body["price"])
COMMON = MOD / "in_game" / "common"
SCHOOLS = COMMON / "building_types" / "pp_school_buildings.txt"
VALUES = COMMON / "script_values" / "pp_school_values.txt"
TRIGGERS = COMMON / "scripted_triggers" / "pp_school_triggers.txt"
ADVANCES = COMMON / "advances" / "pp_school_advances.txt"
METHODS = COMMON / "production_methods" / "pp_culture_maintenance_adjustments.txt"
CULTURE = COMMON / "building_types" / "pp_culture_building_adjustments.txt"
POPS = COMMON / "pop_types" / "pp_pop_adjustments.txt"
RIGHTS = COMMON / "town_rights" / "pp_specialization_town_rights.txt"
PRICES = COMMON / "prices" / "pp_school_prices.txt"
LOC = MOD / "main_menu" / "localization" / "english" / "pp_schools_l_english.yml"


def _blocks(path: Path) -> dict[str, CList]:
    return {e.key: e.value for e in parse_file(path).entries if isinstance(e.value, CList)}


def _values(block: CList) -> dict[str, object]:
    return {e.key: e.value for e in block.entries}


def _text(path: Path, key: str) -> str:
    """The block ``key = { ... }`` of a script file as one line: comments stripped, whitespace collapsed."""
    import re

    raw = re.sub(r"#.*", "", path.read_text(encoding="utf-8-sig"))
    start = re.search(rf"(?m)^{re.escape(key)} = \{{", raw)
    assert start, key
    depth, i = 0, start.end() - 1
    while True:
        depth += {"{": 1, "}": -1}.get(raw[i], 0)
        i += 1
        if depth == 0:
            break
    return " ".join(raw[start.end() - 1:i].split())


def _num(value: object) -> float:
    return float(str(value))


@pytest.fixture(scope="module")
def vanilla() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game" / "in_game" / "common"


@pytest.fixture(scope="module")
def schools() -> dict[str, CList]:
    return _blocks(SCHOOLS)


SCHOOL_RULES = {
    "pp_village_school": {
        "pop_type": "clergy",
        "max_levels": "pp_village_school_max_level",
        "ranks": {"rural_settlement", "town", "city", "megalopolis"},
        "modifier": {
            # 2026-11-29 half steps: half per level, twice the levels (10 / 0.004 / 0.002 / 1 until then)
            "local_peasants_max_literacy": 5, "local_laborers_max_literacy": 5, "local_soldiers_max_literacy": 5,
            "local_monthly_literacy": 0.002, "local_pop_promotion_speed": 0.001,
            "local_laborers_desired_pop": 0.5,  # spare room: 0.1 idle laborers x 5
        },
        "method": "pp_village_school_maintenance",
        "upkeep": {"books": 0.06, "beeswax": 0.015, "clay": 0.05, "manual_labor": 0.1},
        "weight": "pp_village_school_ai_weight",
    },
    "pp_trade_school": {
        "pop_type": "burghers",
        "max_levels": "pp_trade_school_max_level",
        "ranks": {"town", "city", "megalopolis"},
        "modifier": {
            "local_burghers_max_literacy": 5, "local_monthly_literacy": 0.002,
            "local_burghers_desired_pop": 1.35,  # spare room 0.25 x 5 + 4 x its 0.025 jobs given back (job_room.py)
        },
        "method": "pp_trade_school_maintenance",
        "upkeep": {"books": 0.12, "beeswax": 0.025, "manual_labor": 0.1},
        "weight": "pp_trade_school_ai_weight",
    },
}


@pytest.mark.parametrize("key", sorted(SCHOOL_RULES))
def test_school_buildings(schools, key) -> None:
    rule = SCHOOL_RULES[key]
    body = _values(schools[key])
    assert body["pop_type"] == rule["pop_type"]
    assert body["max_levels"] == rule["max_levels"]
    # crown only since 2026-12-16 (Jan: estates pick sites at random; building_shutdown.ban_estates); the estates pay
    # their share through the co-payment
    assert body["forbidden_for_estates"] is True
    assert {r for r in ("rural_settlement", "town", "city", "megalopolis") if body.get(r) is True} == rule["ranks"]
    # never an owner- or capital-dependent location_potential (the engine re-checks it on owner change)
    assert "location_potential" not in body
    assert {k: _num(v) for k, v in _values(body["modifier"]).items()} == rule["modifier"]
    assert [str(i) for i in body["possible_production_methods"].items] == [rule["method"]]
    assert rule["weight"] in str(body["ai_construct_weight"])
    # small staff: half of religious_building_employment per level since the half steps of 2026-11-29
    assert _num(body["employment_size"]) == 0.025
    # own price: a cheap first level, +25 % of it per level standing (2026-11-29)
    assert _own_price(key, body) == f"{key}_price" and _num(body["increase_per_level_cost"]) == 0.25
    assert _num(_values(_blocks(PRICES)[f"{key}_price"])["gold"]) == 60


@pytest.mark.parametrize("key", sorted(SCHOOL_RULES))
def test_school_upkeep_is_one_method(key) -> None:
    rule = SCHOOL_RULES[key]
    method = _values(_blocks(METHODS)[rule["method"]])
    goods = {k: _num(v) for k, v in method.items() if k not in {"icon_type", "icon", "category"}}
    assert goods == rule["upkeep"]
    assert method["category"] == "building_maintenance"
    assert not {"paper", "lumber"} & set(goods)


def test_school_caps_and_weights() -> None:
    values = _blocks(VALUES)
    village = values["pp_village_school_max_level"]
    rows = [_values(e.value) for e in village.entries if e.key == "add"]
    # base, Printing Press, Common Schooling (owner modifier), education policy: 2 + 2 + 2 + 2 at most (half steps
    # 2026-11-29; 1 each until then)
    assert [r["desc"] for r in rows] == [
        "BUILDING_LEVEL_BASE", "PP_BUILDING_LEVEL_PRINTING_PRESS", "BUILDING_LEVEL_FROM_OWNER_MODIFIERS",
        "PP_BUILDING_LEVEL_EDUCATION_POLICY",
    ]
    assert [str(r["value"]) for r in rows] == [
        "2", "this.pp_village_school_printing_press_level", "scope:owner.modifier:pp_village_school_levels",
        "this.pp_village_school_education_level",
    ]
    assert "printing_press_advance" in str(values["pp_village_school_printing_press_level"])
    assert "pp_educates_the_masses" in str(values["pp_village_school_education_level"])
    assert "value = 2 }" in _text(VALUES, "pp_village_school_printing_press_level")
    assert "value = 2 }" in _text(VALUES, "pp_village_school_education_level")
    assert "value = 4 }" in _text(VALUES, "pp_trade_school_specialization_level")
    library_rows = [_values(e.value) for e in values["pp_library_max_level"].entries if e.key == "add"]
    assert [str(r["value"]) for r in library_rows] == ["2", "this.pp_library_rank_level"]
    rank = _text(VALUES, "pp_library_rank_level")
    assert "location_rank:town } value = 2 }" in rank and rank.endswith("value = 4 } }")  # 2 / 4 / 6
    trade = [_values(e.value) for e in values["pp_trade_school_max_level"].entries if e.key == "add"]
    assert [str(r["value"]) for r in trade] == ["2", "this.pp_trade_school_specialization_level"]
    assert "pp_has_specialization_town_rights" in str(values["pp_trade_school_specialization_level"])

    def weight(key):
        v = _values(values[key])
        return str(v["value"]), _num(v["multiply"]), _num(v["add"]), _num(v["max"])

    # the Village School adds a second term after its maximum (2026-12-09): free jobs next to idle peasants
    village = values["pp_village_school_ai_weight"].entries
    assert [(e.key, str(e.value)) for e in village[:4]] == [("value", "population"), ("multiply", "2"), ("add", "30"),
                                                             ("max", "150")]
    signal = _values(village[4].value)
    assert village[4].key == "add" and len(village) == 5
    assert (str(signal["value"]), _num(signal["multiply"])) == ("pp_promotion_signal", 60)
    assert weight("pp_trade_school_ai_weight") == ("num_pop_type:burghers", 10, 30, 150)


def test_specialization_trigger_names_every_specialization_right() -> None:
    """The trigger has to name each right (no engine trigger for "any specialization right"): it must list exactly the
    mod's own specialization rights, charter and rights tier."""
    rights = {k for k, v in _blocks(RIGHTS).items() if ":" not in k and _values(v).get("is_specialization") is True}
    trigger = _blocks(TRIGGERS)["pp_has_specialization_town_rights"]
    named = {str(e.value).split(":", 1)[1] for e in _values(trigger)["OR"].entries if e.key == "has_town_rights"}
    assert len(rights) == 37
    assert named == rights


def test_education_policies_exist(vanilla) -> None:
    law = _blocks(vanilla / "laws" / "01_common.txt")["education_masses_law"]
    policies = {e.key for e in law.entries if isinstance(e.value, CList)} - {"potential", "allow"}
    named = {str(e.value) for e in _values(_blocks(TRIGGERS)["pp_educates_the_masses"])["OR"].entries}
    assert named <= policies
    assert "uneducated_masses_education" not in named


ADVANCE_RULES = {
    # key: (age, parent = the institution's root advance, institution, unlock, ai weight)
    "pp_village_schools_advance": ("age_2_renaissance", "renaissance_advance", "renaissance", "pp_village_school", 200),
    "pp_reckoning_schools_advance": ("age_2_renaissance", "banking_advance", "banking", "pp_trade_school", 150),
    "pp_common_schooling_advance": ("age_4_reformation", "confessionalism_advance", "confessionalism", None, 150),
}


@pytest.mark.parametrize("key", sorted(ADVANCE_RULES))
def test_school_advances_sit_in_institution_trees(vanilla, key) -> None:
    age, parent, institution, unlock, ai = ADVANCE_RULES[key]
    body = _values(_blocks(ADVANCES)[key])
    assert body["age"] == age
    assert body["requires"] == parent
    assert body.get("unlock_building") == unlock
    assert _num(_values(body["ai_weight"])["add"]) == ai
    # the parent is the institution's root: depth 0 and the embraced-institution gate, as in vanilla
    roots = {}
    for path in sorted((vanilla / "advances").glob("0_age_of_*.txt")):
        roots.update(_blocks(path))
    root = _values(roots[parent])
    assert str(root["depth"]) == "0"
    assert f"institution:{institution}" in str(root["allow"])
    if unlock is None:
        assert _num(body["pp_village_school_levels"]) == 2  # half steps 2026-11-29 (1 until then)


def test_library_and_university(vanilla) -> None:
    culture = _blocks(CULTURE)
    library = _values(_values(culture["REPLACE:library"])["modifier"])
    assert {k: _num(v) for k, v in library.items()} == {
        "local_cultural_influence": 0.05, "local_nobles_max_literacy": 2.5, "local_burghers_max_literacy": 2.5,
        "local_clergy_max_literacy": 2.5, "local_monthly_literacy": 0.004, "local_institution_growth_modifier": 0.125,
        "local_burghers_desired_pop": 0.625, "local_clergy_desired_pop": 0.05, "local_nobles_desired_pop": 0.025,
    }  # half steps 2026-11-29: every line half per level
    assert "pp_library_ai_weight" in str(_values(culture["REPLACE:library"])["ai_construct_weight"])
    # education pyramid (2026-11-27): Library levels by rank, two of them allow a University
    assert _values(culture["REPLACE:library"])["max_levels"] == "pp_library_max_level"
    allow = _text(CULTURE, "REPLACE:university")
    assert "pp_library_levels >= pp_university_library_levels" in allow
    # a bare script value comparison shows as a missing text in the building requirements
    assert "text = pp_university_libraries_tt" in allow
    lib, uni = _values(culture["REPLACE:library"]), _values(culture["REPLACE:university"])
    # half steps 2026-11-29: own prices (Library 35 + 25 % a level, University 450 flat), half the staff
    assert _own_price("library", lib) == "pp_library_price" and _num(lib["increase_per_level_cost"]) == 0.25
    assert lib["employment_size"] == "religious_building_employment"
    assert _own_price("university", uni) == "pp_university_price" and "expensive" not in uni and "increase_per_level_cost" not in uni
    assert _num(uni["max_levels"]) == 2 and _num(uni["employment_size"]) == 0.025
    prices = _blocks(PRICES)
    assert {k: _num(_values(prices[f"pp_{k}_price"])["gold"]) for k in ("library", "university")} == {"library": 35, "university": 450}
    assert {k: _num(v) for k, v in _values(_blocks(METHODS)["pp_library_maintenance"]).items()
            if k not in {"icon_type", "icon", "category"}} == {"books": 0.1, "glass": 0.025}  # no paper
    university = _values(_values(culture["REPLACE:university"])["modifier"])
    # the Library sets how high, the University how fast (2026-11-27): half its old cap, no institution growth, a big speed
    assert _num(university["local_monthly_literacy"]) == 0.015  # 0.03 until the half steps of 2026-11-29
    assert {k: _num(v) for k, v in university.items() if "max_literacy" in k} == {
        "local_burghers_max_literacy": 2.5, "local_nobles_max_literacy": 2.5}
    assert not [k for k in university if "institution" in k]


def test_schooling_buildings_give_spare_room_and_the_ai_builds_them_where_it_is_missing(schools) -> None:
    """2026-11-27 (Jan): since job_room.py an unfilled job gives little room for its class (a fifth of a place for
    burghers), so new buildings hire from spare room. The schooling buildings add it for the classes they teach (in
    `modifier`: a school without staff gives none), and their AI weight rises where an open building of that class is
    short of workers and few people of the class are idle."""
    culture = _blocks(CULTURE)

    def room(body) -> dict[str, float]:
        return {k: _num(v) for k, v in _values(_values(body)["modifier"]).items() if k.endswith("_desired_pop")}

    # each level covers at least one building level of the class it is for (Jan): a laborer building level employs
    # 0.8, a guild level 0.25
    # half steps 2026-11-29: half per level, twice the levels
    assert room(schools["pp_village_school"]) == {"local_laborers_desired_pop": 0.5}  # 0.1 idle laborers x 5, no soldiers
    assert room(schools["pp_trade_school"]) == {"local_burghers_desired_pop": 1.35}  # 0.25 x 5 + 4 x its 0.025 jobs (job_room.py)
    assert room(culture["REPLACE:library"]) == {  # burghers 0.125 x 5 (job room: flat room counts a fifth)
        "local_burghers_desired_pop": 0.625, "local_clergy_desired_pop": 0.05, "local_nobles_desired_pop": 0.025}
    assert room(culture["REPLACE:university"]) == {  # burghers 0.3 x 5
        "local_burghers_desired_pop": 1.5, "local_clergy_desired_pop": 0.15,
        "local_nobles_desired_pop": 0.1}
    # none of it in raw_modifier, where staffing would not matter
    for body in (schools["pp_village_school"], schools["pp_trade_school"], culture["REPLACE:library"], culture["REPLACE:university"]):
        assert "desired_pop" not in str(_values(body).get("raw_modifier", ""))

    weights = {
        "pp_village_school": (SCHOOLS, "pp_village_school", []),
        "pp_trade_school": (SCHOOLS, "pp_trade_school", ["pp_spare_room_weight_burghers"]),
        "library": (CULTURE, "REPLACE:library", ["pp_spare_room_weight_burghers"]),
        "university": (CULTURE, "REPLACE:university", ["pp_spare_room_weight_burghers"]),
    }
    for name, (path, key, terms) in weights.items():
        text = _text(path, key)
        weight = text[text.index("ai_construct_weight = {"):]
        weight = weight[: weight.index("divide = {")]
        for term in terms:
            assert term in weight, (name, term)  # added before the income divide
        # 2026-12-17 (Jan): the capital's flat weight comes after the divide, so a rich owner still builds there
        assert "add = pp_capital_education_weight" in text[text.index("divide = {"):], name
    values = VALUES.read_text(encoding="utf-8-sig")
    assert "pp_spare_room_weight_laborers" not in values
    for pop, idle in (("burghers", "0.25"),):
        block = values[values.index(f"pp_spare_room_weight_{pop} = {{"):]
        block = block[: block.index("\n}\n") + 3]
        flat = " ".join(block.split())
        # the cheap test first, then the walk over the location's buildings
        assert flat.index("unemployed_pops_of_pop_type_in_location") < flat.index("any_buildings_in_location")
        assert f"building_pop_type = {pop} is_opened = yes is_full_capacity = no" in flat
        assert f'(pop_type:{pop})" < {idle}' in flat and "value = 100" in flat


def test_printing_shop_spreads_literacy() -> None:
    shop = _blocks(COMMON / "building_types" / "zz_pp_printing_press_shop.txt")
    body = next(v for k, v in shop.items() if k.endswith("printing_press_shop"))
    assert _num(_values(_values(body)["modifier"])["local_monthly_literacy"]) == 0.002


def test_pop_literacy_impact(vanilla) -> None:
    """Clergy, laborers and peasants are full REPLACE copies, so their literacy_impact is exactly what the mod writes
    (whether an injected block replaces vanilla's or adds to it is not established)."""
    pops = _blocks(POPS)
    impact = {k.split(":", 1)[1]: {e.key: _num(e.value) for e in _values(v)["literacy_impact"].entries}
              for k, v in pops.items() if k.startswith("REPLACE:")}
    assert set(impact) == {"clergy", "laborers", "peasants", "nobles", "burghers"}
    assert impact["clergy"] == {"local_pop_conversion_speed_modifier": 0.5,  # 0.25 until 2026-11-30
                                "local_pop_assimilation_speed_modifier": 0.5, "local_monthly_literacy": 0.008,
                                "local_pp_clergy_literacy": 1}
    # nobles and burghers keep vanilla's lines and add the number institution spread reads (2026-11-27)
    assert impact["nobles"] == {"local_cultural_tradition": 0.2, "local_monthly_control": 0.01,
                                "local_pp_nobles_literacy": 1}
    # no local_trades_per_burgher since 2026-12-11 (Jan): burgher trade capacity does not grow with literacy
    assert impact["burghers"] == {"local_monthly_development_modifier": 0.5,
                                  "local_building_establishment_speed": 0.5, "local_pp_burghers_literacy": 1}
    for estate in ("nobles", "clergy", "burghers"):
        share = _values(_values(pops[f"REPLACE:{estate}"])["pop_percentage_impact"])
        assert _num(share[f"local_pp_{estate}_share"]) == 1
    # no production efficiency line of vanilla; literate laborers organise and move up a little faster (Jan)
    assert impact["laborers"] == {"local_max_rgo_size_modifier": 0.05, "local_peasants_estate_power": 0.25,
                                  "local_pop_promotion_speed_modifier": 0.25}
    assert impact["peasants"]["local_peasants_estate_power"] == 0.25
    assert impact["peasants"]["local_pop_promotion_speed_modifier"] == 1.0
    # nothing else of vanilla's type lost: every vanilla key outside literacy_impact is in the copy
    original = _blocks(vanilla / "pop_types" / "00_default.txt")
    for key in impact:
        copy = _values(pops[f"REPLACE:{key}"])
        assert {e.key for e in original[key].entries} <= set(copy), key
        assert not [k for k in pops if k.endswith(f":{key}") and not k.startswith("REPLACE:")], key


def test_texts() -> None:
    text = LOC.read_text(encoding="utf-8-sig")
    for key in ("pp_village_school", "pp_trade_school", "pp_village_school_maintenance", "pp_trade_school_maintenance",
                "pp_village_schools_advance", "pp_reckoning_schools_advance", "pp_common_schooling_advance",
                "MODIFIER_TYPE_NAME_pp_village_school_levels", "PP_BUILDING_LEVEL_PRINTING_PRESS",
                "PP_BUILDING_LEVEL_EDUCATION_POLICY", "PP_BUILDING_LEVEL_SPECIALIZATION_RIGHTS"):
        assert f"  {key}:" in text, key
    for key in ("pp_village_school", "pp_trade_school", "pp_village_school_maintenance", "pp_trade_school_maintenance",
                "pp_village_schools_advance", "pp_reckoning_schools_advance", "pp_common_schooling_advance"):
        assert f"  {key}_desc:" in text, key
    # a live value's format, [...|0], is no number in the text
    shown = [re.sub(r"\[[^\]]*\]", "", line.split(":", 1)[1]) for line in text.splitlines()[1:]]
    assert not any(ch.isdigit() for line in shown for ch in line), "no numbers"


def test_average_literacy_research() -> None:
    """Research stays on the country's average literacy (Jan, 2026-11-26); a point is worth 2 % (vanilla 1 %),
    and the two other lines of vanilla's block are kept."""
    import re

    text = (MOD / "main_menu/common/static_modifiers/pp_country_modifiers.txt").read_text(encoding="utf-8-sig")
    block = re.search(r"(?s)TRY_REPLACE:average_literacy = \{(.*?)\n\}", text).group(1)
    assert re.search(r"\bresearch_speed_modifier = 2\.0\b", block)  # 2026-12-11 (Jan): 2 % a point, 1.2 until then
    assert "monthly_towards_innovative = societal_value_monthly_move" in block and "skill_of_new_artists = 0.1" in block




def test_education_pyramid(schools) -> None:
    """Village School -> Trade School; Libraries -> University -> Academy of Sciences in the capital (2026-11-27)."""
    assert "allow = { has_building = building_type:pp_village_school }" in _text(SCHOOLS, "pp_trade_school")
    academy = _values(schools["pp_academy_of_sciences"])
    assert academy["max_levels"] == "pp_academy_of_sciences_max_level"
    # 2026-11-28 (Jan): a small country-wide literacy bonus for every class; 2026-11-29 half steps: a quarter point and
    # +2 % research per level (2026-11-30, Jan: 1 % was too little), ten points and +80 % at all forty levels
    assert {k: _num(v) for k, v in _values(academy["capital_country_modifier"]).items()} == {
        # 2026-12-11 (Jan): +10 % research a level, the big countries' lever (0.02 before)
        "research_speed_modifier": 0.06, "global_disease_resistance": 0.003, **{f"global_{pop}_max_literacy": 0.25 for pop in
                                            ("nobles", "clergy", "burghers", "peasants", "laborers", "soldiers")}}
    # 2026-12-17 (Jan): literacy speed and promotion speed in the capital
    assert {k: _num(v) for k, v in _values(academy["modifier"]).items()} == {
        "local_cultural_influence": 0.125, "local_monthly_literacy": 0.001, "local_pop_promotion_speed": 0.0005}
    upkeep = _values(_blocks(METHODS)["pp_academy_of_sciences_maintenance"])
    assert {k: _num(upkeep[k]) for k in ("books", "paper", "glass", "tools")} == {
        "books": 0.25, "paper": 0.25, "glass": 0.25, "tools": 0.1}
    # staffed (the capital block is scaled by staffing) and never closed
    assert academy["pop_type"] == "clergy" and academy["can_close"] is False and academy["ai_forbid_shutdown"] is True
    assert [str(i) for i in academy["possible_production_methods"].items] == ["pp_academy_of_sciences_maintenance"]
    values = _blocks(VALUES)
    levels = _text(VALUES, "pp_academy_university_levels")
    assert "has_building = building_type:university" in levels
    advance = _values(_blocks(ADVANCES)["pp_academy_of_sciences_advance"])
    # 2026-12-11 (Jan): in the Global Trade tree of age 4, about when the first societies stood (age 5 before)
    assert advance["requires"] == "global_trade_advance" and advance["age"] == "age_4_reformation"
    assert advance["unlock_building"] == "pp_academy_of_sciences"
    text = LOC.read_text(encoding="utf-8-sig")
    for key in ("pp_academy_of_sciences", "pp_academy_of_sciences_desc", "pp_academy_of_sciences_maintenance",
                "pp_academy_of_sciences_maintenance_desc", "pp_academy_of_sciences_advance",
                "pp_academy_of_sciences_advance_desc", "PP_BUILDING_LEVEL_LOCATION_RANK",
                "PP_BUILDING_LEVEL_UNIVERSITIES"):
        assert f"  {key}:" in text, key
    assert (MOD / "in_game/gfx/interface/icons/buildings/pp_academy_of_sciences.dds").is_file()


# --- Society of Sciences rework (2026-11-28, Jan: rich countries should build it, very expensive, each level dearer,
# twice the levels, they come in slowly) ------------------------------------------------------------------------------

def _price_model() -> tuple[float, float]:
    """(price of the first level, increase_per_level_cost) as the building and the price file give them."""
    academy = _values(_blocks(SCHOOLS)["pp_academy_of_sciences"])
    gold = _num(_values(_blocks(PRICES)[_own_price("pp_academy_of_sciences", academy)])["gold"])
    return gold, _num(academy["increase_per_level_cost"])


def test_society_cap_is_twice_two_levels_per_three_universities_at_most_forty_one_at_a_time() -> None:
    values = _blocks(VALUES)
    # 2026-11-29: twice the old cap, 2 x floor(2 x sites / 3), at most forty (floor(2 x sites / 3), at most twenty, before)
    walk = _text(VALUES, "pp_academy_university_levels")
    assert "limit = { is_capital = yes }" in walk                       # the walk runs for the capital only
    assert "has_building = building_type:university } add = 2" in walk  # two per University site
    # 2026-12-11 (Jan): two levels per University site, at most forty (2 x floor(2 x sites / 3) until then)
    assert "divide" not in walk and "multiply" not in walk and walk.endswith("max = 30 }")  # 2026-12-17 (Jan): thirty (forty before)
    # one level at a time: the cap is the levels standing + 1 (a level under construction counts against it)
    top = _text(VALUES, "pp_academy_of_sciences_max_level")
    assert 'max = { desc = "PP_BUILDING_LEVEL_ONE_AT_A_TIME" value = this.pp_academy_next_level }' in top
    nxt = _values(values["pp_academy_next_level"])
    assert nxt["value"] == "this.pp_academy_levels" and _num(nxt["add"]) == 1
    assert 'add = "location_building_level(building_type:pp_academy_of_sciences)"' in _text(VALUES, "pp_academy_levels")
    # slow: a year and a half a level (2026-11-29 half steps; three years before)
    assert _num(_values(_blocks(SCHOOLS)["pp_academy_of_sciences"])["build_time"]) == 548


def test_society_price_rises_with_every_level() -> None:
    first, step = _price_model()
    # 2026-11-29: level n costs 2,500 + 500 x (n - 1), forty levels (10,000 x n and twenty levels, 2.1 M, from the
    # night of 2026-11-28; 30,000 + 15,000 a level before). The AI pays only what it holds (about 3 x tax base).
    # 2026-12-12 (Jan): 3,000 + 1,200 x (n - 1)
    assert first == 3000 and step == 0.4
    academy = _values(_blocks(SCHOOLS)["pp_academy_of_sciences"])
    assert "expensive" not in academy                                  # its own price, not the age's expensive one
    # engine: multiplier = 1 + increase_per_level_cost x levels standing (private construction_efficiency_140.md)
    prices = [round(first * (1 + step * standing)) for standing in range(30)]  # thirty levels since 2026-12-17
    assert all(b > a for a, b in zip(prices, prices[1:]))
    assert prices[9] == 13800 and prices[-1] == 37800 and sum(prices) == 612000
    # the AI weight reads the same price
    text = _text(VALUES, "pp_academy_next_price")
    assert text == f"{{ value = this.pp_academy_levels multiply = {step:g} add = 1 multiply = {first:g} }}"


def test_society_ai_weight_only_when_the_treasury_covers_the_next_level() -> None:
    academy = _text(SCHOOLS, "pp_academy_of_sciences")
    weight = academy[academy.index("ai_construct_weight = {"):]
    weight = weight[: weight.index("}") + 1]
    assert weight == "ai_construct_weight = { value = pp_academy_ai_weight }"      # not divided by income
    text = _text(VALUES, "pp_academy_ai_weight")
    for term in ("is_capital = yes", "has_advance = pp_academy_of_sciences_advance", "pp_academy_room > 0",
                 "pp_academy_gold_spare >= 0"):
        assert term in text, term
    assert text.startswith("{ value = 0 if =")                           # zero otherwise
    # 2026-11-29: 200 + 0.02 x the next price (250 for the first level; 200 is the size at which run 0f0a5482 bought)
    assert "value = this.pp_academy_next_price multiply = 0.02 add = 200 }" in text
    first, step = _price_model()
    assert 200 + 0.02 * first == 260  # 3,000 since 2026-12-12
    assert 200 + 0.02 * first * (1 + step * 39) > 0.0055 * first * (1 + step * 39)  # beats the engine's cost term
    spare = _text(VALUES, "pp_academy_gold_spare")
    # 2026-11-29: no reserve on top of the price (run 0f0a5482: no country with the advance ever met price + 1.5 x tax base)
    assert "add = gold" in spare and "country_tax_base" not in spare
    assert "subtract = this.pp_academy_next_price" in spare
    room = _values(_blocks(VALUES)["pp_academy_room"])
    assert room["value"] == "this.pp_academy_university_levels" and room["subtract"] == "this.pp_academy_levels"


def test_society_survives_a_capital_change_and_works_only_in_the_capital() -> None:
    academy = _values(_blocks(SCHOOLS)["pp_academy_of_sciences"])
    assert "remove_if" not in academy and "location_potential" not in academy
    allow = _text(SCHOOLS, "pp_academy_of_sciences")
    assert "allow = { is_capital = yes country_has_no_other_copy_of_building = { type = pp_academy_of_sciences } }" in allow
    # the country-wide effect sits in capital_country_modifier, which the engine applies for the current capital only
    assert "research_speed_modifier" in str(academy["capital_country_modifier"])
    assert not [k for k in _values(academy["modifier"]) if k.startswith("global_") or "research" in k]
