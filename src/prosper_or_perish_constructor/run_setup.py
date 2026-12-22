"""What a run was played with: every installed DLC on, and Prosper or Perish as the only mod.

Runs were lost to this more than once: a start of eu5.exe that Steam does not see switches the paid DLCs off in the
playset, for good, and nobody notices until the run is read. Three uses, all of them automatic:

- `python3 run_setup.py before`: before a start, the live mod is the working branch's last sync without debug overlays;
- `python3 run_setup.py guard --name RUN --userdir DIR`: after a start, the playset the game wrote back, the mods it
  loaded, then the header of the first save. Anything wrong stops the run and exits 1;
- `record_dataset` (savegame-notebooks build) keeps each run's DLCs and mods beside the dataset, `row` shows them in the
  run report.

Standard library only up to the dataset part, so the start script can run it without the project's environment.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

DLC_DIR = Path("/mnt/c/Games/steamapps/common/Europa Universalis V/game/dlc")
SYNC_LOG = Path.home() / ".local/state/prosper-or-perish/syncs.jsonl"
MOD_NAME = "Prosper or Perish"
MOD_FOLDER = "Prosper or Perish (Population Growth & Food Rework)"
OPTIONAL_MODS = frozenset({"PP Observer Auto Pause"})
HEADER_BYTES = 1 << 20
SETUP_FILE = "run_setup.json"
DLC_NAMES = {"d008_fate_of_the_phoenix": "Fate of the Phoenix", "d009_across_the_pillars": "Across the Pillars",
             "d015_ancient_monuments_pack": "Monumental Bonus", "d017_sacred_sites_pack": "Sacred Sites"}


@dataclass(frozen=True)
class Setup:
    dlcs: tuple[str, ...]
    mods: tuple[str, ...]


def installed_dlcs(folder: Path = DLC_DIR) -> tuple[str, ...]:
    """The ids of the installed DLCs: the folder names. A new DLC counts from the day it is installed."""
    found = tuple(sorted(p.name.lower() for p in folder.iterdir() if p.is_dir())) if folder.is_dir() else ()
    if not found:
        raise FileNotFoundError(f"no DLC folders in {folder}")
    return found


def dlc_label(dlc: str) -> str:
    return DLC_NAMES.get(dlc, dlc)


def problems(setup: Setup, installed: Iterable[str]) -> list[str]:
    """What is wrong with a setup, in words; empty when every DLC is on and the mods are right."""
    out = [f"DLC off: {dlc_label(d)}" for d in installed if d not in setup.dlcs]
    if MOD_NAME not in setup.mods:
        out.append(f"mod missing: {MOD_NAME}")
    out += [f"extra mod: {m}" for m in setup.mods if m != MOD_NAME and m not in OPTIONAL_MODS]
    return out


def save_setup(path: Path) -> Setup | None:
    """The DLCs and mods in a save's header; None while the header is not complete (the game is still writing)."""
    with path.open("rb") as handle:
        text = handle.read(HEADER_BYTES).decode("utf-8", "replace")
    dlcs = re.search(r"\benabled_dlcs=\{([^}]*)\}", text)
    mods = re.search(r"\blatest_mods_used=\{([^}]*)\}", text)
    if dlcs is None or (mods is None and len(text) < HEADER_BYTES // 2):
        return None
    return Setup(tuple(d.lower() for d in re.findall(r'"([^"]+)"', dlcs[1])),
                 tuple(re.findall(r'"([^"]+)"\s*=', mods[1])) if mods else ())


def playset_setup(userdir: Path) -> Setup:
    """The active playset as the game left it: DLCs on, and the enabled mods by folder name."""
    data = json.loads((userdir / "playsets.json").read_text(encoding="utf-8-sig"))
    active = next(p for p in data["playsets"] if p.get("isActive"))
    mods = [str(m["path"]).rstrip("/\\").replace("\\", "/").rsplit("/", 1)[-1]
            for m in active.get("orderedListMods", []) if m.get("isEnabled")]
    return Setup(tuple(d["paradoxAppId"].lower() for d in active.get("DLC", []) if d.get("isEnabled")),
                 tuple(MOD_NAME if m == MOD_FOLDER else m for m in mods))


def loaded_mods(userdir: Path) -> tuple[str, ...]:
    """The mods the game says it loaded (debug.log)."""
    log = userdir / "logs" / "debug.log"
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    return tuple(dict.fromkeys(re.findall(r"\]: Mod (.+?) \([^()]*\) version .* successfully matched", text)))


def sync_problems(entry: dict | None, branch: str) -> list[str]:
    """The live mod is what the run plays: the last sync has to come from the working branch, without debug overlays."""
    if entry is None:
        return ["no sync logged: unknown what the live mod is"]
    out = []
    if entry.get("branch") != branch:
        out.append(f"the live mod was synced from {entry.get('branch') or 'no branch'}, the working branch is {branch}")
    if entry.get("debug_overlays"):
        out.append("the live mod carries debug overlays: " + ", ".join(entry["debug_overlays"]))
    return out


def guard(userdir: Path, *, stop: Callable[[], None], installed: Iterable[str] | None = None, settle: float = 40,
          load_wait: float = 180, save_wait: float = 900, poll: float = 2, log: Callable[[str], None] = print) -> bool:
    """Watch a started run until its first save proves the setup; stop it at the first thing that is wrong."""
    installed = tuple(installed) if installed is not None else installed_dlcs()

    def fail(what: list[str]) -> bool:
        stop()
        log("RUN STOPPED, wrong setup: " + "; ".join(what))
        return False

    began = time.monotonic()
    while True:
        try:
            wrong = problems(playset_setup(userdir), installed)
        except (OSError, ValueError, KeyError, StopIteration):
            wrong = []  # the game is rewriting the file
            readable = False
        else:
            readable = True
        if wrong:
            return fail(wrong)
        mods, waited = loaded_mods(userdir), time.monotonic() - began
        if mods and (wrong := problems(Setup(tuple(installed), mods), installed)):
            return fail(wrong)
        if readable and mods and waited >= settle:
            break
        if waited > load_wait:
            return fail([f"no proof of the mods and DLCs within {load_wait:.0f} s of the start"])
        time.sleep(poll)
    log(f"playset right: all {len(installed)} DLC packages on, mods: {', '.join(mods)}; waiting for the first save")
    while True:
        for save in sorted((userdir / "save games").glob("*.eu5"), key=lambda p: p.stat().st_mtime):
            setup = save_setup(save)
            if setup is None:
                continue
            if wrong := problems(setup, installed):
                return fail([*wrong, f"read from {save.name}"])
            log(f"RUN VERIFIED by {save.name}: all {len(installed)} DLC packages on, mods: {', '.join(setup.mods)}")
            return True
        if time.monotonic() - began > save_wait:
            return fail([f"no save within {save_wait:.0f} s"])
        time.sleep(poll)


# ---------------------------------------------------------------- dataset and report


def record_dataset(dataset: Path, installed: Iterable[str] | None = None, log: Callable[[str], None] = print) -> dict:
    """Keep the DLCs and mods of every save still on disk, by playthrough; saves already recorded are not read again."""
    import polars as pl

    target = dataset / SETUP_FILE
    kept: dict = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    installed = tuple(installed) if installed is not None else installed_dlcs()
    manifest = pl.read_parquet(dataset / "manifest.parquet").select("playthrough_id", "snapshot_id", "year", "path")
    fresh: set[str] = set()
    for playthrough, snapshot, year, path in manifest.sort("year").iter_rows():
        run = kept.setdefault(playthrough, {"saves": {}})
        if snapshot in run["saves"]:
            continue
        try:
            setup = save_setup(Path(path))
        except OSError:
            continue
        if setup is None:
            continue
        run["saves"][snapshot] = {"year": year, "dlcs": list(setup.dlcs), "mods": list(setup.mods),
                                  "problems": problems(setup, installed)}
        fresh.add(playthrough)
    kept = {p: r for p, r in kept.items() if r["saves"]}
    if fresh:
        partial = target.with_suffix(".tmp")
        partial.write_text(json.dumps(kept, indent=1), encoding="utf-8")
        partial.replace(target)
    for playthrough in sorted(fresh):
        bad = sorted({p for s in kept[playthrough]["saves"].values() for p in s["problems"]})
        log(f"run setup {playthrough[:8]}: " + ("WARNING, " + "; ".join(bad) if bad else "all DLCs on, mods right"))
    return kept


def row(dataset: Path, playthrough: str) -> str:
    """The report's line under the title: the DLCs and mods the saves were played with, red when something is wrong."""
    import html

    target = dataset / SETUP_FILE
    runs = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {}
    saves = sorted((runs.get(playthrough) or {"saves": {}})["saves"].values(), key=lambda s: s["year"])
    if not saves:
        return "<div class=build-row><b class=warn>DLCs and mods not recorded</b></div>"
    wrong: dict[str, list[int]] = {}
    for save in saves:
        for problem in save["problems"]:
            wrong.setdefault(problem, []).append(save["year"])
    mods = " + ".join(dict.fromkeys(m for s in saves for m in s["mods"])) or "none"
    if wrong:
        text = "; ".join(f"{p} ({y[0]}–{y[-1]})" for p, y in wrong.items())
        return f"<div class=build-row><b class=warn>Wrong setup: {html.escape(text)}</b> · Mods: {html.escape(mods)}</div>"
    names = ", ".join(dlc_label(d) for d in saves[-1]["dlcs"] if d != "d000_shared")
    return f"<div class=build-row>All DLCs on ({html.escape(names)}) · Mods: {html.escape(mods)}</div>"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("before", help="Check the live mod before a start.")
    after = commands.add_parser("guard", help="Watch a started headless run until its first save; stop it if wrong.")
    after.add_argument("--name", required=True, help="The run's name in pdx-game.")
    after.add_argument("--userdir", type=Path, required=True)
    save = commands.add_parser("save", help="Check one save.")
    save.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    if args.command == "before":
        repo = Path(__file__).resolve().parents[2]
        branch = subprocess.run(["git", "-C", str(repo), "branch", "--show-current"], capture_output=True, text=True,
                                check=True).stdout.strip()
        lines = SYNC_LOG.read_text(encoding="utf-8").splitlines() if SYNC_LOG.is_file() else []
        entry = json.loads(lines[-1]) if lines else None
        wrong = sync_problems(entry, branch)
        if wrong:
            print("DO NOT START: " + "; ".join(wrong))
            return 1
        print(f"live mod: {entry['branch']} {entry['commit'][:9]}, synced {entry['local_time']} ({entry['subject']})")
        return 0
    if args.command == "save":
        setup = save_setup(args.path)
        wrong = problems(setup, installed_dlcs()) if setup else ["no DLC list in the header"]
        print("WRONG: " + "; ".join(wrong) if wrong else f"right: all DLCs on, mods: {', '.join(setup.mods)}")
        return 1 if wrong else 0

    def stop() -> None:
        tool = Path.home() / ".local/bin/pdx-game"
        subprocess.run([str(tool), "headless", "stop", args.name], check=False, cwd=os.path.expanduser("~"))

    return 0 if guard(args.userdir, stop=stop, log=lambda t: print(t, flush=True)) else 1


if __name__ == "__main__":
    sys.exit(main())
