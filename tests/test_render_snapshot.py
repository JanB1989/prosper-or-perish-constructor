"""render_snapshot.py: every finalize starts from the untouched render output (2026-12-14, Jan: one direction, no pass
writing on top of its own earlier output)."""

from __future__ import annotations

import re
from pathlib import Path

from prosper_or_perish_constructor import render_snapshot as rs

REPO = Path(__file__).resolve().parents[1]


def _mod(tmp_path: Path) -> tuple[Path, Path]:
    mod = tmp_path / "mod"
    (mod / "in_game").mkdir(parents=True)
    (mod / "in_game" / "a.txt").write_text("a = { }\n", encoding="utf-8")
    (mod / "in_game" / "hand.txt").write_text("hand = { }\n", encoding="utf-8")
    return mod, tmp_path / "store"


def test_a_finalize_never_sees_its_own_earlier_output(tmp_path: Path) -> None:
    mod, store = _mod(tmp_path)
    before = rs.tree_hashes(mod)
    (mod / "in_game" / "a.txt").write_text("a = { level = 1 }\n", encoding="utf-8")      # the render
    assert rs.record(mod, store, before) == 1

    def finalize() -> str:
        rs.restore(mod, store)
        path = mod / "in_game" / "a.txt"
        path.write_text(path.read_text(encoding="utf-8").replace("}", "weight = 1 }"), encoding="utf-8")  # a careless pass
        return path.read_text(encoding="utf-8")

    first = finalize()
    assert finalize() == first == "a = { level = 1 weight = 1 }\n"
    assert finalize() == first


def test_only_what_the_render_wrote_is_put_back(tmp_path: Path) -> None:
    mod, store = _mod(tmp_path)
    before = rs.tree_hashes(mod)
    (mod / "in_game" / "a.txt").write_text("a = { level = 1 }\n", encoding="utf-8")
    rs.record(mod, store, before)
    (mod / "in_game" / "hand.txt").write_text("hand = { changed = yes }\n", encoding="utf-8")
    (mod / "in_game" / "a.txt").write_text("patched\n", encoding="utf-8")
    assert rs.restore(mod, store) == 1
    assert (mod / "in_game" / "hand.txt").read_text(encoding="utf-8") == "hand = { changed = yes }\n"
    assert (mod / "in_game" / "a.txt").read_text(encoding="utf-8") == "a = { level = 1 }\n"


def test_a_removed_file_stays_removed_and_an_unchanged_one_stays_kept(tmp_path: Path) -> None:
    mod, store = _mod(tmp_path)
    before = rs.tree_hashes(mod)
    (mod / "in_game" / "a.txt").write_text("a = { level = 1 }\n", encoding="utf-8")
    (mod / "in_game" / "b.txt").write_text("b = { }\n", encoding="utf-8")
    rs.record(mod, store, before)
    (mod / "in_game" / "b.txt").unlink()
    assert rs.restore(mod, store) == 0
    assert not (mod / "in_game" / "b.txt").exists()
    # a second render that changes nothing keeps a.txt on record and drops b.txt
    assert rs.record(mod, store, rs.tree_hashes(mod)) == 0
    (mod / "in_game" / "a.txt").write_text("patched\n", encoding="utf-8")
    assert rs.restore(mod, store) == 1


def test_files_the_render_never_writes_are_neither_kept_nor_put_back(tmp_path: Path) -> None:
    """2026-12-25: a kept copy of pp_wb_building_caps.txt took the caps of four new buildings back out on every build."""
    mod, store = _mod(tmp_path)
    before = rs.tree_hashes(mod)
    caps = mod / "in_game/common/script_values/pp_wb_building_caps.txt"
    caps.parent.mkdir(parents=True, exist_ok=True)
    caps.write_text("old = 1\n", encoding="utf-8")
    rs.record(mod, store, before)
    assert "in_game/common/script_values/pp_wb_building_caps.txt" not in rs.kept(store)
    (store / rs.MANIFEST).write_text('["in_game/common/script_values/pp_wb_building_caps.txt"]', encoding="utf-8")
    assert rs.kept(store) == []


def test_world_builder_files_are_neither_kept_nor_put_back(tmp_path: Path) -> None:
    """2026-12-28: a kept copy of rural_buildings.txt (a World Builder copy of the vanilla file) put the sawmill's old
    location rule back on every build."""
    mod, store = _mod(tmp_path)
    before = rs.tree_hashes(mod)
    relative = "in_game/common/building_types/rural_buildings.txt"
    fresh = f"\ufeff{rs.WORLDBUILDER_HEADER}: vanilla file\nsawmill = {{ new = yes }}\n"
    path = mod / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(fresh, encoding="utf-8")
    assert rs.record(mod, store, before) == 0 and rs.kept(store) == []
    # an entry kept before this rule existed is ignored, and gone from the record after the next render
    (store / relative).parent.mkdir(parents=True, exist_ok=True)
    (store / relative).write_text(fresh.replace("new", "old"), encoding="utf-8")
    (store / rs.MANIFEST).write_text(f'["{relative}"]', encoding="utf-8")
    assert rs.kept(store) == [] and not rs.restore(mod, store)
    assert path.read_text(encoding="utf-8") == fresh


def test_without_a_recorded_render_nothing_is_touched(tmp_path: Path) -> None:
    mod, store = _mod(tmp_path)
    assert rs.restore(mod, store) is None


def test_every_render_is_recorded_and_the_finalize_restores_first() -> None:
    cli = (REPO / "src/prosper_or_perish_constructor/cli.py").read_text(encoding="utf-8")
    renders = re.findall(r'\[\s*"eu5-orchestrator", "(?:build|render)"[^\]]*\]', cli)
    assert renders
    for call in re.finditer(r'(\w+),\s*\[\s*"eu5-orchestrator", "(?:build|render)"', cli):
        assert call.group(1) == "_render_and_record", call.group(0)
    body = cli[cli.index("def _finalize_constructor_mod"):]
    assert body.index("render_snapshot.restore(") < body.index("strip_all(") < body.index("_apply_building_footprint(")
