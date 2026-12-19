# Country finetunes

Hand-tuned changes for single countries, one entry each: what and why.

- **Brandenburg-Prussia: the Potato Orders** (2026-12-19, Jan: Prussia should grow strong through potatoes; not tested
  in game). Decision `pp_bra_potato_orders_decision` (BRA, PRU; `decisions/pp_brandenburg_decisions.txt`) from the Age
  of Absolutism while the country holds 2+ grain or pulse locations (wheat, millet = sturdy grains, legumes) where
  potatoes grow. Taking it teaches potato farming (`pp_potato_farm_advance_general`) and turns the most populous such
  locations to potatoes: raw material and every farm level of the old crop, swapped tier for tier into potato farm
  levels on the same land (`scripted_effects/pp_potato_effects.txt`). Two step events follow (`events/pp_potato_events.txt`),
  each with a stronger permanent modifier (`pp_potato_orders_1..3`: potato output +20 / +35 / +50 %, peasant food
  -0 / -3 / -5 %). Options: the Orders (3, then 5, then 6 locations, steps 2-4 and 3-5 years apart, peasants angry),
  the royal field (1, 2, 3 locations, 5-8 years apart, peasants pleased), or bread (nothing); the AI takes the Orders
  and every step. Why: in runs b8ebac16 and 7f94168e Brandenburg planted no potato; the AI's Columbian exchange spreads
  tobacco to Asia, potatoes in Europe 3-5 locations after 1700; vanilla's Potato King event (`flavor_brapru.33`, BRA
  only, from 1700) swaps two raw materials but gives no potato farming in PP. A first-tier potato farm level makes 0.11
  potato against wheat's 0.166 at the same price and land, so +50 % brings it level with wheat. Vanilla's event stays.
  `tests/test_potato_orders.py`.

- **Great Yuan: cheaper canals, closable and stronger county offices** (2026-12-18, Jan, not tested in game). The
  Jiangnan Canal Network's upkeep is a third (manual labour 0.15, lumber 0.037 a level; 0.45 / 0.112 before). The
  Zhixian (vanilla, emperor of China only) may be closed again, by player and AI (`shutdown: keep` in its blueprint),
  gives twice vanilla's maximum control and nobles' power in its location (+20 % / +50 %) and takes half vanilla's
  upkeep goods (paper 0.125, weaponry 0.05, tools 0.025, fine cloth 0.025); its blueprint is a REPLACE copy of the
  vanilla block, pinned. Why: in twelve full runs the Yuan earned 193 gold a month in 1342 and spent 295; its 261
  Zhixian cost 64 of that and its 161 canal levels 25, at a mean control of 0.13. First bankruptcy 1348-1354, then one
  every five years, and the realm is under 500 locations by 1357. Jan: the country has to get over its first hump;
  together the three cuts take about 49 of the 89 gold the two buildings cost.
- **France: no adjustments** (2026-12-18, Jan: "I just want vanilla conditions. No adjustments, no France
  adjustments"; not tested in game). France starts and plays as vanilla sets it, and nothing in the mod names France.
  Removed that day: its lucky-nation rules (weaker-target and one-war-at-a-time scoring, the realm aim on countries
  ruling from the France region, no Iberian land before 1450, the planned-war bans with Castile and the Papacy), its
  colonizer aims (Africa route, Mascarenes, St Lawrence, Louisiana and the Antilles; vanilla's
  `avoid_african_colonization` and `avoid_american_colonization` apply to it again), and the rules of others that
  existed for France's sake: England has vanilla's `england_conquer_france` again (x15 on all of France) and Castile
  may take French land and plan wars on countries ruling from France. Its treasury and Great Offices of the Crown
  were vanilla since 2026-10-22. Measured before the removal, twelve full runs with the aims and without the bonuses:
  France dead or under 30 locations by 1837 in eight; the crown earned 10-21 gold against 17-65 spent in the first
  save of every run (nobles taxed at 9-16 %, England 30-55 %; 18 castles, England 5).
- **Portugal, Castile/Spain, England/Great Britain: American colonization aims; Iberians later** (2026-12-09,
  Jan, not tested in game). AI area preferences, desire only (+5), by age: Portugal Brazil (3); Castile/Spain the
  Caribbean (3), the mainland from Mexico to the Andes and New Granada (4); England/Great Britain Virginia to Maine (4),
  Hudson to Georgia and the Lesser Antilles (5) (`area_preferences/pp_colonizer_preferences.txt`, `on_action/pp_country_finetunes.txt`). The Christian Iberian
  skip of the New World institution waits until it is 20 % of the way into the capital (Lisbon about 1461, Valladolid
  about 1468 in run 0b1f90e6, both 1442 before). Why: run 0b1f90e6 settled the East Coast about 85 years late, England
  went to Canada and the Plains, the Caribbean had 6 colonial locations in 1502 and 26 in 1602. The rest of the set
  (colonial range advance weights, colony size, Settlement, cash-crop farm sites) is systemic: constructor AGENTS.md
  "North America Settlement Set".
- **Ottomans and Mamluks: historical rivals; loose Mamluk vassals** (2026-12-09, Jan: "an alliance is bad, the royal
  marriage is bad"; baked into the start, no script). Run ac3b60ce: the Ottomans allied the Mamluks in 1782 and married
  into them in 1794 while holding the Egypt claim and planning war on them; vanilla's alliance forbids war between allies
  and its "desires our land" term only counts below opinion 150. Now a fixed opinion of -75 both ways from the start
  (`main_menu/setup/1337/18_pp_opinions.txt`, bias `pp_opinion_historical_rivals_tur_mam`): an alliance needs opinion
  >= 0 on both sides and ends by itself below it, and the land term stays on (improve relations +100, alliance +50,
  marriage +20 cannot lift them to 150). A marriage costs only -7.5 more (the AI weighs opinion x0.1 there). The 14
  Mamluk vassals of 1834 (nine since 1342) never revolted: a subject declares only at a 25 % win chance counting the
  overlord and all its other subjects. The Mamluk government reform now carries `subject_loyalty = -25` (vanilla's
  sources 5-15; `government_reforms/pp_government_reform_adjustments.txt`): disloyal vassals form independence
  movements and cannot be annexed; a revolt still needs that chance, most likely once an Ottoman war breaks the
  Mamluk army. Not tested in game.
- **All countries: subjects integrate faster** (2026-12-09, Jan). Vassal and fiefdom annexation: speed 2 (1), 5 years
  (10), opinion 100 (150), stall 75 (125); AI bordering control 0.25 (0.35), annex diplomatic priority 3 (2). Run
  ac3b60ce, 1834: 15 annexations running for 377 subjects; of Muscovy's 36 subjects 1 tributary, 3 under 10 years,
  20 without a bordering Muscovite location, 2 next to Muscovite land under 0.35 control, 10 annexable (7 of them at
  0.353-0.359). Watch: enclave land annexed back at low control may be released again. Not tested in game.
- **Ottomans: the Caucasus, Pontic and Empire aims at a tenth for real; what conquer desire does** (2026-12-03, Jan, not
  tested in game). The three vanilla aims were `modifier = 0.1`, meant as a tenth: the game multiplies conquer desire by
  1 + modifier, so 0.1 was x1.1, and any positive aim also lets land beyond the AI's normal reach count. Now -0.9 (x0.1).
  What a conquest aim can and cannot do (EU5 1.4.9, checked in four runs): desire per location is capped at 100, and
  with the Egypt aim 92 % of Egypt and the Levant sit at the cap, so a stronger aim there changes nothing; peace deals
  in PP do not read desire at all (the border gore defines put every location at the same value, so the winner takes
  bordering land by cost); the war planner uses desire to make a country a candidate and as the base of its score,
  which a casus belli (x25), bordering (x5), a royal marriage (x0.1) and the chance to win then dominate. The Mamluks
  are the Ottomans' top desire target in every save after the aim, yet one of 70 Ottoman wars went against them. In
  `ai_scripted_expansion_score` the `multiplier` entries of all matching rules add up (+1 and -0.75 give x1.25), and
  +60 is a few percent of a score without a casus belli. More desire tuning will not move the Ottomans.
- **Mamluks: the Nile flood bites** (2026-12-03, Jan: only this event). Vanilla's "Flooding of the Nile"
  (`flavor_mam.45`, four-yearly pulse, needs all three delta provinces) as a same-path copy of
  `in_game/events/DHE/flavor_MAM.txt`, only this event changed: at most every 30 years (50); relief costs vanilla's scaled
  gold at scale 24 instead of 8 (`script_values/pp_nile_flood_values.txt`, roughly 3x) and needs the gold in hand, the
  AI takes it whenever it can pay; without relief the flood also takes buildings in the three flooded locations: the
  largest, one plus one per five buildings standing there, each a quarter of its levels and at least one
  (`scripted_effects/pp_nile_flood_effects.txt`, the pattern of vanilla's earthquakes). Prosperity and the 10 % of the
  people as in vanilla. Port the file on game updates. Not tested in game.
- **Nile delta: +15 % instead of +25 %** (2026-12-03, Jan: reduce the Nile bonuses a little). Vanilla's historical base
  values `nile_delta_<good>_base` give the location's good +25 % output in 17 delta locations (wheat in Cairo, Damanhur
  and Samanoud; rice, sugar, fruit, cotton, fiber crops, legumes); `main_menu/common/static_modifiers/
  pp_nile_delta_adjustments.txt` replaces the seven modifiers with +15 %. An output modifier counts for every producer
  of the good in the location. Vanilla's Mamluk advance `masters_of_the_nile` (age 3, extreme food bonus) is untouched.
- **Mamluks: never north or east; west, Arabia and up the Nile** (2026-12-02, Jan: "Definitely not going north ...
  restricted to the west or towards Arabia", not tested in game). Vanilla gives the Mamluks no conquest aim (only the
  defensive personality), so they took whatever neighbour scored best: 54 locations in Anatolia by 1511 in a load of
  run 2ae8dd7a, land from the Ottomans in 5 of 9 runs, an attack on the tied-up Ottomans in 1534. Now, given to MAM at
  start (`on_action/pp_country_finetunes.txt`): `pp_mamluk_no_north` (-1000 on Anatolia, the Caucasus, the Balkans,
  Persia and lower Iraq: no location there is kept in a peace) and `pp_mamluk_west_south` (modifier 2 on the Maghreb, Arabia
  and Nubia); `ai_scripted_expansion_score/pp_mamluk_aims.txt`: the planner never declares on a ruler seated in the
  blocked lands and scores rulers seated in the three aim regions +30. The Levant and the Jazira are neutral, so lost
  Syrian land can come back in a war someone else starts. Wars declared on the Mamluks are untouched. Costs: they no
  longer take Cilician Armenia (1375 in history) or the beyliks on the Syrian border, and they never start a war to
  win the Levant back from the Ottomans. `tests/test_mamluk_aims.py`.
- **Russia and Lithuania: Russia can form, Vladimir joins Muscovy, Lithuania takes Ruthenia** (2026-11-27, Jan, not
  tested in game). Why: in 13 full runs Russia never formed; Muscovy reached the 50 % in 6 and was stopped in 5 by the
  city of Vladimir alone. Vladimir (VLR) starts with Muscovy's ruler (Ivan Kalita rules MOS, VLR, NOV, NZH, KOS, UGL and GRS
  in vanilla's setup): a personal union, IO `union`, no senior partner on day 0, Muscovy
  senior and VLR junior by 1347 (run 5d232536), VLR out of the union by 1492; no location passed between the two in 12
  of 13 runs. Vanilla content gives no union a way to fold a member in (`enable_annexation_of_members` has no source),
  and union members cannot declare war on each other, so no aim could reach it. Meanwhile Kyiv ate the Golden Horde
  (largest East Slavic state 1402-1502 in 5-6 runs) and Hungary ended as Ruthenia's largest owner in 7 runs. Jan: a
  targeted change, no general rule for union seniors; "the Lithuanian aim makes sense".
  - Forming Russia (`formable_countries/pp_formable_adjustments.txt`, TRY_REPLACE of vanilla `RUS_f`): Novgorod, Tver
    and Vladimir count when the former, one of its subjects or a union partner holds them (was: owns each); Moscow,
    the capital rule, not a subject, 50 % of the Russian region plus Severia and Kursk stay. Forming takes no land:
    vanilla's `form_effect` only sets the rank, subjects and union partners keep theirs. The same rule for Vladimir and
    Novgorod in `rus_proclaim_tsardom_decision` (`decisions/pp_russia_decisions.txt`, TRY_REPLACE).
  - The Patrimony of Vladimir (`pp_mos_vladimir_patrimony_decision`, same file): Muscovy/Russia, while in a union with
    an AI Vladimir that is the junior side, not a subject, at peace, owning Moscow, annexes it (vanilla's
    `annex_country`, as Navarre's Normandy decision). The AI takes it at once (ai_will_do 100); a player chooses. Picked
    over an aim (union members cannot fight each other), a cheaper union integration (vanilla has none to make cheaper)
    and a setup change (the setup is the World Builder's generated start; removing a country breaks the start ladder
    tests). Vladimir's own expansion (76-145 locations in 4 runs: Nizhny Novgorod, Kostroma, Suzdal, Murom) ends; that
    land is Muscovy's to take now, by its Gathering of the Russian Lands aim.
  - `russia_conquer_region` (vanilla x26 on Russia, the steppe, the Urals and Severia, given at `on_game_start` to every
    country with its capital in the Russian region): only Muscovy and Russia keep it; `pp_russia_conquer_region_trim`
    removes it a day after the grant (`on_action/pp_country_finetunes.txt`). Smolensk, Novgorod, Tver, Ryazan and the
    rest keep the setup's `generic_conquer_home_region`. A gift trimmed, like the Maghreb's control gifts below.
  - Lithuania (`ai_scripted_expansion_score/target pp_lithuania_ruthenia.txt`): +30 target score on every country
    ruling from Ruthenia or the Smolensk area, war targets even where they are not neighbours after 36 months of peace
    (the Ottoman and Brandenburg pattern: a candidate list of every such country, score = tax base x 10 + 30; it opens
    a planned war only, the peace AI still takes border land by its own rules); vanilla's `lithuania_conquer_ruthenia`
    (setup preference of LIT) 5 -> 10 with the Smolensk area added (REPLACE in `pp_conquest_preferences.txt`; Lithuania
    took Kyiv in 1362 and Smolensk in 1404). Lithuania is not a lucky nation: no strength or one-war rule.
  - Retired: Hungary's Ruthenia aim of 2026-10-09 (`pp_hungary_go_east` x2, `pp_hungary_east_focus` +30,
    `pp_hungary_east_targets`); Kiev's `pp_kiev_go_west` stays.
  Only a new game shows: whether the AI takes the decision on the first day (or the first AI decision pass), whether
  annexing a union partner by script keeps the union's other members (Nizhny Novgorod, Kostroma) in it, Lithuania's
  wars against Kyiv and Smolensk, and Russia forming. `tests/test_russia_lithuania.py`.

- **Maghreb: the control gifts of the base game and Across the Pillars cut** (2026-11-27, Jan, not tested in game).
  Why: in four observer runs Morocco, Tlemcen and Tunis never declined; their population-weighted control rose from
  about 0.32 in 1342 to 0.85-0.91 in 1837, inland and desert included, above Western Europe (0.67-0.76) and about 0.2
  above Castile at equal proximity. Part of it were permanent country and region gifts with no counterweight. Jan: "It's
  fine if their cities have decent control, but inland should be hard." Rule: flat monthly control to a fifth (the size
  of the 0.0005 base rate), maximum rural control and the Atlas proximity relief halved, separatism and rebel growth
  reliefs by a third; every other line, the flavour and a conditional gift's bad side stay vanilla. Objects (mod value,
  vanilla in brackets):
  - Makhzan bureaucracy (Morocco, DLC; `bureaucracies/pp_bureaucracy_adjustments.txt`, TRY_REPLACE): neutral monthly
    control 0.0005 (0.0025); Central Makhzan's +25 % impact on it stays.
  - Support of the Banu Abd al-Wad (Tlemcen reform; `government_reforms/pp_government_reform_adjustments.txt`,
    REPLACE with the DLC's stability inject in the copy): monthly control 0.002 x (tribes satisfaction - 0.5) while the
    tribes are above half satisfaction, at most +0.001 (+0.005); below half 0.01 x as vanilla, down to -0.005. Its
    tooltip line `monthly_control_with_tribes_satisfaction` named vanilla's range; it reads without numbers now
    (`localization/replace/english/pp_vanilla_overrides_l_english.yml`).
  - Desert Power upgrade (Maghrebi and Amazigh tribes privilege; `estate_privileges/pp_estate_privilege_adjustments.txt`,
    TRY_REPLACE): monthly control 0.0005 (0.0025).
  - Ibadi Majlis (reform from a Maghrebi culture decision; REPLACE): monthly control 0.001 (0.005).
  - Local Tribal Strongholds (tribes privilege, capital in the Maghreb; existing TRY_REPLACE): maximum rural control
    0.025 (0.05). Negotiated Authority (policy of Morocco's Bled al-Makhzen law, DLC; `laws/pp_law_adjustments.txt`,
    TRY_REPLACE of the whole law): maximum rural control 0.025 (0.05).
  - Atlas Strongholds (Morocco advance; `advances/pp_country_advances_adjustments.txt`, TRY_REPLACE): hills proximity
    impact -0.1 (-0.2), mountains -0.165 (-0.33).
  - Guardians of Ifriqiya (Tunis reform; REPLACE): separatism -0.1 (-0.15), rebel growth -0.00067 (-0.001).
  - Separatism -0.033 (-0.05): advances Moroccan Bay'a (Moroccan culture), Agraw Council (Amazigh culture group),
    Caliphal Claim (Tunis). Separatism -0.1 (-0.15) Agraw Federation (Kabyle), -0.067 (-0.1) Amenokal Paramountcy
    (Tuareg) and Diwan of the Azzaba (Mozabite), DLC reforms (TRY_REPLACE).
  - Research cost: Across the Pillars' six tribes privileges (Abid al-Bukhari, Gharb War Tribes, Guich Tribes, Masmuda
    Atlas Pact, Tuareg Imghad Vassalage, Zenati Mounted Levy) now pay the tribes privileges' -0.075 research like the
    base game's (`zz_pp_tribes_privileges_research.txt`, TRY_INJECT); Desert Power carries it in its replacement.
  Left alone: pure flavour (Shurfa Status, the Marinid Zenata confederation, Bay'a law, Al-Caid, Morocco's privileges:
  legitimacy, devotion, prestige, slots, estate power); the advances' stability decay reliefs (-0.00025 each, the
  common size of country advances everywhere); timed event modifiers (Maghrebi culture events 25 years, the Saharan
  trade post 100 years, Garrisoned Stronghold 10 years); town rights (Medina Charter +0.05 local max control in towns:
  cities may keep decent control); maluses (Makhzan's and Diwan al-Gharb's separatism, Ibadi Imamate's max control).
  `tests/test_maghreb_control.py` pins each value as a ratio of today's vanilla; a game update that moves one fails
  there. Expect: the Maghreb loses control inland over the centuries (base rate and its proximity only), a little
  less tax and manpower, more separatism and rebels; players of these countries see the same cut values.

- **Start adjustments: the AI takes them, a player chooses** (2026-11-19, Jan, not tested in game). A country's change to
  the vanilla treasury is one scripted effect, `pp_start_adjustment_<tag>` in
  `scripted_effects/pp_country_start_adjustments.txt` (the numbers live only there): Ottomans +1,500, Byzantium -1,000,
  Muscovy +500 gold. On the first day of a new game, `pp_country_start_adjustments` (`on_action/pp_country_finetunes.txt`,
  after the `delay = { days = 1 }` of `on_game_start`, so every player holds a country and `is_ai` means who plays) gives
  an AI country its effect, always, observer games included (every country is AI there); a human player gets the
  country's event (`events/pp_start_adjustment_events.txt`: `pp_start_adjustments.1` Ottomans, `.2` Byzantium, `.3`
  Muscovy). "Take this start" calls the same effect (ai_chance 100), "Keep the vanilla start" changes nothing (0). The
  text says what PP changes and why, with no numbers: the option tooltip shows the effect. Only money goes this way; aims,
  conquest preferences, opinions, advances, formables and privileges stay as they are, for players too. Replaces
  `pp_country_finetune_start_gold`, which gave the gold at `on_game_start` to every country, players included. Why:
  Discord "Byzantium starts with -900 gold (vanilla they start with ~30)" (2026-11-16): vanilla's setup gold plus PP's
  -1,000; Jan: players of these countries decide, the AI always takes it. A new money adjustment = its effect, its event
  and text (`main_menu/localization/english/pp_country_finetunes_l_english.yml`) and its branch in the on_action;
  `tests/test_country_start_adjustments.py` ties them together and fails on any other treasury change in an on_action.
- **Country advances that showed a bare title get goods output** (2026-11-02, Jan, not tested in game).
  `advances/pp_empty_advance_effects.txt` injects vanilla's food tier number as output of the goods each advance is about,
  on 18 country, culture and religion advances (Tamed Steppes, Chinampas, Holy Rivers, Fertile Rivers ...). Why: the mod
  values their only line, vanilla's food modifier, 0. Same for the event modifiers of England (`invested_in_farming_output`),
  Russia (`unattended_crops`) and Tunis (`tun_control_over_countryside_restored`) in `static_modifiers/pp_empty_effects.txt`.
- **Ottomans: a claim on Egypt, no scripted war** (2026-11-29, Jan: "are you forcing a war ... via a script? That would
  affect the player ... Much rather ... they have the conquer desire and maybe get claims"). The events `pp_ottoman.3`
  to `.42` no longer declare anything: each gives the Ottomans the casus belli `cb_annex` on whoever holds Cairo
  (`scripted_effects/pp_ottoman_effects.txt` `pp_ottoman_claim_egypt`) when Egypt stands, there is no war or truce
  between them and no such casus belli is held already (`pp_ottoman_egypt_claim_ready`). No treaty is annulled, nobody
  is made a rival, no war is declared; the rule is the same for the AI and a player (a player holding Cairo was
  attacked by the scripted declaration before, with every treaty to the Ottomans annulled). The wish for Egypt stays:
  while Egypt stands the war planner counts every target outside Egypt and the Levant a twentieth
  (`pp_ottoman_egypt_first`). It was the only scripted declaration of war in the mod. Not known: how often the AI now
  takes Cairo (a royal marriage still divides its wish by ten, and it needs its own war readiness); the two runs with
  scripted wars took Cairo once (0f0a5482) and lost Constantinople to Hungary once (fda925aa). The paragraph below is
  the history of the scripted version.
- **(replaced 2026-11-29) Ottomans: the AI declares the war for Egypt itself, and plans no other war while Egypt stands** (2026-11-28, Jan:
  "100 % laser focused to go to Egypt"). Why, from run 2ae8dd7a (saves 1487-1547): the power base held from about 1497,
  the Ottomans did take about 90 Mamluk locations in a war that ended 1503.7 (Mamluks 258 -> 169), then a truce to
  1515.6; the Mamluks and the Ottomans had a royal marriage since 1490 (the AI target scorer multiplies a target with a
  royal marriage by 0.1); Hungary attacked in 1514, and in 1518, right after, the planner chose Kiev, a war that ran to
  about 1537; the Mamluks attacked the tied-up Ottomans in 1534 and got back to 244 locations, with a new marriage and
  truce to 1552. The scripted +60 x2 Mamluk score did not beat the marriage and the northern targets. Now:
  `scripted_triggers/pp_ottoman_triggers.txt` `pp_ottoman_egypt_stands` (power base, Cairo held by a ruler from Egypt
  or the Levant that is not an Ottoman subject) and `pp_ottoman_egypt_war_ready` (+ not at war with Cairo's owner, no
  truce with it, not losing any war, so wars declared on the Ottomans do not block it, and an army at least 2 x Cairo's
  owner's, `script_values/pp_ottoman_values.txt`; 1.5 x in the two test games); events `pp_ottoman.3` to `.42` (AI only, `is_ai` in every trigger, a player decides
  his own wars; historical events with monthly chance 100, so a war follows in the month the truce ends; one per war and
  each after the one before, because the engine logs an error for a historical event that may fire twice; forty since
  2026-11-29: the six of `.3` to `.8` were spent by 1642 in run 669f8e8e, with the Ottomans at 430-620 locations, and
  Cairo stayed Mamluk, while in run 0f0a5482 the wars of 1638-1697 with a larger empire took it) call `scripted_effects/pp_ottoman_effects.txt`
  `pp_ottoman_declare_egypt_war`: all treaties with Cairo's owner annulled (the royal marriage; 1490 and 1537 in the
  run), both rivals and historical rivals (a rival takes -100 off the AI's royal marriage chance), `cb_annex` (take
  capital, conquered land at half cost) on Cairo's owner, the declaration, a war count; while Egypt stands, `pp_ottoman_egypt_first` cuts every target outside Egypt and the Levant to a twentieth in the
  war planner (defensive wars untouched). Once Cairo is Ottoman, `.2` and the North Africa aims take over as before.
  `tests/test_ottoman_egypt.py`. In game (two loads of run 2ae8dd7a's saves, army gate 1.5 x): the wars start, also
  during Hungary's coalition war, and the marriage ends; Cairo fell in neither. From 1507: war 1515.10 to 1520.6, the
  Ottoman Levant 29 -> 42 locations, Mamluks 169 -> 186. From 1487: wars 1487, about 1494 and 1510, Ottomans 437
  locations in 1511 (563 by 1507 in the run), Mamluks 233 with 54 in Anatolia: they attacked too early, hence 2 x.
  Open: the wars are declared, not yet won; the peace takes little land per war.
- **Ottomans: the power base is size, then Egypt, then North Africa and Arabia** (2026-11-26, Jan, not tested in game).
  `scripted_triggers/pp_ottoman_triggers.txt`: `pp_ottoman_power_base` = owns Constantinople and at least 400 locations
  (was: no other ruler with a capital in Anatolia, which Cyprus, rebels and Mamluk vassals kept false until 1487-1767
  in nine runs; the size gate is first true 1447-1527 in 10 of 13 runs and ends if the empire shrinks). The Mamluk war
  target needs 12 months of peace (was 24): a war moves about 25 locations, Egypt takes several. New step
  `pp_ottoman_holds_egypt` (power base + Cairo): every ruler in the Maghreb, the Hejaz or Yemen scores +40 and x1.5 and
  is a war target across the sea (`pp_ottoman_north_africa` score, `pp_ottoman_north_africa_targets`), and
  `pp_ottoman.2` adds the preference `pp_ottoman_north_africa` (x3). Vanilla aims: Persia 1 -> 2, Hungary 1 -> 0.5,
  Caucasus, Pontic shore and the Empire -0.9 (Caucasus and Pontic were 0.5; set to 0.1 here, which is x1.1, fixed to
  -0.9 on 2026-12-03), `pp_ottoman_less_northeast` -0.25 -> -0.5.
  Why: in the nine runs since 2026-11-01 the north-east share of Ottoman land did not move (24-33 %), the Levant fell
  before 1650 in 3, Egypt once (1777), the Maghreb never; the Ottoman tax base was 1.3-4x the Mamluks' by 1492, and
  where the old gate held by 1490 the Levant fell 1517-1607. Preferences alone moved nothing; the gate and the war
  spacing are the levers. Watch: Ottomans losing Mamluk wars (5 of 9 runs lost land to them), wars across the sea
  against Tunis and Morocco, Hungary and the Habsburgs growing with less pressure.
- **Ottomans: a little more towards the Mamluks, North Africa and Arabia, a little less northeast** (2026-11-01, Jan, not
  tested in game). `area_preferences/pp_conquest_preferences.txt` REPLACEs vanilla's aims, which keep vanilla's steps: Levant
  + Egypt, Maghreb, Hejaz + Yemen modifier 1 -> 2; Caucasus and Pontic shore 1 -> 0.5. New `pp_ottoman_less_northeast`
  (-0.25 on the steppe, Russia, Ruthenia, the Urals, West Siberia), given at start in `on_action/pp_country_finetunes.txt`.
  Why: run 67859be2, 1,429 locations by 1819, mostly north and east, none in Egypt or the Maghreb. Jan: minor numbers
  only, no new gates, so the late `pp_ottoman_power_base` switch stays as it is.
- **Prussia is easier to form** (2026-10-28, Jan, not tested in game). `formable_countries/pp_formable_adjustments.txt`
  TRY_REPLACEs vanilla `PRU_f`: no nobles' Land Rights privilege required, nobles estate power above 10 % (vanilla
  20 %), clergy estate power below 35 % (vanilla 20 %); German culture, 75 % of `prussia_area`, peace and the military
  order / Powerful Dioceses rule stay. Why: in run 060ad1de Brandenburg owned all 44 Prussian locations in 1823 and
  failed only these three (seen in game). Jan: "very annoying".
- **Brandenburg aims at the Prussian lands too** (2026-10-28, Jan, not tested in game). Beside its marches aim (lucky
  nations, below) and as strong: the conquest preference `pp_brandenburg_prussia` (x3 on `prussia_area`, given at start
  next to `pp_brandenburg_marches` in `on_action/pp_country_finetunes.txt`); BRA/PRU +30 target score on every country
  ruling from the Prussia area (the Teutonic Order and the Prussian bishoprics;
  `ai_scripted_expansion_score/pp_lucky_nations.txt`), and those countries are war targets even where they are not
  neighbours, after 36 months of peace (`ai_scripted_expansion_target/pp_lucky_nations.txt`). The lucky-nation rules
  still hold (a stronger target counts x0.25, one war at a time). Why: forming Prussia (PRU_f) needs 75 % of
  `prussia_area` (33 of its 44 locations; no religion required), and across the observer runs Brandenburg held at
  most 20 of them; Pomerania-Wolgast or Bohemia took them. Jan: "giving Prussia its historic aims. Good."
- **Castile/Spain aimed at the Reconquista, then the Maghreb; no Castile-Portugal wars meanwhile** (2026-10-07;
  replaces the +200 Iberian Concord opinion of 2026-10-06, which the AI's war-target choice ignores).
  `ai_scripted_expansion_score/pp_reconquista.txt`: CAS/SPA and POR `never_attack` each other while a Muslim country
  has its capital in Iberia or the Maghreb; CAS/SPA +30 target score on Muslim Iberia (and the Maghreb, see below).
  `ai_scripted_expansion_target/pp_reconquista.txt`: those countries become CAS/SPA war targets across the strait
  (after 36 months of peace). `events/pp_reconquista_events.txt`: once no Muslim capital is left in Iberia, CAS/SPA get
  the conquest preference `pp_castile_conquer_maghreb` (x10). At start CAS gets vanilla's `castile_no_portugal_conquest`
  (vanilla: only after Rio Salado) and POR the mirror `pp_portugal_no_castile_conquest` (`on_action/pp_country_finetunes.txt`).
  Why: Castile conquered Portugal in every game; +100 opinion for 150 years and +200 for 100 years did not stop it.
- **Castile/Spain and Portugal never conquer each other, the whole game** (2026-10-11, Jan; NOT tested in game).
  Supersedes the Castile-Portugal parts of the 2026-10-07 entry and of the lucky-nations entry below (no 1450 end).
  Found: Castile's conquest tooltip on Viseu (save 1367) listed no preference line and 71 % desire although CAS held
  `pp_castile_spare_portugal` (-1). Decompile (1.4, same day): the conquer desire is multiplied by (1 + modifier) per
  matching preference and clamped at 0, so -1 already gives 0; the missing line means the preference check did not run
  in that game (it needs the historical AI choices rule and a per-area check). The peace AI floors every location's
  cede desire at 1.0 afterwards and never filters adjacent land, so no conquest preference stops a winner taking
  border land; preferences only stop planned wars for that land.
  Now: `pp_castile_spare_portugal` (North/South Portugal) and `pp_portugal_no_castile_conquest` (Galicia, Leon, Castile,
  Extremadura, Toledo, Andalusia, Murcia) -1000; vanilla's Rio Salado preference `castile_no_portugal_conquest`
  (-0.9, x0.1) REPLACEd with -1000 on Portugal. A first version (1c32d7c6) listed all five continents with an `allow`
  for areas the other holds: the in-game tooltip (1337) put every area under it, so `allow` does not filter areas; `pp_iberian_peace` never_attack
  always (was: while the Reconquista/Maghreb is open; the pre-1450 `pp_iberian_early_peace` and the 1450 event
  `pp_lucky_nations.2` are gone).
  `join_war_rules/pp_iberian_peace.txt` (same day): an AI Castile/Spain cannot join a war as an ally against a side
  Portugal leads, nor an AI Portugal against Castile/Spain (players may). `on_took_location_in_peace_treaty`
  (`on_action/pp_country_finetunes.txt`, `pp_iberian_return_peace_location`): a location an AI Castile/Spain takes from
  Portugal in a peace deal, or an AI Portugal from Castile/Spain, goes straight back to the loser. Iberian Concord is
  back (`biases/pp_country_finetune_opinions.txt`): +200 opinion of each other for 100 years from game start, replacing
  vanilla's decaying +50 good relations (note: high opinion also raises the AI's wish to ally). Not covered:
  inheritance/union.
  Check in game: Castile's conquest tooltip on a Portuguese location shows the preference line and no positive desire.
- **Colonizers daisy-chain down Africa** (2026-10-07, `area_preferences/pp_colonizer_preferences.txt`,
  `on_action/pp_country_finetunes.txt`, `scripted_effects/pp_area_preference_effects.txt`). For AI POR, CAS/SPA,
  ENG/GBR, HOL/NED, one day after vanilla's setup at game start and every new age: vanilla's
  `avoid_african_colonization` (all of continent Africa, which also holds the sea lanes along it) becomes
  `pp_colonizer_avoid_africa` (-0.9 on the African land areas without the stations), plus +5 preferences by age:
  POR route west + Madeira/Azores (age 2), route round the Cape + Cape Verde + St Helena (age 3); CAS/SPA Canaries
  (age 2); ENG/HOL route west + round the Cape (age 4); ENG St Helena (age 4), the Cape (age 6); HOL the Cape + Mascarenes (age 5). Why: no colonizer ever explored down Africa (in 1458 Portugal and Castile
  had the exploration advances and idle explorers but explored nothing); the India and Asia events need the route
  discovered. No events, only AI desire. Not tested in game.
  Added the same day: `pp_colonizer_avoid_europe` (-0.9 on continent Europe) for the same colonizers until the Age of
  Revolutions (removed at its start). Why: in run c4831a96 Castile ran two colonial charters in Arkhangelsk by 1497;
  Europe's empty land (Lapland, Finland, the Russian north, the Urals, North Atlantic islands) is for its neighbours.
- **Ottomans recover from defeat; Anatolia before the Balkans** (2026-10-07, not tested in game).
  `advances/pp_country_advances_adjustments.txt`: Seljuk Heritage (age 1) +war exhaustion -0.05/month, stability cost
  efficiency +20 %, rebel growth -0.1 %/month; Timariots (age 2) and Ottoman Bureaucracy (age 3) +5 % max control each.
  `ai_scripted_expansion_score/target pp_ottoman_anatolia.txt`: +30 target score on every country ruling from Anatolia
  (no named country; war targets even if not neighbours, after 36 months of peace); while one is left, Balkan and
  Carpathian targets score x0.25, except whoever holds Constantinople. Why: run d3c30c7a, the Ottomans reached 262
  locations by 1432 but Karaman was still standing; they lost the war against it (39 locations occupied), the Bursa
  province broke away (62 locations), bankrupt 1442, nobles' civil war 1447, stability -14 .. -46 until 1512 (62-76
  locations).
- **Muscovy: Gathering of the Russian Lands, more control** (2026-10-07, not tested in game).
  `ai_scripted_expansion_score/target pp_gathering_russian_lands.txt`: MOS/RUS +30 target score on every country ruling
  from the Russian region (war targets even if not neighbours, after 36 months of peace); at start the conquest
  preference `pp_muscovy_gather_russian_lands` (x2, Russian region; `on_action/pp_country_finetunes.txt`);
  `events/pp_gathering_russian_lands_events.txt` gives vanilla's `russia_conquer_ruthenia_baltic` from 1450 (vanilla
  1600). Skilled Tax Collectors (age 1) +5 % max control, +5 % max rural control. Why: run d3c30c7a, Muscovy grew
  steadily (26 -> 199 locations) but in 1512 Novgorod still held 128 and Smolensk 137, Kiev took Ruthenia, and Muscovy's
  control sat at 0.26-0.30 (159 of 496 possible tax).
- **Kiev west, Hungary east; Muscovy into the steppe** (2026-10-09, Jan, not tested in game).
  `ai_scripted_expansion_score/target pp_kiev_hungary.txt`: KIE +30 target score on every country ruling from the
  Carpathians (Hungary, Wallachia, Moldavia), and targets ruling from the steppe, the Volga or Russia count x0.25; HUN
  +30 on every country ruling from Ruthenia (Kiev, Halych); MOS/RUS +30 on every country ruling from the steppe or the
  Volga (the Golden Horde and its heirs); all of them war targets even if not neighbours (after 36 months of peace).
  (Hungary's Ruthenia half retired 2026-11-27, top entry.)
  At start the conquest preferences `pp_kiev_go_west` (Carpathians), `pp_hungary_go_east` (Ruthenia) and
  `pp_muscovy_conquer_steppe` (steppe + Volga), x2 each, and Muscovy +500 starting gold
  (`on_action/pp_country_finetunes.txt`; a start adjustment since 2026-11-19, top entry). Why: Kiev grew to 250-1,260 locations in most runs by eating the Golden
  Horde's steppe while Muscovy stayed small; Jan: Kiev and Hungary should fight each other, and Muscovy needs a push.
- **Ottomans +5 culture capacity** (2026-10-09, Jan, `advances/pp_country_advances_adjustments.txt`): all on
  Seljuk Heritage, researched at game start. Why: in run
  a3e3bb2a the Greek majority (353 k Greeks vs 220 k Turks at start) sat at satisfaction 0.02 and broke away in 1347.
- **Ottomans crush the Mamluks once their power base stands** (2026-10-10, Jan, not tested in game). Power base =
  owns Constantinople and no other country (Ottoman subjects aside) rules from Anatolia
  (`scripted_triggers/pp_ottoman_triggers.txt`). Then `ai_scripted_expansion_score/pp_ottoman_anatolia.txt` gives
  +60 and x2 on every country ruling from the Levant or Egypt, `ai_scripted_expansion_target/pp_ottoman_anatolia.txt`
  makes them war targets after 24 months of peace, and `events/pp_ottoman_events.txt` adds the conquest preference
  `pp_ottoman_crush_mamluks` (Egypt + Levant, x5). Why: run ac0ccc76, the Ottomans grew to 32 M people but left the
  Mamluks' 143 locations untouched until 1612 and then only took them as a tributary (Egypt frozen to 1837); vanilla's
  Egypt preference comes only 1475-1525 at x1, the same as Persia and the Caucasus.
  `casus_belli/pp_make_tributary_cb.txt` (REPLACE of vanilla `cb_make_tributary`, re-check after game updates): TUR
  never gets the make-tributary CB against MAM (the only way to a tributary is its `force_tributary` peace), so Egypt is
  conquered, not frozen as a tributary.
- **Serbia and Bulgaria look north to Hungary** (2026-10-09, Jan, not tested in game).
  `ai_scripted_expansion_score/target pp_balkans_north.txt`: SER/BUL +30 target score on every country ruling from the
  Carpathians (Hungary, Wallachia, Moldavia; war targets even if not neighbours, after 36 months of peace); the
  Ottomans and every country ruling from Anatolia count x0.25. At start the conquest preference `pp_balkans_go_north`
  (Carpathians, x2; `on_action/pp_country_finetunes.txt`). Why: Jan, tired of the Ottomans dying; Hungary gets a
  second front while it pushes east into Kiev.
- **Lucky nations: expansion aims for the first century** (2026-10-10, Jan, branch `lucky-nations-expansion`, tested in
  observer runs, see below). England, Muscovy, Brandenburg, the Ottomans, Portugal, Castile (and successors); France
  was the seventh until 2026-12-18 (top entry), so the run table below still lists it.
  `ai_scripted_expansion_score/target pp_lucky_nations.txt`:
  - all six: a target whose army, or whose overlord's army, is over 1.25x their own counts x0.25; while at war every
    new target counts x0.25 (one war at a time);
  - Muscovy and Smolensk never plan a war on each other before 1400 (3610b1ce: Muscovy lost 24 of 40 locations to
    Smolensk by 1357);
  - Brandenburg +30 on every country ruling from the
    Brandenburg, Pomerania and Mecklenburg areas (`pp_brandenburg_marches` x3); Portugal +20 on countries ruling from
    the Maghreb from 1400 (`pp_portugal_morocco` x3 on the Moroccan core, events/pp_lucky_nations_events.txt);
  - England: vanilla's `england_conquer_ireland` from the start (vanilla 1450);
  - Castile: `pp_castile_spare_portugal` (zero desire: the peace AI keeps every location scoring above zero, so
    vanilla's -0.9 `castile_no_portugal_conquest` still let Castile take Portuguese land, run 5e45c44e: Portugal
    67 -> 11 by 1437; -1000 and for the whole game since 2026-10-11, entry above).
  Never-attack rules only stop planned wars; alliance and event wars still happen, so the land a winner may take is
  steered by the -1 preferences.
  Observer runs 1337-1437 (historical personalities, normal aggression), locations at 1387/1437 (start ENG 138,
  FRA 163, MOS 26, BRA 27, TUR 23, POR 67, CAS 244):
  baseline 3610b1ce ENG 245/229, FRA 158/228, MOS 28/125, BRA 44/28, TUR 134/185, POR 67/68, CAS 318/337;
  v1 d2733167 206/246, 177/336, 153/267, 35/47, 149/294, 67/64, 277/277;
  v2 5e45c44e 248/243, 141/249, 166/233, 27/51, 88/114, 48/11, 314/344;
  v3 cacbb6a6 192/302, 187/158, 164/286, 38/55, 159/230, 67/68, 309/349;
  v4 5f9f0232 211/236, 209/299, 99/255, 38/94, 110/262, 67/68, 322/228;
  v6 d6dc966a (final: v5 England x4 + Ireland, v6 France spares Iberia) 251/274, 169/240, 159/239, 28/54, 3/39,
  67/73, 330/348.
  Thriving at 1437 (grown, never below 80 % of start): baseline 4 of 7, v1 5, v2 5, v3-v6 6 each. The misses that aims
  cannot fix: Ottoman revolts (v2 rebels took 55 locations in 1397; v6 the Akhis rose from 1 to 52 locations in 1357,
  Ottoman stability -12), France's dips from England's 1350s invasions (it recovers by 1437 in every run but v3).
  Second sample of the final version, cf982ee6 (stopped at 1392 for the deadline): ENG 235, FRA 105, MOS 136, BRA 27,
  TUR 172, POR 1, CAS 329: Castile took Portugal despite the -1 preference, so -1 does not reliably zero the peace
  desire (the war likely came from vanilla's Portuguese succession events); France fell from 163 to 105. Open.
  v7 (2026-10-10 after the deadline, NOT tested in game, not deployed): Castile's vanilla -0.9 on Portugal is removed
  while the -1 is active (if the engine keeps the stronger preference, the -0.9 left x0.1) and restored in 1450;
  the France rules of v7 are gone with the rest (top entry).

Observer run 0f0a5482 (2026-11-28 night, mod e1232e07, the 2 x gate): the power base came late, about 1630 (Hungary held the Balkans from 1482, the Ottomans stood at 200-340 locations until 1627). Then four scripted wars: 1638-1650 took the whole Levant and Arabia (151 locations), 1667-1672 lost about ten locations, 1678-1682 took nothing and ended with a royal marriage, 1692-1697 took Cairo and Alexandria. The marriage of 1682 stayed listed after the treaties were annulled in 1692 and did not stop the war. After Cairo the game's own wars took the rest (Mamluks at one location from 1777; Mecca 1742, Baghdad 1822; 1,149 Ottoman locations in 1837). One game.
