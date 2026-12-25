"""The render output, kept untouched, so every finalize starts from it.

The mod is compiled in two steps: the render writes the buildings, prices, advances and texts from the blueprints, and
the finalize passes then change those files (shutdown rules, job room, co-payment prices, AI weights ...). Until
2026-12-14 a finalize on a mod that was already finalized (every ``ppc sync`` without a render, every single
``ppc <pass> apply``) made each pass find and remove its own earlier lines first. A pass that missed one of its lines
wrote it again: run 14.12. 05:55 carried the payback weight twice on 123 producers, later builds seven times, and lines
changed their order from one sync to the next.

Now there is one direction only: render output -> finalize passes -> mod. Right after a render the text files it wrote
are copied here (``record``); a finalize first puts them back (``restore``) and then runs its passes on them, so the
passes never see their own output and the result is the same however often it runs.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

STORE_RELATIVE = Path("artifacts") / "build" / "render_snapshot"
MANIFEST = "manifest.json"
SUFFIXES = frozenset({".txt", ".yml"})
# Never render output, whatever changed while a render ran (a World Builder stage of another session, 2026-12-25: a kept
# copy of the building caps took the caps of new buildings back out on every build).
NOT_RENDERED = ("in_game/common/script_values/", "main_menu/setup/")


def store_dir(repo: Path) -> Path:
    return repo / STORE_RELATIVE


def tree_hashes(mod_root: Path) -> dict[str, str]:
    """relative path -> content hash of every text file of the mod."""
    hashes: dict[str, str] = {}
    for path in sorted(mod_root.rglob("*")):
        if path.suffix in SUFFIXES and path.is_file():
            hashes[path.relative_to(mod_root).as_posix()] = hashlib.sha1(path.read_bytes()).hexdigest()
    return hashes


def _manifest(store: Path) -> list[str]:
    path = store / MANIFEST
    if not path.is_file():
        return []
    return [r for r in json.loads(path.read_text(encoding="utf-8")) if not r.startswith(NOT_RENDERED)]


def kept(store: Path) -> list[str]:
    """The mod-relative paths of the render files on record."""
    return _manifest(store)


def record(mod_root: Path, store: Path, before: dict[str, str]) -> int:
    """After a render: keeps every text file the render changed or created (``before`` = ``tree_hashes`` taken before
    it). Files it kept earlier and did not change this time stay as they are: the render wrote the same text again
    only where a finalize had not changed it. Entries whose mod file is gone are dropped. Returns the files kept now."""
    after = tree_hashes(mod_root)
    changed = [relative for relative, digest in after.items()
               if before.get(relative) != digest and not relative.startswith(NOT_RENDERED)]
    for relative in changed:
        target = store / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(mod_root / relative, target)
    kept = sorted({*changed, *(relative for relative in _manifest(store) if relative in after and (store / relative).is_file())})
    store.mkdir(parents=True, exist_ok=True)
    (store / MANIFEST).write_text(json.dumps(kept, indent=0), encoding="utf-8")
    return len(changed)


def restore(mod_root: Path, store: Path) -> int | None:
    """Before the finalize passes: every kept render file back into the mod where a pass changed it. Never creates a
    file (a building whose blueprint is gone stays gone). None when no render was recorded yet (a fresh clone)."""
    kept = _manifest(store)
    if not kept:
        return None
    restored = 0
    for relative in kept:
        source = store / relative
        target = mod_root / relative
        if not source.is_file() or not target.is_file():
            continue
        data = source.read_bytes()
        if target.read_bytes() != data:
            target.write_bytes(data)
            restored += 1
    return restored
