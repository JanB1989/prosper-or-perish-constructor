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
CONTRACT = {f"pp_sd_{s}_{w}" for s in ("court", "dipl", "cult") for w in ("goods", "share")} | {"pp_sd_court_variant"}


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
    assert set(rows) == carded
    for basket, goods in baskets.items():
        if basket not in carded:
            continue
        assert dict(goods) == units[basket], basket
        shares = [float(config["baskets"][basket][g]) for g, _ in goods]
        assert shares == sorted(shares, reverse=True), basket
        row = rows[basket]
        strip = row[:row.index("tooltipwidget")]
        tip = row[row.index("tooltipwidget"):]
        slider = "court" if basket.startswith("court_") else basket
        assert "icon = {" not in strip and "Multiply_float" not in strip   # no goods in the card: they are in the tooltip
        assert re.findall(r'raw_text = "([^"]*)"', strip) == [f"[{tool._sd_var(slider, 'goods')}.GetValue|2]@goods!"]
        assert re.findall(r"hbox = \{ # (\w+)", tip) == [g for g, _ in goods], basket
        for good, per_gold in goods:
            assert f"ShowGoodsName('{good}')|e]" in tip
            assert tool._sd_units(slider, per_gold) in tip
            assert tool._sd_gold(slider, float(config["baskets"][basket][good])) in tip
            assert abs(float(re.search(r"\(float\)([\d.]+)", tool._sd_units(slider, per_gold)).group(1)) - per_gold) < 1e-6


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
        if slider == "court":
            variant = COURT_VARIANTS.index(basket.removeprefix("court_")) + 1
            assert f"Var('pp_sd_court_variant').GetValue, '(CFixedPoint){variant}')" in visible
        else:
            assert "pp_sd_court_variant" not in visible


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
    from prosper_or_perish_constructor.slider_demand import NAMES

    gui = tool.slider_goods_gui(baskets)
    loc = LOC.read_text(encoding="utf-8-sig")
    defined = set(re.findall(r"(?m)^\s+(PP_SD_\w+):", loc))
    used = set(re.findall(r'"(PP_SD_\w+)"', gui))
    assert used == defined == {"PP_SD_GOODS_COURT", "PP_SD_GOODS_DIPLOMATIC", "PP_SD_GOODS_CULTURAL"}
    # the tooltip titles are the demand objects' own names (what the market panel shows)
    titles = set(re.findall(r'"title_text" \{ text = "(\w+)" \}', gui))
    carded = {b for b in baskets if tool._slider_of(b) in tool.SLIDER_GOODS_SETTING}
    assert titles == {f"pp_sd_{b}" for b in carded} and {f"pp_sd_{b}" for b in baskets} == {f"pp_sd_{n}" for n in NAMES}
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
