from pathlib import Path

import numpy as np
import polars as pl
import pytest

from prosper_or_perish_constructor import run_report_goods as rg


def _recipes() -> rg.Recipes:
    """Two methods: weaving (2 wool -> 1 cloth per level, 0.5 k workers) and grazing (4 wool per level, 1 k workers)."""
    recipes = object.__new__(rg.Recipes)
    recipes.outputs = pl.DataFrame({"method": ["weave", "graze"], "good_id": ["cloth", "wool"], "per_level": [1.0, 4.0]})
    recipes.inputs = pl.DataFrame({"method": ["weave"], "good_id": ["wool"], "per_level": [2.0]})
    recipes.workers = pl.DataFrame({"building_type": ["weaver", "sheep_farm"], "workers_per_level": [0.5, 1.0]})
    recipes.method_building = {"weave": "weaver", "graze": "sheep_farm"}
    recipes.categories = {"weaver": "crafts_category", "sheep_farm": "farm_category"}
    recipes.base_production = {"wool": 0.5}
    recipes.digest = "test"
    return recipes


def _dataset(root: Path) -> Path:
    """One save, two markets: Paris (western_europe) weaves cloth from its wool RGO, a sheep farm and its 2k idle
    peasants' base production (0.5 wool per 1,000), London weaves at half staffing and imports wool."""
    tables = {
        "locations": {"location_id": [1, 2], "slug": ["paris", "london"], "market_id": [1, 2], "raw_material": ["wool", None],
                      "rgo_employed": [2.0, 0.0], "macro_region": ["western_europe", "british_isles"], "super_region": ["europe", "europe"],
                      "unemployed_peasants": [2.0, 0.0]},
        "markets": {"market_id": [1, 2], "center_location_id": [1, 2]},
        "buildings": {"building_id": [10, 11, 12], "building_type": ["weaver", "weaver", "sheep_farm"], "location_id": [1, 2, 1],
                      "market_id": [1, 2, 1], "level": [2.0, 1.0, 1.0], "employed": [1.0, 0.25, 1.0]},
        "building_methods": {"building_id": [10, 11, 12], "production_method": ["weave", "weave", "graze"]},
        # Paris sends 1 wool to London (it ran); a second route did not run
        "trades": {"good_id": ["wool", "wool"], "from_market": [1, 1], "to_market": [2, 2], "cached": [1.0, 5.0],
                   "happened": ["yes", "no"]},
        "market_goods": {
            "market_id": [1, 1, 2, 2], "good_id": ["cloth", "wool", "cloth", "wool"], "price": [3.0, 1.0, 3.5, 1.2],
            "default_price": [3.0, 1.0, 3.0, 1.0], "supply": [3.0, 10.0, 1.0, 1.0], "demand": [2.0, 4.0, 1.0, 1.0],
            "stockpile": [5.0, 0.0, 0.0, 0.0], "supplied_Production": [3.0, 10.0, 1.0, 0.0],
            "demanded_Building": [0.0, 4.0, 0.0, 1.0], "taken_Building": [0.0, 3.0, 0.0, 1.0],
            "demanded_Pops": [2.0, 0.0, 1.0, 0.0], "taken_Pops": [2.0, 0.0, 0.5, 0.0],
            "supplied_Trade": [0.0, 0.0, 0.0, 1.0], "demanded_Trade": [0.0, 1.0, 0.0, 0.0],
        },
    }
    dataset = root / "dataset"
    for table, columns in tables.items():
        folder = dataset / "tables" / table / "playthrough_id=run"
        folder.mkdir(parents=True)
        pl.DataFrame(columns).write_parquet(folder / "s1.parquet")
    return dataset


def test_fit_factors_split_buildings_and_rgos() -> None:
    # buildings alone make 2 x recipe, RGOs alone 0.5 x; a mixed market follows both
    actual = np.array([4.0, 1.0, 2.0 * 3 + 0.5 * 4])
    buildings, rgos = np.array([2.0, 0.0, 3.0]), np.array([0.0, 2.0, 4.0])
    fb, fr = rg.fit_factors(actual, buildings, rgos)
    assert fb == pytest.approx(2.0) and fr == pytest.approx(0.5)
    # a kind with no markets falls back to 1
    assert rg.fit_factors(np.array([3.0]), np.array([3.0]), np.array([0.0])) == (pytest.approx(1.0), 1.0)


def test_save_flows_add_up_to_the_market_totals(tmp_path: Path) -> None:
    flows = rg.save_flows(_dataset(tmp_path), "run", "s1", _recipes())
    producers = flows["producers"]
    made = dict(producers.group_by("good_id").agg(pl.col("amount").sum()).iter_rows())
    assert made["cloth"] == pytest.approx(4.0) and made["wool"] == pytest.approx(10.0)
    cloth = {r["region"]: r for r in producers.filter(pl.col("good_id") == "cloth").iter_rows(named=True)}
    # Paris: recipe 2 (2 levels, full staff) -> 3 made; London: recipe 0.5 (half staffed) -> 1 made
    assert cloth["western_europe"]["recipe"] == pytest.approx(2.0) and cloth["western_europe"]["amount"] == pytest.approx(3.0)
    assert cloth["british_isles"]["recipe"] == pytest.approx(0.5) and cloth["british_isles"]["amount"] == pytest.approx(1.0)
    wool = {r["building_type"]: r for r in producers.filter(pl.col("good_id") == "wool").iter_rows(named=True)}
    assert set(wool) == {"sheep_farm", rg.RGO, rg.IDLE} and all(r["amount"] > 0 for r in wool.values())
    assert wool[rg.RGO]["workers"] == pytest.approx(2.0) and wool["sheep_farm"]["levels"] == pytest.approx(1.0)
    # the idle peasants' base production comes off first: 2k x 0.5; the farm and the RGO share the other 9
    assert wool[rg.IDLE]["amount"] == pytest.approx(1.0) and wool[rg.IDLE]["workers"] == pytest.approx(2.0)
    assert wool["sheep_farm"]["amount"] + wool[rg.RGO]["amount"] == pytest.approx(9.0)
    used = {r["region"]: r for r in flows["consumers"].iter_rows(named=True)}
    assert used["western_europe"]["wanted"] == pytest.approx(4.0) and used["western_europe"]["received"] == pytest.approx(3.0)
    assert used["british_isles"]["received"] == pytest.approx(1.0)
    pops = {(r["good_id"], r["region"]): r for r in flows["demand"].filter(pl.col("bucket") == "Pops").iter_rows(named=True)}
    assert pops[("cloth", "british_isles")]["wanted"] == 1.0 and pops[("cloth", "british_isles")]["received"] == 0.5
    imports = flows["supply"].filter((pl.col("bucket") == "Trade") & (pl.col("good_id") == "wool"))
    assert imports.select("region", "amount").rows() == [("british_isles", 1.0)]

    trade = {r["region"]: (r["imports"], r["exports"]) for r in flows["trade"].iter_rows(named=True)}
    assert trade == {"british_isles": (1.0, 0.0), "western_europe": (0.0, 1.0)}

    encoded = rg.encode_save(flows, rg.Index())
    assert len(encoded["x"]) == 2
    assert {k: len(v) for k, v in encoded.items()}["p"] == producers.height


def test_labour_is_a_good_of_the_page_and_the_other_bookkeeping_goods_are_not(tmp_path: Path) -> None:
    dataset = _dataset(tmp_path)
    path = dataset / "tables" / "market_goods" / "playthrough_id=run" / "s1.parquet"
    rows = pl.read_parquet(path)
    extra = {c: [0.0, 0.0] for c in rows.columns}
    # Paris: its 2k idle peasants make 2 labour, the weaver asks for 1; the offset good sits beside it
    extra.update({"market_id": [1, 1], "good_id": ["manual_labor", "offset"], "price": [1.0, 1.0], "default_price": [5.0, 1.0],
                  "supply": [4.0, 1.0], "demand": [1.0, 1.0], "supplied_Production": [2.0, 1.0],
                  "demanded_Building": [1.0, 1.0], "taken_Building": [1.0, 1.0]})
    pl.concat([rows, pl.DataFrame(extra, schema=rows.schema)]).write_parquet(path)
    recipes = _recipes()
    recipes.inputs = pl.concat([recipes.inputs, pl.DataFrame({"method": ["weave"], "good_id": ["manual_labor"], "per_level": [0.5]})])
    recipes.base_production = {"wool": 0.5, "manual_labor": 1.0}
    flows = rg.save_flows(dataset, "run", "s1", recipes)
    listed = set(flows["market"]["good_id"].to_list())
    assert "manual_labor" in listed and "offset" not in listed
    bought = flows["consumers"].filter(pl.col("good_id") == "manual_labor")
    assert bought["building_type"].to_list() == ["weaver"] and bought["wanted"].sum() == pytest.approx(1.0)
    made = flows["producers"].filter(pl.col("good_id") == "manual_labor")
    assert made["building_type"].to_list() == [rg.IDLE] and made["amount"].sum() == pytest.approx(2.0)


def test_workforce_counts_every_employed_worker_once(tmp_path: Path) -> None:
    """RGO workers make the raw material; a building's workers split over its goods by output value at the default price;
    a building that makes only dummy goods or has no method is "no goods output" (good_id null); idle peasants never
    count. The sum is every employed worker of the save."""
    dataset = _dataset(tmp_path)
    folder = dataset / "tables"
    # the sheep farm runs a second slot that makes 1 cloth per level (value 3 vs 4 wool x 1): its 1k workers split 4:3;
    # a tavern (Province Food only) and a manor (no method) employ 0.6k and 0.4k
    pl.DataFrame({"building_id": [10, 11, 12, 12, 13], "production_method": ["weave", "weave", "graze", "shear", "serve"]}).write_parquet(
        folder / "building_methods" / "playthrough_id=run" / "s1.parquet")
    buildings = pl.read_parquet(folder / "buildings" / "playthrough_id=run" / "s1.parquet")
    pl.concat([buildings, pl.DataFrame({"building_id": [13, 14], "building_type": ["tavern", "manor"], "location_id": [1, 2],
                                        "market_id": [1, 2], "level": [1.0, 1.0], "employed": [0.6, 0.4]})]).write_parquet(
        folder / "buildings" / "playthrough_id=run" / "s1.parquet")
    recipes = _recipes()
    recipes.outputs = pl.concat([recipes.outputs, pl.DataFrame({"method": ["shear", "serve"], "good_id": ["cloth", "local_food"], "per_level": [1.0, 5.0]})])
    flows = rg.save_flows(dataset, "run", "s1", recipes)
    work = flows["workforce"]
    by_good = {g: w for g, w in work.group_by("good_id").agg(pl.col("workers").sum()).iter_rows()}
    # weavers 1 + 0.25, the farm's cloth slot 3/7; wool: RGO 2 + farm 4/7; no goods output: tavern + manor
    assert by_good["cloth"] == pytest.approx(1.25 + 3 / 7)
    assert by_good["wool"] == pytest.approx(2.0 + 4 / 7)
    assert by_good[None] == pytest.approx(1.0)
    assert set(work.filter(pl.col("good_id").is_null())["building_type"]) == {"tavern", "manor"}
    # every employed worker once: buildings 1 + 0.25 + 1 + 0.6 + 0.4, RGO 2 (the 2k idle peasants are not in it)
    assert work["workers"].sum() == pytest.approx(5.25)
    assert rg.IDLE not in set(work["building_type"])
    f = rg.encode_save(flows, rg.Index())["f"]
    assert len(f) == work.height and all(len(r) == 4 for r in f) and sum(r[0] == -1 for r in f) == 2


def test_worker_processes_fill_the_same_flows_as_one_save_at_a_time(tmp_path: Path) -> None:
    import shutil

    dataset = _dataset(tmp_path)
    for folder in (dataset / "tables").iterdir():  # a second save, a copy of the first
        part = folder / "playthrough_id=run"
        shutil.copy(part / "s1.parquet", part / "s2.parquet")
    recipes, cache = _recipes(), tmp_path / "cache"
    rg.fill_caches("run", ["s1", "s2"], dataset, recipes, None, goods_cache=cache, food_cache=None, workers=2, log=lambda _: None)
    for snapshot in ("s1", "s2"):
        folder = cache / f"{snapshot}.{recipes.digest}.{rg.CACHE_VERSION}"
        assert (folder / "done").is_file()
        direct = rg.save_flows(dataset, "run", snapshot, recipes)
        for table in rg.FLOW_TABLES:
            keys = [c for c in direct[table].columns if direct[table].schema[c] == pl.String]
            assert pl.read_parquet(folder / f"{table}.parquet").sort(keys).equals(direct[table].sort(keys)), table


def test_goods_page_reads_its_data_files() -> None:
    from prosper_or_perish_constructor.run_report_goods_page import goods_page_html

    page = goods_page_html("Run x", (1337, 1400))
    assert "goods/index.js" in page and "goods/summary.js" in page and "id=goodlist" in page and "type: 'sankey'" in page
    assert "Price across markets" in page and "Months across markets" in page and "Fill across markets" in page and "&tv=${S.tv}" in page
    assert "e.bands.months" in page and "e.bands.fill" in page
    assert "<span class=l-months>months</span>" in page and "O.months[i]" in page and "monthsColor(mo)" in page
    assert "priceColor(pr)" in page and "' hi'" not in page  # prices coloured around the normal price, no fixed thresholds
    assert "<span class=l-work>work</span>" in page and "workforceShares(D)" in page and "No goods output" in page and "class=gwork" in page


def test_consumption_splits_into_minting_slaves_and_orders(tmp_path: Path) -> None:
    dataset = _dataset(tmp_path)
    path = dataset / "tables" / "market_goods" / "playthrough_id=run" / "s1.parquet"
    goods = pl.read_parquet(path)
    extra = pl.concat([goods.head(1).with_columns(pl.lit(g).alias("good_id")) for g in ("goods_gold", "silver", "copper", "slaves_goods", "wine")])
    both = pl.concat([goods, extra]).with_columns(
        pl.when(pl.col("good_id").is_in(["cloth", "wool"])).then(0.0).otherwise(5.0).alias("demanded_Consumption"),
        pl.when(pl.col("good_id").is_in(["cloth", "wool"])).then(0.0).otherwise(4.0).alias("taken_Consumption"))
    both.write_parquet(path)
    flows = rg.save_flows(dataset, "run", "s1", _recipes())
    split = {g: b for g, b, w in flows["demand"].select("good_id", "bucket", "wanted").iter_rows()
             if b in ("Minting", "SlaveRgos", "Consumption") and w == 5.0}
    assert split == {"goods_gold": "Minting", "silver": "Minting", "copper": "Minting", "slaves_goods": "SlaveRgos", "wine": "Consumption"}
    pops = flows["demand"].filter((pl.col("bucket") == "Pops") & (pl.col("good_id") == "silver"))
    assert pops.height == 1  # only Consumption is split: a minted good's pop demand stays Pops
    assert rg.encode_save(flows, rg.Index())["d"]  # every bucket has an index


def test_crown_slider_demand_is_split_out_of_temporary(tmp_path: Path) -> None:
    dataset = _dataset(tmp_path)
    path = dataset / "tables" / "market_goods" / "playthrough_id=run" / "s1.parquet"
    # Paris: 3 cloth of temporary demand, 1.5 received; London: 0.2 cloth, all received
    pl.read_parquet(path).with_columns(pl.Series("demanded_Temporary", [3.0, 0.0, 0.2, 0.0]),
                                       pl.Series("taken_Temporary", [1.5, 0.0, 0.2, 0.0])).write_parquet(path)
    folder = dataset / "tables" / rg.SLIDER_MARKETS / "playthrough_id=run"
    folder.mkdir(parents=True)
    # Paris' courts spend 10 gold (two court baskets) and its envoys 5; London's court 4 gold, more than the market shows
    pl.DataFrame({"location_id": [1, 1, 1, 1, 2], "value": [6.0, 4.0, 5.0, 1.0, 4.0],
                  "name": ["pp_sd_court_europe", "pp_sd_court_east_asia", "pp_sd_diplomatic", "pp_sd_any", "pp_sd_court_europe"]}).write_parquet(folder / "s1.parquet")
    recipes = _recipes()
    recipes.slider_baskets = rg.parse_slider_baskets(
        "pp_sd_court_europe = {\n\tcloth = 0.1\n\tcategory = special_demands\n}\n"
        "pp_sd_court_east_asia = {\n\tcloth = 0.1\n\tsilk = 0.5\n}\n"
        "pp_sd_diplomatic = {\n\tcloth = 0.2\n}\npp_other = {\n\tcloth = 9\n}\n")
    assert set(recipes.slider_baskets["bucket"]) == {"SliderCourt", "SliderDiplomatic"}
    flows = rg.save_flows(dataset, "run", "s1", recipes)
    got = {(r, b): (w, x) for r, b, w, x in flows["demand"].filter(pl.col("good_id") == "cloth").select("region", "bucket", "wanted", "received").iter_rows()}
    assert got[("western_europe", "SliderCourt")] == pytest.approx((1.0, 0.5))  # 10 gold x 0.1, half received
    assert got[("western_europe", "SliderDiplomatic")] == pytest.approx((1.0, 0.5))
    assert got[("western_europe", "Temporary")] == pytest.approx((1.0, 0.5))  # what is left is events
    assert got[("british_isles", "SliderCourt")] == pytest.approx((0.2, 0.2))  # 0.4 asked, the market shows 0.2
    assert ("british_isles", "Temporary") not in got
    assert rg.encode_save(flows, rg.Index())["d"]
    # without baskets the temporary demand stays whole
    whole = rg.save_flows(dataset, "run", "s1", _recipes())["demand"].filter(pl.col("good_id") == "cloth")
    assert set(whole["bucket"]) == {"Pops", "Temporary"}


def test_market_figures_carry_the_months_stored(tmp_path: Path) -> None:
    """Stock ÷ demand of the typical market per good, in each region and in the world: the median weighted by demand, so a
    full market that hardly uses the good does not lift it, and a good nobody wants has none instead of reading empty."""
    dataset = _dataset(tmp_path)
    path = dataset / "tables" / "market_goods" / "playthrough_id=run" / "s1.parquet"
    goods = pl.read_parquet(path)
    # fine_cloth: Paris uses 10 and holds 20 (2 months), London uses 0.1 and sits on 500; silk: nobody wants it
    extra = pl.concat([
        goods.filter(pl.col("good_id") == "cloth").with_columns(pl.lit("fine_cloth").alias("good_id"), pl.Series("demand", [10.0, 0.1]), pl.Series("stockpile", [20.0, 500.0])),
        goods.head(1).with_columns(pl.lit("silk").alias("good_id"), pl.lit(0.0).alias("demand"), pl.lit(9.0).alias("stockpile")),
    ])
    pl.concat([goods, extra]).write_parquet(path)
    flows = rg.save_flows(dataset, "run", "s1", _recipes())
    region = {(r["good_id"], r["region"]): r["months"] for r in flows["market"].iter_rows(named=True)}
    assert region[("cloth", "western_europe")] == pytest.approx(2.5)  # Paris: 5 cloth, demand 2
    assert region[("cloth", "british_isles")] == 0
    assert region[("silk", "western_europe")] is None
    world = dict(flows["stock_months"].iter_rows())
    assert world["fine_cloth"] == pytest.approx(2.0)  # world stock ÷ world demand would read 51
    assert world["cloth"] == pytest.approx(2.5) and "silk" not in world
    encoded = rg.encode_save(flows, rg.Index())
    assert all(len(row) == 11 for row in encoded["m"]) and len(encoded["w"]) == len(world)


def test_market_bands_weight_markets_by_volume_and_read_the_stock_cap() -> None:
    """Three markets trade cloth: the big one (volume 70) holds the median; fill = stock / cap, clipped; a market
    without a cap counts for the price only, a market without volume not at all."""
    mg = pl.DataFrame({
        "snapshot_id": ["s1"] * 5 + ["s2"],
        "good_id": ["cloth"] * 4 + ["wool", "cloth"],
        "price": [1.0, 2.0, 4.0, 9.0, 1.0, 3.0],
        "default_price": [2.0] * 6,
        "supply": [5.0, 35.0, 10.0, 0.0, 1.0, 1.0],
        "demand": [5.0, 35.0, 10.0, 0.0, 1.0, 1.0],
        "stockpile": [0.0, 50.0, 300.0, 10.0, 5.0, 1.0],
        "stock_cap": [100.0, 100.0, 200.0, 100.0, None, 100.0],
    })
    bands = rg.market_bands(mg, ["s1", "s2", "s3"])
    assert bands["cloth"]["price"][0] == [0.5, 1, 1, 1, 2]  # 10 % / 70 % / 20 % of the volume at 0.5x / 1x / 2x
    assert bands["cloth"]["fill"][0] == [0, 0.5, 0.5, 0.5, 1]  # 300 of a 200 cap counts as full
    assert bands["cloth"]["months"][0] == [0, 1.43, 1.43, 1.43, 24]  # 50 of 35 demand; 30 months read as the chart's top
    assert bands["cloth"]["price"][1] == [1.5] * 5 and bands["cloth"]["price"][2] is None
    assert bands["wool"]["price"][0] == [0.5] * 5 and bands["wool"]["fill"][0] is None and bands["wool"]["months"][0] == [5] * 5
    assert rg.market_bands(mg.drop("stock_cap"), ["s1"]) == {}


def test_report_data_loads_from_disk_and_from_the_site() -> None:
    """Data scripts, not fetch(): a browser refuses fetch() on a report opened from disk (Jan, 2026-10-28)."""
    import json

    from prosper_or_perish_constructor.run_report_data import data_script
    from prosper_or_perish_constructor.run_report_food_page import food_page_html
    from prosper_or_perish_constructor.run_report_goods_page import goods_page_html

    text = data_script("goods/003.js", {"p": [[1, 2.5]], "name": "a \"b\""})
    prefix = '(window.PP_DATA=window.PP_DATA||{})["goods/003.js"]='
    assert text.startswith(prefix) and text.endswith(";\n")
    assert json.loads(text[len(prefix):-2]) == {"p": [[1, 2.5]], "name": 'a "b"'}
    for page in (goods_page_html("Run x", (1337, 1400)), food_page_html("Run x", (1337, 1400))):
        assert "fetch(" not in page and "function loadData(name)" in page and ".json'" not in page
