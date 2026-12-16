"""Building shutdown: which buildings may be closed.

The AI closes buildings without goods output (temples, libraries, universities, marketplaces, docks, ...) when its
building maintenance passes AI_ALLOWED_BUILDING_MAINTENANCE x AI_BUILDING_MAINTENANCE_LEEWAY of its income and reopens
them later, so they flipped open and closed many times a game (docs/ai_building_rulebook.md, "Maintenance budget").
``[building_shutdown.classes]`` in constructor.toml maps every footprint class (the blueprint's ``footprint:``) to
``"never"`` or ``"keep"``; a blueprint may override its class with a top-level ``shutdown: never | keep``.

``ppc build`` and ``ppc sync`` write ``can_close = no`` (the player) and ``ai_forbid_shutdown = yes`` (the AI's
maintenance and profit closing) into the block that owns each "never" building in the compiled mod, like the footprint
step. The lines carry a marker comment, so a building switched back to "keep" loses them again.

Buildings with a goods output (2026-11-27, Jan: nobody closes a production building; a closed building keeps its jobs
in its class's equilibrium and applies none of its own lines): every producer gets ``can_close = no``
and nothing else, whatever its class says and whatever its definition says (an explicit ``can_close = yes`` is
replaced). ``can_close`` is the engine's last check for the player's button and the AI's close alike, so nobody closes
it; without ``ai_forbid_shutdown`` the building stays in the AI's close / subsidy pass, so the AI still subsidises it
(read in the 1.4.9 code, not tested in game). A producer that loses money lays workers off instead. A blueprint's
``shutdown: keep`` leaves a producer closable.

Estates build no production building (2026-12-09, Jan: keep the estates' gold, they build senseless producers): every
producer also gets ``forbidden_for_estates = yes`` (its own line, whatever it says, is replaced), except the buildings in
``ESTATES_MAY_BUILD`` and estate-only buildings (a top-level ``estate =``, which nobody else may build). Non-producers
(schools, temples, kitchens without a goods output) keep their own flag.

Estates build nothing the crown can build (2026-12-16, Jan: an estate picks a building type at random and never reads
``ai_construct_weight``; in runs 589c5242 / a3a021fe 79-92 % of their Granary orders went where capacity already held
24 months of eating, and Granaries and Village Schools were two thirds of their building gold): after the passes above,
``ban_estates`` gives EVERY building type of vanilla, its DLC folders and the mod ``forbidden_for_estates = yes``, in
the mod's owning block or, for a building the mod does not touch, by an inject in ``ESTATE_BAN_FILE``. Only
estate-only buildings (a top-level ``estate =``: mansions, noble courts, shrines, ...) and ``ESTATES_MAY_BUILD`` stay
open. The estates still pay their share of the crown's constructions (estate_copay.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import tomllib

from prosper_or_perish_constructor import yaml_io
from prosper_or_perish_constructor.building_footprint import (
    BLUEPRINT_ROOT_RELATIVE,
    _brace_pairs,
    _depth_zero_text,
    _read,
    blocks,
    owner_blocks,
    vanilla_definitions,
    vanilla_files,
)

CONFIG_SECTION = "building_shutdown"
NEVER, KEEP = "never", "keep"
MARKER = "# building_shutdown"
FLAGS = (("can_close", "no"), ("ai_forbid_shutdown", "yes"))
PRODUCER_FLAGS = (("can_close", "no"), ("forbidden_for_estates", "yes"))
# producers estates may still build (2026-12-09, Jan: the alms kitchen being designed is the one exception)
ESTATES_MAY_BUILD = frozenset({"pp_alms_kitchen"})
_ESTATE_ONLY_RE = re.compile(r"^[ \t]*estate\s*=\s*\w+", re.MULTILINE)
PRODUCTION_METHOD_DIRS = (Path("in_game/common/production_methods"),)
_INJECT = {"INJECT", "TRY_INJECT", "INJECT_OR_CREATE"}
ESTATE_BAN_FILE = Path("in_game/common/building_types/zzz_pp_estates_build_none.txt")
ESTATE_FLAG = "forbidden_for_estates"

_FLAG_LINE_RE = re.compile(r"^[ \t]*(?:can_close|ai_forbid_shutdown|forbidden_for_estates)\s*=\s*\S+[ \t]*#\s*building_shutdown[^\n]*\n?", re.MULTILINE)
_ANY_FLAG_RE = {key: re.compile(rf"^[ \t]*{key}\s*=\s*(?P<value>\S+)", re.MULTILINE) for key in ("can_close", "ai_forbid_shutdown", "forbidden_for_estates")}
_METHOD_LIST_RE = re.compile(r"possible_production_methods\s*=\s*\{(?P<body>[^{}]*)\}")
_UNIQUE_RE = re.compile(r"unique_production_methods\s*=\s*\{")
_PRODUCED_RE = re.compile(r"(?<![A-Za-z_0-9])produced\s*=")


@dataclass(frozen=True)
class ShutdownConfig:
    classes: dict[str, str]  # footprint class -> never | keep


@dataclass
class ShutdownResult:
    locked: list[str] = field(default_factory=list)
    producers: list[str] = field(default_factory=list)  # buildings with a goods output: can_close = no only
    kept: int = 0
    files_changed: int = 0
    not_in_mod: list[str] = field(default_factory=list)


def load_config(project: Path) -> ShutdownConfig:
    raw = tomllib.loads(project.read_text(encoding="utf-8-sig"))
    section = raw.get(CONFIG_SECTION)
    if not isinstance(section, dict) or not isinstance(section.get("classes"), dict):
        raise ValueError(f"{project}: [{CONFIG_SECTION}.classes] must map every footprint class to \"never\" or \"keep\"")
    classes: dict[str, str] = {}
    for name, value in section["classes"].items():
        if value not in (NEVER, KEEP):
            raise ValueError(f"{project}: {CONFIG_SECTION}.classes.{name} must be \"never\" or \"keep\", got {value!r}")
        classes[name] = value
    return ShutdownConfig(classes=classes)


def blueprint_rules(repo: Path) -> dict[str, tuple[str, str, Path]]:
    """Building key -> (footprint class, shutdown override or "", blueprint path)."""
    out: dict[str, tuple[str, str, Path]] = {}
    for path in sorted((repo / BLUEPRINT_ROOT_RELATIVE).glob("*.yml")):
        data = yaml_io.safe_load(path.read_text(encoding="utf-8-sig")) or {}
        building = data.get("building") if isinstance(data.get("building"), dict) else {}
        key = str(building.get("key") or data.get("tag") or path.stem)
        out[key] = (str(data.get("footprint") or ""), str(data.get("shutdown") or ""), path)
    return out


def validate(repo: Path, config: ShutdownConfig) -> list[str]:
    errors: list[str] = []
    for key, (footprint, override, path) in sorted(blueprint_rules(repo).items()):
        if override and override not in (NEVER, KEEP):
            errors.append(f"{path.name}: shutdown must be never or keep, got {override!r}")
        elif not override and footprint and footprint not in config.classes:
            errors.append(f"{path.name}: footprint class {footprint!r} is not in [{CONFIG_SECTION}.classes]")
    return errors


def rule(config: ShutdownConfig, footprint: str, override: str) -> str:
    return override or config.classes.get(footprint, KEEP)


def producing_methods(vanilla_root: Path, mod_root: Path) -> dict[str, bool]:
    """Shared production method name -> has a goods output (vanilla and its DLC folders, then the mod's files)."""
    out: dict[str, bool] = {}
    for folder in PRODUCTION_METHOD_DIRS:
        paths = [*vanilla_files(vanilla_root, folder), *sorted((mod_root / folder).glob("*.txt"))]
        for path in paths:
            text = _read(path)
            for block in blocks(path, text):
                out[block.key] = bool(_PRODUCED_RE.search(text[block.open + 1: block.close]))
    return out


def has_output(body: str, shared: dict[str, bool]) -> bool:
    """A building body makes goods: one of its unique methods has ``produced``, or one of its shared methods does."""
    pairs = _brace_pairs(body)
    for match in _UNIQUE_RE.finditer(body):
        open_ = match.end() - 1
        if _PRODUCED_RE.search(body[open_ + 1: pairs.get(open_, open_)]):
            return True
    for match in _METHOD_LIST_RE.finditer(body):
        if any(shared.get(name) for name in re.findall(r"[A-Za-z_0-9]+", match.group("body"))):
            return True
    return False


def _drop_top_level(body: str, key: str) -> str:
    """The body without its top-level ``key = ...`` lines (nested blocks untouched)."""
    while True:
        match = _ANY_FLAG_RE[key].search(_depth_zero_text(body))
        if not match:
            return body
        end = body.find("\n", match.end())
        body = body[: match.start()] + body[(len(body) if end < 0 else end + 1):]


def producer_flags(key: str, body: str) -> tuple[tuple[str, str], ...]:
    """The flags a producer gets: can_close = no, and forbidden_for_estates = yes unless estates may build it or it is
    an estate-only building."""
    if key in ESTATES_MAY_BUILD or _ESTATE_ONLY_RE.search(_depth_zero_text(body)):
        return (("can_close", "no"),)
    return PRODUCER_FLAGS


def set_flags(body: str, lock: bool, inherited: str = "", producer: bool = False, key: str = "") -> str:
    """Drop the marked flag lines; when locking, add them as top-level lines at the end of the body. inherited is
    the vanilla definition an INJECT adds to: a flag it already sets is not repeated (the engine drops INJECT dupes).
    A producer gets ``can_close = no`` only, and its own ``can_close`` line, whatever it says, is replaced."""
    body = _FLAG_LINE_RE.sub("", body)
    flags = producer_flags(key, body) if producer else FLAGS
    if producer:
        for flag, _value in flags:
            body = _drop_top_level(body, flag)
    if not lock and not producer:
        return body
    tops = _depth_zero_text(body) + "\n" + (_depth_zero_text(inherited) if inherited else "")
    indent = "\t"
    for line in body.splitlines():
        if line.strip() and not line.strip().startswith("#"):
            indent = line[: len(line) - len(line.lstrip())] or "\t"
            break
    lines = "".join(f"{indent}{key} = {value} {MARKER}\n" for key, value in flags if not _ANY_FLAG_RE[key].search(tops))
    head = body.rstrip(" \t")
    return head + ("" if head.endswith("\n") or not head else "\n") + lines


def apply(repo: Path, mod_root: Path, project: Path, vanilla_root: Path) -> ShutdownResult:
    config = load_config(project)
    errors = validate(repo, config)
    if errors:
        raise ValueError("building shutdown:\n" + "\n".join(f"- {e}" for e in errors))
    shared = producing_methods(vanilla_root, mod_root)
    vanilla = vanilla_definitions(vanilla_root)
    owners = owner_blocks(mod_root, vanilla_root)
    result = ShutdownResult()
    edits: dict[Path, list[tuple[object, bool, str, bool]]] = {}
    for key, (footprint, override, _path) in sorted(blueprint_rules(repo).items()):
        block = owners.get(key)
        if block is None:
            result.not_in_mod.append(key)
            continue
        text = _read(block.path)
        body = text[block.open + 1: block.close]
        # an INJECT adds to the vanilla definition: the building's methods are the union
        full = body + ("\n" + vanilla.get(key, "") if block.mode in _INJECT else "")
        lock = rule(config, footprint, override) == NEVER
        producer = has_output(full, shared) and override != KEEP
        if producer:
            result.producers.append(key)
            lock = False
        elif lock and has_output(full, shared):
            lock = False
            result.kept += 1
        elif lock:
            result.locked.append(key)
        else:
            result.kept += 1
        inherited = vanilla.get(key, "") if block.mode in _INJECT else ""
        edits.setdefault(block.path, []).append((block, lock, inherited, producer, key))
    for path, items in edits.items():
        original = _read(path)
        text = original
        for block, lock, inherited, producer, key in sorted(items, key=lambda item: -item[0].open):
            body = text[block.open + 1: block.close]
            text = text[: block.open + 1] + set_flags(body, lock, inherited, producer, key) + text[block.close:]
        if text != original:
            path.write_text(text, encoding="utf-8-sig", newline="\n")
            result.files_changed += 1
    result.files_changed += ban_estates(mod_root, vanilla_root)
    return result


def estate_open(key: str, tops: str) -> bool:
    """Estates may build this type: an estate-only building or a named exception."""
    return key in ESTATES_MAY_BUILD or bool(_ESTATE_ONLY_RE.search(tops))


def _estate_state(mod_root: Path, vanilla_root: Path):
    """(key, owning mod block or None, the type's top-level text over the mod block and vanilla, vanilla's own
    top-level text where the mod block only injects or there is none) for every building type."""
    vanilla = vanilla_definitions(vanilla_root)
    # a vanilla file the mod ships under the same name is replaced whole: a building the mod's copy leaves out is gone
    shipped = {path.name: _read(path) for path in (mod_root / ESTATE_BAN_FILE.parent).glob("*.txt")}
    for path in vanilla_files(vanilla_root, ESTATE_BAN_FILE.parent):
        if path.name in shipped:
            kept = {block.key for block in blocks(path, shipped[path.name])}
            for block in blocks(path):
                if not block.mode and block.key not in kept:
                    vanilla.pop(block.key, None)
    owners = {key: block for key, block in owner_blocks(mod_root, vanilla_root).items() if block.path.name != ESTATE_BAN_FILE.name}
    for key in sorted(set(vanilla) | set(owners)):
        block = owners.get(key)
        inherited = _depth_zero_text(vanilla.get(key, "")) if block is None or block.mode in _INJECT else ""
        own = ""
        if block is not None:
            text = _read(block.path)
            own = _depth_zero_text(text[block.open + 1: block.close])
        yield key, block, own + "\n" + inherited, inherited


def _banned(tops: str) -> bool:
    match = _ANY_FLAG_RE[ESTATE_FLAG].search(tops)
    return bool(match) and match.group("value") == "yes"


def ban_estates(mod_root: Path, vanilla_root: Path) -> int:
    """Write forbidden_for_estates = yes for every building type an estate could otherwise pick; returns files changed."""
    edits: dict[Path, list] = {}
    injects: list[str] = []
    for key, block, tops, inherited in _estate_state(mod_root, vanilla_root):
        if estate_open(key, tops):
            continue
        if block is None:
            if not _banned(inherited):
                injects.append(key)
        elif not _banned(tops):
            edits.setdefault(block.path, []).append(block)
    changed = 0
    for path, items in edits.items():
        original = _read(path)
        text = original
        for block in sorted(items, key=lambda b: -b.open):
            body = _drop_top_level(text[block.open + 1: block.close], ESTATE_FLAG)
            indent = "\t"
            for line in body.splitlines():
                if line.strip() and not line.strip().startswith("#"):
                    indent = line[: len(line) - len(line.lstrip())] or "\t"
                    break
            head = body.rstrip(" \t")
            body = head + ("" if head.endswith("\n") or not head else "\n") + f"{indent}{ESTATE_FLAG} = yes {MARKER}\n"
            text = text[: block.open + 1] + body + text[block.close:]
        if text != original:
            path.write_text(text, encoding="utf-8-sig", newline="\n")
            changed += 1
    target = mod_root / ESTATE_BAN_FILE
    content = ("# Generated by building_shutdown.py (ppc build / sync). Estates build nothing the crown can build (2026-12-16,\n"
               "# Jan): they pick a type at random and never read the AI weight. These are the buildings the mod does not\n"
               "# otherwise touch; every other type carries the line in its own block. Estate-only buildings stay open.\n"
               + "".join(f"TRY_INJECT:{key} = {{ {ESTATE_FLAG} = yes }}\n" for key in injects))
    if not target.exists() or _read(target) != content:
        target.write_text(content, encoding="utf-8-sig", newline="\n")
        changed += 1
    return changed


def estate_problems(mod_root: Path, vanilla_root: Path) -> list[str]:
    """Building types an estate could still pick although the crown can build them."""
    listed = set()
    target = mod_root / ESTATE_BAN_FILE
    if target.exists():
        listed = {block.key for block in blocks(target)}
    return [f"{key}: estates may still build it (run ppc build)" for key, _block, tops, _inherited in _estate_state(mod_root, vanilla_root)
            if not estate_open(key, tops) and not _banned(tops) and key not in listed]


def producers(repo: Path, mod_root: Path, vanilla_root: Path) -> list[str]:
    """The blueprint buildings with a goods output that nobody may close (the ones ``apply`` writes can_close = no into)."""
    shared = producing_methods(vanilla_root, mod_root)
    vanilla = vanilla_definitions(vanilla_root)
    owners = owner_blocks(mod_root, vanilla_root)
    out: list[str] = []
    for key, (_footprint, override, _path) in sorted(blueprint_rules(repo).items()):
        block = owners.get(key)
        if block is None or override == KEEP:
            continue
        text = _read(block.path)
        full = text[block.open + 1: block.close] + ("\n" + vanilla.get(key, "") if block.mode in _INJECT else "")
        if has_output(full, shared):
            out.append(key)
    return out


def check(repo: Path, mod_root: Path, project: Path, vanilla_root: Path) -> list[str]:
    """Problems: config errors, locked buildings in the compiled mod without both flags and producers that can still
    be closed (run ppc build/sync)."""
    config = load_config(project)
    problems = validate(repo, config)
    if problems:
        return problems
    shared = producing_methods(vanilla_root, mod_root)
    vanilla = vanilla_definitions(vanilla_root)
    owners = owner_blocks(mod_root, vanilla_root)
    for key, (footprint, override, path) in sorted(blueprint_rules(repo).items()):
        block = owners.get(key)
        if block is None:
            continue
        text = _read(block.path)
        body = text[block.open + 1: block.close]
        full = body + ("\n" + vanilla.get(key, "") if block.mode in _INJECT else "")
        if has_output(full, shared):
            if override == KEEP:
                continue
            flags = producer_flags(key, body)
        elif rule(config, footprint, override) == NEVER:
            flags = FLAGS
        else:
            continue
        tops = _depth_zero_text(body) + ("\n" + _depth_zero_text(vanilla.get(key, "")) if block.mode in _INJECT else "")
        missing = [k for k, v in flags if not (m := _ANY_FLAG_RE[k].search(tops)) or m.group("value") != v]
        if missing:
            problems.append(f"{key} ({path.name}): {', '.join(missing)} not written (run ppc build)")
    return problems + estate_problems(mod_root, vanilla_root)

