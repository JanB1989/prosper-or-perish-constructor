"""Goods demand by age reaches the pops (2026-12-04, Jan).

EU5 1.4.9 reads an age's ``goods_demand`` block only for the age tooltip; the keys work in the age's ``modifier`` block
(country modifiers). The mod repeats vanilla's per-age values there. This keeps the two equal, so a game update that
changes vanilla's values is seen, and keeps the mod's own lines out of the dead block.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOD_AGES = ROOT / "mod/pp/in_game/common/age/pp_age_adjustments.txt"


def _vanilla_ages() -> str:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    return (vanilla_root(ROOT, ROOT / "constructor.toml") / "game/in_game/common/age/00_default.txt").read_text(encoding="utf-8-sig")


def _blocks(text: str, prefix: str = "") -> dict[str, str]:
    out = {}
    for m in re.finditer(rf"(?m)^{prefix}(age_\d_\w+) = \{{", text):
        depth, i = 1, m.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        out[m.group(1)] = text[m.end():i]
    return out


def _sub(body: str, name: str) -> str:
    m = re.search(rf"(?m)^	{name} = \{{", body)
    if not m:
        return ""
    return body[m.end():body.index(chr(10) + chr(9) + chr(125), m.end())]


def _demand(block: str) -> dict[str, float]:
    return {g: float(v) for g, v in re.findall(r"global_(\w+)_pop_demand\s*=\s*(-?[0-9.]+)", block)}


# The mod's own values (2026-12-09, Jan: vanilla's late tea fashion reached East Asia, which drank tea from 1337 and
# then wanted twice the tea it made; "massively reduced").
# Cloves and pepper: history bought about the same all through, so the higher base fades late (2026-12-23, Jan).
# Coffee, tobacco, cocoa, chili, firearms: the low bar opens them early, these lines hold them back (2026-12-24, Jan).
PP_OWN = {"age_2_renaissance": {"firearms": -0.75},
          "age_3_discovery": {"coffee": -0.75, "firearms": -0.5},
          "age_4_reformation": {"coffee": -0.75, "tobacco": -0.5, "cocoa": -0.5, "chili": -0.5},
          "age_5_absolutism": {"tea": 0.25, "coffee": -0.25, "tobacco": 0.5, "cloves": -0.5, "pepper": -0.5},
          "age_6_revolutions": {"tea": 0.5, "cloves": -0.85, "pepper": -0.75}}


def test_age_modifier_blocks_repeat_vanillas_goods_demand() -> None:
    vanilla = _blocks(_vanilla_ages())
    mod = _blocks(MOD_AGES.read_text(encoding="utf-8-sig"), "TRY_INJECT:")
    assert set(mod) == set(vanilla) and len(mod) == 6
    for age, body in vanilla.items():
        want = {g: v for g, v in _demand(_sub(body, "goods_demand")).items() if v} | PP_OWN.get(age, {})
        got = _demand(_sub(mod[age], "modifier"))
        got.pop("fur", None)   # the mod's own medieval fur fashion
        assert got == want, age
        assert not _demand(_sub(body, "modifier")), f"vanilla's {age} modifier block carries goods demand now: it would count twice"


def test_no_mod_line_sits_in_the_dead_goods_demand_block() -> None:
    for age, body in _blocks(MOD_AGES.read_text(encoding="utf-8-sig"), "TRY_INJECT:").items():
        assert not re.search(r"(?m)^\s*goods_demand\b", body), age


def test_known_goods_bar_is_low_in_every_age_and_late_goods_are_held_back() -> None:
    """2026-12-24, Jan: one bar serves every good, so it is low from the start (medieval spices) and the goods history
    took up later grow in by their own age lines, which never fall from one age to the next."""
    vanilla = _blocks(_vanilla_ages())
    mod = _blocks(MOD_AGES.read_text(encoding="utf-8-sig"), "TRY_INJECT:")
    bar = r"(?m)^	known_goods_demand_threshold = (\S+)"
    assert [re.findall(bar, vanilla[a]) for a in sorted(vanilla)] == [["100"], ["80"], ["60"], ["40"], ["20"], ["10"]]
    assert [re.findall(bar, mod[a]) for a in sorted(mod)] == [["4"]] * 5 + [["2"]]
    for good in ("coffee", "tobacco"):
        late = [_demand(_sub(mod[a], "modifier")).get(good, 0.0) for a in sorted(mod)[3:]]
        assert late == sorted(late) and late[0] <= -0.5 and late[-1] > 1, good
