"""Every building with a payback term is important_for_AI, so the AI scores all of a market's sites, not only those in
front of the first bad one (site_scan.py, 2026-12-22)."""

from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import script_text as st
from prosper_or_perish_constructor import site_scan

TYPES = Path("in_game/common/building_types")
MOD = Path(__file__).resolve().parents[1] / "mod" / "pp"


def _mod(tmp_path: Path, files: dict[str, str]) -> tuple[Path, Path]:
    mod, vanilla = tmp_path / "mod", tmp_path / "vanilla"
    for root, prefix in ((mod, "mod/"), (vanilla / "game", "game/")):
        (root / TYPES).mkdir(parents=True)
        for name, text in files.items():
            if name.startswith(prefix):
                (root / TYPES / name.removeprefix(prefix)).write_text(text, encoding="utf-8")
    return mod, vanilla


def test_the_flag_is_written_once_and_a_no_becomes_yes(tmp_path):
    mod, vanilla = _mod(tmp_path, {
        "mod/a.txt": "mill = {\n\tprice = p\n}\nmine = {\n\timportant_for_AI = no\n\tprice = p\n}\nfort = {\n\tprice = p\n}\n",
        "mod/b.txt": "INJECT:mill = {\n\tai_construct_weight = { value = 0 add = pp_pb_mill }\n}\n",
    })
    assert site_scan.apply(mod, vanilla, ["mill", "mine", "not_there"]) == (2, 2)
    first, second = ((mod / TYPES / name).read_text(encoding="utf-8") for name in ("a.txt", "b.txt"))
    assert "mine = {\n\timportant_for_AI = yes\n\tprice = p\n}" in first and first.count("important_for_AI") == 1
    assert second.startswith("INJECT:mill = {\n\timportant_for_AI = yes\n\tai_construct_weight")
    assert site_scan.apply(mod, vanilla, ["mill", "mine"]) == (2, 0)


def test_every_rated_building_of_the_mod_carries_the_flag():
    rated, flagged = set(), set()
    for path in sorted((MOD / TYPES).glob("*.txt")):
        text = path.read_text(encoding="utf-8-sig")
        for node in st.parse(text):
            name = node.key.split(":")[-1]
            for child in node.children or []:
                if child.key == "ai_construct_weight" and f"pp_pb_{name}" in text[child.start:child.body_end]:
                    rated.add(name)
                if child.key == site_scan.FLAG:
                    assert child.value == "yes", name
                    flagged.add(name)
    assert len(rated) > 200
    assert rated <= flagged, sorted(rated - flagged)
