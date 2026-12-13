"""Estate power from production buildings (Jan 2026-12-13; test branch ``estate-copay``).

The estates help pay for the crown's buildings (estate_copay.py); what they get for it is power where the building
stands. Every staffed level of a production building gives ``local_<estate>_estate_power`` to the estate behind its
group (``config/estate_power.toml``): farms and plantations the nobles, shifting to the peasants tier by tier; mines,
forest works and mills the nobles (mills partly the burghers in later tiers); the town crafts and the carriers the
burghers.

- The engine reads the line as a share of the estate's own power in that location (its people there), so it does
  nothing where the estate has nobody. It sits in ``modifier``: an unstaffed level gives nothing.
- Size: ``per_level x workers of the level / the first-tier workers of its pop type``, times the tier's share for the
  estate. A town with twenty staffed workshop levels gives its burghers a tenth more power there.
- A building that already carries a line for an estate keeps it and gets none from here for that estate (the crop
  farms' peasant lines, the fishing villages, the Grange, the Marketplace line ...).
- The groups and each building's pop type come from the co-payment table (``artifacts/data/estate_copay/groups.csv``),
  so this pass runs after estate_copay.apply. A building's tier is its depth in its ``obsolete`` chain.
"""

from __future__ import annotations

import csv
import re
import tomllib
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from prosper_or_perish_constructor import building_footprint as bf

CONFIG = Path("config/estate_power.toml")
GROUPS_CSV = Path("artifacts/data/estate_copay/groups.csv")
TABLE = Path("artifacts/data/estate_power/estate_power.csv")
MARK = "# estate power (config/estate_power.toml)"
STEP = Decimal("0.00001")  # five decimals at most
ESTATES = ("nobles", "clergy", "burghers", "peasants")
_MARKED_RE = re.compile(rf"^[ \t]*local_\w+_estate_power\s*=\s*-?[\d.]+ {re.escape(MARK)}[^\n]*\n", re.MULTILINE)
_HEAD_RE = re.compile(r"^(?P<indent>[ \t]*)modifier\s*=\s*\{", re.MULTILINE)
_OBSOLETE_RE = re.compile(r"^\s*obsolete\s*=\s*([A-Za-z0-9_]+)", re.MULTILINE)


@dataclass(frozen=True)
class Config:
    per_level: Decimal
    reference: dict[str, Decimal]  # pop type -> workers (thousands) of a first-tier level
    tiers: dict[str, tuple[dict[str, Decimal], ...]]  # group -> per tier: estate -> share of the line


@dataclass
class Result:
    written: dict[str, dict[str, str]] = field(default_factory=dict)  # building -> estate -> value
    kept: list[str] = field(default_factory=list)  # "building: estate" lines that were there already
    no_workers: list[str] = field(default_factory=list)
    not_in_mod: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    files_changed: int = 0


def load_config(repo: Path) -> Config:
    data = tomllib.loads((repo / CONFIG).read_text(encoding="utf-8"))
    tiers: dict[str, tuple[dict[str, Decimal], ...]] = {}
    for group, raw in data.get("groups", {}).items():
        steps = tuple({estate: Decimal(str(share)) for estate, share in step.items()} for step in raw["tiers"])
        for step in steps:
            unknown = set(step) - set(ESTATES)
            if unknown or not step or abs(sum(step.values()) - 1) > Decimal("0.001"):
                raise ValueError(f"estate_power group {group}: a tier's shares must name estates and add up to 1 ({step})")
        tiers[group] = steps
    return Config(per_level=Decimal(str(data["settings"]["per_level"])),
                  reference={pop: Decimal(str(value)) for pop, value in data["reference"].items()}, tiers=tiers)


def fmt(number: Decimal) -> str:
    text = format(number.quantize(STEP, rounding=ROUND_HALF_UP).normalize(), "f")
    return "0" if text in {"-0", "0"} else text


def values(config: Config, group: str, pop: str, employment: Decimal, tier: int) -> dict[str, str]:
    """estate -> the line's value for one staffed level."""
    steps = config.tiers[group]
    shares = steps[min(tier, len(steps) - 1)]
    size = config.per_level * employment / config.reference[pop]
    found = {estate: fmt(size * share) for estate, share in shares.items()}
    return {estate: text for estate, text in found.items() if text != "0"}


def _top_modifier(body: str) -> tuple[re.Match[str], int, int] | None:
    tops, pairs = bf._depth_zero_opens(body), bf._brace_pairs(body)
    return next(((m, m.end() - 1, pairs[m.end() - 1]) for m in _HEAD_RE.finditer(body) if m.end() - 1 in tops), None)


def own_lines(body: str) -> set[str]:
    """The estates the block's top-level modifier gives power without this pass."""
    clean = _MARKED_RE.sub("", body)
    found = _top_modifier(clean)
    if found is None:
        return set()
    _match, open_, close = found
    return set(re.findall(r"^[ \t]*local_(\w+)_estate_power\s*=", clean[open_ + 1: close], re.MULTILINE))


def set_lines(body: str, wanted: dict[str, str]) -> str:
    """The block body with this pass's lines replaced by ``wanted`` (estate -> value) in its top-level modifier."""
    body = _MARKED_RE.sub("", body)
    if not wanted:
        return body
    found = _top_modifier(body)
    if found is None:
        indent = bf._body_indent(body)
        inner = "".join(f"{indent}{bf._step(indent)}local_{estate}_estate_power = {value} {MARK}\n" for estate, value in wanted.items())
        head = body.rstrip(" \t")
        return head + ("" if head.endswith("\n") else "\n") + f"{indent}modifier = {{\n{inner}{indent}}}\n"
    match, open_, close = found
    indent = match.group("indent")
    inner = body[open_ + 1: close]
    content = any(line.strip() and not line.strip().startswith("#") for line in inner.splitlines())
    inner_indent = bf._body_indent(inner) if content else indent + bf._step(indent)
    lines = "".join(f"{inner_indent}local_{estate}_estate_power = {value} {MARK}\n" for estate, value in wanted.items())
    start = body.rfind("\n", 0, close) + 1
    if not body[start:close].strip():  # the closing brace on its own line: the new lines go just above it
        return body[:start] + lines + body[start:]
    return body[:close] + "\n" + lines + indent + body[close:]


def _workers(body: str) -> Decimal | None:
    match = bf._EMPLOYMENT_RE.search(bf._depth_zero_text(body))
    try:
        return Decimal(match.group("value")) if match else None
    except ArithmeticError:
        return None


def _tier(name: str, obsolete: dict[str, list[str]], seen: frozenset[str] = frozenset()) -> int:
    olds = [old for old in obsolete.get(name, []) if old not in seen]
    return 1 + max(_tier(old, obsolete, seen | {name}) for old in olds) if olds else 0


def apply(repo: Path, mod_root: Path, vanilla_root: Path, write: bool = True) -> Result:
    config = load_config(repo)
    owners = bf.owner_blocks(mod_root, vanilla_root)
    texts: dict[Path, str] = {}

    def body_of(block: bf.Block) -> str:
        text = texts.setdefault(block.path, bf._read(block.path))
        return text[block.open + 1: block.close]

    obsolete = {name: _OBSOLETE_RE.findall(body_of(block)) for name, block in owners.items()}
    with (repo / GROUPS_CSV).open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    result = Result()
    edits: dict[Path, list[tuple[bf.Block, dict[str, str]]]] = {}
    table = []
    for row in sorted(rows, key=lambda item: item["building"]):
        name, group, pop = row["building"], row["group"], row["pop"]
        if group not in config.tiers:
            continue
        block = owners.get(name)
        if block is None:
            result.not_in_mod.append(name)
            continue
        if pop not in config.reference:
            result.problems.append(f"{name}: no reference workers for pop type {pop}")
            continue
        body = body_of(block)
        workers = _workers(body)
        if not workers or workers <= 0:
            result.no_workers.append(name)
            edits.setdefault(block.path, []).append((block, {}))
            continue
        tier = _tier(name, obsolete)
        wanted = values(config, group, pop, workers, tier)
        there = own_lines(body)
        for estate in sorted(set(wanted) & there):
            result.kept.append(f"{name}: {estate}")
            del wanted[estate]
        edits.setdefault(block.path, []).append((block, wanted))
        if wanted:
            result.written[name] = wanted
        table.append((name, group, pop, format(workers.normalize(), "f"), tier, wanted))
    for path, items in edits.items():
        before = texts[path]
        text = before
        for block, wanted in sorted(items, key=lambda item: -item[0].open):  # from the end: offsets stay valid
            text = text[: block.open + 1] + set_lines(text[block.open + 1: block.close], wanted) + text[block.close:]
        if text != before:
            result.files_changed += 1
            if write:
                path.write_text(text, encoding="utf-8-sig", newline="\n")
    if write:
        out = repo / TABLE
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("building,group,pop,workers,tier," + ",".join(ESTATES) + "\n" + "".join(
            f"{name},{group},{pop},{workers},{tier}," + ",".join(wanted.get(estate, "") for estate in ESTATES) + "\n"
            for name, group, pop, workers, tier, wanted in table), encoding="utf-8")
    return result


def summary(result: Result) -> str:
    per_estate = {estate: sum(estate in wanted for wanted in result.written.values()) for estate in ESTATES}
    parts = ", ".join(f"{estate} {count}" for estate, count in per_estate.items() if count)
    return (f"Estate power (config/estate_power.toml): {len(result.written)} production buildings give power per staffed level "
            f"({parts}); {len(result.kept)} lines of their own kept; {len(result.no_workers)} without workers; "
            f"{len(result.not_in_mod)} not in a mod block ({result.files_changed} files changed).")
