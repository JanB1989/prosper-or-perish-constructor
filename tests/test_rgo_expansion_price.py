"""Zero RGO Output: expanding an RGO is priced out of reach for every raw material (Jan, 2026-12-12)."""

from __future__ import annotations

from pathlib import Path

from eu5gameparser.clausewitz.syntax import CList
from eu5gameparser.load_order import load_merged_directory, load_profile


ROOT = Path(__file__).resolve().parents[1]
LOAD_ORDER = ROOT / "constructor.load_order.toml"
RGO_EXPANSION_GOLD = 999_000
CATEGORIES = {"farming", "mining", "hunting", "gathering", "forestry"}


def _values(block: CList, key: str) -> list[str]:
    return [str(item.value) for item in block.entries if getattr(item, "key", None) == key]


def test_every_raw_material_expansion_costs_999000_gold() -> None:
    profile = load_profile("constructor", LOAD_ORDER)

    raw_goods: dict[str, str] = {}
    for entry in load_merged_directory(profile, "goods").entries:
        if isinstance(entry.value, CList) and (method := _values(entry.value, "method")):
            raw_goods[entry.key] = method[-1]
    assert raw_goods, "no raw materials found"
    assert set(raw_goods.values()) == CATEGORIES, raw_goods

    prices = {entry.key: entry.value for entry in load_merged_directory(profile, "prices").entries}
    for good, category in sorted(raw_goods.items()):
        block = prices[f"expand_rgo_{category}"]
        assert isinstance(block, CList)
        gold = _values(block, "gold")
        # TRY_INJECT sets the key again; the engine keeps the last value (as for the road prices), the parser lists both.
        assert gold and float(gold[-1]) == RGO_EXPANSION_GOLD, (good, category, gold)
        assert _values(block, "scaled_gold") == [], (good, category)


def test_cheapest_country_price_stays_out_of_reach() -> None:
    # Country price = gold x (GOODS_RGO_BASE_COST 0.5 + GOODS_RGO_PRICE_SCALE 0.25 x default price); the cheapest
    # raw good (default price 0.5) still pays over 600,000 gold.
    assert RGO_EXPANSION_GOLD * (0.5 + 0.25 * 0.5) > 600_000
