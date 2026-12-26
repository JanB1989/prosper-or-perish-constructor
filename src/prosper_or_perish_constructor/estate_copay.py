"""Estate co-payment of crown constructions (test branch ``estate-copay``; Jan 2026-12-12, groups 2026-12-13).

A country's choices (societal values, estate privileges, ...) can make a group of buildings cheaper for the crown, and
an estate pays exactly the cut out of its purse when a level is ordered. The AI's builder and a player's automatic
builder see the cut price and need nothing else. Estates still build what the mod leaves open to them (no production
building, building_shutdown.py); the engine does not call the construction hook for an estate's own order.

- **A cut is in the price only as far as its estate stands behind it** (2026-12-13): every cut is scaled by the paying
  estate's factor, 0..1 = its satisfaction (nothing at ``satisfaction_zero``, all from ``satisfaction_full``) x its purse
  (nothing at ``reserve``, all from ``purse_months`` of its taxable income, ``purse_full`` gold at least). So the builder decides on a price that will be paid. The price
  follows a change a month or two late (auto modifiers); in that window the crown pays what the purse cannot cover,
  counted in ``pp_cp_topup_<estate>``.
- **The factor is worked out once a month** (2026-12-17, Jan: "average this out"): the country's stored-food refresh
  (``on_action/pp_stored_food.txt``, both the AI and the played country's) calls ``pp_cp_refresh_shares``, which keeps
  each estate's factor in the country variable ``pp_cp_f_<estate>`` (+100: a variable at 0 reads as unset). The auto
  modifiers' ``scales_with`` read it through ``pp_cp_<estate>_share`` (the live factor until the first refresh). The
  engine re-evaluates every auto modifier at every country modifier rebuild (about three a month), and each one read
  satisfaction, purse and taxable income again: 2.3 s a game year in the profile of 1367. So the cut in force lags
  satisfaction and purse by up to a month more; the tools' conditions (privileges, societal values) stay live.
- A tool may name a ``payer``: that estate pays the tool's cuts in place of the group's own estate (the peasants on
  kitchens and stores). The hook splits an order's cut between the two.
- ``config/estate_copay.toml`` names the **groups** (a set of buildings and the estate that pays for it: farms, mines,
  glass and pottery works, schools ...) and the **tools** (what gives which group which cut). A building is in the
  first group whose rule matches it; buildings in no group get no help. The estates' own buildings, foreign buildings
  and buildings whose price is not gold alone are never covered.
- A cut is a country modifier on a price key, so every group has price keys of its own: one per gold price found in
  the group (``pp_cg_<group>_<n>_price``). The pass writes the key into each building's own mod block (the engine
  ignores an inject into a block the mod replaces); buildings the mod does not touch get a TRY_INJECT in one file.
- The payment runs on the game's construction hook (once per ordered level, before the engine takes the price). It
  rebuilds the full price in script, reads the cut in force from the building's price key and takes full x cut from
  the estate; what the purse cannot cover (it keeps ``reserve`` gold) the crown pays on top, so no gold is created.
  No schedule of its own and nothing set at game start (the shares ride the existing monthly refresh).
- A tool may also add a term to the group's ``ai_construct_weight`` (script value ``pp_cg_weight_<group>``, location
  scope), for cases where the cut alone does not move the builder; with ``payback`` on, a goods producer's term is
  ``pp_pb_<building>`` (payback_weight.py). This pass writes no weight: it hands the terms to construct_weight.py.
- A cancelled construction gives the estate nothing back (the crown gets the engine's refund of its own part).

Engine facts behind it: memory ``estate-copay-construction``; private ``construction_hook_1410.md``,
``price_cost_modifier_1410.md``, ``estate_gold_effects_1410.md``.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field, replace
from pathlib import Path

from prosper_or_perish_constructor.construct_weight import Ledger

from prosper_or_perish_constructor import construction_plan as cp
from prosper_or_perish_constructor.building_footprint import BUILDING_TYPES_RELATIVE, owner_blocks

CONFIG = Path("config/estate_copay.toml")
BUILDING_FILE = Path("in_game/common/building_types/zzz_pp_estate_copay.txt")
PRICE_FILE = Path("in_game/common/prices/pp_estate_copay_prices.txt")
VALUE_FILE = Path("in_game/common/script_values/pp_estate_copay.txt")
TRIGGER_FILE = Path("in_game/common/scripted_triggers/pp_estate_copay.txt")
EFFECT_FILE = Path("in_game/common/scripted_effects/pp_estate_copay.txt")
ON_ACTION_FILE = Path("in_game/common/on_action/pp_estate_copay.txt")
# hand-written: its two monthly country refreshes call REFRESH_EFFECT (tests/test_estate_copay.py checks it)
REFRESH_HOOK_FILE = Path("in_game/common/on_action/pp_stored_food.txt")
REFRESH_HOOKS = ("pp_stored_food_player_refresh", "pp_stored_food_country_refresh")
REFRESH_EFFECT = "pp_cp_refresh_shares"
SHARE_OFFSET = 100  # a variable at 0 reads as unset in this engine
AUTO_FILE = Path("in_game/common/auto_modifiers/pp_estate_copay.txt")
PRIVILEGE_FILE = Path("in_game/common/estate_privileges/zz_pp_estate_copay.txt")
LOC_FILE = Path("main_menu/localization/english/pp_estate_copay_l_english.yml")
OLD_FILES = (Path("main_menu/common/static_modifiers/pp_estate_copay.txt"),
             Path("in_game/common/societal_values/zz_pp_estate_copay.txt"))
SHOW_TYPES_FILE = Path("main_menu/common/modifier_type_definitions/pp_estate_copay_show.txt")
SHOW_ICONS_FILE = Path("main_menu/common/modifier_icons/pp_estate_copay_show.txt")
SHOW_FOLDERS = ("societal_values", "estate_privileges", "industry_types", "laws")
SHOW_INJECT_NAME = "zz_pp_estate_copay_show.txt"
GENERATED = (BUILDING_FILE, PRICE_FILE, VALUE_FILE, TRIGGER_FILE, EFFECT_FILE, ON_ACTION_FILE, AUTO_FILE,
             PRIVILEGE_FILE, LOC_FILE, SHOW_TYPES_FILE, SHOW_ICONS_FILE)

PRICES = Path("in_game/common/prices")
# pop types whose buildings a group may hold (the group names the estate that pays)
COVERED_POPS = ("clergy", "burghers", "nobles", "laborers", "peasants", "soldiers")
ESTATES = ("nobles", "clergy", "burghers", "peasants")
ESTATE_NAME = {"nobles": "Nobles", "clergy": "Clergy", "burghers": "Burghers", "peasants": "Peasants"}
ROMAN = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI")
HEADER = "# Generated by estate_copay.py (ppc build) from config/estate_copay.toml. Do not edit.\n"


@dataclass(frozen=True)
class Group:
    key: str
    name: str
    estate: str
    pops: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    goods: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    not_names: tuple[str, ...] = ()

    def matches(self, name: str, pop: str, category: str, good: str) -> bool:
        if name in self.not_names:
            return False
        if name in self.names:
            return True
        if not (self.pops or self.categories or self.goods):
            return False
        if self.pops and pop not in self.pops:
            return False
        if self.categories and category not in self.categories:
            return False
        if self.goods and good not in self.goods:
            return False
        return True


@dataclass(frozen=True)
class Tool:
    """One source of cuts and score terms: an automatic country modifier (``privilege`` False) or a new estate
    privilege that carries the lines itself (``privilege`` True)."""

    key: str
    name: str
    desc: str = ""
    trigger: str = ""  # country scope; empty = always
    societal: tuple[str, str] | None = None  # (societal value, side): scales 0..1 with how far the country stands there
    axis: str = ""  # tools on one axis never hold together (the two sides of a societal value)
    cuts: tuple[tuple[str, float], ...] = ()
    weights: tuple[tuple[str, float], ...] = ()
    privilege: bool = False
    estate: str = ""
    modifiers: tuple[tuple[str, str], ...] = ()
    potential: str = ""
    allow: str = ""
    payer: str = ""  # the estate that pays this tool's cuts; empty = each group's own estate

    @property
    def condition(self) -> str:
        if self.privilege:
            return f"has_estate_privilege = estate_privilege:{self.key}"
        if self.societal:
            value, side = self.societal
            # a value the country does not hold yet (later ages) reads as a large negative number. Cheapest first: the
            # held-value lookup before the value read, and it guards the read for the left side.
            return (f"has_societal_value = societal_value_type:{value} "
                    f"societal_value:{value} {'<' if side == 'left' else '>'} 0")
        return self.trigger

    @property
    def scale(self) -> str:
        return f"pp_cg_scale_{self.key}" if self.societal else ""


@dataclass(frozen=True)
class Config:
    reserve: float
    upgrade_term: float
    max_cut: float
    groups: tuple[Group, ...]
    tools: tuple[Tool, ...]
    no_weight: frozenset[str] = frozenset()
    payback: bool = False  # goods producers get the payback term (payback_weight.py) in place of the tools' weights
    payback_groups: frozenset[str] = frozenset()  # groups whose buildings get the term though they make no goods
    price_zero: float = 0.0
    price_full: float = 1.0
    satisfaction_zero: float = 0.30
    satisfaction_full: float = 0.45
    purse_full: float = 150.0
    purse_months: float = 12.0
    # building -> family with price keys of its own (improvement_price.py: a location's climate can raise their price)
    families: tuple[tuple[str, str], ...] = ()

    def estate_of(self, group: str) -> str:
        return next(g.estate for g in self.groups if g.key == group)

    def payers(self, tool: Tool) -> dict[str, list[tuple[str, float]]]:
        """estate -> the tool's cuts that estate pays."""
        found: dict[str, list[tuple[str, float]]] = {}
        for group, cut in tool.cuts:
            found.setdefault(tool.payer or self.estate_of(group), []).append((group, cut))
        return found

    def side_payers(self) -> dict[str, str]:
        """group -> the estate that pays part of its cut beside the group's own estate (one at most)."""
        found: dict[str, str] = {}
        for tool in self.tools:
            for group, _cut in tool.cuts:
                if tool.payer and tool.payer != self.estate_of(group):
                    if found.setdefault(group, tool.payer) != tool.payer:
                        raise ValueError(f"estate_copay: group {group} has two side payers")
        return found


@dataclass
class Result:
    covered: dict[str, list[str]] = field(default_factory=dict)
    keys: int = 0
    skipped: dict[str, str] = field(default_factory=dict)
    ungrouped: list[str] = field(default_factory=list)
    forbidden: int = 0
    files_changed: int = 0
    blocks_written: int = 0
    tools: int = 0
    # building -> (group, price key, gold of the key, main good): the producers whose weight ends in pp_pb_<building>
    payback: dict[str, tuple[str, str, float, str]] = field(default_factory=dict)
    local_keys: dict[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)  # Plan.local_keys


def load_config(repo: Path, project: Path) -> Config:
    from prosper_or_perish_constructor import improvement_price

    settings = tomllib.loads(project.read_text(encoding="utf-8")).get("estate_copay", {})
    data = tomllib.loads((repo / CONFIG).read_text(encoding="utf-8"))
    groups = []
    for key, raw in data.get("groups", {}).items():
        match = raw.get("match", {})
        groups.append(Group(key=key, name=raw["name"], estate=raw["estate"], pops=tuple(match.get("pops", ())),
                            categories=tuple(match.get("categories", ())), goods=tuple(match.get("goods", ())),
                            names=tuple(match.get("names", ())), not_names=tuple(match.get("not_names", ()))))
    known = {group.key for group in groups}
    tools = []
    for kind in ("tool", "privilege"):
        for raw in data.get(kind, []):
            cuts = tuple(sorted((str(k), float(v)) for k, v in raw.get("cuts", {}).items()))
            weights = tuple(sorted((str(k), float(v)) for k, v in raw.get("weights", {}).items()))
            unknown = [k for k, _v in cuts + weights if k not in known]
            if unknown:
                raise ValueError(f"estate_copay {kind} {raw['key']}: unknown group(s) {unknown}")
            societal = raw.get("societal")
            tools.append(Tool(key=raw["key"], name=raw["name"], desc=raw.get("desc", ""), trigger=raw.get("trigger", ""),
                              societal=(societal["value"], societal["side"]) if societal else None,
                              axis=raw.get("axis", societal["value"] if societal else ""), cuts=cuts, weights=weights,
                              privilege=kind == "privilege", estate=raw.get("estate", ""),
                              modifiers=tuple((str(k), str(v)) for k, v in raw.get("modifiers", {}).items()),
                              potential=raw.get("potential", ""), allow=raw.get("allow", ""),
                              payer=raw.get("payer", "")))
    max_cut = float(settings.get("max_cut", 0.6))
    cut_scale = float(data.get("settings", {}).get("cut_scale", 1.0))
    weight_per_cut = float(data.get("settings", {}).get("weight_per_cut", 0.0))
    weight_groups = set(data.get("settings", {}).get("weight_groups", ()))
    if weight_groups - known:
        raise ValueError(f"estate_copay settings: unknown weight_groups {sorted(weight_groups - known)}")
    scaled = []
    for tool in tools:
        cuts = tuple((group, round(cut * cut_scale, 3)) for group, cut in tool.cuts)
        weights = dict((group, round(cut * weight_per_cut, 3)) for group, cut in cuts
                       if weight_per_cut and (not weight_groups or group in weight_groups))
        weights.update(dict(tool.weights))
        scaled.append(replace(tool, cuts=cuts, weights=tuple(sorted(weights.items()))))
    tools = scaled
    for group in known:
        worst: dict[str, float] = {}
        for tool in tools:
            cut = dict(tool.cuts).get(group, 0.0)
            axis = tool.axis or tool.key
            worst[axis] = max(worst.get(axis, 0.0), cut)
        if sum(worst.values()) > max_cut + 1e-9:
            raise ValueError(f"estate_copay: cuts on group {group} can add up to {sum(worst.values()):.2f}, above max_cut {max_cut}")
    return Config(reserve=float(settings.get("reserve", 50.0)), upgrade_term=float(settings.get("upgrade_term", -0.4)),
                  max_cut=max_cut, groups=tuple(groups), tools=tuple(tools),
                  no_weight=frozenset(data.get("settings", {}).get("no_weight_buildings", ())),
                  payback=bool(data.get("settings", {}).get("payback", False)),
                  payback_groups=frozenset(data.get("settings", {}).get("payback_groups", ())),
                  price_zero=float(data.get("settings", {}).get("weight_price_zero", 0.0)),
                  price_full=float(data.get("settings", {}).get("weight_price_full", 1.0)),
                  satisfaction_zero=float(settings.get("satisfaction_zero", 0.30)),
                  satisfaction_full=float(settings.get("satisfaction_full", 0.45)),
                  purse_full=float(settings.get("purse_full", 150.0)),
                  purse_months=float(settings.get("purse_months", 12.0)),
                  families=tuple(sorted(improvement_price.load_config(project).family_of.items())))


def _num(value: float) -> str:
    return f"{value:.5f}".rstrip("0").rstrip(".")


def _baseline_keys(repo: Path, project: Path) -> dict[str, str]:
    """Building -> the price key the engine charges when the building names none (the age that unlocks it)."""
    from eu5gameparser.domain.availability import annotate_building_data_availability
    from eu5gameparser.domain.eu5 import load_eu5_data

    from prosper_or_perish_constructor.free_building_levels import resolve_parser_config

    config = resolve_parser_config(repo, project)
    data = load_eu5_data(profile=str(config.get("profile") or "constructor"),
                         load_order_path=repo / str(config.get("load_order") or "constructor.load_order.toml"))
    annotated = annotate_building_data_availability(data.building_data, data.advancements, include_specific_unlocks=True)
    return {row["name"]: row["effective_price"] for row in annotated.buildings.to_dicts() if row.get("effective_price")}


def _gold_only(price_keys: dict[str, str]) -> float | None:
    """The gold of a price that costs gold and nothing else, else None."""
    parts = {key: value for key, value in price_keys.items() if key not in ("min", "max")}
    if set(parts) != {"gold"}:
        return None
    try:
        return float(parts["gold"])
    except ValueError:
        return None


def _main_good(body: str) -> str:
    goods = re.findall(r"\bproduced\s*=\s*([A-Za-z0-9_]+)", body)
    if not goods:
        return ""
    counts: dict[str, int] = {}
    for good in goods:
        counts[good] = counts.get(good, 0) + 1
    return max(counts, key=lambda good: (counts[good], -goods.index(good)))


@dataclass
class Plan:
    assigned: dict[str, tuple[str, str]]  # building -> (group, price key)
    keys: dict[str, float]  # price key -> gold
    group_keys: dict[str, list[str]]  # group -> its price keys, rising gold
    skipped: dict[str, str]
    ungrouped: list[str]
    obsolete: dict[str, list[str]]
    open_to_estates: list[str]
    rows: list[dict]
    # price key -> (family, its buildings): the keys whose price the location changes too (improvement_price.py)
    local_keys: dict[str, tuple[str, tuple[str, ...]]] = field(default_factory=dict)


def plan(repo: Path, project: Path, mod_root: Path, vanilla_root: Path, config: Config) -> Plan:
    database = cp._database(mod_root, vanilla_root, cp.BUILDING_TYPES)
    prices = cp._database(mod_root, vanilla_root, PRICES)
    baseline = _baseline_keys(repo, project)
    skipped: dict[str, str] = {}
    ungrouped: list[str] = []
    members: dict[str, list[tuple[str, float]]] = {group.key: [] for group in config.groups}
    rows: list[dict] = []
    for name, (keys, body) in sorted(database.items()):
        pop = keys.get("pop_type", "")
        if "estate" in keys or keys.get("is_foreign") == "yes" or pop not in COVERED_POPS:
            continue
        key = keys.get("price") or baseline.get(name) or ""
        if not key or key not in prices:
            skipped[name] = "no price key"
            continue
        gold = _gold_only(prices[key][0])
        if gold is None:
            skipped[name] = "price is not gold alone"
            continue
        good = _main_good(body)
        category = keys.get("category", "").removesuffix("_category")
        group = next((g for g in config.groups if g.matches(name, pop, category, good)), None)
        rows.append({"building": name, "pop": pop, "category": category, "good": good, "gold": gold,
                     "group": group.key if group else ""})
        if group is None:
            ungrouped.append(name)
            continue
        members[group.key].append((name, gold))
    assigned: dict[str, tuple[str, str]] = {}
    all_keys: dict[str, float] = {}
    group_keys: dict[str, list[str]] = {}
    family_of = dict(config.families)
    local_keys: dict[str, tuple[str, tuple[str, ...]]] = {}
    for group in config.groups:
        # one key per gold price; a family with a price of its own in some places gets keys of its own
        kinds = sorted({(family_of.get(name, ""), gold) for name, gold in members[group.key]})
        key_of: dict[tuple[str, float], str] = {}
        for family in dict.fromkeys(family for family, _gold in kinds):
            stem = f"pp_cg_{group.key}_{family}" if family else f"pp_cg_{group.key}"
            for index, kind in enumerate(kind for kind in kinds if kind[0] == family):
                key_of[kind] = f"{stem}_{index + 1}_price"
        group_keys[group.key] = [key_of[kind] for kind in kinds]
        for kind in kinds:
            all_keys[key_of[kind]] = kind[1]
            if kind[0]:
                local_keys[key_of[kind]] = (kind[0], tuple(sorted(
                    name for name, gold in members[group.key] if (family_of.get(name, ""), gold) == kind)))
        for name, gold in members[group.key]:
            assigned[name] = (group.key, key_of[(family_of.get(name, ""), gold)])
    obsolete: dict[str, list[str]] = {}
    for name in assigned:
        found = re.findall(r"^\s*obsolete\s*=\s*([A-Za-z0-9_]+)", database[name][1], re.MULTILINE)
        found = [item for item in dict.fromkeys(found) if item in database]
        if found:
            obsolete[name] = found
    # Estates may again build what the mod leaves open to them (no production building: building_shutdown.py). The
    # engine does not call the construction hook for an estate's own order, so nothing is charged twice.
    open_to_estates: list[str] = []
    return Plan(assigned, all_keys, group_keys, skipped, ungrouped, obsolete, open_to_estates, rows, local_keys)


MARKER = "# estate_copay"
_ADDED_RE = re.compile(r"^[ \t]*(?:price|forbidden_for_estates)[ \t]*=[ \t]*\S+[ \t]*# estate_copay[ \t]*\n", re.MULTILINE)
_CHANGED_RE = re.compile(r"^(?P<head>[ \t]*(?:price|forbidden_for_estates)[ \t]*=[ \t]*)\S+[ \t]*# estate_copay was (?P<old>\S+)[ \t]*$",
                         re.MULTILINE)

def strip(text: str) -> str:
    """The building file without the lines of this pass (added lines removed, changed lines back to their value)."""
    text = _ADDED_RE.sub("", text)
    return _CHANGED_RE.sub(lambda m: m.group("head") + m.group("old"), text)


def _mod_building_files(mod_root: Path) -> list[Path]:
    return sorted(path for path in (mod_root / BUILDING_TYPES_RELATIVE).glob("*.txt") if path.name != BUILDING_FILE.name)


def _set_top_level(body: str, key: str, value: str) -> str:
    """``key = value`` at the top level of a block body: an existing line is changed (old value kept in the marker),
    else a line is added at the end."""
    depth = 0
    offset = 0
    for line in body.splitlines(keepends=True):
        code = line.split("#", 1)[0]
        if depth == 0:
            match = re.match(rf"^([ \t]*{key}[ \t]*=[ \t]*)(\S+)", code)
            if match:
                if match.group(2) == value:
                    return body
                new_line = f"{match.group(1)}{value} {MARKER} was {match.group(2)}\n"
                return body[:offset] + new_line + body[offset + len(line):]
        depth += code.count("{") - code.count("}")
        offset += len(line)
    head = body.rstrip(" \t")
    return head + ("" if head.endswith("\n") or not head else "\n") + f"\t{key} = {value} {MARKER}\n"


def own_price_keys(mod_root: Path) -> dict[str, str | None]:
    """building -> the price key its own mod block carries without this pass (None = none of its own, the age price).
    Only buildings whose price line this pass wrote."""
    found: dict[str, str | None] = {}
    for path in _mod_building_files(mod_root):
        name = ""
        depth = 0
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            code = line.split("#", 1)[0]
            if depth == 0:
                head = re.match(r"^(?:[A-Z_]+:)?([A-Za-z0-9_]+)[ \t]*=[ \t]*\{", code)
                if head:
                    name = head.group(1)
            elif depth == 1 and MARKER in line and re.match(r"^[ \t]*price[ \t]*=", code):
                changed = _CHANGED_RE.match(line)
                found[name] = changed.group("old") if changed else None
            depth += code.count("{") - code.count("}")
    return found


def strip_all(mod_root: Path) -> None:
    """Takes this pass's lines and price keys out of the build, so the passes before it see every building with its
    own price. Called first in finalize."""
    for relative in (BUILDING_FILE, PRICE_FILE):
        (mod_root / relative).unlink(missing_ok=True)
    for path in _mod_building_files(mod_root):
        text = path.read_text(encoding="utf-8-sig")
        clean = strip(text)
        if clean != text:
            path.write_text(clean, encoding="utf-8-sig", newline="\n")
    strip_show(mod_root)


def weight_value(group: str, good: str) -> str:
    """The script value a building of the group adds to its weight: priced by its main good where it has one."""
    return f"pp_cg_weight_{group}_at_{good}" if good else f"pp_cg_weight_{group}"


PAYBACK_PREFIX = "pp_pb_"
WEIGHT_SOURCE = "estate_copay"  # its name in construct_weight.SOURCES


def payback_buildings(found: Plan, config: Config) -> dict[str, tuple[str, str, float, str]]:
    """The goods producers of the groups, and every building of the groups in ``payback_groups``:
    building -> (group, price key, the key's gold, main good)."""
    if not config.payback:
        return {}
    goods = {row["building"]: row["good"] for row in found.rows}
    return {name: (group, key, found.keys[key], goods.get(name) or "")
            for name, (group, key) in sorted(found.assigned.items())
            if (goods.get(name) or group in config.payback_groups) and name not in config.no_weight}


def weight_terms(found: Plan, weighted: set[str], no_weight: frozenset[str] = frozenset(),
                 payback: dict | None = None) -> dict[str, str]:
    """building -> the term this pass adds to its ai_construct_weight (written by construct_weight.py)."""
    goods = {row["building"]: row["good"] for row in found.rows}
    terms: dict[str, str] = {}
    for name, (group, _key) in sorted(found.assigned.items()):
        if payback:
            if name in payback:
                terms[name] = f"{PAYBACK_PREFIX}{name}"
        elif group in weighted and name not in no_weight:
            terms[name] = weight_value(group, goods.get(name, ""))
    return terms


def building_lines(found: Plan) -> dict[str, list[tuple[str, str]]]:
    """building -> the top-level lines this pass sets in its block (its group's price key, estates closed)."""
    lines: dict[str, list[tuple[str, str]]] = {}
    for name in sorted(set(found.assigned) | set(found.open_to_estates)):
        wanted = []
        if name in found.assigned:
            wanted.append(("price", found.assigned[name][1]))
        if name in found.open_to_estates:
            wanted.append(("forbidden_for_estates", "yes"))
        if wanted:
            lines[name] = wanted
    return lines


def write_buildings(mod_root: Path, vanilla_root: Path, lines: dict[str, list[tuple[str, str]]]) -> tuple[str, int]:
    """Writes the lines into the buildings' own mod blocks; returns the TRY_INJECT file for the rest and the number of
    mod blocks written."""
    owners = owner_blocks(mod_root, vanilla_root)
    edits: dict[Path, list] = {}
    rest = [HEADER, "# Buildings the mod does not touch: estates build none of them; a grouped building carries its group's\n"
            "# price key. The mod's own buildings carry these lines in their blocks.\n"]
    for name, wanted in lines.items():
        block = owners.get(name)
        if block is None or block.path.name == BUILDING_FILE.name:
            rest.append(f"TRY_INJECT:{name} = {{ {' '.join(f'{k} = {v}' for k, v in wanted)} }}\n")
        else:
            edits.setdefault(block.path, []).append((block, wanted))
    written = 0
    for path, items in edits.items():
        text = path.read_text(encoding="utf-8-sig")
        for block, wanted in sorted(items, key=lambda item: -item[0].open):
            body = text[block.open + 1: block.close]
            for key, value in wanted:
                body = _set_top_level(body, key, value)
            text = text[: block.open + 1] + body + text[block.close:]
            written += 1
        path.write_text(text, encoding="utf-8-sig", newline="\n")
    return "".join(rest), written


def render_prices(found: Plan) -> str:
    lines = [HEADER, "# One price key per group and gold price: a cut on it touches that group's buildings only.\n"]
    for key, gold in sorted(found.keys.items()):
        lines.append(f"{key} = {{ gold = {_num(gold)} }}\n")
    return "".join(lines)


def _key_trigger(key: str) -> str:
    return f"pp_cg_on_{key.removesuffix('_price')}"


def _local_price(found: Plan) -> str:
    """The location's part of the price (improvement_price.py), for the buildings whose keys have one."""
    from prosper_or_perish_constructor import improvement_price

    return "".join(f"\tif = {{\n\t\tlimit = {{ {_key_trigger(key)} = yes }}\n\t\tlocation ?= {{\n"
                   f"\t\t\tmultiply = {improvement_price.value_name(key)}\n\t\t}}\n\t}}\n" for key in sorted(found.local_keys))


def render_values(found: Plan, config: Config) -> str:
    out = [HEADER, f"""
pp_cp_reserve = {{ value = {_num(config.reserve)} }}

# Building scope: the full gold price of the level being ordered, as the engine works it out before any price cut.
# scope:pp_cplan_btype and pp_cplan_btype_data's values are set by the caller (location scope values).
pp_cp_full_price = {{
	value = scope:pp_cplan_btype.building_base_cost_in_gold
	multiply = {{
		value = building_level
		add = building_levels_under_construction
		multiply = scope:pp_cplan_ipl
		add = 1
		if = {{
			limit = {{ pp_cp_is_upgrade_here = yes }}
			add = {_num(config.upgrade_term)}
		}}
		min = 0
	}}
	owner ?= {{
		multiply = {{
			value = inflation
			add = 1
		}}
	}}
	multiply = scope:pp_cplan_pf
	divide = scope:pp_cplan_ef
{_local_price(found)}}}
"""]
    sat_slope = 1.0 / (config.satisfaction_full - config.satisfaction_zero)
    purse_span = config.purse_full - config.reserve
    if purse_span <= 0:
        raise ValueError("estate_copay: purse_full must lie above reserve")
    for estate in ESTATES:
        out.append(f"""
# Country scope: what the {estate} can give right now (their purse above the reserve).
pp_cp_{estate}_gold = {{
	value = 0
	if = {{
		limit = {{ country_has_estate = estate_type:{estate}_estate }}
		value = "estate(estate_type:{estate}_estate).estate_gold"
		subtract = pp_cp_reserve
		min = 0
	}}
}}

# Country scope, 0..1: how much of their cuts the {estate} stand behind. Nothing while they are discontent
# (satisfaction_zero) or their purse is at the reserve, everything from satisfaction_full and a purse of purse_months
# of their taxable income (where the engine lets an estate start buildings of its own; purse_full gold at least). It
# scales the price cut itself, so the builder never sees a cut nobody will pay.
pp_cp_{estate}_factor = {{
	value = 0
	if = {{
		limit = {{ country_has_estate = estate_type:{estate}_estate }}
		value = "estate_satisfaction:{estate}_estate"
		subtract = {_num(config.satisfaction_zero)}
		multiply = {_num(sat_slope)}
		min = 0
		max = 1
		multiply = {{
			value = pp_cp_{estate}_gold
			divide = {{
				value = "estate(estate_type:{estate}_estate).estate_taxable_income"
				multiply = {_num(config.purse_months)}
				min = {_num(purse_span)}
			}}
			min = 0
			max = 1
		}}
	}}
}}

# Country scope, 0..1: the {estate}' factor as the last monthly refresh found it ({share_var(estate)} =
# factor + {SHARE_OFFSET}, set by {REFRESH_EFFECT}); the live factor before the first refresh. The price cuts read this.
{share_value(estate)} = {{
	if = {{
		limit = {{ has_variable = {share_var(estate)} }}
		value = var:{share_var(estate)}
		subtract = {SHARE_OFFSET}
	}}
	else = {{
		value = pp_cp_{estate}_factor
	}}
}}
""")
    out.append("\n# Country scope, one per price key: the cut in force on it (what the engine applies to today's orders).\n")
    for key in sorted(found.keys):
        out.append(f"pp_cg_cut_{key.removesuffix('_price')} = {{ value = 0 subtract = modifier:{key}_cost_modifier min = 0 max = {_num(config.max_cut)} }}\n")
    out.append("\n# Building scope: the cut in force for this building.\npp_cp_cut = {\n\tvalue = 0\n")
    for index, key in enumerate(sorted(found.keys)):
        stem = key.removesuffix("_price")
        out.append(f"\t{'if' if index == 0 else 'else_if'} = {{ limit = {{ {_key_trigger(key)} = yes }} owner ?= {{ add = pp_cg_cut_{stem} }} }}\n")
    out.append("}\n")
    scaled = [tool for tool in config.tools if tool.societal]
    if scaled:
        out.append("\n# Country scope, one per societal value side: 0..1, how far the country stands on that side.\n")
    for tool in scaled:
        value, side = tool.societal
        out.append(f"{tool.scale} = {{ value = societal_value:{value} multiply = {'-0.01' if side == 'left' else '0.01'} min = 0 max = 1 }}\n")
    out.append("\n# Country scope, one per tool and paying estate: the size of the tool's cuts (the tool's own scale x the estate's\n"
               "# share from the monthly refresh).\n")
    for tool in config.tools:
        for estate in config.payers(tool):
            own = f"value = {tool.scale} multiply" if tool.scale else "value"
            out.append(f"{cut_scale(tool, estate)} = {{ {own} = {share_value(estate)} }}\n")
    sides = config.side_payers()
    if sides:
        out.append("\n# Country scope, one per group with a second payer: the part of the group's cut that estate stands behind.\n")
    for group, estate in sorted(sides.items()):
        out.append(f"pp_cg_part_{group}_{estate} = {{\n\tvalue = 0\n")
        for tool in config.tools:
            cut = dict(tool.cuts).get(group)
            if cut is None or tool.payer != estate:
                continue
            out.append(f"\tif = {{ limit = {{ {tool.condition or 'always = yes'} }} add = {{ value = {_num(cut)} multiply = {cut_scale(tool, estate)} }} }}\n")
        out.append("}\n")
    for estate in sorted(set(sides.values())):
        out.append(f"\n# Building scope: the part of this building's cut the {estate} pay beside the group's own estate.\n"
                   f"pp_cp_side_cut_{estate} = {{\n\tvalue = 0\n")
        for index, group in enumerate(sorted(g for g, e in sides.items() if e == estate)):
            out.append(f"\t{'if' if index == 0 else 'else_if'} = {{ limit = {{ pp_cg_in_{group} = yes }} owner ?= {{ add = pp_cg_part_{group}_{estate} }} }}\n")
        out.append("\tmax = scope:pp_cp_cut_now\n\tmin = 0\n}\n")
    weighted = [] if config.payback else sorted({group for tool in config.tools for group, _v in tool.weights})
    if weighted:
        out.append("\n# Location scope, one per group: what the owner's choices add to the builder's score for the group's buildings.\n")
    for group in weighted:
        out.append(f"pp_cg_weight_{group} = {{\n\tvalue = 0\n\tif = {{\n\t\tlimit = {{ exists = owner }}\n\t\towner = {{\n")
        for tool in config.tools:
            amount = dict(tool.weights).get(group)
            if amount is None:
                continue
            add = f"add = {{ value = {_num(amount)} multiply = {tool.scale} }}" if tool.scale else f"add = {_num(amount)}"
            out.append(f"\t\t\tif = {{ limit = {{ {tool.condition or 'always = yes'} }} {add} }}\n")
        out.append("\t\t}\n\t}\n}\n")
    priced = sorted({(group, row["good"]) for row in found.rows for group in [row["group"]]
                     if group in weighted and row["good"] and row["building"] not in config.no_weight})
    if priced:
        out.append("\n# Location scope, one per group and main good: the group's term x a price factor. The factor is 0 while the\n"
                   "# good sells at or below weight_price_zero x its default price in the location's market, 1 at\n"
                   "# weight_price_full, 2 at most. A good that sells dear pulls the builder, a glutted one gets no term.\n")
    for group, good in priced:
        out.append(f"pp_cg_weight_{group}_at_{good} = {{\n\tvalue = 0\n\tif = {{\n\t\tlimit = {{ exists = market }}\n"
                   f"\t\tadd = pp_cg_weight_{group}\n"
                   f"\t\tmultiply = {{ {price_factor(good, config)} }}\n"
                   "\t}\n}\n")
    return "".join(out)


def cut_scale(tool: Tool, estate: str) -> str:
    return f"pp_cg_scale_{tool.key}_{estate}"


def share_var(estate: str) -> str:
    """The country variable that keeps the estate's factor between two monthly refreshes (+SHARE_OFFSET)."""
    return f"pp_cp_f_{estate}"


def share_value(estate: str) -> str:
    """The script value the price cuts read: the estate's factor as of the last monthly refresh."""
    return f"pp_cp_{estate}_share"


def render_refresh() -> str:
    """Country scope, called by the monthly stored-food refresh (REFRESH_HOOK_FILE): keeps each estate's factor."""
    lines = "".join(f"\tset_variable = {{ name = {share_var(estate)} value = {{ value = pp_cp_{estate}_factor add = {SHARE_OFFSET} }} }}\n"
                    for estate in ESTATES)
    return (f"\n# Country scope, once a month from the country's stored-food refresh (on_action/pp_stored_food.txt): each estate's\n"
            f"# factor (satisfaction x purse), kept until the next refresh. Every auto modifier of the co-payment reads it at\n"
            f"# every country modifier rebuild; worked out live it cost 2.3 s a game year (profile 1367).\n"
            f"{REFRESH_EFFECT} = {{\n{lines}}}\n")


def auto_key(tool: Tool, estate: str, config: Config) -> str:
    """The auto modifier that carries the tool's cuts paid by that estate (one per paying estate)."""
    return f"pp_cg_{tool.key}" if len(config.payers(tool)) == 1 else f"pp_cg_{tool.key}_{estate}"


def price_factor(good: str, config: Config) -> str:
    """The body of the price factor: 0 at ``price_zero`` x default price, 1 at ``price_full``, clamped to 0..2."""
    if config.price_full <= config.price_zero:
        raise ValueError("estate_copay settings: weight_price_full must lie above weight_price_zero")
    text = f'value = "market.market_price(goods:{good})" divide = "default_price(goods:{good})"'
    if config.price_zero:
        text += f" subtract = {_num(config.price_zero)}"
    slope = 1.0 / (config.price_full - config.price_zero)
    if abs(slope - 1.0) > 1e-9:
        text += f" multiply = {_num(slope)}"
    return text + " min = 0 max = 2"


def render_triggers(found: Plan, config: Config) -> str:
    out = [HEADER]
    by_key: dict[str, list[str]] = {}
    for name, (_group, key) in found.assigned.items():
        by_key.setdefault(key, []).append(name)
    out.append("\n# Building scope, one per price key: the building is charged on that key.\n")
    for key in sorted(by_key):
        tests = " ".join(f"building_type = building_type:{name}" for name in sorted(by_key[key]))
        out.append(f"{_key_trigger(key)} = {{ OR = {{ {tests} }} }}\n")
    estate_of = {group.key: group.estate for group in config.groups}
    for estate in ESTATES:
        keys = sorted(key for key in by_key if estate_of[next(g for n, (g, k) in found.assigned.items() if k == key)] == estate)
        tests = "\n".join(f"\t\t{_key_trigger(key)} = yes" for key in keys) or "\t\talways = no"
        out.append(f"\n# Building scope: a building the {estate} help pay for.\npp_cp_is_{estate}_building = {{\n\tOR = {{\n{tests}\n\t}}\n}}\n")
    for group in sorted(config.side_payers()):
        keys = sorted({key for _n, (g, key) in found.assigned.items() if g == group})
        tests = " ".join(f"{_key_trigger(key)} = yes" for key in keys) or "always = no"
        out.append(f"\n# Building scope: a building of the group {group}.\npp_cg_in_{group} = {{ OR = {{ {tests} }} }}\n")
    out.append("\n# Building scope: the building replaces an older one that stands here (the engine's upgrade price term).\n"
               "pp_cp_is_upgrade_here = {\n\tOR = {\n\t\talways = no\n")
    for name in sorted(found.obsolete):
        olds = " ".join(f"building_type = building_type:{old}" for old in found.obsolete[name])
        out.append(f"\t\tAND = {{ building_type = building_type:{name} location = {{ any_buildings_in_location = {{ "
                   f"OR = {{ {olds} }} building_level >= 1 }} }} }}\n")
    out.append("\t}\n}\n")
    return "".join(out)


def _take(estate: str) -> str:
    return f"""
# Country scope: the {estate} pay AMOUNT of an order; the owner pays what their purse cannot cover (the
# price cut ran ahead of the purse), which pp_cp_topup_{estate} counts.
pp_cp_take_{estate} = {{
	save_temporary_scope_value_as = {{
		name = pp_cp_from_estate
		value = {{
			value = pp_cp_{estate}_gold
			max = $AMOUNT$
			min = 0
		}}
	}}
	if = {{
		limit = {{ scope:pp_cp_from_estate > 0.001 }}
		add_gold_to_estate = {{
			estate_type = estate_type:{estate}_estate
			value = {{
				value = scope:pp_cp_from_estate
				multiply = -1
			}}
		}}
	}}
	if = {{
		limit = {{ NOT = {{ has_variable = pp_cp_paid_{estate} }} }}
		set_variable = {{ name = pp_cp_paid_{estate} value = 0 }}
		set_variable = {{ name = pp_cp_orders_{estate} value = 0 }}
	}}
	if = {{
		limit = {{ NOT = {{ has_variable = pp_cp_topup_{estate} }} }}
		set_variable = {{ name = pp_cp_topup_{estate} value = 0 }}
	}}
	if = {{
		limit = {{ scope:pp_cp_from_estate < $AMOUNT$ }}
		add_gold = {{
			value = scope:pp_cp_from_estate
			subtract = $AMOUNT$
		}}
		change_variable = {{
			name = pp_cp_topup_{estate}
			add = {{
				value = $AMOUNT$
				subtract = scope:pp_cp_from_estate
			}}
		}}
	}}
	change_variable = {{ name = pp_cp_paid_{estate} add = scope:pp_cp_from_estate }}
	change_variable = {{ name = pp_cp_orders_{estate} add = 1 }}
}}
"""


def _pay(estate: str, sides: tuple[str, ...]) -> str:
    """``sides`` = the estates that pay part of the cut on some group of this estate."""
    side_steps = "".join(f"""
		save_temporary_scope_value_as = {{
			name = pp_cp_side_{side}
			value = {{
				value = pp_cp_side_cut_{side}
				multiply = scope:pp_cp_full
			}}
		}}
		if = {{
			limit = {{ scope:pp_cp_side_{side} > 0.001 }}
			owner = {{ pp_cp_take_{side} = {{ AMOUNT = scope:pp_cp_side_{side} }} }}
		}}""" for side in sides)
    minus = "".join(f"\n\t\t\t\tsubtract = scope:pp_cp_side_{side}" for side in sides)
    return f"""
# Building scope, once per ordered level: the {estate} pay the cut the owner is about to get{' (another estate its part first)' if sides else ''}.
pp_cp_pay_{estate} = {{
	save_temporary_scope_value_as = {{ name = pp_cp_cut_now value = pp_cp_cut }}
	if = {{
		limit = {{ scope:pp_cp_cut_now > 0.001 }}
		building_type = {{ save_temporary_scope_as = pp_cplan_btype }}
		location = {{ pp_cplan_btype_data = yes }}
		save_temporary_scope_value_as = {{ name = pp_cp_full value = pp_cp_full_price }}{side_steps}
		save_temporary_scope_value_as = {{
			name = pp_cp_main
			value = {{
				value = scope:pp_cp_full
				multiply = scope:pp_cp_cut_now{minus}
				min = 0
			}}
		}}
		if = {{
			limit = {{ scope:pp_cp_main > 0.001 }}
			owner = {{ pp_cp_take_{estate} = {{ AMOUNT = scope:pp_cp_main }} }}
		}}
	}}
}}
"""


def render_effects(config: Config) -> str:
    sides = config.side_payers()
    out = [HEADER] + [_take(estate) for estate in ESTATES]
    for estate in ESTATES:
        mine = tuple(sorted({side for group, side in sides.items() if config.estate_of(group) == estate}))
        out.append(_pay(estate, mine))
    out.append(render_refresh())
    return "".join(out)


def render_on_actions() -> str:
    pays = "".join(
        f"\t\t\t{'if' if index == 0 else 'else_if'} = {{ limit = {{ pp_cp_is_{estate}_building = yes }} pp_cp_pay_{estate} = yes }}\n"
        for index, estate in enumerate(ESTATES))
    return HEADER + f"""
# The game calls this for every construction a country orders, once per level (root = the building), before it takes
# the price.
on_building_construction_started = {{
	on_actions = {{
		pp_cp_on_construction_started
	}}
}}

pp_cp_on_construction_started = {{
	effect = {{
		if = {{
			limit = {{ exists = owner }}
{pays}		}}
	}}
}}
"""


def _cut_lines(tool: Tool, found: Plan, indent: str, cuts: list[tuple[str, float]] | None = None,
               modifiers: bool = True) -> str:
    lines = []
    for group, cut in tool.cuts if cuts is None else cuts:
        for key in found.group_keys.get(group, []):
            lines.append(f"{indent}{key}_cost_modifier = {_num(-cut)}\n")
    for key, value in tool.modifiers if modifiers else ():
        lines.append(f"{indent}{key} = {value}\n")
    return "".join(lines)


def render_auto(found: Plan, config: Config) -> str:
    out = [HEADER, "# Price cuts a country's choices give; the estate behind each cut pays it, so every cut is scaled by how far\n"
           "# that estate stands behind it (its satisfaction and purse; estate_copay.py).\n"]
    for tool in config.tools:
        if tool.privilege:
            continue
        for index, (estate, cuts) in enumerate(config.payers(tool).items()):
            lines = _cut_lines(tool, found, "\t", cuts, modifiers=index == 0)
            if not lines:
                continue
            out.append(f"\n{auto_key(tool, estate, config)} = {{\n")
            if tool.condition:
                out.append(f"\tpotential_trigger = {{ {tool.condition} }}\n")
            out.append(f"\tscales_with = {cut_scale(tool, estate)}\n")
            out.append(lines + "}\n")
    return "".join(out)


def render_privileges(found: Plan, config: Config) -> str:
    out = [HEADER, "# Privileges under which an estate pays part of the price of a group of buildings (estate_copay.py).\n"]
    for tool in config.tools:
        if not tool.privilege:
            continue
        out.append(f"\n{tool.key} = {{\n\testate = {tool.estate}_estate\n")
        if tool.potential:
            out.append(f"\tpotential = {{ {tool.potential} }}\n")
        if tool.allow:
            out.append(f"\tallow = {{ {tool.allow} }}\n")
        out.append(f"\tcountry_modifier = {{\n{_cut_lines(tool, found, chr(9) * 2)}\t}}\n}}\n")
    return "".join(out)


def render_loc(found: Plan, config: Config) -> str:
    lines = ["l_english:\n"]
    members: dict[str, list[str]] = {}
    for name, (_group, key) in found.assigned.items():
        members.setdefault(key, []).append(name)
    for group in config.groups:
        keys = found.group_keys.get(group.key, [])
        shared = [key for key in keys if key not in found.local_keys]
        for key in keys:
            index = shared.index(key) if key in shared else len(ROMAN)
            step = f" {ROMAN[index]}" if len(shared) > 1 and index < len(ROMAN) else ""
            names = ", ".join(f"[ShowBuildingTypeName('{name}')|e]" for name in sorted(members.get(key, []))[:12])
            more = " and others" if len(members.get(key, [])) > 12 else ""
            title = names if key in found.local_keys else group.name  # a family's key is named after its buildings
            lines.append(f' {key}: "{title}{step}"\n')
            lines.append(f' MODIFIER_TYPE_NAME_{key}_cost_modifier: "{title} Cost{step}"\n')
            lines.append(f' MODIFIER_TYPE_DESC_{key}_cost_modifier: "Changes the price of {names}{more}. An '
                         f'estate pays what the crown saves, as long as it is content and has the gold."\n')
    for tool in config.tools:
        if tool.privilege:
            lines.append(f' {tool.key}: "{tool.name}"\n')
            lines.append(f' {tool.key}_desc: "{tool.desc}"\n')
        else:
            for estate in config.payers(tool):
                lines.append(f' AUTO_MODIFIER_NAME_{auto_key(tool, estate, config)}: "{tool.name}"\n')
                lines.append(f' AUTO_MODIFIER_DESC_{auto_key(tool, estate, config)}: "{tool.desc}"\n')
    return "".join(lines)


def apply(repo: Path, project: Path, mod_root: Path, vanilla_root: Path, weights: Ledger) -> Result:
    """Writes the price keys and the rest of the co-payment; the weight terms go to ``weights`` (construct_weight.py).
    ``Result.payback`` lists every building that was handed a payback term; the writer may skip one without a mod block."""
    config = load_config(repo, project)
    kept = {relative: (mod_root / relative).read_text(encoding="utf-8-sig") for relative in GENERATED
            if (mod_root / relative).is_file()}
    for relative in OLD_FILES:
        (mod_root / relative).unlink(missing_ok=True)
    # the plan reads the build as it is without this pass (else the group keys would look like the buildings' own)
    strip_all(mod_root)
    found = plan(repo, project, mod_root, vanilla_root, config)
    weighted = {group for tool in config.tools for group, _v in tool.weights}
    payback = payback_buildings(found, config)
    rest, written = write_buildings(mod_root, vanilla_root, building_lines(found))
    for name, value in weight_terms(found, weighted, config.no_weight, payback).items():
        weights.add(name, WEIGHT_SOURCE, value)
    texts = {
        BUILDING_FILE: rest,
        PRICE_FILE: render_prices(found),
        VALUE_FILE: render_values(found, config) + render_show_values(),
        TRIGGER_FILE: render_triggers(found, config),
        EFFECT_FILE: render_effects(config),
        ON_ACTION_FILE: render_on_actions(),
        AUTO_FILE: render_auto(found, config),
        PRIVILEGE_FILE: render_privileges(found, config),
        LOC_FILE: render_loc(found, config) + render_show_loc(found, config),
        SHOW_TYPES_FILE: render_show_types(config),
        SHOW_ICONS_FILE: render_show_icons(config, repo),
    }
    result = Result(keys=len(found.keys), skipped=found.skipped, ungrouped=found.ungrouped,
                    forbidden=len(found.open_to_estates), blocks_written=written, tools=len(config.tools),
                    payback=payback, local_keys=found.local_keys)
    for group in config.groups:
        result.covered[group.key] = sorted(name for name, (owner, _k) in found.assigned.items() if owner == group.key)
    for relative, text in texts.items():
        path = mod_root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8-sig", newline="\n")
        if kept.get(relative) != text:
            result.files_changed += 1
    table = repo / "artifacts" / "data" / "estate_copay" / "groups.csv"
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_text("building,pop,category,good,gold,group\n" + "".join(
        f"{row['building']},{row['pop']},{row['category']},{row['good']},{_num(row['gold'])},{row['group']}\n"
        for row in found.rows), encoding="utf-8")
    return result


def summary(result: Result) -> str:
    covered = ", ".join(f"{group} {len(names)}" for group, names in result.covered.items())
    return (f"Estate co-payment: {sum(len(n) for n in result.covered.values())} buildings in {len(result.covered)} groups "
            f"({covered}); {result.keys} price keys; {result.tools} tools; {len(result.ungrouped)} in no group; "
            f"{result.forbidden} more buildings closed to estates; {result.blocks_written} mod blocks written; "
            f"{len(result.skipped)} skipped ({result.files_changed} files changed).")


# ---------------------------------------------------------------- display lines on the sources (2026-12-17, Jan)
# The cuts live in auto modifiers, so a privilege, societal value, industry or law showed nothing of them in its own
# tooltip. Each source now carries display-only lines `pp_cg_show_<group>_<estate>` (modifier types no game rule
# reads) at the tool's full cut, in the block the game shows for it. The real cut stays in the auto modifier and is
# scaled by the paying estate's satisfaction and purse; the lines' description says so.
SHOW_MARK = "# estate_copay show"
_SHOW_LINE_RE = re.compile(r"^[^\n]*# estate_copay show[ \t]*\n", re.MULTILINE)
_HEAD_RE = re.compile(r"^(?:(?P<op>[A-Z_]+):)?(?P<name>[A-Za-z0-9_.]+)[ \t]*=[ \t]*\{")
_OWN_OPS = ("", "REPLACE", "TRY_REPLACE", "REPLACE_OR_CREATE")


def without_show(text: str) -> str:
    """A source file's text without the display lines this pass put into it."""
    return _SHOW_LINE_RE.sub("", text)


def show_value(estate: str, what: str) -> str:
    """The display script value a line's hover reads (country scope): ``purse`` or ``satisfaction``."""
    return f"pp_cp_{estate}_{what}"


def render_show_values() -> str:
    """Display script values for the hover of the sources' lines: the paying estate's purse and satisfaction now
    (read only by text; the payment itself reads pp_cp_<estate>_gold, the cuts pp_cp_<estate>_share)."""
    out = ["\n# Display only (text of the sources' co-payment lines): the estate's purse and satisfaction now.\n"]
    for estate in ESTATES:
        has = f"country_has_estate = estate_type:{estate}_estate"
        out.append(f"{show_value(estate, 'purse')} = {{\n\tvalue = 0\n\tif = {{\n\t\tlimit = {{ {has} }}\n"
                   f"\t\tvalue = \"estate(estate_type:{estate}_estate).estate_gold\"\n\t}}\n}}\n")
        out.append(f"{show_value(estate, 'satisfaction')} = {{\n\tvalue = 0\n\tif = {{\n\t\tlimit = {{ {has} }}\n"
                   f"\t\tvalue = \"estate_satisfaction:{estate}_estate\"\n\t}}\n}}\n")
    return "".join(out)


def show_key(group: str, estate: str) -> str:
    return f"pp_cg_show_{group}_{estate}"


def show_target(tool: Tool) -> tuple[str, str, str] | None:
    """(folder under in_game/common, object, modifier block) the game shows for the tool's source."""
    if tool.privilege:
        return None  # the mod's own privileges carry the price lines themselves
    if tool.societal:
        value, side = tool.societal
        return "societal_values", value, f"{side}_modifier"
    trigger = tool.trigger.strip()
    for folder, pattern in (("estate_privileges", r"has_estate_privilege = estate_privilege:(\w+)"),
                            ("industry_types", r"has_industry_promotion = industry_type:(\w+)"),
                            ("laws", r"has_policy = (\w+)")):
        match = re.fullmatch(pattern, trigger)
        if match:
            return folder, match.group(1), "country_modifier"
    return None


def show_lines(tool: Tool, config: Config) -> list[str]:
    return [f"{show_key(group, estate)} = {_num(-cut)}"
            for estate, cuts in config.payers(tool).items() for group, cut in cuts]


def show_types(config: Config) -> list[tuple[str, str]]:
    """(group, estate) of every display line a source carries."""
    return sorted({(group, estate) for tool in config.tools if show_target(tool)
                   for estate, cuts in config.payers(tool).items() for group, _cut in cuts})


def strip_show(mod_root: Path) -> None:
    for folder in SHOW_FOLDERS:
        root = mod_root / "in_game" / "common" / folder
        (root / SHOW_INJECT_NAME).unlink(missing_ok=True)
        for path in sorted(root.glob("*.txt")) if root.is_dir() else ():
            text = path.read_text(encoding="utf-8-sig")
            clean = _SHOW_LINE_RE.sub("", text)
            if clean != text:
                path.write_text(clean, encoding="utf-8-sig", newline="\n")


def _blocks(lines: list[str], start: int, end: int, depth0: int) -> list[tuple[str, str, int, int]]:
    """(op, name, open line, close line) of the blocks that open at depth ``depth0`` between ``start`` and ``end``."""
    found = []
    depth = depth0
    current = None
    for index in range(start, end):
        code = lines[index].split("#", 1)[0]
        if depth == depth0 and current is None:
            head = _HEAD_RE.match(code.strip().lstrip("﻿"))
            if head:
                current = (head.group("op") or "", head.group("name"), index)
        depth += code.count("{") - code.count("}")
        if current is not None and depth == depth0:
            found.append((current[0], current[1], current[2], index))
            current = None
    return found


def _own_block(mod_root: Path, folder: str, name: str) -> tuple[Path, int, int] | None:
    """The mod's last own definition of ``name`` (plain or REPLACE; the engine ignores an inject into a replaced
    block) as (file, open line, close line); a policy is found inside its law. The passes that own those files
    read them without these lines (``without_show``)."""
    root = mod_root / "in_game" / "common" / folder
    best = None
    for path in sorted(root.glob("*.txt")) if root.is_dir() else ():
        if path.name == SHOW_INJECT_NAME:
            continue
        lines = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
        for op, top, first, last in _blocks(lines, 0, len(lines), 0):
            if op not in _OWN_OPS:
                continue
            if top == name:
                best = (path, first, last)
            elif folder == "laws":
                for _op, child, c_first, c_last in _blocks(lines, first + 1, last, 1):
                    if child == name:
                        best = (path, c_first, c_last)
    return best


def _vanilla_law(vanilla_root: Path, policy: str) -> str:
    """The vanilla law a policy stands in."""
    root = vanilla_root / "in_game" / "common" / "laws"
    for path in sorted(root.glob("*.txt")) if root.is_dir() else ():
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines(keepends=True)
        for _op, top, first, last in _blocks(lines, 0, len(lines), 0):
            if any(child == policy for _o, child, _f, _l in _blocks(lines, first + 1, last, 1)):
                return top
    return ""


def write_show(mod_root: Path, vanilla_root: Path, config: Config) -> dict[Path, str]:
    """Puts each source's display lines into the mod's own block of it (the engine ignores an inject into a block the
    mod replaces), else into one TRY_INJECT file per folder. Returns the inject files to write."""
    injects: dict[str, list[str]] = {}
    for tool in config.tools:
        target = show_target(tool)
        lines = show_lines(tool, config)
        if not target or not lines:
            continue
        folder, name, sub = target
        own = _own_block(mod_root, folder, name)  # found again for every tool: two tools may share one block
        if own:
            path, first, last = own
            text = path.read_text(encoding="utf-8-sig").splitlines(keepends=True)
            indent = re.match(r"[ \t]*", text[first].lstrip("﻿")).group(0) + "\t"
            inner = [block for block in _blocks(text, first + 1, last, 1) if block[1] == sub]
            if inner and inner[-1][2] != inner[-1][3]:
                close = inner[-1][3]
                text[close:close] = [f"{indent}\t{line} {SHOW_MARK}\n" for line in lines]
            else:  # no such block, or a one-line one: a block of its own (copies of a block add up)
                text[last:last] = [f"{indent}{sub} = {{ {' '.join(lines)} }} {SHOW_MARK}\n"]
            path.write_text("".join(text), encoding="utf-8-sig", newline="\n")
            continue
        body = " ".join(lines)
        if folder == "laws":
            law = _vanilla_law(vanilla_root, name)
            if not law:
                raise ValueError(f"estate_copay: no law holds the policy {name}")
            injects.setdefault(folder, []).append(f"TRY_INJECT:{law} = {{ {name} = {{ {sub} = {{ {body} }} }} }}\n")
        else:
            injects.setdefault(folder, []).append(f"TRY_INJECT:{name} = {{ {sub} = {{ {body} }} }}\n")
    note = ("# Display-only lines: what an estate pays of which buildings' price while this holds (the real cut is an\n"
            "# auto modifier, scaled by the paying estate's satisfaction and purse).\n")
    return {Path("in_game/common") / folder / SHOW_INJECT_NAME: HEADER + note + "".join(rows)
            for folder, rows in injects.items()}


def render_show_types(config: Config) -> str:
    out = [HEADER, "# Display-only modifier types (no game rule reads them): the estate co-payment a source gives, shown in\n"
           "# the source's own tooltip.\n"]
    for group, estate in show_types(config):
        out.append(f"\n{show_key(group, estate)} = {{\n\tcolor = bad\n\tpercent = yes\n\tdecimals = 1\n"
                   f"\tgame_data = {{\n\t\tcategory = country\n\t}}\n}}\n")
    return "".join(out)


# One icon per group, drawn in code (assets/icons/estate_copay/drawings/<group>/draw.py, the subject; drawings/modicon.py,
# the shared finish with the coin stack): the 64 px PNG is the source, the build writes the game DDS from it.
ICON_ASSETS = Path("assets/icons/estate_copay")
ICON_DDS = Path("main_menu/gfx/interface/icons/modifier_types")
ICON_SIZE = (64, 64)


def show_icon_png(group: str) -> Path:
    return ICON_ASSETS / f"{group}.png"


def show_icon_dds(group: str) -> Path:
    return ICON_DDS / f"pp_cg_show_{group}.dds"


def render_show_icons(config: Config, repo: Path) -> str:
    out = [HEADER]
    for group, estate in show_types(config):
        icon = show_icon_dds(group) if (repo / show_icon_png(group)).is_file() else ICON_DDS / "_default.dds"
        path = "gfx/interface/icons/modifier_types/" + icon.name
        out.append(f'{show_key(group, estate)} = {{\n\tpositive = "{path}"\n\tnegative = "{path}"\n}}\n')
    return "".join(out)


def install_show_icons(repo: Path, mod_root: Path, config: Config) -> int:
    """Writes each group's DDS from its PNG where the DDS is missing or older. Returns the number written."""
    from prosper_or_perish_constructor.good_icons import write_dds

    written = 0
    for group in sorted({group for group, _estate in show_types(config)}):
        png, dds = repo / show_icon_png(group), mod_root / show_icon_dds(group)
        if not png.is_file():
            continue
        if dds.is_file() and dds.stat().st_mtime >= png.stat().st_mtime:
            continue
        dds.parent.mkdir(parents=True, exist_ok=True)
        write_dds(png, dds, ICON_SIZE)
        written += 1
    return written


def render_show_loc(found: Plan, config: Config) -> str:
    groups = {group.key: group for group in config.groups}
    members: dict[str, list[str]] = {}
    for name, (group, _key) in found.assigned.items():
        members.setdefault(group, []).append(name)
    lines = []
    for group, estate in show_types(config):
        names = sorted(members.get(group, []))
        listed = ", ".join(f"[ShowBuildingTypeName('{name}')|e]" for name in names)
        who = ESTATE_NAME[estate]
        lines.append(f' MODIFIER_TYPE_NAME_{show_key(group, estate)}: "{groups[group].name} Cost, Paid by the {who}"\n')
        value = "[GetPlayer.MakeScope.ScriptValue('{}')|{}]".format
        lines.append(f' MODIFIER_TYPE_DESC_{show_key(group, estate)}: "#T Buildings#!\\n{listed}.'
                     f'\\n\\nThe {who} pay this share when a level is ordered: all of it while they are content and '
                     f'have gold to spare, less as either runs low.'
                     f'\\n\\n#T The {who} now#!'
                     f"\\nPurse: @gold! #V {value(show_value(estate, 'purse'), '0')}#!"
                     f"\\nSatisfaction: #V {value(show_value(estate, 'satisfaction'), '0%')}#!"
                     f"\\nPaying: #V {value(share_value(estate), '0%')}#! of this share"
                     f'"\n')
    return "".join(lines)


def apply_show(repo: Path, project: Path, mod_root: Path, vanilla_root: Path) -> int:
    """Writes the display lines; runs late in finalize, after the passes that write the sources' files (literacy
    sources, industries, RGO cost redirects). Returns the number of sources shown."""
    config = load_config(repo, project)
    strip_show(mod_root)
    for relative, text in write_show(mod_root, vanilla_root, config).items():
        (mod_root / relative).write_text(text, encoding="utf-8-sig", newline="\n")
    install_show_icons(repo, mod_root, config)
    return sum(1 for tool in config.tools if show_target(tool) and show_lines(tool, config))
