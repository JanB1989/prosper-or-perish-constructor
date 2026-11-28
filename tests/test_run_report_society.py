import json
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_society as rs


def _dataset(root: Path) -> Path:
    """France (1) owns Paris (control 1.0, 100k people) and Lyon (control 0.2, 300k); Burgundy (2) owns Dijon; a dead
    country (3) keeps its row and values; the -999 of Burgundy's absolutism is the save's 'none'."""
    tables = {
        "locations": {"location_id": [1, 2, 3, 4], "owner_country_id": [1, 1, 2, None], "total_population": [100.0, 300.0, 50.0, 10.0],
                      "macro_region": ["western_europe"] * 3 + [None], "super_region": ["europe"] * 3 + [None], "control": [1.0, 0.2, 0.5, 0.1]},
        "country_ai": {"country_id": [1, 2, 3], "sv_centralization_vs_decentralization": [80.0, -20.0, 0.0],
                       "sv_absolutism_vs_liberalism": [10.0, -999.0, 5.0], "war_exhaustion": [2.0, None, 1.0], "gold": [120.0, 5.0, 1.0],
                       "income": [10.0, 1.0, 1.0], "expense": [8.0, 2.0, 0.5], "total_debt": [None, 3.0, 0.0], "pi_balance": [1.0, 0.5, 0.1],
                       "ri_balance": [0.2, None, 0.0]},
        "countries": {"country_id": [1, 2, 3], "country_tag": ["FRA", "BUR", "DED"], "country_name": ["France", "Burgundy", "Dead"],
                      "capital": [1, 3, None], "stability": [50.0, -10.0, 0.0], "prestige": [20.0, 5.0, 1.0], "government_power": [100.0, 60.0, 50.0]},
        "population": {"location_id": [1, 2, 3], "pop_type": ["peasants"] * 3, "size": [100.0, 300.0, 50.0], "literacy": [20.0, 4.0, 10.0]},
    }
    dataset = root / "dataset"
    for table, data in tables.items():
        folder = dataset / "tables" / table / "playthrough_id=run"
        folder.mkdir(parents=True)
        pl.DataFrame(data).write_parquet(folder / "s1.parquet")
    return dataset


def test_land_owners_only_with_nulls_and_the_realm_measures(tmp_path: Path) -> None:
    frame = rs.save_society(_dataset(tmp_path), "run", "s1")
    rows = {r["tag"]: r for r in frame.iter_rows(named=True)}
    assert set(rows) == {"FRA", "BUR"}  # the dead country owns no land
    fra, bur = rows["FRA"], rows["BUR"]
    assert fra["centralization_vs_decentralization"] == 80.0 and bur["absolutism_vs_liberalism"] is None  # -999 is no value
    assert fra["people"] == 400.0 and fra["size"] == "s1" and fra["region"] == "western_europe"
    # control weighted by people: (1.0 x 100 + 0.2 x 300) / 400; a quarter of the people above 75 %, three quarters below 25 %
    assert fra["m_control"] == pytest.approx(40.0) and fra["m_control_high"] == pytest.approx(25.0) and fra["m_control_low"] == pytest.approx(75.0)
    assert fra["m_treasury_months"] == pytest.approx(12.0) and fra["m_debt_months"] == 0.0 and fra["m_deficit"] == 0.0
    assert bur["m_debt_months"] == pytest.approx(3.0) and bur["m_deficit"] == 100.0 and bur["m_war_exhaustion"] == 0.0
    assert fra["m_literacy"] == pytest.approx((100 * 20 + 300 * 4) / 400) and fra["m_stability"] == 50.0


def test_every_value_once_over_many_saves() -> None:
    columns = ["sv_land_vs_naval", "sv_centralization_vs_decentralization", "people"] * 3
    assert rs.value_keys(columns) == ["centralization_vs_decentralization", "land_vs_naval"]


def test_weighted_quantiles() -> None:
    values = np.array([-50.0, 0.0, 50.0, np.nan])
    by_people = rs.weighted_quantiles(values, np.array([10.0, 10.0, 80.0, 5.0]))
    assert by_people["q50"] == 50.0 and by_people["q16"] == 0.0 and by_people["q025"] == -50.0  # cumulative 0.1, 0.2, 1.0
    once = rs.weighted_quantiles(values, np.ones(4))
    assert once["q50"] == 0.0 and once["q975"] == 50.0
    assert rs.weighted_quantiles(np.array([1.0, np.nan]), np.ones(2))["q50"] is None  # too few countries


def test_page_data_and_markup(tmp_path: Path) -> None:
    from prosper_or_perish_constructor.run_report import Labels
    from prosper_or_perish_constructor.run_report_society_page import SOCIETY_JS, society_page_html

    dataset = _dataset(tmp_path)
    locations = pl.read_parquet(dataset / "tables" / "locations" / "playthrough_id=run" / "s1.parquet").with_columns(
        pl.lit("s1").alias("snapshot_id"), pl.lit(0.0).alias("unemployed_peasants"))
    run = SimpleNamespace(playthrough_id="run", name="Run x", years=(1337, 1337), labels=Labels(), locations=locations,
                          snapshots=pl.DataFrame({"snapshot_id": ["s1"], "year": [1337], "date": ["1337.4.1"], "date_sort": [13370401]}))
    out = tmp_path / "out"
    out.mkdir()
    built = rs.build_society_data(run, dataset, out, cache=tmp_path / "cache", log=lambda _: None)
    ids = [v["id"] for v in built["values"]]
    assert ids[0] == "centralization_vs_decentralization" and "m_control" in ids and built["values"][0]["left"] == "Centralization"
    text = (out / "society" / "summary.js").read_text(encoding="utf-8")
    summary = json.loads(text[text.index("=", text.index("]")) + 1:].rstrip().rstrip(";"))
    assert "w" in summary["0"]["centralization_vs_decentralization"]  # two countries: under the band minimum, no quantiles yet
    assert summary["0"]["centralization_vs_decentralization"]["w"]["q50"] == [None]
    page = society_page_html("r", (1, 2))
    dup = [k for k, n in Counter(re.findall(r"""<[a-z0-9]+[^<>]*?\bid=["']?([A-Za-z0-9_-]+)""", page)).items() if n > 1]
    assert dup == []
    boxes = set(re.findall(r"""<div id=["']?([A-Za-z0-9_-]+)["']? class=["']?(?:chart|svgrid)""", page))
    drawn = set(re.findall(r"""\b(?:band|chart)\('([a-z]+)'""", SOCIETY_JS))
    assert {"big", "hist"} <= drawn <= boxes and {"grid", "grid2"} <= boxes
    assert not re.search(r"""<[a-z][^<>]*=[A-Za-z0-9_{}.-]+/>""", page)


def test_slider_ends_come_from_the_values_own_name_not_from_each_word() -> None:
    # 2026-11-28: "naval" is also the key of the good Naval Supplies; the page read "Land vs Naval Supplies"
    import inspect

    from prosper_or_perish_constructor import run_report_society

    source = inspect.getsource(run_report_society.build_society_data)
    assert "labels._text(key)" in source
    assert "labels._text(left)" not in source and "labels._text(text)" not in source
