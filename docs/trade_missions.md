# Trade Missions

Jan, 2026-12-14. One new expedition, shown to players as **Merchant Voyage** (`pp_trade_mission_expedition`; "Mission" and "Embassy" are
building names, which a text may not type, `test_building_links`), that opens
a merchant house in a foreign trading port one step further along the Old World's sea routes.

**Why.** In the observer games Europeans hold almost no merchant capacity in Indian, South-East Asian and Chinese
markets and Asians none in Europe: a merchant house needs the host's opinion of 100 (`need_good_relation`), and the AI
never works for it. Tea and pepper therefore never reach their far buyers. The mission is the systematic,
non-scripted, any-country way to build a chain of footholds, Europe -> West Africa -> the Cape and the Swahili coast ->
Arabia and the Gulf -> India -> the Straits -> China -> Japan, or through the Levant into the Red Sea; the same rules let
a Chinese, Indian, Arab or Swahili trader work the chain the other way. No country names, no dates, no scripted wars,
the same rule for player and AI.

Status: built and unit-tested, **not tested in game**. See "Engine assumptions" before trusting any of it.

## Files

| File | What |
| --- | --- |
| `config/trade_missions.toml` | coasts, sea legs, every number |
| `src/prosper_or_perish_constructor/trade_missions.py` | writes the generated files (`ppc trade-missions apply\|check`, part of `ppc build`) |
| `in_game/common/expedition_types/pp_trade_missions.txt` | the expedition (hand-written) |
| `in_game/common/scripted_effects/pp_trade_missions.txt`, `scripted_triggers/pp_trade_missions.txt` | the flow (hand-written) |
| `in_game/events/pp_trade_missions.txt` | `.3` a player host decides, `.5` refused, `.10`-`.18` voyage events (hand-written) |
| `in_game/common/scripted_triggers/pp_trade_mission_coasts.txt` | generated: `pp_tm_loc_<coast>`, `pp_tm_present_<coast>`, `pp_tm_has_host_<coast>`, `pp_tm_frontier_<coast>`, `pp_tm_has_frontier` |
| `in_game/common/scripted_effects/pp_trade_mission_coasts.txt` | generated: hops from the capital's coast, target list, target's coast, hosts, presence |
| `in_game/common/script_values/pp_trade_mission_values.txt` | generated: every number |
| `in_game/events/pp_trade_mission_arrival.txt` | generated: the arrival event, one text per coast |
| `in_game/common/biases/pp_trade_mission_opinions.txt` | generated: the trade agreement opinion |
| `main_menu/common/static_modifiers/pp_trade_mission_modifiers.txt` | the reward modifier |
| `main_menu/localization/english/pp_trade_missions_l_english.yml`, `pp_trade_mission_coasts_l_english.yml` (generated) | text |
| `main_menu/gfx/interface/illustrations/expeditions/pp_trade_mission_expedition.dds` | vanilla's Cape Route picture, copied under our key |
| `tests/test_trade_missions.py` | 15 tests |

## Coasts and sea legs

Coasts are lists of game regions (the map's continent > subcontinent > region level). A coast is one
`[coasts.<key>]` block, a leg one line in `edges`.

| Coast | Regions |
| --- | --- |
| `atlantic_europe` the Atlantic and Northern Seas | scandinavian, north_atlantic_islands, north_german, great_britain, ireland, france, iberia, baltic, macaronesia |
| `mediterranean` the Mediterranean and the Black Sea | italy, balkan, anatolia, steppes, caucasus |
| `maghreb` the Maghreb | maghreb |
| `levant_egypt` the Levant and Egypt | crescent, egypt |
| `west_africa` the Guinea Coast | guinea, sahel, kongo, central_africa |
| `east_africa` the Cape and the Swahili Coast | southern_africa, southern_africa_islands, zimbabwe, swahili_coast, madagascar, somalia |
| `arabia_gulf` Arabia, the Red Sea and the Gulf | arabia, persia, nubia, ethiopia |
| `india` the Coasts of India | hindustan, bengal, central_india, western_india, deccan |
| `southeast_asia` the Straits and the Spice Islands | indochina, indonesia |
| `china` the Coasts of China | south_china, east_china, north_china |
| `japan_korea` Japan and Korea | japan, korea, manchuria |

Sea legs (both ways): Atlantic-Mediterranean, Atlantic-West Africa, Atlantic-Maghreb, Atlantic-East Africa (round the
Cape), Mediterranean-Maghreb, Mediterranean-Levant, West Africa-East Africa, East Africa-Arabia, East Africa-India,
Arabia-India, India-South-East Asia, South-East Asia-China, China-Japan. **Ocean legs** (2026-12-16, Jan, after run
a3a021fe): Atlantic-West Africa, Atlantic-East Africa and West Africa-East Africa are sailed only from a port of our own
or a subject's on the coast we leave, with the advance New World (`ocean_edges`, `ocean_advance`); a merchant house is
no base for an ocean crossing. No Levant-Arabia leg (no canal: the Ottomans enter the Indian Ocean from Red Sea or Gulf
ports of their own, as from Suez in 1538) and no Maghreb-West Africa leg (that trade went over the Sahara). The monsoon
legs need no advance: the Indian Ocean network ran long before 1337.

Region-level choices written down: France and Iberia are wholly "Atlantic" (Marseille and Barcelona too: the graph has
an Atlantic-Mediterranean leg, so this only shifts which coast a Mediterranean French port counts for); the Black Sea
belongs to the Mediterranean coast; Iraq (Basra) is in the Levant coast with the rest of the crescent region; the
Canaries, Madeira and the Azores (macaronesia) are Atlantic; Kongo and the Gabon coast are the Guinea Coast; Somalia,
Mozambique and Madagascar are the Swahili coast; Nubia and Ethiopia (Suakin, Massawa) the Red Sea; Manchuria goes with
Japan and Korea. The Americas are out of scope.

## Rules

**Presence.** A country is present on a coast when it or a subject owns a port there, when it owns any foreign
building in a location there (merchant houses, read live with `any_owned_foreign_building_location`, so hand-built
houses count), or when a mission of its opened a house there (country variable `pp_tm_at_<coast>`, kept for good: the
route is known even if the house is later lost).

**Target** (Jan: "kind of random who you get, but a country that is owning a market center with access to the sea").
A coast is the next step (`pp_tm_frontier_<coast>`) when we are not present there, are present on a coast next to it,
and it has a host port: a market centre that is a port, town rank or more, owned by a country that is not us, not our
subject or overlord, not at war or rivalry with us (`pp_tm_host_site`). At the start every host port of every next-step
coast goes into a list and one is drawn: a coast weighs 1 + 2 x its sea legs from the capital's coast (1 everywhere for
a capital on no coast), shared among its ports, so chains grow outward and a coast with many ports is not favoured. The
fleet sails from our own port nearest to the target (both waypoints are ports; an inland waypoint makes the fleet
vanish).

**Arrival** (Jan: "you just get an event where you can decide a couple of different options ... it's also not so bad if
you sometimes get a wrong one"): up to three hosts of the coast with different rulers (the port we sailed for first,
two drawn at random) and "set course for home". A host that turned us away in the last five years is not offered.

**The host decides** (Jan: "some diplomatic thing, like if the other side agrees"): a player host gets an event
(grant / send away); an AI host agrees with `pp_tm_accept_chance` = 55 + 0.2 x its opinion of us, +10 per point of the mission's standing (voyage events), clamped 10..95. On refusal: a
richer gift (0.1 years of income, at least 50 gold, paid to the host; AI hosts only, a player host has answered), another
court of the coast (the arrival event again), or home.

**Outcome** of a charter: the opinion modifier `pp_opinion_trade_agreement`, the HOST's opinion of the sender only
(since 2026-12-16; the sender's opinion was never read by the house rule), taken away both ways when the two go to war
(`on_action/pp_trade_mission_war.txt`: on_war_declared, on_join_war), +150 flat for 40 years (vanilla's
`years` form, as `pp_opinion_iberian_concord`), so the engine's good-relation rule holds for the further steps the
country builds itself; one step of the country's merchant house built at once in the host port, owned by the mission's
country (`construct_building` with `owner`, `instant`, `cost_multiplier = 0`): the Hanseatic Kontor for countries with
`allows_hanseatic_federation_buildings`, the Fondaco for Italian merchant republics and holders of the Consulate of the
Sea, else the Trade Office (the buildings' own `country_potential`); a house of ours already there gets one step more
up to 4, else the mission's gold comes back; presence on the coast; `pp_tm_done` + 1; prestige (mild bonus); ten years
of `pp_trade_mission_charter` (+0.05 global merchant power). The house cap: every completed mission raises
`pp_merchant_house_cap` by one (`add = var:pp_tm_done`), so mission houses come on top of the trade reach and do not
block hand-built ones.

**Voyage events** (Jan: "make it cost political power, make you lose ships ... gain prestige ... so that you don't read
the same text"): `on_monthly`, 8 % a month while under way, not on the way home, at most two per mission, never holding
the fleet: storm off a cape, fever and scurvy, a pilot who knows the seasonal winds, becalmed, rival traders at the
host's court, a profitable side cargo, a wreck on the reef, a local ruler's welcome, sea raiders. Options trade gold
(0.03 years of income, at least 20, "a ship's worth"), prestige, political influence, the mission's standing, or a ship:
`pp_tm_lose_ship` destroys one ship (`random_unit` navy not in combat with two or more ships -> `random_sub_unit` ->
`destroy_subunit`) only while the navy keeps more than three; otherwise it costs a ship's worth in gold. Arrival texts
differ per coast (in the config).

**Price and gate** (Jan: "expensive enough ... a couple of ships ... it can't be done from the game start ... ships
and advancement"): gold = 0.3 years of income, at least 150, x (1 + 0.1 x missions done; 0.25 until 2026-12-16); the game's 25 political
influence; a navy of 10 + 5 per mission done ships (at most 30) with at least one heavy ship or transport; own ports
(`has_ports`); `pp_maritime_reach` >= 0.25; `pp_trade_reach_raw` >= 0.15; no advance and no peace gate since 2026-12-16 (Jan, after run
a3a021fe: Naval Initiative, the old gate, was never researched by Venice, Genoa, the Ottomans, Denmark or Aragon in 500
years; large powers were at war half the time; a host at war with us is never asked); one mission at a time (`unique`);
6 years cooldown (8 until 2026-12-16) after a mission ends (1 year when no target was left at the start, the
gold then comes back). AI: `ai_chance_to_check` 0.5, `utility` 5 (`can_start` already holds the target, the gold and
the ships, since the engine ignores gold in its own choice).

**Holds.** One `stall_expedition` right before each event that holds the fleet (arrival, a player host's answer, a
refusal, another court) and one release in that event's after block (`pp_tm_release`: resume, or end after a charter);
the voyage events never hold. `test_every_hold_has_exactly_one_release` counts them.

## Pictures

`location_backdrop` presets of vanilla: `backdrop_foreign_port_arrival` (arrival, pilot, side cargo),
`backdrop_foreign_court_audience` (host decides, refusal, rival traders, a ruler's welcome), `backdrop_at_sea` (storm,
fever, becalmed, raiders), `backdrop_wilderness_landing` (wreck). Expedition picture: vanilla's
`cape_route_to_india_expedition.dds` copied as `pp_trade_mission_expedition.dds`.

## Engine assumptions not verified (check these in game first)

1. Saved scopes travel with `trigger_event_non_silently` to another country's event (the player host's `.3` reads
   `scope:pp_tm_sender`, `scope:pp_tm_host`, `scope:expedition`) and back (`.5`, the arrival event again).
2. `construct_building` with `owner` adds one level to a standing foreign building of that owner, and skips `allow`,
   `country_potential` and the rank flags.
3. `random_in_list` takes `weight = { factor modifier = { add } }` and `limit`; `clear_saved_scope` clears a scope saved
   in an earlier event.
4. `region:<x> = { any_location_in_region = ... }` works inside a trigger (vanilla uses it in effects).
5. `in_combat` and `is_navy` read on a unit from `any_unit` / `random_unit`; `any_sub_unit = { count >= 2 }`;
   `destroy_subunit` on a ship of a fleet that is at sea does not break the fleet.
6. `navy_size` counts ships (vanilla's trigger text says so).
7. An expedition `variables` entry with `hidden = yes` and no `max` is fine; `stalled_status_text` shows our key.
8. `on_arrive_to_waypoint` at the departure port (the first dynamic waypoint) needs no handling (the target is still
   ahead); if the engine treats the departure differently, the fleet still has its second waypoint.
9. Sea pathing from Europe to the Indian Ocean goes round Africa (no Suez canal at the start): voyages of a year or more
   are expected; the pathfinder must reach every host port by sea.
10. `location_backdrop` presets work in events fired from `on_monthly` and in another country's event.
11. The AI's monthly look at the expedition (political influence 99, every third month x 0.5) is as fast as the old
    trade expeditions measured; at 0.3 years of income the gate is open for the AI only while its treasury runs high.

## Open questions

- Floors: maritime reach 0.25 and trade reach 0.15 were picked without a save; the next run should show who passes
  (expect the Atlantic and Italian states, the Ottomans, Gujarat, the Mamluks, Ming; not landlocked or tiny states).
- Whether the region-level coasts are fine enough (Basra in the Levant coast, Mediterranean France in the Atlantic
  one); the config allows finer coasts any time.
- Whether the mission should give `trade_access` or a truce with the host as well.
- The Americas.
- The run report has no page for missions yet: the save engine's `expeditions` table carries them like any other type.

## In-game test, 2026-12-14

A copy of the 1457 save of the observer game of 13.12. 23:43, five years as observer, AI only.

- First version (ten ships and a heavy ship or transport): no mission. In 1462 only 48 countries in the world held any
  ship and six held ten; 28 countries passed every other gate and 22 of them held no ship.
- Ships as a charter surcharge (two ships, one more per mission done, at most eight; a smaller navy pays 1.5 times the
  gold): seven missions in five years, none failed or stuck. Four houses stand (Holland in Genoa, holding 5.9 merchant
  capacity there with 4.9 in use; Korea in Nanchang; two Japanese clans in Hangzhou and Jinjiang); three missions went
  home after refusals. No script error from the mission files.
- Not tested: a second step on a mission house, the voyage events as a player sees them, chains past the second coast.
