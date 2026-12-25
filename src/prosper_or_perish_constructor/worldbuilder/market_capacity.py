"""Render the live Tavern / Victualling Yard caps; the offline planner evaluates these same scripts."""

import json
import re

from .buildings import river_size_trigger, write_river_size_triggers


# every building a text names is a link (2026-10-24)
YARD = "[ShowBuildingTypeName('victualling_yard')|e]"


def write(repo, mod_root):
    cfg = json.loads((repo / "config/victuals_logistics.json").read_text())
    write_river_size_triggers(mod_root)
    labels = {
        "BASE": "Local distribution",
        "DEVELOPMENT": "Development",
        "POPULATION": "[population|e]",
        "HARBOR": "Harbor suitability",
        "COAST": "Coastal access",
        "RIVER": "River access",
        "NAVIGABLE": "Navigable waterway",
        "DIFFICULT": "Difficult waterway",
        "MARKET": "Market centre",
        "RANK": "[location_rank|e]",
        "RGO": "Food-producing hinterland",
        "FARMLAND": "Cultivated hinterland",
        "TERRAIN": "Land transport difficulty",
        "ROADS": "Roads",
        "HARBOR_CAPACITY": "Harbor capacity",
        "THRESHOLD": "Established harbor trade",
        # Every operation of a cap that shows a breakdown needs a desc, or the tooltip shows a "missing key" line
        # (2026-10-01). No floor = yes: the engine floors max_levels to whole levels itself.
        "MINIMUM": "Minimum",
        "MAXIMUM": "Upper limit",
        "GUESTS": "Enough for everyone but the subsistence [ShowPopTypeName('peasants')|e]",
        "SITE_TAVERN": "Not a [province_capital|e]",
        "SITE_YARD": f"Not a {YARD} site, a [market_center|e] or on a great waterway",
        "INLAND_MARKET": "Inland market centre",
        "WATER_ACCESS": "River or sea access",
        "STAPLE_PORT": "Urban rights",
        "WATERWAY": "Great waterway",
        "SITE_GRANGE": f"Not a [province_capital|e], or a {YARD} site",
        "SURPLUS": "Food the province has not needed in ten years",
        "STANDING": "Levels standing",
        "YARD_LEVELS": f"Levels a {YARD} could have here",
        "STORE_SHARE": "Smaller early stores",
    }

    def add(label, value):
        return f"add = {{ desc = PP_VM_CAP_{label} value = {value} }}"

    def when(condition, label, value):
        return f"if = {{ limit = {{ {condition} }} {add(label, value)} }}"

    def clamp(op, label, value):
        return f"{op} = {{ desc = PP_VM_CAP_{label} value = {value} }}"

    def zero_unless(condition, label):
        return f"if = {{ limit = {{ {condition} }} multiply = {{ desc = PP_VM_CAP_{label} value = 0 }} }}"

    lines = [
        "# Generated from config/victuals_logistics.json. Both the planner and game use these values."
    ]
    for role, spec in ((k, cfg[k]) for k in ("tavern",)):
        body = [
            add("BASE", spec["base"]),
            add("DEVELOPMENT", f"development multiply = {spec['development']}"),
            add("POPULATION", f"population multiply = {spec['population']}"),
            add(
                "HARBOR",
                f"modifier:natural_harbor_suitability max = 3 min = 0 multiply = {spec['harbor']}",
            ),
        ]
        # Coast and waterways. Every location next to a navigation reach is coastal (river and channel banks count as
        # coast; tests/test_victuals_logistics_caps.py), so both neighbour scans only run on coasts. Navigable and
        # difficult are mutually exclusive classes.
        open_water = "any_neighbor_location = { has_variable = pp_navigation_map_state var:pp_navigation_map_state = 1 }"
        hard_water = "any_neighbor_location = { has_variable = pp_navigation_map_state var:pp_navigation_map_state = 5 }"
        body.append(
            "if = { limit = { is_coastal = yes } "
            + add("COAST", spec["coast"])
            + f" if = {{ limit = {{ {open_water} }} {add('NAVIGABLE', spec['navigable'])} }}"
            + f" else_if = {{ limit = {{ {hard_water} }} {add('DIFFICULT', spec['difficult'])} }} }}"
        )
        # A location carries at most one river level: stop at the first match. The size is read as a modifier value
        # (buildings.river_size_trigger): has_location_modifier does not see the engine's own river statics, so this row
        # was missing in game wherever the engine traced the river (EU5 1.4 start: 14 Taverns one level above max).
        for level in range(1, 6):
            keyword = "if" if level == 1 else "else_if"
            body.append(
                f"{keyword} = {{ limit = {{ {river_size_trigger(level)} }} "
                f"{add('RIVER', round(level * spec['river_per_level'], 6))} }}"
            )
        body.append(when("is_market_center = yes", "MARKET", spec["market_center"]))
        for i, (rank, n) in enumerate(spec["rank"].items()):
            # ?= : locations without a rank (unsettled) also evaluate these caps. One rank per location.
            keyword = "if" if i == 0 else "else_if"
            body.append(f"{keyword} = {{ limit = {{ location_rank ?= location_rank:{rank} }} {add('RANK', n)} }}")
        if spec["food_rgo"]:
            body.append(
                when(
                    "OR = { "
                    + " ".join("raw_material = goods:" + g for g in cfg["food_rgos"])
                    + " }",
                    "RGO",
                    spec["food_rgo"],
                )
            )
        if spec["farmland"]:
            body.append(when("vegetation = farmland", "FARMLAND", spec["farmland"]))
        for i, (terrain, n) in enumerate(cfg["terrain_penalties"].items()):
            # one topography per location
            keyword = "if" if i == 0 else "else_if"
            body.append(f"{keyword} = {{ limit = {{ topography = {terrain} }} {add('TERRAIN', n)} }}")
        # Province capitals only, whatever their rank (2026-10-04, Jan; towns and larger 2026-10-01 to 10-04), as the
        # building's potential. Elsewhere 0, so the four-yearly cull clears Taverns an old save left in non-capitals.
        # As many levels as feed the Tavern's guests, everyone but the subsistence peasants (2026-12-25, Jan: they must
        # not be feedable by the Tavern; until then all rows above and never fewer than feed the whole province), and no
        # flat upper limit (2026-12-23, Jan: Venice's 36 Taverns stood full for a century while its store ran dry). The
        # rows above count only before the province's first Stored Food refresh: the start planner and day 0.
        guests = add("GUESTS", "pp_tavern_levels_for_guests")
        body = [f"if = {{ limit = {{ province ?= {{ has_variable = pp_sf_guests }} }} {guests} }}", "else = {", *body, "}"]
        body.append(zero_unless("is_province_capital = no", "SITE_TAVERN"))
        body.append(clamp("min", "MINIMUM", 0))
        lines.append(
            f"{role}_max_level = {{\n " + "\n ".join(body) + "\n}"
        )
        lines.append(
            "# Location scope: Tavern levels whose meals cover what the province's people eat who do not live off their own\n"
            "# plots (province variable pp_sf_guests, kept by the monthly Stored Food refresh; 0 before the first one).\n"
            "pp_tavern_levels_for_guests = {\n"
            "\tvalue = 0\n"
            "\tif = {\n"
            "\t\tlimit = { province ?= { has_variable = pp_sf_guests } }\n"
            "\t\tprovince ?= { add = var:pp_sf_guests }\n"
            f"\t\tdivide = {{ value = {spec['province_food']} multiply = pp_tavern_pe_factor }}\n"
            "\t\tceiling = yes\n"
            "\t}\n"
            "}"
        )
    # The harbour Victualling Yard: harbour capacity (natural harbour + river mouth + docks and shipyards), market centre
    # and development, minus a threshold, at least `minimum` on a Yard site. An inland market centre (2026-10-03) gets a
    # small Yard: `water` levels with river or sea access, `land` without, plus development. Elsewhere 0, so the
    # four-yearly cull clears Yards an old save left outside these sites. The building-levels modifier (Staple Port 3,
    # Grand Staple Port 8, 2026-10-04) adds on top, in both branches, as vanilla's marketplace levels. No upper limit
    # since 2026-10-04 (Jan; was 10 on a Yard site, 4 at an inland market centre): a `maximum` in the config brings it back.
    y = cfg["victualling_yard"]
    levels = f"modifier:{y['building_levels_modifier']}"
    staple = when(f"{levels} > 0", "STAPLE_PORT", levels)
    # Great waterways (2026-11-26, Jan): locations on the water along the Grand Canal (pp_victualling_yard_waterway,
    # below) carry `waterway` levels on top of whatever else they are, and are a site by themselves.
    waterway = when("pp_victualling_yard_waterway = yes", "WATERWAY", y["waterway"])
    harbour = " ".join([
        add("HARBOR_CAPACITY", f"modifier:harbor_suitability multiply = {y['harbor_capacity']}"),
        when("is_market_center = yes", "MARKET", y["market_center"]),
        add("DEVELOPMENT", f"development multiply = {y['development']}"),
        add("THRESHOLD", y["threshold"]),
        clamp("min", "MINIMUM", y["minimum"]),
        *([clamp("max", "MAXIMUM", y["maximum"])] if y.get("maximum") else []),
        staple,
        waterway,
    ])
    inland_cfg = y["inland_market_center"]
    inland = " ".join([
        add("INLAND_MARKET", inland_cfg["land"]),
        when("is_coastal = yes", "WATER_ACCESS", round(inland_cfg["water"] - inland_cfg["land"], 6)),
        add("DEVELOPMENT", f"development multiply = {inland_cfg['development']}"),
        *([clamp("max", "MAXIMUM", inland_cfg["maximum"])] if inland_cfg.get("maximum") else []),
        staple,
        waterway,
    ])
    body = [
        f"if = {{ limit = {{ pp_victualling_yard_site = yes }} {harbour} }}",
        f"else_if = {{ limit = {{ is_market_center = yes }} {inland} }}",
        f"else_if = {{ limit = {{ pp_victualling_yard_waterway = yes }} {add('WATERWAY', y['waterway'])} {staple} }}",
        f"else = {{ {add('SITE_YARD', 0)} }}",
    ]
    lines.append("victualling_yard_max_level = {\n " + "\n ".join(body) + "\n}")
    # The Purveyor's Store (2026-11-30, Jan), the Yard's early tier on the same sites: `yard_share` of the Yard's whole
    # levels, at least 1 wherever the Yard holds one. The engine floors max_levels itself; the Yard's whole levels sit in
    # a helper read through `this.` (a labelled floor breaks a cap, AGENTS.md "Max-Level Tooltips").
    share = round(float(cfg["purveyors_store"]["yard_share"]), 5)
    lines.append("pp_victualling_yard_whole_levels = {\n value = victualling_yard_max_level\n floor = yes\n}")
    lines.append(
        "purveyors_store_max_level = {\n "
        + "\n ".join([
            add("YARD_LEVELS", "this.pp_victualling_yard_whole_levels"),
            clamp("multiply", "STORE_SHARE", share),
            f"if = {{ limit = {{ pp_victualling_yard_whole_levels >= 1 }} {clamp('min', 'MINIMUM', 1)} }}",
        ])
        + "\n}"
    )
    # The Grange, the Yard's overland twin at province capitals (2026-12-17, the Grange on employment): the
    # province's lowest lasting food surplus in levels (location variable pp_gr_cap, kept at the province capital by
    # scripted_effects/pp_grange_pay.txt from the first two-year sample on), at most `maximum`, never below the levels
    # standing (the surplus may fall, a standing level is never removed for it). Until 2026-12-17: base 1, roads,
    # market centre, development, which fitted no province's surplus.
    g = cfg["grange"]
    body = [
        when("has_variable = pp_gr_cap", "SURPLUS", "var:pp_gr_cap"),
        clamp("max", "MAXIMUM", g["maximum"]),
        clamp("min", "STANDING", '"location_building_level(building_type:grange)"'),
        zero_unless("OR = { is_province_capital = no pp_victualling_yard_site = yes }", "SITE_GRANGE"),
    ]
    lines.append("grange_max_level = {\n " + "\n ".join(body) + "\n}")
    path = mod_root / "in_game/common/script_values/pp_victuals_logistics.txt"
    script = "\n\n".join(lines) + "\n"
    path.write_text("\ufeff" + script, encoding="utf-8")
    # Victualling Yard sites: good harbours on the sea coast (pp_wb_coastal marks the World Builder's sea coast, river
    # ports excluded) or very good harbours anywhere, never in cold climates. The engine's harbour value includes the
    # river-mouth bonus, so a great river alone (river size 5 = +0.25) cannot pass the second tier.
    site = cfg["yard_site"]
    cold = " ".join(f"climate = {c}" for c in site["cold_climates"])
    trigger = (
        "# Generated from config/victuals_logistics.json (yard_site).\n"
        "pp_victualling_yard_site = {\n"
        "\tis_port = yes\n"
        f"\tNOR = {{ {cold} }}\n"
        "\tOR = {\n"
        f"\t\tAND = {{ has_location_modifier = pp_wb_coastal modifier:natural_harbor_suitability >= {site['sea_harbor']} }}\n"
        f"\t\tmodifier:natural_harbor_suitability >= {site['any_harbor']}\n"
        "\t}\n"
        "}\n"
        "\n"
        "# Great waterways (yard_site.waterway_geographies): a location on the water in one of these geographies holds\n"
        "# Victualling Yards whatever its harbour. Add a geography to the config list to use it elsewhere.\n"
        "pp_victualling_yard_waterway = {\n"
        "\tis_coastal = yes\n"
        "\tOR = {\n"
        + "".join(
            f"\t\tis_in_scripted_geography = scripted_geography:{name}\n" for name in site["waterway_geographies"]
        )
        + "\t}\n"
        "}\n"
    )
    trigger_path = mod_root / "in_game/common/scripted_triggers/pp_victuals_site_triggers.txt"
    trigger_path.write_text("\ufeff" + trigger, encoding="utf-8")
    loc = (
        mod_root / "main_menu/localization/english/pp_victuals_logistics_l_english.yml"
    )
    loc.write_text(
        "\ufeffl_english:\n"
        # only the rows the caps use (food_rgo/farmland 0 drop RGO/FARMLAND): an unused key is dead text
        + "\n".join(f' PP_VM_CAP_{k}: "{v}"' for k, v in labels.items() if re.search(rf"\bPP_VM_CAP_{k}\b", script))
        + "\n",
        encoding="utf-8",
    )
