"""What a vanilla view or text shows and the mod's replacement of it does not.

The mod replaces whole vanilla GUI files, single tooltip templates and texts. A rewrite can drop something nobody
decided to drop: the coast chip lost vanilla's blockade information for three months until a player asked (2026-12-22).
This module lists, per replaced view, every text, tooltip, list and button action vanilla has and ours has not (or has
fewer times), and per replaced text every data function and ``$KEY$`` that is gone. ``tests/data/vanilla_information_removed.toml``
holds the removals that are meant, each with its reason; ``tests/test_gui_information.py`` fails on any other.

It compares what is written in the files. It does not see a visibility condition the mod adds, nor a text that no
longer fits its box.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

GUI_TOPS = ("in_game", "main_menu", "loading_screen")
# the mod's templates and types that stand in for a vanilla one under another name
COPIES = {
    "pp_attribute_tooltip_climate": "Climate_tooltip",
    "pp_attribute_tooltip_topography": "Topography_tooltip",
    "pp_attribute_tooltip_vegetation": "Vegetation_tooltip",
    "pp_attribute_tooltip_winter": "location_winter_tooltip",
    "PPLocationBuildingLevels_tooltip": "LocationBuildingLevels_tooltip",
    "pp_GoodsScrolledStringPairList": "TooltipScrolledStringPairList",
}
_SHOWN = ("text", "raw_text", "tooltip", "raw_tooltip", "textcontext", "lowpriotextcontext", "datamodel", "value", "progress")
_ACTION = ("onclick", "onrightclick", "on_action", "title", "conditions", "effects", "enabled")
_PROPERTY = re.compile(rf'\b({"|".join((*_SHOWN, *_ACTION, "using"))})[ \t]*=[ \t]*("(?:[^"\\]|\\.)*"|\[[^\]\n]*\]|[\w.]+)')
_TOOLTIP_BLOCK = re.compile(r"\b(\w*[Tt]ooltip\w*)[ \t]*=[ \t]*\{")
_DEFINITION = re.compile(r"(?m)^[ \t]*(?:template|type)[ \t]+(\w+)[ \t]*(?:=[ \t]*\w+[ \t]*)?\{")
_TEXT = re.compile(r'(?m)^[ \t]*([\w.\-]+):\d*[ \t]*"(.*)"')
_TEXT_PART = re.compile(r"\[[^\]]*\]|\$[^$\s]+\$")


def without_comments(text: str) -> str:
    lines = []
    for line in text.splitlines():
        quoted = False
        for i, char in enumerate(line):
            if char == '"':
                quoted = not quoted
            elif char == "#" and not quoted:
                line = line[:i]
                break
        lines.append(line)
    return "\n".join(lines)


def read(path: Path) -> str:
    """The file without comments."""
    return without_comments(path.read_text(encoding="utf-8-sig", errors="replace"))


def shown(text: str) -> Counter[str]:
    """Everything a piece of GUI shows or does, spelled without spaces: ``show``, ``act`` and ``tip`` entries."""
    out: Counter[str] = Counter()
    for key, value in _PROPERTY.findall(text):
        value = re.sub(r"\s+", "", value.strip('"'))
        if not value:
            continue
        if key in _SHOWN:
            out[f"show {value}"] += 1
        elif key in _ACTION:
            out[f"act {value}"] += 1
        elif "tooltip" in value.lower() and "_size" not in value:
            out[f"tip {value}"] += 1
    out.update(f"tip {name}" for name in _TOOLTIP_BLOCK.findall(text))
    return out


def definitions(text: str) -> dict[str, str]:
    """name -> body of every template and type in a GUI file."""
    out = {}
    for m in _DEFINITION.finditer(text):
        depth = 0
        for brace in re.finditer(r"[{}]", text[m.end() - 1:]):
            depth += 1 if brace.group() == "{" else -1
            if not depth:
                out[m.group(1)] = text[m.start():m.end() + brace.start()]
                break
    return out


def removed(vanilla: Counter[str], mod: Counter[str]) -> list[str]:
    return sorted(k if not mod[k] else f"{k} ({n} -> {mod[k]})" for k, n in vanilla.items() if mod[k] < n)


def _gui_files(root: Path) -> dict[str, Path]:
    return {f"{top}/gui/{p.relative_to(root / top / 'gui').as_posix()}": p
            for top in GUI_TOPS for p in sorted((root / top / "gui").rglob("*.gui"))}


def view_pairs(vanilla_game: Path, mod_root: Path) -> Iterator[tuple[str, str, str]]:
    """(view, vanilla text, mod text) of every vanilla file the mod replaces and every template or type it redefines."""
    vanilla, mod = _gui_files(vanilla_game), _gui_files(mod_root)
    bodies: dict[str, str] = {}
    for path in vanilla.values():
        bodies.update(definitions(read(path)))
    for rel, path in mod.items():
        text = read(path)
        if rel in vanilla:
            yield rel, read(vanilla[rel]), text
        for name, body in definitions(text).items():
            if name in COPIES or (rel not in vanilla and name in bodies):
                yield name, bodies[COPIES.get(name, name)], body


def removed_from_views(vanilla_game: Path, mod_root: Path) -> dict[str, list[str]]:
    out = {view: removed(shown(before), shown(after)) for view, before, after in view_pairs(vanilla_game, mod_root)}
    return {view: gone for view, gone in out.items() if gone}


def _texts(folders: list[Path]) -> dict[str, str]:
    return {key: text for folder in folders for path in sorted(folder.rglob("*.yml"))
            for key, text in _TEXT.findall(path.read_text(encoding="utf-8-sig", errors="replace"))}


def removed_from_texts(vanilla_game: Path, mod_root: Path) -> dict[str, list[str]]:
    """Vanilla text key -> the data functions, links and ``$KEY$`` the mod's version no longer has."""
    vanilla = _texts([vanilla_game / top / "localization/english" for top in GUI_TOPS])
    mod = _texts([mod_root / top / "localization/replace/english" for top in GUI_TOPS])
    out = {}
    for key in sorted(vanilla.keys() & mod.keys()):
        ours = {re.sub(r"\s+", "", part) for part in _TEXT_PART.findall(mod[key])}
        gone = sorted({re.sub(r"\s+", "", part) for part in _TEXT_PART.findall(vanilla[key])} - ours)
        if gone:
            out[key] = gone
    return out
