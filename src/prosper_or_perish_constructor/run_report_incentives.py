"""The run report's incentives page (`incentives.html`): what the countries chose, what the estates paid for it and
what it changed in building (estate co-payment, estate_copay.py).

Sources, all per save of the run:
- which source a country holds: `country_government` (privileges, laws), `country_ai` (`sv_<value>`, -100..100; a
  societal value's side counts by how far the country stands on it), `industry_promotions`. The sources, their cuts
  and their building groups are `config/estate_copay.toml` (estate_copay.load_config), the buildings of each group
  `artifacts/data/estate_copay/groups.csv`.
- what was built: the growth of `building_investment` (list price of every standing level, x the location's cost
  factor) between two saves, per location and building, booked on the location's owner at the later save. Levels
  that changed hands or were lost are not building.
- what the estates paid: `estate_copay_counters` (`pp_cp_paid_<estate>`, `pp_cp_orders_<estate>`, running sums the
  mod's construction hook keeps on the country). The counters do not say for which building, so a country's
  payments between two saves are split over the estate's groups by (gold built in the group x the cut the country
  held there, the mean of both saves), and inside a group over the sources by their part of that cut.
- what it changed: the share of a country's building gold that went into a group, pooled over the countries and
  five-year steps where the group had no cut, a small one or a large one; and for every source the same share for its
  groups, holders against the rest. The ratio compares inside the same five years (`same_years`): what the countries
  with the cut built there against what they would have built at the share of the countries without it, summed over the
  run, so the world's drift over 500 years is not read as an effect. Still a comparison inside one game: holders differ
  from the rest in more than the source.
- town rights and industry promotions held: `town_rights`, `industry_promotions`.

Scopes: every land owner, and the size classes by locations owned at the later save.
"""

from __future__ import annotations

import csv
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

import polars as pl

from prosper_or_perish_constructor.run_report_charts import titleize

if TYPE_CHECKING:
    from prosper_or_perish_constructor.run_report import RunData

COUNTERS = "estate_copay_counters"
GROUPS_CSV = Path("artifacts/data/estate_copay/groups.csv")
CONFIG = Path("config/estate_copay.toml")
SCOPES: tuple[tuple[str, str, int, int], ...] = (  # id, name, locations from, to
    ("all", "All countries", 1, 10**9), ("s4", "100 and more locations", 100, 10**9), ("s3", "30 to 99 locations", 30, 99),
    ("s2", "5 to 29 locations", 5, 29), ("s1", "Under 5 locations", 1, 4))
ESTATES = (("nobles", "Nobles", "#b23a3a"), ("burghers", "Burghers", "#2a78d6"), ("clergy", "Clergy", "#eda100"),
           ("peasants", "Peasants", "#3a8f4a"))
SMALL_CUT, LARGE_CUT = 0.005, 0.15  # a group's cut in a country: none below the first, large from the second
MIN_REST = 0.02  # the countries compared against must have built this part of a step's building gold
HOLDER = 0.25  # a country holds a source for the comparison from this strength (a quarter of a societal value's side)
NO_GROUP = "none"
TOP_TYPES = 14  # town right and promotion types with a line of their own
TOP_COUNTRIES = 40
_PRIVILEGE = re.compile(r"estate_privilege:(\w+)")
_LAW = re.compile(r"has_policy\s*=\s*(\w+)")
_INDUSTRY = re.compile(r"industry_type:(\w+)")


def size_scope(locations: int | None) -> str | None:
    if not locations:
        return None
    return next((key for key, _, low, high in SCOPES[1:] if low <= locations <= high), None)


def _tool_kind(tool: Any) -> tuple[str, str]:
    """(kind, the save's name for it): societal (sv column), privilege, law, industry."""
    if tool.societal:
        return "societal", tool.societal[0]
    for kind, pattern in (("privilege", _PRIVILEGE), ("law", _LAW), ("industry", _INDUSTRY)):
        found = pattern.search(tool.trigger or "")
        if found:
            return kind, found.group(1)
    return ("privilege", tool.key) if tool.privilege else ("other", tool.key)


def build_incentives_data(run: RunData, dataset: Path, repo: Path, project: Path, *,
                          log: Callable[[str], None] = print) -> dict[str, Any] | None:
    from prosper_or_perish_constructor import estate_copay

    started = time.perf_counter()
    pid = run.playthrough_id
    tables = dataset / "tables"
    if not (repo / CONFIG).is_file() or not (repo / GROUPS_CSV).is_file():
        return None
    if not any((tables / COUNTERS / f"playthrough_id={pid}").glob("*.parquet")):
        return None
    config = estate_copay.load_config(repo, project)
    group_of = {}
    with (repo / GROUPS_CSV).open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            group_of[row["building"]] = row["group"] or NO_GROUP
    group_map = pl.DataFrame({"building_type": list(group_of), "grp": list(group_of.values())})
    group_estate = {g.key: g.estate for g in config.groups}
    estate_frame = pl.DataFrame({"grp": list(group_estate), "estate": list(group_estate.values())})
    kinds = {t.key: _tool_kind(t) for t in config.tools}
    tool_cuts = pl.DataFrame([{"tool": t.key, "grp": g, "cut": c} for t in config.tools for g, c in t.cuts],
                             schema={"tool": pl.String, "grp": pl.String, "cut": pl.Float64})
    by_object = {kind: pl.DataFrame({"object": [kinds[t.key][1] for t in config.tools if kinds[t.key][0] == kind],
                                     "tool": [t.key for t in config.tools if kinds[t.key][0] == kind]},
                                    schema={"object": pl.String, "tool": pl.String})
                 for kind in ("privilege", "law", "industry")}
    scope_ids = [s[0] for s in SCOPES]

    def read(table: str, snapshot: str, columns: list[str]) -> pl.DataFrame | None:
        path = tables / table / f"playthrough_id={pid}" / f"{snapshot}.parquet"
        if not path.is_file():
            return None
        have = set(pl.read_parquet_schema(path))
        return pl.read_parquet(path, columns=[c for c in columns if c in have])

    def scoped(frame: pl.DataFrame, sizes: pl.DataFrame) -> pl.DataFrame:
        """Every row once for "all" and once for its country's size class (countries without land: "all" only)."""
        sized = frame.join(sizes, on="country_id", how="left")
        return pl.concat([frame.with_columns(pl.lit("all").alias("scope")),
                          sized.filter(pl.col("size").is_not_null()).rename({"size": "scope"}).select(*frame.columns, "scope")])

    def save_state(snapshot: str) -> dict[str, pl.DataFrame] | None:
        loc = read("locations", snapshot, ["location_id", "owner_country_id", "total_population"])
        if loc is None or loc.is_empty():
            return None
        loc = (loc.filter(pl.col("owner_country_id").is_not_null())
               .select(pl.col("location_id").cast(pl.Int64), pl.col("owner_country_id").cast(pl.Int64).alias("country_id"),
                       pl.col("total_population").cast(pl.Float64).fill_null(0.0).alias("people")))
        owners = (loc.group_by("country_id").agg(pl.col("people").sum(), pl.len().alias("locations"))
                  .with_columns(pl.col("locations").map_elements(size_scope, return_dtype=pl.String).alias("size")))
        parts = []
        ai = read("country_ai", snapshot, ["country_id", *sorted({"sv_" + kinds[t.key][1] for t in config.tools if t.societal})])
        if ai is not None and ai.height:
            ai = ai.with_columns(pl.col("country_id").cast(pl.Int64)).unique("country_id")
            for tool in config.tools:
                if not tool.societal or "sv_" + tool.societal[0] not in ai.columns:
                    continue
                value = pl.col("sv_" + tool.societal[0]).cast(pl.Float64)
                side = -0.01 if tool.societal[1] == "left" else 0.01
                parts.append(ai.filter(value.is_between(-100.0, 100.0))
                             .select("country_id", pl.lit(tool.key).alias("tool"), (value * side).clip(0.0, 1.0).alias("scale"))
                             .filter(pl.col("scale") > 0))
        government = read("country_government", snapshot, ["country_id", "kind", "object"])
        if government is not None and government.height:
            government = government.with_columns(pl.col("country_id").cast(pl.Int64))
            for kind in ("privilege", "law"):
                parts.append(government.filter(pl.col("kind") == kind).join(by_object[kind], on="object")
                             .select("country_id", "tool", pl.lit(1.0).alias("scale")).unique())
        promotions = read("industry_promotions", snapshot, ["country_id", "type"])
        promo = pl.DataFrame(schema={"country_id": pl.Int64, "type": pl.String})
        if promotions is not None and promotions.height:
            promo = promotions.select(pl.col("country_id").cast(pl.Int64), "type")
            parts.append(promo.rename({"type": "object"}).join(by_object["industry"], on="object")
                         .select("country_id", "tool", pl.lit(1.0).alias("scale")).unique())
        schema = {"country_id": pl.Int64, "tool": pl.String, "scale": pl.Float64}
        held = (pl.concat([p.select(pl.col("country_id"), pl.col("tool"), pl.col("scale").cast(pl.Float64)) for p in parts])
                if parts else pl.DataFrame(schema=schema)).join(owners.select("country_id"), on="country_id")
        investment = read("building_investment", snapshot, ["location_id", "building_type", "investment", "cost_factor"])
        if investment is None:
            investment = pl.DataFrame(schema={"location_id": pl.Int64, "building_type": pl.String, "gold": pl.Float64, "factor": pl.Float64})
        else:
            if "cost_factor" not in investment.columns:
                investment = investment.with_columns(pl.lit(1.0).alias("cost_factor"))
            investment = (investment.group_by(pl.col("location_id").cast(pl.Int64), "building_type")
                          .agg(pl.col("investment").cast(pl.Float64).fill_null(0.0).sum().alias("gold"),
                               pl.col("cost_factor").cast(pl.Float64).fill_null(1.0).mean().alias("factor")))
        counters = read(COUNTERS, snapshot, ["country_id", "name", "value"])
        if counters is None:
            counters = pl.DataFrame(schema={"country_id": pl.Int64, "name": pl.String, "value": pl.Float64})
        counters = counters.select(pl.col("country_id").cast(pl.Int64), "name", pl.col("value").cast(pl.Float64).fill_null(0.0))
        rights = read("town_rights", snapshot, ["location_id", "type"])
        rights = (pl.DataFrame(schema={"country_id": pl.Int64, "type": pl.String}) if rights is None else
                  rights.select(pl.col("location_id").cast(pl.Int64), "type").join(loc.select("location_id", "country_id"), on="location_id")
                  .select("country_id", "type"))
        names = read("countries", snapshot, ["country_id", "country_tag", "country_name"])
        return {"loc": loc, "owners": owners, "held": held, "investment": investment, "counters": counters, "rights": rights,
                "promo": promo.join(owners.select("country_id"), on="country_id"),
                "names": names if names is not None else pl.DataFrame(schema={"country_id": pl.Int64, "country_tag": pl.String, "country_name": pl.String})}

    snapshots = run.snapshots.select("snapshot_id", "year").to_dicts()
    states = [(s["year"], save_state(s["snapshot_id"])) for s in snapshots]
    states = [(year, state) for year, state in states if state is not None]
    if len(states) < 2:
        return None
    years = [year for year, _ in states]
    n_saves, n_steps = len(states), len(states) - 1

    # ------------------------------------------------------------------ what is held at each save
    held_rows, rights_rows, promo_rows, count_rows = [], [], [], []
    for index, (_year, state) in enumerate(states):
        sizes = state["owners"].select("country_id", "size")
        owners = scoped(state["owners"].select("country_id", "people"), sizes)
        totals = owners.group_by("scope").agg(pl.len().alias("n_all"), pl.col("people").sum().alias("people_all"))
        count_rows.append(totals.with_columns(pl.lit(index).alias("i")))
        held = scoped(state["held"].join(state["owners"].select("country_id", "people"), on="country_id"), sizes)
        held_rows.append(held.group_by("scope", "tool").agg(pl.len().alias("n"), (pl.col("people") * pl.col("scale")).sum().alias("strength"))
                         .join(totals, on="scope")
                         .select("scope", "tool", (pl.col("n") / pl.col("n_all")).alias("share"),
                                 (pl.col("strength") / pl.col("people_all")).alias("strength"), pl.lit(index).alias("i")))
        for rows, key in ((rights_rows, "rights"), (promo_rows, "promo")):
            rows.append(scoped(state[key], sizes).group_by("scope", "type").agg(pl.len().alias("n")).with_columns(pl.lit(index).alias("i")))

    # ------------------------------------------------------------------ what was built and paid between two saves
    group_rows, estate_rows, tool_rows, band_rows, impact_rows, total_rows, country_rows = [], [], [], [], [], [], []
    for step in range(1, n_saves):
        before, after = states[step - 1][1], states[step][1]
        sizes = after["owners"].select("country_id", "size")
        built = (after["investment"].join(before["investment"].select("location_id", "building_type", pl.col("gold").alias("was")),
                                          on=["location_id", "building_type"], how="left")
                 .with_columns(((pl.col("gold") - pl.col("was").fill_null(0.0)).clip(0.0) * pl.col("factor")).alias("gold"))
                 .filter(pl.col("gold") > 0)
                 .join(after["loc"].select("location_id", "country_id"), on="location_id")
                 .join(group_map, on="building_type", how="left").with_columns(pl.col("grp").fill_null(NO_GROUP)))
        gold = built.group_by("country_id", "grp").agg(pl.col("gold").sum())
        gold_all = gold.group_by("country_id").agg(pl.col("gold").sum().alias("gold_all"))
        # the strength of every source over the step: the mean of both saves, the later one alone for a new country
        new = after["owners"].join(before["owners"].select("country_id"), on="country_id", how="anti").select("country_id", pl.lit(True).alias("new"))
        strength = (pl.concat([before["held"], after["held"]]).group_by("country_id", "tool").agg((pl.col("scale").sum() / 2).alias("scale"))
                    .join(after["owners"].select("country_id"), on="country_id")
                    .join(new, on="country_id", how="left")
                    .with_columns(pl.when(pl.col("new").fill_null(False)).then(pl.col("scale") * 2).otherwise(pl.col("scale")).clip(0.0, 1.0).alias("scale"))
                    .drop("new"))
        parts = strength.join(tool_cuts, on="tool").with_columns((pl.col("cut") * pl.col("scale")).alias("part"))
        cut = (parts.group_by("country_id", "grp").agg(pl.col("part").sum().alias("raw"))
               .with_columns(pl.col("raw").clip(0.0, config.max_cut).alias("cut")))
        wanted = (gold.join(cut, on=["country_id", "grp"]).join(estate_frame, on="grp")
                  .with_columns((pl.col("gold") * pl.col("cut")).alias("wanted")))
        counters = (after["counters"].join(before["counters"].rename({"value": "was"}), on=["country_id", "name"], how="left")
                    .with_columns((pl.col("value") - pl.col("was").fill_null(0.0)).clip(0.0).alias("delta"))
                    .with_columns(pl.col("name").str.extract(r"^pp_cp_(paid|orders)_(\w+)$", 1).alias("what"),
                                  pl.col("name").str.extract(r"^pp_cp_(paid|orders)_(\w+)$", 2).alias("estate"))
                    .filter(pl.col("what").is_not_null()))
        paid = (counters.group_by("country_id", "estate")
                .agg(pl.col("delta").filter(pl.col("what") == "paid").sum().alias("paid"),
                     pl.col("delta").filter(pl.col("what") == "orders").sum().alias("orders")))
        wanted_estate = wanted.group_by("country_id", "estate").agg(pl.col("wanted").sum().alias("wanted_all"))
        split = (wanted.join(wanted_estate, on=["country_id", "estate"]).join(paid, on=["country_id", "estate"], how="left")
                 .with_columns(pl.when(pl.col("wanted_all") > 0).then(pl.col("paid").fill_null(0.0) * pl.col("wanted") / pl.col("wanted_all"))
                               .otherwise(0.0).alias("paid")))
        loose = (paid.join(wanted_estate, on=["country_id", "estate"], how="left")
                 .with_columns(pl.when(pl.col("wanted_all").fill_null(0.0) > 0).then(0.0).otherwise(pl.col("paid")).alias("loose")))
        per_group = (gold.join(split.select("country_id", "grp", "wanted", "paid"), on=["country_id", "grp"], how="left")
                     .with_columns(pl.col("wanted").fill_null(0.0), pl.col("paid").fill_null(0.0)))
        group_rows.append(scoped(per_group, sizes).group_by("scope", "grp")
                          .agg(pl.col("gold").sum(), pl.col("wanted").sum(), pl.col("paid").sum()).with_columns(pl.lit(step - 1).alias("i")))
        estate_rows.append(scoped(loose.select("country_id", "estate", "paid", "orders", "loose"), sizes).group_by("scope", "estate")
                           .agg(pl.col("paid").sum(), pl.col("orders").sum(), pl.col("loose").sum()).with_columns(pl.lit(step - 1).alias("i")))
        per_tool = (parts.join(split.select("country_id", "grp", "raw", "paid"), on=["country_id", "grp"])
                    .with_columns(pl.when(pl.col("raw") > 0).then(pl.col("paid") * pl.col("part") / pl.col("raw")).otherwise(0.0).alias("paid")))
        tool_rows.append(scoped(per_tool.select("country_id", "tool", "paid"), sizes).group_by("scope", "tool").agg(pl.col("paid").sum())
                         .with_columns(pl.lit(step - 1).alias("i")))
        total_rows.append(scoped(gold_all, sizes).group_by("scope").agg(pl.col("gold_all").sum()).with_columns(pl.lit(step - 1).alias("i")))
        # the group's part of a country's building gold, by the cut it held there
        banded = (cut.filter(pl.col("cut") >= SMALL_CUT).join(gold_all, on="country_id")
                  .join(gold, on=["country_id", "grp"], how="left").with_columns(pl.col("gold").fill_null(0.0))
                  .with_columns(pl.when(pl.col("cut") >= LARGE_CUT).then(2).otherwise(1).alias("band")))
        band_rows.append(scoped(banded.select("country_id", "grp", "band", "gold", "gold_all"), sizes).group_by("scope", "grp", "band")
                         .agg(pl.col("gold").sum(), pl.col("gold_all").sum(), pl.len().alias("n")).with_columns(pl.lit(step - 1).alias("i")))
        # holders of a source against the rest: the part of their building gold that went into its groups
        tool_gold = gold.join(tool_cuts.select("tool", "grp").unique(), on="grp").group_by("country_id", "tool").agg(pl.col("gold").sum())
        holders = (strength.filter(pl.col("scale") >= HOLDER).select("country_id", "tool").join(gold_all, on="country_id")
                   .join(tool_gold, on=["country_id", "tool"], how="left").with_columns(pl.col("gold").fill_null(0.0)))
        everyone = tool_gold.with_columns(pl.lit(0.0).alias("gold_all"), pl.lit("*").alias("who"))
        impact_rows.append(pl.concat([
            scoped(holders.select("country_id", "tool", "gold", "gold_all"), sizes).group_by("scope", "tool")
            .agg(pl.col("gold").sum(), pl.col("gold_all").sum(), pl.len().alias("n")).with_columns(pl.lit("h").alias("who")),
            scoped(everyone.select("country_id", "tool", "gold", "gold_all"), sizes).group_by("scope", "tool")
            .agg(pl.col("gold").sum(), pl.col("gold_all").sum(), pl.len().alias("n")).with_columns(pl.lit("*").alias("who"))])
            .with_columns(pl.lit(step - 1).alias("i")))
        country_rows.append(gold_all.join(paid.group_by("country_id").agg(pl.col("paid").sum()), on="country_id", how="full", coalesce=True)
                            .with_columns(pl.col("gold_all").fill_null(0.0), pl.col("paid").fill_null(0.0)))

    def series(rows: list[pl.DataFrame], keys: list[str], values: list[str], length: int) -> dict[tuple, dict[str, list[float]]]:
        out: dict[tuple, dict[str, list[float]]] = {}
        if not rows:
            return out
        for row in pl.concat(rows).iter_rows(named=True):
            slot = out.setdefault(tuple(row[k] for k in keys), {v: [0.0] * length for v in values})
            for v in values:
                slot[v][row["i"]] = round(float(row[v] or 0.0), 4 if v in ("share", "strength") else 1)
        return out

    by_group = series(group_rows, ["scope", "grp"], ["gold", "wanted", "paid"], n_steps)
    by_estate = series(estate_rows, ["scope", "estate"], ["paid", "orders", "loose"], n_steps)
    by_tool = series(tool_rows, ["scope", "tool"], ["paid"], n_steps)
    by_total = series(total_rows, ["scope"], ["gold_all"], n_steps)
    by_held = series(held_rows, ["scope", "tool"], ["share", "strength"], n_saves)
    countries_n = series([c.with_columns(pl.col("n_all").cast(pl.Float64)) for c in count_rows], ["scope"], ["n_all"], n_saves)
    band_steps = series([b.with_columns(pl.col("gold_all").alias("all")) for b in band_rows], ["scope", "grp", "band"], ["gold", "all"], n_steps)
    impact_steps = series([b.with_columns(pl.col("gold_all").alias("all")) for b in impact_rows], ["scope", "tool", "who"], ["gold", "all"], n_steps)
    bands = pl.concat(band_rows).group_by("scope", "grp", "band").agg(pl.col("gold").sum(), pl.col("gold_all").sum(), pl.col("n").sum())
    impact = pl.concat(impact_rows).group_by("scope", "tool", "who").agg(pl.col("gold").sum(), pl.col("gold_all").sum(), pl.col("n").sum())
    zeros = {"gold": [0.0] * n_steps, "all": [0.0] * n_steps}

    def same_years(mine: dict[str, list[float]], others_gold: list[float], others_all: list[float], total: list[float]) -> list[int]:
        """[what these countries put into the buildings, what they would have at the others' share of the same five
        years]: the comparison without the drift of the whole world over the run. A step counts only where the others
        built at least MIN_REST of all building gold."""
        actual = expected = 0.0
        for i in range(n_steps):
            if mine["all"][i] > 0 and others_all[i] > 0 and others_all[i] >= MIN_REST * total[i]:
                actual += mine["gold"][i]
                expected += mine["all"][i] * max(0.0, others_gold[i]) / others_all[i]
        return [round(actual), round(expected)]
    labels = run.labels

    def text(key: str) -> str:
        return labels._text(key) or titleize(key)

    promotion_names = {kinds[t.key][1]: t.name.split(":")[0] for t in config.tools if kinds[t.key][0] == "industry"}

    def type_name(key: str) -> str:
        """A town right or industry type as the game shows it; a location the game would fill in is named by its key."""
        name = promotion_names.get(key) or text(key)
        return re.sub(r"\[ShowLocationNameWithNoTooltip\('(\w+)'\)\]", lambda m: titleize(m.group(1)), name)

    def type_series(rows: list[pl.DataFrame]) -> dict[str, Any]:
        frame = pl.concat(rows) if rows else pl.DataFrame(schema={"scope": pl.String, "type": pl.String, "n": pl.UInt32, "i": pl.Int32})
        out: dict[str, Any] = {}
        for scope in scope_ids:
            mine = frame.filter(pl.col("scope") == scope)
            top = mine.group_by("type").agg(pl.col("n").max()).sort("n", descending=True).head(TOP_TYPES)["type"].to_list()
            lines = {t: [0] * n_saves for t in top}
            other = [0] * n_saves
            for row in mine.iter_rows(named=True):
                (lines[row["type"]] if row["type"] in lines else other)[row["i"]] += int(row["n"])
            out[scope] = {"types": [{"id": t, "name": type_name(t), "n": lines[t]} for t in top], "other": other}
        return out

    names: dict[int, tuple[str, str]] = {}
    last_size: dict[int, int] = {}
    for _year, state in states:
        for cid, tag, name in state["names"].select(pl.col("country_id").cast(pl.Int64), "country_tag", "country_name").iter_rows():
            names[cid] = (tag, name)
        for cid, locations in state["owners"].select("country_id", "locations").iter_rows():
            last_size[cid] = max(last_size.get(cid, 0), int(locations))
    per_country = pl.concat(country_rows).group_by("country_id").agg(pl.col("gold_all").sum(), pl.col("paid").sum())
    countries = []
    for cid, gold_sum, paid_sum in per_country.sort(["gold_all", "country_id"], descending=[True, False]).head(TOP_COUNTRIES).iter_rows():
        tag, name = names.get(cid, (None, None))
        countries.append({"name": labels.country(tag, name), "gold": round(gold_sum), "paid": round(paid_sum), "locations": last_size.get(cid, 0)})

    data: dict[str, Any] = {}
    for scope in scope_ids:
        band = {(g, b): (gold, gold_all, n) for s, g, b, gold, gold_all, n in bands.iter_rows() if s == scope}
        whom = {(t, w): (gold, gold_all, n) for s, t, w, gold, gold_all, n in impact.iter_rows() if s == scope}
        total = by_total.get((scope,), {"gold_all": [0.0] * n_steps})["gold_all"]
        total_sum = sum(total)
        groups = {}
        for group in [g.key for g in config.groups] + [NO_GROUP]:
            line = by_group.get((scope, group))
            if line is None:
                continue
            gold_sum = sum(line["gold"])
            small, large = band.get((group, 1), (0.0, 0.0, 0)), band.get((group, 2), (0.0, 0.0, 0))
            none = (max(0.0, gold_sum - small[0] - large[0]), max(0.0, total_sum - small[1] - large[1]))
            low, high = band_steps.get((scope, group, 1), zeros), band_steps.get((scope, group, 2), zeros)
            rest_gold = [line["gold"][i] - low["gold"][i] - high["gold"][i] for i in range(n_steps)]
            rest_all = [total[i] - low["all"][i] - high["all"][i] for i in range(n_steps)]
            groups[group] = {**line, "bands": [[round(none[0]), round(none[1])], [round(small[0]), round(small[1])], [round(large[0]), round(large[1])]],
                             "same": [same_years(low, rest_gold, rest_all, total), same_years(high, rest_gold, rest_all, total)]}
        tools = {}
        for tool in config.tools:
            held = by_held.get((scope, tool.key))
            holders, everyone = whom.get((tool.key, "h"), (0.0, 0.0, 0)), whom.get((tool.key, "*"), (0.0, 0.0, 0))
            mine, every = impact_steps.get((scope, tool.key, "h"), zeros), impact_steps.get((scope, tool.key, "*"), zeros)
            strength = held["strength"] if held else [0.0] * n_saves
            tools[tool.key] = {"share": [round(v, 3) for v in held["share"]] if held else [0.0] * n_saves,
                               "strength": [strength[0], strength[-1]],
                               "paid": round(sum(by_tool.get((scope, tool.key), {"paid": [0.0] * n_steps})["paid"])),
                               "holders": [round(holders[0]), round(holders[1]), int(holders[2])],
                               "same": same_years(mine, [every["gold"][i] - mine["gold"][i] for i in range(n_steps)],
                                                  [total[i] - mine["all"][i] for i in range(n_steps)], total),
                               "rest": [round(max(0.0, everyone[0] - holders[0])), round(max(0.0, total_sum - holders[1]))]}
        data[scope] = {"total": total, "groups": groups, "tools": tools,
                       "estates": {e: by_estate.get((scope, e), {"paid": [0.0] * n_steps, "orders": [0.0] * n_steps, "loose": [0.0] * n_steps})
                                   for e, _n, _c in ESTATES},
                       "countries": countries_n.get((scope,), {"n_all": [0.0] * n_saves})["n_all"]}
    weighted = {g for t in config.tools for g, _w in t.weights}
    result = {
        "run": run.name, "years": years, "maxCut": config.max_cut, "small": SMALL_CUT, "large": LARGE_CUT, "holder": HOLDER,
        "scopes": [{"id": s[0], "name": s[1]} for s in SCOPES],
        "estates": [{"id": e, "name": n, "color": c} for e, n, c in ESTATES],
        "groups": [{"id": g.key, "name": g.name, "estate": g.estate, "term": g.key in weighted} for g in config.groups]
                  + [{"id": NO_GROUP, "name": "Other buildings (no group)", "estate": None, "term": False}],
        "tools": [{"id": t.key, "name": t.name.split(":")[0], "kind": kinds[t.key][0],
                   "side": (t.societal[1] if t.societal else None), "cuts": [[g, c] for g, c in t.cuts],
                   "term": bool(t.weights)} for t in config.tools],
        "data": data, "rights": type_series(rights_rows), "promotions": type_series(promo_rows), "topCountries": countries,
    }
    log(f"incentives page: {n_saves} saves, {len(config.tools)} sources, {len(config.groups)} groups in {time.perf_counter() - started:.1f} s")
    return result


def write_incentives_page(run: RunData, out: Path, *, repo: Path, project: Path, dataset: Path,
                          log: Callable[[str], None] = print) -> Path | None:
    built = build_incentives_data(run, dataset, repo, project, log=log)
    if built is None:
        log("incentives page: no estate co-payment in this build or no counters in the run; skipped")
        return None
    from prosper_or_perish_constructor.run_report_incentives_page import incentives_page_html

    path = out / "incentives.html"
    path.write_text(incentives_page_html(run.name, (built["years"][0], built["years"][-1]), built), encoding="utf-8")
    return path
