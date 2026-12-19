from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_bankruptcy as rb
from prosper_or_perish_constructor import run_report_overview as ro

SAVES = {"s1": 13420401, "s2": 13470401, "s3": 13520401}
# country -> per save (bankrupt, estate debt, foreign debt, locations)
COUNTRIES = {
    # a village state: bankrupt in 1340, again the day that one ends, and again in 1350: one bankruptcy going on
    1: [("1340.2.1", 0.0, 0.0, 1), ("1345.2.1", 2.0, 0.0, 1), ("1350.2.1", 3.0, 0.0, 1)],
    # an empire: bankrupt once, in 1349, with the debt of the save before
    2: [(None, 100.0, 50.0, 300), (None, 400.0, 200.0, 300), ("1349.6.15", 10.0, 0.0, 280)],
    # went bankrupt before the game began: not counted; gone by the last save, with debt left on it
    3: [("1335.1.1", 0.0, 0.0, 5), ("1335.1.1", 7.0, 0.0, 5), ("1335.1.1", 7.0, 0.0, 0)],
    # bankrupt in 1341 and, more than 62 months later, in 1351: two bankruptcies
    4: [("1341.5.1", 1.0, 0.0, 2), ("1341.5.1", 6.0, 0.0, 2), ("1351.9.1", 0.0, 0.0, 2)],
}


def _dataset(root: Path, tables: tuple[str, ...] = ("country_ai", "country_budget", "countries")) -> Path:
    dataset = root / "dataset"
    for i, (snapshot, date_sort) in enumerate(SAVES.items()):
        rows = {c: v[i] for c, v in COUNTRIES.items()}
        ids = list(rows)
        frames = {
            "country_ai": {"country_id": ids, "bankrupt": [rows[c][0] for c in ids], "total_debt": [rows[c][1] + rows[c][2] for c in ids]},
            "country_budget": {"country_id": ids, "bond_debt": [0.0] * len(ids), "estate_debt": [rows[c][1] for c in ids],
                               "foreign_debt": [rows[c][2] for c in ids]},
            "countries": {"country_id": ids, "owned_locations_count": [rows[c][3] for c in ids]},
        }
        for table in tables:
            folder = dataset / "tables" / table / "playthrough_id=run"
            folder.mkdir(parents=True, exist_ok=True)
            pl.DataFrame(frames[table], schema_overrides={"bankrupt": pl.String} if table == "country_ai" else None).with_columns(
                pl.lit(snapshot).alias("snapshot_id"), pl.lit(date_sort).alias("date_sort")).write_parquet(folder / f"{snapshot}.parquet")
    return dataset


def _run() -> SimpleNamespace:
    return SimpleNamespace(playthrough_id="run", snapshots=pl.DataFrame({
        "snapshot_id": list(SAVES), "year": [d // 10000 for d in SAVES.values()], "date_sort": list(SAVES.values())}))


def test_declarations_chain_into_bankruptcies_and_carry_the_debt_of_the_save_before(tmp_path: Path) -> None:
    found = rb.declarations(rb.country_debts(_dataset(tmp_path), "run"))
    rows = {(c, d): (new, estate, foreign) for c, d, new, estate, foreign in found.select(
        "country_id", "bankrupt", "new_episode", "estate_debt", "foreign_debt").iter_rows()}
    assert rows == {
        (1, "1340.2.1"): (True, 0.0, 0.0),  # no save before it
        (1, "1345.2.1"): (False, 0.0, 0.0),  # 60 months on: the same bankruptcy
        (1, "1350.2.1"): (False, 2.0, 0.0),
        (2, "1349.6.15"): (True, 400.0, 200.0),
        (4, "1341.5.1"): (True, 0.0, 0.0),
        (4, "1351.9.1"): (True, 6.0, 0.0),  # 124 months on: a new one
    }


def test_figures_per_window_and_per_save(tmp_path: Path) -> None:
    fig = rb.bankruptcy_figures(_run(), _dataset(tmp_path))
    w, s = fig["windows"], fig["saves"]
    assert w["declarations"] == [2.0, 1.0, 3.0] and w["episodes"] == [2.0, 0.0, 2.0]
    assert w["estate_debt"] == pytest.approx([0.0, 0.0, 408.0]) and w["foreign_debt"] == pytest.approx([0.0, 0.0, 200.0])
    # the debt of all countries with land: the one that is gone in the last save is left out
    assert s["estate_debt"] == pytest.approx([101.0, 415.0, 13.0]) and s["foreign_debt"] == pytest.approx([50.0, 200.0, 0.0])
    assert s["in_debt"] == [2, 4, 2]
    assert s["bankrupt_now"] == [2, 1, 3]  # country 4's bankruptcy of 1341 is over in 1347; the setup's never counts


def test_section_is_one_chart_with_four_views_on_the_budget_page(tmp_path: Path) -> None:
    charts, tables = rb.build_bankruptcy_section(_run(), _dataset(tmp_path))
    assert tables == [] and [c["key"] for c in charts] == ["bankruptcies"] and charts[0]["section"] == rb.SECTION
    assert [v["label"] for v in charts[0]["views"]] == ["Bankruptcies", "Debt of the bankrupt", "World debt", "Countries"]
    declared = charts[0]["views"][0]["option"]["series"]
    assert [p[1] for p in declared[0]["data"]] == [2.0, 1.0, 3.0] and [p[1] for p in declared[1]["data"]] == [2.0, 0.0, 2.0]
    assert ro.OWN[rb.SECTION] == (rb.PAGE, rb.TITLE, rb.LEAD)


def test_section_without_country_finances_or_with_only_the_ai_table(tmp_path: Path) -> None:
    assert rb.build_bankruptcy_section(_run(), tmp_path / "nothing") == ([], [])
    # an older dataset: no budget and no country table, so no debt by lender and every country counts as alive
    fig = rb.bankruptcy_figures(_run(), _dataset(tmp_path, ("country_ai",)))
    assert fig["windows"]["declarations"] == [2.0, 1.0, 3.0] and fig["saves"]["in_debt"] == [2, 4, 3]
    assert fig["saves"]["estate_debt"] == [0.0, 0.0, 0.0]
