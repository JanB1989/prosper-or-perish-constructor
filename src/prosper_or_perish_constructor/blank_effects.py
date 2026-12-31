"""Nothing the player can look at comes out blank in game, whatever emptied it.

What counts is the merged object with the mod's script values, the way the game lists it. The copies of a modifier add
up and a line that comes to 0 is not listed, so a vanilla object whose only line is a food value the mod zeroes
(``vanilla_food_productivity.py``), or one an inject cancels, comes out empty while no file looks wrong. There is no
exception list. ``ppc build`` and ``ppc sync`` stop on any of the checks, the tests too (tests/test_blank_effects.py).

- ``empty_advances``: an advance with nothing on its card. A ``pure_tooltip_entry`` is no card line: the game prints it
  in the tooltip's header only, the card stays blank and the tooltip lists "None." (Potato Cultivation, 2026-11-14). One
  that only gates something (a decision, a building through ``country_potential``) needs a live line besides it.
- ``dead_advance_lines``: a single line on an advance that gives nothing, however many live ones stand beside it: an
  unlock of something that is not there or switched off, a modifier the mod left nothing to act on
  (``WITHOUT_FUNCTION``). Borough Privileges offered nine town rights the mod had switched off, each one "None." in its
  tooltip (reported 2026-11-18 and 2026-12-30): they exist, so the check of the time let them pass.
- ``dead_modifier_blocks``: a modifier block in every other database folder where something is written and all of it
  comes to nothing (raw material output counts as nothing on its own, ``NO_EFFECT_ALONE``), and an object the mod left without the modifier lines vanilla gives it, unless it is switched off
  (``always = no`` in a gate; a static modifier by an empty REPLACE).

The passes that write whole advances (``start_technology.py``, ``institution_trees.py``) leave dead lines out of what they
copy (``start_technology.without_dead_lines``), so switching an object off also takes it off the advance that offered it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Collection, Iterator, Mapping
from pathlib import Path

from eu5gameparser.clausewitz.syntax import CList, Value
from eu5gameparser.load_order import (
    DataProfile,
    GameLayer,
    LoadOrderConfig,
    MergedEntry,
    load_merged_directory,
    load_profile,
)

from prosper_or_perish_constructor.vanilla_food_productivity import _InGameStaticModifiersLayer, script_values

PROFILE = "constructor"
# Not modifier objects (scripts hold them by name, the rest is text and art); advances have their own check, a building's
# blocks share one card (tests/test_building_effects.py).
DEAD_BLOCK_SKIPPED_DIRS = {
    "script_values", "modifier_type_definitions", "modifier_icons", "defines", "on_action", "scripted_effects",
    "scripted_triggers", "customizable_localization", "trigger_localization", "coat_of_arms", "persistent_dna",
    "ethnicities", "languages", "advances", "building_types",
}
# Folders whose objects are themselves the modifier block.
BLOCK_OBJECT_DIRS = {"static_modifiers", "auto_modifiers"}
# All that mod/pp/in_game/common/gods/hellenism.txt adds to vanilla's file: the omen sits inside the god, so an inject or
# REPLACE of zeus_god could register it twice (a REPLACE leaves the nested objects of vanilla's block registered).
ZEUS_OMEN_LINES = (
    b"\t\t\t\tglobal_wheat_output_modifier = 0.1\n"
    b"\t\t\t\tglobal_olives_output_modifier = 0.1\n"
)
# Keys of an advance that put nothing on its card. `pure_tooltip_entry` shows in the tooltip's header only; what
# `modifier_while_progressing` gives ends with the research.
STRUCTURAL_KEYS = {
    "age", "icon", "requires", "for", "research_cost", "depth", "potential", "allow", "ai_weight",
    "starting_technology_level", "in_tree_of", "government", "country_type", "content_priority",
    "ai_preference_tags", "allow_children", "modifier_while_progressing", "pure_tooltip_entry",
    "is_content_highlighted",
}
# Modifier types with nothing left to act on in the mod: a line of one is no effect, whatever its number.
WITHOUT_FUNCTION = {
    # no RGO is ever expanded: no market holds the goods and the price is out of reach (tests/test_no_rgo_expansion.py,
    # tests/test_rgo_expansion_price.py); the cost modifiers are sent on to the extraction buildings (rgo_cost_redirects.py)
    "global_rgo_build_time", "local_rgo_build_time", "overlord_blocked_from_building_rgos",
    *(f"{estate}_estate_allowed_to_build_rgo" for estate in (
        "burghers", "clergy", "cossacks", "crown", "dhimmi", "nobles", "peasants", "tribes")),
    "expand_rgo_farming_cost_modifier", "expand_rgo_forestry_cost_modifier", "expand_rgo_gathering_cost_modifier",
    "expand_rgo_hunting_cost_modifier", "expand_rgo_mining_cost_modifier",
    "food_purchase_efficiency",   # markets hold no food
}
# Next to nothing in play, so an object that has only this shows a number and does nothing: one worker is left in every
# RGO, they make well under a thousandth of all goods. "Can extract" lines only count when the game sizes the RGOs at the
# start. Beside a live line they may stay.
NO_EFFECT_ALONE = re.compile(r"(global|local)_raw_material_output|can_extract_\w+")
# Blocks of modifiers that do not say so in their name.
MODIFIER_BLOCK_KEYS = {"satisfaction", "high_power", "low_power", "power", "literacy_impact", "pop_percentage_impact"}
# unlock_* key -> collection holding its targets. unlock_policy, unlock_production_method and unlock_diplomacy are read
# by UnlockTargets itself; a key it does not know is a fault, so a new kind of a game update gets its line here.
UNLOCK_COLLECTIONS = {
    "unlock_building": "building_types",
    "unlock_unit": "unit_types",
    "unlock_government_reform": "government_reforms",
    "unlock_cabinet_action": "cabinet_actions",
    "unlock_estate_privilege": "estate_privileges",
    "unlock_town_rights": "town_rights",
    "unlock_levy": "levies",
    "unlock_road_type": "road_types",
    "unlock_subject_type": "subject_types",
    "unlock_casus_belli": "casus_belli",
    "unlock_law": "laws",
    "unlock_ability": "unit_abilities",
    "unlock_chivalric_order": "chivalric_orders",
    "unlock_country_interaction": "country_interactions",
    "unlock_heir_selection": "heir_selections",
    "unlock_interaction": "character_interactions",
}
ENGINE_DIPLOMACY = {"supportrebels", "infiltrate_administration"}   # the game's own actions, in no database folder
# Blocks that decide whether anyone may ever have an object.
GATES = ("potential", "allow", "country_potential", "location_potential", "visible", "enabled")


def card_lines(advance: CList, values: Mapping[str, float], exists: Callable[[str, str], bool]) -> Iterator[str]:
    """The effect lines of an advance's card, modifiers first. ``values``: script values with the mod loaded (NaN = a
    formula); ``exists(unlock key, target)``: whether an unlock reaches anything, asked only when the modifiers show none."""
    totals: dict[str, float] = defaultdict(float)
    rest: list[tuple[str, Value]] = []
    for item in advance.entries:
        if item.key not in STRUCTURAL_KEYS and item.key not in WITHOUT_FUNCTION and not NO_EFFECT_ALONE.fullmatch(item.key):
            value = item.value
            if isinstance(value, str) and value in values and values[value] == values[value]:
                value = values[value]
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[item.key] += float(value)
            else:
                rest.append((item.key, item.value))
    yield from (key for key, total in totals.items() if abs(total) > 1e-9)
    for key, value in rest:
        if key.startswith("unlock_"):
            shown = any(exists(key, target) for target in _targets(value))
        elif isinstance(value, CList):
            shown = bool(value.entries or value.items)
        elif isinstance(value, bool) or str(value) in ("yes", "no"):
            shown = value is True or value == "yes"
        else:   # a formula, an @constant of its file; any other name is no value the game can read
            shown = str(value).startswith("@") or str(value) in values
        if shown:
            yield key


def _targets(value: Value) -> list[str]:
    """What an unlock line names: one key, or a list of them in braces."""
    return [str(item) for item in value.items] if isinstance(value, CList) else [str(value)]


def switched_off(value: Value) -> bool:
    """Nobody can ever have the object: a gate at its top level says ``always = no``."""
    return isinstance(value, CList) and any(
        str(item.value).lower() in ("no", "false")
        for gate in GATES for block in value.values(gate) if isinstance(block, CList)
        for item in block.entries if item.key == "always"
    )


class UnlockTargets:
    """What the ``unlock_*`` lines of advances reach in the merged game."""

    def __init__(self, profile: DataProfile) -> None:
        self._profile = profile
        self._objects: dict[str, dict[str, Value]] = {}

    @classmethod
    def of(cls, vanilla_root: Path, mod_root: Path) -> UnlockTargets:
        """For the passes that write advances: they know the two roots, not the load order file."""
        return cls(DataProfile(PROFILE, (
            GameLayer(id="vanilla", name="Vanilla", root=Path(vanilla_root), kind="vanilla"),
            GameLayer(id=PROFILE, name=PROFILE, root=Path(mod_root), kind="mod"),
        )))

    def _folder(self, name: str) -> dict[str, Value]:
        if name not in self._objects:
            self._objects[name] = {
                entry.key: entry.value for entry in load_merged_directory(self._profile, name, scope="in_game").entries
            }
        return self._objects[name]

    def _policies(self) -> dict[str, Value]:
        """A policy is a block inside its law."""
        if "a law's policies" not in self._objects:
            self._objects["a law's policies"] = {
                item.key: item.value for law in self._folder("laws").values() if isinstance(law, CList)
                for item in law.entries if isinstance(item.value, CList)
            }
        return self._objects["a law's policies"]

    def _methods(self) -> dict[str, Value]:
        """The production methods some building runs: its own, and the shared ones it lists."""
        if "a building's methods" not in self._objects:
            shared = self._folder("production_methods")
            found: dict[str, Value] = {}
            for building in self._folder("building_types").values():
                if not isinstance(building, CList):
                    continue
                for slot in building.values("unique_production_methods"):
                    if isinstance(slot, CList):
                        found.update((method.key, method.value) for method in slot.entries)
                for slot in building.values("possible_production_methods"):
                    if isinstance(slot, CList):
                        names = [*map(str, slot.items), *(item.key for item in slot.entries)]
                        found.update((name, shared[name]) for name in names if name in shared)
            self._objects["a building's methods"] = found
        return self._objects["a building's methods"]

    def fault(self, key: str, target: str) -> str | None:
        """Why the unlock gives nothing, or None."""
        if key == "unlock_diplomacy":
            return None if target in ENGINE_DIPLOMACY else "is no diplomatic action we know (ENGINE_DIPLOMACY)"
        if key == "unlock_policy":
            objects = self._policies()
        elif key == "unlock_production_method":
            objects = self._methods()
        elif key in UNLOCK_COLLECTIONS:
            objects = self._folder(UNLOCK_COLLECTIONS[key])
        else:
            return "is an unlock of a kind nobody checks yet (UNLOCK_COLLECTIONS)"
        if target not in objects:
            return "is a method no building runs" if key == "unlock_production_method" else "does not exist"
        return "is switched off" if switched_off(objects[target]) else None

    def drops(self, key: str, target: str) -> bool:
        """Whether a pass that writes an advance leaves the unlock out: vanilla's line for something the mod switched
        off or renamed (a replaced building runs our copies of its methods). Any other fault stops the build."""
        return self.fault(key, target) in ("is switched off", "is a method no building runs")


def _advances(load_order_path: Path) -> list[MergedEntry]:
    entries = load_merged_directory(load_profile(PROFILE, load_order_path), "advances", scope="in_game").entries
    return [entry for entry in entries if isinstance(entry.value, CList)]


def empty_advances(load_order_path: Path) -> list[str]:
    """One line per advance that shows a bare title in game: its key, file and what is written in it."""
    config = LoadOrderConfig.load(load_order_path)
    values = script_values(config.vanilla_root / "game", config.layer(PROFILE).root)
    targets = UnlockTargets(load_profile(PROFILE, load_order_path))
    empty: list[str] = []
    for entry in _advances(load_order_path):
        if next(card_lines(entry.value, values, lambda key, target: targets.fault(key, target) is None), None) is None:
            written = [f"{item.key} = {item.value}" for item in entry.value.entries if item.key not in STRUCTURAL_KEYS]
            empty.append(f"{entry.key} ({Path(entry.source_file).name}): {', '.join(written) or 'no effect line'}")
    return sorted(empty)


def dead_lines(advance: CList, fault: Callable[[str, str], str | None]) -> Iterator[str]:
    """The lines of one advance that give nothing, each with the reason. A pair that cancels out is no line (the RGO cost
    redirects write one beside the building cost they turn it into)."""
    totals: dict[str, float] = defaultdict(float)
    for item in advance.entries:
        if item.key in WITHOUT_FUNCTION:
            totals[item.key] += float(item.value) if isinstance(item.value, (int, float)) else 1.0
    yield from (f"{key} = {total:g} does nothing in the mod" for key, total in totals.items() if abs(total) > 1e-9)
    for item in advance.entries:
        if item.key.startswith("unlock_"):
            for target in _targets(item.value):
                reason = fault(item.key, target)
                if reason:
                    yield f"{item.key} = {target} {reason}"


def dead_advance_lines(load_order_path: Path) -> list[str]:
    """One line per dead line of an advance: the advance, its file, the line and why it gives nothing."""
    targets = UnlockTargets(load_profile(PROFILE, load_order_path))
    return sorted(
        f"{entry.key} ({Path(entry.source_file).name}): {line}"
        for entry in _advances(load_order_path)
        for line in dead_lines(entry.value, targets.fault)
    )


def is_dead_block(block: CList, values: Mapping[str, float], modifier_types: Collection[str]) -> bool:
    """Modifier lines are written in the block and all of them come to nothing."""
    totals: dict[str, float] = defaultdict(float)
    for item in block.entries:
        if item.key not in modifier_types or isinstance(item.value, CList):
            continue
        value = item.value
        if item.key in WITHOUT_FUNCTION or NO_EFFECT_ALONE.fullmatch(item.key):
            value = 0
        if isinstance(value, str) and value in values and values[value] == values[value]:
            value = values[value]
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            totals[item.key] += float(value)
        elif value is True or value == "yes" or str(value).startswith("@") or str(value) in values:
            return False
        else:   # `no`, or a name the game cannot read
            totals[item.key] += 0.0
    return bool(totals) and all(abs(total) <= 1e-9 for total in totals.values())


def _gives_something(blocks: list[tuple[str, CList]], values: Mapping[str, float], modifier_types: Collection[str]) -> bool:
    return any(
        any(item.key in modifier_types and not isinstance(item.value, CList) for item in block.entries)
        and not is_dead_block(block, values, modifier_types)
        for _path, block in blocks
    )


def is_modifier_block_key(key: str) -> bool:
    return "modifier" in key or key in MODIFIER_BLOCK_KEYS


def _modifier_blocks(value: CList, path: str = "") -> Iterator[tuple[str, CList]]:
    for item in value.entries:
        if isinstance(item.value, CList):
            here = f"{path}/{item.key}" if path else item.key
            if is_modifier_block_key(item.key):
                yield here, item.value
            yield from _modifier_blocks(item.value, here)


def dead_modifier_blocks(load_order_path: Path) -> list[str]:
    """One line per dead modifier block (its folder, object and block) and per object the mod emptied."""
    config = LoadOrderConfig.load(load_order_path)
    vanilla, mod = config.layer("vanilla"), config.layer(PROFILE)
    game = config.vanilla_root / "game"
    values, vanilla_values = script_values(game, mod.root), script_values(game)
    profile = DataProfile(PROFILE, (vanilla, mod))
    modifier_types = {
        entry.key for entry in load_merged_directory(profile, "modifier_type_definitions", scope="main_menu").entries
    }
    dead: list[str] = []
    for scope in ("main_menu", "in_game"):
        names: set[str] = set()
        for base in (game / scope / "common", mod.root / scope / "common"):
            if base.is_dir():
                names |= {path.name for path in base.iterdir() if path.is_dir()}
        for directory in sorted(names - DEAD_BLOCK_SKIPPED_DIRS):
            if (scope, directory) == ("in_game", "static_modifiers"):
                continue  # read with the main_menu folder
            layers = profile
            if (scope, directory) == ("main_menu", "static_modifiers"):
                in_game = _InGameStaticModifiersLayer(id=f"{PROFILE}_in_game", name=mod.name, root=mod.root, kind="mod")
                layers = DataProfile(PROFILE, (vanilla, mod, in_game))
            before: dict[str, Value] = {}
            if (mod.root / scope / "common" / directory).is_dir():
                before = {
                    entry.key: entry.value
                    for entry in load_merged_directory(DataProfile("vanilla", (vanilla,)), directory, scope=scope).entries
                }

            def blocks_of(value: Value, itself: bool = directory in BLOCK_OBJECT_DIRS) -> list[tuple[str, CList]]:
                return [*_modifier_blocks(value), *([("", value)] if itself else [])] if isinstance(value, CList) else []

            for entry in load_merged_directory(layers, directory, scope=scope).entries:
                if not isinstance(entry.value, CList):
                    continue
                blocks = blocks_of(entry.value)
                # a static modifier has no gate: an empty REPLACE is how the mod switches off one the engine applies
                if (
                    entry.key in before
                    and directory not in BLOCK_OBJECT_DIRS
                    and not switched_off(entry.value)
                    and not _gives_something(blocks, values, modifier_types)
                    and _gives_something(blocks_of(before[entry.key]), vanilla_values, modifier_types)
                ):
                    dead.append(f"{directory} {entry.key} (emptied by the mod) ({Path(entry.source_file).name})")
                dead.extend(
                    f"{directory} {entry.key} {path or '(the object)'} ({Path(entry.source_file).name})"
                    for path, block in blocks
                    if is_dead_block(block, values, modifier_types)
                )
    return sorted(dead)
