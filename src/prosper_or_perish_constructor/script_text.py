"""Paradox script text read with offsets, so a pass can find a block and a writer can insert into it.

``parse`` gives the tree of a file with, for every node, where its line starts in the text (``start``, the key) and,
for a block, where its ``{`` and ``}`` are (``open``, ``body_end``). Comments are skipped, quoted words are one word.
Shared by the short-market term (market_short_weight.py) and the one writer of AI weights (construct_weight.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from prosper_or_perish_constructor.building_footprint import vanilla_files

PREFIX = re.compile(r"^(REPLACE|INJECT|TRY_INJECT|TRY_REPLACE|REPLACE_OR_CREATE|INJECT_OR_CREATE):(.+)$")
INJECT_MODES = frozenset({"INJECT", "TRY_INJECT", "INJECT_OR_CREATE"})
_OPS = ("?=", "<=", ">=", "!=", "==", "=", "<", ">")


@dataclass
class Node:
    key: str
    value: str | None
    children: list["Node"] | None
    body_end: int = -1  # offset of the block's "}"
    start: int = -1     # offset of the node's first token (its key, or the "{" of a keyless block)
    open: int = -1      # offset of the block's "{"

    def get(self, key: str) -> "Node | None":
        return next((child for child in self.children or [] if child.key == key), None)


def tokens(text: str) -> list[tuple[str, str, int]]:
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n﻿":
            i += 1
        elif c == "#":
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == '"':
            j = text.find('"', i + 1)
            j = n - 1 if j < 0 else j
            out.append(("word", text[i: j + 1], i))
            i = j + 1
        elif c in "{}":
            out.append((c, c, i))
            i += 1
        elif text.startswith(_OPS, i):
            op = next(op for op in _OPS if text.startswith(op, i))
            out.append(("op", op, i))
            i += len(op)
        else:
            j = i
            while j < n and text[j] not in " \t\r\n{}=<>!?#\"":
                j += 1
            j = max(j, i + 1)  # a lone ! or ?
            out.append(("word", text[i:j], i))
            i = j
    return out


def parse(text: str) -> list[Node]:
    toks = tokens(text)
    pos = 0

    def block(nested: bool) -> list[Node]:
        nonlocal pos
        nodes: list[Node] = []
        while pos < len(toks):
            kind, value, offset = toks[pos]
            if kind == "}":
                if nested:
                    return nodes
                pos += 1
                continue
            pos += 1
            if kind == "{":
                children = block(True)
                end = toks[pos][2] if pos < len(toks) else len(text)
                pos += 1
                nodes.append(Node("", None, children, end, offset, offset))
            elif pos < len(toks) and toks[pos][0] == "op":
                pos += 1
                if pos < len(toks) and toks[pos][0] == "{":
                    brace = toks[pos][2]
                    pos += 1
                    children = block(True)
                    end = toks[pos][2] if pos < len(toks) else len(text)
                    pos += 1
                    nodes.append(Node(value, None, children, end, offset, brace))
                elif pos < len(toks):
                    nodes.append(Node(value, toks[pos][1], None, -1, offset))
                    pos += 1
            else:
                nodes.append(Node(value, None, None, -1, offset))
        return nodes

    return block(False)


def read(path: Path) -> str:
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def load_order(relative: Path, mod_root: Path, vanilla_root: Path) -> list[tuple[Path, bool]]:
    """(path, from the mod) in the game's order: one list by file name, a mod file shadowing vanilla's of the same name."""
    files = {path.name: (path, False) for path in vanilla_files(vanilla_root, relative) if path.name != "readme.txt"}
    files |= {path.name: (path, True) for path in (mod_root / relative).glob("*.txt")}
    return [files[name] for name in sorted(files)]


def split_key(key: str) -> tuple[str, str]:
    """``INJECT:x`` -> ("INJECT", "x"); a plain key -> ("", key)."""
    match = PREFIX.match(key)
    return (match.group(1), match.group(2)) if match else ("", key)


def line_start(text: str, offset: int) -> int:
    return text.rfind("\n", 0, offset) + 1


def indent_at(text: str, offset: int) -> str:
    """The whitespace a line starts with."""
    start = line_start(text, offset)
    end = start
    while end < len(text) and text[end] in " \t":
        end += 1
    return text[start:end]
