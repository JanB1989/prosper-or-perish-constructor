"""Write config/start_food_reference.csv: the game's food budget of a save, rebuilt term by term, per region.

The start food model (worldbuilder/start_simulation.py budgets, start_food_terms.py) must reproduce the game. This
tool rebuilds what the game eats and makes from a save's pops, buildings, running methods and modifiers with the mod's
own files (worldbuilder/start_food_reference.py ``rebuild``), and the build compares its budgets with the table
(artifacts/data/worldbuilder/food_simulation/start_food_vs_game.csv, tests/test_start_food_reference.py).

The reference in the repo came from run bb34ce62 on the ZERO-RGO build (save of 1342.4.1, five years in; copies in
pp_workspace/demand_study/saves/, not committed), reconciled in
pp_workspace/demand_study/start_food_reconciliation.md. On branch 0.11 (normal RGOs) the class mix differs (the
laborers keep the RGO's room), so there the comparison of classes and balance is indicative only; the consumption
modifiers per person and the subsistence per jobless worker do not depend on the RGO mode.

The free-land and overpopulation scales need each location's arable land: the build's start_placement.csv (run the
build of the line the save comes from first).

Two references (2026-12-04, second round): the settled state from run bb34ce62's 1342 save (config/start_food_reference.csv)
and the day-0 terms from run 14f33d06's month-1 save (config/start_food_reference_day0.csv, --day0; its balance carries
the tiny-RGO laborer trim that ran on its own date, so only the terms per person compare). The save engine's
country_government table (privileges, law policies) and location_state.winter feed the rebuild.

    uv run python tools/start_food_reference.py --save ../pp_workspace/demand_study/saves/bb34ce62_1342_04_01.eu5
    uv run python tools/start_food_reference.py --day0 --save ../pp_workspace/demand_study/saves/SP_Observer_1337_05_02_14f33d06-4769-43fe-9ce8-06b786e54444.eu5
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--save", required=True, help="the save (path or name, as eu5q takes it)")
    parser.add_argument("--out", default=None, help="target csv (default config/start_food_reference.csv)")
    parser.add_argument("--day0", action="store_true", help="write the day-0 reference (config/start_food_reference_day0.csv)")
    args = parser.parse_args()

    from prosper_or_perish_constructor import start_technology as st
    from prosper_or_perish_constructor.worldbuilder import start_food_reference as sfr
    from prosper_or_perish_constructor.worldbuilder import start_food_terms as sft
    from prosper_or_perish_constructor.worldbuilder import start_placement as sp
    from prosper_or_perish_constructor.worldbuilder.contract import load_config
    from prosper_or_perish_constructor.worldbuilder.stage import vanilla_root
    from prosper_or_perish_constructor.worldbuilder.start_food_model_v2 import FoodModelConfig
    from prosper_or_perish_constructor.worldbuilder.start_rules import Rules

    project = REPO / "constructor.toml"
    mod_root = REPO / "mod" / "pp"
    vr = vanilla_root(REPO, project)
    rules = Rules(REPO, project)
    terms = sft.load_terms(rules, buildings=rules.buildings, mod_root=mod_root)
    table = REPO / sp.TABLE_RELATIVE_PATH
    with table.open(encoding="utf-8") as handle:
        capacity = {r["location_tag"]: float(r["capacity_people"] or 0.0) for r in csv.DictReader(handle)}
    cfg = load_config(REPO, project)
    model = FoodModelConfig.from_raw((cfg.raw.get("start") or {}).get("food_model"))
    rows = sfr.rebuild(
        args.save, rules=rules, rates=sp.load_pop_food_consumption(vr, mod_root), terms=terms, capacity_people=capacity,
        peasant_food_base=sp.load_peasant_food_base(mod_root), peasant_food_advances=sp.load_peasant_food_advances(mod_root),
        tribal_share_food=float(model.tribal_share_food), objects=sft.object_lines(vr, mod_root),
        countries=st.country_blocks(vr, mod_root))
    out = Path(args.out) if args.out else REPO / (sfr.REFERENCE_DAY0 if args.day0 else sfr.REFERENCE)
    sfr.write_reference(rows, out, Path(args.save).name)
    for r in rows:
        base = r["base"] or 1.0
        print(f"{r['region']:10s} base {r['base']:9.0f}  eats {r['eats']:9.0f}  makes {r['makes']:9.0f}  "
              f"structural {100 * r['structural'] / base:+6.1f} %  rebuilt {100 * (r['makes'] - r['eats']) / base:+6.1f} %  "
              f"residual {100 * r['closure_residual'] / base:+5.1f} %")
    print(f"{out.relative_to(REPO) if out.is_relative_to(REPO) else out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
