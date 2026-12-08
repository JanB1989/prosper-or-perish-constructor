"""Debug overlays never reach the mod: they only add files to the live folder, and only the ones switched on."""

from pathlib import Path

import pytest

from prosper_or_perish_constructor import debug_overlay

REPO = Path(__file__).resolve().parents[1]


def _repo(tmp_path: Path, enabled: str) -> Path:
    (tmp_path / "constructor.toml").write_text(f"[debug_overlay]\nenabled = {enabled}\n", encoding="utf-8")
    source = tmp_path / "debug_overlay" / "one" / "in_game" / "common"
    source.mkdir(parents=True)
    (source / "x.txt").write_text("x = {}\n", encoding="utf-8")
    (tmp_path / "mod").mkdir()
    (tmp_path / "live").mkdir()
    return tmp_path


def test_enabled_overlay_goes_to_the_live_folder_only(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[\"one\"]")
    result = debug_overlay.apply(repo, repo / "mod", repo / "live")
    assert result.copied == (Path("in_game/common/x.txt"),)
    assert (repo / "live" / "in_game" / "common" / "x.txt").is_file()
    assert not any((repo / "mod").iterdir())


def test_overlay_off_the_list_copies_nothing(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[]")
    assert debug_overlay.apply(repo, repo / "mod", repo / "live").copied == ()
    assert not any((repo / "live").iterdir())


def test_overlay_may_not_replace_a_mod_file(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[\"one\"]")
    clash = repo / "mod" / "in_game" / "common"
    clash.mkdir(parents=True)
    (clash / "x.txt").write_text("mod", encoding="utf-8")
    with pytest.raises(ValueError, match="only add files"):
        debug_overlay.apply(repo, repo / "mod", repo / "live")


def test_missing_overlay_folder_is_an_error(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[\"gone\"]")
    with pytest.raises(ValueError, match="no folder"):
        debug_overlay.apply(repo, repo / "mod", repo / "live")


def test_no_overlay_is_enabled_in_the_tracked_config() -> None:
    import tomllib

    tracked = tomllib.loads((REPO / "constructor.toml").read_text(encoding="utf-8-sig"))
    assert tracked["debug_overlay"]["enabled"] == []


def test_overlay_files_stay_out_of_the_mod_and_the_blueprints() -> None:
    names = {p.name for p in (REPO / "debug_overlay").rglob("*") if p.is_file()}
    taken = {p.name for p in (REPO / "mod").rglob("*") if p.is_file() and p.name in names}
    assert not taken
    assert not [p for p in (REPO / "blueprints").rglob("*debug*")]
