# Great Sites (player name: Resource Sites)

Players see the feature as **Resource Sites** (singular Resource Site; tiers legendary / major / notable) since
2026-12-04 (Jan: "great sites" could be read as wonders). Keys, files, variables and config keep `great_sites`, so
saves and tests keep working; `test_no_player_text_says_great_site` guards the player text.

Since 2026-12-04 (Jan) the historically outstanding mines, fishing grounds, forests and growing districts of
1337-1837 are named sites on their locations. A site raises the output of its good there, lets the good's buildings
stand there whatever the location's RGO, gives the capped lines more levels and, where it was one of the world's
largest, a site-only production method. Half of the sites are known when the game starts. The other half are hidden
and are found by expeditions. It is the counterpart of level scaling (`config/level_scaling.toml`): ordinary places
lose output as one good stacks up, the great sites are where it pays to stack.

Design and decisions: `pp_workspace/deposits/PLAN.md`. Research: one note per good under
`pp_workspace/deposits/research/` (2,294 candidate sites), the map page beside it.

## The table

`config/great_sites.csv` holds 1,130 sites (written by `pp_workspace/deposits/build_site_table.py`).

| column | meaning |
| --- | --- |
| `tier` | 3 legendary (20 %+ of world output at its peak; 95 sites), 2 major (5-20 %; 229), 1 notable (1-5 % or among the good's ten strongest; 806) |
| `state` | `known` (565) or `hidden` (565) at game start |
| `min_age` | the age the place first produced the good at a notable scale by any technique (age review 2026-12-04, `pp_workspace/deposits/age_review`); buildings unlocked earlier cannot work it; the site's text names the age when it is later than the first |
| `family` | `minerals`, `coastal` or `land`: which expedition finds it |
| `modifier` | set where the site is one of vanilla's 46 historical base modifiers (106 rows). The map attaches those, so they are always known. Their values are replaced by our tier values |
| `keep` | the Nile delta's seven rows keep the value in `pp_nile_delta_adjustments.txt` |
| `title`, `desc` | the site's name and its historical text, shown on the modifier, the map mode, the location chip and the find event |

Numbers are in `config/great_sites.toml`.

| what | value |
| --- | --- |
| output of the good in the location (RGO and every building) | +10 / +20 / +35 % by tier |
| extra levels on the capped mining and quarry lines | 0.5 / 1.0 x the good group's deep stack for tier 2 / 3, none for tier 1 |
| site-only method on legendary sites | 16 % of the building's output value, labour only |
| expedition cost | a quarter of a year's income, at least 40 gold; the Botanical Expedition 0.6 of that (2026-12-14, Jan: a bit cheaper) |
| areas one purse pays for | 4 near areas; a far area draws more, up to a full purse |
| cooldown per expedition type | 5 years |

## What a site does

- **Known site:** the location carries the modifier `pp_site_<id>` (or vanilla's own key) and the markers
  `pp_site_<good>` (tier), `pp_site_age_<good>`, `pp_site_levels_<good>`, `pp_site_known`, `pp_site_top_tier`.
- **Hidden site:** only `pp_hs_<id>` and `pp_site_hidden_<family>`. Nothing shows and nothing applies until a survey
  reveals it. A revealed site is known for good, whoever owns the location later.
- **Buildings** (`great_site_buildings.py`): a producer gated on its good's raw material may also stand on a known site
  of the good once the building's age reaches the site's `min_age` (117 producers of 49 goods). Capped lines read the
  site's extra levels as a "Great Site" row in the maximum-level tooltip (36 buildings). Legendary sites open a
  site-only method in a slot of its own (38 buildings).
- **Map mode** `pp_great_sites` "Resource Sites" (economy group; own icon, vanilla's Mining Charter town right picture (the gems goods icon is taken by the gems output map mode)): over every
  site the icon of its good on a tile of its tier's colour (gold legendary, purple major, blue notable). The icons are
  vanilla's raw goods marker (`gui/map_markers.gui`, `great_sites.marker_widget`, placed by
  `location_plan.render_markers`). The engine creates that marker only with `color_mode = raw_material` (tested in game
  2026-11-07 for the Location Plan mode; `map_markers = { raw_goods_marker = yes }` with a `map_color` shows none, also
  not in vanilla's market_food_balance), and a colour mode ignores `map_color`, `tooltip_key` and `legend_key`. So the map
  under the icons is the raw material colouring faded almost out, the tier colour sits on the icon's tile, and each icon
  has its own tooltip: the site's name as a link to the game's modifier tooltip, tier and state, the modifier's own
  effect lines (`GetModifier('<key>').GetDesc` in a row list, vanilla's situation-panel pattern), the extra levels read
  from the location's variable, the legendary method's name, the historical text.
- **Sites not found yet on the map:** while `[map_mode] shows_hidden` (config/great_sites.toml) is true they are drawn
  too, faded, with "not found yet" in the tooltip and the modifier they would give. They are drawn from display markers
  `pp_hsite_<good>` (tier) and `pp_hsite_levels_<good>`, set at game start and removed when the site is found; nothing in
  the script reads them (a test scans the mod), so a hidden site still gives nothing, opens no gate and stays hidden for
  the expeditions. A save started before 2026-12-04 has no display markers: its hidden sites do not show.
- **Location window:** a Resource Site chip in the chip row, with the same name and text.

## Expeditions

Three expeditions of our own replace vanilla's Highland Prospecting Survey and Coastal Survey
(`expedition_types/pp_great_site_expeditions.txt`, `pp_vanilla_surveys_off.txt`): the Prospecting Expedition
(minerals), the Coastal Survey and the Botanical Expedition (land). One rule for player and AI.

1. Starting one costs the game's 25 political influence and the gold above. The gold becomes the expedition's purse.
2. The capital's own area is surveyed at once where it still waits, for one near area's share of the purse. So a
   country of one location can survey its own land too.
3. Otherwise a start event offers up to three first areas: the nearest, the most populous, the farthest.
4. In each area the expedition works for 60 days (40 or 25 with a capable or fitting leader), taking goods from the
   market. Then every location there that is ours or a subject's is marked surveyed and every hidden site of the
   family becomes known. Each find is told in an event of its own with the site's text.
5. Where nothing was hidden, the prospecting and coastal surveys roll vanilla's temporary survey bonus instead. The
   botanical one gives nothing then.
6. After each area an event offers to press on to the nearest area still waiting, while the purse covers it, or to
   turn home. What is left of the purse comes back at the end.

A country can start an expedition only while it is at peace, off the type's cooldown, has the gold, and still has
unsurveyed land of the family (its own or a subject's).

## What the AI does

Behaviour only; the engine side is in the private notes.

- The AI looks at each expedition type every third month and rolls `ai_chance_to_check` (0.15), and only while it
  holds 99 political influence. Gold, debt and war do not enter its choice; our `can_start` adds war and gold.
- It answers the events itself: nearest area first, press on while the purse lasts.
- New game, 14 years as observer (2026-12-04): none in the first year, 9 by 1341, then about 25 a year. By 1351 the
  AI had started 121 botanical, 100 prospecting and 33 coastal expeditions in about 250 countries, none failed, and
  26 of about 290 locations with a hidden site on owned land had theirs found (839 locations surveyed for minerals,
  941 for land, 374 for coast). In 1341 68 of 1,684 countries held 99 political influence, in 1351 672 of 1,506.
- Pace to expect: a purse covers about four areas and the type rests five years. In the first full run the Old
  World's owned land was surveyed within about a century; after that expeditions follow new land (colonies, conquest).
  Knobs: `areas_per_purse`, `cooldown_years`, `ai_chance_to_check`.

## First full run (28166d52, 2026-12-04, zero-RGO build d11324ff, 1337-1837, one game)

Against run 879afa56 (same line without level scaling, harbour capacity and sites). Scripts in
`pp_workspace/deposits`: `run_summary.py`, `site_use.py`, `site_unworked.py`, `scaling_size.py`.

- Expeditions: 4,128 of ours from 1,183 countries, none failed. 450-650 per 25 years until 1411, 380 to 1436, down
  to about 90 around 1600, 120-170 again from 1712.
- Finds: 524 of the 565 hidden sites (167 by 1411, 208 by 1436, then 8-30 per 25 years as land gets owned), 42 of
  the 46 hidden legendary ones. 41 still hidden in 1837, 5 of them on owned land. Surveyed in 1837: 17,217 (minerals)
  and 17,238 (land) of 18,089 owned locations, 10,694 coastal. The finds run ahead of history (Tolfa 1352, Dongchuan
  1362, Zanzibar cloves 1457, Diamantina 1577); what a site gives still waits for its `min_age`.
- Worked in 1837 (a producer of the site's good stands there): 561 of the 1,085 known sites on owned land. Where the
  RGO is the site's good 359 of 473 (76 %, the reference run 340); where it is another good 202 of 612 (33 %, the
  reference 45, from buildings that need no RGO). Legendary sites: 38 of 89. Site-only methods run in 36 buildings
  (162 levels).
- Levels on sites: 2,799 (the same places in the reference run 2,272); 813 of them in 195 locations whose RGO is
  another good (210). On the RGO the sites did not draw more levels than without them (1,986 against 2,062).
- Size: the sites' output bonus is worth about 370 producer levels, 0.16 % of the world's 230,824. Level scaling took
  away an engine bonus that was worth about 6 % (1602) to 8 % (1837) of output in the reference run, so the two do not
  balance: goods made -10 % and location tax -12 % in 1837 against the reference.
- Least worked: sites of goods without a building line of their own (fur 0 of 18, wild game 0 of 8, sand 0 of 10,
  beeswax 1 of 10), medicaments (6 of 33, 24 of them legendary), pepper (4 of 26), sites of age 5 and 6 off the RGO
  (10 of 89), colonial and native owners with low control (Potosi stood unworked in 1837 at control 0.02).
- One script error, fixed afterwards: the area bonus compared the raw material of a location that has none.

## Tracking

- The save engine writes `expeditions` (completed and running, per country, with type, dates and, while running,
  purse, areas and finds) and the dataset keeps `great_site_markers`.
- The run report has the page "Great Sites" (`run_report_sites.py`): sites known over time, surveys, expeditions per
  country.
- Quick look at one save: `uv run eu5q --save NAME 'expeditions.group_by("expedition_type").len()'`.

## Tested in game (2026-12-04, EU5 1.4.9, new games)

- Loads without script errors from these files.
- Game start: 540 locations carry a known site, hidden markers on 193 / 17 / 313 locations (minerals / coastal /
  land), 227 of them on land nobody owns yet. Known own sites have modifier and markers, hidden ones only the hidden marker, vanilla sites the markers
  (their modifier comes from the map and `has_location_modifier` does not see it).
- Values: Potosi silver +0.35 from the site, Foca alum +0.20, hidden Tolfa nothing until found.
- Expeditions started by console for the Papal States, Bohemia, England, France, Castile: all ran and ended; Tolfa
  (Civitavecchia), Jachymov, Bytom, Cheb and Loket were found. At war or without land the start is refused.
- Home area: Speyer, Strasbourg and Haguenau (one location each) surveyed their own district in a day and found
  their sites.
- As England (player): the expedition panel lists the three types with texts and shows purse, areas and finds; the
  start event offers three areas; the area events (find, vanilla bonus, nothing) and the find event show; press on
  and go home both work. Map mode, tooltip, location chip and the "Great Site" row of the tin works' maximum level
  on Dartmoor show.
- Not looked at in the interface: the legendary site method (the gate pattern itself was tested 2026-11-22).

## Known limits

- A site of a good without a building line of its own (fur, wild game, beeswax, sand, and the herds and crops whose
  buildings need no site) only lifts what stands there anyway. On the zero-RGO line that is next to nothing for fur:
  no building makes fur as its main good.
- Vanilla's New World sites (Potosi and others) are known from 1337, as in vanilla: the map attaches their modifiers
  and script cannot take them off.
- The purse's cost of the next area is not shown in the option's tooltip.
- The find texts are the historical record, so a find in 1351 may speak of the 17th century.
- The map mode cannot fill locations by tier and show icons at once (the icons need the raw-material colour mode,
  which ignores `map_color`): the tier colour is on the icon's tile.
- The location chip's text uses `has_location_modifier`, which does not see vanilla's 46 map-attached modifiers, so
  on those locations the chip shows the fallback text (the map icon's tooltip names them by location).

## Files

- Config: `config/great_sites.csv`, `config/great_sites.toml`.
- Passes: `great_sites.py` (modifiers, markers, texts, map mode, chip), `great_site_buildings.py` (gates, caps,
  methods), shared names in `great_sites_data.py`; `uv run ppc great-sites apply|check`, part of `ppc build`.
- Hand-authored: `expedition_types/pp_great_site_expeditions.txt`, `pp_vanilla_surveys_off.txt`, the
  `pp_great_site_expedition_*` effects, triggers, values, events and text.
- Tests: `test_great_sites.py`, `test_great_site_buildings.py`, `test_great_site_expeditions.py`,
  `test_run_report_sites.py`.
