"""Little Ice Age: failed harvests by place and year (2026-12-16, Jan; AGENTS.md "Little Ice Age").

The situation is a same-path copy of vanilla's. Each year it rolls the world's weather, each region's luck and each
area's bitter year and drought year; the chances come from ``config/little_ice_age_locations.csv``
(tools/little_ice_age_climate.py), so the long-run loss is the climate table's. A game update that changes vanilla's file
fails here until it is ported (``little_ice_age.replacements``), the copy rewritten (``ppc little-ice-age apply``) and
the pin recorded (``ppc little-ice-age pin``).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from eu5gameparser.load_order import LoadOrderConfig

from prosper_or_perish_constructor import little_ice_age as lia

ROOT = Path(__file__).resolve().parents[1]
MOD = ROOT / "mod" / "pp"


@pytest.fixture(scope="module")
def game() -> Path:
    return LoadOrderConfig.load(ROOT / "constructor.load_order.toml").vanilla_root / "game"


@pytest.fixture(scope="module")
def config() -> lia.Config:
    return lia.load(ROOT)


def test_vanilla_file_matches_the_pin(game: Path) -> None:
    assert lia.read_pin(ROOT) == lia.current_pin(game), (
        "vanilla's situations/little_ice_age.txt changed: port it, then ppc little-ice-age apply and pin")


def test_generated_files_are_current(game: Path) -> None:
    result = lia.plan(ROOT, game)
    stale = [str(rel) for rel, data in result.generated.items()
             if not (MOD / rel).is_file() or (MOD / rel).read_bytes() != data]
    assert not stale, f"run uv run ppc little-ice-age apply: {stale}"


def test_locations_and_areas_exist(game: Path, config: lia.Config) -> None:
    definitions = (game / "in_game/map_data/definitions.txt").read_text(encoding="utf-8-sig")
    areas = set(re.findall(r"\b(\w+)_area\s*=\s*\{", definitions))
    names = set(re.findall(r"\b(\w+)\b", definitions))
    missing = [loc.tag for loc in config.locations if loc.tag not in names]
    assert not missing, f"locations not in the map: {missing[:10]} (rerun tools/little_ice_age_climate.py)"
    assert set(lia.winter_areas(config)) <= areas


def test_goods_exist_and_have_a_measured_multiplier(game: Path, config: lia.Config) -> None:
    goods = set()
    for path in (game / "in_game/common/goods").glob("*.txt"):
        goods |= set(re.findall(r"^(\w+)\s*=\s*\{", path.read_text(encoding="utf-8-sig"), flags=re.M))
    assert set(config.goods) <= goods
    missing = [g for g in config.goods if g not in config.multiplier]
    assert not missing, f"run uv run python tools/little_ice_age_multipliers.py: {missing}"


@pytest.fixture(scope="module")
def regions(game: Path) -> dict[str, str]:
    return lia.location_regions(game / "in_game/map_data/definitions.txt")


def test_area_chances_reproduce_the_climate_table(config: lia.Config) -> None:
    """An area's chance x what one such year costs its locations = the locations' summed average loss."""
    chances = lia.area_chances(config)
    assert all(0 <= p <= 100 for pair in chances.values() for p in pair)
    cold: dict[str, list[float]] = {}
    for loc in config.locations:
        if loc.area and lia.bitter(loc):
            pair = cold.setdefault(loc.area, [0.0, 0.0])
            pair[0] += loc.cold
            pair[1] += loc.cold_year_loss
    for area, (want, year) in cold.items():
        assert lia.expected_chance(config, chances[area][0]) / 100 * year == pytest.approx(want, rel=0.02, abs=0.02), area


def test_weather_and_luck_average_one(config: lia.Config) -> None:
    assert lia.mean_weather_factor(config) == pytest.approx(1.0, abs=0.02)
    assert sum(config.crisis.region) / 2 == pytest.approx(1.0)
    shares = lia.weather_shares(config)
    assert shares["mild"] > 0.5 > shares["hard"] > shares["terrible"] > 0.05   # most years ordinary, some terrible


def test_replayed_rolls_average_the_table(config: lia.Config, regions: dict[str, str]) -> None:
    """Two hundred replays of the 71 years: the world's summed grain loss is the climate table's within a tenth."""
    locs = [loc for loc in config.locations if loc.area]
    want = sum(max(loc.cold, 0) for loc in locs if lia.bitter(loc)) + sum(loc.dry for loc in locs if lia.droughty(loc))
    runs = []
    for seed in range(200):
        struck = lia.simulate(config, regions, 71, seed)
        runs.append(sum(struck.get(loc.area, (0, 0))[0] * loc.cold_year_loss * lia.bitter(loc)
                        + struck.get(loc.area, (0, 0))[1] * config.crisis.drought_year_loss * lia.droughty(loc)
                        for loc in locs) / 71)
    assert sum(runs) / len(runs) == pytest.approx(want, rel=0.1)
    # one game is not another, but none is wild: every replay between 0.4 and 1.8 of the table (seen: 0.57 to 1.57)
    assert all(0.4 * want < run < 1.8 * want for run in runs)


def test_a_bitter_year_costs_what_history_says(config: lia.Config) -> None:
    c = config.crisis
    for loc in config.locations[::37]:
        sizes = lia.crisis_sizes(config, loc, "cold")
        if not lia.bitter(loc):
            assert not sizes
            continue
        assert sizes["pp_lia_bitter_year"] == (loc.cold_year_loss, 1)
        frost, years = sizes["pp_lia_killing_frost"]
        assert frost * years == pytest.approx(min(loc.cold_year_loss, c.frost_year_cap))   # the trees' loss, spread
        assert ("pp_lia_cold_seas" in sizes) == loc.cold_margin
    # no line takes more than the whole output: the hardest year at the cold margin, the frost crops in a bitter year
    lines = lia.modifiers(config)
    worst = max(loc.cold_year_loss for loc in config.locations)
    assert all(-1 < value * worst for value in dict(lines["pp_lia_bitter_year"]).values())
    assert all(-1 < value * c.frost_year_cap / c.frost_years for value in dict(lines["pp_lia_killing_frost"]).values())
    assert all(-1 < value * c.drought_year_loss for value in dict(lines["pp_lia_drought"]).values())


def test_no_harsh_winters_and_everything_removed(config: lia.Config) -> None:
    text = (MOD / lia.SITUATION).read_text(encoding="utf-8-sig")
    # vanilla's blanket food cut is never added; the end only clears it from saves started on vanilla's rule
    assert re.search(r"(?<!remove_location_)modifier = harsh_winters_modifier", text) is None
    assert f"{lia.EFFECT} = yes" in text
    assert f"limit = {{ current_month = {config.crisis.month} }}\n\t\t\t{lia.YEAR} = yes" in text   # once a year
    for name in lia.modifiers(config):
        assert f"remove_location_modifier = {name}" in text, name
    for variable in (lia.BITTER, lia.DRY, lia.SEA):
        assert f"remove_variable ?= {variable}" in text


# ------------------------------------------------------------------------------- hand-kept: remedies, panel, event
ACTIONS = MOD / "in_game/common/generic_actions/pp_little_ice_age_actions.txt"
PANEL = MOD / "in_game/gui/panels/situation/little_ice_age.gui"
CUSTOM = MOD / "in_game/common/customizable_localization/pp_little_ice_age.txt"
EVENT = MOD / "in_game/events/pp_little_ice_age_events.txt"
PANEL_LOC = MOD / "main_menu/localization/english/pp_little_ice_age_panel_l_english.yml"
REPLACE_LOC = MOD / "main_menu/localization/replace/english/pp_little_ice_age_replace_l_english.yml"
REMEDIES = ("enforce_rationing_policies", "expand_provincial_food_production", "send_food_aid")


def _loc(path: Path) -> dict[str, str]:
    return dict(re.findall(r'^ ([\w.]+): "(.*)"$', path.read_text(encoding="utf-8-sig"), flags=re.M))


def _blocks(text: str, names: tuple[str, ...]) -> dict[str, str]:
    starts = [(text.index(f"REPLACE:{name} = {{"), name) for name in names]
    starts.sort()
    return {name: text[lo:(starts[i + 1][0] if i + 1 < len(starts) else len(text))] for i, (lo, name) in enumerate(starts)}


def test_remedies_replace_vanillas_and_the_ai_uses_them(game: Path) -> None:
    vanilla = (game / "in_game/common/generic_actions/little_ice_age_actions.txt").read_text(encoding="utf-8-sig")
    blocks = _blocks(ACTIONS.read_text(encoding="utf-8-sig"), REMEDIES)
    for name, block in blocks.items():
        assert re.search(rf"^{name} = \{{", vanilla, flags=re.M), f"vanilla dropped {name}: port the remedies"
        assert "ai_tick = monthly" in block, f"{name}: the AI never looks at an action without a tick"
        assert "pp_lia_failed_province = yes" in block, f"{name} answers a failed harvest"
        # the store is read in stored months, the number the player sees, never vanilla's share of capacity
        assert not re.search(r"has_extended_winter|market_food_percentage|province_food_percentage [<>]", block), name
        assert "pp_lia_store_" in block, name
        assert "ai_will_do" in block
    # the list the AI reads still names all three
    ai_list = (game / "in_game/common/generic_action_ai_lists/little_ice_age_list.txt").read_text(encoding="utf-8-sig")
    assert all(name in ai_list for name in REMEDIES)
    triggers = (MOD / lia.TRIGGERS).read_text(encoding="utf-8-sig")
    assert "pp_lia_failed_province = {" in triggers
    for name in ("pp_lia_store_low", "pp_lia_store_empty", "pp_lia_store_full"):
        assert f"{name} = {{" in triggers


def test_panel_texts_and_textures_exist(game: Path) -> None:
    panel = PANEL.read_text(encoding="utf-8-sig")
    loc = _loc(PANEL_LOC) | _loc(REPLACE_LOC)
    for key in re.findall(r'text = "([A-Za-z_][\w.]*)"', panel):
        assert key in loc or key in ("OPEN_HINT", "STARVING_PROVINCES"), f"panel text {key} has no localization"
    for key in re.findall(r"Localize\('(\w+)'\)", panel):
        assert key in loc, key
    for texture in re.findall(r'texture = "([^"]+)"', panel):
        assert (game / "main_menu" / texture).is_file(), texture
    custom = CUSTOM.read_text(encoding="utf-8-sig")
    for name in re.findall(r"Custom\('(\w+)'\)", panel):
        assert re.search(rf"^{name} = \{{", custom, flags=re.M), name
    for key in re.findall(r"localization_key = (\w+)", custom):
        assert key in loc, key
    # the modifiers the custom texts and the trigger read are the generated ones
    for name in re.findall(r"has_location_modifier = (\w+)", custom):
        assert name in lia.CRISIS


def test_player_texts_carry_no_numbers() -> None:
    for key, text in (_loc(PANEL_LOC) | _loc(REPLACE_LOC)).items():
        if key.endswith("historical_info") or key == "PP_LIA_SIT_HISTORY_DESC":
            continue   # years of history
        assert not re.search(r"\d", re.sub(r"\[[^\]]*\]|\$\w+\$|#\w", "", text)), key


def test_event_fires_from_the_yearly_roll_for_players_only() -> None:
    event = EVENT.read_text(encoding="utf-8-sig")
    loc = _loc(PANEL_LOC)
    assert "pp_lia.1 = {" in event
    for key in re.findall(r"(pp_lia\.1\.[\w.]+)", event):
        assert key in loc, key
    effects = (MOD / lia.EFFECTS).read_text(encoding="utf-8-sig")
    assert re.search(r"limit = \{ is_human = yes any_owned_location = \{ pp_lia_affected_location = yes \} \}\s+"
                     r"trigger_event_non_silently = pp_lia\.1", effects)


def test_a_failed_harvest_makes_the_peasants_eat_more(config: lia.Config) -> None:
    """2026-12-17 (Jan): a bitter year or a drought raises the struck location's peasant food consumption by the
    harvest it lost (one percent per percent); the frost and sea modifiers do not."""
    text = lia.modifiers_text(config)
    blocks = {name: text.split(f"{name} = {{", 1)[1].split("\n}", 1)[0] for name in lia.CRISIS}
    line = f"local_peasants_food_consumption = {lia._fmt(config.crisis.peasant_food_per_loss)}"
    assert config.crisis.peasant_food_per_loss == 0.01
    for name in lia.FAILED_YEAR:
        assert line in blocks[name], name
    for name in set(lia.CRISIS) - set(lia.FAILED_YEAR):
        assert "food_consumption" not in blocks[name], name
