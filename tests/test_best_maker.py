"""The workshops' comparison with the best maker of their market (best_maker.py), run on the generated script itself."""

from __future__ import annotations

from pathlib import Path
import re

import pytest
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor import best_maker as bm
from prosper_or_perish_constructor import payback_weight as pw
from prosper_or_perish_constructor.script_eval import _entries, _read

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
VANILLA = Path.home() / ".cache/eu5-vanilla/game"

pytestmark = pytest.mark.skipif(not (MOD / bm.VALUES).is_file(), reason="mod not built")

CONFIG = bm.load_config(ROOT / "constructor.toml")


class Game:
    """Locations as dicts: market (the name of its centre), out (bonus of the good), levels, rights, vars. Runs values and
    effects with the engine's rules (min / max are bounds, a link behind ?= that leads nowhere skips its block)."""

    def __init__(self, places: dict[str, dict], good: str = "glass"):
        self.good, self.places = good, {name: {"levels": 0, "rights": set(), "vars": {}, "out": 1.0, **p} for name, p in places.items()}
        self.values = _read([MOD / bm.VALUES])
        self.effects = _read([MOD / bm.EFFECTS])
        self.saved: dict = {}

    # a scope is a tuple of location names, the current one last; None = the link leads nowhere
    def link(self, path: str, stack: tuple) -> str | float | None:
        here = stack[-1]
        for part in path.replace("market.location", "centre").split("."):
            if part == "this":
                continue
            if part == "centre":
                here = self.places[here]["market"]
            elif part.startswith("var:"):
                here = self.places[here]["vars"].get(part[4:])
            elif part.startswith("scope:"):
                here = self.saved.get(part[6:])
            else:
                raise AssertionError(f"link {path}")
            if here is None:
                return None
        return here

    def num(self, v, stack) -> float:
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, CList):
            return self.block(v, stack, 0.0)
        if v == f"pp_bm_out_{self.good}":
            return self.places[stack[-1]]["out"]
        if v == f"pp_location_{self.good}_line_levels":
            return self.places[stack[-1]]["levels"]
        if v in self.values:
            return self.block(self.values[v], stack, 0.0)
        found = self.link(str(v), stack)
        assert isinstance(found, float), v
        return found

    def block(self, node, stack, result: float) -> float:
        done = False
        for key, _op, v, _safe in _entries(node):
            if key == "limit":
                continue
            if key == "save_temporary_scope_as":
                self.saved[str(v)] = stack[-1]
            elif key in ("if", "else_if", "else"):
                if key != "if" and done:
                    continue
                done = key == "else" or self.test(v.first("limit"), stack)
                if done:
                    result = self.block(v, stack, result)
            elif isinstance(v, CList) and key not in ("add", "subtract", "multiply", "divide", "min", "max", "value"):
                target = self.link(key, stack)
                if target is not None:
                    result = self.block(v, (*stack, target), result)
            else:
                n = self.num(v, stack)
                result = {"value": lambda: n, "add": lambda: result + n, "subtract": lambda: result - n,
                          "multiply": lambda: result * n, "divide": lambda: result / n,
                          "min": lambda: max(result, n), "max": lambda: min(result, n)}[key]()
        return result

    def test(self, node, stack) -> bool:
        def one(key, op, v) -> bool:
            if key == "OR":
                return any(one(k, o, x) for k, o, x, _s in _entries(v))
            if key == "NOT":
                return not self.test(v, stack)
            if key == "exists":
                return True
            if key == "has_variable":
                return v in self.places[stack[-1]]["vars"]
            if key == "has_town_rights":
                return str(v).split(":")[1] in self.places[stack[-1]]["rights"]
            if key == "scope:pp_bm_type":
                return self.saved["pp_bm_type"] == str(v).split(":")[1]
            if op == "=" or op == "?=":
                return self.link(key, stack) is not None and self.link(key, stack) == self.link(str(v), stack)
            return {">": lambda a, b: a > b, ">=": lambda a, b: a >= b}[op](self.num(key, stack), self.num(v, stack))
        return all(one(k, o, x) for k, o, x, _s in _entries(node))

    def run(self, node, stack) -> None:
        done = False
        for key, _op, v, _safe in _entries(node):
            if key == "limit":
                continue
            if key in ("if", "else_if", "else"):
                if key != "if" and done:
                    continue
                done = key == "else" or self.test(v.first("limit"), stack)
                if done:
                    self.run(v, stack)
            elif key == "save_temporary_scope_as":
                self.saved[str(v)] = stack[-1]
            elif key == "save_temporary_scope_value_as":
                self.saved[str(v.first("name"))] = self.num(v.first("value"), stack)
            elif key == "set_variable":
                self.places[stack[-1]]["vars"][str(v.first("name"))] = self.link(str(v.first("value")), stack)
            else:
                target = self.link(key, stack)
                if target is not None:
                    self.run(v, (*stack, target))

    def offer(self, place: str) -> None:
        text = (MOD / bm.EFFECTS).read_text(encoding="utf-8-sig")
        body = re.search(r"^pp_bm_offer = \{.*?^\}", text, re.MULTILINE | re.DOTALL).group(0).replace("$good$", self.good)
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.txt"
            path.write_text(body, encoding="utf-8")
            self.run(_read([path])["pp_bm_offer"], (place,))

    def get(self, what: str, place: str) -> float:
        return self.block(self.values[f"pp_bm_{what}_{self.good}"], (place,), 0.0)

    def best(self, centre: str = "centre") -> tuple:
        v = self.places[centre]["vars"]
        return v.get(f"pp_best_maker_{self.good}"), v.get(f"pp_next_maker_{self.good}")


def market(**makers) -> Game:
    places = {"centre": {"market": "centre"}, "site": {"market": "centre"}, "other": {"market": "other"}}
    places.update({name: {"market": "centre", "levels": 3, "out": out} for name, out in makers.items()})
    return Game(places)


@pytest.mark.parametrize("order", [("a", "b", "c"), ("c", "b", "a"), ("b", "c", "a"), ("b", "a", "c"), ("a", "c", "b")])
def test_the_offers_find_the_two_best_makers_in_any_order(order):
    game = market(a=1.5, b=1.2, c=1.0)
    for name in order:
        game.offer(name)
        game.offer(name)  # the next level of the same town changes nothing
    assert game.best() == ("a", "b")


def test_a_site_loses_slope_times_what_it_is_behind_the_best_maker():
    game = market(a=1.5, b=1.2)
    assert game.get("factor", "site") == pytest.approx(CONFIG.scale)  # nobody makes it here yet
    game.offer("a")
    game.offer("b")
    assert game.get("factor", "a") == pytest.approx(CONFIG.scale)
    assert game.get("factor", "b") == pytest.approx(CONFIG.scale * (1 - CONFIG.slope * 0.2))
    assert game.get("factor", "site") == pytest.approx(CONFIG.scale * CONFIG.floor)
    game.places["site"]["out"] = 1.8  # a better site than the best maker loses nothing
    assert game.get("factor", "site") == pytest.approx(CONFIG.scale)
    game.places["b"]["rights"].add("pp_glass_charter")
    assert game.get("factor", "b") == pytest.approx(CONFIG.scale * CONFIG.right * (1 - CONFIG.slope * 0.2))


def test_a_maker_that_stopped_or_left_the_market_counts_as_none_and_is_replaced():
    game = market(a=1.5, b=1.2)
    game.offer("a")
    game.offer("b")
    game.places["a"]["levels"] = 0
    assert game.get("best", "b") == 0 and game.get("factor", "site") == pytest.approx(CONFIG.scale)
    game.offer("b")
    assert game.best()[0] == "b"
    game.places["b"]["market"] = "other"
    assert game.get("best", "site") == 0
    game.places["site"].update(levels=1)
    game.offer("site")
    assert game.best()[0] == "site"


def test_the_lead_is_read_against_the_best_other_maker():
    game = market(a=1.5, b=1.2)
    game.offer("a")
    assert game.get("rival", "a") == 0  # alone
    game.offer("b")
    assert (game.get("rival", "a"), game.get("rival", "b"), game.get("rival", "site")) == (1.2, 1.5, 1.5)
    for place, kind, rival, lead in (("a", "glass_guild", 1.2, 0.25), ("b", "glass_mill", 1.5, -0.2), ("a", "granary", -1, None)):
        game.saved.update(pp_bm_loc=place, pp_bm_type=kind)
        assert game.block(game.values["pp_bm_rival_here"], (None,), 0.0) == pytest.approx(rival)
        if lead is not None:
            assert game.block(game.values["pp_bm_lead_here"], (None,), 0.0) == pytest.approx(lead)


def test_every_workshop_term_ends_in_the_comparison_and_no_other():
    text = (MOD / pw.OUTPUT).read_text(encoding="utf-8-sig")
    found = dict(re.findall(r"^pp_pb_(\w+) = \{(?:(?!^\}).)*?multiply = pp_bm_factor_(\w+)$", text, re.MULTILINE | re.DOTALL))
    goods = bm.good_of(MOD)
    assert found == {name: good for name, good in goods.items() if name in found}
    named = {m for path in (MOD / "in_game/common/building_types").glob("*.txt")
             for m in re.findall(r"add = pp_pb_(\w+)", path.read_text(encoding="utf-8-sig"))}
    assert set(goods) & named == set(found)
    assert len(found) > 60


def test_a_finished_level_offers_every_workshop_type_once():
    text = (MOD / bm.EFFECTS).read_text(encoding="utf-8-sig")
    built = re.search(r"^pp_bm_built = \{.*?^\}", text, re.MULTILINE | re.DOTALL).group(0)
    listed = re.findall(r"building_type = building_type:(\w+)", built)
    assert sorted(listed) == sorted(bm.good_of(MOD))
    action = (MOD / bm.ON_ACTION).read_text(encoding="utf-8-sig")
    assert re.search(r"^on_building_built = \{\s*on_actions = \{\s*pp_bm_on_built", action, re.MULTILINE)
    assert action.index("pp_start_town_charters_action") < action.index("\t\tpp_bm_start")


def test_the_start_charters_meet_the_charters_own_rules():
    setup = "\n".join(p.read_text(encoding="utf-8-sig") for p in (MOD / "main_menu/setup/1337").glob("*.txt"))
    limits = (MOD / "in_game/common/script_values/pp_specialization_town_rights_values.txt").read_text(encoding="utf-8-sig")
    held = re.findall(r"^\s*(\w+) = (\w+)\s*$", (VANILLA / "main_menu/setup/1337/24_town_rights.txt").read_text(encoding="utf-8-sig"), re.MULTILINE)
    slots = {"city": 2, "town": 1}
    lines = bm.workshop_goods(MOD)
    assert CONFIG.start_charters
    for town, good in CONFIG.start_charters.items():
        levels = sum(int(n) for kind, n in re.findall(rf"(\w+) = \{{ tag = \w+ level = (\d+) location = {town} \}}", setup) if kind in lines[good])
        need = int(re.search(rf"pp_{good}_charter_line_levels = (\d+)", limits)[1])
        assert levels >= need, (town, good, levels)
        rank = re.search(rf"^\t{town} = \{{\s*rank = (?:location_rank:)?(\w+)", setup, re.MULTILINE)[1]
        assert sum(name == town for name, _right in held) < slots[rank], town
