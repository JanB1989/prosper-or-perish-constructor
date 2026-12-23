"""Events ask for goods in proportion to the mod's world (event_demand.py, 2026-12-23, Jan)."""

from __future__ import annotations

from pathlib import Path

from prosper_or_perish_constructor import event_demand as ed
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

REPO = Path(__file__).resolve().parents[1]
MOD = REPO / "mod/pp"
GAME = vanilla_root(REPO, REPO / "constructor.toml") / "game"


def test_every_event_basket_has_a_row_and_the_file_is_current() -> None:
    result = ed.apply(REPO, GAME, MOD, write=False)
    assert not result.problems, result.problems
    assert not result.changed, "run `uv run ppc event-demand apply`"


def test_no_event_asks_for_more_than_its_share_of_the_world() -> None:
    reference = ed.Reference(ed._csv(REPO / ed.REFERENCE))
    vanilla = ed.vanilla_baskets(GAME)
    rows = {r["basket"]: r for r in ed._csv(REPO / ed.ROWS)}
    text = (MOD / ed.OUTPUT).read_text(encoding="utf-8-sig")
    for name, row in rows.items():
        body = dict(ed.re.findall(r"(\w+)\s*=\s*([-\w.]+)", ed._strip(ed._block(text, text.index(f"TRY_REPLACE:{name} = {{") + len(f"TRY_REPLACE:{name} = {{")))))
        year, scale = int(row["year"]), float(row["people_scale"] or 0)
        for good, raw in vanilla[name]:
            if good in ed._KEYS:
                assert body[good] == raw
                continue
            ours = float(body[good])
            assert abs(ours) <= abs(float(raw)) and ours * float(raw) > 0, (name, good)
            made = reference.at(good, year)
            if scale:  # people of one tenth of the world add at most about a tenth of its use
                asked = abs(ours) * scale * reference.at(ed.PEOPLE, year) * 0.1
            else:
                asked = abs(ours) * float(row["markets"] or 1)
            assert asked <= made * max(0.11, 1.05 * float(row["share"] or 0)) + 0.01, (name, good, asked, made)
