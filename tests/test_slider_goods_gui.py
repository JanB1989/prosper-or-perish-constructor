"""The goods the court, diplomatic and cultural sliders buy, shown in their cards in the Economy view
(tools/port_vanilla_gui.py, slider_goods_gui; branch slider-demand, Jan 2026-12-17: "really clean in the UI in the
budget"; later that day: no goods list under the slider, one thing to hover). Each card's header carries the goods gold
of the month; its tooltip names the markets the gold is spent in (share, gold, price level) and lists the amounts bought.

The figures are generated from config/slider_demand.toml at the game's default prices, so a basket or price change that
is not ported fails here. The effect that keeps the pp_sdv_ figures: tests/test_slider_demand_view.py.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MOD_ROOT = REPO / "mod" / "pp"
LOC = MOD_ROOT / "main_menu/localization/english/pp_slider_goods_l_english.yml"
SHORTS = ("court", "dipl", "cult")
CONTRACT = ({f"pp_sd_{s}_{w}" for s in SHORTS for w in ("goods", "share")} | {"pp_sd_court_variant", "pp_sdv_count", "pp_sdv_market"}
            | {f"pp_sdv_{s}_{w}" for s in SHORTS for w in ("off", "units")})
MAPS = {"pp_sdv_share"} | {f"pp_sdv_{s}_price" for s in SHORTS}
SEVERAL = "GreaterThan_CFixedPoint(GetPlayer.MakeScope.Var('pp_sdv_count').GetValue, '(CFixedPoint)1')"


def _tool():
    spec = importlib.util.spec_from_file_location("port_vanilla_gui", REPO / "tools" / "port_vanilla_gui.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _vanilla() -> Path:
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

    root = vanilla_root(REPO, REPO / "constructor.toml") / "game"
    if not root.is_dir():
        pytest.skip("no vanilla game files")
    return root


@pytest.fixture(scope="module")
def tool():
    return _tool()


@pytest.fixture(scope="module")
def baskets(tool):
    _vanilla()
    return tool.slider_goods_baskets()


def _rows(gui: str) -> dict[str, str]:
    """basket -> its figure's text (the hbox with the goods gold and the tooltip)"""
    end = _tool()._block_end
    return {m.group(1): gui[m.start():end(gui, gui.index("{", m.start()))]
            for m in re.finditer(r"(?m)^\thbox = \{ # (\w+)\n", gui)}


def test_the_rows_are_generated_from_the_config(tool, baskets) -> None:
    gui = tool._read(MOD_ROOT / tool.GUI / tool.SLIDER_GOODS_GUI)
    assert gui == tool.slider_goods_gui(baskets), "run tools/port_vanilla_gui.py"
    assert gui.count("{") == gui.count("}")
    for group in tool.SLIDER_GOODS_LISTS:
        assert gui.count(f"template pp_slider_goods_{group} {{") == 1


def _parts(tool, row: str) -> tuple[str, str, str, str]:
    """A basket's box -> the card's figure, the two texts, the market table, the goods list."""
    tip, markets, goods = row.index("tooltipwidget"), row.index("TooltipListBase = { # markets"), row.index("TooltipListBase = { # goods")
    return row[:tip], row[tip:markets], row[markets:tool._block_end(row, row.index("{", markets))], row[goods:]


def test_every_basket_shows_the_amounts_bought(tool, baskets) -> None:
    """Units of a good = the baskets bought in all markets x share / the game's default price: the numbers
    slider_demand.py gives its demand objects. The card shows the goods gold alone; no gold per good (a good's share of
    the gold differs from market to market)."""
    from prosper_or_perish_constructor import slider_demand

    config = slider_demand.load_config(REPO)
    units, _ = slider_demand.basket_units(config, slider_demand.engine_prices(REPO, REPO / "constructor.toml"))
    assert set(baskets) == set(slider_demand.basket_names(config))
    rows = _rows(tool.slider_goods_gui(baskets))
    assert set(rows) == set(baskets)
    for basket, goods in baskets.items():
        assert dict(goods) == units[basket], basket
        shares = [float(config["baskets"][basket][g]) for g, _ in goods]
        assert shares == sorted(shares, reverse=True), basket
        strip, _texts, _markets, bought = _parts(tool, rows[basket])
        slider = "court" if basket.startswith("court_") else basket
        assert "icon = {" not in strip and "Multiply_float" not in strip   # no goods in the card: they are in the tooltip
        assert re.findall(r'raw_text = "([^"]*)"', strip) == [f"[{tool._sd_var(slider, 'goods')}.GetValue|2]@goods!"]
        assert re.findall(r"hbox = \{ # (\w+)", bought) == [g for g, _ in goods], basket
        for good, per_basket in goods:
            assert f"ShowGoodsName('{good}')|e]" in bought
            assert f"[{tool._sd_units(slider, per_basket)}|3]" in bought
            assert abs(float(re.search(r"\(float\)([\d.]+)", tool._sd_units(slider, per_basket)).group(1)) - per_basket) < 1e-6
        assert bought.count("Multiply_float") == len(goods) and "@gold!" not in bought
        assert f"pp_sdv_{slider_demand.SHORT[slider]}_units" in bought and 'text = "PP_SD_BOUGHT"' in bought


def test_the_markets_stand_in_a_table_only_when_there_are_several(tool, baskets) -> None:
    """One market: the text names it and its price level. Several: a row each, share, gold and price level against
    default prices, read from the country's list and maps by the market's centre location."""
    from prosper_or_perish_constructor.slider_demand import SHORT

    loc = LOC.read_text(encoding="utf-8-sig")
    for basket, row in _rows(tool.slider_goods_gui(baskets)).items():
        slider = "court" if basket.startswith("court_") else basket
        short = SHORT[slider]
        _strip, texts, markets, _bought = _parts(tool, row)
        key = f"PP_SD_GOODS_{slider.upper()}"
        assert re.findall(r'visible = "\[([^"]*)\]"\n\s*blockoverride "text" \{ text = "(\w+)" \}', texts) == [
            (f"Not({SEVERAL})", key), (SEVERAL, f"{key}_MARKETS")]
        one, more = (re.search(rf'{k}: "(.*)"', loc).group(1) for k in (key, f"{key}_MARKETS"))
        assert "Var('pp_sdv_market').GetLocation.GetMarket.GetShortName" in one and f"Var('pp_sdv_{short}_off').GetValue|-=0%" in one
        assert "pp_sdv_" not in more
        for text in (one, more):
            assert f"Var('pp_sd_{short}_share').GetValue|0%" in text and f"Var('pp_sd_{short}_goods').GetValue|2]#!@gold!" in text
        assert re.search(r'visible = "\[([^"]*)\]"', markets).group(1) == SEVERAL
        assert markets.count("datamodel = \"[GetPlayer.MakeScope.GetList('pp_sdv_markets')]\"") == 1
        head, item = markets.split("datamodel", 1)
        assert "maximumsize = { -1 150 }" in head   # five rows of 30, the rest scrolls
        columns = [f"PP_SD_COLUMN_{c}" for c in ("MARKET", "SHARE", "GOLD", "PRICES")]
        assert re.findall(r'text = "(\w+)"', head) == columns
        assert re.findall(r"minimumsize = \{ (\d+) -1 \}", head) == re.findall(r"minimumsize = \{ (\d+) -1 \}", item)   # aligned
        share = "GetPlayer.MakeScope.GetVariableFromVariableMap('pp_sdv_share', Scope.GetLocation.MakeScope).GetValue"
        price = share.replace("pp_sdv_share", f"pp_sdv_{short}_price")
        assert re.findall(r'raw_text = "([^"]*)"', item) == [
            "@market! [Scope.GetLocation.GetMarket.GetShortName]", f"[{share}|1%]",
            f"[Multiply_float(FixedPointToFloat({tool._sd_var(slider, 'goods')}.GetValue), FixedPointToFloat({share}))|2]@gold!",
            f"[{price}|-=0%]"]


def test_the_icons_exist(tool, baskets) -> None:
    roots = (MOD_ROOT / "main_menu", _vanilla() / "main_menu")
    for goods in baskets.values():
        for good, _ in goods:
            assert any((root / tool.goods_icon(good)).is_file() for root in roots), good


def test_each_figure_stands_in_its_own_card_only_while_goods_are_bought(tool, baskets) -> None:
    from prosper_or_perish_constructor.slider_demand import COURT_VARIANTS

    rows = _rows(tool.slider_goods_gui(baskets))
    for basket, row in rows.items():
        slider = "court" if basket.startswith("court_") else basket
        visible = re.search(r'visible = "(\[[^"]*\])"', row).group(1)
        assert visible.startswith(f"[And({tool.SLIDER_GOODS_SETTING[slider]}, ")
        assert f"GreaterThan_CFixedPoint({tool._sd_var(slider, 'goods')}.GetValue, '(CFixedPoint)0')" in visible
        assert "Var('pp_sdv_count').IsSet" in visible   # the player's figures are there (a loaded save: from the next month)
        if slider == "court":
            variant = COURT_VARIANTS.index(basket.removeprefix("court_")) + 1
            assert f"Var('pp_sd_court_variant').GetValue, '(CFixedPoint){variant}')" in visible
        else:
            assert "pp_sd_court_variant" not in visible


def test_the_interface_reads_only_kept_figures(tool, baskets) -> None:
    """Plain country variables, one list and its maps (a visible widget evaluates every frame): no script value. Each of
    them is written by the monthly pass or by the player's effect."""
    from prosper_or_perish_constructor import slider_demand, slider_demand_view

    gui = tool.slider_goods_gui(baskets) + LOC.read_text(encoding="utf-8-sig")
    assert set(re.findall(r"Var\('(\w+)'\)", gui)) == CONTRACT
    assert set(re.findall(r"VariableMap\('(\w+)'", gui)) == MAPS
    assert set(re.findall(r"GetList\('(\w+)'\)", gui)) == {"pp_sdv_markets"}
    assert "ScriptValue(" not in gui
    written = "".join((MOD_ROOT / path).read_text(encoding="utf-8-sig") for path in (slider_demand.EFFECTS, slider_demand_view.EFFECTS))
    for name in CONTRACT:
        assert f"set_variable = {{ name = {name} " in written, name
    for name in MAPS:
        assert f"add_to_variable_map = {{ name = {name} key = scope:pp_sdv_centre " in written, name


def test_the_economy_view_keeps_the_vanilla_cards_and_adds_one_figure_to_their_header(tool) -> None:
    """The two slider card lists: vanilla's card at vanilla's size, with one box in its header, right before the cost,
    that holds the list's goods figures; the third list (budget lines without a slider) stays as it was."""
    vanilla = tool._read(_vanilla() / tool.GUI / tool.ECONOMY_VIEW)
    mod = tool._read(MOD_ROOT / tool.GUI / tool.ECONOMY_VIEW)
    assert mod == tool.port_economy_view(vanilla), "run tools/port_vanilla_gui.py"
    marks = [m.start() for m in re.finditer(re.escape(tool.SLIDER_GOODS_MARK), mod)]
    assert len(marks) == 2
    for at, group in zip(marks, ("court", "rest")):
        box = mod[mod.rfind("hbox", 0, at):tool._block_end(mod, mod.rfind("{", 0, at))]
        assert [line.strip() for line in box.splitlines()[1:]] == ["ignoreinvisible = yes", f"using = pp_slider_goods_{group}", "}"]
        after = mod[at + len(box):at + len(box) + 400]
        assert after.index("text_single = {") < after.index('raw_text = "[MaintenanceSetting.GetExpense') < after.index("tooltipwidget")
        card = mod[mod.rfind("adjustable_budget_card = {", 0, at):at]
        assert "size = { -1 55 }" in card and 'blockoverride "bottom_widget"' not in card   # in the header, the card as tall as vanilla's
        assert ("Not(Or4(MaintenanceSetting.IsArmy" in card) == (group == "rest")   # the court is in the first list
    assert mod.count('datamodel = "[EconomyView.GetMaintenanceSettings]"') == 3
    assert mod.count("using = pp_slider_goods_court") == 1 and mod.count("using = pp_slider_goods_rest") == 1
    assert mod.count("adjustable_budget_card = {") == vanilla.count("adjustable_budget_card = {") + 1   # + the Tavern card


def test_every_text_key_exists_and_links_only_concepts_that_exist(tool, baskets) -> None:
    from prosper_or_perish_constructor.slider_demand import NAMES

    gui = tool.slider_goods_gui(baskets)
    loc = LOC.read_text(encoding="utf-8-sig")
    defined = set(re.findall(r"(?m)^\s+(PP_SD_\w+):", loc))
    used = set(re.findall(r'"(PP_SD_\w+)"', gui))
    assert used == defined == {f"PP_SD_GOODS_{s}{more}" for s in ("COURT", "DIPLOMATIC", "CULTURAL") for more in ("", "_MARKETS")} | {
        "PP_SD_BOUGHT", *(f"PP_SD_COLUMN_{c}" for c in ("MARKET", "SHARE", "GOLD", "PRICES"))}
    # the tooltip titles are the demand objects' own names (what the market panel shows)
    titles = set(re.findall(r'"title_text" \{ text = "(\w+)" \}', gui))
    assert titles == {f"pp_sd_{b}" for b in baskets} == {f"pp_sd_{n}" for n in NAMES}
    concepts: set[str] = set()
    for root in (MOD_ROOT, _vanilla()):
        for path in (root / "main_menu/common/game_concepts").glob("*.txt"):
            text = path.read_text(encoding="utf-8-sig")
            concepts |= set(re.findall(r"(?m)^(\w+)\s*=\s*\{", text))
            for aliases in re.findall(r"alias\s*=\s*\{([^}]*)\}", text):
                concepts |= set(aliases.split())
    # A headless game logs "Failed parsing localized text" for some of these (and for hundreds of vanilla's own links,
    # [market|e] and [country|e] among them): it reads the interface before the concepts are there. A game with a window
    # logs none. A concept that does not exist fails in both, and here.
    links = set(re.findall(r"\[(\w+)\|[eE]\]", loc + gui))
    assert {"court_maintenance", "diplomatic_maintenance", "cultural_maintenance", "market", "markets", "market_prices"} <= links
    assert links <= concepts, sorted(links - concepts)
    named = "".join(path.read_text(encoding="utf-8-sig") for root in (MOD_ROOT, _vanilla())
                    for path in (root / "main_menu/localization/english").glob("**/*.yml"))
    assert not [link for link in links if f" game_concept_{link}:" not in named]
    for number, line in enumerate(loc.splitlines()[1:], 2):
        assert re.match(r'\s+[\w.]+: ".*"\s*$', line) or not line.strip(), f"{LOC.name}:{number}"
