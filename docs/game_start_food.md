# Starting buildings, food and victuals logistics

The constructor generates starting buildings and population conversions during
`uv run ppc worldbuilder apply` and `uv run ppc build`. No monthly placement
script or savegame correction is required. Start a new campaign after rebuilding.

## Inputs and order

`worldbuilder/start_simulation.py` reads merged building definitions, accepted
blueprints, script values, ranks, native river modifiers, World Builder attributes
and navigation states. It uses the development that the constructor actually
writes, not the separate World Builder fitting target. Food transfer, employment,
food consumption, footprints and the subsistence define come from game data.

The engine changes the world between the setup files and the first tick, and the
budget models that state rather than the files:

- **Setup promotion.** The vanilla pops file is almost all peasants; at tick 0
  the game promotes millions of them into nobles, clergy, burghers, laborers and
  soldiers (nobles eat 20 food per 1,000, peasants 1). Per location the promoted
  amount is `const + per 1,000 pops x pop + per development point x development`
  (`[worldbuilder.start.engine_promotion_linear]`, fitted on the day-0 save
  `nb.eu5`); the per-1,000 shares in `[worldbuilder.start.engine_promotion]` are
  the fallback (megalopolis). The laborers follow the RGO's desired workers, not
  the population: the old per-1,000 share (107 per 1,000) gave a 300k Chinese
  location 32k laborers where the engine makes about 10k, i.e. ~200k too many
  non-farming mouths in the dense provinces. `ppc worldbuilder food-check`
  refits both. Worker conversions the planner writes into `06_pops.txt` count
  only where they exceed the promotion.
- **RGO hiring.** The location's RGO employs `[worldbuilder.start.rgo_workers_k]`
  thousand peasants who leave subsistence agriculture.
- **Province pools are per province and owner** in the engine, which is what
  the budget groups.

1. Expand vanilla town presets and include explicit setup buildings, including
   foreign-owned religious buildings. Preserve their ownership and other setup
   metadata. Add the World Builder's initial improvement buildings.
2. Reduce existing levels until every evaluated location cap is satisfied.
   Re-evaluate shared capacity after each placement. Unknown cap or gate syntax
   stops generation instead of silently granting space.
3. Reserve available workers for existing buildings. Place configured resource
   processors and appropriate farms where their live gates, caps, available
   workers and land permit them. Fruit and wool RGOs get an orchard or sheep
   farm; every other farmable location (farmable RGO or farmland) spreads its
   farm levels over the crop farms (see *Crop farms at game start*). Then up to
   two fishing and two forest village levels per location, only in pools below
   the food target (see *Food buildings obey the balance*).
4. Per market (the nearest starting market centre within the region), run the
   food chain v2 (see *Placement v2*): Cookshops where the market's raw goods
   allow, Taverns sized to each deficit pool's remaining need at its province
   capital, Victualling Yards in surplus pools (well-connected first) until the
   market's victuals cover the Taverns, and further Cookshops where the market
   cannot. Every city and megalopolis that is the province capital of a pool below
   the food target additionally receives at least one Tavern (not in a province
   with a Victualling Yard). Only the permitted share of local
   peasants becomes laborers, preserving culture, religion and total population.
   Nobles are never fabricated for Taverns or Yards: the engine's setup promotion
   supplies them.
5. Per market, place lumber, masonry and tools producers where the market's
   supply falls short of the construction it will need (see *Construction
   materials*).
6. Audit all placed building levels, export the budget, run the validator
   (see *Validator*) and write the reports.

## Crop farms at game start

The farming village is split into eight crop farms (`wheat_farm`, `rice_farm`,
`millet_farm`, `maize_farm`, `legume_farm`, `potato_farm`, `olive_farm`,
`cattle_farm`). A crop location keeps the farm-level budget the single farming
village had (`max_farm_levels_per_location`, 6). `Simulation` spreads it with
`worldbuilder/crop_allocation.py` (`[worldbuilder.start.crops]`):

- only goods **available** there count: every crop only in its native
  sub-continents or regions (the rule of the crop-farm advances; since
  2026-12-23 for all eight, before that wheat and millet farms started in
  Mexico), and only goods whose tier-0 farm passes its live cap
  (rank, `location_potential`, `allow`, `max_levels`) right now;
- livestock takes `round(g x levels)`, `g` the location's grazing share,
  clipped to `livestock_share_min..max`; the crops share the rest by their World
  Builder output rows, the RGO crop with a bonus;
- before the mix, land whose raw material is a farm good gets the raw
  material's own farm levels (`rgo_buildings.place_own_farms`, 2026-12-23);
- the levels are then placed farm by farm (the raw material's own farm first,
  then most planned levels first), one level
  at a time through the ordinary checks (cap, workers, shared land, pops within
  capacity). Levels a farm refuses go to the RGO crop's farm, else to the
  heaviest other candidate, livestock last and at most one level beyond its
  planned share (a herd level takes 2 land against 5, so it would otherwise soak
  up every refused level); what no farm takes is not placed (rejection
  `crop farms: no room`). Placing stops once no peasant is left to staff a
  level. A location never gets more than the budget.

`start_placement.json` reports `crop_levels_total`, `crop_levels_by_good` and a
`crops` block (planned and placed levels, levels per farm, livestock share);
`start_placement.csv` has the planned/placed levels and one `<farm>_levels`
column per farm; `artifacts/data/worldbuilder/crop_allocation.csv` lists per
crop location and good the availability, weight, planned and placed levels.

## Food model v2

`worldbuilder/start_food_model_v2.py`, `[worldbuilder.start.food_model]`. Fitted
on the day-0 save of a fresh campaign (`nb.eu5`, 1337.4.1, 4,018 province/owner
pools; production = `base_food_consumption + cached_structural_food_change`):

- **Subsistence** = define `NLocation.SUBSISTENCE_AGRICULTURE` (1.5 in the fit below; 1.30 now) x (1 + the
  location's static `local_monthly_food_modifier` stack) x `yield_rank` x
  `yield_climate` (no factors since 2026-12-04: see *Reconciled with the game* below), per 1,000 jobless **peasants
  and slaves**. The stack is read
  from the files the game uses (rank, climate/vegetation/topography classes,
  the setup's fertility/soil/coast/lake/river modifiers); in the mod it nets to
  zero almost everywhere, because the World Builder class rows cancel the vanilla
  values and the rank injects cancel vanilla's. Jobless **laborers produce
  nothing** (fitted coefficient -0.03): the ~40 M setup laborers eat without
  farming. Pops in jobs (buildings, the RGO) do not farm.
- **Overpopulation** (the mod's `overpopulation` modifier, scaled by
  pop / capacity - 1) adds `local_peasants_food_consumption +0.5` per unit
  (fitted -0.47..-0.51). `base_food_consumption` leaves it out; the structural
  change carries it. This, not the land, is what made deserts and very-low-
  fertility land look barren in the pre-plague analysis (desert 0.24 food per
  jobless worker before the term, 1.39 after).
- **Building food** per staffed level: `local_monthly_food` (scaled by the
  stack) plus the Province Food good of the Provisioning method (farms, fishing
  and forest villages, orchards). Cookshops (and Public Kitchens) serve every
  dish as Province Food since 2026-09-25 (`cookshop_serve_share` 1, no Preserve
  recipes) plus `cookshop_drink_food` (12, an estimate: about 0.4 of the 0.67
  victuals the old drink and packing slots made per level on `nb.eu5`, x30) from
  the drink slot, on top of their flat `local_monthly_food`. Taverns add +60,
  Victualling Yards -60 per staffed level.
- **Day 0**: `day0_production` is production less the consumption modifiers, as the save's base + structural change
  (2026-12-04; Provisioning has run from the first day since the store lever made it one always-on method).

Peasants eat their rate times (1 + the owner's country-wide peasant food modifier at
the start): the country base value plus the first-age give-backs its starting
technology group holds (`start_placement.country_peasant_food`; Early food set 2,
2026-12-04: +25 %, groups 9 / 8 / 7 / below +10 / +15 / +20 / +25 %; Start food set 3, same day: +35 % for a few
hours, back to +25 % that night, and `meritocracy_advance` gives 5 % back too, see "Start food set 3" below). The
settled budget adds the peasant food advances the AI researched by 1342 in both reference runs (third round,
`config/start_food_ai_advances.csv`). Unowned land carries none of it.

Per pool the budget reports `demand` (pops' food plus overpopulation), `R` =
(subsistence + building food) / demand without trade, `structural_balance`,
`food_capacity` and `capacity_months`.

| Fit on `nb.eu5` | R² per pool | aggregate |
| --- | ---: | ---: |
| v2 formula on the save's own pops, jobs and running methods (configured yields) | 0.989 | +0.9 % (437.0k vs 433.2k) |
| same, plain define 1.5 and overpopulation only | 0.985 | -1.7 % |
| the plan that produced `nb.eu5`, day-0 methods, linear promotion | 0.971 | +1.5 % (439.6k) |
| the same plan, per-1,000 promotion | 0.982 | -1.9 % |
| old model (v1) on that plan | 0.936 | +28.6 % (556.9k) |

Demand of the plan against the engine: R² 0.995 (linear promotion; 0.987
before). The model now finds 2,847 pools short on day 0 against the engine's
2,687 (v1: 680).

Yield factors (food per 1,000 jobless worker = 1.5 x rank x climate): rural
1.56, town 1.53, city 1.46, megalopolis 1.39; climates with at least 500k
jobless workers range from arctic 0.43, highland monsoon 0.64, cold semi-arid 0.84,
continental monsoon 0.89 to subtropical monsoon 1.08 (the cold ones carry the
April winter consumption of the reference save). The province food capacity is
fitted as 32 per development point + 3.65 per 1,000 pops + 100 per location +
rank (town 521, city 815, megalopolis 1,241), R² 0.968; buildings add their
`local_food_capacity` (a Granary level 300).

### Reconciled with the game (2026-12-04, Jan)

Jan: "your initial game calculations are off ... They need to be adjusted until you get the numbers right." The model
was compared term by term with the first save of run bb34ce62 (zero-RGO build, 1342.4.1;
`pp_workspace/demand_study/start_food_reconciliation.md`). The model had the world balanced; the game made about 28 %
more food than it ate. Two of the save's numbers are not what they look like: `base_food_consumption` is pops x
rates with no modifier at all, and `base + cached_structural_food_change` is production less every consumption
modifier, not production. The yield factors fitted on `nb.eu5` against it had absorbed the modifiers.

What the budget (`start_simulation.budgets`, `start_food_terms.py`) counts now, every term read from the mod's files:

- **Subsistence** = the define per 1,000 jobless peasants and slaves x (1 + the static food modifier stack); no
  `yield_rank` / `yield_climate` (removed from `constructor.toml`; the save shows the flat define, Delhi's all-slave
  provinces close to 0.05 %).
- **Consumption modifiers of the first day**, per location on the base rate of each pop type: overpopulation and the
  free-land modifiers (`abundant_free_land`, `available_free_land`; foraging too) scaled on the engine capacity =
  arable land + everyone but the subsistence peasants (`pp_subsistence_land`); the RGO bonus statics
  (`pp_rgo_bonus_<raw material>`); literate peasants (the pop type's `literacy_impact` line x the start literacy: the
  country base value and the general first-age advances the starting technology group holds, read from
  `zz_pp_start_technology.txt` / `zz_pp_literacy_sources.txt`); serfdom's slave line at the setup's
  `serfdom_vs_free_subjects` (country block or its templates); the staffed buildings' own pop food lines (Cookshops,
  monasteries ...). Settled, also the `prosperity` static's lines at the prosperity a fed pool keeps (the validator's
  fitted dynamics at the pool's store: about 0.48 at 24 months; the game starts at 0, was 0.14 in 1342 and 0.40-0.46
  from about 1360).
- **Province Food x the store curve** (`[stored_food.curve]` through `food_sim.SimRules`): Provisioning and the
  Taverns' Serve Victuals at the pool's store (day 0: the start store after the start store cut; settled: the full
  store up to 24 months). The game's average factor in 1342 was 0.76.
- **Every standing Tavern runs** (the engine staffs its 0.001 nobles), limited by its market's victuals: supply (idle
  peasants' common good, producers, the packers' surplus) over what the Taverns want (other buyers such as the lumber
  mills buy only in a glut). Before only levels with planned victuals counted (284 of 2,206).
- **Settled class mix** (`budget_pops`, `job_room.SettledRoom`): laborers and burghers at flat room / (1 + k) +
  (jobs + k x the staffed workers) / (1 + k) (the rule's resting point; flat room = rank, and on normal RGOs the
  `rgo_level` room x the RGO level from `config/start_laborers.csv`; the Zero RGO experiment's tiny_rgo mode drops the
  RGO room); the rest are peasants; settled, only slaves and laborers work the RGO (slaves first). Checked on the
  save with the game's own jobs and workers: laborers 13.6 M against 14.2 M, burghers 1.94 M against 1.80 M (the game
  filled about two thirds of the laborer jobs and a quarter of the burgher jobs, which no offline rule gives; the
  model staffs what it places, so on the zero-RGO line it would count more laborers than the game keeps). On 0.11
  the settled mix is 45.6 M laborers (the 0.11 game had 45.4 M a month in), more than the day-0 35.2 M.

The planner reads the settled budget (`provinces.csv`); `provinces_day0.csv` holds the day-0 mix. The report's
`food_model` block lists every term, `versus_game` the comparison.

**The game as reference.** `tools/start_food_reference.py --save <save>` rebuilds the game's budget term by term
(`worldbuilder/start_food_reference.py`) into `config/start_food_reference.csv` (from bb34ce62's 1342 save; the save is
not committed); each build writes `artifacts/data/worldbuilder/food_simulation/start_food_vs_game.csv`, and
`tests/test_start_food_reference.py` holds the model to it: subsistence per jobless worker, the modifiers per unit of
base consumption, and the balance at the game's share of jobless workers. On 0.11 the class rows are indicative only
(normal RGOs keep their laborers).

Result on 0.11 (2026-12-04; balance in % of consumption, game without its harvest roll and prosperity):

| | before | day 0 | settled (with prosperity / without) | game rebuilt | game structural |
| --- | ---: | ---: | ---: | ---: | ---: |
| World | +1.1 | +8.5 | -2.6 / +5.9 | +17.7 | +26.2 |

Per region, settled model at the game's share of jobless workers minus the game's rebuilt balance (points of base
consumption): W Europe +0.8, E Europe -12.3, MENA +0.1, South Asia +5.6, East Asia +3.2, SE Asia +2.0, Other -9.8,
world +1.6. The rest of the gap to the game is the class mix of the RGO mode (on 0.11 about 38 M fewer jobless
workers than the zero-RGO game) and the game's Taverns (13.1k Province Food in 1342 against 4.6k in the model: the
game's Taverns also draw the start market stock of victuals, which no steady state holds).

**Unexplained (first round).** The game ate about 7.8 % of its base consumption less than its files added up to
(12.7 % in 1347). The second round below found it: the start privileges, every societal value's Province Food line
and winter. With them the 1342 rebuild closes within -1.1 % world-wide.

### Second round (2026-12-04, evening)

`pp_workspace/demand_study/start_food_residual.md` found the terms neither the model nor the rebuild had. All are read
from the mod's and the game's files (new stage inputs: `estate_privileges`, `laws`, `government_reforms` and the
advance files of `cli.START_HOLDINGS_ADVANCE_FILES`; `start_market_stock.py` and its table stay out on purpose, so a
recalibration reaches the budget at the next stage run):

- **Start privileges, law policies, reforms, government type** (`start_food_terms.country_food`, term `privileges`):
  the `global_<pop>_food_consumption` lines of each setup country's objects (`start_technology.country_blocks`, includes
  expanded). Found: `partial_yield` 863 countries, `noble_serfdom_rights` 531 (each -0.1 peasants and laborers),
  `tribe` government 706 (-0.25 nobles), `dop_favor_the_nobles` 299 (+0.1 nobles), the clergy, burgher and commoner
  policies. Reform lines are script values that are 0 in the mod; the setup gives no country a religion, so the folk
  religions' -0.1 is not counted.
- **Province Food output** (`food_output_modifier` per pool): every societal value's `global_local_food_output_modifier`
  at the setup position (left at -value / 100, right at value / 100) plus the objects' lines, added to the store step
  for Provisioning and Taverns (the validator too).
- **Advances held** (`start_technology.start_holdings`): a ladder advance is held at the start when its level is at most
  the group, one parent is held and every institution its `allow` names is embraced; the game embraces the institutions
  present in the country's capital (`08_institutions.txt`). Checked on the month-1 save: `meritocracy_advance` 59 of 59
  land countries, `efficient_logistics` 6 of 6, `windmills_advance` 610 of 636 (the rest are countries the game creates
  that the setup does not list). The country peasant modifier and the start literacy use it.
- **Winter** (term `winter`): the `winter_<level>` statics (with the mod's injects) at the climate's level, as a yearly
  average: `winter_months` / 12 x `winter_scale` of `[worldbuilder.start.food_sim]` (3 months, scale 1). The season
  length is not in the game files: this is an assumption to fit later on two saves of different months (the save
  engine's `location_state.winter` now carries the level per location; March 1342: 3,151 locations severe, 700 normal;
  May 1337: 2,013 mild, 80 normal). The report lists it under `food_model.winter_assumption`.
- **Day-0 store**: the full store (the start store cut runs 32 days in); settled the same.
- **Taverns on the start stock** (day 0): the market's victuals in the first month are the engine's own stock
  (`existing_months` x supply) plus what `start_market_stock.plan` injects for victuals (its row of
  `start_market_stock.csv`, the ceiling from the centre's development). The day-0 budget counts the Taverns at full
  buying where that covers them; the validator keeps a stock per market, the Taverns buy from it beyond the month's
  supply and a surplus refills it up to the ceiling (`market_stock_empty_month` per pool, `markets_stock_empty_by_month`
  in the summary: 102 of 126 markets with Taverns run out within 2 months, 13 within 5; the month-1 save had 3,077 left
  against a net draw of about 1,200 a month). The settled budget keeps the Taverns at the market's own victuals.
- The tribal share's flat food is its own column (`tribal_food`; `flat_food` no longer holds it).
- **Rebuild** (`start_food_reference.rebuild`): privileges and policies from the save's `country_government` table,
  government type and reforms from the setup, every societal value's output from `country_ai`, winter from
  `location_state.winter`, pools without a food record left out. Two references: `config/start_food_reference.csv`
  (1342, settled) and `config/start_food_reference_day0.csv` (run 14f33d06's month-1 save, `--day0`; usable per term,
  not for the balance: the laborer trim ran on its own date).

Result on 0.11 (balance at prosperity 0, without harvest and winter, % of base consumption; "at mix" = settled model at
the game's share of jobless workers minus the game's rebuilt 1342 balance; day-0 terms model minus the month-1 save):

| region | day 0 | settled | game 1342 | at mix - game (first round) | at mix - game | privileges day 0 | Taverns day 0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| W Europe | +13.0 | +5.9 | +26.8 | +0.8 | -5.0 | +0.4 | +10.8 |
| E Europe | +25.9 | +5.6 | +46.2 | -12.3 | -20.8 | +0.7 | +19.4 |
| MENA | +21.8 | -0.5 | +25.1 | +0.1 | -4.5 | +0.4 | +18.9 |
| South Asia | +30.6 | +29.1 | +31.4 | +5.6 | +0.2 | 0.0 | +2.5 |
| East Asia | +11.1 | +7.2 | +25.3 | +3.2 | -5.7 | +6.7 | +4.5 |
| SE Asia | +16.3 | +8.4 | +23.6 | +2.0 | -3.7 | +0.2 | +9.0 |
| Other | +31.4 | -4.6 | +28.7 | -9.8 | -17.2 | +0.6 | +12.8 |
| World | +19.4 | +11.0 | +28.5 | +1.6 | -5.4 | +2.4 | +8.2 |

The game's 1342 balance rose by about 10 points (privileges -8.9, Province Food lines), the model's settled balance by
about 5; the first round's small "at mix" numbers had both sides without the privileges. What is left:

- **Privileges adopted after the start**: the game holds -8.9 % in 1342 against the model's -4.8 (`noble_serfdom_rights`
  498 countries in May 1337, 788 in 1342); China (83 M people) enacts it on 1337.5.1, which is East Asia's +6.7 on
  day 0. No file says which privileges the AI takes.
- **Taverns**: in 1342 the rebuild counts E Europe's and Other's Taverns at 10.8 / 15.9 % of base against the model's
  1.1 / 1.1 (the residual study found the rebuild overstates Tavern pools by about 10 points). On day 0 the model's
  Taverns make 20.6 food a level; the month-1 save's market bought 1,372 victuals for 1,837 levels (about 18 a level at
  the full store), while the rebuild, which counts staffing from `employed` (0.69 k nobles for 1,837 levels), gives 8.8.
  The two readings of the save disagree; the model follows the market's purchases.
- **Class mix**: 0.11 keeps the RGO laborers (44.6 M settled against the zero-RGO game's 14.2 M), so the jobless share
  is 0.59 of base against 0.68; the "at mix" column corrects for it. Flat building food runs about 3 points above the
  game (0.11 places other start buildings than the zero-RGO build the saves come from).
- **Day-0 country modifier and Provisioning** run 1-2.5 points below the save, because the save's pops are after the
  laborer trim (more peasants per unit of base).

What the planner places (start script, same target): Taverns 2,390 -> 2,240 levels (382k -> 358k gold), Cookshops
2,734 -> 2,479 (274k -> 249k), Purveyor's Stores 97 -> 111, Granaries 3,179 -> 3,043; food service 2.10 M -> 1.99 M gold,
farms and other staple buildings 33,505 -> 33,029 levels (4.33 M -> 4.27 M gold; deficit farm levels 11,433 -> 10,735).
Validator: food pools losing >= 25 % 12 -> 7, starving pools 605 -> 446, world population +3.6 % -> +4.0 %.

### Start food set 3 (2026-12-04, Jan)

The mod's numbers moved after both reference saves (AGENTS.md "Start food set 3"): base value +35 %, meritocracy -5 %,
the four age advances -8 % each, `available_free_land` peasant food -0.05 (abundant -0.3 stays), and no victuals in
the start market stock (`[start_market_stock] not_goods`). The budget reads all of it from the same files; the Taverns
on day 0 buy only from the engine's own stock (`victuals_stock_rule` `inject` false). Result on 0.11, before -> after:
settled at the game's mix minus the game world -5.4 -> -9.6 (W Europe -5.0 -> -8.5, E Europe -20.8 -> -26.5, MENA -4.5
-> -9.1, South Asia +0.2 -> -5.5, East Asia -5.7 -> -8.9, SE Asia -3.7 -> -6.0, Other -17.2 -> -22.3; the game side is
still the old numbers' game); the day-0 country modifier against the month-1 save -1.1 -> +4.5 world (the save ate at
+25 %). Planner: Taverns 2,240 -> 2,616, Cookshops 2,479 -> 3,328, Purveyor's Stores 111 -> 65, Granaries 3,043 ->
3,298; farms and other staple buildings 33,029 -> 35,689 levels. Validator: food pools losing >= 25 % 7 -> 12, world
population +3.95 % -> +3.53 %. The comparison tests move the game side by the model's own before / after change
(`tests/test_start_food_reference.py`, `SET3_*`) until the references are rebuilt from a set-3 build.

### Third round (2026-12-04 night, Jan: "fix the simulation so that you get it actually right")

The term-by-term closure for Europe (`pp_workspace/demand_study/start_food_europe_gap.md`) named what the model left
out; this round takes it from the game's own saves (`tools/start_food_game_rates.py`, runs bb34ce62 and 14f33d06):

- **Taverns run as far as they are staffed.** `tavern_staffed_share_settled` 0.27 (1342: W Europe 0.29, E Europe 0.28,
  world 0.27) and `tavern_staffed_share_day0` 0.38 (month 1, with the start victuals stock the mod no longer gives, so an
  upper bound) in `[worldbuilder.start.food_model]`; the staffed levels serve, limited by the victuals their market makes
  (day 0 plus the engine's own two months). The victuals limit stays in the settled budget too: in 1342 E Europe made 28
  victuals a month and bought 54-56 (MENA 38-40 / 42-48, Other 26-27 / 40-45), the rest came from the start stock and
  trade, and that stock is gone. Without the limit the model matched the game's Tavern term (W 5.5 / 5.3, E 12.1 / 10.8
  points of base) but put Taverns where no victuals are made, and the validator lost 173 pools.
- **Privileges the AI enacts.** `noble_serfdom_rights` and `partial_yield` have empty `potential` and `allow`, so every
  country can enact them at once; whether the AI does is its choice, the same in both runs for the large countries
  (Castile, England, Naples, Bohemia, China yes; France, the Mamluks, the Hafsids, Majapahit no). Rule: the settled budget
  counts every food privilege or policy the AI enacted in both runs (`config/start_food_ai_adoptions.csv`: 231 + 70
  privileges, 85 policies), the day-0 budget those of the first month (China's of 1337.5.1); a new policy replaces its
  law's setup policy (`start_food_terms.ai_adoptions`).
- **Jobs the game does not fill.** Buildings without food fill the share of their jobs the game filled
  (`config/start_job_fill.csv`, day 0 / settled: market villages 0.45 / 0.21, masons 0.09 / 0.10, sand pits 0.39 / 0.03,
  breweries 0.36 / 0.00); the rest are jobless and farm. The same workers feed the job room's settled class size.
- **The store five years in.** The settled budget reads the store curve at the store the validator's own rule reaches
  60 months in (`settled_refill_months`): the start store cut to 8 months for gaining pools, then the monthly refill.
  Result by region: W Europe 18.5 (game 18.7-20.5), E Europe 16.5 (17.0-17.9), MENA 17.1 (16.3-17.4), South Asia 17.5
  (16.5-17.5); East Asia 15.9 against 21.0-21.6 (the model gives it less surplus).
- **Advances and literacy.** The settled country peasant modifier adds the peasant food advances held in both 1342
  saves; both budgets read the peasants' start literacy from the month-1 save (`config/start_peasant_literacy.csv`).
- Not done: the Cookshops and Granges the AI builds in the first five years (validator only, W +0.8, E +1.2 points), and
  the province-level pattern of the game's residual (flat food 1.1-1.45 x, Provisioning 0.45-0.75 x its rebuilt value).

Same night (Jan): base value back to +25 %, the age advances to 5 / 5 / 6 / 6 %, `food_target_ratio` 1.0 again.

Model against the game on 0.11, before (set 3, ratio 0.85) -> after: settled balance W Europe -7.2 -> +13.0 (game
+26.8), E Europe -5.9 -> +11.4 (+46.2), MENA -11.1 -> +3.8 (+25.1), South Asia +19.6 -> +30.2 (+31.4), East Asia -2.2 ->
+18.0 (+25.3), world +0.5 -> +17.1 (+28.5). At the game's class mix and with the game moved to today's free-land line:
W Europe +0.7, E Europe -12.6, MENA -1.2, South Asia +0.4, East Asia -0.4, SE Asia -1.9, Other -12.9, world -1.7 (E
Europe and Other: the Taverns the start stock fed). On 0.11 the raw settled balance stays below the game because the
RGOs keep their laborers (9.3 M in W Europe against the zero-RGO game's 4.0 M). Planner, start script food gold per
1,000 people: W Europe 32.1 -> 29.5, E Europe 24.4 -> 24.2, MENA 16.0 -> 15.5, South Asia 10.7 -> 9.7, East Asia 17.2
-> 13.7. Validator: food pools losing >= 25 % 13 -> 8, starving pools 611 -> 331, world +3.6 % -> +3.9 %.

### Food buildings obey the balance (2026-12-05, Jan)

Jan's goal for the start: food scarce enough that stores sit well below their cap in the first century, recovery slow.
A start building whose purpose is food now stands only where its pool's settled balance (the budget the planner reads:
settled class mix, prosperity and winter included) is below `demand x food_target_ratio` (`Simulation.food_need`).

Every rule that places a start building that makes or stores food:

| rule | trigger | since 2026-12-05 |
| --- | --- | --- |
| processors: fishing village on a fish RGO (3), forest village on fur / wild game (2) | the RGO | kept (goods) |
| orchard on fruit, sheep farm on wool (`farm_for`) | the RGO | kept (goods) |
| crop farms, 6 levels per farmable location (`place_crops`, crop allocation) | farmable RGO or farmland | kept (goods) |
| generic fishing / forest villages, up to 2 each per location (`place_rural_villages`) | every location the gates allow | food-only: pools below the target, while the need lasts |
| deficit farms: crop farms, fisheries, orchards, forest villages, flocks (`_feed_with_farms`) | pool below the target | unchanged (already) |
| Cookshops, Taverns, fallback Cookshops (`place_food_chain`) | pool below the target | unchanged (already) |
| Purveyor's Stores (`_place_yards`) | the market's Taverns want victuals; stands in a surplus pool | unchanged: it takes food out of its pool |
| city Tavern minimum (`ensure_city_taverns`) | city or megalopolis province capital | food-only: pools below the target (`fed` lists the rest) |
| short-capital Tavern (`ensure_short_capital_taverns`) | pool short of plain demand | pool below the target |
| Granaries, deficit rule and capacity rule | store months, capacity months | kept (they store, they make no food) |
| improvements, the setup's own buildings, the zero-RGO line's RGO buildings (that branch's code) | - | not touched |

The staple crop farms make goods and Province Food; they keep their rule because the crop allocation exists for the goods
(wheat, wine, rice ... in every farmable location). The split is the simplest honest one: after the goods farms, a pool
that meets the target gets no food-only building.

The report's `food_stages` gives the settled balance per region after each step (setup, goods, villages, deficit,
city_taverns, short_taverns, granaries; `food_stages.csv` per pool). Before the change, in points of the pops' base
consumption, the planner's balance (prosperity and winter in) moved like this:

| region | setup only | + goods farms | + villages | + deficit rules | + city Taverns | + short-capital Taverns | + Granaries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| W Europe | -16.9 | -9.9 | -8.8 | +2.8 | +3.1 | +4.3 | +2.7 |
| E Europe | -17.0 | -12.6 | -10.5 | -0.8 | -0.5 | +0.6 | +0.2 |
| MENA | -15.5 | -12.9 | -11.4 | -3.6 | -2.9 | -2.5 | -4.0 |
| South Asia | +20.4 | +21.5 | +22.7 | +25.0 | +25.1 | +25.4 | +23.2 |
| East Asia | +2.3 | +4.9 | +6.2 | +9.5 | +9.7 | +9.9 | +9.5 |
| World | -1.1 | +1.9 | +3.3 | +9.1 | +9.4 | +10.0 | +8.7 |

The comparison's balance (prosperity 0, no winter, as `start_food_vs_game.csv`) is 8-10 points higher in every column
(W Europe +13.1 at the end, -11.4 with the setup's buildings only). The fixed rules added little net food: the villages
are close to food-neutral (a level gives about what its peasants farmed before), the city minimum about 0.3 points.

Result on 0.11, before -> after (target 1.0; settled balance planner / comparison, %; start script food gold per
1,000 people):

| region | balance before | balance after | gold / 1,000 before | after |
| --- | ---: | ---: | ---: | ---: |
| W Europe | +2.7 / +13.1 | +2.3 / +12.8 | 29.5 | 29.2 |
| E Europe | +0.2 / +11.8 | -0.1 / +11.6 | 24.2 | 23.8 |
| MENA | -4.0 / +4.2 | -4.3 / +3.9 | 15.5 | 15.3 |
| South Asia | +23.2 / +30.3 | +22.5 / +29.6 | 9.7 | 9.7 |
| East Asia | +9.5 / +18.1 | +8.1 / +16.8 | 13.7 | 12.6 |
| World | +8.7 / +17.4 | +7.9 / +16.6 | 15.8 | 15.3 |

Levels: generic fishing villages 3,461 -> 2,650, forest villages 6,771 -> 5,238, city minimum Taverns 183 -> 126 (76
cities fed), Granaries 2,940 -> 3,211 (the capacity rule finds more pools below 24 months). Validator: food pools losing
>= 25 % 8 -> 8 (all pools 14 -> 14), pinned 1,458 -> 1,456, starving 331 -> 330, world population +3.85 % -> +3.87 %.

What the planner leaves and cannot remove by this rule (W Europe, points of base consumption, after placement):

- **The target's own basis**: the planner aims at demand with the settled prosperity (about 0.48 at a fed store) and
  winter; that is the 10.5 points between +2.3 and +12.8.
- **Whole levels in short pools**: pools short before the deficit rules end 11 % above the target (median); 4.3 points
  in W Europe, 3.9 in E Europe, 2.3 world. A trial that places a level only while the remaining need is at least half of
  it (not adopted: it conflicts with "until the pool meets the target") took W Europe to -1.8 / +9.1 and E Europe to
  -3.9 / +8.4, but the validator grew faster (+4.15 %) with more pools pinned (1,805) and starving (391).
- **Goods farms and the setup**: pools above the target before any food-only rule, 1.7 points in W Europe (0.4 from the
  setup's buildings alone), 4.4 E Europe, 24.8 South Asia, 8.4 East Asia, 10.0 world; South Asia's surplus is its
  subsistence (+25 % with the setup's buildings only).
- **Granaries** lower the balance 1.0-2.2 points: a larger store reads a lower step of the store curve. They keep their
  rule; with stores meant to sit below the cap, the capacity rule (24 months of consumption) adds room the stores are
  not meant to fill.

`food_target_ratio` 0.9 (trial, not adopted): balance W Europe -6.5 / +3.3, E Europe -6.3 / +4.8, MENA -9.3 / -1.5,
South Asia +20.3 / +27.1, East Asia +4.9 / +14.0, world +3.4 / +11.9; pools below demand 1,916 -> 2,731 (below 0.9:
1,100); food gold per 1,000 W Europe 22.3, E Europe 17.7, world 12.6. Validator: food pools losing >= 25 % 10 (all 20),
pinned 1,669, starving 323, world population +4.15 % (W Europe +5.28 % against +4.67 %). It grows faster with less food
because of the start store cut: a pool just above its balance is cut to 8 months on day 32, a pool just below keeps its
full store (25 months in the validator) and grows on it for years (pools that gained: start store 19.9 -> 30.4 months).

## Placement v2

`start_simulation.place_food_chain`, per market:

1. **Cookshops** in pools that fall short of `demand x food_target_ratio`, as
   far as the market's raw food goods allow: `serve_raw_goods_share` (0.2) of its
   RGOs' output of the Serve inputs (1.5 goods per 1,000 RGO workers) divided by
   the goods one level uses (2.07). A Cookshop feeds only its own province, so the
   levels go one at a time to the pool whose remaining need is the largest share
   of its demand (the market's crops are spread over its short provinces instead
   of filling the largest one).
2. **Taverns** sized to each pool's remaining need / 60, at the province capital
   (the pool's highest-ranked location, a market centre first, then the most
   populous; the engine's province capital is not in the setup files), then at its
   other locations; caps (`tavern_max_level`), nobles and the no-Yard rule apply.
3. **Victuals balance.** Every Tavern must be backed by the market's victuals:
   configured producers and **Victualling Yards** in surplus pools (own food above
   +25 % of demand, a store that can reach the Yard's 20-month band, no Tavern in
   the province; a level once the spare food beyond the reserve fills
   `yard_min_level_share` (0.3) of its 60 food, since the engine staffs levels
   partly; cap `victualling_yard_max_level`), until supply >= demand x
   `victuals_target` (1.0 since 2026-11-28, 1.1 before). Well-connected pools come first: surplus x the pool's
   best Yard cap, which rewards rivers, coasts, harbours and market centres. A Yard
   packs its pool's surplus / 40 food per victual, at most 1.5 per level (loose
   stores). Demand is what the Taverns will actually buy (pops buy no victuals since 2026-11-28; the
   goods file gives them no demand, so their share reads 0) plus the configured consumers: a
   Tavern only runs while its pool is short (its Province Food stops paying above
   about 7 stored months at the mean victuals price), so it buys its pool's gap / 30 food per victual, at most 2 per level.
   Cookshops make no victuals. Supply counts the victuals common good too (since 2026-11-27): the goods file's
   `base_production` x the market's idle peasants in thousands, which the engine puts into the market every month;
   the validator's market balance counts it the same way, scaled with the pool's people.
4. Pools that would otherwise collapse (fed below `import_priority_coverage`,
   0.85) get the market's victuals first, cheapest first; the rest by coverage.
5. What the victuals cannot cover goes to further Cookshops
   (`serve_fallback_raw_goods_share`, 0.5 of the raw goods); steps 2-5 repeat
   until nothing more can be placed.

`start_placement.json` has per market (`victuals.catchments`) the deficit, raw
goods, Cookshops, wanted/placed Taverns and Yards, the unmet food and the
victuals supply, demand and cover.

## Day-0 stores

The setup files have no province food or stockpile field. The engine fills every
province store to its capacity when the setup loads, and the mod leaves it there
(`start_food_share = 1.0`). The `on_game_start` action
`pp_set_starting_province_food` and its game rule, which lowered the store to a
share of capacity (default 10 %), were removed 2026-09-27.

## Construction materials

Every build the AI queues early stalls in a market without lumber, masonry or
tools (233 of 1,567 AI-queued Victuallers, now Taverns, in the pre-plague run never finished;
`victuals_trade_construction`: lumber 0.25, masonry 0.1, tools 0.1 for 365
days). `start_simulation.place_construction_materials`,
`[worldbuilder.start.construction_materials]`:

- supply per market = its producers' levels x output per level as `nb.eu5`'s
  markets show it (lumber mill 0.70, mason 0.49, tools guild 0.18, market
  village 0.144) plus, for lumber, its lumber RGOs (1.16 each);
- expected construction demand = `margin` (2) x the construction demand per
  million pops the same campaign had in 1341 (lumber 0.61, masonry 0.77, tools
  0.18; `nb.eu5` itself has none on day 0) + the construction of the Taverns
  the placement still wanted but could not place;
- short markets (those with no supply first) get lumber mills, masons, tools
  guilds (then market villages) through the ordinary checks; a market that makes
  none of a good's inputs (masonry: stone or clay; tools: iron, stone or copper)
  gets none and is reported under `no_inputs`.

`start_placement.json` -> `construction_materials` reports per good the markets
short or without supply before and after, the levels added and the supply.

## Validator

`worldbuilder/food_sim.py`: `ppc worldbuilder food-sim [--months N]` reruns it on
the last apply's `artifacts/data/worldbuilder/food_sim/input.csv`; `ppc build`
prints its summary (a report, never a failure). It runs the population loop of
`tools/province_food_sim.py --depop`, calibrated on the pre-plague saves
(1337.4 / 1341.3 / 1345.3), for every pool at once for 96 months from the planned
start: jobs = jobs0 x (N/N0)^0.5, jobless peasants and slaves x yield,
consumption falls 0.4 x the lost share (upper classes leave first) plus the
overpopulation term, farms on Provisioning from month 6 while the store is below
~11 months, Cookshops serving from month 1, Taverns and Victualling Yards staffing
by the sign of their profit per level at a victuals price of 2.7 (the Tavern pays
below 12 stored months, the Yard above 20; each moves 60 food), Taverns limited by
their market's victuals (the Yards' 1.5 per staffed level and other producers), a
starving pool losing its Tavern's noble at 0.09 a year, a yearly
seeded harvest roll (peasant consumption +0.30..-0.30), growth -0.0048 + 0.0086
x stored years in whole months (the stored-food tiers; starving: -0.056). Tribesmen (engine rules verified 2026-09-25):
the food of their pop type (-1 per 1k: they feed the province) enters the
province consumption, every pop gets +0.012 x the tribal share, tribesmen are
born at the positive location growth x 0.19 x the free-land factor 1 - 0.75 x pop /
capacity (since 2026-09-26: the -100 % brake is a rank modifier, so it also holds on unowned land, which the
validator runs as its own pools; before, unowned tribesmen grew ~1 %/yr) and lose negative growth unscaled like everyone; a province with zero
or negative consumption gets no storage growth bonus. It reports the
pools that lose >= 25 % (food pools: tribesmen < 50 %), the pools pinned at the
storage cap (24 months or full) for more than 48 months, the world population
change, and one CSV row per pool (`pools.csv`).

Checked on the plan that produced `nb.eu5` against the same pools observed in
1345: food pools' population -1.7 % (observed -2.1 %), 164 of the matched food
pools lose >= 25 % (observed 216), per-pool correlation 0.15 (the observed
losses also depend on wars, AI builds and harvests the loop does not know).
It is a validator for placement rules, not a forecast.

## Report and current result

Open `artifacts/data/worldbuilder/food_simulation/index.html` after a build.
It contains a searchable province map/table, market levels and caps, CSV audits,
and a subsistence selector. `start_placement.csv` also records safe startup caps
and initialized gameplay caps for every planned location.
`artifacts/data/worldbuilder/food_sim/` holds the validator's input, per-pool
results and summary.

The 25 September 2026 pass (food model v2, placement v2, construction
materials), with the validator after each placement iteration:

| Iteration | Rule change | Food pools losing >= 25 % | World population 1337-1345 |
| --- | --- | ---: | ---: |
| v1 plan (as in `nb.eu5`) | - | 164-175 | -1.7 % |
| 1 | placement v2 as specified (per-market victuals at 3 per import level) | 306 | -4.0 % |
| 2 | imports and cookeries alternate until the victuals are used | 142 | -2.5 % |
| - | model fix: linear engine promotion (same rules) | 438 | -2.3 % |
| 3 | an import costs its market the victuals its pool's gap needs | 99 | +0.6 % |
| 4 | collapse-risk pools first for scarce victuals; construction materials | 84 | +0.8 % |
| 5 | food niches (2026-09-25): Cookshops serve only, victuals from Victualling Yards, Taverns at 60 food; Cookshops spread by coverage, partial Yard levels, drink food counted | **37** | **+2.5 %** |

Iteration 5 (the food niches) replaced the victuals chain; before it the placement had 2,974 cookshop levels,
2,492 import levels (2,400 by the food chain, 151 city minimums), 17 export levels, 13,265 crop farm levels, 304
masons, 94 lumber mills, 56 tools guilds and 140 market villages for
construction; 1,123 worker conversions. 2,550 pools feed less than their demand
without trade; 538 remain short after it (7.5k of 424.8k food a month). 115 of
130 markets meet the victuals target. The remaining collapses sit in dense
markets whose victuals and raw goods cannot feed them (Genoa, Venice, Naples,
Bruges): the market cannot buy enough victuals for them and cookeries have no
raw goods left. The validator assumes a victuals price of 2.7; with this many
Victuallers the market price would rise on day 0, when every import is staffed.

Construction materials (markets short of their expected demand, before -> after;
without any supply in brackets): lumber 41 (29) -> 22 (15); masonry 62 (11) ->
13 (10), 11 without stone or clay; tools 54 (12) -> 25 (11), 9 without iron,
stone or copper.

## Taverns and Victualling Yards

**Store lever (2026-10-02, branch `province-food-store-lever`).** The two-legged design below (Scarcity Premium,
Sell the Surplus, -8 / +8 per stored year, droop, country constants) is replaced: the province store moves the
Province Food output, the Tavern earns by its Serve method alone and the Grange keeps one gentle Surplus Sales leg.
See `docs/historical_growth_calibration.md` section 6.5; the text below describes the design before that.

EU5 1.4: the game deleted the stored-food modifier that drove both storage legs (the -8 / +8 per stored year
below); the Stored Food modifier carried them again, scaled by the stored years (`pp_stored_food`, refreshed monthly;
`docs/historical_growth_calibration.md` sections 6.2 and 6.4).

Both move **24 food per fully staffed level** (one noble each; 60 before 2026-09-30, when the three victuals
buildings were scaled x0.4 in inputs, outputs and food modifier together, see below). They are
**two-legged**:

- The **Tavern** serves bought-in victuals: *Serving* buys 0.8 victuals and earns a
  steady 1.34 gold from 0.067 `offset` at 20x; its *Scarcity Premium* leg (0.213
  `province_food_purchase`, constant +15, -8 per stored year, +8 while starving)
  pays while the store is below 12 months at the mean victuals price. It keeps the
  former Victualler's behaviour at two thirds of its throughput.
- The **Victualling Yard** packs the lasting part of a full store: *Pack
  Provisions* is a real victuals output (0.6 per level, production efficiency
  scales it; no negative input, no pulse script), *Sell the Surplus* is its
  storage leg (0.8 `province_food_sales`, the farms' Surplus Sales good, constant
  -1, +8 per stored year, offset 11.2), paying above ~18 months, AI-built from ~22 months. Its *Packing*
  slot (pottery jars, coopered barrels, tin cans; each breaks even at default
  prices) adds victuals up to 1:30. Loose stores pack at 1:40, so food that goes
  out through a Yard and back through a Tavern always loses; the 12-20 month dead
  band between the two only closes at about +125 % production efficiency.

Each staffed level lowers its own leg by 0.2 so staffing settles (kept per level through the x0.4 scaling, so the
same number of levels staffs and the throughput really falls).

**Scaling of 2026-09-30.** The engine hook run on a 1375 test game (h03) showed the AI ranked the Tavern and the
Victualling Yard 3-4x as often into its top three as ordinary buildings (the Tavern's +60 food, the Yard's sailors and
food capacity). Tavern, Grange and harbour Yard were scaled x0.4 together (30 food per victual kept, the victuals
balance between them unchanged), the Yard's sailors went 0.01 -> 0.003 and its food capacity 100 -> 0, and the Cookshop
(400) and Public Kitchen (800) lost their food capacity: the Granary (300) is the building for food capacity, the
food producers keep their +50 so the AI still builds them where no province is short.

`config/victuals_logistics.json` generates distinct live script values:

- Taverns favour development, population, town/city rank and market centres (1.5x
  the former Victualler's coefficients, maximum 36).
- Victualling Yards favour water transport and market centres: harbour, coast,
  river level, navigable neighbours; no crop or population terms (they pack the
  province store, not the location's own output).
- Both include mountain/hill penalties and adjacent navigation state.
- Open and maintained waterways grant more capacity than difficult waterways.
  Navigation works can increase the cap during play. A barrier grants no
  navigability bonus, although its native coastline may still supply coast credit.
- Caps are floored, bounded from zero to the configured maximum, and are
  logistical potential, not a promise that demand or workers exist.

The startup planner uses the lower cap from before/after navigation variables
are initialized, so it cannot spend an `on_game_start` bonus prematurely.
Forest capacity also has a geography fallback before its cache is initialized.

Every city that is the province capital of a pool below the food target gets one
Tavern (since 2026-12-05; before, every such city); additional levels depend on
deficits, logistics and staffing. Placement policy
limits and staffing shares live in `[worldbuilder.start]` in `constructor.toml`.

## Limits of the estimate

This is a start-state food budget plus a calibrated population loop, not the
running game's economic engine. It uses the nearest starting market centre
within each game region as a market proxy. That does not recreate actual market
borders, access, prices, shipping bottlenecks or trade between markets (victuals
trade between markets is almost nil on day 0). It does not simulate armies,
AI builds or engine-only country modifiers. Engine RGO size and market access use
zero lower bounds in cap evaluation, which can deliberately underplace buildings.
A fresh-campaign check is still needed for actual staffing, market clearing and
engine-calculated caps.

## Checks

Run `uv run ppc test`, `uv run ppc blueprint parity` and
`uv run ppc worldbuilder check`. The last command reports population-capacity fit
against World Builder targets, not the food budget. The food audit and the
validator are produced by the build itself.

`uv run ppc worldbuilder food-check [--save <file.eu5>]` compares the model with
a saved campaign (with `--save` it exports the save first; otherwise it uses the
existing `artifacts/data/savegame` export). It reports the engine's consumption
and production per province-owner group, the v1 formula and the food model v2
on the save's own pops, jobs and running methods (`model_v2.configured`), the
refitted rank and climate yields (`model_v2.refit`), the last build's day-0
budget against the engine (`model_v2.last_build_day0`, needs the build that
made the save), and the refitted setup promotion (per 1,000 pops and linear) and
RGO shares to paste into `constructor.toml`. A save on the first day of a fresh
campaign is the right reference.
