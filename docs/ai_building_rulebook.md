# EU5 AI building rulebook

Measured 2026-09-28 on EU5 1.3.11 with Prosper or Perish only (no other mods), observer game from 1337.4.1:
14 daily saves (April 1337), 57 monthly saves (June 1337 - August 1340), 97 yearly saves (1341 - 1437), and three
controlled experiments that branch from one save. Saves and tables: WSL `~/pp_ai_run/` (`saves/`, `tables/<save>/`,
analysis scripts `explore*.py`, `exp*.py`, `estates1.py`); the game's own saves `save games/pp_ai_*.eu5`.
Save engine tables used (eu5-game-parser, added for this study): `building_candidates` (AI queue with utility),
`constructions` (who builds what, where), `country_ai` (treasury, income, expense, queue timers), `war_participants`,
`estates` (estate treasury and planned project).

Labels: **verified** = seen in the data or caused in an experiment; **inferred** = consistent with the data, not
tested directly.

This public rulebook holds the game behaviour and what it means for building design. The measurement tooling and
engine-level notes are kept in a separate private research repository.

## 1. Who builds

Of all building constructions started June 1337 - August 1340 (2,680 distinct ones):

| Builder | Share | Builds mostly |
|---|---|---|
| Country AI | 62 % | cookshops, taverns, masons, villages, guilds, libraries, sergeantries, granges |
| Nobles estate | 32 % | land clearance, field drainage, irrigation, irrigated fields, masons, granaries, noble buildings |
| Burghers estate | 3.5 % | local markets, burgher mansions, gravel roads |
| Clergy estate | 2 % | scriptoria, shrines |
| Others (peasants, crown, tribes, ...) | ~0 | - |

Over 100 years the country share rises to 75 % (1,400 of ~1,880 running constructions in 1437); nobles stay at
~400-450. Roads and rank upgrades also run through the same queue (see 2.1). RGO upgrades never appear in it in any PP save checked. PP blocks RGO upgrades for all 52 raw materials (`block_rgo_upgrade = yes`), and in Jan's 1337–1398 run not a single existing RGO grew (only 293 new RGOs on newly settled land).

## 2. Country AI

### 2.1 The queue (verified)

- Every country keeps a **building queue** in its AI memory (`ai_memory.building_candidates`): building type +
  location (or a road with target, a rank upgrade, a town specialisation pair), each with a **utility** score. Typical length:
  5-40 entries; ~4,200 entries world-wide.
- The queue is **stable**: 93-98 % of entries survive from month to month. At game start queues fill up country by
  country over ~3 weeks (71 countries on day 2, 990 on day 18). Define `AI_CONSTRUCTIONS_CLEAR_QUEUE_MONTHS` purges it
  (vanilla 60 = every 5 years, inferred from the define; PP sets 12 since 2026-09-29 so queued scores are at most a year old;
  `building_queue_clear <TAG>` does it by console).
- After a level is built, the AI queues the **next level of the same building** with `iteration = level` (define
  `AI_CONSTRUCTION_QUEUE_REPEAT_MULT`: utility × mult^iteration; vanilla 0.9; PP sets 0.99 since
  2026-09-29 so follow-up levels stay near the first level's score and buildings stack more).
- Console: `building_queue_top/buildings/stats <TAG>` (output also lands in `logs/debug.log` as `console_success`
  lines).

### 2.2 Monthly selection (verified)

Each month the country walks its queue **from the highest utility down** and starts entries:

1. **Top utility first.** 90-100 % of country-started buildings were in the queue a month earlier at the same
   location; countries that start one building a month take the **rank-1 entry in 86 %** of cases. The stored queue
   order is irrelevant.
2. **Money gate.** It starts an entry only if the treasury covers the price: only 2.8 % of 2,345 starts had gold below
   the price paid (median treasury/price 2.8, 10th percentile 1.08). Age-1 buildings cost ~25-80 gold, and a
   construction takes 365 days.
   - **It saves up for the top entry instead of taking a cheaper one** (PP AI Lab, 13,880 country-months,
     `lab/lab_saving.py`):

     | Top entry | Built nothing | Built the top entry | Built a lower entry instead |
     |---|---|---|---|
     | Too expensive (gold < price), 8,795 | 97.6 % | 1.9 % | 0.4 % |
     | Affordable, 5,085 | 81 % | 14 % | 4 % |

   - The 37 "lower instead" cases cost about the same as the top entry (median price ratio 1.0).
   - Even when it can afford the top entry, it starts it in only about 1 month in 5.
   - **Decoded 2026-09-29:** that is a gold buffer plus the processing interval.
     - The walk starts only when treasury ≥ the "Gold Buffer Target" = **3 × the country's tax base** (sum of
       location tax; `AI_BUFFER_TAX_BASE_FACTOR`, doubled in some war state).
     - Checked: the logged target ÷ (3 × Σ tax) has median 0.99, and 95 % of lab starts had treasury ≥ the target.
     - After the gate, an entry starts if the treasury covers its price. The first entry it cannot pay stops the walk
       (gold-only prices; a price with any other currency is skipped instead, see 2.2c).
     - Entries walked past leave the queue.
     - A country only processes its queue every max(4 − rank, 1) months: counties every 3, duchies every 2,
       kingdoms and empires monthly (`AI_CONSTRUCTION_DAILY_RANK_BASE_DIVISION`). The lab's gaps between starts
       are mostly 3, 6, 9 and 12 months.
   - **For PP:** poor, low-tax countries hit the buffer quickly. Raising a country's tax base raises the gold it
     keeps idle before it builds anything.
   - The price is already a cost inside the utility, so the queue order already weighs price against benefit.
   - Caveats:
     - Lab prices are the buildings' recorded prices, so "affordable" is approximate at the edge.
     - The lab rescores queues every month. In a normal game the entry it saves for can be an old, frozen score.
3. **Starts per month = floor(1 + owned locations × 0.025)**, max 30 (vanilla `AI_CONSTRUCTION_QUEUE_PARALLEL_BUILD_RATIO`
   / `_MAX`; PP 0.035 and 42 since 2026-12-24, AGENTS.md "Schools by Payback"): 98.8 % of country-months stay within it, 92 % hit it exactly. Most countries are small: 1 start a month.
   The 30-cap countries (median treasury ~11,000) go down to queue rank 15-30, which is how villages and clay pits
   get built (their median queue rank at start is 15-27).
4. Constructions already running do not block new ones.
5. **Which month (confirmed in the engine):** a country walks its queue in the months where month index mod k =
   country id mod k, with k = max(4 − rank, 1). Without any fitting, 88 % of lab starts fall in those months.

### 2.2b Player automation uses the same AI (confirmed in the engine, 2026-09-29)

The automation panel's building systems are not a separate brain:
- **"Buildings"** (and **"R.G.O."**): a player country with either switched on runs the same building queue as an AI
  country. It uses the same candidates, the same utility (every term in 2.4), the same gold buffer (3 × tax base),
  the same starts-per-month cap and the same rank interval.
  - So everything this rulebook says about what the AI values also holds for an automated player.
  - A mod change that steers the AI steers automated players too.
- The other toggles only switch parts of that pipeline on or off:
  - **"Destroy Buildings"**: acts only if "Buildings" is also on, as the game says. It runs the AI's fort-demolition
    routine and nothing else: forts over the fort budget or with overlapping zones of control. "Destroy Estate
    Buildings" does the same for estate-owned forts. Neither ever demolishes an economic building (checked in 1.4.9).
  - **"Close and Open Buildings"** and **"Subsidize Buildings"**: use the AI's close/reopen and subsidy pass for
    producing buildings (section 4), without the AI's 2-8 month cadence. Players never get the maintenance-budget close
    of buildings without goods output.
  - **"Production methods"**: uses the AI's method switcher.
  - **"Finances"**: uses the AI's budget-slider routine (including the food slider in 2.4h).
- **"Auto-Expand Buildings"** is separate and has no utility. For each building the player marked, it builds the
  next level when all of these hold:
  - the building is below max levels;
  - it is open and not already expanding;
  - it is not lacking goods;
  - it is fully staffed;
  - it is profitable;
  - the country passes the same affordability check as the queue.
- The per-location candidate list and utilities are the AI's. The PP rule "give buildings the AI should want a
  valued effect" (2.4d) applies to automation as well.

### 2.2c Prices in other currencies (EU5 1.4.9, read in the engine 2026-11-22; checked on saves, not tested in game)

A building's `price` can hold any price currency, `political_influence` included. No vanilla, DLC or PP building
costs political influence. Seven vanilla buildings cost religious influence: the orthodox and miaphysite monasteries,
the Novodevichy Convent, Debere Meshwae, the Lutheran and Calvinist preachers and the merchant guild chapel.

- **Score.** Each currency of the price is its own cost term: -1.2 (`BUILDING_THRESHOLD_FACTOR`) x the cost horizon
  x the currency's AI value x the amount.
  - Political influence has a flat AI value of `AI_PI_INHERENT_UTIL` (0.0001) per point. Its stock, the 100 cap
    and its income play no part, except that the cost counts only up to what the country holds. At 0 influence the
    influence part costs nothing in the score.
  - In gold: 1 influence weighs about 6 gold for the median late-game PP AI (20 influence about 100-120 gold). For
    a poor AI near its gold buffer it weighs about 0.1 gold, and the most for rich AIs with large treasuries.
  - Religious influence has no AI value: the vanilla monastery and preacher prices score 0.
- **Queue.** Candidates are scored and queued without a price check.
  - In the walk, an entry whose price has any non-gold part and that the country cannot pay (the other currency or
    the gold) is skipped. The walk goes on with the next entry, and the skipped entry leaves the queue until the next
    rebuild.
  - Only a gold-only price stops the walk so the AI saves up (2.2).
  - So the AI never saves influence, and never saves gold, for a building with a non-gold price. It builds one only
    in a walk where it can pay all of it at once.
  - Each start lowers the influence the rest of that walk sees.
- **No reserve.** The building AI keeps no political influence back.
  - The other AI spenders act only above a saved stock (NAI defines): expeditions 99, town rights 95, industry
    promotion 85, culture acceptance 70, estate privileges 50.
  - Influence-priced buildings can hold the stock below those lines and delay them.
- **Payment.** Every currency is paid in full when construction starts. A cancel refunds 80 % (`REFUND_FACTOR`), 100 %
  early on. `increase_per_level_cost`, the upgrade discount and build efficiency scale the influence part like the gold.
- **Estates** check and pay gold only (x `ESTATE_MAX_PRICE_MULTIPLIER`). Estates build a building they may build
  without paying the other currency.
- **Player automation.** "Buildings" automation runs the same walk: it spends influence down to the price and skips
  when short. "Auto-Expand Buildings" expands whenever influence covers the price.
- **Measured.** Data: run 97a9c752 (1347-1837, 5-year saves) and Jan's Venice game (1340-1516). Counted: AI land
  owners, without the Pope.
  - Political influence is plentiful. At the 100 cap: 22 % in 1347, 44 % in 1402, 67-79 % from 1452 on.
  - Before 1450 kingdoms and empires hold a median of 77-80 (10th percentile about 37).
  - Income is 1.4-2.5 a month, and about 70 % of it is earned at the cap and lost.
  - Religious influence is scarce: the median orthodox AI holds 6-12.
  - In 97a9c752 the AI started the influence-priced orthodox monastery 2 times, against 261 starts of the gold
    monastery. About 90 % of orthodox monasteries come from the clergy parliament agenda.
- **Trap: a short queue of unaffordable entries.** A small country whose few queue entries all cost a currency it
  lacks skips them all. The empty queue is rebuilt the next month with the same entries, because their cost in that
  currency scores little or nothing. So no gold building ever gets in.
  - Seen in 33 country-saves of small orthodox countries with only monastery entries.
  - Within a month, 3 % of them started anything, against 27 % of small countries with a gold top entry.
- **For PP.** A political influence price rarely blocks the AI, because most AIs sit at the cap. It lowers the
  score and draws on the stock that town rights and expeditions wait for.

### 2.3 What makes a country build more or less

Build rate = share of country-months with at least one start (countries with a queue):

| Treasury | peace, surplus | peace, deficit | war, surplus | war, deficit |
|---|---|---|---|---|
| < 50 | 1.8 % | 0.6 % | 1.6 % | 0.3 % |
| 50-150 | 11 % | 5.5 % | 5.4 % | 5.1 % |
| 150-500 | 22 % | 10 % | 16 % | 4.6 % |
| ≥ 500 | 50 % | 18 % | 30 % | 25 % (n=4) |

Experiments (same save, 1340.8.14, one month, control branch reloaded from the save; untreated countries behaved
identically in both branches = the runs are deterministic):

- **+300 gold to a random half of the 769 countries under 60 gold with a queue: 78 of 369 treated countries started a
  building within the month vs 8 in the control branch.** Money causes building (verified).
- **10 new wars among 20 countries that all built in the control month: 9 of 20 built in the war month, then 1-4 of 20
  per month**; the 20 untreated comparison countries built 20/20 as in the control. War suppresses the building queue
  (verified).
- **France (war with England since 1340.2, deficit 1337-1339) +3,000 gold, then also the queue cleared: no start from
  the queue in 4 months.** After the clear, France's new top was a town→city upgrade (Cahors, utility 1.6e11), then a
  sergeantry, eight gravel roads, cloth guilds; it built only army/navy plus 3 taverns (our yearly review script).
  England (same war) built 1 building in 3 years. A country at war with a deficit history is effectively frozen
  (verified for France/England; the exact budget rule is inferred).

The rank-based cadence define (`AI_CONSTRUCTION_DAILY_RANK_BASE_DIVISION`) is **not** visible: rank-0 countries build
in consecutive months.

### 2.4 Utility: what the data shows

- Highest utilities go to **non-producing buildings with military, control or religious modifiers**: sergeantry,
  city guard, stockade, castle, monastery, madrasa, royal court (log10 utility 10.9-11.8), then masons, granges,
  taverns, Victualling Yards, market villages, cookshops (10.4-10.6), producing guilds lower (9.9-10.2).
- After a queue reset, **rank upgrades** (town→city, median utility 5e11) and **gravel roads** (1e10) come first.
- Utility does **not** follow the building's actual profit (correlation ≈ 0.04 with market profit per level) and not
  its price (+0.22 across 51 types; age-1 prices are all similar). It is slightly higher in poorer locations (-0.2 with
  market access and development). The engine's scoring of modifiers is hard-coded; only defines steer it.

### 2.4b Utility algorithm: what the experiments established (2026-09-28)

Method: 40 peaceful mid-size countries, queues cleared with `building_queue_clear` in branches loaded fresh from one
save (1340.8.14), one change per branch, one month; the engine re-scores every candidate and the same candidates are
compared across branches (`~/pp_ai_run/ucompare.py`, `gold_shape.py`, `gold_curve.py`).

1. **Utility is computed once, when the entry enters the queue, and then frozen**: 98.8 % of surviving entries keep
   exactly the same value month to month (163,183 checks). A queue can hold years-old scores (France's top cookshop
   kept one value for 3 years, at the vanilla 60-month purge; PP now purges every 12 months). Any model must use the
   state at insertion time.
2. **Utility depends on the country's treasury, saturating**: with the treasury set to exactly 30 / 100 / 300 / 1,000 /
   3,000 / 10,000 gold, each candidate follows **u ≈ A + B · min(gold, K)** (median R² 0.988 over 82 candidates;
   g/(g+K) 0.966, 1-e^(-g/K) 0.990 median but worse tails, log 0.864). From 100 to 1,000 gold utilities rise ×4.4
   (median), from 1,000 to 10,000 ×1.03.
3. **K is a property of the country**, nearly equal for all its candidates (Dughlat 250-266, Qun 1,000-1,097, Denmark
   310-385), ranging ~250 to ~8,000 gold. It tracks the country's **loan capacity** best (log correlation 0.83; K ≈
   0.2-1.0 × loan capacity), expense 0.72, income 0.52. Six treasury levels pin K only to the interval between two
   levels.
4. **A and B are candidate-specific** and not simply "benefit × (gold − price)": A/B ranges ~24-900 gold. Because the
   gold term scales candidates differently, the order inside a country changes with the treasury in 85 of 402
   candidate pairs.
5. **Across countries, utility falls with country size** (within a building type, correlation -0.5 to -0.7 with owned
   locations): scores are relative to the country and only comparable inside one queue.
6. Observable features (building type, location population/development/market access/control, expected profit from
   the production-method recipes at market prices, level, follow-up iteration, country size and treasury) explain
   R² ≈ 0.50 of log utility; the rest comes from engine terms the save does not show (per-modifier valuations,
   goods-shortage bonuses, worker availability).

7. **The gold term is a multiplier, not a cost.** Fitting u = A + B·min(gold, K) per candidate gives B·K ≈ A + B·K:
   the utility at zero gold is only 1-13 % of the utility at full buffer (tags DGH 4 %, GRA 13 %, HAB 6 %, HOL 13 %,
   SGN and WAL 1-2 %). So **u ≈ V · (a₀ + (1 − a₀) · min(gold, K) / K)** with a₀ ≈ 0.02-0.13: a
   poor country scales its whole queue down, the order inside the queue barely moves (90-96 % of candidate pairs keep
   exactly the same ratio between neighbouring gold levels). K is the engine's "Gold Buffer Target" (label in the
   executable, see 2.4c).
8. **Mass re-score (2026-09-28, `pp_ai_U_ALL1`):** all 984 queues cleared on 1340.8.14, one month ticked: 4,297 fresh
   candidates in 709 countries, all scored on the same day. The engine is deterministic (two identical branches: 99.8 %
   of candidates identical, within-country spread 0.008 in log10 utility). Variance of log10 utility: country alone
   63 %, building type alone 33 %, **country × building type 91 %**; the location inside one (country, type) moves
   utility by a factor ~2 (sd 0.34 log10). So the AI mostly decides *which type* per country; the location rule is
   type-specific (cloth guild: R² 0.88 from margin, tax, control, rank; Victualling Yard 0.81 from tax/possible tax;
   ocean fishery 0.62 from control and tax; tavern 0.51 from pop-type population; glass guild 0.20).
   A LightGBM on all observable features predicts the within-country order of held-out countries only moderately
   (Spearman 0.57 median, top-1 hit 54 %): the missing part is the country-specific valuation of each modifier.
9. **Why a country prefers a type** (same type across countries, its utility relative to the country's other
   candidates): the more levels of that type the country already has, the lower the score (correlation grange -0.79,
   fine cloth guild -0.61, tar kiln -0.56, Victualling Yard -0.40, cookshop -0.39): the AI saturates on a type.
   Market margin helps only moderately (+0.2 to +0.4 for glass guild, scriptorium, furniture guild, rural clothmaker,
   winery, grange; ~0 for tavern, cookshop, Victualling Yard, whose value is not their goods profit).
10. **Queue refill timing:** after a clear, a queue stays empty until the country's monthly AI construction day and
   then refills completely in one step (FRA, ENG, CAS, HUN cleared 13 Sep, all four 0 for 17 days, then full on
   1 Oct: 43 / 34 / 61 / 47 entries).

### 2.4c The engine's own breakdown: console `ai_debug` (verified 2026-09-28)

`ai_debug` is an engine console variable. Typing `ai_debug` in the console answers "Enabled". Then, **playing a country**
(`tag FRA`), every build button in the Production panel (building → per-location list → hover "+") shows the AI's
values: *Gold Buffer Target*, *Build Queue Size*, *Available Maintenance*, *Maintenance Leeway*, *Expected profit
from scale of production*, **AI Utility**; hovering the AI Utility number opens **Reasons**, the term list. The terms
add up to the utility. France, 2 Oct 1340 (gold buffer target 1,564.6, queue 43):

| Building, location | Costs (gold → term) | Profit to state (→ term) | Estate enrichment | Other terms | AI utility |
|---|---|---|---|---|---|
| Cookshop, Paris | 37.23 → -0.2036 | 0.417 → +0.0959 | +0.0234 | Scaled modifier +0.0480, **Unscaled modifier +0.3394**, Food utility 0, multiplier 0.9 "Peasants in city" -0.0295 | +0.2657 |
| Field Management, Soissons | 229.99 → -1.2766 | -0.0099 → -0.0022 | 0 | Consuming input goods shortage -0.0681, **Unscaled modifier 0.0000** | -1.3470 |
| Tavern, Paris (1/31) | 15.78 → -0.0861 | 0.082 → +0.0188 | +0.0045 | Nobles ratio 0, Scaled modifier +0.0109, Unscaled modifier +0.0006 | -0.0570 |
| Sergeantry, Paris | 22.40 → -0.1223 | -0.657 → -0.1510 | 0 | Consuming input goods shortage -0.1029, Unscaled modifier +0.3086, **Capital modifier +31.4558** | +31.3880 |

Read off so far:
- **Cost term = -0.00546 × gold cost** (all four within 2 %, slightly steeper for the 230-gold building).
- **Profit term = 0.2299 × monthly profit to state**: one gold of monthly profit is worth ~42 gold of build cost.
- **Capital modifier** (sergeantry's country modifier when built in the capital) outweighs everything by 100×: why
  military/government buildings top every queue.
- **Unscaled modifier** = the valued `raw_modifier` lines. The cookshop's comes from the mod's footprint
  `local_population_capacity` and is its biggest term; Field Management's capacity effect is valued 0 (AI-blind
  `pp_wb_levels_*`), so a country never builds it, only estates do.
- "Peasants in city" = `PEASANT_BUILDING_IN_CITY_UTILITY_MULT` (0.9) applied to peasant buildings in cities: it
  multiplies the whole sum (utility = 0.9 × Σ terms).

**Per-modifier valuation (probe mod, 2026-09-28).** Test mod "PP AI Probe" (playset "PP AI Probe" = main mod + probe,
`eu5_playset.ps1 -Mode probe`, generator `~/pp_ai_run/probe/gen_pm_probes.py`) adds 71 one-gold-cost probe buildings
that each carry up to five of the 323 modifiers used by building definitions, one per block (`modifier`,
`raw_modifier`, `capital_modifier`, `market_center_modifier`, `capital_country_modifier`); each block is one line in
Reasons. Read for France in Paris (capital + market center), 13 Sep 1340. Table: `docs/data/ai_modifier_valuation_FRA_paris_1340.csv`
(modifier, block, probe amount, term, per unit, status).
- The same amount gives the same value in `modifier` (scaled) and `raw_modifier` and `capital_modifier`
  (`local_manpower` 0.015: 33.65 each; `local_population_capacity` 1: 0.688 each); values are linear in the amount
  for capacity (1 → 0.688, 10 → 6.884) but saturate for manpower (0.015 → 33.65 = 2,243/unit; 0.1 → 125.4 = 1,254/unit).
- **81 valued**, largest per probe: `local_manpower` (125 for 0.1), `monthly_legitimacy` 0.35 (36.8),
  `global_distance_from_capital_speed` 0.1 (34.4), `monthly_diplomats` 0.15 (21.2), `local_sailors` 0.13 (19.3),
  `monthly_towards_innovative`/`tolerance_own` (17-19), `monthly_towards_humanist` (-17.0 for France), `global_max_literacy`
  5 (13.8), `global_monthly_development` 0.01 (11.9), `selling_efficiency` 1 (11.1), `global_estate_max_tax` 0.1 (10.2),
  `monthly_gold_income` 20 (7.8), `local_trade_center_power` 0.05 (7.2), `fort_level` 2 (7.2), `research_speed_modifier`
  0.05 (6.9), `local_pop_conversion_speed` 0.1 (4.5), `local_monthly_development(_modifier)` (1-3.4), `local_crown_estate_power`
  0.25 (1.6), `local_production_efficiency` 0.1 (0.88), `local_population_capacity` 0.1 (0.07).
- **78 zero** (line shown, 0.0000): all `local_<good>_output_modifier` (in Paris), `local_monthly_food(_modifier)`,
  `local_*_food_consumption`, `local_max_control`, `local_monthly_control`, `local_garrison_size`, literacy caps,
  `local_migration_attraction`, `local_cultural_tradition`, `manpower_to_building_owner`.
- **164 no line** (AI-blind): every `farm_capacity_from_*` and `pp_wb_levels_*`, `local_market_access`,
  `local_food_decay_modifier` (1.3.11; EU5 1.4 replaced it with `local_food_preservation_efficiency_modifier`, not yet probed), `free_building_levels`, `local_supply_limit_modifier`, `local_build_buildings_efficiency`,
  `local_defensive`, `local_repair_speed`, `can_recruit_regiment_in_this_location`, `can_build_ships_in_this_location`,
  `merchant_power_from_building`, `maximum_stockpile_capacity`, `local_monthly_prosperity`, `local_life_expectancy`.
- `Country.GetAiUtility('<modifier>', '<amount>')` (GUI, shown by the probe mod's replacement of the `ai_currency_viewer`
  window) is the country-level currency curve and does **not** equal the building term (manpower 0.01 → 0.40 there).
- Cost term changes with the country's state but not with its treasury (France 13 Sep: 0.00681/gold at 365 and at
  5,365 gold; 2 Oct: 0.00546/gold) and is slightly convex (10 / 100 / 1,000-gold probes: 0.00681 / 0.00683 / 0.00701 per gold).

### 2.4e Measured at scale: the PP AI Lab run (2026-09-28)

Test mod "PP AI Lab" = live main mod (constructor 884115fa) + measurement layer (`~/pp_ai_run/lab/gen_lab.py --sync`):
`AI_CONSTRUCTIONS_CLEAR_QUEUE_MONTHS = 1` (every queue rescored monthly), `AI_EARLY_GAME_MONTHS = 0`, queue size min 120 /
2 × locations, monthly telemetry of summed country and location modifiers into save variables, 42 carrier-pair probe
buildings in every capital (scored, never built: 200 gold, allowed only below 40 gold). New game 1337.4 → 1339.5,
26 monthly saves: 228,000 freshly scored real candidates, 5,500 probe readings per modifier from 753 countries.

**Prediction (LightGBM on building, location, market, country and telemetry features; target = log utility relative to
the country's queue that month):**

| Test | R² | Spearman in queue | Top candidate right | Starts in the model's top k (true utility) |
|---|---|---|---|---|
| unseen months, type mean | 0.23 | 0.43 | 21 % | 30 % (76 %) |
| **unseen months, LightGBM** | **0.58** | **0.80** | **65 %** | **51 % (76 %)** |
| unseen countries, LightGBM | 0.36 | 0.75 | 56 % | 47 % (72 %) |

82 % of country building starts come from the previous month's queue. Strongest predictors after building type: output
price vs default, output value, margin, supply/demand of the output, loan capacity, gold, levels of the type already in
the country, control. On probe countries, adding the probe-measured value of the candidate's modifiers raises the
in-queue Spearman from 0.68 to 0.75.

**What the probes say (value of the tested modifier on top of a 0.5 local-manpower building, relative to that
building; `~/pp_ai_run/lab/lab_probe_summary.csv`):**
- Valued in (almost) every country-month: local and global development, monthly gold income, trade-centre power, fort
  level, sailors, local population growth, max literacy, institution growth, estate max tax, research speed, crown
  power, gold to building owner. Relative value falls with country size (Spearman -0.5 to -0.75 with owned locations).
- Never valued: `local_market_access`, `local_max_control`, `local_migration_attraction`, and more `local_manpower`
  beyond 0.5 (saturated).
- Conditional: `local_monthly_food` 30 % of country-months, `local_food_capacity` 48 % (more in populous capitals,
  +0.50), `local_population_capacity` 47 % (+0.34 with capital population), `monthly_legitimacy` 47 %, harbour 45 %;
  rarely: wheat output 22 %, noble power 8 %, food purchase 7 %, monthly literacy 2 %.

**Does the known shape help prediction? (`lab_structured.py`, `lab_formula.py`)** The probe values were turned into value
curves per modifier (country + capital state → value per unit). They give every candidate a structural modifier value
Σ amount × value.
- Added to LightGBM: on unseen months, top candidate right 64.7 → 65.7 % and starts in top k 52.8 → 54.5 %. On unseen
  countries it adds nothing.
- The pure formula, 0.9^[peasants in city] × softplus(category + a·margin + b·cost + c·modifier value), reaches only
  Spearman 0.38–0.48 and top candidate 21–27 %. The fit gives cost a positive sign and the modifier value a weight of about 0.

The shape is right, but its inputs are not observed. The terms that order the queue (profit to state, estate
enrichment, Food Utility, location-dependent modifier values) are computed by the engine from quantities that a market
margin and capital-only probes do not reproduce. The next gain is reading those terms from the engine's own
breakdown (2.4f), not a better model.

### 2.4f The engine's own breakdown for every candidate (logged, 2026-09-28)

**Method.** The same term breakdown the `ai_debug` tooltip shows (2.4c) was logged for every candidate the engine
scored during one month. The tooling is in the private research repository.

The run: 1339.5.3 → 1339.6.3 in the PP AI Lab game, 161,064 scored candidates, save `pp_ai_lab_h01`. 99.5 % of the
saved queue entries match a logged row exactly on the raw utility.

**Exact facts:**
- **Saved utility = utility × 2^30** (engine fixed point). There is no gold factor on the whole utility.
- **Every term is a currency change priced on the country's currency curve.** The building's effect becomes a change of
  a currency (gold, estate enrichment, province food stockpile, conversion, estate power, …). The change is multiplied
  by a time multiplier and valued by "utility of moving <currency> from A to B".
- **Gold utility is exactly U(g) = a·ln(g + a·L)**, with L = loan capacity. The per-country fit error is 0.000, and
  b = a·L holds in almost all countries. So the first gold coin is worth 1/L, and a is about 0.18 (0.08–0.2).
  Only countries hoarding far above their buffer target (MAL, PAP) deviate.
- **Time multiplier T, one per country** (the planning horizon in months), observed from 24 to 833.33; costs can
  reach 2,400. Cost, estate enrichment and all modifier terms use T. Profit to state uses T·√min(T, 833.33)
  (GLH: T = 24 → 117.58 = 24^1.5), so profit weighs far more in long-horizon countries.
  - T is longer for countries with gold and much shorter for countries in debt.
  - It is small for large countries and for countries in deficit (FRA 42, HCN 28), median 328.
- **Cost term ≈ inherent × 1.2 × "affects self" multiplier.**
- **The cost is the real price** (`cost_check.py`). The "Costs X gold" amount equals the gold the construction actually
  charged, to 0.001 %, for 33 of the 47 country constructions started during the logged month.
  - So it is the fully modified price, as of the moment of scoring.
  - The other 14 have no candidate scored at that price. This fits queue scores being frozen at insertion: the
    utility keeps the old price, while the start pays the current one.
- **Gates on all 161k scored candidates:**
  - "Too low profit margin" multiplies 31.5 % by 0.
  - 41 % end negative; only 27 % are positive.
  - Peasant buildings in cities get ×0.9 (8 %).
  - A "Per capita factor" (×0.3 … ×300) applies to 1.4 %.

**What orders the queue (real buildings, probes excluded, 8,152 entries).** Median utility is 0.8. By share of |terms|:

| Term | Share of \|terms\| | Spearman with utility in the queue |
|---|---|---|
| Scaled modifier | 30 % | 0.21 |
| Unscaled modifier | 27 % | 0.06 |
| Gold cost | 22 % | −0.07 |
| Profit to state | 9 % | 0.29 |
| Other (e.g. "producing goods used in construction") | 8 % | 0.18 |
| Estate enrichment | 2 % | 0.30 |

Rare large terms decide the top of queues:

| Building | Term | Mean value |
|---|---|---|
| Stockade | fort / zone of control | +846 |
| Castle | fort / zone of control | +111 |
| Cookshop | scaled modifier | +229 |
| Victualling yard | scaled modifier | +124 |
| Mason | producing goods for construction | +71 |

The scripts and tables behind this section are in the private research repository.

**Food is valued by the food situation, not as a flat bonus** (`food_value.py`, `stock_curve.py`, `vy_analysis.py`).
Province food state comes from the save: the engine's `province_food` table now has `food_current`,
`cached_food_change`, `base_food_consumption` and more.

Two currencies carry food:
- **ProvinceFoodStockpile, the storage switch (precise, 2026-09-28, `stock_exact.py`, 1 June re-score rows).**
  Storage capacity counts only while **Provincial Food stockpile ÷ monthly consumption < about 23 months**; above that
  it is worth exactly 0. That rule is right in 96.9 % of cases.
  - Store fill does not matter, and production only matters through the stock.
  - This matches the design target of 2 years of storage (Jan: "2 × 12 months") and the 24-month define
    `MARKET_FOOD_STOCKPILE_TRESHOLD_MONTHS = 24.0` (vanilla and PP). The value matches; that the AI reads this define is
    not proven. Test: change the define in the lab and see whether the switch moves.
  - Within a province the value is linear in the added capacity (no diminishing return); a log form fits no better.
  - The size scales like the food term (T² × market food price × gold marginal value) times a province factor that
    falls with province size (log correlation −0.40 to −0.47 with stock, capacity and consumption). The exact formula
    is not decoded yet.
- **ProvinceFoodStockpile (earlier, blurrier view).** The currency's value is the province's food **capacity**: "from"
  equals `max_food_value`, so +400 is valued as capacity C → C + 400. No food is created. It is valued only while the
  province's **stock** covers less than about **24 months of consumption**:

  | Stock in months of consumption | Share valued |
  |---|---|
  | ≤ 20 | 98–100 % |
  | 20–26 | falling |
  | over 30 | 0 % |

  **How full the store is does not matter.** Valued cases are often half-empty stores (log correlation of value with
  fill −0.17). The AI pays for capacity the province cannot use yet.

  The value per unit of T falls steeply with the province's size: about capacity^−1.3 × consumption^−0.4 ×
  added^0.5, which explains 54 % of the log value. On top of that sits a per-country factor (about 100× between
  countries).
  - +400 on a capacity of 130–500 is worth 1–9 per T, i.e. hundreds to thousands of utility.
  - +400 on a capacity of 4,000+ is worth 0.001–0.1 per T.

  Define `AI_PROVINCE_FOOD_STOCKPILE_UTILITY` (vanilla 0.1; PP 0.50 in these measurements, 0.15 since 2026-09-29) is
  "utility for province food stockpile modifier, upper limit based on total province food consumption change". It
  weights this currency: at 0.50 storage lines made up 93-98 % of the AI value of the Victualling Yard, cookshop and
  market village in the 1337-1398 run, so PP lowered it.

- **LocationFood.** Two things move it:
  - the `local_monthly_food` modifier;
  - a separate top-level **Food Utility** term: the building's output of goods with a food value (`local_food`
    food = 1, raw fish/rice), converted to monthly food.

  It is valued in about 42 % of positive changes, mostly where the location's food is low. Negative monthly food is
  penalised only when the province store is under about 65 % full or losing food fast (32 % of cases, small).
  **Victuals have food = 0**, so the victualling yard's output never counts as food. Cookshops, public kitchens,
  forest-village provisioning and fisheries do get Food Utility.

**The LocationFood term as an equation** (`lf_curve.py`, 22,163 monthly-food nodes of the month):

  V_food = T × c × (max(0, L + ΔF) − L)

- L is the location's LocationFood level, never below 0.
- ΔF is either the `local_monthly_food` amount, or, for the Food Utility term, the building's monthly output of goods
  with a food value × that food value (cookshop ≈ 19–25).
- T is the country's time horizon.
- **The value is linear.** c is one number per country (72 % of countries within 1 % across all their locations and
  provinces).
- **Solved** (`lf_exact.py`, 94 % of 904 unrounded rows within 3 %, median ratio 0.99):

    **c = T × P_food × a / (g + a·L)**,  so  **V_food = T² × P_food × ΔF × a / (g + a·L)**

  - P_food is the market food price of the location's market (PP: 0.00987–0.00993, since market food is off).
  - a / (g + a·L) is the marginal value of gold from the exact gold curve: g is gold at scoring, L is loan capacity.

  So the engine prices a month of food at the market food price, sums it over the horizon (× T), and values it as
  gold at the current marginal value, over the horizon again (× T). **Food scales with T², profit with T^1.5.**
  No food define appears in this term; the market food price does.
- **Losses are valued exactly like gains** (ratio 1.00 in the same location), but only down to L = 0. So
  `FOOD_NEGATIVE_IN_PROV_UTILITY` (PP 0.5) does not act in this term.
- **L is the location trigger `food_production`.** Checked in game: Bourganeuf 17.00004 logged vs 16.99–17.01 by
  console trigger; Brosse 36.28324 vs 36.27–36.30. In the interface it is the location Food tooltip line
  "Monthly production of +36.28": gross production, before Food Decay and Pop Food Consumption (both shown per
  location). The location trigger `food_consumption` reads 0, so it does not measure pop consumption.
- **The on/off switch in game terms** (`food_gate.py`, 10,669 nodes of the 1 June re-score): food counts only while the
  province's monthly Provincial Food change **without Food Decay** is negative (save: `cached_structural_food_change`
  < 0). This is right in 97.3 % of cases, and the misses sit near zero.
  - The save's `cached_food_change` (what the province tooltip shows as the monthly change) equals the structural
    change minus Food Decay.
  - Food Decay is about 1.5 % of the stockpile per month: exactly 0.0150 in full stores, 1.5–2.1 % elsewhere.
- Earlier empirical view of the same switch (store fill, food change), kept for reference:

  | Province state | Food valued |
  |---|---|
  | Store fill under 50 % | 63–69 % |
  | Store fill 50–75 % | 30 % |
  | Store fill 75–90 % | 7 % |
  | Store fill over 99 % | 0.4 % |
  | Losing over 50 food/month | 66 % |
  | Balanced or gaining | ≤ 10 % |

**Victualling yard, 273 queue entries:** median utility 10.8, p90 336.
- `+400 local_food_capacity` explains 70 % of the spread between yards. It is a heavy tail: the median food-capacity
  value is only 1–3, a few yards get several hundred.
- Sailors explain 10 %, profit to state 4 %. The −20 food adds nothing measurable.

No random jitter: the terms sum exactly to the saved utility.

**Population capacity (`local_population_capacity`, 70,306 nodes of the logged month).**
The capacity step is exact (to − from = added, in thousands). Two paths, switched by the location's fill before the
building:
- **Pop ≥ 90 % of capacity** (free land 1 − pop/capacity ≤ 0.10, sharp in the data):
  **V = `AI_LOCAL_POPULATION_CAPACITY_UTILITY` × T × Δcapacity**. The define is vanilla 0.01; PP sets 0.003 since 2026-12-24.
  Ratio 0.0100 in 10,836 nodes. There is no gold marginal, food price or country size in it; only T. Negative
  capacity (footprint) costs the same per point.
  - **Confirmed:** the define counts when pop ÷ capacity > 0.90000 (5-decimal precision), or when capacity is 0.
  - **The 0.9 is a fixed engine threshold, not a define:** mods can change the value per point, not the switch.
- **Pop < 90 % of capacity:** the define part is 0. The only value comes from the change in the scale of the
  `available_free_land` static modifier (scale ≈ 1 − pop/capacity), valued through that modifier's contents.
  - In PP these are migration attraction, peasant food consumption, tribesmen growth and RGO output +30 %, and most
    of them are AI-blind.
  - The result is 30–100× smaller per point (median ratio 0.0001–0.0006). 15 % of these nodes, and most nodes
    without the child line, are exactly 0.
- In gold terms: cost is valued at about 1.2 × T × a/(g + a·L) per gold, so 1k capacity at capacity ≈ 0.046 × (g + a·L)
  gold of build cost. That is a few gold for a poor country and tens of gold for a rich one.
- Only 15 % of the month's capacity nodes were on the define path: in 1339 most PP locations sit well under capacity
  (median fill 0.4).

**Which modifiers the AI values: the complete list** (`docs/data/ai_modifier_valuation_all.csv`, 260 modifiers).
The first three groups come from every modifier line of every candidate scored in the logged month; the AI-blind group
comes from the probe run (2.4c).

| Status | Count | Meaning | Examples |
|---|---|---|---|
| always | 33 | valued in ≥ 95 % of candidates | manpower, sailors, development, trade-centre power, institution growth, max literacy, gold to owner, pop growth, fort level, research speed |
| conditional | 51 | valued only in some situations | population capacity (pop > 90 %), food capacity (stock < ~24 months), monthly food (province losing food), goods output modifiers, max control, garrison size, legitimacy, harbour, estate power |
| never | 16 | line shown, always 0 | desired pops (all estates), migration attraction, manpower to owner, maritime presence, some output modifiers (legumes, fibre crops, tea, sugar, coffee, horses) |
| ai_blind | 160 | no line at all | every `farm_capacity_from_*`, every `pp_wb_levels_*`, market access, food decay, free building levels, supply limit, stockpile capacity, merchant power from building, prosperity, life expectancy |

**Goods output modifiers** (`local_<good>_output_modifier`) are valued where the location produces the good:
- 78–100 % of the time when the location's RGO is that good;
- about 0–5 % elsewhere, except goods that buildings also make there (wheat 24 %, millet 32 %, livestock 42 %,
  fish 56 %).

So an output bonus on a building helps the AI only in locations that already make that good.

**How a goods output modifier is valued** (9,394 paired lines of the logged month; `outmod_*.py`). An output modifier
on a candidate counts twice. Both parts are gold per month, valued like profit (× T^1.5 on the gold curve).

1. **The modifier's own value** (the line under "Scaled/Unscaled Modifier").
   - Measured: value ÷ (T^1.5 × monthly gold × gold marginal) = 0.999 (median).
   - Its monthly gold is exactly linear in Δmodifier × price ÷ (1 + current modifier) within a location and good
     (spread 0.004 %).
   - **Its base is not decoded**, i.e. which output and which shares it counts.
2. **"X profit to state from <good> output"** (confirmed in the engine), added straight to the total utility:
   - Δmodifier × market price × base output of the good in the location. Base output = the location's RGO output of
     that good plus the output of the country's own buildings there making it, divided by the current output
     multiplier (1 + modifier).
   - × the state's cut: summed over the location's pop types, each type's share × the state's cut for that pop type.
     This is the in-game estate, crown-share and tax split, so it depends on the pops.
   - 0 where nothing of the good is made.

Part 1 ÷ part 2 differs by location and also between goods in the same location (median spread 37 %). So the two
parts do not use the same base; how they relate is open. Consequences that hold either way:
- No value where the good isn't produced.
- +10 % adds 10 % of the unmodified output, so there is no diminishing return from stacking.
- The value scales with the good's price and the location's production.
- The value scales with T^1.5 (the country's horizon) and the country's gold marginal.

**How a food consumption modifier is valued** (`local_clergy_food_consumption`, the only one on candidate buildings in
the logged month: 197 lines; `consumption_*.py`).
- It is turned into a change of the **LocationFood** currency, the same one as monthly food:
  **ΔF = −Δmodifier × pop of that type in the location (k) × that pop type's `pop_food_consumption`**.
  - Clergy in PP: 10. The fit is ΔF / (Δmod × clergy k) = −9.9999 where the save's pop matches the logged month.
  - It uses base consumption only: the location's current consumption modifier does not enter.
- It is then valued exactly like food (value ÷ (T² × food price × ΔF × gold marginal) = 0.999). It gets the same
  switch: it counts only while the province's food change without Food Decay is negative (26 of 197 lines), and only
  down to LocationFood = 0.
- More consumption is a loss. Less consumption would be a gain of the same size.
- `AI_POP_FOOD_CONSUMPTION_MODIFIER_UTILITY` (vanilla −0.05) does not enter this value; changing it does nothing
  here.
- Inferred, not measured: the other `local_<pop type>_food_consumption` modifiers work the same way with their own
  pop's consumption rate. None were on candidate buildings that month.

**Food price ×10 counterfactual** (`food_price_x10.py`).
- The lab month ran at market food price 0.0099. `pp_defines_adjustments.txt` now sets FOOD_PRICE = 0.10.
- The LocationFood part of each breakdown is linear in the price, so it was scaled by 10. Storage, profit and the
  on/off switch were left as logged.
- 38 of 576 countries change their top candidate.
- 872 rejected candidates turn positive.
- Taverns and cookshops move up. Victualling yards and granges move down relatively, because their value is mostly
  storage, which does not scale with the price.

**Production method switches** (`pm_switch.py`, consecutive monthly lab saves, margins at the earlier month's prices).
- About 1.4 % of method slots switch per month.
- Non-food → non-food: 81 % of switches go to the higher margin.
- Non-food → food: 99 % go to the higher margin.
- Food → non-food: only 4 % go to the higher margin. The AI leaves food methods even when they pay more, and these
  switches happen in provinces that are not in food deficit.
- **Rule (EU5 1.4, decoded and measured 2026-10-02).** Once a month, per country, building type, market and method
  slot with more than one method:
  1. The AI picks a favourite: among the methods whose inputs are in the market, the one with the highest market
     access × (output value − input cost); ties go to the method listed later. "In the market" means, for every
     input, supply (production + imports) + stockpile ≥ the amount one level uses. Demand is never subtracted, so a
     market in deficit still counts. If no method has its inputs, the method with the largest output, else the first.
     **While picking it ignores research, `potential`, `allow` and `location_allow`.**
  2. It walks that country's buildings of the type in that market in random order. Buildings whose location does not
     allow the favourite are skipped. The first one that allows it decides: if it is not on the favourite it switches
     (from another method with inputs only when the favourite earns at least `PRODUCTION_METHOD_AUTO_SWITCH_MARGIN`,
     10 %, more); if it is already on the favourite, nothing moves this month.
  - So at most one building moves per country × type × market × slot per month, and it slows down as the conversion
    proceeds: N buildings take about N × (1 + 1/2 + … + 1/N) months (5 ≈ 1 year, 10 ≈ 2.5 years, 50 ≈ 19 years).
    Switching back runs at the same rate. (Inferred from the code, not measured in game.)
  - **Gates on methods only block the move.** There is no fallback to the best allowed method, and nothing moves a
    building off a method that stopped being allowed. Where the locked method is the favourite, buildings stay on
    whatever they run. Only this switcher ignores gates: the build valuation, the profit gate and the player's method
    choice respect them. For the player a gated method is disabled with the failing condition in its tooltip, but a
    building that already runs it keeps it when the condition turns false; no part of the engine re-checks running
    methods (read from the code, not tested in game).
  - **`location_allow`** (new in 1.4, location-scoped trigger on a method) works the same way. It is safe when the lock
    matches input availability (vanilla's Fortress Granary: "this market produces wheat" on the wheat method) or when
    the slot has only two methods (where the lock says no, staying on the other one is the right answer, as long as the
    building starts there). A condition that can turn off while a building runs the method does not take it off.
- **Methods without an output all score 0.** Input cost is never looked at. Maintenance-only buildings (field
  management) therefore always get the LAST listed method whose inputs are in the market, whatever its price or
  shortage; they leave it only when its good is gone from the market (no supply and stockpile below one level's need).
  The 10 % margin never blocks them (0 vs 0).
  - Measured on the observer run 1338-1437 and h02: 99.97 % of about 6,800 field managements run Marling (last
    listed), although at market prices Field Stewards is about 25 % cheaper for 99 % of them. Folding is never used.
  - The only switches in 97 years were 2 buildings in Tongatapu (no livestock there), which flip Marling ↔ Stewards
    as stone comes and goes.
  - To steer the choice: list order (last wins) or input availability. A gate on the last method freezes buildings
    instead of moving them to the next one.
  - Idea, not built: a dummy input good that is only supplied while a condition holds would switch a maintenance
    method on and off with that condition, but market-wide (not per location), at the slow rate above, and off only
    after the good's stockpile falls below one level's need.

**Fishing villages are not AI-built.**
- Zero AI constructions in the lab month.
- In Jan's game the count is flat from game start: 4,815 at start vs 4,674 buildings (7,615 levels) at 1398.3.6.
  They come from start placement.
- Queue utility median is 0.24. Their +0.5 population capacity is worth about 1.2, but only in locations over 90 %
  full (see above).

### 2.4d Utility terms and what the AI cannot value

- Utility terms (the `ai_debug` tooltip labels): *Unscaled Modifier* (`raw_modifier`), *Scaled Modifier* (`modifier`, scaled by
  employment), *Capital Modifier*, *Capital Country Modifier*, *Market Center Modifier*, *Profit to state*, *estate
  enrichment*, *Export profit*, *Expected profit from scale of production*, *Food Utility*, *Missing pop need*,
  *Missing military goods need*, *Producing / Consuming Input Goods Shortage*, *No market access*, *Per capita factor*,
  *Peasants in city*, *Location rank modifier*, *Upgrading Building*, *removal of obsolete upkeep*, *loss of
  satisfaction*, *Costs*, *Upgrade Cost*, *Too low profit margin*, *Profit Margin Multi*, *Maintenance Leeway*,
  *Available Maintenance*, *Build Queue Size*, *Gold Buffer Target*, *Proximity Candidate*.
- Each modifier is valued through the **AI currency** system (per-modifier "currency", *Time Multiplier*). The value of a modifier depends on the country's own
  state (how much it has and needs), which is why the same building scores so differently per country.
- **Modifiers the AI cannot value** (`ai_currency_misses` console command → `docs/ai_currency_misses.log`, hits in
  this run): `local_food_decay_modifier` 6,387, `free_building_levels` 5,198, `local_supply_limit_modifier` 3,545,
  `local_build_buildings_efficiency` 3,440, `local_construction_speed` 3,439, **`pp_wb_levels_irrigation_systems`
  1,837, `pp_wb_levels_field_management` 1,766, `pp_wb_levels_irrigated_fields` 877, `pp_wb_levels_incamisana` 34,
  every `farm_capacity_from_*`**, `merchant_power_from_building` 1,093, **`local_market_access` 567**,
  `local_marketplace_building_levels` 408, `maximum_stockpile_capacity` 73, `local_province_food_sales/purchase_output_modifier`,
  `pp_land_available`, `pp_province_food_storage_months`, the `local_<good>_output_modifier`s. A building whose point is
  one of these gets no utility for it; the AI builds it only for its other terms (profit, employment, capacity).
  `local_population_capacity` is **not** missed (valued).
- Console: `ai_currency_viewer` opens a window with each currency's utility curve; `dump_data_types` writes the GUI
  data functions to `logs/data_types/` (`Country.GetAiUtility(Arg0, Arg1)` returns the AI's valuation string of a
  modifier: the way to read per-country valuations from a test GUI).

**Not yet exact.** Still open: the formula of A and B per building (the modifier valuation), the exact K. The fastest
way to exact coefficients is a define sweep (each `NAI` utility define changes one term: `AI_GLOBAL_BUILDING_COST_UTIL`,
`AI_DEVELOPMENT_UTILITY`, `AI_PROFIT_MARGIN_TARGET`, `AI_GOLD_COST_UTIL_FROM_LOW_PROFIT_MARGIN`,
`AI_UTILITY_PER_CAPITA_*`, the shortage factors) with the same clear-and-rescore method; defines hot-reload in debug
mode but need a mod in the active playset to carry them. Next console experiments: a finer treasury grid around K,
loan capacity changes, and market prices via `stockpile` per good.

### 2.4g Farms in Jan's game (save 1398.3.6, FOOD_PRICE 0.10; `hook/farms_*.py`)

Measured from the save's queues and running constructions. The save has no term breakdowns.
- **In practice only countries build farms.** At the time of this run every crop farm was `forbidden_for_estates`.
  Since 2026-10-03 the crop farms are open to estates (`config/crop_farms.toml`), yet in run ebdb631e (2026-11-02,
  99 five-year saves) estates still paid for no crop farm, herd, Tavern, Cookshop or logistics building. Until
  2026-11-22 fifteen of the 241 production buildings were banned for estates (the sheep and orchard lines, Stud Farm,
  Camel Stud, the English royal forest, the fishing village and its Net Curing Yard, both forest villages, the Rural
  Clothmaker and the Rural Glassmaker); since then every production building is open to them.
- Running country constructions (started within the last year): horse breeders 43, fruit orchard 31, millet 28,
  wheat 23, legume 20, cattle 16, rice 8, fibre crops 6, hurdled sheepcotes 6, others 1–2.
  - Horse breeders stand out: 43 constructions against 508 existing buildings and 58 queue entries.
- **Farms are average queue entries.** Their median utility equals the country's median entry (relative log10 −0.01
  to −0.1), and they are rank 1 in only 3–18 % of queues.
- **The price of the farm's good does not order them.** The correlation of relative utility with price ÷ default price
  is −0.02.
- Farm entries in provinces losing food (27 % of provinces) are in the country's top 3 in 45 % of cases, against 29 %
  elsewhere. Horse breeders, which have no food effect, show the same shift, so this is not clean evidence of food
  valuation.

Expected from the valuation rules and the farm definitions (inferred, not measured on these farms):
- **Population capacity.** Crop farms carry `local_population_capacity = -5`; cattle, horse and sheep farms carry −2.
  In a location over 90 % full that costs 0.01 × T per point: about −15 utility at T 300 for a crop farm, −6 for the
  others. Below 90 % it costs nothing.
- **Food.** `local_monthly_food +1.5` and the provision method's local food count only in provinces losing food, with
  the 10× food price.
- **AI-blind:** `farm_capacity_from_*`.
- **Cross effects:** the legume and cattle farms' output bonuses for other crops count only where those crops are
  produced.

### 2.4h The AI's food slider (budget; save 1398.3.6, confirmed in the engine)

The food slider (`FoodMaintenance`) is set by the AI's budget routine, which sets all ten sliders. There is **no
utility valuation**: no currency and no food need enter it. It depends only on the country's saving mode (save:
`ai_memory.saving_mode`; engine table `country_ai.saving_mode`, `slider_*`).

| Saving mode | Countries | Food slider |
|---|---|---|
| none (normal) | 1,688 | always 100 % (fixed) |
| Low | 576 | 100 % (all but 3) |
| High | 170 | computed from the budget: 79 % sit at the 10 % floor, 12 % at 100 %, the rest between (mean 24 %) |

High saving mode:
- Rule: slider = min(1, 0.8 × free monthly money ÷ cost of a budget item at 100 %), at least 10 %, and that spend is
  taken from the free money before the court slider.
- The budget item it divides by is the **diplomatic** slider's cost, not the food bill. That looks like an engine
  quirk.
- In the same mode the AI sets the colonial, exploration, cultural and diplomatic sliders to 0.
- Province food shortages never raise the slider.
- In PP the slider barely matters: markets hold no food (FOOD_CAPACITY_FACTOR 0), and the bill is kept near 0 by
  `food_purchase_efficiency`.

### 2.4i Profit, the profit-margin gate and the whole utility (h02 run, 2026-09-29)

How the AI estimates a building's profit (confirmed against the logged breakdowns):
- It takes one level of the building. For every production-method group it picks the most profitable method among
  those allowed in the location whose inputs the market can supply. The groups add up.
- One method's profit = market access × (output × (1 + output modifiers) × market price − inputs × market price).
  Market access is clamped to 0..1. A good from another market is priced at its minimum price.
- A building that already stands in the location is judged by its active methods instead.
- The profit is split by the location's pops:
  - the state gets each pop type's share × its estate tax rate (at most 35 %) × a location factor × 0.95;
  - the estates get the rest ("estate enrichment").
  - So the state's share is the same for every building in one location. It is not tied to the building's own
    workers.
- Profit is valued as gold: √T × monthly profit on the gold curve, weighted by T·√T.

The **"Too low profit margin"** gate (utility × 0) hits about half of all candidates:
- It applies to buildings that produce goods whose margin is below **AI_BUILDING_PROFIT_MARGIN_THRESHOLD** (vanilla
  1.2, measured here; PP sets 1.05 since 2026-09-29 because many PP methods are tuned near break-even; EU5 1.3 called
  this define AI_BUILDING_PROFIT_THRESHOLD). Margin = revenue ÷ input cost.
- **EU5 1.4 (checked 2026-10-01 in the 1.4.0 beta):**
  - The define was renamed. The old name, **AI_BUILDING_PROFIT_THRESHOLD** (vanilla 0.25), is now a second gate on the
    **raw profit**: the profit estimate below (best method per block, × market access, summed over the blocks, one level,
    gold per month, before taxes and control). A building is gated when the margin OR the raw profit is too low.
  - **Extra levels are gated like new buildings** (measured 2026-10-02 in a 1.4 game). The only candidate that skips both
    checks is a building that replaces its `obsolete` predecessor in the location (cloth workshop over cloth guild, fort
    over stockade); it gets AI_UPGRADE_BUILDING_UTILITY (0.001) on top instead. Example: in markets where wheat sat below
    1.05x its base price, every Wheat Farm candidate scored 0, also the 958 at locations that already had a farm; no
    farm was queued there although almost all of them were below their level cap. (1.3.11 long runs had seemed to show
    ungated expansions; that does not hold on 1.4.)
  - PP's per-level profits are small (labour is paid in the methods): median about 0.27 gold at base prices against
    about 0.66 in vanilla. A raw minimum of 0.25 would close about half of PP's producing buildings at base prices
    (vanilla: a fifth of its own), the old 1.05 line nearly all (178 of 200). PP therefore sets the margin define to
    1.05 and switches the raw-profit gate off (-1000), so 1.4 gates like 1.3.
  - **Which method decides (rechecked 2026-10-01):** still the last block that writes a margin, and a one-method block is
    still always read, so PP's gate legs decide exactly as before. Inside a block with several methods, 1.4 no longer
    takes the last listed method but the block's **best** one (highest profit, ties to the later; an output-less best
    writes 0). Which methods are looked at is unchanged (allowed, researched, inputs on the local market; no market:
    one-method blocks only), and so is the profit sum. At base prices this changes the gate method of 2 of 203 PP
    producing buildings (Cookshop, Public Kitchen: regional dishes in one block, same margin), the margin of none.
  - The method switcher (below) keeps its scoring (output-less methods score 0, the last listed available one wins);
    1.4 adds a 10 % switch margin and the method key `location_allow`.
- The margin that counts is that of the **last** method the estimate looks at, not the best one. It walks the
  `possible_production_methods` group, then every `unique_production_methods` block in file order, and inside a block
  the methods in listed order. A block with one method is always looked at; in a block with more, a method is looked
  at only if it is allowed and the local market supplies all its inputs. Methods without an output good are skipped.
- A method locked behind an advance that is not researched counts as not allowed. If no method writes a margin the
  gate reads 0 and closes; a location outside every market prices its goods at 0, so its production buildings are
  always gated.
- Method order changes nothing else about the build decision: the profit estimate takes the best method of every block
  whatever the order.
- PP builds on this since 2026-09-29: every production blueprint names its gate with `gate_method:`, and
  `ppc gate apply` puts that method's block last and the method last in it (base blocks first, the blocks that follow the
  province store last, the rest by output value; `constructor.toml` `[production_gate]`, test
  `tests/test_production_gate.py`). New, upgraded and game-start buildings take in every slot the best allowed method
  whose inputs are in the market, else the allowed method with the largest output, else the slot's first method (EU5
  1.4.9, tested in game 2026-11-22; it was read as "the first method" from a 1.3.11 test).
- **Gate leg (2026-09-30).** From 09-29 to 09-30 farms, fisheries, orchards and forest villages gated on **Provision**,
  which buys the building's own crop: the dearer the crop, the lower the margin, so the AI stopped building new farms
  exactly when their crop was short (h03 lab run: new Wheat Farms 0 % gated at wheat 1.05-1.25, 89 % at 1.7-2.2,
  96 % above; millet 97 % above twice its base price). Since 2026-09-30 every building with a market main good ends
  in a **Market** slot with one method, **Market Sales**: a little of the main good (worth 0.01-0.02 gold per level)
  for a floor-pinned dummy, balanced at margin 1.0 at base prices (`[production_gate.leg]`). A one-method block is
  always read, never skipped for research, triggers or inputs, so this leg alone decides the gate for new buildings
  and extra levels: margin = (1 + output modifiers) x the main good's market price / its base price. The AI builds
  when the good is dear, first on land with output bonuses, and stops when it is cheap. Buildings without a market
  good (cookshops, logistics), storage-leg gates (grange, tavern) and goods the gate never applies to keep their own
  gate. Evaluator check (300 places of h02, wheat price scaled): old gate 7 % gated at 0.6x, 85 % at 2x; leg 73 % at
  0.6x, 27 % at 1x, 5 % at 2x.
- A building never gets gated when an output good has `ai_rgo_expansion_priority` > 0 (vanilla: clay, iron, gold,
  silver, stone, lumber, masonry). Only output goods count, never inputs. The same setting adds a shortage bonus
  ("Producing <good> used in construction": (local demand / supply - 0.8) x priority per unit, when positive) and an
  extra AI value for `global_<good>_output_modifier` (last month's production x priority). It does not touch RGO
  expansion. PP sets all seven to 0 (2026-10-09), so every producer follows its Market leg.
- This predicts the gate for 90 % of candidates. Taverns are the main exception (half of them are gated and the rule
  does not tell which).

Horizons:
- Every currency is valued over T' = min(T, 833).
- The building cost uses the country's full T, which can reach 2,400.
- Gold is valued on the log gold curve; every other currency is linear in its amount.

The rebuilt utility (cost + profit + estate enrichment + every modifier's currencies, times the gate, 0.9 for peasant
buildings in cities and the per-capita factor):
- On 46k candidates of the h02 run it matches the engine within 5 % for 90 % of them (measured against the size of the
  candidate's terms).
- It orders each country's candidates like the engine (rank correlation 0.99).
- Each country's per-currency rates (manpower, sailors, merchant capacity, estate power, static modifiers, food
  stockpile) are still read from the run, not computed.

### 2.5 Where (verified, queue of 1340.8.14)

Percentile of each queued location inside its own country (0 = the country's top location, 0.5 = middle; countries
with ≥ 5 locations, 4,000+ candidates):

| Placement | Building types | population / development / market access |
|---|---|---|
| Country's top towns | cloth, fine cloth, glass, jewelry, tools guilds, winery, hired labour yard, clay pit, bridge | 0.05-0.2 / 0.05-0.2 / 0.05-0.35 |
| Populous, any development | rural glassmaker, rural daywork yard, forest/fishing village, irrigation | 0.15-0.3 / 0.3-0.5 |
| Anywhere | cookshop, tavern, mason, tar kiln, rural clothmaker, market village, field management, land clearance | ~0.5 / ~0.5 / ~0.5 |

### 2.5b Rural producers next to a town (verified 2026-11-01)

The AI scores a rural-capable producer (`rural_settlement = yes`) 0 at a rural location whose province has a town of the
same owner, when a method of it makes a good that a method of a town-only producer also makes and both buildings are
available to the country that evaluates it: the advance researched if one unlocks the building, and `country_potential`
passes. That country is the builder, not the location owner, so a foreign building goes by the foreign country. Town, city
and megalopolis all count; a town of another owner in the same province does not.

- Every method counts: active or not, main good or side good. One side method shuts the whole building out.
- No `ai_construct_weight`, price or shortage opens it. A market whose only free sites are such locations gets no
  entry, so it looks as if the AI ignores the shortage.
- When it starts depends on the town-only producer:
  - For everyone from day 1, because one of them needs no advance and has no condition: dyes (dyes guild), logistics
    (transport office, coastal shipping office), leather (tannery), wine (winery), saltpeter (saltpeter guild), cloth, glass,
    jewelry, beer (brewery), pottery, manual labor (hired labour yard).
  - Once the country researches it: incense (perfumery), silk (silk guild; the ablaq palace does not count, a variable gates
    it), medicaments (apothecary), tools and weaponry (the guild advances).
  - Only for countries that can use it: slaves, for non-Christian countries (the slave market's condition).
- Measured over run 97f9d39a (1342-1837): iron mines gained 2 of 1,464 levels at such sites, other rural producers keep
  a median 83 % of their rural levels there. The iron mines' ochre method (dyes) was the only cause; it is gone since
  2026-11-01, like the pigment method of the mercury tiers.

Check a new method's good against the town-only producers. `tests/test_rural_town_goods.py` fails on any pair of a
rural-capable building and a good a town-only building also makes, whatever advance that building needs (a country can
research it later), unless it is listed in `[rural_town_goods.allowed]` (`constructor.toml`).

**Opening a pair (2026-12-22).** The rule reads one thing about the town building: the missing `rural_settlement = yes`. A
town-only maker listed in `[rural_town_goods] opened` carries that flag plus
`location_potential = { NOT = { location_rank = location_rank:rural_settlement } }`: it stands exactly where it stood (the
game takes `location_potential` buildings away on an owner change only where the rank fell too, as it does without the
flag), and the rural makers of its good are scored next to towns again. Opened: the two town logistics offices, which shut
every River Boatmen's Yard, Carrier Inn and regional carrier house out of the provinces with a town, and the town makers of
dyes, leather, wine, saltpeter, medicaments, incense and silk, which did the same to dye plantations, forest villages (they
have a leather method), vineyards, saltpeter beds, herb and incense gardens and sericulture. Still shut, as meant: the rural
versions of town crafts (cloth, glass, beer, jewelry, pottery, tools, weaponry) and the daywork yard. Test game from the 1777
save of run f934fde2, five years, levels at rural sites with a town in the province: logistics 402 -> 972, managed forest
villages 446 -> 834.

### 2.5c Short market weight (tested 2026-11-02)

Why shortages sit: the AI's score counts about a third of a site's real profit and turns positive at about 4 years of real
payback, whatever the price between 0.3 and 1.0 x default; most short markets' sites are narrowly negative on cost. Only 33 of
224 producers had a weight that read a price at all. So every producer now gets, as the last line of its
`ai_construct_weight` (finalize, `market_short_weight.py`, `[market_short_weight]`), for its main good:

    20 x clamp(1 - market stock / monthly market demand) x clamp(owner tax base / 2000)     where market demand > 1

Full at an empty market, 0 from one month of stock. The weight is added after the engine's multipliers, so it tips sites that
were narrowly negative in short markets; sites the engine scores exactly 0 (profit gate, 2.5b) stay 0. The tax base part keeps
small countries with idle gold from building on it. Main good = the good of the building's market leg, else its largest
output by value.

Tested on the save of a run against the same save without it (same mod otherwise):

- 10 years from 1652 (the worst shortages of a run), five checkpoints: markets under band 20.1 -> 16.4 %, unmet demand 7.7
  -> 6.3 %, in-glut goods unchanged, trade share +0.8 points, standing levels +0.2 %, new levels +8 %, running constructions
  +13 %, treasuries +2 %. Levels above control staff and earn like control's own new levels. All five checkpoints moved the
  same way; one save swings about 3 points on its own.
- 4 years from 1752 (calm): nothing moves beyond noise, the term sleeps when markets are fine.
- No visible change in tick time; no script errors on the reads.
- 100 years from 1597 against the run's own saves, ten checkpoints: under band 12.4 -> 8.4 % (lower at 8 of 10; worst year
  24.5 -> 14.9 %), thin 25.2 -> 23.1 %, unmet 4.7 -> 3.4 %, over 5.4 -> 5.7 %, trade share 26.1 -> 26.4 %, levels +3.2 % at
  the end, running constructions +12 %, treasuries -5 %, closed levels 4.8 -> 4.9 %. Biggest gains: cannons, firearms, copper,
  naval supplies, paper, coal, tools, weaponry, salt, tea. The cost: a few small goods with a world glut still build where
  one market runs dry (pearls, saffron, lacquerware, mercury, silk).
- Shortage moves from "under" to "thin" (under a month of stock but demand nearly met); 10 years do not lift it to a
  comfortable stock.

Tried and worse: price instead of stock (fewer short-market builds), payback on the recipe (builds goods in band), scaling by
the building's price (no gain on firearms and cannons), `AI_ignore_available_worker_flag` (one year: +33 % constructions, no
band moves, a boom).

What it cannot do: no same-market weight brings tea, coffee, cocoa or amber to a market without sites; salt, wheat and fruit
are held by land or harvest, not by rank; a market behind the check for idle workers never reaches the term. Building ends
about one shortage in five; falling demand and imports end the rest.

### 2.5d One bad site hides a market (2026-12-22)

Once a year the AI goes through every building type and every market the country has land in. It walks that market's rural
sites in location order, then draws towns, and stops at the first site that does not score exactly 0. Above 0: the market is
kept and its sites are rated for the list. Below 0: the whole market is dropped for that type until the next year, however
good the sites behind it are. Shut sites (2.5b, the margin gate) score 0 and are walked past.

`important_for_AI = yes` in the building type has one effect: a negative site no longer ends the walk. Tried on all 243 buildings
with a payback term and taken out the same day (2026-12-22): the lists get 2-7 % longer, but 20 years on nothing moves (nine games
with it against nine without, all with the term's fixes and 2.5b: return on workshops, mines and mills 0.0 % +-5.0, gold built
+0.1 % +-2.1, people -0.9 % +-0.8, location tax -1.1 % +-2.2; more land improvements, less craft), and it costs about a second a
game year.

Kept markets are not rated whole either: every site that scores above 0 but below the best so far uses up a budget the size
of the country's same-type cap (1 for a country under 100 locations, + 1 per 600 gold), and the walk ends when it is spent.
In the lists of run f934fde2 38-44 % of the rural entries come from the lowest third of a market's location ids (33 %
without the rule), 23-29 % from the highest.

That budget is the cause of the tilt, and lifting it gains nothing (2026-12-22, three 20-year games each from 1502, 1652 and
1777). With `AI_ALLOWED_PARALLEL_SAME_TYPE_CONSTRUCTION_RATIO` 0.2 instead of 0.02 the lowest third gives 31-35 % of the entries
and the highest 31-33 %; the AI upgrades more farms (farm gold +17 %) and builds a little less craft, the gold built from 1652
and 1777 stays the same, and what it buys returns no more (-4 % +-8), people +0 % +-1. 0.06 does less of the same. The define
stays vanilla.

## 3. Estates (verified)

- An estate does **not** use a queue. It keeps **one planned project** (`estate_manager.database.*.building` +
  `location`, or a road): in 75-90 % of estate starts the save a month earlier had exactly that building at exactly
  that location as the plan.
- It starts the plan once its **own treasury** allows: nobles never build below 50 gold; with a plan they start in
  ~5-6 % of months at 50-250 gold and 44 % above 250.
- Median estate treasuries 1337-1340: nobles 33, clergy 10, **burghers 2.5**, everyone else < 1. That is why nobles
  do a third of all building and the others almost nothing.
- **Experiment (1437): +200 gold to the burghers of a random half of countries: in 190 of 490 treated countries the
  burghers started a construction within one month, in 2 of 469 untreated.** They built 104 gravel roads, 32 local
  markets, 30 burgher mansions, then guilds. Burghers are not unwilling, they are broke.

### 3.1 The estate planner (EU5 1.4.9, read 2026-11-22; replayed on run ebdb631e, not tested in game)

The estates do not use the country's scored queue and never read a building's `ai_construct_weight`. Once a month an
estate without a plan runs its own planner:

1. Types: only buildings whose worker pop type belongs to the estate (nobles: noble, laborer, soldier, peasant and
   slave buildings, because the peasants estate hands its people to the nobles; burghers: burgher buildings; clergy:
   clergy buildings; tribes: nearly all), unlocked by advances, not `forbidden_for_estates`. The estate's own estate
   buildings are a separate mode, more likely at low satisfaction, and need control below
   `ESTATE_BUILD_MAX_CONTROL_THRESHOLD` (0.75).
2. Locations must have room: building levels plus constructions at most 0.75 x the free building levels, and at most
   one estate construction running there.
3. It draws random types until one has a valid location. A location is valid when it has spare peasants and laborers
   and free workers of the building's pop type, the type is allowed at that rank and passes its script conditions and
   max levels, market access is at least 0.5, the construction goods and one recipe per slot are available, the
   control share (1 - control in practice) is at least 0.2, and **every good the building produces is short in that
   market** (supply below 1.5 x demand). In a rural location every produced good must also sell at 1.5 x its default
   price or more, so nearly all estate production starts are in towns and cities.
4. The best location wins: control share / (constructions + 1) x population / (current level + 1), plus noise.
5. Cost = gold price x `ESTATE_MAX_PRICE_MULTIPLIER`. The plan starts when the estate's gold covers it, last month's
   balance is not negative, and it holds about a year of income or its comparative wealth is at the cap. A plan it
   cannot afford is kept, never re-drawn.

Consequences in PP:
- Every building that makes one of the mod's placeholder goods (Province Food, offset, logistics, manual labour,
  province food sales) fails the "short in the market" rule everywhere, because those goods have a huge supply and
  almost no demand in every market. So estates never build a staple crop farm, a provisioning herd or fishery, a
  Tavern, Cookshop, Public Kitchen, Grange, logistics building or labour yard, although all are open to them. The
  Victualling Yard makes only victuals and passes.
- Estates build where the crown is weak: 97 % of noble starts are at control 0.8 or less (median 0.44).
- The planner cannot spend a rich estate's gold: one plan a month at most, a few hundred gold each. Noble estates start
  44-79 buildings a year world-wide, 3-14 % of their income; the 50 richest hold 53-90 % of all noble gold.

## 4. Mod scripts that build or remove buildings

Flagged since 2026-09-28 with `PPBLD;...` `error_log` lines and the location counters `pp_dbg_script_build` /
`pp_dbg_script_cull` (the counters only work from commit 15d35369 on: `change_variable` on an unset variable does
nothing). Logged 1340-1373 (lower bound, error.log rotates): 449 yearly-review culls of closed levels, 239 review
taverns, 85 river boatmen yards, 27 carrier inns, 18 transport offices, 7 coastal shipping offices (logistics
builder), 96 capacity culls (81 granges). Small next to the AI: tavern levels went from 1,359 (1340) to 11,779 (1437),
almost all from the AI queue.

Since 2026-09-30 each scripted cull logs where, what and when, written from the culled building's scope before the level
change: `PPBLD;capacity_cull;<date>;<building owner tag>;<location id>;<building name>;<level before the cull>` (the log
text reaches the building through `THIS`; ROOT and saved scopes print nothing there). The capacity cull (four-yearly,
every country) only touches the farm, fishing, forestry and victuals buildings it lists, one level above their cap per
building per pulse. Saves before 2026-10-01 also carry `review_cull_closed` lines.

**The yearly closed-building review was removed on 2026-10-01.** It culled one closed level per AI location per year
(taverns exempt). Closed is not dead: the engine closes a producing building after a losing month whose utility without
the build price is below 0 and reopens it only by a 25 % lottery per AI pass (every 2-8 months by rank) and only above
utility 0.2; buildings without goods output close and reopen by the maintenance budget (next section). The cull
therefore deleted temporarily closed buildings that the AI then rebuilt at full price. Run c5c4d982:
20.1k review culls 1337-1446 (masons 6.1k, cookshops 2.6k, libraries 1.5k with ~2.7k built to keep 1.15k,
marketplaces 1.4k); run f3368e9e: culls grew from ~600 to 1,026 levels per 5 years by 1417-1422, more than bankruptcy.

### Producing buildings: layoffs, closing, subsidies, reopening (EU5 1.4; unchanged in 1.4.9, checked 2026-11-22)

- **Layoffs (monthly, every building, AI and player):** a building whose profit at full staffing is negative and that is
  not subsidised lays off `UNPROFITABLE_BUILDING_WORKERS_LAID_OFF_PERCENTAGE` of its jobs a month (vanilla 10, PP 15);
  otherwise it rehires `PROFITABLE_BUILDING_WORKERS_REHIRED_PERCENTAGE` (vanilla 10, PP 15) up to full staffing. Only
  full-staff profit counts; the number of free workers does not.
- **Who gets the workers** when a location has fewer pops than jobs: a pop type with a surplus fills every job of that
  type; otherwise the owner's employment system `priority` orders the open buildings, the highest is filled first, equal
  values share pro rata, closed buildings get none. No wage or profit test beyond what the priority script reads.
  (Read on 1.3.11; not re-read since, and nothing points to a change.)
- **The AI's close/subsidy pass** runs on the country's cadence month (every 8 / 6 / 4 / 2 months for county / duchy /
  kingdom / empire; no define). A candidate is an open, unsubsidised producing building with negative profit last
  month (at its actual staffing), not `ai_forbid_shutdown`, not estate-built. One decision per country, market and type
  per pass. The decision is the sign of the AI's score for one new level of that type at that location, without the
  build price and without `ai_construct_weight`, and gated like a new building:
  - score above 0: subsidise (no gold test);
  - score below 0: close, if the building may close (`can_close`, owned by the country, not a fort);
  - score exactly 0 (the profit-margin gate or the urbanization ban): nothing; the building keeps laying off workers.
  - Every subsidised building is rescored with the build price and `ai_construct_weight`; below 0 the subsidy ends
    (so subsidies flip on and off while one score is positive and the other negative).
- **Reopening:** each closed producing building has a `AI_CHANCE_TO_REOPEN_PROFITABLE_BUILDING` (0.25) chance per pass to
  be rescored and reopens above `AI_UTILITY_MARGIN_REQUIRED_TO_REOPEN_BUILDING` (0.20); its profit is not checked.
- **Nothing in this pass looks at workers**: not the building's staffing, not vacancies, not idle pops. Missing workers
  only stop NEW buildings (the worker check at candidate generation: about 1,000 spare peasants and laborers in the
  location, and the building's own pop type not already short there; `AI_ignore_available_worker_flag` and upgrades of
  an `obsolete` predecessor skip it). No routine closes or removes a building because workers are short.

### Maintenance budget: closing and reopening buildings without goods output (EU5 1.4, 2026-10-04; unchanged in 1.4.9)

Libraries, temples, monasteries, universities, marketplaces, armories, docks, assemblies and the like (no goods output)
are closed and reopened by the country's maintenance budget, not by profit:

- B = `AI_ALLOWED_BUILDING_MAINTENANCE` x total monthly income (plus a quarter of large surpluses above 50 gold);
  M = last month's building maintenance (`last_months_building_maintenance`; closed buildings cost nothing).
- **Close** when M > `AI_BUILDING_MAINTENANCE_LEEWAY` x B: the AI closes such buildings location by location until M is
  back at B. Once that cut is met, every remaining location still closes its first eligible building in the same pass,
  the capital included. A country in high saving mode closes already above B.
- **Reopen** when M < B (not in saving mode): location by location from the top, each reopening must keep M within the
  close line; once M passes B only that location stops, every later location reopens one more, so a reopen pass fills
  back up towards the close line.
- **Build**: new buildings of this kind are queued only while M < B and M + their upkeep fits under the close line.
  Buildings sitting closed do not count, so the AI builds more of them while others are closed.

Monthly income swings 25-45 % within a year (harvests, wars, subjects): in observer run 379f7d7a with 0.2 x 1.5,
2,604 of these buildings were closed in 1452 (libraries 435, monasteries 367, temples 364, marketplaces 361, universities
78 of 141) and ~10 % of them flipped closed every 5 years, ~9 % reopened; their maintenance at base prices was 4,525
gold a month (books -34 %, paper -24 % of world demand). Genoa closed 13 buildings in its capital when its income fell
from 75 to 49. `tools/ai_maintenance_sim.py` replays the pass on a save's countries with fitted income swings: churn
depends almost only on the leeway (closures per building per century at 0.2: 11 at 1.5, 4.7 at 2.0, 2.1 at 2.5,
1.0 at 3.0), spending and the closed share on allowed x leeway. Since 2026-10-04 PP uses 0.15 x 2.5 (vanilla
0.25 x 1.2): the same spending as 0.2 x 1.5 (~16 % of income) with ~75 % fewer closures and slower stock growth.
Observer runs 4f95382e and 1eaa2d96 (0.15 x 2.5) measured closed share 40 % -> 24-25 % and 11.4 % -> 5.9 % newly
closed per 5 years (half, not three quarters).

Since 2026-11-27 no building with a goods output can be closed either: every one carries `can_close = no` (the player
and the AI alike; the AI still subsidises, because the building stays in its pass), and a producer that loses money
lays workers off instead. For burghers the room follows the people at work (AGENTS.md "Job Room"). Not tested in
game. The closing rules above describe the engine and the runs made before that day.

Since 2026-10-05 only military buildings without goods output can close at all: every other one carries
`can_close = no` and `ai_forbid_shutdown = yes` (the AI never closed a building with `ai_forbid_shutdown`, e.g. 147k
granary snapshots in run 4f95382e), written by footprint class (`[building_shutdown.classes]`, AGENTS.md "Building
Shutdown"). Their maintenance always counts, so an over-budget AI closes its barracks, armories and forts first and
stops building new ones; had they stayed open in run 4f95382e, AI building maintenance would have been ~12 % higher
(~3.4 % of world income, worst for small countries with a university or grand palace).

### Engine paths that remove building levels (verified 2026-09-30; unchanged in 1.4.9, checked 2026-11-22)

The AI never demolishes ordinary economic buildings, and it never downgrades a building. Its own demolitions are:
- **Forts**: at peace, a fort whose zone of control overlaps a neighbouring own fort, and, when fort maintenance is far
  over the fort budget (`AI_ALLOWED_FORT_BUDGET`) six months after a war, the one fort it values least.
  `ai_destroy_weight` is read only here, so it steers which fort goes and nothing else.
- **Governor seats**: a second building with `local_proximity_source` closer than `AI_PROXIMITY_SOURCE_MINIMUM_DISTANCE`
  to another one (countries with tax base of at least `AI_LOCAL_GOVERNOR_TAX_BASE_THRESHOLD`), one per pass.
- **Town swaps**: countries whose time horizon reaches `AI_BUILDING_OPTIMIZATION_TIMEMULTI_THRESHOLD` (250) may swap two
  buildings between two towns (build both, demolish the two they replace). How often this happens was never measured.

Levels otherwise disappear through these engine paths:

- **Bankruptcy** (gold still negative after the forced estate loans): each building the bankrupt country owns in its
  own locations has an 11 % chance to be hit, whatever its type, employment or open state (a few types are exempt).
  A level-1 building is destroyed; a larger one loses a random 1 to L-1 levels, so it never disappears in one
  bankruptcy. Nobody receives gold. Bankruptcy also cuts control by a third and costs units, stability and credit.
- **Occupation**: when anyone other than the owner takes control of a location, each `destroyable_building` (Nobles'
  Mansion, Noble Villa, Festival Grounds, Free Village) burns down completely with 50 % chance; the occupier gets
  10 % of one level's price per level burned.
- **Owner change** destroys some buildings tied to the old owner and re-checks `location_potential`.
- **Events**: earthquakes, volcanoes and a few flavour events cut every building in a location by 10/25/33 % (at
  least one level).

Run f3368e9e, same-owner locations, per 5 years (1357-1407): bankruptcy 480-1,500 levels (33-64 bankrupt countries per
window; it hit all the large single-building drops such as field management 30 -> 10), scripted culls 540-850, sacks
50-70, the rest (~230-490) mostly whole small buildings and earthquakes. The save fields are `country_ai.bankrupt` and
the `location_war` table (eu5save).

## 5. 100 years (1341-1437, natural run)

| | 1341 | 1387 | 1437 |
|---|---|---|---|
| Building levels | 208,600 | 242,000 | 293,600 (+41 %) |
| Running building constructions | 1,231 | 1,620 | 1,882 |
| of them country / nobles | 788 / 382 | 989 / 483 | 1,405 / 369 |
| Country treasury median / 90th pct | 20 / 85 | 28 / 388 | 31 / 659 |

Countries build taverns first in every decade, then libraries, cookshops, granges, horse breeders, field management.
Taverns spread and stack: 1,335 locations × 1.0 levels (1340) → 4,242 locations × 2.8 levels, max 30 (1437), while
their `employed` stays ~0.001 (cookshops 1-2): the AI keeps adding levels to a building that is hardly staffed
(each built level re-queues the next one, section 2.1).
Nobles build land clearance, field drainage, irrigation, irrigated fields and masons throughout. The median country
stays at the money gate for 100 years while the richest tenth hoards.

## 6. Open

- The engine's modifier scoring behind the utility (why sergeantry beats cookshop) is not in the save. Two ways to
  measure it: a test GUI that prints `Country.GetAiUtility(...)` per modifier for chosen countries, and a define sweep
  (e.g. `AI_DEVELOPMENT_UTILITY`, `AI_GLOBAL_BUILDING_COST_UTIL`) with the clear-and-rescore method. Both need a test
  mod in the playset.
- The exact war/deficit budget rule (France builds nothing with 3,300 gold and a surplus while at war).
- Whether estate plans are chosen by the estate's own profit (nobles pick capacity buildings consistently).

## 7. Method notes

- `tick_day N` advances **2N hours** in 1.3.11 (N=366 ≈ one month, 4,380 = one year; ~5 s per month, <60 s per year).
- The game autosaves once when a `tick_day` finishes (with the monthly autosave setting): tick + autosave replaces
  manual saves. Autosaves rotate after 100; `~/pp_ai_run/watch_auto.py` copies each one out.
- Console output (`building_queue_*`, `ai_monthly_print`, trigger results) is written to `logs/debug.log`.
- Observer mode blocks `declarewar`; use `effect c:A = { declare_war_with_cb = { target = c:B type = casus_belli:cb_war_from_event } }`.
- Money: `effect c:TAG = { add_gold = N }`, estates `add_gold_to_estate = { estate_type = estate_type:burghers_estate value = N }`.
