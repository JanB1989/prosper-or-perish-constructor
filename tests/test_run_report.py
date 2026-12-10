import json
import subprocess
from pathlib import Path

import polars as pl
import pytest

from prosper_or_perish_constructor import run_report as rr

ROOT_PROJECT = Path(__file__).resolve().parents[1] / "constructor.toml"


def _fake_report(root: Path, playthrough: str, name: str) -> Path:
    report = root / playthrough
    (report / "maps").mkdir(parents=True)
    (report / "maps" / "political.png").write_bytes(b"png")
    (report / "index.html").write_text('<meta property="og:image" content="maps/political.png">', encoding="utf-8")
    (report / "report.json").write_text(
        json.dumps({"playthrough_id": playthrough, "name": name, "years": [1337, 1400], "saves": 3}), encoding="utf-8"
    )
    return report


def _bare_site(tmp_path: Path) -> str:
    bare = tmp_path / "site.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(bare)], check=True)
    seed = tmp_path / "seed"
    subprocess.run(["git", "init", "-q", "-b", "main", str(seed)], check=True)
    (seed / "index.html").write_text("soon", encoding="utf-8")
    subprocess.run(["git", "-C", str(seed), "add", "."], check=True)
    subprocess.run(["git", "-C", str(seed), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init"], check=True)
    subprocess.run(["git", "-C", str(seed), "push", "-q", str(bare), "main"], check=True)
    return f"file://{bare}"


def test_publish_keeps_newest_runs_in_one_commit(tmp_path: Path) -> None:
    remote = _bare_site(tmp_path)
    reports = tmp_path / "reports"
    for playthrough, name in (("run_a", "First run"), ("run_b", "Second run")):
        plan = rr.prepare_publish(
            _fake_report(reports, playthrough, name), site_repo="Someone/runs", work_root=tmp_path / "work",
            keep=1, remote=remote,
        )
        rr.push_publish(plan)

    assert plan.url == "https://someone.github.io/runs/"
    assert [r["playthrough_id"] for r in plan.runs] == ["run_b"]
    assert plan.dropped == ["run_a"]
    check = tmp_path / "check"
    subprocess.run(["git", "clone", "-q", remote, str(check)], check=True)
    log = subprocess.run(["git", "-C", str(check), "log", "--oneline"], capture_output=True, text=True, check=True)
    assert len(log.stdout.splitlines()) == 1
    assert sorted(p.name for p in (check / "runs").iterdir() if p.is_dir()) == ["run_b"]
    index = (check / "runs" / "index.html").read_text(encoding="utf-8")
    assert "Second run" in index and "First run" not in index
    page = (check / "runs" / "run_b" / "index.html").read_text(encoding="utf-8")
    assert 'content="https://someone.github.io/runs/runs/run_b/maps/political.png"' in page
    assert '<meta name="robots" content="noindex">' in page


def test_latest_site_holds_one_run_and_needs_no_clone(tmp_path: Path) -> None:
    remote = _bare_site(tmp_path)
    reports = tmp_path / "reports"
    for playthrough, name in (("run_a", "First run"), ("run_b", "Second run")):
        plan = rr.prepare_latest_publish(
            _fake_report(reports, playthrough, name), site_repo="Someone/latest", work_root=tmp_path / "work", remote=remote,
            examples_url="https://someone.github.io/preview/runs/",
        )
        rr.push_publish(plan)

    assert plan.url == "https://someone.github.io/latest/" and plan.added == "run_b"
    check = tmp_path / "check"
    subprocess.run(["git", "clone", "-q", remote, str(check)], check=True)
    log = subprocess.run(["git", "-C", str(check), "log", "--oneline"], capture_output=True, text=True, check=True)
    assert len(log.stdout.splitlines()) == 1
    # the earlier run and whatever else the site held are gone: the site is this run and its forwarding root
    assert sorted(p.name for p in check.iterdir() if p.name != ".git") == [".nojekyll", "index.html", "run_b"]
    root = (check / "index.html").read_text(encoding="utf-8")
    assert 'url=run_b/' in root and "Second run" in root and "https://someone.github.io/preview/runs/" in root
    page = (check / "run_b" / "index.html").read_text(encoding="utf-8")
    assert 'content="https://someone.github.io/latest/run_b/maps/political.png"' in page
    assert '<meta name="robots" content="noindex">' in page
    assert "published_at" in json.loads((check / "run_b" / "report.json").read_text(encoding="utf-8"))
    assert "published_at" not in json.loads((reports / "run_b" / "report.json").read_text(encoding="utf-8"))


def _publish(report: Path, remote: str, work: Path, **options) -> rr.PublishPlan:
    plan = rr.prepare_publish(report, site_repo="Someone/preview", work_root=work, remote=remote, **options)
    rr.push_publish(plan)
    return plan


def _site_meta(remote: str, root: Path, playthrough: str) -> dict:
    check = root / f"check_{len(list(root.glob('check_*')))}"
    subprocess.run(["git", "clone", "-q", remote, str(check)], check=True)
    return json.loads((check / "runs" / playthrough / "report.json").read_text(encoding="utf-8"))


def test_pinned_run_survives_keep_and_does_not_count_against_it(tmp_path: Path) -> None:
    remote = _bare_site(tmp_path)
    reports, work = tmp_path / "reports", tmp_path / "work"
    _publish(_fake_report(reports, "run_a", "Example run"), remote, work, keep=1, pin="0.10")
    _publish(_fake_report(reports, "run_b", "Second run"), remote, work, keep=1)
    plan = _publish(_fake_report(reports, "run_c", "Third run"), remote, work, keep=1)

    # keep=1 applies to the unpinned runs only: the pinned run and the newest stay, run_b goes
    assert [r["playthrough_id"] for r in plan.runs] == ["run_a", "run_c"]
    assert plan.dropped == ["run_b"]
    assert plan.runs[0]["pinned"] == "0.10" and "pinned" not in plan.runs[1]
    assert sorted(p.name for p in (plan.site / "runs").iterdir() if p.is_dir()) == ["run_a", "run_c"]


def test_pin_is_kept_on_republish_and_removed_by_unpin(tmp_path: Path) -> None:
    remote = _bare_site(tmp_path)
    reports, work = tmp_path / "reports", tmp_path / "work"
    run_a = _fake_report(reports, "run_a", "Example run")
    _publish(run_a, remote, work, pin="0.10")
    plan = _publish(run_a, remote, work)  # re-published without --pin: the site copy's pin stays
    assert plan.runs[0]["pinned"] == "0.10"
    assert _site_meta(remote, tmp_path, "run_a")["pinned"] == "0.10"
    _publish(_fake_report(reports, "run_b", "Second run"), remote, work)  # other runs never touch pins
    assert _site_meta(remote, tmp_path, "run_a")["pinned"] == "0.10"
    assert "pinned" not in _site_meta(remote, tmp_path, "run_b")
    plan = _publish(run_a, remote, work, unpin=True)
    assert "pinned" not in _site_meta(remote, tmp_path, "run_a")
    assert [r["playthrough_id"] for r in plan.runs] == ["run_a", "run_b"] and not any(r.get("pinned") for r in plan.runs)
    assert "pinned" not in json.loads((run_a / "report.json").read_text(encoding="utf-8"))  # the local report stays as built


def test_site_index_lists_pinned_runs_first_by_label() -> None:
    def run(playthrough: str, name: str, pinned: str | None = None) -> dict:
        meta = {"playthrough_id": playthrough, "name": name, "years": [1337, 1837], "saves": 100}
        return {**meta, "pinned": pinned} if pinned else meta

    page = rr._site_index(
        [run("new", "Newest run"), run("ex10", "Example 0.10", "0.10"), run("ex9", "Example 0.9", "0.9")], "Runs"
    )
    order = [page.index(text) for text in (
        "Example games (0.10)", "Example 0.10", "Example games (0.9)", "Example 0.9", "<h2>Newest runs</h2>", "Newest run<",
    )]
    assert order == sorted(order)
    assert page.count("<div class=grid>") == 3
    plain = rr._site_index([run("new", "Newest run")], "Runs")
    assert "Example games" not in plain and "<h2>" not in plain and "newest first." in plain


def test_wip_replaces_the_root_and_keeps_the_runs(tmp_path: Path) -> None:
    remote = _bare_site(tmp_path)
    reports = tmp_path / "reports"
    rr.push_publish(
        rr.prepare_publish(_fake_report(reports, "run_a", "First run"), site_repo="Someone/preview",
                           work_root=tmp_path / "work", remote=remote)
    )
    docs = tmp_path / "docs"
    (docs / "examples").mkdir(parents=True)
    (docs / "index.html").write_text("<html><head><title>Docs</title></head><body><h1>Docs</h1></body></html>", encoding="utf-8")
    (docs / "examples" / "explorer.html").write_text("<html><head></head><body>x</body></html>", encoding="utf-8")
    for commit in ("abc1234", "def5678"):
        plan = rr.prepare_wip(docs, site_repo="Someone/preview", work_root=tmp_path / "work", branch="0.10",
                              commit=commit, dirty=False, remote=remote)
        rr.push_publish(plan)
    # a later run publish keeps the WIP docs at the root
    rr.push_publish(
        rr.prepare_publish(_fake_report(tmp_path / "reports2", "run_b", "Second run"), site_repo="Someone/preview",
                           work_root=tmp_path / "work", remote=remote)
    )

    check = tmp_path / "check"
    subprocess.run(["git", "clone", "-q", remote, str(check)], check=True)
    log = subprocess.run(["git", "-C", str(check), "log", "--oneline"], capture_output=True, text=True, check=True)
    assert len(log.stdout.splitlines()) == 1
    root = (check / "index.html").read_text(encoding="utf-8")
    assert "Work in progress</b>: 0.10 @ def5678" in root and "abc1234" not in root
    assert '<meta name="robots" content="noindex">' in (check / "examples" / "explorer.html").read_text(encoding="utf-8")
    assert sorted(p.name for p in (check / "runs").iterdir() if p.is_dir()) == ["run_a", "run_b"]


def test_summary_and_investment_map_read_the_building_investment() -> None:
    import polars as pl

    snapshots = pl.DataFrame({"snapshot_id": ["s1", "s2"], "date": ["1337.4.1", "1340.4.1"], "year": [1337, 1340],
                              "date_sort": [13370401, 13400401], "playthrough_name": [None, None]})
    locations = pl.DataFrame({"snapshot_id": ["s1", "s1", "s2", "s2"], "slug": ["york", "paris"] * 2,
                              "country_tag": ["ENG", "FRA"] * 2, "owner": [1, 2] * 2,
                              "total_population": [10.0, 20.0, 12.0, 22.0], "unemployed_total": [0.0] * 4})
    countries = pl.DataFrame({"snapshot_id": ["s2"] * 3, "country_tag": ["ENG", "FRA", "ENG"],
                              "country_name": ["England", "France", "Pretender"], "population": [12.0, 22.0, 12.0],
                              "owned_locations_count": [1, 1, 0], "gold": [5.0, 6.0, 0.0], "is_subject": [False] * 3})
    run = rr.RunData("run", "Run", snapshots, locations, pl.DataFrame(), pl.DataFrame(), countries, pl.DataFrame())
    run.investment_by_location = pl.DataFrame({"snapshot_id": ["s1", "s2"], "slug": ["york", "york"],
                                               "investment": [100.0, 250.0]})
    run.investment_by_category = pl.DataFrame({"snapshot_id": ["s1", "s2"], "investment_category": ["crafts"] * 2,
                                               "investment": [100.0, 250.0]})
    run.investment_by_country = pl.DataFrame({"snapshot_id": ["s2"], "country_tag": ["ENG"], "investment": [250.0]})
    run.building_levels = pl.DataFrame({"snapshot_id": ["s1"], "slug": ["york"], "levels": [2.0]})

    summary = rr._summary(run)
    assert (summary["investment_first"], summary["investment_last"]) == (100.0, 250.0)
    leaders = {r["country_name"]: r["investment"] for r in summary["leaders"]}
    assert leaders == {"France": None, "England": 250.0}  # the landless pretender is left out

    values = rr._investment_values(run, locations.filter(pl.col("snapshot_id") == "s2"))
    assert dict(values.iter_rows()) == {"york": 250.0, "paris": 0.0}


def test_scales_map_values_into_the_colour_ramp() -> None:
    import numpy as np

    scale = rr.Scale("diverging", -1.0, 1.0, rr._ramp(rr.DIVERGING), [])
    positions = scale.position(np.array([-2.0, -1.0, 0.0, 1.0, 5.0]))
    assert positions.tolist() == [0.0, 0.0, 0.5, 1.0, 1.0]
    colours = scale.colours(np.array([np.nan, 0.0]))
    assert tuple(colours[0]) == rr.LAND_NODATA


def test_symlog_scale_is_symmetric_and_logarithmic_in_the_absolute_change() -> None:
    import numpy as np
    import polars as pl
    import pytest

    scale = rr.Scale("symlog", 10.0, 10_000.0, rr._ramp(rr.DIVERGING), [])
    t = scale.position(np.array([-1e6, -10_000.0, -990.0, 0.0, 990.0, 10_000.0, 1e6]))
    assert t[3] == 0.5 and t[0] == 0.0 and t[-1] == 1.0
    assert t[1] == pytest.approx(0.0) and t[5] == pytest.approx(1.0)
    assert t[4] - 0.5 == pytest.approx(0.5 - t[2])  # same distance both ways
    # 990 gold = 1 + 990/10 = 100 -> 2 of the 3 decades (log10 1001) from the middle
    assert t[4] == pytest.approx(0.5 + 0.5 * 2 / np.log10(1001))

    frames = pl.DataFrame({"value": [-5_000.0, -50.0, 0.0, 20.0, 200.0, 2_000.0, 20_000.0, None]})
    built = rr._symlog_scale(frames)
    assert built.kind == "symlog" and built.low > 0 and built.high > built.low
    labels = [label for _, label in built.ticks]
    assert "0" in labels and any(label.startswith("+") for label in labels) and any(label.startswith("-") for label in labels)


def _trade_run():
    """Two saves, two markets (Paris, London), one ocean pseudo-region location, a landless pretender."""
    snapshots = pl.DataFrame({"snapshot_id": ["s1", "s2"], "date": ["1337.4.1", "1347.4.1"], "year": [1337, 1347],
                              "date_sort": [13370401, 13470401], "playthrough_name": [None, None]})
    loc = {
        "slug": ["paris", "london", "atlantis"], "country_tag": ["FRA", "ENG", None], "owner": [2, 1, None],
        "market_id": [1, 2, None], "super_region": ["europe", "europe", "atlantic_ocean_continent"],
        "macro_region": ["western_europe", "british_isles", "north_atlantic_ocean_sub_continent"],
        "development": [10.0, 8.0, 0.0], "possible_tax": [5.0, 3.0, 0.0],
    }
    rows = []
    for snapshot, scale in (("s1", 1.0), ("s2", 1.5)):
        for i in range(3):
            pop = [100.0, 50.0, 1.0][i] * scale
            rows.append({"snapshot_id": snapshot, **{k: v[i] for k, v in loc.items()}, "total_population": pop,
                         "unemployed_total": pop * 0.6, "unemployed_peasants": pop * 0.4,
                         **{f"population_{p}": (pop * 0.7 if p == "peasants" else pop * 0.3 / 7) for p in rr.POP_TYPES}})
    locations = pl.DataFrame(rows)
    countries = pl.DataFrame({
        "snapshot_id": ["s1", "s1", "s2", "s2", "s2"], "country_id": [1, 2, 1, 2, 3],
        "country_tag": ["ENG", "FRA", "ENG", "FRA", "FRA"], "country_name": ["ENG", "FRA", "GBR", "FRA", "FRA"],
        "population": [50.0, 100.0, 75.0, 150.0, None], "owned_locations_count": [1, 1, 1, 1, 0],
        "gold": [1.0, 2.0, 3.0, 4.0, 0.0], "is_subject": [False] * 5, "overlord_tag": [None] * 5, "overlord_name": [None] * 5,
    })
    goods = []
    for snapshot in ("s1", "s2"):
        goods += [
            # Paris makes cloth and sends it to London; London is short of wheat
            {"snapshot_id": snapshot, "market_id": 1, "good_id": "cloth", "group": "produced", "price": 3.0, "default_price": 3.0,
             "supply": 10.0, "demand": 10.0, "production": 10.0, "imports": 0.0, "exports": 4.0, "burgher_trade": 0.0},
            {"snapshot_id": snapshot, "market_id": 2, "good_id": "cloth", "group": "produced", "price": 4.5, "default_price": 3.0,
             "supply": 4.0, "demand": 4.0, "production": 0.0, "imports": 4.0, "exports": 0.0, "burgher_trade": 0.0},
            {"snapshot_id": snapshot, "market_id": 2, "good_id": "wheat", "group": "farming", "price": 2.0, "default_price": 1.0,
             "supply": 5.0, "demand": 10.0, "production": 5.0, "imports": 0.0, "exports": 0.0, "burgher_trade": 0.0},
        ]
    market_goods = pl.DataFrame(goods)
    markets = pl.DataFrame({"snapshot_id": ["s1", "s1", "s2", "s2"], "market_id": [1, 2, 1, 2],
                            "center_slug": ["paris", "london", "paris", "london"]})
    trades = pl.DataFrame({"snapshot_id": ["s1", "s2"], "from_market": [1, 1], "to_market": [2, 2], "good_id": ["cloth", "cloth"],
                           "amount": [4.0, 4.0], "country_id": [2, 2]})
    economy = pl.DataFrame({"snapshot_id": ["s1", "s1", "s2", "s2"], "country_id": [1, 2, 1, 2],
                            "income": [10.0, 20.0, 40.0, 30.0], "expense": [5.0, 5.0, 5.0, 5.0]})
    levels = pl.DataFrame({"snapshot_id": ["s1", "s2"], "slug": ["paris", "paris"], "levels": [2.0, 3.0]})
    by_category = pl.DataFrame({"snapshot_id": ["s1", "s2"], "building_category": ["crafts"] * 2, "levels": [2.0, 3.0]})
    return rr.RunData("run", "Run", snapshots, locations, levels, by_category, countries, market_goods, markets,
                      trades, economy, rr.Labels(goods={"cloth": "Cloth", "wheat": "Wheat"}),
                      good_icons={"cloth": "icons/cloth.png"})


def test_price_colours_centre_on_the_normal_price(tmp_path: Path) -> None:
    """On stockpile prices 1x is an empty stock: the heatmap's neutral colour is the configured normal price, its legend and
    tooltip still read price / base, and a project without the table keeps the plain scale around the base price."""
    import math

    from prosper_or_perish_constructor.run_report_charts import PriceScale, build_payload, load_price_scale

    run = _trade_run()
    plain = {c["key"]: c for c in build_payload(run)["charts"]}["price_heatmap"]["views"][0]
    assert plain["option"]["visualMap"]["formatter"] == "fn:pow2:1"
    run.price_scale = PriceScale(0.38, 0.63, 1.0, "about 3 months of stock")
    chart = {c["key"]: c for c in build_payload(run)["charts"]}["price_heatmap"]
    centred = chart["views"][0]["option"]
    assert centred["visualMap"]["formatter"] == "fn:pow2:0.63" and "0.63×" in chart["caption"] and "about 3 months" in chart["caption"]
    rows = centred["series"][0]["data"]
    assert rows
    for row in rows:
        assert row[2] == pytest.approx(max(-1.0, min(1.0, math.log2(row[3] / 0.63))), abs=0.002)  # row[3]: the real price / base

    assert load_price_scale(ROOT_PROJECT) == PriceScale(0.38, 0.63, 1.0, "about 3 months of stock; at 1× the stock is empty")
    bare = tmp_path / "constructor.toml"
    bare.write_text("[stockpile_prices]\nbase_price_mult = 1.5\n", encoding="utf-8")
    assert load_price_scale(bare) == PriceScale()


def test_payload_splits_peasants_filters_regions_and_ranks_countries() -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload

    payload = build_payload(_trade_run())
    charts = {c["key"]: c for c in payload["charts"]}
    stack = {s["name"]: s["data"] for s in charts["population_by_type"]["views"][0]["option"]["series"]}
    # Paris + London + the islet, last save: 226.5k people, 70 % peasants, 40 % of the people without a job
    assert stack["Subsistence peasants"][-1][1] == round(226.5 * 0.4 / 1000, 6)
    assert stack["Peasants"][-1][1] == round(226.5 * 0.3 / 1000, 6)
    assert charts["population_by_type"]["views"][0]["option"]["xAxis"]["type"] == "time"  # stacks along y
    regions = [s["name"] for s in charts["population_by_region"]["views"][0]["option"]["series"]]
    assert regions == ["Western Europe", "British Isles"]  # no ocean pseudo-region
    unemployment = {s["name"]: s["data"] for s in charts["unemployment"]["views"][0]["option"]["series"]}
    assert unemployment["World"][-1][1] == 40.0
    countries = [s["name"] for s in charts["countries_population"]["views"][0]["option"]["series"]]
    assert countries == ["Fra", "Gbr"]  # largest first, the landless pretender never counts
    income = [s["name"] for s in charts["countries_income"]["views"][0]["option"]["series"]]
    assert income == ["Gbr", "Fra"]
    goods = charts["price_heatmap"]["views"][0]["option"]["yAxis"]["data"]
    assert goods == ["wheat", "cloth"]  # farming before manufactured, by id (the page draws the icon)
    assert payload["goods"] == {"wheat": {"name": "Wheat", "group": "farming"},
                                "cloth": {"name": "Cloth", "group": "produced", "icon": "icons/cloth.png"}}
    assert charts["price_heatmap"]["goods_legend"] == "groups" and charts["world_trade"]["goods_legend"] == "goods"


def test_labour_cost_chart_weights_markets_by_their_labour_demand() -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload

    run = _trade_run()
    assert "labour_cost" not in {c["key"] for c in build_payload(run)["charts"]}  # a dataset without the labour good
    run.labour = pl.DataFrame({
        "snapshot_id": ["s1", "s1", "s2", "s2"], "market_id": [1, 2, 1, 2], "price": [1.0, 2.0, 1.0, 3.0],
        "default_price": [5.0] * 4, "supply": [100.0, 40.0, 100.0, 40.0], "demand": [10.0, 30.0, 10.0, 30.0]})
    chart = {c["key"]: c for c in build_payload(run)["charts"]}["labour_cost"]
    assert chart["section"] == "prices"
    price, used = ({s["name"]: [v for _, v in s["data"]] for s in view["option"]["series"]} for view in chart["views"])
    assert price["Western Europe"] == pytest.approx([0.2, 0.2]) and price["British Isles"] == pytest.approx([0.4, 0.6])
    assert price["World"] == pytest.approx([0.35, 0.5])  # London asks for three times Paris's labour
    assert used["World"] == pytest.approx([40 / 140 * 100] * 2, abs=0.01) and used["Western Europe"] == pytest.approx([10.0, 10.0])


def test_burgher_trade_chart_compares_burgher_and_country_trade() -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload, burgher_trade_share

    run = _trade_run()
    # Paris's burghers also sell 2 cloth to other markets: 6 gold against the merchants' 12
    run.market_goods = run.market_goods.with_columns(
        pl.when((pl.col("market_id") == 1) & (pl.col("good_id") == "cloth")).then(2.0).otherwise(pl.col("burgher_trade"))
        .alias("burgher_trade"))
    chart = {c["key"]: c for c in build_payload(run)["charts"]}["burgher_trade"]
    value, units, share, production = ({s["name"]: s["data"][-1][1] for s in v["option"]["series"]} for v in chart["views"])
    assert value == {"Country trade (merchants)": 12.0, "Burgher trade": 6.0}
    assert units == {"Country trade (merchants)": 4.0, "Burgher trade": 2.0}
    assert share["All goods"] == pytest.approx(100 / 3, rel=1e-3) and share["Manufactured"] == pytest.approx(100 / 3, rel=1e-3)
    assert share["Farming"] is None  # no trade at all
    assert production["Country trade"] == pytest.approx(1200 / 35, rel=1e-3)
    assert production["Burgher trade"] == pytest.approx(600 / 35, rel=1e-3)
    assert burgher_trade_share(run) == {"s1": 1 / 3, "s2": 1 / 3}


def test_trade_tables_show_market_flows_and_routes() -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload

    tables = {t["key"]: t for t in build_payload(_trade_run())["tables"]}
    markets = tables["markets"]
    column = {c["key"]: i for i, c in enumerate(markets["columns"])}
    rows = {r[column["market"]]: r for r in markets["rows"][-1]}
    assert rows["Paris"][column["exports"]] == 12.0 and rows["Paris"][column["net"]] == 12.0
    assert rows["London"][column["imports"]] == 12.0 and rows["London"][column["top_imports"]] == [["cloth", 12.0]]
    assert rows["London"][column["top_unmet"]] == [["wheat", 5.0]]
    goods = tables["goods"]
    gcol = {c["key"]: i for i, c in enumerate(goods["columns"])}
    wheat = next(r for r in goods["rows"][-1] if r[gcol["good"]] == "wheat")
    assert wheat[gcol["unmet"]] == 50.0 and wheat[gcol["short"]] == 1 and wheat[gcol["shortages"]] == "London 5.0"
    route = tables["routes"]["rows"][-1][0]
    assert route[:3] == ["Paris", "London", "cloth"] and route[4] == 12.0


def test_trade_maps_draw_routes_over_market_borders(tmp_path: Path) -> None:
    import shutil

    import numpy as np
    import pytest

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg missing")
    index = np.full((20, 40), -1, dtype=np.int32)
    index[4:16, 4:18] = 0  # paris
    index[4:16, 18:30] = 1  # london
    index[4:16, 30:34] = 2  # atlantis, no market
    canvas = rr.MapCanvas(index=index, tags=["paris", "london", "atlantis"], width=40, height=20,
                          tag_index={"paris": 0, "london": 1, "atlantis": 2})
    run = _trade_run()
    raster = rr._market_raster(canvas, run.locations.filter(pl.col("snapshot_id") == "s1"))
    assert raster[5, 5] == 1 and raster[5, 20] == 2 and raster[5, 31] == -1 and raster[0, 0] == -2
    borders = rr._market_borders(raster)
    assert borders[5, 18] and not borders[5, 30] and not borders[3, 5]
    maps = rr.render_trade_maps(run, canvas, tmp_path, fps=2, log=lambda _: None)
    assert [m["key"] for m in maps] == ["trade_regions", "trade_routes", "trade_balance"]
    assert all((tmp_path / f"{m['key']}.mp4").stat().st_size > 0 for m in maps)
    region_raster, regions, centres = rr._region_layout(canvas, run)
    assert regions == ["british_isles", "western_europe"]  # no ocean pseudo-region
    assert region_raster[5, 5] == 1 and region_raster[5, 20] == 0 and region_raster[5, 31] == -1
    assert centres["western_europe"] == pytest.approx((10.5, 9.5))


def test_region_trade_sums_flows_between_world_regions() -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload, region_trade, region_trade_totals

    run = _trade_run()
    flows = region_trade(run)
    assert flows.filter(pl.col("snapshot_id") == "s2").select("from_region", "to_region", "value").rows() == [
        ("western_europe", "british_isles", 12.0)]
    totals = {r["region"]: r for r in region_trade_totals(flows).filter(pl.col("snapshot_id") == "s2").iter_rows(named=True)}
    assert totals["western_europe"]["exports"] == 12.0 and totals["western_europe"]["net"] == 12.0
    assert totals["british_isles"]["imports"] == 12.0 and totals["british_isles"]["inside"] == 0.0
    tables = {t["key"]: t for t in build_payload(run)["tables"]}
    column = {c["key"]: i for i, c in enumerate(tables["regions"]["columns"])}
    rows = {r[column["region"]]: r for r in tables["regions"]["rows"][-1]}
    assert rows["Western Europe"][column["to"]] == "British Isles 12" and rows["British Isles"][column["top_imports"]] == [["cloth", 12.0]]
    assert tables["region_pairs"]["rows"][-1][0][:4] == ["Western Europe", "British Isles", 12.0, 100.0]


def test_routes_over_the_map_edge_take_the_short_way() -> None:
    import numpy as np

    base = np.zeros((20, 100, 3), dtype=np.uint8)
    # a thick route from x=95 to x=5 crosses the right edge: nothing in the middle of the map
    out = rr._draw_trade(base, [(95.0, 10.0, 1.0, 5.0, 10.0, 1.0, 4.0, (255, 255, 255, 255))], [])
    assert out[:, 40:60].max() == 0
    assert out[:, 90:].max() > 0 and out[:, :10].max() > 0


def test_page_embeds_charts_and_tables(tmp_path: Path) -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload

    run = _trade_run()
    page = rr.write_page(run, tmp_path, [], build_payload(run)).read_text(encoding="utf-8")
    assert "echarts" in page and "id=report-data" in page
    assert "Unemployment" in page and "Imported share" in page and "<h2 id=trade>" in page
    assert "NaN" not in page.split("id=report-data")[1].split("</script>")[0]
    # goods legend: every group's goods as icons (name on hover), the name where there is no icon
    assert "<img class=gi src='icons/cloth.png' alt='Cloth' title='Cloth'>" in page
    assert "<span class=txt>Wheat</span>" in page


def test_good_icons_prefer_the_mod_and_skip_goods_without_one(tmp_path: Path) -> None:
    from PIL import Image

    mod, game = tmp_path / "mod", tmp_path / "game"
    for root, good, colour in ((mod, "victuals", "red"), (game, "victuals", "blue"), (game, "wheat", "green")):
        root.mkdir(exist_ok=True)
        Image.new("RGBA", (128, 128), colour).save(root / f"icon_goods_{good}.dds")
    out = tmp_path / "report"
    icons = rr.write_good_icons(["wheat", "victuals", "nothing"], [mod, game], out, log=lambda _: None)
    assert icons == {"victuals": "icons/victuals.png", "wheat": "icons/wheat.png"}
    with Image.open(out / "icons" / "victuals.png") as image:
        assert image.size == (rr.GOOD_ICON_PX, rr.GOOD_ICON_PX) and image.getpixel((5, 5))[:3] == (255, 0, 0)


def test_institutions_count_full_spread_per_location_and_feed_map_chart_and_tile(tmp_path: Path) -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload

    run = _trade_run()
    run.locations = run.locations.with_columns(
        pl.col("slug").replace_strict({"paris": 1, "london": 2, "atlantis": 3}, return_dtype=pl.Int64).alias("location_id"))
    folder = tmp_path / "tables" / "location_institutions" / "playthrough_id=run"
    folder.mkdir(parents=True)
    # s1: Paris has feudalism, London is half-way; s2: London has it too and Paris adds renaissance; s0 has no table
    pl.DataFrame({"snapshot_id": ["s1", "s1"], "location_id": [1, 2], "institution": ["feudalism"] * 2,
                  "progress": [100.0, 50.0]}).write_parquet(folder / "s1.parquet")
    pl.DataFrame({"snapshot_id": ["s2"] * 3, "location_id": [1, 2, 1],
                  "institution": ["feudalism", "feudalism", "renaissance"],
                  "progress": [100.0, 100.0, 100.0]}).write_parquet(folder / "s2.parquet")
    run.locations, run.institutions = rr._institutions(tmp_path, "run", ["s1", "s2"], run.locations)

    counts = {(s, slug): n for s, slug, n in run.locations.select("snapshot_id", "slug", "institutions").iter_rows()}
    assert counts[("s1", "paris")] == 1 and counts[("s1", "london")] == 0 and counts[("s2", "paris")] == 2
    assert counts[("s2", "london")] == 1 and counts[("s2", "atlantis")] == 0
    values = rr._institution_values(run, run.locations.filter(pl.col("snapshot_id") == "s2"))
    assert dict(values.iter_rows()) == {"paris": 2.0, "london": 1.0, "atlantis": 0.0}
    assert [label for _, label in rr._count_scale(values).ticks] == ["0", "1", "2"]

    # s2: 150k Paris x 2 + 75k London x 1 + 1.5k islet x 0 over 226.5k people
    per_person = rr.institutions_per_person(run.locations, ["s1", "s2"])
    assert per_person[-1] == (150 * 2 + 75) / 226.5
    charts = {c["key"]: c for c in build_payload(run)["charts"]}
    shares = {s["name"]: s["data"] for s in charts["institutions"]["views"][1]["option"]["series"]}
    assert list(shares) == ["Feudalism", "Renaissance"]  # in the order they appeared
    assert abs(shares["Feudalism"][-1][1] - 225 / 226.5 * 100) < 0.01


def test_research_points_price_held_advances_for_land_owners_and_feed_map_charts_and_page(tmp_path: Path, monkeypatch) -> None:
    import shutil

    import numpy as np

    from prosper_or_perish_constructor.run_report_charts import build_payload

    # the cost file of the built mod: the current-age map counts, the past-age map does not
    mod = tmp_path / "mod" / "pp" / "in_game" / "common" / "on_action"
    mod.mkdir(parents=True)
    (mod / "pp_advance_research_cost.txt").write_text(
        "﻿x = {\n"
        "\t\t\tadd_to_global_variable_map = { name = pp_advance_cost key = advance_type:a value = 10 }\n"
        "\t\t\tadd_to_global_variable_map = { name = pp_advance_cost_past key = advance_type:a value = 7.5 }\n"
        "\t\t\tadd_to_global_variable_map = { name = pp_advance_cost key = advance_type:b value = 5 }\n"
        "\t\t\tadd_to_global_variable_map = { name = pp_advance_cost key = advance_type:c value = 2.5 }\n}\n", encoding="utf-8")
    project = tmp_path / "constructor.toml"
    project.write_text('[project]\nmod_root = "mod/pp"\n', encoding="utf-8")
    costs = rr.load_advance_costs(tmp_path, project)
    assert costs == {"a": 10.0, "b": 5.0, "c": 2.5}

    run = _trade_run()
    run.locations = run.locations.with_columns(
        pl.col("slug").replace_strict({"paris": 1, "london": 2, "atlantis": 3}, return_dtype=pl.Int64).alias("location_id"),
        pl.col("owner").cast(pl.Int64).alias("owner_country_id"))
    folder = tmp_path / "tables" / "country_advances" / "playthrough_id=run"
    folder.mkdir(parents=True)
    # only s2 has the table; FRA holds a, b and an advance without a cost, ENG a, the landless pretender (3) everything
    pl.DataFrame({"snapshot_id": ["s2"] * 7, "country_id": [2, 2, 2, 1, 3, 3, 3],
                  "advance": ["a", "b", "z", "a", "a", "b", "c"]}).write_parquet(folder / "s2.parquet")
    run.locations, run.research, run.research_saves = rr._research(tmp_path, "run", ["s1", "s2"], run.locations, costs)

    assert run.research_saves == ["s2"]
    assert sorted(run.research.select("country_id", "points").rows()) == [(1, 10.0), (2, 15.0)]
    research = {(s, slug): v for s, slug, v in run.locations.select("snapshot_id", "slug", "research").iter_rows()}
    assert research[("s2", "paris")] == 15.0 and research[("s2", "london")] == 10.0
    assert research[("s2", "atlantis")] is None and research[("s1", "paris")] is None  # unowned; save without the table
    assert rr.research_per_person(run.locations, ["s1", "s2"]) == [("s2", (150 * 15 + 75 * 10) / 225)]
    scale = rr._research_scale(pl.DataFrame({"value": [1_600.0, 9_000.0, 20_000.0, None]}))
    assert scale.kind == "linear" and scale.low == 0.0
    assert [label for _, label in scale.ticks][:4] == ["0", "5.0k", "10.0k", "15.0k"]  # round steps up to the top value
    assert scale.ticks[-1][0] <= scale.high

    payload = build_payload(run)
    # the research charts are on the knowledge page now (run_report_knowledge); the tile and the map stay here
    assert not [c for c in payload["charts"] if c["section"] == "research"]
    (tmp_path / "knowledge.html").write_text('<html><body><main><p><a href="index.html">← Run report</a></p></main></body></html>', encoding="utf-8")
    page = rr.write_page(run, tmp_path, [], payload).read_text(encoding="utf-8")
    assert "<h2 id=research>" not in page and "Research points per person" in page and "in 1347" in page
    # one navigation bar on every page: it lists the pages that exist and replaces the pages' own back links
    assert "href='knowledge.html'" in page and "<a href='goods.html'" not in page and "goodslink" not in page
    knowledge = (tmp_path / "knowledge.html").read_text(encoding="utf-8")
    assert "class='home'>Overview</a>" in knowledge and "← Run report" not in knowledge
    assert "<a href='knowledge.html' class='on'>" in knowledge

    if shutil.which("ffmpeg"):
        index = np.full((20, 40), -1, dtype=np.int32)
        index[4:16, 4:18], index[4:16, 18:30], index[4:16, 30:34] = 0, 1, 2
        canvas = rr.MapCanvas(index=index, tags=["paris", "london", "atlantis"], width=40, height=20,
                              tag_index={"paris": 0, "london": 1, "atlantis": 2})
        monkeypatch.setattr(rr, "_country_colours", lambda repo, project, tags: {})  # only the political map uses them
        monkeypatch.setattr(rr, "political_colours", lambda run, setup: pl.DataFrame(
            schema={"snapshot_id": pl.String, "owner_country_id": pl.Int64, "rgb": pl.Int64}))
        logs: list[str] = []
        spec = next(s for s in rr.default_maps() if s.key == "research")
        (video,) = rr.render_maps(run, canvas, tmp_path / "maps", repo=tmp_path, project=project, fps=2, specs=[spec],
                                  log=logs.append)
        assert video["key"] == "research" and (tmp_path / "maps" / "research.mp4").stat().st_size > 0
        assert logs[0].startswith("map research: 1 frames")  # the save without the table is left out
        page = rr.write_page(run, tmp_path, [video], payload).read_text(encoding="utf-8")
        # the world maps are on their own page, linked from the overview
        assert "maps/research.mp4" not in page and "href='maps.html'" in page
        assert "maps/research.mp4" in (tmp_path / "maps.html").read_text(encoding="utf-8")


def test_speed_chart_from_save_times_leaves_pauses_out(tmp_path: Path) -> None:
    from prosper_or_perish_constructor.run_report_charts import build_payload, speed_charts, speed_running, speed_segments, xaxis

    years = [1342, 1347, 1352, 1357, 1362, 1367, 1372]
    walls = [0, 125, 250, 375, 875, 1000, 1125]  # 25 s per game year, 375 s paused between 1357 and 1362
    snapshots = pl.DataFrame({"snapshot_id": [f"s{y}" for y in years], "year": years,
                              "date_sort": [y * 10000 + 401 for y in years], "mtime": [1.8e9 + w for w in walls]})
    run = rr.RunData("run", "Run", snapshots, pl.DataFrame(), pl.DataFrame(), pl.DataFrame(), pl.DataFrame())
    segments = speed_segments(xaxis(run), snapshots)
    assert [s["pause"] for s in segments] == [False, False, False, True, False, False]
    assert all(abs(v - 25) < 1e-9 for _, v in speed_running(segments))
    (chart,) = speed_charts(run, xaxis(run))
    assert chart["section"] == "speed" and "25.0 seconds per game year on average" in chart["caption"] and "1 stretch " in chart["caption"]
    # 2026-11-28 (Jan): one view only, seconds per game year, as the chart was before; the per-minute view and the
    # comparison of runs are gone
    assert [v["label"] if "label" in v else v.get("name") for v in chart["views"]] == ["Seconds per game year"]
    assert "30 game years in 0.3 h" in chart["caption"]
    # datasets without save file times get no chart
    assert not speed_segments(xaxis(run), snapshots.drop("mtime"))
    # the Years tile carries the same average
    assert rr.speed_average(segments) == 25.0
    trade = _trade_run()
    page = rr.write_page(trade, tmp_path, [], build_payload(trade)).read_text(encoding="utf-8")
    assert "<h2 id=speed>" not in page and "s per game year</div>" not in page


def _urban_run():
    """_trade_run with town rights (an upgrade in Paris, a swap in London), promotions and production per location."""
    from prosper_or_perish_constructor.run_report_urban import RightInfo, UrbanCatalog

    run = _trade_run()
    ids = {"paris": 1, "london": 2, "atlantis": 3}
    run.locations = run.locations.with_columns(
        pl.col("slug").replace_strict(ids, return_dtype=pl.Int64).alias("location_id"),
        pl.col("owner").alias("owner_country_id"),
        pl.col("slug").replace_strict({"paris": "ile_de_france_area", "london": "london_area"}, default=None).alias("area"),
        pl.col("slug").replace_strict({"paris": "city", "london": "town"}, default="rural_settlement").alias("rank"))
    run.urban = UrbanCatalog(rights={
        "textile_charter": RightInfo("specialization", ("cloth",), "royal_textile_rights", True, True),
        "royal_textile_rights": RightInfo("specialization", ("cloth",), None, True, True),
        "brewing_charter": RightInfo("specialization", ("beer",), None, True, True),
        "granary_town": RightInfo("other", ()),
    }, industries={"textiles": ("cloth",), "beverages": ("beer",)})
    run.town_rights = pl.DataFrame({"snapshot_id": ["s1", "s1", "s2", "s2"], "town_right_id": [1, 2, 3, 4],
                                    "location_id": [1, 2, 1, 2],
                                    "type": ["textile_charter", "granary_town", "royal_textile_rights", "brewing_charter"]})
    run.promotions = pl.DataFrame({"snapshot_id": ["s2", "s2"], "promotion_id": [1, 2], "country_id": [2, 1],
                                   "area": ["ile_de_france_area", "london_area"], "type": ["textiles", "beverages"]})
    run.urban_saves = ["s1", "s2"]
    run.production = pl.DataFrame({"snapshot_id": ["s1", "s1", "s2", "s2", "s2"], "location_id": [1, 2, 1, 1, 2],
                                   "good_id": ["cloth", "wheat", "cloth", "wheat", "wheat"], "value": [30.0, 10.0, 30.0, 5.0, 10.0]})
    return run


def test_town_rights_and_promotions_count_changes_fit_and_page(tmp_path: Path) -> None:
    import shutil

    import numpy as np

    from prosper_or_perish_constructor.run_report_charts import build_payload
    from prosper_or_perish_constructor.run_report_urban import promotion_fit, right_changes, right_fit

    run = _urban_run()
    changes = right_changes(run, run.urban_saves).row(0, named=True)
    # Paris: the charter became the royal right; London: the granary right went, a brewing charter came
    assert changes == {"snapshot_id": "s2", "granted": 0, "upgraded": 1, "swapped": 1, "removed": 0, "conquered": 0}
    fit = {r["type"]: r["fit"] for r in right_fit(run).filter(pl.col("snapshot_id") == "s2").iter_rows(named=True)}
    assert fit == {"royal_textile_rights": "best", "brewing_charter": "none"}
    promotions = {r["type"]: (r["fit"], r["rank"]) for r in promotion_fit(run).iter_rows(named=True)}
    assert promotions == {"textiles": ("only", 1), "beverages": ("none", None)}

    payload = build_payload(run)
    keys = {c["key"] for c in payload["charts"] if c["section"] == "towns"}
    assert keys == {"town_rights", "town_rights_heatmap", "town_right_changes", "town_right_fit", "industry_promotions",
                    "industry_promotion_fit"}
    table = next(t for t in payload["tables"] if t["key"] == "town_rights")
    assert [r[0] for r in table["rows"][-1]] == ["Brewing Charter", "Royal Textile Rights"]
    assert table["rows"][-1][1][4] == [["cloth", 30.0]]
    page = rr.write_page(run, tmp_path, [], payload).read_text(encoding="utf-8")
    assert "<h2 id=towns>" in page and ">Town rights<" in page

    # the game's name functions in a right's name resolve to the named place
    from prosper_or_perish_constructor.run_report_urban import right_label

    class Resolver:
        localization = {"magdeburg_rights_town_rights": "", "magdeburg": ""}

        def label(self, key: str) -> str:
            return {"magdeburg_rights_town_rights": "[ShowLocationNameWithNoTooltip('magdeburg')] Rights",
                    "magdeburg": "Magdeburg"}[key]

    run.labels.resolver = Resolver()
    assert right_label(run, "magdeburg_rights_town_rights") == "Magdeburg Rights"

    if shutil.which("ffmpeg"):
        index = np.full((20, 40), -1, dtype=np.int32)
        index[4:16, 4:18], index[4:16, 18:30] = 0, 1
        canvas = rr.MapCanvas(index=index, tags=["paris", "london"], width=40, height=20, tag_index={"paris": 0, "london": 1})
        (video,) = rr.render_promotion_map(run, canvas, tmp_path, fps=2, log=lambda _: None)
        assert (tmp_path / "industry_promotions.mp4").stat().st_size > 0 and video["key"] in rr.PROMOTION_VIDEOS


def test_political_colours_use_save_colours_and_shade_subjects_by_top_overlord() -> None:
    # BRA (save colour) > NOR (subject) > ICE (subject of a subject); FRA has no save colour (setup colour by tag)
    countries = pl.DataFrame({
        "snapshot_id": ["s1"] * 4,
        "country_id": [1, 2, 3, 4],
        "country_tag": ["BRA", "NOR", "ICE", "FRA"],
        "map_color": ["#0f1a4c", "#75a5bd", "#2a3b75", None],
        "is_subject": [False, True, True, False],
        "overlord_country_id": [None, 1, 2, None],
        "subject_type": [None, "fiefdom", "dominion", None],
    })
    run = rr.RunData("run", "Run", pl.DataFrame(), pl.DataFrame(), pl.DataFrame(), pl.DataFrame(), countries, pl.DataFrame())
    rgb = dict(rr.political_colours(run, {"FRA": (10, 20, 30)}).select("owner_country_id", "rgb").iter_rows())
    unpack = lambda p: ((p >> 16) & 255, (p >> 8) & 255, p & 255)  # noqa: E731
    assert unpack(rgb[1]) == (0x0F, 0x1A, 0x4C)
    assert unpack(rgb[4]) == (10, 20, 30)
    from prosper_or_perish_constructor.savegame_maps import _subject_variant_rgb

    assert unpack(rgb[2]) == _subject_variant_rgb((0x0F, 0x1A, 0x4C), "NOR", "fiefdom")
    assert unpack(rgb[3]) == _subject_variant_rgb((0x0F, 0x1A, 0x4C), "ICE", "dominion")  # top overlord, not NOR


def test_settlement_ranks_count_owned_locations_and_their_people() -> None:
    """Rank chart: owned locations only, people shares sum to 100, town-or-larger share per region and world."""

    run = _trade_run()
    rank = {"paris": "city", "london": "rural_settlement", "atlantis": "rural_settlement"}
    run.locations = run.locations.with_columns(
        pl.col("slug").replace_strict(rank).alias("rank"),
        pl.col("owner").alias("owner_country_id"))  # atlantis has no owner: left out
    from prosper_or_perish_constructor.run_report_charts import build_payload

    charts = {c["key"]: c for c in build_payload(run)["charts"]}
    views = {v["label"]: v["option"]["series"] for v in charts["settlement_ranks"]["views"]}
    counts = {s["name"]: [p[1] for p in s["data"]] for s in views["Locations"]}
    assert counts == {"Rural settlements": [1.0, 1.0], "Cities": [1.0, 1.0]}
    shares = {s["name"]: s["data"][0][1] for s in views["Share of people"]}
    assert abs(shares["Cities"] - 100 / 150 * 100) < 0.01 and abs(sum(shares.values()) - 100) < 0.02
    regional = {s["name"]: s["data"][0][1] for s in views["Town or larger, by region"]}
    assert regional["World"] == shares["Cities"] and regional["Western Europe"] == 100 and regional["British Isles"] == 0
