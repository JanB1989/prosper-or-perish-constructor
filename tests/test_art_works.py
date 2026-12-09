"""Works of art (art_works.py): the tables are valid, the vanilla files the pass copies are the pinned ones, and the
compiled files are current."""
from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import art_works
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"


def test_art_works_tables_valid_and_files_current():
    result = art_works.apply(REPO, MOD, vanilla_root(REPO, PROJECT), write=False)
    assert not result.problems, result.problems
    assert not result.files_changed, f"run `uv run ppc art-works apply`: {result.files_changed}"


def test_every_historic_work_once_and_no_vanilla_key_reused():
    t = art_works.load(REPO)
    keys = [w["key"] for w in t.works]
    assert len(keys) == len(set(keys))
    assert all(key.startswith(t.cfg["historic"]["key_prefix"]) for key in keys)
    retyped = set(t.retype_setup) | {w["key"] for w in t.retype_event}
    assert not retyped & set(keys)


def test_later_historic_works_are_made_once():
    text = (MOD / art_works.ON_ACTION).read_text(encoding="utf-8-sig")
    t = art_works.load(REPO)
    for w in t.works:
        if not w["standing"]:
            assert f"NOT = {{ has_global_variable = {w['key']}_made }}" in text
            assert f"set_global_variable = {{ name = {w['key']}_made value = 1 }}" in text


def test_setup_copy_has_no_bom():
    assert not (MOD / art_works.SETUP).read_bytes().startswith(b"\xef\xbb\xbf")
