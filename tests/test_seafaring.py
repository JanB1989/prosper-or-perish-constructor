"""Naval powers by geography (2026-12-22, Jan): the societal value Land vs Naval follows where a country's people live.

Pins the rule of script_values/pp_seafaring_values.txt by what it computes; sized on run ff42658a (AGENTS.md).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList

MOD = Path(__file__).resolve().parents[1] / "mod" / "pp"
VALUES = MOD / "in_game/common/script_values/pp_seafaring_values.txt"
AUTO = MOD / "in_game/common/auto_modifiers/pp_seafaring.txt"
LOC = MOD / "main_menu/localization/english/pp_modifiers_l_english.yml"
RIVER = "NOT = { has_location_modifier = pp_river_port }"


def _objects(path: Path) -> dict[str, CList]:
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf"), f"{path.name} needs a UTF-8 BOM"
    return {e.key: e.value for e in parse_text(raw.decode("utf-8-sig").replace("?=", "=")).entries if isinstance(e.value, CList)}


OBJECTS = _objects(VALUES)


def _limit(entries, scope: dict) -> bool:
    for e in entries:
        if e.key == "NOT":
            ok = not _limit(e.value.entries, scope)
        elif e.key in ("capital", "capital.province", "any_location_in_province"):
            ok = _limit(e.value.entries, scope.get(e.key, scope))
        else:
            ok = scope.get(e.key, False) == (e.value if not isinstance(e.value, str) or e.value not in ("yes", "no") else e.value == "yes")
        if not ok:
            return False
    return True


def _value(node, scope: dict, result: float = 0.0) -> float:
    if not isinstance(node, CList):
        if isinstance(node, (int, float)):
            return float(node)
        return _value(OBJECTS[node], scope) if node in OBJECTS else float(scope[node])
    taken = False
    for e in node.entries:
        if e.key in ("if", "else_if", "else"):
            if e.key == "if":
                taken = False
            limit = e.value.first("limit")
            if not taken and (limit is None or _limit(limit.entries, scope)):
                taken = True
                result = _value(CList([x for x in e.value.entries if x.key != "limit"]), scope, result)
        elif e.key in ("every_port_in_country", "every_subject"):
            body = CList([x for x in e.value.entries if x.key != "limit"])
            for item in scope.get(e.key, []):
                if _limit(e.value.first("limit").entries, item):
                    result = _value(body, item, result)
        else:
            x = _value(e.value, scope)
            result = {"value": x, "add": result + x, "subtract": result - x, "multiply": result * x, "divide": result / x if x else 0,
                      "min": max(result, x), "max": min(result, x)}[e.key]
    return result


def _country(*, home: float = 0, far: float = 0, river: float = 0, inland: float = 0, capital: str = "inland", colonies: int = 0) -> dict:
    def port(people: float, area: str, on_river: bool = False) -> dict:
        return {"population": people, "area": area, "has_location_modifier": "pp_river_port" if on_river else "none", "is_port": True}

    sea, dry = port(0, "x"), {"is_port": False}
    return {"every_port_in_country": [port(home, "owner.capital.area"), port(far, "elsewhere"), port(river, "elsewhere", True)],
            "every_subject": [{"is_colonial_subject": True}] * colonies + [{"is_colonial_subject": False}],
            "total_population": home + far + river + inland,
            "capital": sea if capital == "sea" else port(0, "x", True) if capital == "river" else dry,
            "capital.province": sea if capital in ("sea", "province") else dry}


@pytest.mark.parametrize(("country", "seafaring", "push"), [
    (_country(inland=100), 0.0, -0.5),                                            # Bohemia
    (_country(river=60, inland=40, capital="river"), 0.0, -0.5),                  # Muscovy, Hungary: river ports only
    (_country(home=100, capital="sea"), 0.6, 0.375),                              # a one-harbour republic
    (_country(home=20, far=60, inland=20, capital="sea"), 0.72, 0.555),           # England
    (_country(far=20, inland=80, capital="inland"), 0.1, -0.375),                 # Vijayanagar
    (_country(far=20, inland=80, capital="inland", colonies=9), 0.5, 0.225),      # Castile with an empire overseas
    (_country(far=50, inland=50, capital="province"), 0.35, 0.0),
    (_country(far=100, capital="sea", colonies=9), 1.0, 0.6),
])
def test_the_push_follows_the_people_in_sea_ports(country: dict, seafaring: float, push: float) -> None:
    assert _value("pp_seafaring", country) == pytest.approx(seafaring)
    assert _value("pp_seafaring_push", country) == pytest.approx(push)
    assert _value("pp_continental_push", country) == pytest.approx(-push)


def test_one_modifier_each_way_and_never_both() -> None:
    auto = _objects(AUTO)
    assert set(auto) == {"pp_seafaring_nation", "pp_continental_nation"}
    for name, scale, line, sign in (("pp_seafaring_nation", "pp_seafaring_push", "monthly_towards_naval", ">"),
                                    ("pp_continental_nation", "pp_continental_push", "monthly_towards_land", "<")):
        body = auto[name]
        assert body.first("scales_with") == scale and body.first(line) == 1
        assert ("pp_seafaring_push", sign) in {(e.key, e.op) for e in body.first("potential_trigger").entries}
        assert ("total_population", ">") in {(e.key, e.op) for e in body.first("potential_trigger").entries}  # no division by 0


def test_both_modifiers_have_a_name_and_a_plain_description() -> None:
    text = LOC.read_text(encoding="utf-8-sig")
    for name in _objects(AUTO):
        # A breakdown prints only the name, so the name itself opens the description.
        assert re.search(rf'^AUTO_MODIFIER_NAME_{name}: "#TOOLTIP:SIMPLE_CUSTOM,AUTO_MODIFIER_DESC_{name} #L [A-Z][A-Za-z ]+#!#!"$', text, re.MULTILINE)
        desc = re.search(rf'^AUTO_MODIFIER_DESC_{name}: "(.+)"$', text, re.MULTILINE)
        assert desc and not re.search(r"\d", re.sub(r"\[[^\]]*\]", "", desc.group(1)))


def test_docks_and_river_ports_raise_the_force_a_blockade_needs() -> None:
    """A quarter point per tier of the dock line (the AI builds it), half a point on a river port."""
    for i, building in enumerate(("wharf", "dock", "dry_dock", "shipyard", "grand_shipyard", "naval_base"), 1):
        body = next(v for k, v in _objects(MOD / f"in_game/common/building_types/zz_pp_{building}.txt").items() if k.split(":")[-1] == building)
        assert body.first("raw_modifier").first("blockade_force_required") == pytest.approx(0.25 * i), building
    river = _objects(MOD / "main_menu/common/static_modifiers/pp_navigation_modifiers.txt")["pp_river_port"]
    assert river.first("blockade_force_required") == pytest.approx(0.5)


def test_naval_powers_research_what_carries_control_over_the_sea() -> None:
    """The AI weight follows the seafaring share, so an inland realm gives these advances none."""
    advances = _objects(MOD / "in_game/common/advances/pp_naval_advances_adjustments.txt")
    weights = {k.split(":")[-1]: _value(v.first("ai_weight"), _country(home=20, far=60, inland=20, capital="sea")) for k, v in advances.items()}
    assert weights == pytest.approx({"port_cost_distance_from_capital_advance": 144, "coastal_trade_routes_advance": 72, "global_trade_routes_advance": 72})
    assert all(_value(v.first("ai_weight"), _country(river=60, inland=40)) == 0 for v in advances.values())
