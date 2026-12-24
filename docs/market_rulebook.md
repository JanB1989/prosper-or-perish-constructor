# EU5 market membership rulebook

Verified 2026-09-27 on EU5 1.3.11 with Prosper or Perish (Jan's playset: main mod, Community Mod Framework, Faster
Universalis), in a 36-month observer run from 1337.4.1: one save per `tick_day 15` (~29.4 days, `pp_mkt_m01..m36`),
the per-location dump `tools/markets/pp_mk.txt` from month 12 on and at the start, and the in-game market tooltip.
Code: `src/prosper_or_perish_constructor/worldbuilder/markets.py` (rules), `tools/markets/` (kit),
`food_sim.py` (`market_assignment = true`).

Toy sheet: [EU5 market attraction toy (mod values)](https://docs.google.com/spreadsheets/d/1d9oY7BfSLBmzzmUjzW9q446aRhj1T-lbK_5ap16swKs/edit)
(Google Sheet): three markets and eight locations with editable inputs, the attraction terms of section 2, the access
steps of section 3 as summed route legs, the market each location joins this tick and next month (drifting prestige,
control, development, building levels), the rules and the factor table. Two near ties show the monthly flipping of
section 4; the proposal levers (prestige weight, protection per control, flat protection) test jitter fixes.

## 1. The rule

**A location belongs to the market with the highest market attraction.** The engine recomputes it for every location
at the monthly tick and switches immediately; there is no hysteresis, no threshold and no range limit (distance only
works through access).

- The first tick after the game start moved 1,086 locations at once: the setup assignment is not the engine's argmax.
- The saved `market_attraction` is the value of the last tick; the live tooltip ("Highest Market Attraction") shows the
  current values (thisted, 1338.3.19: tooltip Lübeck 88.94 %, Oslo 88.14 %; the model gives 0.8895 and 0.8814).
- Of 3,017 locations whose best-access market is not their market, 8 would score higher there (lakes, treaty cases).

## 2. Attraction of location L toward market M

| Term | Value | Source |
|---|---|---|
| market access of L to M | 0..1 | section 3 |
| market attraction of the centre | `local_trade_center_power` of the centre location | mod since 2026-09-27: development x 0.002, market buildings (entrepot, trading hub, customs house, stock exchange, clearing house) 0.05 x staffed level, Global Trade birthplace 0.1, uniques. The measured runs had the older values: development x 0.001, building levels x 0.0004, rank (city 0.025, megalopolis 0.05), market buildings 0.1, walls 0.1, good natural harbour 0.01 (vanilla: development 0.002, building levels 0.0005). Building values are `market_center_modifier`, scaled by staffing like every building modifier (walls at 50 % staff gave 0.05) |
| attraction of the owner | `global_trade_center_power` of M's owner | prestige 0.05 x prestige/100 (vanilla auto modifier `prestige`; the mod doubles it to 0.10 since 2026-09-27, `auto_modifiers/pp_prestige_trade_power.txt`), advances, privileges (the mod removed the trade_vs_tax line) |
| language power | 0.1 x power of M's market language | `MARKET_LANGUAGE_POWER_ATTRACTION`; power 0..1 relative to the top language (`language_manager`) |
| geography | +0.2 same province as the centre, else +0.1 same area | smallest shared unit only; region, subcontinent and continent 0 |
| owner's language | +0.05 if M's language is the common language of L's owner (language of its primary culture), else +0.01 same language family | owned locations only |
| location's language | +0.05 if M's language is L's dominant language, else +0.01 same family | |
| treaties | small per country pair (+0.005 .. +0.011 seen) | `trade_to_first/second` relations; not modelled |
| protection | −(`local_trade_protection_factor` + `global_trade_protection_factor`) of L | only if L is owned and its owner is neither M's owner nor a subject of M's owner |

- Local protection is the static modifier `control`: 0.5 x control (within ±0.003), plus buildings (port authority 0.1,
  toll castle 0.05) and town rights. Country protection: mercantilism up to +0.5, reforms 0.1; 11 locations in 1339.
- The market language is the majority burgher language at the centre (save `markets.language`); dialects count as
  their language (`in_game/common/languages`: a culture may carry `english_dialect`, the market `english_language`).
- Fit, model vs saved attraction toward the current market (saved access): months 13-36 91-99 % within 0.005,
  median error 0.0002; 99.4 % within 0.001 in the save taken right after a tick (m28). Remaining: treaty flows,
  Paris (+0.1 constant, unexplained), 116 lake and sea tiles (−0.1/−0.2).

## 3. Market access

Access = 1 − transport cost from the market centre to L + `local_market_access` of L, clamped to 0..1 (tooltip:
"Base 100 %, Transportation distance to market −x %"). The cost is the cheapest path over the location graph
(`worldbuilder/market_access.py`), step by step, with K = 0.0024 per pixel (= `MARKET_BASE_DISTANCE_FACTOR` 0.006 x
0.4, the 0.4 is measured, not found in a file) and d = distance between the bounding-box centres of the two locations
in locations.png:

| Step | Cost |
|---|---|
| land → land | K d favg min(road, river); f = 1 + (topography movement_cost − 1)/2 + (vegetation movement_cost − 1)/2, favg the mean of both ends; road = 1 + the road's `market_access` if negative (gravel 0.9, navigable river 0.4, improved 0.2; positive values ignored); river 0.5 downstream / 0.8 upstream (seen from the centre), else 1 — see the river test below |
| water → water | K d favg S road; S = `MARKET_SEA_DISTANCE_FACTOR`, `MARKET_OPEN_SEA_DISTANCE_FACTOR` if either tile is open sea (no passable land neighbour) or the step joins a lake and a sea tile (measured at 0.2 / 0.4; 0.3 / 0.5 since 2026-10-05; river channels carry no roads since 2026-10-13, so a channel step is a sea step) |
| land ↔ water | (K d 0.15 + P) road; P = 0.02 x (1 − harbour suitability) if the land location is owned, has a port and the water tile is its port sea zone or a lake, else 0.1 (`MARKET_NO_PORT_EXTRA_DISTANCE`) |

- **River test** (found 2026-09-27 on 10,304 measured land edges): a land step gets the river factor when the river
  of rivers.png runs from one location into the other (traced from the sources, direction = flow) AND the straight
  line between the two bounding-box centres, the same line the distance is measured on, touches a river pixel.
  Traced and touching: 97 % charged; traced but the line misses the river: 2–6 %; line touches a river that does not
  run between them: 12 %; neither: 0.07 %. Together 97.6 % of edges right. A river along the shared border, or
  one that clips a corner, gives no factor unless the centre line crosses it. The game uses the mod's rivers.png
  (vanilla's lines fit worse), so the navigation sea-zone strips do not change it; being split by the river only
  correlates (a river through a location tends to cross its centre line).
- `local_market_access` counts only at the end location; impassable locations are no nodes.
- A location with access 0 to every market keeps the market it had (Lapland, remote lakes; the save omits its access).
- The save keeps access to the current market and to `second_best_market` (the market with the highest access,
  mostly) and `market_parent`, the previous location on the path to the current market; `road_network` holds every
  road. The saved access lags the live value by the `local_market_access` changes since the last tick.
- Fit against the saved access (1338.3.19): rules only 80 % within 0.005, 98 % within 0.05 (65 % / 94 % before
  the river test). Calibrated on the save's path tree (river class of each edge on it, effective harbour of each
  port): 99.1 % within 0.005. The thisted
  tooltip (Oslo 0.833, Lübeck 0.777, Bruges 0.677, Köln 0.669, London 0.634) is reproduced within 0.003.
- Remaining misses: long open-ocean crossings (Greenland–Labrador, Galápagos, Madeira, Palau, Tuvalu: 0.07–0.2 per
  region; the game's open-sea set differs for a few tiles), locations whose live access is capped at 1.

### 3a. Market access in Prosper or Perish (logistics, 2026-09-30)

- The base is `NMarket.MARKET_BASE_ACCESS` (vanilla 1.0, the mod 1.3): access = 1.3 − transport cost +
  `local_market_access`, clamped to 0..1. The measurements and the calibration above (and `worldbuilder/market_access.py`,
  `config/start_markets.csv`) come from saves with base 1.0; re-run `tools/markets/save_inputs.py` on a save made with the
  new base before trusting `food-sim --markets` for high-access locations.
- `unsupported_building_levels` (static modifier, scaled by the building levels above the supported ones) carries
  `local_market_access = -0.005` per count and, since 2026-10-01, `local_logistics_output_modifier = 0.0005` per count (a
  nudge for the AI to build logistics where the location is overbuilt; -0.01 / 0.001 until 2026-11-24). The engine
  applies it max(0, A - B) times: A = every non-foreign level + queued constructions (closed and employment-0 levels
  included), B = max(0, local `free_building_levels` x (1 + owner `global_free_building_levels_modifier`)). Since
  2026-11-24 (Jan) every country has +1.0 of that percent in its base values, the ages none (vanilla's +0.25 / +0.5 /
  +1.0 are cancelled in `age/pp_age_adjustments.txt`), `building_levels` (applied at the staffed sum) gives -0.5 free
  levels per staffed level and development 1 free level per point (was 0.5). So B = 2 x F0 - staffed levels (F0 = the
  free levels from attributes, rank, development, buildings) and the count is A + staffed - 2 x F0: a fully staffed
  level over the limit counts twice at half the penalty (0.01, as before), a closed or unstaffed level counts once
  (half). The 0 floor on B binds once staffed levels pass 2 x F0; from there each further staffed level counts once.
  The map modes' script values: `pp_supported_building_levels_map_value` = B, `pp_unsupported_building_levels_map_value`
  = half the count (a staffed level over the limit as one, a closed one as half). The vanilla foreign buildings (trade office,
  embassy, missionary building, slave center, overseas trading post, colonial administration, merchant guild chapel,
  viceroyalty) carry `raw_modifier free_building_levels = 1`: foreign countries open them with 1 + 0.1 x development +
  0.05 x population levels each (Mantova: 267 foreign levels of 437), and each level now supports itself.
- The logistics buildings add `local_market_access = +0.15` per level (+0.10 until 2026-11-24) through `raw_modifier`, can be built only while
  `market_access < 0.99` (0.85 until 2026-10-23) and `total_building_levels >= 15` (`allow`), one level at a time per
  location (`max_levels` = levels built + 1 while no other logistics construction runs there; the engine counts levels
  under construction against it), and produce the floor-pinned `logistics` good for
  their wage. Blueprint rule: `ppc logistics apply|check`, `[logistics]` in `constructor.toml`,
  `src/prosper_or_perish_constructor/logistics.py`. Regional variants of the Carrier Inn follow the geography-only
  zones in `pp_logistics_zone_triggers.txt`.
- `raw_modifier` is not scaled by staffing but by input fulfilment: the engine applies it x level x the average over the
  building's production-method slots of each slot's input fulfilment (decompiled FUN_144612a10 / FUN_1443c9470; the save
  stores it per method as `building_manager.database.*.<method>.input`, eu5q table `building_method_inputs`; not stored =
  full). Inputs are bought in proportion to market access, so at access 0 a building demands nothing and its fulfilment
  is 0; `manual_labor` is an input like any other. In run pp_lr_1830, 393 of 1544 logistics buildings (1078 levels) had
  input 0 while fully staffed, so their locations could never recover. A method without goods inputs counts as fully
  supplied. Since 2026-10-01 every logistics building has a network slot (slot 0, one method
  `pp_<building>_logistics_network`, no inputs, 0.30 logistics per level) beside its main slot: at least half the bonus
  (+0.05 per level) always stands.
- Main-slot output (input cost 3.0 per level per method): river 1.40, coastal 1.35, overland 1.30, urban 1.25 x the
  cost, the improved (last, gate) method +0.05. Profit per level at base prices, main slot + network slot: river
  1.20 + 0.30 (improved 1.35 + 0.30), coastal 1.05 + 0.30 (1.20 + 0.30), overland 0.90 + 0.30 (1.05 + 0.30), urban
  0.75 + 0.30 (0.90 + 0.30). The AI's margin gate stays on the main slot's last method (an input-less gate reads a
  margin of output / 0.001 and would never close).
- Employment: logistics buildings are staffed before every other building in every employment system
  (`pp_employment_priority.txt`: river 80M > coastal 70M > city 60M > rural 50M, above education 20M plus the largest
  category bonus 10M).

## 3b. Predicting the market

Access for every location and market + the attraction of section 2 + argmax:

| Test | Locations right | Owned | People |
|---|---|---|---|
| 1338.3.19, calibrated access | 98.6 % | 98.7 % | 98.7 % |
| 1338.3.19, access from the rules only | 98.0 % | 98.1 % | 98.1 % |
| forecast: start save 1337.4.1 -> markets after the first tick (1,030 switches) | 98.7 % | 98.8 % | 99.0 % |
| forecast, rules only | 98.3 % | 98.3 % | 98.9 % |
| forecast one month ahead, 1339.3 -> 1339.4 (52 switches) | 99.4 % | 99.6 % | 99.6 % |

Most misses are near-ties (the runner-up is the true market, often within 0.01): the dump is taken days before the
tick and the drifting terms (development, prestige, control) decide them. Owner/province pools (the food sim's
unit): 3,960 of 4,070 pools right (98 % of the people) after the first tick, against 2,680 (67 %) for the placement's
nearest-centre proxy.

## 4. When locations switch (36 months from 1337.4)

| Cause | Switches |
|---|---|
| attraction shifts (first tick 1,086, then 50-150 a month, 10-50 in year 3) | 3,947 |
| into the 7 markets the AI founded (months 7-8; creation takes 3 months) | 839 |
| conquest (owner change: protection and the owner's language flip) | 7 |
| markets destroyed | 0 |

- 427 locations flip three or more times between two near-equal markets (thisted Lübeck/Oslo 0.889 vs 0.881, Taiwan
  and the Ryukyus, river tiles): a 0.001 edge decides, so small monthly drifts in development, prestige, control and
  language power move them back and forth.
- Protection makes foreign markets lose: 0.5 x control is subtracted from every foreign market, so a location with
  full control needs a foreign market 0.5 more attractive than its own. Low-control border land flips first.

## 5. Where it is in a save

- Location: `market`, `market_access`, `market_attraction`, `second_best_market`, `second_best_market_access`,
  `language`, `control`. Market: `center`, `language`, `members`. `language_manager.power`, `culture_manager`.
- eu5save tables: `locations` (the fields above), `markets.language`, `languages`, `cultures`, `location_variables`
  (the `pp_mk_*` dump: `ltcp`/`gtcp` centre and owner attraction, `ltpf`/`gtpf` protection, `lma` local market
  access, `acc` access).
- eu5save tables also: `roads` (`road_network`), `locations.market_parent`.
- Kit: copy `tools/markets/pp_mk.txt` to `Documents/.../run/`, `run pp_mk.txt` in the console, then `save <name>`.
  `uv run python tools/markets/save_inputs.py SAVE [--pure] [--truth LATER_SAVE] [--csv OUT]` reports the attraction
  fit, the access fit and the predicted market of every location (against SAVE or a later save);
  `--build-cache` rebuilds the map graph (`artifacts/data/markets/`: adjacency, bounding-box centres, traced rivers)
  after a map change.

## 6. In the start-food simulator

`market_assignment = true` in `[worldbuilder.start.food_sim]` (or `ppc worldbuilder food-sim --markets`) puts every
owned province pool into the market the engine picks at the first tick, from `config/start_markets.csv`
(`save_inputs.py START_SAVE --pool-markets config/start_markets.csv`, predicted from `pp_mkt_0d`, 1337.4.1 with the
dump: population majority of the pool's locations). Pools without market access keep the proxy; the placement
(Taverns and Granges per catchment) is not changed. The assignment stays fixed for the run: the sim does not move
the terms that make markets drift (development, prestige, control) and founds no markets.

Effect on the 96-month run (2026-09-27 input, start_markets.csv with the river test): starving pools 262 → 280,
collapsing pools 113 → 124, world population +1.16 % → +1.09 %; the victuals trade now couples the pools the engine
couples.

Centre power rework (2026-09-27; the table in section 2): `start_markets.csv` is re-predicted from `pp_mkt_0d` with
each centre's dumped power rebuilt from its parts (fit: median residual −0.0008; negative residuals are overcounted
building levels and are dropped with that term). First tick: 1,014 locations (15.6M of 380M people) join a different
market than under the old weights, 222 of 4,015 pools change market; near ties within 0.01 of the runner-up fall
from 829 locations (15.2M people) to 525 (8.2M), within 0.001 from 84 to 42. Megalopolis and walled centres lose
(Dadu −3.1M people, Genoa −2.0M, Constantinople −1.6M), unwalled high-development centres gain (Shangyuan +2.7M,
Venice +1.5M, Pest +0.8M). 96-month food sim: starving pools 280 → 287, collapsing 124 → 126, world population
+1.09 % → +1.07 %. Monthly jitter is not measured yet: the monthly saves of the observer run were deleted; the terms
that drove it (building levels, staffing of walls, rank changes) are gone, development now moves twice as much.

## 6b. When markets are founded and dissolved (2026-09-29, confirmed in the engine and in 4 runs)

**The AI founds a market by a fixed rule, not by utility.** Each AI tick for a country (the trade AI), it founds a
market in its capital when all of these hold:

1. The country is not at war.
2. Its rank is kingdom or empire (rank level above 2), or it owns at least 100 locations.
3. The capital's market access is below 0.55. For a subject it must also be below 0.25.
4. The capital passes the normal checks of the `create_market` action:
   - the country owns it;
   - it is not a market centre already;
   - no market construction is under way there;
   - a capital that is not a city (rural settlement) needs market access below 0.25.

Then the country issues `create_market` on its capital. Gold is not checked: one country founded a market with 1.15
gold. The market appears after `MARKET_CREATION_MONTHS` (3). The AI never founds a market anywhere except its
capital.

- **Defines that matter:** only `MARKET_CREATION_MONTHS`. The thresholds 0.55, 0.25 and 100 are hardcoded, not
  defines.
- **The mod's second rule (2026-10-05, not tested in game):** every location starts at `MARKET_BASE_ACCESS` 1.3, so
  the hardcoded 0.55 needs a transport cost above 0.75 (vanilla: 0.45). The AI-only generic action `pp_found_market`
  (`generic_actions/pp_market_founding.txt`, checked yearly through `pp_market_founding_list`) repeats rules 1-4 for a
  city capital of a country without overlord at `pp_market_founding_access_threshold` (0.65,
  `script_values/pp_market_founding_values.txt`); subjects and rural capitals keep the engine rule. Unlike the engine
  path it pays the create_market price. Why: in the 1837 Byzantium run London lost its market around 1675 and Great
  Britain (16 M people) sat in Cologne's market from then on with no capital able to found a new one. On that save the
  0.65 rule adds two candidates (colonial nations); kingdom capitals all sit above 0.75.
- **Defines that do not steer founding:** the AI market-value defines `MARKET_ACCESS_IMPORTANCE` (0.15),
  `MARKET_TAX_BASE_REFERENCE` (100) and `MARKET_OWNING_IMPORTANCE` (0.0005). The engine uses them only in the script
  values `create_market_utility` / `relocate_market_utility`, which the rule above does not call. Those values show
  in the create-market tooltip under `ai_debug` and in the actions' `ai_will_do`. `MARKET_FLIPPING_IMPORTANCE` is
  not used here either.
- **The value those script values compute:**
  - Formula: (U(assignment after) − U(now)) × d^`MARKET_CREATION_MONTHS`, where d is the country's monthly AI
    discount factor.
  - U sums over all markets: IncomeUtility × [OurTaxBase×Access_m × `MARKET_ACCESS_IMPORTANCE` × Total_m/(Total_m +
    `MARKET_TAX_BASE_REFERENCE`) + (Total_m × `MARKET_OWNING_IMPORTANCE` if the country owns market m's centre)].
  - OurTaxBase×Access_m is the country's raw tax base in market m, weighted by each location's access (clamped to
    0..1). Total_m is market m's raw tax base from all owners.
  - IncomeUtility is the country's value of one more ducat per month.
- **Measured in game (2026-09-29, main mod, observer, 1337.4.1 → 1337.8.1):**
  - Call counters sat on the value calculation and on the founding rule.
  - The founding rule ran once per country per month: 8,613 calls. Countries passed rules 1–3 29 times, and markets
    were founded (Ankober, Soba).
  - The value calculation ran 0 times.
  - One console evaluation of `create_market_utility` ran it at once (control).
  - So in play these three defines have no effect. They only change the number a script or tooltip reads.
- **`destroy_market_utility` is always 0.** It compares the current assignment with an unchanged copy of it.

**Nothing in the AI code dissolves or relocates markets.** `destroy_market`, `relocate_market` and `create_market` all
have `ai_tick = never`. Only script removes markets:

- **Withering, checked monthly by the engine.** A market is withering when:
  - it has at most `MARKET_WITHERING_LOCATION_THRESHOLD` (5) locations;
  - it has stayed at or below that for at least `MARKET_WITHERING_GRACE_MONTHS` (24) months in a row (the counter
    resets as soon as it has more);
  - at least `MARKET_WITHERING_OUTCLASSED_FRACTION` (0.5) of its locations have a second-best market. Any other
    market in reach counts; it does not have to be more attractive.
- **The "AI destroy bias" in the define comment is only the event `market_decline.1`.** It fires from the yearly
  country pulse (0–36 months jitter) once the withering market has been at or below the threshold for more than 36
  months. AI choices:
  - dissolve 70;
  - accept 10;
  - subsidize 30, but only for its capital's market and with at least 1000 gold.
- **Nothing else in the engine reads the withering flag.**
- Colonial new towns found an instant market (`cc_setup_new_town`, when the town's market access ≤ 0). That is the
  source of most non-capital markets in long runs.

**Runs checked:**

| Run | Markets founded | Of which capitals | Destroyed |
|---|---|---|---|
| Lab 1337.5–1340.1, monthly | 7 | 7 | 0 |
| Observer 1340–1437, yearly | 1 | — | 0 |
| 1342–1443, 5-yearly | 5 | — | 0 |
| England 1342–1838, 5-yearly | 70 | 26 (the rest mostly colonial towns and unowned new land) | 0 |

- Every lab founder was a kingdom or empire at start, with capital access 0–0.50. The subjects all had access below
  0.25.
- The observer run's countries that met rules 1–3 but never founded (BNL, HSL, CHI, cholistan) all have rural
  capitals with access 0.26–0.52, which rule 4 blocks.
- War status is not in the dataset, so rule 1 is checked only in the engine.

**Levers for the mod:**
- The founding rule cannot be tuned by defines.
- It reacts to capital market access (roads, harbours, `local_market_access`), to whether the capital is a city,
  and to country rank.
- Destruction reacts only to the withering defines and the event's `ai_chance`.

## 8. Trade between markets and the reaction to shortages (2026-10-01, measured in saves and test runs)

How the AI trades goods between markets, how trade feeds back into prices, and what the raw-material balance of
2026-10-01 changed. Rule for this balance: no global output or capacity buff; the AI has to answer a shortage by
building supply and by trading from producers that can export.

**Capacity.** A country trades from a market with the merchant capacity it has in that market (market centres, market and
trade buildings, `global_merchant_capacity_modifier`). One traded unit of any good uses one unit of capacity, whatever the
good's value, transport cost or the distance (the save's `merchant.used` equals the sum of the trade sizes). The world has
~2,800-3,000 capacity, 98 % of it in use, against ~50,000 units of raw output a month; capacity does not grow with the
economy. Burghers trade on their own besides (burgher trading: the burghers of a town buy what their market lacks; its rules
are in section 8d); in 1387 they moved more raw goods than the countries (1,934 against 1,366 units a month).

**Profit of a trade** (engine-checked on 1.4.3) = S - B - C + max(0, S - B) x the trader's `selling_efficiency` - sound
toll + tariff term (section 8c). S = the goods at the destination market's price. B = the goods at the source market's
price, divided by max(0.5, 1 + the source market owner's `foreign_export_from_market_efficiency`) when the trader is not
that owner, then x (1 - the trader's `export_efficiency`, or `import_efficiency` when the trade's capacity sits in the
destination). C = Trade Route Maintenance = capacity used x `NCountry.MERCHANT_MAINTENANCE_COST` (0.25) / max(0.05, 1 + the
trader's `merchant_maintenance_efficiency`); there is no separate distance cost. Selling efficiency is a share of the
gross margin S - B, taken before maintenance, and adds nothing to a trade without a margin (tooltip "adds ... from the
trade margin"); it never scales the sell price. Trades below `AI_PERFORMANCE_TRADE_PROFIT_PER_WEIGHT_CUTOFF` profit per transport weight are skipped,
except imports that cover a pop shortage or a building input: they score a bonus per unit (`AI_IMPORT_POP_NEED_SCORE_BONUS`,
`AI_IMPORT_INPUT_GOODS_SCORE_BONUS`) and may run at a loss of up to `AI_WELFARE_IMPORT_PROFIT_CUTOFF` (-1 gold) per unit.
Exporting what local pops lack is penalised (`AI_EXPORT_POP_SHORTAGE_PENALTY`).

**What a market can export** = its surplus (supply - demand) plus a share of its stockpile: a stockpile fuller than half of
its cap releases up to 5 % of its stock a month (full rate at 75 % fill). In PP stockpiles sit at their cap (10 per
development point).

**Price.** Target price = base price x (D + c S) / (S + c D), clamped to 0.2-3x, with c = 0.2 (fitted on 6,867 market-goods
of a 1387 save) and S, D the supply and demand plus `SUPPLY_AND_DEMAND_STABILITY_OFFSET_CONSTANT`; the price moves
`MONTHLY_PRICE_CHANGE` of the way to the target each month. Trade enters S and D only in part: imports count
`TRADE_IMPACT_ON_SUPPLY_SCALE` (0.75) of country trades and `BURGHER_TRADE_IMPACT_ON_SUPPLY_SCALE` (0.25 since EU5 1.4, 0.1 before) of burgher trades;
exports count `TRADE_IMPACT_ON_DEMAND_SCALE` and `BURGHER_TRADE_IMPACT_ON_DEMAND_SCALE` (vanilla 0.75 and 0.25; a country
modifier `export_impact_on_demand` scales them, capped at 1). A stockpile drawn down for export does not count as supply
(`STOCKPILE_TRADE_IMPACT_ON_SUPPLY_SCALE` 0). At vanilla values an exporter's price saw a quarter of its burgher exports, so a
neighbour's shortage barely reached its producers: their price stayed near the local balance and their buildings
(production gate at 1.05) were not built for export.

**The AI's building utility** has its own shortage terms besides the price inside the profit: "Missing pop need" (pops'
missing amount of the good, at most the building's output, x `POP_MISSING_GOODS_UTILITY_FACTOR`), "Producing input goods
shortage" (`INPUT_GOODS_SHORTAGE_UTILITY_FACTOR`) and "Export profit" (goods the country exports at a profit from that
market with no surplus left, x profit per unit x `PROFITABLE_EXPORT_GOODS_UTILITY_FACTOR`; with surplus it falls to
`PROFITABLE_EXPORT_GOODS_REDUCE_PRICE_UTILITY_FACTOR` over `AI_EXPORT_GOODS_SURPLUS_GRADIENT_CAP`). All need profitability
above `AI_PROFITABILITY_THRESHOLD_FOR_MISSING_GOODS_UTIL` (PP 1.01). At vanilla factors they were 0.03-0.06 % of all utility
terms in a logged month (cost 35 %, modifiers 40 %, profit 20 %).

**RGOs** hardly grow (most raw goods have `block_rgo_upgrade`): the supply answer to a shortage is buildings, steered by the
production gate leg (section 2.4i of the AI building rulebook), profit and the shortage terms above.

**Balance 2026-10-01** (`pp_defines_adjustments.txt`, `pp_goods_adjustments.txt`):

- `TRADE_IMPACT_ON_DEMAND_SCALE` 0.75 -> 1.0, `BURGHER_TRADE_IMPACT_ON_DEMAND_SCALE` 0.25 -> 1.0: exports count fully in the
  exporter's price.
- `POP_MISSING_GOODS_UTILITY_FACTOR` 0.02 -> 0.1, `INPUT_GOODS_SHORTAGE_UTILITY_FACTOR` 0.02 -> 0.1,
  `PROFITABLE_EXPORT_GOODS_UTILITY_FACTOR` 0.5 -> 1.0.
- `AI_IMPORT_POP_NEED_SCORE_BONUS` 5 -> 10; transport cost of fruit, legumes and horses 2 -> 1.5.
- Long run (8b): `TRADE_IMPACT_ON_SUPPLY_SCALE` 0.75 -> 1.0 and `BURGHER_TRADE_IMPACT_ON_SUPPLY_SCALE` 0.1 -> 1.0
  (imports count fully in the importer's price); `POP_MISSING_GOODS_UTILITY_FACTOR` 0.1 -> 0.25.
- Tested and dropped: +150 % merchant capacity for every country, RGO bonus 0.30 / 0.10 for deficit / glut goods (global
  output and capacity buffs), `MERCHANT_MAINTENANCE_COST` 0.10 and profit/weight cutoff 0.15 (the vanilla values did better
  with the shortage terms: cheap trade let low-margin arbitrage keep the capacity). Never put `local_merchant_capacity` into
  the development static modifier: the AI's valuation of development then crashes the game.
- EU5 1.4 (not yet tested in a run): imports that only cover a pop shortage got their own loss limit
  (`AI_POP_NEED_IMPORT_PROFIT_CUTOFF`, vanilla -0.1); PP keeps -1.0, the 1.3 limit the runs above were measured with.
  The new food trade rules (trade orders' food mode, burgher food trade) read the market food stock as a share of
  market food capacity; PP markets hold none, so the share is 0 everywhere and the thresholds are set so it never holds
  food trade back (`TRADE_ORDER_FOOD_GROWTH/MAINTAIN_STOCKPILE_FRACTION` 1.0, `TRADE_ORDER_FOOD_EXPORT_SELF_STOP/CANCEL_FRACTION`
  and `MARKET_MIN_FOOD_STOCKPILE_RATIO_FOR_BURGHER_TRADE` 0). Those rules only apply to goods with a food value, and PP
  gives every traded good food = 0 (only `local_food` keeps a value, 1, and it never trades, section 8d). The rest of the
  trade-order system, trade policies, tariffs and subsidies stay vanilla.

Test runs (fresh game to 1387, then 10 years from the same save; v8 = the list above, continued to 1407; b0 = no change):

| | b0 1397 | v6 1397 (export impact only) | v8 1397 | b0 1407 | v8 1407 |
|---|---|---|---|---|---|
| raw output (units/month) | 53,868 | 54,732 | 56,186 | 57,626 | 57,307 |
| RGO workers vs b0 | | | +0.1 % | | |
| merchant capacity | 2,875 | 2,933 | 2,968 | 2,946 | 2,930 |
| raw goods traded (units/month) | 2,091 | 2,228 | 2,346 | 2,303 | 2,309 |
| raw market-goods at >= 1.5x | 178 | 173 | 144 | 171 | 168 |
| raw market-goods at >= 2x | 63 | 51 | 50 | 45 | 51 |
| pops' unmet raw demand (gold) | 3,032 | 3,009 | 2,141 | 3,047 | 2,465 |
| producer levels built where the good was >= 1.5x (from 1387) | 199 | 169 | 313 | 414 | 601 |
| producer levels built where it was 1.05-1.5x | 898 | 961 | 1,152 | 1,987 | 2,319 |
| producer levels built where it was 0.8-1.05x | 983 | 884 | 732 | 1,860 | 1,641 |
| exporting market-goods: median price | 0.85x | 0.95x | 0.96x | 0.85x | 0.96x |
| starving provinces | 531 | 542 | 520 | 599 | 619 |
| population (k) | 341,354 | 337,352 | 341,359 | 353,721 | 351,619 |
| countries' gold (k) | 519 | 518 | 504 | 523 | 481 |

Unmet pop demand 1407 (b0 -> v8): millet 204 -> 68, wheat 280 -> 142, fruit 167 -> 108, horses 168 -> 132, wine 38 -> 26;
tea 90 -> 102 and saffron 23 -> 28 did not improve. RGO output swings by good between branches (rice +30 %, wine -22 % in
v8 1397) come from Seasonal Harvest rolls, not from the balance: RGO workers are the same.

Case studies. Lumber around Stockholm: lumber is a world glut (production 1.65x local demand, every market below 1x), so
Sweden has no short neighbour to export to and exports nothing; that is right. Tea: a world deficit (production 0.74-0.84x
local demand); the Chinese and Japanese tea markets export to their short neighbours and their price rose from 0.75-1.04x
to 1.0-1.19x, but tea gardens (and saffron crofts, amber collectors) can only be built on locations whose RGO is that good
and share farmland with every other farm, so tea supply stayed capped (71 garden levels against 76 in b0). India's tea
shortage (2.3-3x) is out of reach of the producers' trade.

## 8b. Long run 1407-1830: do specialist raw-material markets form? (2026-10-01)

One observer game from the 1407 save of section 8, checked every 20 years with two yearly saves (Seasonal Harvests move
farmed RGO output by +-15 % between runs and years, so a single snapshot misleads), until 1830.

**Measures** (raw goods, values at base price): trade share = exports (country + burgher trades) / production; the
production/consumption gap of a market = half the sum over goods of |share of its production - share of its own
demand|, weighted by production (0 = every market makes what it uses); exporting market-goods = exporting >= 2 units and
>= 10 % of production; specialist markets = exporting >= 10 % of their raw production value; neighbour pairs = a market
>= 1.5x short of a good next to a market <= 0.9x with a surplus of it.

**Why markets were alike.** From 1337 to 1407 raw trade fell from 18.7 % to 9.8 % of output and the gap from 0.40 to
0.24. An importer's price counted 75 % of country-trade and 10 % of burgher-trade imports: burghers
covered the shortage, the price still showed it, and the importer built its own copy of the supply.

**Changes.**
- 1407: imports count fully in the importer's price (`TRADE_IMPACT_ON_SUPPLY_SCALE`, `BURGHER_TRADE_IMPACT_ON_SUPPLY_SCALE`
  1.0). A/B over 20 years (1428, matched harvest): trade share 10.3 -> 13.2 %, exporting market-goods 420 -> 566,
  short market-goods 173 -> 83, starving provinces 623 -> 535, population 361M -> 374M, pops' unmet demand +13 %.
  Control from 1688 with the vanilla scales: by 1708 trade share 14.8-15.7 % against 19.9-20.2 %, gap 0.24 against
  0.27, short market-goods 552-563 against 360-408, starving provinces and population the same.
- 1528: `POP_MISSING_GOODS_UTILITY_FACTOR` 0.25: staples were short world-wide while RGOs stay fixed; the AI built more
  staple farms (wheat +221, millet +137, rice +61 levels against the control by 1548), trade unchanged.

| year | trade share | gap | exporting mg | specialist markets | short mg | merchant capacity | population | starving |
|---|---|---|---|---|---|---|---|---|
| 1337 | 18.7 % | 0.40 | 442 | 88 | 469 | 3,146 | 355M | 594 |
| 1407 | 9.8 % | 0.24 | 383 | 60 | 168 | 2,930 | 352M | 619 |
| 1428 | 13.2 % | 0.24 | 566 | 75 | 83 | 2,984 | 374M | 535 |
| 1508 | 15.3 % | 0.23 | 650 | 90 | 120 | 3,591 | 451M | 714 |
| 1588 | 17.4 % | 0.24 | 795 | 97 | 187 | 4,549 | 464M | 749 |
| 1668 | 18.7 % | 0.27 | 898 | 106 | 370 | 6,001 | 540M | 1,263 |
| 1708 | 19.9 % | 0.27 | 1,025 | 110 | 360 | 6,894 | 519M | 1,131 |
| 1748 | 20.6 % | 0.26 | 1,205 | 118 | 357 | 8,016 | 583M | 943 |
| 1788 | 22.0 % | 0.26 | 1,290 | 130 | 432 | 9,632 | 662M | 1,023 |
| 1830 | 22.1 % | 0.25 | 1,399 | 134 | 434 | 11,518 | 702M | 853 |

Merchant capacity grew by itself (market and trade buildings, burghers) from ~3,000 to ~11,500. Specialists that formed:
Riga, Krakow, Stockholm and Venice lumber; Lubeck herring; London wool; Paris wheat, wine and horses; Krakow wine and
salt; Prague, Pest, Tarnovo, Sofala and Niani gold; Malabar (Kozhikode, Pazhaverkadu, Vijayanagar) pepper; Khambat and
Kataka iron; Delhi and Kataka cotton; Shangyuan wheat, rice and livestock; Kyoto, Chittagong, Thang Long and Hangzhou tea;
Ternate, Trowulan and Berune cloves; Jinjiang and Alexandria sugar; Benin cocoa; Varanasi ivory. Short market-goods with a cheap
neighbour holding a surplus: 10 in the control at 1428, 0-4 from 1428 to 1628, 9 at 1830.

**What stays short is supply, not trade.** At every check-in 60-90 % of the short market-goods were goods short
world-wide; goods in world surplus that failed to arrive were 20-64 market-goods. World-short in turn: staples 1528-1668
(wheat 0.69-0.88 of demand in bad years; RGOs fixed by `block_rgo_upgrade`, wheat farm levels grew 6 %, 2 % and 3 % in the
40-year steps after 1528 while building demand for wheat rose 48 % 1528-1608 (cookshops, horse breeders); Europe's
staple farms fell from 13,072 to 10,503 levels 1528-1667, mostly bankruptcy cuts and sacks); then the goods that can
only be grown on their own RGO locations or spread late: tea 0.57-0.84, cocoa 0.50-0.74, amber 0.31-0.53, potato
0.53-0.98. Starving provinces ran 21 % / 23 % / 27 % in markets importing < 10 % / 10-20 % / >= 20 % of their raw demand
(1687), and the vanilla control had the same count.

## 8c. Tariffs and subventions (EU5 1.4 beta, 2026-10-01, engine-confirmed and checked in a 1.4 PP run)

**What a rate is.** A market owner sets one import rate and one export rate per good for all its markets; > 0 is a
tariff, < 0 a subvention. Every use clamps the rate to `max_tariff` and `max_trade_subventions`, both capped at 100 %.
Base values are 20 % each (auto modifier `country_base_values`), raised by advances, laws, reforms, parliament issues,
societal values, estate privileges and subject types.

**What a rate does.**
- Trade profit: a trade pays the destination owner's import rate x amount x destination price and the source owner's
  export rate x amount x source price.
  - This applies only to foreign merchants trading with a foreign market.
  - A tariff exemption (the `tariff_exemption` relation, subject keys) removes tariffs but keeps subventions.
  - The owner gets the same amount as income, and pays it when the rate is negative.
- Price: only the import rate moves the price. The target multiplier gets + import rate x `NMarket.TARIFF_PRICE_IMPACT`
  (0.25) x (1 + `tariff_impact_on_price`).
  - This is added after the 0.2-3x clamp.
  - A 20 % import tariff raises the target by 5 % of the base price.
  - Export rates have no price effect.
- Income: `tariff_income` (base 10 %, plus the crown's power share) goes to the treasury; the rest is split among the
  estates like trade income. `NEconomy.ECONOMICAL_BASE_FROM_TARIFF` adds 0.2 x tariff income to the economic base.
- Opinion: `opinion_import_tariff` -250, `opinion_export_tariff` -150 and the subvention bonuses towards the countries
  whose merchants are hit.

**When the AI sets them.** The country AI recomputes the policy for every good on each run of its economy tick, for
every country that owns at least one market. It sets **export rates only**: no AI ever sets an import tariff or any
subvention.
1. Ratio = 12 x domestic demand of its markets (demand minus exports) / the smallest exportable amount among its
   markets. The ratio is 0 when any of its markets has nothing of the good to export.
2. Plus `TRADE_POLICY_AUTO_WARTIME_FOOD_EXPORT_TARIFF` (0.40) for a food good while at war.
3. Otherwise, plus `TRADE_POLICY_SUBSIDY_LIGHT` (-0.10) when its export value (export volume x base price) is at least
   `TRADE_POLICY_AUTO_EXPORT_VALUE_THRESHOLD` (15).
4. Times the strategy factor: Mercantilist 1.25, Balanced 1.0, Free Trade 0.5. Every AI country is Balanced.
5. Floored at 0, then capped by `max_tariff`.
6. The rate changes only when the new value differs from the current one by at least `TRADE_POLICY_AUTO_HYSTERESIS`
   (0.05).

So a country taxes the exports of the goods it uses itself, at the cap. A big exporter of a good gets 0.10 off.

**Defines the 1.4 beta does not read.** `TRADE_POLICY_TARIFF_LIGHT/MODERATE/HEAVY`, `TRADE_POLICY_SUBSIDY_MODERATE`,
`TRADE_POLICY_AUTO_IMPORT_VALUE_THRESHOLD`, `TRADE_POLICY_AUTO_WARTIME_FOOD_SUBSIDY`, `TRADE_POLICY_AUTO_MARGIN_SAFETY`
and `TRADE_POLICY_EMBARGO_LIMIT_BASE`. `TRADE_POLICY_SUBSIDY_HEAVY` is not even a known define. The import side of the
automation (and the player's "Tariffs" automation) is apparently not wired up yet in this build.

**In PP (Jan's 1.4 run, save 1387.4.1):**
- 155 market owners had 7,063 export tariffs, no import tariffs and no negative rate.
- 62 % sat exactly at the 20 % base cap, 7 % above it (up to 45 %), and the rest below.
- Tariff income was 79 gold a month world-wide.
- The most taxed goods were lumber, `manual_labor`, clay, pottery, fish, `offset` and tools; the dummy goods are taxed
  like any other.
- For the raw-material trade of section 8 this is a cost on every foreign merchant's export. At 20 % of the source
  price it is more than the median profit per unit of wheat (0.08) or fruit (0.02) trades measured in 1.3.

**Levers (not applied).**
- `TRADE_POLICY_SUBSIDY_LIGHT` very negative together with `TRADE_POLICY_AUTO_EXPORT_VALUE_THRESHOLD` 0 turns the AI's
  export tariffs off. Set `TRADE_POLICY_AUTO_WARTIME_FOOD_EXPORT_TARIFF` to 0 as well; it is moot in PP because its food
  goods have food 0.
- Lowering `max_tariff` in `country_base_values` caps them, but advances and laws add their own `max_tariff`.
- The price effect matters only for player-set import rates.

## 8d. Burgher trade: what limits it (EU5 1.4.5, 2026-11-02, engine-confirmed, measured on nine saves of run ebdb631e)

Burgher trade fills monthly deficits. It runs once a month after the country trades, one market at a time in a fixed order
(the market list, never sorted), so a market early in the list gets first pick of the month's surplus. Saves keep only
per-market totals (`supplied_BurgherTrades`, `demanded_BurgherTrades`), no routes.

**Two steps, one capacity pool per market.**

1. **Imports.** Need per good = demand - supply - the market's own country-trade exports, when above 0.01. The buyer's
   stockpile and price are not read. Goods go by `priority`, highest first: a building input ranks by the value of what the
   building makes, pops add nothing. Each need takes min(need left, capacity left, the source's surplus) from the sources
   in range, in list order. The trade is booked before its profit is worked out, so a loss-making import still runs and
   uses capacity; it just pays the burghers nothing.
2. **Exports.** Leftover capacity ships the market's surplus to markets in range with demand above supply and a higher
   price, largest relative price gap first: min(capacity left, surplus, the buyer's deficit), only at a profit.

A source's surplus = min(supply - demand, stockpile), both above 0. A stockpile with no monthly surplus ships nothing.

**Capacity** per location = burghers (thousands) x (1 + `local_trades_per_burgher` + `global_trades_per_burgher`), both
shown in game as Burghers Trade Capacity. One traded unit of any good uses one unit. It is separate from merchant capacity.

- Local: burgher literacy (+0.5 at full literacy); trade buildings per staffed level (Marketplace 0.7, Merchants' Quarters 0.8,
  Grand Marketplace 0.9, Commerce Center 1, Port Authority 0.25; market warehouse, funduq, merchants guild 0.1); town rights
  (royal market rights 0.4, market charter 0.25, Swedish and Norwegian city rights 1); salt RGO bonus 0.10 (PP).
- Global: Trade Monopolies privilege +1, free-trade societal value up to +1, Act of Navigation +0.25, trading companies
  parliament issue +1, some country advances 0.15-0.4. Societal values (PP), at full value: plutocracy +1 / aristocracy -0.4,
  capital economy +1 / traditional economy -0.3, free subjects +0.5 / serfdom -0.1.
- Until 2026-11-03 the trade buildings gave 1, 1.5, 2 and 4 and the societal values nothing; the table below measures that set.

**Range.** `burgher_max_trade_range` per age in `common/age`; PP keeps vanilla and no modifier changes it. It is a hard limit
between market centres: inside it every market counts the same, with no distance cost.

| From | Range | On the map | Markets in reach (median of the 160 on the 1837 map) |
| --- | --- | --- | --- |
| 1337 | 600 | ~2,300 km | 19 |
| 1342 | 700 | ~2,700 km | 24 |
| 1437 | 800 | ~3,000 km | 30 |
| 1537 | 900 | ~3,500 km | 34.5 |
| 1637 | 1000 | ~3,900 km | 42 |
| 1737 | 1100 | ~4,300 km | 47 |

- On one land mass the distance is the straight line. Across land masses it is the smaller of 2 x straight line and 2 x land
  legs to the ports + sea route; a centre with no port on another land mass is out of reach. Which locations the engine
  groups into one land mass is not mapped.
- The map scale is a fit, not read from the engine: one range unit is about 2 px of `locations.png`, about 3.9 km. At that
  scale 99.84 %+ of burgher imports have an exporter within reach, and the replay fits best from 1.5 to 2.5 x the range in px
  (error 0.09-0.26 at 2 x, 0.17-0.38 at 1 x, 0.13-0.39 with no limit). That the value read is this age key rests on the
  order of the age fields and on this fit.
- At that scale the Americas are out of reach of Europe, Africa and Asia at every age. Market pairs in reach from range 700 to
  1100: inside Europe 66 -> 88 %, Europe-Africa 10 -> 31 %, Europe-Asia 4 -> 14 %. A few ports exceed the fit (Mogadishu,
  Kilwa, Sofala, Tahiti, Tongatapu), in tiny volumes, probably by sea route.

**Who.** No trade when the burghers' country is at war with the owner of the other market's centre, is embargoed by it, or it
is in isolation and they have no exemption.

**What.** Every good can trade unless something below blocks it, including gold, silver and slaves.

| Goods | Block |
| --- | --- |
| `offset`, `logistics`, `manual_labor`, `province_food_sales` | PP bans export and import on every country (`pp_country_base_values.txt`) |
| `local_food` | No ban. A good with a food value ships only from a market holding market food, and PP markets hold none. It is the only PP good with a food value |
| Wine, beer, liquor | Import ban for Sunni, Shia and Ibadi countries; both ways under the `ban_on_alcohol` reform |
| Slaves | Both ways under `slavery_outlawed`; exports under the `protecting_against_slave_trade` character modifier |
| Gold, silver | Export ban under the `gold_export_ban` law |
| Livestock | Import ban under the Cathar `pescatarianism` aspect |
| Others by event | Static modifiers such as `foodstuffs_exports_banned` (Black Death), `cloth_exports_banned`, `tea_imports_banned` |

In the import step the burghers' own country's import ban always counts, the source owner's export ban only when the two
market owners differ. The export step tests bans only between different market owners, so a banned good can move between two
markets of one country: seen once in nine saves, 71 `manual_labor` from Hangzhou to Wuning in 1717, both Wu. Harmless.

**What does not limit it.** Merchant capacity, merchant power, trade efficiency, `transport_cost` and the merchants' trade
range. Market access only decides which location's capacity is used first. Tariffs only enter the profit.

**Profit** = `TRADE_BURGHER_PROFIT_SCALE` (0.1) x (destination price - source price) x units + tariff terms, paid only above 0;
the location's control share goes to the burghers estate.

**How much capacity is used.** Saves do not store capacity, so this rebuilds it from the sources above. The replay runs the
monthly pass with that capacity; its market imports correlate 0.98-1.00 with the saves, and it moves 4-13 % too many units
because it models no wars, embargoes or bans. Trade columns = units moved in the replay, against today.

| Year | Capacity per 1,000 burghers | World use | Median market use | Full markets (95 %+) | Capacity x2 | Capacity x0.5 | Trade buildings x0.5 | Trade buildings x0 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1347 | 2.8 | 34 % | 47 % | 38 of 125 | +0.6 % | -7 % | -1.2 % | -7 % |
| 1407 | 4.3 | 36 % | 56 % | 47 of 126 | +1.8 % | -10 % | -3.2 % | -29 % |
| 1472 | 5.0 | 27 % | 43 % | 39 of 131 | +1.2 % | -4 % | -1.2 % | -19 % |
| 1532 | 6.2 | 18 % | 27 % | 35 of 134 | +0.5 % | -3 % | -0.4 % | -11 % |
| 1597 | 6.9 | 17 % | 25 % | 25 of 138 | +0.3 % | -1 % | -0.3 % | -5 % |
| 1657 | 7.0 | 19 % | 24 % | 32 of 145 | +0.7 % | -3 % | -0.8 % | -9 % |
| 1717 | 8.6 | 17 % | 24 % | 26 of 147 | +0.2 % | -2 % | -0.5 % | -7 % |
| 1782 | 11.6 | 15 % | 26 % | 31 of 152 | +0.3 % | -2 % | -0.6 % | -10 % |
| 1837 | 14.7 | 14 % | 29 % | 30 of 160 | +0.3 % | -2 % | -0.5 % | -15 % |

- Capacity does not limit burgher trade. Full markets hold 26 % of burghers in 1347 but 2-6 % from 1532 on, and neighbours
  with spare capacity ship to them. What stays unmet has no source in range: doubling capacity moves unmet need 0 to -5 %.
- Cuts cost little until they are large. Unmet need changes +5 to +45 % at capacity x0.5, +1 to +13 % at trade buildings x0.5,
  +15 to +156 % at trade buildings x0. The early game is tightest.
- Trade buildings are most of the growth: 1.6 of the 2.8 in 1347, 12.6 of the 14.7 in 1837.
- The fit worsens below capacity x0.75 and is flat above, so real capacity is not much below this rebuild but may be higher.
  The console command `export_market_capacity` should write the real values; it has not been run.

## 8e. Start market stock (2026-11-04)

The target price falls as stock fills: S gains 6.7 x 5 % = 0.335 x stock (ramp full from 1 % of the market's largest stock). A new game starts with about 2 months of supply in stock and settles near 45-52 months by 1352-1362, so world price / default slid from 0.95 to 0.38 by 1348. Stock is what a script can move (`add_goods_supply`); no effect sets a price or a default price, and a price only moves `MONTHLY_PRICE_CHANGE` of its gap a month, so even a target at the 0.2 floor takes about 9 months at 0.15.

At supply = demand = B the target is x when stock = B x months(x), months(x) = ((1 - 0.2 x) / (x - 0.2) - 1) / 0.335: 12.3 months at x 0.38, 5.1 at 0.6, 0 at 1. Prices above 1 get no stock.

What repeats between runs (five full runs, 1362): settled price per good, range 0.21-1.39, run-to-run sd 0.011; stock per market and good, correlation of logs 0.98, about 18 % apart. The stock the formula gives from 1337 flows is about half of 1362's, because the start economy is smaller; it is the price that has to be right, not the stock.

| Check on a day-0 save, target against the settled price, value-weighted | typical miss | mean |
| --- | --- | --- |
| No added stock | 157 % | +139 % |
| True flows of the save | 22 % | +2 % |
| Model flows, engine factors from this save | 30 % | +9 % |
| Model flows, engine factors from a save of 2026-10-20 | 30 % | +4 % |
| Model flows, engine factors from a save of 2026-09-20 | 31 % | +2 % |

Stock is capped so a market stays at 85 % of its ceiling (275 + 100 x the centre's development): at 90 % `LOCAL_OVERSUPPLY_STOCKPILE_THRESHOLD` stops the AI building producers of the good there. The first version had no cap and left 190 rows above 90 %.

In game, first version (median settled prices, no cap), full world, 13 monthly saves against the same build without the stock: stock 27 months of supply in the first month, 39 by month 10 (without 2 and 6); price / default 0.95, 0.67, 0.52, 0.46 at months 1, 6, 10, 13 (without 1.03, 0.87, 0.74 at 1, 6, 10; 0.42 in 1348). The target reached 0.38 at month 13, below that 0.42, so settled prices are now volume-weighted per good, not the median market. Unmet pop demand 12 against 27 % in month 1, 7 against 9.5 % at month 10. 92 % of the planned value landed; the rest hit ceilings. Building profit -26 % and tax paid -27 % at month 10, as intended; workers -6 %; constructions, food and people unchanged.

Model flows alone, without the factors, miss by 53 %: pop demand is off by up to 100x per good (wealth rules, upper-class goods) and method choice is not modelled, but these errors are stable per good. A 30 % error in a flow moves the target by about 10 %. Replay with flows as they were, months until prices sit within 5 % of the 1348 level: 124 now, 23 with filled stocks at price speed 0.15, 35 at 0.10, 71 at 0.05; first-year moves 6.4, 4.9, 2.7 % a month (now 4-5).

Only goods a market has (2026-11-08, Jan, after a player found chili in Old World markets and elephants, camels and lacquerware in European and American ones). The plan put stock wherever a market had a flow, and its pop demand is the goods files spread over every market. The engine gives pops demand only for goods a market has (day-0 save: chili pop demand in the 5 producing markets, none elsewhere), so the injection itself brought the goods in. Now a vanilla good gets stock only where the market produces it at game start, vanilla's `is_produced_in_market`; PP's own goods (victuals) go anywhere.

Which goods a market produces comes from saves, `start_market_goods.csv`, written by `ppc start-stock presence` from a new game on day 0 and a month in (union). The model's own production is not good enough for this: against the day-0 save it lists 410 market goods the save does not make and misses 218 (averaged method slots, base production, and `config/start_markets.csv` holds the markets after the first monthly tick, 12 % of locations sit elsewhere on day 0). What is produced barely changes over the first months (4,353 market goods on day 0, 4,399 a month in, 4,202 in December). Goods only traded in on day 0 get no stock: the market does not produce them, trade brings them as in vanilla.

Effect: 4,077 rows, 3.45 M gold (was 6,550, 3.81 M). Of the dropped rows 1,976 were goods absent on day 0 (245 k gold: elephants 106 markets, potato 109, maize 101, chili 90, olives 89, cocoa 84, saffron 79), 423 traded in on day 0 (100 k), 131 only in the engine's own stock (21 k). Engine factors not recalibrated: in producing markets the pop flow of goods whose demand the engine gates is still the world factor spread over all markets, so their stock there is on the low side.

PP's start makes some goods vanilla's start does not (leather 67 markets, gold 26, millet 25, from PP's start buildings); those keep their stock. Old World crops in the Americas: PP's start wheat and millet farms make wheat in Azcapotzalco and Kuskatan and millet in Azcapotzalco on day 0 (vanilla's start makes neither in the Americas), so these keep wheat and millet stock; that is the start placement, not the stock.

## 8f. How often the AI opens a trade (2026-11-04)

`ADJUST_TRADE_ROUTE_CHANCE` 0.25 (vanilla 0.5). Each country goes through each market about once a month, closes trades that lose money (no roll), lists possible new trades best first and rolls this chance on each until its capacity is used. So it only slows opening, and a trader may skip the best deal for the next.

Tested in game from one save of run 4fe06a72, two pairs of 30 months (start 1532 and 1535), one run per arm, 0.5 against 0.25. New bookers at the same price gap halve (0.26 to 0.12 of traders). New trades 503 to 390 a month, country trade flows change 12 instead of 15 % a month. Trade makes about a third of monthly price variance; the part credited to trade falls 16-20 %, total price variance about 7 %, value in months moving over 5 % 10-13 %. Trade value -2.4 %, unmet pop demand +0.1 points. Two 0.5 runs from one save differed by more than the 7 %, so the change in trader behaviour is clear and the price effect alone is within one run's noise. The Kyoto-Akita cannon loop died about a year sooner; from a calm start a new loop grew at Dadu-Kaifeng at 0.5, none at 0.25. Long-run AI reaction not measured.

## 8g. Slaves goods and the people they carry (2026-11-27)

A traded unit of `slaves_goods` is goods to the market and people only sometimes. People per unit = 1,000 x
`TRADE_SLAVE_FACTOR` (0.2) x min(1, slaves standing at the selling market's slave market and slave centre sites, in
thousands, / units that market ships that month), shared equally over the buying market's locations with open slave
jobs (none: nobody moves, the goods still arrive). Making the good removes nobody; people become slaves by building
enslavement (at most 1 % of the largest eligible pop of the location a month), raids and reproduction.

Measured on runs b18a10d6, 5d232536 and defb89f2: the Americas bought most of their slaves goods from the Maghreb and
Western Europe, whose sites hold almost no slaves, so 9-33 units a month landed 2-300 people; West Africa held 0.3-3.4 M
slaves at its slave centres but sold 1-85 units a month, mostly to Europe. In the one save where it sold 58 units to
Brazil, 4,462 people landed there that month (the formula gave 4,467).

PP since 2026-11-27 (constructor AGENTS.md "Slave Trade"): slave markets make 0.5 a level (vanilla 2.0, margin kept),
slave centres 2.0 (vanilla 1) and enslave 0.3 (0.2), the slave plantations ask 0.1 a worked level (0.3 before, the input
cost kept). The trade engine and the AI's route choice are vanilla; the levers are what each building makes and asks.
Expected: 25-35 West African units a month land 5-7,000 people while plantations open jobs. Not tested in game.

## 8h. Cash crops across the Atlantic (2026-11-27)

Sugar, cotton, tobacco and dyes sit in world balance at about 0.5-0.6 of default like most goods (runs b18a10d6,
5d232536, defb89f2). Coffee and cocoa are the exception: Europe pays 1.3-1.8x default for coffee with about half its pop
demand unmet, while American markets hold 50-150 months of both. The trade per unit of merchant capacity earns too
little to carry them, as for sugar and tobacco (section on plantations in constructor AGENTS.md), so all five plantation
crops ship at transport cost 0.5 (vanilla 1); dyes keep 1.

Pop demand factors (`[stockpile_prices.pop_demand]`, 2026-11-01 from run 67859be2, where demand ran above supply):
tobacco 0.5 -> 0.65 and sugar 0.7 -> 0.8. Tobacco carried 38 months of stock after its demand opened around 1640, so its
reason was gone; both moved toward vanilla, the direction history gives (mass goods in Europe after 1650). At the same
prices that is +30 % pop demand for tobacco and +14 % for sugar. Not tested in game.

## 8i. Trade range by land and by sea (2026-11-29, run 0f0a5482)

Engine (EU5 1.4.9): one trade range per country, R = trade_range x (1 + trade_range_modifier); a traded unit uses
transport cost x (1 + max(0, 5 x C - R) / 300) capacity (`MERCHANT_ROUTE_COST_MULTIPLIER`, PP's
`MERCHANT_DISTANCE_COST_DIVISOR`). C = port + sea / (1 + trade_sea_efficiency) + land / (1 + trade_land_efficiency) +
mixed / (1 + mean), between the trade's two markets; sea steps count 0.3 of their length, each port 5, rivers less than
land. `naval_range` is the navy's range; no trade rule reads it. On the 1337 map one raw cost point is about 15-30 km of
sea (long ocean legs at the top) or 4-8 km of land (Alps 4, plains and steppe 6-8): land is 3-5x dearer per km.

Measured (range implied from each surcharged trade, 5 x C - 300 x (factor - 1); C = `trades.path_cost` / 10):

| | 1342 | 1452 | 1552 | 1652 | 1752 | 1837 |
| --- | --- | --- | --- | --- | --- | --- |
| Venice / Genoa / Hansa | 1,100 | 1,400-1,600 | 1,300-1,900 | 2,300-2,700 | 2,700-3,000 | 2,700-3,000 |
| France / Ottomans / Hungary | 1,000 | 900-1,350 | 1,350-1,600 | 900-2,000 | 1,850-2,300 | 1,850-2,250 |
| Muscovy | 820 | 990 | 990 | 1,200 | 1,440 | 1,400 |
| world median | 1,030 | 1,080 | 1,210 | 1,500 | 1,700 | 1,960 |
| trade value paying a surcharge | 33 % | 25 % | 24 % | 26 % | 19 % | 18 % |
| value on routes 5 x C > 2,000 | 1 % | 2 % | 3 % | 8 % | 18 % | 23 % |

Judged against history: 1342 is right (Venice-Alexandria C 154, -Constantinople 154, -Caffa 188, -Bruges 166,
Lubeck-London 80 are free; Genoa-Caffa 220 pays 1.0-1.3x; Venice-Nuremberg 119 free; Tabriz-Samarkand 252 1.9x,
Cairo-Timbuktu 514 6x, the whole Silk Road 880 14x). The Atlantic opens in the 16th century (Seville-Havana 411, about
1.2x for a trade nation in 1552). The ocean routes to Asia stayed dear: Lisbon-Calicut 600-630 about 5x for Portugal in
1552 and 3.4x for a Global Trade land power in 1752, Lisbon-Canton 890 about 4.5x for a trade nation in 1752, and
Europe-Asia trade was 0.4 % of world trade value then. Late land ranges reach 1,500-3,000 km overland, generous for bulk,
but land trade is 20-25 % of trade value and long land routes carry high-value goods; tightening land would also cut
Asia's inland trade, so land stays.

Change (2026-11-29, Jan): Global Trade's `trade_sea_efficiency` 0.15 -> 0.50. Holders: 30 countries and 12 % of trade
value in 1602, 59 % in 1752, 85 % in 1837. Lisbon-Canton about 1.5x, Lisbon-Calicut 1.0-1.4x in the 18th century; land
and everything before about 1600 unchanged (merchant house sites of 1342 too). Static estimate on the run's trades:
capacity for the same trades -4 to -6 % from 1652, surcharged value 18 % -> 6 % in 1837. Not tested in game; the AI's
use of the spare capacity is not modelled. Named route costs from the matrices in
`pp_workspace/trade_range_study/sim/data` (run 77768726).

## 8j. The AI's own trades: fewer changes (2026-12-24, eight full games)

Many countries see the same price gap in the same month, all book it, and it is gone when the goods arrive. Five years on, the best
trade a country does not hold pays less than the one it holds. Each move also leaves capacity idle while the new trade starts.

| Define | Vanilla | PP | What it does |
| --- | --- | --- | --- |
| `AI_PERFORMANCE_TRADE_ATTEMPT_PER_GOOD` | 5 | 3 | tries per good and market in the monthly search |
| `AI_STEAL_MERCHANT_CAPACITY_RATIO` | 0.1 | 0.03 | share of a market's capacity it may move a month (never less than one unit) |
| `AI_STEAL_MERCHANT_CAPACITY_PROFIT_MARGIN` | 1.25 | 1.75 | how much better the new trade must be |
| `AI_IMPORT_INPUT_GOODS_SCORE_BONUS` | 2 | 5 | imports the local buildings lack |
| `AI_IMPORT_POP_NEED_SCORE_BONUS` | 5 | 5 | imports the people lack (was 10 here from 2026-10-01) |

Replayed on saves of eight dates with nine assumptions about prices and supply: trade profit +2.5 to +4.4 %, value shipped -0.8 to
+1.1 %, unmet pop demand about 0, unmet building inputs -2 to -5 %, new trades -21 %. At two tries the profit rises further, but less
is shipped: part of it is a price gap left open. Players' automated trades read the same values.

## 7. Open

- Treaty flows (per country pair) and the Paris constant (+0.1) in the attraction.
- Access: river edges the tracer misses (12 % of lines touching an untraced river are charged) and the direction of
  rivers traced both ways; open-sea tiles on a few ocean crossings; the 0.4 in K.
- Monthly drift inside the food sim (market switches after the first tick, founded markets) is not modelled.
