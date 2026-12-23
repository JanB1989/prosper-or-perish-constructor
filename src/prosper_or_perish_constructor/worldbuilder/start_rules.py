"""Conservative offline evaluation of the actual game-start caps and gates.

Unknown syntax fails closed and is reported. Engine-only RGO size and market
access use zero lower bounds; this may underplace buildings, never grants room.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_text
from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import load_merged_directory, load_profile
from prosper_or_perish_constructor import yaml_io


BUILDING_LEVEL = re.compile(r"location_building_level\(building_type:(\w+)\)")


def load_scripted_geographies(*roots):
    """Scripted geographies that are one plain list of locations (the Grand Canal): name -> set of location tags.

    Geographies built from areas, regions or several blocks are left out, so a rule that needs one stays unresolved.
    """
    found = {}
    for base in roots:
        folder = Path(base) / "in_game/common/scripted_geography"
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.txt")):
            text = re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig"))
            for match in re.finditer(r"(?m)^(\w+)\s*=\s*\{\s*location\s*=\s*\{([^{}]*)\}\s*\}", text):
                found[match.group(1)] = set(match.group(2).split())
    return found


class Unresolved(ValueError):
    pass


# Conditions on the country that builds (scope:actor, its range, relations, copies it owns, its cores): they decide who
# may order a building, not where it may stand. A setup building is ordered by the setup, so in the start check
# (ctx["placement"]) they hold; every condition on the location itself is evaluated (2026-10-24, Jan: by the book).
BUILDER_TRIGGERS = frozenset({
    "owner", "any_foreign_building_countries_in_location", "owner_owns_no_copies_of_building",
    "country_has_no_other_copy_of_building", "within_diplomatic_range", "within_naval_range_of",
    "within_colonial_range_of", "giving_scripted_relation", "in_trade_range_of", "is_subject_of",
    "has_primary_or_accepted_culture",
})


def _any(results):
    """OR over lazily evaluated branches: true if one is true, even when another cannot be read."""
    pending = None
    for result in results:
        try:
            if result():
                return True
        except Unresolved as exc:
            pending = exc
    if pending is not None:
        raise pending
    return False


def _all(results):
    """AND over lazily evaluated branches: false if one is false, even when another cannot be read."""
    pending = None
    for result in results:
        try:
            if not result():
                return False
        except Unresolved as exc:
            pending = exc
    if pending is not None:
        raise pending
    return True


def first(node, key, default=None):
    return next(iter(node.values(key)), default) if isinstance(node, CList) else default


def entries(node):
    # The parser represents the game's safe-equality '?=' as an anonymous entry
    # with the left-hand identifier in items. Treat that as ordinary equality.
    pending = iter(node.items)
    for entry in node.entries:
        key = next(pending, "?") if entry.key == "?" else entry.key
        yield key, entry.op, entry.value


class Rules:
    def __init__(self, repo, project):
        import tomllib

        cfg = tomllib.loads(project.read_text())
        order = repo / cfg.get("parser", {}).get(
            "load_order", "constructor.load_order.toml"
        )
        profile = load_profile("constructor", load_order_path=order)

        # The parser's merge drops an inject into a replaced block, as the engine does (river_flowing_through_N
        # carries its fish row once, from the World Builder's replace; the mod keeps no inject there).
        def merged(name, scope="in_game"):
            return {
                e.key: e.value
                for e in load_merged_directory(
                    profile, name, scope=scope, include_scalars=True
                ).entries
            }

        self.values = merged("script_values", "main_menu") | merged("script_values")
        self.triggers = merged("scripted_triggers")
        self.buildings = merged("building_types")
        self.statics = merged("static_modifiers", "main_menu") | merged(
            "static_modifiers"
        )
        self.towns = merged("town_setups")
        self.cultures = merged("cultures")
        self.ranks = merged("location_ranks")
        self.goods = merged("goods")
        # the start food model's modifier terms (start_food_terms.py): the pop types' literacy_impact food lines and
        # the serfdom societal value's pop food lines
        self.pop_types = merged("pop_types")
        self.societal_values = merged("societal_values")
        # Location classes carry local_monthly_food_modifier rows (vanilla plus the mod's cancelling injects).
        self.classes = {
            "climate": merged("climates"),
            "vegetation": merged("vegetation"),
            "topography": merged("topography"),
        }
        from eu5gameparser.clausewitz.parser import parse_file

        # Defines merge per namespace/key, unlike ordinary common databases.
        # The generic directory merger replaces repeated NLocation blocks.
        defines = {}
        paths = {}
        for layer in profile.layers:
            base = layer.root / "game" if layer.kind == "vanilla" else layer.root
            for path in sorted((base / "loading_screen/common/defines").glob("*.txt")):
                paths[path.name] = path
        for name, path in sorted(paths.items()):
            for group in parse_file(path).entries:
                if isinstance(group.value, CList):
                    for entry in group.value.entries:
                        defines[group.key, entry.key] = entry.value
        self.subsistence = float(defines["NLocation", "SUBSISTENCE_AGRICULTURE"])
        self.unsupported = Counter()
        import json

        # Grange levels the start planner may place per province capital (config/victuals_logistics.json)
        self.grange_start_maximum = int(json.loads(
            (repo / "config/victuals_logistics.json").read_text(encoding="utf-8"))["grange"]["start_maximum"])
        # scripted geographies given as plain location lists (load_scripted_geographies), by name
        self.geographies = {}
        self.footprint_classes = cfg["building_footprint"]["classes"]
        self.footprints = {}
        enabled = yaml_io.safe_load(
            (repo / "blueprints/buildings.manifest.yml").read_text()
        )["enabled"]
        # Accepted blueprints are authoritative before the normal render step.
        for path in sorted((repo / "blueprints/accepted/buildings").glob("*.yml")):
            data = yaml_io.safe_load(path.read_text(encoding="utf-8-sig"))
            b = data.get("building", {})
            self.footprints[b.get("key", path.stem)] = data.get("footprint")
            if (
                enabled.get("buildings/" + path.name)
                and b.get("mode") in ("CREATE", "REPLACE")
                and b.get("body")
                and b.get("key")
            ):
                self.buildings[b["key"]] = CList(
                    entries=parse_text(b["body"]).entries, items=[]
                )

    def value(self, value, ctx, depth=0):
        if depth > 40:
            raise Unresolved("recursive scripted value")
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, CList):
            result = 0.0
            matched = False
            for key, _, v in entries(value):
                if key in ("desc", "limit"):
                    continue
                if key in ("if", "else_if", "else"):
                    if key == "if":
                        matched = False
                    active = (key == "if" or not matched) and (
                        key == "else" or self.test(first(v, "limit"), ctx, depth + 1)
                    )
                    if active:
                        result = self._ops(v, ctx, result, depth + 1)
                        matched = True
                    continue
                result = self.op(key, v, ctx, result, depth + 1)
            return result
        key = str(value)
        if key.startswith(("this.", "root.")):
            # max-level tooltip helpers read through the location itself (cap_tooltips.py): same scope, same value
            key = key.split(".", 1)[1]
        if key in ctx:
            return float(ctx[key])
        if key.startswith("modifier:"):
            return float(ctx.get("modifiers", {}).get(key[9:], 0))
        if key.startswith(("owner.modifier:", "scope:owner.modifier:")):
            return 0.0
        if key.startswith("var:"):
            return float(ctx.get("variables", {}).get(key[4:], 0))
        match = BUILDING_LEVEL.fullmatch(key)
        if match:
            return float(ctx.get("buildings", {}).get(match[1], 0))
        if key == "total_building_levels":
            return sum(ctx.get("buildings", {}).values())
        if key == "pp_townsfolk_capacity":
            # the farm caps take the townsfolk's own capacity (total_population +1, unemployed_peasants -1) back out
            # of the flat; the simulated flat is land only and never had it
            return 0.0
        if key.startswith(("pp_farm_land_queued_outside_", "pp_wb_queued_")):
            # farm land / shared improvement levels under construction: nothing is under construction at the game start
            return 0.0
        if key in self.values:
            return self.value(self.values[key], ctx, depth + 1)
        raise Unresolved("value " + key)

    def _ops(self, node, ctx, result, depth):
        # Keep the accumulator when entering a conditional script-value block.
        matched = False
        for key, _, v in entries(node):
            if key in ("limit", "desc"):
                continue
            if key in ("if", "else_if", "else"):
                if key == "if":
                    matched = False
                active = (key == "if" or not matched) and (
                    key == "else" or self.test(first(v, "limit"), ctx, depth + 1)
                )
                if active:
                    result = self._ops(v, ctx, result, depth + 1)
                    matched = True
            else:
                result = self.op(key, v, ctx, result, depth + 1)
        return result

    def op(self, key, v, ctx, result, depth):
        if key == "floor":
            return math.floor(result + 1e-9)
        if key == "ceiling":
            return math.ceil(result - 1e-9)
        if key == "round":
            return round(result)
        n = self.value(v, ctx, depth)
        if key == "value":
            return n
        if key == "add":
            return result + n
        if key == "subtract":
            return result - n
        if key == "multiply":
            return result * n
        if key == "divide":
            if not n:
                raise Unresolved("division by zero")
            return result / n
        if key == "min":
            return max(result, n)  # EU5: lower bound
        if key == "max":
            return min(result, n)
        raise Unresolved("operation " + key)

    def test(self, node, ctx, depth=0):
        if node is None:
            return True
        if depth > 40:
            raise Unresolved("recursive trigger")
        if not isinstance(node, CList):
            raise Unresolved("non-block trigger")

        def single(key, op, v):
            if key in ("and", "or", "not", "nor"):
                key = key.upper()
            if key == "text":
                return True
            if ctx.get("placement") and (key in BUILDER_TRIGGERS or key.startswith("scope:")):
                return True
            if key == "dominant_culture" and isinstance(v, CList):
                return self.test(v, self.culture_scope(ctx), depth + 1)
            if key == "dominant_culture.language":
                return self.culture_scope(ctx)["language"] == str(v).split(":")[-1]
            if key == "has_culture_group":
                return str(v).split(":")[-1] in ctx.get("culture_groups", ())
            if key == "any_pop":
                return any(self.test(v, {"culture": p.culture, "religion": p.religion, "pop_type": p.type}, depth + 1)
                           for p in ctx.get("pops", ()))
            if key in ("market", "is_produced_in_location_market", "is_produced_in_market") and "market_goods" not in ctx:
                raise Unresolved("trigger " + key)
            if key == "market":
                return self.test(v, {"market_goods": ctx["market_goods"], "placement": ctx.get("placement")}, depth + 1)
            if key in ("is_produced_in_location_market", "is_produced_in_market"):
                return str(v).split(":")[-1] in ctx["market_goods"]
            if key in ("AND", "limit", "custom_tooltip"):
                return self.test(v, ctx, depth + 1)
            if key == "OR":
                return _any(lambda e=e: single(*e) for e in entries(v))
            if key == "NOT":
                return not self.test(v, ctx, depth + 1)
            if key == "NOR":
                return not _any(lambda e=e: single(*e) for e in entries(v))
            if key == "trigger_if":
                limit = first(v, "limit")
                rest = CList([e for e in v.entries if e.key != "limit"], list(v.items))
                return not self.test(limit, ctx, depth + 1) or self.test(rest, ctx, depth + 1)
            if key == "is_core_of" and str(v) in ("owner", "scope:actor") and "integration_level" in ctx:
                return ctx["integration_level"] == "core"
            if key == "always":
                return bool(v)
            if key == "is_in_scripted_geography":
                name = str(v).split(":")[-1]
                if name not in self.geographies:
                    raise Unresolved("trigger " + key + " " + name)
                return ctx.get("location_tag") in self.geographies[name]
            if key in ctx.get("trigger_values", {}):
                # scripted triggers the start model knows the answer to (water access, read from the map)
                return ctx["trigger_values"][key] == (str(v) == "yes" if isinstance(v, str) else bool(v))
            if key in self.triggers:
                trigger = self.triggers[key]
                if isinstance(v, CList):
                    trigger = self._bound_trigger(key, v)
                return self.test(trigger, ctx, depth + 1) == bool(v)
            if key == "any_neighbor_location":
                return any(self.test(v, n, depth + 1) for n in ctx.get("neighbors", []))
            if key == "has_variable":
                return str(v) in ctx.get("variables", {})
            if key == "has_building":
                return ctx.get("buildings", {}).get(str(v).split(":")[-1], 0) > 0
            if key == "has_location_modifier":
                # the engine's own statics (river_flowing_through_N) are invisible to has_location_modifier; their
                # values still count in modifier:<key> (ctx["modifiers"])
                return str(v) in ctx.get("static_modifiers", set()) and str(v) not in ctx.get("engine_modifiers", ())
            if key == "has_town_rights":
                return str(v).split(":")[-1] in ctx.get("town_rights", set())
            if key == "exists":
                return str(v) == "owner" and bool(ctx.get("owner"))
            if key == "owner":
                # No assumed country technologies or event flags at the start.
                return self.test(
                    v,
                    {"variables": {}, "buildings": {}, "has_advance": False},
                    depth + 1,
                )
            if key == "province":
                # No province variables before the game's first monthly refresh.
                return self.test(v, {"variables": {}}, depth + 1)
            if key == "has_advance":
                return False
            if key == "current_age":
                return str(v).split(":")[-1] == "age_1_traditions"
            if key == "current_age_or_later":
                return first(v, "age") == "age_1_traditions"
            if key == "this":
                text = str(v)
                if text.startswith("culture:") and "culture" in ctx:
                    return ctx["culture"] == text.split(":")[-1]
                if text.startswith("c:") and text.endswith(".capital") and "country_capitals" in ctx:
                    return ctx.get("location_tag") == ctx["country_capitals"].get(text[2:-len(".capital")])
                if not text.startswith("location:"):
                    raise Unresolved("trigger this = " + text)
                return ctx.get("location_tag") == text.split(":")[-1]
            if key in ctx and not isinstance(v, CList):
                actual = ctx[key]
                expected = str(v).split(":")[-1] if isinstance(v, str) else v
                if op != "=" and isinstance(actual, (int, float)):   # a number compared (development > 450)
                    expected = self.value(v, ctx, depth + 1)
            elif key.startswith(("modifier:", "var:", "owner.modifier:")) or key in self.values:
                # a script value compared (the cap clamps: pp_wb_cap_<key>_open < 0)
                actual = self.value(key, ctx, depth + 1)
                expected = self.value(v, ctx, depth + 1)
            else:
                raise Unresolved("trigger " + key)
            if op == "=":
                return actual == expected
            if op == "!=":
                return actual != expected
            if op == ">":
                return actual > expected
            if op == ">=":
                return actual >= expected
            if op == "<":
                return actual < expected
            if op == "<=":
                return actual <= expected
            raise Unresolved("comparison " + op)

        return _all(lambda entry=entry: single(*entry) for entry in entries(node))

    def culture_scope(self, ctx):
        """The location's dominant culture as a trigger scope: its name, culture groups and language."""
        culture = ctx.get("dominant_culture")
        if not culture:
            raise Unresolved("trigger dominant_culture")
        body = self.cultures.get(str(culture))
        if not isinstance(body, CList):
            raise Unresolved(f"unknown culture {culture}")
        groups = first(body, "culture_groups")
        return {"culture": str(culture), "language": str(first(body, "language", "")).split(":")[-1],
                "culture_groups": set(groups.items) if isinstance(groups, CList) else set(),
                "placement": ctx.get("placement")}

    def _bound_trigger(self, key, args):
        """A scripted trigger with its ``$arg$`` parameters substituted, parsed once per argument set."""
        cache_key = (key, tuple((arg.key, str(arg.value)) for arg in args.entries))
        cache = self.__dict__.setdefault("_bound_triggers", {})
        bound = cache.get(cache_key)
        if bound is None:
            from eu5gameparser.clausewitz.serializer import render_value

            text = render_value(self.triggers[key])
            for name, value in cache_key[1]:
                text = text.replace("$" + name + "$", value)
            bound = cache[cache_key] = parse_text("trigger = " + text).entries[0].value
        return bound

    def cap(self, key, ctx, *, gates=True):
        try:
            body = self.buildings[key]
            if gates:
                if (
                    first(body, ctx.get("location_rank", "rural_settlement"), False)
                    is not True
                ):
                    return 0
                if not self.test(first(body, "location_potential"), ctx):
                    return 0
                if not self.test(first(body, "allow"), ctx):
                    return 0
            value = first(body, "max_levels")
            if value is None:
                raise Unresolved("missing max_levels")
            result = self.value(value, ctx)
            if ctx.get("initializing") and key == "grange" and gates:
                # the Grange's cap is the province's lasting food surplus, which the game measures over its first
                # years; the planner places by the pool's modelled surplus instead, up to the start maximum
                result = max(result, self.grange_start_maximum)
            if ctx.get("initializing") and key in (
                "victualling_yard",
                "purveyors_store",
                "tavern",
            ):
                # Navigation state variables are seeded by on_game_start, after
                # setup buildings: do not spend that extra room prematurely.
                result = min(result, self.value(value, {**ctx, "neighbors": []}))
            return max(0, math.floor(result + 1e-8))
        except (Unresolved, KeyError) as exc:
            self.unsupported[f"{key}: {exc}"] += 1
            return 0

    def number(self, key, field, default=0):
        body = self.buildings.get(key)
        value = first(body, field, default)
        return (
            self.value(value, {})
            if not isinstance(value, str) or value in self.values
            else value
        )

    def modifiers(self, key, section="modifier"):
        body = self.buildings.get(key)
        result = defaultdict(float)
        for block in body.values(section) if body else []:
            if not isinstance(block, CList):
                continue
            for entry in block.entries:
                if isinstance(entry.value, (int, float)):
                    result[entry.key] += entry.value
        if section == "raw_modifier" and key in self.footprints:
            share = self.footprint_classes.get(self.footprints[key], "ignore")
            if share != "ignore":
                from decimal import Decimal

                from prosper_or_perish_constructor.building_footprint import (
                    capacity_per_level,
                )

                result["local_population_capacity"] = float(
                    capacity_per_level(
                        Decimal(str(share)),
                        Decimal(str(self.number(key, "employment_size", 0))),
                    )
                )
        return dict(result)

    def numbers(self, key):
        return {
            "employment_size": float(self.number(key, "employment_size", 0)),
            "pop_type": self.number(key, "pop_type", "laborers"),
            "local_monthly_food": self.modifiers(key).get("local_monthly_food", 0),
        }

    def victuals_pop_factors(self, good="victuals"):
        """Monthly demand per 1,000 pops of each type from the good's ``demand_add`` x ``demand_multiply``
        (the game's nominal demand; the start config scales it to what the market actually shows)."""
        body = getattr(self, "goods", {}).get(good)
        adds, mults = {}, {}
        for block in body.values("demand_add") if isinstance(body, CList) else []:
            if isinstance(block, CList):
                adds.update({e.key: float(e.value) for e in block.entries if isinstance(e.value, (int, float))})
        for block in body.values("demand_multiply") if isinstance(body, CList) else []:
            if isinstance(block, CList):
                mults.update({e.key: float(e.value) for e in block.entries if isinstance(e.value, (int, float))})
        return {kind: add * mults.get(kind, 1.0) for kind, add in adds.items()}

    def food_modifier(self, rank, classes):
        """Sum of ``local_monthly_food_modifier`` from the rank and the location's classes
        (``{"climate": key, "vegetation": key, "topography": key}``); scales all local food, subsistence included."""

        def rows(body, section):
            total = 0.0
            for block in body.values(section) if isinstance(body, CList) else []:
                if isinstance(block, CList):
                    for entry in block.entries:
                        if entry.key == "local_monthly_food_modifier" and isinstance(entry.value, (int, float)):
                            total += float(entry.value)
            return total

        total = rows(getattr(self, "ranks", {}).get(rank), "rank_modifier")
        for kind, key in (classes or {}).items():
            if key:
                total += rows(getattr(self, "classes", {}).get(kind, {}).get(str(key)), "location_modifier")
        return total
