"""Every live deploy is logged with the commit it came from, so a run report can name the build it ran on.

`ppc sync` (and every other live deploy through `_deploy_built_mod`) appends one JSON line to a log shared by all
worktrees on this machine: when, from which worktree, branch and commit, whether sources had uncommitted changes and
which debug overlays went live. A run's build is the last deploy before its first save; deploys between its first
and last save are listed as changes during the run. Added 2026-12-14 (Jan: the report must name its commit), after a
sync from the wrong worktree went unnoticed for a run.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

LOG_ENV = "PP_SYNC_LOG"
DEFAULT_LOG = Path.home() / ".local" / "state" / "prosper-or-perish" / "syncs.jsonl"
# generated output: a dirty file here does not mean the build differs from its commit's sources
GENERATED_PREFIXES = ("mod/", "graphs/", "artifacts/")


def log_path() -> Path:
    return Path(os.environ.get(LOG_ENV) or DEFAULT_LOG)


def _git(repo: Path, *args: str, raw: bool = False) -> str:
    result = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return ""
    return result.stdout if raw else result.stdout.strip()


def web_url(remote: str) -> str:
    """https URL of a GitHub remote (https or ssh form); empty for anything else."""
    match = re.match(r"^(?:https://github\.com/|git@github\.com:)(?P<path>[^ ]+?)(?:\.git)?/?$", remote.strip())
    return f"https://github.com/{match.group('path')}" if match else ""


def dirty_sources(porcelain: str) -> list[str]:
    """Tracked files with uncommitted changes outside generated output (`git status --porcelain` lines)."""
    paths = [line[3:].split(" -> ")[-1] for line in porcelain.splitlines() if len(line) > 3]
    return [p for p in paths if not p.startswith(GENERATED_PREFIXES)]


def record(repo: Path, target: Path | None, overlays: Sequence[str] = (), *, path: Path | None = None,
           now: float | None = None) -> dict:
    """Append one deploy to the log and return it."""
    stamp = time.time() if now is None else now
    dirty = dirty_sources(_git(repo, "status", "--porcelain", "--untracked-files=no", raw=True))
    entry = {
        "time": round(stamp, 3),
        "local_time": datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M:%S"),
        "worktree": str(Path(repo).resolve()),
        "branch": _git(repo, "branch", "--show-current"),
        "commit": _git(repo, "rev-parse", "HEAD"),
        "subject": _git(repo, "log", "-1", "--format=%s"),
        "repo_url": web_url(_git(repo, "remote", "get-url", "origin")),
        "dirty_sources": len(dirty),
        "dirty_examples": dirty[:5],
        "debug_overlays": list(overlays),
        "target": str(target) if target else "",
    }
    out = path or log_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def load(path: Path | None = None) -> list[dict]:
    """Logged deploys in time order; unreadable lines are skipped."""
    source = path or log_path()
    if not source.is_file():
        return []
    entries = []
    for line in source.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict) and isinstance(entry.get("time"), (int, float)):
            entries.append(entry)
    return sorted(entries, key=lambda e: e["time"])


@dataclass(frozen=True)
class RunBuild:
    played_from: float  # first save's file time (seconds)
    played_to: float  # last save's file time
    build: dict | None  # last deploy before the first save
    during: tuple[dict, ...]  # deploys between the first and the last save
    log_starts: float | None  # time of the first logged deploy (None: empty log)


def run_build(save_times: Iterable[float], entries: Sequence[dict]) -> RunBuild | None:
    times = sorted(float(t) for t in save_times if t is not None)
    if not times:
        return None
    first, last = times[0], times[-1]
    before = [e for e in entries if e["time"] <= first]
    during = tuple(e for e in entries if first < e["time"] <= last)
    return RunBuild(first, last, before[-1] if before else None, during, entries[0]["time"] if entries else None)


def commit_url(entry: dict) -> str:
    return f"{entry['repo_url']}/commit/{entry['commit']}" if entry.get("repo_url") and entry.get("commit") else ""
