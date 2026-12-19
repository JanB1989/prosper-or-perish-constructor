from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_goods as rg
from prosper_or_perish_constructor import run_report_sliders as rs

BASKETS = rg.parse_slider_baskets(
    "pp_sd_court_europe = {\n\tcloth = 0.1\n\twine = 0.2\n}\npp_sd_court_east_asia = {\n\tcloth = 0.3\n}\n"
    "pp_sd_diplomatic = {\n\twine = 0.5\n}\n")


def _dataset(root: Path) -> Path:
    tables = {
        "locations": {"location_id": [1, 2], "macro_region": ["western_europe", "china"], "super_region": ["europe", "asia"]},
        # Paris' courts ask for 10 gold of goods and its envoys for 4, Beijing's court for 20
        rg.SLIDER_MARKETS: {"location_id": [1, 1, 1, 2], "value": [10.0, 4.0, 1.0, 20.0],
                            "name": ["pp_sd_court_europe", "pp_sd_diplomatic", "pp_sd_any", "pp_sd_court_east_asia"]},
        rs.COUNTRIES: {"country_id": [1, 1, 2, 2], "name": ["pp_sd_court_bill", "pp_sd_dipl_bill", "pp_sd_court_bill", "pp_sd_court_goods"],
                       "value": [20.0, 8.0, 40.0, 20.0]},
        "market_goods": {"market_id": [1, 1, 2], "good_id": ["cloth", "wine", "cloth"], "default_price": [3.0, 2.0, 3.0],
                         "demand": [50.0, 20.0, 80.0], "demanded_Trade": [10.0, 0.0, 0.0], "demanded_BurgherTrades": [0.0, 0.0, 20.0]},
    }
    dataset = root / "dataset"
    for table, columns in tables.items():
        folder = dataset / "tables" / table / "playthrough_id=run"
        folder.mkdir(parents=True)
        pl.DataFrame(columns).write_parquet(folder / "s1.parquet")
    return dataset


def test_slider_goods_of_one_save(tmp_path: Path) -> None:
    data = rs.save_slider_goods(_dataset(tmp_path), "run", "s1", BASKETS)
    gold = {(b, r): v for b, r, v in data["gold"].iter_rows()}
    assert gold == {("SliderCourt", "western_europe"): 10.0, ("SliderDiplomatic", "western_europe"): 4.0, ("SliderCourt", "china"): 20.0}
    goods = {(g, b): (u, v) for g, b, u, v in data["goods"].select("good_id", "bucket", "units", "gold").iter_rows()}
    assert goods[("cloth", "SliderCourt")] == pytest.approx((10 * 0.1 + 20 * 0.3, 7.0 * 3.0))
    assert goods[("wine", "SliderCourt")] == pytest.approx((2.0, 4.0))
    assert goods[("wine", "SliderDiplomatic")] == pytest.approx((2.0, 4.0))
    assert dict(data["use"].iter_rows()) == {"cloth": 100.0, "wine": 20.0}  # demand without the trade that moves it on
    assert dict(data["bills"].iter_rows()) == {"SliderCourt": 60.0, "SliderDiplomatic": 8.0, "SliderCultural": 0.0, "SliderStability": 0.0}


def test_slider_section_has_charts_and_a_table_and_is_empty_without_slider_demand(tmp_path: Path, monkeypatch) -> None:
    dataset = _dataset(tmp_path)
    run = SimpleNamespace(playthrough_id="run", labels=SimpleNamespace(good=lambda g: g.title()),
                          snapshots=pl.DataFrame({"snapshot_id": ["s1"], "year": [1342], "date_sort": [13420401]}))
    monkeypatch.setattr(rs, "region_palette", lambda run: [("western_europe", "Western Europe", "#111111"), ("china", "China", "#222222")])
    charts, tables = rs.build_slider_section(run, dataset, BASKETS)
    assert [c["key"] for c in charts] == ["crown_goods", "crown_goods_which"]
    assert [v["label"] for v in charts[0]["views"]] == ["By slider", "By world region", "Bills and goods"]
    assert [v["label"] for v in charts[1]["views"]] == ["All sliders", "Court", "Diplomatic"]  # nobody funds culture here
    rows = tables[0]["rows"][0]
    assert rows[0][0] == "Cloth" and rows[0][5] == pytest.approx(21.0) and rows[0][7] == pytest.approx(7.0)  # 7 of 100 units
    assert all(c["section"] == rs.SECTION for c in charts + tables)
    assert rs.build_slider_section(run, dataset, None) == ([], [])
    (dataset / "tables" / rg.SLIDER_MARKETS / "playthrough_id=run" / "s1.parquet").unlink()
    assert rs.build_slider_section(run, dataset, BASKETS) == ([], [])
