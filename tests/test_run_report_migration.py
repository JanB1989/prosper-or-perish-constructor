"""Migration page of the run report: flows by rank and the net move into towns."""

import polars as pl

from prosper_or_perish_constructor.run_report_migration import migration_flows, net_into_towns


def _frames() -> tuple[pl.DataFrame, pl.DataFrame]:
    locations = pl.DataFrame({
        "snapshot_id": ["s"] * 4, "location_id": [1, 2, 3, 4],
        "rank": ["rural_settlement", "town", "city", "rural_settlement"],
        "macro_region": ["west", "west", "west", "west"], "owner_country_id": [7, 7, 7, 8]})
    moves = pl.DataFrame({
        "snapshot_id": ["s"] * 5, "location_id": [1, 1, 4, 2, 1], "destination": [2, 3, 1, 4, 4],
        "pop_type": ["peasants", "laborers", "peasants", "burghers", "nobles"], "amount": [1.0, 2.0, 0.5, 0.25, 0.0]})
    return moves, locations


def test_flows_by_rank_and_abroad() -> None:
    moves, locations = _frames()
    flows = migration_flows(moves, locations)
    assert flows.height == 4  # the move of 0 people is dropped
    kinds = dict(zip(zip(flows["location_id"], flows["destination"]), flows["flow"]))
    assert kinds == {(1, 2): "rural_town", (1, 3): "rural_city", (4, 1): "rural_rural", (2, 4): "town_rural"}
    assert flows.filter(pl.col("abroad"))["location_id"].to_list() in ([4, 2], [2, 4])


def test_net_into_towns() -> None:
    moves, locations = _frames()
    net = net_into_towns(migration_flows(moves, locations), ["snapshot_id", "region"])
    assert net.select("in", "out", "net").row(0) == (3.0, 0.25, 2.75)
