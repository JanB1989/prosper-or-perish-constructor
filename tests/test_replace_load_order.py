"""Mod overrides reach a real object (2026-11-28).

Load order, from the saves (not from the file names): a mod REPLACE / TRY_REPLACE applies even when its file sorts
before the vanilla file that defines the object. Runs 2ae8dd7a, bd7d9616 and defb89f2 run caravan_stop with the mod's
pp_caravan_stop_maintenance from 1352 on (REPLACE in pp_gold_to_jewelry_buildings.txt, vanilla in unique_buildings.txt),
and the Hansa Town Hall's upkeep fell to a third after its TRY_REPLACE in pp_hansa_maintenance.txt (before vanilla's
unsorted_building_inputs.txt): 0.38 gold a level in 1352 of run 2ae8dd7a against 1.09 in defb89f2 before the change.
So the mod's files load after vanilla's; the file name only orders the mod's own files among themselves.

What does go wrong silently: a TRY_ prefix on a key nothing defines (a no-op without an error), and a plain
redefinition of a vanilla key in another file (rejected as a duplicate). These tests fail on both, in every database
folder of in_game/common and main_menu/common.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import start_technology as st
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
_DEF = re.compile(r"(?m)^([A-Za-z_]+:)?([\w.\-]+)\s*=\s*\{")
# folders whose plain blocks merge by design (on_actions add up, colour lists extend)
MERGING = {"common/on_action", "common/named_colors"}


@pytest.fixture(scope="module")
def blocks() -> dict[str, dict[str, list[tuple[str, str, str]]]]:
    """database -> key -> [(layer, mode, file)] over vanilla, DLC and the mod (same-path mod copies count as vanilla).
    A database is one folder name: main_menu/common/X and in_game/common/X load into the same one (the mod's
    in_game/common/static_modifiers inject into main_menu's vanilla modifiers; vanilla_food_productivity.py)."""
    vanilla = vanilla_root(ROOT, ROOT / "constructor.toml")
    out: dict[str, dict[str, list[tuple[str, str, str]]]] = {}
    names = {p.name for scope in ("in_game", "main_menu") for p in (MOD / scope / "common").iterdir() if p.is_dir()}
    for name in sorted(names):
        entry: dict[str, list[tuple[str, str, str]]] = {}
        for scope in ("main_menu", "in_game"):
            rel = Path(scope) / "common" / name
            game = {p.name: p for root in st._game_roots(vanilla) if (Path(root) / rel).is_dir()
                    for p in (Path(root) / rel).glob("*.txt")}
            mod = [p for p in (MOD / rel).glob("*.txt")] if (MOD / rel).is_dir() else []
            files = [("game", p) for p in game.values()] + [("mod", p) for p in mod if p.name not in game]
            for layer, path in files:
                for m in _DEF.finditer(path.read_text(encoding="utf-8-sig", errors="replace")):
                    entry.setdefault(m.group(2), []).append((layer, (m.group(1) or "").rstrip(":") or "CREATE", f"{scope}:{path.name}"))
        out[f"common/{name}"] = entry
    return out


def test_every_override_reaches_a_defined_object(blocks) -> None:
    missing = []
    for folder, entries in blocks.items():
        for key, defs in entries.items():
            defined = any(mode in ("CREATE", "REPLACE_OR_CREATE", "INJECT_OR_CREATE") for _l, mode, _f in defs)
            for layer, mode, file in defs:
                if layer == "mod" and mode in ("REPLACE", "TRY_REPLACE", "INJECT", "TRY_INJECT") and not defined:
                    missing.append(f"{folder}/{key} ({mode} in {file})")
    assert not missing, f"overrides of objects nothing defines (a TRY_ does nothing, a plain one errors): {missing[:20]}"


def test_no_plain_redefinition_of_a_vanilla_object(blocks) -> None:
    dup = []
    for folder, entries in blocks.items():
        if folder in MERGING:
            continue
        for key, defs in entries.items():
            if any(l == "game" and m == "CREATE" for l, m, _f in defs):
                dup += [f"{folder}/{key} ({f})" for l, m, f in defs if l == "mod" and m == "CREATE"]
    assert not dup, f"plain redefinitions of vanilla objects are rejected as duplicates; use REPLACE: {dup[:20]}"
