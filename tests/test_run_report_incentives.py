"""The run report's incentives page: what is held, what was built, what the estates paid, on a two-save run."""

from __future__ import annotations

import csv
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import estate_copay
from prosper_or_perish_constructor import run_report_incentives as inc
from prosper_or_perish_constructor.run_report_incentives_page import incentives_page_html
from prosper_or_perish_constructor.run_report_nav import PAGES

REPO = Path(__file__).resolve().parents[1]
PROJECT = REPO / "constructor.toml"
PID = "testrun"


class _Labels:
    def _text(self, key: str) -> str | None:
        return None

    def country(self, tag: str | None, name: str | None) -> str:
        return name or tag or "?"


def _write(dataset: Path, table: str, snapshot: str, frame: pl.DataFrame) -> None:
    folder = dataset / "tables" / table / f"playthrough_id={PID}"
    folder.mkdir(parents=True, exist_ok=True)
    frame.write_parquet(folder / f"{snapshot}.parquet")


def test_every_source_is_a_known_kind() -> None:
    config = estate_copay.load_config(REPO, PROJECT)
    kinds = {tool.key: inc._tool_kind(tool) for tool in config.tools}
    assert {kind for kind, _ in kinds.values()} <= {"societal", "privilege", "law", "industry"}
    assert all(name for _, name in kinds.values())


def test_size_scope() -> None:
    assert [inc.size_scope(n) for n in (0, 1, 4, 5, 29, 30, 99, 100, 900)] == [None, "s1", "s1", "s2", "s2", "s3", "s3", "s4", "s4"]


def test_the_page_is_in_the_navigation() -> None:
    assert ("Economy", "incentives.html", "Incentives") in PAGES


def test_built_gold_payments_and_holders(tmp_path: Path) -> None:
    """Country 1 holds a privilege with a cut and builds in its group, country 2 holds nothing and builds the same."""
    config = estate_copay.load_config(REPO, PROJECT)
    with (REPO / inc.GROUPS_CSV).open(encoding="utf-8") as handle:
        building_of = {}
        for row in csv.DictReader(handle):
            building_of.setdefault(row["group"], row["building"])
    tool = next(t for t in config.tools if inc._tool_kind(t)[0] == "privilege" and t.cuts and t.cuts[0][0] in building_of)
    group, cut = tool.cuts[0]
    estate = next(g.estate for g in config.groups if g.key == group)
    other = next(b for g, b in building_of.items() if g not in {c[0] for c in tool.cuts} and g)
    building = building_of[group]
    for snapshot, built in (("s0", 0.0), ("s1", 1000.0)):
        _write(tmp_path, "locations", snapshot, pl.DataFrame({"location_id": [1, 2], "owner_country_id": [1, 2], "total_population": [10.0, 30.0]}))
        _write(tmp_path, "country_government", snapshot,
               pl.DataFrame({"country_id": [1], "kind": ["privilege"], "object": [inc._tool_kind(tool)[1]]}))
        _write(tmp_path, "countries", snapshot, pl.DataFrame({"country_id": [1, 2], "country_tag": ["AAA", "BBB"], "country_name": ["Alpha", "Beta"]}))
        _write(tmp_path, "building_investment", snapshot, pl.DataFrame({
            "location_id": [1, 1, 2, 2], "building_type": [building, other, building, other],
            "investment": [500.0 + built, 500.0 + built, 500.0 + built / 2, 500.0 + built * 1.5], "cost_factor": [1.0] * 4}))
        _write(tmp_path, inc.COUNTERS, snapshot, pl.DataFrame({
            "country_id": [1, 1], "name": [f"pp_cp_paid_{estate}", f"pp_cp_orders_{estate}"], "value": [built * cut / 2, built / 100]}))
    run = SimpleNamespace(playthrough_id=PID, name="Test run", labels=_Labels(),
                          snapshots=pl.DataFrame({"snapshot_id": ["s0", "s1"], "year": [1400, 1405]}))
    data = inc.build_incentives_data(run, tmp_path, REPO, PROJECT, log=lambda _line: None)
    assert data is not None
    world = data["data"]["all"]
    assert world["total"] == [4000.0]
    assert world["groups"][group]["gold"] == [1500.0]
    assert world["groups"][group]["wanted"] == [pytest.approx(1000.0 * cut, abs=0.1)]
    assert world["groups"][group]["paid"] == [pytest.approx(500.0 * cut, abs=0.1)]  # the estate had the gold for half
    assert world["estates"][estate]["paid"] == [pytest.approx(500.0 * cut, abs=0.1)]
    assert world["estates"][estate]["orders"] == [10.0]
    held = world["tools"][tool.key]
    assert held["share"] == [0.5, 0.5]
    assert held["paid"] == round(500.0 * cut)
    assert held["holders"][:2] == [1000, 2000] and held["rest"] == [500, 2000]
    assert held["same"] == [1000, 500]  # country 1 put 1,000 of 2,000 there, at country 2's share it would be 500
    band = world["groups"][group]["bands"]
    assert band[0] == [500, 2000] and band[1][0] + band[2][0] == 1000
    assert data["data"]["s1"]["total"] == [4000.0] and data["data"]["s4"]["total"] == [0.0]
    assert [c["name"] for c in data["topCountries"]] == ["Alpha", "Beta"]
    page = incentives_page_html("Test run", (1400, 1405), data)
    assert "What the countries chose" in page and tool.name.split(":")[0] in page


def test_no_counters_no_page(tmp_path: Path) -> None:
    run = SimpleNamespace(playthrough_id=PID, name="Test run", labels=_Labels(),
                          snapshots=pl.DataFrame({"snapshot_id": ["s0", "s1"], "year": [1400, 1405]}))
    assert inc.build_incentives_data(run, tmp_path, REPO, PROJECT, log=lambda _line: None) is None
    assert inc.write_incentives_page(run, tmp_path, repo=REPO, project=PROJECT, dataset=tmp_path, log=lambda _line: None) is None
