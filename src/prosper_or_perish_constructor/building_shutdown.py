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
    return result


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
    return problems

