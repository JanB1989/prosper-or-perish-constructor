"""No estate builds roads (2026-12-19, Jan).

An estate pays a road's unit price for one unit of distance whatever the edge's length, and picks the edge without reading
price or gain. Every vanilla object that grants `<estate>_allowed_to_build_roads` is replaced by a copy without that line.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"
GRANT = re.compile(r"^\s*(\w+)_allowed_to_build_roads\s*=\s*yes", re.M)
BLOCK = re.compile(r"^(?:(?:TRY_)?(?:REPLACE|INJECT):)?([A-Za-z_0-9]+)\s*=\s*\{", re.M)


def _game_root() -> Path:
    for name in ("constructor.load_order.local.toml", "constructor.load_order.toml"):
        path = ROOT / name
        if path.exists():
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            root = data.get("paths", {}).get("vanilla_root")
            if root and Path(root).expanduser().exists():
                return Path(root).expanduser()
    return Path.home() / ".cache" / "eu5-vanilla"


def _granting_blocks(root: Path) -> set[str]:
    found = set()
    for path in root.rglob("*.txt"):
        if "modifier_type_definitions" in path.parts:
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if "allowed_to_build_roads" not in text:
            continue
        text = re.sub(r"#[^\n]*", "", text)
        for grant in GRANT.finditer(text):
            heads = [m for m in BLOCK.finditer(text, 0, grant.start())]
            found.add(heads[-1].group(1))
    return found


def test_the_mod_grants_no_estate_the_road_right() -> None:
    assert not _granting_blocks(MOD)


def test_every_vanilla_grant_of_the_road_right_is_replaced() -> None:
    game = _game_root()
    vanilla = set()
    for part in ("in_game", "main_menu"):
        for base in (game / "game" / part, game / part):
            if base.exists():
                vanilla |= _granting_blocks(base / "common")
    assert vanilla, "no vanilla grant found: the game root is wrong"
    mod_text = "\n".join(
        path.read_text(encoding="utf-8-sig") for part in ("in_game", "main_menu") for path in (MOD / part / "common").rglob("*.txt")
    )
    missing = sorted(name for name in vanilla if not re.search(rf"^(?:TRY_)?REPLACE:{name}\s*=", mod_text, re.M))
    assert not missing, f"vanilla grants an estate the road right in {missing}; replace each without that line"
