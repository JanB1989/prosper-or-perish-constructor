"""Great Sites page of the run report: site markers joined to config/great_sites.csv, expeditions merged over saves,
and a page that renders on a run without either table."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_sites as rs
from prosper_or_perish_constructor.great_sites_data import load_sites

REPO = Path(__file__).resolve().parents[1]
NEWEST_RUN = "879afa56_5cf8_4dd3_be48_1c7ee5d4f449"  # a run made before Great Sites: neither table in the dataset


def _ids(page: str) -> list[str]:
    ids = Counter(re.findall(r"""<[a-z0-9]+[^<>]*?\bid=["']?([A-Za-z0-9_-]+)""", page))
    return [name for name, n in ids.items() if n > 1]


def _pick() -> tuple:
    """A legendary hidden site, a known-at-start site and a second hidden site of another family (real rows)."""
    sites = load_sites(REPO)
    legendary = next(s for s in sites if s.tier == 3 and not s.known and s.family == "minerals")
    start = next(s for s in sites if s.known and s.location != legendary.location)
    other = next(s for s in sites if not s.known and s.family == "coastal" and s.location not in (legendary.location, start.location))
    return legendary, start, other


def _run_and_dataset(root: Path) -> tuple[SimpleNamespace, Path]:
    legendary, start, other = _pick()
    slugs = {legendary.location: 1, start.location: 2, other.location: 3}
    snaps = ["s1", "s2", "s3"]
    locations = pl.DataFrame([(s, i, slug, 7 if s != "s3" or i != 1 else 8) for s in snaps for slug, i in slugs.items()],
                             schema=["snapshot_id", "location_id", "slug", "owner_country_id"], orient="row")
    countries = pl.DataFrame([(s, c, t, n) for s in snaps for c, t, n in ((7, "AAA", "Alpha"), (8, "BBB", "Beta"), (9, "CCC", "Gamma"))],
                             schema=["snapshot_id", "country_id", "country_tag", "country_name"], orient="row")
    snapshots = pl.DataFrame({"snapshot_id": snaps, "year": [1342, 1367, 1392], "date_sort": [13420401, 13670401, 13920401]})
    run = SimpleNamespace(playthrough_id="run", name="Run", years=(1342, 1392), snapshots=snapshots, locations=locations,
                          countries=countries)
    # s1, s2: the legendary site and the coastal one hidden, the start site known; s3: the legendary site found by
    # an expedition (known, its hidden marker gone), location 1 surveyed for minerals; a value-0 row counts as nothing
    known_start = [(2, f"pp_site_{start.good}", float(start.tier)), (2, "pp_site_known", 1.0)]
    hidden = [(1, f"pp_hs_{legendary.id}", 1.0), (3, f"pp_hs_{other.id}", 1.0), (1, "pp_site_hidden_minerals", 1.0)]
    found = [(1, f"pp_site_{legendary.good}", 3.0), (1, "pp_surveyed_minerals", 1.0), (3, "pp_surveyed_coastal", 0.0)]
    markers = {"s1": known_start + hidden, "s2": known_start + hidden, "s3": known_start + hidden[1:2] + found}
    # the countries' completed expeditions repeat in every save; one runs in s3
    done = [(7, "pp_prospecting_expedition", "1350.1.1", "1351.1.1", False, 1, 11, False),
            (9, "pp_coastal_survey_expedition", "1355.1.1", "1356.1.1", True, 3, 12, False),
            (7, "mining_survey_expedition", "1343.1.1", "1343.6.1", False, 1, 13, False)]
    running = [(8, "pp_botanical_expedition", "1390.1.1", None, None, 2, 14, True)]
    expeditions = {"s1": done[2:], "s2": done, "s3": done + running}
    dataset = root / "dataset"
    columns = ["country_id", "expedition_type", "start", "end_date", "failed", "location_id", "leader", "running"]
    for snap in snaps:
        for table, rows, schema in ((rs.MARKERS, markers[snap], ["location_id", "name", "value"]),
                                    (rs.EXPEDITIONS, expeditions[snap], columns)):
            folder = dataset / "tables" / table / "playthrough_id=run"
            folder.mkdir(parents=True, exist_ok=True)
            frame = pl.DataFrame(rows, schema=schema, orient="row").with_columns(pl.lit(snap).alias("snapshot_id"))
            frame.write_parquet(folder / f"{snap}.parquet")
    return run, dataset


def test_type_family_and_label() -> None:
    assert rs.type_family("pp_prospecting_expedition") == "minerals"
    assert rs.type_family("pp_coastal_survey_expedition") == "coastal"
    assert rs.type_family("pp_botanical_expedition") == "land"
    assert rs.type_family("mining_survey_expedition") is None
    assert rs.type_label("pp_coastal_survey_expedition") == "Coastal Survey Expedition"


def test_sites_known_hidden_and_surveyed_per_save(tmp_path: Path) -> None:
    legendary, start, other = _pick()
    run, dataset = _run_and_dataset(tmp_path)
    figures = rs.great_sites_figures(run, dataset, REPO)
    states = figures["states"]
    known = {s: set(states["known"].filter(pl.col("snapshot_id") == s)["id"].to_list()) for s in ("s1", "s3")}
    assert known["s1"] == {start.id} and known["s3"] == {start.id, legendary.id}
    hidden = set(states["hidden"].filter(pl.col("snapshot_id") == "s3")["id"].to_list())
    assert hidden == {other.id}
    assert states["surveyed"].rows() == [("s3", "minerals", 1)]  # the coastal flag at 0 is no survey
    # completed expeditions once each although every save repeats them, plus the one running in the last save
    records = figures["records"]
    assert records.height == 4 and records.filter(pl.col("running")).height == 1
    assert records.filter(pl.col("expedition_type") == "pp_prospecting_expedition")["family"].to_list() == ["minerals"]

    page, charts = rs.great_sites_page_html(run, figures)
    assert charts == 3 and _ids(page) == []
    assert "sites-empty" not in page and "expeditions-empty" not in page
    # the legendary site: found in the s3 save (1392), owned by Beta (country 8) then
    row = re.search(rf"<tr><td>{re.escape(legendary.title)}</td>.*?</tr>", page)
    assert row and "1392" in row.group(0) and "Beta" in row.group(0)
    # family table: one minerals site found by one prospecting expedition
    fam = re.search(r"<tr><td>Minerals</td>(.*?)</tr>", page)
    assert fam and "<td class=num>1.00</td>" in fam.group(1)


def test_page_on_a_run_without_the_tables(tmp_path: Path) -> None:
    run = SimpleNamespace(playthrough_id="run", name="Old run", years=(1337, 1340),
                          snapshots=pl.DataFrame({"snapshot_id": ["s1"], "year": [1337], "date_sort": [13370401]}),
                          locations=pl.DataFrame({"snapshot_id": ["s1"], "location_id": [1], "slug": ["x"], "owner_country_id": [1]}),
                          countries=pl.DataFrame(schema={"snapshot_id": pl.String, "country_id": pl.Int64, "country_tag": pl.String,
                                                         "country_name": pl.String}))
    out = tmp_path / "out"
    out.mkdir()
    path = rs.write_great_sites_page(run, out, dataset=tmp_path / "empty", repo=REPO, log=lambda _: None)
    page = path.read_text(encoding="utf-8")
    assert "sites-empty" in page and "expeditions-empty" in page and _ids(page) == []


def test_page_on_the_newest_run_of_the_dataset(tmp_path: Path) -> None:
    """The newest real run predates Great Sites: every table of the feature is missing; the page still renders."""
    from prosper_or_perish_constructor.run_report import Labels, run_snapshots

    dataset = REPO / "graphs" / "dataset"
    if not (dataset / "tables" / "locations" / f"playthrough_id={NEWEST_RUN}").is_dir():
        pytest.skip("run 879afa56 is not in graphs/dataset")
    snapshots = run_snapshots(dataset, NEWEST_RUN)
    root = dataset / "tables"
    locations = pl.scan_parquet(str(root / "locations" / f"playthrough_id={NEWEST_RUN}" / "*.parquet")).select(
        "snapshot_id", "location_id", "slug", "owner_country_id").collect()
    countries = pl.scan_parquet(str(root / "countries" / f"playthrough_id={NEWEST_RUN}" / "*.parquet")).select(
        "snapshot_id", "country_id", "country_tag", "country_name").collect()
    run = SimpleNamespace(playthrough_id=NEWEST_RUN, name="879afa56", years=(int(snapshots["year"][0]), int(snapshots["year"][-1])),
                          snapshots=snapshots, locations=locations, countries=countries, labels=Labels())
    out = tmp_path / "out"
    out.mkdir()
    page = rs.write_great_sites_page(run, out, dataset=dataset, repo=REPO, log=lambda _: None).read_text(encoding="utf-8")
    assert "sites-empty" in page and "expeditions-empty" in page and _ids(page) == []
