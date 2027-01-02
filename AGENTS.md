# Prosper or Perish Constructor

## Repository Workflow

- Use `uv run ppc --help` as the canonical command index before running project workflows.
- Prefer `uv run ppc test`, `uv run ppc inspect`, `uv run ppc analyze`, and `uv run ppc blueprint ...` over raw `eu5-orchestrator` commands unless debugging the wrapper itself.
- Use parser/evaluator commands for game-data and blueprint questions instead of text-searching generated mod files.
- Treat `uv run ppc sync --yes` as a live deploy action. Do not run it unless the user explicitly asks to mirror into the live Paradox mod folder.
- The constructor output mod root is `mod/pp` under this repo, shown from Windows as `\\wsl$\Ubuntu\home\jan\development\ProsperOrPerishConstructor\mod\pp`.
- The repo folder `mod/pp` is short on purpose: every tracked path stays inside the Windows path budget and plain ASCII (`tools/check_path_lengths.py`, `tools/check_repo_files.py`, pre-commit, and `.github/workflows/windows-paths.yml` on real Windows; no exceptions). The live Paradox folder keeps its full name through `[deploy] target`.
- `uv run ppc sync --yes` first makes sure that repo-local output mod root is built/current, then copies that output to the configured live Paradox mod folder. Work either edits files directly in this repo-local output root, or edits source/config/blueprints that compile into that output root before sync copies it onward.
- Do not look for or use a nested `Constructor/mod/...` path in this checkout; the repo-local compiled mod path is `mod/...`.
- The sync reruns the World Builder start setup (70-100 s) only when one of its inputs changed. Its mod inputs are the
  traced list `WORLDBUILDER_MOD_INPUTS` in `cli.py` (folders it lists, files it opens by name); edits elsewhere in the
  mod (advances, on_actions, area preferences, AI scripts, localization) skip it. When the stage starts reading another
  mod file, add it there; `uv run python tools/trace_worldbuilder_inputs.py` measures the reads and exits 1 on a miss
  (run it in a throwaway worktree: the stage rewrites mod files; code that never writes into the mod, like the start
  investment report, goes in its `NOT_STAGE_INPUT_READERS`).
  In the trigger and script value folders a definition counts only when the stage can evaluate it (`_DefinitionReach`):
  a name its inputs, the vanilla folders it evaluates (`WB_VANILLA_EVALUATED_FOLDERS`: buildings, static modifiers,
  ranks, goods, pop types, location classes, prices ...) or a definition they reach mention. An override of any other
  vanilla name (institution spread, AI, events) counts by its name only, so editing its body skips the start setup
  (2026-12-03: an institution spread edit reran it, 119 s). A stage that starts evaluating another vanilla folder adds it there.
- Machine-local paths and deploy targets belong in ignored `constructor.local.toml`.
- Keep game-install paths in tracked config/examples, not in conversation memory. `constructor.load_order.toml` accepts Windows paths such as `C:\Games\steamapps\common\Europa Universalis V`; parser tooling resolves those to `/mnt/c/...` under WSL/Linux.
- Keep constructor mod roots relative to the repo where possible so the checkout can live on another native WSL/Linux path.
- Do not run project tooling from an old Windows-mounted checkout. If a mounted checkout exists, treat it as quarantined; copy specific files only when recovering data. Targeted read-only checks against the configured EU5 install are allowed.

## Generated Outputs

- Generated parquet, graph, report, and blueprint outputs are reproducible artifacts.
- Commit reusable config, accepted blueprints, scripts, docs, tests, and repo skills.
- Avoid reverting existing dirty mod or generated files unless the user explicitly requests it.

## Production Gate

- The AI's "too low profit margin" check reads one margin per building: that of the last production method it looks at
  that has an output (slots in file order, methods in listed order; `docs/ai_building_rulebook.md` 2.4i).
- Every enabled blueprint with a producing unique method names that method with a top-level `gate_method:` key. Its slot
  is the last `unique_production_methods` block and the method is listed last. The rest is ordered by importance:
  base slots first, the slots that follow the province store last (Province Food: Provisioning, Serve; the Grange's
  Surplus Sales), other slots and methods by output value,
  output-less methods first in their slot.
- `uv run ppc gate apply` flags unflagged blueprints by that rule and rewrites the order (slot labels,
  `production_method_slots` and `# slot N` comments follow). `uv run ppc gate check` must report 0 unflagged, 0 out of
  order, 0 legs to write, 0 problems; `ppc build` prints it and `tests/test_production_gate.py` enforces it. The crop
  farm generator renders the same order. Methods never move between slots.
- Gate leg (2026-09-30): every building with a market main good (base method's good, else its most valuable output;
  never a floor-pinned dummy or storage-leg good) gets a last slot "Market" with one method `pp_<building>_market_sales`
  that makes a little of that good for `offset`, at margin 1.0 (`[production_gate.leg]`). A one-method slot is always
  read, so the gate follows the main good's price whatever is researched or in the market. `ppc gate apply` writes and
  updates the leg (body block, slot list, localization, evaluation allow rules); the labour pass skips it. Buildings
  without a market good, gates on a store-following good (the Grange's Surplus Sales, the Tavern's Common Table: 0.1 offset -> 0.852 Province Food, so it passes 1.05 up to ~6 stored
  months whatever victuals cost, 2026-10-04),
  buildings that sell only for `offset` (the Cookshop line) get none. No good carries `ai_rgo_expansion_priority` > 0
  (`pp_goods_adjustments.txt` sets vanilla's seven to 0: five on 2026-10-09, iron and lumber on 2026-10-31 after three
  days back at vanilla's 0.025; a test guards it): an output good with it skips the margin check, so masons and
  quarries were built against the price. Every producer, iron and lumber included, passes the profit-margin gate. Never gate on a method that
  buys the building's own main good (inverts the AI's price response), except a token amount:
- Crop farms (farm v3, 2026-10-02): Provision takes a token of the crop (`crop_provision_input_gold` in
  `[building_scaling]`) and makes a fixed Province Food amount per level, so it is the farm's gate (margin about 13.5 at
  base prices since 2026-11-28, 15 before, open at any realistic crop price) and the farms have no Market leg. The AI's price response is the
  farm's `ai_construct_weight` (`[general.ai_construct_weight]` in `config/crop_farms.toml`: slope x ((1 + local crop
  output modifier - the store curve's crop line `pp_stored_food_staple_line`) x market price / default price - 1) /
  (owner monthly income + offset); EU5 1.4 adds it raw at the end of the build score, after the gate). Fisheries,
  orchards and forest villages keep the buy-back Provision and their Market leg.
- Farm trade-off (2026-10-03, Jan; see Store Lever): tiers 2-3 run their cultivation at half throughput
  (`tier_cultivation_throughput`, goods in and out, on top of [age_food]) and make 55 % of their food per level at 12
  stored months as Province Food (`tier_province_food_share`, `provisioning.crop_food_split`; the total stays the
  age's flat food + the plain Provision); Rotational Farmsteads and Model Farms give +0.05 `global_<good>_output_modifier`
  of every crop farm good (`crop_farm_output`). `tests/test_crop_farms.py` pins the promise: at 0-12 stored months no
  crop farm loses money (so none lays off workers) on land 0 in a -0.5 harvest or on land -0.10 in a -0.4 harvest.
  Workers are laid off whenever profit at full staffing is negative unless the AI subsidises; `can_close` /
  `ai_forbid_shutdown` do not stop that.

## Labour Yards 2026-11-28

- Why (Jan: "It should not be the case that at floor price the labour yard makes money ... They should not make a profit
  at base price and should make a profit once the price increases a little bit. And there need to be tests for this";
  "I still want it behind an advance to stop the initial build-up"). Run 2ae8dd7a: labour was never short. The good's
  own base production (3.0 per 1,000 idle peasants) made 564k a month against 5.2k demanded in 1342, no market had
  demand above production in any snapshot, and the price sat at its floor (0.21 of default) from 1342 on. Yet Daywork
  Yards (Hiring Fairs) went from 230 levels in 1342 to 2,280 in 1402 (Porters' Halls 3 -> 378) at falling profit (0.73
  -> 0.21 gold a level a month) and staffing (100 -> 74 %): their recipes broke even at 2.2-2.5 gold with inputs at
  default prices, but the inputs stood at 0.3-0.5 of default (break-even 0.8-1.0), and the Market leg (margin 1.06 at
  labour's base price, which is its floor) passed the AI's 1.05 gate at the floor. `ppc labour check` skips methods
  that make labour, so nothing saw it. The setup places no labour yard (the 230 levels were built in 1337-42, while
  the start price of 5 gold fell to the floor).
- Retune: every method whose output is `manual_labor` breaks even at labour 1.5 gold (0.30 of its default price) with
  its inputs at their settled market prices (`start_market_stock.csv` x the default price). Inputs kept, outputs set:
  Hiring Fair harvest gangs 1.45 -> 0.928, ditch gangs 1.45 -> 0.804, ox teams 1.5 -> 0.781; Porters' Hall sack
  porters 2.85 -> 1.94, labour exchange 4 -> 3.37, carters 4.1 -> 3.45; Slave Gang Barracks provision grounds 2.5 ->
  2.718 (it broke even at 1.63), salt fish 2.75 -> 2.396, grain rations 2.85 -> 2.684. The Market leg's margin for
  labour is 0.67 (`[production_gate.leg] margin_by_good`; the leg is 0.015 offset -> 0.01 labour), so the AI's gate
  opens at 1.57 gold (0.31 of default). At
  the floor every method makes 0.67 of its cost, so even a +45 % output bonus does not pay there. The same break-even
  everywhere keeps the order of the yards: profit per level = output x (price - 1.5), and the dearer Porters' Hall makes
  two to four times the Hiring Fair's labour per level.
- Rule and test: `[production_labour.producers]` (break_even_share 0.30, open_share 0.32) and
  `tests/test_labour_producers.py`, which finds every labour-making method in the compiled mod: profit <= 0 and margin
  below the AI threshold at the floor, profit > 0 at open_share, break-even at the configured share (to the output
  rounding), every Market leg below the threshold at the floor and at or above it at open_share. A new labour producer
  is covered without editing the test; a good without a settled price fails it by name.
- Advance Day Labour (`pp_day_labour`, rural_daywork_yard blueprint): unlocks all three yards (the age-3 Labour
  Exchange method gate stays). Second age (Jan: a short research time, because the AI researches one advance at a
  time and a dear one blocks everything else; labour was short nowhere before 1452, and the retune already stops the
  yards at the floor), general, under Renaissance Urbanisation (towns grow, hands are hired for wages; one of the
  general second-age advances most countries reach), normal cost (25 x 1.15 = 28.75 points while the second age is
  current, about 2.4 years at research 1.0; 19.55 once it is past), `ai_weight` 40. Nobody starts in the second age,
  so the starting technology ladder does not list it and no start building depends on it (the setup places no labour
  yard). Expected from when Renaissance Urbanisation reached half of each start group's land in run 2ae8dd7a
  (snapshots every 10 years), plus two to three years and the AI's pick: groups 8-9 about 1425-1435, group 7 about
  1415-1425, group 6 about 1435-1445, groups 2-5 about 1555. Earlier the same day it was a first-age advance under
  Peasant Connections at ladder level 10 (cost 0.5, then 6.0). The Construction Plan builds through
  `location_and_owner_can_build`, which reads the unlock.
  Icon: the Hiring Fair art at 256 px (`main_menu/gfx/interface/advance/pp_day_labour.dds`). Not tested in game.

## Labour Thresholds 2026-12-01

Jan: peasant buildings carry labour sized to a threshold, so they turn unprofitable and let their people go at
set labour prices, step by step; a market where labour got dear recovers because its farms fire people. First
shot, not tested in game, no run.

- **Hired Hands slot** (`labour_threshold.py`, `[labour_threshold]`, finalize step of `ppc build` / `ppc sync`,
  `tests/test_labour_threshold.py`): every peasant building with a goods output (45: the 32 crop and cattle farm
  tiers, villages, orchards, sheep farms, ...) gets one more one-method slot `pp_<building>_hired_hands`: labour
  in, `offset` out (labour x the neutral price 1.15). At 1.15 the slot nets nothing; above it the building loses
  labour x the difference. Labour per level = the building's median profit per level in run 884e49e6 / (its
  group's leave price - 1.15): groups tier0 1.8, tier1 2.1, tier2 2.5, tier3 3.0, base 1.9, upgrade 2.3. Wheat
  farm 0.338 labour, model farm 0.254. A building above the median profit leaves later, one below it earlier. The
  slot is written before the last slot, so the AI's margin gate still reads the gate method.
- **Why `offset` pays:** labour and `offset` both start a game at 5 and fall to their floor 1 at the same monthly
  rate, so the slot is neutral through the start (a test keeps their default prices equal).
- **Common good** `base_production` 3.0 -> 2.0 (`pp_goods_manual_labor.txt`). Labour's default price stays 5: it
  sets the floor every recipe is balanced on.
- **Hiring Fair** employs 250 peasants a level (750): a level took 750 idle peasants and their common labour out
  of the market, more than it made.
- **Engine facts behind the sizing**: the common good is
  `base_production` x the market's idle peasants and no modifier scales it; a market's stock has one ceiling for
  every good, set by the market centre, does not decay, and counts a third of itself as supply in the price, so
  in a busy market the labour price mostly reads that stock against labour use; the AI stops building producers of
  a good at 90 % of the ceiling, so labour yards are only built where the stock is drawn down.
- **Model** (`pp_workspace/labour_study/threshold_model.py`, static, run 884e49e6, no AI response): world labour
  price 1.05 -> 1.19 in 1342, 1.29 -> 1.44 in 1837; labour used 5.1k -> 13.0k and 50k -> 69k units; peasant
  building levels out 3.5 % in 1342, 4-5 % later, concentrated (Cologne 1502: 749 of 2,122 levels, price 1.85);
  other buildings' labour out about 2 %; yards needed in 4-6 markets from 1702 (about 200 units). Lower leave
  prices (1.5 for tier0) at 3.0 put 9 % out; these leave prices at 1.0 put 11 % out and yards in 13 markets.
- **Watch:** farms laid off in the first years of a new game; food in the tight markets (a laid-off farm makes
  no Province Food); the AI still builds farms where labour is dear (the gate does not read the slot).

## Small Food Steps 2026-12-02

Jan, after run 294cb0f1 (victuals supply about 85 % of demand from the first year, stocks cover it for decades,
then markets like Cologne run dry): several very small steps. Not tested in game, no run. These numbers replace
the ones for the same things elsewhere in this file.

- **Abundant land** (`abundant_free_land`, under 10 % of capacity and under 10,000 people) gives 1.5 food a month
  at full strength (1.0); the peasant food relief stays -30 %.
- **Purveyor's Store** makes 0.45 victuals a level (0.375) from 1.679 staples (1.399; salt beef 1.12 livestock):
  0.6 x the Yard's victuals at the Yard's staples per victual. Its levels stay three quarters of the Yard's.
- **RGO base cut on the location** (same day): `global_raw_material_output = -0.75` left the country base values;
  every `pp_rgo_bonus_<good>` (hand-authored `pp_rgo_static_bonuses.txt`, 53 goods, every raw material covered)
  carries `local_raw_material_output = -0.75` instead. The engine adds country and location values and the good's
  output modifier in one sum, so nothing changes for the other goods and the location shows one line. Colonial
  nations' +0.75 stays on the subject type.
- **Glutted staples cut at the RGO:** wheat, millet, livestock -0.95, legumes, maize -1.00, rice -1.05 (0.20 / 0.25 /
  0.30 more). Run 294cb0f1, 1342: the seven shipped staples are made 11.7k a month, 58 % by RGOs, used 6.3k; the
  spare (47 %) is about 80 % of the RGOs' output; it falls to 5 % by 1502 by itself. Expected with these cuts: RGO
  staple output -36 / -45 / -55 % where serfdom gives its +0.10, spare at the start about 22-40 % by good (a 10-15 %
  spare would need about twice the cut, which puts RGOs at zero in countries without the serfdom bonus). Fish is
  untouched (90 % used).
- **A second, deeper step was taken back the same day** (wheat -1.35, millet -1.60, livestock -1.20, legumes -1.40,
  maize -1.35, rice -1.60, sized for 12-15 % spare; Jan: no RGO may stand at zero). RGO output is the RGO's
  workers x 1 x (1 + the modifiers), so a cut takes its own size off every RGO, and the RGOs differ: in run
  e547a156 after the first cut the markets' staple RGOs make 0.07-0.12 per 1,000 workers at the low end (5 % of
  workers), 0.5-0.7 in the middle and up to 1.7. The deeper cuts would have put 21 % of wheat RGO workers at
  zero, 45 % of millet, 30 % of legumes, 26 % of rice, 35 % of maize, 6 % of livestock
  (`pp_workspace/labour_study/rgo_floor.py`). An additive cut cannot remove the glut without switching RGOs off;
  the first-step values stand. Measured effect of the first step: staple RGO output about -25 %, spare 50 %
  (was 57 %), prices still on the floor.
- **Development gives raw material output** (same day, Jan): `development` static modifier
  `local_raw_material_output = 0.0025` per point (+0.25 at 100). The average RGO worker sits at 19 development in
  1342 and 28 in 1672 (Cologne 21 -> 45): about +6 % RGO output world-wide, +8 % in Cologne late. It gives back
  part of the staple cut in developed places (+0.05 to +0.11 on a wheat RGO left at about 0.21 per 1,000 workers).
- **Purveyor's Store levels** = the Yard's whole levels on the same site (`yard_share` 1.0, was 0.75), so every Store
  level has a Yard level to become.
- **Start stock by hand until a calibration:** `start_market_stock.csv` settled prices of the six cut staples
  0.35-0.45 (0.23-0.36) and their RGO factors scaled; `ppc start-stock calibrate` needs a day-0 save and a run.
- **Labour yards:** three recipes buy the cut staples, so their outputs moved to keep the 1.35 break-even (Carters
  2.338, Ox Teams 1.097, Grain Rations 3.091).
- Measured in that run: victuals come 51 % from idle peasants, 23 % from Stores and 25 % from Granges in 1342;
  Yards make 52 % and Granges 38 % by 1672. A working Grange turns 24 Province Food into 0.7 victuals; only about
  30 % of Grange levels work, because provinces sit on the packing line (stores 22 / 18 / 13 / 10 months at
  victuals under 2.0 / 2.0-2.5 / 2.5-3.0 / above 3.0). Food per person rises 38 % from 1342 to 1672 (Cologne 57 %)
  as peasants promote. Scripts: `pp_workspace/labour_study/` (`victuals_sources.py`, `grange_effect.py`,
  `food_by_class.py`).

## Farm Tiers 2026-11-28

- What (Jan, 2026-11-28; not tested in game): the crop farm tiers 0-3 (all eight chains, cattle included) take more
  hands per level and make less per level; the arable tiers also take less land, so the same land holds more levels
  and more peasant jobs. Per level, tiers 0 / 1 / 2 / 3: land 5 / 4 / 3 / 2 thousand people (cattle 2 on every tier),
  workers 1.25 / 1.5 / 1.75 / 2.0 thousand peasants (tier 3 was 1.0 laborers, 0.8 after the employment cut; tiers 1-2
  were 1.25 / 1.0), everything the tier makes and uses x 1 / 0.64 / 0.5 / 0.49 (`tier_output_scale` in
  `config/crop_farms.toml`: every method, goods in and out, the flat food and the Provisioning, on top of `[age_food]`
  and `tier_cultivation_throughput`; `[age_food]` stays as it is for the other farming buildings). That is about
  2.9 / 3.3 / 5.1 / 6.9 food and a profit of 0.80 / 1.02 / 1.63 / 2.13 a level at default prices with Province Food
  at 0.5 (was 2.9 / 5.2 / 10.2 / 14.1 and 0.80 / 1.59 / 3.26 / 4.35); per 1,000 of land 0.58 / 0.84 / 1.71 / 3.44
  food (a subsistence peasant makes 1.40 on his 1,000), so tiers 0-1 take more land for their food than subsistence
  and tiers 2-3 less. Jan's first set, 0.8 / 0.5 / 0.4, breaks "an upgrade is never worse per level"
  (`tests/test_upgrade_not_worse.py`, Province Food at 0.10 there): farmsteads out-earn the rotations, legume Model
  Farms make less than legume rotations (which buy no legumes). 0.64 / 0.5 / 0.49 is the passing set closest to it; a
  larger Province Food share (0.8 / 0.9) would let 0.8 / 0.5 / 0.46 pass but moves every staple good's store curve
  factor (`tests/test_staple_foods.py`).
- Why: an upgrade made 3.5-4.8x the food of tier 0 with 20-36 % fewer workers, so upgrades filled the stores, crops
  fell to a third to a half of default and the farm weight went negative (59-86 % of farm locations with free land and
  idle peasants, run 2ae8dd7a). Western Europe 1652-1837: +1.3k new crop levels, 7k+ upgrades, peasants +49 M, farm
  jobs +1 M. Subsistence is the labour price (a farm worker makes 1.6-2.5x a subsistence peasant on tiers 1-3 now,
  3-12.6x before). Replay model (`pp_workspace/growth_replay`, on Jan's first set): the change bites after about 1600;
  world 989 M in 1837 without and 1,036 M with literate peasants, against a 1,029 M baseline.
- Start (new game): only tier 0 is placed, so the start barely moves: crop farm levels 15,857 -> 15,774, Cookshops
  2,338 -> 2,291 (the sheep's food), validator world +2.39 -> +2.42 % in 96 months, 12 collapsing pools as before.
- Land per tier: `[worldbuilder.farm_land]` classes `arable_tier1..3` (land 4 / 3 / 2) list the arable tiers 1-3;
  `tier_land_class` in `config/crop_farms.toml` names them (the generator checks both agree). One upgrade line may take
  different land per level (`scripts/generate_rural_capacity_values.py`): a tier's max counts the free land in its own
  land per level plus its own and its lower tiers' standing levels one for one (an upgrade converts one level), and
  the land a conversion frees shows as free land afterwards; the "other farms under construction" helper is one per
  land in such a line. The land bars read every farm's own land (`arable_land_bar.py`); the start places only tier 0.
- Level counters: `local_pp_farm_levels` = 1 per standing level on every tier (2026-11-28, Jan: "It should be based
  on how many farms are built, not counting farmland. It's a reward for building farms."; cb5b8481 had 1 / 0.8 / 0.6 /
  0.4 by land for a few hours). Readers: the Cookshop / Public Kitchen cap (`food_level_counts.py` sums counter x
  level: province farm levels / 5), the kitchens' AI weight by province farms (same sum), the farms' spread term (-4
  per farm level in the location), the Construction Plan's maker list and the vanilla `farming_village` replacement
  (presence only). Effect: on arable land a tier 3 location holds 2.5x the levels of tier 0 (land 2 against 5), so a
  fully upgraded arable province can reach up to 2.5x the kitchen cap from its farms (cattle land is 2 on every tier:
  no change there); the farm spread term pushes 2.5x harder against an upgraded location. The start places only tier 0,
  so the start model does not move.
- Every land farm that makes food makes at least 0.2 a level more than its workers did as subsistence peasants
  (`tests/test_land_farm_food.py`, reads `SUBSISTENCE_AGRICULTURE`; workers of any class count, food = flat food + each
  slot's largest Province Food output; land farms without food, horses, elephants, plantations, are left out): sheep
  farms flat food 0.225 -> 1.09, hurdled sheepcotes 0 -> 0.66, camel herders 0.225 -> 0.73, camel stud none -> 0.73
  (they netted -0.66 / -0.45 / -0.30 / -0.53 at subsistence 1.40).
- New, upgraded and game-start buildings take in every slot the best allowed method whose inputs are in the market, else
  the allowed method with the largest output, else the slot's first method (EU5 1.4.9, tested in game 2026-11-22; an
  upgrade picks every slot again). The order still decides that fallback.
- Rural producers next to a town (`docs/ai_building_rulebook.md` 2.5b): a rural-capable building (`rural_settlement = yes`)
  that can make any good a town-only building also makes gets no AI levels at rural locations with a town in the province
  once the evaluating country has both (for most goods from day 1), whatever the weight or price. Every method counts, so
  check a new method's good first. `tests/test_rural_town_goods.py` fails on a pair not listed in
  `[rural_town_goods.allowed]` (`constructor.toml`) and on a listed pair that no longer holds. To open a pair, list the
  town maker in `[rural_town_goods] opened` and give it `rural_settlement = yes` and a `location_potential` that refuses
  rural settlements (2026-12-22: the logistics offices and the makers of dyes, leather, wine, saltpeter, medicaments,
  incense and silk).

## Staple Sites by Tier (2026-12-01, Jan; not tested in game)

- What: the staple food lines may be built on more locations as they are upgraded. Every tier keeps the sites of the
  tier below it and adds more ("the same set of locations plus more"); the first tier of every line keeps its rule, so
  the start placement (first tiers only) does not move. No new buildings or advances: each stage opens with the tier's
  existing advance. Lines: wheat, rice, millet, legumes, olives, cattle, potato (crop farm tiers), fruit (orchards),
  wool (sheep). Maize has no stage (its first-tier rule already covers every staged site; the study's staging was a
  country gate, which would narrow Old World maize). Fish, wild game and camels are out of scope.
- Sites per stage: the study `pp_workspace/staple_sites/` (map page; specs per good). Crop tiers: `[[crops.sites]]`
  in `config/crop_farms.toml` (tier, rule, description sentence); orchard and sheep tiers: `[[site_lines]]` there,
  their blueprints OR the triggers by hand and carry the sentence. Each stage renders `pp_<building>_new_sites`
  (`pp_crop_farm_triggers.txt`); a tier's `location_potential` is an OR of the first tier's rule and the new-sites
  triggers of every tier up to it. Later stages may stand on non-farm raw materials (lumber, fur, fish ...) where the
  spec says so (Jan: "yeah"); rice and olive stages keep the farmable raw-material gate, as their specs do.
- Rules: an `obsolete` successor is checked against its own rule and the old tier is refused country-wide once the
  successor is researched, so a tier may be wider, never narrower. Site rules name only what never changes (climate,
  vegetation, topography, soil modifier, river, coast, lake, raw material, region / continent); owner conditions go in
  `allow`. `tests/test_staple_sites.py` proves every tier a superset of the one below it (structurally: the OR keeps
  every disjunct of the lower tier), checks the keys a site rule may test, that the first tiers did not move and that a
  wider tier's description says where it can now be built; `tests/test_building_upgrade_chains.py` accepts a chain
  whose upgrade only adds `pp_*_new_sites` to the first rule.
- Consumers: the Construction Plan builds through `location_and_owner_can_build` (engine), the farm caps read only
  land and levels, the start planner and simulation read the first tiers' rules; none needed a change.
- Locations each tier adds (locations table of the study, 1342 people): wheat +747 / +824 / +887; rice +451 / +269 /
  +308; millet +786 / +1,121 / +1,221; legumes +1,575 / +2,399 / +2,240; olives +83 / +84 / +49; cattle +2,917 /
  +3,787 / +3,249; potato +68 (Andean puna, farmstead) and +1,926 (subpolar, model farm); orchards +4,002 / +3,458;
  sheep +875 / +2,645.
- Skipped or simplified: wool's Merino stage (it needed a second gate the line does not have); potato's regional
  stages for non-natives (they relax the country gate, `country_potential` stays as it was) and its "everywhere it
  grows" stage on Potato Cultivation (only its new part, subpolar land outside tundra, went to the model farm, same
  age).

## Own Farm on Farm Land (2026-12-25; one full game)

- Rule: on a farm raw material the basic farm must be the land's own; on any other raw material (lumber, ores, fish,
  beeswax, wine ...) every basic farm its site rule allows. Upgrades keep their sites, so other crops reach farm land
  with the first upgrade.
- Data: `[own_land]` in `config/crop_farms.toml`: the 27 farm raw materials (beeswax and wine left out on purpose) and
  the 12 basic buildings that needed a condition. `ppc crop-farms --write` renders `pp_exclusive_farm_rgo` and one
  `pp_farm_land_for_<good>` per building; the building asks for it beside its site rule (fruit orchard: outside the OR,
  for every branch). Never put it into a shared site trigger (`pp_<crop>_farm_location_potential`,
  `pp_pasture_friendly_location_potential` ...): the upgrades read those.
- Resource Sites: the great-sites pass gives each basic farm its age-1 copy, so a known site opens its good's farm on
  other farm land.
- The other 15 basic farms already ask for their raw material or a Resource Site; vineyard, royal forest and slave
  plantations are unchanged.
- The World Builder reads the condition as it is (`start_rules.Rules.test`), no code change.
- Checked with every trigger expanded: of 648 buildings only the 12 have another rule than before.
- Start farms (2026-12-30): placed by the World Builder stage under the rule. Basic farm levels 24,664 -> 23,021 (cattle
  5,509 -> 4,886, millet 2,534 -> 1,920, legumes 2,432 -> 2,087, wheat 5,159 -> 5,009, rice 2,127 -> 2,351), flat food
  of all start buildings -4.1 % (France -7.9 %, Italy -7.5 %, deserts -7.4 %). Levels on another farm's raw material
  6,238 -> 19, all on Resource Sites open at the start. 28 rows of `07_cities_and_buildings.txt` go: 25 Chinese
  orchards, Kilwa's three fiber farms. River topup 947 -> 870 levels (rice 157 -> 64).
- Start market stock rewritten by the same build: 23,348 -> 23,691 units.
- The settled food model against the 1342 reference falls from -7.1 to -7.9 points world-wide; MENA (-8.6 -> -10.0,
  bound -9.5) and Other (-8.0 -> -8.7, bound -8.0) leave `SETTLED_BOUNDS`, so
  `test_model_balance_at_the_games_class_mix_stays_near_the_game` fails. The reference save (run 3cabaf2a) was played
  with the old start farms. Bounds not moved.
- Played for one full headless game (1337-1836) next to plain 0.11. One game per version, no noise twins. This rule at
  52b787b9c (on 59bde361e), plain at d788e88a5; 59bde361e differs from that only in comments and one method name.
  Both games were played before 635e1a605 and 8178652f1, which change crop events and the farm unlock.
  - Food balance in 1342, % of the food eaten, plain -> this rule: W Europe -10.9 -> -10.5, E Europe -14.5 -> -15.5,
    MENA -3.9 -> -2.8, South Asia 12.2 -> 16.0, East Asia -1.9 -> -1.6, SE Asia -5.0 -> -3.2, Other -11.9 -> -12.7,
    world -2.0 -> -0.5.
  - Food made in the world, 1338 / 1342 / 1362: 100.3 / 103.5 / 94.4 % of plain.
  - Orchards in 1602, upgrades included: 14,474 -> 7,695 levels, on other farm land 10,088 -> 366. Fruit price 0.58 ->
    0.69 of base. The Nursery and Pomological Orchard keep all their sites.
  - Speed: 200.7 -> 206.2 min.
- Tests: `tests/test_own_farm_land.py`.

## Legacy Methods

- An upgrade never takes a recipe away (2026-10-04, Jan). Vanilla's manufacturing lines (guild -> workshop ->
  manufactory -> mill/factory, `obsolete` chains) drop the older tiers' recipes, and once the next tier is researched
  the engine refuses new copies of the old one ("There is no need to build a X when we can build a Y"), so an economy
  built on the old inputs could not grow. Every tier of a line in `[legacy_methods.lines]` keeps the recipes of the
  tiers below it as `pp_<building>_legacy_<origin method>` (`legacy_methods.py`).
- Recipe = a method's goods set (labour aside). Walking up a line slot by slot (slots matched by shared goods), a
  recipe is carried unless the tier has an own method needing a subset of its goods and no other advance; same goods
  merge, a carried recipe dominated by a cheaper one (fewer goods, no other advance, share at least as high) is
  dropped. Share = origin value / the origin slot's best own method, x `decay` (0.75) per tier moved up. Output = share x
  the slot's best own method (the reference), inputs = the origin's goods and labour scaled to the reference's margin,
  category / debug_max_profit from the reference, icon from the origin, unlock advances carried
  (`TRY_INJECT:<advance>`), name = vanilla's name of the origin + "(Old Ways)".
- The labour pass skips legacy methods (their labour is the origin's); the gate pass lists them after the building's
  own methods (`method_key`), so no new building starts on an old recipe. `uv run ppc legacy apply|check` must report
  0 blueprints to write and 0 problems (`ppc build` prints it; `tests/test_legacy_methods.py` also checks that no
  upgrade loses a recipe). Order after editing recipes: `ppc labour apply`, `ppc legacy apply`, `ppc logistics apply`,
  `ppc gate apply`.
- The cannon foundry/factory, firearms manufactory/factory and fine cloth mill run their line's two slots (barrels and
  ammunition, weaving and dyeing; the combined vanilla method split by goods cost, tin and lead restored); the leather
  line keeps tar in every tier (`labour.keep_goods: [tar]`: goods the labour pass never drops).

## Location-Gated Methods (2026-11-22, Jan)

- A unique method may carry `location_allow = { <trigger> }` (location scope): it runs only where the trigger holds. The
  game applies it when a building is created (new, upgrade, game start: setup buildings in a gate location start on the
  gated method), when the AI values a building, when the player picks a method and when the AI's method switch moves
  one; a running building is never checked again. So gate only on what never changes: soil
  (`has_location_modifier = pp_wb_soil_<soil>`), climate, vegetation and topography (World Builder classes by their own
  keys, e.g. `ha1300_veg_mixed_forest`), `has_river`, `is_coastal`. The lumber mills' Forest Elephants gate on the
  market's elephants, which can change: a mill keeps the method after its market loses them.
- Pattern (`tests/test_location_gated_methods.py`): the gated method has a slot of its own, an ungated empty method (no
  goods, no output) first, the gated method second, nothing else, one gate per slot. Never the Market leg, never alone
  in a slot (a one-method slot runs without any check), never beside ungated producers (the AI's switch picks one
  favourite per country, building type, market and slot whatever the gate; in game a gated method in a shared slot
  froze every Clay Pit outside its gate). Every `obsolete` successor carries a method with the same gate.
- Add-on rule (2026-11-22, Jan: a special method must be a bit better than the empty choice, which stays selectable;
  `tests/test_location_gated_methods.py` enforces it at base prices, `production_gate.load_prices`):
  - Size: the gated method adds 8-16 % of the building's output value per level, the other slots on their most
    profitable ungated method (Market leg included); near the top where its good is short or tight in the runs, about
    10 % where it is balanced. That is the size of the +0.10 attribute output modifiers of the same day.
  - Always better: its own output / input is at least 1.2 with `manual_labor` at 1.8, so the building with it beats
    the empty choice at the labour price the game sees (buildings leave a losing method only slowly). Labour-only
    methods (`base` class, labour 20 % of output) return 2.78 there.
  - It is rated by this rule, not by the whole-building throughput, margin or base-output bands of `ppc blueprint
    evaluate`; its `evaluation` allow rules say so in one wording. Gates on the market (the lumber mills' Forest
    Elephants) are price switches, not add-ons, and stay outside the rule.
  - To give a method more or less: labour-only methods scale `output` (the labour pass sets labour); methods with
    goods scale every amount by one factor (margin and labour share stay; output alone would move the margin).
- Text: a single failed condition is named in the method's tooltip, an `OR` only says the requirements are not met, so
  the method's `_desc` says where it works (links, no numbers). Slot names are positional (`<building>_slot_<n>`):
  `ppc gate apply` renumbers the blueprint's labels with the slots; the test wants a name for every slot.
- `set_production_method` ignores the gate and the building stays on the method: the compiled mod calls it nowhere (the
  test keeps it so); a script that ever needs it tests the gate itself.
- Passes and calculators (`location_methods.py`): the gate pass never makes a gated slot a base slot, never gates on a
  gated method and leaves it out of the main good (the slot sorts among the ordinary slots by value, so a small add-on
  comes first); labour tags them like any method (labour-only ones take `base`); tier prices and the Old Ways pass leave
  them out; the start market stock counts them only where the gate holds (World Builder attributes, the start markets'
  goods); the Construction Plan's business estimate wraps the method's profit in its gate and its market limit leaves it
  out; `tests/test_upgrade_not_worse.py` compares an upgrade outside every gate and inside each gate.
- The methods (2026-11-22, not tested in game; per level, % = share of the building's output value): Peat Cutting
  (peat soil; Charcoal Clamp labour 0.04 -> coal 0.10, 16 %; Charcoal Retort 0.056 -> 0.14, 15 %; coal tight from
  1502), Sun Pans (Coastal Saltern, arid, hot semi-arid or mediterranean climate, labour 0.05 -> salt 0.05, 15 %; salt
  short from 1602), Fulling Mill (Rural Clothmaker, a river through hills, mountains or valleys, wool 0.021 + lumber
  0.003 + labour 0.017 -> cloth 0.036, 10-13 %, tagged `craft_medieval`: the wheel does the pounding), Forest Glass
  (Rural Glassmaker, forest, mixed forest or woods, sand 0.018 + lumber 0.006 + labour 0.01 -> glass 0.015, 10 %). Building
  gates on soil and vegetation never change, so they sit in `location_potential`: the Clay Pit and Clay Washmill also
  stand on clay soil, the three bog iron tiers also on peat soil and swamp.

## Manufacturing Tiers, Specialization Rights, Trade Buildings (2026-10-06, Jan)

- Goal: production centres of institution countries out-produce old workshops and export; countries without the
  institutions stay with small guilds and sell raw goods. Applied by hand-run one-off edits (no pass), tagged in every
  touched body as `manufacturing tiers 2026-10-06` / `trade buildings 2026-10-06`.
- The 16 refined end-good lines of `[legacy_methods.lines]` (all but dyes, paper, saltpeter, wine) plus the jewelry
  guild, the rural cloth and glass makers: tier by max-level script value (guild-type = 1, `workshop_max_level` = 2,
  `manufactory_max_level` = 3, `mills_max_level` = 4). Own methods (not legacy, not Market Sales) scaled goods in and
  out: tier 1 x0.7, tier 2 x1.3 with margin +0.05, tier 3 x1.7 +0.10, tier 4 x2.0 +0.12 (default prices, labour 1).
  Workers per level (after the employment cut): tier 2 x1.15 (0.287), tier 3 x1.3 (0.325 burghers, 1.04 laborers),
  tier 4 x1.45 (1.16); these sizes are written directly, so the cut skips them. The stack malus
  (-0.005 tier 1 / -0.0025 tier 2 per level) is gone since 2026-12-04: "Level Scaling" owns that line. The market village and the tatara
  craft methods: x0.7 only. The steel mill (a mill without a line) got the tier-4 numbers by hand on 2026-10-15
  (Jan: steel too weak): 4 -> 8.946 steel, iron/coal 3.44 -> 6.88, workers 1.16; no counter, malus or upgrade weight.
  Its Market leg runs at margin 1.06 (`[production_gate.leg] margin_by_good`): nothing demands steel until some exists, so
  the price sat at base and the 1.0 leg never opened (no steel mill in the 9 full runs since 2026-10-10).
- Every line building counts its standing levels in `raw_modifier local_pp_<good>_line_levels` (modifier types
  `pp_manufacturing_line_modifier_types.txt`). The paper line stays outside the tiers but has the counter for its
  right (2026-11-18). Tiers 2+ have `ai_construct_weight` 200 / (owner income + 10) where the
  predecessor stands (the engine scores a replacement with AI_UPGRADE_BUILDING_UTILITY 0.001).
- Specialization town rights (`town_rights/pp_specialization_town_rights.txt`): per good a charter (3 line levels, output
  +0.15, efficiency -0.05) that upgrades to the rights (unlocked by the Printing Press advance, 8 levels for
  cloth / leather / pottery / glass / jewelry / books / paper, 5 for the other lines; output +0.35, efficiency -0.05; a rights type needs an unlocking advance, else the engine never grants its charter); one
  specialization right per town (`pp_one_specialization_tt`). The AI values only the output line against the town's own
  production, so it takes a right where that line dominates. The 18 vanilla bundled royal rights and charters are
  `REPLACE`d with `potential = { always = no }`. Each rights block stands before its charter: `upgrades_to` reads only
  a right that is already loaded (a forward reference fails at load and the charter never upgrades; fixed 2026-10-15,
  `tests/test_town_rights_order.py`). Both tiers count WHOLE standing line levels (2026-11-11): `allow` compares the
  generated `pp_location_<good>_line_levels` (finalize pass `line_level_counts.py`, `location_building_level` of every
  building carrying the line's `local_pp_<good>_line_levels` counter) with the named thresholds in
  `script_values/pp_specialization_town_rights_values.txt` (tooltip `<right>_line_tt` shows them). The raw_modifier
  counter itself is scaled by input fulfilment (0 without inputs): gated on it, a quarter of the towns with 3+ line
  levels could take neither tier. `tests/test_town_rights_reachable.py` checks every town right: upgrade targets exist
  and have an unlocking advance, unlock keys resolve, conditions name only existing keys and never read a scaled counter.
- Iron right "Hammer Privileges" (`pp_iron_rights`, 2026-10-15, Jan; not tested in game): one right, no charter, no
  potential, no unlocking advance (nothing upgrades into it; an empty unlock list = unlocked from the start). Iron output
  +0.5, production efficiency -0.075. Only where the town works iron itself (`allow`: iron RGO, or a bog iron smelter of
  any tier with a level), because the line acts only on the town's own iron and the AI values it only against that. It
  is one of the specialization rights (in every `pp_one_specialization_tt` list; a test checks the lists name each
  other). Vanilla Bergslag Privileges (mining RGOs incl. iron) stays unchanged: a Bergslag town cannot take the iron
  right, but vanilla Bergslag does not check for it (one way, like every PP right); mining charter and the Bergregal
  rights may stack with it in a city with two slots. Icon: `assets/town_right_drawings/goods/iron.py` (blast
  furnace, pick and hammer; rights frame only, `LINES` in `render.py`).
- Plans are no town rights since 2026-11-21 (Jan; the plan rights `pp_plan_<plan>` of 2026-11-19..20, their file,
  text and icons are gone): a plan is a location marker, and a planned town gets its good's real charter and rights
  from the Construction Plan while the setting is on ("Location Plans" below). EU5 logs every pair of rights that share
  a colour: keep the rights' colours distinct.
- Trade buildings: no institution gates. Rule (Jan, 2026-10-19): a building an advance unlocks never needs an
  institution on top; once researched, it can be built (`tests/test_trade_building_gates.py` checks every loaded
  building type, vanilla and mod, scripted triggers included). The Printing Press / Global Trade gates of 2026-10-06 on
  merchants' quarters, trading hub, customs house, grand marketplace, stock exchange, commerce centre, clearing house
  and entrepot left researched buildings unbuildable for up to an age and are gone (2026-10-18/19). Merchant capacity per
  level: merchants' quarters 1.8 (+20 %), grand marketplace 3 (+50 %), commerce centre 7.2 (+80 %), added to vanilla's
  line; their AI weight is 200 where the predecessor stands + 100 at the market centre, / (owner income + 10).
- Also: `rural_building_cap` development term 0.15 -> 0.25 (mines, quarries, rural works); decentralization
  `global_production_efficiency` -0.05 -> -0.07. Not tested in game.

## Merchant Houses (2026-11-24, Jan)

- The Trade Office, Fondaco and Hanseatic Kontor are merchant houses: few, big, expensive steps instead of many small
  levels (Jan's Venice game: 500 Trade Office levels in 75 foreign towns, 16 towns in the Pest market). `REPLACE:` copies
  of vanilla in their blueprints (`blueprints/accepted/buildings/{trade_office,fondaco,hanseatic_kontor}.yml`, numbers
  in the body, vanilla's value in each comment); port them on game updates (vanilla pins).
- Sites (`allow`, never `location_potential`): `pp_merchant_house_site` (`scripted_triggers/pp_merchant_house_triggers.txt`,
  hand-written) = market centre, megalopolis, or a port with `natural_harbor_suitability` >= 0.75 (vanilla's deep-bay
  step: about 170 ports of the 1337 map outside market centres, 51 of them towns or cities); town rank or more. All three
  need `market = { in_trade_range_of = scope:actor }`; the Fondaco lost the `fondaco_rights` relation and its naval range
  (the AI never asks for the right). A house gives its owner a merchant in that market, which the engine counts as an
  origin of the trade range, so chains grow market by market.
- `need_good_relation = yes` (the engine refuses a foreign building without the flag, error.log 2026-11-24, so every
  step needs the host's opinion of 100; Jan's wish of a first step without good relations is open). Relations and steps in `allow`: no war, no
  rivalry either way; the first step needs the host's opinion of the builder >= 0, every further step >= 100. The
  builder's own levels (`location_building_level = { building_type owner = scope:actor value }`) gate step 2 on
  `trade_range_advance_age_3`, step 3 on `chartered_companies`, step 4 on a merchant republic (Fondaco: Italian).
  `max_levels = 4`.
- The Hansa grows by its own buildings (2026-11-25, Jan; not tested in game): the Kontor has no advance gates. Every
  Kontor step gives its owner 0.1 `pp_hanseatic_kontor_steps` (`foreign_country_modifier`, which the engine scales by
  level and goods access); two steps are always open, the third needs 1 (ten steps kept), the fourth 2 (twenty), in
  `allow`, so a network that shrinks never takes a standing step. The Hanseatic Shipwright Guild gives its owner 0.5
  `pp_merchant_houses` per level (1 until it got up to five levels, see "Hansa Military Buildings") and the Hanseatic
  Town Hall 2 (an INJECT blueprint), added to `pp_merchant_house_cap`. The Hansa's limit at the start is about 11
  houses (reach of a landless trade body about 8, two guild levels 1, the Town Hall 2) and it holds 4. Modifier types and icons: `pp_hansa_modifier_types.txt`, `pp_hansa_modifier_icons.txt`
  (hand-written); texts in `pp_merchant_houses_l_english.yml`. Members add nothing yet.
- Strength per step = 10 vanilla levels of power and 8 of capacity (capacity / power: Trade Office 4.8 / 2, Fondaco
  1.6 / 10, Kontor 2 / 10; capacity was 6 / 2 / 2.5 until 2026-11-25, Jan: the houses gave too much capacity; maritime
  presence x5; upkeep goods x3.5 in renamed unique methods `pp_<building>_...`, x10 until 2026-11-25: dear to build,
  cheap to keep, Jan; at x10 the Hansa's 16 start steps cost 27 gold a month on an income of 15 and it went bankrupt
  in 1358, run 5023bdba; since 2026-11-27 the Kontor alone keeps 2.5 levels of upkeep and 2.3 capacity, about 9 vanilla
  levels, see "Hansa Survival"), `market_center_modifier` +50 % capacity
  and power; employment = created pop 0.25 (the most a burgher building may employ after the cut,
  `tests/test_building_scaling.py`). Host gains in `modifier`: institution growth, max literacy,
  `local_merchant_capacity_modifier`, migration attraction (Fondaco literacy and institutions, Kontor merchant capacity and
  migration, Trade Office a small mix).
- Who builds (later on 2026-11-24, Jan: a nation that is not trade focused must not jump in with gold; in run 5023bdba
  countries with at most 3 locations held 449 of 682 houses in 1837, and nothing was built before 1450), all in the
  `scope:actor` block of `allow` (never `location_potential` or `country_potential`, so no standing house is removed):
  - never a landless bank or trading house (vanilla `country_type = building`, tooltip `pp_merchant_house_builder_tt`) for
    the Trade Office and Fondaco. The Kontor has no such line: its only builder, the Hanseatic merchant federation (HSA),
    is a building country in vanilla (setup `type = building`, the reform requires it).
  - a new house (no level of ours at the site yet): no other house of ours, any of the three types, in a location of
    the same market (`any_owned_foreign_building_location` with `market = root.market` and the scripted trigger
    `pp_merchant_house_of_actor`), and fewer houses than `pp_merchant_house_cap` = 1 + 7 x raw trade reach (see "Trade
    Reach": 1 house without any trade focus, 8 for a full trade nation; count `pp_merchant_houses_held` over
    `every_owned_foreign_building`). Houses above the cap stay; further steps of a standing house stay open.
- Price (later on 2026-11-24, Jan): own keys `pp_<building>_price` 820 (the blueprint) -> 1600 gold
  (`zz_pp_building_price_stockpile.txt`, x1.5 x1.30); `increase_per_level_cost` 2.0 after `[building_scaling]` x0.75 (the
  blueprint holds 2.6667), so steps cost 1600 / 4800 / 8000 / 11200 before the goods factor and efficiencies (first
  version: 3170 / 6340 / 9510 / 12680).
- AI: the engine values them by merchant capacity only; `ai_construct_weight` (root = location, `scope:builder` = builder,
  `scope:owner` = host) = (50 + 50 market centre + 100 no merchant of ours in the market + traded value x 0.1 up to 100 +
  100 merchant republic) / (builder income + 10), the merchant line's scale.
- Game start (`start_simulation.merchant_house_rows`, `[worldbuilder.start.merchant_houses]`, later on 2026-11-24): the
  config lists the whole start (`houses`, "TAG:building:location:step"); every vanilla house row is replaced. A listed
  house off its site (rank and allow as the setup audit reads them, without the World Builder river) fails the build;
  the test checks one house per owner and market (`config/start_markets.txt`), no building country except
  `landless_builders` (HSA), step 1 and step 2 only in a market centre. 33 houses, 39 steps (vanilla 85 rows / 122
  levels, first version 43 / 50): Venice 7 (Constantinople and Alexandria at 2), Genoa 6 (Caffa at 2), Aragon 5, Granada
  2, the Hansa 4 (London, Bruges, Novgorod at 2, Bergen; its member cities lost their vanilla Kontors), Hormuz 3 (Cambay,
  Calicut, Quanzhou), Pisa, Ragusa, the Mamluks (Karimi merchants in Aden), Rasulid Yemen (Calicut), Yuan China
  (Temasek), Kilwa (Sofala) 1 each. Every builder is within its cap estimated from run 5023bdba at 1342 except the
  landless Hansa (cap 1, 4 houses: history). `artifacts/data/worldbuilder/food_simulation/merchant_houses.csv`.
- Historic houses whose sites the rule refuses (left out; Jan decides): Tana (Venice, Genoa: a town in the Sarai market,
  harbour 0.5), Famagusta (rural in the setup, Damascus market, harbour 0.25), Laiazzo/Ayas (rural, harbour 0), Beirut
  (rural, harbour 0.25), Southampton (rural, harbour 0.75, London market), Theologos/Ayasuluk (rural, harbour 0), Chios
  (rural, harbour 0.25), Malaga (a city in the Sevilla market, harbour 0.25), Soldaia (a town in the Caffa market,
  harbour 0.25), Visby (Novgorod's Gotland court and the Hansa: a town in the Stockholm market, harbour 0.25), Pasai (a
  town in the Temasek market, harbour 0). Vanilla rows left out on purpose: Acre (destroyed 1291), Smyrna, Athens and
  Ismail (one per market beside Constantinople), Rome, Antioch, Mahdia, Genoa's Constantinople (Pera is Genoa's own),
  Aragon in Genoa (at war 1331-1336), Granada's other Saharan offices, the Hansa's member-city Kontors.
- `tests/test_merchant_houses.py`. Not tested in game.

## Store Lever

- All stored-food effects ride ONE province modifier per whole stored month, `pp_food_store_0` .. `_24` ("Stored Food:
  N months", `stored_food.py`, `[stored_food]` in constructor.toml; 2026-10-03, replaced the size-scaled Stored Food /
  Low Stores / Full Stores, which did not show their scaled values). Step s = Stored Food (`per_year`, growth and
  prosperity) x s/12 + the store lever: Low Stores (`low`) x the years below 12 months or Full Stores (`full`) x the
  years above (the Grange's Surplus Sales + above / steeply - below) + the store curve (`[stored_food.curve]`,
  2026-10-03, Jan's farm trade-off): Province Food output of every maker at Jan's shares 100 / 80 / 65 / 50 / 40 % of an
  empty store's output at 0 / 6 / 12 / 18 / 24 months (+53.8 % .. 0 .. -38.5 %, was +-75 % linear), and one line per
  staple food (every one since 2026-10-04, see Staple Foods) = its factor x that: -0.40 for the crop farm goods
  (-21.5 % .. +15.4 %; `staple_per_province_food`), own factors for the buy-back goods (fish -0.20, fruit -0.21,
  wild_game -0.14, wool -0.23, camels -0.16; `staple_per_province_food_by_good`, the same food-for-goods balance, recomputed from the
  blueprints by `tests/test_staple_foods.py`): food makers feed a lean province and sell from a full one. Output
  modifiers are per good, so the line is the same for every tier, every RGO and every other producer of that good.
  `pp_stored_food_staple_line` (location scope) is the carried step's crop farm line for the farm weights. Exact values rounded once to five decimals; the pivot step has no lever or curve line, so there are no
  country base values for the store. The refresh picks the nearest whole month (half up) and keeps the carried step
  while the store stays within 0.55 months of it; `pp_stored_food_months` keeps the continuous months for the AI
  weights. The step shows in the location view's province modifier list (no longer hidden).
- Every maker of Province Food stops where its recipe stops paying, so the store rests there: the farms' Provisioning
  always runs (one method, no Sell the Surplus), the Tavern follows the victuals price (Serve Victuals is its only
  slot and its gate). The Tavern must stay on the Province Food good: as flat food it would be a pure price switch.
  The Cookshop line is off the lever since 2026-10-03 (see Cookshop below).
- The Grange packs a full store and follows the victuals price (2026-11-27, Jan's "Grange fix", not tested in game):
  a working Grange breaks even at 34.8 - 8 x victuals price stored months since 2026-11-30 (see Early food set; 38.8 before: 24 at 1.85, 22.8 at 2.0, 17.2 at 2.7, 14.8
  at 3.0, the pivot at 3.35, then just under it: 11.9 at 3.5, 11.6 at 4.0), about 11 months above the Tavern's fill
  point at every price. Full Stores gives Surplus Sales +0.225 per year, Surplus Sales offset 3.83 (gate opens at 12.3
  months), Haulage offset 2.1; packing alone pays only above victuals 10. Its `ai_construct_weight` vetoes (flat) a
  new Grange below that line + 1 month at today's price (39.8 - 8 x price, never below 13) and where the province does
  not gain food each month (`pp_location_province_food_balance`); `tests/test_store_lever.py` ties the weight's
  numbers to the design. Why: the line before (2026-10-03 evening, 63.53 - 13.85 x price, Full Stores +0.13, Haulage
  2.323) paid only above victuals 2.86; before 1600 only 9-25 % of markets were that dear, fewer than 7 % of people
  lived in a province with a staffed Grange before 1650, and the 14-18 month gap to the Tavern meant stores did not
  follow the price (study 2026-11-27, `f2_design.py` / `f2_sim.py`: staffed Grange levels in 1452 about 80 -> 300,
  the store / victuals price correlation right-signed from the start). Earlier still: 37.88 - 5.29 x price (d3091976),
  which left Mini World run 5's dear-victuals markets at 14-19 months. No Granges at game start
  (`grange_at_start = false`).
- The Victualling Yard (since 2026-11-30 the upgrade of the Purveyor's Store, see that section) takes no store food
  (2026-10-03): it turns 2.33 gold of market staples into 0.75 victuals
  (0.932 and food-neutral until 2026-11-28, see "Food Set 2026-11-28") and nothing else: grain, rice, millet, maize, pease, salt fish and, since 2026-10-04,
  salt beef (1.555 livestock; sheep walked to market and stay inland). Harbour sites (cap minimum 2) and, since the evening, every market centre:
  inland 2 levels with river or sea access (`is_coastal`), 1 without, + 0.025 x development, at most 4
  (`victuals_logistics.json` `inland_market_center`); the start planner places some there too. Low Stores no longer
  cuts victuals; `province_starving` still zeroes victuals output.
- Lumber mills feed crews victuals only in a glut (2026-10-03): Extra Rations 0.2 victuals -> 0.35 lumber and the two
  Provisioned Crews methods break even at victuals 2.4 at default prices (run 5: Extra Rations took 219 of the mills'
  235 victuals in 1522, a quarter of all victuals demand, mostly at a loss).
- Cookshop / Public Kitchen = farm reward (2026-10-03, Jan): `cookshop_max_level` = the province's standing farm,
  orchard, fishery and flock levels / 5, one per level on every crop farm tier (Jan, 2026-11-28: a reward for farms
  built, not farm land; see Farm Tiers) (`pp_location_province_farm_levels`; the counters `local_pp_farm_levels` /
  `local_pp_staple_levels` sit in `raw_modifier`, so staffing does not move the cap and the over-cap cull does not eat
  Cookshops; crop_farms.py renders them there, `start_simulation` reads both blocks) + half a level per standing
  Victualling Yard level in the province (2026-10-04, Jan: raw `local_pp_victualling_yard_levels`,
  `pp_location_province_victualling_yard_levels`; the start planner counts it, and Yard levels its river top-up adds at
  game start are re-checked like farm levels, written first in `pp_start_river_topup`); no base, development,
  population or rank levels. Since 2026-10-10 (Jan) the `allow` is the province capital only, and the cap is one
  budget per province: it subtracts the kitchen levels standing in the province's other locations
  (`pp_location_province_kitchen_levels` minus `pp_location_kitchen_levels`, building levels, not a raw counter, which
  input fulfilment would scale). The engine moves province capitals (highest rank, then most populous; about a quarter
  of provinces in a 500-year run), so kitchens left behind keep working and a new capital builds only what is left; no
  cull. Every owner of a split province has its own capital, store and budget. Small recipes (dish about 0.45 gold of staples + labour at margin
  1.08, drink about 0.23 at 1.2; Public Kitchen 0.55 / 0.28) sell their meals for `offset`, so profit is thin and
  store-independent; the food is the flat `local_monthly_food` (7.5 / 9 per staffed level since 2026-11-28, was 15 / 18; scaled by input
  fulfilment), plus `local_food_preservation_efficiency_modifier` +0.04 (Public Kitchen +0.05) and
  `local_peasants_food_consumption` -0.01.
- Food relief by age (`[age_food]` in constructor.toml, `age_food.py`, 2026-10-03, Jan: age 2 stays tough, age 3
  brings decent relief): per age the farming buildings' flat `local_monthly_food` and a throughput factor on their
  methods (Provision follows the scaled base output; the blueprint records the factor applied as
  `age_food_throughput`, so a new value rescales from it), and the age's food advance carries `global_food_decay`
  (base 0.015 a month; age 3 -0.003, ages 4/5 -0.002). Crop farm tiers take their tier advance's age (rendered by
  `crop_farms.py`); other farming buildings are listed in `[age_food.buildings]` and rewritten by
  `ppc age-food apply` (`check` must report 0 off; `ppc build` prints it; `tests/test_age_food.py`). Scaled tiers get
  throughput allow reasons in their evaluation block. Every farming upgrade has `upgrade_weight` (200 / (income + 10))
  where its predecessor stands: the engine scores a replacement with AI_UPGRADE_BUILDING_UTILITY 0.001, so without it
  the AI barely upgraded (farmsteads 19 % by 1550, run b033350e). Province decay = (local + global food decay) /
  max(1, 1 + summed preservation of the province's locations); the Granary carries preservation 0.03 (was 0.0002,
  a port slip). Order after editing: `ppc age-food apply`, `ppc crop-farms --write`, labour, logistics, gate.
  Well Water (labour -> offset) is the gate method, always available. AI weight: (20 + up to 40 by province farms)
  / (owner income + 10), no store terms. Daily Fare and Farm Produce are gone. The start simulation counts the
  province's placed farm levels for the cap (its caps are memoised on them) and the river top-up / setup audit count
  only the farms the setup files place.
- AI weights of the food buildings (`ai_construct_weight`: crop farm generator, cookshop/public_kitchen/tavern
  blueprints). The AI's own score for a building that adds Province Food to a short province runs from about 25 to
  1e9 (the engine's food term), so income-scaled terms are nudges only. Vetoes are flat (Tavern -10000 from 14 to 16 months, 2026-12-12, was 10 to 12, and -100 per standing level from 8 stored months, fading in from 6; below 6 months none, 2026-10-04) and still lose to the largest scores;
  the store-following gate is the only hard stop. The AI never removes a Tavern, so every famine it answers stays
  built (Mini World runs 3/4: 68 -> 735/815 levels by 1522; the flat Tavern terms of run 4 changed nothing measurable).
  Food urgency (2026-10-04, Jan: low food = under 12 stored months, critical under 8, a sliding scale): every
  Province Food maker (Provisioning slot, Tavern, Cookshop, Public Kitchen; not Grange/Yard) adds the script value
  `pp_food_urgency_weight` (`pp_food_building_values.txt`) = 7.5 x (12 - stored months), min 0, after its income
  divide. The engine's own Food Utility is 0 wherever the province makes more food than it eats, however low the
  store (Constantinople 1454: +16.3/month at 5.4 months, Tavern utility -13.29). Crop farms render it (crop_farms.py),
  upgrade weights too (age_food.py); `tests/test_capital_food_weight.py` checks every maker.
  Tavern (2026-10-04, Jan): allowed in every province capital whatever its rank (`tavern_max_level` 0 only outside
  province capitals); gate = the Common Table slot. Serve Victuals passed 1.05 only near an empty store at real victuals
  prices (save 1757: 4 % at 3 stored months), so hungry capitals never queued one.
- `store_lever.load_design` reads the numbers from the config, the two blueprints and `province_starving`; the
  start-food validator (`worldbuilder/food_sim.py`), `tools/province_store_sim.py` (rest points and ripple on real
  provinces) and `tests/test_store_lever.py` (the properties the design rests on) all use it. After changing a value
  run the simulator and the tests.
- Production efficiency adds to the same pool as these output modifiers, so it moves every rest point (about 1.6
  months per +10 %). Smaller slopes make that worse; keep it in mind before flattening the lever.

## Staple Foods

- One list (2026-10-04, Jan): staple crops (wheat, rice, millet, maize, potato, legumes), staple animals (livestock,
  fish, wild_game, wool; wool stands for sheep, which were eaten; camels since 2026-10-07, Jan: pastoralists lived on
  camel milk and meat) and staple fruits (fruit, olives). The source is the
  `staple_group` column of `config/goods_categories.csv` (`crops` / `animals` / `fruits`, empty otherwise), read by
  `staple_foods.py`; category and subcategory stay as they are (production and RGO expansion cost). Nothing keeps a
  list of its own.
- Readers: the store curve (every staple food), `[logistics] bulky_staples` (one share per staple food; `ppc logistics
  check` reports a missing one), the crop allocation's staple crops (`grains` is gone), the Cookshop cap counters and
  the employment tag `pp_staple_food_priority`, Seasonal Harvests (`[exempt] staple_groups = ["animals"]` in
  variable_harvests.toml: the harvests leave the staple animals alone; the generator runs again without its old input file, the
  reviewed tier overrides name every tier; strength since 2026-10-07: max_abs_output_modifier 0.33, a third of 1.00;
  peasant food consumption unchanged), the Colonial Nation output bonus (every raw good but the staple foods).
- Every building that makes a staple food runs Provisioning (`provisioning.py`): the flocks since 2026-10-04 (Provision
  with Mutton, buying their wool back at 2.5), Camel Herders and Camel Stud since 2026-10-07 (Provision with Camel,
  at 3; store curve factor -0.16, bulk share 0.2; the Cookshop and Public Kitchen serve Camel Stew, camels + a pinch
  of salt; colonial nations lose their camel bonus) and the Maghreb palm groves and the English royal forest at
  reference size (one-level specials without a base slot). `tests/test_staple_foods.py` pins the list, the makers (Provision,
  tag, counters), the curve factors, the bulk shares, the Yard's salt beef and the Cookshop cap's Yard term.
- Every staple food maker's description ends with one sentence, `provisioning.STORE_DESC` (2026-10-28, Jan: a high
  store means more goods for the market, a low one more Province Food): crop_farms.py appends it to the tiers, the
  other makers carry it in their blueprints, `tests/test_staple_foods.py` checks all of them.
- The crop farm tier advances' `crop_farm_output` (was `staple_output`) stays on the crop farm goods: farming advances.

## Logistics

- The logistics buildings (River Boatmen's Yard, Coastal Shipping Office, Transport Office, Carrier Inn and its regional
  variants Caravanserai, Oasis Caravan Station, Yam Station, Banjara Tanda, Llama Caravan Post) produce the pinned dummy
  good `logistics` (1 gold at its floor, like offset) and add `local_market_access` per level (`raw_modifier`).
- Each carries `logistics: { class: <river|coastal|overland|urban>, bulky_scale: x }`; `[logistics]` in constructor.toml
  holds the numbers. `uv run ppc logistics apply` rewrites the tagged blueprints (every method costs `input_cost`, output
  = cost x class output, the last method + `improved_method_bonus`, bulky-goods cut and flavour in `modifier`, the
  market-access and building-level gates in `allow`, `increase_per_level_cost`, laborers, employment 1).
  Class outputs (2026-10-01): river 1.40, coastal 1.35, overland 1.30, urban 1.25 x the input cost.
  Pack animals (EU5 1.4): the Caravanserai and the Oasis Caravan Station run on `camels` (their zones hold 59 of the
  69 vanilla camel RGOs and lie almost wholly in vanilla's camel-demand lands); the Yam Station keeps horses, the
  Banjara Tanda its bullocks (`livestock`), the Carrier Inn horses and livestock.
- Network slot (2026-10-01): the engine scales `raw_modifier` by level x input fulfilment, the average over the
  building's slots, and at 0 market access a building buys no inputs, so the market-access bonus fell to 0 and the
  location never recovered. Every logistics building therefore has a slot 0 with one method
  `pp_<building>_logistics_network` that has no goods inputs at all (no manual_labor) and makes `network_output`
  logistics; a slot without inputs counts as fully supplied, so half the bonus always stands. `ppc logistics apply`
  writes it (body, `production_method_slots`, slot labels and names from `[logistics.network]`, evaluation allow rule);
  the labour pass skips it; the gate stays on the main slot's last method (the network slot is a base slot, so the gate
  rule puts it first; an input-less gate would read a margin of output / 0.001 and never close).
- AI urgency (2026-10-05, Jan): the engine's build score does not see market access, so a heavily built location at low
  access ranked its logistics buildings like any small earner and could stall. `ppc logistics apply` writes
  `pp_logistics_urgency_weight` (`in_game/common/script_values/pp_logistics_urgency.txt`, generated) from `[logistics]`
  `urgency_per_level` x building levels (steps of `urgency_level_step`, at most `urgency_levels_cap`) x the access gap
  below `urgency_max_market_access` (0.85) as a share of it, and makes it every logistics building's flat
  `ai_construct_weight` (no income divide, like the food urgency; 70 levels at 0.20 -> 92, max 120). Since 2026-10-23
  (Jan) the build gate `gate_max_market_access` is 0.99, so a location may build logistics as soon as it drops below full
  access, while the urgency still pushes the AI only below 0.85. One level at a time (same day, `one_level_at_a_time`):
  every logistics building's `max_levels` is `pp_<building>_logistics_max_level` (generated
  `pp_logistics_level_caps.txt`) = levels built + 1 while no other logistics construction runs in the location, clamped
  by `level_caps` (river size, harbour); the engine counts levels under construction against `max_levels`, so the next
  level waits for the last to finish and passes the allow gate again (the AI had started up to 3 levels at once).
  Edits to logistics.py rerun the start
  setup (it is a World Builder input); the weight numbers do too, since constructor.toml is hashed whole.
  `uv run ppc logistics check` must report 0 off, a current urgency value and 0 problems; `ppc build` prints it and `tests/test_logistics.py`
  enforces it. Order after editing recipes: `ppc labour apply`, `ppc logistics apply`, `ppc gate apply`.
- Logistics buildings (custom tag `pp_logistics`) are staffed before every other building in every employment system
  (`pp_employment_priority.txt`, river > coastal > city > rural, above food security and education). Overbuilt
  locations (`unsupported_building_levels`) also get `local_logistics_output_modifier` per level. The vanilla foreign
  buildings (trade office, embassy, ...) carry `raw_modifier free_building_levels = 1`: each level supports itself.
- The overland variants are gated by the geography-only scripted triggers `pp_logistics_zone_*`
  (`in_game/common/scripted_triggers/pp_logistics_zone_triggers.txt`); the Carrier Inn uses
  `NOT = { pp_logistics_zone_any = yes }`. The zones must never overlap (the test evaluates them over every location).
  Never put market access, owner or culture conditions in `location_potential`: the game re-checks it on owner change
  and deletes buildings that fail it.

## Job Room (2026-11-27, Jan)

- Jan: closed and laid-off buildings must not raise the equilibrium ("I want surplus to demote. That's the main reason
  we are doing this"). The engine counts a building's jobs (employment_size x level) in its pop type's equilibrium
  whether anyone works there or not; run b18a10d6, 1837: 1.5 M burghers and 15.9 M laborers unemployed next to unfilled
  jobs in open buildings.
- The rule (`job_room.py`, `[job_room] room_per_head` in constructor.toml; burghers and laborers at 4): **the people
  of a class take its room, their workplaces give it back.** The lines below name burghers; laborers have the same.
  - Pop type (hand-written in `pop_types/pp_pop_adjustments.txt`, checked at every build):
    `pop_percentage_impact = { local_burghers_desired_pop_scaled = -4 }`. That block is applied at the class's share
    of the location's people and the `_scaled` room modifier is multiplied by the location's people, so it is -4 room
    per burgher, always.
  - Building (written at finalize, after the employment cut; marker `# job_room`): per level
    `modifier = { local_burghers_desired_pop = 4 x employment_size }`, scaled by staffing, so a filled job gives the 4
    back. A line of the same key the building's own block already has is folded into ours (`# job_room base <value>`:
    the Trade School's 0.5 of spare room shows as 0.7).
  - With the engine's own count of every job once: **idle burghers allowed = (flat room + unfilled jobs) / 5.** People
    at work are always covered. An unfilled job, in an empty building as in a short-staffed one, counts a fifth of a
    place, and so does every flat source of room (ranks, schools, laws).
- Who carries the building line: every blueprint building that employs a listed class, production building or not
  (324: 167 for burghers, guilds, marketplaces, trade houses, vanilla's council halls and theatres; 157 for
  laborers). A person at work in a building without it would take room and get none back. Four worker-less
  improvements that name laborers (bund, khmer_baray, polders, qanats) have no jobs and no line. A vanilla building the mod only injects into gets the line in
  its INJECT (modifier blocks add up). `not_buildings` takes single buildings out. The size follows the building's
  final `employment_size` at every build.
- Laborers and RGOs (2026-11-27, Jan: "RGO workers can give their stuff back by RGO level";
  live since 2026-11-28 with the pops setup below, withdrawn for a day in
  between): an RGO is no building and the engine counts no jobs for it.
  Its room is the `rgo_level` static modifier, applied at the RGO's size (1.0 = 1,000 workers) whether anyone works
  there or not. Only laborers work in an RGO (slaves first where the owner allows slave demand), the RGO hires before
  any building and lays nobody off. The line is 7.5 a level (1.5 before): 1 for the workers, 4 they take, and the old
  spare half place x 5. Idle laborers allowed = (flat room + 2.5 x RGO levels + unfilled building jobs) / 5 + unfilled
  RGO jobs. In the saves an unfilled RGO job never stands next to an idle laborer, except where slaves do the work
  (2,239 locations in 1347, 1,041 in 1837): there the RGO's laborer room is spare, as it was before.
- **Flat room x 5.** Every flat source counts a fifth, so the flat room numbers the mod sets for burghers and laborers
  are their old ones x 5 and the same idle people fit as before: location ranks (megalopolis 20, city 2.5, town 1.0;
  vanilla's line plus the inject in `pp_location_rank_adjustments.txt`), schooling buildings (Trade School burghers
  2.5; Library burghers 1.25; University burghers 3), the RGO level above, and
  devastation's cut of the laborers (2.0 and 0.05 scaled). Not raised: vanilla's small lines on buildings (burghers
  0.05, laborers 0.1) and on laws and reforms (`global_burghers_city_desired_pop`). For scale: the RGO's spare half
  place is by far the largest flat room in the game, 11.7 M idle laborers allowed in 1347.
  `tests/test_job_room.py::test_flat_room_of_a_listed_class_is_its_old_number_times_one_plus_k`.
- **Devastation and the upper-class multiplier.** The multiplier (nobles, clergy, burghers) scales flat room, jobs and
  the give-back, not the 4 each burgher takes, so a negative value pushes people at work over the cap: jobs that can
  stay filled = (1 - x) / (1 + 4x). Devastation's value is 0.1 (0.5 before): the same cut at light devastation, 64 %
  of the jobs at full devastation (50 % before; 17 % had it stayed 0.5). Nobles and clergy get the smaller number on
  their flat room and jobs; their own cuts are devastation's scaled lines. No other source of the multiplier is in
  use (vanilla's `province_starving` -0.5 is commented out in PP).
- **Slower demotion (2026-11-27, Jan).** A location demotes 10 people a month plus 1 per 1,000 inhabitants
  (`location_base_values` -0.09 on vanilla's 0.10; `total_population` `local_pop_demotion_speed = 0.001`), vanilla a
  flat 100: median location 18-27 a month, a tenth of them 10, a tenth above 58-173, the largest about 1,000. One
  speed per location and month for every class. Engine: speed = (local + global flat) x max(0, 1 + percentages), x
  1,000 people per class, at most the largest pop; no per-person term exists.
- Why the minus sits on the people: nothing on a building can take room away. Every block of a building is scaled by
  its input fulfilment, which is 0 while nobody works there. The first version of that day (`raw_modifier` -jobs and
  `modifier` +jobs on every producer of a capped class) lost its negative line exactly in the empty building; measured
  in game from each location's summed `local_burghers_desired_pop`: -0.93 per unfilled job in a building with workers,
  -0.02 per job in a building without, and in run defb89f2 85-88 % of unfilled burgher jobs stood in buildings without
  any worker. That pair is gone from every building. Only `always_add_demands = yes` keeps a block alive in an empty
  building, and then it buys its full inputs every month.
- Checked in game the same night (two new games as observer, three years, each location's summed
  `local_burghers_desired_pop` and `local_burghers_desired_pop_scaled` written into location variables by a console
  run file at six dates and compared with the save's people and buildings):
  - the per-person line is -4.000 x the location's burghers (fit 1.0000), the buildings give back 4.00 per burgher at
    work (fit 0.998-0.9999; 3.6-3.9 in the first game, where only production buildings carried the line);
  - burghers world-wide, second game: month 1 2.99 M (2.21 M at work, 0.78 M idle), year 1 2.35 M (1.94 / 0.41),
    year 2 2.14 M (1.91 / 0.23), year 3 1.97 M (1.70 / 0.28). The pair of the first version stood at 2.82 M
    (1.87 / 0.96) at the same date, runs before it at 3.65 M (2.05 / 1.61) in 1347;
  - no script error from it.
- Known costs, calculated and from the test:
  - **Swing.** The engine sizes a promotion or demotion for a fixed cap, but every person who moves shifts the room
    by 5, so the class never settles: it swings by about min(4 x promotion, promotion + demotion speed) people a
    month (simulated from the engine's rules). People at work are lost only where that swing is larger
    than the idle allowance, i.e. in a fully staffed location with little flat room. That is the likely reason for
    0.17 M fewer burghers at work than under the pair in the second test game (town flat room 0.2 then, 40 idle
    allowed); flat room x 5 and the slower demotion came after that game and have not been run.
  - **Input shortage.** The give-back is scaled by input fulfilment: a building short of inputs gives less back and
    its workers demote. In the 1837 save 99 % of staffed slots had full inputs.
- Game start. When a new game starts the engine sizes every class to its room in one pass, while no building has
  workers, so nothing is given back yet and burghers are cut to (flat room + jobs) / 5: day 0 has 1.83-1.93 M burghers
  against 3.88 M in a game without any of this, and without help a million at work after three years (first test
  game). `pp_job_room_start` (`job_room.py` writes it; on_game_start with a delay of a day, once, never a pulse,
  nothing on the buildings) does the fill: (1) where the setup gives the class several groups in a location
  (Stockholm's Swedish, Holsatian and Lower Saxon burghers), each is brought back to its setup size from the peasants,
  the largest first (`pp_job_room_group`, one generated line per group, read from the mod's pops setup at every
  build); (2) `pp_job_room_restore` in every owned location fills the jobs of its open buildings that nobody fills
  (`pp_job_room_open_<pop>`, read from the live buildings) from the peasants, into the class's largest pop there (the
  engine's own rule), else the owner's culture and religion for an upper class. With it: 2.21 M burghers at work after
  a month.
- **Game start for laborers: the pops setup holds them (2026-11-28, Jan: "Why can't we handle it like the burghers?
  ... Can't you solve this?"; tested in three new games against the month-1 save of run bd7d9616).** The game's start
  fills a class once, up to its room as the room reads with the setup's people. The setup held 2 M laborers, so with
  the RGO level at 7.5 the start saw room for about 180 M and made 142 M (11-27, withdrawn that evening). Now the
  World Builder stage writes the laborers that work in no building into `06_pops.txt`
  (`job_room.start_laborer_plan`, `start_placement.with_setup_laborers`, called where the start simulation writes
  the pops; the planner's own conversions for its start buildings are replaced, the game promotes the building
  workers itself): per owned location 1.5 x the RGO level + the rank's flat room (megalopolis 4, city 0.5, town 0.2),
  taken from the peasants' own groups, the largest first, at most 98 % of a group. Then the start's room is the old
  one: 7.5 R + J + 5 f - 4 x (1.5 R + f) = 1.5 R + J + f. 28.8 M of the 45 M laborers of a new game sit in the setup.
  - Reference: `config/start_laborers.csv` (`tools/start_laborers.py --save <save a month into a new game without the
    rule>`; today from Jan's `SP_Observer_1337_05_02_bd7d9616...`): per owned location the RGO's size, the laborers
    outside buildings and the slaves. Where a location has slaves (0.5k+) the setup's laborers are capped by the
    laborers it had outside buildings in that game: slaves do the RGO's work first and the start leaves the laborers
    out. Without slaves no cap (322 locations had no idle laborers in the reference and came out 2-10k too high with
    one).
  - **The RGO's own starting size follows the setup**: one level per 10,000 peasants, slaves and tribesmen of the
    setup, 1 to 5 (fitted on two games: where the candidates differ, total minus laborers was right once, this count
    100-114 times; about 1,700 RGOs are smaller than it gives, 20 larger; between games of one setup about 80 RGOs
    differ by a level). Laborers do not count: the first test setup moved peasants into laborers and 1,132 RGOs came
    out a level smaller, each with 4-8k laborers cut. So the setup never takes a location's lower pops below its RGO
    level x 10,000. Where that leaves the setup d laborers short (1,167 locations, the ones just above a 10k step)
    the start promotes 4 d too many: 9 M for one day (54.5 M laborers on day 0).
  - `pp_job_room_trim` (generated row per such location in `pp_job_room_start`, a day in, once): `size` laborers
    back to the peasants, never more than the laborers idle then, never below `keep` laborers outside the buildings
    (where the peasants ran out the start promoted fewer; `pp_job_room_at_work_laborers`). Every laborer pop gives
    the same share and keeps its culture.
  - Laborers get no start fill (`SETUP_SIZED`): the start adds the building workers itself.
  - In game, a month in, against the reference game without the rule: laborers 45.38 M (45.44 M), idle 15.00 M
    (15.11 M), at work in buildings 10.84 M (10.84 M), in RGOs 22.30 M (22.25 M), peasants 234.3 M (234.2 M),
    burghers 3.41 M (3.43 M); 99.4 % of locations within 500 laborers, 13 above by 2k+, 1 below; RGO sizes as in the
    reference (23 of 13,588 one level up); no script error from it. After a year (first test game, the locations with
    the right RGO size): 38.2 M laborers, idle 12.0 M against 11.4 M allowed by the rule (the RGOs' spare half places
    11.1 M of that): the idle laborers settle at the rule's number.
  - Culture: the game puts the laborers its start promotes into the location's largest laborer group whatever the
    peasants' culture (99.4 % of the laborers of mixed locations are of the majority culture in the reference game
    too), so the setup's one-culture groups and the trim add no new distortion.
  - When the start setup changes the RGO sizes (pops per location) or a game update changes the rule: run the tool on
    a new month-1 save with `--levels-only`, then a new game, and compare laborers per location a month in.
- Spare room for new buildings comes from the location ranks and from the schooling buildings, each for the classes
  it teaches, in `modifier`, per level (burghers x 5, see above; in idle burghers allowed: Trade School 0.5, Library
  0.25, University 0.6); clergy and nobles as plain room: Library clergy 0.1, nobles 0.05; University clergy 0.3,
  nobles 0.2 (Jan: "these things should probably cover at least like a building"). Hand-written in
  `building_types/pp_school_buildings.txt` and `pp_culture_building_adjustments.txt`. **Village School: 0.2 idle
  laborers per level since 2026-11-28** (the line is 1, flat room counts a fifth; Jan: "it's fine if it gives some
  laborers"), no soldier room, no laborer room on the University: 0.8 laborers and 0.1 soldiers per level and the
  University's 1.2 parked 11.9 M idle laborers and 1.5 M soldiers by 1837 (run bd7d9616: 14,875 Village School
  levels, built for literacy; laborers beyond building jobs + RGO places 11.5 M against 0.3 M in the run before).
  At 0.2 that is about 3 M. The laborers' main spare room is the RGO's spare half place, which every location has.
- How fast room fills (run defb89f2, people promoting into the class per month where any promote; 1402-1802):
  burghers about 1 a month in a typical town (top tenth 2-4) and 1-2 in a typical city (top tenth 3-11); laborers 7-9
  and 8-11; nobles and clergy 0.6-0.8; soldiers 4-5. Small countries are faster.
- AI: the engine values class room at zero and ignores the `_scaled` line. The burgher schooling buildings'
  `ai_construct_weight` adds `pp_spare_room_weight_burghers` (Trade School, University, half of it on the Library)
  before the income divide (`script_values/pp_school_values.txt`): 100 while the location has an open burgher
  building that is not fully staffed and fewer than 0.25 idle burghers. The laborer term went with the schools'
  laborer room (2026-11-28).
- Not listed: soldiers, clergy, nobles (the engine's plain count). Measured on run defb89f2 (1347 / 1592 / 1837):
  nobles' jobs are 76-109k for 1.4-6.0 M nobles, 5-13k unfilled; clergy's 0.39-3.1 M for 2.6-14.4 M, 83k / 528k /
  1.27 M unfilled; soldiers' 0.9-11.3 M for 1.1-11.8 M, 0.18-1.8 M unfilled. For nobles and clergy the room is flat
  and scaled lines (vanilla: 0.25 % and 0.5 % of a location's people, ranks, laws), which would all need x (1 + k).
- The Construction Plan's booster test ignores a building's room for its own workers' class
  (`construction_plan_country.booster_goods`): it is no effect of the building.
- The burgher rule is tested in game (above). Laborers, flat room x 5, devastation's numbers and the slower demotion
  are checked on saves only: no game since.
- `tests/test_job_room.py`; the build prints the counts. No full run yet.

## Building Shutdown (2026-10-05, Jan)

- Buildings without goods output may not be closed unless they are military. `[building_shutdown.classes]` in
  constructor.toml maps every footprint class to `never` or `keep` (keep: barracks, fortification, military_grounds,
  farm_land, technical); a blueprint overrides with a top-level `shutdown: never | keep` (the Kurultai is `never`).
- The finalize step of `ppc build`/`sync` (`building_shutdown.py`, after the footprint) writes `can_close = no` (the
  player) and `ai_forbid_shutdown = yes` (the AI's maintenance-budget and profit closing) into the block that owns each
  `never` building, marked `# building_shutdown`; a building switched to `keep` loses them again. An INJECT never
  repeats a flag vanilla already sets. `uv run ppc shutdown apply|check` (0 problems;
  `tests/test_building_shutdown.py`). 310 buildings locked.
- Buildings WITH a goods output (2026-11-27, Jan; until then skipped, "a losing producer must stay closable"): nobody
  closes a production building. The same step writes `can_close = no` and nothing else into every one (241), whatever
  its class says; an explicit `can_close = yes` of the definition is replaced. `can_close` is the last check of the
  player's button and of the AI's close alike, so both are gone; without `ai_forbid_shutdown` the building stays in the
  AI's close / subsidy pass, so the AI still subsidises it (score above 0) and a negative score does nothing (EU5
  1.4.9; the run confirms only that `ai_forbid_shutdown` removes both;
  seen in game 2026-11-27: after three years no producer closed, seven subsidised). A producer that loses money lays
  workers off, and their room goes with them for the classes of "Job Room" above. A
  blueprint's `shutdown: keep` leaves a producer closable (none today). Why: a closed building keeps all its jobs in
  its class's equilibrium and applies none of its own lines. The Construction Plan's closer lists no production
  building any more (`plan_closer.never_types`), so its setting "close other businesses for a plan's workers" finds
  nothing to close among them; what replaces it is not decided.
- Why: the AI's maintenance budget (docs/ai_building_rulebook.md, "Maintenance budget") closed and reopened temples,
  libraries, marketplaces and docks 5-13 times a game; universities and grand palaces of small countries stayed closed.
  Their maintenance now always counts, so an over-budget AI closes its military buildings first and builds fewer new
  ones. Estimated extra cost on run 4f95382e: ~3.4 % of world income, worst for small countries holding a university
  or grand palace (open question: cheaper upkeep for those two and the library).
- Library and University AI weight (2026-10-05, Jan): `ai_construct_weight` = 200 (University 150) x
  `pp_promotion_signal` / (owner monthly income + 10). The signal is the open laborer jobs of the location, 0..1, read
  from `modifier:local_pp_surplus_laborer_jobs`, one line in the engine's `surplus_jobs` static modifier (no script
  keeps it), where at least 2k peasants stand idle (`unemployed_pops_of_pop_type_in_location`), else 0. Evaluated only
  when the AI scores the candidate. Run 4f95382e: on in 230-680 locations, 86-91 % without a Library; 87-93 % of
  locations have more laborers than laborer jobs and get nothing (more promotion would only add unemployed laborers).
  Since 2026-12-09 (Jan) the signal is 0.25 per 1k free jobs up to 4k (the engine counts every class but peasants,
  tribesmen and slaves) and the Village School, which speeds promotion too, adds 60 x the signal to its weight.
  Gone 2026-12-24: the signal and both terms, replaced by the payback of the jobs a level fills ("Schools by Payback").
- Free-jobs migration pull (2026-12-09, Jan: a village with 1,000 free jobs must not pull like a city that needs
  thousands): `NPop.POP_JOB_SURPLUS_SCALE_CAP` 1 -> 4 and the `surplus_jobs` inject 1.9 -> 1.4, so +1.5 attraction per
  1k free jobs up to +6 at 4k (was +2 at 1k; free land gives +1, +2 on almost empty land). The same static modifier's
  vanilla construction speed (-0.1) and peasant enfranchisement (+0.02) per 1k keep their old most through -0.025 /
  +0.005 per 1k. Towns and up +0.5 (`non_rural_migration_attraction` in the country base values). Sized on five saves
  of run 0b1f90e6 (`pp_workspace/migration_study/pull_sim.py`: rebuilt attraction, the engine's one-target rule, the
  saves' own senders): Western Europe net into towns 0.09-0.26 % of its people a year in 1442-1832 with the model's
  town gap to the game added back (0.04-0.14 read directly; game 0.05-0.12, history 0.10-0.25, 0.2-0.4 after 1800),
  into places with free jobs 91-95 %, into free land only 5-9 % (5-18 % now), largest monthly receiver gain at 1832
  23 % (109 %). `docs/migration_rulebook.md`.

## Production Method Icons (EU5 1.4)

- EU5 1.4 gives every production method an `icon_type` (`building_type`, `goods`, ...) and an `icon`. The finalize step of
  `ppc build` / `ppc sync` (`method_icons.py`) writes them on every mod method that has none: a renamed vanilla method
  (`pp_<building>_<vanilla method>`, `pp_<vanilla global method>`) keeps vanilla's icon, the Market gate leg shows the
  good it sells, Provision the good it buys back, other unique methods their building, other global methods their good.
  A blueprint may set its own pair (the method keeps it); copies of vanilla files are left alone.

## Interface DDS Format

- Every DDS under `<layer>/gfx/interface/` is in vanilla's format: DXT5 (or DXT1) with a full mip chain, icons at most
  128 px (building icons 128, from the 512 px blueprint PNGs), advance icons at most 256. Write them with
  `eu5_building_pipeline.dds.write_game_dds` / `encode_dds`, never `Image.save(format="DDS")` (raw RGBA, no mips;
  Pillow's own DXT5 alpha is lossy). Pictures (anything below an `illustrations` folder: Europedia banners, situation
  and goods pictures) are BC7 in ONE level at their size, written from their source with `interface_dds.encode_bc7`
  (etcpak): they are stored at twice the shown size, so a mip chain made the game draw a blurred half-size level
  (2026-10-24, Jan: "low res" banners; BC7 one level 40 dB vs DXT5 with mips 31 dB at the shown size). The last
  finalize pass of `ppc build` / `ppc sync` (`interface_dds.py`) converts anything else in place and leaves compliant
  files byte-identical; `tests/test_interface_dds.py` enforces it. Map mode picker icons live only in
  `main_menu/gfx/interface/icons/map_modes`.

## Script Value Overrides (EU5 1.4)

- A scalar `REPLACE:name = 0` in `common/script_values` does nothing: the game reads the key as the scope link
  `replace:name` (error.log: "Feeding data into an event target link that doesn't require data. Link replace") and
  vanilla's value stays. That is why the first 1.4 food-productivity nil left vanilla food percentages in game.
- The block form `REPLACE:name = { ... }` replaces (the building caps in `pp_building_cap_adjustments.txt`; a 1.3 run
  had guilds far above vanilla's cap). It must load after the definition (file names sort; mod and vanilla files share
  one sorted order).
- A plain redefinition is rejected at load ("Duplicated key ... will not be created"): the first definition wins;
  a hot reload re-creates the entries in file order, so there the last one wins. Never rely on either.
- A mod file with the same relative path replaces vanilla's file whatever the rule. The mod's food-productivity nil
  is a same-name copy of `main_menu/common/script_values/default_values.txt`, written byte for byte from the game
  files with every `monthly_food_productivity_*` set to 0 by the finalize step of `ppc build`/`sync`
  (`vanilla_food_productivity.py`). After a game update, rebuild: `tests/test_vanilla_food_productivity.py` fails
  while the copy differs from vanilla apart from those values, and also pins the net food productivity of every
  vanilla object (and of the mod's own objects) to 0 under this rule.

## Blank Effects (2026-11-02, Jan)

- What would show nothing in game never builds, deploys or passes the tests (`blank_effects.py`, fatal in `ppc build` and
  `ppc sync`, `tests/test_blank_effects.py`). It reads the merged objects with the mod's script values: a key's copies add
  up, a net 0 is not a line. There is no exception list. `empty_advances`: an advance with nothing on its card.
  `dead_advance_lines` (2026-12-30): every single line of every advance, whatever stands beside it: an unlock of
  something missing or switched off (`always = no` in a gate), of a method no building runs, of a kind the check does not
  know, or a modifier the mod left without a function (`WITHOUT_FUNCTION`: RGO building time and expansion cost, food
  purchase). `dead_modifier_blocks`: in every other database folder, a modifier block where lines are written and all of
  them come to 0, and an object the mod emptied without switching it off. Buildings: `tests/test_building_effects.py`,
  which reads the script values as well.
- **Proof instead of known faults (2026-12-30, Jan: "They cannot be doing nothing", advances, events and everything
  else).** The checks above only find the ways of being dead somebody thought of; five reports were each a new one.
  `effect_proof.py` (same gate: fatal in `ppc build` / `ppc sync`, `tests/test_effect_proof.py`, about 6 s) turns it
  around: a modifier line counts as dead until script reads its type, vanilla gives that type itself (and what read it in
  vanilla's script is still there), vanilla has the same type for other goods / terrains / diseases / prices and the one
  named exists, or it is a line for the player's eyes whose carrier exists (`DISPLAY_LINES`). It covers every modifier
  block of every folder, buildings included. Also faults: a line of `WITHOUT_FUNCTION` beside live ones, a key that is no
  modifier type (typing error, removed by a game update), an empty modifier handed out by script that no script asks
  about, location lines on a modifier given to a country (and the reverse), a town right / building / privilege / reform
  handed out by script that is gone or switched off.
- **Raw material output and "can extract" lines are no effect on their own** (`NO_EFFECT_ALONE`): every RGO keeps one
  worker, buildings make the goods. An object that had only that gets output of the goods it names or a little production
  efficiency (`static_modifiers/pp_empty_effects.txt`). Agriculture, Mining, Bronze Working and Fine Metals Mining had
  only "can extract" lines and now unlock the first-tier farms, quarries and mines of those goods.
- **When you switch a mechanic off by other means than `always = no`** (a price nobody can pay, a cap of 0), put the
  modifiers that act on it into `WITHOUT_FUNCTION` in the same commit: the game's own code is the one thing the check
  cannot read.
- New modifier types of the mod need a reader. One that only informs goes into `DISPLAY_LINES` with what carries the
  effect.
- Switching an object off takes it off its advance by itself: `start_technology.py` and `institution_trees.py` copy whole
  advances and leave dead lines out (`without_dead_lines`; an advance with one is written even if nothing else about it
  changes). Why: the 18 vanilla specialization rights were switched off on 2026-10-06, Borough Privileges and City
  Building kept offering them ("None." in the tooltip; reported 2026-11-18 and 2026-12-30), and the old check only asked
  whether the unlocked thing exists.
- A line the mod zeroes gets a live one in the folder's `pp_empty_effects.txt` (advances: `pp_empty_advance_effects.txt`):
  vanilla's food tier number as output of the goods the object is about, every crop farm good when it is about farming in
  general. An advance that only gates something says so with a `pure_tooltip_entry` (the canals, the four gated crops from
  `crop_farms.py`).
- `in_game/common/gods/hellenism.txt` is a same-path copy of vanilla's file plus `ZEUS_OMEN_LINES`: the omen sits inside
  the god, so an inject or REPLACE of it could register the omen twice. A test fails when vanilla's file changes; copy
  it again.

## Max-Level Tooltips (EU5 1.4)

- The game draws a building's max level as one row per script-value operation: every step after the first `value =`
  inside a described row is a sub-row ("missing key" without a desc, its own change with one). A script value read
  through a scope link (`value = this.<helper>`) is ONE number. Probed in game 2026-10-03.
- `cap_tooltips.py` runs in the finalize step of `ppc build`/`sync`: every described row with steps keeps its label
  and reads `this.<cap>_<desc>`, the helper (the same steps) written right after its cap; caps defined only in
  vanilla get fixed `REPLACE:` copies in `script_values/zz_pp_cap_tooltips_vanilla.txt`. Numbers never change.
  `tests/test_cap_tooltips.py` fails on any max-level row with sub-steps or without a desc (vanilla buildings too).
  A labelled `floor = { ... }` breaks the cap to 0; keep floors inside helpers. The start planner's evaluator
  (`start_rules.py`) reads `this.`/`root.` as the same location.
- Farm max levels speak in levels of that farm (`scripts/generate_rural_capacity_values.py`): "Free Arable Land"
  (floor((flat - townsfolk capacity - reserve) / land)) plus "This farm and the lower tiers it replaces" (their level
  counters `raw_modifier pp_levels_<farm> = 1`, scaled like the land they take, so the cap is exact). A farm shows its
  land once, as Arable Land (`local_population_capacity = -land`); no second land record (2026-10-23, Jan:
  `local_pp_farmland_used` and the old "Farming Capacity from X" counters are gone, a test blocks them).
- Shared land (2026-10-28, Jan, branch `improvement-room-farm-caps`, tested in game): the engine counts a building's own
  levels under construction against its max level, but not another farm's, so two farms could start levels on the same
  free land (Sanlorenzo 1554: Cattle Farm 21/25 and Horse Breeders 13/17 on land for 4 levels). Every farm max has the
  row "Farm Land Usage of other farms under construction": the land of the farm levels under construction in the location outside the
  farm's own upgrade line (`pp_farm_land_queued_outside_<line>`, `building_levels_under_construction` stepped to 5 per
  building, land classes as scripted triggers `pp_farm_land_class_<land>`), only where land is free (a construction
  never lowers a cap below the standing levels). The townsfolk capacity reads `pp_subsistence_land` at its applied
  size (marker `pp_subsistence_land_size`): the modifier refreshes once a year, so today's subsistence count took a
  hiring farm's peasants' land twice until the refresh. The location view's bars read the same land. Cost (script
  profiler, Jan's 1554 observer save, 27 game months at speed): the new farm cap parts ~1.1 s of 89 s script time
  (~1.2 %); the bars with possible improvements ~2.8 ms script time per frame while a location view is open (were ~8 ms
  before one candidate per upgrade line, `arable_land_bar.candidate_groups`).
- `script_eval.py` evaluates the generated location script values offline (farm caps, improvement caps, the bars);
  `tests/test_land_script_values.py` checks them by what they compute, anchored on numbers read in game.

## Deleted Vanilla Objects and Start Exceptions (2026-10-23, Jan)

- The mod deletes vanilla objects it has no use for instead of keeping inert stubs: `[worldbuilder.compat]
  removed_objects` leaves them out of the file's generated copy (written even without a widened test, else the vanilla
  definition comes back), `[[worldbuilder.compat.replacements]]` rewrites vanilla references to them (exact text, fails
  when vanilla changes). `farming_village` is deleted this way (its English event option and the town graphics now
  follow the crop farms); `compat.removed_vanilla_buildings` gives the deleted buildings to the footprint check and the production coverage.
- No start exceptions: no building rule names start locations or start flags. The start setup removes every vanilla
  setup row that fails its building's rank, `location_potential` or `allow` (`start_simulation.drop_invalid`; the setup
  audit checks the same), so the game start holds only what could be built there. `tests/test_setup_building_keepers.py`.
- By the book (2026-10-24, Jan): no building starts above its cap, the 1337 improvement works included (the World
  Builder clamps its starting levels, `clamp_start_to_cap`; the constructor clamps every building; the old above-cap
  exception also made the planner skip every placement in ~1,500 locations). Vanilla's `<rank> = setup_only` counts only
  for setup- and event-only buildings (`allow = { always = no }`): cathedrals and city walls below their rank go. The
  start check reads every rule (`start_rules`: cultures, capitals, integration, province, pops, borders, market goods =
  the mod map's RGOs in the start save's markets `config/start_markets.txt` plus base_production goods); conditions on
  the building country (`BUILDER_TRIGGERS`, scope:actor) hold for the setup's owner. A rule it cannot read fails the
  build. No game-start culls: the random estate cull, its vanilla location lists and the invalid-building culls are
  deleted. `tests/test_building_effects.py`: every building the game loads has an effect.

## DLC Content (2026-10-28)

- The game mounts every `game/dlc/<folder>/` like `game/` (after it, before mods). The parser's vanilla layer reads them
  the same way (eu5-game-parser `dlc_roots`: one file list sorted by name, a DLC file replacing vanilla's same-name
  file); `building_footprint.vanilla_files` does it for the footprint, shutdown, ship upkeep and blockade passes (Across
  the Pillars adds 5 ships). Other direct readers of `game/in_game` (cap tooltips, the start simulation's setup rows)
  still see the base game only.
- Buildings only a DLC folder defines (Across the Pillars: 9) have footprint blueprints like every vanilla building, in
  a skip-if-missing mode only (`TRY_INJECT`/`TRY_REPLACE`, never CREATE or plain INJECT/REPLACE), and no DLC-only key
  may appear outside their own block. `ppc footprint check` fails otherwise; `tests/test_dlc_buildings.py`,
  `test_inject_targets_exist_in_constructor_load_order` and `tests/test_building_type_references.py` guard it.

## Stockpile Prices (branch stockpile-prices, 2026-10-31, Jan)

- Exploration branch, never merged unasked. Prices follow the market stockpile: `NMarket.STOCKPILE_TRADE_IMPACT_ON_SUPPLY_SCALE`
  6.7 with the stock bleed from the first unit (`MARKET_MIN_STOCKPILE_TO_ALLOW_EXTRA_TRADE` 0,
  `MARKET_STOCKPILE_FULL_EXTRA_TRADE_THRESHOLD` 0.01), every default price x1.55 (x1.6 until 2026-11-02) except the floor-pinned
  dummy goods (`in_game/common/goods/zz_pp_goods_stockpile_prices.txt`, written by `ppc stockpile apply` from `[stockpile_prices]`;
  `check` must report it in step, a test enforces it), stockpile cap x10 (development 100, market centre 250). A market
  with supply = demand sits at the default price when empty and at the old price at 2.9 months of stock. Price / default
  depends only on supply, demand and stock, never on the raise: the raise moves the price level and nominal incomes.
- `production_labour.load_prices` divides the raise back out, so every pass that turns gold into goods amounts (labour,
  gate legs, logistics, Old Ways, crop farms, ship upkeep) keeps its amounts; `profit_margins.goods_prices` reads what the
  engine reads. After changing the raise: `ppc stockpile apply`, `ppc crop-farms --write`, labour, legacy, logistics, gate.
  The Market legs run at margin 1.06 (steel 1.12): they open at 0.64x the default price / the good's factor, about 2.9 months
  of stock (5.0 with +20 % output), and that gate is where stocks settle, whatever the demand. Iron and lumber lost
  `ai_rgo_expansion_priority` (0 here, 0.025 on 0.10).
- Price brake (2026-11-03, Jan, not tested in game): `NMarket.DEMAND_ELASTICITY_COEFFICIENT` 1.0 (vanilla 0.40). The engine fixes its start at
  1x default; a good below default has stock or surplus, so the brake acts only in real shortage (it reduces strain on goods already too
  much in demand). Static estimate from run ebdb631e: 2-4 % of pop demand value, three quarters of it tea, fur, cocoa and amber (at 1652
  amber -26 %, cocoa -24 %, coffee -22 %, tea -7 %, wheat -2 %). Watch: less unmet demand also means a weaker missing-goods term in the AI's
  building utility. `demand_multiply` is a load-time number, it cannot follow price. Tea's and coffee's `demanded_Temporary` is vanilla event
  demand (`prices.7`, `coffee_boom_happened`), which the brake never touches.
- RGO output (2026-11-03, Jan, not tested in game): country base value `global_raw_material_output` -0.65 (was -0.5). Additive: serfdom nets +0.1 (vanilla +0.2, ours
  -0.1) and traditional economy 0, so the real multiplier at the start goes about 0.55 -> 0.40, RGOs -27 %. A change of it also moves the colonial nation's own value (now +0.7,
  3x a normal RGO) and the start planner's `rgo_output_per_location` for lumber (now 0.42); `raw_goods_per_rgo_k` stays. Run 16fe282a: RGOs 62 % of raw goods output at 1342, 14 % at 1837;
  used / made 0.53 at 1342, about 1 from 1500. Watch: prices near the floor rise faster than output falls, so RGO income and Location Wealth rise, and raw producers' gates open earlier.
- Burgher trade capacity (2026-11-03, Jan, not tested in game): `local_trades_per_burgher` per level Marketplace 0.7 (was 1), Merchants' Quarters 0.8 (1.5), Grand Marketplace 0.9 (2), Commerce Center 1 (4): each upgrade adds 0.1, an upgrade never loses capacity (Jan);
  `global_trades_per_burgher` in `societal_values/pp_societal_value_adjustments.txt`: plutocracy +1 / aristocracy -0.4, capital economy +1 / traditional -0.3, free subjects +0.5 / serfdom -0.1. Keep the three
  cuts summing below the base of 1 (-0.5, -0.5, -0.25 left 1.4-1.7 % of burghers with no capacity). Run 16fe282a used 13-36 % of the old capacity, trade buildings 58-86 % of it. Replay of its saves: capacity per
  1,000 burghers 13.8 -> 7.6 in 1837, 2.9 -> 1.9 in 1347; used 23-57 %; units -0.4 to -3.1 %; republic / monarchy capacity 0.55 -> 0.70 in 1837, 1.37 -> 2.00 in 1347. Tightest: the median market is full in 1407 (57 %
  used before), unmet need 1.53 -> 1.88 % of demand. Capacity does not limit burgher trade, so republic-majority markets' share of units barely moves. `docs/market_rulebook.md` 8d.
- Demand (2026-11-01, Jan; from run 67859be2, where demand / production sat at 1.1-1.15 from 1550 on, not tested in game):
  `[stockpile_prices.pop_demand]` is a `demand_multiply` on every pop type per good (the engine's price brake has no setting
  per good or pop type and only acts above the default price); `NPop.DEVELOPMENT_SCALE_ON_DEMAND` 0.04;
  `NEconomy.INFLATION_MINTING_GOLD_DEMANDS_FACTOR` 0.45 (minted metal follows income); `[production_labour] extra_share`
  0.09 on every share class except `extra_share_skip` and food buildings (a method producing a staple food or a good in
  `extra_share_spare_goods`, or `extra_share_spare_buildings`): the cost stays, the goods scale down about 10 %.
- `[stockpile_prices.price_factor]` (0.85-1.15 per good, from run 06aedac2's relative prices, five moved one step on 2026-11-02
  from run ebdb631e; staple foods never cut) multiplies the raise; the passes and the crop farm weight divide it back out too (`stockpile_price_raise`), so only
  the engine's market price moves. Crop farm `ai_construct_weight` multiplies price / default by the raise (a weight
  that read the raised default made farms look half as profitable in run 06aedac2).
- Building prices x1.5 in gold (`in_game/common/prices/zz_pp_building_price_stockpile.txt`, written by hand, old value in
  each comment): the 12 age prices every building without its own price uses, the estate, HRE army, aqueduct and
  hippodrome prices and the mod's 55 own building prices. Why: with prices x2 nominal incomes rose (x1.3 at the start, x2
  by 1542) while gold prices stayed, and the AI built faster than population grew (run 06aedac2). A new blueprint price
  needs a line there too. Since 2026-11-06 (Jan) the file's gold = old value x 1.5 x 1.30, rounded to 5: every location
  rank had `local_build_buildings_efficiency` -0.3 (a flat cost raise the cost tooltip showed as the rank; the engine divides
  a level's price by max(0.5, 1 + summed efficiency)). The ranks carry none now (sheet `free_building_levels_sheet.csv`,
  rank rows); the prices carry it. 1.30 = gold spent in run 77768726 at the old vs the new rule (per 50 years 1.32 early,
  1.29 late). Bonuses (rivers, ports, ruler, advances) are worth their vanilla weight again, penalties are milder, and the
  0.5 floor no longer binds on mountains. Religious-influence prices (monasteries, preachers, merchant guild chapel) untouched.
  `tests/test_tier_lines.py` ties this file to `[tier_lines] price_factor`.
- Building cost tooltip (2026-11-06, Jan): one shared vanilla template (`price_tooltip`, economy_tooltips.gui) shows the
  engine text `PriceTooltipWrap.GetTooltip` for every price. Only `BUILDING_LEVEL_COST_MOD` (in
  `replace/english/pp_vanilla_overrides_l_english.yml`) is building-only: red when it raises the cost, with the bucket rows
  "Level, multiplies the cost" above and "Construction Efficiency, divides the cost" below. The engine writes it only when
  the level term is not 0 (a first level shows the efficiency rows under the plain header); an upgrade row comes after it.
  `SCALE_IMPACT_ON_PRICE`, `PRICE_FURTHER_MODIFIED` and `MARKET_PRICE_IMPACT_HEADER` stay vanilla: war costs pass their own
  scale text (`tests/test_building_cost_tooltip.py`).
- Tier lines (`tier_lines.py`, `[tier_lines]`, finalize pass, `ppc tier-lines` lists them; 2026-11-01, Jan, from run 6ee05b7e):
  upgrade lines whose lowest tier needs a raw material, + the extras. A researched successor freezes the old tier, and upper
  tiers cost 4-24x the base for 1.0-1.5x its profit. Each tier's price = profit per level at base prices x 180 months, lowest
  tier 75-100 gold, higher tier 1.5-2x the tier below, then x `price_factor` 1.30 rounded to 5 (the rank efficiency, see
  above; `pp_<tag>_price` in `prices/pp_tier_line_prices.txt`, final gold, NOT in the x1.5 file); own-good level bonus x0.75; tiers on `rural_building_cap` go deeper (second x1.25, third x1.5,
  `script_values/pp_tier_line_caps.txt`); every tier also names all older tiers as `obsolete`, so a site two tiers behind
  can upgrade (blueprints keep the direct predecessor only, the pass adds the rest). `increase_per_level_cost` stays. A new
  line in scope needs no config; a test pins the list of lines. `[tier_lines.price_overrides]` prices four crafts.
- Silver (2026-11-02, Jan; not tested in game): `saiger_process_discovery` had the same research hole as the adit's advance, so it
  also requires `pike_and_shot_advance`, with weight +200 for silver producers.
- Copper and amber (2026-11-02, Jan; not tested in game): the AI skipped `new_currency_demands` (the adit's unlock; owners of 27 % of
  copper sites in 1642, 40 % in 1807), so it now requires `pike_and_shot_advance` with weight +200 for copper and tin producers;
  a third tier, Deep Copper Works (`copper_mine_deep`, advance `pp_reverberatory_copper`, age 5). The copper price factor stays 0.9:
  1.0 opens only 2-13 more sites past workers and gold. Amber Diggings (`amber_diggings`, advance `pp_amber_diggings`, age 4 under
  `global_trade_advance`): about twice the amber per level. An advance's `requires` must be in its own age, and a building unlocked
  after age 1 needs an institution-gated ancestor (`tests/test_focus_restricted_unlocks.py`).
- Merchant line salt (2026-11-02, Jan): `marketplace`, `merchants_quarters`, `grand_marketplace` and `commerce_center` are REPLACE copies
  of vanilla because their upkeep sits inside the building (the line took 26-32 % of world salt, whatever the price); salt 0.05 / 0.06 /
  0.08 / 0.08, was 0.06 / 0.075 / 0.1 / 0.1. Port them on game updates.
- Elephants (2026-11-02, Jan: find uses; run ebdb631e: about 230 a month made, 25 wanted, all at the floor; not tested in game): the
  nobles' demand opens at wealth 1 at half vanilla's rate, only in markets that breed them (`pp_goods_adjustments.txt`); the three
  lumber mill tiers have a two-method slot "Forest Elephants" whose method loses money at default prices and pays with elephants
  near the floor and lumber from about 1.4 (`location_allow`: the market breeds elephants; safe in a two-method slot).
- Not changed: marketplace building caps (vanilla 20-100), tariffs. Engine costs that scale by market / default price
  (unit upkeep and the like) run about 35-50 % lower at normal stocks.

## Upgrades Never Worse (2026-11-06, Jan)

- Rule: a building that names another as `obsolete` never earns or makes less per level than the producing building it
  replaces (once researched, the old one cannot be built). `tests/test_upgrade_not_worse.py` reads the compiled mod, at base
  prices (`production_gate.load_prices`), in every age from the upgrade's unlock with the methods each knows by then: profit
  per level with each slot's most profitable method, and output value with each slot's most valuable method. No exceptions.
- Why: the Clay Washmill made 1.07 clay per level against the Clay Pit's 1.48 and earned a third of its profit since the June
  move to one worker per level (its outputs were divided by 4, the pit's were not). Nothing checked it.
- Fixed the same day (blueprint comment `upgrade not worse 2026-11-06`): one output factor on the upgrade's own methods, inputs
  kept, the smallest step of 0.05 at which it earns at least 1.25x what it replaces at its unlock and never less later (the
  mod's 131 upgrade pairs: lower quartile 1.27x, median 1.9x). Clay Washmill x1.4, Salt Mine (improved) x1.25, Sand Washery,
  Fiber Dressing Yard, Coke Blast Furnace, Planned Saw Works, Pomological Orchard x1.1, Blast Furnace and Gun Smith x1.05,
  Offshore Fishery x1.3. Food buildings and the saw works keep their slot-0 base method (Provision follows it; the saw
  works' base is a requested low baseline). Planned Saw Works also got the Water Sawmill's Extra Rations (an upgrade never
  takes a recipe away). Evaluation bands crossed by the fix carry an allow rule naming it; the offshore output band is x1.3.
- Not changed: tier-line prices (every fixed tier still takes the 1.5x step), employment, the predecessors.

## Purveyor's Store (early Victualling Yard) (2026-11-30, Jan; not tested in game)

- Rule (Jan: fewer victuals should enter the system early): the Victualling Yard is an upgrade. The early building is the
  Purveyor's Store (`purveyors_store`, blueprint `purveyors_store.yml`), open from the game start with no advance: a bit
  fewer levels, less throughput, a bit less efficient. All seven recipes stay. The Yard keeps its own numbers and
  replaces the Store (`obsolete = purveyors_store`, upgrade family `purveyors_store`); once a country has the Yard's
  advance, no new Store is built there and a Store level upgrades by building the Yard at its site.
- Store: same sites (`location_potential` identical to the Yard's; `tests/test_building_upgrade_chains.py`), burghers
  0.2, price 50 gold (own key `pp_purveyors_store_price`), level cost 1.0 like the Yard, labour class `keep`, footprint
  trade, the Market Sales leg as the Yard's (0.017 offset -> 0.006 victuals). Shipments at 0.6 x the Yard's staples for
  half its victuals: 1.399 wheat / rice / millet / maize / legumes / fish (livestock 0.933) -> 0.375 victuals (Yard 2.332
  / 1.555 -> 0.75), so half the victuals per level and about 17 % less victuals per staple. Rice and maize need the same
  advances as the Yard's (`victualling_yard_*_shipment_advance` and Rice / Maize Cultivation unlock both tiers).
  `raw_modifier`: `local_victuals_output_modifier` 0.005 (Yard 0.01) and the Cookshop counter
  `local_pp_victualling_yard_levels = 1` (a Store level counts like a Yard level, `food_level_counts.py` picks up both);
  `modifier` at half the Yard's (burgher estate power 0.025, repair speed 0.005, sailors 0.001).
- Cap: `purveyors_store_max_level` = `yard_share` (0.75, `config/victuals_logistics.json` `purveyors_store`) x the
  Yard's whole levels on the site (helper `pp_victualling_yard_whole_levels`, read through `this.`), floored by the
  engine, at least 1 wherever the Yard holds one (`worldbuilder/market_capacity.py`). The Staple Port's Yard levels
  count through the Yard's cap. The over-cap cull (`pp_capacity_culling_effects.txt`) checks the Store too.
- Advance Victualling Yards (`pp_victualling_yard`, in the Yard blueprint): second age, `requires = banking_advance`
  (no economy in the institution-free trees), unlocks the Yard, `ai_weight` 150 like the school advances, icon the
  Yard's art at 256 px (`main_menu/gfx/interface/advance/pp_victualling_yard.dds`). The Yard's `ai_construct_weight`:
  200 / (owner income + 10) where a Store stands (the farming upgrades' rule), nothing else (no food urgency: the Yard
  is no Province Food maker); the short market weight is added after it as before.
- Everything that knew the Yard knows the pair: Construction Plan `yards = ["victualling_yard", "purveyors_store"]`
  (newest first), plan closer and test report via that list, `FOOD_SERVICE_BUILDINGS`, the run report's food buildings,
  start victuals `producers` (0.375), the start rules' initializing cap, the food validator (`food_sim.py`: Store
  levels as `purveyors`, own profit and staffing), Europedia step text and the victuals description.
- Game start: no country holds the advance, so the start planner places Stores where it placed Yards
  (`Simulation.YARD = "purveyors_store"`, `harbor_yard_victuals_per_level` 0.375). Before / after on the same build:
  harbour packer levels 122 Yards (101 + 21 river top-up) -> 90 Stores (74 + 16), so about 91 -> 34 victuals a month
  from them; the planner's market victuals supply 270 -> 213 against demand 564 -> 541 (start Taverns placed 410 -> 316),
  markets that meet `victuals_target` 55 -> 47 of 130 (target not retuned); provinces short of food 1,864 -> 1,917.
  Validator (96 months): collapsing pools 13 -> 12, starving pools 908 -> 913, world population +2.16 % both.
- Why: run a76f6be2: Yards made about 60 % of early victuals from glutted staples. Taverns fill their province to about
  11.6 stored months at victuals 2.0 gold and about 7 months less per extra gold, so dearer early victuals lower early
  stores. Modelled short-run effect of a half-output early tier: victuals price +0.3 to +0.6 gold, Tavern provinces
  about -2 to -3 stored months, region-wide about -1 month in Western Europe. Banking is held by 71 % of Western
  Europe's people in 1422 and by half of South and East Asia's only around 1550, so Asia keeps the Store about a
  century longer.
- Tests: `tests/test_purveyors_store.py` (half output and 0.6 inputs per shipment, both tiers carry the Cookshop counter
  and share the sites, the Yard behind the Banking-tree advance and the Store behind none, rice / maize unlocks for both,
  the Yard's upgrade weight, the Store cap against the Yard cap), plus the upgrade chain, upgrade-not-worse, start
  simulation and construction plan tests. Icon: `assets/icon_drawings/purveyors_store/draw.py` (a plain timber
  storehouse, sacks and one cask; helpers copied from the Yard's drawing).

## Start Market Stock (2026-11-04, Jan)

- A new game slid for about a decade because market stocks fill from 2 to 45+ months of supply and the target price falls with them. No script can set a price or a default price, so `start_market_stock.py` (finalize pass of `ppc build` / `ppc sync`) writes `in_game/common/on_action/pp_start_market_stock.txt`: one `add_goods_supply` per market and good, once, 5 days into a new game (`DELAY_DAYS`: on day 0 location modifiers and the stock ceilings they set may not be in place; prices first step on 1 May, so nothing is lost). The price then only has to step down to its target at `MONTHLY_PRICE_CHANGE`.
- Per market and good, with flow = max(use, make): `min(months(x) x flow, 0.85 x ceiling) - existing_months x flow`, the ceiling being the market's stock ceiling (275 + 100 x the centre's development), because at 90 % of it the AI stops building producers of the good there; with `months(x) = ((1 - 0.2 x) / (x - 0.2) - 1) / 0.335` (the price law solved at supply = demand for the settled price x). use and make come out of game from what the build places: pops x the goods files, setup levels x inputs and outputs (each slot averaged), RGO workers by rank, World Builder land rows, `config/start_markets.csv`.
- `start_market_stock.csv`: per good the settled price and one engine factor each for pop demand, building inputs, RGO and building outputs (the engine's wealth rules and method choice are not modelled). Demand, recipes, levels and pops move the result at every build without a save. Only a moved settled price or a new good at game start needs `uv run ppc start-stock calibrate --save <day-0 save>` (settled prices from the newest five full runs in `graphs/dataset`). `ppc start-stock check [--save <day-0 save>]` says whether the file is current and how far the targets sit from the settled prices.
- Only goods a market has (2026-11-08, Jan: chili in Paris, elephants in Venice, lacquerware in Mexico had start stock, so the goods came into those markets): a vanilla good gets stock only where the market produces it at game start (vanilla's `is_produced_in_market`); PP's own goods (victuals) go anywhere. `start_market_goods.csv` (repo root) lists per market the goods it produces in a new game, union of a day-0 save and one a month in (locations change market on the first monthly tick); a save decides because the model's own production misses about a tenth both ways. Rerun `uv run ppc start-stock presence --save <day 0> --save <month 1>` when the start setup changes which goods a market makes; the test fails on a planned market without a row. 4,077 rows, 3.45 M gold (was 6,550, 3.81 M); 2,473 rows dropped.
- Checked on a day-0 save of the same build: target against settled price, typical miss 31 %, mean +9 % (no added stock 151 %, +132 %; true flows of the save 22 %). Factors from a save of 2026-09-20 still give 31 %, so the table does not go stale with balance edits. Details: `docs/market_rulebook.md` 8e.
- Victuals (2026-11-27, Jan): the common good cut 0.003 -> 0.001 per 1,000 idle peasants (`pp_goods_victuals.txt`; it was 67 % of world victuals in 1342, 99 % in India, 86 % in China, and kept 24+ months of stock at a third of the default price until about 1450). Settled price 0.396 -> 0.54 (the simulator's victuals price at 1362 against the old value) and the output factor 4.337 -> 2.397 (x 0.553: the common good was two thirds of the day-0 make the factor carries), both by hand until a day-0 save of the new build calibrates them; injection 18,336 -> 5,092 victuals. The start planner and the start validator count the common good in each market's victuals supply (`start_simulation.victuals_v2`, `food_sim`), and `NLocation.SUBSISTENCE_AGRICULTURE` 1.20 -> 1.21 covers part of the Tavern food the cut takes. Simulated (scratch sim on run b18a10d6): world stock 21.6 -> 14.2 months in 1343, about 10 from 1347 on; victuals price +46 % from 1352 to 1830 (was +86 %); world people in 1836 -5 %, India -4 %, China -2 to -5 %. Not tested in game.
- In game, first version (no ceiling cap, median settled prices), 13 months against the same build without: no errors; stock 27 -> 39 months of supply at once (without 2 -> 6); world price / default 0.67 at month 6, 0.52 at 10, 0.46 at 13 (without 0.87, 0.74); monthly moves 8.9 % falling to 3.8 % (without 4.9 to 3.8); unmet pop demand 7.1 vs 9.5 % at month 10; tax paid -27 %, wanted (Jan: people were making money on inflated prices); food, people and constructions unchanged. Not measured past 13 months: the AI's first-decade building.

## Ship Upkeep (2026-10-11, Jan)

- A ship's monthly upkeep is the value of its maintenance goods at default market prices. Vanilla charges the category
  price (prices/02_units.txt: heavy 1, light, galley and transport 0.5) doubled every age of the ship type
  (`NUnit.BASE_SCALE_SHIP_DOUBLE_PER_AGE`, an integer multiplier: 0 makes ships free, no other growth rate exists), so an
  age-6 three-decker cost 32 for goods worth ~11.5 and an age-1 ship less than its goods; the goods only moved it by
  their market price deviation.
- `uv run ppc ship-upkeep apply` writes `in_game/common/prices/pp_ship_upkeep.txt`: one `<unit_type>_maintenance` add
  per navy unit type (vanilla unit-specific prices add to the category price before the age doubling), so that
  (category gold + add) x 2^(age index) = the basket value; units vanilla already prices get `TRY_REPLACE:` with their
  sailors kept. The define stays 1. For the new prices it also writes their `<price>_cost_modifier` types, icons (the
  category's vanilla maintenance icon) and names (`pp_ship_upkeep_modifier_types.txt`, `..._modifier_icons.txt`,
  `pp_ship_upkeep_l_english.yml`; the game logs "Missing modifier type for price" without them). `ppc ship-upkeep
  check` must report the files current (`tests/test_ship_upkeep.py`); rerun apply after a game update or a goods price
  change.
- The goods market percentage and maintenance efficiency still apply on top. The AI spends a fixed share of income on
  its navy, so cheaper late ships mean larger AI navies. Not tested in game.

## Clove Demand by History (2026-12-23, Jan; not tested in game)

The good `cloves` stands for the fine spices (cloves, nutmeg, mace). History by weight: about a quarter of the world's
pepper around 1515 (2,200 t to 9,000 t), cloves alone about 500 t a year around 1700. In the runs the pops wanted
0.1-1 unit a month until 1752 (pepper use 6-50), then 27-34: a pop asks for a good its market does not make only when the
markets its owner knows supply more than the age's `known_goods_demand_threshold`, and cloves never reached it.
- Courts buy cloves from the start (`config/slider_demand.toml`, 6 % of the European and the Islamic / Indian court
  basket, 2 % of the East Asian one, taken from cloth, jewelry, lumber, beeswax and livestock); court demand has no such bar.
- The bar: 4 in every age, 2 in age 6 (2026-12-24, next section; ages 1-4 had vanilla's 100 to 40 for a day).
- Pop demand per head: cloves x1.5, pepper x2 of the values before that day (`config/pop_demand.csv`), and the fashion fades
  late, `global_cloves_pop_demand` / `global_pepper_pop_demand` -0.5 in age 5 and -0.75 (cloves -0.85) in age 6 (`age/pp_age_adjustments.txt`):
  history bought about the same amount of fine spices all through, the game's pop demand grew twentyfold. Region rows for cloves South East Asia 3, South Asia 2, Middle East 1.5,
  East Asia 0.5 (`config/pop_demand_regions.csv`).
- Kitchens cook cloves in two dishes: pulao (rice) and harisa (wheat and mutton). Harisa is led by wheat because, at the prices
  of runs bc694a42 and 9522d7d2, that version is the cheapest dish for 200-330 kitchen levels in 1402, 500 in 1502, 700 in
  1602 and 450-1,900 in 1837, mostly in Europe early; led by mutton it would take 110-140, 620, 750 and 3,000-4,600.
- The spice trade event (`prices.8`) asked for about 594 units a month each of cloves and pepper: see the next section.
- Pulao, a rice dish with cloves in the Cookshop and the Public Kitchen beside khichdi with pepper (same plain value): the
  kitchens are the larger buyers of pepper all game, now of both spices.
- Expected world use a month (run bc694a42's countries, no price or supply response, pulao taken as half of the pepper
  dishes): cloves about 6 in 1502, 7 in 1602, 20 in 1702, 40 in 1802, 55 in 1837; pepper 13, 21, 20, 37, 49. History, by
  the value share of 40 goods, lies at 5-11, 10-20, 16-33, 15-30, 9-18 and 14-29, 18-37, 31-62, 40-80, 37-74.

## Goods Known From the Start, Late Goods Held Back (2026-12-24, Jan; not tested in game)

`known_goods_demand_threshold` is one number per age for every good: a pop asks for a good its market does not make only
when the markets its owner knows supply more than that a month. The mod makes far less of the luxuries than vanilla, so
vanilla's 100 / 80 / 60 / 40 kept Europe's pops from pepper and cloves until 1637 and from incense until 1550-1600, and
at the fall to 4 in 1637 coffee, tobacco and cocoa opened everywhere at once (17-45 % of the wish met in 1642).
- `age/pp_age_adjustments.txt`: the bar is 4 in ages 1-5 and 2 in age 6. Goods history took up later are held back by
  their own age lines, against vanilla's: coffee -0.75 in ages 3 and 4, -0.25 in age 5; tobacco -0.5 in age 4, 0.5 in
  age 5; cocoa and chili -0.5 in age 4; firearms -0.75 in age 2, -0.5 in age 3 (`tests/test_age_goods_demand.py`).
- `config/pop_demand_regions.csv`: coffee and cocoa x0.05-0.15 in South, South East and East Asia.
- Tea has no line of its own in age 4: East Asia drinks it from the start and an age line is world-wide.
- Calculated on run a3068a3e's supply, prices and discovery (`pp_workspace/known_goods_bar_2026-12-24`, `cells.py` then
  `final.py`; open or shut right in 97-99 % of markets for these goods): all pop demand by value +10 % in 1342, +5 % in
  1402, +2-3 % 1452-1632, -1 % after 1637. In the first two decades most of it is furniture (178 units wanted, 55 made).
  Pepper, cloves, saffron and incense stand at a third to two thirds of their default price before 1637.

## Event Demand in Proportion (2026-12-23, Jan; not tested in game)

Events add goods demand to markets through the baskets in vanilla's `goods_demand/from_events.txt` and the DLCs' files (129
baskets). Their amounts fit vanilla's volumes; the mod makes far less of many goods (in the runs the Triangle Trade asked for
three times the world's sugar and eleven times its tobacco, the spice trade for fifty times its cloves). `event_demand.py`
(`uv run ppc event-demand apply|check`, part of finalize) writes `goods_demand/zz_pp_event_demands.txt`: every amount at most
a share of what the world makes in the event's time, never raised (135 amounts limited).
- `config/event_demand.toml`: a fixed basket 10 % of world production over all its markets; a basket that scales with people
  at most the world's average use per person on top of theirs; a basket that lowers demand half of that.
- `config/event_demand.csv`: per basket its year, number of markets, people scale and an optional own `share`. A basket an
  event uses without a row stops the build (new ones after a game update).
- `config/event_demand_reference.csv`: world production by year, `uv run python tools/event_demand_reference.py <run> <run>`;
  redo it when volumes move much. The coffee, tea, sugar and tobacco events of 2026-12-11 stay off.

## Classes, Labour Yards and Peasant Demand (2026-11-30, Jan)

Jan's aim: an economy of many peasants is worth less, one with burghers, laborers, soldiers and clergy more. Measured
on run 89baf926 (1602, share of all people): burghers Western Europe 3.5 % / East Asia 1.5 % / South Asia 1.2 %,
laborers 29.6 / 14.0 / 11.3, soldiers 1.8 / 0.55 / 0.47, clergy 2.1 / 1.2 / 1.2, nobles 0.68 / 0.62 / 0.54 (no
difference, so nobles are not touched), peasants 62 / 79 / 84.

- **Class effects up** (`pop_types/pp_pop_adjustments.txt`, hand-authored; "double it, or even more"): soldiers'
  maximum control by their share 1.0 -> 3.0; laborers' development by their share 0.003 -> 0.006; burghers'
  development and building establishment speed by their literacy 0.25 -> 0.5 and promotion speed by their share 0.001
  -> 0.002; clergy's conversion and assimilation speed by their literacy 0.25 -> 0.5. Not raised: burghers' trades per
  burgher (trade capacity was tuned on its own) and the clergy's teaching (world literacy is above its band).
- **Labour yards a little earlier and stronger** (`[production_labour.producers]`): every crew breaks even at 1.35
  gold of labour (0.27 of the default; was 1.5), the AI's gate opens at 1.42 (`margin_by_good.manual_labor` 0.74, was
  0.67), `open_share` 0.29. Outputs follow from the inputs' settled prices (about +11 %). Western Europe's labour price
  was 1.37 in 1502 and 1.52 in 1552, East Asia's 1.30 in 1702.
- **Carters off horses:** the Hired Labour Yard's carters take livestock 1.2 + legumes 1.2 + lumber 1.6 (horses 1.2 +
  lumber 1.6). The yards took about 17 % of Western Europe's horse demand in 1702 with three months of stock and a
  fifth of demand in short markets; livestock and legumes stand at a quarter of their default price.
- **Peasants buy half** (`peasant_demand.py`, `uv run ppc peasant-demand apply|check`, `[peasant_demand] cut = 0.5`,
  `goods/zzz_pp_peasant_demand.txt`): one `demand_multiply = { peasants = 0.5 }` inject per good peasants buy (cloth,
  fish, leather, masonry, weaponry and wheat included). The first version, a negative `peasants` add line with seven
  decimals, did nothing in Jan's run a76f6be2: **the game silently drops a number with more than five decimals**
  (four new-game starts, 2026-11-30: -0.0010000 and -0.000750 ignored, -0.00050 honoured, no log line; a test now
  fails on any such number in the mod). Injected add and multiply lines both merge with the good's own. Peasants are
  about two thirds of the demand for millet, fruit and olives and three quarters of wheat's at game start, so those
  goods lose about a third of their pop demand.
- **Colonies** (same day, Jan: "give colonies even more raw material output, and a little bit more money to the
  overlords"): a colonial nation's `global_raw_material_output` 0.5 -> 0.75 (four times a normal country's RGO at the
  base of -0.75, was three times; `subject_types/pp_colonial_nation.txt`), and its payment to the overlord
  `subject_pays_colonial` scaled gold 0.025 -> 0.05 (`prices/pp_colonial_tribute.txt`; a vassal pays 0.2; about 1-2 %
  of a colonial power's income before, 2-4 % now).
- None of this is tested in game; no run yet. Watch: control and development in Western Europe against Asia, yard
  levels and the labour price by region, the horse price, the prices of the basic goods, tax bases (lower peasant
  demand lowers prices everywhere), Great Britain (84 % peasants, it loses like Asia).

## Pop Demand Table (2026-12-08, Jan's demand overhaul; seed = today's game, not tested in game)

One table owns the pop goods demand (`pop_demand.py`, `uv run ppc pop-demand apply|check`, run by finalize before the
start market stock; spec `pp_workspace/demand_overhaul/SPEC_v1.md`).
- `config/pop_demand.csv` (`good,mode,nobles,clergy,burghers,laborers,soldiers,peasants,tribesmen,slaves,
  threshold_upper,threshold_lower,note[,threshold_by_type]`): mode `set` = the eight numbers are the FINAL base per needs
  unit and the wealth gate (`threshold_upper` for nobles / clergy / burghers, `threshold_lower` for the rest, empty =
  none; the optional last column overrides one pop type, e.g. `burghers=1.5`); mode `keep` = vanilla + the mod's other
  layers, untouched (the staple foods, camels included). A good not in the table is untouched too.
  `config/pop_demand_regions.csv` (`good,scope,key,factor[,confidence][,note][,source]`; the optional columns are kept
  by the file and ignored by the writer; scope continent / sub_continent / region / climate / winter / topography, `set`
  goods only; the game has no vegetation scope): **a row owns its good's block of that scope** (since 2026-12-08): the
  goods copy carries one block of that scope with exactly the table's keys, vanilla's block of the scope is dropped,
  and a hand-written mod file that still writes the scope for that good is a problem (`apply` reports it, finalize
  stops); scopes without a row stay as vanilla and the mod make them (lumber keeps vanilla's winter and mountains: its
  base is 0, no rows). An unknown key (vanilla map definitions, vanilla + mod climates, vanilla + mod topographies) is
  an error. The 62 researched climate / winter / topography rows came from
  `pp_workspace/demand_overhaul/geo/pop_demand_geo.csv` (lumber skipped; cloth's 8 rows replaced by the sourced ones,
  plus hot_semi_arid); removed for them: the fur winter and climate blocks of the TRY_INJECT in
  `pp_goods_adjustments.txt`; vanilla's winter blocks of coal, salt, cloth, fur, beeswax and the mountains rows of coal
  and fur are replaced by the table's. `[pop_demand] pops_pay` = `NPop.POP_NEEDS_INCOME_SCALE` (marker block in
  `pp_defines_adjustments.txt`).
- Write form: every vanilla goods file defining a `set` good gets a same-name copy (the writer of the
  `location_potential` copies, `raw_material_placement.goods_copies`; `02_produced_goods.txt` is new) where that good's
  own `demand_add` / `demand_multiply` / `wealth_impact_threshold` are replaced by ONE plain `demand_add` (all eight types)
  and one gate block. Nothing else may write those keys for a `set` good: `pp_goods_adjustments.txt` lost its silk /
  elephants / salt / lumber demand lines, `[stockpile_prices.pop_demand]` is empty (a `set` good there is an error), the
  peasant pass skips `set` goods (11 staple goods left); `apply` reports any file that still does and finalize stops.
  So the engine sees no multiply on a `set` good: right whether it applies adds and multiplies in file order or not.
- The numbers of `REPLACE:pop_demand` are 1 for every `set` good (written by the pass; measured: the engine does not
  apply them, membership is what counts). A `set` good with demand outside the list is an error.
- Numbers: at most five decimals, none negative, a non-zero value below 0.00001 is an error. `pop_demand.effective`
  evaluates the goods folder like the engine (fixed point x1e5, multiplies truncate, injects append); the seed is its
  result for the build of 2026-12-08, so the compiled demand equals the old one in all 648 good x pop type cells
  (`tests/test_pop_demand.py`).
- Start market stock reads the table for `set` goods (no list factor, multiplies folded in); `pop_factor` of 18 goods in
  `start_market_stock.csv` was scaled by old / new nominal flow that day (= what `ppc start-stock calibrate` gives
  against the same save); the plan moved in 5 rows by 0.1.
- To swap in a sized table: overwrite the two CSVs and `pops_pay`, then `uv run ppc pop-demand apply` (or `ppc build`),
  `uv run pytest tests/test_pop_demand.py`, and `uv run ppc start-stock calibrate --save <day-0 save of the new build>`
  once a new game exists (the nominal start demand changes with the table; until then the old factors apply).
- Open, for one in-game look: the pop needs tooltip of a noble and a peasant for a `set` good that has a vanilla
  multiply (coal, beer, fur) shows exactly the table's base; `POP_NEEDS_INCOME_SCALE` changes the estates' "pop" expense.
- **Sized table** (2026-12-08): `pops_pay` 0.68; the simulator that sizes the tables lives in
  `pp_workspace/demand_overhaul/sim` and re-sizes in under a minute.
- **Third table, the cultural layer** (`pop_demand_groups.py`, written by the same `ppc pop-demand apply|check`):
  `config/pop_demand_groups.csv` (`good,scope,key,factor,confidence,note,source`), scope religion / religion_group /
  culture / culture_group / clergy_religion / clergy_religion_group / country; `factor` is a plain multiplier on that
  good's pop demand for the group (1 = none). Only `set` goods; keys checked against vanilla objects; country rows
  only for tags that exist at game start (the setup's countries); factor 0..5 (0..10 for the clergy scopes: vanilla's
  clergy wine 10); at most five decimals. Engine (tooltips "x$VAL$"): religion
  group x religion, culture groups x culture, clergy group x clergy religion are multipliers, the written value is the
  factor; `global_<good>_pop_demand` sums over all country modifiers and multiplies by 1 + sum, so country rows are
  written as factor - 1 (additive with the ages' lines). A row is the final value of its good in that object's block;
  other entries stay. Write form: religions the literacy pass replaces get the line inside its copy
  (`literacy_sources.plan(..., carry)`); objects that have the block get a REPLACE copy of the merged object in
  `<folder>/zz_pp_pop_demand_groups.txt` (pinned like every REPLACE in `tests/vanilla_replace_pins.csv`); objects
  without it an INJECT of one block. Countries: static modifier `pp_national_tastes_<TAG>` ("National Tastes"),
  added once on `on_game_start` (`on_action/pp_national_tastes.txt`); factor 1 writes nothing.
- To change a factor (or swap in a new table): edit / copy `config/pop_demand_groups.csv`, `uv run ppc pop-demand
  apply` (it reruns the literacy pass), `uv run ppc vanilla-pins record` when a new object gets a REPLACE copy (the
  pin test lists it), `uv run pytest tests/test_pop_demand.py tests/test_literacy_sources.py`.
- In-game check still open for the third table: a REPLACE of a culture / culture group / religion group is honoured
  (only religion replaces are proven); an INJECT of the block into an object without one works; a noble's pop needs
  tooltip shows Religion / Culture / Clergy at the table's multiplier; the national modifier shows in the Country row
  as x(1 + sum) with the age line; it survives forming a new tag.

## Literacy Demand and Development Decay (2026-12-09, Jan; not tested in game)

Jan: too many subsistence peasants late; demand should rise with literacy and development from the mid game on, slowly
enough that buildings and estate income can follow. Study: `pp_workspace/demand_growth/estate_money_and_demand_slope.md`
sections 5-6 (run ac3b60ce).

- **Average literacy** (`average_literacy` static modifier in `pp_country_modifiers.txt`, strength = the country's
  average 0..1): `global_pop_demand` 0.5, `global_books_pop_demand` 1, `global_medicaments_pop_demand` 1,
  `global_paper_pop_demand` 0.5, `global_glass_pop_demand` 0.5. People-weighted average literacy in run ac3b60ce 3.9 %
  (1342), 7.1 % (1604), 11.9 % (1834; W Europe 19.3, East Asia 10.5), so all goods +2 / +4 / +6 % (W Europe +10 % in 1834).
  The game has no per-good LOCAL demand modifier: per good only the country line exists, per location only all goods.
- **Development decay** -0.0001 -> -0.00008 a month per point (development static modifier;
  `[worldbuilder.improvement_development] decay_per_point` follows it, a test checks both). Replay with the gains of
  run ac3b60ce held fixed: +0.5 points by 1442, +2.7 by 1834. Prosperity (mostly stored food) is about half of all
  development gain, land improvements a quarter, flat all game.
- `DEVELOPMENT_SCALE_ON_DEMAND` stays 0.04: development's demand factor is linear from a high start (21 world, East
  Asia 27), so a raise lands on the early game as much as the late one and favours East Asia.
- Side effect: a larger goods bill lowers estate wealth; fewer estates reach full wealth (39-52 % of noble, clergy and
  burgher pops in 1834) and the deficit factor takes back part of the raise.

## Promote Industry Table (2026-12-08, Jan's demand overhaul; not tested in game)

One table owns the industry types of the Promote Industry system (`industries.py`, `uv run ppc industries
apply|check|pin`, run by finalize after the pop demand pass, before the text passes). Mechanics:
`pp_workspace/demand_overhaul/industry/mechanics.txt`; proposal and sources: `industries_proposal.csv`, `history_notes.txt`
in the same folder.
- `config/industries.csv` (`industry,goods,output,pop_demand,once_per_country,location_modifier,country_modifier,
  advance,name,description,note,color`): goods space separated (may be empty); modifiers `key = value` pairs separated by `;`;
  color = three hsv numbers. 22 industries: vanilla's luxury and beverages are split (glassmaking + fine_ceramics,
  brewing + viticulture) and 14 are new; `output` 0.05 (vanilla's `industry_promotion_output`) for every industry with
  goods, pop_demand per industry (0.05-0.25; mines and smelters 0); bespoke lines on seven industries (metalwork build
  efficiency, paper literacy, naval ship build speed, apothecaries disease resistance, arms artillery cost, tobacco tax
  efficiency, studs heavy cavalry reinforce cost); agrarian_improvement and land_reclamation have no goods list, only
  a location line. Four proposal keys were renamed because vanilla uses them as text keys already (glassworks ->
  glassmaking, tobacco -> tobacco_monopoly, mining -> mines_and_smelters, forestry -> managed_forests): the industry's
  name is the text key `<industry>`, its description `<industry>_desc`.
- Checks: every good exists and sits in at most one industry, every good of a vanilla industry is in one; every
  modifier key exists (vanilla, DLC, mod modifier types) in the right category (location / country); no merchant
  capacity line (it crashed the AI valuation on a static modifier); numbers at most five decimals; names unique, no
  numbers in the text; colours distinct; an industry key must not be another vanilla text key.
- Write form: `in_game/common/industry_types/01_industries.txt`, a same-path copy that replaces vanilla's file wholesale
  (the only form that removes vanilla's luxury and beverages; the table is the single source). Text: new keys in
  `main_menu/localization/english/pp_industries_l_english.yml`, vanilla keys (the six kept industries, the
  `game_concept_industry_promotion_desc`) in `localization/replace/english/pp_industries_l_english.yml`; a text equal
  to vanilla's is not written (Furnishings). `tests/industries_vanilla_pins.csv` pins vanilla's 01_industries.txt,
  readme.txt and industry_types_l_english.yml (`ppc industries pin` after porting a game update).
- How grants stack in the engine: per grant the area's locations owned by the granting country get
  `local_<good>_output_modifier = output` per good (RGOs and buildings), and the country gets
  `global_<good>_pop_demand = pop_demand` per good **per grant** (measured in run 4d1153be: Yuan's three luxury grants
  gave x(1 + 3 x 0.5)). Hence **once per country**: every industry carries `allow = { NOT = { has_industry_promotion =
  industry_type:<self> } }`, so one country holds each industry in one area only and the demand line cannot stack.
  Several industries in one area stay possible.
- Gate, one rule for all 22 industries (2026-12-08, Jan: simple and foolproof; not tested in game): an industry can be
  promoted when the country holds its `advance` OR one of the industry's own goods is PRODUCED in a market present in
  the country (`any_market_present_in_country` + `is_produced_in_market`; traded goods do not count). An industry
  without goods (improved husbandry, land reclamation) needs its advance alone. The whole gate stands in `allow` next to
  the once-per-country rule, so the picker greys the industry out and names the reason; `potential` stays vanilla's and
  nothing is hidden. The industry's description ends with the rule in plain words (its advance by name, its goods).
  - Advances: city building (towns and their craft charters) for textiles, guild crafts, glass and goldsmiths,
    breweries, vineyards; metallurgy for ironworks; weapon guild for arms; paper guild for paper; ship building for
    naval stores; apothecary for apothecaries; ranching for studs; mining law for mines and smelters; the mod's heavy
    plough for improved husbandry; windmills for land reclamation (all first age); regulated sericulture farm (age 3)
    for silks; trapiche sugarcane farm (age 3) for sugar works; global trade (age 4) for tea, coffee and chocolate;
    chartered companies (age 4) for spices; and three new advances of the mod (`advances/pp_industry_advances.txt`,
    text `pp_industry_advances_l_english.yml`, each under the production root of its age's institution, AI weight 100,
    one small line of its own so the card is not blank, the description names the industry): Forest Reserves for the
    Fleet (age 2, banking; ship build speed) for managed forests, Tobacco Estanco (age 4, global trade; tobacco output)
    for the tobacco monopoly, Royal Manufactures (age 5, manufactories; cheaper industry promotion) for furnishings and
    porcelain and lacquer.
  - Industries of common goods (cloth, dyes, masonry, tools, iron, coal) are open from the start wherever those goods
    are made; the advance matters where they are not.
  - Checks: every industry names an advance that exists and, from the second age on, hangs under an institution; the
    generated `allow` has exactly the rule's shape.
  - Not re-checked once granted: a grant made while the good was made in the market stays when the market loses it.
- Extra lines re-sized the same day, because the AI values a country tax line above everything, literacy in small
  countries and development in one-location countries: tobacco tax efficiency 0.0005 (0.01), paper area maximum
  literacy 0.2 (1), land reclamation area monthly development 0.0001 (0.0005).
- To change: edit `config/industries.csv`, `uv run ppc industries apply`, `uv run pytest tests/test_industries.py`.
- Open, for one in-game look (one test game, mechanics.txt section 7 lists the steps): `has_industry_promotion` is
  valid in `allow` and does not revoke the industry's own grant if the engine re-checks `allow` later; an industry
  without goods loads, shows in the picker and applies its location line; the bespoke blocks merge with the generated
  lines (tooltip "For locations in area" / "For country"); the AI ever picks a no-goods industry (its score counts
  only valued modifiers, likely 0); the concept text shows.

## Start Levels Set by Hand (2026-12-08, Jan's demand overhaul; not tested in game)

`[worldbuilder.start.building_levels]` in `constructor.toml` (`start_simulation.set_start_levels`, run by the World
Builder start stage after the foundations, before the rule and cap trims): building = { location = levels } replaces
every start level the vanilla town presets and setup rows give that building, so it stands at the start only where the
table lists it. A listed location must have an owner and allow the building by rank and rules, and the levels must
survive the start's trims (rules, advance lock, caps); otherwise the build fails. Report:
`artifacts/data/worldbuilder/food_simulation/start_building_levels.csv`, totals in the stage report.
- Only `lacquerware_guild` uses it: vanilla's four Chinese town presets gave 553 levels in 277 locations, far more than
  the new pop demand can keep staffed (observer run d2885ac2: price at the floor, every guild laid off, so the markets
  stopped making the good and pops stopped wanting it). Now 73 levels in 24 locations of 17 markets, about 0.9 x the
  market's 1342 demand / 0.7 a level (`pp_workspace/demand_overhaul/v1/results.md`, "Lacquerware"): per market the
  market centre first, then its other locations that had the guild, by rank and population, at most four levels each;
  Kyoto, Kaesong, Akita, Angkor, Pinya and Martaban had no guild and get it in the market centre.
- Not regenerated (they need a new game's saves): `config/start_job_fill.csv` (the guild's fill share, from saves of
  the 553-level start) and `start_market_goods.csv` (markets that produced the good at the start: the six new markets
  get no start stock of it, the four that lost their guilds still get some). Porcelain is unchanged (296 levels in 285
  locations of 16 markets).

## Schools Run on Books (2026-11-30, Jan)

Jan: rather than capping school levels by technology, make what the schools use dear where the technology is missing.

- **The mechanism is the book price.** Run 89baf926, books in gold (default 5.1): Western Europe 5.2 in 1452, 3.1 in
  1502, 2.4-2.7 from 1527 to 1727; East Asia 4.0-4.9 and South Asia 3.3-4.8 over the same years; equal everywhere from
  about 1750. It is production, not demand: Western Europe wants and makes 4 to 6 times as many books per head as Asia
  and still pays less, because from 1502 its books come from Printing Press Shops (0.5-0.9 books a level a month; 80 %
  of its books in 1602) and Asia's from Scriptoria (0.19 a level; 97 %). Paper shows no regional gap (2.4-3.0 gold
  everywhere).
- **Changed** (`production_methods/pp_culture_maintenance_adjustments.txt`, hand-authored): Village School upkeep per
  level books 0.06 (none), manual labour 0.1 (0.25), beeswax and clay kept; Trade School books 0.12 (0.075), labour
  0.1 (0.25). About the same upkeep at default prices. The Library already runs on books (0.1 + glass), the Society of
  Sciences too.
- **Expected:** a Village School costs about a quarter more to keep without the Printing Press, a Trade School about
  40 % more. World book demand rises by roughly a third (22,000 Village School levels x 0.06 on about 3,500 books a
  month in run 669f8e8e's numbers), so books get dearer first where Scriptoria make them; a school short of books
  works at a fraction (its literacy lines scale with the upkeep it gets). Not tested in game, no run yet.
- **Watch in the next run:** the book price by region, unmet book demand, Village School and Library levels in Asia
  against Europe, whether the AI answers with Scriptoria and Printing Press Shops, literacy by region.
- **Seen on the way, not looked into:** 67-81 % of Western Europe's shop-made books come from the shop's Old Ways
  Scriptorium recipe, not from the printing recipe.

## Naval Powers by Geography, Blockade Force, Galleys (2026-12-22, Jan)

Aim (Jan): countries that live by the sea lean naval, the others land; blockades stay stronger than vanilla but take real ships;
not building a navy should hurt. All numbers sized by replay on run ff42658a, no AI response in them.

- **Leaning** (`script_values/pp_seafaring_values.txt`, `auto_modifiers/pp_seafaring.txt`, `tests/test_seafaring.py`): the share of a
  country's people in sea ports (those in the capital's area at 0.6; river ports out), halved or x0.7 where the capital is off the
  coast, + 0.08 per colonial subject; push = 1.5 x (that - 0.35) a month, -0.5..+0.6. The AI splits its military budget by Land vs
  Naval. Replay 1702: England 15 -> 66, Naples 35 -> 68, Denmark 3 -> 45, Venice 94 -> 98, Muscovy 22 -> -41, Austria 8 -> -44.
  A value breakdown prints an auto modifier's name only, so both names carry their description as a tooltip
  (`#TOOLTIP:SIMPLE_CUSTOM,AUTO_MODIFIER_DESC_<key> #L <name>#!#!`).
- **Sea presence** of ships x2 (`global_maritime_presence_modifier = 1` in `pp_country_base_values.txt`): it is what ships pay with.
- **Blockade capacity** per category (`[blockade_capacity]`): galley x2.5, light x1, heavy x4 = 1 : 2 : 4 per ship of an age. Need:
  river port +0.5 (`config/river_navigation.json`), dock line +0.25 per tier in `raw_modifier`. Forts and protected harbours carry
  none: the AI builds almost none, so it would be a player's bonus. The AI values `blockade_force_required` at zero.
- **Galleys** (`[ship_types] galley_age_label`): later galleys carry the age of discovery as their label, because the AI orders
  galleys until its best light ship is of a newer age than its best galley. Unlocks, stats and goods stay.
  In game (two years from run ff42658a's 1752 save): countries past the pinnace laid down 6 galleys, 80 in the run's own five years
  1752-1757; galiot, galleass and Italian galleass still upgrade to the xebec, so the log's "unit cannot progress forward" for
  eight special galleys is noise. The leaning drifts as sized there and in a new game (England 27 -> 47, Muscovy 20 -> 10).
- **Build price** x0.6 (`[ship_types] build_price_factor`). Upkeep stays: the navy budget is a share of income, so cheaper upkeep
  only buys more ships.
- **Research** (`advances/pp_naval_advances_adjustments.txt`): AI weight = seafaring share x 200 on cheaper ports for proximity
  (`port_cost_distance_from_capital_advance`), x 100 on the two sea-route advances. Crown gold a month by the proximity solve on
  run ff42658a, 1602 / 1702 / 1802: ports England 12 / 17 / 33, Venice 33 / 60 / 149, Korea 7 / 37 / 92; sea routes England 7-8 / 7 /
  6, coastal 3 / 3 / 9; the four presence advances together 0-3 for England, 0 for Venice. No weight on ship types: presence
  per gold of upkeep is flat (light ship 0.18 / 0.18 / 0.17 / 0.20 in ages 3 to 6, heavy 0.05), and so are hull and guns.
  In game (three years from run ff42658a's 1602 save): England went straight up the line to the port advance, Venice held it and
  the coastal routes by 1605, inland realms picked as in the run.

## Ship Build Price (2026-11-30, Jan)

Jan: "we reduce ship prices. Make them fair, there should be upgrades ... in consideration to what they do."

- **What was wrong:** the build price doubles every age like the upkeep did (category build gold x 2^(age index)).
  Measured on observer run 9c48e8ee, gold spent per running order: heavy ship
  275 / 539 / 964 / 1,780 / 3,767 for ages 2 to 6, light ship 141 / 274 / 520 / 901 / 1,868 (nominal x about 0.6 from
  modifiers). Hull and cannons grow by a quarter to two thirds an age (heavy 20 / 40 to 60 / 120), so a sixth-age ship
  had three times the guns of a second-age one for fourteen times the gold.
- **Why it mattered:** the AI orders the best type it has and pays it in full before any building. Orders 1752-1837:
  colonial powers tier 4.7 on average at 1,322 gold a ship, Asia tier 2.8 at 451. Colonizers lose 30 % of the fleet per
  five-year window with a naval war and buy it again, so they held as much gold in ship orders as in building orders
  (2.8 against 3.4 months of income; other Europeans 0.8 / 6.4, Asia 0.8 / 16.7) and added building levels at a third
  of the other Europeans' pace on the same surplus share.
- **Rule:** a first-age ship keeps vanilla's price (heavy 200, galley, light ship and transport 100). Every other ship
  costs its category's first-age price x (the value of its construction goods / the value of the first-age ship's),
  at default market prices. Generic lines now: heavy 200 / 247 / 316 / 366 / 572 / 675, light 100 / 132 / 168 / 196 /
  289 / 347, galley 100 / 111 / 133 / 161 / 236 / 286, transport 100 / 125 / 152 / 179 / 282 / 332. Unique ships
  follow their own basket (canoe 8, fishing boat 29; the panokseon's vanilla surcharge is gone).
- **Pass:** `ship_build_price.py`, `uv run ppc ship-build apply|check [--verbose]`. It writes
  `in_game/common/prices/pp_ship_build.txt` (one `<unit_type>_build` add per navy unit type, so that (category gold +
  add) x 2^(age index) = the target; vanilla prices the panokseon this way) and the new prices' modifier types, icons
  and names (`pp_ship_build_modifier_types.txt`, `..._modifier_icons.txt`, `pp_ship_build_l_english.yml`). Rerun after
  a game update or a goods price change; `tests/test_ship_build_price.py` (file current, first-age prices are
  vanilla's, every ship costs its share, a newer generic ship still costs more than the one before but never more per
  hull point, gun or transport room than the first-age ship).
- **Not touched:** sailors, the repair price (`_reinforce`; whether it doubles was not measured), upkeep (already the
  goods' value), regiments (pay and price are linear in men and a man fights better from the fourth age on, so they
  are fair). The upgrade price is a share of the build price (`UPGRADE_COST_SCALE` 0.1), so it falls with it.
- **In game (2026-11-30, a copy of run 9c48e8ee's 1802 save, two months ticked, error log clean):** the AI's new
  orders paid, median, heavy ship age 2 / 4 / 5 / 6 136 / 206 / 335 / 428 gold (orders standing from before the load:
  231 / 928 / 1,769 / 4,152), light ship age 6 193 (2,005), transport age 5 161 (897), canoe 5 (51): the new price x
  the same 0.55-0.63 of modifiers as before. So the per-unit build add is applied before the age doubling.
- **Seen in that test, watch in the next run:** 133 new ship orders in two months against 216 standing ones. Where the
  build price was what stopped a country, the fleet now grows until the upkeep budget or the sailors stop it, so navies
  and navy pay will be larger for those countries. Whether the colonial powers then build more buildings is the thing
  to measure (gold in ship orders against building orders, share of saves above the building line).
- **Expected:** a colonial power's ship orders fall to about a third in gold; late ships are much cheaper for players
  too; navies recover faster after a lost war.

## Starting Technology Ladder (2026-11-25, Jan)

- Peasant food by starting technology (2026-12-03, Jan: the less advanced realms should get less from their land, the
  advanced ones about the same): country base value `global_peasants_food_consumption` +10 %
  (`auto_modifiers/pp_country_base_values.txt`), and one fitting advance at each of the levels 7, 8 and 9 takes 5 %
  back (`advances/pp_x_peasant_food_advances.txt`: `windmills_advance`, `efficient_logistics`,
  `more_merchants_age_of_trad`; their descriptions say why, `localization/replace/english/pp_vanilla_overrides_l_english.yml`).
  At the start groups 9 / 8 / 7 / below eat -5 / 0 / +5 / +10 % (36 / 23 / 17 / 24 % of the world's people; China and
  Delhi group 9). `ppc start-tech apply` copies the lines into the advances it rewrites (windmills, merchant guilds);
  only the generated files may patch mod-created advances (tests/test_advance_tree.py), so the heavy plough was not used.
  Not tested in game. Since 2026-12-04 (Early food set 2, its own section) the base value is +25 %, so groups 9 / 8 /
  7 / below eat +10 / +15 / +20 / +25 % at the start, and the start food model reads the base value and these three
  give-backs by group.
- What: every country of the 1337 setup starts in a group 1..9 and gets the general first-age advances whose level is
  at most its group; group 9 = what a vanilla level-3 country held. Design: `config/starting_technology.toml` (levels,
  `[requires]`, `[research_cost]`, `[ai_weight]`, `[specific_remap]`, `[floors]`, `[caps]`: societies of pops are written at level 1 and hold nothing, as in vanilla). Groups:
  `config/starting_technology_countries.csv` (`tag,group,confidence,basis,note`, one row per country block of
  `10_countries.txt`; a placeholder from the vanilla level until the researched table arrives,
  `tools/start_technology_placeholder.py`). Plain-language rules and the ladder table: `docs/starting_technology.md`.
- Code: `start_technology.py`; `uv run ppc start-tech apply|check [--verbose]`; finalize step of `ppc build` / `ppc
  sync` (after every step that writes advances). Outputs: `in_game/common/advances/zz_pp_start_technology.txt`
  (INJECT of the level; REPLACE with the effective block where the ladder changes requires, research cost or AI
  weight, and where another mod file already replaced the advance: the engine ignores an inject into a replaced block),
  `main_menu/setup/1337/28_pp_start_technology.txt` (partial country blocks, no BOM), `config/starting_technology_buildings.csv`
  (building -> ladder advance -> level) and the reports in `artifacts/data/start_technology/` (countries, removed start
  buildings, setup requirements, `withheld_specific_advances.csv`: tag-gated first-age advances a country on the map
  held with vanilla levels and loses under the ladder, with the blocking ancestor and what it unlocks; culture,
  religion and government gates are not evaluated). `[requires]` (only that section) may also name a specific
  first-age advance: REPLACE with the new parents, no level unless it had one (then remapped); Mali's
  `kouroukan_fouga_advance` under Subject Nations keeps its start reform (load log 2026-11-25).
- Start buildings: the World Builder start stage (`start_simulation.drop_locked`, and `add` for the placement) drops
  and never places a building whose unlocking ladder advance is above the owner's group; it reads the building table,
  not the advance files, so advance edits do not rerun the start setup (`ppc build` / `ppc sync` refresh the table
  before the stage; a table the finalize step changes is applied on the next build). Raising a group and rebuilding
  brings the buildings back (the CSV is in `config`, a World Builder input).
- Engine facts (in game 2026-11-25): an Age of Traditions advance is granted at start when its level <= the country's
  level (none = 0), `allow` / `potential` pass and one parent is granted; a withheld advance withholds its subtree;
  levels are a plain integer compare (5, 6, 8, 9 tested). `INJECT:<advance> = { starting_technology_level = N }` raises
  a vanilla level (2 -> 9 tested; a lower value is untested); `REPLACE:` works. In a country block the LAST level in
  reading order wins (includes expanded in place); a later setup file's partial `countries = { countries = { TAG = {
  starting_technology_level = N } } }` merges and wins. Setup files are UTF-8 without BOM, advance files with BOM. A
  start subject relation is invalid when the overlord lacks Subject Nations (vassal checked; other subject types, laws,
  reforms, privileges and parliament types untested; `setup_requirements.csv` lists what the start countries use).
  First-age cost once that age is past = 17 x (1 + `research_cost`); `ai_weight = { add = N }` adds to the AI score.
- Change a country's group: edit its CSV row and rebuild. The pass fails, naming the tags, on a setup country without a
  row, a row without a setup country, a duplicate or a group outside 1..9.
- After a game update: `uv run ppc start-tech check` and `tests/test_start_technology.py` (new or renamed countries need
  rows, a new general first-age advance needs a level, a changed replaced advance is carried by `apply`), then `uv run
  ppc vanilla-pins record` for the pass's REPLACE blocks.

- Research speed on the writing branch (2026-11-25, Jan: "we disperse this research speed on them ... the AI
  researches these first and our other nations have a head start"; a new game loads clean and the numbers show in
  game, no full run): vanilla's flat 1 research a month becomes base 0.4 plus Written Alphabet 0.2, Scriptorium 0.1,
  Chancery 0.1, Library 0.1, Paper Guild 0.1 (`[research_speed]`, base and shares must add up to 1: groups 8 and 9
  research as before, nobody gains; start research 0.4 for groups 1-5, 0.7 group 6, 0.8 group 7). The pass writes the
  shares as `research_speed` lines into the advances' REPLACE blocks and the base into
  `in_game/common/auto_modifiers/pp_research_base.txt` (a REPLACE of every vanilla auto modifier with
  `research_speed = 1`, copied from vanilla on every build; pops keep 0.1; pinned in `tests/vanilla_replace_pins.csv`).
  The AI puts no value on flat research, so the five advances carry the ladder's highest AI weights (300-200,
  Codified Laws 150 because the Chancery hangs under it; a test keeps them above every gate). The four big gates went
  from research cost 5.0 to 3.0 the same day (Jan: the worst nations should need about 100 years, not 150). Simulated
  catch-up to every institution-free first-age advance, researching nothing else: group 2 99 years, 3 80, 4 72, 5 66,
  6 37, 7 24, 8 10 (`pp_workspace/techstart/speed/`). A bonus per advance researched (`num_of_advances_researched`
  works in an auto modifier's `scales_with`) was considered and left out: a growing global buff that widens gaps.

## Schools (literacy rework, 2026-11-25, Jan)

- Literacy is earned in the location; the country-wide sources are cut by `literacy_sources.py` (`ppc literacy`).
  Hand-written like the Library (disabled footprint blueprints `pp_village_school.yml`, `pp_trade_school.yml`):
  `building_types/pp_school_buildings.txt`, levels and AI weights `script_values/pp_school_values.txt`, triggers
  `scripted_triggers/pp_school_triggers.txt`, upkeep `production_methods/pp_culture_maintenance_adjustments.txt` (the one
  place for the provisional amounts), advances `advances/pp_school_advances.txt`, texts `pp_schools_l_english.yml`.
- Village School (clergy, every rank): peasant, laborer and soldier literacy caps, monthly literacy, the promotion speed
  the Library had. Levels: 1 (Village Schools, Renaissance tree) + Printing Press + Common Schooling (Confessionalism
  tree, country modifier `pp_village_school_levels`) + an Education of the Masses policy that teaches the common people
  (`pp_educates_the_masses`). Trade School (burghers, towns and up): burgher cap, monthly literacy, the Library's burgher
  room. Levels: 1 (Reckoning Schools, Banking tree) + a specialization town right (`pp_has_specialization_town_rights`,
  every PP charter and rights by name; `tests/test_schools.py` keeps the list whole). Both open to estates (clergy,
  burghers pay for their own pop type's buildings); AI weights 30 + 2 per 1,000 people / + 10 per 1,000 burghers, max
  150, / (owner income + 10); since 2026-12-24 the Village School also by payback ("Schools by Payback"). Library: upper-class caps only, no promotion or room; its weight follows nobles, burghers
  and clergy (`pp_library_ai_weight`).
- Clergy, laborers and peasants are full `REPLACE:` copies in `pop_types/pp_pop_adjustments.txt` (pinned): whether an
  injected `literacy_impact` replaces vanilla's block or adds to it is not established, and the laborers' vanilla
  production efficiency line could only go in a replace. Clergy literacy teaches (`local_monthly_literacy`), peasant
  literacy brings peasant estate power and, since 2026-11-28, land and less food ("Literate Peasants: Land and Food"
  below). Not tested in game; icons are vanilla placeholders.

### Education pyramid and institution spread on estate literacy (2026-11-27, Jan; not tested in game)

- Pyramid: the Trade School needs a Village School in the town (`allow`). The Library has levels by rank
  (`pp_library_max_level`: 1, town 2, city and megalopolis 3); a University needs two Library levels in its location
  (`pp_library_levels >= 2` in `allow`, read only when it is built). The **Academy of Sciences**
  (`pp_academy_of_sciences`, `building_types/pp_school_buildings.txt`) stands in the capital: one level per three
  Universities of the country, at most ten (two per three, at most twenty, since the rework below; four per three, at
  most forty, since the half steps of 2026-11-29;
  `pp_academy_university_levels`, a walk over the owner's locations that runs for the capital only), research speed per staffed level through `capital_country_modifier` and, since 2026-11-28
  (Jan: a small country-wide bonus, never the country's main source), half a point of maximum literacy for every
  class per staffed level (`global_<class>_max_literacy = 0.5` for the six classes, 0.25 since 2026-11-29; five points at ten levels; run
  bd7d9616: nine countries built it from 1692, six levels at most, 18 in 1837), unlocked by
  `pp_academy_of_sciences_advance` (Scientific Revolution tree). Until the rework below it was gone when the capital
  moved (`remove_if`) and had `location_potential = { counts_as_capital = yes }` like vanilla's Chancery. The
  University's AI weight (`pp_university_ai_weight`) gets a push once the owner holds that advance; the Society's own
  weight is in the rework below. Icons are vanilla placeholders.
- **Society of Sciences rework (2026-11-28, Jan; not tested in game).** Run 2ae8dd7a: 23 countries could build it by
  1837, 6 did (14 of 50 levels); it had no AI weight and the engine values its research at about +2.8 against a cost
  term of about -0.0055 x the price (-39 to -61 at the age's expensive price, 7,200 / 11,250), so rich countries with the
  advance never built it; England lost its 4 levels in 1808 when London changed owner for a moment (`remove_if`).
  Jan: "If they are rich, they should be building it. It should be very expensive ... each level costing more and
  more, so it's a good money sink, giving literacy for big empires ... they need to come in slowly also."
  - Levels: two per three Universities, at most twenty (`pp_academy_university_levels`, walk for the capital only),
    and one at a time: `max_levels` is also capped at the levels standing + 1 (`pp_academy_next_level`; the engine
    counts a level under construction against max_levels, as for the logistics buildings). Build time 1,095 days.
  - Price: own key `pp_academy_of_sciences_price` (`prices/pp_school_prices.txt`, 10,000 gold) with
    `increase_per_level_cost = 1.0`: level n costs 10,000 x n before construction efficiency, cumulative 10k / 30k /
    150k / 550k / 1.2 M / 2.1 M at 1 / 2 / 5 / 10 / 15 / 20 levels. Since the night of 2026-11-28 (Jan: "Reduce base
    price by a really big amount, down to 10,000, but increase scaling"; run b46dfe26: 3 levels in the world, the
    richest countries with the advance held under 30,000 gold, Britain 23,600); 30,000 and +50 % a level before.
  - AI weight `pp_academy_ai_weight` (an AI-side weight: the engine values the building at almost nothing; Jan asked
    for it): 0 unless the location is the capital, the owner has the advance, the Universities allow another level and
    the owner's gold covers the next level's price plus 1.5 x tax base (the AI's own readiness reserve,
    `pp_academy_gold_spare`); then 0.02 x the next level's price (200 to 4,000, about 3.7x the cost term). Not divided
    by income. `tests/test_schools.py` checks each rule.
  - Capital rule: no `remove_if`, no `location_potential`; `allow = { is_capital = yes country_has_no_other_copy_of_building }`.
    The engine applies `capital_country_modifier` only for the current capital's buildings,
    so levels outside the capital stand without effect and are kept (a cap below the
    standing levels removes nothing). A capital lost for a while: the levels come back to work with it. A capital
    moved for good: the old Society idles and the one-per-country rule blocks a new one until it is destroyed or the
    capital returns. A new owner whose capital it becomes uses it if it has no Society of its own.
  - Twenty staffed levels: research speed +40 % and maximum literacy +10 for every class country-wide (per level
    unchanged: +2 %, +0.5).
- **Research from literacy and the Society, stronger (2026-12-11, Jan; not tested in game; replaces the numbers for
  the same things below and above).** Run da027a62: the ten leading countries hold 66 % of the general tree (research
  points) in 1837, all small states; England, France, Castile 58-61 %. Large countries research about 3 points a month
  late (flat 1 x about +200 %), of which average literacy (7-16 %) gave +8-19 points and the Society +8 (England: 3
  University sites, 4 levels, advance held from 1702; France and Brandenburg held it and never had 2,500 gold).
  Now: `average_literacy` `research_speed_modifier` 2.0 (1.2); the Society +10 % research per staffed level (2 %);
  its cap two levels per University site, at most forty (2 x floor(2 x sites / 3)). Replay on the run's own literacy
  and Society levels (no AI response; scratchpad replay.py): England 61 -> 64 % of the tree, Castile 58 -> 61,
  Venice 65 -> 71, Papal State (12 University sites) 69 -> 82, large Asian countries +1. What keeps large countries
  slow is outside these numbers: few University sites, the Society's advance arriving after 1700, poor crowns.
  Same day: the Society's advance sits under Global Trade in age 4 (Scientific Revolution, age 5, before): the large
  countries of that run hold the Global Trade root 1617-1627 (England, France, Castile), Brandenburg 1677, Sweden 1712,
  against 1692-1732 for the old place; history: Lincei 1603, Royal Society 1660, Paris 1666, Berlin 1700, Stockholm 1739.
- **Society of Sciences local effects, cap 30, capital education weight (2026-12-17, Jan; not tested in game).** In
  the 1797 save of game 22958ba6 London (482k people) held 21 Society levels and no Library level, so no University
  could stand there (it needs four Library levels); 174k of its 407k peasants were idle with no idle burgher or
  laborer. Cause read from the script, not tested: the Library's and University's weights are divided by the
  owner's income and nothing prefers the capital. Now `pp_capital_education_weight` (300 in the owner's capital) is
  added AFTER the income divide on the Village School, Trade School, Library and University. Society: at most thirty
  levels (forty; all thirty cost 612,000 gold); per staffed level in the capital literacy speed 0.001 and promotion
  speed 0.0005, country-wide disease resistance 0.003; a country with a Society hires more scientists, philosophers
  and doctors as artists (`society` in `[hire.*]`, `config/art_types.toml`). Jan left out: estate literacy caps in the
  capital, Institution Promotion (`promote_institution_chance`; trade carries institutions). Found and not changed:
  Societies taken with conquered capitals stand without effect and pay upkeep (England: Cologne 4, Aachen 2, Liege 2).
- **Society of Sciences half steps (2026-11-29, Jan; not tested in game; replaces the numbers above).** Run 0f0a5482:
  5 levels in the world at 10,000 x n. Jan's rule: half the effect per level, twice the levels and everything that
  feeds the cap, so each step is half as large and the full build-out gives the same; the price is cut to what the AI
  can pay.
  - Levels: twice the old cap, 2 x floor(2 x University sites / 3), at most forty (`pp_academy_university_levels`;
    1 site 0, 2 sites 2, 3 sites 4, 12 sites 16), still one at a time; 548 days a level (1,095 before).
  - Since 2026-12-12 (Jan): 3,000 gold, `increase_per_level_cost = 0.4` (level n = 3,000 + 1,200 x (n - 1), all forty
    1,056,000), research +6 % per staffed level (10 %). Not tested in game. Before:
  - Price: 2,500 gold (`pp_academy_of_sciences_price`), `increase_per_level_cost = 0.2`: level n costs
    2,500 + 500 x (n - 1), level 16 10,000, level 40 22,000, all forty 490,000 (the old twenty cost 2.1 M). Why: the
    AI can only pay what it holds, about 3 x its tax base.
  - Per staffed level: research speed +2 % (2026-11-30, Jan; +1 % before: six levels gave Great Britain under 3 % more research in 1837), maximum literacy +0.25 for each of the six classes, local cultural
    influence 0.125; upkeep books, paper, glass 0.25 and tools 0.1. Employment per level unchanged
    (`religious_building_employment`). At forty staffed levels: +40 % research, +10 literacy per class, as before.
  - AI weight: `pp_academy_gold_spare` = owner's gold - next price; the 1.5 x tax base reserve is gone (run 0f0a5482:
    21 countries had the advance and room, none met price + reserve; the AI keeps about 3 x its tax base and builds
    only while its gold stands at 3 x tax base or more). Weight 200 + 0.02 x the next price (250 to 640; 200 is the
    size at which the run's five levels were bought, 0.02 x 2,500 alone is not proven).
  - Replay, not an in-game test: each country's gold per five-year snapshot (the AI builds only at 3 x tax base and
    buys what it can pay): the old rule gives 4-5 levels in run 0f0a5482, the run built 5. The new numbers give
    55-78 levels in 18-20 of the 22 countries with two or more University sites in that run (France 3-16, the Papal
    States 12, Castile 3-4, Hungary 0-3, Milan 0-6; the low figure counts only months seen at the buffer), and
    112-129 levels in 26-28 of 31 countries in run 2ae8dd7a (Great Britain 16, Spain 16, Two Sicilies 16-24).
    5,000 x n gave 18 levels in 12 of 22.
- Game start: `[worldbuilder.start.foundations]` (constructor.toml, `start_simulation.lay_foundations`) gives every
  location with a start University two Library levels before the invalid rows are dropped, and the advance lock leaves
  those rows alone (Gladzor). All 23 historic Universities stay.
- Spread: `script_values/pp_institution_spread.txt` replaces vanilla's channel values. They read
  `pp_institution_literacy` = (0.8 x literacy of nobles, clergy and burghers by size + 0.2 x literacy of all people;
  all people where the estate numbers read nothing) x the rank factor (rural 0.1, town 0.6, city and megalopolis 1.5);
  the trade value (market centres) reads it without the rank factor. Vanilla's coefficients are kept. The estate
  numbers are hidden location modifiers `local_pp_<estate>_literacy` (pop type `literacy_impact`) and
  `local_pp_<estate>_share` (`pop_percentage_impact`); nobles and burghers are full `REPLACE:` copies for it now.
  After the owner embraced, every institution reads `pp_institution_control_spread` (reading x 0.006, at most 0.3 a
  month x control; vanilla flat 2): `in_game/common/institution/*.txt` are same-path copies of vanilla with that one
  line changed (`tests/test_institution_spread.py` fails when a game update changes them; copy them anew then).
- Numbers from a forward simulation on run b18a10d6 (`pp_workspace/literacy/rank_spread_sim`, set R5): market centres
  and towns and cities about twice as fast as before, rural land as slow or slower; years to half a region's people
  W Europe about 73 (92 before), China about 207 (338). Risks: Asia catches up faster (its upper classes read as well as
  Europe's), small rural realms without a town may never reach the embrace threshold, and if the estate modifiers read
  nothing in game the rule falls back to all people x the rank factor (rural then far slower than before). Check a
  location's modifiers ("Literacy of the Nobles") in game.
- **Late trade x1.5 (2026-12-03, Jan: the later institutions should jump from trade centre to trade centre a bit
  faster; not tested in game).** `institution_trade_spread_value_late` (ages 5-6: Manufactories, Scientific Revolution,
  Military Revolution, Enlightenment, Industrialization, Levee en Masse) = development x 0.006 + reading x 0.015
  (vanilla 0.004 / 0.01; early 0.03 / 0.1, mid 0.01 / 0.025; the neighbour channels only halve from early to late).
  Only market centres read trade. Sized with `pp_workspace/institution_trade_sim` (monthly spread on run 879afa56's own
  5-year snapshots, calibrated to the run: late institutions x3.3 for the growth modifiers it does not model, error 3-5
  points of share): Scientific Revolution in half of the market centres' people S Asia 1772 (base 1822, run 1832),
  SE Asia 1787 and E Asia 1797 (never), Middle East 1757 (1807), W Europe 1692 (1702); Enlightenment still nowhere in
  Asia, Middle East centres 1827. Over the calibration range (x3.0-3.6) S Asia 1762-1787, E Asia 1787-1812. x2 put
  E Asia at 1767 and the Enlightenment in South Asia's centres by 1817. The trade term is threshold-like (one centre
  with the institution pulls its partners), so x1.5 already moves Asia from never to the late 18th century. Food side
  effect (food_advance_absolutism -3 % peasant food and -0.0015 decay comes with the Scientific Revolution): replay
  world 1,046 -> 1,056-1,060 M in 1837, S Asia +2-5 M. `TUNED` in `tests/test_institution_spread.py` holds the
  coefficients that differ from vanilla.

### Literacy speed x0.4, Library against University, Trade School levels (2026-11-27, Jan; not tested in game)

- Measured on run b18a10d6 (`pp_workspace/literacy/rise_speed`): a raised cap was nine tenths reached 15-20 years
  after a Village School level, about 10 after a Library; a schooled place gained 0.55-0.65 points a year (England and
  France 0.15-0.2 as countries, the fastest campaigns about 1). Sources there: Village School a third, teaching clergy
  a quarter, Library a sixth, country-wide a sixth. So every speed x0.4: `[speed]` in `config/literacy_sources.toml`
  (factor 0.08 from vanilla, the small ones x0.4, base rate 0.002), Village and Trade School 0.004, Library 0.008,
  clergy `literacy_impact` 0.008, print shop 0.002, gymnasium 0.008. Expected: ten points in about 35-40 years.
  NOT reached by the cut (still vanilla's size, `artifacts/data/literacy_sources/left_out.csv`, 121 speed lines):
  religious order callings, the peasant cabinet action, two character traits, the writer artist, four parliament
  issues, two town rights, Jesuit college and about 30 unique or event buildings, about 40 timed event modifiers. Each
  is rare or local, but one of them is worth ten to thirty Village School levels now; Jan has not decided on them.
- Library = how high (estate caps per level, institution growth); University = how fast (`local_monthly_literacy`
  0.03, about four Library levels; no literacy cap and no institution growth any more), plus what it had (migration,
  promotion, room for the classes) and its place under the Society of Sciences.
- Trade School: +2 levels with a specialization town right (3 at most; was +1).
- Two tiers of speed (Jan, later the same night): passive country-wide sources (advances, religions) keep the hard cut
  (x0.08 of vanilla); what a country chooses (societal values, laws and policies, reforms, estate privileges, religious
  aspects and schools: `[speed] active_folders`) x0.4 of vanilla (0.1 -> 0.04, one such choice is worth ten Village
  School levels everywhere). Flavour (unique and event buildings, timed modifiers, traits, gods) is never touched; the
  few chosen sources in left-out folders (parliament issues, peasant cabinet action, religious order callings, two town
  rights) keep vanilla's numbers. The University gives burghers and nobles 5 maximum literacy again (was 10, then 0).

### Education buildings in half steps (2026-11-29, Jan; not tested in game)

- Jan: the education buildings were not aligned, the first level should be cheap, the Village School too strong per
  level; halve what a level gives, double the levels and what feeds them. Per level (old -> new):
  - Village School: price 225 (age-2 price, every level) -> own key `pp_village_school_price` 60 +
    `increase_per_level_cost` 0.25 (60, 75 ... 165; eight levels 900 = four old); levels 4 -> 8 (base, Printing Press,
    Common Schooling `pp_village_school_levels`, education policy 1 -> 2 each); lower-class literacy 10 -> 5, speed
    0.004 -> 0.002, promotion 0.002 -> 0.001, laborer room 1 -> 0.5; upkeep beeswax 0.015, clay 0.05, labour 0.25;
    workers 0.05 -> 0.025 clergy.
  - Trade School: 225 -> `pp_trade_school_price` 60 + 0.25; levels 1 / 3 -> 2 / 6 (specialization right +2 -> +4);
    burghers 10 -> 5, speed 0.004 -> 0.002, room base 2.5 -> 1.25 (+ the job room give-back 4 x 0.025); upkeep books
    0.075, beeswax 0.025, labour 0.25; workers 0.025 burghers.
  - Library: 115 (age-1 price) -> `pp_library_price` 35 + 0.25; levels rural / town / city 1 / 2 / 3 -> 2 / 4 / 6;
    upper-class literacy 5 -> 2.5, speed 0.008 -> 0.004, institution growth 0.125, cultural influence 0.05, room halved;
    upkeep books 0.1, glass 0.025, no paper (was paper 0.2, books 0.5, glass 0.1: 1.5 % of its price a month, the
    others 0.2-0.5 %); workers 0.1 -> 0.05 clergy.
  - University: expensive age-2 price 900 -> `pp_university_price` 450 flat; levels 1 -> 2; needs 4 Library levels (2);
    burghers and nobles 5 -> 2.5, speed 0.03 -> 0.015, promotion, migration, cultural influence and room halved, upkeep
    halved; workers 0.025 clergy. The Society of Sciences still counts University sites, so a second level does not
    raise its cap. Start: `[worldbuilder.start.foundations]` lays four Library levels under the 23 historic Universities.
  - AI weights unchanged. Prices in `prices/pp_school_prices.txt` are final gold (the stockpile file does not touch them).
- Findings in run 0f0a5482 (scratchpad `edu`, not in the repo): level caps never bind (Village Schools 8,745 of 63,098
  possible levels in 1837, 23 % of eligible locations have one, only 24-39 % of school sites at their cap; Library 3,617
  of 24,520; University 245 of 1,020 sites). Gold stops schools: the crown builds only with spare gold above 3 x tax base
  (rate about 0 below half a school's price, rising steeply with spare gold / price); estates need 2 x the price (450) and
  the median clergy estate holds 11-78 gold. Estates pay about half the Village Schools (crown 52 %, tribes 27 %, clergy
  20 %; Trade School crown 50 %, tribes 44 %); Library and University crown only. The weight / (income + 10) does not
  predict crown building; workers and upkeep never stop it. Before the change every level cost the same (no
  `increase_per_level_cost`), and prices did not move with the age.
- Replay on the run's own money (country x 5-year period, build rate by spare gold / price read from the run; holdout on
  alternate periods reproduces today's builds within 2-8 % per building): Village School levels x1.7-1.9, Trade School
  x2.1-2.6, Library x1.6-1.8, University x1.3; world literacy in 1837 12.1-12.8 % (13.3 % in the run). Weak point: the
  price response is read across countries (richer against poorer), not from a run with other prices; if only the estates
  respond the world ends at about 10.5 %, if nobody does at 9.6 % (below the 10-20 % band). Watch Village School levels
  and world literacy in the next observer run.

### Literacy sources (the cut, same day)

- Jan: literacy is earned by local buildings, so the country-wide sources are cut. `config/literacy_sources.toml` +
  `literacy_sources.py`, `uv run ppc literacy apply|check` (a finalize step of `ppc build` right after the ladder).
- Rule of 2026-11-26 (Jan: research follows the country's average literacy, which tracks the learned estates only if
  commoners read as little as in history): a positive all-class cap `global_max_literacy = X` becomes
  `global_{nobles,clergy,burghers}_max_literacy = X` at vanilla's value (`[split]`; added to an estate line the same
  block already has); zero and negative caps stay for everyone. Exception, the commoners' base (`[split_exceptions]`):
  Written Alphabet keeps 2 for everyone and gives each estate 3 (vanilla 5). The estate keys are country modifiers
  (`category=country` in vanilla's modifier types, like `global_max_literacy`). The estates' start
  (`[estate_start]`): Guilds burghers 5 -> 20, Improved Religious Organization clergy 5 -> 20 (both written by the
  ladder). Lower-class caps country-wide (`global_<peasants|laborers|soldiers>_max_literacy`): x0.4 to whole numbers
  (10 -> 4, 5 -> 2, at least 1). Every `local_*` cap is not touched. Speed (`global_/local_monthly_literacy`) on the
  same sources: to a fifth (0.1 -> 0.02, 0.05 -> 0.01), and the base rate is halved (`[base_rate]`: Written Alphabet
  and Educated Bureaucrats 0.01 -> 0.005). All literacy speed is flat points a month; the game has no base rate and
  no percentage modifier for it.
- Scope: generic advances, the Innovative societal value, laws and their policies, non-country reforms, estate
  privileges, religions, religious aspects and schools. Each changed object is written whole as a `REPLACE` into
  `<folder>/zz_pp_literacy_sources.txt` (pins in `tests/vanilla_replace_pins.csv`); objects another generator already
  replaces (`written_alphabet`, `educated_bureaucrats`, `guilds`, `organized_religion` by the ladder, `legal_code_law`
  by the RGO redirects, `printing_press_advance` by hand) carry the rule at their own source and the pass checks them
  (`rgo_cost_redirects.py`'s text copy cannot move an all-class cap to the estates and fails if one appears).
- Left out on purpose (`artifacts/data/literacy_sources/left_out.csv`): country, culture, religion and region
  advances, country-specific reforms, unique and event buildings, gods, timed event modifiers.
- Not tested in game (2026-11-25): the mod never replaced religions, religious schools or the societal value before.

### Literate Peasants: Land and Food (2026-11-28, Jan; not tested in game)

- What: the peasants' `literacy_impact` (`pop_types/pp_pop_adjustments.txt`, REPLACE copy) adds
  `local_population_capacity = 10` (10,000 people of arable land at full literacy, flat like every capacity source) and
  `local_peasants_food_consumption = -0.3`, plus the marker `local_pp_literate_peasant_land = 10` (the same land;
  `modifier_type_definitions/pp_school_modifier_types.txt`). Why: schooling should pay off on the land; "a little bit"
  of land (Jan), the food line carries most of it.
- Engine rule: a pop type's
  `literacy_impact` goes into the location's own modifier set at strength = that type's size-weighted average literacy
  there (0..1), not scaled by the type's share or size; the block accepts location modifiers only (both lines are
  Location in script_docs `modifiers.log`). The growth pass applies it (pop-type loop) before the capacity getter, so the
  land counts for free land / overpopulation. Caveat from the notes: the literacy update was not seen to mark the
  location's modifier node dirty, so the strength follows literacy whenever something else rebuilds the node.
- Sizing (replay model on run 2ae8dd7a): peasant literacy 4.9 % world-wide in 1342, 15.8 % in 1837: on average +0.5 %
  of capacity in 1342 and +1.6k land per location in 1837; peasant food -1.5 % in 1342, -4.7 % in 1837 (about +45 M
  people by 1837 from the food line). The land is the same 10 for a tiny location as for a large one, hence small.
- Land bars: `arable_land_bar.py` reads the marker (`pp_land_bar_literacy`), shows it as its own capacity row
  ("Literate Peasants", linked to the literacy concept) and takes it out of Natural Arable Land, so the rows still add
  up to the engine's capacity. The farm caps and `pp_townsfolk_capacity` read only the flat total (nothing to change).
- Start model: the start simulation and validator do not model pop literacy (pops start at their literacy cap, which
  comes from country sources the model does not read), so they leave both lines out: about +0.5 % capacity and -1.5 %
  peasant food at game start.
- Text: one sentence in the Village School's description. Tests: `tests/test_literate_peasants.py`,
  `tests/test_land_script_values.py`.

### Literacy and Disease Resistance 2026-11-28 (Jan; not tested in game)

- What: the `average_literacy` static modifier (`pp_country_modifiers.txt`, strength = the country's average literacy
  0..1) carries `global_disease_resistance = 0.25` (Jan: "On average literacy is the best spot"; no per-class lines).
  Run 2ae8dd7a: +0.011 world-wide in 1347 (Western Europe +0.011, East Asia +0.020), +0.015 in 1502, +0.031 in 1702,
  +0.048 in 1837 (England +0.052, Korea +0.086, Venice +0.13). Compare: a Public Health advance +0.11 / +0.13, vanilla's
  medicine advances +0.03 to +0.07, Segregate the Infected +0.15.
- Black Death kept from getting weaker (Jan): the bubonic plague's start resistance (`main_menu/setup/1337/19_diseases.txt`,
  same-path copy of vanilla, two numbers) Europe 0.1 -> 0.08, the Asian and African regions 0.4 -> 0.37: cut by about
  twice what literacy adds in 1347, still below the 0.5 at which the plague's stagnation and R0 cut start. The Great
  Pestilence and the other diseases keep vanilla's start; the Americas gain at most +0.006 by 1502 (literacy 2-3 %).
- Engine (EU5 1.4.9): the modifier resistance of a location is max(0, its
  local sum) + the owner's global + rural (non-city) + the disease's own modifier, clamped to 0..
  `NDisease.MAX_INTRINSIC_DISEASE_RESISTANCE`; so a negative local line never cancels a global one. How it combines
  with the stored per-disease resistance of the setup and enters mortality and spread was NOT traced (no disease
  simulator in the repo). First-order estimate if deaths scale with (1 - resistance): Europe's Black Death loss 34.9 %
  -> about 35.2 % (resistance 0.10 -> 0.091), the Great Pestilence about 0.5 % fewer deaths in the Americas.
- Text: one sentence in the literacy concept (`game_concept_literacy_desc`). Tests:
  `tests/test_literacy_disease_resistance.py` (the line and its bound, no pop-type lines, the setup copy against vanilla).
- **Later plague waves milder, the Black Death a little deadlier (2026-12-09, Jan; not tested in game).** Run ac3b60ce:
  besides the Black Death (~75 M dead) two global bubonic waves, 1547 (~67 M) and 1829 (108 M). Changed: mortality
  `{ 0.45 0.55 }` while `situation:black_death` has not ended (spawn included), `{ 0.34 0.42 }` for every later outbreak
  (was `{ 0.40 0.50 }` always; `[[worldbuilder.compat.replacements]]` in constructor.toml); literacy line 0.25 -> 0.5;
  Sanitation 0.11 -> 0.17, Vaccination 0.13 -> 0.20. Engine: resistance never
  scales mortality, deaths = fated x mortality x (1 + impact modifier), survivors become stored resistance, and the leak
  (0.0002 a month) runs only where there is no outbreak; a wave ends at about 0.85-0.9 total resistance through the
  plague's own stagnation roll. Wave model `pp_workspace/plague_sim/psim.py` (calibrated on run ac3b60ce: a new wave
  strikes once the people-weighted median room 1 - stored - modifier resistance in the Old World core reaches about 0.37,
  up to 24 years later; deaths about mortality x room x people where it reaches). 16 seeds: Black Death 78 -> 86 M
  dead, the 1500s wave 70 -> 59 M, no later global wave (base: one in 1816-1832, about 104 M); the peak room after the
  1500s wave stays at 0.29-0.32. Resistance sources delay waves, only mortality makes one shallower; doubling literacy
  alone moves the late wave a decade and cuts it to about 91 M, the late advances alone remove it.
- **Later plague waves halved (2026-12-10, Jan: "make the plague later hit less"; not tested in game).** Run c1778a60:
  one synchronised bubonic wave 1611-1622 from the Caucasus to Japan killed 43.6 M (Western Europe 16 %, Eastern
  Europe 17 %, South Asia 8 %), about ten times any real outbreak of the period (Italy 1629-31 and Naples 1656 about
  1 M each); every run has one such wave, its date set by when resistance runs out (0b1f90e6 1571, 34 M). Later
  outbreaks `{ 0.17 0.21 }` (`{ 0.34 0.42 }`); the Black Death unchanged. Wave model, 8 seeds: the 1500s wave
  60 -> 30 M, the late wave about 89 -> 44 M, timing unchanged. Without the 1611 wave run c1778a60 would have had
  about 829 M in 1837 instead of 786 (estimate, pp_workspace/run_c1778a60/plague_1600).

## Literacy Conditions and Sources 2026-11-28 (Jan; not tested in game)

- Why: an audit of every script reader of literacy (vanilla, DLC, mod) against the rework's levels (run 2ae8dd7a,
  1837: all people 18.8 %, clergy 78, burghers 75, nobles 66, commoners 16-23; England 21, the largest states 5-32):
  vanilla compares the country's average with 30-55, which the mod reaches only in micro states. Jan: read a specific
  pop type, aim for historic timing, "check that this works"; rein in country and culture advances "though not as
  much as our general rein-in", the discriminated-culture penalties, and "catch everything" at compile time.
- **Conditions** read one pop type in the capital (the engine has no country-level class literacy; `any_pop` in one
  location), thresholds in `scripted_triggers/pp_literacy_condition_triggers.txt`, the learned classes' literacy as
  `pp_learned_literacy` (location, 0..100, `script_values/pp_literacy_condition_values.txt`, from the estate modifiers
  of `pp_institution_spread.txt`). Each change sits in the file's existing writer: `[[worldbuilder.compat.replacements]]`
  (Royal Society decision, church_aspects.txt, imperial_examination_events.txt, estate_buildings.txt),
  the navigation patch of `00_catholic.txt` (`constructor.toml`), `disaster_growing_pain.py` `CONDITIONS` (revolution,
  Aspiration for Liberty: a condition-only copy, its vanilla file pinned in `tests/disaster_vanilla_pins.csv`). Each
  replacement must match exactly (game updates fail the build). Timing: `tools/literacy_condition_timing.py <runs>`
  (any_pop = the largest pop literacy of the type, as the engine reads it):

  | Condition | Old | New | Run 2ae8dd7a | Run bd7d9616 | History |
  |---|---|---|---|---|---|
  | Royal Society (ENG/GBR, age 5 from 1637, + a philosopher or Wren/Boyle) | capital average > 50: never | capital burghers >= 55 | London from 1627, so 1637 | the same | 1660 |
  | Sola Scriptura literate realm (`.12`, else `.13`) | country average > 30: 1 of 7 reformed states | capital burghers >= 40 | first 1522, 4 of 7 reformed states with 20+ locations, median 1567 | first 1517, 13 of 18, England 1607 | literate Protestant realms, 16th c. |
  | Revolution, literacy branch (age 6 from 1737, Enlightenment embraced; GP branch unchanged) | average > 55: no state with 20+ locations | capital burghers >= 80 or laborers >= 35 | 51 of 154 states with 20+ locations (median 1747), England 1797, 8 of the top 20 | 60 of 156 (1737), England 1787, 10 of 20 | 1776-1848, the leading states |
  | Aspiration for Liberty, literacy branch (age 6, stability < 20, absolutist) | average > 50: none | capital burghers >= 85 or laborers >= 40 | 43 of 154 (median 1772), 5 of the top 20, England never | 55 of 156 (median 1762), England 1812 | early 19th c. |
  | Local Schools (peasants' estate building) | average > 20: England 1802, median 1722, 51 of 154 | country average > 8 | England 1617, median 1642, 118 of 154 | England 1607, median 1642, 127 of 156 | parish schools 16th-17th c. |
  | Scholars' calling zeal | country average / 12 | capital learned / 20 | median of the 20 largest capitals 28-75 from 1402 to 1802: 1.4 to 3.8 | | vanilla late about 4 |
  | Imperial examination candidates | country average / 4 | capital learned / 8 | the 20 largest capitals' median 45-80 from 1602 to 1802: +6 to +10 | | vanilla late about +10 |

  Left as they are (they scale a reward or pick a place): character and art values (golden century, succession
  crisis, mission events), satisfaction scalings, `order_by`, the Enlightenment/Scientific Revolution birth (European
  University towns above 30: 21 in 1502, 96 in 1752), `flavor_eng.126.c` (97 % of British people at 3+).
  Granada's `flavor_gra.23` (>= 40) stays: Granada reaches 42 by 1702 in run 2ae8dd7a. Tests:
  `tests/test_literacy_conditions.py`, `test_disaster_growing_pain.py`.
- **Reformation** (six full runs, reformed share of Latin Christendom in Europe by 1602): 0.165 and 0.347 in the two runs
  with vanilla-like commoner literacy (5d232536, 97a9c752, German peasants 26-30 %), 0.186 / 0.159 / 0.335 / 0.267 in
  the four with low commoner literacy (b18a10d6, defb89f2, bd7d9616, 2ae8dd7a, 7-13 %): no measurable effect of the
  rework, about two thirds of history (a third), too weak in Germany (26-43 % against a majority), the Low Countries,
  Bohemia and Hungary in most runs, too strong in Italy (8-27 %), large rollback after 1600 (reformed states 45 -> 15
  by 1652 in four runs). Change: `literacy = neutral` (the engine's per-pop multiplier, formula unknown) and R0 x (0.75
  + 0.005 x `pp_institution_reading`) in both movements, so literacy counts through the place's reading (0.75 .. 1.25,
  mostly the learned classes); boom, Trent and fallthrough phases +65 % of vanilla, the two later phases +40 % (were
  +25 % each; Jan the same day: "a little bit" stronger in general).
  Rollback after 1600 (six runs, 5-year snapshots 1517-1712, reformed states that stopped being reformed): 172 flipped
  while 80-100 % of their people and estates were still reformed (clustered 1600-1635, Saxony, Mecklenburg, Brandenburg,
  Bohemia, Wurttemberg; in bd7d9616 two of them turned Hussite with 93-97 % Lutheran people: a state conversion to the
  emperor's faith), 68 as subjects of a ruler of the other faith, 19 following a non-reformed majority, 149 gone
  (annexed, mostly one-province tags). The people follow the state: their reformed share is 0.24 after 25 years and 0.07
  after 50 (median). Most likely Enforce Religious Unity (hre.txt, emperor only, once the Reformation situation ended);
  not changed (Jan). Proposal for Jan: let it target only states with at least 40 % of the emperor's faith (vanilla's own
  rule for converting by choice). Side effects: the HRE stays mixed, emperors keep their gold, fewer reformed states
  flip back.
  Assumption: the share follows R0 less than linearly (saturation, state conversions); expected about +15-25 % reformed
  people by 1600, not measured.
- **Sources**: `config/literacy_sources.toml` `[groups.*]` cover everything the general rule leaves out, each with one
  factor set (all-class cap kept for everyone, the estates keep vanilla's value; lower-class caps; speed; penalties x0.4),
  `[exempt]` for deliberate exceptions; `ppc literacy apply|check` fails on any vanilla or DLC object with a literacy line
  that nothing covers (`vanilla_writers`, 348 objects today). Groups: specific (country/culture/religion/region advances,
  country-specific laws, reforms, privileges, bureaucracies; keep 0.6, lower 0.6, speed 0.2), events (static modifiers,
  traits, artist types; 0.6 / 0.6 / 0.4; Invite Foreign Cleric 0.33 -> 0.04 explicit), choices (cabinet actions,
  parliament issues, callings, gods, avatars, holy sites, town rights; 0.6 / 0.6 / 0.4), schools (culture, religion,
  estate, town, foreign buildings; inject, speed 0.08: Jesuit College 0.1 -> 0.008), wonders (unique, capital, event
  buildings; inject, speed 0.2: 0.25 -> 0.05). Buildings get an `INJECT` that adds the difference (the building pipeline
  injects into the same objects); every other group writes whole `REPLACE`s into `<folder>/zz_pp_literacy_sources.txt`
  (pins in `tests/vanilla_replace_pins.csv`). Objects a mod file defines whole are left to it (listed in
  `left_out.csv`). Culture status (`[culture_status]`, written between markers into `pp_defines_adjustments.txt` NPop):
  ignored -5 -> -2, discriminated -15 -> -6.
- Load order, established from the saves (2026-11-28): a mod `REPLACE` / `TRY_REPLACE` applies even when its file sorts
  before the vanilla file that defines the object, so the mod's files load after vanilla's and the file name orders only
  the mod's own files. Evidence: `caravan_stop` runs the mod's `pp_caravan_stop_maintenance` from 1352 in runs 2ae8dd7a,
  bd7d9616 and defb89f2 (REPLACE in `pp_gold_to_jewelry_buildings.txt`, vanilla in `unique_buildings.txt`); the Hansa Town
  Hall's upkeep fell to a third with its `TRY_REPLACE` in `pp_hansa_maintenance.txt` (before `unsorted_building_inputs.txt`;
  0.38 gold a level in 1352 of run 2ae8dd7a, 1.09 in defb89f2 before the change). The game logs show no duplicate or
  missing-target messages for any of the twelve such blocks. So the gymnasium, the Reformation's 30-country limit and the
  other ten ran as written; nothing was moved (a first move of three buildings the same day was undone). Injects: none
  measured; the same layer order makes the 39 early `TRY_INJECT`s work, not proven. `main_menu/common/X` and
  `in_game/common/X` are one database. `tests/test_replace_load_order.py` guards the real silent failures: an override
  of a key nothing defines (a `TRY_` is a no-op) and a plain redefinition of a vanilla object (rejected as a duplicate).

## Hansa Members (2026-11-25, Jan)

- The AI Hansa (HSA, a landless building country) never gained a member in any run: the AI's only peacetime routine
  for offering a subject relation skips every subject type that cannot be annexed, and vanilla's `hanseatic_member`
  has `can_be_annexed = no` (as have tributary, march, trade company and others; the AI gets those only by peace deal
  or script). `subject_types/pp_hanseatic_member.txt` is a `REPLACE:` copy with `can_be_annexed = yes` and annexation
  blocked for good (`annexation_min_opinion` and `annexation_stall_opinion` 1000, opinion stops at 200;
  `annexation_min_years_before` 1000), no `annexation_speed` line. Port it on game updates (vanilla pin).
- Side effects: a player Hansa sees an Annex action that always refuses; an AI Hansa that wins a war may demand
  membership in the peace deal; the Hansa's rivals see the option to guarantee a member's independence.
- Not tested in game. Open: the routine takes candidates from the AI's conquest wishes, which are scaled by military
  strength against the target, so a Hansa without ships and soldiers may still find none. Who may join is vanilla's
  rule in the same file (a town or city, fewer than five locations with subjects, opinion of the Hansa 100): 92
  independent countries at 1342 in run 5023bdba, 34 of them in the two German regions.

## Hansa Military Buildings (2026-11-25, Jan)

- Jan: the Hansa's two military buildings work like its merchant houses: levels from the town's development and from
  the League's advances, dear to build, cheap to keep, and the town gains too ("not a parasitic relationship").
  Not tested in game. Both are `REPLACE` blueprints (`hanseatic_shipwright_guild.yml`, `hsa_burgtor.yml`).
- Where: only the League builds them (`country_potential`, `allows_hanseatic_federation_buildings`), only in a town,
  city or megalopolis whose owner is its member (`allow`, `owner = { is_subject_of = scope:actor }`, tooltip
  `pp_hansa_member_town_tt`; the guild also needs a port). Membership sits in `allow`, never in `location_potential`
  (vanilla's guild had it there, and the engine removes a building whose potential fails after an owner change): a
  building that stands stays, `remove_if` takes it only when the location has no owner or its owner is at war with
  the League. Vanilla's Burgtor needed a city, the advance `hsa_hanseatic_fortifications` (age 2) and an owner of the
  League's culture group; it stands from the start now, in member towns of any culture.
- Levels (`script_values/pp_hansa_building_values.txt`): Shipwright Guild 1 + development / 20 + the owner's
  `hanseatic_shipwright_guild_max_level` (vanilla's `hsa_hanseatic_shipwrights`, age 2, and `hsa_mastery_of_the_sea`,
  age 3), 5 at most; Burgtor 1 + development / 25 + the owner's `pp_hsa_burgtor_levels`
  (`hsa_hanseatic_fortifications`, age 2, a `TRY_REPLACE` copy without its `unlock_building`, and
  `hsa_regularized_contributions`, age 5), 4 at most (`advances/pp_hansa_advances.txt`; vanilla 1 to 2 and 2).
  Lübeck, Hamburg and Bremen (development 32, 27, 24) allow two levels of each at the start.
- Price: own keys, 513 in the blueprint -> 1,000 gold (`zz_pp_building_price_stockpile.txt`), `increase_per_level_cost`
  1.0 after `[building_scaling]` x0.75, so levels cost 1,000 / 2,000 / 3,000 / ... before the goods and efficiencies
  (the merchant republic reform's foreign build efficiency about halves it for the League).
- Upkeep: a quarter of vanilla's per level since 2026-11-27 (a third before; see "Hansa Survival") in the unique methods `pp_<building>_maintenance` (one vanilla guild level
  cost the League 0.5 to 1.4 gold a month in run 5d232536, a Burgtor level about 1, on an income of 13 to 20). Staff
  250 a level (vanilla 1,000 laborers, 500 soldiers): five guild levels would have taken half of Lübeck's laborers,
  and a `modifier` block gives nothing without workers (the guilds of run 5d232536 stood empty from about 1500, when
  Lübeck had no laborers left). The Burgtor has `shutdown: never`.
- Per staffed level, the League gets: guild 10 sailors a month, one ship slot (both vanilla) and
  `gold_to_building_owner` 0.5 (the dues on shipped goods; the League paid its wars from such a levy); Burgtor 10 men a
  month (vanilla 5). The town gets: guild harbour suitability and repair (vanilla), `local_sailors` 0.005 and
  `local_monthly_development` 0.002; Burgtor garrison and defence (vanilla) and `local_manpower` 0.005. Both carry
  `raw_modifier free_building_levels = 1` and `ai_construct_weight` 100 / (builder income + 10).
- Start, three towns at two levels each: about 60 sailors and 60 men a month (pools of five years) and 3 gold; vanilla
  gave 20 sailors and no men before the age 2 advance.
- Open: whether `gold_to_building_owner` pays a landless owner as written (vanilla uses it on two buildings); whether
  the AI League builds the levels (500 gold for it is three years of income) and raises ships and regiments (it planned
  a navy of zero in every run); the guilds' workers in towns that run out of laborers.
- `tests/test_merchant_houses.py` (`test_hansa_buildings_in_member_towns`, `test_hansa_advances_give_levels`).

## Hansa Survival (2026-11-27, Jan)

- Jan: "buff the Hansa a little bit more ... they shouldn't always die ... their trade a bit more profitable ... reduce
  their special building maintenance by a bit". In observer run defb89f2 the AI League died as in every run: its
  Kontors went in peace deals (vanilla `disband_kontor` lets any winner close every Kontor of the loser, also those in
  neutral third countries; three of four start Kontors gone by 1347, Bruges about 1500), all its merchant capacity
  came from them, and the Town Hall (2.3 to 3.4 gold a month, no capacity) drained 1,760 gold into the bankruptcies of
  1547 and 1552. Not tested in game, no run yet.
- Peace deals: `peace_treaties/pp_disband_kontor.txt` is a `REPLACE:` copy of vanilla (vanilla pin) whose
  cost depends on where the Kontor stands. The demand is one per Kontor (vanilla: 0.75 x the peace cost of its town,
  any Kontor of the loser). Jan, same day: closing Kontors in other countries must stay possible, raise the war cost
  instead. So every Kontor can still be picked; in a town of the winner (`scope:winner`) or of one of its subjects the
  cost stays 0.75 x, in any other town it is 2 x the town's peace cost (`if` / `else` inside the cost's `add`).
  Select trigger, antagonism, potential, effect, AI desire and the player text stay vanilla. A first version that
  hid Kontors in third countries (f6cc9d2b) was replaced.
- Members' opinion: `subject_opinions = 50` in the `overlord_modifier` of `pp_hanseatic_member.txt` (the opinion an
  overlord's subjects have of it; vanilla's Livonian reform gives 25), so a member can reach the opinion of 100 that
  the guild and the Burgtor need (`need_good_relation`). No pulse or event. The members' opinion of the League was
  never measured (not in the save tables); whether the modifier counts once or per member is not known.
- Upkeep: Kontor 2.5 vanilla levels per step (was 3.5 like the Trade Office and Fondaco, which keep it); Shipwright
  Guild and Burgtor a quarter of vanilla per level (was a third); Town Hall a third of vanilla
  (`production_methods/pp_hansa_maintenance.txt`, hand-written `TRY_REPLACE:hanseatic_town_hall_maintenance`, vanilla
  pin; the Town Hall blueprint is an INJECT and keeps vanilla's method).
- Tax base share (2026-11-27, Jan, same day, later: "another little buff to the Hansa"): the Kontor's `modifier` block
  carries `scaled_gold_to_building_owner = 0.01`: each staffed step pays the League 1 % of the host town's tax base
  (after control) a month, so it earns where its host towns prosper without running a market itself. The engine
  creates this gold (the host keeps its tax; checked on run b18a10d6), pays it only from `modifier`, and the AI counts
  it as plain gold, so the AI League wants Kontors in rich towns more. At the start Kontors of run defb89f2 (London,
  Bruges, Novgorod, Bergen; 7 steps) it is about 1.3 gold a month; a four-step Kontor in a town with a tax base of 100
  pays 4. Vanilla's banking office takes 2.5 % per office. Not tested in game.
  (`test_kontor_earns_a_share_of_its_host_towns_tax_base`.)
- Trade: Kontor merchant capacity per step 2 -> 2.3 (+15 %; market centre 1 -> 1.15), most of the fifth cut on
  2026-11-25 back for the Kontor only.
- `tests/test_merchant_houses.py` (`test_kontor_cheaper_to_keep_and_more_capacity_than_the_other_houses`,
  `test_town_hall_upkeep_a_third_of_vanilla`, `test_members_think_well_of_the_league`,
  `test_kontors_demanded_only_in_the_winners_towns`).

## Army Cost on the Regiments (2026-11-29, Jan)

Jan: "this should protect Europe a little bit and in general decrease their spending, allowing for more spending into
upgrading buildings"; defence should follow the economy ("NATO says 2 % of GDP"), not eat the surplus first.

- **Port buildings (2026-11-29 evening, Jan: "we need to adjust the navy thing, reduce it").** Run 9c48e8ee, every
  large independent country-save 1452-1837: Europe keeps 33 % of income, Asia 43 %. Of those 10 points the navy is
  5.0 (shipyards, docks, forts 5.6 % of income against 2.4 %; navy pay 5.4 / 3.6), buildings that come per location
  3.4 (a European location has 26k people, an Asian one 47k), the army 2.3. The armory gap closed (manpower buildings
  3.7 / 2.7 %, before 14.1 / 7.4), and the AI put the freed upkeep into the port line: 8.7 Shipyard levels per 100
  ships in Europe (1.3 before), Asia 2.4 (1.0). The port line (Dock, Dry Dock, Shipyard, Grand Shipyard, Naval Base;
  one building per port, each tier replaces the one below) now takes a quarter of its goods: a Shipyard about 1.6
  gold a month instead of 6.5. Calculated on that run: Europe's port upkeep 4.4 % of income -> 1.1 %, Asia 1.3 ->
  0.3; the AI spent about 40 % of the armory saving on other upkeep buildings, so expect two of the three points
  net. Demand lost world-wide: tar about 7 %, victuals 9 %, naval supplies and tools 4 %, lumber 2 % (all stood at
  0.5-0.75 of default price in 1837). Ships keep their upkeep (the value of their goods). Not tested in game.
- **The rule (Jan): money must stop military expansion before manpower does.** The AI stops recruiting at whichever
  runs out first, gold room or manpower room. While manpower runs out first, the army grows with every armory, the
  manpower target (sized to the army) is never met, and the AI keeps turning its building upkeep budget into manpower
  buildings. When gold runs out first, the regiment count follows income, the target for that army is reachable, and
  once it is met more manpower buildings are worth nothing to the AI; the army grows again only with income. The
  regiment's gold price is the lever that makes gold bind (the engine adds a quarter of the surplus to the budget, so
  the define alone cannot). With the numbers below gold binds for some countries, not all (army budget about 4-12 % of
  income, army pay at double price about 3-10 %); regiment gold x 3 or x 4 would make it bind for all.
- **What it was.** The five manpower buildings (armory, training fields, barracks, regimental camp, conscription
  centre) took firearms, leather and weaponry as upkeep: 2.5-9 gold a level a month, ten times a library. The armory
  advance is age 2, held in Europe from 1397-1437 and in Asia from 1497-1747. In run fda925aa military building upkeep
  was 12-20 % of a large European country's income from 1450 on (Asia: none until 1550, 13 % by 1800), 3.6 times the
  pay of all standing regiments; Europe's surplus fell from 41 % of income (1400) to 22-29 %, Asia's stayed near 40 %.
  It all sat in the AI's building maintenance budget and crowded out everything else there.
- **What the engine does** (1.4.9): the AI recruits until its regiments' manpower
  maintenance reaches about 80 % of manpower income (the margin define sets the share); gold never binds; the value
  of a building's manpower never saturates because the army grows with it; extra levels of a building the country
  already has skip the maintenance budget.
- **What changed.**
  - Blueprints: the arms goods are gone from the five upkeep methods (cloth, paper, victuals stay: about 1 gold a
    level).
  - `prices/pp_army_upkeep.txt`: a regiment's monthly gold is twice vanilla's, its manpower maintenance unchanged.
  - `goods_demand/pp_army_maintenance_demands.txt`: firearms, weaponry and leather in the regiments' monthly goods x 6
    (market demand only; the buildings had been 45 / 28 / 26 % of world demand for the three).
  - Defines (`pp_defines_adjustments.txt`): `AI_REQUIRED_MANPOWER_SURPLUS_MARGIN` 0.5 (about a fifth fewer regiments
    at the same manpower), `MAXIMUM_MANPOWER_MAXIMUM_VALUE` 0.4 and `AI_ESSENTIAL_MANPOWER_UTILITY_VALUE` 0.125 (manpower
    worth half to the AI when it compares buildings), `AI_DESIRED_ARMY_MANPOWER_RECOVERY_MONTHS` 180,
    `AI_MAINTENANCE_BUDGET_RATIO` 0.05 and its age increase 0.005 (the safety net: army + navy pay at most 17-27 % of
    income should manpower stop binding; 39-48 % with vanilla's numbers).
- **Expected, from the run's own country data** (`calc_shift.py` in the session scratchpad; no game): defence
  (military buildings + army + navy) for a large European country 24-31 % of income -> 16-19 %, its surplus 20-29 % ->
  30-38 %; Asia 16-19 % -> 11 %. Compounded with the measured growth link, Europe's tax base per head x 1.5 by 1837.
  Worst case (armories at three times today's levels, the gold budget binding): Europe as today, Asia 6-8 points
  worse than today.
- **Seen in game** (one test, a copy of the run's 1702 save with the same files in a layer, ten game years, with a
  smaller margin and no cut to the manpower value): building upkeep 4.7 -> 1.0 gold a level, world military building
  upkeep 7,215 -> 1,815, army pay 1,475 -> 2,816, defence 21 % -> 15 % of income, surplus 39 % -> 44 %; regiments +27 %
  and Asia's armories 219 -> 340, which is why the margin went up and the manpower value down afterwards (not run again).
  Halving the regiments' manpower maintenance was tried and dropped: 40 % more regiments in twenty years.
- **Watch in the next run:** armory levels and regiments in Asia, firearms and weaponry prices (firearms fell about a
  quarter in the test at x 4 goods), navies (the gold budget is shared with them), manpower pools.
- Not touched: sailors, docks and shipyards (the same pattern on the naval side). `tests/test_army_cost.py`.

## No Economy in the Free Trees (2026-11-29, Jan)

Jan's rule: from the second age on, an advance that needs no institution improves no economy. In the general part of
each age's tree "there are only things that cost money but are useful. It could be armories, it could be docks ... but
it is never a production building upgrade, an output increase, or anything alike." The country, culture, religion and
government advances follow the same rule: cabinet seats and government size are fine, "nothing that directly improves
the economy", and roads go too. Everything that does hangs in an institution tree.

- **Source of truth:** `config/institution_trees.toml`. `[economy]` is the rule as modifier keys, key patterns and
  unlocks: goods output, production efficiency, raw-material output, RGO size and build time, building cost, speed and
  upkeep, trade and merchants, tariffs, tax and estate tax ceilings, bonds, loans, minting and inflation, food and pop
  food use, promotion speed, population capacity and growth, class room, migration attraction, prosperity, control
  and proximity, development, town upgrades and town rights, roads (the unlock and the cost), literacy (caps and
  speed), the polder cap; `unlock_building` of a building that makes goods or is of the trade category, the labour
  yards, Construction Center, Stock Exchange, Clearing House, Tax Assessor; every production method; the economic
  policies law and the control cabinet action. `[move]` gives each moved general advance the institution root it
  hangs under (same age); `[keep] advances` lists the other general ones; `[targets]` says where a specific advance
  with economy goes (the production root of its age, or the knowledge root when its economy is food, people, control,
  tax or literacy). Every institution-free general advance is in exactly one list; a kept one may carry nothing of
  `[economy]`. The specific advances follow the rule by themselves.
- **Pass:** `institution_trees.py`, `uv run ppc institution-trees apply|check`, part of `ppc build` after the literacy
  sources. It writes `in_game/common/advances/zzz_pp_institution_trees.txt`, the last advance file: each moved advance
  as a replace of its effective block with `requires = <institution root>`; each advance that required a moved one
  with that requirement replaced by the moved advance's nearest kept ancestor, so it is exactly as reachable as
  before; the `@constants` those blocks use. Only `requires` changes in a block.
- **State:** ages 2 to 6. General: 80 of 261 institution-free advances moved (age 2: Banking 9, Renaissance 5; age 3:
  New World 7, Printing Press 9 with the paved road, Pike and Shot 1; age 4: Global Trade 9, Confessionalism 5; age 5:
  Manufactories 8, Scientific Revolution 9; age 6: Industrialization 12, Enlightenment 6), the plough kept with its
  economy (below), 180 kept (military, navy,
  forts, levies and units, diplomacy, subjects, government size and reform slots, crown power, court, laws that are
  not economic, religion and culture, health, colonization, the port line, council halls, the lazaretto). Specific:
  298 of 900 moved. 153 advances that required a moved one re-attached.
- **RGO cost redirects:** `pp_rgo_building_cost_redirects.txt` injects into some advances and sums what it finds in
  the block. A replace of such a block here fed it its own numbers back and the two files flipped between builds, so
  those are never replaced: 11 with economy take the institution's `allow` by an inject and stay where they stand
  (Folwark System, Mining Tradition, Canal de Castilla, the Po agriculture and others), 7 that only required a moved
  advance stay under it.
- **Economy kept in the free tree on purpose (`[free_economy]`, 2026-12-03, Jan):** the Rotherham plough (peasant food
  -15 %, food capacity +12 %) hangs under Crown Power, four steps into the age 6 free tree, not under the
  Enlightenment. Why: behind the Enlightenment it never reached Asia (runs c6ce6766, 884e49e6, 472e9516: the
  Enlightenment never got to Asia, Asian towns held the Scientific Revolution only 1782-1832, the countryside never;
  world 813-823 M in 1837 against a band of 1,030-1,280). Asia's late delay of the European institutions is about
  right historically; its 18th-century growth came from New World crops and land, so the late food relief should not
  wait for them. In the free tree before 2026-11-29 every region held the plough by 1747-1762 (runs 669f8e8e,
  9c48e8ee); the AI takes it within 5 years (median) once allowed; Crown Power reached half of every region 1747-1772.
  Replay on run c6ce6766 (`pp_workspace/growth_replay/model5_plough.py`, change against the run, no AI building
  response): half of every region by 1752-1762, world 977 M in 1837 (813), growth 1767-1802 0.50 %/yr (0.25), South
  Asia 183 M (137), East Asia 233 M (197), Western Europe 180 M (160). Its AI weight stays 15: the timing comes
  without more. Since 2026-12-04 the four farming advances of Early food set 2 (one per age 3-6, directly under the
  age's free root, peasant food -5 / -5 / -6 / -6 %, AI weight 300) are entries too (section "Early food set 2").
  A `[free_economy]` entry names the kept advance of its age it hangs under; the pass checks the parent
  and keeps the entry out of the reparenting; `test_free_economy_exceptions_hang_under_their_parent` pins the list.
- **Kept on purpose, to name when the rule is discussed:** crown power, court spending efficiency, the colonial
  advances, life expectancy and disease resistance, research speed and institution growth bonuses in national trees,
  devastation recovery, maritime presence.
- **The New World tree** keeps the mod's exception (Christian Iberian countries research it without the
  institution); advances under its root count as inside an institution.
- **What the data said before it was done (run 9c48e8ee):** only 22 institution-free general advances unlock a
  building and six of those make profit; two thirds of Korea's building profit in 1702 came from buildings that need
  no advance at all, 6 % from the free tree. So this closes the direct bonuses (food, construction speed, merchant
  capacity, RGO size, promotion speed, literacy caps, national output bonuses), not the bulk of an economy without
  institutions. The first age is untouched.
- **Engine and tooling facts found on the way:** a copied block loses the `@constants` of the file it came from
  (seen in game: "Failed to find a valid event target link '@fort_limit_modifier_increase'"; the file defines the
  ones it uses). `st.effective_advances` merged the folder in plain file-name order, so an inject of a mod file whose
  name sorts before a vanilla file was lost in that view (the game loads the mod's files last); `mod_last=True` gives
  the real order and this pass uses it. `literacy_sources.py` reads the folders without this pass's file
  (`READ_SKIP`), or its cut would apply twice. Two `ppc build` runs in a row must leave the generated files
  identical: that is the check for passes feeding each other.
- **Tests:** `tests/test_institution_trees.py` (the file is current, every free general advance is listed once, no
  advance outside an institution carries economy, the rule names what it must, moved advances hang under a root of
  their age, only `requires` changes, constants are defined, redirect-owned advances are never replaced, every other
  advance is as reachable as before, no first-age advance is touched).

## Civil War Seat (2026-11-29)

`mod/pp/in_game/common/on_action/pp_civil_war_seat.txt` (hand-written): rebels who win a civil war and take the country
over rule from the capital the country had when the war began, if they hold it. `on_civil_war_start` (root = the
country risen against, `scope:target` = the rebels) stores that capital on the rebel country (`pp_civil_war_seat`);
`on_civil_war_lost` (`scope:winner` = the rebels) sets the winner's capital to it and drops the variable. No schedule,
no AI condition.

- Why: without it the capital ends where the rebels first raised their flag. Run fda925aa: a religious civil war took
  England over in 1547 and the realm was ruled from Abbeville, a rural settlement in Picardy, until 1837 (control
  around London 0.70 before, about 0.52 after; the whole realm 0.66 in 1502, 0.50-0.55 afterwards). Run 669f8e8e:
  Yarmouth after 1562. France's seat moved four times in five civil wars. A country above 150 locations changed its
  country id under the same tag 13 times in run fda925aa and 9 times in 669f8e8e.
- Tested in game 2026-11-29 in a throwaway layer on a copy of run fda925aa's 1542 save (four rounds). Engine facts
  found: the game does NOT call `on_civil_war_annexed` when rebels take a country over (one call in about a hundred
  civil wars); it calls `on_civil_war_annex` (root = the rebels, before), moves the rebels' capital to the old seat
  (`on_capital_moved`), calls `on_civil_war_lost`, and moves the capital away again afterwards unless a script set it
  in `on_civil_war_lost`. Without the rule England's new rulers sat in Abbeville in 1557, with it in London (London's
  control 1.0; the realm's control 0.58 in 1567 against 0.47 in the run at the same date). No script errors.
- Not measured: the long-run size. Expect about +0.1 control for a country hit this way; it does not make a country
  rich (see the hub notes of 2026-11-29 on why the European crowns stay poor at home).
- `tests/test_civil_war_seat.py`.

## Long Disasters: Growing Pain (2026-11-27, Jan; not tested in game)

- Why: a vanilla disaster has no timer, it ends only when `can_end` holds, and while it runs the AI declares no war and
  (`has_any_active_disaster = no` in nearly every `can_start`) no other disaster starts. Three observer runs: of 14
  `religious_turmoil` cases stuck 50+ years, 13 met every condition except stability (Ottomans from year 29: stability
  about 4, bar 30). Jan: "I want there to be a period of pain. If it's resolved with whatever conditions the game wants
  to have, then it's fine. If it's not resolved, there's a period of growing bigger pain, but at the end, you can
  resolve it with lower stability if you survived until then"; "I kind of don't even want something like a hard end";
  the pain must not lower what the end asks for ("circular"), it should weaken the state "until breakaway factions or
  other nations feel strong enough to come in", and "it shouldn't always just cause bankruptcy". Replaces the breaking
  point of the same morning (8424df7b, 9e5e9d24: bands with stability hits, a forced end at 40 years with a breakaway,
  civil war or collapse, reward withheld), which is gone.
- Scope (`COVERED` / `VANILLA` / `EXEMPT` in `disaster_growing_pain.py`, every vanilla disaster in exactly one):
  covered, general (any country of a broad kind): `religious_turmoil` (Christian, not Orthodox / Miaphysite / France,
  age of reformation), `horde_civil_war` (steppe hordes), `succession_crisis` (monarchies), `crisis_of_faith`
  (theocracies but the Papacy), `oligarchic_capture` (republics), `decline_of_empire` (empires from age 3),
  `peasants_war` (monarchies and theocracies, ages 3-4), `revolution_disaster` (age 6 with the Enlightenment). Pure
  vanilla, no copy (one tag, culture or national story): ambrosian_republic_disaster, byzantine_succession_crisis,
  castilian_civil_war, ciompi_revolt, crisis_of_the_chinese_dynasty, crisis_of_the_sayfawa_dynasty,
  curse_of_stefan_uros_iii, death_of_hayan_wuruk, decline_of_majapahit, decline_of_mali, dissolution_of_delhi,
  fate_of_the_phoenix, hook_and_cod_wars, muscovite_succession_war, reform_society, rise_of_the_szlachta,
  savonarola_disaster, sinicization_disaster (China's neighbours against China, ends by its own event counters),
  struggle_for_royal_power, turmoil_in_brandenburg, twilight_of_the_tsardom, war_of_the_aragonese_union_disaster,
  war_of_the_roses. Exempt (vanilla ends them within 25 years): aspiration_for_liberty, coup_attempt,
  court_and_country, english_civil_war, french_wars_religion, revolutionary_chaos, time_of_troubles.
- Years 0-25: vanilla. 25-50: one country modifier per five years (`pp_disaster_pain_<disaster>_1..5` at
  25/30/35/40/45), swapped by `pp_disaster_pain_effect` from the disaster's own `on_monthly`; notice events
  `pp_disaster.1` (first step) and `.2` (each later step). The last step stays for as long as the disaster runs: no
  hard end. Lines at the last step (the core, even steps; `CORE`): estate target satisfaction -0.2 (vanilla's great
  permanent penalty; small / medium / large / larger / great by step), crown power -0.2 (succession_crisis,
  horde_civil_war, crisis_of_faith), government power lines -0.3 a month (decline_of_empire's legitimacy -0.3), rebel
  growth of the disaster's kind 0.015 (vanilla 0.003-0.02), separatism +0.1, subject loyalty -20, levy size -0.3
  (decline_of_empire's manpower -0.3), land morale and discipline -0.1 each (decline_of_empire), tax efficiency -0.15
  (between vanilla's large -0.1 and huge -0.2); plus one story line each (`COVERED[...].extra`). Rebels: religious
  (religious_turmoil), pretender (horde_civil_war, succession_crisis: a rising pretender ends the succession crisis,
  `in_civil_war = yes` is one of its exits), clergy estate (crisis_of_faith), nobles + burghers estate half each
  (oligarchic_capture), nationalist (decline_of_empire), peasants estate (peasants_war), burghers estate (the
  revolution's rebels, revolution_disaster).
- Nothing the end asks for: `EXIT_NUMBERS` lists every number each covered disaster's vanilla end trigger compares and
  the modifiers that would push it; those and every stability modifier (`STABILITY`) are never written (so no
  legitimacy for succession_crisis, no devotion for crisis_of_faith, no republican tradition for oligarchic_capture, no
  horde unity for horde_civil_war, per-estate satisfaction without the clergy for religious_turmoil and without the
  peasants for peasants_war, no separatism for decline_of_empire). A test reads every comparison in the end triggers.
- From 50 years: `can_end` = `OR = { AND = { <vanilla> } AND = { pp_disaster_relief_due_trigger
  pp_disaster_relief_<disaster>_trigger } }`; the relief trigger is vanilla's end trigger with only the stability bar
  lowered (generated into `scripted_triggers/pp_disaster_relief_triggers.txt` from vanilla's `disaster_triggers.txt`,
  `RELIEF` per disaster): `stability > 30` (religious_turmoil), `> 25` (succession_crisis, crisis_of_faith,
  oligarchic_capture), `> HORDE_CIVIL_WAR_END_STABILITY` = 25 (horde_civil_war), `> 10` (peasants_war) become
  `stability >= 0`; decline_of_empire's bar is already 0 and goes 25 lower (`>= -25`); revolution_disaster has no
  stability bar and so no relief (its revolutionaries win or are beaten). Notice `pp_disaster.3` once the relief is
  open (`pp_disaster_relief_notice_effect`). Vanilla's `on_end` runs unchanged either way (the reward stays); before it,
  when vanilla's own condition does not hold (the relaxed branch ended it), `block_disaster_temporarily_effect` 25
  years (`pp_disaster_restart_allowed_trigger` at the top of the copy's `can_start`); after it the step modifiers go
  (`pp_disaster_pain_clear_effect`). No pulse: nothing on an on_action, the events have no timer or effect.
- Form: same-path copies `in_game/common/disasters/<vanilla file name>` of the covered disasters only (marked `# PP:
  growing pain`). `ppc disasters apply|check|pin` (`disaster_growing_pain.py`, also run by the finalize step of
  `ppc build`/`sync`) writes them byte for byte from vanilla plus the inserted lines, the relief triggers, the step
  modifiers (`main_menu/common/static_modifiers/pp_disaster_modifiers.txt`) and their text
  (`pp_disaster_pain_l_english.yml`); stale copies go. Hand-written: `scripted_triggers/pp_disaster_triggers.txt`,
  `scripted_effects/pp_disaster_effects.txt`, `events/pp_disaster_events.txt`, `pp_disasters_l_english.yml`; the rule
  is also in the vanilla Disaster concept's description (`localization/replace`).
- Game update: `tests/test_disaster_growing_pain.py` fails when a vanilla file this pass reads changes
  (`tests/disaster_vanilla_pins.csv`: the covered disasters and `disaster_triggers.txt`), when a disaster is added
  without a class, when a copy is not vanilla plus the rule, when an end trigger compares a number `EXIT_NUMBERS` does
  not list, or when a stability clause in `RELIEF` is not found exactly once. Review, then `uv run ppc disasters apply`
  and `uv run ppc disasters pin`.
- Not known: the step sizes' effect on AI wars against a weakened country and on bankruptcy (no run yet); whether a
  rebel kind's growth reaches the disaster's own rebels (e.g. crisis_of_faith's schismatic clergy, created as clergy
  estate rebels); whether separatism lowers control (left out of decline_of_empire for that reason). A save loaded
  mid-disaster gets the step it is in at once; old saves carry the removed `pp_disaster_coming_to_head_*` modifiers
  and band variables (no save compat).

## Maghreb Control Gifts (2026-11-27, Jan; not tested in game)

- Morocco, Tlemcen and Tunis held 0.85-0.91 population-weighted control by 1837 in four runs, inland included. Jan: their
  cities may have decent control, inland should be hard. The country and region control gifts of the base game and
  Across the Pillars are cut, each object kept with its other lines: flat monthly control to a fifth, maximum rural
  control and Atlas Strongholds' proximity relief halved, separatism and rebel growth reliefs by a third; Tlemcen's
  tribes reform keeps vanilla strength below half tribes satisfaction (two modifiers, `scale` with `min`/`max = 0`).
  Copies: `bureaucracies/pp_bureaucracy_adjustments.txt` (new folder), `pp_government_reform_adjustments.txt`,
  `pp_law_adjustments.txt`, `pp_country_advances_adjustments.txt`, `pp_estate_privilege_adjustments.txt` (vanilla pins);
  the list and the left-out objects are in `docs/country_finetunes.md`. `tests/test_maghreb_control.py` checks every
  value as a ratio of today's vanilla (a game update that changes one fails) and that every tribes privilege, DLC ones
  included, carries the -0.075 research row exactly once.

## Little Ice Age: Failed Harvests by Place and Year (2026-12-16, Jan; tested in game, no full run)

- Why: vanilla's situation `little_ice_age` (starts from 1645, ends after 1715: the Maunder Minimum) gives
  `harsh_winters_modifier` to every location of 38 regions; PP had put flat crop lines on it (wheat and millet -0.38 ...).
  Measured in runs 606e3392 and 09e2dc7e: staple output W Europe -13 %, China -13 %, Korea -20 % for 70 years; people
  by 1717 W Europe -9 %, China -8 % (about 0.7 % of people per point of staple output lost). A first fix by region zones
  (39695cb76) was replaced the same day (Jan: "why do you directly target regions ... the cause was obviously distance
  to equator or winter").
- Rule: every location has its own loss from its own coordinates. `tools/little_ice_age_climate.py` writes
  `config/little_ice_age_locations.csv` from climate reconstructions (files in `pp_workspace/little_ice_age/climate_data`,
  NOAA paleo: Last Millennium Reanalysis v2.1 air and PDSI; drought atlases OWDA, ERDA, MADA, NADA, SADA), against the
  climate of 1337-1837: `cold` = extra share of cold-crisis years (annual temperature < mean - 1.5 sd; the top years are
  1699, 1700, 1702, 1648, 1698, as in the archives) x the harvest lost in such a year (22.5 % temperate, French tithes,
  Le Roy Ladurie; 56 % at the cold margin, Ostrobothnia 1695-97, Huhtamaa 2022; 0 up to 25 deg, mountains 10 deg
  further); `dry` = Mann's Turkish wheat classes (driest 10 % of years -25 % ... wettest 13 % +25 %) on each cell's
  summer moisture rank, only in water-limited climates (humid temperate land: wet years were the bad ones);
  `cold_temperate` = the cold term at no more than the temperate year loss. Goods (`[goods.*]` in
  `config/little_ice_age.toml`): grain (wheat, millet, rice, maize, legumes) cold + dry; wine, olives, fruit 5.25 x
  cold_temperate + dry (median of the sourced frost-crop / grain pairs: French wine, Provence olives, Jiangnan citrus,
  Moselle wine); fish 3.46 x cold at the cold margin only (Iceland cod -10 %). Other goods: no source, no line.
  Archive studies (`research_v2`) are the check: France 1.5 % against 2, Scotland 2.0 / 2, Norway 2.6 / 2, Sweden 1.8 /
  2.5; Korea 0.7 against 6 and Finland 1.7 against 4 (the archives count famines that war and policy made worse).
- Crisis years (same day, Jan: random crisis years, "its own design", "some randomness for the regions but not
  absolutely giga crazy"; replaces the flat 70-year average of 72e239d54): each August of the situation (its own
  `on_monthly` hook, about 800 rolls a year) the WORLD rolls its weather (`[crisis.weather]`: mild x0.4, hard x1.5,
  terrible x3.2; a hard or terrible year repeats at 50 %, so 60 / 30 / 10 % of years and a mean factor of 1), each
  REGION its luck (x0.6 or x1.4, even odds), and each AREA a bitter year and a drought year at its own chance x both.
  The area's chance = its locations' summed average loss over what one such year costs them (raised a little where the
  100 % cap would eat it), so the long-run loss is the climate table's (200 replays: world within 10 %, a single game
  within about a third per region; Paris 4 bitter years, 2-8).
- A bitter year: `pp_lia_bitter_year` for a year at the location's `cold_year_loss` (grain), `pp_lia_killing_frost` for
  5 years at a fifth of it, capped at the temperate year loss (wine, olives, fruit: the trees regrow), `pp_lia_cold_seas`
  for 4 years at the cold margin (fish). A drought year: `pp_lia_drought` for a year at 25 (Mann's driest class) on grain
  and the frost crops. Each modifier holds the lines for ONE percent and is applied with `size` (as
  `pp_subsistence_land`); a line takes line / (1 + S) of the output, 1 + S measured per good
  (`config/little_ice_age_multipliers.csv`, `*` rows: wheat 1.16, millet 1.19, rice 1.08, maize 1.13, olives 1.40, wine
  0.90). Negative terms stay lasting `_gain` modifiers from the start. Location variables `pp_lia_bitter` (the year
  loss), `pp_lia_dry`, `pp_lia_sea` are set once at the start (`pp_lia_apply_locations`); global variables
  `pp_lia_kind` (1-3), `pp_lia_weather`, `pp_lia_luck`, `pp_lia_struck`. Areas whose mean cold term is 1 %+ get vanilla's
  extended winter (136; vanilla's winter events read it). Known cost: totals differ per game, and the AI stores less
  than a careful player.
- Size on average is unchanged (people-weighted grain lost over the 70 years, `pp_workspace/little_ice_age/
  per_location_by_region.csv`, maps in `pp_workspace/little_ice_age/maps`): world 0.5 %, Europe 0.8, Asia 0.4; Great
  Britain 1.6, Scandinavia 1.5, France 1.5, Iberia 1.4, Maghreb 1.4, North China 1.4, Italy 1.3; gains in Egypt,
  Indochina, the Andes, Anatolia, South China. What changes is the shape: a struck temperate location loses about a
  quarter of its grain that year, one at the cold margin more than half.
- Remedies (hand-kept `generic_actions/pp_little_ice_age_actions.txt`, REPLACE copies of vanilla's three; port on game
  updates): all answer a failed harvest in a province (`pp_lia_failed_province`) with a low province store, not
  vanilla's extended winter and market food. Ration the Stores (one province, 2 years, government power; vanilla: a
  market, 10 years, stability), Sow Hardy Crops (vanilla's `expanded_food_production_modifier`, which PP injects grain
  lines into; the raw-material modifier is dropped), Send Food Aid (a province above 60 % store to a struck one below
  25 % in the same region; vanilla had no `ai_tick`, so the AI never sent any). All three tick monthly / 6 for the AI
  with a weight that grows as the store empties.
- Player side (hand-kept): panel `in_game/gui/panels/situation/little_ice_age.gui` (this year's weather, our provinces
  with a failed harvest and what struck them, how the years fall, what a failed harvest costs, where it struck in
  history, the remedies; built from the harvest panel's parts, reads custom texts `pp_lia_weather` /
  `pp_lia_province_state`, nothing computed per frame beyond those triggers); map: struck locations strong, places that
  can be struck faint; event `pp_lia.1` for human countries in a year their land is struck; texts in
  `pp_little_ice_age_panel_l_english.yml` and `replace/english/pp_little_ice_age_replace_l_english.yml`.
- In game (2026-12-16, synced, two loads of run 5587f7ce's 1642 save run to September 1646): the situation starts,
  the August roll runs (one game a mild year with 9 areas struck, the other a hard year with 47 areas, 646 locations
  with a bitter year and 502 with drought), frost carries over from the year before, the AI rationed 1 and 4 provinces
  and sowed hardy crops in 2; event, panel, province list, map and the remedies' pickers work as Bohemia; no script
  error names a Little Ice Age file. Found there and fixed: the remedies read stored months (`pp_lia_store_low` under
  6, `_empty` under 3, `_full` over 12, `[remedies]`), the number PP's store column shows (vanilla's
  `province_food_percentage` is the share of capacity); map colours struck red, can be struck yellow. Screenshots
  `pp_workspace/little_ice_age/ingame`. Not seen: Sow Hardy Crops and Send Food Aid clicked through by a player, a
  year passing for a played country, the 70 years as a whole. Every sync reruns the start setup (about 140 s) since
  these files came in: not looked into.
- Code: `little_ice_age.py` (finalize, `uv run ppc little-ice-age apply|check|pin`) writes the same-path situation copy
  (vanilla pinned in `tests/little_ice_age_vanilla_pins.csv`), modifiers, effects, script values, triggers and the
  modifier texts; `simulate` replays the rolls. `tests/test_little_ice_age.py`: chances reproduce the table, replays
  average it, a bitter year's sizes, remedies have an AI tick and read failed harvests, panel keys and textures exist,
  no numbers in player text.

## Great Pestilence (2026-11-27, Jan; seen in Jan's observer run bd7d9616, which still had the broken leak)

- Jan: "make it so that the Great Pestilence can spread better. Make it more deadly, make it spread easier ... we want
  it to be harder." Runs: the Americas lost about a third (run 5d232536 by 1567, from the saves' resistance: Mesoamerica
  about half, the Andes a tenth; rough rural Andes untouched), history 80-90 % over a century and a half.
- `diseases/pp_great_pestilence.txt`, TRY_REPLACE of vanilla `great_pestilence` (pinned): for locations with no road and
  mountains, desert or jungle R0 x0.25 -> x0.5, spread threshold 0.85 -> 0.60 (the flat value), stagnation chance x3 ->
  x2; `mortality_rate` {0.75 0.9} -> {0.85 0.92} (milder since 2026-11-28, Jan: "a little bit mild"; x0.75, x1.5 and
  {0.9 0.95} on 11-27 took the Americas from 37 M to 12 M in the 1450s and to 56 M by 1837 in run bd7d9616, earlier
  runs 24-30 M at the low point and 70-108 M; the new numbers are not modelled or run); no `monthly_resistance_reduction`, as in vanilla (the first version
  had 0.001 in the Americas only; the game reads that value without a location, so the continent check wrote a script
  error on every read, 10,551 in one observer run, and read 0; removed the same day). The migration line of `zz_pp_disease_migration_adjustments.txt` sits in the copy
  (an inject misses a replaced block); that file no longer injects into great_pestilence.
- Engine facts (EU5 1.4.9 saves): resistance is stored per location (setup `add_disease_resistance`, with a date) and
  per pop in affected locations (with `stagnated_counter`, 3600 days = `STAGNATION_LENGTH_DAYS`); the leak is linear
  (vanilla bubonic plague's own comment: 0.0001 a month "took 833 years"). The setup gives Europe, Asia and Africa
  great_pestilence resistance 1.0 from 1337; a leak in the Old World would have it gone before contact, and
  `monthly_resistance_reduction` has no location in scope (seen in game: "Event target link 'continent' returned an
  unset scope"), so there is no leak at all. R0 x0 and stagnation 1.0 outside the Americas stay, so the Old World never grows an outbreak. The pestilence
  has no `specific_pop_type_effect`: colonists in America are hit as natives are, in vanilla too.
- Calculation (scratchpad model `b1_sim.py`: per location the script's R0, stagnation, 10 % fate per calc, spread at the
  threshold to neighbours on a lattice with the regions' rough shares; assumes a stagnated location grows no more, which
  reproduces the saves: vanilla Andes 7-10 %, rough rural 2 %, Mesoamerica 37 %). Deaths in one wave, per location
  class (rough rural / flat rural / town / city): vanilla 2-10 / 15-56 / 15-63 / 69 %, new 55-62 / 68-75 / 78-86 /
  91-93 %; a fully reached location loses about the mortality (vanilla 80 %, new 90-92 %). Over the situation (it lasted
  11, 88 and 130 years in the runs): Andes / Mesoamerica 68 / 73 % throughout, since nothing leaks (a 0.001 leak in the
  Americas would have given 75 / 86 % at 90 years and 84 / 88 % at 130, measles' 0.002 88 / 91 % and 91 / 93 %; it
  would need another way than this value). Observer run bd7d9616 without a working leak: the Americas at 18 M people in
  1562, 27-36 M in the runs before the change.
- Ending: the situation ends only in a month with no active outbreak; without a leak a location that was hit stays
  closed, so there are no later waves in the same place.
- `tests/test_great_pestilence.py` pins every changed number against vanilla's (fails when vanilla's file changes),
  checks the other lines are vanilla's and the Old World shield.

## Russia and Lithuania (2026-11-27, Jan; not tested in game)

- Forming Russia and the tsardom decision count Novgorod, Tver and Vladimir held by a subject or union partner
  (`formable_countries/pp_formable_adjustments.txt`, `decisions/pp_russia_decisions.txt`); Muscovy annexes its union
  partner Vladimir by decision (`pp_mos_vladimir_patrimony_decision`, AI at once, players choose); only Muscovy and
  Russia keep vanilla's `russia_conquer_region`; Lithuania's Ruthenia and Smolensk aim; Hungary's Ruthenia aim retired.
  Details and why: `docs/country_finetunes.md`; `tests/test_russia_lithuania.py`. The repo's clausewitz parser reads
  `a ?= {` as an item plus a `?` entry, so tests compare such blocks as text.

## Vanilla Replace Pins (2026-11-02, Jan)

- A `REPLACE:` or `TRY_REPLACE:` block is a frozen copy of vanilla, and `ppc update-audit` compares vanilla with vanilla
  only. `agricultural_cultivation` kept `monthly_towards_serfdom` where vanilla has `monthly_towards_land`; the game
  tracker starts on 2026-05-17 with land already in place, so no audit could show it.
- `tests/vanilla_replace_pins.csv` holds the hash of the vanilla block (the audit's `new_hash`, joined with `+` per DLC
  inject) for every replaced block. `tests/test_vanilla_replace_pins.py` fails when one differs, so after a game update
  `ppc test` lists these blocks too. Port the change into the mod's copy, then run `uv run ppc vanilla-pins record`.
  `ppc vanilla-pins check` lists the same blocks without the suite. A new `REPLACE:` needs a record as well. The file
  stays out of `config`, a World Builder input: a record there would rerun the start setup on the next sync.
- The same test compares the mod's copies with vanilla today for societal value moves (`monthly_towards_*`): a replaced
  block may differ only if it is listed in `DELIBERATE_SOCIETAL_VALUE_MOVES`. Other lines are not compared with vanilla
  today, because the mod changes them on purpose; the pins catch their vanilla changes from 2026-11-02 on.

## AI Roads (2026-10-15, Jan)

- **2026-12-19 (Jan): no estate builds roads, road prices are vanilla's again (10 / 25 / 50 / 100 per unit), no AI road
  weight or veto.** An estate pays a road's unit price for ONE unit of distance whatever the edge's length (the crown pays
  unit x edge length, about 8 units) and picks the edge by what lies behind it, never by price or gain; burgher estates
  built two thirds of all roads. `<estate>_allowed_to_build_roads` is gone from all five sources
  (`tests/test_no_estate_roads.py`); the burghers' `building_roads_rights` gives -25 % on every road price, burgher power
  0.5 and burgher maximum tax -5 % instead (`tests/test_road_privilege.py`). No co-payment for roads: script cannot read
  the edge length the engine bills. Simulator `pp_workspace/road_sim` (proximity model fitted to run b924b366's saves):
  half of all possible road orders raise no proximity; the best tenth returns vanilla's price in location tax in about 30
  years. The prices in the next bullet are history. Not tested in game.

- Roads should not be good everywhere, upgrades rarely: gravel 50, paved 265, modern 495, railroad 2000 per unit
  (`pp_road_gold_adjustments.txt`; 2026-11-02, Jan: too many late roads, 1,504 railroads by 1837 in run ebdb631e; +10 %, railroad +54 %. A cost
  limits them, no tax base line and no bonus). The engine credits a candidate road with the full land - road saving at its
  far end even where that end already has a cheaper path (river leg 12 < road 20) or no proximity; 42 % of the AI's new
  roads in run 4b90876a raised nothing.
- No AI road weight (removed 2026-11-27, Jan: "the AI should just understand this naturally ... fully remove it"; an
  AI-only veto or weight on roads changes only the AI's decisions and leaves the player free, which he never wants
  except as the very last resort). From 2026-10-15 until then `road_types/pp_road_ai_weights.txt` vetoed roads whose
  two ends had nearly the same proximity. Roads carry vanilla's valuation again; price and benefit, the same for
  player and AI, are the levers.

## Colonial Range (Maritime Reach, 2026-11-19, Jan)

- Rule (one for every country, AI and player): the base colonial range (`country_base_values`, 1000) stays; the flat
  colonial range of the researched advances (`pp_advance_colonial_range`: merchants and trade 250, New World 600, open
  sea exploration 1500, Exploration 500, chartered companies 1000, superior ship design 1000) counts only by the
  country's maritime reach `pp_maritime_reach` (0..1). The auto modifier `pp_limited_maritime_reach` takes the rest off
  (`colonial_range = -1` scaled by `pp_maritime_reach_shortfall`); `colonial_range_modifier` percentages still multiply
  the total. Files: `script_values/pp_maritime_reach_values.txt`, `scripted_triggers/pp_maritime_reach_triggers.txt`,
  `auto_modifiers/pp_maritime_reach.txt`; `tests/test_maritime_reach.py` keeps the advance list equal to every advance
  with a `colonial_range` line and pins the points.
- Maritime reach: points over every owned port that faces the open sea (`pp_open_sea_port`: a water neighbour of
  ocean, deep ocean, coastal ocean, narrows or inland sea topography outside the Black Sea and Caspian areas; river
  channels, lakes and the two enclosed seas do not count; ports in colonies count): 1 per port, 3 in a town or city,
  +2 per shipbuilding slot there (`max_ships_built_at_same_time`: dock 1, dry dock and better 2+; at most 2 slots).
  Reach = (points - 6) / 18, clamped: none at 6 or less, full from 24.
- It replaced the AI charter cap cut `pp_colonial_charter_gate` (2026-10-09: -6 parallel charters unless colonial
  subject, 150+ locations or 8+ open-sea ports at home). That gate blocked about nine in ten native countries next to
  unowned land (Cahokia, Chimu, Kanem, Songhai, Great Zimbabwe and Kongo in every save, the Tarascans in most; Discord
  report 2026-11) and let countries with at most 3 open-sea ports through by size: 14 overseas jumps in the 9 runs (Bohemia 7,
  Hungary 3, Kyiv, Austria, Guelders, Muscovy). No charter cap is cut now.
- Engine behaviour (checked against the runs): land next to our own or a subject's land
  (also across wasteland) can be chartered whatever the range, so frontier colonisation (Siberia, the natives'
  backyard) never depends on range. Any other target must be a port location within naval distance: the shortest sea
  path from one of our own ports (port, its sea zone, sea zones, the target's sea zone, the target), each step the
  distance between the bounding-box centres of the two tiles in map pixels, against colonial range x (1 +
  colonial_range_modifier). Without ports nothing overseas is in range. In 9 runs 96 % of 6,179 non-adjacent port
  colonies lay inside the colonizer's range (own and subjects' ports); first entries into a new subcontinent sat at a
  median 0.65 of it, three quarters below 0.91; the rest are chains or range gained inside one five-year save interval.
- Fit (2026-11-19): nine full observer runs (stockpile-prices dataset: 77768726, 16fe282a, ebdb631e, cf884236,
  97f9d39a, 6ee05b7e, 67859be2, 060ad1de, af7dce96); per country and save: ports by class, shipyards, colonial range and
  the naval distance to the nearest unowned port per target area; every first overseas colony replayed under the new
  range (blocked jumps wait until a home port reaches a target). First year in range, median over the runs (old range
  / new range / first colony observed; history):

  | | Atlantic islands | West Africa | Brazil | Caribbean | North America | history |
  |---|---|---|---|---|---|---|
  | Portugal | 1342 / 1342 / 1387 | 1432 / 1432 / 1642 | 1447 / 1447 / 1462 | 1442 / 1442 / - | 1442 / 1442 / 1749 | islands 1420-50, Brazil 1500-40 |
  | Castile | 1342 / 1342 / 1372 | 1417 / 1417 / - | 1447 / 1447 / 1667 | 1447 / 1447 / 1457 | 1417 / 1417 / 1728 | Canaries ~1490, Caribbean 1492 |
  | England | 1527 / 1527 / 1527 | 1527 / 1527 / 1552 | 1552 / 1552 / 1667 | 1542 / 1542 / 1672 | 1527 / 1527 / 1557 | 1600-40 |
  | France | 1417 / 1417 / 1526 | 1507 / 1507 / 1654 | 1522 / 1522 / 1597 | 1527 / 1527 / 1559 | 1512 / 1512 / 1537 | 1600-40 |
  | Holland | 1557 / - / - | 1551 / 1582 / - | 1562 / - / - | 1609 / 1662 / - | 1551 / 1582 / 1657 | 1600-30 |
  | Denmark | 1619 / 1619 / - | 1572 / 1574 / 1672 | 1602 / 1602 / - | 1622 / 1622 / 1717 | 1572 / 1574 / 1652 | 1620-70 |
  | Sweden | 1677 / 1677 / - | 1577 / 1577 / - | - | 1657 / 1657 / - | 1577 / 1577 / 1681 | 1638 |

  The big colonizers keep every observed jump (their reach is full from game start); their early dates are the
  advances', not the gate's. Distinct overseas colonizers per half century, old gate observed / replayed: 1600 9 / 9,
  1650 12 / 11, 1700 14 / 12, 1750 14 / 13, 1800 14 / 12. Without any gate, 44-55 European countries with at most 3
  open-sea ports could reach an unowned overseas port in 1552-1702 (the pre-gate flood of Basel, Kleve, Cologne ...);
  under the rule none. Small coastal countries (at most 40 locations) that could reach one: 8-13 -> 3.5-7; larger
  coasts 8-12 -> 8-11.
- Both error sides: Holland (about 8-10 open-sea ports, 4-5 of them towns) is at 0.56-0.72 reach until about 1600 and
  full from about 1650 with its shipyards; its North America reach comes 31 years later than with the old range, its
  observed jumps (1652, 1662) are kept. Rump states lose their reach (France cut to 1-6 ports, a 7-location Sweden).
  Frisia's rural coast (10 ports, 2 towns): 1 of 6 jumps kept, 3 delayed 5 years, 2 never. Still through: coastal
  states with port towns and yards (Genoa 6 of 6 jumps, Pomerania-Wolgast, Brittany, Normandy, Aquileia once it holds
  the Venetian coast) and land realms that hold a real coast (Hungary with Dalmatia 3 of 4, Lithuania, Muscovy). Inland
  countries, the Hanse cities (reach at most 0.06), Black Sea and Caspian powers: no overseas reach.
- AI: it does not value colonial range when it builds, so its coast does nearly all the work: shipyards lift 2-4 % of
  the countries with advance range to full reach (mean reach +0.015 to +0.04); Holland is where they count. The auto
  modifier is evaluated with the country modifiers; one pass over the country's ports (two with partial reach); the old
  gate's trigger cost 0.146 s over 82k evaluations in the 2026-11-10 profile. Not tested in game.
- Watch in the next run: who colonizes overseas by half century, Holland's first colony, native backyard charters
  (Inca, Chimu, Kongo, Kilwa, Mali, Benin), running charters of a country that loses its ports.

## Colonial Plantations and Cash-Crop Trade (2026-11-27, Jan; not tested in game)

- Sites: the sugar, cotton and tobacco plantations stand where `pp_<crop>_plantation_site` holds
  (`scripted_triggers/pp_plantation_site_triggers.txt`, hand-written): the location's raw material is the crop, or a
  static climate gate (World Builder classes, fertility modifiers, river, coast; never ownership). Sugar: tropical,
  tropical monsoon or savanna on low ground by the sea or a river, rainforest only on the sea coast; subtropical only on
  floodplains, deltas and wetlands. Cotton: subtropical, savanna, tropical monsoon, hot semi-arid or mediterranean on
  flat land or plateau; arid only along a river. Tobacco: tropical to mediterranean on flat land or hills with
  moderate or better fertility. The owner rule (overseas for the owner, or a colonial subject's land) is
  `pp_plantation_owner_allowed` in `allow`, so a conquered or released plantation stays. The free-labour farms keep the
  RGO-only rule.
- Colonial sites, b18a10d6 1737 (owner rule applied; RGO only / old placement trigger / this gate): sugar 39 / 983 /
  481, cotton 68 / 402 / 541, tobacco 29 / 653 / 610. The gate admits the historical zones (Caribbean, Brazil's coast,
  Guianas, Gulf coast, Louisiana and Florida for sugar; Brazil's north-east, Mexico, the US South for cotton; the
  Chesapeake, Bahia, Cuba for tobacco). Too much: cotton in the Chesapeake (62 sites) and the Mediterranean; too little:
  the Atlantic islands (1 colonial sugar site; Madeira and the Canaries are hills).
- The colonies' trade goes to the overlord (2026-11-29, Jan, after run 669f8e8e; not tested in game). Measured in that
  run: merchant capacity is full everywhere and earns about the same on every route (1.0-1.2 gold a month per unit;
  1.6-1.8 in American markets), Spain's colonial nations held 125 capacity on 971 locations and 15 M people (a third
  of Spain's Marketplace levels per town, half its burgher share), and no colonial power ever researched
  `colonial_administration_advance` (the AI scores an advance by its modifiers, a building unlock counts next to
  nothing), so the overlord's own building for a colonial town was never built. Three numbers:
  `merchants_to_overlord_fraction` 0.33 -> 0.66 in `pp_colonial_nation.txt` (static replay: Spain's income +1.2 %,
  Britain's +2.7 % in 1837; the colonial nations lose that trade); `colonial_administration_advance` gets
  `ai_weight` 50 (`advances/pp_colonial_advances_adjustments.txt`); Colonial Administration gives 0.5 merchant
  capacity and power per level (vanilla 0.2; blueprint `colonial_administration.yml`, the injected lines add 0.3).
  Whether the AI then builds it is not known: read its levels and the overlords' capacity in the next run.
- Colonial nations focus the three crops: `global_<crop>_output_modifier` 0.5 (was 0.1) in `pp_colonial_nation.txt`.
- Colonial nations set no trade policy: `max_tariff = -2`, `max_trade_subventions = -2` in the same subject_modifier.
  A rate is held between minus the subvention cap and the tariff cap, each clamped to 0..1, so the cap is 0 for the AI
  and the player alike. The overlord was already exempt from its colonial nation's tariffs
  (`overlord_exempt_from_subject_import_tariffs`, export rates too); the cut frees every other buyer. Only colonial
  nations that own a market centre had rates (7 of 55 in 1737, 20 of 115 in 1837).
- Transport cost 0.5 for sugar, cotton and tobacco (`pp_goods_adjustments.txt`; vanilla default 1): half the merchant
  capacity and maintenance per unit on every route, Old World ones included. Cocoa and coffee 0.5 too (same day, Jan:
  coffee 1.3-1.8x default in Europe with about half its demand unmet while American markets hold 50-150 months of
  cocoa and coffee stock); dyes keep 1.
- Pop demand (`[stockpile_prices.pop_demand]`, `ppc stockpile apply`): tobacco 0.5 -> 0.65, sugar 0.7 -> 0.8 (Jan: fit
  history). The 2026-11-01 cut came from a run where demand exceeded supply; now both sit in world balance at 0.5-0.6
  of default and tobacco carried 38 months of stock after its demand opened around 1640. Tea 0.65, cocoa and coffee 0.4
  stay. History points the same way: both became goods of ordinary people in Europe after 1650 (English tobacco about a
  pound a head a year by 1700, sugar about 4 lb in 1700 and 20 lb by 1800), so a half cut on estate demand was low.
  Start market stock unchanged (rebuilt, same rows): these goods get stock only in their producing markets, where the
  start make outweighs the pop use, so flow = max(use, make) does not move; settled prices left until a run shows them.
- Why (run b18a10d6, measured): Europe is not short of these goods (no unmet pop or building demand; sugar 0.58-0.82,
  cotton 0.62-0.73, tobacco 0.36-0.49 of default; coffee is the one short plantation good). 70-85 % of American output
  comes from colonial nations' land, but most of it sits in markets whose centre a native country owns (Mayapan,
  Azcapotzalco, Canajoharie, Cahokia, Kuskatan), which tax exports at 20-30 %. European importers carry 85-95 % of the
  exports on their home capacity; sugar and tobacco earn 0.2-0.3 gold per capacity there, below most of their other
  trades, so 100-160 units a month of exportable sugar and tobacco stay in American stock (4,000-5,700 units each).
- Tests: `test_building_upgrade_chains.py` (site trigger, owner in allow), `test_project_config.py` (transport costs,
  colonial nation caps and focus), `test_stockpile_prices.py` (tobacco and sugar demand).

## Atlantic Supply: Plantation Edge and Wide Sugar and Cotton Farms (2026-12-04, Jan; not tested in game)

- Why (study `pp_workspace/trade_benchmark/atlantic_supply_design.md`, run 28166d52): the slave plantation netted
  0.91-0.93 a level at base prices against 1.13-1.54 for the free-labour farms of its crop, so few were built; the Old
  World met its own sugar and cotton demand with land to spare. Jan: "Yes, 1 and 2 sound fine. Do that."
- **Plantation edge:** the sugar, cotton and tobacco plantations' crop outputs x1.4 (base method 0.300 -> 0.420,
  worked method 0.667 -> 0.934), goods inputs kept. The labour pass then set the base method's labour 0.18 -> 0.25
  (its `base` class is a share of output). Net per level at base prices: sugar 2.02 (best free tier 1.26, 1.61x),
  cotton 2.01 (1.51, 1.34x), tobacco 2.00 (1.54, 1.30x). The worked methods carry a `profit_percent` allow rule.
  Plantations keep 10 land a level and their level-scaling scores.
- **Wide sugar and cotton farms:** `sugarcane_farm`, `trapiche_sugarcane_farm`, `cotton_farm`, `market_cotton_farm`
  are the farm-land class `wide_cash_crop` (20 land a level, was `plantation`, 10); everything else follows the class
  (blueprint `local_population_capacity`, farm max levels, `pp_farm_land_class_20`, land bars, start placement).
  Europedia Rural Capacities has a row of its own for them. Tobacco farms and the plantations stay at 10. On `0.11` the
  start places none of these farms (RGOs make the crops), so the start does not move; on the zero-RGO line the
  RGO-building step (sugar 111 / cotton 325 levels at 10 land, 139 / 430 refused for land) will place fewer: measure
  in its build before relying on the study's "start fits" (that was a regional ceiling, not the per-location step).
- **Columbian exchange: changed the same day,** see "Crop Transfer, Peasant Cash-Crop Farms, Laborer Slave Markets"
  below. Before: 100 gold + 5 prestige (vanilla `move_good_to_new_location`, no cooldown); the AI ticks every 60
  months, up to 20 targets a tick, and its `ai_will_do` ignores the price. Run
  28166d52: 384 Old World transfers 1637-1737 (tobacco 275, potato 91, cocoa 15), 120 in the first window; the median
  actor held 1,150 gold. Lever sizes in the study folder (`columbian_transfers*.py`); Jan decides.
- Tests: `tests/test_atlantic_supply.py`, `tests/test_slave_trade.py` (worked output), `tests/test_europedia_style.py`
  (land rows).

## Crop Transfer, Peasant Cash-Crop Farms, Laborer Slave Markets (2026-12-04, Jan; not tested in game)

Study: `pp_workspace/trade_benchmark/americas_labour.md` (a location promotes S x 4 laborers a month out of each peasant
pop of 500+, 5-7 in an American farm location, while a farm level wants 800), `atlantic_supply_design.md`,
`columbian_transfers*.py`.
- **Crop transfer** (Jan: "more prestige and more price and cooldown, like 10 years"): `price:move_good_to_new_location`
  500 gold + 20 prestige (vanilla 100 flat gold + 5; hand-written `prices/pp_columbian_exchange.txt`, a `TRY_REPLACE`
  of `prices/00_hardcoded.txt`, pinned; port it on game updates). Both move-good actions (`raw_material_placement.py`,
  generated `generic_actions/pp_columbian_exchange_rgo_refresh.txt`) carry the generic-action field
  `cooldown = { type = pp_crop_transfer years = 10 }`: one shared type, so any transfer blocks both actions for ten
  years for the acting country, player and AI alike (loc key `pp_crop_transfer`, the name the game's cooldown line
  shows). The actor is `scope:actor`, the country that performs it: an overlord may plant on its subjects' land
  (`top_owner`), a subject acts for itself with its own cooldown. Vanilla's `maximum_targets_in_one_tick = 20` lets the
  AI perform the action up to 20 times per look (the generic action readme: "perform the same action multiple times
  per check"), one target location each; whether the engine re-reads the cooldown between those is not documented, so
  the field is set to 1 (a player also plants one location per action) and the cooldown binds for certain.
- **Free cash-crop farms on peasants** (Jan: "the plantations that are used in the colonies for these just take slaves
  or peasants? Then we wouldn't have the promotion issue"): `sugarcane_farm`, `trapiche_sugarcane_farm`, `cotton_farm`,
  `market_cotton_farm`, `tobacco_farm`, `market_tobacco_farm`, `coffee_grove`, `terraced_coffee_grove`, `cocoa_grove`,
  `managed_cocoa_grove`, `dye_plantation`, `chili_plantation` employ peasants, `employment_size` 0.8 in the blueprint
  (the laborers' size after `[building_scaling.employment_cut]`, which leaves peasants alone), recipes kept. They are
  building-wide, so the Old World farms of these crops switch too (most cotton, sugar and tobacco farms stand there).
  Left as laborer farms: tea, pepper, cloves, saffron, silk, wine (no colonial sites; 0-10 American RGOs by 1837 in
  run 28166d52) and the dyes mill (a craft). The slave plantations keep slaves. Derived: the job room give-back line
  goes (305 laborer and burgher buildings give room back, was 317); the labour threshold pass gives them the Hired
  Hands slot of every peasant producer, rows in `[labour_threshold.buildings]` by its rule (median profit per level as
  laborer farms in run 884e49e6 where the run has 500+ levels: sugarcane 1.35, trapiche 0.81, cotton 1.60, market
  cotton 1.44; else today's group medians 0.14 / 0.21). With these rows the trapiche upgrade earned less than the cane farm (1.395 -> 1.362 a level), so Trapiche
  Pressing gives 0.36 sugar (0.343), as the "Upgrades Never Worse" fixes did.
- **Slave market on laborers**: `slave_market` employs laborers, 0.25 a level (the burghers' size after the cut), recipe
  kept; the job room give-back moves from burghers to laborers (1 per level). Why: in run 28166d52 market 39 (Hausa
  land) held 0.36-1.0 M slaves at 10-12 unstaffed slave market sites, towns with almost no burghers. The slave centre
  stays a burgher building (50-70 % staffed in the runs).
- Tests: `tests/test_atlantic_supply.py` (farms, transfer price and cooldown), `tests/test_slave_trade.py`,
  `tests/test_raw_material_placement.py`, `tests/test_employment_cut.py`, `tests/test_project_config.py`,
  `tests/test_building_upgrade_chains.py`.

## North America Settlement Set (2026-12-09, Jan; not tested in game)

Study: `pp_workspace/trade_benchmark/americas_colonization_0b1f90e6.md`, `colonization_timing_proposal.md` (run
0b1f90e6): the US East Coast was settled about 85 years late (first colony 1677-1702) and held 1.4 M people in 1837
(history 15 M); England's charters went to Canada and the Plains; colonies grow 0.6-1.2 %/yr at full stores (settlers
about 2.3 %/yr historically); Latin America is 2.4-3.9x over history (the native collapse and regrowth, not timing).
Jan: "we need more population in North America earlier so that they can start the farms ... tobacco".
- **Iberians later:** the Christian Iberian skip of the New World institution (`advances/pp_institution_advances_adjustments.txt`,
  `new_world_advance` allow) also needs `exists = capital + capital = { institution_progress:new_world >= 20 }` (location progress 0..100).
  Run 0b1f90e6: both took the line in 1442; Lisbon passed 20 about 1461, Valladolid about 1468; first land came 30-35
  years after the advance (1472 / 1477). Jan rejected a count of researched advances as arbitrary. If the institution
  spawns far from Iberia the skip comes later (it may spawn only in an Atlantic port of an owner who discovered the
  Azores, Canaries or Cape Verde, so normally in Iberia).
- **Colonial range advances:** Exploration (+500 range), Overseas Exploration (+50 %) and Colonial Ventures (+25 %
  colonial migration) carry AI weight 100 for countries holding the New World advance
  (`advances/pp_colonial_advances_adjustments.txt`). England's range stayed 4,020 from 1582 to 1827 without them.
- **Colonization aims** (`area_preferences/pp_colonizer_preferences.txt` `pp_colony_*`, set in
  `on_action/pp_country_finetunes.txt`, AI only, +5 = colony score x6): Portugal Brazil (age 3); Castile/Spain the
  Caribbean (age 3), Mexico, Central America, the Andes and New Granada (age 4); England/Great Britain Virginia to
  Maine (age 4), Hudson to Georgia and the Lesser Antilles (age 5); France has none since 2026-12-18 (Jan: no France
  adjustments). Removed and re-added every age (`pp_readd_area_preference`): vanilla adds
  `avoid_american_colonization` again at every new age and the later preference wins on an area (vanilla's own
  comment on castile_explore_brazil). Vanilla's england_explore_usa and the like are defined but never granted.
- **Colony size:** `COLONIAL_CHARTER_MIN_POPS_TO_TAKE_LOCATION` 1 -> 1.5 (thousand; `pp_defines_adjustments.txt`; 2 for
  an hour, Jan asked for less). Colonial migration crosses only while a charter runs; a charter on an empty location
  ends at this target, so each new colony starts with 1,500 settlers and a charter founds colonies at about two thirds
  of the pace.
- **Settlement** (`settlement_building`, now a REPLACE blueprint): only in the Americas and Oceania (`continent`, in
  location_potential: static) and only where `pp_plantation_owner_allowed` (overseas or a colonial subject's land, in
  `allow`; `is_overseas_for_owner` alone would let in Old World islands); stands below 10 % of the location's
  population capacity (vanilla 5 %), goes above 20 % (10 %); 40 gold (`pp_settlement_building_price`; vanilla used the
  first-age price, 115 in PP), flat AI weight 60; still +1 %/yr growth and migration attraction 1. Jan: it must help
  colonies, never stand all over Europe (the first version, 25 % / 50 % and no continent, was replaced the same
  evening). Run 0b1f90e6: in 66 of 473 East Coast colony locations, 15 of 635 in Canada, none in South America.
- **Cash-crop farms:** replaced by the next section (2026-12-10). The first version (12-09) put the plantation
  climate site on the six free sugar / cotton / tobacco farms everywhere and listed them on every warm Old World
  location (blocked only by an owner rule in `allow`; Discord report 2026-12-09 22:24); a continent limit followed
  the same night and was rejected by Jan. The smaller start of sugar and cotton farms on the zero-RGO line
  (190 / 66 levels, 325 / 111 before) is the 12-04 land of 20k a level; both were in glut at the start of run 0b1f90e6.
- Watch in the next run: first American land of Portugal and Castile, England's colonial range and its first charters,
  East Coast people 1650-1750, Settlement levels in the Americas, colonies founded per decade (fewer, larger),
  American tobacco / sugar / cotton farm levels.


## Cash-Crop Sites by Location Attributes (2026-12-10, Jan; not tested in game)

**Narrowed 2026-12-12 (Jan: the first rules opened land where a crop could grow, not where it was grown; "less is more
in the Old World", trade is the gameplay; not tested in game).** The upgrade tiers' rules are rewritten against a
historic mask from the research notes (`pp_workspace/cash_crop_sites/oldworld_check/<good>_v2.md`, old specs in
`specs_live_20261212`, applied with `apply_v2_20261212.py` then `apply_sites.py`). Own land (raw material + Resource
Sites) -> with the tier's rule, share of rule land in historic growing zones: market tobacco 59 -> 185 (82 %),
terraced coffee 39 -> 121 (88 %), trapiche sugar 153 -> 286 (93 %), market cotton 450 -> 990 (88 %), tea sorting
garden 94 -> 223 (95 %), regulated sericulture 148 -> 277 (96 %), vineyard estate 215 -> 352 (90 %). No rule land in
Europe for sugar, cotton, tobacco, coffee, tea; silk 106 (Italy 93), wine 116. Slave plantations: own land or the
same rule, a little narrower (sugar 270, cotton 915, tobacco 148 locations). Known gaps: no attribute separates the
Caribbean, Brazil's coast, Cuba or Bahia from Guinea and Borneo, so sugar and tobacco get no rule land there and
stand on their raw material and Resource Sites only (watch American sugar and tobacco levels in the next run; the
answer there is more Resource Sites, not a wider rule). The numbers in the list below are the 12-10 ones.

Jan: where a cash crop stands is decided by the location's lasting attributes (climate, topography, vegetation,
soil, fertility, river, coast, lake, raw material), never by region or continent and never by who owns it; researched
with sources; an upgrade tier may stand on more locations than the tier before it. One Opus research agent per crop
group wrote `pp_workspace/cash_crop_sites/specs/<good>.json` (stages per tier) and `research/<good>.md` (history by
era with sources, hits, misses, false sites); `apply_sites.py` there writes them into a worktree (verifies every
emitted trigger against the spec on the location table): `[[site_lines]]` in `config/crop_farms.toml` (rendered as
`pp_<building>_new_sites` by `ppc crop-farms --write`), each tier's `location_potential` = OR { raw material (Resource
Sites come with it), the new sites of every tier up to it }, the tier's description sentence, and
`pp_<crop>_plantation_site` in `pp_plantation_site_triggers.txt`. Map with every crop's progression:
https://claude.ai/artifact/VLx8JeBBjhSU5ipB8TCQnw (the first version's before / after map: RQ47mvb7ogjpC2DSE36Xed).

- Widened (locations the tier adds): trapiche sugar farm +1,442 (age 3), market cotton +3,408, market tobacco
  +2,975, terraced coffee grove +150, tea sorting garden +667, regulated sericulture farm +438, vineyard estate +290
  (game start: one building). The free first tiers keep the raw material and Resource Sites.
- Slave plantations: attribute sites only (sugar 1,539, cotton 3,212, tobacco 2,159 locations, each inside its farm
  tier's set), no `allow` block: slaves to work them are the practical limit. `pp_plantation_owner_allowed` stays only
  for the Settlement.
- Kept on raw material + Resource Sites (no attribute rule fits their history): cocoa, pepper, cloves, saffron,
  chili, dyes, incense, medicaments.
- Main false sites (research notes): sugar outer Indonesia / Melanesia / Guinea (375); cotton Australia, Kongo, Chaco,
  Iberia (788); tobacco Kongo, Chaco, Manchuria, Australia, Italy (758); tea southern Appalachians and Balkans (about
  50); wine Maghreb (50); silk the American plains (54). Mediterranean sugar stays on its RGOs (opening that climate
  would open southern Europe).
- Found, not changed: 16 Resource Sites open too early (chili sites all `min_age` 1, clove sites in Zanzibar,
  Reunion, Mauritius, Cayenne, Penang, Bengkulu at 1; proposed ages in `research/chili.md`, `research/cloves.md`).
- Tests: `test_staple_sites.py` (site keys incl. fertility and river size; "It can also be built" sentence),
  `test_building_upgrade_chains.py` (`_has_crop_gate`: no continent or owner term; plantation without allow).

- Same day (ac5c1f11): the Settlement lost its continent and owner rule (any location below 10 % of its capacity), and Resource Sites carry `open_age` (`config/great_sites.csv`): a site whose history starts after its capped `min_age` works only from that world age (`pp_site_open_<good>`, vanilla's `current_later_age_N_trigger` inside `pp_great_site_allows_<good>_age_<a>`; 162 sites, every chili and clove site among them).

## Slave Trade (2026-11-27, Jan; not tested in game)

- How the game moves people (behaviour, checked against three runs' saves): a traded unit of `slaves_goods` moves people
  only when the market that sold it has slaves standing at its own slave market or slave centre sites. People per unit
  = 1,000 x `TRADE_SLAVE_FACTOR` (0.2, vanilla, unchanged) x min(1, slaves at the seller's sites in thousands / units the
  seller ships that month), shared equally over the buyer market's locations with open slave jobs; with no such
  location the goods are delivered and nobody moves. Producing the good removes nobody. Old World slave markets hold
  almost no slaves (their towns' people mostly share the owner's religion), so their goods are empty; the West African
  slave centres hold 0.3-3.4 M slaves. In the runs the Americas bought most of their slaves goods from the Maghreb and
  Western Europe: 2-300 people landed a month for most of the game, 5,456 in the one save where West Africa sold to
  Brazil directly (history: about 3,000 a month on average, 6-7,000 at the 1780s peak).
- Rule (Jan: what things cost or give, for player and AI alike; no AI weights): the empty supply shrinks, the supply
  that carries people grows, the plantations ask what that supply can meet.

  | | vanilla | PP before | PP now |
  |---|---|---|---|
  | slave market slaves goods per level | 2.0 | 2.0 | 0.5 (every input x0.25, margin kept) |
  | slave centre slaves goods per level | 1.0 | 1.0 | 2.0 (inputs kept) |
  | slave centre `building_enslavement_power` | 0.20 | 0.20 | 0.30 |
  | slave market `building_enslavement_power` | 0.10 | 0.10 | 0.10 |
  | sugar / cotton / tobacco plantation worked method slaves goods | 0.25 (maintenance) | 0.3 | 0.1 (the other goods x1.73-1.76, input cost and margin kept) |
  | `TRADE_SLAVE_FACTOR` | 0.2 | 0.2 | 0.2 |

- Arithmetic: a West African unit carries 200 people as long as its sites hold more slaves (in thousands) than it
  ships units, which every save shows by a wide margin (hundreds of thousands against tens of units), so 25-35 units a
  month from West Africa land 5-7,000 people where plantations have open jobs. A centre at full staffing now makes 2
  units (break-even at about 0.47 of the default price; West African prices sat at 0.49-0.63, where the old 1-unit
  recipe lost money and the centres ran at 10-77 % staffing) and refills its site with up to 300 people a month (the
  engine takes at most 1 % of the largest eligible pop a month). With 20 / 30 / 45 centres (17-43 stood in 1837 in the
  runs): about 32 / 48 / 72 units and 4.8 / 7.2 / 10.8 thousand enslaved a month at 80 % staffing. American demand at
  0.1 per worked level, about 80 % of levels worked: 300 levels 24 units, 600 levels 48, 1,000 levels 80. People landed
  a month at most, while plantations open jobs (filled plantations need only their turnover), with the West African
  refill in brackets (above it the stock at the sites, 0.3-3.4 M, drains slowly):

  | plantation levels | demand (units) | 20 centres (refill 4.8 k) | 30 centres (7.2 k) | 45 centres (10.8 k) |
  |---|---|---|---|---|
  | 300 | 24 | 4.8 k | 4.8 k | 4.8 k |
  | 600 | 48 | 6.4 k, 16 units from elsewhere | 9.6 k | 9.6 k |
  | 1,000 | 80 | 6.4 k, 48 units from elsewhere | 9.6 k, 32 from elsewhere | 14.4 k, 8 from elsewhere |

  At the old 0.3 per level the same plantations asked 72 / 144 / 240 units, up to seven times what West Africa can
  ship, and the rest came from empty Old World goods.
- Old World: the slave markets (1,077-1,335 levels in 1837, about 10 % staffed, prices 0.5-0.7 of default with
  2,000-4,000 units in stock world-wide) keep their margin; their capacity at full staffing falls from about 2,670 to
  670 units a month against 300-450 units of Old World demand (janissary barracks 190-330, slave labour yards 60-190,
  mamluk, galley and ghilman barracks about 30). Expected: the stock drains for some years, then prices rise towards
  the slave market's break-even (about 0.92 of default) and more of the standing levels staff up. Janissary barracks
  maintenance about +7 % at that price (slaves goods are a fifth of it), slave labour yards pay about 1.6 gold more per
  level. People moved by Old World trades are bounded by the few slaves at their sites (East Africa 0.1-2.2 thousand,
  Eastern Europe 1-8), not by units, so the Indian Ocean, Black Sea and steppe trades (50-500 people a month in the
  runs) keep about what they move; Central Asia's slave-market slaves were never exported. American native slave markets
  (64-166 levels) also make a quarter, which takes the local empty supply out of the American markets.
- Not changed: `TRADE_SLAVE_FACTOR` (it would scale every slave trade alike, the Old World ones included), slave centre
  `max_levels` 1 and its sites, slave goods price and transport cost, raids and enslavement rules.
- Unverified in game: whether American importers switch to West Africa (the AI picks by route profit and does not see
  which goods carry people), how many centres the AI builds once they pay, how fast the empty stocks drain.
  Cheapest check: A/B from a 1650-1700 save of run b18a10d6, a few observer years: plantation entries in AI queues and
  plantation constructions, slaves goods bought by American markets per seller region, `SlaveTrade` arrivals in the
  Americas per source market, slave centre count and staffing, Old World slaves goods price and janissary staffing.
- Tests: `tests/test_slave_trade.py` (new values against vanilla, margins and input costs kept, the define untouched).
  Docs: `docs/market_rulebook.md` 8g.

## Great Sites (2026-12-04, Jan; in-game tests: see `docs/great_sites.md`)

- Rule (Jan: the historically outstanding mines, fishing grounds, forests and growing districts become named sites, some
  worked from the start, some waiting for a technology, some to be found; one rule for player and AI; the counterpart of
  level scaling, where ordinary places lose output as they stack). Design and decisions: `pp_workspace/deposits/PLAN.md`;
  research (one note per good, 2,294 sites) and the map page beside it.
- Table `config/great_sites.csv` (written by `pp_workspace/deposits/build_site_table.py`): 1,130 sites, tier 3 legendary
  (20 %+ of world output at the peak) 95, 2 major (5-20 %) 229, 1 notable (1-5 % or among the good's ten strongest) 806;
  `state` known (565) or hidden (565) at game start; `min_age` = the age of the technology that opened it; `family`
  minerals / coastal / land; `modifier` = vanilla's historical base modifier where the site is one of vanilla's 46
  (106 rows; the location template attaches it, so those are always known), `keep` = the Nile delta's seven, whose value
  stays in `pp_nile_delta_adjustments.txt`. Numbers in `config/great_sites.toml`: output +10 / +20 / +35 % by tier, extra
  levels 0.5 / 1.0 x the good group's `deep_stack`, site method 16 % of the building's output value, expedition numbers.
- `great_sites.py` (finalize, `ppc great-sites apply|check`, names in `great_sites_data.py`): one static modifier
  `pp_site_<id>` per site (name = title, description = the historical text) or a `TRY_REPLACE` of the vanilla key at our
  tier value; `pp_great_sites_setup` on `on_game_start` adds the known sites' modifiers and sets the location variables
  `pp_site_<good>` (tier), `pp_site_age_<good>`, `pp_site_levels_<good>`, `pp_site_known`, `pp_site_top_tier`, and for
  hidden sites `pp_hs_<id>` and `pp_site_hidden_<family>`; effects `pp_reveal_great_sites_<family>` (a hidden site becomes
  known for good); triggers `pp_great_site_allows_<good>_age_<a>`; customizable localization `pp_great_site_name` /
  `_text`; the map mode `pp_great_sites` "Resource Sites" (since 2026-12-04 the player name of the whole feature; keys stay
  `great_sites`): the good's icon on a tier-coloured tile over every site, drawn by vanilla's raw goods marker
  (`marker_widget`, placed into `gui/map_markers.gui` by `location_plan.render_markers`; the marker exists only with
  `color_mode = raw_material`, so the map under it is faded and the tooltip is the icon's: name linked to the modifier,
  the modifier's own effect lines via `GetModifier(..).GetDesc`); hidden sites drawn faded while `[map_mode] shows_hidden`
  (display markers `pp_hsite_<good>`, read by nothing else); own icon (vanilla's Mining Charter town right picture); the Great Site chip in the location view (`add_location_chip`, called from
  `location_view.build_window`).
- `great_site_buildings.py` (finalize, after level scaling): a producer gated on its good's raw material may also stand
  on a known site of the good that its age can work (117 producers, 49 goods; farm gates through trigger copies
  `pp_gs_age<a>_<good>__<trigger>`); lines on the rural cap family get a cap with one "Great Site" row reading
  `pp_site_levels_<good>` (36 buildings; land, fish and forest capped lines get none); legendary sites give a site-only
  method in an own slot (38 buildings, the location-gated pattern, labour only). `location_methods.py` reads the site
  gate from the table; `start_market_stock.py` counts the method at known legendary sites.
- Expeditions (hand-authored: `expedition_types/pp_great_site_expeditions.txt`, events `pp_great_site_expedition_events`,
  their effects, triggers, values and text): Prospecting Expedition (minerals), Coastal Survey, Botanical Expedition
  (land) replace vanilla's two surveys (`pp_vanilla_surveys_off.txt`, pinned). Gold up front becomes a purse; the
  capital's own area is surveyed at once where it still waits (`pp_exp_survey_home_<family>`, so a one-location country
  can survey its land), otherwise a start event offers three areas; each area is worked (a construction that takes
  goods), every location there of ours or a subject's gets `pp_surveyed_<family>` and the reveal effect, finds are told
  one by one; then press on or go home. Vanilla's temporary survey bonuses are the result where nothing is hidden. The
  AI may start one only while it has unsurveyed land of the family, is at peace and holds 99 political influence
  (the game's own gate); in a 14-year observer test it started about 25 a year from the fifth year on.
- `pp_great_site_marker_names` (generated, never true) names every per-good marker once, so the game does not log the
  markers no building reads as "set but never used".
- Tracking: the save engine writes `expeditions` (completed and running, per country) and the dataset keeps
  `great_site_markers`; the run report has the page `sites.html` (`run_report_sites.py`).
- Tests: `test_great_sites.py`, `test_great_site_buildings.py`, `test_great_site_expeditions.py`,
  `test_run_report_sites.py`. Start market stock was rewritten by the build (site methods); no recalibration.
- **Stalls nest since EU5 build 27086590 (2026-12-09; fixed 2026-12-10).** Vanilla `expedition_types/readme.txt`: each
  `stall_expedition` adds one, each `resume_expedition` removes one, the expedition waits until all are resumed. Our
  flow stalled two or three times (departure, area survey, the event's immediate) and resumed once, so every
  expedition that pressed on stayed stuck and blocked its type for the rest of the game: run c1778a60 had 1,219 of
  3,165 still running in 1837 (Portugal's botanical survey since 1375), 328 sites still hidden (41 in run 28166d52).
  Now one stall per pending event, right before it (the area survey effects, on_start when the capital is already
  surveyed); the event's after block resumes once. `test_every_hold_has_exactly_one_release` counts them. Saves
  made since 12-09 keep their stuck expeditions.

## Tier 0 Technique Gates (2026-12-10, Jan; not tested in game)

Low-tech societies (start groups 2-5) ran the same processing methods as the commercial heartlands: native Mexico's
cocoa groves fermented in plantation houses, every gold digging ran deep shafts. Audit of every raw-goods method and
the run's advance timing: `pp_workspace/tier0_audit/` (report.txt, audit.csv, adv_timing.py). Rule: every first-tier
building stays open to all; the slot that carries most of its value gets its full method behind an advance, and a
traditional method beside it that anyone can run.

- **Engine (1.4.9):** the method picker (new building, setup building, AI valuation) skips a
  locked method and takes the most profitable allowed one whose inputs are in the market, else the allowed one with
  the largest output; the first method only when every method of the slot is locked or the location has no market.
  Run c1778a60's 1342 save: none of 231 wheat farms without `pp_heavy_plough` run Heavy Plough. The AI's method switcher
  picks one favourite ignoring research and does not move a building whose favourite is locked, so a low-tech building
  keeps its traditional method until it researches the advance.
- **Traditional methods** (12, labour only, `labour: keep`): share x the gated method's output for share x its input
  cost in labour at the floor price (same margin): Heap Fermentation 0.6 (cocoa), Sun-Dried Cherries 0.7 (coffee), Sun
  and Air Curing 0.6 (tobacco), Hand Ginning 0.5 (cotton), Jaggery Pans 0.6 (sugar), Dye Cakes 0.6, Sun-Dried Berries
  0.7 (pepper), Drying Mats 0.7 (cloves), Sun-Dried Leaf 0.5 (tea), Wild Cocoon Spinning 0.5 (silk), Surface Digging
  0.6 (cinnabar), Hand Felling 0.55 (lumber). Labour only because labour is always in the market: a method with goods
  inputs could leave a building on the empty method until the research. The gate pass orders each slot: empty method,
  open methods by output, the gated method last; the mines' existing hand methods (fire-setting, panning, hushing,
  streaming, bell pits, dressing floors, horse whim) are their open methods.
- **Gates**: new first-age advances at ladder level 6 (groups 6-9 hold them at the start), research cost 2, AI weight
  50: `pp_roller_gins` (under Iron Working: cotton gin house, cocoon reeling), `pp_boiling_houses` (under Iron
  Working: sugar boiling house, dye vat curing; both Old World techniques: Iron Working's vanilla allow is held at the
  start by every Old World country of group 6+ and by no American one, so Tlaxcala, the Mixtec and Zapotec states keep
  hand ginning and dye cakes until iron reaches their market; checked on run c1778a60's 1342 save, `who_holds.py`), `pp_curing_houses` (under Trade Fairs: clove curing houses, pepper
  garbling yards, tea withering trays). `advanced_mining` (level 6, AI weight 50 now) gates the full method of the iron,
  copper, silver, gold, lead, tin and coal mines and the cinnabar pit; it hangs under `iron_working`, whose vanilla
  `allow` needs an Old World or African capital, iron in the capital's market or feudalism, so the Americas and Oceania
  run the hand methods until then. `iron_working` gates the lumber mill's two iron-tool methods (same region rule). The
  age-3 tier-1 advances (managed cocoa grove, terraced coffee grove, market tobacco farm) gate the tier 0's
  fermentation houses, washing stations and curing barns for everybody (17th-18th century plantation techniques).
- Advance timing in run c1778a60 (before): groups 3-5 held half of the level-6 advances 15-60 years in (writing by
  1357, Advanced Mining by 1397-1407), 90 % by 1442 (group 3) to 1747 (group 5); the American natives held Advanced
  Mining from 1747 on. Start output (audit, the start buildings at their methods): Americas -14.5 % (70 % of it lumber),
  Sub-Saharan Africa -3.8 %, South Asia -1.9 %, world -1.1 %. Start market stock reads every method of a slot and was
  not recalibrated. Watch: cloves, coffee, mercury early; when the natives and Africa get the gates.
- Tests: `test_buildings_have_at_most_one_free_output_slot_except_provisioning_sales` (`TIER0_TRADITIONAL`),
  `test_replaced_advances_differ_from_vanilla_only_where_the_mod_means_to`, evaluation allow rules in the blueprints;
  the three advance files are start-holdings stage inputs (`cli.START_HOLDINGS_ADVANCE_FILES`).

## Level Scaling (2026-12-04, Jan; not tested in game)

- Rule (Jan: extraction gets worse the more one place does it, manufactures get better; the colonies' fresh sites then
  out-produce the strained old ones): `NEconomy.PRODUCTION_EFFIENCY_BONUS_PER_LEVEL` 0.012 -> 0 (the flat +1.2 % per level of
  every building, which the AI also scored as "expected profit from scale of production", many times the real bonus). Each
  producer gets its own line instead: `config/level_scaling.toml` gives every one of the 226 producers (main good =
  market_short_weight.main_good) a score -1..+1, and `level_scaling.py` (finalize, after the tier lines; `ppc level-scaling
  apply|check`) writes `local_<good>_output_modifier = score x scale` per staffed level at the end of the owning block's top-level
  `modifier` (kept in place on reruns, so the job room line stays first), after removing every own-good line of its
  `modifier` and `raw_modifier`. The line hits every maker of the good in the location and its RGO (no modifier type
  scales one building), so what counts is the stack of all producers of one good in one location.
- Group scales (same day, Jan: stacks differ in depth, an extra level must never lower the stack's output, scale by group):
  `[groups.<name>]` per good group with `negative` / `positive` per staffed level at score -1 / +1 and `deep_stack` /
  `max_stack` (90th / 99th percentile of a good's levels per location in the group, run 879afa56, 1837). Negative: about
  -12 % at the deep stack, capped at `MAX_LAST_LEVEL_LOSS` 0.3 / max_stack (the last level of a 99th-percentile stack keeps a
  quarter of a fresh level with the other output modifiers at -20 %; a test enforces it); positive about +12 % at the deep
  stack, 0.03 at most. Values (neg / pos, deep / max): ore mines 1.2 / 1.3 % (9 / 25), quarries 3 / 3 % (4 / 10), wild
  1.75 / 3 % (4 / 14), forestry 2.4 / 2.4 % (5 / 12), fish 2 / 2 % (6 / 12), crops 1.3 / 1.5 % (8 / 21), cash crops 1.55 /
  2.4 % (5 / 17), herds 1 / 1.2 % (10 / 27), crafts 2.5 / 3 % (4 / 12). The RGO next to deep stacks has almost no workers in
  the run, so it does not change the limit. On the run's 1837 stacks: level-weighted output wild -5.1 %, ore -4.8 %,
  forestry -4.6 %, fish -2.9 %, herds -2.8 %, crops -2.7 %, quarries -1.2 %, cash crops -0.7 %, crafts +4.2 % (the flat
  scales gave -6..-10 % on extraction and +1.6 % on crafts); 99.7 % of stacks keep a last level worth a fifth or more.
- It replaces the own-good lines that did the same job: the tier lines' level bonus (mines and quarries +1.5 / 2.5 / 3.5 % x
  0.75; `level_bonus_factor` removed), the manufacturing tiers' stack malus, the fisheries' -0.4..-1 %, the sheep, the Yard's
  raw +1 % / Purveyor's +0.5 % and vanilla's +10 % per level on the three plantations (now -1.1 to -1.2 %). Kept: the Schwaz
  mine (one level, flat +200 %). Blueprints carry no own-good line any more (74 removed).
- Scores: one Opus research agent per good on shared anchors (-1 placer gold / pearl beds, -0.6 hard rock before pumps, -0.3
  fixed land, +0.3 guild towns, +0.6 industrial districts, +1 Jingdezhen / Lancashire), normalised by the extremes (raw -0.9
  and +1). Notes and the table: `pp_workspace/level_scaling/research/<good>.md`, `scores.csv`, `manifest.json`. Per level
  with the group scales: gold diggings -1.2 %, silver mine -1.07 %, bog iron -1.0 %, iron mine -0.53 %, lumber mill -1.47 %,
  amber collector -1.36 %, sugar plantation -0.95 %, wheat farm -0.51 %, cattle farm -0.39 %; cloth guild +1.2 %, tools
  guild +0.9 %, textile mill +2.7 %, Jingdezhen porcelain +3 %.
- AI (1.4.9): `local_<good>_output_modifier` has its own AI currency; a new
  level's score carries today's per-level profit (k already applied to the stack) minus k x the location's whole output of
  the good, so the AI stops near the real peak; the Market leg's margin reads the modifier too, so the gate shuts the good in
  that location for every producer once the stack is deep enough. A fresh site sees no cost.
- `tests/test_level_scaling.py`. Start market stock and the start planner were not recalibrated: start stacks lose or gain
  output from day one.

## Harbour Merchant Capacity (2026-12-03, Jan; not tested in game)

- Rule (Jan: weaken the trade capacity buildings and give the capacity to geography): the Good Natural Harbor static
  modifier (`location_template_natural_harbor_suitability_good`, scaled by natural harbor suitability 0..1, inject in
  `pp_location_modifier_adjustments.txt`) gives `local_merchant_capacity = 1`: a perfect harbour = one Marketplace level,
  75 % = 0.75, flat coast nothing. The Marketplace line's merchant capacity per level x0.8: Marketplace 1 -> 0.8,
  Merchants' Quarters 1.8 -> 1.44, Grand Marketplace 3 -> 2.4, Commerce Center 7.2 -> 5.76; their burgher trade capacity
  and the port buildings' own capacity (1 / 2 / 4 / 7.5 / 10) unchanged.
- Why natural and not Harbor Capacity (`harbor`): harbor capacity is natural suitability plus port buildings, so it would
  count the coast twice and let capacity be bought again; natural suitability never changes, so the AI never values the
  line (local_merchant_capacity on the development modifier crashed the AI's development valuation in 1.3.11).
- Size on run 879afa56 (local capacity before country multipliers; world capacity 2,190 in 1342, 18,725 in 1837): owned
  ports with positive suitability ~990 (1342) -> 1,240 (1837), 386 -> 500 points, so +386 -> +500; the cut -401 (1342),
  -501 (1452), -641 (1602), -756 (1702). By super-region in 1452, against its own trade-building capacity: Europe +5 %,
  Africa +5 %, Asia -11 % (-14 % in 1702); gainers Norway, England, Castile, Portugal, Brittany, Denmark, losers the
  inland Chinese and Indian realms. Capacity is ~98 % used, so trade moves with it.

## Life in the Desert (2026-12-26, Jan: development and cost maluses on location attributes, sized with the World Builder; one full game)

In the full games the desert climates (`arid`, `cold_arid`) ended with 73 to 93 million people. History had about 30 from 1500 to
1700 and 35 in 1837, and the World Builder's own maximum for that land is 34: the only climates far above it (steppe and
Mediterranean stay below theirs). Two causes: nothing made life there dearer than elsewhere, and a level of land improvement
gives the same 10,000 or 20,000 people of land everywhere at the same price. Three lines on the climate, nothing by region,
country or date; people who are fed still grow (`growth only from food`).

- **Peasants eat 10 % more** and **development grows at half speed**: `[worldbuilder.attribute_effects.climate]` in
  `constructor.toml` (`local_peasants_food_consumption = 0.10`, `local_monthly_development_modifier = -0.5`), written into the class
  injects by `ppc worldbuilder apply`. History: fields lie fallow every other year, water is lifted and canals are cleared
  by hand. The start food model reads the eating line (`climate` in `start_food_terms.py`, the budget and the 96-month
  validator), so the planner answers it at the start (+56 Taverns, +67 fisheries, +48 Granaries in the deserts).
- **Land improvements cost more there**: `[worldbuilder.improvement_price]`, families of improvements and the share added per
  climate: field management +200 %, clearing +100 %, water works nothing. Sizes from the World Builder's capacity ledger:
  what field work makes possible in the deserts is a third of the average place's (0.35 / 0.33), clearing a half
  (0.55 / 0.49), water works lie above the average (1.23 / 0.85).
- **How the price works** (`improvement_price.py`, part of finalize, right after the estate co-payment): the engine looks up
  `local_<price key>_cost_modifier` on the location for every price. Vanilla defines none; a modifier type of that name is
  enough. A key is shared by every building of one gold price, so `estate_copay.plan` gives the families keys of their own
  (`pp_cg_land_works_fields_1_price`). Files: the climates' lines `climates/pp_wb_improvement_price.txt`, modifier types, icons,
  texts, and `script_values/pp_improvement_price.txt` with `pp_ip_<key>` = what the place makes of the price. The estates' full
  price, the AI's payback term and the Construction Plan multiply by it; a new reader of a building's price has to as well.
- **Sizing** (province simulator on three games, `pp_workspace/overpop_2026-12-25/peasants/cost_sim6.py`; desert people in millions,
  1502 / 1602 / 1702 / 1837): history 28 / 30 / 30 / 35, without the set 33 / 39 / 48 / 76, with it 25 / 27 / 33 / 56. Eating +20 % starves
  the deserts before 1500 (18 / 20 / 26 / 48) and fits history worse; the other regions hardly move.
- **In game** (new game to 1437 and the 25 Dec game continued 1702-1732, against that game and four others): desert people 29.8 M in
  1437 (five games 30.3-33.5, mean 32.4), rest of the world inside the spread; desert peasants' eating +10 % is about +5 % of a
  desert province's food, stores 2 to 3.5 months lower, 27 % of desert people under 3 stored months in 1437 (17 %). From 1702 the 30
  years cost 1.5 % of the people (simulated 7 %) and not one field or clearing level was built (16 in the old game): the
  simulator overstates the eating by about two thirds, so +10 % in game does what +6 % does there: 28 / 31 / 37 / 60 M, on
  history in 1502 and 1602, above it later. The price: same country, same building, x3 in the marked climates (one-year test).
- **Full game** 26 Dec 03:15 (6d57cfbe) against 25 Dec 08:28 (8540516e), one game each: desert people 27.8 / 29.8 / 35.0 / 44.8 /
  70.8 M in 1402 / 1502 / 1602 / 1702 / 1837 (30.9 / 37.1 / 41.4 / 52.0 / 93.6; five games before 71-94 in 1837; history - / 28 /
  30 / 30 / 35). Their idle peasants 42 M (59), location tax 8.2k (7.6k), development 17.5 (24.6). Field levels built in the deserts
  126 in 500 years (332). The rest of the world 1,128 M (1,159). On history to about 1550, twice history at the end.
- **The Middle East and North Africa as a whole hardly moved** (124 M against 131, history 33): the desert part 38 M (48), the rest
  86 M (83), most of it mediterranean climate (Maghreb coast, Anatolia: 44 M, five times its start), which southern Europe shares.
- `TRY_INJECT` into a climate the game does not have is silent; `improvement_price.apply` checks the names.

## Overused Land: Subsistence Peasants Leave (2026-12-25, Jan: no endless stacks of subsistence peasants; the start stays)

The late game piled subsistence peasants onto land that could not hold them: 407 M people lived in places over twice
full in 1837. The engine applies the static modifier `overpopulation` at strength people / capacity - 1, every month and
without an upper limit, so the whole mechanism sits in that one modifier. No script, no pulse, no brake on births (Jan's
rule: a fed people always grows; `tests/test_overused_land.py`).

- `static_modifiers/pp_capacity_pressure_effects.txt`, per unit over the land: `local_migration_attraction` -10 (-0.75),
  `local_peasants_migration_allowed = yes` (peasants of serf realms may leave overused land), peasant food +50 % (+25 %;
  the start food models read `overpopulation_consumption` 0.5), Tavern takings -25 % (`local_pp_tavern_sales_output_modifier`).
  An open job still weighs more in a town moderately over its land (+1.5 per 1,000 open jobs, up to 4,000 of them).
- **The Tavern does not feed subsistence peasants.** The Stored Food refresh keeps the province variable `pp_sf_guests` =
  what the province eats less what its subsistence peasants eat (`pp_subsistence_eating`), from the walk it does anyway
  (`[stored_food] walk_sums`). `tavern_max_level` = the levels whose Hot Meals cover the guests, whole levels
  (`pp_tavern_levels_for_guests`); the old rows (rank, development, harbour, terrain) count only before a province's first
  refresh, so the start placement does not change.
- **Later tiers of the two great wet-land improvements**, so Asia's land can grow with its people: Irrigated Fields (10k)
  -> Double-Cropped Fields (20k) -> Garden Fields (30k); Paddy Water Control (10k) -> Winter-Cropped Paddies (20k) ->
  Double-Rice Paddies (30k). One shared cap per line (`[worldbuilder] upgrades`, strength 2/3), prices 1,680 and 2,430
  gold, unlocked by the free farming advances Green Manuring (age 4) and Agricultural Manuals (age 5), because Asia holds
  the farming institutions two centuries late.
- The render snapshot never keeps `script_values` or `setup` files any more (`render_snapshot.NOT_RENDERED`): a stale copy
  took the caps of these four buildings back out on every build.
- Tested in game (pairs of 20 years with and without the set from saves of 1402, 1502, 1602, 1702 and 1777, 15 years from a new
  game). Start: people the same to the thousand, +0.4 % start building levels, 1352 people 290 -> 284 M (the plague differs), tax
  4.6 -> 5.0k. People in places over twice full after 20 years: 1422 15 -> 8 M, 1522 47 -> 23, 1622 123 -> 55, 1722 206 -> 81.
  Towns short of hands gain more people than before (+0.2 -> +1.0 % a year after 1602). Location tax +0.9 / -3.7 / -9.2 / -1.6 %.
  Places of 200,000 and more lose 8-19 % of their people and 8-17 % of their burghers, smaller places gain.
- **Burghers `migration_factor` 0.5 -> 0.15** (the peasants' own): in the test from 1777 the burghers of 165 crowded cities left at 2-3 %
  a year, faster than the landless (1.7 %), and Niihari fell from 44,000 to 18,000. Everywhere else nothing much changes: most
  burgher moves are the one person a small group always sends, and new burghers come from promotion (266k a year against 80k moving).
- **An old save starts with a famine:** its crowded places suddenly eat up to twice as much, so the people under 4 stored months
  go 7 -> 16 % after 1602 and 8 -> 31 % after 1702, back to 10 and 18 % within 20 years. A game played from the start never
  builds that pile; judge the set only by such a game.
- **Full game 25 Dec 08:28 (8540516e) against 24 Dec 10:06, one game each:** people in places over twice full 1602 102 -> 20 M, 1702
  200 -> 31, 1837 417 -> 91; subsistence peasants 62 -> 57 % of people in 1837 (history 42); laborers 142 -> 185 M, burghers
  14.5 -> 18.0, location tax 173k -> 260k, gold put into buildings 252 -> 386 M, hunger 4.2 -> 3.6 %, Taverns 9,550 -> 4,846
  levels, 12,580 levels of the two top field tiers. World 1,241 M (1,097, history 1,124): above history in Europe (316 against
  240), the Middle East and North Africa (131 against 33), below in East Asia (339 against 465).

Holy cities (same day, Jan): the 15 holy sites of type `city` (Constantinople, Rome, Varanasi, Kanchipuram, ...) kept
vanilla's +50 % population capacity, the last sizeable capacity percentage in the game. `holy_site_types/pp_holy_site_adjustments.txt`
is vanilla's block without that line (tested against vanilla in `tests/test_project_config.py`). Not tested in game.

## Tavern Cap: Enough to Feed the Province (replaced 2026-12-25 by the section above; 2026-12-23, Jan: "in the upper parts, it seems to not rise enough")

- `tavern_max_level` has no upper limit any more (a flat 36 before) and is never below the levels whose meals cover all
  the province eats (`pp_tavern_levels_feeding_province` = the province variable `pp_sf_cons` / `tavern.province_food`,
  32 meals a level, `config/victuals_logistics.json`; cap row "Enough to feed the whole province"). The other rows are
  unchanged, so no cap falls. Whether a level is built is the build rule's business (`pp_tavern_build_open`: store
  short in 24 months at its real rate, the level at least half used, one at a time).
- Why: in the game of 23 Dec 02:13 Venice stood at 36 Taverns from 1742 to 1837, all at full service and earning 20-66
  gold a month, for a province that ate 2,000 food a month. Its store went from 20,600 (1782) to nothing (1797) and
  stayed empty, and the city fell from 529,000 to 273,000 people while influenza came twice. Six towns stood at 36 in
  1837 (Cologne, Kyoto, Stockholm, Baghdad, Hormuz, Venice); Venice was the only one with a short store.
- The start planner reads the same script; a province has no `pp_sf_cons` before the first refresh, so start placement
  does not change (`start_rules.Rules.test`, key `province`).
- Tests: `tests/test_victuals_logistics_caps.py`.

## Trade Missions (2026-12-14, Jan; branch `estate-copay`, not tested in game)

A fourth expedition, **Trade Mission** (`pp_trade_mission_expedition`, commercial, by sea; players see "Merchant Voyage",
because Mission and Embassy are building names): a fleet sails to a trading
port on a coast next to one where the country is already present, asks one of a few rulers of that coast for a charter,
and on success gets one step of its own merchant house there (Trade Office, Fondaco for its builders, Hanseatic Kontor
for the Hansa) built at once, a trade agreement opinion both ways (+150 for 40 years, so the engine good-relation rule
holds for later steps), presence on the coast, prestige and ten years of merchant power. Why: Europeans hold no merchant
capacity in Indian and East Asian markets and Asians none in Europe, because a house needs the host opinion of 100 and
the AI never works for it. Same rules for every country; no country names, dates, scripted wars or AI-only gates.

- Coasts and sea legs: `config/trade_missions.toml` (11 coasts of game regions, 14 legs; Atlantic Europe to Japan is
  seven legs either way, round Africa or through the Levant). `trade_missions.py` writes the coast triggers, effects,
  values, the arrival event (one text per coast), its texts and the opinion (`ppc trade-missions apply|check`, part of
  `ppc build` after the Great Sites pass; region names are checked against the game map).
- Presence: own or a subject port on the coast, any building of ours in a foreign location there, or a mission house
  there (country variable `pp_tm_at_<coast>`, kept for good). Target: a random host port (market centre, port, town or
  more, owner not us, our subject or overlord, not at war or rivalry with us) of a next-step coast, far coasts weigh
  more (1 + 2 x legs from the capital coast). Departure from our own port nearest to it; both waypoints are ports.
- Host decides: a player host gets an event; an AI host agrees with 55 + 0.2 x its opinion of us, +10 per point of the mission standing (voyage events), 10..95. Refused: richer gift (AI hosts),
  another court of the coast, or home; a refuser is skipped for five years.
- Voyage events `.10`-`.18`, at most two a mission, never holding the fleet; a ship is lost only while the navy keeps
  more than three, else its worth in gold.
- Price and gate: 0.3 years of income (at least 150) x (1 + 0.25 x missions done), the game political influence, 10 + 5
  per mission ships (at most 30) with a heavy ship or transport, maritime reach 0.25, trade reach 0.15, the age-2
  institution-free advance Naval Initiative, peace, one at a time, 8 years cooldown.
- House cap: every completed mission raises `pp_merchant_house_cap` by one (`add = var:pp_tm_done`), so the mission
  house never blocks a hand-built one. A house already ours in the port gets a step up to 4, else the gold comes back.
- Holds: one stall before each event that holds the fleet (arrival, a player host answer, a refusal, another court), one
  release in its after block (`pp_tm_release`); `tests/test_trade_missions.py` counts them.
- Same day: the Botanical Expedition costs 0.6 of the other two (`botanical_cost_factor` in `config/great_sites.toml`,
  `pp_exp_cost_botanical`).

Design, coast table, unverified engine assumptions and open questions: `docs/trade_missions.md`. Console test:
`pp_workspace/trade_missions_test/`.

- 2026-12-16 (Jan, after run a3a021fe: Europe first in India 1679, Venice, Genoa, Ottomans, England never sailed): no
  Naval Initiative and no peace gate; ocean legs (Atlantic-Guinea, Atlantic-Cape, Guinea-Cape) need New World and an
  own port on the coast left; no Levant-Red Sea or Maghreb-Guinea leg; price +10 % per mission (25), cooldown 6 years
  (8); the agreement is the host's opinion only and ends at war (`on_action/pp_trade_mission_war.txt`). Study
  `pp_workspace/trade_missions_study`. Not tested in game.

## Trade Reach (2026-11-24, Jan)

- Rule (Jan: nations that invest in trade and are built for it get better at it over time; a nation that is not trade
  focused must not jump in with gold; the mellow variant, "so we don't fuck over some countries"): the base trade range
  (1000) and every percentage trade range modifier stay; the flat trade range of the researched advances
  (`pp_advance_trade_range`: merchants and trade, the age 2 and age 3 range advances 250 each, chartered companies and
  joint stock companies 200 each, and the seven country and culture advances with a `trade_range` line, 150-200) counts
  by `pp_trade_reach` (0.5..1). The auto modifier `pp_limited_trade_reach` takes the rest off (`trade_range = -1` scaled
  by `pp_trade_reach_shortfall`), like the maritime reach. `NCountry.MERCHANT_DISTANCE_COST_DIVISOR` 200 -> 300 the same
  day (800 vanilla).
- Points (all numbers in `script_values/pp_trade_reach_values.txt`; fit in `pp_workspace/trade_range_study/sim2`,
  `r3_best_weights.json`): burghers 10 per percent of the population above 1.5 %, at most 45
  (`percentage_pop_type_in_country:burghers`); seafaring 40 x `pp_maritime_reach`; capital economy up to 30 (its half of
  the slider), plutocracy up to 15 (linear over the whole slider), naval and free subjects up to 15 (their halves); people
  in towns and cities 0.5 per percent, at most 15; trade buildings at home up to 15 at 4 levels per 100,000 people
  (`total_effective_building_levels` of the marketplace line, port authority, stock exchange, trading hub, entrepot,
  market warehouse, funduq, caravan stop, caravanserai; not the merchant houses or banking offices). Raw reach = points /
  150, clamped 0..1 (the simulation's 100 saturated the trade nations by 1450; Jan wants them to keep improving); reach =
  max(0.5, raw); a country without locations has no points (the floor). The raw reach also sets the merchant house cap
  ("Merchant Houses").
- The town share is the one input that walks the country's locations: `pp_refresh_trade_reach`
  (`scripted_effects/pp_trade_reach_effects.txt`) stores it in the country variable `pp_trade_reach_urban_share` once a
  year from the Subsistence Land pulse (`on_action/pp_subsistence_land.txt`, the cost switch stops only Subsistence Land)
  and at game start; a country created later has 0 town points until its first pulse. Everything else is read live.
- Text: the modifier's description names the inputs and shows the viewing player's points per input
  (`GetPlayer.MakeScope.ScriptValue`); the points total carries one described row per input (`PP_TRADE_REACH_*`).
- Estimated reach at 1342 (run 5023bdba, points / raw / house cap): Venice 143 / 0.95 / 8, Ragusa 122 / 0.81 / 7, Hormuz
  88 / 0.59 / 6, Genoa 87 / 0.58 / 6, Aragon 82 / 0.54 / 5, Pisa 81 / 0.54 / 5, Granada 63 / 0.42 / 4, Yuan 61 / 0.41 / 4,
  the Mamluks 56 / 0.38 / 4, Novgorod 42 / 0.28 / 3; landless countries (the Hansa, the banks) 0 / 0 / 1.
- `tests/test_trade_reach.py`. Not tested in game.
- Land and sea (2026-11-29, Jan: "land trade range and naval trade range ... sensible throughout the game"): the game
  has ONE trade range; `naval_range` is the navy's range and no trade rule reads it. Land and sea differ only in the
  route cost (sea steps x `TRADE_SEA_MULTIPLIER` 0.3 + `TRADE_PORT_COST` 5 a port, rivers cheaper; about 15-30 km of sea
  or 4-8 km of land per raw cost point, 5 points of range per raw point) and in the trader's `trade_sea_efficiency` /
  `trade_land_efficiency`, which divide the sea and land parts. Measured in run 0f0a5482 (range implied from each
  trade's capacity per unit): about 1,000 for everyone in 1342 (sea about 3,500 km free: Venice-Levant, Black Sea,
  Flanders; land about 1,000 km: Venice-Nuremberg; caravans 2-6x), trade nations 1,800 / land powers 1,000-1,600 in
  1552, 2,700-3,000 / 1,400-2,300 in 1752. The ocean routes stayed dear (Lisbon-Canton 4.5x for a trade nation in 1752),
  so the Global Trade advance's sea efficiency went 0.15 -> 0.50 (`advances/pp_institution_advances_adjustments.txt`):
  about 1.5x then, land unchanged, nothing before Global Trade (about 1600). Base range, divisor, reach rule unchanged.
  Docs: `docs/market_rulebook.md` 8i.

## Location Plans (town-right plans until 2026-11-21)

Branch note (2026-11-20, Jan): `town-plans` became the working branch `0.11` (in development, not released; the mod's
version field stays 0.10.0 until a release). `town-plans` and `location-profiles` no longer exist; where this file
names them, read `0.11`.

- The Construction Plan's one per-location decision is a plan (77: 75 goods + `food` + `trade`; `town_plans.py`, its
  module docstring is the contract), set and removed only by the mod's button (Location Plan window, the location
  window's Plans row), any owned location incl. rural, several per location. Location Profiles and the Location Plan
  marks (goods and building marks) are gone.
- Plans as markers (2026-11-21, Jan: "why did we add the level 0 rights? ... We just use our plans, and the plans
  apply the relevant town rights if the setting is turned on"; tested in game the same day, `docs/location_plan.md`
  "Tested in game (2026-11-21, plans as markers)"): location variable `pp_tplan_p_<plan>`, `pp_tplan_any` while one is
  held (trigger `pp_tplan_held`; `pp_tplan_held_scan` asks every marker), country list `pp_tplan_locs` (kept by
  `pp_tplan_flip`; the Locations look `pp_lprof_gather` and the charter look walk it, script has no iterator over
  locations with a variable; the gather sweeps off what the country no longer owns or holds no plan). An owner change
  strips them: `on_location_changed_owner` -> `pp_tplan_owner_changed` -> `pp_tplan_owner_changed_effect` (off
  `scope:loser`'s list, its Locations saving released, generated `pp_tplan_strip`). The closer's location list
  `pp_pclose_for` became variables `pp_pclose_for_<plan>` (`pp_pclose_for_held`, `pp_pclose_for_clear`). GUI test
  `Location.MakeScope.Var('pp_tplan_p_<plan>').IsSet`; the map mode draws the plans' icons, then the real rights. Until
  then each plan was a town right `pp_plan_<plan>` (`potential = { always = no }`, no bonus, `kept_at_conquest = no`,
  its own slot and colour); file, text and the 77 icons removed (`town_plans.stale_paths`). Old saves keep each former
  plan right as a typeless town right and lose their plans; the mod ships no cleanup, a one-off console file
  (`pp_plans_restore.txt`, kit `pp_testing\townplan_test_20261120\gen_restore.py`) restores a running game.
- The Locations rule group (key `profiles`, code 105) builds for every held plan, forced (no payback limit, no market
  limit): the good's producers level after level, the newer tier as it unlocks (upgrade first), food = staple food
  producers + Province Food buildings, trade = trade buildings; for the 15 plans whose producers need a town or city it
  raises the rank first (`pp_tplan_raise` -> `pp_cplan_country_rank_up = { rank n why = 105 }`, state 11 where it
  cannot). While the setting "Grant a plan's charter and rights" is on, Towns and Buildings grants a planned town the
  good's real specialization charter (18 goods; iron its rights) and swaps charter for rights by revoke + grant
  (`pp_cplan_country_plan_rights`), at the normal influence prices.
- Engine (1.4.9; for the real charters): a script grant
  skips every check and can stack duplicates (every grant is guarded); every held right counts against the slots; a
  rank change revokes the newest rights above the slot count; every script grant / revoke sends the game's town rights
  message. For the plans (in game 2026-11-21): `on_location_changed_owner` fires for `create_country_from_location`
  and `change_location_owner` with `scope:loser`; a saved right whose type is gone loads typeless, only
  `revoke_town_rights = this` inside `every_town_rights_in_Location` removes it.
- Limits: one charter per town; a two-steps-old tier upgrades only while the middle tier can still be built; plans are
  lost on every owner change (peace deal and annexation not tested); several plans in one location take turns by
  default (setting "best payback first").
  `docs/location_plan.md` (the feature), `docs/location_profiles.md` (the engine's internal names),
  `docs/construction_plan_country.md` "Plans: charters and rights".
- Tested in game 2026-11-20, plans still town rights (plan test world, Castile, two years; `docs/location_plan.md`
  "Tested in game (2026-11-20)"): grants on rural locations, the button and the Plans row, builds, the rank raise with the plans surviving it, a charter granted
  to a planned new town. Charter to rights, an owner change and a tier upgrade: tested in the third round (below). The game's town rights messages
  (`TOWN_RIGHTS_GRANTED` / `_REVOKED`) are redefined without the pop-up in `main_menu/gui/messagetypes/pp_messagetypes.txt`
  (a mod file may redefine a vanilla message type; verified in game). While the Construction Plan is off, the Location
  Plan window says so and carries the switch.
- Plans free their workers (2026-11-20, Jan; plan setting, default on, `pp_tplan_free_off` = off; not tested in game as
  a rule): where a plan's next level waits for workers and nothing else in a look, the location's turn closes ONE other
  business of the player's there (open, producing, staffed, unsubsidised, no plan of the location wants it, no
  logistics / improvement / public building, its workers peasants or the level's pop type, food makers only while the
  province's store is not short, never a type the player reopened by hand), least profit per worker first, then waits
  a look; the plan's state is 14. Script cannot close a building: the building goes on a country list and the hidden
  scripted widget `gui/pp_plan_closer.gui` closes it with the game's own GUI function, a scripted GUI handshake takes it
  off (mechanism proven in game 2026-11-20). Taking the plan off or the setting off reopens them; the lists are emptied
  every month. `plan_closer.py` (generated lists), `pp_plan_closer.txt` (hand-written), `docs/location_plan.md` "Plans
  free their workers", `tests/test_plan_closer.py`. Closed buildings no longer count as open jobs in the free-worker
  count (`pp_cplan_free_peasants_here`).
- Third round (2026-11-20 morning, Jan: test the untested paths, think the cases through; 8bd92898 + results commit,
  all tested in game, `docs/location_plan.md` "Third round" and "Cases thought through"):
  - Tested and working: charter to rights (the script revoke in the swap is free), a tier upgrade, an owner change
    (plans gone, the rule's closings reopened by the game, a real charter kept), a building opened again by hand.
  - Food plan: farms first (the staple farm with the best return here, `pp_cplan_farm_roi_<type>`), kitchens only
    where the farms have nothing to do, a Tavern only while the province's store is short (`pp_tplan_do_food`). Trade
    plan: `[construction_plan] trade_plan` (Marketplace line, Port Authority, market centre buildings), in start order.
    A plan whose standing buildings are full starts another of its buildings. "Never at a loss" only for buildings
    that make a good.
  - A town's specialization follows its plans (another specialization makes way once the planned line is the bigger
    one and that good has no plan there; revoke and grant in one step; `pp_tplan_cwait` = why a charter waits, shown in
    the plan's tooltip). Taking a plan off keeps its charter.
  - Plans come first for their location's workers: the Businesses rule builds nothing where a plan waits for workers
    (`pp_lplan_wk`) or a closing is under way (`pp_pclose_wait`); both checks sit in `pp_cplan_business_site` and the
    Businesses look's limit.
  - Two more plan settings: "Other businesses in planned locations" (`pp_tplan_alone`), "Grant a plan's charter and
    rights" (`pp_tplan_rights_off`). Taking the last plan off a location drops the group's saving for it; switching
    the Construction Plan off opens every building the plans closed.
- Fourth round (2026-11-20 afternoon, Jan: how does it scale, feedback for the money sliders; tested in game,
  `docs/player_construction_manager.md` "Feedback for the money sliders" and "The look runs in daily slices"):
  - The Locations look runs in daily slices (`[construction_plan] look_slice_min` 60, `look_slice_days` 24; hidden
    event `pp_construction_plan.1`): every planned location is walked within the look's month, so the group counts
    again what all its plans are missing. A turn that begins while the group already saves only sets states and counts
    gold (no start, no closing, no worker mark).
  - Forecast numbers per rule group (`construction_plan_forecast.py`: gold coming in, what the group lacks, its years,
    the weight it would need, one step up and down, its situation by look). The window reads them as kept country
    variables (`pp_cplan_forecast_store`); never put a formula that walks or re-derives the weights behind a value the
    window shows every frame (it cost 4 s of script time in 12 s, measured).
  - The window (`construction_plan_status.py`): a white bar under each gold weight bar (what the group asks for), a
    status line under each row, step tooltips on - and +, one line for the whole plan, and in each cog pane the
    status, a second chart (the situation over the last twelve looks) and a pane that scrolls as a whole.
  - Test pitfall: a console `tick_day` over a look and the next month's start gives the hidden widget no frame, so
    the closings of that look never happen and their types land on the keep list. Stop a tick right after a look.
- Fifth round (2026-11-20 evening, Jan: no scrolling, more plan options, a real budget; NOT tested in game;
  `docs/player_construction_manager.md` "Wide window and monthly budget", `docs/location_plan.md` "Plan options"):
  - The window is 1360 x 820 and nothing scrolls except the two lists of what was built: Global Settings in two
    columns (settings left, pane right), Towns and Buildings in two columns, Plans with all icons at once. Each tab
    module has a test that sums its fixed heights against the body: keep it true when adding rows.
  - Monthly budget under the gold reserve (`pp_cplan_budget`, `pp_cplan_purse_share`): at most that much new gold is
    shared out a pass; 0 = no limit.
  - Plan options are data: add one to `town_plan_options.OPTIONS` (the window renders it by its kind and `where`),
    implement its value and scripted GUI in `town_plans.py`, default = no variable set = no cost in the look. Plan
    states 15 (production efficiency below the line) and 16 (held back by the plan's options).

## Release Checklist

- Treat an explicit request to create or publish a release as authorization for the one final guarded live sync required by this checklist. Confirm the exact `constructor.local.toml` deploy target before running it.
- Do not publish or finalize a GitHub release until every step below is complete:
  1. Confirm the release scope, mod version, supported EU5 version, target branch, and tag. Preserve unrelated or intentionally unpublished working-tree changes.
  2. Run the normal pre-release validation, including `uv run ppc blueprint parity`, constructor validation, and the full `uv run ppc test` suite. Resolve every unexpected failure before continuing.
  3. Merge and push the exact release commit, confirm `main` is clean, then run `uv run ppc sync --yes` against the confirmed live target.
  4. Verify release-critical deployed files match the repository output byte-for-byte and run the final relevant tests after sync when the sync/build path could have changed tracked output.
  5. Inspect recent GitHub releases with `gh release list` and `gh release view <previous-tag>` before drafting notes, so the title and writing style remain consistent.
  6. Write short patch notes about player-facing mod changes only. Exclude constructor, parser, test, CI, and other tooling changes unless the user explicitly asks to mention them. The release zip's top folder is the live name `Prosper or Perish (Population Growth & Food Rework)`, not the repo's `mod/pp`: the release text tells players to copy that folder.
  7. Create or update the release, then verify its tag, target commit, title, body, publication state, and URL. If a release was published before its final sync, complete the sync and explicitly re-verify or adjust the release before reporting completion.

## Localization

- Localization is player-facing in-game text, not implementation notes or a restatement of user instructions.
- Do not hardcode balance values in localization when a modifier, scripted value, building tooltip, or generated modifier effect can display the current value.
- Explain what the player should understand and where to inspect effects; let modifiers carry exact changing numbers.
- When a linked modifier or concept tooltip already displays food-storage modifier effects, do not restate those values in Europedia prose.
- Player-facing names of the population capacity (Jan, 2026-10-10): **Arable Land** (the total: what a location's land
  can feed, in people; farms take from it, improvements add to it); its states **Abundant Arable Land**
  (`abundant_free_land`), **Available Arable Land** (`available_free_land`), **Overused Arable Land** (`overpopulation`);
  the location's own land (World Builder baseline, the land panel's tooltip row) is **Natural Arable Land**, one concept
  (`pp_location_potential`, hand-kept; "Location's Land" merged into it 2026-10-28). Engine and script keys stay. Link
  Arable Land in text with `[population_capacity|e]` (vanilla concept, no prefix; its description, in
  `localization/replace`, is also the Arable Land card's lead). "Farmland" (as a capacity term), "Free Land",
  "Overpopulation" and "Settled Land" are retired; `tests/test_europedia_style.py` fails if they come back. State icons:
  `tools/build_arable_land_icons.py`.
- The location view's land panel (`arable_land_bar.py`, names 2026-10-28, Jan): the top bar is the **Land Usage**
  (`[Concept('population', 'Land Usage')|E]`) = **Urban Land** (`pp_townsfolk`: everyone but the subsistence
  peasants; brings its own capacity) + **Subsistence Land** (the static modifier `pp_subsistence_land`, no concept:
  its name and `STATIC_MODIFIER_DESC_` are the text, links are `[ShowModifier('pp_subsistence_land')]`); the bottom bar
  the **Land Capacity** (`[Concept('population_capacity', 'Land Capacity')|E]`)
  = Urban Land + **Free Arable Land**, then past its end **Farm Land Usage** (`pp_farm_land`) and **Unimproved Land**
  (links Land Improvements). The land states' one-line definitions (`PP_LAND_CHIP_*`, chip and tooltip) read Land Usage
  against Land Capacity. The legend is one unwrapped line: keep it within the panel's 546 px (game font, 12 px).
- One thing, one entry, one text (Jan, 2026-10-28): the text sits on the game object (a good's or building's `_desc`,
  `STATIC_MODIFIER_DESC_`, a situation's `_desc`, a vanilla concept's desc in `localization/replace`) and links open
  the object; never a "P&P:" concept beside it. A Europedia card shows its object's own name and text
  (`docs/mod_authoring_rules.md`, "Concept files and entries").
- Europedia cards use the card style in `in_game/gui/shared/pp_europedia_style.gui` (banner, lead, sections with flows,
  scales and goods rows; rules in `docs/mod_authoring_rules.md`, first card Variable
  Harvests, 2026-10-09). Their text has no numbers at all: values sit behind concept, modifier and goods links.
- Use plain text in situation panes and generated static-modifier descriptions unless that target UI is verified to support inline concept links; unsupported formatter tags spam `error.log`.
- Situation panels: the game opens `gui/panels/situation/<situation key>.gui` when a situation is clicked. The Variable
  Harvests panel (`in_game/gui/panels/situation/harvest_situation.gui`, 2026-10-10, not yet seen in game) is vanilla's
  `situation_panel` with `situation_card_common` sections; its texts (`PP_HARVEST_SIT_*`, pp_situations_l_english.yml)
  sit in its own `text_multi` widgets like the Europedia cards and carry links. The situation's tooltip texts
  (`harvest_situation_desc` / `_monthly`), its map tooltip and its legend stay plain. Picture and icon:
  `tools/build_harvest_situation_art.py`; tests: `tests/test_variable_harvest_situation_panel.py`.
  The welcome panel (`pp_mod_welcome_situation.gui`, 2026-10-10, not yet seen in game) is an introduction
  (`PP_WELCOME_SIT_*`) and one button that opens the Europedia on its Prosper or Perish section
  (`OpenLateralView('encyclopedia')` + the variables `pp_encyclopedia_active` = yes, `pp_filter` = all); the situation
  never ends, the player closes it. Picture from the same tool; tests: `tests/test_welcome_situation_panel.py`.
- Internal goods (2026-10-14, Jan): `offset`, `logistics`, `local_food` (Province Food) and `province_food_sales` are
  hidden from the market's goods lists, the goods ledger, the markets ledger's surplus/demand icons, the market
  tooltip's Greatest Local Surplus/Deficits and the trade-order goods picker (view only; goods tooltips, building
  panels and methods still show them). The list is `INTERNAL_GOODS` in `tools/port_vanilla_gui.py`, which writes the
  template `pp_hide_internal_goods` and the tooltip table column `pp_GoodsMarketTableColumn` (`in_game/gui/shared/
  pp_internal_goods.gui`, the column built from vanilla's `TooltipTableColumn`) and the five vanilla files (goods rows
  as `vbox`, icon rows as `dynamicgridbox` with `ignoreinvisible`, tables five rows high in a scroll box over the first
  nine, so hidden goods leave no gap and top-five lists keep five); a new internal good goes into that tuple, then
  rerun the tool.
  Tests: `tests/test_internal_goods_gui.py`.
- Research time in the advance tree (2026-11-25, Jan: "you should see straight when you look at it how long each
  research takes ... in years ... maybe with colours"; "in the space of the advancement thing ... not dangling around
  ... write years out ... classy as it did before"; "somewhere at the top, where it can't be hidden" by a card whose
  effect rows scroll; tested in game as Scotland, new game): every advance a country has not researched carries a
  small badge in its card's upper right corner, beside the medallion: the years it takes at the country's present
  research (cost / (12 x `research_speed` x (1 + `research_speed_modifier`))) over the word "years", in the titles'
  lettering (header font, italic) on a faint dark plate; the number is green under 3 years, gold to 6, red from 6
  (`ADVANCE_TIME_FAST_YEARS` / `_SLOW_YEARS`, size and place `ADVANCE_TIME_BADGE*` in `tools/port_vanilla_gui.py`; the
  text formats `pp_advance_time_*` and the templates are `shared/pp_advance_time.gui`). `port_technology_view` adds
  `using` lines (marker `### PP: research time`) to vanilla `technology_lateralview.gui`: for the card as the last
  child of the card's button (`# button not in progress`) and of each of its six `#unlock` artwork widgets, for the
  round icon (far zoom, not seen in game) as the last child of its button. Port again after a game update (`--check`
  must report none). Draw order found in game: the card's own container is at the bottom, its button (the effect
  rows) above it, the unlock artwork above the button, and a widget added to the node itself ends up behind all of
  them; so the badge rides in the button and in every artwork widget, at the same spot. The cost comes from two
  global variable maps keyed by the advance (`pp_advance_cost`, `pp_advance_cost_past`), written at game start by
  `advance_research_cost.py` (`ppc advance-cost apply|check`, finalize step after the ladder) from the advances and the
  four research cost defines; the GUI picks the past-age cost by `Advance.HasResearchCostDiscount` (not seen in game
  past 1342 yet). Engine facts: the GUI's `Advance.GetResearchCost` is the cost factor cut to a whole number (1 for
  25 points), there is no number for the real cost; one global variable per advance made the game log "set but never
  used" with four suggestions each (36,000 lines at load), a map the on_action reads itself does not. Card size: the
  tree lays its nodes on a fixed grid, so a card that grew with its unlocks would cover the lines and the row below
  (not done). A save older than the pass has no maps and shows no badge. Tests: `tests/test_advance_time_gui.py`.
- Construction Plan tab (2026-11-20, Jan: the opener docked under the top-left tab row stuck out): the mod carries
  vanilla `panels/left_panel/left_panel.gui` plus one `button_panel_tab_alt` at the end of the `tabs_buttons` row
  (marker `### PP: Construction Plan tab`, game icon `flat_icons/mass_construct.dds`) that toggles `pp_cplan_open`
  and places the Towns and Buildings tiles; hidden for observers. Last in the row because vanilla's hbox has no
  `ignoreinvisible`, so a hidden tab keeps its room at the row's end. `port_left_panel` in `tools/port_vanilla_gui.py`
  inserts it after the decisions tab; port it again after a game update (`--check` must report none). A broken copy
  breaks the whole top-left HUD. Tests: `tests/test_plan_opener.py`.
- Build panel (2026-10-17, Jan; panel 990 wide, rows a fixed 930): the vanilla location row (slot circles and every method's efficiency,
  two per column) plus one value per column: build cost (sorts by the engine's `cost` key, which vanilla never
  shows), payback (build cost / monthly profit per level, in years, Construction Manager's ROI by profit; the tooltip
  also gives it by tax income), profit and tax income (template `pp_build_location_values`). The engine sorts only by
  its own keys, so the header's payback button (GUI variable `pp_build_payback_order`) draws the same vanilla rows
  once per payback band (`BUILD_PAYBACK_BANDS`), each built only in its band (`DataModelRepeatedItem` of 1 or 0);
  inside a band the last sort holds, and every sort button switches the payback order off. Never a vbox in the list
  area: it stretched to the panel and spread the spare height between the rows, and with an `expand` its layout did
  not converge and the panel lagged (error.log, in game 2026-10-17); the selected sort is vanilla's fixedgridbox, the
  bands vertical flowcontainers (size to content). **`GetBuildOrExpandBuildingCost` is slow** (measured in game
  2026-10-17 with `measure_frame_time` and hot-swapped GUI variants: band tests calling it every frame took the panel
  from 33 to 65 ms per frame on a ~40-location list; the profit call and the band widgets cost nothing): never call it
  per band per frame. Each location records its band once into the GUI variable `pp_pb_<building name><location key>`
  (a recorder created hidden, `visible_at_creation = no`, whose `_show` state runs when the payback order opens or the
  location's construction count changes); the bands only read the variables (33 ms = the frame cap). Bands: one per
  whole year below 10, then 10+ and no profit, then "not recorded yet".
  The location view ("Production in <location>", 2026-10-17, not yet seen in game) has the same layout, value columns
  and payback order: its rows are pp_ copies of vanilla's `location_filtered_header_with_candidate` /
  `_no_candidate` (production_lateralview.gui, re-declared by CMF) in `shared/pp_location_building_rows.gui`
  (`port_location_rows`), built rows fed by the candidate's LocationToBuildItem, unbuilt rows by template
  `pp_location_values_unbuilt`; each row records its own band (same variable as the build panel); no `cost` sort key
  assumed there (a header label instead). The building window's header row (`building_view.gui`, `port_building_view`)
  also shows slots and efficiencies two per column, window 760 wide: vanilla's 50-high row squeezed a three-slot
  building's checkbox column so auto expand could not be clicked (Jan, 2026-10-17). All in `port_build_location` (`tools/port_vanilla_gui.py`); tests:
  `tests/test_build_location_gui.py`.
- Situation map legends should use mod-owned plain localization keys, not inherited or generic `LEGEND_KEY_*` keys, because legend UI is sensitive to formatter syntax.
- In GUI files, do not put `#` formatter markers in `default_format` style names; use the raw style key such as `yellow_titles`.
  Exception found 2026-10-10: EU5 1.4 vanilla writes `default_format = "#yellow_titles"` (382 times, never bare), and the
  Europedia style types' bare `yellow_titles` titles drew magenta in game, so `pp_europedia_style.gui` uses the `#` form.
  The card headers in `encyclopedia_lateralview.gui` still use the bare form (enforced by a test); check them in game
  before changing that.

## Workers per level and estates (2026-10-03, Jan)

- `[building_scaling.employment_cut]` in constructor.toml: at finalize (after the footprint) every mod-defined
  building of a listed pop type whose `employment_size` is the reference gets the new size (laborers 1.0 -> 0.8,
  burghers 0.3 -> 0.25; peasants untouched). The line records `# [building_scaling.employment_cut] reference X`, which
  `building_footprint._employment` reads back, so population capacity stays at the reference and a second finalize
  changes nothing. Blueprints, the blueprint evaluation and the labour/gate tools keep the reference; output and profit
  per level are unchanged. In towns the AI's per-capita factor is 0.3 / employment_size, so cut buildings score higher.
- Crop farms are open to estates (`forbidden_for_estates = no` in config/crop_farms.toml); Cookshops and Public
  Kitchens already were. `ESTATE_MAX_PRICE_MULTIPLIER` = 2.0 (a plain multiplier on what an estate pays for its own
  builds, not a cap; was 1.2). Tests: tests/test_employment_cut.py.

## Slower Economy and Growth Set (2026-11-28, Jan, after run bd7d9616; not tested in game)

- Jan: growth after the Black Death is still too fast and the AI catches up too quickly. Three existing numbers:
  - **Building prices +15 %**: `[tier_lines] price_factor` 1.30 -> 1.50. Every gold price follows: the tier lines
    (`prices/pp_tier_line_prices.txt`) and `prices/zz_pp_building_price_stockpile.txt` (old value x 1.5 x 1.50, in
    steps of 5; rewritten by hand from its comments, `tests/test_tier_lines.py` checks every row). First-age price
    115 (100), merchant house steps 1,845 / 5,535 / 9,225 / 12,915 (1,600 / ...), Hansa buildings 1,155 (1,000).
  - **RGO output**: `country_base_values` `global_raw_material_output` -0.65 -> -0.75. Additive: with serfdom's net
    +0.1 the start's RGOs yield about 0.30 of full (0.40 before, a quarter less). Colonial nations +0.7 -> +0.5 (3x
    a normal RGO stays), start planner lumber per RGO 0.42 -> 0.32, `start_market_stock.csv` `rgo_factor` x 0.75 by
    hand until `ppc start-stock calibrate` runs on a new day-0 save. Run bd7d9616 used 63 % of the raw goods it made
    in 1342 and 86 % in 1402, with 84 and 74 months of stock.
  - **Subsistence**: 1.40 since the food set below (2026-11-28); back at 1.21 the evening before it (Jan, after run 2ae8dd7a: at 1.10 South Asia grew
    0.23 %/yr after the plague instead of 0.39 and East Asia 0.19 instead of 0.29, while Western Europe was back at its
    1342 level in 1417 instead of 1412; the world ended at 931 M instead of 1,148 M). What follows is the 1.10 state the
    run had: `NLocation.SUBSISTENCE_AGRICULTURE` 1.21 -> 1.10. Start model: world food supply +8.3 % ->
    +4.7 % over demand; provinces short before the start buildings 1,692 -> 1,801 (shortfall 26.5k -> 32.6k a month);
    validator over 96 months: world +2.5 % -> +2.0 %, 13 food pools collapse (14), 2,408 pinned at the storage cap
    (2,496), 867 starve at some point.
- Risks told to Jan before he decided: the subsistence cut is uniform, so Delhi, Gujarat and North China (pools that
  starve at times already) feel it first while half the people live on full stores; fur (15-22 % unmet), tea, horses,
  fruit and wine are short already; the early tax base was already 6-17 % below earlier runs until 1650.
- Next run: starving pools by region in the first century, years to regain the pre-plague level (world 1397, Europe
  1412 in bd7d9616), tax base and building investment by 1500, fur and tea.

## Food Set 2026-11-28 (Jan, after run 2ae8dd7a; not tested in game)

- Why: Europe recovered too fast after the Black Death on full stores, and the victuals price did not follow the food
  store. Jan: weaken the food buildings a little and keep subsistence a bit stronger, so the start planner balances
  the early game itself.
- **Subsistence** `NLocation.SUBSISTENCE_AGRICULTURE` 1.21 -> 1.40 (`pp_defines_adjustments.txt`); the run report's
  `SUBSISTENCE_RATE` 1.20 -> 1.388 (the define x 0.9915, `run_report_food.py`). 1.30 since the night of 2026-11-28
  (Jan, after observer run b46dfe26: at 1.40 South Asia reached 326 M in 1837 against 162-207 M in the two runs before
  and the world left its population band upwards from 1492; `SUBSISTENCE_RATE` 1.289). Same night: the Cookshop and
  Public Kitchen peasant food line halved (-0.01 -> -0.005 per staffed level), improvement development base 0.00002.
- **Cookshop / Public Kitchen** flat `local_monthly_food` 15 -> 7.5 / 18 -> 9 (blueprints); cap, recipes, preservation
  and consumption lines unchanged.
- **Staple food makers x0.9**: `[building_scaling] provision_food_per_gold` 12 -> 10.8 (every buy-back Provision:
  fisheries, orchards, forest villages, flocks, camels, palm groves, royal forest; rewritten from the config),
  `crop_provision_food_per_level` 1.5 -> 1.35 (crop farms, `ppc crop-farms --write`; tiers 2-3 keep their 55 % split),
  `[age_food]` flat food 1.75 / 1.75 / 3.5 / 9 / 12 -> 1.575 / 1.575 / 3.15 / 8.1 / 10.8 (`ppc age-food apply`), the
  hand-set start tiers by the same factor (fishing / forest village and orchard 1.575, ocean fishery 2.925, sheep and
  camel herders 0.225, royal forest 1.35). Tavern, Grange and kitchens untouched by this item. The store curve's
  per-good factors keep their balance (`tests/test_staple_foods.py` scales its pinned farm median by 0.9).
- **Free-land relief** (`pp_capacity_pressure_effects.txt`): `abundant_free_land` peasant food consumption -0.4 ->
  -0.3, `available_free_land` -0.25 -> -0.175; the validator's `SimRules` follow.
- **Victualling Yard** 0.932 -> 0.75 victuals per shipment, inputs unchanged (every variant; start planner
  `producers` and `harbor_yard_victuals_per_level`, validator `harbor_yard_victuals`). It breaks even at victuals 3.11
  (2.50 before) and packing now costs about a tenth of the food.
- **Start planner** `victuals_target` 1.1 -> 1.0.
- **No pop demand for victuals**: written like vanilla's goods without one (no `demand_add`, `demand_multiply`,
  `wealth_impact_threshold`, `development_threshold` in `pp_goods_victuals.txt`, no line in `pop_demand`). The start
  planner, the validator and the start market stock read the goods file, so their pop share is 0 by itself. The
  Europedia victuals card lost its Pops row. `start_market_stock.csv`'s settled victuals price (0.54) comes from runs
  with pop demand; it stays until `ppc start-stock calibrate` runs on a day-0 save of this build.
- Start model (build of 2026-11-28, before -> after): food supply before the start buildings +8.3 % -> +11.7 % over
  demand; provinces short before the start buildings 1,692 -> 1,778 (shortfall 26.5k -> 26.9k a month); subsistence
  259k -> 303k, building food 162k -> 129k a month; validator over 96 months: world +2.5 % -> +2.4 %, food pools
  collapsing 14 -> 12, pinned at the storage cap 2,496 -> 2,331, starving at some point 796 -> 856; start levels
  Victualling Yards 184 -> 109, Granges 0 -> 0, Cookshops 2,160 -> 2,338, Taverns 1,887 -> 2,085, crop farms 16,567 ->
  16,067, Granaries 846 -> 812; victuals in the planner's markets: supply 382 -> 281 against demand 780 -> 562 a month,
  markets covered 17 -> 55 of 130.

## Development from Land Improvements 2026-11-28

Jan, 2026-11-28 (not tested in game). **Development is how far a location has been adapted to human flourishing: take
away every person and every building, and ask whether the land is still obviously made for people to live there
(wild animals killed, swamps drained, forest cleared) or would look like wild nature.** It is a property of the land,
not of its people, wealth, control, rank or literacy.

- Rule: every land improvement level carries, in `raw_modifier` (improvements have no workers or inputs, so the line
  stands whole while the level stands; never in `modifier`), `local_monthly_development` = its land in capacity units
  (1 = 1,000 people, the value the stage writes as `local_population_capacity`) x `base_per_1000_people` x the weight of
  its kind. `[worldbuilder.improvement_development]` in `constructor.toml` holds base, decay and weights;
  `ppc worldbuilder apply` (`buildings.patch_improvement_blueprints`, `improvement_development`) writes the line, so the
  handover's land per level stays the single source. Lines are rounded to 5 decimals.
- Arithmetic: long-run points a level sustains = monthly gain / decay per point (the `development` static modifier's
  `local_monthly_development`, -0.0001 a month; -0.0003 for a few hours on 2026-11-28, taken back the same day because it
  sank the world about 2 points in the first century). Base 0.00002 since 2026-11-28 night (Jan, after run b46dfe26:
  the Yangtze delta went 32 -> 82 and Bengal 26 -> 69 at 0.00003): one 10k level at weight 1 sustains 2 points in the
  long run, with a time constant of 1 / (0.0001 x 12) = 830 years, so inside the game's 500 years what counts is about a
  quarter of a point per century per 10k level at weight 1 (0.24 less the slow decay). The per-kind numbers and the
  ceilings below were worked out at 0.00003: multiply them by two thirds.
- Same day: the country-wide development from the burgher share is gone (`pp_pop_distribution_modifiers.txt`,
  `burghers_percentage_in_country`, was 0.02 then 0.01): by the definition a country's burgher share does not adapt the
  land of every one of its locations, and it made one-location states gain up to 73 points. The laborer share line
  (+0.003 x share, local) stays (not decided).
- Polder caps by advances (2026-11-28, Jan: "Give them some normally and then some from their advances, and make it
  strong enough that they get really strong through the polders"; replaces the plain x2 of the same morning):
  `[worldbuilder.improvement_cap_factor.polders]` base 1.5 + the country modifier `pp_polders_cap_factor`, raised by
  advances (generated TRY_INJECT `in_game/common/advances/pp_wb_cap_factor_advances.txt`, modifier type, icon and name
  by `buildings.write_cap_factor_advances`): polders_advance +0.5 (age 2, Netherlandish, the unlock), an_early_urbanization
  +1 (age 3, Netherlandish), fla_prospering_agriculture +1 (age 3, Flanders), netherlandish_ship_building +1 (age 4,
  Netherlandish), a_trading_hub +1 (age 5, Holland / the Netherlands). Holland and Flanders reach x5, other
  Netherlandish realms x4. The cap script value multiplies the water works' equation by `pp_wb_cap_factor_polders` after
  its clamps, before the other water works' levels come off (tooltip rows "Works on a larger scale", "Base", "From our
  advances"). The handover is untouched; the start uses the plain cap (setup unchanged: 207 polder levels, 41 in the Low
  Countries); the start rules read owner modifiers as 0. `improvement_room.room` counts a factor member's room where it
  stands (base + the owner's steps from the dataset's `country_advances`; run_report passes them).
- Polder sizing (long-run development with every cap full and the development term of the caps fed back, decay
  -0.0001; same measure for the Po): Holland 46 at the plain cap, 49 at x1.5, 66 at x4, 68 at x5 (most of its locations
  reach development 100); Emilia 64, Lombardy 50. Polder levels per Holland location 2.9 (plain) -> 5.8 (x2) -> 8.8 (x3)
  -> 13.1 (x4) -> 17.8 (x5), about 89k people of land each at x5. Built as the advances arrive (assumed 1440 / 1500 /
  1560 / 1640), the polders add about 3.5 points by 1600, 7 by 1700, 12 by 1837 per location. Cost about 13,400 gold per
  location for 18 levels (475 gold, +7 % a level), about 175,000 for the 13 Holland locations, some 58 years of Holland's
  1642 income in run 2ae8dd7a (253 a month; 113 in 1542, 661 in 1837).
- Weights (Jan: "a little bit dependent on the type of improvement"): works that reshape the land for good weigh more,
  plain clearance 1, field management (a way of farming more than a change of the land) less. Monthly gain per level
  and long-run points: land clearance 1.0 (0.0003, 1.0), field management 0.8 (0.00024, 0.8), convertible 0.8
  (0.00036, 1.2), improved 0.8 (0.00048, 1.6), Jiangnan hill terraces 1.5 (0.00135, 4.5), irrigation systems 1.3
  (0.0002, 0.67), irrigated fields 1.2 (0.00036, 1.2), paddy water control 1.3 (0.00039, 1.3), Jiangnan canal network
  1.4 (0.00105, 3.5), bunds 1.3 (0.0002, 0.67), field drainage 1.4 (0.00021, 0.7), polders 1.5 (0.00023, 0.77), qanats
  1.4 (0.00021, 0.7), Khmer baray 1.4 (0.00031, 1.03), incamisana 1.5 (0.00034, 1.13). Field management at 0.6 cut the
  Low Countries' and the Po's ceiling by a third (it is their largest cap), so it is 0.8.
- Measured ceiling (every improvement cap full at start development, run 2ae8dd7a's 1342 owners; regional and
  culture-locked buildings count only where they stand; in points at 1 per 10k level, x3 for the long run at the
  -0.0001 decay): world mean 13.2 points (unweighted 14.0); most Jiangnan 32,
  Kinai 31, Bengal 29.5, Java 28, Emilia (Po) 27, Lombardy 22; Holland, Flanders, Brabant 13-14; least desert, tundra,
  arctic and steppe (Arabia, Tibet, Xinjiang, Mongolia 2.6-4), Egypt 5.6, Persia 4.6, Andes 5.4 by their caps (Jan
  2026-11-28: Egypt may stay low). Compounding (development raising the caps) adds about 7 %; no runaway.
- Sizing (replay of six runs at weight 1, decay -0.0003): +0.7 / +1.2 / +2.2 points world mean by 1442 / 1542 / 1837,
  world capacity about +43 M people by 1837 (development is +1,000 people of land per point). Replay of the final set
  (decay -0.0001, no idle-peasant loss, no burgher gain, weighted improvements on the runs' own levels), world mean
  17.6 / 20.6 / 32.7 against the runs' 16.9 / 19.3 / 28.5; East China 28.9 / 35.2 / 57.0 (runs 24.0 / 25.8 / 33.5);
  Bengal 26.4 / 30.0 / 48.3 (22.9 / 21.7 / 22.0); one-location towns and cities 29.2 / 36.1 / 50.5 (31.6 / 41.1 /
  62.6). It adds nothing at game start: the start model and capacity checks are unchanged.
- Tests: `tests/test_improvement_development.py` (every improvement carries the line proportional to land and weight,
  no other building carries a flat development line in `raw_modifier`, flat lines in `modifier` only on the allow list,
  the config's arithmetic against the static modifier). Player text: the Europedia's Land Improvements line says the
  works raise development (no numbers); the gain shows in each building's tooltip by itself.

## Alliance Offer Rule (2026-11-28, Jan; not tested in game)

- REMOVED 2026-11-28 night, after observer run b46dfe26: with the REPLACE copy of vanilla's `alliance` relation in the
  mod the world had 14 alliances at game start and none from 1542 to 1807 (342-573 in every save of the run before).
  Even the alliances of the game start were gone, so the copy of the relation itself broke alliances, not only the
  added offer line. The file, its test and its pin are deleted; alliances are pure vanilla again. It went into the run
  without the in-game check that was planned for it. Do not copy or REPLACE a scripted relation again without a
  test-mod check that the game's start alliances survive.
- AI only: `scripted_relations/pp_alliance_offer_rule.txt` (REPLACE of vanilla `alliance`, vanilla pin) adds one line to
  `should_ai_offer_trigger`: no AI offer to a far weaker country (`relative_strength` < 0.33) whose land it wants
  (`conquer_desire` > 20) unless it `wants_to_subjugate` it. Evaluated only when the AI considers an offer (about 13 a
  day). Behaviour, run numbers and the dropped daily rule: `docs/war_ai_rulebook.md` "Alliance offer rule". Never put
  conditions into `alliance_can_exist` or a relation's `will_expire_trigger` (evaluated daily for every relation).

## Traditional vs Capital Economy pushes (2026-11-30)

Jan, after run a76f6be2 (same picture in 89baf926): almost every large country sat at Traditional Economy 65-100 all
game (large Europe median 90 in 1342, 75 in 1837). Cause: every country starts on the employment system
`first_come_first_serve`, which pushes 0.1 a month towards Traditional, and the AI only leaves it once the value is
already on the capital side; the peasant share adds 0.1 x share. A push carries a value only out to 100 x the push.

- `first_come_first_serve` pushes 0.02 (vanilla 0.1), `employment_systems/pp_food_security_priorities.txt`.
- Burgher share towards Capital Economy 0.6 x share (vanilla 0.5), peasant share towards Traditional 0.09 x share
  (vanilla 0.1): injects in `auto_modifiers/pp_pop_distribution_modifiers.txt` that add to vanilla's lines.
- Kept small on purpose (Jan: never an overwhelming number of capital-economy countries; later states should drift
  there a little). Replay on the run's burgher and peasant shares from 1452, 107 large countries: below 50 by 1837
  4 -> 8, below 0 0 -> 3 (Portugal about 1680, Sweden about 1720, Milan). Agrarian realms stay Traditional. The AI's
  own choices (employment system, parliament agendas) are not in the replay. Not tested in game.
- Test `tests/test_societal_value_pushes.py`. Check in the next run: the report's societal values.
- **2026-12-09 (Jan, after run ac3b60ce):** still 32 of 53 large countries at +90 or more all game, only countries with
  their own policies broke out (England +17, Habsburgs +49, Japan and Ottomans +55, Dai Viet -1). The value is set by
  the uncapped parliament agenda steps, not the monthly pushes (a push carries a value only out to 100 x the push):
  nobles and peasants each had a +5 "move towards traditional economy" agenda against the burghers' one -5 step, and
  PP's burghers are about 1 % of people. Now both traditional agendas at chance 5 (10; TRY_REPLACE in
  `parliament_agendas/pp_parliament_agenda_adjustments.txt`), the burgher one kept at 10; peasant share push 0.09 -> 0.06
  (inject -0.04; it moves the push cap by about 3 points only). Expect the capital side where burghers win parliament
  slots (mercantile states), agrarian realms stay Traditional. Not tested in game, not replayed.

## Centralization: no push per subject (2026-12-09)

Jan, after run ac3b60ce: great powers were the least centralized group (+55 to +85 against +11 to +32 for small and mid
countries) because every vassal and fiefdom pushed its overlord 0.025 a month towards Decentralization, stacking (11+
such subjects about +90; Russia +100 with 35, Japan +97 with 25). `pp_vassal` and `pp_fiefdom` have no
`overlord_modifier` any more; pronoia, uc_bey and familial_governor stay vanilla (1-6 of them in a run). A value above a
push's cap freezes, so this stops great powers being carried up in a new game; it does not pull a loaded save's values
back. Test `tests/test_societal_value_pushes.py`. Not tested in game.

## Early food set: Grange line, kitchens, start planner (2026-11-30)

Jan, after run a76f6be2: early stores are too high (world 17-19 stored months to 1450, Europe 21-25); the late game is
fixed separately with building buffs. Together with the Purveyor's Store (section above). None of it tested in game.

- **Grange line 34.8 - 8 x victuals price** stored months (38.8 - 8 x price before): Haulage offset 2.1 -> 1.8, the AI
  weight vetoes below 35.8 - 8 x price, never below 13. 18.8 months at 2.0 gold, 14.8 at 2.5, pivot at 2.85. Why: at
  the early prices (1.5-2.2) the old line stood at 21-27 months, above nearly every store, so Granges made 14 % of
  victuals in 1342. The gap to the Tavern's fill point is about 7 months (11 before). Packing without Surplus Sales
  pays above victuals 9.5 (10 before). This lowers the line's starting point on purpose (Jan), against the earlier
  note never to do that.
- **Kitchens**: flat food per staffed level Cookshop 6.0 (7.5), Public Kitchen 7.2 (9.0); one kitchen level per 6
  farm levels of the province (5), `cookshop_max_level_pp_building_level_province_farms` 0.16667. No store curve on
  kitchens (Jan: the building converts goods to food, that is all). Replay on the run: flat food -20 % lowers
  W Europe's early stores about 1.0 month and South Asia's 0.4 (kitchens are 18 % of W Europe's food, 5 % of South
  Asia's); the cap cut is of similar size.
- **Start planner `food_target_ratio` 1.0** (1.1). Real planner run: start supply 104.5 % of demand world-wide (108);
  people by 1352 against the old start: world -0.8 %, W Europe -0.8 %, South Asia -0.3 %, East Asia -1.6 %. At 0.9
  East Asia loses 5.2 % by 1352, so 1.0.
- Studied and NOT done: early farm tiers making less food (Asia stays on tier 0 all game: South Asia -18 % by 1837;
  staples already sell at 0.3 of default), peasants eating more until an age-2 advance (lands on South Asia two to
  three times as hard as on W Europe; food advances must sit under an institution), kitchens on the store curve
  (Jan: no). Black Death, measured: subsistence peasants -48 % in W Europe, but the surplus share rises only about 2
  points; Europe's stores rise 1.8 months because the same stock feeds fewer people.
- Dataset trap found on the way: per-building goods flows are wrong for Taverns and Granges (staffed ones 1000x too
  small); rebuilt from staffing, Taverns take 78-96 % of all victuals before 1500 and Yards make about 60 %.

## Zero RGO Output experiment, 2026-12-02

- Branch `zero-rgo-output` only (Jan: "switch RGO output off ... add starting buildings of that RGO type, main type, at
  the level that the RGO had. And we just see where we land"). The location keeps its RGO type; the goods come from
  buildings. Switch: `[worldbuilder.start.rgo_buildings] enabled` in constructor.toml (false = the start as before).
  Not built in game, no run.
- `mode` (same table) is how the RGOs stop producing:
  - `tiny_rgo` (default): a day into a new game (`pp_job_room_start`, job_room.py `tiny_rgo_shrink`) every RGO the
    engine's start pass sized goes to size 0.001 = one worker (`change_max_raw_material_workers`, by
    `max_rgo_workers`; the max size is never touched, RGOs at 0 stay 0). The output multiplier stays positive, so the
    RGO still marks its good for the raw material in province bonus (the engine counts a good while an RGO of the
    province has workers and a multiplier above 0). Global flag `pp_tiny_rgo`
    keeps the four-yearly `pp_raise_owned_zero_rgo_max_workers` off.
  - `zero_output`: the generated country base value `global_raw_material_output = -10`
    (`auto_modifiers/pp_zero_rgo_output.txt`, written by the stage only in this mode): RGOs keep size and workers and
    make nothing; the province bonus is gone everywhere.
- Start buildings (`worldbuilder/rgo_buildings.py`, called in `Simulation.place` after the rural start buildings and
  before the food chain, through `Simulation.add`, so every start rule holds: ladder advance, rank, potential, allow,
  max levels, land and capacity, workers; later-age-only unlocks count as not held). Levels = the RGO's start size
  from `config/start_laborers.csv` (`rgo_level`, a month-1 save: the engine's real sizes, can_extract zeros included),
  on top of what the start placement already puts there. Building per raw material: the overrides
  (`[worldbuilder.start.rgo_buildings.buildings]`), the start processor (fur, wild game -> forest village; salt ->
  saltworks / salt collector), the tier-0 crop farm, then tier-0 player-buildable primary-labour buildings whose main
  good (`market_short_weight.main_good`) it is. That list is the table `config/rgo_building_candidates.csv`, written
  before the stage (`rgo_building_candidates.py`, beside the starting technology table) so the stage reads no advance
  or method file and an edit there does not rerun the start setup. Report `artifacts/data/worldbuilder/food_simulation/rgo_buildings.csv`
  and `start_placement.json` `rgo_buildings`. In tiny_rgo mode the planner's RGO workers (`rgo_k`) are 0.
- First build (tiny_rgo): 13,588 owned RGO locations, 23,244 RGO levels, 10,499 building levels placed (45 %); not
  placed: workers 7,705 (the planner's peasant work share 0.6 / laborer conversion share 0.5), land / capacity 4,103,
  max levels 921, gate 16 (wine). Every RGO good has a building; 7,215 unowned RGO locations get none. Start building
  levels 41,626 -> 49,169 (the food chain places fewer). New jobs 7.37 M laborers, 4.02 M peasants. Start food
  validator: food pools losing >= 25 % 22 -> 11, world +1.29 % -> +1.85 % in 96 months, provinces short of food 2,028
  -> 1,896 (the RGO's people farm or work buildings). Start market stock: no RGO flows when the switch is on.
- Laborers (tiny_rgo): the pops setup is unchanged (28.8 M laborers; the game's start must see the setup it was sized
  for, the RGO still has its full room then), the start promotes the workers of the new buildings itself; 31 days in
  (`pp_tiny_rgo_trim`, after the first monthly pass, when the RGO's employment follows its size) the setup's laborers
  beyond the rank's flat room go back to the peasants, never more than are idle: 28.5 M in 12,413 locations.
- **RGO expansion is off for everyone (2026-12-31, Jan; not tested in game).** `goods_demand/pp_rgo_expansion_demands.txt`:
  the five `upgrade_rgo_demand_<category>` bundles ask for 1,000,000 lumber or masonry, which no market holds, and the game
  refuses an expansion its market cannot supply (country, AI, estate, overlord). It checks an estate's plan against that
  every month, so plans made in older saves are dropped too. No estate has the right any more: `nobles_land_rights`,
  `peasants_free_peasantry` and `urban_guilds` are copies without `<estate>_allowed_to_build_rgo`,
  `colonial_representation_law` without `overlord_blocked_from_building_rgos`; all these lines are in `WITHOUT_FUNCTION`.
  The Resource Sites expeditions used three of the bundles and have their own now (`pp_expedition_survey`); never point
  anything at `upgrade_rgo_demand_*`. Guard: `tests/test_no_rgo_expansion.py`.
  Why the 999,000 gold price (2026-12-12, `prices/pp_rgo_adjustments.txt`, stays) was not enough: `block_rgo_upgrade`
  blocks only at size 1+, so a 0.001 RGO still counts as expandable; an estate has one slot for its next project and saves
  for it without a limit. 384 of 599 noble estates of living countries were stuck that way in 1602, 176 of 550 in 1837,
  with 72 % and 25 % of all noble gold (runs of 25 and 26 Dec). A maximum size below 1 would block it too, but the monthly
  pass then wipes the 0.001. Expect more estate-only buildings and less idle noble gold in the next run.
  Slaves who worked an RGO stay slaves.

- **The land's own farm first, every start farm in its native lands (2026-12-23, Jan, after a player's suggestion on
  Discord):** where the raw material's main building is a land farm, the RGO's levels of it are placed before the mixed
  farms (`rgo_buildings.place_own_farms`), and `place_crops` starts with the raw material's own farm. Before, the mix
  took the peasants and the land first. Farm levels on their own raw material 54 -> 62 %, farm-good locations without
  a farm of their good 464 -> 168 (left: land or workers). The cattle cap (`livestock_share_max`) stays: lifting it
  gave +36 % cattle and fixed no further location. Native lands: `gated_goods` holds all eight crops, and the levels a
  good could not place (`spill`) go only into its native lands (`native_lands`, the rule of `[unlocks]`); before,
  Mexico and Central America started with wheat, millet, horse breeders and bog iron. `start_market_goods.csv` lost
  those goods in eight markets by hand; the next `ppc start-stock presence` run writes it anew. Game start only: the AI
  may still build wheat, millet and horse farms there later. `tests/test_start_own_farms.py`. Not tested in game.
- **Known Great Sites on another RGO start with buildings too (2026-12-04, Jan; 407cc0d5, synced, not tested in
  game):** a site known in 1337 whose location has another RGO gets the site good's main building, as many levels as
  the location's RGO had, under every start rule (`rgo_buildings.place_sites`; report `great_site_buildings.csv` beside
  `rgo_buildings.csv`). The RGOs stay as they are. Sites of a later age (`min_age` above 1) wait, as their gate does in
  game. The stage reads the buildings before the finalize pass writes the site into their gates, so it learns the sites
  itself: `mark_sites` sets the known sites' markers in the rule contexts and `sim.site_gates` names the (location,
  building) gates a site opens; `Simulation.cap` and the setup audit test those as if the RGO were the site's good;
  which buildings a site opens is the `site_gate` column of `config/rgo_building_candidates.csv`. The river top-up
  guards such rows with `pp_start_topup_site_<good>__<building>_potential` (the potential with the site beside the raw
  material). First build: 165 levels on 220 owned known sites off their RGO; not placed: 139 levels of later-age
  sites, 93 land, 32 workers, 38 crafts without a raw building. Tests `test_rgo_site_buildings.py`.

## Early food set 2 (2026-12-04, Jan; not tested in game)

Goal: food is tighter at the start of a game and eases over the ages; moving people into work costs less food. Sized
in the growth replay (`pp_workspace/growth_replay/model6_prosperity.py`, mode `fit`, set A).

- **Peasants eat more at the base:** country base value `global_peasants_food_consumption` 0.10 -> 0.25
  (`auto_modifiers/pp_country_base_values.txt`, hand-written). The three first-age advances that give 5 % each back
  (`advances/pp_x_peasant_food_advances.txt`, levels 7 / 8 / 9 of the starting technology ladder) stay, so at the
  start groups 9 / 8 / 7 / below eat +10 / +15 / +20 / +25 %.
- **Four new advances give it back, one per age 3-6** (`advances/pp_age_farming_advances.txt`, text
  `localization/english/pp_age_farming_advances_l_english.yml`): Double Cropping (`pp_double_cropping_advance`, -5 %),
  Green Manuring (`pp_green_manuring_advance`, -5 %), Agricultural Manuals (`pp_agricultural_manuals_advance`, -6 %),
  Selective Breeding (`pp_selective_breeding_advance`, -6 %). Each hangs directly under its age's free root (the
  Public Health advance with depth 0: `surgery_advance`, `pharmacology_advance`, `sanitation_advance`,
  `vaccination_advance`), needs no institution, has no potential, the age's normal research cost and `ai_weight = {
  add = 300 }` (the top plain weight of the mod, Written Alphabet's; the AI ignores research cost and values peasant
  food little, so without it the advances would lie). They are `[free_economy]` entries in
  `config/institution_trees.toml` like the Rotherham plough. Icons: vanilla country advance icons about farming
  (`ayu_floating_rice`, `fla_prospering_agriculture`, `dan_danish_agriculture`, `zmw_experienced_cattle_herder`). All
  seven together give back 37 %, 12 points more than the base takes (before the other food advances).
- **Upper classes eat less** (`pop_types/pp_pop_adjustments.txt`): `pop_food_consumption` nobles 25 -> 20, clergy
  6.5 -> 5, burghers 6.5 -> 5, laborers 1.5 -> 1.25, soldiers 4 -> 3.5; peasants 1.0, slaves 0.5, tribesmen 0 stay.
- **Literate peasants:** the peasants' `literacy_impact` `local_peasants_food_consumption` -0.3 -> -0.35.
- **Start model:** the start budget, planner and validator read the class rates from the pop types file as before,
  and now multiply the peasants' rate by (1 + the owner's country-wide peasant food modifier at the start) = the base
  value + the first-age give-backs its ladder group holds (`start_placement.country_peasant_food`,
  `Simulation.pop_food_rate`; report `start_placement.json` `peasant_food_modifier`). Before this the start model read
  neither the base value nor the advances (the 12-03 +10 % was left out). Unowned land carries none of it; laws
  (serfdom and the like) and the harvest roll's base stay as they were. Both mod files are World Builder stage inputs
  (`cli.WORLDBUILDER_MOD_INPUTS`).
- Tests: `tests/test_institution_trees.py` (the four advances, their place, weight and food line, and the sum with the
  base value), `tests/test_start_food_model.py` (the start modifier per group), `tests/test_literate_peasants.py`.

## Start Food Model Reconciled with the Game (2026-12-04, Jan; build and full suite pass, not run in game)

Jan: the start food model must reproduce the game. Reconciled term by term with run bb34ce62's 1342 save (zero-RGO
build; `pp_workspace/demand_study/start_food_reconciliation.md`): the model had the world balanced, the game made about
28 % more food than it ate. `start_simulation.budgets` now counts, read from the mod's files
(`worldbuilder/start_food_terms.py`): subsistence at the flat define (yield_rank / yield_climate removed; they had
absorbed the modifiers), the first day's consumption modifiers (free land and overpopulation on the engine capacity
land + pop - idle peasants, RGO bonus statics, literate peasants, serfdom slaves, building lines), Province Food x the
store curve, every standing Tavern limited by its market's victuals, and, settled, the prosperity a fed pool keeps.
The planner reads the settled class mix (`budget_pops`, `job_room.SettledRoom`: flat room / (1 + k) + (jobs + k x
staffed) / (1 + k); checked on the save: laborers 13.6 M vs 14.2 M, burghers 1.94 M vs 1.80 M with the game's own
workers); `provinces_day0.csv` keeps day 0. Planner target and balance numbers unchanged. Reference:
`tools/start_food_reference.py` -> `config/start_food_reference.csv`; each build writes
`food_simulation/start_food_vs_game.csv` and the report's `versus_game`; `tests/test_start_food_reference.py`. On 0.11
world balance +1.1 % before, now +8.5 % day 0 and +5.9 % settled without prosperity (-2.6 % with), game +17.7 % (no
harvest, no prosperity); at the game's share of jobless workers the model is +1.6 points off world-wide (E Europe -12.3,
Other -9.8 the farthest); the rest is the RGO mode's class mix and the Taverns' start stock. About 7.8 points of the
game's surplus stay unexplained (the game eats less than its files say); docs/game_start_food.md names the tooltip
that settles it. New stage inputs: `zz_pp_start_technology.txt`, `zz_pp_literacy_sources.txt`, `societal_values`.

## Start Food Model, Second Round (2026-12-04 evening; build and full suite pass, not run in game)

From `pp_workspace/demand_study/start_food_residual.md`. The budget adds (`start_food_terms.py`, all read from files):
the start privileges, law policies, reforms and government type (`country_food`, term `privileges`: `partial_yield`
863 countries, `noble_serfdom_rights` 531, `tribe` 706), every societal value's and object's Province Food output line
(`food_output_modifier`, added to the store step for Provisioning and Taverns, validator too), winter as a yearly
average (`winter_<level>` statics at the climate's level x `winter_months` / 12 x `winter_scale` of the validator: an
assumption, the season length is in no file), the full store on day 0, and on day 0 the Taverns buying from the market
start stock (`Simulation.victuals_start_stock`, the victuals row of `start_market_stock.csv`; the validator runs it down
per market). The country peasant modifier and start literacy count the advances a country really holds
(`start_technology.start_holdings`: level, requires chain, institution `allow`, institutions present in the capital;
matches the month-1 save exactly for the chain). **Possible bug for Jan:** `efficient_logistics` (level 8) requires
`efficient_bureaucracy` <- `educated_bureaucrats` <- `meritocracy_advance`, whose vanilla `allow` asks for the embraced
meritocracy institution, present at the start only in East Asian capitals: 168 countries hold it (6 with land), and no
group 8 European country (FRA, CAS, ENG hold windmills only), so the design of 2026-12-03 (groups 9 / 8 / 7 hold three /
two / one give-back) is not what the game does. Not changed. Reference: two tables, `config/start_food_reference.csv`
(1342) and `config/start_food_reference_day0.csv` (month-1 save of run 14f33d06, `--day0`); the rebuild reads the save
engine's `country_government` and `location_state.winter` (eu5-game-parser, same day). On 0.11 the settled model at
the game's jobless share minus the game's 1342 balance: world -5.4, W Europe -5.0, E Europe -20.8, MENA -4.5, South
Asia +0.2, East Asia -5.7, SE Asia -3.7, Other -17.2 (privileges the AI adopted by 1342 and the rebuild's Taverns);
1342 closure residual -1.1 % world (7.8 % before). Planner: Taverns 2,390 -> 2,240, Cookshops 2,734 -> 2,479, food
service gold 2.10 M -> 1.99 M; validator collapsing food pools 12 -> 7. Details: docs/game_start_food.md "Second round".
`start_market_stock.csv` and `start_market_stock.py` stay out of the stage inputs on purpose (a recalibration reaches
the budget at the next stage run). New stage inputs: `estate_privileges`, `laws`, `government_reforms` and the nine
advance files in `cli.START_HOLDINGS_ADVANCE_FILES` (those that write a level, requires, allow, age or a peasant food /
literacy line into a first-age advance; a test keeps the list complete, the rest of the folder stays out).

## Start food set 3, 2026-12-04, Jan (build and full suite pass, not tested in game)

Sized in a replay of Jan's test game; these numbers replace the ones for the same things in "Early food set 2".

- **Meritocracy gives peasant food back:** `meritocracy_advance` (vanilla, ladder level 6; the game hands it at the
  start only to countries with the meritocracy institution in their capital, East Asia) gets
  `global_peasants_food_consumption = -0.05` (`advances/pp_x_peasant_food_advances.txt`, beside the three first-age
  give-backs; neither the starting technology pass nor the institution trees pass rewrites it, so the plain inject
  stands in the compiled mod). The start model reads it like the others (`start_placement.load_peasant_food_advances`,
  held by `start_technology.start_holdings`).
- **Peasants eat more at the base:** country base value `global_peasants_food_consumption` 0.25 -> 0.35 (back to 0.25
  the same night, see "Start food model, third round").
- **The four age farming advances** give 8 % back each (were 5 / 5 / 6 / 6; back to those the same night). All eight give-backs together: 52 %, 17
  points more than the base takes. Start modifiers: 1,429 countries +35 %, 737 +30 %, 17 +25 %, 152 +20 %, 16 +15 %.
- **Available free land reined in, abundant kept:** `available_free_land` `local_peasants_food_consumption` -0.175 ->
  -0.05 (`static_modifiers/pp_capacity_pressure_effects.txt`); `abundant_free_land` stays -0.3. The start model reads it
  from the file (`start_food_terms`); `food_sim.SimRules` default follows (a test pins them together).
- **No start market stock of victuals:** `victuals` is in `[start_market_stock] not_goods` (`constructor.toml`), so the
  on_action adds none (121 rows fewer); every other good keeps its rule (their amounts move with the new start setup's
  flows: 2.63 M -> 2.66 M gold). The start food model reads the same list (`start_simulation.victuals_stock_rule`,
  `inject` false): on day 0 the Taverns buy only from the engine's own stock (`existing_months` x supply).
- Before -> after on 0.11: validator food pools losing >= 25 % 7 -> 12 (12 -> 17 of all), world population +3.95 % ->
  +3.53 %; Start Granaries 3,043 -> 3,298 levels; planner food service Taverns 2,240 -> 2,616 levels (358k -> 419k gold),
  Cookshops 2,479 -> 3,328 (249k -> 339k), Purveyor's Stores 111 -> 65, Granaries 1.37 M -> 1.48 M gold; farms and other
  staple buildings 33,029 -> 35,689 levels (4.27 M -> 4.68 M gold); provinces below the food target 2,246 -> 2,665.
- Tests: `test_institution_trees.py` (eight give-backs, sum -0.17 with the base), `test_start_food_model.py`,
  `test_food_sim.py`, `test_start_food_reference.py` (`test_victuals_get_no_start_stock`). Both reference saves were
  played on the old numbers, so the comparison tests move the game side of the terms the set changed by the model's own
  response measured before / after on 0.11 (`SET3_BALANCE_SHIFT`, `SET3_DAY0_SHIFT`, `SET3_FREE_LAND_RATIO`); the
  references were not rebuilt. Rebuild them from saves of a set-3 build to drop the shifts.

## Start food model, third round, 2026-12-04 night, Jan (build and full suite pass, not tested in game)

Jan: "fix the simulation so that you get it actually right. And then adjust." Details and numbers: `docs/game_start_food.md`
"Third round"; source `pp_workspace/demand_study/start_food_europe_gap.md`.

- What the game does in its first five years comes from its own saves (`tools/start_food_game_rates.py` writes
  `config/start_food_ai_adoptions.csv`, `start_food_ai_advances.csv`, `start_job_fill.csv`, `start_peasant_literacy.csv`;
  rebuild them with the references from a new game): the food privileges and policies the AI enacted in both runs
  (settled budget; day 0 only the first month's), the peasant food advances it held in 1342 (settled), the jobs it fills
  in buildings without food, the peasants' start literacy.
- Taverns run at the game's staffed share (`[worldbuilder.start.food_model] tavern_staffed_share_settled` 0.27,
  `_day0` 0.38), limited by the victuals their market makes (no start victuals stock since set 3).
- The settled store: the start store cut, then 60 months of the validator's refill (`settled_refill_months`).
- Mod: base value `global_peasants_food_consumption` 0.35 -> 0.25 and the four age farming advances -0.08 -> -0.05 /
  -0.05 / -0.06 / -0.06 (Jan, after the test game: the +10 % hit South Asia, not Europe); meritocracy -0.05, available
  free land -0.05 and no start victuals stock stay. `food_target_ratio` 0.85 -> 1.0.
- `tests/test_start_food_reference.py`: the game side moves only by its own free-land relief at today's line; the
  references are to be rebuilt from a new game (TODO in the test).

## Start food buildings obey the pool balance (2026-12-05, Jan; build and full suite pass, not tested in game)

A start building whose purpose is food stands only where its pool's settled balance is below `food_target_ratio`
(`Simulation.food_need`). Details and numbers: `docs/game_start_food.md` "Food buildings obey the balance".

- Food-only: the generic fishing / forest villages (`place_rural_villages`, up to 2 each per location; before, every
  location), the city Tavern minimum (`ensure_city_taverns`, list `fed`), the short-capital Tavern (now below the
  target, not plain demand), and the food chain (deficit farms, Cookshops, Taverns, already sized to the need).
  Purveyor's Stores stand in surplus pools by design; they follow the market's Tavern demand.
- Kept: processors (a fish / game RGO's villages), orchards and sheep on fruit / wool RGOs, the crop farms of the crop
  allocation (goods), improvements, the setup's buildings, both Granary rules (report only: a Granary lowers the
  settled balance, the larger store reads a lower step of the store curve).
- Report `food_stages` (per region after setup, goods, villages, deficit, city_taverns, short_taverns, granaries) and
  `artifacts/data/worldbuilder/food_simulation/food_stages.csv` (per pool). Tests in `tests/test_start_simulation.py`.
- Effect is small (W Europe settled +13.1 -> +12.8 %, world +17.4 -> +16.6): the fixed rules added little net food.
  The surplus left is the target's own basis (prosperity and winter, about 10 points in Europe), whole levels in short
  pools (W Europe +4.3 points over the target), the goods farms and subsistence (South Asia +25 % before any start
  building).

## Start Investment Report (2026-11-30)

Jan: the start script hands out buildings nobody paid for; it must show how much gold that is and how unevenly it
lands. `worldbuilder/start_investment.py` values every start building level at list price (`building_investment`:
today's mod prices, level cost included, no location cost modifiers) and splits it by source: `script` (the start
script, `14_pp_start_buildings.txt`: raw-material buildings, farms, food chain, construction-material makers),
`improvements` (`14_pp_worldbuilder_buildings.txt`), `setup` (the cities setup, vanilla's start buildings).

- Runs at the end of every start placement (`start_simulation.run`; a failure prints a line and does not stop the
  stage), and alone with `uv run ppc worldbuilder start-investment` (about 4 s). `ppc build` prints its three lines
  after the start food validator.
- Output in `artifacts/data/worldbuilder/start_investment/` (not tracked): `summary.json` (world totals, gold by
  source and category, regions, top countries and locations, concentration), `locations.csv`, `regions.csv`,
  `countries.csv`, `buildings.csv`, `map.png` (two panels: the start script's gold and all start gold per 1,000
  people, one dot per location).
- Concentration: the share of the gold held by the best-served 1 / 10 / 50 % of people (locations ranked by gold per
  head) and a Gini coefficient over people.
- First reading (mod 18e9e805): 32.8 M gold of start buildings; improvements 22.3 M, start script 5.6 M (17 %; 4.7 M
  of it food), cities setup 4.9 M. Start script gold per 1,000 people: world 15.8, Europe 31.7, China 13.7, India 4.3
  (Scandinavia 49, Balkans 39, Hindustan 3.9, Western India 3.2). The best-served 10 % of people hold 35 % of it, the
  better half 92 %; Gini 0.59. All start gold per 1,000 people: Europe 155, China 110, India 57.
- Test `tests/test_start_investment.py`.

## Improvement Prices: Flat 1,000 Gold (2026-11-30)

Jan: an early brake on land improvement building, "and then we see how it goes". Thirteen improvements cost 1,000 gold
for the first level (blueprint price 445 x 1.5 x 1.5 in `zz_pp_building_price_stockpile.txt`, which is kept by hand):
bund 325, terraces 225, field drainage 305, irrigation systems 360, polders 475, qanats 540, Khmer baray 540,
Incamisana 540, field management 610, land clearance 675, paddy water control 730, irrigated fields 810, convertible
field management 900 before. Level scaling unchanged (about 9 % a level). Improved Field Management (1,195) and the
Jiangnan Hill Terraces (2,770) keep their price. Not tested in game.

Why a flat price is fair: every improvement level is 10,000 people of land. Why it is only a small brake (study of
four runs against HYDE 3.5 population and cropland summed per location, `pp_workspace/history_buildup/`):
- The AI's building pace barely reacts to price: a country with room adds 2.3-2.6 farm levels and 0.5-0.76 improvement
  levels per million people per five years whether its gold is a quarter of the level price or ten times it; the pace
  drops only below a quarter. Being above the building line (gold at least 3 x tax base) matters, the price does not.
- Level scaling does nothing for the AI: its cheapest next level is always in a location with few levels.
- So a higher base slows the first age and poor or split-up realms (Holy Roman Empire, Persia, Arabia, Indonesia,
  Sahel, Americas), not rich farm regions. Modelled for base x 1.5: improvements -6 to -24 % before 1450.
- Against history the game is off in timing more than in place: farm land grows 0.3-1.7 % a year before 1600
  (cropland in history -0.3 to +0.3) and 0.0-0.3 after 1700 (history 0.25-0.70 in Eastern Europe, China, India,
  Southeast Asia). Improvements are too fast only in India 1450-1600, Japan and the late Sahel.
- Levers that could shape timing, not used: the improvement cap equations (fewer base levels, more per development
  point), the land a first-tier farm takes (5,000 people of land for 1,250 workers).

The start investment report now values the start improvements at 35.1 M gold (22.3 M before); that is the price, the
levels are the same.

## Granary price and start Granaries (2026-11-30)

Jan, after run a76f6be2: the Granary is what lets a store rise past its free capacity, and the AI builds it fast
(2,589 levels in 1342, 5,551 in 1402, 7,213 in 1452; a third of the world store capacity by 1402). Price 75 -> 100
(live 170 -> 225 through the stockpile price file). Start placement `granary_store_months` 60 -> 36: 228 start
levels from the script instead of 897 (the 1,511 levels of the setup are untouched). Start validator: world +1.27 %
in 96 months (+1.75 %), 22 pools lose a quarter (12). Not tested in game.

2026-12-02 (Jan: "Underbuilding must be resolved"; two observer runs: 48 % of people in a province whose store is full
below 24 months at the start, 3-14 % of Granary levels unstaffed): workers 0.25 -> 0.05 per level (job room line 1 ->
0.2); employment priority `pp_food_storage_priority` 85000 -> 125000, above every other food tag; AI weight
`pp_granary_ai_weight` 100 + 2 per 1,000 people, at most 300 (20 + 0.4, at most 60; the two fill factors unchanged);
start placement: after the deficit rule every pool gets Granary levels at its capital until its capacity holds
`granary_capacity_months` (24, 0 = off) of its consumption (`place_capacity_granaries`). Start: 2,752 levels more
(setup 1,736 -> 4,495 levels, 434k -> 225k Granary jobs), pools below 24 months 1,174 -> 162, people 59 -> 29 % (the
15 % capacity modifier not counted; 120 pools stopped by the cap, 32 shared caps, 10 workers); start validator world
+1.29 % -> +2.67 % in 96 months, 22 -> 9 pools lose a quarter. Not tested in game.
Same day, later (Jan: sparsely settled regions do not have Granaries yet and find them later; the cap always as high as
24 months need; Granaries dearer): the capacity rule serves only pools whose capital holds `granary_capacity_min_people`
(30) thousand people or more; the cap's population slope 0.025 -> 0.2 (one level per 5,000 people in the capital; with
0.025 the cap stopped provinces with 8-22 % of the people short of 24 months in run 472e9516, with 0.2 almost none);
AI weight 3 per 1,000 people, no flat part, at most 300 (the flat 100 gave every village 110); price 100 -> 200 (live
225 -> 450). Start on `0.11`: capacity rule 3,054 levels in 649 pools, 505 pools left to the AI, people below 24 months
59 % -> 14 %; start validator world +2.83 % in 96 months, 15 pools lose a quarter. Not tested in game.

## Improvement Prices by Real Cost (2026-12-01, replaces the flat 1,000 of the section above)

Jan: an improvement's price follows what the work cost in real life, then a balance layer. The flat 1,000 was wrong on
its own terms: levels do not give the same land (5,000 people: field drainage, bund, polders, irrigation systems,
qanats; 7,500: Khmer baray, Incamisana; 10,000: land clearance, field management, irrigated fields, paddy water
control; 15,000 / 20,000: convertible / improved field management; 25,000 / 30,000: Jiangnan canal network / hill
terraces).

Rule: real cost per person the new land feeds (land clearance = 1.0), square root (so terraces are not ten times
clearance), land clearance = 1,000 gold per 10,000 people of land, x the land a level gives; an upgrade tier = the tier
below + its step. Final gold (blueprint gold x 1.5 x 1.5 in `zz_pp_building_price_stockpile.txt`, kept by hand):

| Improvement | Real cost per person fed | Gold | Before 2026-11-30 |
| --- | --- | --- | --- |
| Field drainage | 1.3 | 575 | 305 |
| Bund | 1.7 | 650 | 325 |
| Qanats | 1.7 (heaviest upkeep) | 650 | 540 |
| Irrigation systems | 2.0 | 725 | 360 |
| Polders | 2.9 | 850 | 475 |
| Land clearance | 1.0 | 1,000 | 675 |
| Field management | 2.5 | 1,575 | 610 |
| Irrigated fields | 2.5 | 1,575 | 810 |
| Paddy water control | 2.5 | 1,575 | 730 |
| Convertible field management | step 2.9 | 1,800 (history 2,425) | 900 |
| Incamisana | 9.4 | 2,300 | 540 |
| Khmer baray | 12 | 2,600 | 540 |
| Improved field management | step 6.4 | 2,600 (history 3,700) | 1,195 |
| Jiangnan hill terraces | 9 | 4,000 (history 9,000) | 2,770 |

Balance layer: the two later field management tiers and the hill terraces are held below the historical number (Europe
is too slow late; 9,000 would never be built). Not changed: Jiangnan canal network (1,845), and the vanilla terraces
building (225 again; it gives no land). Level scaling unchanged. Not tested in game.

Evidence (labour per hectare, converted through contemporary wages; confidence in brackets): land clearance about 100
person-days (frontier clearing rates, medium); field management 20-200 (medieval marling accounts, medium), cheap per
hectare but dear per person because it raises yields by a fifth to a third; drainage 40-150 (low-medium); polders
150-600 (Beemster and North Holland accounts, medium); irrigation 60-500 (Indian wells and tanks, low-medium); paddy
works 150-500 (inference, no Chinese cost per mu found); qanats 100-700 plus constant upkeep (Wulff 1968, medium);
terraces 300-2,000 (terrace labour studies, medium); enclosure at least 12 pounds an acre (Turner 1984, medium).
Sources and the ladder script: `pp_workspace/history_buildup/` (`ladder.py`, `improvement_costs.md`).

Expected (from the buildup study: the AI reacts weakly to price): the brake falls on India 1450-1600 and Japan through
paddies and irrigated fields (about double their old price), on Europe early through field management, and on poor
realms; wet-ground and dry-land works stay cheap per level because a level gives half the land.

## Prosperity eats half, goods demand by age works (2026-12-04, Jan; not tested in game)

- **Prosperity**: every class eats 20 % more at full prosperity (40 % before; `prosperity` inject in
  `static_modifiers/pp_population_growth_and_food_adjustments.txt`; the start food simulation's
  `prosperity_consumption` follows). Jan: "half the prosperity impact on food consumption. We'll try that".
- **Goods demand by age**: EU5 1.4.9 reads an age's `goods_demand` block only for the age tooltip; pop demand never
  sees it. The same keys work in the age's `modifier` block (country modifiers). `age/pp_age_adjustments.txt` repeats
  vanilla's per-age values there (liquor, tobacco, coffee, sugar, tea: e.g. sugar -25 % in the first age, +175 % in the
  sixth; tobacco -75 % to +150 %) and carries the mod's medieval fur fashion there too.
  `tests/test_age_goods_demand.py` keeps the values equal to vanilla's block. If a game patch makes `goods_demand`
  work, the values would count twice: remove the lines then. The age tooltip shows the values twice (the dead block
  and the modifier). Tea's and coffee's event demand (`prices.7`, `coffee_boom_happened`) adds on top.

## Debug Overlays (2026-12-08, Jan: debug buildings need a marker so tests ignore them)

A debug building (or any throwaway mod file for a look in the game) never goes into `mod/pp` or
`blueprints/accepted`: there the build imports it into a blueprint and every pass and guard wants it classified. It
goes into `debug_overlay/<name>/` in the mod's own tree. `ppc sync` copies the overlays switched on over the LIVE
folder after the deploy (`debug_overlay.py`); they may only add files. Switch on per machine in
`constructor.local.toml`: `[debug_overlay] enabled = ["estate_workshop"]`; the tracked list in `constructor.toml`
stays empty (`tests/test_debug_overlay.py`). Off the list = gone at the next sync (the deploy mirrors with
`--clean`). Overlay files get none of the finalize passes (no job room, employment cut, shutdown lock): write what
the look needs by hand. First overlay: `estate_workshop`, a production building only the burghers estate may build.


## Works of Art (2026-12-09, Jan; build and full suite pass)

`art_works.py`, part of finalize, `uv run ppc art-works apply|check|pin`. Tables: `config/art_types.toml` (per type the
owner lines: pop demand, literacy ceiling per estate, societal value push; the location lines: room for one estate,
migration; artist kinds and weights, lean, home; hire roll, placement, commission delay and quality, historic rule),
`config/art_works.csv` (456 real works with game location, year and age; 50 standing in 1337), `config/art_retypes.csv`
(89 vanilla works that change type: 15 setup, 74 event). Research, sources and the location matching live in
`pp_workspace/art_works` (README there; `export_to_constructor.py` writes the three tables).

What the game gets: vanilla work types with the table lines (same-path copy of `artist_work/00_default.txt`), 8 new
types (`pp_art_types.txt`, vanilla icons copied); the artist kind rolled from what the country is (same-path copy of
`hire_artist.txt`); the work type rolled from the kind and the country, the artist busy, and the hidden event
`pp_art_works.1` finishing the work 7-10 years later (4-7 with cultural spending of at least 0.5), quality from skill
(same-path copy of `commission_art.txt`). Why: the engine moves a work in progress only while the country pays for
culture, and the AI never does (1,990 of 2,124 countries at 0 in 1602). One event per commission, no
pulse, AI and players alike. The creation hook (`on_action/pp_art_works.txt`) makes vanilla event works again with
their new type (destroy + create, same key), turns a finished commission with the table chance into a historic work of
its owner (same type, owner holds the location, its age has come, not made before: global mark `<key>_made` survives a
destroyed work, so no duplicate), else moves it to a fitting location once. Setup: same-path copy of
`main_menu/setup/1337/11_art.txt`, no BOM. The four copied vanilla files are pinned (`config/art_works_pins.csv`): after
a game update `check` fails on a changed one; look at the copy, then `pin`.

Tested in game on the test layer (2026-12-09, pp_workspace/art_works/README.md): setup 50/50 at type and place, 15/15
retyped, event retype 5/5, 193 commissions at historic places -> 111 historic works, 172 interaction commissions all
finished by the event, no error. `tests/test_art_works.py`; `test_building_links.py` treats the art text as historic
prose (real titles name castles and cathedrals).

## Culture Investment at Full Prestige (2026-12-24, beta report "-39.23% investment")

A display fault of the game, not of the mod. The game charges culture for the smaller of the slider and the prestige still
to gain, and does not stop the second at zero. At full prestige the room is almost nothing, and an employed painter's
prestige (vanilla, scales with the slider) takes half a point of it per point of slider: the tooltip rises to about 7 %,
then falls below zero. Nothing goes backwards: the bill stops at zero, and works of art and the artists' own effects follow
the slider itself, so at full prestige a high slider is free. Two vanilla texts are overridden
(`localization/replace/english/pp_culture_investment_l_english.yml`): the charged share never reads below zero and says why
it is capped, the works show the slider. `tests/test_culture_investment_text.py` fails when a game update rewords them.
Not looked at in game. The slider's goods demand (`pp_sd_cult_seff`) follows the bill and is zero there too.

## Expeditions End with Their Country (2026-12-23)

The game keeps running the expeditions of a country that is gone; a trade mission's monthly effect then runs without a
country (one script error a month: Yuan China, taken over by its rebels about 1351, still had a mission at sea in 1837).
`on_action/pp_expedition_owner_gone.txt` fails our own four types when their country is annexed (`on_annexed`) or loses
its civil war with no land left (`on_civil_war_lost`, `scope:loser`; the game calls no annexation there). Every other
line that fills a late game's error.log is vanilla's: nine tenths are `cabinet_actions/promote_culture.txt` asking empty
locations for their dominant culture.

## AI Judgement (2026-12-24, Jan: find where the AI wastes its gold; no buff, no nerf, no slower game)

What the AI countries choose, never what a thing does or costs: no price, effect, rule or level cap changed, players keep every
action. Found on eight full games (saves every five years, about 30 studies, each checked by a second reader); sizes are estimates
from those games. Tests: `tests/test_ai_choices.py`. Copies of vanilla blocks: `python tools/ai_choice_copies.py` (again after a game
update; `check` in the tests).

- **Land improvements** (`AI_LOCAL_POPULATION_CAPACITY_UTILITY` 0.01 -> 0.003, Field Management's estimate in `payback_weight.py`, the
  Granary's `ai_ignore_maintenance`, `AI_CONSTRUCTION_QUEUE_PARALLEL_CHECK_RATIO` 0.07 -> 0.15). The game's own term for land counts
  neither price nor stores nor farms and took a quarter of the crowns' building gold after 1700, at a fifth to a half of what farms,
  mines or workshops return. The mod's estimate (land the peasants and farms can use) decides now. The improved Field Management
  takes two old levels and adds no land then; its estimate had counted 10k. These four belong together: land alone at 0.003 lowers
  the building gold, because what replaces it is cheaper and needs more orders than a country may look at in a month.
- **Bailiffs and modern council halls** (`script_values/pp_control_weight.txt`): the game's price for more control divides it by the
  number of locations, so realms of 200+ places held 0 to 6 bailiffs of some 55 worth having. The weight is the tax the control
  brings the crown.
- **Towns** (`script_values/pp_town_rank_weight.txt`, `AI_PROVINCE_DEFINITION_MAX_URBANIZATION` 0.2 -> 0.33): the AI founded about three
  towns a year in the world and chose blindly. The weight is what a town of that wealth gained in the games that founded it.
- **Privilege and laws**: Means of Production (`peasant_owns_their_food`) carries `ai_weight` -100 (a sixth of every building's profit, a fifth of the income
  per head); raw material size is worth 0 to the AI (`AI_GLOBAL_RGO_SIZE_UTIL`, `AI_GLOBAL_RURAL_RGO_SIZE_UTIL`: sites keep one worker in
  this mod), so it no longer curtails the peasants' rights for it; town output counts five times as much
  (`AI_TOWN_RATIO_PRODUCTION_EFFICIENCY_UTIL` 10), which turns the burghers' law to strong guilds; +100 on the economic theory policy and
  the gold standard, which let a crown mint more without inflation.
- **Parliament**: a crown that cannot pay the nobles' sponsored army (24 months of a mercenary company) passes the issue over;
  no tax relief for nobles or burghers that costs more than two months of income.
- **The Revolution**: vanilla gives five of its actions a flat 20, so every country repeated purges and raised and lowered the same
  nobles every few months, and its court bill rose. Purges, demotion and elevation are 0 for the AI, foreign suppression only against
  neighbours that still exist, the parliament only where burghers and peasants are both unhappy.
- **Trade** (five defines, `docs/market_rulebook.md` 8j): fewer changes of trade, only for a clear gain.
- **Control seat**: the cabinet action that raises a province's control had no weight and stood behind culture (2 to 6); 5 now.

**Tested the same day: seven pairs of headless games, 20 years each** (from 1402, 1502, 1652, 1777 of game a3068a3e and 1602, 1702,
1777 of game bc694a42; the same save with and without the set; the game is deterministic, a second seed gives the same game). Change
after 20 years, median and range: gold built +8 % (-5 to +20, up in 6 of 7), crafts +17 %, extraction +11 %, farms +14 %, land
improvements -39 %, location tax +3.5 % (+1 to +13, up in 7 of 7), crown income +5 % (-2 to +16, up in 6), burghers at work +3 %,
goods made +4 %, prices -3 %, people -0.4 %. From 1777 the gains are largest (income +10 and +16 %). The one weak pair (1602) lost 5 %
of its people between 1612 and 1617, in provinces with full stores as well, most likely an epidemic only one of the two games had.
The same places in both games: a place that became a town only with the set pays 11-53 % more location tax, one with a new
bailiff 24-50 % more (one place in the 1402 pair left out). Means of Production (the peasants' privilege) falls from a third of the crowns' income to about nothing after 1700. Trade value and shortages
within noise. Seconds per game year 42.6 without, 42.1 with.

**Full observer game the same day** (24 Dec 10:06, run 88e2bb72, commit 265dfa92b; the schools by payback and the known goods are in it
too; one game). 1837 against the last game / the best game before: gold put into buildings 252 M (175 / 236), crown income 162k a month
(101k / 124k), goods made by 1,000 working burghers 36.2 (29.1 / 32.0), burghers and laborers 156 M (127 / 147), people 1,097 M (1,092 /
1,171), literacy 22 % (10 / 11). Countries with 74 % of the income strengthen the peasants' rights (22-25 % before), under 1 % hold
Means of Production (33-38 %). Towns 3,203 (1,631), still rising. Weak spots: food in store 16 months (20), raw goods 48 % of base price
(45), Western Europe 152 M people (191 / 198): 50 M fewer peasants, as many burghers and laborers and as much tax as the best game;
about two thirds of its slower growth is known (higher classes eat more, towns grow slower, a little more disease). 22.4 seconds a year.

Looked at and left alone: the Grand Palace, the share of upgrades, a higher payback weight,
governor seats, early council halls, banal lordship, crown power laws, production method switching, loans, wars, events.

## Schools by Payback (2026-12-24, Jan: place the promotion buildings where they pay, so promotion speeds up the economy)

A judgement of the AI only: no price, effect or level cap changed. `payback_weight.py` (`[payback_weight.promotion]`), output
`script_values/pp_promotion_building_values.txt`; tests `tests/test_promotion_payback_weight.py` (run on the generated script).

- Why: a Village School pays 2.4 times as much tax base per gold as a workshop in the same place where laborer jobs stand open next
  to idle peasants, and about nothing elsewhere. Its weight was divided by the owner's income, so owners over 1,000 income left
  94 % of such places without one (six games).
- One sum (same day, Jan: a building's utility is the sum of all its properties, cut none): `pp_promotion_level_weight_<building>` =
  the producers' payback term with, for profit, open laborer jobs a level fills x 1.55 gold x control + the literacy it adds x what
  literacy is worth here - 1.5 x its upkeep. `pp_school_literacy_worth` = gold a month if everybody here could read: the peasants'
  food saved and the extra crops (both read from the pop type's `literacy_impact`) at the food worth and the crown's share, and 0.02
  gold a thousand readers for goods bought and research. A Village School level adds 1.5 points in 20 years, a University level 4
  (twins of six full games). Arable land from literacy is left out (under 0.01 gold a level); disease resistance, institution spread,
  manpower and the laws that ask for literacy have no gold value here, the income-divided weight stays for them.
- On the saves of 1607 / 1807: a level's literacy is worth 0.03 gold a month in a usual place, 0.17 / 0.11 where over 100,000 people
  live; its jobs 0.3-0.5 where jobs are open; upkeep 0.2-0.3. All together the new levels return 2.3 / 5.1 % of their price a year by
  the formula (jobs alone 0.4 / 3.2; random places -2.3 / -1.1; the old rule's levels -0.9 / 2.6). For the same gold the sum's picks are worth 12 / 8 % more than those by jobs alone, and 99 % of
  the places where a level is worth its upkeep get a score (89 / 94 %). The sum itself was not run in game.
- Open jobs = jobs without a worker - idle laborers, at most a fifth of the idle peasants, less what
  the Village School and University levels there (queue included) fill already: 0.4 thousand and 1 thousand a level. Nothing below
  about 0.4 control, where the twins showed no clear gain. The University's term is 0 in nearly every place (dear upkeep); its levels
  must be counted, so it stays in the list.
- Two limits of the engine stood in the way. (1) No new building without goods while building upkeep is over 15 % of income, which
  holds for four in five countries: `ai_ignore_maintenance = yes` on the Village School; the literacy part of its weight waits
  for the owner's money instead (`pp_village_school_budget`: a first school for literacy alone only where 65 % of the income is
  left over, about as many countries as the engine lets through). (2) Starts a month: a country may start 1 + 0.025 x its
  locations, at most 30, and the rich run out of starts before gold, so cheap schools took the place of workshops and farms.
  `AI_CONSTRUCTION_QUEUE_PARALLEL_BUILD_RATIO` 0.035, `_CHECK_RATIO` 0.07, `_BUILD_MAX` 42, `_CHECK_MAX` 84 (all x 1.4).
- In game, headless from saves of one run, each against the same years without the change:
  - 1807, five years: Village School levels 7,010 -> 8,590, the new ones where about 5,000 laborer jobs stood open at control 0.8.
    Places that got three or more levels gained 750 (standard error 180) more laborers at work than the same places without. World:
    laborers at work +0.9 %, burghers +1.6 %, income +3.9 %, crown gold put into buildings +7 % (one game, luck is 1-2 %).
  - 1607, ten years (before the two maxima were raised, no country reaches them then): levels 2,240 -> 2,780, places with three or
    more levels +1,190 (240) laborers, world laborers +3.2 %, burghers +2.7 %, income unchanged. 1457, ten years (upkeep factor 2,
    engine limit on): 11 more levels, nothing moved.
  - Unchanged: people, province stores, closed buildings, library and trade school levels, script errors. Building upkeep +7 % in
    1812 (1 % of income). The tax base of the school places after five years moves either way (-2 to +8 %), too early to read.
  - With the score alone (starts as in vanilla) crown gold into buildings fell by 3 %; with the engine's 15 % limit in place only
    150 schools were added in ten years from 1607 instead of 540.

## Workshops Need Hands (2026-12-23, Jan: open jobs may pull people in, but the AI "shouldn't endlessly build more")

A judgement of the AI only, like the best maker: no building, price or right changed. `workshop_hands.py` (finalize, hands its
term to `construct_weight.py`), `[workshop_hands]`, output `script_values/pp_workshop_hands.txt`; tests
`tests/test_workshop_hands.py` (run on the generated script).

- Why: the engine skips its worker check where an earlier tier stands, so towns stacked empty levels. Worst case: the last tier of
  the craft lines employs laborers, the tiers before it burghers. Cologne (run d85320ae) replaced its workshops by 180 mill levels
  with 5,000 laborers in town; 57,000 burghers at work became none. World, mean of five games: 3 M gold went into such mills, 1.4 M
  of it stood in mills under a tenth staffed in 1832.
- `pp_wh_stop_<building>` = -10000, the last term of the score of 151 producers with laborers or burghers (not victuals, slave
  markets or makers of Province Food). Standing building: its places, queue included, go more than two levels beyond its line's
  workers + the idle of its class + a tenth of the idle peasants, AND over a fifth of them are empty. Not standing yet: 4,000 open
  jobs in town (the migration pull is at its most there), nobody for one level, over 40 % of the town's places empty.
- A full workshop may always grow, also in a town short of people: that gold earned 2-4 gold of monthly profit per thousand,
  people move to the better work. The old finding stands that pricing idle hands into every further level loses laborers and
  burghers; this rule touches only the far end.
- Replay on five full games 1402-1822 (`pp_workspace/workshop_hands_2026-12-23`): stops 4.1 of 49.8 M gold a game (8 %; 15 % after
  1800), which had brought 0.4 workers and 0.7 gold of monthly profit per thousand gold fifteen years on (all of it: 1.4 and 1.6).
- In game (2026-12-23, ten years from the 1802 save of run bc694a42, against the same years as played; one game, the Tavern cap fix
  is in it too): no script error, 26 s a game year. Workshop and mine gold that ended in empty places 2.4 -> 1.6 M; Cologne 54k ->
  2k gold, Mogadishu 68k -> 0, Nuremberg 70k -> 25k (its full glass mill grew, the empty mills next to it did not); burghers at
  work 9.8 -> 10.0 M, laborers 113.6 -> 114.0 M, workshop profit 75 -> 73k a month: the totals are within one game's luck.

## Best Maker of the Market (2026-12-23, Jan: the AI should see where specializing leads to an outstanding maker; in game 2026-12-23: makers stored, charters granted)

A judgement of the AI only: no building, good, right or price changed. `best_maker.py` (finalize, before `payback_weight.py`;
`[payback_weight.best_maker]`, `[start_town_charters]`), outputs `pp_best_maker.txt` in script values, scripted effects and
on_action.

- The payback term of the 68 workshop types (18 specialization lines) ends in `pp_bm_factor_<good>` = 1.3 x (x 5 where the town
  holds the good's charter or right) x max(0.1, 1 - 4 x how much less it makes of the same inputs than the market's best maker).
  The bonus is local + national output modifiers + production efficiency, read live at both places. No maker in the market: 1.3.
- The best maker is a LOCATION on the market's centre (`market.location`, variables `pp_best_maker_<good>`, `pp_next_maker_<good>`),
  kept by `on_building_built` (one offer per finished workshop level) and one pass on day 6 of a new game. No timer. A stored
  maker without a standing workshop or in another market counts as none.
- 1.3 holds the workshops' share of the AI's picks (saved lists of run f934fde2, nine years: 10.4 % now, 7.2 % without it); the
  picked workshops' mean factor goes 0.69 -> 0.87. Which rights count as a good's is read from the compiled town rights (Flemish
  cloth, Constantinople's silk, Bergslag and tar privileges included).
- Start charters (day 3, `grant_town_rights`): Venice glass; Florence, Lucca fine cloth; Milano, Brescia, Toledo, Damascus
  weaponry; only where three levels of the line stand and a slot is free. Coventry has one cloth workshop at the start, York
  none: left out.
- Payback tooltip of a workshop (build panel, location view): its output against the best rival of the market.
- Simulated 1402-1837 on three games (pp_workspace/specialization_2026-12-22, `dom.py`): workshop profit +6 / +4 / +7 %, towns
  with a right +14 / +8 / +15 %, by luck alone -3 to +1 %. To take it out: revert the one commit, or remove both sections.

## Payback Weight (2026-12-14, Jan; branch `estate-copay`, not tested in game)

Goal: large AI countries decide better with the same economy. The builder's score barely follows what a level earns for
its price (replay of the saved build lists of runs f79aaf52 and f8dec246: the game's order earns 0.8 % a year on the
building gold of countries with 100+ locations, a random order 0.7 %).

- `payback_weight.py` (finalize, after the Construction Plan), `[payback_weight]` in `constructor.toml`, output
  `script_values/pp_payback_weight.txt`. The co-payment pass ends the `ai_construct_weight` of every goods producer of
  its groups (229) with `add = pp_pb_<building>` (`payback = true` in `config/estate_copay.toml`; the older price-factor
  term `pp_cg_weight_*` is not written any more).
- `pp_pb_<building>` = weight x clamp(12 x monthly profit of a level / the crown's price, 0, cap). Profit: the standing
  building's own (`building_profit` / levels) where it stands, else the recipe at the market's prices x idle people of
  its class (floor `hands_floor`). Food makers add `food_worth` gold per unit of Province Food, fading to nothing at
  `food_months` stored months; the groups in `food_only` (farms) get that part alone. The crown's price is the price
  key's gold x (1 - the cut in force), so a cut the estates pay steers through the payback.
- It is a weight for AI and nothing else reads it; no veto, no schedule. A losing or idle building gives 0.
- Profit counts by control (2026-12-21, Jan: the AI underbuilds its capitals; `control_scale` 1.8, `pp_pb_control`): the
  profit part x 1.8 x the location's control; a loss in full; food, land improvements and trade buildings read none. Why:
  the crown taxes the controlled share only, and the term ignored it, so crafts scored highest where control was lowest
  (1707 lists, median score 81 below control 0.3, 44 above 0.9; now 45 and 75) and a capital, whose next level is
  dearer, lost to small towns. Tested in game on two saves of the run of 20.12. 05:07, five years each, old against new
  build: capital share of new craft levels in countries with 60+ locations 5.4 -> 11.7 % (from 1502; 6.7 % in a second
  old game) and 2.8 -> 8.0 % (from 1702), control at those sites 0.44 -> 0.62 and 0.49 -> 0.63, England's new levels in
  London 0 of 145 -> 26 of 123 (1702); world levels, profit and tax the same within one game's noise (tax 3 %). What
  still holds a big capital back: no idle burghers and unfilled burgher jobs there (the game's own worker check).
- Simulated (pp_workspace/ai_econ_study/rp_sim.py; picks beyond the game's order move market prices, input demand
  counted, estates pay only while their gold lasts): return on building gold 0.8 % -> 2.0-2.7 %, losing picks 8-12 %
  (game 6-8, random 15), food added to provinces under six stored months 140-147 % of the game's. A 50 % cut on one
  group raises its share of building gold by about a third to a half (under the game's score alone by a quarter or
  less); all groups at a 75 % cut still return more than the game's order without any cut.
- Run 80411dfa (2026-12-13, food worth 0.1 gold fading out at 12 stored months, against f79aaf52 / f8dec246): gold of
  new levels 89 % of location tax (84 / 78), laborers 13.7 % of people (10.4 / 9.9), crafts +12-53 % of gold, but farm
  gold -10-21 %, farm levels 77k (102k / 98k) and the world 649 M people (809 / 800), nearly all of the gap in Asia
  from 1500 on; stored food 1-2.5 months lower all game. So `food_worth` 0.3 and `food_months` 24 (growth from stored
  food rises up to 24 months): in the replay food buildings take 41-46 % of building gold (game 45-46 %, 27-30 % on
  the old numbers) at the same return.
- Land improvements get the term too (same day; `payback_groups` in `config/estate_copay.toml`, `land_groups` and
  `land_food` 13 in `[payback_weight]`): a level counts as 13 Province Food by the food worth alone, the only
  non-producers with a term. Why: the replay (`pp_workspace/ai_econ_study/rp_sim.py`) had missed the run's population
  loss for three reasons, all fixed: (1) a list is one look per save, about an eighth of the gold the run spends in the
  five years after it, so supply and food effects were an eighth of their size (now scaled to the run's building gold,
  `rp_scale_prep.py`); (2) no people step (now: food built -> province store -> growth law -> people -> eating,
  `rp_pop_prep.py`); (3) a Tavern's food counted as new food, and land improvements as none. With these the replay of
  the run's own numbers ends 12-13 % below the old runs' people (game: 19 %); food worth 0.3 / 24 months alone still
  5 % below (land stays crowded out); with the land term 3-6 % above, return on building gold 1.9-2.2 % a year at a
  weak price response and 1.2-1.3 % at a strong one (game's own order 0.8 %). Not tested in game.
- The food worth is scaled by what the next person in the location is worth (2026-12-14, Jan: an extra subsistence
  peasant in a land full of them is worth far less than a person in a town with work): `pp_pb_people_worth` = 0.3 +
  0.7 x (share of the location's people who are not subsistence peasants / 0.4), at most 1.7; `food_worth` 0.4
  (`work_floor`, `work_ref`, `work_max`). So food counts 0.12 gold where everyone is idle, 0.4 at the world's average,
  0.68 in a working town. Never zero. Simulator against the flat 0.3: people +4-7 % (flat +3-6), people weighted by
  local tax per head +16-22 % (+9-14), same return. Tried and dropped: labour price as the signal (80 % of markets sit
  at 0.21-0.31 of default, correlation with the idle share -0.35), tax per head (best score, but it grades itself and
  takes mines to 6 % of the gold). The flat build in a test game from run 80411dfa's 1452 save to 1522: farm levels
  +16.1k (old term +8.0k, older runs +10.1-10.6k), people +2 %, tax +8 %, mines +2.1k (old term +3.6k). Not tested in
  game.
- The Marketplace line is on the same scale (2026-12-14, Jan; `[payback_weight.trade]`, `render_trade`, generated
  `script_values/pp_trade_building_values.txt`, was hand-written at 30 x monthly gold, max 60, while producers reached
  200): `pp_merchant_level_weight_<building>` = weight x clamp(12 x (the tier's merchant capacity x (owner's trade
  income per capacity - 0.25) - the tier's maintenance goods at the market's prices) / the crown's price of that tier,
  0, cap), only where the owner's merchants in the market are booked out; 10 (`first_return` 0.005) for a first
  Marketplace of an owner without merchants. Capacity, goods and price key come from the compiled building. Like a
  producer's upgrade (next bullet), where the tier below stands a tier counts its capacity and upkeep gain over it at
  the upgrade price. The old constants were the capacity gain over the predecessor and a guessed
  upkeep; at default prices the upkeep is 1.26 / 1.78 / 2.37 / 2.32 gold a level, so a Marketplace pays only above about
  1.8 gold per capacity at default prices, 0.9 at 0.4 x default. `tests/test_trade_payback_weight.py`. Not tested in
  game.
- Every tier of every line scored by its own numbers (2026-12-14, Jan: "every tier of every upgrade line must be scored
  correctly"; audit `pp_workspace/ai_econ_study/tier_audit/`, `tests/test_payback_weight_tiers.py`; not tested in game):
  (1) a land improvement counts `land_food` x its own arable land (local_population_capacity / 10: field drainage 6.5,
  Jiangnan hill terraces 39); windmill, terraces and the aqueduct system give no arable land, only crop output and food
  percentages the pass cannot value, so they carry no term (`no_weight_buildings` in `config/estate_copay.toml`; the
  game's own score values a `local_<good>_output_modifier`). (2) Food worth alone only for a line whose first tier is in
  `food_only` AND whose own weight reads its main good's price (the 8 crop lines x 4 tiers); fishing, sheep, camel,
  orchard, palm and forest lines count profit + food. (3) One reading per line, from its first tier. (4, 5) Upgrades:
  where a predecessor of the line stands (first standing one in the building's `obsolete` order), the term counts the
  gain: its profit less the standing predecessor's own (`pp_pb_now_<pred>`; since 2026-12-22 recipe against recipe,
  next bullet but one), its food less the predecessor's, the
  recipe without the idle-hands scaling where the predecessor employs the same class, over the upgrade price list x
  (1 + increase_per_level_cost x (own + predecessor levels) + UPGRADE_PRICE_MODIFIER); elsewhere like a new building.
  Engine: the upgrade price term is BUILDING_UPGRADE_COST ("Upgrading from <building>: -40%");
  an upgrade replaces a predecessor level (the player command builds one level per
  predecessor level; the AI utility counts "removal of obsolete upkeep" and subtracts the
  predecessor's modifier blocks); upgrades skip the worker margin;
  an upgrade can be built fresh where no predecessor stands (empty sites offer
  only the newest tier). Inferred: one predecessor level removed per upgrade level, the workers
  carry over (pops are not tied to a building), which levels the price's level term counts (taken as own + predecessor,
  the reading that scores lower). (6) The price is that of the NEXT level: x (1 + increase_per_level_cost x the levels
  standing, `"location_building_level(building_type:<b>)"` behind `has_building`); levels under construction are not
  counted (no location-scope reader). (7) A building that makes its Province Food out of victuals (the Tavern) counts
  no food: it moves food the farms made and the market priced. The Grange's opposite (it takes 24 Province Food a level
  from the store, a flat `local_monthly_food`, and sells it as victuals) is not charged: noted, not changed.
  `pp_pb_now_<b>` reads the standing level count with `has_building` / `location_building_level` instead of walking the
  location's buildings twice.
- **Errors in the estimate, fixed (2026-12-22, Jan: the AI should spend its building gold better, no buff or nerf;
  study `pp_workspace/ai_spend_2026-12-22`, run f934fde2; `tests/test_payback_weight_tiers.py`).** The estimate is what
  the term says about a level nobody has run yet (new sites, upgrades). Nothing in the economy changes, only the order
  in which the AI picks.
  1. *Production efficiency was missing.* A method makes output x (1 + `local_production_efficiency` + the owner's
     `global_production_efficiency` + `local_<good>_output_modifier` + the owner's `global_<good>_output_modifier`),
     inputs unchanged; the estimate read the location's good line only. The real factor is 1.09 at the median in 1402,
     1.13 in 1832, 1.4 at the best tenth, and it falls on the whole margin, so estimates stood at 0.4-0.6 of what
     running levels earn. Now `pp_production_efficiency_here` + the owner's line of the good.
  2. *Methods behind an advance counted for everybody.* 53 methods of scored buildings are unlocked by an advance
     (`unlock_production_method`); 74-88 % of the new sites of those types on the build lists belonged to a country
     without it (paper mill 3.39 gold a level promised and not there in 1702). Now they count only where the owner
     `has_advance`.
  3. *An upgrade was measured with two yardsticks.* Its recipe at full staffing less what the old building really earned
     made the worst running buildings look like the best upgrades. Now recipe less recipe x the share of the old
     building that is staffed (`pp_pb_staffed_<pred>`); where the new tier already stands, its real profit less the old
     one's; an old building without staff counts as nothing. Against 180,000 sites that stayed as they were, the rank
     correlation of the promise with the ten-year gain goes 0.07 -> 0.34 after 1650 and 0.14 -> 0.26 before.
  4. *Land improvements read the farm profit of first-tier farms only*, so nothing where rotations or model farms stand
     (14 % of crop farm locations in 1602, 53 % in 1832), and ignored control. Now all tiers x `pp_pb_control`.
  5. *The town logistics offices kept every rural carrier house off the lists* wherever the province has a town (the
     engine's rule in `docs/ai_building_rulebook.md` 2.5b: a rural producer scores 0 next to a town when a town-only
     building makes the same good). In 1832 1,075 rural locations of that kind lacked market access and had no logistics
     building; 0.1 % of them stood on a build list against 5-7 % of all other such sites, though a carrier house returns
     about 11 % of its price a year there (all other producers 1.4 %). The two offices now carry `rural_settlement = yes`
     and a `location_potential` that keeps them out of rural settlements (`[rural_town_goods] opened`): same sites as
     before, and the engine no longer sees a town-only maker. The same for 17 town makers of dyes, leather, wine,
     saltpeter, medicaments, incense and silk, which shut out dye plantations (5.2 % a year at those sites), forest
     villages (about 1,050 old levels in 1797 that were never upgraded), vineyards, sericulture, gardens and saltpeter
     beds. Test game from 1777, five years, levels at those sites: logistics 402 -> 972, managed forest villages 446 -> 834.
  6. *An upgrade that skips tiers was scored like the next tier, or like a new site.* The engine takes 1 old level for a
     new one of the tier below, 2 where one tier is skipped, 4 where two are (measured over the run: 14,200 / 1,181 / 111
     cases; about 6,600 levels went that way), whether the building's `obsolete` lists every tier or the one below only.
     A line that lists one tier only (improved fields over first fields: 2 x 10k land for 1 x 20k) counted as a new site
     with its full land or profit. `earlier_tiers` now walks the whole chain, the term counts the gain per old level, and
     the upgrade price cuts a k-th (`Tier.discount`; the saves show the engine charges the 40 % there too).
  7. *The price was the list price.* The engine charges list x level growth x the construction goods' price factor /
     (1 + build efficiency); 24,000 orders of the run cost 0.16-0.6 of list, mountains and jungle about 1.6 times a river
     plain. `pp_pb_price_<category>_<demand>` = the Construction Plan's own two values (`pp_cplan_cd_*`,
     `pp_cplan_eff_*`) over `price_usual` 0.45, so the scores keep their size; the Marketplace line reads it too. Ranked
     again, best fifth of the gold per gold really paid: 2.53 -> 2.64 % (1502-1650), 1.73 -> 1.79 % (later).
  Ranked again inside each country on 17,000 craft purchases of that run, own profit x control a year: the best fifth of
  the gold 1.42 -> 1.61 % after 1650 (random 0.82), 2.34 -> 2.54 % 1502-1650 (random 1.60). Points 1 and 2 also hold for
  the estimate of the player's Construction Plan (same code, `construction_plan.best_method`).
  Tried and dropped, nothing measurable on top: `important_for_AI = yes` on all 243 rated buildings, so that one bad site no
  longer hides a market for a year (rulebook 2.5d; lists 2-7 % longer; the flag alone over 20 years, 9 games against 9: return
  0.0 % +-5.0, gold built +0.1 % +-2.1, people -0.9 % +-0.8, tax -1.1 % +-2.2, about a second a game year; it was live for an
  hour as d1bf625c1), a higher `cap` (0.2, 0.3), discounts for upgrades and new sites, a factor
  for the crew and for the size of the market, nine other land scores, idle hands for further levels of a standing workshop
  (a fresh site has that factor; measured on the whole location over ten years, the best-rated third gains 8.3 instead of
  7.9 % profit, the same tax, and 18 % fewer new laborers and burghers), the
  crop farms' own profit in their score (three 20-year games: farm gold +40 %, craft gold -15 %, land improvements -27 %, and
  people, tax and stores the same, laborers and burghers -1.3 %), `AI_ALLOWED_PARALLEL_SAME_TYPE_CONSTRUCTION_RATIO` 0.06 and
  0.2 (six games: more farm upgrades, nothing else; rulebook 2.5d), a harder markdown of new sites without idle workers (half
  of the gold for new workshop and mine sites buys buildings under half staffed ten years later, but nearly every site the
  country could pick lacks the hands), the term for the
  labour yards (they earn 7-18 % a year for the builder, but the world makes about 15 times the labour its buildings
  take, so three times as many yards burned goods: value added -3 and -4 % in the two games from 1777, crown income +6
  and +13 % there through higher prices, no more buildings or people; nothing from 1502 and 1652), and
  `AI_CONSTRUCTION_QUEUE_REPEAT_MULT` back at vanilla's 0.9 (ten levels at one site earn as much per gold as one).
  Test games (headless, from the run's saves of 1502, 1652 and 1777; the figures are for all fixes together, +- is the 90 %
  range): after 20 years the workshops, mines and mills the AI bought return 12.0 % +-4.7 more per gold, gold built +2.2 % +-2.0, people +0.7 % +-0.8,
  location tax +1.9 % +-2.0, new jobs filled +3.1 points +-1.6, laborers and burghers +1.5 % +-0.6 (9 games against 12). Two games each
  over 55 years (these with the site flag of the dropped point on 142 buildings): gold built +11 and +7 % from 1502, +2 and
  +4 % from 1777 (old games +-2 %); people +2 and -0.5 % from 1502, -1 % in both from 1777. The missing people are in Europe:
  there the AI adds 21 % fewer farm levels and 20 % less farmland from 1777 and builds workshops instead; stores stay full
  (24.5 months), and some of the games have what looks like an epidemic in France, 3 million dead. Watch Europe's people in the next run.
- Script time: about half a second more per game year.

## One Direction: Render Output -> Finalize -> Mod (2026-12-14, Jan)

Jan: no stack of passes writing on top of each other. The finalize passes never run on their own earlier output:
right after every render (`ppc build`, the render stage of `ppc sync`, `ppc blueprint build`) the text files it wrote
are kept in `artifacts/build/render_snapshot/` (`render_snapshot.py`, `_render_and_record`), and
`_finalize_constructor_mod` first puts them back and then runs its passes. Build, finalize, finalize give the same
bytes (checked 2026-12-14). Why: a finalize on a finalized mod made every pass strip its own lines first; the
co-payment pass missed its weight term once the short-market term stood on the same line, so run 14.12. 05:55 had the
payback weight twice on 123 first-tier producers (later builds seven times), and lines changed order between syncs.

Rules for new work:
- A pass gets its input from the render output and its config, never from what an earlier finalize left.
- The store holds render output only: never `script_values`, `setup`, `ha1300_*` texts (`NOT_RENDERED`) or a file with the
  World Builder's header (`WORLDBUILDER_HEADER`, 2026-12-28). A copy of `rural_buildings.txt` kept on 2026-12-17 put the
  old text back on every build, so a changed rule in it never reached the mod. After a config change look at the
  compiled file once: the build says nothing when a later step undoes it.
- Never run a single `ppc <pass> apply` on the built mod and deploy that; run `ppc build` or `ppc sync`. A finalize
  without a recorded render stops (`Finalize needs the render output`).
- **`ai_construct_weight` has one writer (`construct_weight.py`, 2026-12-14, Jan: one responsibility, nothing silent).**
  The render writes each building's weight from its blueprint. In finalize no pass edits a weight: a pass hands a term
  (one script value) to the `Ledger` (`estate_copay.py`: `pp_pb_<building>` / `pp_cg_weight_*`; `market_short_weight.py`:
  `pp_market_short_<good>`), and `construct_weight.write` puts every term in once, in `SOURCES` order, before a veto
  (a top-level `if` that multiplies by 0: the farms' "no hands" rule). The build stops when a weight changed since the
  render, a term is there before the writer, a source gives two terms, a term stands twice, out of order or after the
  veto, a building has two weight blocks, or a pass after the writer changes a weight (checked at the end of finalize).
  A new weight term: add its source and prefix to `SOURCES` and call `weights.add(...)`; never insert text.
  Before this, the payback term stood after the veto on the 32 crop farms (fixed by the move). Tests
  `tests/test_construct_weight.py`.
- Still open: the other building passes (footprint, shutdown, employment cut, job room, tier lines, level scaling,
  great sites, co-payment prices, estate power) each still edit their own lines of the building text in turn inside
  one finalize. The target is that they hand their lines to one writer that renders each building block
  once; their strip code is dead weight since this change and goes with that step.
- `tests/test_render_snapshot.py`, `tests/test_construct_weight.py`, `tests/test_estate_copay.py::test_the_pass_writes_no_weight_it_hands_its_terms_over`.

## Sawmill Sites (2026-12-28, Jan, from a Steam comment; not tested in game)

The sawmill (+20 % lumber of its location) stands exactly where a lumber mill may stand: `[[worldbuilder.compat.replacements]]`
for `rural_buildings.txt` in `constructor.toml`, kept equal to `lumber_mill` by `tests/test_sawmill_sites.py`. Vanilla also
takes any farmland, where nothing makes lumber (856 owned locations in 1342), and leaves out the fur and wild game land
where the mod's lumber mill stands (309). An INJECT cannot do it: the engine drops a second `location_potential`. The AI hardly
fell for it: in the last three full games all but 8 of 1,393 sawmills went up beside a standing lumber building, those 8
where one had stood before; 2 to 4 a game stood on farmland and the like in 1837. 76 to 92 a game have lost their mill by
1837. Windmill and local smelters ask for their raw material and have no such gap.

## Population Report in the Console (2026-12-16, Jan: the pop data command never gives him the sums)

`run pp_pop.txt` in the console prints the world population and each super region (Europe, Asia,
Africa, America, Oceania) in millions, live, also in observer mode. Nothing is changed or stored.

- The console prints a run file's effect description before it executes it, so `pp_pop.txt` is
  only `custom_tooltip = PP_POP_<KEY>` lines. A custom_tooltip fills in numbers only for a real
  loc key; a raw string is printed as is ("Unknown loc key"), so the keys live in the mod, in a
  managed block at the end of `pp_debug_l_english.yml`: a running game reloads a changed text file
  but does not load a new one (seen 2026-12-16).
- The keys compute the numbers in the text: `sContinent('<key>').MakeScope.ScriptValue(
  'best_capital_for_colony')` (a vanilla script value, `value = population`, in thousands), divided by
  1000 and summed with `Divide_/Add_CFixedPoint`. Text only, so `ppc sync --yes --while-running`
  can deploy a change (hot reload); game data is refused while the game runs.
- No script can print into the console otherwise: `popdata` itself only prints "Detailed PopData
  written to game.log". An event popup does not show in observer mode (no country).
- `scripts/generate_population_report.py` writes the keys and `tools/console/pp_pop.txt`
  and copies the run file into the game's `run` folder.

## Grange on Employment (2026-12-17, Jan's design; replaces the Throughput Grange below; build and full suite pass, not tested in game)

Jan: "it needs to siphon food again ... the ratio between victuals produced and food siphoned is linear and never
changing ... income dependent on victuals price and province food storage", maximum level "very tightly controlled",
"very low amount of oscillation", no loop with other buildings. Study, simulation and build plan:
`pp_workspace/grange_employment_2026-12-17` (`sizes/`, `sim/`, `impl/`, `design.md`).

Why not establishment: the engine scales a building's `modifier` block by staffing and input fulfilment and its
`raw_modifier` by input fulfilment; establishment progress scales only method inputs and outputs. The food a Grange
takes is a modifier, so the throughput Grange of 2026-12-16 needed a script-sized location modifier next to it.

- **Building** (`blueprints/accepted/buildings/grange.yml`): no `startup_ramp_target`; `modifier` carries
  `local_monthly_food = -24`, so every staffed level takes 24 food and packs 0.6 victuals (40 food per victual, always).
  Loose Stores carries `no_upkeep = yes` (a method without an output makes the type an upkeep type, whose whole
  modifier block would follow the owner's upkeep slider). Surplus Sales output 4.35 (5.35 on 12-16).
- **Profit** per level = 0.6 x victuals + 4.35 x (1 + pay) - 0.08 labour - 5.63; zero at pay 0, victuals 2.30, labour
  1.2. The engine moves staffing 15 points a month by the sign of the profit at full staffing.
- **Pay**: location modifier `pp_grange_pay` (`local_province_food_sales_output_modifier`), sized by the Stored Food
  refresh (`scripted_effects/pp_grange_pay.txt`, called from `pp_tavern_throughput`; values in
  `script_values/pp_grange_pay.txt`): 0.3 gold per stored month above the line + 1.2 gold per stored month gained last
  month - 0.6 x (victuals price now - its 60-month mean, `pp_gr_vp`), at most +3 gold; below the floor the sales are
  gone (size -2). Set again only when it moved by more than a hundredth (`pp_gr_b`).
- **Line** 26 stored months, never above the store's capacity less a month; **floor** 18, a month below the line where
  the store is small. Dear victuals pack deeper: 2 months per gold (24.7 months at 2.97).
- **Tavern**: its controller stops `pp_grange_tavern_gap` = 3 months below the line (1 before).
- **Maximum level** (`grange_max_level`, generated by `worldbuilder/market_capacity.py`): the province's own food
  surplus (balance + the Granges' take, 24-month average), sampled every 24 months, five samples kept; the cap is the
  lowest of the average and the samples / 24, rounded up, at most 12 (location variable `pp_gr_cap` on the province
  capital, from the first sample on, two years into a game), never below the levels standing. Measured on three runs as
  "lowest of the last 10 years" on 5-year saves: 1.53 standing levels per needed one, 87 % of the spill taken (eating /
  120: 1.95 and 73 %). The four-yearly cull removes a Grange only where it lost its site.
- **AI build rule** (`pp_grange_build_open`): the store's 24-month average above the line, the averaged gain covers
  half a level, the standing levels 90 % staffed (`pp_gr_st`), none under construction.
- **Start**: `grange_at_start = true`; the planner places up to `start_maximum` (3) levels per province capital where
  the pool feeds itself by 25 % and its market lacks victuals (124 capitals, 148 levels). `Rules.cap` gives the planner
  that room; in game the cap reads the standing levels until the first sample.
- **Models**: `store_lever.py` (`grange_pay`, `grange_target`, `grange_dig`), `food_sim.SimRules.yard_profit`.
  Stored Food steps 25 and 26 stay (a store at the line shows them).
- **Removed**: `pp_grange_service`, `pp_grange_take`, the target chain (`pp_grange_target*`, `pp_gr_t`, `pp_gr_on`),
  `scripted_guis/pp_grange_target.txt`.
- Simulated on the stores of three runs (no market feedback, Tavern not simulated): months under 24 caused by the
  Grange 4 % (throughput controller 15-16 %), worst 12-month fall 0.75-1.6 months (1.25-2.35), 85-92 % of the spill
  packed, about 15 % fewer victuals.
- Tests: `tests/test_grange_pay.py`, `test_store_lever.py`, `test_food_sim.py`.
- Build fact found on the way: the finalize restores `pp_victuals_logistics.txt` from `artifacts/build/render_snapshot`
  when that file is on the snapshot's manifest, which undoes the worldbuilder stage's fresh copy. Its entry was removed
  by hand; `pp_fishing_capacity.txt`, `pp_forest_capacity.txt` and `pp_wb_building_caps.txt` are still on the manifest.

## Throughput Grange (replaced 2026-12-17 by the Grange on employment above; 2026-12-16, Jan's design; build and touched suites pass, not tested in game)

The Grange packs only food a province cannot use, steered by a controller like the Tavern, without hire-and-fire swings
(Jan: "this building is built as clever as the tavern, and consistently works to remove food that's too much ... it is
also working with establishment, so that we can have it stable").

- **Steps 25 and 26:** `stored_food.STEPS` = 26 (`CURVE_MONTHS` = 24). The two steps carry step 24's lines exactly,
  so the growth maximum and every other effect stay at 24 months. They are shown like every step ("Stored Food: 25
  months"). `pp_stored_food_months`, which the AI weights read, stays capped at 24 (`pp_stored_food_reading`).
- **Grange target** (`script_values/pp_grange_throughput.txt`): T = 49 - 10.4 x victuals price, clamped to 18..26.
  The price is a 24-month running mean (location variable `pp_gr_vp`, +100). T is 25.1 at the runs' median price 2.30
  and 18.1 at their 90th percentile 2.97. A country variable `pp_grange_target_months` (+100; scripted GUI
  `pp_grange_target`, no interface button yet) sets the target in months instead (12..26).
  - Capacity guard: effective target = min(T, store capacity in months - 1); it may fall below 18.
  - On the runs 16.12. 04:49 and 16.12. 15:10 the guard binds in 37.5 % of province-saves. With it, 24.7 % of
    province-saves sit above the effective target, against 13.4 % above T alone.
  - `pp_tavern_grange_line` reads the effective target, so the Tavern still stops a month below it.
- **Controller** (`scripted_effects/pp_grange_throughput.txt`): runs after the Tavern controller from the Stored Food
  refresh (`[stored_food] after_refresh`), with no pulse.
  - The Grange has `startup_ramp_target = 1`, and its establishment progress is its throughput. The speed line is
    `local_victuals_establishment_speed` (static modifier `pp_grange_service`).
  - Each month: step = half of (months above the target / 12 + the months the store really gained last month, from
    `pp_tav_store_chg`), in throughput of the levels there, at most 0.1 a month.
  - The location variable `pp_gr_t` (+100) copies the progress. Occupation resets it to 0, as the engine does.
  - The food taken is no longer `local_monthly_food` on the building, whose modifier follows staffing. It is the
    location modifier `pp_grange_take`, sized 24 x levels x throughput.
  - The effect also keeps the averages of the build rule, on the Tavern's month count.
- **Recipe:** no store lever on Surplus Sales any more (the `[stored_food.low/full]` lines are gone). Surplus Sales
  output 4.0 -> 5.35 (offset 3.83), so a working Grange earns +0.07 a level at the runs' lowest victuals price (0.944)
  with their dearest labour (2.72), and about +0.9 at the median.
  - A starving province packs no victuals and runs -0.36; its store is far below any target, so the controller has
    already run it down to no throughput.
  - Packing rungs: pottery 0.26 -> 0.12, furniture 0.12 -> 0.10, steel 0.104 -> 0.085.
  - The gate margin is 1.40 at every store.
- **AI rule** (`pp_grange_build_open`, `pp_grange_ai_weight`): a level may start only when all of these hold:
  - the 24-month averaged store (`pp_gr_mon_avg`) is above the effective target;
  - the averaged own gain (`pp_gr_bal_avg`, production + consumption, so a store held at its cap still shows its
    spill) covers half a level (12 food);
  - standing Granges run at 90 %+ throughput;
  - no level is under construction.

  The weight is 150 x the covered share, and a flat veto applies otherwise. There is no price and no date.
- Model: `store_lever.Design.grange_dig` is the target, and `food_sim.SimRules.yard_profit` pays only above it.
- Tests: `tests/test_grange_throughput.py` (script-eval of the target, the guard, the step law, the take, the build rule
  and the profit floor). `script_eval.py` reads `province ?=`, `var:`, `has_variable`, market prices and
  `any_buildings_in_location`.
- Measurements: `pp_workspace/grange_controller_2026-12-16` (`measure.py`, `capacity_bind.py`).

## Farm Upgrades Need Hands (2026-12-16, Jan; build and touched suites pass, not tested in game)

Why: in run 5587f7ce Venice held 3,474 model farm levels in 1832 (7.6 M peasant places, 1.7 M workers, 6.0 M people in
the country); world-wide model farms stood 49 % empty, the lower tiers 17-24 %. Simontornya 1822: 4.7k peasants, none
idle, 35 model farm levels queued while the old wheat farm stood. The engine's worker check (1,000 idle peasants and
laborers) is skipped whole while an `obsolete` predecessor of the type stands in the location, so during an upgrade the
AI can stack levels of the new tier; the farm weight's "no hands" veto had the same exemption; queued orders are never
re-checked.

Rule (Jan: an upgrade moves the line's workers into the new tier; once the new tier holds them all, the next one makes
no sense, one at most): `crop_farms.py` writes `script_values/pp_crop_farm_staffing.txt`, location-scope
`pp_cf_spare_<tier 1-3 building>` = subsistence peasants + `building_employed_amount` of every tier of the crop line -
this tier's `building_employment_size_amount` - its `building_levels_under_construction` x the tier's employment size
(thousands). Every tier above the first: veto (x0, -10000, after the finalize terms) at `pp_cf_spare <= 0`, and the
upgrade weight (+200) only at `> 0` (was: 250 subsistence peasants). The first tier keeps the plain no-hands rule. Replay
on the run's 1822 save: 388 of Venice's 425 upper-tier farm buildings and 98 of its 140 queued levels on them fall under
the veto; Sremska Mitrovica (41.7k idle) passes. Orders already queued in a running game are still built. The veto is
-10000 on the engine's scale (score / 2^30; farm candidates median 42, 90th percentile 196, starving provinces up to
1e8, where it does not hold). `tests/test_crop_farms.py::test_upper_tiers_stop_where_the_line_has_no_hands`.

## Standing Military Orders (2026-12-19)

Jan: sending a fleet back to a patrol meant ticking every sea zone again. The engine's objective group (an order: its
areas and its units) outlives its units, and vanilla's objective window has the list of them commented out. The mod's
`military_objective_groups.gui` lists the orders under each objective type (click: assign the selected units / take
them off; right-click: open the order; cross: delete; hover lights the areas on the map) and
`military_objective_group.gui` lists the fleets in the editor of a navy objective. GUI only, no script (no effect
sets an objective). Both are ports (`port_objective_groups`, `port_objective_group` in `tools/port_vanilla_gui.py`);
`tests/test_objective_orders_gui.py`. Tested in game on 1.4.10. Testing from an observer game needs `tag X` then one
`observe` then `tag X` again; the first days after such a takeover wipe the AI's own orders once.

Railroad price (2026-12-19, Jan): unit price 300 (vanilla 100); gravel, paved and modern stay vanilla's 10 / 25 / 50. Run b8ebac16 at
vanilla prices: 9,545 road segments in 1837 (5,774 before), all crown orders; 928 railroad segments from about 1812,
11 % of crown construction gold 1742-1837, built by states of 1-8 locations too. Not tested in game.

Manufactured goods without the guard rail (2026-12-19, Jan: fine cloth, jewelry and the other crafts were cut to a few
percent of their basket share while their guilds stood idle): the sizing's guard rail (no good's 1602 market demand may
rise more than 25 % over the reference run) now applies to raw goods only; goods of category `manufactured` take their
full basket share (`pp_workspace/demand_overhaul/sim/size_v2.py`, table `v2/`; lacquerware and porcelain keep their
rows, coffee its hand-set row). `pops_pay` 0.81 -> 0.73, sized so six in ten noble, clergy and burgher estates keep a
surplus in 1602 and 1752 even when every manufactured good is delivered at no less than its default price. Pop demand
in the simulator (run de4fb062's people and estates), units a month 1342 / 1602 / 1837: fine cloth 26 / 640 / 1,372
(1 / 30 / 65 before), jewelry 3 / 114 / 639, furniture 7 / 386 / 932, books 4 / 263 / 958, tools 26 / 95 / 211, beer
x2, paper x3, weaponry x3.4; cloth -20 %, glass -60 %, pottery and leather -20 %. Fine cloth, jewelry and furniture
demand runs 2-9 times the reference run's production from 1402 on: the supply has to be built. Start market stock
regenerated, not recalibrated. Not tested in game.

## Start Crafts: town crafts sized to demand, placed by historic accent (2026-12-19, Jan; not tested in game)

`[worldbuilder.start.crafts]` in `constructor.toml`, `worldbuilder/start_crafts.py`, run by the World Builder start
stage right after `set_start_levels`. The start levels of 17 town craft buildings (cloth, fine cloth, dyes, tools,
weapon, jewelry, furniture, glass, paper guilds, scriptorium, brewery, winery, distillers, tannery, pottery, mason,
naval supplies) are ours: every level vanilla's town presets and setup rows give them is replaced (vanilla: 80 regional
presets hand every town of a region the same guilds; 1,193 of 1,244 Fine Cloth Guild levels came from them).
- Per building and zone (macro region): levels = max(min_share x demand, supply x demand - what other buildings make)
  / output per level. `centre_share` of them stands in the researched centres of the zone (weight 1..5, points =
  weight squared, at most `centre_max` levels), the rest goes thinly over the zone's other towns by their region's
  demand x craft intensity x population (`generic_max` per rank). So centres make more than their region wants and
  ordinary towns less.
- Tables: `config/start_craft_demand.csv` (region, good: pop demand, other demand, other supply;
  `tools/start_craft_demand.py <run> <year> <table json> <craft buildings> <out>` runs the pop demand simulator of
  `pp_workspace/demand_overhaul/sim` on a start save's people and adds that save's building, construction, unit and
  slider demand; rerun it after a pop demand change), `config/start_craft_centres.csv` (1,831 rows) and
  `config/start_craft_regions.csv` (0..3 per region), both from six Opus research passes
  (`pp_workspace/start_crafts/research`, notes per group).
- Knobs: `supply` (1.2: start supply over start demand), `centre_share`, `min_share`, `output`, per building or for all.
- A level stands only where the owner holds the advance, the building's rank and placement rules pass and its cap
  allows; later trims are reported in `start_craft_trimmed.csv` (that file compares against the end of the stage, so
  buildings the start planner adds to afterwards, tools guilds and masons, show more than placed). Reports:
  `artifacts/data/worldbuilder/food_simulation/start_craft_levels.csv`, `start_craft_summary.csv`.
- First table: 14,240 -> 7,027 levels; fine cloth 1,239 -> 168 (Florence, Ghent, Lucca 8; Bruges, Brussels, Ypres,
  Venice, Granada 5), jewelry 482 -> 153, furniture 494 -> 59, brewery 1,056 -> 473, tools 1,321 -> 619, cloth 1,181
  -> 1,010, scriptorium 577 -> 796.
- Not redone: `config/start_job_fill.csv`, `start_market_goods.csv` and the start market stock calibration (they need a
  new game's saves). Unfilled job places give idle burghers room, so the start has less room for idle burghers.

## Slider Demand: Proximity Sources, Local Prices (2026-12-18, contributed by Vandalusi)

- **Where:** each slider's goods gold is split over the country's proximity sources (`modifier:local_proximity_source` >
  0), share = strength / the country's total, each into its own market; no source: the capital. A state spends where its
  administration sits. Every source buys the country's own baskets (the court's by the capital's sub-continent).
- The sources are kept on the country (`pp_sd_sources`, `pp_sd_weights`): looked up monthly for players (in the pass),
  yearly for the AI (`yearly_country_pulse`), on `on_capital_moved`, and at once when a listed source changed hands, so
  no share goes to a market the country left. The shares divide by the sum over the list itself.
- **Cost:** a country whose only source is its capital (nearly all) keeps no list and buys straight in the capital's
  market; the court basket is looked up with the sources, the fixed goods share is written as a number.
  Measured per century (ten-year headless games from 1342, 1437, 1537, 1637, 1737, 1832 saves): 1.3 ms a month less to
  1.3 ms more than the pass on 0.11 before, at most 0.016 s a game year; without the short way 0.03-0.05 s a game year.
- **Prices:** the pass divides each market's basket gold by the basket's price there (`pp_sd_price_<basket>`: market price /
  default price x share, summed; exactly 1 at default prices, 0.28-1.43 in the 101 saves of a full game). The gold spent
  stays, dear goods sell fewer units and cheap ones more. The market's demand (`pp_sd_<basket>`) is in goods at base
  prices, which the run report reads, so its goods can be worth more than the gold paid.
- **No jumps (2026-12-31, Jan: "i dont mind delay, but i hate jitter"):** each market closes a twelfth of the gap between
  its demand and what the countries ask for a month (`smoothing_months` in `config/slider_demand.toml`); only the first
  month of a game starts at the full figure, and what nobody buys any more fades out. The pass gathers the month's gold in
  `pp_sd_in_<basket>` and removes it, `pp_sd_<basket>` stays from month to month. Why: basket prices move about 1 % a
  month, but the AI moves its sliders by whole steps (a court bill of 189 gold became 1,218 in a month) and a second
  source takes up to half a country's demand to another market at once.
  Measured over 18 months from an 1832 save, one game each: demand that goes up and down again 7.9 % of all slider demand
  a month on 0.11 before this, 8.0 % with local prices, 0.9 % smoothed; largest step of one market 1,009 / 2,360 / 219
  gold at base prices. A change is done by two thirds after a year, by nearly nine tenths after two.
- Units bought per gold, measured in that game (1337-1836, headless), 0.11 = 1: 1.13 in 1338, 1.52 in 1602, 2.12 in
  1836, all of it from the prices.
- A good without a price in a market counts at its default price (`market_price` gives that; seen in one market of a
  full game), so a basket's price never falls to 0 and needs no floor.
- **Tooltip (2026-12-31):** the goods figure on the three cards names the markets. One market: in the text, with its price
  level against default prices; several: a table (share, gold, price level), largest share first; below it the units
  bought, summed over the markets. `slider_demand_view.py` writes `pp_slider_demand_player_view` (played countries only,
  the end of `pp_slider_demand_country`), which keeps all of it on the country (`pp_sdv_*`); the interface
  (`tools/port_vanilla_gui.py`) reads plain figures, no script value.
- "Failed parsing localized text" for `[..._maintenance|e]` in a headless game's error log is not a wrong concept: that
  game reads the interface before the concepts (about 290-300 such lines, mostly vanilla's own files); with a window: none.
