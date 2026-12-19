"""Standing military orders in the objective window (tools/port_vanilla_gui.py, port_objective_groups).

Jan, 2026-12-19: sending a fleet back to a patrol meant ticking every sea zone again. The engine keeps an order
(its areas and units) when its units leave; the objective window now lists the orders of each objective type.
"""

from __future__ import annotations

import re

from test_build_location_gui import MOD_ROOT, _tool
from test_gui_blocks import _vanilla

LOC = MOD_ROOT / "main_menu/localization/english/pp_objective_orders_l_english.yml"


def _pair(rel: str) -> tuple[str, str]:
    tool = _tool()
    return tool._read(_vanilla() / tool.GUI / rel), tool._read(MOD_ROOT / tool.GUI / rel)


def test_both_files_are_fresh_ports_of_the_current_vanilla_files():
    """Hand edits go into the port functions; after a game update rerun tools/port_vanilla_gui.py."""
    tool = _tool()
    vanilla, mod = _pair(tool.OBJECTIVE_GROUPS)
    assert mod == tool.port_objective_groups(vanilla)
    vanilla, mod = _pair(tool.OBJECTIVE_GROUP)
    assert mod == tool.port_objective_group(vanilla)


def test_an_order_row_assigns_edits_and_deletes():
    tool = _tool()
    mod = _pair(tool.OBJECTIVE_GROUPS)[1]
    row = mod[mod.index("type pp_objective_order_entry"):mod.index("type pp_objective_type_orders")]
    glue = tool.ORDER_GLUE
    for call in ("AddFilterUnitsToGroup", "RemoveFilterUnitsFromGroup", "SelectObjectiveGroup",
                 "DeleteTacticalObjectiveGroup"):
        assert row.count(f"[{tool.ORDER_VIEW}.{call}({glue})]") == 1, call
    # the order's areas light up on the map while the pointer is on its row
    assert "TacticalMilitaryObjectiveGroup.SetHighlight(PdxGuiWidget.AccessSelf)" in row
    # the list shows every type with the orders below it
    assert mod.count("pp_objective_type_orders = {}") == 1 and tool.ORDER_GROUPS in mod


def test_the_order_editor_lists_the_fleets_of_a_navy_objective():
    tool = _tool()
    vanilla, mod = _pair(tool.OBJECTIVE_GROUP)
    assert "pp_objective_group_fleets" not in vanilla
    assert mod.count("type pp_objective_group_fleets = vbox {") == 1
    use = mod[mod.index("\t\t\t\tpp_objective_group_fleets = {"):]
    assert 'visible = "[MilitaryObjectiveGroupView.GetObjective.UsesNavies]"' in use[:300]
    # vanilla's transport list for army objectives is untouched
    assert mod.count("OBJECTIVE_TRANSPORT_NAVIES_TT") == vanilla.count("OBJECTIVE_TRANSPORT_NAVIES_TT") == 1


def test_every_text_exists():
    tool = _tool()
    keys = set(re.findall(r"(?m)^\s+(\w+): ", LOC.read_text(encoding="utf-8-sig")))
    assert keys == set(tool.ORDER_TEXTS)
    used = "".join(_pair(rel)[1] for rel in (tool.OBJECTIVE_GROUPS, tool.OBJECTIVE_GROUP))
    for key in tool.ORDER_TEXTS:
        assert f'"{key}"' in used, key
