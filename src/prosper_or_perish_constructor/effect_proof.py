"""Every effect of the compiled mod has to show that it does something; what cannot stops ``ppc build`` and ``ppc sync``.

``blank_effects.py`` finds objects with nothing on them. It can only do that for the ways of being empty it knows, and each
report of the last months was a new way. This check asks the other way round: a line counts as dead until one of these
holds for its modifier type (``unproven_lines``):

- **script reads it** (``modifier:<type>``) in the merged game: a building's level cap, a price, an effect;
- **the game reads it**: vanilla gives the type itself, and what read it in vanilla's script is still there with the mod;
- **it is one of the game's families**: vanilla has the same type for other goods, terrains, diseases, prices ...
  (``ban_exports_of_wheat`` -> ``ban_exports_of_logistics``), and the good, terrain ... it names exists;
- **it is a line for the player's eyes** whose effect something else carries: ``DISPLAY_LINES`` names that, and it is there.

And, whatever the type: no line of a type the mod left nothing to act on (``WITHOUT_FUNCTION``), no key in a modifier
block that is no modifier (a typing error, a type a game update removed), no location line on a country or the reverse,
and script hands out nothing that is empty, switched off or gone (``dead_gifts``: event options, decisions, situations).

The limit: the game's own code cannot be read here. A mechanic the mod switches off by other means (a price nobody can
pay, a building nobody may build) has to put its modifiers into ``WITHOUT_FUNCTION`` in the same change.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping
from functools import cached_property
from pathlib import Path

from eu5gameparser.clausewitz.syntax import CList, Value
from eu5gameparser.load_order import DataProfile, LoadOrderConfig, MergedEntry, load_merged_directory

from prosper_or_perish_constructor.blank_effects import (
    BLOCK_OBJECT_DIRS,
    DEAD_BLOCK_SKIPPED_DIRS,
    PROFILE,
    STRUCTURAL_KEYS,
    WITHOUT_FUNCTION,
    is_modifier_block_key,
    switched_off,
)
from prosper_or_perish_constructor.vanilla_food_productivity import _InGameStaticModifiersLayer, script_values

SCOPES = ("main_menu", "in_game")
# Script that adds up over files or is not a database the loader merges: read as text, a same-path copy of the mod in place
# of vanilla's file.
TEXT_FOLDERS = ("in_game/events", "in_game/common/on_action", "in_game/setup", "main_menu/setup")
# Folders of `common` without script that reads or gives a modifier.
NO_SCRIPT_DIRS = {
    "modifier_type_definitions", "modifier_icons", "defines", "on_action", "coat_of_arms", "persistent_dna", "ethnicities",
    "languages", "genes", "customizable_localization", "trigger_localization", "effect_localization",
}
# What a modifier block may hold besides modifiers.
BLOCK_KEYS = {
    "game_data", "potential_trigger", "scale", "scales_with", "pure_tooltip_entry", "category", "limit", "display_trigger",
    "alert", "requires_real", "type",
}
# A block name is one of modifiers where nearly every block of that name holds one (`country_modifier`); there a block
# with none is a fault. `modifier`, `price_modifier` or an effect like `add_country_modifier` hold other things too.
SURE_SHARE, SURE_COUNT = 0.9, 10
# A `modifier` block below one of these weighs a choice: conditions and a factor, no effect.
WEIGHTS = re.compile(r"(^|/)(ai_|random|\w*(chance|weight|factor|score|mean_time|utility|desire|priority|acceptance|preference))")
# The one line of a type without a function that stays: it is what takes the function away.
SWITCHES = {("auto_modifiers", "country_base_values", "food_purchase_efficiency")}
# Folders whose objects the game's modifier families are named after.
FAMILY_DIRS = (
    "goods", "pop_types", "estates", "diseases", "topography", "vegetation", "climates", "building_types", "prices",
    "unit_categories", "unit_types", "societal_values", "institution", "religions", "movements", "location_ranks",
)
FAMILY_SIZE = 2   # vanilla types of a pattern that make it a family of the game
# Lines the player reads while something else carries the effect: type pattern -> the name of what does (a pattern too),
# which must be an object or a name used in script of the merged game.
DISPLAY_LINES = {
    r"local_pp_(\w+)_line_levels": r"pp_location_\1_line_levels",                       # line_level_counts.py
    r"local_pp_staple_levels": "pp_location_farm_building_levels",
    r"local_pp_victualling_yard_levels": "pp_location_victualling_yard_building_levels",
    r"pp_cg_show_(\w+)_(?:nobles|clergy|burghers|peasants)": r"pp_cg_on_pp_cg_\1_1",    # estate_copay.py
    r"pp_wb_capacity_(\w+)": r"pp_wb_cap_\1(?:_shared|_terms)?",                        # attribute_tooltips.py
    # how strongly the three free-land modifiers apply, for the location window
    r"pp_land_abundant": "abundant_free_land", r"pp_land_available": "available_free_land",
    r"pp_land_overpopulation": "overpopulation",
}
# Applied by script although they give nothing: the middle class of a scale whose neighbours do.
NEUTRAL_MODIFIERS = {"pp_wb_soil_loam", "pp_wb_fertility_moderate"}
# Who holds a modifier an effect hands out -> the category its lines need.
HOLDERS = {"country": "country", "location": "location", "province": "location"}
# `<effect> = <kind>:<name>`: the effects that hand something out, and the folder of what they name.
GIFTS = re.compile(
    r"\b(grant_town_rights|grant_estate_privilege|add_policy|add_policy_to_international_organization|add_reform|add_trait|"
    r"create_sub_unit|add_subunit|change_subunit_type|set_parliament_issue|activate_situation)\s*=\s*\w+:(\w+)"
    r"|\b(construct_building)\s*=\s*\{[^{}]*?\bbuilding_type\s*=\s*building_type:(\w+)"
)
GIFT_DIRS = {
    "grant_town_rights": "town_rights", "grant_estate_privilege": "estate_privileges", "add_reform": "government_reforms",
    "add_trait": "traits", "create_sub_unit": "unit_types", "add_subunit": "unit_types", "change_subunit_type": "unit_types",
    "set_parliament_issue": "parliament_issues", "activate_situation": "situations", "construct_building": "building_types",
}
ADDS_MODIFIER = re.compile(r"\badd_(\w+)_modifier\s*=\s*(?:\{[^{}]*?\bmodifier\s*=\s*\"?([\w$]+)|([A-Za-z_]\w*))")
ASKS_MODIFIER = re.compile(r"\bhas_\w*modifier\s*=\s*(\w+)")
READS_MODIFIER = re.compile(r"\bmodifier:(\w+)")


class Game:
    """Vanilla or the merged game: its objects by folder and its script."""

    def __init__(self, config: LoadOrderConfig, *, with_mod: bool) -> None:
        self.vanilla = config.layer("vanilla")
        self.mod = config.layer(PROFILE) if with_mod else None
        self.root = config.vanilla_root / "game"
        self.values = script_values(self.root, *([self.mod.root] if self.mod else []))
        self._folders: dict[tuple[str, str], list[MergedEntry]] = {}

    @cached_property
    def roots(self) -> list[Path]:
        return [self.root, *sorted(p for p in (self.root / "dlc").glob("*") if p.is_dir()), *([self.mod.root] if self.mod else [])]

    def folder(self, scope: str, name: str) -> list[MergedEntry]:
        if (scope, name) not in self._folders:
            layers = [self.vanilla, *([self.mod] if self.mod else [])]
            if (scope, name) == ("main_menu", "static_modifiers") and self.mod:
                layers.append(_InGameStaticModifiersLayer(
                    id=f"{PROFILE}_in_game", name=self.mod.name, root=self.mod.root, kind="mod"))
            self._folders[scope, name] = list(load_merged_directory(DataProfile(PROFILE, tuple(layers)), name, scope=scope).entries)
        return self._folders[scope, name]

    @cached_property
    def folders(self) -> list[tuple[str, str]]:
        found = {
            (scope, path.name) for root in self.roots for scope in SCOPES
            if (root / scope / "common").is_dir() for path in (root / scope / "common").iterdir() if path.is_dir()
        }
        return sorted(found - {("in_game", "static_modifiers")})   # read with the main_menu folder

    def objects(self, name: str) -> dict[str, Value]:
        return {entry.key: entry.value for scope in SCOPES if (scope, name) in self.folders for entry in self.folder(scope, name)}

    @cached_property
    def categories(self) -> dict[str, str]:
        """Modifier type -> the scope the game keeps it on."""
        found = {}
        for key, value in self.objects("modifier_type_definitions").items():
            data = value.first("game_data") if isinstance(value, CList) else None
            found[key] = str(data.first("category")) if isinstance(data, CList) else ""
        return found

    @cached_property
    def policies(self) -> dict[str, Value]:
        return {item.key: item.value for law in self.objects("laws").values() if isinstance(law, CList)
                for item in law.entries if isinstance(item.value, CList)}

    @cached_property
    def files(self) -> dict[str, str]:
        """The text of every script file in force outside the merged folders."""
        paths: dict[str, Path] = {}
        for root in self.roots:
            for folder in TEXT_FOLDERS:
                if (root / folder).is_dir():
                    paths.update((path.relative_to(root).as_posix(), path) for path in (root / folder).rglob("*.txt"))
        return {name: re.sub(r"#[^\n]*", "", path.read_text(encoding="utf-8-sig", errors="replace")) for name, path in paths.items()}

    @cached_property
    def script(self) -> dict[str, str]:
        """Where -> script text: the files, and each folder's merged objects written out again."""
        texts = dict(self.files)
        for scope, name in self.folders:
            if name not in NO_SCRIPT_DIRS:
                texts.update((f"{name} {entry.key}", " ".join(_words(entry.value))) for entry in self.folder(scope, name))
        return texts

    @cached_property
    def read(self) -> set[str]:
        """The modifier types script looks up."""
        return {name for text in self.script.values() for name in READS_MODIFIER.findall(text)}

    @cached_property
    def words(self) -> set[str]:
        """Every object, and every name script uses."""
        objects = {entry.key for folder in self.folders if folder[1] not in NO_SCRIPT_DIRS for entry in self.folder(*folder)}
        return objects | {word for text in self.script.values() for word in re.findall(r"\w+", text)}

    @cached_property
    def asked(self) -> set[str]:
        """The static modifiers some script asks for: an empty one is a marker or a timer then."""
        return {name for text in self.script.values() for name in ASKS_MODIFIER.findall(text)}

    def blocks(self) -> Iterator[tuple[str, MergedEntry, str, CList]]:
        """(folder, object, path, block) of every modifier block of an object somebody can have."""
        for scope, name in self.folders:
            if name in DEAD_BLOCK_SKIPPED_DIRS - {"advances", "building_types"}:
                continue
            for entry in self.folder(scope, name):
                if not isinstance(entry.value, CList) or switched_off(entry.value):
                    continue
                if name in BLOCK_OBJECT_DIRS or name == "advances":
                    yield name, entry, "", entry.value
                for path, block in _blocks_below(entry.value):
                    yield name, entry, path, block


def _words(value: Value) -> Iterator[str]:
    if isinstance(value, CList):
        for item in value.entries:
            yield f"{item.key} ="
            if isinstance(item.value, CList):
                yield "{"
                yield from _words(item.value)
                yield "}"
            else:
                yield str(item.value)
        for item in value.items:
            yield from _words(item)
    else:
        yield str(value)


def _blocks_below(value: CList, path: str = "") -> Iterator[tuple[str, CList]]:
    for item in value.entries:
        if isinstance(item.value, CList):
            here = f"{path}/{item.key}" if path else item.key
            if is_modifier_block_key(item.key) and not WEIGHTS.search(path):
                yield here, item.value
            yield from _blocks_below(item.value, here)


def _number(value: Value, values: Mapping[str, float]) -> float:
    if isinstance(value, str) and value in values:
        value = values[value]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0.0 if str(value) in ("no", "False") else 1.0
    return float(value) if value == value else 1.0


def lines_of(block: CList, types: Collection[str], values: Mapping[str, float]) -> dict[str, float]:
    """Modifier type -> what its copies in the block add up to, without the ones that cancel out (the game lists none)."""
    totals: dict[str, float] = defaultdict(float)
    for item in block.entries:
        if item.key in types and not isinstance(item.value, CList):
            totals[item.key] += _number(item.value, values)
    return {key: total for key, total in totals.items() if abs(total) > 1e-9}


class Families:
    """The game's own modifier families: one type per good, terrain, disease ..., recognised by vanilla having several."""

    def __init__(self, vanilla: Game, merged: Game) -> None:
        self._now = {name: set(merged.objects(name)) for name in FAMILY_DIRS}
        self._size: dict[tuple[str, str, str], int] = defaultdict(int)
        before = {name: set(vanilla.objects(name)) for name in FAMILY_DIRS}
        for modifier in vanilla.categories:
            for family in self._patterns(modifier, before):
                self._size[family] += 1

    @staticmethod
    def _patterns(modifier: str, objects: Mapping[str, set[str]]) -> Iterator[tuple[str, str, str]]:
        words = modifier.split("_")
        for start in range(len(words)):
            for end in range(start + 1, len(words) + 1):
                name = "_".join(words[start:end])
                for folder, names in objects.items():
                    if name in names:
                        yield folder, "_".join(words[:start]), "_".join(words[end:])

    def has(self, modifier: str) -> bool:
        return any(self._size[family] >= FAMILY_SIZE for family in self._patterns(modifier, self._now))


def _proof(modifier: str, merged: Game, vanilla: Game, given: set[str], families: Families) -> str | None:
    """Why the type does nothing as far as anyone can tell, or None."""
    if modifier in merged.read:
        return None
    if modifier in given:
        return "is read by vanilla's script only, which the mod replaced" if modifier in vanilla.read else None
    if families.has(modifier):
        return None
    for pattern, carrier in DISPLAY_LINES.items():
        match = re.fullmatch(pattern, modifier)
        if match:
            name = match.expand(carrier)
            return None if any(re.fullmatch(name, word) for word in merged.words) else f"shows the effect of {name}, which is not there"
    return "is read by nothing: no script, no vanilla line, no family of the game"


def unproven_lines(merged: Game, vanilla: Game) -> list[str]:
    """One line per effect that does nothing, or that nothing shows to do anything."""
    types, families = merged.categories, Families(vanilla, merged)
    given = {key for _folder, _entry, _path, block in vanilla.blocks() for key in lines_of(block, vanilla.categories, vanilla.values)}
    verdicts: dict[str, str | None] = {}
    faults: list[str] = []
    blocks = list(merged.blocks())
    names: dict[str, list[bool]] = defaultdict(list)
    for _folder, _entry, path, block in blocks:
        if block.entries:
            names[path.rpartition("/")[2]].append(any(item.key in types for item in block.entries))
    sure = {"", *(name for name, hits in names.items() if len(hits) >= SURE_COUNT and sum(hits) >= SURE_SHARE * len(hits))}
    for folder, entry, path, block in blocks:
        where = f"{folder} {entry.key}{' ' + path if path else ''} ({Path(entry.source_file).name})"
        lines = lines_of(block, types, merged.values)
        for key, total in lines.items():
            if key in WITHOUT_FUNCTION:
                if (folder, entry.key, key) not in SWITCHES:
                    faults.append(f"{where}: {key} = {total:g} does nothing in the mod")
                continue
            if key not in verdicts:
                verdicts[key] = _proof(key, merged, vanilla, given, families)
            if verdicts[key]:
                faults.append(f"{where}: {key} {verdicts[key]}")
        if path.rpartition("/")[2] not in sure and not any(item.key in types for item in block.entries):
            continue
        known = BLOCK_KEYS | (STRUCTURAL_KEYS if folder == "advances" else set())
        faults.extend(
            f"{where}: {item.key} is no modifier the game knows" for item in block.entries
            if item.key not in types and item.key not in known and not (folder == "advances" and item.key.startswith("unlock_"))
        )
    return sorted(faults)


def dead_gifts(merged: Game, vanilla: Game) -> list[str]:
    """One line per thing script hands out that does nothing: a modifier without a live line or with the lines of another
    scope, a town right, building, privilege ... that is gone or that the mod switched off."""
    statics, before = merged.objects("static_modifiers"), vanilla.objects("static_modifiers")
    types = merged.categories
    faults: set[str] = set()
    held: dict[str, set[str]] = defaultdict(set)
    for where, text in merged.script.items():
        for holder, inside, plain in ADDS_MODIFIER.findall(text):
            name = inside or plain
            if "$" in name or name in ("yes", "no"):
                continue
            held[name].add(holder)
            block = statics.get(name)
            if block is None:
                if name in before or where not in vanilla.script:
                    faults.add(f"{where}: hands out the modifier {name}, which does not exist")
            elif (
                name not in NEUTRAL_MODIFIERS and name not in merged.asked and isinstance(block, CList)
                and not any(item.key in types for item in block.entries)   # one that adds up to nothing: dead_modifier_blocks
            ):
                faults.add(f"{where}: hands out the modifier {name}, which is empty")
        for match in GIFTS.finditer(text):
            effect, name = (match[1], match[2]) if match[1] else (match[3], match[4])
            now, old = (
                (merged.policies, vanilla.policies) if effect.startswith("add_policy")
                else (merged.objects(GIFT_DIRS[effect]), vanilla.objects(GIFT_DIRS[effect]))
            )
            if name.endswith("_") and "$" in text[match.end():match.end() + 1]:
                continue   # a name put together from an argument
            if name not in now and (name in old or where not in vanilla.script):
                faults.add(f"{where}: {effect} {name}, which does not exist")
            elif name in now and switched_off(now[name]) and not (name in old and switched_off(old[name])):
                faults.add(f"{where}: {effect} {name}, which the mod switched off")
    for name, holders in held.items():
        block, vanillas = statics.get(name), before.get(name)
        wanted = {HOLDERS[holder] for holder in holders if holder in HOLDERS}
        if not isinstance(block, CList) or len(wanted) != 1 or holders - set(HOLDERS):
            continue
        scope = next(iter(wanted))
        own = lines_of(vanillas, types, vanilla.values) if isinstance(vanillas, CList) else {}
        faults.update(
            f"static_modifiers {name}: {key} is a {types[key]} modifier, script gives it to a {scope}"
            for key in lines_of(block, types, merged.values)
            if types[key] in ("country", "location") and types[key] != scope and key not in own
        )
    return sorted(faults)


def effects_without_proof(load_order_path: Path) -> list[str]:
    config = LoadOrderConfig.load(load_order_path)
    merged, vanilla = Game(config, with_mod=True), Game(config, with_mod=False)
    return [*unproven_lines(merged, vanilla), *dead_gifts(merged, vanilla)]
