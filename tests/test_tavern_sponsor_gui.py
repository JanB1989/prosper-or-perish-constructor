"""The Tavern sponsorship card of the Economy view is one of vanilla's budget cards (tools/port_vanilla_gui.py).

Jan, 2026-12-15: the first card was loose text and buttons that did not line up with the rows around it; it is an
``adjustable_budget_card`` like the stability row now, with a months slider put together from vanilla's slider parts.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MOD_ROOT = REPO / "mod" / "pp"
LOC = MOD_ROOT / "main_menu/localization/english/pp_tavern_throughput_l_english.yml"
SCRIPTED_GUI = MOD_ROOT / "in_game/common/scripted_guis/pp_tavern_sponsor.txt"
SCRIPT_VALUES = MOD_ROOT / "in_game/common/script_values/pp_tavern_throughput.txt"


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


def test_the_economy_view_is_vanilla_plus_the_card() -> None:
    tool = _tool()
    vanilla = tool._read(_vanilla() / tool.GUI / tool.ECONOMY_VIEW)
    mod = tool._read(MOD_ROOT / tool.GUI / tool.ECONOMY_VIEW)
    assert mod == tool.port_economy_view(vanilla), "run tools/port_vanilla_gui.py"
    at = mod.index(tool.TAVERN_CARD_MARK)
    # the card is of the same type and size as vanilla's stability card, and stands right after it
    line = mod[mod.rfind("\n", 0, at) + 1:at]
    assert line.strip() == "adjustable_budget_card = {"
    card = mod[at:tool._block_end(mod, mod.rfind("{", 0, at))]
    stability = mod[mod.index("#stability investment"):at]
    for shared in ("layoutpolicy_horizontal = expanding", "size = { -1 55 }", "using = color_economy_texture"):
        assert shared in card and shared in stability
    assert "using = pp_tavern_sponsor_top" in card and "using = pp_tavern_sponsor_bottom" in card
    assert mod.index("#stability investment") < at < mod.index("#remaining maintenance settings")


def test_the_rows_are_generated_and_well_formed() -> None:
    tool = _tool()
    gui = tool._read(MOD_ROOT / tool.GUI / tool.TAVERN_SPONSOR_GUI)
    assert gui == tool.tavern_sponsor_gui(), "run tools/port_vanilla_gui.py"
    assert gui.count("{") == gui.count("}")
    for template in ("pp_tavern_sponsor_top", "pp_tavern_sponsor_bottom"):
        assert gui.count(f"template {template} {{") == 1


def test_the_slider_stands_where_vanillas_parts_stand() -> None:
    """Track between the knob's end positions, one knob per month, the lowest touching the minus button and the
    highest the plus button, as in vanilla's 110-wide economy_slider."""
    tool = _tool()
    gui = tool.tavern_sponsor_gui()
    width = tool.TAVERN_SLIDER_SIZE[0]
    button, knob = tool.TAVERN_SLIDER_BUTTON, tool.TAVERN_SLIDER_KNOB
    months = [int(m) for m in re.findall(r"visible = \"\[EqualTo_CFixedPoint\([^\n]*'\(CFixedPoint\)(\d+)'\)\]\"", gui)]
    assert months == list(range(tool.TAVERN_MONTHS_MAX + 1))
    knobs = [int(x) for x in re.findall(r"EconomySlider_Slider = \{\n\t+position = \{ (\d+) 0 \}", gui)]
    assert len(knobs) == tool.TAVERN_MONTHS_MAX + 1
    assert knobs[0] == button and knobs[-1] + knob == width - button
    assert knobs == sorted(set(knobs))                      # every month moves the knob
    highlights = [int(x) for x in re.findall(r"EconomySlider_TrackHighlight = \{\n\t+position = \{ \d+ 0 \}\n\t+size = \{ (\d+) 10 \}", gui)]
    # the highlight ends under the knob's centre
    assert highlights == [x - button for x in knobs[1:]]
    assert f"position = {{ {tool.TAVERN_TRACK_X} 0 }}\n\t\t\tsize = {{ {tool.TAVERN_TRACK_WIDTH} 10 }}" in gui
    assert tool.TAVERN_TRACK_X + tool.TAVERN_TRACK_WIDTH == width - button - knob // 2


def test_the_bottom_row_fits_the_narrow_expense_column() -> None:
    """Jan, 2026-12-15: two text buttons ran out of the card to the right. An hbox does not shrink fixed children, so
    the row's fixed widths plus room for the months text must fit the column at its narrowest."""
    tool = _tool()
    gui = tool.tavern_sponsor_gui()
    row = gui[gui.index("template pp_tavern_sponsor_bottom {"):]
    assert "button_regular" not in row
    margin = spacing = 5
    assert f"margin = {{ {margin} 0 }}" in row and f"spacing = {spacing}" in row
    months_text = 90   # "18 months" is about 70 px at the row's font
    fixed = 2 * margin + tool.TAVERN_SLIDER_SIZE[0] + spacing + months_text + spacing + tool.TAVERN_TOGGLE_SIZE[0]
    assert fixed <= tool.TAVERN_ROW_WIDTH
    assert tool.TAVERN_TOGGLE_SIZE[1] <= tool.TAVERN_SLIDER_SIZE[1]   # no taller than the slider's row
    # one button, vanilla's subsidy checkbox: left click sponsors all, right click ends all
    assert row.count("button_square_checkbox = {") == 1
    assert re.search(r"click_type = left\n\t+title = \"PP_TAVERN_SPONSOR_ALL\"", row)
    assert re.search(r"click_type = right\n\t+title = \"PP_TAVERN_SPONSOR_NONE\"", row)


def test_the_buttons_use_what_the_scripted_gui_knows() -> None:
    tool = _tool()
    gui = tool.tavern_sponsor_gui()
    script = SCRIPTED_GUI.read_text(encoding="utf-8-sig")
    used = set(re.findall(r"MakeScopeFlag\('(\w+)'\)", gui))
    known = set(re.findall(r"flag:(\w+) = \{", script))
    assert used == known == {"up", "down", "up6", "down6", "all", "none"}
    values = SCRIPT_VALUES.read_text(encoding="utf-8-sig")
    target = values[values.index("pp_tavern_country_target = {"):]
    target = target[:target.index("\n}")]
    assert f"max = {tool.TAVERN_MONTHS_MAX}" in target and "min = 0" in target


def _script(folder: str) -> str:
    return "\n".join(path.read_text(encoding="utf-8-sig")
                     for path in sorted((MOD_ROOT / "in_game/common" / folder).glob("*.txt")))


def test_the_card_shows_what_the_taverns_cost_and_building_subsidies_the_rest() -> None:
    """Jan, 2026-12-15: the card showed the country's whole subsidy bill, the same gold as Building Subsidies below it,
    and its tooltip listed every subsidised building. The card reads the Taverns' own cost, the tooltip lists the
    Taverns, and Building Subsidies shows the engine's figure less the Taverns'."""
    tool = _tool()
    rows = tool.tavern_sponsor_gui()
    view = tool._read(MOD_ROOT / tool.GUI / tool.ECONOMY_VIEW)
    assert tool.SUBSIDY_EXPENSE not in rows and "GetExpenseInfo" not in rows
    assert f"[Negate_CFixedPoint({tool.TAVERN_COST})|2+=]@expense!" in rows
    assert f"GetList('{tool.TAVERN_LIST}')" in rows
    # Building Subsidies: figure and visibility read the rest, nothing reads the whole expense any more
    assert view.count(tool.SUBSIDY_OTHER) == 2 == view.count(tool.SUBSIDY_EXPENSE)
    assert f"[{tool.SUBSIDY_OTHER}|2+=]@expense!" in view
    note = view.index('text = "PP_TAVERN_SPONSOR_OTHER"')
    assert view.count(tool.SUBSIDY_LIST) == 1 and note < view.index(tool.SUBSIDY_LIST)
    # every figure the interface reads is a script value that exists once; the list is the one the count fills
    values = _script("script_values")
    read = set(re.findall(r"ScriptValue\('(pp_tavern_\w+)'\)", rows + view))
    assert read == {"pp_tavern_country_target", "pp_tavern_sponsored_last", "pp_tavern_subsidy_last", "pp_tavern_subsidy_here",
                    "pp_tavern_refund_last"}
    for name in read | {"pp_tavern_subsidy_now"}:
        assert len(re.findall(rf"(?m)^{name} = \{{", values)) == 1, name
    effects = _script("scripted_effects")
    count = effects[effects.index("pp_tavern_sponsor_month = {"):]
    count = count[:count.index("\n}\n")]
    assert f"add_to_variable_list = {{ name = {tool.TAVERN_LIST} " in count
    assert "is_subsidized = yes" in count and "pp_tavern_subsidy_now" in count
    for variable in ("pp_tav_sub_n_last", "pp_tav_sub_g_last", "pp_tav_sub_cost"):
        assert f"name = {variable} " in count and f"var:{variable}" in values
    # the cost is the loss of the subsidised Taverns only
    now = values[values.index("pp_tavern_subsidy_now = {"):]
    now = now[:now.index("\n}")]
    for part in ("building_type = building_type:tavern", "is_subsidized = yes", "building_profit < 0", "subtract = building_profit"):
        assert part in now


def test_the_count_runs_on_the_monthly_refresh_and_on_the_buttons() -> None:
    """No pulse of its own: after the played country's monthly store refresh, and when Sponsor All Current / End All
    change the sponsorship, so the card answers a click at once. The old per-province count is gone."""
    refresh = (MOD_ROOT / "in_game/common/on_action/pp_stored_food.txt").read_text(encoding="utf-8-sig")
    body = refresh[refresh.index("pp_stored_food_player_refresh = {"):]
    body = body[:body.index("\n}\n")]
    assert "trigger = { is_ai = no }" in body
    assert body.index("pp_refresh_stored_food = yes") < body.index("pp_tavern_refund_settle = yes") < body.index(
        "pp_tavern_sponsor_month = yes")
    script = SCRIPTED_GUI.read_text(encoding="utf-8-sig")
    for flag, effect in (("all", "pp_tavern_sponsor_all"), ("none", "pp_tavern_sponsor_none")):
        assert f"flag:{flag} = {{ {effect} = yes pp_tavern_sponsor_month = yes }}" in script
    everything = _script("scripted_effects") + _script("on_action") + _script("script_values")
    assert "pp_tavern_country_month" not in everything
    assert not re.search(r"pp_tav_sub_n\b", everything)


def test_every_text_key_of_the_card_exists_and_none_is_left_over() -> None:
    tool = _tool()
    gui = tool.tavern_sponsor_gui() + tool._read(MOD_ROOT / tool.GUI / tool.ECONOMY_VIEW)
    loc = LOC.read_text(encoding="utf-8-sig")
    defined = set(re.findall(r"(?m)^\s+(PP_TAVERN_SPONSOR_\w+):", loc))
    used = set(re.findall(r'"(PP_TAVERN_SPONSOR_\w+)"', gui)) | set(re.findall(r"\$(PP_TAVERN_SPONSOR_\w+)\$", loc))
    assert used == defined


def test_the_tavern_texts_link_only_concepts_that_exist() -> None:
    """A text with a link to a concept the game does not know fails to parse as a whole: the first card's tooltip
    linked ``stored_food`` and never showed (error.log: Could not find data system function 'stored_food')."""
    concepts: set[str] = set()
    for root in (MOD_ROOT, _vanilla()):
        for path in (root / "main_menu/common/game_concepts").glob("*.txt"):
            text = path.read_text(encoding="utf-8-sig")
            concepts |= set(re.findall(r"(?m)^(\w+)\s*=\s*\{", text))
            for aliases in re.findall(r"alias\s*=\s*\{([^}]*)\}", text):
                concepts |= set(aliases.split())
    for path in (LOC, LOC.with_name("pp_tavern_fare_modifier_types_l_english.yml")):
        text = path.read_text(encoding="utf-8-sig")
        links = set(re.findall(r"\[(\w+)\|[eE]\]", text))
        assert links and links <= concepts, sorted(links - concepts)
        # a raw line break inside a text ends it there (error.log: Missing colon separator): every line is a key line
        for number, line in enumerate(text.splitlines()[1:], 2):
            assert re.match(r'\s+[\w.]+: ".*"\s*$', line) or not line.strip() or line.lstrip().startswith("#"), \
                f"{path.name}:{number}"


def test_the_refund_pays_back_what_the_bill_charges_above_the_loss() -> None:
    """Jan, 2026-12-16 (Discord, Amodii's screenshots): the game bills a sponsored Tavern for its inputs at full
    service less the revenue of what it serves, so one that serves little costs several times its loss. The country
    modifier pp_tavern_refund pays the difference back in the same monthly budget: sized for the next bill (service
    after the controller's step, victuals a month further on their last change) plus what the last refund missed.
    Building Subsidies and Other Income show without it, so the card's cost is the only Tavern figure."""
    tool = _tool()
    view = tool._read(MOD_ROOT / tool.GUI / tool.ECONOMY_VIEW)
    assert view.count(tool.OTHER_INCOME_REST) == 2 == view.count(tool.OTHER_INCOME)
    assert tool.TAVERN_REFUND in tool.SUBSIDY_OTHER
    # the two totals above the columns leave it out as well
    assert 'text = "PP_INCOME_TITLE"' in view and 'text = "PP_EXPENSE_TITLE"' in view
    assert 'text = "INCOME_TITLE"' not in view and 'text = "EXPENSE_TITLE"' not in view
    modifier = (MOD_ROOT / "in_game/common/static_modifiers/pp_tavern_throughput.txt").read_text(encoding="utf-8-sig")
    block = modifier[modifier.index("pp_tavern_refund = {"):]
    assert "category = country" in block and "monthly_gold_income = 1" in block
    effects = _script("scripted_effects")
    month = effects[effects.index("pp_tavern_sponsor_month = {"):]
    assert "add_country_modifier = { modifier = pp_tavern_refund years = -1 mode = replace size = local_var:pp_tav_next }" in month
    assert "var:pp_tav_ref_debt" in month and "pp_tavern_refund_read = yes" in month
    settle = effects[effects.index("pp_tavern_refund_settle = {"):effects.index("pp_tavern_refund_clear = {")]
    assert "add = local_var:pp_tav_now subtract = var:pp_tav_ref_given add = 100" in settle
    read = effects[effects.index("pp_tavern_refund_read = {"):effects.index("pp_tavern_refund_settle = {")]
    for part in ("building_goods_input(goods:victuals)", "building_potential_profit", "var:pp_tav_d", "var:pp_tav_pv1",
                 "var:pp_tav_pv0", "building_employed_amount", "scope:pp_tav_b.building_profit"):
        assert part in read, part
    # an AI country keeps none, and only the played country's own refresh sets one
    refresh = (MOD_ROOT / "in_game/common/on_action/pp_stored_food.txt").read_text(encoding="utf-8-sig")
    ai = refresh[refresh.index("pp_stored_food_country_refresh = {"):]
    assert "trigger = { is_ai = yes }" in ai and "pp_tavern_refund_clear = yes" in ai
    loc = LOC.read_text(encoding="utf-8-sig")
    assert "EconomyView.GetAllIncome, Negate_CFixedPoint(GetPlayer.MakeScope.ScriptValue('pp_tavern_refund_last'))" in loc
    assert "EconomyView.GetAllExpense, GetPlayer.MakeScope.ScriptValue('pp_tavern_refund_last'))" in loc
    assert "STATIC_MODIFIER_NAME_pp_tavern_refund:" in loc and "STATIC_MODIFIER_DESC_pp_tavern_refund:" in loc
