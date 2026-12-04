"""Level scaling (2026-12-04, Jan): what stacking levels of one producer in one location does to its own good.

The game's flat stacking bonus (``NEconomy.PRODUCTION_EFFIENCY_BONUS_PER_LEVEL``, +1.2 % production efficiency per level of
every building) is 0. Instead every producer gets its own effect from ``config/level_scaling.toml``: each staffed level adds
``local_<main good>_output_modifier = score x scale`` to its location, the scale of the good's group (``[groups.<name>]``):
``positive`` for a positive score (a place gets better at the good the more it makes there: skills, suppliers, specialised
labour), ``negative`` for a negative one (depletion, deeper shafts, forest cut back, poorer land, thinned stocks). The
groups are sized by how deep the stacks of their goods get (``deep_stack`` / ``max_stack``, the 90th / 99th percentile of
levels per location in a run), and ``negative`` stays at or below ``MAX_LAST_LEVEL_LOSS / max_stack`` so an extra level never
lowers what the stack makes. The scores are normalised to -1..+1 across all goods (+1 = the strongest agglomeration of the
period, -1 = the strongest depletion) from one research note per good in ``pp_workspace/level_scaling/research``.

Finalize pass over the compiled buildings: in the block that owns the building (building_footprint.owner_blocks) every
``local_<main good>_output_modifier`` line of the top-level ``modifier`` and ``raw_modifier`` blocks goes, and the scaled
line is appended to the top-level ``modifier`` (scaled by staffed levels; created if absent). On a later run the marked
line keeps its place (the job room line stays first, passes that append later stay after it). The line hits every
maker of that good in the location, the location's RGO of it included (an output modifier is per good, no modifier type
scales one building type). Buildings in ``keep`` are left alone (one-level specials whose own-good line is a flat bonus).
The main good is market_short_weight.main_good (the Market leg's good, else the largest output by value).
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from prosper_or_perish_constructor import building_footprint as bf
from prosper_or_perish_constructor import market_short_weight

CONFIG = Path("config/level_scaling.toml")
MARK = "# level scaling (config/level_scaling.toml)"
STEP = Decimal("0.00001")  # five decimals at most
# a stack's last level adds (b + 2 k L) of a fresh level (b = the other output modifiers): with b down to 0.8 and the last
# level still adding a quarter, |k| x max_stack may be at most (0.8 - 0.25) / 2
MAX_LAST_LEVEL_LOSS = Decimal("0.3")
MAX_GAIN_PER_LEVEL = Decimal("0.03")


@dataclass(frozen=True)
class Entry:
    good: str
    score: Decimal  # normalised, -1..+1
    raw: Decimal  # the research score on the shared anchors, before normalising
    confidence: str


@dataclass(frozen=True)
class Group:
    negative: Decimal  # per staffed level at score -1
    positive: Decimal  # per staffed level at score +1
    deep_stack: int  # 90th percentile of a good's levels per location in the group (run)
    max_stack: int  # 99th percentile
    goods: tuple[str, ...]


@dataclass(frozen=True)
class Config:
    groups: dict[str, Group]
    keep: frozenset[str]
    buildings: dict[str, Entry]

    @property
    def group_of(self) -> dict[str, str]:
        return {good: name for name, group in self.groups.items() for good in group.goods}


@dataclass
class Result:
    written: dict[str, str] = field(default_factory=dict)  # building -> value written
    zero: list[str] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # producers without an entry
    unknown: list[str] = field(default_factory=list)  # entries that are no producer
    wrong_good: list[str] = field(default_factory=list)
    not_in_mod: list[str] = field(default_factory=list)
    files_changed: int = 0

    @property
    def problems(self) -> list[str]:
        return ([f"no entry: {b}" for b in self.missing] + [f"not a producer: {b}" for b in self.unknown]
                + self.wrong_good + [f"no mod block: {b}" for b in self.not_in_mod])


def load_config(repo: Path) -> Config:
    raw = tomllib.loads((Path(repo) / CONFIG).read_text(encoding="utf-8-sig"))
    groups = {name: Group(Decimal(str(g["negative"])), Decimal(str(g["positive"])), int(g["deep_stack"]), int(g["max_stack"]),
                          tuple(g["goods"])) for name, g in raw["groups"].items()}
    buildings = {}
    for name, entry in raw.get("buildings", {}).items():
        score = Decimal(str(entry["score"]))
        if not Decimal(-1) <= score <= Decimal(1):
            raise ValueError(f"{CONFIG}: {name} score {score} outside -1..1")
        buildings[name] = Entry(str(entry["good"]), score, Decimal(str(entry.get("raw", entry["score"]))),
                                str(entry.get("confidence", "")))
    return Config(groups, frozenset(raw.get("keep", {}).get("buildings", [])), buildings)


def value(entry: Entry, config: Config) -> Decimal:
    """The per-staffed-level output modifier for this entry, five decimals."""
    group = config.groups[config.group_of[entry.good]]
    factor = group.positive if entry.score > 0 else group.negative
    return (entry.score * factor).quantize(STEP, rounding=ROUND_HALF_UP)


def fmt(number: Decimal) -> str:
    text = format(number.normalize(), "f")
    return "0" if text in {"-0", "0"} else text


def set_line(body: str, good: str, number: str) -> str:
    """The owner block body with every own-good output line of its top-level modifier / raw_modifier removed and, unless
    the value is 0, the level-scaling line first in its top-level modifier. The same again on a second run."""
    line_re = re.compile(rf"^[ \t]*local_{good}_output_modifier\s*=\s*-?[\d.]+[^\n]*\n?", re.MULTILINE)
    mark_re = re.compile(rf"^(?P<indent>[ \t]*)local_{good}_output_modifier\s*=\s*-?[\d.]+ {re.escape(MARK)}[^\n]*$", re.MULTILINE)
    head_re = re.compile(r"^(?P<indent>[ \t]*)(?P<key>raw_modifier|modifier)\s*=\s*\{", re.MULTILINE)

    def top_blocks(text: str) -> list[tuple[re.Match[str], int, int]]:
        tops, pairs = bf._depth_zero_opens(text), bf._brace_pairs(text)
        return [(m, m.end() - 1, pairs[m.end() - 1]) for m in head_re.finditer(text) if m.end() - 1 in tops]

    # our line where it stands keeps its place (other passes put their lines first or append after it)
    marked = None
    if number != "0":
        for match, open_, close in top_blocks(body):
            found = mark_re.search(body, open_ + 1, close) if match.group("key") == "modifier" else None
            if found:
                marked = found
                body = body[: found.start()] + f"{found.group('indent')}local_{good}_output_modifier = {number} {MARK}" + body[found.end():]
                break
    keep = marked.start() if marked else -1
    for match, open_, close in sorted(top_blocks(body), key=lambda item: -item[1]):
        inner = body[open_ + 1: close]
        inner = line_re.sub(lambda m: m.group(0) if open_ + 1 + m.start() == keep else "", inner)
        body = body[: open_ + 1] + inner + body[close:]
    if number == "0" or marked:
        return body
    modifier = next(((m, o, c) for m, o, c in top_blocks(body) if m.group("key") == "modifier"), None)
    if modifier is None:
        indent = bf._body_indent(body)
        block = f"{indent}modifier = {{\n{indent}{bf._step(indent)}local_{good}_output_modifier = {number} {MARK}\n{indent}}}\n"
        head = body.rstrip(" \t")
        return head + ("" if head.endswith("\n") else "\n") + block
    match, open_, close = modifier
    indent = match.group("indent")
    inner = body[open_ + 1: close]
    content = any(line.strip() and not line.strip().startswith("#") for line in inner.splitlines())
    inner_indent = bf._body_indent(inner) if content else indent + bf._step(indent)
    line = f"{inner_indent}local_{good}_output_modifier = {number} {MARK}\n"
    start = body.rfind("\n", 0, close) + 1
    if not body[start:close].strip():  # the closing brace on its own line: the new line goes just above it
        return body[:start] + line + body[start:]
    return body[:close] + "\n" + line + indent + body[close:]


def apply(repo: Path, project: Path, mod_root: Path, vanilla_root: Path, write: bool = True) -> Result:
    config = load_config(repo)
    main = market_short_weight.apply(project, mod_root, vanilla_root, write=False).main_good
    owners = bf.owner_blocks(mod_root, vanilla_root)
    result = Result()
    result.unknown = sorted(set(config.buildings) - set(main) - config.keep)
    edits: dict[Path, list[tuple[bf.Block, str, str]]] = {}
    for name, good in sorted(main.items()):
        if name in config.keep:
            result.kept.append(name)
            continue
        entry = config.buildings.get(name)
        if entry is None:
            result.missing.append(name)
            continue
        if entry.good != good:
            result.wrong_good.append(f"{name}: config good {entry.good}, main good {good}")
            continue
        if good not in config.group_of:
            result.wrong_good.append(f"{name}: good {good} is in no group")
            continue
        block = owners.get(name)
        if block is None:
            result.not_in_mod.append(name)
            continue
        number = fmt(value(entry, config))
        edits.setdefault(block.path, []).append((block, good, number))
        if number == "0":
            result.zero.append(name)
        else:
            result.written[name] = number
    for path, items in edits.items():
        before = bf._read(path)
        text = before
        for block, good, number in sorted(items, key=lambda item: -item[0].open):  # from the end: offsets stay valid
            text = text[: block.open + 1] + set_line(text[block.open + 1: block.close], good, number) + text[block.close:]
        if text != before:
            result.files_changed += 1
            if write:
                path.write_text(text, encoding="utf-8-sig", newline="\n")
    return result
