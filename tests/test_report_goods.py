"""The run report counts a whitelist of goods (config/report_goods.toml): every good of the game and the mod sits on
exactly one of its two lists, so a new good fails here until someone decides whether the report counts it."""

import csv
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_good_is_on_exactly_one_report_list() -> None:
    lists = tomllib.loads((ROOT / "config" / "report_goods.toml").read_text(encoding="utf-8"))
    counted, not_counted = set(lists["counted"]), set(lists["not_counted"])
    with (ROOT / "config" / "goods_categories.csv").open(encoding="utf-8") as handle:
        goods = {row["good"] for row in csv.DictReader(handle)}
    assert not counted & not_counted, sorted(counted & not_counted)
    assert goods - counted - not_counted == set(), f"goods on neither list: {sorted(goods - counted - not_counted)}"
    assert (counted | not_counted) - goods == set(), f"not a good: {sorted((counted | not_counted) - goods)}"


def test_bookkeeping_goods_are_not_counted() -> None:
    lists = tomllib.loads((ROOT / "config" / "report_goods.toml").read_text(encoding="utf-8"))
    for good in ("offset", "logistics", "local_food", "manual_labor", "province_food_sales", "pp_alms",
                 "pp_tavern_fare", "pp_tavern_sales"):
        assert good in lists["not_counted"], good
