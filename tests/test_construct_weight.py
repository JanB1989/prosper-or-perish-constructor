"""construct_weight.py: the one writer of ai_construct_weight in finalize (2026-12-14, Jan: one responsibility, and a
doubled or misplaced term must stop the build, never pass silently)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import construct_weight as cw
from prosper_or_perish_constructor import render_snapshot as rs
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
MOD = REPO / "mod" / "pp"
SRC = REPO / "src" / "prosper_or_perish_constructor"


def _mod(tmp_path: Path, text: str, name: str = "b.txt") -> Path:
    (tmp_path / "game").mkdir(exist_ok=True)
    mod = tmp_path / "mod"
    (mod / cw.BUILDING_TYPES).mkdir(parents=True, exist_ok=True)
    (mod / cw.BUILDING_TYPES / name).write_text(text, encoding="utf-8")
    return mod


def _text(mod: Path, name: str = "b.txt") -> str:
    return (mod / cw.BUILDING_TYPES / name).read_text(encoding="utf-8")


def _ledger(*terms: tuple[str, str, str]) -> cw.Ledger:
    ledger = cw.Ledger()
    for building, source, value in terms:
        ledger.add(building, source, value)
    return ledger


BOTH = (("mine", "market_short", "pp_market_short_iron"), ("mine", "estate_copay", "pp_pb_mine"))


# ---------------------------------------------------------------- the ledger


def test_a_source_gives_a_building_one_term_with_its_own_prefix() -> None:
    ledger = cw.Ledger()
    ledger.add("mine", "estate_copay", "pp_pb_mine")
    with pytest.raises(cw.WeightError, match="second term"):
        ledger.add("mine", "estate_copay", "pp_pb_mine")
    with pytest.raises(cw.WeightError, match="does not start with"):
        ledger.add("mine", "market_short", "pp_pb_mine")
    with pytest.raises(cw.WeightError, match="unknown weight source"):
        ledger.add("mine", "somebody", "pp_x")


def test_terms_come_in_source_order_whatever_order_they_were_handed_in() -> None:
    assert _ledger(*BOTH).values("mine") == ["pp_pb_mine", "pp_market_short_iron"]


# ---------------------------------------------------------------- writing


def test_terms_go_last_into_the_weight_and_a_second_write_is_refused(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "mine = {\n\tai_construct_weight = {\n\t\tvalue = 5\n\t\tdivide = 2\n\t}\n}\n")
    cw.write(mod, tmp_path, _ledger(*BOTH))
    assert "\t\tdivide = 2\n\t\tadd = pp_pb_mine\n\t\tadd = pp_market_short_iron\n\t}" in _text(mod)
    with pytest.raises(cw.WeightError, match="already there before the writer ran"):
        cw.write(mod, tmp_path, _ledger(*BOTH))  # finalize on finalized output: refused, not doubled


def test_a_one_line_weight_stays_on_its_line(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "mine = {\n\tai_construct_weight = { value = 5 }\n}\n")
    cw.write(mod, tmp_path, _ledger(*BOTH))
    assert "\tai_construct_weight = { value = 5 add = pp_pb_mine add = pp_market_short_iron }\n" in _text(mod)


def test_terms_stand_before_the_veto_and_its_comment(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "farm = {\n    ai_construct_weight = {\n        value = 5\n        # no hands\n"
                         "        if = { limit = { x < 1 } multiply = 0 subtract = 10000 }\n    }\n}\n")
    cw.write(mod, tmp_path, _ledger(("farm", "estate_copay", "pp_pb_farm")))
    assert "value = 5\n        add = pp_pb_farm\n        # no hands\n        if = {" in _text(mod)


def test_a_building_without_a_weight_gets_one_and_others_nothing(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "mine = {\n\tprice = x\n}\nfort = {\n\tprice = y\n}\n")
    result = cw.write(mod, tmp_path, _ledger(BOTH[0]))
    assert result.new_blocks == 1
    assert _text(mod) == ("mine = {\n\tprice = x\n\tai_construct_weight = {\n\t\tvalue = 0\n\t\tadd = pp_market_short_iron\n"
                          "\t}\n}\nfort = {\n\tprice = y\n}\n")


def test_the_weight_that_counts_is_the_inject_after_the_definition(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "mine = {\n\tai_construct_weight = { value = 1 }\n}\n", "a.txt")
    (mod / cw.BUILDING_TYPES / "b.txt").write_text("INJECT:mine = {\n\tai_construct_weight = { value = 2 }\n}\n", encoding="utf-8")
    cw.write(mod, tmp_path, _ledger(BOTH[0]))
    assert "pp_market_short" not in _text(mod, "a.txt")
    assert "{ value = 2 add = pp_market_short_iron }" in _text(mod, "b.txt")


def test_a_vanilla_weight_is_copied_into_the_mod_inject_with_the_terms(tmp_path: Path) -> None:
    game = tmp_path / "game" / cw.BUILDING_TYPES
    game.mkdir(parents=True)
    (game / "00_vanilla.txt").write_text("mine = {\n\tai_construct_weight = {\n\t\tvalue = 7\n\t}\n}\n", encoding="utf-8")
    mod = _mod(tmp_path, "INJECT:mine = {\n\tprice = x\n}\n")
    result = cw.write(mod, tmp_path, _ledger(BOTH[0]))
    assert result.vanilla_copies == ["mine"]
    assert "\tai_construct_weight = {\n\t\tvalue = 7\n\t\tadd = pp_market_short_iron\n\t}\n" in _text(mod)


def test_a_building_the_mod_does_not_touch_is_skipped_and_an_unknown_one_stops(tmp_path: Path) -> None:
    game = tmp_path / "game" / cw.BUILDING_TYPES
    game.mkdir(parents=True)
    (game / "00_vanilla.txt").write_text("mine = {\n\tprice = x\n}\n", encoding="utf-8")
    mod = _mod(tmp_path, "")
    assert cw.write(mod, tmp_path, _ledger(BOTH[0])).skipped == {"market_short": {"mine": "the mod has no block of it"}}
    with pytest.raises(cw.WeightError, match="no such building"):
        cw.write(mod, tmp_path, _ledger(("ghost", "market_short", "pp_market_short_iron")))


def test_crlf_and_bom_files_keep_them(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "")
    (mod / cw.BUILDING_TYPES / "b.txt").write_bytes("﻿mine = {\r\n\tai_construct_weight = {\r\n\t\tvalue = 5\r\n\t}\r\n}\r\n".encode())
    cw.write(mod, tmp_path, _ledger(BOTH[0]))
    data = (mod / cw.BUILDING_TYPES / "b.txt").read_bytes()
    assert data.startswith("﻿mine".encode()) and b"\t\tadd = pp_market_short_iron\r\n\t}" in data


def test_a_pass_that_changed_a_weight_since_the_render_stops_the_build(tmp_path: Path) -> None:
    mod = _mod(tmp_path, "mine = {\n\tai_construct_weight = { value = 1 }\n}\n")
    store = tmp_path / "store"
    rs.record(mod, store, {})
    (mod / cw.BUILDING_TYPES / "b.txt").write_text("mine = {\n\tai_construct_weight = { value = 1 add = 3 }\n}\n", encoding="utf-8")
    with pytest.raises(cw.WeightError, match="b.txt: mine"):
        cw.write(mod, tmp_path, _ledger(BOTH[0]), store)


def test_the_check_names_every_broken_rule(tmp_path: Path) -> None:
    mod = _mod(tmp_path, (
        "a = {\n\tai_construct_weight = { value = 0 add = pp_pb_a add = pp_pb_a }\n}\n"
        "b = {\n\tai_construct_weight = { value = 0 add = pp_market_short_x add = pp_pb_b }\n}\n"
        "c = {\n\tai_construct_weight = { value = 0 if = { multiply = 0 } add = pp_pb_c }\n}\n"
        "d = {\n\tai_construct_weight = { value = 0 }\n\tai_construct_weight = { value = 1 }\n}\n"))
    problems = "\n".join(cw.check(mod, tmp_path))
    assert "a: a term stands twice" in problems
    assert "b: terms out of order" in problems
    assert "c: a term stands after the veto" in problems
    assert "d: 2 ai_construct_weight blocks" in problems


# ---------------------------------------------------------------- the built mod and the code


def test_the_built_mod_keeps_every_rule() -> None:
    assert cw.check(MOD, vanilla_root(REPO, PROJECT)) == []


def test_every_producer_carries_its_short_market_term_and_every_payback_term_once() -> None:
    text = "".join(path.read_text(encoding="utf-8-sig") for path in (MOD / cw.BUILDING_TYPES).glob("*.txt"))
    payback = re.findall(r"add = (pp_pb_\w+)", text)
    assert len(payback) > 200 and len(payback) == len(set(payback))
    assert len(re.findall(r"add = pp_market_short_\w+", text)) > 200


def test_no_pass_but_the_writer_writes_a_weight_term() -> None:
    """Only construct_weight.py inserts into ai_construct_weight in finalize: a pass that wants a term hands it over."""
    writers = []
    for path in SRC.glob("*.py"):
        if path.name == "construct_weight.py":
            continue
        code = path.read_text(encoding="utf-8")
        if re.search(r"add = \{value\}|ai_construct_weight = \{\{ value = 0 add|_add_weight\(", code):
            writers.append(path.name)
    assert writers == []


def test_finalize_writes_the_weights_once_and_guards_them_to_the_end() -> None:
    cli = (SRC / "cli.py").read_text(encoding="utf-8")
    body = cli[cli.index("def _finalize_constructor_mod"):]
    body = body[: body.index("\ndef ")]
    assert body.count("construct_weight.write(") == 1
    assert body.index("estate_copay.apply(") < body.index("market_short_weight.apply(") < body.index("construct_weight.write(")
    assert body.index("construct_weight.write(") < body.index("payback_weight.apply(")
    assert "raise SystemExit(\"Finalize needs the render output" in body
    assert body.rstrip().endswith("(construct_weight.py).\")")
