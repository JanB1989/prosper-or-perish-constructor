"""Shared test setup."""

from __future__ import annotations

from pathlib import Path

import pytest

from prosper_or_perish_constructor import sync_log


@pytest.fixture(autouse=True)
def _private_sync_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # a test that runs `ppc sync` with a fake deploy must never write the machine's real sync log (sync_log.py): the
    # run report names a run's build from it (2026-12-17: test_smart_sync_reruns_world_builder... wrote 18 lines)
    monkeypatch.setenv(sync_log.LOG_ENV, str(tmp_path / "syncs.jsonl"))
