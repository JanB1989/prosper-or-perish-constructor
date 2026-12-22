"""A run is played with every DLC and the right mods, or it is stopped (run_setup.py)."""

import json
from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor import run_setup as rs

DLCS = ("d000_shared", "d008_fate_of_the_phoenix", "d009_across_the_pillars")
GOOD = rs.Setup(DLCS, (rs.MOD_NAME,))


def write_save(path: Path, dlcs=DLCS, mods=(rs.MOD_NAME,)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("SAV0300\nmetadata={\n\tenabled_dlcs={ " + " ".join(f'"{d}"' for d in dlcs) + " }\n\tplayset={\n\t\tlatest_mods_used={ "
                    + " ".join(f'"{m}"=0.10.0' for m in mods) + " }\n\t}\n}\n")
    return path


def write_userdir(root: Path, dlcs=DLCS, off=(), folder=rs.MOD_FOLDER, loaded=(rs.MOD_NAME,)) -> Path:
    (root / "logs").mkdir(parents=True)
    (root / "save games").mkdir()
    playset = {"name": "Headless", "isActive": True, "orderedListMods": [{"path": f"C:/x/mod/{folder}/", "isEnabled": True}],
               "DLC": [{"paradoxAppId": d, "isEnabled": d not in off} for d in dlcs]}
    (root / "playsets.json").write_text(json.dumps({"playsets": [playset]}))
    (root / "logs" / "debug.log").write_text("".join(
        f"[20:31:05][dlc_reloadable.cpp:390]: Mod {m} (id) version 1.4.* successfully matched game version 1.4.10.\n" for m in loaded))
    return root


def watch(userdir: Path) -> tuple[bool, list[str], str]:
    stopped: list[str] = []
    said: list[str] = []
    ok = rs.guard(userdir, stop=lambda: stopped.append("stop"), installed=DLCS, settle=0, load_wait=0.05, save_wait=0.05,
                  poll=0.01, log=said.append)
    return ok, stopped, "\n".join(said)


def test_problems_name_every_missing_dlc_and_wrong_mod() -> None:
    assert rs.problems(GOOD, DLCS) == []
    assert rs.problems(rs.Setup(DLCS, (rs.MOD_NAME, "PP Observer Auto Pause")), DLCS) == []
    wrong = rs.problems(rs.Setup(DLCS[:1], ("Construction Manager",)), DLCS)
    assert wrong == ["DLC off: Fate of the Phoenix", "DLC off: Across the Pillars", "mod missing: Prosper or Perish",
                     "extra mod: Construction Manager"]


def test_a_right_run_is_verified_by_its_first_save_and_goes_on(tmp_path: Path) -> None:
    userdir = write_userdir(tmp_path / "run")
    write_save(userdir / "save games" / "a.eu5")
    ok, stopped, said = watch(userdir)
    assert ok and not stopped and "RUN VERIFIED" in said


@pytest.mark.parametrize("case", ["dlc_off", "wrong_folder", "wrong_loaded", "save_differs", "nothing_loaded", "no_save"])
def test_anything_wrong_or_unproven_stops_the_run(tmp_path: Path, case: str) -> None:
    kwargs = {"dlc_off": {"off": DLCS[1:2]}, "wrong_folder": {"folder": "Other"}, "wrong_loaded": {"loaded": ("Other",)},
              "nothing_loaded": {"loaded": ()}}.get(case, {})
    userdir = write_userdir(tmp_path / "run", **kwargs)
    if case != "no_save":
        write_save(userdir / "save games" / "a.eu5", dlcs=DLCS[:1] if case == "save_differs" else DLCS)
    ok, stopped, said = watch(userdir)
    assert not ok and stopped == ["stop"] and "RUN STOPPED" in said


def test_a_half_written_save_is_not_read_as_wrong(tmp_path: Path) -> None:
    half = tmp_path / "half.eu5"
    half.write_text("SAV0300\nmetadata={\n\tdate=1342.4.1\n")
    assert rs.save_setup(half) is None


def test_the_live_mod_has_to_be_the_working_branch_without_overlays() -> None:
    assert rs.sync_problems({"branch": "0.11", "debug_overlays": []}, "0.11") == []
    assert "0.10" in rs.sync_problems({"branch": "0.10"}, "0.11")[0]
    assert "x" in rs.sync_problems({"branch": "0.11", "debug_overlays": ["x"]}, "0.11")[0]
    assert rs.sync_problems(None, "0.11")


def test_the_dataset_keeps_the_setup_and_the_report_shows_it(tmp_path: Path) -> None:
    good, bad = write_save(tmp_path / "s" / "good.eu5"), write_save(tmp_path / "s" / "bad.eu5", dlcs=DLCS[:1])
    rows = [("g", "g1", 1342, str(good)), ("b", "b1", 1342, str(bad)), ("gone", "x1", 1342, str(tmp_path / "gone.eu5"))]
    pl.DataFrame(rows, schema=["playthrough_id", "snapshot_id", "year", "path"], orient="row").write_parquet(tmp_path / "manifest.parquet")
    said: list[str] = []
    rs.record_dataset(tmp_path, DLCS, said.append)
    assert any("WARNING" in line for line in said)
    good.unlink()  # a recorded run stays recorded when its saves are deleted
    rs.record_dataset(tmp_path, DLCS, said.append)
    assert "All DLCs on" in rs.row(tmp_path, "g") and "warn" not in rs.row(tmp_path, "g")
    assert "Wrong setup" in rs.row(tmp_path, "b") and "Across the Pillars" in rs.row(tmp_path, "b")
    assert "not recorded" in rs.row(tmp_path, "gone")
