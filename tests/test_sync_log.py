"""The sync log names the build a run played on (sync_log.py, run_report.build_row)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import polars as pl

from prosper_or_perish_constructor import sync_log
from prosper_or_perish_constructor.run_report import RunData, build_row


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    run = lambda *a: subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True)  # noqa: E731
    run("init", "-q", "-b", "0.11")
    run("config", "user.email", "t@example.invalid")
    run("config", "user.name", "t")
    run("remote", "add", "origin", "git@github.com:JanB1989/prosper-or-perish-constructor.git")
    (repo / "config").mkdir()
    (repo / "config" / "a.toml").write_text("x = 1\n")
    (repo / "mod").mkdir()
    (repo / "mod" / "b.txt").write_text("b\n")
    run("add", ".")
    run("commit", "-qm", "First commit")
    return repo


def test_record_names_commit_branch_and_ignores_generated_changes(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "mod" / "b.txt").write_text("rebuilt\n")
    log = tmp_path / "syncs.jsonl"
    entry = sync_log.record(repo, Path("/live"), ("estate_upkeep_plus10",), path=log, now=1000.0)
    assert entry["branch"] == "0.11" and len(entry["commit"]) == 40 and entry["subject"] == "First commit"
    assert entry["dirty_sources"] == 0  # mod/ is generated output
    assert entry["repo_url"] == "https://github.com/JanB1989/prosper-or-perish-constructor"
    (repo / "config" / "a.toml").write_text("x = 2\n")
    second = sync_log.record(repo, Path("/live"), path=log, now=2000.0)
    assert second["dirty_sources"] == 1 and second["dirty_examples"] == ["config/a.toml"]
    assert [e["time"] for e in sync_log.load(log)] == [1000.0, 2000.0]
    assert sync_log.commit_url(entry).endswith(f"/commit/{entry['commit']}")


def test_run_build_is_the_last_sync_before_the_first_save() -> None:
    entries = [{"time": t, "commit": c} for t, c in ((10, "a"), (50, "b"), (150, "c"), (400, "d"))]
    found = sync_log.run_build([100, 200, 300], entries)
    assert found is not None and found.build["commit"] == "b"
    assert [e["commit"] for e in found.during] == ["c"]
    assert sync_log.run_build([5, 6], entries).build is None
    assert sync_log.run_build([], entries) is None


def test_report_header_shows_date_commit_link_and_warnings() -> None:
    snapshots = pl.DataFrame({"snapshot_id": ["s1", "s2"], "mtime": [1_765_700_000.0, 1_765_710_000.0]})
    run = RunData("p", "Run p", snapshots, pl.DataFrame(), pl.DataFrame(), pl.DataFrame(), pl.DataFrame())
    entry = {"time": 1_765_699_000.0, "commit": "ea011e8670000000000000000000000000000000", "branch": "estate-copay",
             "subject": "One writer", "repo_url": "https://github.com/JanB1989/prosper-or-perish-constructor",
             "dirty_sources": 2, "debug_overlays": ["x"]}
    later = {**entry, "time": 1_765_705_000.0, "dirty_sources": 0, "debug_overlays": []}
    row = build_row(run, [entry, later])
    assert "Played " in row and "ea011e867" in row and "/commit/ea011e867" in row and "estate-copay" in row
    assert "2 uncommitted source file(s)" in row and "debug overlay x" in row
    assert "1 more sync(s) during the run" in row
    assert "not recorded" in build_row(run, [])
