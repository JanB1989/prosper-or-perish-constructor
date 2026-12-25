"""Overused arable land (2026-12-25, Jan: no endless stacks of subsistence peasants; the start stays as it is).

The engine applies the static modifier ``overpopulation`` at strength = people / capacity - 1. It works on food and on
leaving, never on births: a fed people always grows."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from prosper_or_perish_constructor.worldbuilder import buildings as b
from prosper_or_perish_constructor.worldbuilder import migration as mig
from prosper_or_perish_constructor.worldbuilder.contract import load_config

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod/pp"
TIERS = {"irrigated_fields": ("double_cropped_fields", "garden_fields"), "paddy_water_control": ("winter_cropped_paddies", "double_rice_paddies")}


def _overpopulation() -> dict[str, str]:
    text = (MOD / "main_menu/common/static_modifiers/pp_capacity_pressure_effects.txt").read_text(encoding="utf-8-sig")
    block = text.split("TRY_REPLACE:overpopulation = {")[1].split("\n}")[0]
    return dict(re.findall(r"(?m)^\t(\w+) = ([\w.+-]+)", block))


def test_overused_land_feeds_fewer_and_lets_them_leave():
    lines = _overpopulation()
    assert float(lines["local_peasants_food_consumption"]) == 0.5
    assert float(lines["local_migration_attraction"]) == mig.DYNAMIC_TERMS["overpopulation"] == -10
    assert lines["local_peasants_migration_allowed"] == "yes"
    assert float(lines["local_pp_tavern_sales_output_modifier"]) == -0.25


def test_no_brake_on_births():
    """Growth comes from food alone (Jan's fixed rule)."""
    lines = _overpopulation()
    assert lines["cap_maximum_population_growth_at_zero"] == "no"
    assert not [k for k in lines if "population_growth" in k and k != "cap_maximum_population_growth_at_zero"]


def test_a_town_short_of_hands_still_draws_people_on_moderately_overused_land():
    """4,000 open jobs outweigh the overused land up to about 60 % over it."""
    jobs = mig.surplus_jobs_scale(10.0, 6.0)
    assert mig.dynamic_attraction(starving=False, pop_k=150, capacity_k=100, surplus_jobs=jobs) > 0
    assert mig.dynamic_attraction(starving=False, pop_k=150, capacity_k=100) < 0
    assert mig.dynamic_attraction(starving=False, pop_k=250, capacity_k=100, surplus_jobs=jobs) < 0


def test_wet_land_tiers_upgrade_in_order_and_open_in_the_free_trees():
    cfg = load_config(ROOT, ROOT / "constructor.toml")
    advances = (MOD / "in_game/common/advances/pp_age_farming_advances.txt").read_text(encoding="utf-8-sig")
    unlocks = {m[1]: set(re.findall(r"unlock_building = (\w+)", m[2])) for m in re.finditer(r"(?ms)^(\w+) = \{(.*?)^\}", advances)}
    free = tomllib.loads((ROOT / "config/institution_trees.toml").read_text(encoding="utf-8"))["free_economy"]
    for step, advance in enumerate(("pp_green_manuring_advance", "pp_agricultural_manuals_advance")):
        assert unlocks[advance] == {tiers[step] for tiers in TIERS.values()} and advance in free
    for base, (second, third) in TIERS.items():
        assert b.lower_tiers(cfg, third) == [second, base]
        for key, land, previous in ((second, 20, base), (third, 30, second)):
            text = (ROOT / f"blueprints/accepted/buildings/{key}.yml").read_text(encoding="utf-8")
            assert f"obsolete = {previous}\n" in text and f"local_population_capacity = {land}\n" in text
            assert f"max_levels = pp_wb_cap_{key}\n" in text and "employment_size = 0\n" in text


def test_citizens_leave_a_crowded_city_no_faster_than_its_landless():
    """Attraction is one number for a whole place, so the class's own migration factor decides who goes first."""
    text = (MOD / "in_game/common/pop_types/pp_pop_adjustments.txt").read_text(encoding="utf-8-sig")
    factor = {}
    for name in ("burghers", "peasants"):
        block = re.search(rf"(?ms)^(?:\w+:)?{name} = \{{(.*?)^\}}", text).group(1)
        factor[name] = float(re.findall(r"(?m)^\tmigration_factor = ([\d.]+)", block)[-1])
        assert factor[name] == mig.MIGRATION_FACTOR[name]
    assert factor["burghers"] <= factor["peasants"]
