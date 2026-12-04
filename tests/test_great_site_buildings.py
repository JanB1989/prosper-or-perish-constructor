"""Great Sites, the buildings (2026-12-04, Jan; great_site_buildings.py).

On the compiled mod:

- every producer bound to the raw material of its main good, a site good, may also stand on a known site of that good,
  through the core's trigger for its own age (great_sites_data.building_ages), directly or in a copy of its gate trigger;
- no other condition of a gate is lost: with the site alternatives taken out, the potential is the blueprint's and every
  trigger copy is its trigger;
- site caps exist only on the rural cap family, copy its rows and add exactly the marker's levels where the site allows
  the building;
- every tier of a line of a good with a legendary site carries the site slot in the gated pattern, on its own age;
- a second run changes nothing.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from prosper_or_perish_constructor import building_footprint as bf
from prosper_or_perish_constructor import great_site_buildings as gsb
from prosper_or_perish_constructor import great_sites_data as gsd
from prosper_or_perish_constructor import location_methods as lm
from prosper_or_perish_constructor import production_gate as pg
from prosper_or_perish_constructor import yaml_io
from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "constructor.toml"
MOD = ROOT / "mod" / "pp"
ALLOWS = re.compile(r"pp_great_site_allows_(\w+?)_age_(\d)\b")


@pytest.fixture(scope="module")
def vanilla() -> Path:
    return vanilla_root(ROOT, PROJECT)


@pytest.fixture(scope="module")
def result(vanilla: Path) -> gsb.Result:
    return gsb.apply(ROOT, PROJECT, MOD, vanilla, write=False)


@pytest.fixture(scope="module")
def owners(vanilla: Path) -> dict[str, bf.Block]:
    return bf.owner_blocks(MOD, vanilla)


@pytest.fixture(scope="module")
def triggers() -> gsb.Triggers:
    return gsb.Triggers(MOD)


@pytest.fixture(scope="module")
def blueprints() -> dict[str, dict]:
    found = {}
    for path in pg.enabled_blueprints(ROOT):
        if path.is_file():
            data = yaml_io.safe_load(path.read_text(encoding="utf-8-sig")) or {}
            key = (data.get("building") or {}).get("key")
            if key and (data["building"].get("body") or ""):
                found[key] = data
    return found


def _body(block: bf.Block) -> str:
    return bf._read(block.path)[block.open + 1: block.close]


def _potential(body: str) -> str:
    span = gsb._block(body, "location_potential")
    assert span, body[:80]
    return body[span[0] + 1: span[1]]


def _flat(text: str) -> str:
    return " ".join(re.sub(r"#[^\n]*", "", text).split())


def _variant_bodies(text: str) -> dict[str, str]:
    generated = bf._read(MOD / gsb.TRIGGERS_OUTPUT)
    return {m.group(1): m.group(2) for m in re.finditer(r"(?ms)^(pp_gs_age\d_\w+) = \{(.*?)^\}", generated)}


def test_a_second_run_changes_nothing(result: gsb.Result) -> None:
    assert not result.problems, "\n".join(result.problems)
    assert result.files_changed == 0, "the compiled mod is not as great_site_buildings.py writes it (run the pass)"


def test_the_check_sees_the_lines(result: gsb.Result) -> None:
    expected = {"iron_mine": ("iron", 1), "iron_mine_improved": ("iron", 3), "iron_mine_deep": ("iron", 4),
                "copper_mine_deep": ("copper", 5), "wheat_farm": ("wheat", 1), "sheep_farms": ("wool", 1),
                "fruit_orchard": ("fruit", 1), "clove_grove": ("cloves", 1), "pearl_fishery": ("pearls", 1)}
    assert {name: result.gated.get(name) for name in expected} == expected
    # not bound to their good's raw material: charcoal (NOT coal), bog iron (NOR iron), guilds without a potential
    assert not {"charcoal_maker", "bog_iron_smelter", "apothecary", "elephant_hunting_grounds"} & set(result.gated)


def test_every_bound_building_takes_the_site_with_its_own_age(result, owners, vanilla) -> None:
    ages = gsd.building_ages(MOD, vanilla)
    variants = _variant_bodies("")
    problems = []
    for name, (good, age) in sorted(result.gated.items()):
        assert ages.get(name, 1) == age, name
        potential = _potential(_body(owners[name]))
        seen = list(ALLOWS.findall(potential))
        names = re.findall(r"\b(pp_gs_age\d_\w+?__\w+)\s*=", potential)
        while names:
            variant = names.pop()
            assert variant.startswith(f"pp_gs_age{age}_{good}__"), (name, variant)
            seen += ALLOWS.findall(variants[variant])
            names += re.findall(r"\b(pp_gs_age\d_\w+?__\w+)\s*=", variants[variant])
        if not seen:
            problems.append(f"{name}: no site alternative")
        problems += [f"{name}: site of {g} age {a}, wanted {good} age {age}" for g, a in seen if (g, int(a)) != (good, age)]
    assert not problems, "\n".join(problems)
    assert _flat(_potential(_body(owners["iron_mine_deep"]))) == "OR = { raw_material = goods:iron pp_great_site_allows_iron_age_4 = yes }"


def test_no_other_condition_of_a_gate_is_lost(result, owners, blueprints, triggers) -> None:
    problems = []
    for name in sorted(result.gated):
        compiled = _flat(gsb.unapply(_potential(_body(owners[name]))))
        source = _flat(_potential(blueprints[name]["building"]["body"])) if name in blueprints else None
        if source is not None and compiled != source:
            problems.append(f"{name}: {compiled!r} != blueprint {source!r}")
    for variant, body in _variant_bodies("").items():
        original = variant.split("__", 1)[1]
        if _flat(gsb.unapply(body)) != _flat(triggers.bodies[original]):
            problems.append(f"{variant}: not the same conditions as {original}")
    assert not problems, "\n".join(problems)


def test_the_fruit_orchards_take_the_site_after_the_start_too(owners) -> None:
    """Their potential reads the start's precalculation of the raw-material gate (pp_fruit_orchard_eligible), so the site
    is one more alternative of its OR, with the gate's other condition."""
    potential = _flat(_potential(_body(owners["nursery_orchard"])))
    assert "AND = { is_ownable = yes pp_great_site_allows_fruit_age_3 = yes }" in potential


def test_site_caps_only_on_rural_cap_lines_and_add_the_markers_levels(result, owners) -> None:
    caps = bf._read(MOD / gsb.CAPS_OUTPUT)
    blocks = {m.group(1): m.group(2) for m in re.finditer(r"(?ms)^(\w+_site_\w+_age_\d) = \{\n(.*?)^\}", caps)}
    problems = []
    for name, cap in sorted(result.capped.items()):
        good, age = result.gated[name]
        base = gsb.base_cap(cap)
        assert gsb._RURAL_CAP.match(base), (name, cap)
        compiled = re.search(r"(?m)^[ \t]*max_levels[ \t]*=[ \t]*(\S+)", bf._depth_zero_text(_body(owners[name]))).group(1)
        if compiled != cap or cap != gsb.cap_name(base, good, age):
            problems.append(f"{name}: max_levels {compiled}, wanted {gsb.cap_name(base, good, age)}")
            continue
        rows = gsb._cap_rows(MOD, base)
        expected = gsb.render_cap(rows, base, good, age).strip().split("\n", 1)[1].rsplit("\n", 1)[0] + "\n"
        if blocks.get(cap) != expected:
            problems.append(f"{cap}: not the rows of {base} plus the site row")
        site_row = blocks.get(cap, "")[len(rows):]
        if f"value = var:{gsd.levels_variable(good)}" not in site_row or f"{gsd.allows_trigger(good, age)} = yes" not in site_row:
            problems.append(f"{cap}: the site row does not add {gsd.levels_variable(good)} where the site allows age {age}")
    assert not problems, "\n".join(problems)
    # every site cap in the mod belongs to a capped building; land, forest, fish and own caps get none
    used = {m.group(1) for path in (MOD / bf.BUILDING_TYPES_RELATIVE).glob("*.txt")
            for m in re.finditer(r"(?m)^[ \t]*max_levels[ \t]*=[ \t]*(\w+_site_\w+_age_\d)\b", bf._read(path))}
    assert used == set(result.capped.values()) == set(blocks)
    assert all(not gsb._RURAL_CAP.match(cap) for cap in result.uncapped.values())
    assert result.capped["iron_mine_deep"] == "pp_rural_building_cap_tier_2_site_iron_age_4"
    assert "olive_farm" in result.uncapped and "lumber_mill" not in result.capped


def test_every_tier_of_a_legendary_line_has_the_site_slot(result, blueprints) -> None:
    legendary = {site.good for site in gsd.load_sites(ROOT) if site.tier == gsb.LEGENDARY}
    lines = {name: ga for name, ga in result.gated.items() if ga[0] in legendary}
    assert {good for good, _ in lines.values()} == legendary - {"fur"}  # fur has no building of its own
    problems = []
    for name, (good, age) in sorted(lines.items()):
        slots, _ = pg.body_slots(blueprints[name]["building"]["body"])
        method, empty = f"pp_{name}{gsb.METHOD_SUFFIX}", f"pp_{name}{gsb.EMPTY_SUFFIX}"
        found = [i for i, slot in enumerate(slots) if method in slot.names()]
        if len(found) != 1:
            problems.append(f"{name}: {len(found)} slots with {method}")
            continue
        index = found[0]
        slot = slots[index]
        if slot.names() != [empty, method] or slot.methods[0].gated or slot.methods[0].has_output:
            problems.append(f"{name}: slot {index} is {slot.names()}, wanted the empty method and the site method")
        if index == len(slots) - 1:
            problems.append(f"{name}: the site slot is the gate slot")
        if " ".join((slot.methods[1].location_allow or "").split()) != gsb.method_gate(good, age):
            problems.append(f"{name}: gate {slot.methods[1].location_allow!r}, wanted {gsb.method_gate(good, age)!r}")
        if slot.methods[1].produced != good:
            problems.append(f"{name}: the site method makes {slot.methods[1].produced}")
    assert not problems, "\n".join(problems)
    assert set(result.methods) == set(lines)


def test_transform_and_unapply_are_exact() -> None:
    triggers = gsb.Triggers.__new__(gsb.Triggers)
    triggers.bodies = {"t_farm": "\n\tis_ownable = yes\n\tOR = { raw_material = goods:wheat climate = arid }\n",
                       "t_other": "\n\tNOT = { raw_material = goods:wheat }\n"}
    triggers._bound, triggers.variants = {}, {}
    potential = ("\n    raw_material = goods:wheat\n    NOT = { raw_material = goods:wheat }\n    t_farm = yes\n"
                 "    t_other = yes\n    raw_material = goods:iron\n")
    new, bound = gsb.transform(potential, "wheat", 3, triggers)
    assert bound
    assert "OR = { raw_material = goods:wheat pp_great_site_allows_wheat_age_3 = yes }" in new
    assert "NOT = { raw_material = goods:wheat }" in new and "t_other = yes" in new and "raw_material = goods:iron" in new
    assert "pp_gs_age3_wheat__t_farm = yes" in new and set(triggers.variants) == {"pp_gs_age3_wheat__t_farm"}
    assert "OR = { raw_material = goods:wheat pp_great_site_allows_wheat_age_3 = yes }" in triggers.variants["pp_gs_age3_wheat__t_farm"]
    assert gsb.unapply(new) == potential
    assert gsb.transform(potential, "iron", 1, triggers)[1] and not gsb.transform(potential, "copper", 1, triggers)[1]
    cap = "max_levels = pp_rural_building_cap_tier_1_site_iron_age_3\n"
    assert gsb.unapply(cap) == "max_levels = pp_rural_building_cap_tier_1\n"
    assert gsb.base_cap("rural_building_cap_site_goods_gold_age_1") == "rural_building_cap"


@pytest.mark.parametrize(
    ("gate", "sites", "expected"),
    [
        ("pp_great_site_allows_copper_age_3 = yes var:pp_site_copper >= 3", {"copper": (3, 1, 9)}, True),
        ("pp_great_site_allows_copper_age_3 = yes var:pp_site_copper >= 3", {"copper": (3, 4, 9)}, False),
        ("pp_great_site_allows_copper_age_3 = yes var:pp_site_copper >= 3", {"copper": (2, 1, 5)}, False),
        ("pp_great_site_allows_copper_age_3 = yes var:pp_site_copper >= 3", {"tin": (3, 1, 9)}, False),
        ("has_variable = pp_site_levels_copper", {"copper": (1, 1, 0)}, False),
    ],
)
def test_the_offline_gate_reads_the_known_sites(gate: str, sites: dict, expected: bool) -> None:
    assert lm.holds(gate, {"great_sites": sites}) is expected
    assert lm.allowed(gate, {}) is False  # without the site table nothing is known


def test_a_later_tier_covers_the_earlier_site_gate() -> None:
    early, late = gsb.method_gate("copper", 1), gsb.method_gate("copper", 3)
    assert lm.gate_covers(early, late) and not lm.gate_covers(late, early)
    assert not lm.gate_covers(early, gsb.method_gate("tin", 3)) and not lm.gate_covers(None, early)
