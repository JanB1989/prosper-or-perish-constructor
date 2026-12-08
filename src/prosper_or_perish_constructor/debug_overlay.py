"""Debug overlays: hand-written mod files for a look in the game that no pass, guard or test ever sees.

An overlay is a folder `debug_overlay/<name>/` holding files in the mod's own tree (`in_game/common/building_types/...`,
`main_menu/localization/english/...`). It is never part of `mod/pp` or `blueprints/accepted`, so the build does not
import it, the finalize passes do not touch it and the tests do not read it. `ppc sync` copies the overlays named in
`[debug_overlay] enabled` (this machine: constructor.local.toml; the tracked constructor.toml keeps an empty
list) over the live mod folder after the deploy. The deploy mirrors with
`--clean`, so an overlay taken off the list is gone from the live folder at the next sync.

An overlay may only add files: a path the built mod already has is refused, so an overlay can never change the mod.
"""

from __future__ import annotations

import shutil
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG = "constructor.toml"
LOCAL_CONFIG = "constructor.local.toml"
CONFIG_SECTION = "debug_overlay"
FOLDER = "debug_overlay"


@dataclass(frozen=True)
class OverlayResult:
    copied: tuple[Path, ...]   # relative to the live target
    overlays: tuple[str, ...]


def enabled(repo: Path) -> tuple[str, ...]:
    """Overlays switched on: the tracked list (kept empty) plus this machine's list in constructor.local.toml."""
    names: list[str] = []
    for config in (CONFIG, LOCAL_CONFIG):
        path = Path(repo) / config
        if not path.is_file():
            continue
        found = tomllib.loads(path.read_text(encoding="utf-8-sig")).get(CONFIG_SECTION, {}).get("enabled", [])
        if not isinstance(found, list) or not all(isinstance(n, str) for n in found):
            raise ValueError(f"{config}: [{CONFIG_SECTION}] enabled must be a list of overlay folder names")
        names += [n for n in found if n not in names]
    return tuple(names)


def files(repo: Path, names: tuple[str, ...]) -> dict[Path, Path]:
    """Relative mod path -> source file, for the named overlays. Errors name every problem at once."""
    out: dict[Path, Path] = {}
    errors: list[str] = []
    for name in names:
        root = Path(repo) / FOLDER / name
        if not root.is_dir():
            errors.append(f"{name}: no folder {FOLDER}/{name}")
            continue
        for source in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = source.relative_to(root)
            if rel in out:
                errors.append(f"{name}: {rel.as_posix()} is also in another enabled overlay")
            out[rel] = source
    if errors:
        raise ValueError("debug overlay:\n" + "\n".join(f"- {e}" for e in errors))
    return out


def apply(repo: Path, mod_root: Path, target: Path) -> OverlayResult:
    """Copy the enabled overlays over the deployed mod in `target`. Nothing is written into `mod_root`."""
    names = enabled(repo)
    planned = files(repo, names)
    clashes = sorted(rel.as_posix() for rel in planned if (Path(mod_root) / rel).exists())
    if clashes:
        raise ValueError(
            "debug overlay: an overlay may only add files, the mod already has\n" + "\n".join(f"- {c}" for c in clashes)
        )
    for rel, source in planned.items():
        destination = Path(target) / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    return OverlayResult(copied=tuple(planned), overlays=names)
