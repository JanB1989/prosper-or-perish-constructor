"""Trace which mod files the World Builder stage reads and check them against cli.WORLDBUILDER_MOD_INPUTS.

    uv run python tools/trace_worldbuilder_inputs.py

Runs `ppc worldbuilder apply` in this process with an audit hook that logs every file opened and every folder listed
under the mod root (the stage runs its helper scripts in-process with runpy, so they are traced too). Prints the inputs
the fingerprint misses, with the code that read them (it exits 1 then), and the listed inputs the stage no longer reads.
Reads by code that never writes into the mod (NOT_STAGE_INPUT_READERS: reports, the start building table refresh) are
left out. It also exits 1 when a by-name reader loads a vanilla folder that is not a root of cli._DefinitionReach.

Running the stage alone skips the sync's finalize step, so it leaves some generated files half done. The tool restores
every mod file that was clean before the run (`git restore`); run it on a clean mod tree.
"""

from __future__ import annotations

import os
import subprocess
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from prosper_or_perish_constructor import cli  # noqa: E402

# Map data and setup count whole (cli.WORLDBUILDER_MOD_INPUTS); the trace narrows the script folders.
ROOTS = ("in_game/common", "in_game/map_data", "main_menu/common", "main_menu/setup", "loading_screen/common")


# Readers of the definition folders that look definitions up by name (the parser's merge for start_rules.Rules, the
# plain-number script values, compat's override names); cli._DefinitionReach narrows the fingerprint to what they reach.
BY_NAME_READERS = {("load_order.py", "load_merged_directory"), ("vanilla_food_productivity.py", "script_values"),
                   ("compat.py", "mod_overrides")}
# Every vanilla folder those readers load must be in cli.WB_VANILLA_EVALUATED_FOLDERS (what its definitions name reaches
# the triggers and values) or cli.WB_DEFINITION_FOLDERS (traced 2026-12-03: none other).
# Readers inside `ppc worldbuilder apply` whose reads never reach what the stage writes into the mod, so they are not
# traced: the start building table refresh (rewrites start_technology.BUILDINGS_CSV, itself an input, from the advances;
# `ppc sync` runs it before it takes the fingerprint) and the start investment report (artifacts/ only, never fatal).
NOT_STAGE_INPUT_READERS = {("start_technology.py", "refresh_building_table"), ("start_investment.py", "write")}
_PROJECT_CODE = ("prosper_or_perish_constructor", "eu5gameparser", "eu5_mod_orchestrator", "eu5_building_pipeline")


def _common_folder(rel: str) -> str | None:
    parts = rel.split("/")
    return "/".join(parts[:3]) if len(parts) > 3 and parts[1] == "common" else None


def _by_name(stack: traceback.StackSummary) -> bool:
    return any((Path(frame.filename).name, frame.name) in BY_NAME_READERS for frame in stack)


def _not_an_input(stack: traceback.StackSummary) -> bool:
    return any((Path(frame.filename).name, frame.name) in NOT_STAGE_INPUT_READERS for frame in stack)


def _reader(stack: traceback.StackSummary) -> str:
    """The innermost project frames of a read, for the report."""
    frames = [f"{Path(f.filename).name}:{f.name}" for f in stack if any(p in f.filename for p in _PROJECT_CODE)]
    return " > ".join(frames[-3:]) or "?"


def _dirty(mod: Path) -> set[str]:
    out = subprocess.run(["git", "status", "--porcelain", "--", str(mod)], cwd=REPO, capture_output=True, text=True,
                         check=True).stdout
    return {line[3:].strip('"') for line in out.splitlines()}


def main() -> int:
    project = REPO / "constructor.toml"
    mod = cli._project_mod_root(REPO, project)
    prefix = str(mod) + os.sep
    reads: set[str] = set()
    writes: set[str] = set()
    lists: set[str] = set()
    other_reads: set[str] = set()   # definition-folder files read by something other than a by-name reader
    readers: dict[str, str] = {}     # mod path -> who first read or listed it
    definition_folders = tuple(f + "/" for f in cli.WB_DEFINITION_FOLDERS)
    game = cli._vanilla_game_root(REPO / cli.CONSTRUCTOR_LOAD_ORDER)
    vanilla_prefix = os.path.realpath(game) + os.sep if game is not None else None
    vanilla_by_name: set[str] = set()   # vanilla common folders a by-name reader loads

    tracing = [True]

    def hook(event: str, args: tuple) -> None:
        if not tracing[0] or event not in ("open", "os.listdir", "os.scandir") or not args:
            return
        path = args[0]
        if isinstance(path, (bytes, os.PathLike)):
            path = os.fsdecode(path)
        if not isinstance(path, str):
            return
        path = os.path.abspath(path)
        if vanilla_prefix and event == "open" and path.startswith(vanilla_prefix):
            folder = _common_folder(path[len(vanilla_prefix):])
            if folder and folder not in vanilla_by_name:
                stack = traceback.extract_stack()
                if _by_name(stack) and not _not_an_input(stack):
                    vanilla_by_name.add(folder)
            return
        if not path.startswith(prefix):
            return
        rel = path[len(prefix):]
        stack = traceback.extract_stack()
        if _not_an_input(stack):
            return
        if event == "open":
            mode = str(args[1] or "r")
            written = any(c in mode for c in "wax+")
            (writes if written else reads).add(rel)
            if not written:
                readers.setdefault(rel, _reader(stack))
            if not written and rel.startswith(definition_folders) and not _by_name(stack):
                other_reads.add(rel)
        else:
            lists.add(rel)
            readers.setdefault(rel, _reader(stack))

    before = _dirty(mod)
    sys.addaudithook(hook)
    narrowed: list[str] = []
    try:
        cli._worldbuilder_apply(REPO, project)
        tracing[0] = False
        # A file the stage reads other than by name must count whole in the fingerprint (cli._DefinitionReach).
        reach = cli._DefinitionReach()
        cli._worldbuilder_parts(REPO, project, reach)
        narrowed = sorted(rel for rel in other_reads
                          if (mod / rel).is_file() and reach._entries(mod / rel, (mod / rel).read_bytes()) is not None)
    finally:
        changed = sorted(_dirty(mod) - before)
        if changed:
            subprocess.run(["git", "restore", "--", *changed], cwd=REPO, check=True)
            print(f"restored {len(changed)} generated files the stage left without the finalize step")

    def root_of(rel: str) -> str | None:
        return next((r for r in ROOTS if rel == r or rel.startswith(r + "/")), None)

    inputs = set(cli.WORLDBUILDER_MOD_INPUTS)

    def covered(rel: str) -> bool:
        return any(rel == item or rel.startswith(item + "/") for item in inputs)

    # A listed folder counts whole, so it must be an input itself (or lie inside one); a read file must be covered.
    missing = [d for d in lists if root_of(d) and not covered(d)]
    missing += [f for f in reads if root_of(f) and not covered(f)]
    unused = sorted(i for i in inputs if not any(r == i or r.startswith(i + "/") for r in reads | lists))
    print(f"traced {len(reads)} reads, {len(writes)} writes, {len(lists)} listed folders under the mod root")
    for rel in sorted(set(missing)):
        print(f"MISSING from WORLDBUILDER_MOD_INPUTS: {rel} (read by {readers.get(rel, '?')})")
    for rel in unused:
        print(f"no longer read (could drop): {rel}")
    for rel in narrowed:
        print(f"READ WHOLE but narrowed to reached definitions (name it in stage code or config): {rel}")
    unrooted = sorted(vanilla_by_name - {*cli.WB_DEFINITION_FOLDERS, *cli.WB_VANILLA_EVALUATED_FOLDERS})
    for folder in unrooted:
        print(f"VANILLA folder loaded by name, not a reach root: {folder} (add it to cli.WB_VANILLA_EVALUATED_FOLDERS, "
              "or to NOT_STAGE_INPUT_READERS here when its reader never writes into the mod)")
    if game is None:
        print("no vanilla root in the load order: vanilla reads not checked")
    return 1 if missing or narrowed or unrooted else 0


if __name__ == "__main__":
    raise SystemExit(main())
