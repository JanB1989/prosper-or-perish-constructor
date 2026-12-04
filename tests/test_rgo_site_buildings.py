"""Start buildings on Great Sites known at game start (worldbuilder/rgo_buildings.py, 2026-12-04): a known site on
another RGO gets the site good's main building, and the start model reads the site gate as the game does."""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

from prosper_or_perish_constructor.worldbuilder import rgo_buildings as rb

REPO = Path(__file__).resolve().parents[1]
BUILDINGS = REPO / "mod/pp/in_game/common/building_types"


class FakeSim:
    """The few things ``place_sites`` and ``mark_sites`` use: owned locations, caps, workers and the level counts."""

    def __init__(self, locations, caps, workers=99):
        self.locations = locations
        self.base = {tag: {"variables": {}} for tag in locations}
        self.caps = caps
        self.counts = defaultdict(Counter)
        self.rejections = Counter()
        self.numbers = defaultdict(lambda: {"pop_type": "laborers", "employment_size": 1.0})
        self.workers = workers
        self.site_gates = {}

    def tech_locked(self, tag, key):
        return None

    def cap(self, tag, key, gates=True):
        if gates and (tag, key) not in self.site_gates and self.locations[tag]["raw_material"] != self.caps[key][0]:
            return 0   # the building asks for its raw material; only a site gate opens it elsewhere
        return self.caps[key][1]

    def add(self, tag, key, wanted=1):
        placed = 0
        for _ in range(wanted):
            if self.counts[tag][key] >= self.cap(tag, key):
                self.rejections[key + ": cap or gate"] += 1
                break
            if self.workers < 1:
                self.rejections[key + ": workers"] += 1
                break
            self.workers -= 1
            self.counts[tag][key] += 1
            placed += 1
        return placed


def plan(sites, levels, bound=(("tin", "tin_streamworks"), ("gems", "gem_gravel_pit"))):
    return rb.Plan(levels=levels, candidates={"tin": ["tin_streamworks"], "gems": ["gem_gravel_pit"], "fish": ["fishing_village"]},
                   later_only=frozenset(), sites=sites, site_bound=frozenset(bound))


def test_a_known_site_on_another_rgo_gets_the_rgo_level_of_its_goods_building():
    sim = FakeSim({"truro": {"raw_material": "fish"}}, {"tin_streamworks": ("tin", 9)})
    p = plan({"truro": [rb.StartSite("tin", 3, 1, 9)]}, {"truro": 3})
    assert rb.mark_sites(sim, p) == 1
    assert sim.base["truro"]["variables"] == {"pp_site_tin": 3, "pp_site_age_tin": 1, "pp_site_levels_tin": 9}
    assert sim.site_gates == {("truro", "tin_streamworks"): "tin"}
    report = rb.place_sites(sim, p)
    assert sim.counts["truro"]["tin_streamworks"] == 3
    assert report["placed_levels"] == 3 and report["site_levels"] == 3 and not report["missing_by_reason"]


def test_sites_on_their_rgo_of_a_later_age_and_on_unowned_land_get_nothing():
    sim = FakeSim({"own": {"raw_material": "tin"}, "late": {"raw_material": "fish"}},
                  {"tin_streamworks": ("tin", 9), "gem_gravel_pit": ("gems", 9)})
    p = plan({"own": [rb.StartSite("tin", 1, 1, 0)], "late": [rb.StartSite("gems", 2, 3, 5)], "nobody": [rb.StartSite("tin", 1, 1, 0)]},
             {"own": 2, "late": 2})
    rb.mark_sites(sim, p)
    assert sim.site_gates == {("own", "tin_streamworks"): "tin"}   # a later-age site opens no gate at the start
    report = rb.place_sites(sim, p)
    assert report["placed_levels"] == 0
    assert report["on_their_rgo"] == 1 and report["on_unowned_land"] == 1
    assert report["missing_by_reason"] == {rb.REASON_AGE: 2}
    assert not sim.counts["own"] and not sim.counts["late"]


def test_a_site_whose_building_is_not_site_gated_keeps_the_buildings_own_gate():
    sim = FakeSim({"coast": {"raw_material": "wheat"}}, {"fishing_village": ("fish", 5)})
    p = plan({"coast": [rb.StartSite("fish", 1, 1, 0)]}, {"coast": 2}, bound=())
    rb.mark_sites(sim, p)
    assert sim.site_gates == {}
    report = rb.place_sites(sim, p)
    assert report["placed_levels"] == 0 and report["missing_by_reason"] == {rb.REASON_GATE: 2}


def test_workers_limit_the_site_levels_like_the_rgo_levels():
    sim = FakeSim({"truro": {"raw_material": "fish"}}, {"tin_streamworks": ("tin", 9)}, workers=1)
    p = plan({"truro": [rb.StartSite("tin", 1, 1, 0)]}, {"truro": 4})
    rb.mark_sites(sim, p)
    report = rb.place_sites(sim, p)
    assert report["placed_levels"] == 1 and report["missing_by_reason"] == {"workers": 3}


def test_the_candidate_table_marks_exactly_the_buildings_whose_compiled_gate_takes_a_first_age_site():
    with (REPO / rb.CANDIDATES_CSV).open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == rb._CANDIDATES_HEADER
    marked = [(r["raw_material"], r["building"]) for r in rows if r["site_gate"] == "yes"]
    assert len(marked) >= 30
    compiled = "\n".join(path.read_text(encoding="utf-8-sig") for path in sorted(BUILDINGS.glob("*.txt")))

    def block(building: str) -> str:
        """The building's compiled definition: from the pipeline's marker to the closing brace (the crop farms share
        files, and other files name buildings too)."""
        marker = compiled.find(f"eu5-building-pipeline:{building}:building")
        opening = compiled.find("{", marker) if marker >= 0 else -1
        if opening < 0:
            return ""
        depth, index = 1, opening + 1
        while depth and index < len(compiled):
            depth += {"{": 1, "}": -1}.get(compiled[index], 0)
            index += 1
        return compiled[opening:index]

    def takes_site(good: str, building: str) -> bool:
        text = block(building)
        return f"pp_great_site_allows_{good}_age_1" in text or f"pp_gs_age1_{good}__" in text

    for good, building in marked:
        assert takes_site(good, building), (good, building)
    for r in rows:
        if r["site_gate"] != "yes":
            assert not takes_site(r["raw_material"], r["building"]), (r["raw_material"], r["building"])
