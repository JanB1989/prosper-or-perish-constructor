# EU5 migration rulebook

Verified 2026-09-25 on EU5 1.3.11 with Prosper or Perish, from 10 monthly saves (1345.5-12) with per-location
dumps of `migration_attraction`, its modifiers and probe markers, checked against the game's own per-pop migration
records. Code: `src/prosper_or_perish_constructor/worldbuilder/migration.py` (engine rules),
`food_sim.py` (`migration = true` switch). Numbers are thousands of people (k) unless noted.

Toy sheet: [EU5 migration toy (vanilla values)](https://docs.google.com/spreadsheets/d/1GLVtqd_hWFLIkoJR7iXl0PBpvhM9XiQjmezK3GB75AQ/edit)
(Google Sheet): one market, one monthly tick of section 2 with editable locations, pops and constants, and the rules.
Its sibling for market membership is linked in `market_rulebook.md`.

## 1. Channels

| Channel | Size (1345) | Mechanism |
|---|---|---|
| Market migration | ~20k people/month worldwide | this rulebook, monthly |
| Scripted migrations (`migration_manager`) | ~4.5k/month | `add_migration` effect: fixed amount per month for N months, province to province, one culture |
| Colonial charters | small | `colonial_migration_size` |
| Country action "Migrate Pops", expel, force-migrate peace term | ~0.9k/month | whole pops, player/AI action |

## 2. Market migration, once per month (at the monthly tick)

1. **Attraction** of a location: `A = local_migration_attraction + global_migration_attraction + (rural_migration_attraction if rank = rural_settlement else non_rural_migration_attraction)`. Script value `migration_attraction` returns it.
2. **Receivers**: the market's `migration={...}` list = its members with `A > average`, where the average is the plain mean of `A` over all market members, unowned ones included (saved as `average_migration_attraction`).
3. **Senders**: owned locations not on the list with at least 1,000 people. Smaller locations never send.
4. **Target**: one per sending location, used by all its pops.
   - Candidates: receivers in the same market with `A > A(source)` owned by the same country. Only if there are none: receivers of other countries.
   - Score = `(A(target) − A(source)) × exp(−distance / 480)`, distance = straight map-pixel distance between location centroids (≈ 900 km on the calibrated lon/lat). Highest score wins.
5. **Who moves**, pop by pop:
   - the pop type needs `local_<type>_migration_allowed` or `global_<type>_migration_allowed`. Base country: nobles, clergy, burghers yes; laborers, peasants, soldiers, tribesmen, slaves no. `province_starving` (mod) allows laborers and peasants; Free Peasantry allows peasants and laborers.
   - **room**: the target's size of that type must be below its `population_ratio` for that type (no ratio = no room). Peasants have no cap. A full target blocks; the pop does not look for another target. This makes nobles and clergy move every other month.
   - **abroad**: a pop only goes to a foreign target if its religion is the target country's primary religion or the target location's dominant religion. Others stay.
6. **How many**: per pop `max(0.001, size × migration_factor × (global_speed + local_speed) × (1 + global_speed_modifier + local_speed_modifier))`. `migration_factor`: nobles 1, clergy 1, tribesmen 1, burghers 0.5, laborers 0.1, peasants 0.1, soldiers 0.05, slaves 0.01. So most pops send exactly 1 person; starving provinces send ~1.5 % of nobles/clergy, 0.75 % of burghers and 0.15 % of peasants/laborers per month. Attraction never changes the amount.
7. Migrants keep culture and religion and join a matching pop at the target or form a new one.

## 3. What makes up attraction (per location)

| Term | Value × scale | Engine scale |
|---|---|---|
| `location_base_values` | +0.1 | always 1 |
| `development` | +0.0025 | development |
| `prosperity` | +0.1 | prosperity if > 0, else 0 |
| `surplus_jobs` | +1.5 per 1k (0.1 vanilla + 1.4 mod), up to +6 | min(4, free jobs) in k; free jobs = sum over every class but peasants, tribesmen and slaves of max(0, jobs − people), laborer jobs including RGO worker slots (mod define `POP_JOB_SURPLUS_SCALE_CAP = 4`, 2026-12-09; was +2 at 1k) |
| `unemployed_peasants` | −0.001 | unemployed peasants (k), approximately |
| `raw_material_relative_price` | +0.05 | relative price of the RGO good (can be negative) |
| `abundant_free_land` | +2.0 | 1 − pop/capacity when pop/capacity < 0.1 and pop < 10k |
| `available_free_land` | +1.0 | ≈ 1 − pop/capacity otherwise, while below capacity |
| `overpopulation` | −10 (−0.25 until 2026-11-29, −0.75 until 2026-12-25); also lets peasants of serf realms leave | max(0, pop/capacity − 1) |
| `province_starving` | −7.5 | province starving |
| `positive_province_food_growth` (EU5 1.3); EU5 1.4: the Stored Food modifier `pp_stored_food` | +0.045 | stored food in years (cap 2), applied as the modifier's size |
| `capital` / `province_capital` / `market_center` | +0.025 / +0.01 / +0.025 | 1 |
| RGO bonus `pp_rgo_bonus_<good>` | −0.05 … +0.1 | 1 |
| `pp_wb_lake` | +0.3 | 1 |
| buildings (`modifier` block) | 0.003 … 1.5 per level | employed levels |
| town rights | +0.1 … +0.33 | 1 |
| cabinet `promote_culture` / `promote_religion` | −0.15 on every location of the target province | ~1.3 … 1.9 (not the minister's skill; open) |
| cabinet `encourage_migration` | +1 on the target location | 1 |
| diseases (active outbreak) | −1.5 (plague −5.0) | outbreak |
| event and other timed modifiers | see `static_modifiers` | size |

For a simulation: take `A` from a dump and each month update only the dynamic terms (starving, free land,
overpopulation, surplus jobs, unemployed peasants, food storage, prosperity, development). This reproduced the next
month's `A` within 0.05 for 96 % of locations.

## 4. What makes up migration speed

- `global_migration_speed` = 0.002 in every country since 2026-12-09 (vanilla `country_base_values` 0.0001 + PP 0.0019 in
  `auto_modifiers/pp_country_base_values.txt`).
- PP migration set J (2026-12-09, Jan; sized by a one-month replay of run ac3b60ce's own migrations,
  `pp_workspace/migration_study/migration_proposal.md`): migration_factor nobles 0.2, clergy 0.2 (vanilla default 1),
  laborers 0.4, peasants 0.15 (0.1), burghers 0.15 (0.5, since 2026-12-25); peasants and laborers may move where the country leans to free subjects
  (`societal_value:serfdom_vs_free_subjects > 0`, auto modifier `pp_free_movement`); `global_migration_speed_modifier`
  +0.15 Banking, +0.15 Printing Press, +0.3 Global Trade, +0.3 Newspapers (first advance after Scientific Revolution;
  1.9x the base with all four).
  Since 2026-12-11 (Jan) the gate is `serfdom_vs_free_subjects > -20` and the serfdom side of the value carries
  `global_migration_speed_modifier` -0.9 at full serfdom (scaled by the value, about -0.18 at the gate): serfdom slows
  leaving and only deeper serfdom forbids it. The speed is read from the sender, so it slows moves inside the country
  and abroad alike and does not touch arrivals. It also slows flight from a starving province and Free Peasantry
  holders on the serfdom side (to a tenth at full serfdom). Sized on runs da027a62 and c1778a60
  (`pp_workspace/run_da027a62/gate_size2.py`, share of peasants and laborers able to move x speed): Western Europe
  0.20 -> 0.41 before 1442, 0.50 -> 0.67 in 1547-1642, 0.66 -> 0.77 after 1747; world 0.10 -> 0.22 and 0.43 -> 0.66;
  expected Western European moves 0.25 / 0.26 / 0.28 / 0.26 / 0.30 % of people a year by century (history 0.23 / 0.23 /
  0.28 / 0.28 / 0.42). Not tested in game.
  Replay: Western Europe 0.12-0.18 % of people a year moving before 1542, 0.24-0.30 to 1739, 0.34-0.39 after (game
  before: 0.03-0.08; history 0.23 / 0.28 / 0.42). At 0.0001 almost every move was the one-person floor per pop.
  The run report's Migration page reads the saves' `last_months_migrations` (dataset table `migrations`).
- `local_migration_speed` = 0.015 × province starving (mod) + 0.0025 × overpopulation scale; plague +0.01, expel people
  +0.01, `granary_town` town right −0.5 (stops emigration).
- `global_migration_speed_modifier`: societal value individualism (+0.5) … communalism (−0.5) by slider position, laws
  (cameralism +0.1), privileges (free towns +0.05, libro d'argento −0.1, creaghts +1.0), cabinet encourage migration +0.5.
  Most countries in 1345 sit between −0.1 and −0.4.
- `local_migration_speed_modifier`: expel people +0.5.
- EU5 1.4 adds conquest and discrimination migration (NPop defines, not yet measured in PP): a settler pull on
  attraction after a culture-shifting owner change (PP `SETTLER_PULL_BASE` 1.0, peak 2x instead of 3x, fading over 25
  years), a monthly emigration of discriminated pops (PP `DISCRIMINATED_EMIGRATION_MONTHLY_RATE` 0.001, half of vanilla),
  and vanilla's post-conquest flight (0.25 % over 12 months) and push factor (2x speed for discriminated pops).

## 5. Where it is in a save

- Location: `population.pop_stats.<type>.changes.MigrationIn/MigrationOut` (last month, per type) and
  `population.last_months_migrations = { from_pop destination pop_type pop_culture pop_religion amount allow }`
  (every moving pop with its target). `population_ratio` per type is the room cap.
- Market: `average_migration_attraction`, `migration={...}` (the receivers at the last tick, members order).
- Scripted migrations: `migration_manager`. Values change only on the monthly tick.
- Measuring kit, `tools/migration/`: copy `pp_mig.txt` (attraction, speed, allowed flags, starving) or `pp_mig3.txt`
  (plus land, food, jobs and probe scales) to `Documents/.../run/`, run it in the console before a save; values land in
  location/country variables (stored × 100000, negatives as unsigned 64-bit, booleans as 1e-05).
  `probe_*.txt` are the temporary marker files for engine scales. `save_extract.py SAVE OUT.pkl` parses a save
  (variables, flows, `last_months_migrations`, markets, buildings, town rights, countries). The in-game procedure is
  in `Documents/.../pp_testing/README.md`.

## 6. In the start-food simulator

`ppc worldbuilder food-sim --migration` (or `migration = true` in `[worldbuilder.start.food_sim]`) runs the rules above
between province/owner pools and drops the flat starving out-migration. Pool approximations: a pool stands for its
locations (average fixed attraction from base, development, setup statics, RGO bonus, market centre, province
capital and staffed buildings; dynamic terms from its state per average location), distance is km between pool
centres with decay 900 km, a capped pop type finds room while the target pool is below its start size
(`migration_room`), and the country speed modifier is one number (`migration_speed_modifier`, default 0). Religion
abroad is checked against the target pool's dominant religion. The exact location-level rules are
`migration.monthly_flows`.

## 7. Accuracy and open items

- Predicting every pop from the pre-tick state: 93–96 % of per-location outflow and 85–92 % of inflow by pop type,
  target of each sender 90–93 %, world volume within 3–4 %, also on months the rules were not fitted on.
- Remaining misses: near-ties between two targets and the few days between dump and tick.
- Open: the size of the promote culture/religion modifier; the exact laborer job count (building employment sizes).
