"""Rebuild the mod's hand-kept vanilla GUI overrides from the current vanilla files (run after an EU5 update).

Each override is the vanilla file plus the mod's own changes, which are written down here so the next game update
only needs a rerun: the stored-food gauges (the script value ``pp_province_food_storage_months`` instead of the
vanilla food-capacity percentage), for the Europedia, the Prosper or Perish page (its button and its cards, taken from the current mod
file), for the build panel a layout that fits PP's many-slot, many-input buildings (``port_build_location``), the
same for the location view's rows (``port_location_rows``, ``port_location_production``) and the building window's
header (``port_building_view``), and
for the market, the goods and markets ledgers and the trade-order goods picker the internal goods hidden
(``port_internal_goods``), and in the market's goods rows a readable stockpile column (``port_market_stockpile``),
and the Construction Plan's tab at the end of the top-left panel's tab row (``port_left_panel``), and in the advance
tree a chip on every advance not yet researched that shows its research time in years (``port_technology_view``),
and in the Economy view the Tavern sponsorship card above the maintenance sliders (``port_economy_view``) and the goods
the court, diplomatic and cultural sliders buy under their cards (``slider_goods_gui``).
Everything else is vanilla, so whatever the game adds to these windows stays visible.

``location_window.gui`` is not handled here: it is generated from the World Builder export by the finalize step of
``ppc build`` / ``ppc sync`` (location_view.py), followed by the finalize GUI steps ``gui_compat.strip`` ->
``compile_food_storage_gui`` -> ``gui_compat.protect``, which write the food-storage divisor and the CMF-proof ``pp_``
type copies.

    uv run python tools/port_vanilla_gui.py            # write the overrides into the mod
    uv run python tools/port_vanilla_gui.py --check    # report which overrides differ from a fresh port
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
MOD_ROOT = REPO / "mod" / "pp"
GUI = Path("in_game/gui")
MONTHS_VALUE = "pp_province_food_storage_months"   # script value, in_game/common/script_values/pp_province_food_storage.txt
# divisor placeholder; compile_food_storage_gui writes the configured maximum
DIVISOR = "24"

# file -> scope of the province whose food the vanilla gauges show
FOOD_GAUGE_FILES: dict[str, str] = {
    "attribute_columns/province.gui": "InteractionTarget.GetProvince",
    "food_production_lateralview.gui": "Province",
    "location_production_lateralview.gui": "Province",
    "selected_market_view.gui": "Province",
    "shared/province_tooltips.gui": "Province",
    "town_rights.gui": "Province",   # 1.4 moved the province list here from the expansion view
}
# overrides the mod no longer needs (pure vanilla after the port)
# retired overrides: zz_pp_building_type_header.gui re-declared the Production window's rows only for the Construction
# Plan's building marks (gone 2026-11-19, a plan is a town right now)
RETIRED = ("expansion_lateralview.gui", "shared/zz_pp_building_type_header.gui")
EUROPEDIA = "encyclopedia_lateralview.gui"
# the build panel ("Building <type>"): width (vanilla left panel 570; a six-slot row with the value columns needs
# ~920), row width (fixed: the rows sit in flowcontainers; panel minus list margins and scrollbar, 45 in vanilla, and
# some slack), location card (vanilla 150) and the input goods per line of a slot filter row (the Cookshop slot has 22)
BUILD_LOCATION = "build_location_lateralview.gui"
BUILD_PANEL_WIDTH = 990
BUILD_ROW_WIDTH = BUILD_PANEL_WIDTH - 60
BUILD_LOCATION_CARD_WIDTH = 175
BUILD_INPUTS_PER_LINE = 14
# the location rows keep vanilla's production efficiencies (two methods per column) and get one value per column:
# build cost, payback time, profit and tax income per level. Payback = build cost / profit per level per month, in years (the
# Construction Manager mod's ROI by profit; its tooltip also gives the years by tax income); per (built, unbuilt)
# branch the profit and the tax income per level
BUILD_EFFICIENCY_WIDTH = 70   # one column of production efficiencies (the header button sits over the last one)
BUILD_VALUE_WIDTHS = (55, 55, 60, 60)   # build cost, payback, profit, tax income
BUILD_VALUE_MARGIN = 5                  # left and right of the value columns
BUILD_PAYBACK_INCOME = ("Building.GetIncomeToOwnerPerLevel",
                        "GetBuildingTypeIncomeToOwnerInLocation(BuildingType.Self, Location.Self)")
BUILD_PAYBACK_PROFIT = ("Building.GetProfitPerLevel", "GetBuildingTypeProfitInLocation(BuildingType.Self, Location.Self)")
BUILD_PAYBACK_BASIS = BUILD_PAYBACK_PROFIT
BUILD_PAYBACK_COST = "GetBuildOrExpandBuildingCost(BuildingType.Self, Location.Self)"
BUILD_PAYBACK_TOOLTIP = ("PP_BUILD_PAYBACK_TT_BUILT", "PP_BUILD_PAYBACK_TT_UNBUILT")   # pp_build_panel_l_english.yml
BUILD_COST_SORT_KEY = "cost"   # engine key of the build list (BUILDING_LOCATION_SORT_BY_COST), unused by vanilla
# payback order: the engine sorts only by its own keys, so the header's payback button (global GUI variable) draws
# the list once per payback band, shortest first; inside a band the selected sort holds. Band upper edges in years,
# then one band above the last edge and one for no payback (profit 0 or less). The rows are vanilla's, each built
# only in its band (DataModelRepeatedItem of 1 or 0), so the payback order builds as many rows as the selected sort.
# Every band checks every location each frame (bands x locations; 27 bands of two comparisons each lagged the whole
# game in game, 2026-10-17), so each test is one cost and one profit call (whole years, payback_whole_years) and the
# bands are one year wide up to BUILD_PAYBACK_BANDS[-1], then one top band that also holds the unprofitable rows.
BUILD_PAYBACK_VARIABLE = "pp_build_payback_order"
BUILD_SORT_BUTTONS = 11   # the header's engine sort buttons (vanilla's 10 and cost); each one leaves the payback order
BUILD_PAYBACK_BANDS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
# the location view ("Production in <location>"): same columns, slot layout and payback order as the build panel. Its
# rows are vanilla types in production_lateralview.gui (re-declared by CMF), so the mod uses pp_ copies of them.
LOCATION_PRODUCTION = "location_production_lateralview.gui"
PRODUCTION = "production_lateralview.gui"
LOCATION_ROWS_GUI = "shared/pp_location_building_rows.gui"
LOCATION_ROW_TYPES = ("location_filtered_header_with_candidate", "location_filtered_header_no_candidate")
LOCATION_VALUES_UNBUILT = "pp_location_values_unbuilt"
LOCATION_SORT_BUTTONS = 5
# the built row's building icon column at a fixed width: vanilla's stretch factor gives it a ninth of the row (~58 in
# the 570 panel, ~100 in PP's), which pushed a five-slot row's level buttons out of the row (Jan, 2026-10-26)
LOCATION_ICON_WIDTH = 58
# a spacer at the right end of the header keeps its value buttons over the row's columns: the list is the panel minus
# the window margins (15 each side), the header's level button (125) ends 6 inside the row's right edge (builder 120
# after a spacing of 4, card margins 4 + 3)
LIST_MARGIN = 15
LOCATION_HEADER_SPACER = BUILD_PANEL_WIDTH - 2 * LIST_MARGIN - (BUILD_ROW_WIDTH - 6)
# the building window's header row: slots and efficiencies two per column (vanilla 570 wide; six slots need ~750)
BUILDING_VIEW = "building_view.gui"
BUILDING_VIEW_WIDTH = 760
# the left panels share one search filter menu, vanilla opens it at x 570: the wider PP panels write their width into
# their Vars (PANEL_WIDTH_VARIABLE) and the menu opens there (port_select_search_filter)
SEARCH_FILTER = "select_search_filter.gui"
PANEL_WIDTH_VARIABLE = "pp_panel_width"
BUILD_PAYBACK_MIN_PROFIT = 0.05   # profit per level per month counted at least this in the band key (no division by 0)
# the mod's internal goods: accounting goods pinned at their price floor that no one trades or consumes (in_game/common/
# goods/pp_goods_*.txt). The market, the goods ledger, the markets ledger's surplus/demand icons and the trade-order
# goods picker skip them; building panels, production methods and most tooltips still show them (the country's top
# goods lists hide offset, INTERNAL_GOODS_TEXT_LISTS).
INTERNAL_GOODS = ("offset", "logistics", "local_food", "province_food_sales", "pp_alms", "pp_tavern_fare", "pp_tavern_sales")
INTERNAL_GOODS_TEMPLATE = "pp_hide_internal_goods"
INTERNAL_GOODS_GUI = "shared/pp_internal_goods.gui"
MARKET_GOODS = "panels/market/market_goods.gui"
MARKET_VIEW = "selected_market_view.gui"
# the market panel (port_market_view): wider than the vanilla left panel (570) for the stockpile column and the split
# price cell below. A row's cells get the panel's width less MARKET_ROW_LOSS (measured in game 2026-11-01: 568 at
# 650) and need 678: icon 30, stockpile 100, months stored 58, local balance/imports/exports 3 x 62, arrow 15, balance 62,
# price 44 + 52, margin 2, actions 129
MARKET_PANEL_WIDTH = 760
MARKET_ROW_LOSS = 82
# the market's stockpile column (port_market_stockpile): cell = bar + 4 spacing + amount + gap (vanilla: 15); the gap
# keeps the amount off the next column's numbers, which fill their cells (Jan, 2026-11-01: "3-160.01")
STOCKPILE_CELL_WIDTH = 100
STOCKPILE_BAR_WIDTH = 46
STOCKPILE_GAP = 8
# the stock in months of the market's demand, the same figure as the run report's goods page (Jan, 2026-11-01: more
# telling than the fill, every good shares one cap). Its bar is full at the report's cheap_months. The engine has no
# sort key for it, so its header is an icon without a button.
STOCK_MONTHS = "Divide_CFixedPoint(GoodsMarketEntry.GetStockpile, Market.GetDemand(GoodsMarketEntry.GetGoods))"
STOCK_MONTHS_CELL_WIDTH = 58
STOCK_MONTHS_BAR_WIDTH = STOCK_MONTHS_CELL_WIDTH - STOCKPILE_GAP
STOCK_MONTHS_BAR_MAX = 12
STOCK_MONTHS_HEADER = "pp_stock_months"
MARKET_ACTIONS_WIDTH = 4 * 30 + 3 * 3   # the row's four action buttons (build, raw goods, import, export), spacing 3
# the goods lists as columns (port_market_columns, Jan 2026-11-01: "the values I sort are the ones below"): the rows
# lay their cells out side by side from the left, and each header button is exactly as wide as its cell. Vanilla
# spread the row's cells over the free room while the header buttons kept fixed widths, so they never lined up.
MARKET_ROW_LEAD = 3 + 3                 # the row card's inset (99 % of the row, centred) and its margin
VANILLA_PRICE_WIDTH = 50                # vanilla's price cell: the price and its difference icon
MARKET_PRICE_WIDTH = 44                 # split into the price and the price against its default; both right-aligned,
MARKET_PRICE_DIFF_WIDTH = 52            # wider than their numbers ("+200%") for a gap to the column before
# price / default price - 1, shown as a percentage: what vanilla's coin icons (copper/silver/gold) only hinted at
PRICE_AGAINST_DEFAULT = ("Subtract_CFixedPoint(Divide_CFixedPoint(GoodsMarketEntry.GetPrice, "
                         "GoodsMarketEntry.GetGoods.GetDefaultMarketPrice), '(CFixedPoint)1')")
# header buttons in row order; None = the rows' arrow between exports and balance (no sort key)
MARKET_COLUMNS = ("stockpile", STOCK_MONTHS_HEADER, "goods_local_balance", "goods_imports", "goods_exports", None, "goods_balance",
                  "market_price", "market_price_diff")
IN_RANGE_COLUMNS = ("in_range_produced", "in_range_locally_demanded", "in_range_local_balance", "in_range_imports",
                    "in_range_exports", None, "in_range_balance")
# file -> (datamodel of a goods list, context that gives the row its Goods; "" when the items are Goods)
INTERNAL_GOODS_LISTS: dict[str, tuple[tuple[str, str], ...]] = {
    MARKET_GOODS: (
        ("SelectedMarketLateralView.GetGoodsMarketEntries", "GoodsMarketEntry.GetGoods"),
        ("SelectedMarketLateralView.GetInRangeGoodsEntries", "GoodsMarketEntry.GetGoods"),
    ),
    "goods_overview.gui": (("GoodsView.GetGoods", "GoodsItem.GetGoods"),),
    "trade_order_lateral_view.gui": (("TradeOrderSelectGood.Parent.GetMarketGoods", ""),),
}
# file -> datamodels of top-five goods icon rows
INTERNAL_GOODS_ICONS: dict[str, tuple[str, ...]] = {
    "markets_overview.gui": ("Market.GetSurplusGoods", "Market.GetHighestDemandGoods"),
}
# file -> datamodels of top-five goods tables (TooltipTableColumn columns over GoodsMarketEntry)
INTERNAL_GOODS_TABLES: dict[str, tuple[str, ...]] = {
    "shared/market_tooltips.gui": ("Market.GetHighestProducedGoods", "Market.GetHighestLocalDemandGoods"),
}
# file -> text getters of goods lists the engine hands over as finished text rows ("Offset (16.10%)", the amount): no
# Goods to ask, so a row is hidden by the good's name. Only offset (Jan, 2026-12-22): it is bookkeeping, the other
# internal goods stand for food, transport and sales the country makes. The shares stay shares of the whole tax base.
INTERNAL_GOODS_TEXT_LISTS: dict[str, tuple[str, ...]] = {
    "shared/country_tooltips.gui": ("Country.GetTaxBaseGoodsInfo", "Country.GetWealthGoodsInfo"),
}
TEXT_LIST_HIDDEN = ("offset",)
GOODS_TEXT_LIST = "pp_GoodsScrolledStringPairList"
PAIR_LIST_TYPES = Path("in_game/gui/cooltip_types.gui")
# the goods table column the tables use instead of vanilla's TooltipTableColumn (main_menu_cooltip_types.gui)
GOODS_TABLE_COLUMN = "pp_GoodsMarketTableColumn"
COOLTIP_TYPES = Path("main_menu/gui/shared/main_menu_cooltip_types.gui")
# the top-left panel's tab row (government ... decisions) gets the Construction Plan's tab (port_left_panel; Jan
# 2026-11-20: one tab of the row, the game's mass-construction icon)
LEFT_PANEL = "panels/left_panel/left_panel.gui"
PLAN_TAB_MARKER = "### PP: Construction Plan tab (tools/port_vanilla_gui.py, port_left_panel)"
PLAN_TAB_VISIBLE = "[And(GetPlayer.Exists, Not(IsObserving))]"
PLAN_TAB_DOWN = "[GetVariableSystem.Exists('pp_cplan_open')]"
PLAN_TAB_TOOLTIP = "PP_CPLAN_OPEN_TT"
PLAN_TAB_CLICKS = ("[GetVariableSystem.Toggle('pp_cplan_open')]",
                   # the Towns and Buildings tab's grids: place the tiles (the window may open on that tab)
                   "[GetScriptedGui('pp_cplan_country_layout').Execute(GuiScope.SetRoot(GetPlayer.MakeScope).End)]")
PLAN_TAB_ICON = "gfx/interface/icons/flat_icons/mass_construct.dds"
PLAN_TAB_COLOR = "0.75 0.50 0.30 1.0"   # brick, beside the neighbours' saturated hues (production 0.85 0.40 0.10)
TOP_GOODS = 5


def _months(scope: str) -> str:
    """Stored months of the province: a location-scope script value (CFixedPoint), read on its capital."""
    return f"{scope}.GetCapital.MakeScope.ScriptValue('{MONTHS_VALUE}')"


def _share(scope: str) -> str:
    return f"Divide_CFixedPoint({_months(scope)}, '(CFixedPoint){DIVISOR}')"


def port_food_gauges(text: str, scope: str) -> str:
    """Every vanilla food-capacity reading becomes the share of the stored-food maximum (pie, label, tests)."""
    percent = f"{scope}.GetFoodCapacityPercent"
    rules = (
        # "has any stored food" tests (market view warnings)
        (f"GreaterThan_float(FixedPointToFloat({percent}), '(float)0')", f"GreaterThan_CFixedPoint({_months(scope)}, '(CFixedPoint)0')"),
        # the empty part of the pie
        (f"Subtract_float('(float)100.0', FixedPointToFloat({percent}))", f"Subtract_float('(float)1.0', FixedPointToFloat({_share(scope)}))"),
        # the filled part of the pie
        (f"FixedPointToFloat({percent})", f"FixedPointToFloat({_share(scope)})"),
        # the percentage label (province list column)
        (f"[{percent}|2]%", f"[{_share(scope)}|2%]"),
    )
    for old, new in rules:
        text = text.replace(old, new)
    if "GetFoodCapacityPercent" in text:
        left = sorted({line.strip() for line in text.splitlines() if "GetFoodCapacityPercent" in line})
        raise ValueError("unported food-capacity readings:\n" + "\n".join(left))
    return text


def _block_end(text: str, open_brace: int) -> int:
    depth = 0
    quoted = comment = False
    for i in range(open_brace, len(text)):
        c = text[i]
        if comment:
            comment = c != "\n"
        elif quoted:
            quoted = c != '"'
        elif c == "#":
            comment = True
        elif c == '"':
            quoted = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError("unbalanced block")


def _commented_block(text: str, comment: str) -> str:
    """The comment line and the block that follows it, with the comment's indentation."""
    m = re.search(rf"(?m)^[ \t]*# {re.escape(comment)}[^\n]*\n", text)
    if not m:
        raise ValueError(f"mod Europedia: no '# {comment}' block")
    return text[m.start():_block_end(text, text.index("{", m.end()))]


def _once(pattern: str, repl, text: str, what: str = "vanilla Europedia") -> str:
    text, n = re.subn(pattern, repl, text, flags=re.MULTILINE)
    if n != 1:
        raise ValueError(f"{what}: expected 1 match of {pattern!r}, found {n}")
    return text


def port_europedia(vanilla: str, mod: str) -> str:
    """Vanilla encyclopedia plus the Prosper or Perish page: a page button under "All pages", the vanilla page view
    hidden while it is active, and the mod's filter buttons and cards (copied from the current mod file)."""
    active = "GetVariableSystem.HasValue('pp_encyclopedia_active', 'yes')"
    clear = "onclick = \"[GetVariableSystem.Clear('pp_encyclopedia_active')]\""
    page_button = _commented_block(mod, "Prosper or Perish — sibling of scrollbox")
    mod_content = _commented_block(mod, "Mod Content")
    t = vanilla
    # choosing "All pages" or a vanilla page leaves the mod page
    t = _once(r'^([ \t]*)(action_tooltip = \{\n[ \t]*title = "ENCYCLOPEDIA_ALL_PAGES"\n[ \t]*on_action = "\[Encyclopedia\.ViewAllEntries\]"\n[ \t]*\}\n)',
              lambda m: f"{m.group(1)}{m.group(2)}\n{m.group(1)}{clear}\n", t)
    t = _once(r'^([ \t]*)(text = "\[EncyclopediaPage\.GetTitle\]"\n)', lambda m: f"{m.group(1)}{m.group(2)}\n{m.group(1)}{clear}\n", t)
    for page in ("Encyclopedia.GetAllPage", "EncyclopediaPage.Self"):
        old = f'visible = "[ObjectsEqual( Encyclopedia.GetCurrentPage, {page} )]"'
        t = _once(re.escape(old), f'visible = "[And(ObjectsEqual( Encyclopedia.GetCurrentPage, {page} ), Not({active}))]"', t)
    # the mod page button sits between "All pages" and the page list
    t = _once(r'^([ \t]*)(scrollbox = \{\n(?:[ \t]*\n|[ \t]*layoutpolicy_\w+ = expanding\n)*[ \t]*blockoverride "scrollbox_content" \{\n[ \t]*fixedgridbox = \{\n[ \t]*name = "entries")',
              lambda m: page_button + "\n\n" + m.group(1) + m.group(2), t)
    t = _once(r'^([ \t]*)fixedgridbox = \{\n([ \t]*)name = "entries"', r'\1fixedgridbox = {\n\2layoutpolicy_vertical = expanding\n\2name = "entries"', t)
    # style keys without the formatter marker (AGENTS.md; vanilla's commented-out copy too, the test reads the file)
    t = _once(r'default_format = "#yellow_titles"(\n[ \t]*text = "\[EncyclopediaEntry\.GetTitle\]")', r'default_format = "yellow_titles"\1', t)
    t = t.replace('default_format = "#yellow_titles"', 'default_format = "yellow_titles"')
    # the vanilla page view and the mod page are siblings in the "current" column; one is visible at a time
    m = re.search(r'(?m)^([ \t]*)vbox = \{\n[ \t]*name = "current"\n', t)
    if not m:
        raise ValueError('vanilla Europedia: no vbox "current"')
    end = _block_end(t, t.index("{", m.start()))
    body_start = re.compile(r"(?m)^[ \t]*spacing = \d+\n").search(t, m.end(), end)
    if not body_start:
        raise ValueError('vanilla Europedia: no spacing line in vbox "current"')
    close = t.rindex("\n", 0, end - 1) + 1
    ind = m.group(1) + "    "
    wrapper = (f"\n{ind}# Vanilla Content\n{ind}vbox = {{\n{ind}    layoutpolicy_horizontal = expanding\n"
               f"{ind}    layoutpolicy_vertical = expanding\n{ind}    visible = \"[Not({active})]\"\n")
    return (t[:body_start.end()] + wrapper + t[body_start.end():close] + f"{ind}}}\n\n" + mod_content + "\n" + t[close:])


def _indent(text: str, tabs: int) -> str:
    return "".join("\t" * tabs + line if line.strip() else line for line in text.splitlines(keepends=True))


def _slot_columns(ind: str, model: str, item: str, spacing: int) -> str:
    """The items of ``model`` two per column, top-aligned (PP buildings have up to six production-method slots)."""
    columns = (
        (0, f"DataModelFirst({model}, '(int32)2')"),
        (2, f"DataModelFirst(DataModelSkipFirst({model}, '(int32)2'), '(int32)2')"),
        (4, f"DataModelSkipFirst({model}, '(int32)4')"),
    )
    out = []
    for skip, column in columns:
        visible = (f'{ind}\tvisible = "[GreaterThan_int32(GetDataModelSize({model}), \'(int32){skip}\')]"\n'
                   if skip else "")
        out.append(f"{ind}vbox = {{\n{visible}{ind}\tlayoutpolicy_vertical = expanding\n"
                   f"{ind}\tvbox = {{\n{ind}\t\tspacing = {spacing}\n{ind}\t\tdatamodel = \"[{column}]\"\n"
                   f"{ind}\t\titem = {{\n{_indent(item, len(ind) + 3)}{ind}\t\t}}\n{ind}\t}}\n"
                   f"{ind}\texpand = {{}}\n{ind}}}\n")
    return "".join(out)


def _item_body(block: str) -> str:
    """The widget inside a block's ``item = { ... }``, without its indentation."""
    m = re.search(r"(?m)^([ \t]*)item = \{\n", block)
    if not m:
        raise ValueError("vanilla build panel: no item block")
    body = block[m.end():_block_end(block, block.index("{", m.start())) - 1]
    body = body[:body.rfind("\n") + 1]   # without the closing brace's indentation
    depth = len(m.group(1)) + 1
    return "".join(re.sub(rf"^\t{{0,{depth}}}", "", line) for line in body.splitlines(keepends=True))


def port_build_location(vanilla: str) -> str:
    """Vanilla build panel ("Building <type>"), laid out for PP's buildings: up to 22 inputs in one slot (Cookshop)
    and up to six production-method slots (fishing village). The panel is wider, the goods rows of the slot filter
    wrap their inputs onto more lines and grow with them, and each location row shows its slot circles and production
    efficiencies two per column, so they stay inside the row, then one value per column: build cost, payback time,
    profit and tax income per level (``_value_columns``). The header's payback button lists the rows in payback order
    (``_payback_order``). Everything else is vanilla."""
    what = "vanilla build panel"
    t = vanilla
    # the panel: wider than the 570 of the left lateral views; the market picker opens beside it
    t = _once(r'^(lateralview = \{\n\tname = "build_location_lateralview"\n)',
              rf"\1\tsize = {{ {BUILD_PANEL_WIDTH} 100% }} # PP: wider than the vanilla left panel (570)\n", t, what)
    t = _once(r"(header_title = \{\n(?:[ \t]*\w+ = \w+\n)*[ \t]*)maximumsize = \{ 420 -1 \}",
              rf"\1maximumsize = {{ {BUILD_PANEL_WIDTH - 150} -1 }}", t, what)
    # slot filter rows: inputs wrap after INPUTS_PER_LINE goods; the row grows to its content (35 for one line)
    t = _once(r'^([ \t]*)(hbox = \{\n[ \t]*using = layoutpolicy_expanding\n[ \t]*spacing = 5\n)([ \t]*)margin = \{9 0\}\n'
              r'(?=[ \t]*\n[ \t]*icon = \{\n[ \t]*visible = "\[BuildInLocationLateralView\.HasEstate\]")',
              r"\1\2\3margin = {9 5}\n\3minimumsize = { -1 35 }\n"
              r"\3set_parent_dimension_to_minimum = height # PP: the row grows when its inputs wrap\n", t, what)
    t = _once(r"^([ \t]*)hbox = \{ # HIDES PRICES IF NUMBER OF INPUTS > 5\n([ \t]*)spacing = 4\n",
              rf"\1dynamicgridbox = {{ # HIDES PRICES IF NUMBER OF INPUTS > 5 (PP: {BUILD_INPUTS_PER_LINE} per line; "
              rf"a dynamicgridbox takes no spacing)\n\2flipdirection = yes\n\2datamodel_wrap = {BUILD_INPUTS_PER_LINE}\n",
              t, what)
    # location rows: a wider location card (long names), slot circles and efficiencies two per column
    t = _once(r"(card_header_button_04 = \{\n[ \t]*)size = \{ 150 48 \}", rf"\1size = {{ {BUILD_LOCATION_CARD_WIDTH} 48 }}",
              t, what)
    circles = re.compile(r'(?m)^([ \t]*)vbox = \{ ?\n[ \t]*visible = "\[LocationToBuildItem\.HasConstructedBuildingLevels\]"\n'
                         r"[ \t]*spacing = 1\n[ \t]*datamodel = \"\[LocationToBuildItem\.GetBuildingSlots\]\"\n")
    m = circles.search(t)
    if not m or circles.search(t, m.end()):
        raise ValueError(f"{what}: expected 1 slot circle column")
    end = _block_end(t, t.index("{", m.start()))
    ind = m.group(1)
    grid = (f"{ind}hbox = {{ # PP: production-method slots, two per column\n"
            f"{ind}\tvisible = \"[LocationToBuildItem.HasConstructedBuildingLevels]\"\n{ind}\tspacing = 2\n"
            + _slot_columns(ind + "\t", "LocationToBuildItem.GetBuildingSlots", _item_body(t[m.start():end]), 1)
            + f"{ind}}}")
    t = t[:m.start()] + grid + t[end:]
    t = _once(r"^([ \t]*)widget = \{ #efficiency\n([ \t]*)size = \{ 70 -1 \}\n",
              r"\1vbox = { #efficiency (PP: a box, so it widens with the slot columns)\n\2minimumsize = { 70 -1 }\n", t, what)
    built = re.compile(r"(?m)^([ \t]*)vbox = \{ #built\n[ \t]*margin_top = 2\n")
    m = built.search(t)
    if not m or built.search(t, m.end()):
        raise ValueError(f"{what}: expected 1 built efficiency column")
    end = _block_end(t, t.index("{", m.start()))
    block = t[m.start():end]
    if 'datamodel = "[Building.GetProductionMethods]"' not in block:
        raise ValueError(f"{what}: the efficiency column no longer lists Building.GetProductionMethods")
    visible = re.search(r"(?m)^[ \t]*visible = (\"[^\n]*\")\n", block).group(1)
    ind = m.group(1)
    grid = (f"{ind}hbox = {{ #built (PP: two production methods per column)\n{ind}\tmargin_top = 2\n"
            f"{ind}\tvisible = {visible}\n{ind}\tlayoutpolicy_horizontal = expanding\n{ind}\tspacing = 6\n"
            f"{ind}\texpand = {{}}\n"
            + _slot_columns(ind + "\t", "Building.GetProductionMethods", _item_body(block), 6)
            + f"{ind}}}")
    t = t[:m.start()] + grid + t[end:]
    # sort buttons: the value columns' buttons sit over their columns at the right of the row
    t = _once(r'^([ \t]*)(sort_by_key_button = \{\n[ \t]*name = "production_efficiency"\n)',
              r"\1expand = {} # PP: the value buttons sit over their columns\n\n\1\2", t, what)
    t = _once(r'(sort_by_key_button = \{\n[ \t]*name = "production_efficiency"\n[ \t]*layoutpolicy_vertical = expanding\n'
              r"[ \t]*)size = \{ 100 -1 \}", rf"\1size = {{ {BUILD_EFFICIENCY_WIDTH} -1 }}", t, what)
    cost, pay, profit, tax = BUILD_VALUE_WIDTHS
    for key, width in (("profit", profit), ("income", tax + BUILD_VALUE_MARGIN)):
        t = _once(rf'(sort_by_key_button = \{{\n[ \t]*name = "{key}"\n[ \t]*layoutpolicy_vertical = expanding\n[ \t]*)'
                  r"size = \{ 40 -1 \}", rf"\g<1>size = {{ {width} -1 }}", t, what)
    cost_button = _block("sort_by_key_button = { # PP: the engine's cost key (vanilla has no button for it)", [
        f'name = "{BUILD_COST_SORT_KEY}"', "layoutpolicy_vertical = expanding", f"size = {{ {cost + BUILD_VALUE_MARGIN} -1 }}",
        'visible = "[BuildInLocationLateralView.GetBuildingType.IsProducing]"',
        _block('blockoverride "sort_by_key_button_texture" {', ['texture = "gfx/interface/icons/sort/cost.dds"'])])
    t = _once(r'^([ \t]*)(sort_by_key_button = \{\n[ \t]*name = "profit"\n)',
              lambda h: (_indent(cost_button + "\n" + _payback_toggle(pay), len(h.group(1))) + "\n" + h.group(0)),
              t, what)
    t = _once(r'(sort_by_key_button = \{\n[ \t]*name = "number_building"\n)([ \t]*)using = layoutpolicy_expanding\n',
              r"\1\2layoutpolicy_vertical = expanding\n\2size = { 125 -1 }\n", t, what)
    clear = f"onclick = \"[GetVariableSystem.Clear('{BUILD_PAYBACK_VARIABLE}')]\" # PP: a sort leaves the payback order"
    t, n = re.subn(r'(?m)^([ \t]*)(sort_by_key_button = \{[^\n]*\n)([ \t]*)(name = "\w+"\n)',
                   lambda m: f"{m.group(1)}{m.group(2)}{m.group(3)}{m.group(4)}{m.group(3)}{clear}\n", t)
    if n != BUILD_SORT_BUTTONS:
        raise ValueError(f"{what}: expected {BUILD_SORT_BUTTONS} sort buttons, found {n}")
    t = _constructions_text(t, what)
    t = _value_columns(t, what)
    t = _payback_order(t, what)
    t = _market_picker_beside(t, "build_location_select_market", BUILD_PANEL_WIDTH, "build panel", what)
    return _mark_width(t, "BuildInLocationLateralView", BUILD_PANEL_WIDTH, what)


def _market_picker_beside(t: str, name: str, x: int, panel: str, what: str) -> str:
    """The panel's market picker: vanilla's select_menu_left (offset 570) as a window opened at ``x``, the right edge of
    the wider panel."""
    found = list(re.finditer(r"(?m)^select_menu_left = \{\n", t))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 market picker, found {len(found)}")
    m = found[0]
    end = _block_end(t, t.index("{", m.start()))
    body = t[m.end():end - 1]
    body = _once(r'^\tdatacontext = "\[GetQuickVisibleMarkets\(Player\.Self\)\]"\n', "", body, what)
    setup = re.search(rf'(?m)^\tblockoverride "menu_setup" \{{\n[ \t]*name = "{name}"\n\t\}}\n\n?', body)
    if not setup:
        raise ValueError(f"{what}: the market picker has no menu_setup name")
    body = body[:setup.start()] + body[setup.end():]
    picker = (f"window = {{ # PP: vanilla select_menu_left (select_menu.gui), opened beside the wider {panel}\n"
              f'\tname = "{name}"\n\tdatacontext = "[GetQuickVisibleMarkets(Player.Self)]"\n'
              "\tmovable = no\n\tvisible_at_creation = no\n\talwaystransparent = no\n\tallow_outside = yes\n"
              f"\tlayer = sidemenu\n\tparentanchor = left\n\tposition = {{ {x} 180 }}\n\n"
              f"\tstate = {{\n\t\tname = _show\n\t\tduration = 0.133\n\t\tposition_x = {x}\n\t\talpha = 1\n\t}}\n"
              f"\tstate = {{\n\t\tname = _hide\n\t\tduration = 0.133\n\t\tposition_x = {x - 45}\n\t\talpha = 0\n\t}}\n\n"
              "\tusing = bg_sidemenu\n\n\tselect_menu_layout = {\n" + _indent(body.strip("\n") + "\n", 1) + "\t}\n}")
    return t[:m.start()] + picker + t[end:]


def port_market_view(t: str) -> str:
    """The market panel, wider than the 570 of the left lateral views so the goods rows keep their action buttons
    beside the readable stockpile column (port_market_stockpile; Jan, 2026-11-01: the last button sat under the
    scrollbar). Its market picker and the shared search filter menu open at its new right edge."""
    what = "vanilla market view"
    t = _once(r'^(lateralview = \{\n\tname = "selected_market_view"\n)',
              rf"\1\tsize = {{ {MARKET_PANEL_WIDTH} 100% }} # PP: wider than the vanilla left panel (570)\n", t, what)
    t = _market_picker_beside(t, "market_view_select_market", MARKET_PANEL_WIDTH, "market panel", what)
    return _mark_width(t, "SelectedMarketLateralView", MARKET_PANEL_WIDTH, what)


def payback_years(cost: str, income: str) -> str:
    return f"Divide_CFixedPoint(Divide_CFixedPoint({cost}, {income}), '(CFixedPoint)12')"


ZERO = "'(CFixedPoint)0'"
BUILT = "LocationToBuildItem.HasConstructedBuildingLevels"
ROW_CONTEXTS = ('datacontext = "[LocationToBuildItem.GetLocation]"', 'datacontext = "[LocationToBuildItem.GetBuilding]"',
                'datacontext = "[LocationToBuildItem.GetBuildingType]"')


def _block(opening: str, lines: list[str]) -> str:
    """``opening`` (e.g. ``vbox = { # comment`` or ``template x {``) with the lines one tab in and a closing brace."""
    return f"{opening}\n" + "".join(_indent(line.rstrip("\n") + "\n", 1) for line in lines) + "}\n"


def _all_of(terms: list[str]) -> str:
    if len(terms) == 1:
        return terms[0]
    half = (len(terms) + 1) // 2
    return f"And({_all_of(terms[:half])}, {_all_of(terms[half:])})"


def _dedent(text: str, tabs: int) -> str:
    return "".join(re.sub(rf"^\t{{0,{tabs}}}", "", line) for line in text.splitlines(keepends=True))


def _cut(t: str, pattern: str, what: str) -> tuple[int, int, str]:
    """Start, end and indentation of the one block whose opening line matches ``pattern`` (group 1: indentation)."""
    found = list(re.finditer(pattern, t, flags=re.MULTILINE))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 match of {pattern!r}, found {len(found)}")
    m = found[0]
    return m.start(), _block_end(t, t.index("{", m.start())), m.group(1)


def _payback_mode() -> str:
    return (f"And(GetVariableSystem.Exists('{BUILD_PAYBACK_VARIABLE}'), "
            "BuildInLocationLateralView.GetBuildingType.IsProducing)")


def _constructions_text(t: str, what: str) -> str:
    """The location card's construction count read the first construction for its tooltip with datacontext_from_model,
    which logs an error for every row without one (error.log, 2026-10-17): the text is built only with a construction,
    as vanilla's RGO panel does."""
    start, end, ind = _cut(t, r'^([ \t]*)text_single = \{\n[ \t]*datacontext = "\[LocationToBuildItem\.GetLocation\]"\n'
                              r'[ \t]*visible = "\[DataModelHasItems\(Location\.GetCivilConstructions\)\]"\n', what)
    block = t[start:end]
    if "datacontext_from_model" not in block or "using = Construction_tooltip" not in block:
        raise ValueError(f"{what}: the construction count no longer reads the first construction")
    raw = re.search(r'(?m)^[ \t]*(raw_text = "[^\n]*")\n', block).group(1)
    text = _block("hbox = { # PP: the construction count, built only with a construction (its tooltip reads the first)", [
        'datacontext = "[LocationToBuildItem.GetLocation]"',
        "datamodel = \"[DataModelFirst(Location.GetCivilConstructions, '(int32)1')]\"",
        _block("item = {", [_block("text_single = {", ["autoresize = yes", "using = Font_Size_Very_Small", raw,
                                                       _block("tooltipwidget = {", ["using = Construction_tooltip"])])])])
    return t[:start] + _indent(text, len(ind)).rstrip("\n") + t[end:]


def _value_text(raw: str, visible: str = "", tooltip: str = "", highlight: str = "") -> str:
    lines = [f'visible = "[{visible}]"'] if visible else []
    lines += ["size = { 100% 18 }", "parentanchor = vcenter", "align = nobaseline|right", "autoresize = no",
              "fontsize = 14", f'raw_text = "{raw}"']
    if tooltip:
        lines.append(tooltip)
    if highlight:
        lines.append(_block("sort_by_highlight = {", ["size = { 105% 100% }", f'name = "{highlight}"']))
    return _block("text_single = {", lines)


def _value_column(comment: str, width: int, built: list[str], unbuilt: list[str], unbuilt_only: bool = False) -> str:
    """One value column: the built and the unbuilt branch of a LocationToBuildItem row, or (unbuilt_only) the unbuilt
    texts alone for a row that has only a building type and a location."""
    if unbuilt_only:
        return _block(f"widget = {{ # {comment}", [f"size = {{ {width} -1 }}", "layoutpolicy_vertical = expanding",
                                                    *unbuilt])
    show = "LocationToBuildItem.ShowProfit"
    return _block(f"widget = {{ # {comment}", [
        f"size = {{ {width} -1 }}", "layoutpolicy_vertical = expanding",
        _block("widget = { # built", [f'visible = "[And({show}, {BUILT})]"', "size = { 100% 100% }", *built]),
        _block("widget = { # unbuilt", [f'visible = "[And({show}, Not({BUILT}))]"', "size = { 100% 100% }", *unbuilt]),
    ])


def _values_template(unbuilt_only: bool = False) -> str:
    """Build cost, payback, profit and tax income per level, one value per column: template pp_build_location_values
    for a LocationToBuildItem row (build panel, the location view's built rows), or LOCATION_VALUES_UNBUILT for the
    location view's unbuilt rows (BuildingType and Location in context)."""
    cost = BUILD_PAYBACK_COST
    cost_width, pay, profit, tax = BUILD_VALUE_WIDTHS

    def payback(basis: str, tooltip: str) -> list[str]:
        # no cost guard: the cost call is the slow one (in game 2026-10-17), and a free level shows 0.0
        return [_value_text(f"[{payback_years(cost, basis)}|1]@time!", f"GreaterThan_CFixedPoint({basis}, {ZERO})",
                            f'tooltip = "{tooltip}"'),
                _value_text("#L -#!", f"Not(GreaterThan_CFixedPoint({basis}, {ZERO}))")]

    def build_cost(tooltip: str) -> list[str]:
        return [_value_text(f"[{cost}|0]@gold!", "", f'tooltip = "{tooltip}"', BUILD_COST_SORT_KEY)]

    built_tt = _block("tooltipwidget = {", ["using = BuildingProfit_Tooltip"])
    unbuilt_tt = _block("tooltipwidget = {", ["using = BuildingTypeProfit_Tooltip"])
    subsidized = f"And(LessThanOrEqualTo_CFixedPoint(Building.GetProfit, {ZERO}), Building.IsSubsidized)"
    (inc_b, inc_u), (prof_b, prof_u) = BUILD_PAYBACK_INCOME, BUILD_PAYBACK_PROFIT
    u = unbuilt_only
    columns = [
        _value_column("build cost of the next level", cost_width,
                      build_cost(BUILD_PAYBACK_TOOLTIP[0]), build_cost(BUILD_PAYBACK_TOOLTIP[1]), u),
        _value_column("payback: years of profit per build cost", pay,
                      payback(BUILD_PAYBACK_BASIS[0], BUILD_PAYBACK_TOOLTIP[0]),
                      payback(BUILD_PAYBACK_BASIS[1], BUILD_PAYBACK_TOOLTIP[1]), u),
        _value_column("profit per level", profit,
                      [_value_text(f"[{prof_b}|+=2]@wealth!", f"Not({subsidized})", built_tt, "profit"),
                       _value_text(f"#L [{prof_b}|2]#!@wealth!", subsidized, built_tt, "profit")],
                      [_value_text(f"[{prof_u}|+=2]@wealth!", "", unbuilt_tt, "profit")], u),
        _value_column("tax income per level", tax,
                      [_value_text(f"[{inc_b}|+=2]@income!", "", built_tt, "income")],
                      [_value_text(f"[{inc_u}|+=2]@income!", "", unbuilt_tt, "income")], u),
    ]
    if unbuilt_only:
        return _block(f"template {LOCATION_VALUES_UNBUILT} {{ # PP: the value columns of an unbuilt location-view row", [
            'visible = "[BuildingType.IsProducing]"', "layoutpolicy_vertical = expanding",
            f"margin = {{ {BUILD_VALUE_MARGIN} 0 }}", *columns])
    return _block("template pp_build_location_values { # PP: the value columns of a location row (an hbox)", [
        'visible = "[LocationToBuildItem.GetBuildingType.IsProducing]"', "layoutpolicy_vertical = expanding",
        f"margin = {{ {BUILD_VALUE_MARGIN} 0 }}", *ROW_CONTEXTS, *columns])


def _value_columns(t: str, what: str) -> str:
    """The vanilla profit cell (profit over tax income) becomes the value columns."""
    start, end, ind = _cut(t, r'^([ \t]*)hbox = \{\n[ \t]*visible = "\[LocationToBuildItem\.GetBuildingType\.IsProducing\]"\n'
                              r"[ \t]*margin = \{ 5 0 \}\n[ \t]*widget = \{ #profit\n", what)
    t = t[:start] + f"{ind}hbox = {{ using = pp_build_location_values }} # PP: build cost, payback, profit, tax income" + t[end:]
    return t.rstrip("\n") + "\n\n" + _values_template()


def _payback_toggle(width: int) -> str:
    on = f"GetVariableSystem.Exists('{BUILD_PAYBACK_VARIABLE}')"
    return _block("button = { # PP: payback order (no engine sort key: the list is drawn in payback bands)", [
        'name = "pp_payback_order"', "layoutpolicy_vertical = expanding", f"size = {{ {width} -1 }}",
        'visible = "[BuildInLocationLateralView.GetBuildingType.IsProducing]"', f'down = "[{on}]"',
        _block("background = {", [f'visible = "[{on}]"', 'texture = "gfx/interface/component_masks/mask_fade_vertical_up.dds"',
                                  "texture_density = 2", "alpha = 0.4",
                                  _block("modify_texture = {", ["using = color_sortby_off", "blend_mode = multiply"])]),
        f"onclick = \"[GetVariableSystem.Toggle('{BUILD_PAYBACK_VARIABLE}')]\"", 'tooltip = "PP_BUILD_PAYBACK_ORDER_TT"',
        _block("icon = {", ["size = { 20 20 }", "parentanchor = center", 'texture = "gfx/interface/icons/sort/time.dds"']),
    ])


def payback_bands() -> list[tuple[int, int | None]]:
    """(lower, upper) whole years of each band, shortest first; upper None = no upper edge (and no profit)."""
    edges = (0, *BUILD_PAYBACK_BANDS)
    return [*zip(edges, edges[1:]), (BUILD_PAYBACK_BANDS[-1], None)]


def payback_whole_years(profit: str) -> str:
    """Whole years of profit per build cost, from one cost and one profit call (the band tests run every frame for
    every band and location). Profit at or below BUILD_PAYBACK_MIN_PROFIT counts as that, so no profit lands in the
    top band without a division by zero."""
    floor = f"Max_CFixedPoint({profit}, '(CFixedPoint){BUILD_PAYBACK_MIN_PROFIT}')"
    return f"FixedPointToInt(Divide_CFixedPoint(Divide_CFixedPoint({BUILD_PAYBACK_COST}, '(CFixedPoint)12'), {floor}))"


def payback_band_name() -> str:
    """GUI variable that holds a location's recorded payback band for the building type of the panel."""
    return "Concatenate('pp_pb_', Concatenate(BuildingType.GetName, Location.GetKey))"


def _band_value(profit: str) -> str:
    """The band of a location as text: its whole years of payback, the top band for longer or no profit. Evaluated
    only when the location is recorded (the cost call is too slow for every frame)."""
    key = payback_whole_years(profit)
    top = BUILD_PAYBACK_BANDS[-1]
    value = f"'{top}'"
    for k in reversed(range(top)):
        value = f"Select_CString(EqualTo_int32({key}, '(int32){k}'), '{k}', {value})"
    return value


def _column(lines: list[str], comment: str = "") -> str:
    """A vertical flowcontainer: sizes to its content and skips hidden children (a box stretched to the panel's height
    and spread the spare height between the rows; with an expand its layout did not converge, error.log 2026-10-17)."""
    return _block("flowcontainer = {" + (f" # {comment}" if comment else ""),
                  ["direction = vertical", "ignoreinvisible = yes", *lines])


def _recorder(items: str) -> str:
    """Each location records its band once (a widget's _show state writes the GUI variable): when the payback order
    opens and whenever its construction count changes (one of two recorders turns visible), so a level queued in the
    panel moves its row. The bands then only read the variables."""
    constructions = "IsOdd_int32(GetDataModelSize(Location.GetCivilConstructions))"
    name = payback_band_name()
    mode = _payback_mode()

    def record(built: str, odd: str, profit: str) -> str:
        # _show runs when the widget's own visible turns true after it was created hidden (visible_at_creation = no,
        # as in the PP Observer Auto Pause mod), so it holds the payback switch too
        return _block("widget = {", ["visible_at_creation = no", f'visible = "[And({mode}, And({built}, {odd}))]"',
                                     "size = { 0 0 }",
                                     _block("state = {", ["name = _show",
                                                          f'on_start = "[GetVariableSystem.Set({name}, {_band_value(profit)})]"'])])
    sides = [record(b, o, p) for b, p in ((BUILT, BUILD_PAYBACK_BASIS[0]), (f"Not({BUILT})", BUILD_PAYBACK_BASIS[1]))
             for o in (constructions, f"Not({constructions})")]
    return _column([f'datamodel = "[{items}]"',
                    _block("item = {", [_block("widget = {", ["size = { 0 0 }", *ROW_CONTEXTS, *sides])])],
                   "records each location's payback band (the cost call is too slow for every frame)")


def _band(comment: str, items: str, row: str, shown: str) -> str:
    """The list's items once more; each builds its row (the vanilla row) only when its recorded band is this one, so
    every row is built once across all bands."""
    return _column([f'datamodel = "[{items}]"', _block("item = {", [_column([
        *ROW_CONTEXTS, f"datamodel = \"[DataModelRepeatedItem(Select_int32({shown}, '(int32)1', '(int32)0'))]\"",
        _block("item = {", [row])])])], comment)


def _payback_order(t: str, what: str) -> str:
    """The list area holds two lists of the vanilla rows over the same items: vanilla's grid (vanilla's binding) in the
    selected sort or, with the header's payback button on, the payback bands. The hidden one is not updated. Both sit
    in vertical flowcontainers, which size to their content; the rows are BUILD_ROW_WIDTH wide (a flowcontainer has no
    width of its own for vanilla's 100%). The bands read each location's recorded band (_recorder); a location not
    recorded yet goes last."""
    start, end, ind = _cut(t, r'^([ \t]*)blockoverride "scroll_list_content" \{\n', what)
    block = t[start:end]
    items = "BuildInLocationLateralView.GetItems"
    for needed in (f'datamodel = "[{items}]"', "addcolumn = 100%", "addrow = 60"):
        if needed not in block:
            raise ValueError(f"{what}: the location list no longer has {needed}")
    w = BUILD_ROW_WIDTH
    row = _once(r"^widget = \{\n\tsize = \{ 100% 60 \}\n", f"widget = {{\n\tsize = {{ {w} 60 }}\n", _item_body(block), what)
    mode = _payback_mode()
    name = payback_band_name()
    bands = [_band(f"payback {low} to {high} years" if high else f"payback {low} years or more, or no profit", items, row,
                   f"GetVariableSystem.HasValue({name}, '{low}')")
             for low, high in payback_bands()]
    bands.append(_band("not recorded yet", items, row, f"Not(GetVariableSystem.Exists({name}))"))
    grid = _block("fixedgridbox = { # the selected sort: vanilla's grid", [
        f'visible = "[Not({mode})]"', f"addcolumn = {w}", "addrow = 60", f'datamodel = "[{items}]"',
        _block("item = {", [row])])
    layout = _block('blockoverride "scroll_list_layout" { # PP: the selected sort or the payback order', [
        _column(["position = { 0 2 }", grid,
                 _column([f'visible = "[{mode}]"', _recorder(items), *bands],
                         "payback order: shortest first, the last sort inside each band")])])
    return t[:start] + _indent(layout, len(ind)).rstrip("\n") + t[end:]


def _row_recorder(sides: list[tuple[str, str]], contexts: list[str]) -> str:
    """Records a location-view row's payback band (same GUI variable as the build panel): one recorder per (condition,
    profit) and construction-count parity, created hidden, so _show runs when the row is created and when the
    location's construction count changes."""
    constructions = "IsOdd_int32(GetDataModelSize(Location.GetCivilConstructions))"
    name = payback_band_name()
    widgets = []
    for cond, profit in sides:
        for odd in (constructions, f"Not({constructions})"):
            widgets.append(_block("widget = {", [
                "visible_at_creation = no", f'visible = "[{_all_of([c for c in (cond, odd) if c])}]"', "size = { 0 0 }",
                _block("state = {", ["name = _show",
                                     f'on_start = "[GetVariableSystem.Set({name}, {_band_value(profit)})]"'])]))
    return _block("widget = { # PP: records this row's payback band (read by the payback order)",
                  ["size = { 0 0 }", "ignore_layout = yes", *contexts, *widgets])


def _location_row_with_candidate(t: str, what: str) -> str:
    """The location view's built row: slot circles and production efficiencies two per column (vanilla stacks them out
    of the row), the value columns of the build panel (the candidate's LocationToBuildItem) in place of profit over
    tax income, upkeep kept for buildings that produce nothing, the building icon column at a fixed width and the band
    recorder."""
    t = _once(r"^([ \t]*)# icon\n\1vbox = \{\n([ \t]*)layoutpolicy_horizontal = expanding\n"
              r"\2layoutpolicy_vertical = expanding\n\2layoutstretchfactor_horizontal = 1\n",
              lambda m: (f"{m.group(1)}# icon\n{m.group(1)}vbox = {{ # PP: fixed width (vanilla: a ninth of the row)\n"
                         f"{m.group(2)}minimumsize = {{ {LOCATION_ICON_WIDTH} -1 }}\n"
                         f"{m.group(2)}maximumsize = {{ {LOCATION_ICON_WIDTH} -1 }}\n"
                         f"{m.group(2)}layoutpolicy_vertical = expanding\n"), t, what)
    start, end, ind = _cut(t, r'^([ \t]*)vbox = \{\n[ \t]*datacontext = "\[BuildingCandidate\.GetLocationToBuildItem\]"\n'
                              r'[ \t]*visible = "\[LocationToBuildItem\.HasConstructedBuildingLevels\]"\n[ \t]*spacing = 1\n'
                              r'[ \t]*datamodel = "\[LocationToBuildItem\.GetBuildingSlots\]"\n', what)
    grid = (f"{ind}hbox = {{ # PP: production-method slots, two per column\n"
            f"{ind}\tdatacontext = \"[BuildingCandidate.GetLocationToBuildItem]\"\n"
            f"{ind}\tvisible = \"[LocationToBuildItem.HasConstructedBuildingLevels]\"\n{ind}\tspacing = 2\n"
            + _slot_columns(ind + "\t", "LocationToBuildItem.GetBuildingSlots", _item_body(t[start:end]), 1)
            + f"{ind}}}")
    t = t[:start] + grid + t[end:]
    start, end, ind = _cut(t, r"^([ \t]*)widget = \{ #efficiency\n[ \t]*size = \{ 70 -1 \}\n", what)
    block = t[start:end]
    inner = re.search(r'(?m)^([ \t]*)vbox = \{ ?\n[ \t]*visible = "\[Building\.IsProducing\]"\n', block)
    if not inner or 'datamodel = "[Building.GetProductionMethods]"' not in block:
        raise ValueError(f"{what}: the built row's efficiency no longer lists Building.GetProductionMethods")
    methods = block[inner.start():_block_end(block, block.index("{", inner.start()))]
    grid = (f"{ind}vbox = {{ #efficiency (PP: two production methods per column)\n{ind}\tminimumsize = {{ 70 -1 }}\n"
            f"{ind}\tlayoutpolicy_vertical = expanding\n{ind}\thbox = {{\n{ind}\t\tvisible = \"[Building.IsProducing]\"\n"
            f"{ind}\t\tmargin_top = 2\n{ind}\t\tspacing = 6\n{ind}\t\texpand = {{}}\n"
            + _slot_columns(ind + "\t\t", "Building.GetProductionMethods", _item_body(methods), 6)
            + f"{ind}\t}}\n{ind}\texpand = {{}}\n{ind}}}")
    t = t[:start] + grid + t[end:]
    start, end, ind = _cut(t, r"^([ \t]*)widget = \{ # profit/income/upkeep\n", what)
    block = t[start:end]
    upkeep = re.search(r"(?m)^([ \t]*)hbox = \{ #upkeep\n", block)
    if not upkeep:
        raise ValueError(f"{what}: the built row has no upkeep cell")
    upkeep_text = _dedent(block[upkeep.start():_block_end(block, block.index("{", upkeep.start()))], len(upkeep.group(1)))
    cell = _block("hbox = { # PP: build cost, payback, profit, tax income; upkeep for buildings that produce nothing", [
        "layoutpolicy_vertical = expanding",
        "hbox = { datacontext = \"[BuildingCandidate.GetLocationToBuildItem]\" using = pp_build_location_values }",
        _block("widget = {", ['visible = "[Not(BuildingItem.GetBuildingType.IsProducing)]"', "size = { 60 36 }",
                              upkeep_text])])
    t = t[:start] + _indent(cell, len(ind)).rstrip("\n") + t[end:]
    anchor = re.search(r'(?m)^([ \t]*)datacontext = "\[Building\.GetLocation\]"\n', t)
    if not anchor:
        raise ValueError(f"{what}: the built row sets no Location")
    recorder = _row_recorder([(BUILT, BUILD_PAYBACK_BASIS[0]), (f"Not({BUILT})", BUILD_PAYBACK_BASIS[1])],
                             ['datacontext = "[BuildingCandidate.GetLocationToBuildItem]"'])
    return t[:anchor.end()] + "\n" + _indent(recorder, len(anchor.group(1))) + t[anchor.end():]


def _location_row_no_candidate(t: str, what: str) -> str:
    """The location view's unbuilt row: the value columns from the building type and the location, and the band
    recorder."""
    start, end, ind = _cut(t, r"^([ \t]*)widget = \{ #profit / income\n", what)
    cell = (f"{ind}hbox = {{ using = {LOCATION_VALUES_UNBUILT} }} # PP: build cost, payback, profit, tax income\n\n"
            + _indent(_row_recorder([("", BUILD_PAYBACK_BASIS[1])], []), len(ind)).rstrip("\n"))
    return t[:start] + cell + t[end:]


def port_location_rows(production: str) -> str:
    """The location view's two building rows (vanilla types in production_lateralview.gui, which CMF re-declares) as
    pp_ copies with the build panel's layout, plus the unbuilt rows' value columns template."""
    what = "vanilla location view rows"
    out = []
    for name, port in zip(LOCATION_ROW_TYPES, (_location_row_with_candidate, _location_row_no_candidate)):
        m = re.search(rf"(?m)^\ttype {name} = hbox \{{\n", production)
        if not m:
            raise ValueError(f"{what}: no type {name}")
        block = production[m.start():_block_end(production, production.index("{", m.start()))]
        block = block.replace(f"type {name} = hbox", f"type pp_{name} = hbox", 1)
        out.append(port(_dedent(block, 1), f"{what} ({name})"))
    return ("# Generated by tools/port_vanilla_gui.py (port_location_rows): the location view's building rows with the\n"
            "# build panel's layout (slots and efficiencies two per column, build cost, payback, profit, tax income) and\n"
            "# the payback band recorder. pp_ copies: CMF re-declares the vanilla types.\n"
            f"types PPLocationBuildingRows {{\n{_indent(''.join(b.rstrip() + chr(10) + chr(10) for b in out).rstrip() + chr(10), 1)}}}\n\n"
            + _values_template(unbuilt_only=True))



def _mark_width(t: str, view: str, width: int, what: str) -> str:
    """After the panel's PP size line: a hidden widget that writes the panel's width into its own Vars once (its _show
    runs when the panel is created), so the shared search filter menu (select_search_filter.gui) opens beside it
    instead of under it."""
    m = re.search(r"(?m)^\tsize = \{ \d+ 100% \} # PP: wider than the vanilla left panel[^\n]*\n", t)
    if not m:
        raise ValueError(f"{what}: no PP size line")
    marker = _indent(_block(f"widget = {{ # PP: {PANEL_WIDTH_VARIABLE} for the search filter menu", [
        "size = { 0 0 }", "visible_at_creation = no",
        f"visible = \"[Not({view}.Vars.HasValue('{PANEL_WIDTH_VARIABLE}', '{width}'))]\"",
        _block("state = {", ["name = _show", f"on_start = \"[{view}.Vars.Set('{PANEL_WIDTH_VARIABLE}', '{width}')]\""])]), 1)
    return t[:m.end()] + marker + t[m.end():]


def port_select_search_filter(t: str) -> str:
    """The shared search filter menu of the left panels: vanilla opens it at the 570 edge of the left panel, under the
    PP panels that are wider (Jan, 2026-10-17: the build panel's filters could not be opened). Same menu, positioned at
    the width its panel wrote into its Vars (_mark_width), else 570."""
    what = "vanilla search filter menu"
    m = re.search(r"(?m)^select_menu_left = \{\n", t)
    if not m:
        raise ValueError(f"{what}: no left menu")
    end = _block_end(t, t.index("{", m.start()))
    body = t[m.end():end - 1]
    setup = re.search(r'(?m)^\tblockoverride "menu_setup" \{\n[ \t]*name = "select_search_filter_left"\n\t\}\n\n?', body)
    if not setup:
        raise ValueError(f"{what}: the left menu has no menu_setup name")
    body = body[:setup.start()] + body[setup.end():]
    vars_ = "SelectSearchFilter.AccessSearchBar.Manager.Vars"
    position = "'(CVector2f)570,180'"
    for width in sorted({BUILD_PANEL_WIDTH, BUILDING_VIEW_WIDTH, MARKET_PANEL_WIDTH}):
        position = f"Select_CVector2f({vars_}.HasValue('{PANEL_WIDTH_VARIABLE}', '{width}'), '(CVector2f){width},180', {position})"
    window = ("window = { # PP: vanilla select_menu_left (select_menu.gui), opened beside the PP panels that are wider than 570\n"
              '\tname = "select_search_filter_left"\n'
              "\tmovable = no\n\tvisible_at_creation = no\n\talwaystransparent = no\n\tallow_outside = yes\n"
              f"\tlayer = sidemenu\n\tparentanchor = left\n\tposition = \"[{position}]\"\n\n"
              "\tstate = {\n\t\tname = _show\n\t\tduration = 0.133\n\t\talpha = 1\n\t}\n"
              "\tstate = {\n\t\tname = _hide\n\t\tduration = 0.133\n\t\talpha = 0\n\t}\n\n"
              "\tusing = bg_sidemenu\n\n\tselect_menu_layout = {\n" + _indent(body.strip("\n") + "\n", 1) + "\t}\n}")
    return t[:m.start()] + window + t[end:]


def port_building_view(t: str) -> str:
    """The building window's header row: slot circles and production efficiencies two per column. Vanilla stacks them,
    so a three-slot PP building overflows the 50-high row and squeezes its checkbox column (Jan, 2026-10-17: the
    auto-expand box could not be clicked on a Tailors' Guild). The window is wider to hold the extra columns."""
    what = "vanilla building view"
    w = BUILDING_VIEW_WIDTH
    t = _once(r'^(lateralview = \{\n\tname = "building_view"\n)',
              rf"\1\tsize = {{ {w} 100% }} # PP: wider than the vanilla left panel (570) for the slot columns\n", t, what)
    t = _once(r'(text = "\[BuildingView\.GetTitle\]"\n[ \t]*default_format = "#yellow_titles"\n[ \t]*)maximumsize = \{ 420 -1 \}',
              rf"\1maximumsize = {{ {w - 150} -1 }}", t, what)
    start, end, ind = _cut(t, r'^([ \t]*)vbox = \{\n[ \t]*datacontext = "\[BuildingView\.GetLocationToBuildItem\]"\n'
                              r'[ \t]*(visible = "[^\n]*")\n[ \t]*spacing = 1\n'
                              r'[ \t]*datamodel = "\[LocationToBuildItem\.GetBuildingSlots\]"\n', what)
    visible = re.search(r'(?m)^[ \t]*(visible = "[^\n]*")\n', t[start:end]).group(1)
    grid = (f"{ind}hbox = {{ # PP: production-method slots, two per column\n"
            f"{ind}\tdatacontext = \"[BuildingView.GetLocationToBuildItem]\"\n{ind}\t{visible}\n{ind}\tspacing = 2\n"
            + _slot_columns(ind + "\t", "LocationToBuildItem.GetBuildingSlots", _item_body(t[start:end]), 1)
            + f"{ind}}}")
    t = t[:start] + grid + t[end:]
    start, end, ind = _cut(t, r"^([ \t]*)widget = \{\n[ \t]*size = \{ 70 -1 \}\n[ \t]*layoutpolicy_vertical = expanding\n"
                              r"[ \t]*vbox = \{\n", what)
    block = t[start:end]
    inner = re.search(r'(?m)^([ \t]*)vbox = \{ ?\n[ \t]*visible = "\[Building\.IsProducing\]"\n', block)
    if not inner or 'datamodel = "[Building.GetProductionMethods]"' not in block:
        raise ValueError(f"{what}: the header's efficiency no longer lists Building.GetProductionMethods")
    methods = block[inner.start():_block_end(block, block.index("{", inner.start()))]
    grid = (f"{ind}vbox = {{ # PP: production efficiencies, two per column\n{ind}\tminimumsize = {{ 70 -1 }}\n"
            f"{ind}\tlayoutpolicy_vertical = expanding\n{ind}\thbox = {{\n{ind}\t\tvisible = \"[Building.IsProducing]\"\n"
            f"{ind}\t\tmargin_top = 2\n{ind}\t\tspacing = 6\n{ind}\t\texpand = {{}}\n"
            + _slot_columns(ind + "\t\t", "Building.GetProductionMethods", _item_body(methods), 6)
            + f"{ind}\t}}\n{ind}\texpand = {{}}\n{ind}}}")
    t = t[:start] + grid + t[end:]
    return _mark_width(t, "BuildingView", BUILDING_VIEW_WIDTH, what)


def port_location_production(t: str) -> str:
    """The location view (after its food gauges): wider, the pp_ rows, the header's value columns (build cost label,
    payback button; every sort leaves the payback order; a spacer keeps them over the row's columns) and the list as
    vanilla's grid or the payback bands."""
    what = "vanilla location view"
    w = BUILD_PANEL_WIDTH
    t = _once(r'^(lateralview = \{\n\tname = "location_production_lateralview"\n)',
              rf"\1\tsize = {{ {w} 100% }} # PP: wider than the vanilla left panel (570), like the build panel\n", t, what)
    t = _once(r"(header_title = \{\n(?:[ \t]*\w+ = \w+\n)*[ \t]*)maximumsize = \{ 415 -1 \}",
              rf"\1maximumsize = {{ {w - 150} -1 }}", t, what)
    mode = f"GetVariableSystem.Exists('{BUILD_PAYBACK_VARIABLE}')"
    clear = f"onclick = \"[GetVariableSystem.Clear('{BUILD_PAYBACK_VARIABLE}')]\" # PP: a sort leaves the payback order"
    t, n = re.subn(r"(?m)^([ \t]*)(sort_by_key_button = \{\n)", lambda m: f"{m.group(1)}{m.group(2)}{m.group(1)}\t{clear}\n", t)
    if n != LOCATION_SORT_BUTTONS:
        raise ValueError(f"{what}: expected {LOCATION_SORT_BUTTONS} sort buttons, found {n}")
    t = _once(r'(sort_by_key_button = \{\n[^\n]*\n[ \t]*)size = \{ 110 -1 \}(\n[ \t]*name = "production_efficiency")',
              rf"\1size = {{ {BUILD_EFFICIENCY_WIDTH} -1 }}\2", t, what)
    cost, pay, profit, tax = BUILD_VALUE_WIDTHS
    for key, width in (("profit", profit), ("income", tax + BUILD_VALUE_MARGIN)):
        t = _once(rf'(sort_by_key_button = \{{\n[^\n]*\n[ \t]*name = "{key}"\n[ \t]*layoutpolicy_vertical = expanding\n[ \t]*)'
                  r"size = \{ 40 -1 \}", rf"\g<1>size = {{ {width} -1 }}", t, what)
    label = _block("widget = { # PP: build cost (no engine sort key in this list)", [
        "layoutpolicy_vertical = expanding", f"size = {{ {cost + BUILD_VALUE_MARGIN} -1 }}", 'tooltip = "PP_BUILD_COST_HEADER_TT"',
        _block("icon = {", ["size = { 20 20 }", "parentanchor = center", 'texture = "gfx/interface/icons/sort/cost.dds"'])])
    t = _once(r'^([ \t]*)(sort_by_key_button = \{\n[^\n]*\n[ \t]*name = "profit"\n)',
              lambda h: (_indent(label + "\n" + _payback_toggle(pay).replace(
                  'visible = "[BuildInLocationLateralView.GetBuildingType.IsProducing]"\n', ""), len(h.group(1)))
                  + "\n" + h.group(0)), t, what)
    t = _once(r'^([ \t]*)(sort_by_key_button = \{\n[^\n]*\n[ \t]*size = \{ 70 -1 \}\n[ \t]*name = "production_efficiency")',
              r"\1expand = {} # PP: the value buttons sit over their columns\n\n\1\2", t, what)
    t = _once(r'(sort_by_key_button = \{\n[^\n]*\n[ \t]*name = "level"\n)([ \t]*)using = layoutpolicy_expanding\n'
              r"([ \t]*)\}\n",
              lambda m: (f"{m.group(1)}{m.group(2)}layoutpolicy_vertical = expanding\n{m.group(2)}size = {{ 125 -1 }}\n"
                         f"{m.group(3)}}}\n\n{m.group(3)}widget = {{ # PP: the buttons sit over the row's columns "
                         f"(scrollbar, row margins)\n{m.group(2)}size = {{ {LOCATION_HEADER_SPACER} -1 }}\n"
                         f"{m.group(3)}}}\n"), t, what)
    # the list: vanilla's grid (selected sort) or the payback bands, rows BUILD_ROW_WIDTH wide (flowcontainers)
    start, end, ind = _cut(t, r'^([ \t]*)blockoverride "scroll_list_layout" \{\n', what)
    block = t[start:end]
    items = "LocationProductionView.GetBuildingItems"
    shown = re.search(r'(?m)^[ \t]*visible = "\[(.*)\]"\n', block)
    if not shown or f'datamodel = "[{items}]"' not in block or "addrow = 65" not in block:
        raise ValueError(f"{what}: the building list is no longer vanilla's grid")
    shown = shown.group(1)
    rw = BUILD_ROW_WIDTH
    row = _item_body(block)
    for name in LOCATION_ROW_TYPES:
        row, k = re.subn(rf"(?m)^([ \t]*){name} = \{{", rf"\1pp_{name} = {{", row)
        if k != 1:
            raise ValueError(f"{what}: the list does not use {name} once")
    row = _once(r"^widget = \{\n\tsize = \{ 100% 60 \}\n", f"widget = {{\n\tsize = {{ {rw} 60 }}\n", row, what)
    cell = _block("widget = {", [f"size = {{ {rw} 65 }}", row])
    name = payback_band_name()
    contexts = ['datacontext = "[BuildingItem.GetBuildingType]"', 'datacontext = "[LocationProductionView.GetSelectedLocation]"']
    bands = [(f"payback {low} to {high} years" if high else f"payback {low} years or more, or no profit",
              f"GetVariableSystem.HasValue({name}, '{low}')") for low, high in payback_bands()]
    bands.append(("not recorded yet", f"Not(GetVariableSystem.Exists({name}))"))
    bands = [_column([f'datamodel = "[{items}]"', _block("item = {", [_column([
        *contexts, f"datamodel = \"[DataModelRepeatedItem(Select_int32({test}, '(int32)1', '(int32)0'))]\"",
        _block("item = {", [cell])])])], comment) for comment, test in bands]
    grid = _block("fixedgridbox = { # the selected sort: vanilla's grid", [
        f'visible = "[And({shown}, Not({mode}))]"', "addrow = 65", f"addcolumn = {rw}", f'datamodel = "[{items}]"',
        _block("item = {", [row])])
    layout = _block('blockoverride "scroll_list_layout" { # PP: the selected sort or the payback order', [
        _column([grid, _column([f'visible = "[And({shown}, {mode})]"', *bands],
                               "payback order: shortest first, the last sort inside each band")])])
    t = t[:start] + _indent(layout, len(ind)).rstrip("\n") + t[end:]
    return _mark_width(t, "LocationProductionView", BUILD_PANEL_WIDTH, what)


def _any_of(terms: list[str]) -> str:
    """The GUI's Or takes two arguments: a balanced tree of them."""
    if len(terms) == 1:
        return terms[0]
    half = (len(terms) + 1) // 2
    return f"Or({_any_of(terms[:half])}, {_any_of(terms[half:])})"


def goods_table_column(cooltips: str) -> str:
    """Vanilla's TooltipTableColumn for goods tables: its rows skip the internal goods and a scroll box five rows high
    (scrollbar off) clips the rest, so a table over the first five plus one per internal good shows the first five
    that are not internal; a plain box would grow to its rows' minimum height instead. The header stays outside the
    rows (vanilla's only per-row block, "visibility", would reach it too)."""
    what = "vanilla TooltipTableColumn"
    m = re.search(r"(?m)^\ttype TooltipTableColumn = vbox \{\n", cooltips)
    if not m:
        raise ValueError(f"{what}: not found")
    body = cooltips[m.end():_block_end(cooltips, m.end() - 2) - 1]
    body = _once(r'^\t\tblock "column_datamodel" \{\}\n\n?', "", body, what)
    item = re.search(r"(?m)^\t\titem = \{\n", body)
    if not item:
        raise ValueError(f"{what}: no item")
    item_end = _block_end(body, item.end() - 2)
    rows = body[item.start():item_end] + "\n"
    body = body[:item.start()].rstrip("\n") + "\n" + body[item_end:].lstrip("\n")
    rows = _once(r"^([ \t]*)(TooltipTableField = \{\n)",
                 lambda f: (f"{f.group(1)}{f.group(2)}{f.group(1)}\tblockoverride \"visibility\" {{\n"
                            f'{f.group(1)}\t\tdatacontext = "[GoodsMarketEntry.GetGoods]"\n'
                            f"{f.group(1)}\t\tusing = {INTERNAL_GOODS_TEMPLATE}\n{f.group(1)}\t}}\n"), rows, what)
    field = re.search(r'(?m)^\ttype TooltipTableField = \w+ \{\n(?:.*\n)*?\t\tblock "row_size" \{\n'
                      r"\t\t\tmaximumsize = \{ -1 (\d+) \}\n", cooltips)
    if not field:
        raise ValueError("vanilla TooltipTableField: no row_size")
    height = TOP_GOODS * int(field.group(1))
    return (f"\ttype {GOODS_TABLE_COLUMN} = vbox {{ # PP: vanilla TooltipTableColumn, rows without the internal goods\n"
            f"{body.rstrip()}\n\n\t\tscrollvbox = {{ # the first {TOP_GOODS} visible rows (takes no scrollbar policy; "
            "a scrollarea misaligned the columns in game, 2026-10-17)\n"
            f"\t\t\tlayoutpolicy_horizontal = expanding\n\t\t\tmaximumsize = {{ -1 {height} }}\n\n"
            "\t\t\tvbox = {\n\t\t\t\tlayoutpolicy_horizontal = expanding\n\t\t\t\tblock \"column_datamodel\" {}\n\n"
            f"{_indent(rows, 2)}\t\t\t}}\n\t\t}}\n\t}}\n")


def _type_body(text: str, name: str) -> str:
    """The body of a vanilla ``type name = ... {``, its lines as they stand."""
    found = list(re.finditer(rf"(?m)^\ttype {name} = \w+ \{{\n", text))
    if len(found) != 1:
        raise ValueError(f"vanilla {name}: expected 1 type, found {len(found)}")
    end = _block_end(text, found[0].end() - 2)
    return text[found[0].end():text.rindex("\n", 0, end) + 1]


def goods_text_list(pair_lists: str) -> str:
    """Vanilla's TooltipScrolledStringPairList without the rows of TEXT_LIST_HIDDEN: its rows sit in a vbox that skips
    invisible items (vanilla's fixedgridbox would keep an empty row), laid out as vanilla's TooltipDebugStringPairList
    does it: the scroll area follows its content in height only and the rows expand to the list's width. Rows as wide
    as AutoTableWidth.GetTableWidth, as in the fixedgridbox, count towards the width that function reads: the open
    tooltip grew to the right without end (Jan, 2026-12-22)."""
    rows = _type_body(pair_lists, "TooltipStringPairListFixedContent")
    what = "vanilla TooltipStringPairListFixedContent"
    rows = _once(r"^\t\taddcolumn = [^\n]*\n\t\taddrow = \d+\n\t\tsetitemsizefromcell = no\n",
                 lambda m: ("\t\tlayoutpolicy_horizontal = expanding\n\t\tset_parent_dimension_to_minimum = height\n"
                            "\t\tignoreinvisible = yes\n"), rows, what)
    hidden = _any_of([f"StringContains(StringViewPair.GetLeft.GetString, Localize('{key}'))" for key in TEXT_LIST_HIDDEN])
    rows = _once(r"^\t\t\twidget = \{\n\t\t\t\tsize = \"\[ToVector2f\(AutoTableWidth\.GetTableWidth, '\(float\)(\d+)'\)\]\"\n",
                 lambda m: (f'\t\t\twidget = {{\n\t\t\t\tvisible = "[Not({hidden})]"\n\t\t\t\tlayoutpolicy_horizontal = expanding\n'
                            f"\t\t\t\tsize = {{ -1 {m.group(1)} }}\n"), rows, what)
    body = _type_body(pair_lists, "TooltipScrolledStringPairList")
    what = "vanilla TooltipScrolledStringPairList"
    body = _once(r"^([ \t]*)TooltipListScrollArea = \{\n", lambda m: f"{m.group(0)}{m.group(1)}\tautoresize_axis = vertical\n", body, what)
    body = _once(r"^([ \t]*)TooltipStringPairListFixedContent = \{\}\n",
                 lambda m: f"{m.group(1)}vbox = {{\n{_indent(rows, len(m.group(1)) - 1)}{m.group(1)}}}\n", body, what)
    return (f"\ttype {GOODS_TEXT_LIST} = TooltipListBase {{ # PP: vanilla TooltipScrolledStringPairList, rows without "
            f"{', '.join(TEXT_LIST_HIDDEN)}\n{body}\t}}\n")


def internal_goods_gui(cooltips: str, pair_lists: str) -> str:
    """The template every hidden list uses (invisible when the Goods in context is an internal good) and the goods
    table column of the tooltips."""
    hidden = _any_of([f"EqualTo_string(Goods.GetKey, '{key}')" for key in INTERNAL_GOODS])
    return ("# Generated by tools/port_vanilla_gui.py (INTERNAL_GOODS): the mod's internal goods are pinned at their price\n"
            "# floor and never traded, so the market, the ledgers, the market tooltip and the trade-order picker skip them.\n"
            "# Needs a Goods context; the lists that use it lay out visible items only (vbox, dynamicgridbox with\n"
            "# ignoreinvisible).\n"
            f"template {INTERNAL_GOODS_TEMPLATE} {{\n\tvisible = \"[Not({hidden})]\"\n}}\n\n"
            f"types PPInternalGoods {{\n{goods_table_column(cooltips)}\n{goods_text_list(pair_lists)}}}\n")


def _hide_list(text: str, model: str, context: str, what: str) -> str:
    """A goods list on a fixedgridbox (which keeps a cell for a hidden item) as a vbox of rows that skip the internal
    goods. Row height from the grid's addrow; a list that only fills the scroll list's grid (blockoverride
    "scroll_list_content") overrides the whole layout instead."""
    found = list(re.finditer(rf'(?m)^[ \t]*datamodel = "\[{re.escape(model)}\]"\n', text))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 list on {model}, found {len(found)}")
    openers = list(re.finditer(r'(?m)^([ \t]*)(fixedgridbox = \{|blockoverride "scroll_list_content" \{)\n',
                               text[:found[0].start()]))
    if not openers:
        raise ValueError(f"{what}: the list on {model} is not on a fixedgridbox")
    opener = openers[-1]
    ind = opener.group(1)
    end = _block_end(text, text.index("{", opener.start()))
    block = text[opener.start():end]
    row = re.search(r"(?m)^[ \t]*addrow = (\d+)\n", block)
    if not row:
        raise ValueError(f"{what}: the list on {model} has no addrow")
    body = _item_body(block)
    head = "" if not context else f'\t\t\tdatacontext = "[{context}]"\n'
    vbox = ("vbox = { # PP: skips the internal goods (a fixedgridbox would keep their rows empty)\n"
            f'\tlayoutpolicy_horizontal = expanding\n\tdatamodel = "[{model}]"\n\n\titem = {{\n\t\twidget = {{\n{head}'
            f"\t\t\tusing = {INTERNAL_GOODS_TEMPLATE}\n\t\t\tlayoutpolicy_horizontal = expanding\n"
            f"\t\t\tsize = {{ -1 {row.group(1)} }}\n\n{_indent(body, 3)}\t\t}}\n\t}}\n}}\n")
    if opener.group(2).startswith("blockoverride"):
        vbox = 'blockoverride "scroll_list_layout" {\n' + _indent(vbox, 1) + "}\n"
    return text[:opener.start()] + _indent(vbox, len(ind)).rstrip("\n") + text[end:]


def _hide_icons(text: str, model: str, what: str) -> str:
    """A top-five goods icon row (overlappingitembox) as the first five goods that are not internal: the first five
    plus one per internal good, in a strip five icons wide that clips the rest."""
    first = f"DataModelFirst({model}, '(int32){TOP_GOODS}')"
    found = list(re.finditer(rf'(?m)^[ \t]*datamodel = "\[{re.escape(first)}\]"\n', text))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 icon row on {first}, found {len(found)}")
    opener = list(re.finditer(r"(?m)^([ \t]*)overlappingitembox = \{\n", text[:found[0].start()]))[-1]
    ind = opener.group(1)
    end = _block_end(text, text.index("{", opener.start()))
    body = _item_body(text[opener.start():end])
    icon = re.match(r"icon = \{\n\tsize = \{ (\d+) \d+ \}\n", body)
    if not icon:
        raise ValueError(f"{what}: the icon row on {model} is not a sized icon")
    size = int(icon.group(1))
    body = body[:icon.end()] + f"\tusing = {INTERNAL_GOODS_TEMPLATE}\n" + body[icon.end():]
    count = TOP_GOODS + len(INTERNAL_GOODS)
    strip = ("widget = { # PP: the first five goods that are not internal (vanilla overlappingitembox of the first five)\n"
             f"\tsize = {{ {TOP_GOODS * size} {size} }}\n\tparentanchor = center\n\tscissor = yes\n\n"
             f"\tdynamicgridbox = {{\n\t\tflipdirection = yes\n\t\tdatamodel_wrap = {count}\n\t\tignoreinvisible = yes\n"
             f"\t\tdatamodel = \"[DataModelFirst({model}, '(int32){count}')]\"\n\t\titem = {{\n{_indent(body, 3)}"
             "\t\t}\n\t}\n}\n")
    return text[:opener.start()] + _indent(strip, len(ind)).rstrip("\n") + text[end:]


def _hide_table(text: str, model: str, what: str) -> str:
    """A top-five goods table (TooltipTableColumn columns) on the goods table column, over the first five plus one per
    internal good: it shows the first five that are not internal."""
    first = f"DataModelFirst({model}, '(int32){TOP_GOODS}')"
    found = list(re.finditer(rf'datamodel = "\[{re.escape(first)}\]"', text))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 table on {first}, found {len(found)}")
    opener = list(re.finditer(r"(?m)^[ \t]*TooltipListColumnContent = \{\n", text[:found[0].start()]))[-1]
    end = _block_end(text, text.index("{", opener.start()))
    table, n = re.subn(r"(?m)^([ \t]*)TooltipTableColumn = \{", rf"\1{GOODS_TABLE_COLUMN} = {{",
                       text[opener.start():end])
    if not n:
        raise ValueError(f"{what}: the table on {model} has no TooltipTableColumn")
    table = table.replace(first, f"DataModelFirst({model}, '(int32){TOP_GOODS + len(INTERNAL_GOODS)}')")
    return text[:opener.start()] + table + text[end:]


def _hide_text_rows(text: str, getter: str, what: str) -> str:
    """Every text-row goods list on ``getter`` as the list type that skips TEXT_LIST_HIDDEN."""
    found = list(re.finditer(rf'(?m)^[ \t]*textcontext =[ \t]*"\[{re.escape(getter)}\]"\n', text))
    if not found:
        raise ValueError(f"{what}: no list on {getter}")
    for m in reversed(found):
        opener = list(re.finditer(r"(?m)^[ \t]*(TooltipScrolledStringPairList) = \{\n", text[:m.start()]))[-1]
        if _block_end(text, text.index("{", opener.start())) < m.end():
            raise ValueError(f"{what}: the list on {getter} is not a TooltipScrolledStringPairList")
        text = text[:opener.start(1)] + GOODS_TEXT_LIST + text[opener.end(1):]
    return text


def _stock_months_cell() -> str:
    demanded = "GreaterThan_CFixedPoint(Market.GetDemand(GoodsMarketEntry.GetGoods), '(CFixedPoint)0')"
    return (f"widget = {{ # PP: the stock in months of the market's demand, the bar full at {STOCK_MONTHS_BAR_MAX} months\n"
            f"\tsize = {{ {STOCK_MONTHS_CELL_WIDTH} 22 }}\n"
            "\tdatacontext = \"[SelectedMarketLateralView.GetMarket]\"\n\n"
            # the tooltip divides too: only in the widget that a market without demand hides
            f"\twidget = {{\n\t\tvisible = \"[{demanded}]\"\n\t\ttooltip = \"PP_MARKET_STOCK_MONTHS_TT\"\n"
            f"\t\tsize = {{ {STOCK_MONTHS_BAR_WIDTH} 20 }}\n\t\tparentanchor = vcenter\n\n"
            "\t\tprogressbar_framed = {\n\t\t\tsize = { 100% 100% }\n\t\t\tusing = progress_bar_green_alt\n"
            f"\t\t\tvalue = \"[FixedPointToFloat({STOCK_MONTHS})]\"\n\t\t\tmin = 0\n\t\t\tmax = {STOCK_MONTHS_BAR_MAX}\n\t\t}}\n\n"
            "\t\ttext_single = {\n\t\t\tsize = { 100% 100% }\n\t\t\tautoresize = no\n"
            "\t\t\talign = center|nobaseline\n\t\t\tusing = Font_Size_Small\n"
            f"\t\t\traw_text = \"[{STOCK_MONTHS}|1]\"\n\t\t}}\n\t}}\n}}\n")


def port_market_stockpile(text: str, what: str = f"vanilla {MARKET_GOODS}") -> str:
    """The market's goods rows: vanilla's 5 px vertical stockpile bar becomes a wide bar with the fill in whole percent
    on it and the stockpile amount beside it (Jan, 2026-11-01: the thin bar was unreadable; the panel is wider for it,
    port_market_view), then a bar with the months stored (_stock_months_cell), the header buttons follow the columns
    (MARKET_HEADER_WIDTHS), and the row's action buttons
    are hidden in observer mode in a box that keeps their room: their checks (CanGoodGetProduced and the like) run
    the producing buildings' country_potential on the observer's empty country and logged about a thousand script
    errors a second while the panel was open. The header follows the columns (port_market_columns)."""
    opener = list(re.finditer(r"(?m)^([ \t]*)widget = \{\n[ \t]*size = \{15 22\}\n", text))
    if len(opener) != 1:
        raise ValueError(f"{what}: expected 1 stockpile bar widget, found {len(opener)}")
    ind = opener[0].group(1)
    end = _block_end(text, text.index("{", opener[0].start()))
    old = text[opener[0].start():end]
    if 'name = "stockpile"' not in old or "progressbar_framed" not in old:
        raise ValueError(f"{what}: the 15 x 22 widget is not the stockpile bar")
    percent = "GoodsMarketEntry.GetStockpilePercentage"   # 0..100, what the vanilla stockpile tooltip's pie shows
    amount = "GoodsMarketEntry.GetStockpile"
    stocked = f"GreaterThan_CFixedPoint({amount}, '(CFixedPoint)0')"
    cell = (f"widget = {{ # PP: the stockpile as a wide bar with its fill in whole percent and the amount (vanilla: a 5 px bar)\n"
            f"\tsize = {{ {STOCKPILE_CELL_WIDTH} 22 }}\n"
            "\tdatacontext = \"[SelectedMarketLateralView.GetMarket]\"\n"
            "\ttooltipwidget = {\n\t\tusing = GoodsMarketEntry_template\n\t}\n\n"
            "\tsort_by_small_highlight = {\n\t\tname = \"stockpile\"\n\t}\n\n"
            f"\thbox = {{\n\t\tusing = layoutpolicy_expanding\n\t\tspacing = 4\n\t\tmargin_right = {STOCKPILE_GAP}\n\n"
            f"\t\twidget = {{\n\t\t\tsize = {{ {STOCKPILE_BAR_WIDTH} 20 }}\n\n"
            "\t\t\tprogressbar_framed = {\n\t\t\t\tsize = { 100% 100% }\n\t\t\t\tusing = progress_bar_green_alt\n"
            f"\t\t\t\tvalue = \"[{percent}]\"\n\t\t\t\tmin = 0\n\t\t\t\tmax = 100\n\t\t\t}}\n\n"
            "\t\t\ttext_single = {\n\t\t\t\tsize = { 100% 100% }\n\t\t\t\tautoresize = no\n"
            "\t\t\t\talign = center|nobaseline\n\t\t\t\tusing = Font_Size_Small\n"
            f"\t\t\t\traw_text = \"[{percent}|0]%\"\n\t\t\t}}\n\t\t}}\n\n"
            f"\t\ttext_single = {{\n\t\t\tvisible = \"[{stocked}]\"\n\t\t\tlayoutpolicy_horizontal = expanding\n"
            "\t\t\tautoresize = no\n\t\t\tsize = { -1 20 }\n\t\t\talign = right|nobaseline\n\t\t\tusing = Font_Size_Small\n"
            f"\t\t\ttext = \"[{amount}|0]\"\n\t\t}}\n\n"
            f"\t\ttext_single = {{\n\t\t\tvisible = \"[Not({stocked})]\"\n\t\t\tlayoutpolicy_horizontal = expanding\n"
            "\t\t\tautoresize = no\n\t\t\tsize = { -1 20 }\n\t\t\talign = right|nobaseline\n\t\t\tusing = Font_Size_Small\n"
            f"\t\t\ttext = \"[{amount}|0]\"\n\t\t\tdefault_format = \"#weak\"\n\t\t}}\n\t}}\n}}\n\n" + _stock_months_cell())
    text = text[:opener[0].start()] + _indent(cell, len(ind)).rstrip("\n") + text[end:]
    # the action buttons: in a box of their size, shown to a player only
    actions = list(re.finditer(r"(?m)^([ \t]*)hbox = \{\n[ \t]*spacing = 3\n[ \t]*header_button_left = \{\n", text))
    if len(actions) != 1:
        raise ValueError(f"{what}: expected 1 row of action buttons, found {len(actions)}")
    ind = actions[0].group(1)
    end = _block_end(text, text.index("{", actions[0].start()))
    buttons = text[actions[0].start():end]
    if buttons.count("header_button_left = {") != 4 or "CanGoodGetProduced" not in buttons:
        raise ValueError(f"{what}: the action buttons are not vanilla's four")
    buttons = buttons.replace("hbox = {\n", "hbox = {\n" + ind + '\tvisible = "[Not(IsPlayerObserver)]"\n', 1)
    box = (f"{ind}widget = {{ # PP: the actions only for a player (an observer's empty country fails their checks)\n"
           f"{ind}\tsize = {{ {MARKET_ACTIONS_WIDTH} 30 }}\n\n" + _indent(buttons, 1) + f"\n{ind}}}")
    return text[:actions[0].start()] + box + text[end:]


def _row_cells(text: str, start: int, end: int, ind: str) -> list[tuple[int, int, int]]:
    """(start, end, width) of the cells of the row box text[start:end] whose lines sit at ``ind``: its direct child
    widgets, each with its own size line."""
    cells = []
    for m in re.finditer(rf"(?m)^{ind}\twidget = \{{", text[start:end]):
        s = start + m.start()
        e = _block_end(text, text.index("{", s))
        size = re.search(rf"(?m)^{ind}\t\tsize = \{{ ?(\d+) ", text[s:e])
        if not size:
            raise ValueError(f"a cell of the row at {s} has no size")
        cells.append((s, e, int(size.group(1))))
    return cells


def _price_cells(cell: str, ind: str, what: str) -> str:
    """Vanilla's price cell (the price and its difference icon in one 50-wide box) as two cells, each under its own
    header button; the difference as a number (Jan, 2026-11-01: the gold/silver/copper coins were unreadable)."""
    for key in ('text = "[GoodsMarketEntry.GetPrice|2]"', "GetPriceDifferenceIconName(GoodsMarketEntry.GetPrice)",
                "using = goods_market_price_tooltip"):
        if key not in cell:
            raise ValueError(f"{what}: the price cell has no {key}")
    tooltip = ("\tdatacontext = \"[SelectedMarketLateralView.GetMarket]\"\n"
               "\ttooltipwidget = {\n\t\tusing = goods_market_price_tooltip\n\t}\n\n")
    cells = (f"widget = {{ # PP: the price (vanilla: one {VANILLA_PRICE_WIDTH}-wide cell with its difference icon)\n"
             "\ttooltipmeta = {\n\t\ttexture = \"[GetGoodsIcon(GoodsMarketEntry.GetGoods)]\"\n\t}\n"
             f"\tsize = {{ {MARKET_PRICE_WIDTH} 20 }}\n" + tooltip +
             "\thbox = {\n\t\texpand = {}\n\n\t\ttext_single = {\n"
             f"\t\t\tmaximumsize = {{ {MARKET_PRICE_WIDTH - 6} 20 }}\n\t\t\talign = right|nobaseline\n"
             "\t\t\tusing = Font_Size_Small\n\t\t\ttext = \"[GoodsMarketEntry.GetPrice|2]\"\n\n"
             "\t\t\tsort_by_small_highlight = {\n\t\t\t\tname = \"market_price\"\n\t\t\t}\n\t\t}\n\t}\n}\n\n"
             "widget = { # PP: the price against its default in percent, red above, green below (vanilla: coin icons)\n"
             f"\tsize = {{ {MARKET_PRICE_DIFF_WIDTH} 20 }}\n" + tooltip +
             "\thbox = {\n\t\texpand = {}\n\n\t\ttext_single = {\n"
             f"\t\t\tmaximumsize = {{ {MARKET_PRICE_DIFF_WIDTH - 6} 20 }}\n\t\t\talign = right|nobaseline\n"
             f"\t\t\tusing = Font_Size_Small\n\t\t\ttext = \"[{PRICE_AGAINST_DEFAULT}|-=0%]\"\n\n"
             "\t\t\tsort_by_small_highlight = {\n\t\t\t\tname = \"market_price_diff\"\n\t\t\t}\n\t\t}\n\t}\n}\n")
    return _indent(cells, len(ind) + 1).rstrip("\n")


def _sort_header(ind: str, columns: list[tuple[str | None, int]]) -> str:
    out = f'{ind}blockoverride "sort_buttons_filtered_list" {{ # PP: each button as wide as its cell in the rows below\n'
    for name, width in columns:
        if name is None:
            out += f"{ind}\twidget = {{ # the rows' arrow between exports and balance\n{ind}\t\tsize = {{ {width} 1 }}\n{ind}\t}}\n\n"
        elif name == STOCK_MONTHS_HEADER:
            out += (f"{ind}\twidget = {{ # the months stored: no sort key in the engine, so an icon and not a button\n"
                    f"{ind}\t\tlayoutpolicy_vertical = expanding\n{ind}\t\tsize = {{ {width} -1 }}\n"
                    f'{ind}\t\ttooltip = "PP_MARKET_STOCK_MONTHS_HEADER_TT"\n\n'
                    f"{ind}\t\ticon = {{\n{ind}\t\t\tparentanchor = center\n{ind}\t\t\tsize = {{ 24 24 }}\n"
                    f'{ind}\t\t\ttexture = "gfx/interface/icons/sort/monthly_progress.dds"\n{ind}\t\t}}\n{ind}\t}}\n\n')
        else:
            out += (f'{ind}\tsort_by_key_button = {{\n{ind}\t\tname = "{name}"\n{ind}\t\tlayoutpolicy_vertical = expanding\n'
                    f"{ind}\t\tsize = {{ {width} -1 }}\n{ind}\t}}\n\n")
    return out + f"{ind}\texpand = {{}}\n{ind}}}"


def port_market_columns(text: str, what: str = f"vanilla {MARKET_GOODS}") -> str:
    """The market's goods lists (Goods and Regional tabs) as columns (Jan, 2026-11-01: the values under a header
    button must be the ones it sorts). Vanilla spreads a row's cells over its free room while the header buttons keep
    fixed widths, so neither list lined up. The rows now lay their cells side by side from the left (the free room
    goes to the end), the Goods row's price cell is split into the price and its difference icon, and each header
    button is exactly as wide as its cell (the name button also spans the row's lead, MARKET_ROW_LEAD)."""
    rows = list(re.finditer(r"(?m)^([ \t]*)hbox = \{\n[ \t]*using = layoutpolicy_expanding\n[ \t]*margin_right = 2\n", text))
    if len(rows) != 2:
        raise ValueError(f"{what}: expected 2 goods rows (Goods, Regional), found {len(rows)}")
    widths: list[list[int]] = [[], []]
    for i in (1, 0):   # the later row first: the earlier one's offsets stay valid
        m = rows[i]
        ind = m.group(1)
        end = _block_end(text, text.index("{", m.start()))
        cells = _row_cells(text, m.start(), end, ind)
        widths[i] = [w for _, _, w in cells]
        if i == 0:   # Goods: local balance, imports, exports, arrow, balance, price
            if widths[0] != [62, 62, 62, 15, 62, VANILLA_PRICE_WIDTH]:
                raise ValueError(f"{what}: the Goods row's cells are {widths[0]}")
            s, e, _ = cells[-1]   # s is the cell's line start
            text = text[:s] + _price_cells(text[s:e], ind, what) + text[e:]
            widths[0][-1:] = [MARKET_PRICE_WIDTH, MARKET_PRICE_DIFF_WIDTH]
        elif widths[1] != [62, 62, 62, 62, 62, 15, 62]:
            raise ValueError(f"{what}: the Regional row's cells are {widths[1]}")
        end = _block_end(text, text.index("{", m.start()))
        close = text.rindex("\n", 0, end - 1) + 1
        text = (text[:close] + f"\n{ind}\texpand = {{}} # PP: the cells side by side from the left, under their header "
                "buttons\n" + text[close:])
    lead = MARKET_ROW_LEAD + 30   # the row's lead and its 30-wide goods icon
    headers = list(re.finditer(r'(?m)^([ \t]*)blockoverride "sort_buttons_filtered_list" \{\n', text))
    if len(headers) != 2:
        raise ValueError(f"{what}: expected 2 sort headers, found {len(headers)}")
    specs = [list(zip(MARKET_COLUMNS, [STOCKPILE_CELL_WIDTH, STOCK_MONTHS_CELL_WIDTH, *widths[0]])),
             list(zip(IN_RANGE_COLUMNS, widths[1]))]
    for i in (1, 0):
        m = headers[i]
        end = _block_end(text, text.index("{", m.start()))
        names = re.findall(r'name = "(\w+)"', text[m.start():end])
        columns = [c for c, _ in specs[i] if c and c != STOCK_MONTHS_HEADER]
        if names != ["name", *columns]:
            raise ValueError(f"{what}: the sort header has {names}")
        text = text[:m.start()] + _sort_header(m.group(1), [("name", lead), *specs[i]]) + text[end:]
    return text


def port_internal_goods(vanilla: str, rel: str) -> str:
    """Vanilla goods lists of ``rel`` without the internal goods (INTERNAL_GOODS_LISTS, _ICONS, _TABLES, _TEXT_LISTS); the market's
    goods rows also get the readable stockpile column (port_market_stockpile)."""
    what = f"vanilla {rel}"
    t = vanilla
    for model, context in INTERNAL_GOODS_LISTS.get(rel, ()):
        t = _hide_list(t, model, context, what)
    for model in INTERNAL_GOODS_ICONS.get(rel, ()):
        t = _hide_icons(t, model, what)
    for model in INTERNAL_GOODS_TABLES.get(rel, ()):
        t = _hide_table(t, model, what)
    for getter in INTERNAL_GOODS_TEXT_LISTS.get(rel, ()):
        t = _hide_text_rows(t, getter, what)
    if rel in INTERNAL_GOODS_TEXT_LISTS:
        # the plot markers' default_format = "#t": a tag nothing defines, it only logs (see the economy view's marker)
        t = re.sub(r'(?m)^[ \t]*default_format = "#t"\n', "", t)
    if rel == MARKET_GOODS:
        t = port_market_columns(port_market_stockpile(t, what), what)
    return t


def plan_tab(ind: str) -> str:
    """The Construction Plan's tab in the top-left panel's tab row: a ``button_panel_tab_alt`` like its neighbours that
    toggles the plan window (GUI variable ``pp_cplan_open``) and places the Towns and Buildings tab's tiles. Only for a
    player who plays a country: an observer's scripted GUI commands are dropped."""
    block = _block(f"button_panel_tab_alt = {{ {PLAN_TAB_MARKER}", [
        f'visible = "{PLAN_TAB_VISIBLE}"',
        f'down = "{PLAN_TAB_DOWN}"',
        'onmousehierarchyenter = "[ResetHighlightedTab]"',
        f'tooltip = "{PLAN_TAB_TOOLTIP}"',
        *(f'onclick = "{click}"' for click in PLAN_TAB_CLICKS),
        "",
        "using = layoutpolicy_expanding",
        "",
        "button = {",
        "\talwaystransparent = yes",
        "\tsize = { 26 26 }",
        "\tparentanchor = center",
        f'\ttexture = "{PLAN_TAB_ICON}"',
        "\ttexture_density = 2",
        "",
        "\tusing = button_panel_tab_icon_effect",
        f'\tblockoverride "icon_effect_visible" {{ visible = "{PLAN_TAB_DOWN}" }}',
        f'\tblockoverride "icon_effect_color"{{ color = {{ {PLAN_TAB_COLOR} }} }}',
        "}",
    ]).rstrip("\n")
    return block.replace("\n", "\n" + ind).replace(ind + "\n", "\n")   # blank lines stay empty


def port_left_panel(t: str) -> str:
    """Vanilla's top-left panel with one more tab at the end of its tab row: the Construction Plan (Jan, 2026-11-20:
    the opener docked under the row stuck out). Last, because an invisible child keeps its room in this hbox (vanilla
    sets no ignoreinvisible): for an observer the hidden tab leaves its gap at the row's end, not between two tabs."""
    what = f"vanilla {LEFT_PANEL}"
    row = t.find('name = "tabs_buttons"')
    if row < 0:
        raise ValueError(f"{what}: no tabs_buttons widget")
    found = list(re.finditer(r"(?m)^([ \t]*)button_panel_tab_alt = \{ ### decisions tab\n", t))
    if len(found) != 1 or found[0].start() < row:
        raise ValueError(f"{what}: expected 1 decisions tab in the tab row, found {len(found)}")
    m = found[0]
    end = _block_end(t, t.index("{", m.start()))
    return t[:end] + "\n\n" + m.group(1) + plan_tab(m.group(1)) + t[end:]


# the Economy view: the Tavern sponsorship card above vanilla's remaining maintenance sliders (food among them; Jan,
# 2026-12-15: the player's Tavern control sits next to the food slider). The card is one of vanilla's own budget cards
# (adjustable_budget_card, the type of the stability row above it; Jan, 2026-12-15: "the exact same style that EU5
# has"); its two rows are the templates of shared/pp_tavern_sponsor.gui (tavern_sponsor_gui below). Vanilla's food
# slider is hidden (Jan, 2026-12-15: PP does not use it; hidden, not removed, so it can come back by dropping
# FOOD_SLIDER_HIDE): the maintenance settings have no IsFood, so the card is matched by its name against the food
# setting's own text key. Everything else stays vanilla, but for one undefined formatting tag of vanilla's (below).
ECONOMY_VIEW = "economy_lateralview.gui"
TAVERN_SPONSOR_GUI = "shared/pp_tavern_sponsor.gui"
TAVERN_CARD_MARK = "### PP: Tavern sponsorship"
MAINTENANCE_VISIBLE = ('visible = "[And3( MaintenanceSetting.ShowSlider, Or(MaintenanceSetting.IsVisible, '
                       'EconomyView.UnusedMaintenanceSettingsVisible), Not(Or4(MaintenanceSetting.IsArmy, '
                       'MaintenanceSetting.IsNavy, MaintenanceSetting.IsFort, MaintenanceSetting.IsCourt)))]"')
FOOD_SLIDER_HIDE = ("Not(EqualTo_string(MaintenanceSetting.GetNameWithNoTooltip, "
                    "Localize('FoodMaintenance_eco_view_no_tt')))")
# The months slider. A slider of the game can hand its value only to the game's own code, never to script, so this one
# is put together from the parts vanilla's economy_slider is made of (EconomySlider_* types, the track's button), at
# the places they take in a 110 x 10 economy_slider (measured on the stability row, 2026-12-15): the two buttons at
# the ends, the track between the knob's two end positions, the knob's centre on the track's start at the lowest
# value. One knob and highlight per month, the one of the set month visible; the buttons run the scripted GUI
# pp_tavern_sponsor (click one month, shift-click six).
TAVERN_MONTHS_MAX = 24            # pp_tavern_country_target's range, script_values/pp_tavern_throughput.txt
TAVERN_SLIDER_SIZE = (110, 20)    # vanilla's slider width; the height gives the 15 px buttons room
TAVERN_SLIDER_BUTTON = 15
TAVERN_SLIDER_KNOB = 14
TAVERN_TRACK_X = TAVERN_SLIDER_BUTTON + TAVERN_SLIDER_KNOB // 2
TAVERN_TRACK_WIDTH = TAVERN_SLIDER_SIZE[0] - 2 * TAVERN_TRACK_X
TAVERN_TOGGLE_SIZE = (24, 20)     # the sponsor-all button (vanilla's subsidy checkbox is 20 x 16 in a building row)
TAVERN_ROW_WIDTH = 262            # the expense column at its narrowest (a played country's Economy view)
TAVERN_TARGET = "GetPlayer.MakeScope.ScriptValue('pp_tavern_country_target')"
# the sponsored Taverns at the last monthly count: how many, what they cost the crown (gold a month, positive), and the
# country's list of their locations (scripted_effects/pp_tavern_sponsor.txt)
TAVERN_COUNT = "GetPlayer.MakeScope.ScriptValue('pp_tavern_sponsored_last')"
TAVERN_COST = "GetPlayer.MakeScope.ScriptValue('pp_tavern_subsidy_last')"
TAVERN_LIST = "pp_tav_sub_locs"
# vanilla's budget line Building Subsidies shows the engine's subsidy expense (negative) less the Taverns' share, which
# has its own card; never above zero (the two are read at different moments of the month)
SUBSIDY_EXPENSE = "EconomyView.GetExpense('subsidize')"
# the Food Subsidies refund in force (country modifier pp_tavern_refund, gold a month): the game bills a sponsored Tavern
# for full service and the refund pays the difference back, so the bill less cost and refund is the other buildings'
# subsidies, and Other Income shows without the refund
TAVERN_REFUND = "GetPlayer.MakeScope.ScriptValue('pp_tavern_refund_last')"
SUBSIDY_OTHER = (f"Min_CFixedPoint(Add_CFixedPoint(Add_CFixedPoint({SUBSIDY_EXPENSE}, {TAVERN_COST}), {TAVERN_REFUND}), "
                 "'(CFixedPoint)0')")
OTHER_INCOME = "EconomyView.GetIncome('other')"
OTHER_INCOME_REST = f"Add_CFixedPoint({OTHER_INCOME}, Negate_CFixedPoint({TAVERN_REFUND}))"
SUBSIDY_LIST = "lowpriotextcontext = \"[EconomyView.GetExpenseInfo('subsidize')]\""
TAVERN_ICON = "gfx/interface/icons/flat_icons/balance/cost_of_food.dds"   # the hidden food slider's icon


def _tavern_sponsor_click(direction: str) -> str:
    return ("[GetScriptedGui('pp_tavern_sponsor').Execute(GuiScope.SetRoot(GetPlayer.MakeScope)"
            f".AddScope('pp_dir', MakeScopeFlag('{direction}')).End)]")


def _tavern_step_button(kind: str, anchor: str, step: str, enabled: str) -> list[str]:
    """One end button of the slider, as vanilla's EconomySlider_DecButton / _IncButton but with the mod's actions."""
    key = step.upper()
    return [
        f"\t\tbutton_square_{kind} = {{",
        f"\t\t\tsize = {{ {TAVERN_SLIDER_BUTTON} {TAVERN_SLIDER_BUTTON} }}",
        f"\t\t\tparentanchor = {anchor}|vcenter",
        f"\t\t\tusing = snd_UI_{kind}",
        f'\t\t\tenabled = "[{enabled}]"',
        "\t\t\taction_tooltip = {",
        f'\t\t\t\ttitle = "PP_TAVERN_SPONSOR_{key}_TT"',
        f'\t\t\t\ton_action = "{_tavern_sponsor_click(step)}"',
        "\t\t\t}",
        "\t\t\taction_tooltip = {",
        "\t\t\t\tclick_modifier = shift",
        f'\t\t\t\ttitle = "PP_TAVERN_SPONSOR_{key}6_TT"',
        f'\t\t\t\ton_action = "{_tavern_sponsor_click(step + "6")}"',
        "\t\t\t}",
        "\t\t\ttooltipwidget = { BasicFunctionalTooltip = {} }",
        "\t\t}",
    ]


def tavern_sponsor_gui() -> str:
    """shared/pp_tavern_sponsor.gui: the two rows of the Tavern sponsorship budget card."""
    track = f"position = {{ {TAVERN_TRACK_X} 0 }}"
    lines = [
        "# GENERATED by tools/port_vanilla_gui.py (tavern_sponsor_gui); do not edit.",
        "# Prosper or Perish - the two rows of the Tavern sponsorship card in the Economy view (economy_lateralview.gui,",
        "# an adjustable_budget_card like vanilla's stability row). Buttons: scripted GUI pp_tavern_sponsor. Figures: the",
        "# country's months setting (script value pp_tavern_country_target, a variable readout) and what the sponsored",
        "# Taverns cost the crown (pp_tavern_subsidy_last, counted once a month by pp_tavern_sponsor_month), with the",
        "# list of them in the header's tooltip (country list pp_tav_sub_locs). The budget line Building Subsidies shows",
        "# the engine's subsidy expense less that figure.",
        "template pp_tavern_sponsor_top {",
        "\tmargin = { 5 0 }",
        "\tspacing = 5",
        "",
        "\ticon = {",
        "\t\tsize = { 24 24 }",
        f'\t\ttexture = "{TAVERN_ICON}"',
        "\t\ttexture_density = 2",
        "\t}",
        "\ttext_single = {",
        "\t\tusing = layoutpolicy_expanding",
        "\t\tautoresize = no",
        "\t\talign = left|nobaseline",
        '\t\ttext = "PP_TAVERN_SPONSOR_TITLE"',
        '\t\tdefault_format = "#explanation_link"',
        "\t}",
        "\ttext_single = {",
        "\t\tautoresize = yes",
        "\t\talign = right|nobaseline",
        f'\t\traw_text = "[Negate_CFixedPoint({TAVERN_COST})|2+=]@expense!"',
        "\t}",
        "\ttooltipwidget = {",
        "\t\tContextualTooltipType = {",
        '\t\t\tblockoverride "title_text" { text = "PP_TAVERN_SPONSOR_TITLE" }',
        '\t\t\tblockoverride "title_icon" {',
        "\t\t\t\ticon = {",
        "\t\t\t\t\tusing = tooltip_title_icon_size",
        f'\t\t\t\t\ttexture = "{TAVERN_ICON}"',
        "\t\t\t\t}",
        "\t\t\t}",
        '\t\t\tblockoverride "concept_link" { text = "[subsidy_expense|e]" }',
        '\t\t\tblockoverride "tooltip_content" {',
        "\t\t\t\tTooltipTextBlock = {",
        '\t\t\t\t\tblockoverride "text" { text = "PP_TAVERN_SPONSOR_INFO" }',
        "\t\t\t\t}",
        "\t\t\t\tTooltipTextBlock = {",
        '\t\t\t\t\tblockoverride "text" { text = "PP_TAVERN_SPONSOR_PAID" }',
        "\t\t\t\t}",
        # the sponsored Taverns and what each cost: rows in the look of vanilla's subsidy list (30 px, every other
        # row shaded), from the country's list of Tavern locations (the engine's list cannot be filtered by type)
        "\t\t\t\tTooltipListBase = {",
        f'\t\t\t\t\tvisible = "[GreaterThan_CFixedPoint({TAVERN_COUNT}, \'(CFixedPoint)0\')]"',
        "\t\t\t\t\tTooltipListScrollArea = {",
        '\t\t\t\t\t\tblockoverride "block_scrollarea" { maximumsize = { -1 400 } }',
        '\t\t\t\t\t\tblockoverride "scrollarea_content" {',
        "\t\t\t\t\t\t\tvbox = {",
        "\t\t\t\t\t\t\t\tset_parent_dimension_to_minimum = height",
        "\t\t\t\t\t\t\t\tlayoutpolicy_horizontal = expanding",
        f"\t\t\t\t\t\t\t\tdatamodel = \"[GetPlayer.MakeScope.GetList('{TAVERN_LIST}')]\"",
        "\t\t\t\t\t\t\t\titem = {",
        "\t\t\t\t\t\t\t\t\thbox = {",
        "\t\t\t\t\t\t\t\t\t\tlayoutpolicy_horizontal = expanding",
        "\t\t\t\t\t\t\t\t\t\tminimumsize = { -1 30 }",
        "\t\t\t\t\t\t\t\t\t\tmargin = { 10 0 }",
        "\t\t\t\t\t\t\t\t\t\tspacing = 10",
        "\t\t\t\t\t\t\t\t\t\tbackground = {",
        '\t\t\t\t\t\t\t\t\t\t\tvisible = "[IsOdd_int32(PdxGuiWidget.GetIndexInDataModel)]"',
        "\t\t\t\t\t\t\t\t\t\t\tusing = tooltip_table_field_texture",
        "\t\t\t\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t\t\t\t\ttext_single = {",
        "\t\t\t\t\t\t\t\t\t\t\tautoresize = yes",
        "\t\t\t\t\t\t\t\t\t\t\talign = left|nobaseline",
        '\t\t\t\t\t\t\t\t\t\t\ttext = "PP_TAVERN_SPONSOR_ROW"',
        "\t\t\t\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t\t\t\t\texpand = {}",
        "\t\t\t\t\t\t\t\t\t\ttext_single = {",
        "\t\t\t\t\t\t\t\t\t\t\tautoresize = yes",
        "\t\t\t\t\t\t\t\t\t\t\talign = right|nobaseline",
        "\t\t\t\t\t\t\t\t\t\t\traw_text = \"[Negate_CFixedPoint(Scope.ScriptValue('pp_tavern_subsidy_here'))|2+=]@expense!\"",
        "\t\t\t\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t\t}",
        "\t\t\t\t\t\t}",
        "\t\t\t\t\t}",
        "\t\t\t\t}",
        "\t\t\t}",
        "\t\t}",
        "\t}",
        "}",
        "",
        "template pp_tavern_sponsor_bottom {",
        "\tmargin = { 5 0 }",
        "\tspacing = 5",
        "",
        "\twidget = {",
        f"\t\tsize = {{ {TAVERN_SLIDER_SIZE[0]} {TAVERN_SLIDER_SIZE[1]} }}",
        '\t\ttooltip = "PP_TAVERN_SPONSOR_MONTHS_INFO"',
        "",
        "\t\tbutton = { # vanilla's economy_slider_track",
        "\t\t\tusing = bg_progress_bar_frame",
        "\t\t\tparentanchor = vcenter",
        f"\t\t\t{track}",
        f"\t\t\tsize = {{ {TAVERN_TRACK_WIDTH} 10 }}",
        '\t\t\ttexture = "gfx/interface/progressbars/slider_default_bg.dds"',
        "\t\t\talpha = 0.5",
        "\t\t\tenabled = no",
        "\t\t\talwaystransparent = yes",
        "\t\t\ttexture_density = 2",
        "\t\t\tspriteType = Corneredstretched",
        "\t\t\tspriteborder = { 0 0 }",
        "\t\t}",
        "\t\tEconomySlider_TrackRange = {",
        f"\t\t\t{track}",
        f"\t\t\tsize = {{ {TAVERN_TRACK_WIDTH} 10 }}",
        "\t\t\talwaystransparent = yes",
        "\t\t}",
    ]
    for month in range(TAVERN_MONTHS_MAX + 1):
        reach = round(TAVERN_TRACK_WIDTH * month / TAVERN_MONTHS_MAX)
        lines += [
            "\t\twidget = {",
            "\t\t\tsize = { 100% 100% }",
            "\t\t\talwaystransparent = yes",
            f"\t\t\tvisible = \"[EqualTo_CFixedPoint({TAVERN_TARGET}, '(CFixedPoint){month}')]\"",
        ]
        if reach:
            lines += [
                "\t\t\tEconomySlider_TrackHighlight = {",
                f"\t\t\t\t{track}",
                f"\t\t\t\tsize = {{ {reach} 10 }}",
                "\t\t\t\talwaystransparent = yes",
                "\t\t\t}",
            ]
        lines += [
            "\t\t\tEconomySlider_Slider = {",
            f"\t\t\t\tposition = {{ {TAVERN_SLIDER_BUTTON + reach} 0 }}",
            "\t\t\t\talwaystransparent = yes",
            "\t\t\t}",
            "\t\t}",
        ]
    lines += _tavern_step_button("minus", "left", "down", f"GreaterThan_CFixedPoint({TAVERN_TARGET}, '(CFixedPoint)0')")
    lines += _tavern_step_button("plus", "right", "up",
                                 f"LessThan_CFixedPoint({TAVERN_TARGET}, '(CFixedPoint){TAVERN_MONTHS_MAX}')")
    lines += [
        "\t}",
        "\ttext_single = {",
        "\t\tautoresize = yes",
        "\t\talign = left|nobaseline",
        '\t\ttext = "PP_TAVERN_SPONSOR_MONTHS"',
        '\t\ttooltip = "PP_TAVERN_SPONSOR_MONTHS_INFO"',
        "\t}",
        "\texpand = {}",
    ]
    # Sponsor all / end all: vanilla's own subsidy button (the square checkbox with the subsidy icon that every
    # building row of the build panel carries; there too the right click acts on all). Two text buttons did not fit:
    # the expense column is TAVERN_ROW_WIDTH wide when the tax rows show their satisfaction figures (Jan's
    # screenshot of a played country, 2026-12-15), and the hbox pushed them out of the card. The icon is lit while
    # the country had a sponsored Tavern at the last monthly count.
    sponsored = "GreaterThan_CFixedPoint(GetPlayer.MakeScope.ScriptValue('pp_tavern_sponsored_last'), '(CFixedPoint)0')"
    lines += [
        "\tbutton_square_checkbox = {",
        f"\t\tsize = {{ {TAVERN_TOGGLE_SIZE[0]} {TAVERN_TOGGLE_SIZE[1]} }}",
        '\t\tblockoverride "check_texture" {',
        '\t\t\ttexture = "gfx/interface/icons/flat_icons/building_panel/subsidized.dds"',
        "\t\t}",
        '\t\tblockoverride "checked_icon_size" { size = { 16 16 } }',
        '\t\tblockoverride "unchecked_icon_size" { size = { 16 16 } }',
        f'\t\tblockoverride "checked_visible" {{ visible = "[{sponsored}]" }}',
        f'\t\tblockoverride "unchecked_visible" {{ visible = "[Not({sponsored})]" }}',
        "\t\tbackground = {",
        '\t\t\ttexture = "gfx/interface/buttons/checkbox_bg_square.dds"',
        "\t\t\ttexture_density = 2",
        "\t\t\tmodify_texture = {",
        "\t\t\t\tusing = color_market_grey_texture",
        "\t\t\t\tblend_mode = add",
        "\t\t\t\talpha = 0.5",
        "\t\t\t}",
        "\t\t}",
    ]
    for click, key, direction in (("left", "ALL", "all"), ("right", "NONE", "none")):
        lines += [
            "\t\taction_tooltip = {",
            f"\t\t\tclick_type = {click}",
            f'\t\t\ttitle = "PP_TAVERN_SPONSOR_{key}"',
            f'\t\t\tdescription = "PP_TAVERN_SPONSOR_{key}_TT"',
            f'\t\t\ton_action = "{_tavern_sponsor_click(direction)}"',
            "\t\t}",
        ]
    lines += [
        "\t\ttooltipwidget = { BasicFunctionalTooltip = {} }",
        "\t}",
        "}",
        "",
    ]
    return "\n".join(lines)


def tavern_sponsor_card(ind: str) -> str:
    """The card in the Economy view's expense column: vanilla's stability card with the mod's two rows."""
    lines = [
        f"adjustable_budget_card = {{ {TAVERN_CARD_MARK}",
        "\tlayoutpolicy_horizontal = expanding",
        "\tsize = { -1 55 }",
        '\tblockoverride "header_color" {',
        "\t\tusing = color_economy_texture",
        "\t}",
        "",
        '\tvisible = "[GetPlayer.IsValid]"',
        "",
        '\tblockoverride "top_widget" {',
        "\t\thbox = {",
        "\t\t\tusing = pp_tavern_sponsor_top",
        "\t\t}",
        "\t}",
        "",
        '\tblockoverride "bottom_widget" {',
        "\t\thbox = {",
        "\t\t\tusing = pp_tavern_sponsor_bottom",
        "\t\t}",
        "\t}",
        "}",
    ]
    return "".join((ind + line if line else "") + "\n" for line in lines) + "\n"


def port_economy_view(t: str) -> str:
    what = f"vanilla {ECONOMY_VIEW}"
    found = list(re.finditer(r"(?m)^([ \t]*)#remaining maintenance settings[^\n]*\n", t))
    if len(found) != 1:
        raise ValueError(f"{what}: expected 1 '#remaining maintenance settings' comment, found {len(found)}")
    # Building Subsidies without the sponsored Taverns (Jan, 2026-12-15: the Taverns have their own card, the same gold
    # must not show twice): the line's figure and its visibility read the rest, and its tooltip says that the list
    # below, which is the engine's and cannot be filtered, still names the Taverns. Done before the card goes in.
    if t.count(SUBSIDY_EXPENSE) != 2:
        raise ValueError(f"{what}: expected 2 reads of the subsidy expense, found {t.count(SUBSIDY_EXPENSE)}")
    t = t.replace(SUBSIDY_EXPENSE, SUBSIDY_OTHER)
    if t.count(OTHER_INCOME) != 2:
        raise ValueError(f"{what}: expected 2 reads of the other income, found {t.count(OTHER_INCOME)}")
    t = t.replace(OTHER_INCOME, OTHER_INCOME_REST)
    # the totals above the two columns: the refund is in neither (texts PP_INCOME_TITLE / PP_EXPENSE_TITLE)
    for key in ("INCOME_TITLE", "EXPENSE_TITLE"):
        if t.count(f'text = "{key}"') != 1:
            raise ValueError(f"{what}: expected one {key}")
        t = t.replace(f'text = "{key}"', f'text = "PP_{key}"')
    listed = list(re.finditer(
        r"(?m)^([ \t]*)TooltipScrolledStringPairList = \{\n(?:[^\n]*\n)??[ \t]*" + re.escape(SUBSIDY_LIST), t))
    if len(listed) != 1:
        raise ValueError(f"{what}: expected 1 subsidy list in the Building Subsidies tooltip, found {len(listed)}")
    ind = listed[0].group(1)
    note = "\n".join([
        f"{ind}TooltipTextBlock = {{ ### PP: the sponsored Taverns have their own card",
        f"{ind}\tvisible = \"[GreaterThan_CFixedPoint({TAVERN_COST}, '(CFixedPoint)0')]\"",
        f'{ind}\tblockoverride "text" {{ text = "PP_TAVERN_SPONSOR_OTHER" }}',
        f"{ind}}}",
        "",
    ])
    t = t[:listed[0].start()] + note + t[listed[0].start():]
    found = list(re.finditer(r"(?m)^([ \t]*)#remaining maintenance settings[^\n]*\n", t))
    card = tavern_sponsor_card(found[0].group(1))
    t = t[:found[0].start()] + card + t[found[0].start():]
    if t.count(MAINTENANCE_VISIBLE) != 1:
        raise ValueError(f"{what}: expected 1 maintenance slider visible line, found {t.count(MAINTENANCE_VISIBLE)}")
    hidden = MAINTENANCE_VISIBLE.replace('visible = "[And3(', 'visible = "[And(And3(', 1).replace(
        ')))]"', f'))), {FOOD_SLIDER_HIDE})]" # PP: food slider hidden', 1)
    t = t.replace(MAINTENANCE_VISIBLE, hidden)
    t = _slider_goods_items(t, what)
    # vanilla's estate tax plot marker sets default_format = "#t", a tag nothing defines (logs "Unknown formatting tag"
    # whenever it is drawn); the line goes, so the number renders as it did (an unknown tag applies no format)
    return _once(r'^[ \t]*default_format = "#t"\n', "", t, what)


# Slider goods (branch slider-demand, Jan 2026-12-17). The court, diplomatic and cultural cards carry one small figure
# in their header, left of the slider's cost: the gold of goods the slider buys this month, with the goods mark. (A first
# version drew a row of goods icons under each card; Jan the same day: too many goods to show there, one thing to hover
# instead.) The cards keep vanilla's size. The gold is spent in the markets of the country's proximity sources at their own
# prices (2026-12-31), so the tooltip says where: one market is named in the text with its price level; several stand in a
# table (share, gold, price level against default prices, largest share first). Below that the whole basket in the
# amounts really bought. Every figure is kept on the country by a monthly effect (slider_demand_view.py); the tooltip
# only multiplies two of them, or one by a constant per good (units per basket = share / default price, the numbers of
# the demand objects of slider_demand.py), so nothing runs script per frame.
SLIDER_GOODS_GUI = "shared/pp_slider_goods.gui"
SLIDER_GOODS_MARK = "### PP: slider goods"
SLIDER_GOODS_ROW_HEIGHT = 26
SLIDER_GOODS_ICON = 20
SLIDER_GOODS_TOOLTIP_ICON = "gfx/interface/icons/location_icons/market.dds"
SLIDER_GOODS_SETTING = {"court": "MaintenanceSetting.IsCourt", "diplomatic": "MaintenanceSetting.IsDiplomatic",
                        "cultural": "MaintenanceSetting.IsCultural"}
SLIDER_GOODS_CONCEPT = {"court": "court_maintenance", "diplomatic": "diplomatic_maintenance",
                        "cultural": "cultural_maintenance"}
SLIDER_GOODS_LISTS = {"court": ("court",), "rest": ("diplomatic", "cultural")}   # which rows each maintenance list holds
SLIDER_GOODS_DATAMODEL = 'datamodel = "[EconomyView.GetMaintenanceSettings]"'
SLIDER_GOODS_COLUMNS = {"share": 60, "gold": 90, "prices": 110}   # widths of the market table's figures
SLIDER_GOODS_MARKET_ROWS = 5   # markets shown at once, the table scrolls beyond
TOOLTIP_TABLE_ROW_HEIGHT = 30   # vanilla's TooltipTableField
SDV_COUNT = "GetPlayer.MakeScope.Var('pp_sdv_count')"
SDV_SEVERAL = f"GreaterThan_CFixedPoint({SDV_COUNT}.GetValue, '(CFixedPoint)1')"
SDV_SHARE = "GetPlayer.MakeScope.GetVariableFromVariableMap('pp_sdv_share', Scope.GetLocation.MakeScope).GetValue"


def goods_icon(good: str) -> str:
    """The game's icon of a good (what GetGoodsIcon gives for it)."""
    return f"gfx/interface/icons/trade_goods/icon_goods_{good}.dds"


def slider_goods_baskets(repo: Path = REPO) -> dict[str, list[tuple[str, float]]]:
    """Basket -> [(good, units in one basket)], largest share of the gold first (config order on ties).

    The units are slider_demand.basket_units at the engine's default prices, the numbers its demand objects carry; a good
    the game does not know is left out there and here alike (slider-demand check reports it)."""
    from prosper_or_perish_constructor import slider_demand

    config = slider_demand.load_config(repo)
    units, _problems = slider_demand.basket_units(config, slider_demand.engine_prices(repo, repo / "constructor.toml"))
    shares = config["baskets"]
    return {name: sorted(units[name].items(), key=lambda row: -float(shares[name][row[0]])) for name in slider_demand.basket_names(config)}


def _slider_of(basket: str) -> str:
    return "court" if basket.startswith("court_") else basket


def _sd_var(slider: str, what: str) -> str:
    from prosper_or_perish_constructor.slider_demand import SHORT

    return f"GetPlayer.MakeScope.Var('pp_sd_{SHORT[slider]}_{what}')"


def _sdv_price(slider: str) -> str:
    """GUI expression (fixed point), in a row of the market table: the market's price of the basket against default."""
    from prosper_or_perish_constructor.slider_demand import SHORT

    return f"GetPlayer.MakeScope.GetVariableFromVariableMap('pp_sdv_{SHORT[slider]}_price', Scope.GetLocation.MakeScope).GetValue"


def slider_goods_visible(basket: str) -> str:
    """The figure stands in its slider's card while the country buys goods on it (and, for the court, has that basket)."""
    from prosper_or_perish_constructor.slider_demand import COURT_VARIANTS

    slider = _slider_of(basket)
    goods = _sd_var(slider, "goods")
    terms = [SLIDER_GOODS_SETTING[slider], f"{SDV_COUNT}.IsSet", f"{goods}.IsSet",
             f"GreaterThan_CFixedPoint({goods}.GetValue, '(CFixedPoint)0')"]
    if slider == "court":
        variant = COURT_VARIANTS.index(basket.removeprefix("court_")) + 1
        terms += [f"{_sd_var(slider, 'variant')}.IsSet",
                  f"EqualTo_CFixedPoint({_sd_var(slider, 'variant')}.GetValue, '(CFixedPoint){variant}')"]
    expr = terms[-1]
    for term in reversed(terms[:-1]):
        expr = f"And({term}, {expr})"
    return f"[{expr}]"


def _sd_units(slider: str, per_basket: float) -> str:
    """GUI expression (float): units a month of a good = the baskets bought x its units in one basket."""
    from prosper_or_perish_constructor.slider_demand import SHORT

    factor = f"{per_basket:.6f}".rstrip("0").rstrip(".")
    return f"Multiply_float(FixedPointToFloat(GetPlayer.MakeScope.Var('pp_sdv_{SHORT[slider]}_units').GetValue), '(float){factor}')"


def _sd_market_gold(slider: str) -> str:
    """GUI expression (float), in a row of the market table: the goods gold x the market's share."""
    return f"Multiply_float(FixedPointToFloat({_sd_var(slider, 'goods')}.GetValue), FixedPointToFloat({SDV_SHARE}))"


def _slider_goods_text(key: str, visible: str) -> list[str]:
    return ["TooltipTextBlock = {", f'\tvisible = "[{visible}]"', f'\tblockoverride "text" {{ text = "{key}" }}', "}"]


def _slider_goods_columns(name: str, figures: dict[str, str]) -> list[str]:
    """The content of a row of the market table: the market on the left, the figures in columns on the right."""
    lines = ['blockoverride "field_content" {', "\tspacing = 5",
             "\ttext_single = {", "\t\tautoresize = yes", "\t\talign = left|nobaseline", f"\t\t{name}", "\t}", "\texpand = {}"]
    for column, text in figures.items():
        lines += ["\ttext_single = {", f"\t\tminimumsize = {{ {SLIDER_GOODS_COLUMNS[column]} -1 }}", "\t\talign = right|nobaseline",
                  f"\t\t{text}", "\t}"]
    return [*lines, "}"]


def _slider_goods_markets(slider: str) -> list[str]:
    """The table of the markets, only when there are several: vanilla's tooltip table rows, headed like its columns."""
    head = _slider_goods_columns('text = "PP_SD_COLUMN_MARKET"',
                                 {column: f'text = "PP_SD_COLUMN_{column.upper()}"' for column in SLIDER_GOODS_COLUMNS})
    row = _slider_goods_columns('raw_text = "@market! [Scope.GetLocation.GetMarket.GetShortName]"', {
        "share": f'raw_text = "[{SDV_SHARE}|1%]"',
        "gold": f'raw_text = "[{_sd_market_gold(slider)}|2]@gold!"',
        "prices": f'raw_text = "[{_sdv_price(slider)}|-=0%]"',
    })
    return [
        "TooltipListBase = { # markets",
        f'\tvisible = "[{SDV_SEVERAL}]"',
        "\tTooltipTableField = {",
        '\t\tblockoverride "field_background" {',
        "\t\t\tbackground = {",
        "\t\t\t\tusing = tile_background_squared_texture",
        "\t\t\t\tframe_grid = { 1 2 }",
        "\t\t\t\tspriteborder_bottom = 0",
        "\t\t\t\talpha = 0.4",
        "\t\t\t\tmodify_texture = { using = color_turquoise_texture }",
        "\t\t\t}",
        "\t\t}",
        *(f"\t\t{line}" for line in head),
        "\t}",
        "\tTooltipListScrollArea = {",
        f'\t\tblockoverride "block_scrollarea" {{ maximumsize = {{ -1 {SLIDER_GOODS_MARKET_ROWS * TOOLTIP_TABLE_ROW_HEIGHT} }} }}',
        '\t\tblockoverride "scrollarea_content" {',
        "\t\t\tvbox = {",
        "\t\t\t\tset_parent_dimension_to_minimum = height",
        "\t\t\t\tlayoutpolicy_horizontal = expanding",
        "\t\t\t\tdatamodel = \"[GetPlayer.MakeScope.GetList('pp_sdv_markets')]\"",
        "\t\t\t\titem = {",
        "\t\t\t\t\tTooltipTableField = {",
        *(f"\t\t\t\t\t\t{line}" for line in row),
        "\t\t\t\t\t}",
        "\t\t\t\t}",
        "\t\t\t}",
        "\t\t}",
        "\t}",
        "}",
    ]


def _slider_goods_bought(slider: str, goods: list[tuple[str, float]]) -> list[str]:
    """Every good of the basket with the amount bought, in the look of vanilla's tooltip lists (every other row shaded)."""
    lines = [
        "TooltipListBase = { # goods",
        '\tblockoverride "block_title" { text = "PP_SD_BOUGHT" }',
        "\tTooltipListScrollArea = {",
        '\t\tblockoverride "block_scrollarea" { maximumsize = { -1 400 } }',
        '\t\tblockoverride "scrollarea_content" {',
        "\t\t\tvbox = {",
        "\t\t\t\tset_parent_dimension_to_minimum = height",
        "\t\t\t\tlayoutpolicy_horizontal = expanding",
    ]
    for index, (good, per_basket) in enumerate(goods):
        row = [
            f"hbox = {{ # {good}",
            "\tlayoutpolicy_horizontal = expanding",
            f"\tminimumsize = {{ -1 {SLIDER_GOODS_ROW_HEIGHT} }}",
            "\tmargin = { 10 0 }",
            "\tspacing = 5",
        ]
        if index % 2:
            row += ["\tbackground = { using = tooltip_table_field_texture }"]
        row += [
            "\ticon = {",
            f"\t\tsize = {{ {SLIDER_GOODS_ICON} {SLIDER_GOODS_ICON} }}",
            f'\t\ttexture = "{goods_icon(good)}"',
            "\t}",
            "\ttext_single = {",
            "\t\tautoresize = yes",
            "\t\talign = left|nobaseline",
            f"\t\traw_text = \"[ShowGoodsName('{good}')|e]\"",
            "\t}",
            "\texpand = {}",
            "\ttext_single = {",
            "\t\tminimumsize = { 70 -1 }",
            "\t\talign = right|nobaseline",
            f'\t\traw_text = "[{_sd_units(slider, per_basket)}|3]"',
            "\t}",
            "}",
        ]
        lines += [f"\t\t\t\t{line}" for line in row]
    return [*lines, "\t\t\t}", "\t\t}", "\t}", "}"]


def _slider_goods_row(basket: str, goods: list[tuple[str, float]]) -> list[str]:
    slider = _slider_of(basket)
    content = [
        *_slider_goods_text(f"PP_SD_GOODS_{slider.upper()}", f"Not({SDV_SEVERAL})"),
        *_slider_goods_text(f"PP_SD_GOODS_{slider.upper()}_MARKETS", SDV_SEVERAL),
        *_slider_goods_markets(slider),
        *_slider_goods_bought(slider, goods),
    ]
    return [
        f"\thbox = {{ # {basket}",
        f'\t\tvisible = "{slider_goods_visible(basket)}"',
        "\t\ttext_single = {",
        "\t\t\tautoresize = yes",
        "\t\t\talign = right|nobaseline",
        "\t\t\tusing = Font_Size_Small",
        f"\t\t\traw_text = \"[{_sd_var(slider, 'goods')}.GetValue|2]@goods!\"",
        "\t\t}",
        "",
        "\t\ttooltipwidget = {",
        "\t\t\tContextualTooltipType = {",
        f'\t\t\t\tblockoverride "title_text" {{ text = "pp_sd_{basket}" }}',
        '\t\t\t\tblockoverride "title_icon" {',
        "\t\t\t\t\ticon = {",
        "\t\t\t\t\t\tusing = tooltip_title_icon_size",
        f'\t\t\t\t\t\ttexture = "{SLIDER_GOODS_TOOLTIP_ICON}"',
        "\t\t\t\t\t}",
        "\t\t\t\t}",
        f'\t\t\t\tblockoverride "concept_link" {{ text = "[{SLIDER_GOODS_CONCEPT[slider]}|e]" }}',
        '\t\t\t\tblockoverride "tooltip_content" {',
        *(f"\t\t\t\t\t{line}" for line in content),
        "\t\t\t\t}",
        "\t\t\t}",
        "\t\t}",
        "\t}",
    ]


def slider_goods_gui(baskets: dict[str, list[tuple[str, float]]]) -> str:
    """shared/pp_slider_goods.gui: one template per maintenance list, holding the goods figures of its sliders."""
    lines = [
        "# GENERATED by tools/port_vanilla_gui.py (slider_goods_gui) from config/slider_demand.toml; do not edit.",
        "# Prosper or Perish - the goods figure in the header of the court, diplomatic and cultural cards of the Economy view",
        "# (economy_lateralview.gui). Figures: country variables pp_sd_<slider>_goods / _share / pp_sd_court_variant of the",
        "# monthly slider pass and the pp_sdv_ ones of pp_slider_demand_player_view (the markets, their share and price",
        "# level, the baskets bought); units a month of a good = baskets bought x its units in one basket.",
    ]
    for group, sliders in SLIDER_GOODS_LISTS.items():
        lines += ["", f"template pp_slider_goods_{group} {{"]
        for basket, goods in baskets.items():
            if _slider_of(basket) in sliders:
                lines += _slider_goods_row(basket, goods)
        lines += ["}"]
    return "\n".join(lines) + "\n"


def _slider_goods_items(t: str, what: str) -> str:
    """The cards of the two maintenance lists get the goods figures in their header, left of the cost."""
    # the two lists of slider cards (a third list, of budget_card lines, holds the settings without a slider)
    items = list(re.finditer(re.escape(SLIDER_GOODS_DATAMODEL) + r"\n[ \t]*item = \{\n([ \t]*)adjustable_budget_card = \{", t))
    if len(items) != 2:
        raise ValueError(f"{what}: expected 2 lists of maintenance slider cards, found {len(items)}")
    for item in reversed(items):
        ind = item.group(1)
        card_open = t.index("adjustable_budget_card = {", item.start())
        card_end = _block_end(t, t.index("{", card_open))
        card = t[card_open:card_end]
        visible = re.findall(rf'(?m)^{re.escape(ind)}\t(visible = "[^"\n]*"(?:[ \t]*#[^\n]*)?)$', card)
        if len(visible) != 1:
            raise ValueError(f"{what}: expected 1 visible line on a maintenance card, found {len(visible)}")
        group = "rest" if "Not(Or4(MaintenanceSetting.IsArmy" in visible[0] else "court"
        if group == "court" and "MaintenanceSetting.IsCourt" not in visible[0]:
            raise ValueError(f"{what}: the first maintenance list no longer holds the court card")
        cost = list(re.finditer(r'(?m)^([ \t]*)text_single = \{\n(?:[^\n{}]*\n)*?[ \t]*raw_text = "\[MaintenanceSetting\.GetExpense(?:WithCurrency\]|\|)', card))
        if len(cost) != 1:
            raise ValueError(f"{what}: expected 1 cost text in a maintenance card's header, found {len(cost)}")
        deep = cost[0].group(1)
        figure = "\n".join([
            f"{deep}hbox = {{ {SLIDER_GOODS_MARK}",
            f"{deep}\tignoreinvisible = yes",
            f"{deep}\tusing = pp_slider_goods_{group}",
            f"{deep}}}",
            "",
            "",
        ])
        at = card_open + cost[0].start()
        t = t[:at] + figure + t[at:]
    return t


# the advance tree: research time at a glance (Jan, 2026-11-25). A line in the card of every advance the country has not
# researched: years = the advance's research cost / (12 x the country's monthly research), green under FAST years (a plain 25-point advance at one research point a month takes 2.1),
# yellow up to SLOW, red from SLOW. The cost comes from two global variable maps keyed by the advance that advance_research_cost.py
# writes at game start (the GUI's own Advance.GetResearchCost is the cost factor cut to a whole number); the country's
# research is engine data. A variable lookup and a few sums per node: nothing here runs script per frame.
TECH_VIEW = "technology_lateralview.gui"
ADVANCE_TIME_GUI = "shared/pp_advance_time.gui"
ADVANCE_TIME_FAST_YEARS = 3
ADVANCE_TIME_SLOW_YEARS = 6
ADVANCE_TIME_MARK = "### PP: research time"
# the card's badge: size, distance from the card button's right edge and from its top (the button is the 270 x 270 node)
ADVANCE_TIME_BADGE = (64, 42)
ADVANCE_TIME_BADGE_RIGHT = 14
ADVANCE_TIME_BADGE_TOP = 62
# the two node forms of a not-yet-researched advance: the round icon when zoomed out, the card when zoomed in
_ADVANCE_NODE_FORMS = (
    ('visible = "[And3(Not(AdvanceNode.GetItem.IsOwned), Not(AdvanceNode.GetItem.IsCurrentResearch), '
     'AdvanceNode.ShowSimplifiedVersion(TechnologyLateralView.Self))]"', "pp_advance_time_chip_round"),
    ('visible = "[And(Not(AdvanceNode.GetItem.IsOwned), Not(AdvanceNode.ShowSimplifiedVersion(TechnologyLateralView.Self)))]"',
     "pp_advance_time_chip"),
)


def _advance_cost_variable(name: str, item: str) -> str:
    return f"GetVariableFromGlobalVariableMap('{name}', {item}.GetDefinition.MakeScope)"


def advance_cost_known(item: str = "AdvanceNode.GetItem") -> str:
    """GUI condition: the advance's cost variable is set (a save older than the cost pass has none)."""
    return f"{_advance_cost_variable('pp_advance_cost', item)}.IsSet"


def advance_cost(item: str = "AdvanceNode.GetItem") -> str:
    """GUI expression (float): the advance's research cost now (the past-age cost once the game discounts it)."""
    current = f"FixedPointToFloat({_advance_cost_variable('pp_advance_cost', item)}.GetValue)"
    past = f"FixedPointToFloat({_advance_cost_variable('pp_advance_cost_past', item)}.GetValue)"
    return f"Select_float({item}.GetAdvance.HasResearchCostDiscount, {past}, {current})"


def advance_years(item: str = "AdvanceNode.GetItem") -> str:
    """GUI expression (float): years the player's country needs for the advance at its present research."""
    monthly = ("Multiply_float(FixedPointToFloat(GetPlayer.GetModifier('research_speed')), "
               "Add_float('(float)1', FixedPointToFloat(GetPlayer.GetModifier('research_speed_modifier'))))")
    return f"Divide_float({advance_cost(item)}, Max_float('(float)0.12', Multiply_float('(float)12', {monthly})))"


def advance_time_gui() -> str:
    """The research-time badge's text formats and templates (shared/pp_advance_time.gui).

    Inside the card, at its top (Jan, 2026-11-25: "it should be in the space of the advancement thing ... not dangling
    around ... write years out ... classy as it did before", then "the years thing has to be somewhere at the top,
    where it can't be hidden" by a card whose effect rows scroll): the number over the word "years" in the card's upper
    right corner, beside the medallion, in the titles' own lettering (header font, italic) on a faint dark plate that
    keeps it readable over the unlock artwork. The number's colour carries the length."""
    years = advance_years()
    fast = f"LessThan_float({years}, '(float){ADVANCE_TIME_FAST_YEARS}')"
    slow = f"LessThan_float({years}, '(float){ADVANCE_TIME_SLOW_YEARS}')"
    bands = (("fast", f"[{fast}]", "pp_advance_time_fast"),
             ("middling", f"[And(Not({fast}), {slow})]", "pp_advance_time_middling"),
             ("slow", f"[Not({slow})]", "pp_advance_time_slow"))
    glow = "glow_color:{0.0,0.0,0.0,0.7};glow_offset:{1.0,2.0}"
    lines = [
        "# GENERATED by tools/port_vanilla_gui.py (advance_time_gui); do not edit.",
        "# Research time of an advance in years at the country's present research, shown at the top of the advance card.",
        "textformatting = {",
    ]
    for name, colour in (("fast", "0.52,0.84,0.45"), ("middling", "0.94,0.85,0.6"), ("slow", "0.93,0.50,0.42"),
                         ("unit", "0.86,0.82,0.72")):
        lines += [
            "\tformat = {",
            f"\t\tname = pp_advance_time_{name}",
            f'\t\tformat = "font:HeadersFont;italic;color:{{{colour}}};{glow}"',
            "\t}",
        ]
    lines += [
        "}",
        "",
        "# the number, in the colour of its length",
        "template pp_advance_time_number {",
    ]
    for name, visible, fmt in bands:
        lines += [
            f"\ttext_single = {{ # {name}",
            f'\t\tvisible = "{visible}"',
            "\t\tsize = { 100% 100% }",
            "\t\tautoresize = no",
            "\t\talign = center|nobaseline",
            f'\t\traw_text = "[{years}|1]"',
            "\t\tusing = Font_Size_Medium",
            f'\t\tdefault_format = "#{fmt}"',
            "\t}",
        ]
    lines += [
        "}",
        "",
        "# the badge: number over the word, on a faint dark plate",
        "template pp_advance_time_badge {",
        "\tbackground = {",
        '\t\ttexture = "gfx/interface/component_tiles/square_tile.dds"',
        "\t\ttexture_density = 2",
        "\t\talpha = 0.55",
        "\t\tmodify_texture = {",
        "\t\t\tusing = color_black_texture",
        "\t\t\tblend_mode = multiply",
        "\t\t}",
        "\t}",
        "\twidget = {",
        "\t\tsize = { 100% 26 }",
        "\t\tparentanchor = hcenter|top",
        "\t\tposition = { 0 1 }",
        "\t\talwaystransparent = yes",
        "\t\tusing = pp_advance_time_number",
        "\t}",
        "\ttext_single = {",
        "\t\tsize = { 100% 18 }",
        "\t\tparentanchor = hcenter|bottom",
        "\t\tposition = { 0 -2 }",
        "\t\tautoresize = no",
        "\t\talign = center|nobaseline",
        "\t\traw_text = \"[Localize('PP_ADVANCE_YEARS_UNIT')]\"",
        "\t\tusing = Font_Size_Small",
        '\t\tdefault_format = "#pp_advance_time_unit"',
        "\t}",
        "}",
        "",
        "# on the card (zoomed in): the upper right corner, beside the medallion. In the card's button (270 x 270) ...",
        "template pp_advance_time_chip {",
        "\twidget = {",
        '\t\tname = "pp_advance_time"',
        f"\t\tsize = {{ {ADVANCE_TIME_BADGE[0]} {ADVANCE_TIME_BADGE[1]} }}",
        "\t\tparentanchor = right|top",
        f"\t\tposition = {{ -{ADVANCE_TIME_BADGE_RIGHT} {ADVANCE_TIME_BADGE_TOP} }}",
        f'\t\tvisible = "[{advance_cost_known()}]"',
        "\t\talwaystransparent = yes",
        "\t\tusing = pp_advance_time_badge",
        "\t}",
        "}",
        "",
        "# ... and in every unlock artwork widget (305 x 102, 2 below the card's top), which is drawn over the button: the same spot",
        "template pp_advance_time_chip_art {",
        "\twidget = {",
        '\t\tname = "pp_advance_time"',
        f"\t\tsize = {{ {ADVANCE_TIME_BADGE[0]} {ADVANCE_TIME_BADGE[1]} }}",
        "\t\tparentanchor = right|top",
        f"\t\tposition = {{ -{ADVANCE_TIME_BADGE_RIGHT + (305 - 270) // 2} {ADVANCE_TIME_BADGE_TOP - 2} }}",
        f'\t\tvisible = "[{advance_cost_known()}]"',
        "\t\talwaystransparent = yes",
        "\t\tusing = pp_advance_time_badge",
        "\t}",
        "}",
        "",
        "# on the round icon (far zoom): number and word on one line directly under the icon",
        "template pp_advance_time_chip_round {",
        "\tflowcontainer = {",
        '\t\tname = "pp_advance_time"',
        "\t\tparentanchor = hcenter|bottom",
        "\t\tposition = { 0 8 }",
        f'\t\tvisible = "[{advance_cost_known()}]"',
        "\t\tallow_outside = yes",
        "\t\talwaystransparent = yes",
        "\t\tdirection = horizontal",
        "\t\tspacing = 6",
        "\t\twidget = {",
        "\t\t\tsize = { 60 34 }",
        "\t\t\talwaystransparent = yes",
        "\t\t\tusing = pp_advance_time_number",
        "\t\t}",
        "\t\ttext_single = {",
        "\t\t\tsize = { 70 34 }",
        "\t\t\tautoresize = no",
        "\t\t\talign = left|nobaseline",
        "\t\t\traw_text = \"[Localize('PP_ADVANCE_YEARS_UNIT')]\"",
        "\t\t\tusing = Font_Size_Medium",
        '\t\t\tdefault_format = "#pp_advance_time_unit"',
        "\t\t}",
        "\t}",
        "}",
    ]
    return "\n".join(lines) + "\n"


def _append_using(t: str, opening: int, template: str) -> str:
    """`using = <template>` as the last child of the block that opens at `opening` (last = drawn on top in it)."""
    end = _block_end(t, opening)
    close = t.rfind("}", 0, end)
    close_line = t.rfind("\n", 0, close) + 1
    ind = t[close_line:close] + "\t"
    return t[:close_line] + f"\n{ind}using = {template} {ADVANCE_TIME_MARK}\n" + t[close_line:]


def port_technology_view(t: str) -> str:
    """Vanilla's advance tree with the research-time badge on every advance that is not researched.

    The card (zoomed in) draws its button (the effect rows) above the card itself and the unlock artwork above the
    button, and a widget added to the node itself ends up behind all of it (seen in game 2026-11-25). So the badge is
    the last child of the card's button (`# button not in progress`) and of each of the six `#unlock` artwork widgets:
    whichever of them is on top carries it, always at the same spot. The round icon (far zoom) gets it as the last
    child of its button."""
    what = f"vanilla {TECH_VIEW}"
    for visible, template in _ADVANCE_NODE_FORMS:
        if t.count(visible) != 1:
            raise ValueError(f"{what}: expected 1 node with {visible}, found {t.count(visible)}")
        at = t.index(visible)
        node = t.rfind("{", 0, at)
        if template != "pp_advance_time_chip":
            t = _append_using(t, node, template)
            continue
        # back to front, so earlier insert positions stay valid
        end = _block_end(t, node)
        art = [m.start() for m in re.finditer(r"widget = \{\s*#unlock", t[at:end])]
        if len(art) != 6:
            raise ValueError(f"{what}: expected 6 unlock artwork widgets in the card node, found {len(art)}")
        for start in reversed(art):
            t = _append_using(t, t.index("{", at + start), "pp_advance_time_chip_art")
        button = t.find("# button not in progress", at, _block_end(t, node))
        if button < 0:
            raise ValueError(f"{what}: the card node has no '# button not in progress' block")
        t = _append_using(t, t.index("{", button), template)
    return t


# Standing military orders (Jan, 2026-12-19: re-assigning a fleet to a patrol meant ticking every sea zone again).
# An order (the engine's objective group: its areas + its units) outlives its units, so the objective window lists
# the orders of each type: click assigns the selected units or takes them off, right-click opens the order
# (areas, fleets), the cross deletes it. Vanilla has that list commented out. Tested in game 2026-12-19 on 1.4.10.
OBJECTIVE_GROUPS = "military_objective_groups.gui"
OBJECTIVE_GROUP = "military_objective_group.gui"
ORDER_GROUPS = "TacticalMilitaryObjectiveTypeGlue.GetObjectiveGroups"
ORDER_GLUE = "TacticalObjectiveGroupGlue.Self"
ORDER_VIEW = "MilitaryObjectiveGroupsView"
ORDER_HAS = f"{ORDER_VIEW}.GroupContainsAllFilterUnits({ORDER_GLUE})"
ORDER_TEXTS = ("PP_OBJECTIVE_ORDER_JOIN", "PP_OBJECTIVE_ORDER_LEAVE", "PP_OBJECTIVE_ORDER_EDIT",
               "PP_OBJECTIVE_ORDER_DELETE", "PP_OBJECTIVE_ORDER_FLEETS", "PP_OBJECTIVE_ORDER_NO_FLEETS")
ORDER_TYPES = """
	### PP: one standing order of an objective type (tools/port_vanilla_gui.py, port_objective_groups)
	type pp_objective_order_entry = widget {
		layoutpolicy_horizontal = expanding
		size = { -1 34 }

		hbox = {
			size = { 100% 100% }
			margin_left = 22
			margin_right = 4
			spacing = 4

			card_raw_paper_button = {
				layoutpolicy_horizontal = expanding
				size = { -1 32 }
				datacontext = "[TacticalObjectiveGroupGlue.GetObjectiveGroup]"
				onmousehierarchyenter = "[TacticalMilitaryObjectiveGroup.SetHighlight(PdxGuiWidget.AccessSelf)]"

				blockoverride "raw_paper_button_color" {
					modify_texture = {
						using = color_brown_leather_texture
						blend_mode = multiply
					}
				}

__LEFT__
				action_tooltip = {
					click_type = right
					click_mode = single
					title = "PP_OBJECTIVE_ORDER_EDIT"
					on_action = "[__VIEW__.SelectObjectiveGroup(__GLUE__)]"
				}

				tooltipwidget = {
					ContextualTooltipType = {
						blockoverride "title_icon_texture" {
							texture = "[GetMilitaryObjectiveIcon(TacticalMilitaryObjectiveGroup.GetObjective.GetType)]"
						}
						blockoverride "title_text" {
							text = "[TacticalMilitaryObjectiveGroup.GetObjective.GetName]"
						}
						blockoverride "concept_link" {
							text = "[military_objective|e]"
						}
						blockoverride "tooltip_content" {
							TooltipTextBlock = {
								blockoverride "text" {
									text = "[TacticalMilitaryObjectiveGroup.GetLocationTooltip]"
								}
							}
						}
					}
				}

				hbox = {
					size = { 100% 100% }
					margin = { 8 0 }
					spacing = 6
					ignoreinvisible = yes

					button_checkbox = {
						size = { 18 18 }
						visible = "[__VIEW__.HasUnitFilter]"
						down = "[__HAS__]"
						alwaystransparent = yes
						tooltip_enabled = no
					}

					text_single = {
						layoutpolicy_horizontal = expanding
						autoresize = no
						size = { -1 20 }
						align = left|nobaseline
						elide = right
						text = "[TacticalMilitaryObjectiveGroup.GetLocation]"
					}

					text_single = {
						align = right|nobaseline
						text = "[TacticalMilitaryObjectiveGroup.GetUnitCount]"
					}
				}
			}

			button_square_plus = {
				size = { 28 28 }
				tooltip = "PP_OBJECTIVE_ORDER_DELETE"
				onclick = "[__VIEW__.DeleteTacticalObjectiveGroup(__GLUE__)]"
				blockoverride "plusminus_icon" {
					texture = "gfx/interface/buttons/flats/remove.dds"
				}
			}
		}
	}

	### PP: an objective type and its standing orders
	type pp_objective_type_orders = vbox {
		layoutpolicy_horizontal = expanding

		widget = {
			layoutpolicy_horizontal = expanding
			size = { -1 45 }
			tactical_military_objective_type_entry = {}
		}

		vbox = {
			layoutpolicy_horizontal = expanding
			visible = "[DataModelHasItems(__GROUPS__)]"
			datamodel = "[__GROUPS__]"
			item = {
				pp_objective_order_entry = {}
			}
		}
	}
"""

ORDER_CLICKS = """				action_tooltip = {
					click_type = left
					click_mode = single
					visible = "[And(__VIEW__.HasUnitFilter, Not(__HAS__))]"
					title = "PP_OBJECTIVE_ORDER_JOIN"
					on_action = "[__VIEW__.AddFilterUnitsToGroup(__GLUE__)]"
				}
				action_tooltip = {
					click_type = left
					click_mode = single
					visible = "[And(__VIEW__.HasUnitFilter, __HAS__)]"
					title = "PP_OBJECTIVE_ORDER_LEAVE"
					on_action = "[__VIEW__.RemoveFilterUnitsFromGroup(__GLUE__)]"
				}"""

ORDER_LIST = """					blockoverride "scroll_list_layout" {
						vbox = {
							layoutpolicy_horizontal = expanding
							vbox = {
								layoutpolicy_horizontal = expanding
								spacing = 4
								datamodel = "[MilitaryObjectiveGroupsView.GetObjectiveTypes]"
								item = {
									pp_objective_type_orders = {}
								}
							}
							expand = {}
						}
					}
"""


def _objective_fill(text: str) -> str:
    text = text.replace("__LEFT__", ORDER_CLICKS)
    for key, value in (("__VIEW__", ORDER_VIEW), ("__HAS__", ORDER_HAS), ("__GLUE__", ORDER_GLUE),
                       ("__GROUPS__", ORDER_GROUPS)):
        text = text.replace(key, value)
    return text


def port_objective_groups(t: str) -> str:
    """Every objective type lists its standing orders: click assigns the selected units, right-click edits."""
    what = f"vanilla {OBJECTIVE_GROUPS}"
    m = list(re.finditer(r"(?m)^\}\n\nlateralview = \{", t))
    if len(m) != 1:
        raise ValueError(f"{what}: end of the types block not found")
    t = t[:m[0].start()] + _objective_fill(ORDER_TYPES).strip("\n") + "\n" + t[m[0].start():]
    found = list(re.finditer(r'(?ms)^(\t+)blockoverride "scroll_list_layout" \{\n.*?^\1\}\n', t))
    if len(found) != 1 or "MilitaryObjectiveGroupsView.GetObjectiveTypes" not in found[0].group(0):
        raise ValueError(f"{what}: the objective type list not found")
    return t[:found[0].start()] + ORDER_LIST + t[found[0].end():]


def port_objective_group(t: str) -> str:
    """The order editor lists the fleets for a navy objective (vanilla: transports of an army objective only)."""
    what = f"vanilla {OBJECTIVE_GROUP}"
    m = re.search(r"(?ms)^\ttype tactical_objective_group_navies = vbox \{\n.*?^\t\}\n", t)
    if not m:
        raise ValueError(f"{what}: the navies list type not found")
    fleets = m.group(0).replace("tactical_objective_group_navies", "pp_objective_group_fleets")
    for old, new in (("OBJECTIVE_TRANSPORT_NAVIES_TT", "PP_OBJECTIVE_ORDER_FLEETS"),
                     ("OBJECTIVE_TRANSPORT_NAVIES_EMPTY", "PP_OBJECTIVE_ORDER_NO_FLEETS")):
        if fleets.count(old) != 1:
            raise ValueError(f"{what}: {old} not found once")
        fleets = fleets.replace(old, new)
    t = t[:m.end()] + "\n\t### PP: the fleets of a navy objective (port_objective_group)\n" + fleets + t[m.end():]
    old = '''				tactical_objective_group_navies = {
					using = layoutpolicy_expanding
					margin_top = 5
					layoutstretchfactor_vertical = 3
					visible = "[MilitaryObjectiveGroupView.GetObjective.UsesArmies]"
				}
'''
    if t.count(old) != 1:
        raise ValueError(f"{what}: the transport navies list not found")
    new = old + '''
				pp_objective_group_fleets = {
					using = layoutpolicy_expanding
					margin_top = 5
					layoutstretchfactor_vertical = 3
					visible = "[MilitaryObjectiveGroupView.GetObjective.UsesNavies]"
				}
'''
    return t.replace(old, new)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def ported(vanilla_game: Path, mod_root: Path) -> dict[str, str | None]:
    """file (relative to in_game/gui) -> ported text, None for a retired override."""
    out: dict[str, str | None] = {}
    for rel, scope in FOOD_GAUGE_FILES.items():
        out[rel] = port_food_gauges(_read(vanilla_game / GUI / rel), scope)
    out[MARKET_VIEW] = port_market_view(out[MARKET_VIEW])
    out[LOCATION_PRODUCTION] = port_location_production(out[LOCATION_PRODUCTION])
    out[LOCATION_ROWS_GUI] = port_location_rows(_read(vanilla_game / GUI / PRODUCTION))
    out[BUILDING_VIEW] = port_building_view(_read(vanilla_game / GUI / BUILDING_VIEW))
    out[SEARCH_FILTER] = port_select_search_filter(_read(vanilla_game / GUI / SEARCH_FILTER))
    out[EUROPEDIA] = port_europedia(_read(vanilla_game / GUI / EUROPEDIA), _read(mod_root / GUI / EUROPEDIA))
    out[BUILD_LOCATION] = port_build_location(_read(vanilla_game / GUI / BUILD_LOCATION))
    for rel in {**INTERNAL_GOODS_LISTS, **INTERNAL_GOODS_ICONS, **INTERNAL_GOODS_TABLES, **INTERNAL_GOODS_TEXT_LISTS}:
        out[rel] = port_internal_goods(_read(vanilla_game / GUI / rel), rel)
    out[INTERNAL_GOODS_GUI] = internal_goods_gui(_read(vanilla_game / COOLTIP_TYPES), _read(vanilla_game / PAIR_LIST_TYPES))
    out[LEFT_PANEL] = port_left_panel(_read(vanilla_game / GUI / LEFT_PANEL))
    out[TECH_VIEW] = port_technology_view(_read(vanilla_game / GUI / TECH_VIEW))
    out[ECONOMY_VIEW] = port_economy_view(_read(vanilla_game / GUI / ECONOMY_VIEW))
    out[OBJECTIVE_GROUPS] = port_objective_groups(_read(vanilla_game / GUI / OBJECTIVE_GROUPS))
    out[OBJECTIVE_GROUP] = port_objective_group(_read(vanilla_game / GUI / OBJECTIVE_GROUP))
    out[ADVANCE_TIME_GUI] = advance_time_gui()
    out[TAVERN_SPONSOR_GUI] = tavern_sponsor_gui()
    out[SLIDER_GOODS_GUI] = slider_goods_gui(slider_goods_baskets())
    for rel in RETIRED:
        out[rel] = None
    return out


def _normalised(text: str) -> str:
    """Mod file without the build's own steps (compiled divisor, CMF-proof pp_ type copies), for --check."""
    from prosper_or_perish_constructor import gui_compat
    from prosper_or_perish_constructor.food_storage_gui import FOOD_STORAGE_GUI_DIVISOR_RE

    for types in gui_compat.PROTECTED.values():
        for name in types:
            span = gui_compat._type_span(text, gui_compat.PREFIX + name)
            if span:
                start = text.rfind("\n", 0, span[0]) + 1
                if text[start - 2:start] == "\n\n":
                    start -= 2
                text = text[:start] + text[span[1]:]
            text = re.sub(rf"(?m)^([ \t]*){gui_compat.PREFIX}{name}([ \t]*=[ \t]*\{{)", rf"\g<1>{name}\g<2>", text)
    return FOOD_STORAGE_GUI_DIVISOR_RE.sub(rf"\g<1>{DIVISOR}\g<2>", text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--vanilla", type=Path, help="vanilla game folder (default: the constructor's vanilla root)/game")
    parser.add_argument("--mod-root", type=Path, default=MOD_ROOT)
    parser.add_argument("--check", action="store_true", help="only report overrides that differ from a fresh port")
    args = parser.parse_args(argv)
    vanilla = args.vanilla
    if vanilla is None:
        from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

        vanilla = vanilla_root(REPO, REPO / "constructor.toml") / "game"
    differ = []
    for rel, text in ported(vanilla, args.mod_root).items():
        path = args.mod_root / GUI / rel
        if args.check:
            current = _normalised(_read(path)) if path.is_file() else None
            if current != text:
                differ.append(rel)
            continue
        if text is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("﻿" + text, encoding="utf-8", newline="\n")
        print(("removed " if text is None else "wrote ") + rel)
    if args.check:
        print("differ from a fresh port: " + (", ".join(differ) if differ else "none"))
        return 1 if differ else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
