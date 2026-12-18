"""The goods the court, diplomatic and cultural sliders buy, shown in their cards in the Economy view
(tools/port_vanilla_gui.py, slider_goods_gui; branch slider-demand, Jan 2026-12-17: "really clean in the UI in the
budget"; later that day: no goods list under the slider, one thing to hover). Each card's header carries the goods gold
of the month; its tooltip lists the basket.

The figures are generated from config/slider_demand.toml at the game's default prices, so a basket or price change that
is not ported fails here.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MOD_ROOT = REPO / "mod" / "pp"
LOC = MOD_ROOT / "main_menu/localization/english/pp_slider_goods_l_english.yml"
CONTRACT = ({f"pp_sd_{s}_{w}" for s in ("court", "dipl", "cult") for w in ("goods", "share", "variant")}
            | {"pp_sd_court_reg_goods", "pp_sd_court_rel_goods", "pp_sd_court_rel"})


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


def test_every_basket_shows_its_goods_at_the_demand_objects_numbers(tool, baskets) -> None:
    """Units a month per gold of goods = share / the game's default price: the numbers slider_demand.py gives its demand
    objects. The card shows the goods gold alone, the tooltip every good."""
    from prosper_or_perish_constructor import slider_demand

    config = slider_demand.load_config(REPO)
    units, _ = slider_demand.basket_units(config, slider_demand.engine_prices(REPO, REPO / "constructor.toml"))
    assert set(baskets) == set(slider_demand.basket_names(config))
    rows = _rows(tool.slider_goods_gui(baskets))
    carded = {b for b in baskets if tool._slider_of(b) in tool.SLIDER_GOODS_SETTING}   # stability has no budget card
    assert set(rows) == {b for b in carded if not tool._is_religion(b)}
    mixed = tool.slider_goods_shares()
    for basket, goods in baskets.items():
        if basket not in carded or tool._is_religion(basket):
            continue
        assert dict(goods) == units[basket], basket
        shares = [mixed[basket][g] for g, _ in goods]
        assert shares == sorted(shares, reverse=True), basket
        row = rows[basket]
        strip = row[:row.index("tooltipwidget")]
        tip = row[row.index("tooltipwidget"):]
        slider = tool._slider_of(basket)
        what = tool._basket_gold(slider)
        assert "icon = {" not in strip and "Multiply_float" not in strip   # no goods in the card: they are in the tooltip
        assert re.findall(r'raw_text = "([^"]*)"', strip) == [f"[{tool._sd_var(slider, 'goods')}.GetValue|2]@goods!"]
        assert re.findall(r"hbox = \{ # (\w+)", tip) == [g for g, _ in goods], basket
        for good, per_gold in goods:
            assert f"ShowGoodsName('{good}')|e]" in tip
            assert tool._sd_units(slider, per_gold, what) in tip
            assert tool._sd_gold(slider, mixed[basket][good], what) in tip
            assert abs(float(re.search(r"\(float\)([\d.]+)", tool._sd_units(slider, per_gold)).group(1)) - per_gold) < 1e-6


def test_the_icons_exist(tool, baskets) -> None:
    roots = (MOD_ROOT / "main_menu", _vanilla() / "main_menu")
    for goods in baskets.values():
        for good, _ in goods:
            assert any((root / tool.goods_icon(good)).is_file() for root in roots), good


def test_each_figure_stands_in_its_own_card_only_while_goods_are_bought(tool, baskets) -> None:
    """A figure stands in its slider's card while the country buys goods on it and its capital's sub-continent buys
    that basket (pp_sd_<slider>_variant numbers the slider's baskets in config order)."""
    from prosper_or_perish_constructor import slider_demand

    config = slider_demand.load_config(REPO)
    rows = _rows(tool.slider_goods_gui(baskets))
    for basket, row in rows.items():
        slider = tool._slider_of(basket)
        visible = re.search(r'visible = "(\[[^"]*\])"', row).group(1)
        assert visible.startswith(f"[And({tool.SLIDER_GOODS_SETTING[slider]}, ")
        assert f"GreaterThan_CFixedPoint({tool._sd_var(slider, 'goods')}.GetValue, '(CFixedPoint)0')" in visible
        names = slider_demand.slider_baskets(config, slider)
        index = names.index(basket) + 1
        assert f"Var('pp_sd_{slider_demand.SHORT[slider]}_variant').GetValue, '(CFixedPoint){index}')" in visible


def test_the_court_tooltip_shows_the_religion_basket_of_the_country(tool, baskets) -> None:
    """The religion sections live once, in their own template, which every court row uses (and no other row); each
    section shows its basket while the country's religion group buys it, at the religion share of the goods gold."""
    from prosper_or_perish_constructor import slider_demand

    config = slider_demand.load_config(REPO)
    religions = slider_demand.religion_baskets(config)
    assert religions and religions == [b for b in baskets if tool._is_religion(b)]
    mixed = tool.slider_goods_shares()
    gui = tool.slider_goods_gui(baskets)
    for basket, row in _rows(gui).items():
        assert (f"using = {tool.SLIDER_GOODS_RELIGION_TEMPLATE}" in row) == (tool._slider_of(basket) == "court"), basket
    template = gui[gui.index(f"template {tool.SLIDER_GOODS_RELIGION_TEMPLATE} {{"):]
    assert re.findall(r"(?m)^\tvbox = \{ # (\w+)\n", template) == religions
    for index, basket in enumerate(religions, start=1):
        section = template[template.index(f"vbox = {{ # {basket}\n"):]
        section = section[:tool._block_end(section, section.index("{"))]
        assert f'visible = "{tool.slider_religion_visible(index)}"' in section
        assert re.findall(r"hbox = \{ # (\w+)", section) == [g for g, _ in baskets[basket]]
        for good, per_gold in baskets[basket]:
            assert tool._sd_units("court", per_gold, "rel_goods") in section
            assert tool._sd_gold("court", mixed[basket][good], "rel_goods") in section


def test_the_interface_reads_only_the_passs_variables(tool, baskets) -> None:
    """Plain country variables only (a visible widget evaluates every frame): no script value, no list."""
    gui = tool.slider_goods_gui(baskets) + LOC.read_text(encoding="utf-8-sig")
    assert set(re.findall(r"Var\('(\w+)'\)", gui)) == CONTRACT
    assert "ScriptValue(" not in gui and "GetList(" not in gui and "datamodel" not in gui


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
    from prosper_or_perish_constructor import slider_demand

    gui = tool.slider_goods_gui(baskets)
    loc = LOC.read_text(encoding="utf-8-sig")
    defined = set(re.findall(r"(?m)^\s+(PP_SD_\w+):", loc))
    used = set(re.findall(r'"(PP_SD_\w+)"', gui))
    assert used == defined == {"PP_SD_GOODS_COURT", "PP_SD_GOODS_COURT_RELIGION", "PP_SD_GOODS_DIPLOMATIC", "PP_SD_GOODS_CULTURAL"}
    # the tooltip titles are the demand objects' own names (what the market panel shows)
    titles = set(re.findall(r'"title_text" \{ text = "(\w+)" \}', gui))
    rows = {b for b in baskets if tool._slider_of(b) in tool.SLIDER_GOODS_SETTING and not tool._is_religion(b)}
    assert titles == {f"pp_sd_{b}" for b in rows}
    names = (MOD_ROOT / slider_demand.LOCALIZATION).read_text(encoding="utf-8-sig")
    assert set(re.findall(r"(?m)^ (pp_sd_\w+):", names)) == {f"pp_sd_{b}" for b in baskets}
    concepts: set[str] = set()
    for root in (MOD_ROOT, _vanilla()):
        for path in (root / "main_menu/common/game_concepts").glob("*.txt"):
            text = path.read_text(encoding="utf-8-sig")
            concepts |= set(re.findall(r"(?m)^(\w+)\s*=\s*\{", text))
            for aliases in re.findall(r"alias\s*=\s*\{([^}]*)\}", text):
                concepts |= set(aliases.split())
    links = set(re.findall(r"\[(\w+)\|[eE]\]", loc + gui))
    assert links and links <= concepts, sorted(links - concepts)
    for number, line in enumerate(loc.splitlines()[1:], 2):
        assert re.match(r'\s+[\w.]+: ".*"\s*$', line) or not line.strip(), f"{LOC.name}:{number}"
