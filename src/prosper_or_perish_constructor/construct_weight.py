"""The one writer of ``ai_construct_weight`` in the finalize step (2026-12-14, Jan: one responsibility, no stacked writers).

The render writes each building's weight from its blueprint. A finalize pass that wants the AI to weigh a building
further never touches the building text: it hands a term (the name of one script value) to the ``Ledger``, and
``write`` puts every term into the building's weight once. Before writing it checks that no pass changed a weight
since the render; after writing it reads every building back. Any break of the rules stops the build with the
buildings named, so a doubled, lost or misplaced term can no longer go unnoticed.

Rules
- Each source (``SOURCES``) gives a building at most one term, and its terms carry the source's own prefix.
- The terms come last, in ``SOURCES`` order, after everything the render wrote, but before a veto: a top-level ``if``
  in the weight that multiplies by 0 (the farms' "no hands" rule) has to zero the terms too.
- The weight that counts is the last ``ai_construct_weight`` of the building in load order. In a mod block the terms
  go into it; vanilla's is copied into the building's last mod block with the terms; a building with no weight gets
  ``value = 0`` and its terms in its last mod block; a building with no mod block gets none (``Result.skipped``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from prosper_or_perish_constructor import script_text as st

BUILDING_TYPES = Path("in_game/common/building_types")
WEIGHT = "ai_construct_weight"

# source -> the prefixes of the script values it may add; terms are written in this order
SOURCES: dict[str, tuple[str, ...]] = {
    "estate_copay": ("pp_pb_", "pp_cg_weight_"),   # estate_copay.py: the payback term (payback_weight.py)
    "market_short": ("pp_market_short_",),          # market_short_weight.py
    "workshop_hands": ("pp_wh_stop_",),             # workshop_hands.py: the stop at places that stay empty
}
_ALL_PREFIXES = tuple(prefix for prefixes in SOURCES.values() for prefix in prefixes)


class WeightError(RuntimeError):
    """A rule of the one writer is broken; the message names every building."""


def source_of(value: str) -> str | None:
    return next((source for source, prefixes in SOURCES.items() if value.startswith(prefixes)), None)


class Ledger:
    """building -> source -> the one script value that source adds to the building's weight."""

    def __init__(self) -> None:
        self.terms: dict[str, dict[str, str]] = {}

    def add(self, building: str, source: str, value: str) -> None:
        if source not in SOURCES:
            raise WeightError(f"unknown weight source {source!r}; add it to construct_weight.SOURCES")
        if not value.startswith(SOURCES[source]):
            raise WeightError(f"{building}: {source} term {value} does not start with {' or '.join(SOURCES[source])}")
        have = self.terms.setdefault(building, {})
        if source in have:
            raise WeightError(f"{building}: {source} gives a second term ({have[source]}, then {value})")
        have[source] = value

    def values(self, building: str) -> list[str]:
        have = self.terms.get(building, {})
        return [have[source] for source in SOURCES if source in have]


@dataclass
class Result:
    written: dict[str, list[str]] = field(default_factory=dict)            # source -> buildings
    skipped: dict[str, dict[str, str]] = field(default_factory=dict)       # source -> building -> why
    new_blocks: int = 0
    vanilla_copies: list[str] = field(default_factory=list)
    files_changed: int = 0

    def written_for(self, source: str) -> set[str]:
        return set(self.written.get(source, ()))


# ---------------------------------------------------------------- the building index


@dataclass
class _Block:
    path: Path
    from_mod: bool
    node: st.Node

    def weights(self) -> list[st.Node]:
        return [child for child in self.node.children or [] if child.key == WEIGHT and child.children is not None]


def chains(mod_root: Path, vanilla_root: Path, texts: dict[Path, str]) -> dict[str, list[_Block]]:
    """building -> its blocks in load order that count: the last definition and every inject after it."""
    found: dict[str, list[_Block]] = {}
    for path, from_mod in st.load_order(BUILDING_TYPES, mod_root, vanilla_root):
        text = texts[path] if path in texts else st.read(path)
        for node in st.parse(text):
            if node.children is None or not node.key:
                continue
            mode, name = st.split_key(node.key)
            block = _Block(path, from_mod, node)
            if mode in st.INJECT_MODES:
                if name in found:
                    found[name].append(block)
                elif mode == "INJECT_OR_CREATE":
                    found[name] = [block]
            else:
                found[name] = [block]
    return found


def _veto(weight: st.Node) -> st.Node | None:
    """The first top-level ``if`` that multiplies the weight by 0: the terms go before it."""
    for child in weight.children or []:
        if child.key == "if" and any(c.key == "multiply" and c.value == "0" for c in child.children or []):
            return child
    return None


def _terms_in(weight: st.Node) -> list[tuple[str, int]]:
    """(value, offset) of every ``add = <finalize term>`` at the top level of a weight."""
    return [(child.value, child.start) for child in weight.children or []
            if child.key == "add" and child.value and child.value.startswith(_ALL_PREFIXES)]


# ---------------------------------------------------------------- writing


def _newline(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _inner_indent(text: str, node: st.Node) -> str:
    """The indent of the block's lines: its last child's that starts a line, else one tab more than the block's own."""
    for child in reversed(node.children or []):
        if not text[st.line_start(text, child.start): child.start].strip():
            return st.indent_at(text, child.start)
    return st.indent_at(text, node.start) + "\t"


def _comment_lines_above(text: str, start: int) -> int:
    """Moves a line start up over the comment lines right above it (a veto's own comment stays with it)."""
    while start > 0:
        above = st.line_start(text, start - 1)
        if not text[above:start].strip().startswith("#"):
            return start
        start = above
    return start


def _insert_terms(text: str, weight: st.Node, values: list[str]) -> tuple[int, str]:
    veto = _veto(weight)
    anchor = veto.start if veto is not None else weight.body_end
    start = st.line_start(text, anchor)
    if text[start:anchor].strip():  # the anchor shares its line (a one-line weight): the terms go inline
        lead = "" if text[anchor - 1] in " \t" else " "
        return anchor, lead + " ".join(f"add = {value}" for value in values) + " "
    if veto is not None:
        start = _comment_lines_above(text, start)
    indent = _inner_indent(text, weight)
    newline = _newline(text)
    return start, "".join(f"{indent}add = {value}{newline}" for value in values)


def _new_weight(text: str, block: st.Node, body: str, values: list[str]) -> tuple[int, str]:
    """A whole weight block as the last line(s) of ``block``: ``body`` (the weight's own lines) and the terms."""
    newline = _newline(text)
    indent = _inner_indent(text, block)
    step = "    " if indent and "\t" not in indent else "\t"
    lines = [f"{indent}{WEIGHT} = {{"]
    lines += [f"{indent}{step}{line.strip()}" for line in body.splitlines() if line.strip()]
    lines += [f"{indent}{step}add = {value}" for value in values]
    lines.append(f"{indent}}}")
    rendered = newline.join(lines) + newline
    start = st.line_start(text, block.body_end)
    if text[start: block.body_end].strip():  # the block's "}" shares its line
        return block.body_end, newline + rendered
    return start, rendered


def _target(chain: list[_Block]) -> tuple[_Block, st.Node | None, _Block | None] | str:
    """(block to write into, its weight to extend or None, the block whose weight is copied or None), or why not."""
    with_weight = [(block, weight) for block in chain for weight in block.weights()]
    mod_blocks = [block for block in chain if block.from_mod]
    if with_weight and with_weight[-1][0].from_mod:
        return with_weight[-1][0], with_weight[-1][1], None
    if not mod_blocks:
        return "the mod has no block of it"
    return mod_blocks[-1], None, (with_weight[-1][0] if with_weight else None)


def _mod_texts(mod_root: Path) -> dict[Path, str]:
    return {path: st.read(path) for path in sorted((mod_root / BUILDING_TYPES).glob("*.txt"))}


def write(mod_root: Path, vanilla_root: Path, ledger: Ledger, render_store: Path | None = None) -> Result:
    """Writes every term of the ledger, once. ``render_store`` (render_snapshot.store_dir): the weights must be the
    render's when this starts. Raises WeightError on any broken rule, before and after writing."""
    texts = _mod_texts(mod_root)
    problems = changed_since_render(mod_root, texts, render_store) if render_store is not None else []
    problems += [f"{where}: {value} is already there before the writer ran (written by another pass)"
                 for where, value in _stray_terms(texts)]
    if problems:
        raise WeightError("ai_construct_weight was changed outside construct_weight.py:\n" + _listing(problems))
    index = chains(mod_root, vanilla_root, texts)
    result = Result()
    edits: dict[Path, list[tuple[int, str]]] = {}
    for building in sorted(ledger.terms):
        values = ledger.values(building)
        sources = [source_of(value) for value in values]
        chain = index.get(building)
        if chain is None:
            problems.append(f"{building}: no such building (terms {', '.join(values)})")
            continue
        target = _target(chain)
        if isinstance(target, str):
            for source in sources:
                result.skipped.setdefault(source, {})[building] = target
            continue
        block, weight, copied = target
        text = texts[block.path]
        if weight is not None:
            edits.setdefault(block.path, []).append(_insert_terms(text, weight, values))
        else:
            body = "value = 0"
            if copied is not None:
                source_text = texts.get(copied.path) or st.read(copied.path)
                last = copied.weights()[-1]
                body = source_text[last.open + 1: last.body_end]
                result.vanilla_copies.append(building)
            else:
                result.new_blocks += 1
            edits.setdefault(block.path, []).append(_new_weight(text, block.node, body, values))
        for source in sources:
            result.written.setdefault(source, []).append(building)
    if problems:
        raise WeightError("weight terms for unknown buildings:\n" + _listing(problems))
    for path, items in edits.items():
        text = texts[path]
        for offset, insert in sorted(items, key=lambda item: -item[0]):
            text = text[:offset] + insert + text[offset:]
        if text != texts[path]:
            texts[path] = text
            st.write(path, text)
            result.files_changed += 1
    after = check(mod_root, vanilla_root, texts, expected={name: ledger.values(name) for name in ledger.terms},
                  skipped={name for names in result.skipped.values() for name in names})
    if after:
        raise WeightError("ai_construct_weight is wrong after writing:\n" + _listing(after))
    return result


# ---------------------------------------------------------------- the checks


def check(mod_root: Path, vanilla_root: Path, texts: dict[Path, str] | None = None,
          expected: dict[str, list[str]] | None = None, skipped: set[str] = frozenset()) -> list[str]:
    """Every rule, read from the mod: one weight per block, each term once, at most one per source, in SOURCES order,
    before any veto, and (``expected``) exactly the ledger's terms in the weight that counts."""
    texts = _mod_texts(mod_root) if texts is None else texts
    problems: list[str] = []
    for building, chain in sorted(chains(mod_root, vanilla_root, texts).items()):
        for block in chain:
            if block.from_mod and len(block.weights()) > 1:
                problems.append(f"{building}: {len(block.weights())} {WEIGHT} blocks in {block.path.name}")
        weights = [weight for block in chain for weight in block.weights()]
        found = _terms_in(weights[-1]) if weights else []
        values = [value for value, _ in found]
        if len(values) != len(set(values)):
            problems.append(f"{building}: a term stands twice ({', '.join(values)})")
        sources = [source_of(value) for value in values]
        if len(sources) != len(set(sources)):
            problems.append(f"{building}: one source gives two terms ({', '.join(values)})")
        if sources != [source for source in SOURCES if source in sources]:
            problems.append(f"{building}: terms out of order ({', '.join(values)})")
        veto = _veto(weights[-1]) if weights else None
        if veto is not None and any(offset > veto.start for _, offset in found):
            problems.append(f"{building}: a term stands after the veto ({', '.join(values)})")
        for earlier in weights[:-1]:
            if _terms_in(earlier):
                problems.append(f"{building}: a term in a weight that does not count")
        if expected is not None and building not in skipped and values != expected.get(building, []):
            problems.append(f"{building}: terms {values or 'none'}, the ledger has {expected.get(building) or 'none'}")
    return problems


def _weights_of(text: str) -> list[tuple[str, tuple[str, ...]]]:
    """(building block key, the weight's tokens) of every top-level weight in a file, in order."""
    out = []
    for node in st.parse(text):
        for child in node.children or []:
            if child.key == WEIGHT and child.children is not None:
                out.append((node.key, tuple(value for _k, value, _o in st.tokens(text[child.open: child.body_end + 1]))))
    return out


def changed_since_render(mod_root: Path, texts: dict[Path, str], render_store: Path) -> list[str]:
    """Building files the render recorded whose weights are no longer the render's: a pass wrote into a weight."""
    from prosper_or_perish_constructor import render_snapshot

    problems = []
    for relative in render_snapshot.kept(render_store):
        path = mod_root / relative
        if path not in texts or not (render_store / relative).is_file():
            continue
        if _weights_of(texts[path]) != _weights_of(st.read(render_store / relative)):
            mine, theirs = dict(_weights_of(texts[path])), dict(_weights_of(st.read(render_store / relative)))
            names = sorted(key for key in mine.keys() | theirs.keys() if mine.get(key) != theirs.get(key))
            problems.append(f"{path.name}: {', '.join(names) or 'weight order'}")
    return problems


def weights_now(mod_root: Path) -> dict[str, list[tuple[str, tuple[str, ...]]]]:
    """file name -> its weights (``_weights_of``): taken right after ``write``, compared at the end of finalize."""
    return {path.name: _weights_of(text) for path, text in _mod_texts(mod_root).items()}


def changed_since(mod_root: Path, before: dict[str, list[tuple[str, tuple[str, ...]]]]) -> list[str]:
    """Files whose weights a pass after the writer changed (or that gained a weight)."""
    now = weights_now(mod_root)
    return sorted(name for name in before.keys() | now.keys() if before.get(name, []) != now.get(name, []))


def _stray_terms(texts: dict[Path, str]) -> list[tuple[str, str]]:
    found = []
    for path, text in texts.items():
        for node in st.parse(text):
            for child in node.children or []:
                if child.key == WEIGHT and child.children is not None:
                    found += [(f"{path.name} {node.key}", value) for value, _ in _terms_in(child)]
    return found


def _listing(problems: list[str], most: int = 40) -> str:
    shown = "\n".join(f"- {problem}" for problem in problems[:most])
    return shown + (f"\n- ... and {len(problems) - most} more" if len(problems) > most else "")


def summary(result: Result) -> str:
    written = ", ".join(f"{source} {len(names)}" for source, names in result.written.items())
    skipped = sum(len(names) for names in result.skipped.values())
    return (f"AI weights (one writer): terms written {written or 'none'}; {result.new_blocks} new weight blocks, "
            f"{len(result.vanilla_copies)} vanilla weights copied into mod blocks, {skipped} buildings without a mod block "
            f"skipped; {result.files_changed} files changed; checked after writing.")
