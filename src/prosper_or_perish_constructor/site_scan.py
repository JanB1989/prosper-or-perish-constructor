"""The AI looks at every site of a rated building (2026-12-22, Jan: the AI should spend its building gold better).

Once a year the builder walks, for every building type and every market a country has land in, that market's sites in
location order until one scores above zero, and only then rates the market's sites for its list. Unless the type is
``important_for_AI``, the walk ENDS at the first site with a negative score and the whole market is dropped for the year:
whether the good sites behind it are ever seen depends on the order of the location ids. The flag has no other effect
(docs/ai_building_rulebook.md 2.5d). So every building that carries a payback term (payback_weight.py) gets it.

Runs right after construct_weight.write, on the block that holds the building's weight.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from prosper_or_perish_constructor import construct_weight as cw
from prosper_or_perish_constructor import script_text as st

FLAG = "important_for_AI"


def apply(mod_root: Path, vanilla_root: Path, buildings: Iterable[str], write: bool = True) -> tuple[int, int]:
    """(buildings with the flag, files changed)."""
    texts = {path: st.read(path) for path in sorted((mod_root / cw.BUILDING_TYPES).glob("*.txt"))}
    chains = cw.chains(mod_root, vanilla_root, texts)
    edits: dict[Path, list[tuple[int, int, str]]] = {}
    flagged = 0
    for building in sorted(set(buildings)):
        blocks = [block for block in chains.get(building, []) if block.from_mod]
        if not blocks:
            continue
        flagged += 1
        have = [(block, child) for block in blocks for child in block.node.children or [] if child.key == FLAG]
        if have:
            for block, child in have:
                if child.value != "yes":
                    text = texts[block.path]
                    at = text.index(child.value, text.index("=", child.start))
                    edits.setdefault(block.path, []).append((at, at + len(child.value), "yes"))
            continue
        block = blocks[-1]
        text = texts[block.path]
        newline = "\r\n" if "\r\n" in text else "\n"
        first = (block.node.children or [None])[0]
        indent = st.indent_at(text, first.start) if first is not None else "\t"
        at = block.node.open + 1
        edits.setdefault(block.path, []).append((at, at, f"{newline}{indent}{FLAG} = yes"))
    changed = 0
    for path, items in edits.items():
        text = texts[path]
        for start, end, new in sorted(items, reverse=True):
            text = text[:start] + new + text[end:]
        changed += 1
        if write:
            st.write(path, text)
    return flagged, changed
