"""Crop farm chains: eight crops x four tiers of farm buildings, generated from ``config/crop_farms.toml``.

The single farming-village chain (farming_village -> husbandry_farmstead -> farming_village_rotations -> model_farm,
the crop chosen as a production method) is split into one chain per crop::

    <stem>_farm -> <stem>_farmstead -> <stem>_rotations -> <stem>_model_farm

``ppc crop-farms --write`` renders the 32 accepted blueprints (``blueprints/accepted/buildings/<building>.yml``), the
scripted triggers they gate on (``pp_crop_farm_triggers.txt`` in the mod), enables them in the building manifest and
deletes the retired blueprints (the old tiers and ``farming_village``, which ``[worldbuilder.compat] removed_objects``
deletes from the game). ``--check`` compares the loaded YAML with what would be written (a semantic
comparison, so a re-dump of the same data is not stale) and ``ppc build`` fails on any difference.

Per blueprint:

- slot 0: the passive base method ``pp_<b>_base`` (labour class ``base``);
- slot 1: ``pp_<b>_no_cultivation`` and the tier's cultivation methods of the crop (labour class of the tier, or
  ``hand_work``); a method that names an advance is unlocked by it (``pp_heavy_plough``, ``pp_improved_rotations``,
  ``pp_water_lifting``, rendered once in ``wheat_farm.yml``);
- slot 2 (legumes, tiers 0-2; the fruit orchards carry the same hives by hand): ``pp_<b>_no_beekeeping`` and the tier's hive method;
- last slot: Provisioning (``provisioning.py``), the one Provision method: a token of the crop in, a fixed Province
  Food amount per level out (farm v3, 2026-10-02).

Farm trade-off (2026-10-03, Jan): the store curve (``[stored_food.curve]``, stored_food.py) moves every crop farm
between Province Food (low store) and its crop (full store), one curve for every crop farm good and tier. The late
tiers run their cultivation at ``tier_cultivation_throughput`` (goods in and out, on top of the [age_food] factor) and
make ``tier_province_food_share`` of their food per level at 12 stored months as Province Food instead of flat food
(``provisioning.crop_food_split``; the total stays the same), so a poor harvest at a low store does not make them lay
off workers; their tier advances carry ``crop_farm_output`` (``global_<good>_output_modifier`` of every crop farm good).

The slots and methods are then put in the production-gate order (``production_gate.order_mapping``): Provision is the
``gate_method`` (its margin, Province Food over a token of crop, stays far above the AI's threshold at any crop price),
so the farm has no Market gate leg; the other slots follow by importance (base slot first, then beekeeping and
cultivation by output value). The AI's price response is ``ai_construct_weight`` in the body
(``[general.ai_construct_weight]``: the crop's market price over its default price times the location's crop output
modifier without the store's crop line, divided by the owner's income). ``increase_per_level_cost`` takes the ``[farm_level_cost]`` factor
(farm_land footprint).

Every producing method goes through the production-labour pass (``production_labour.plan_method``) before it is
written, so ``ppc labour check`` finds nothing to change. Gated crops (rice, maize, potato, olives) carry
``country_potential = { OR = { pp_<stem>_native_country = yes has_advance = <general advance> } }`` on all four tiers;
the native trigger lists the sub-continents and regions where the good is an established RGO (``[unlocks]``), and the
general advance is rendered in the crop's tier-0 blueprint. ``country_potential`` is not evaluated by the offline start
placement (``worldbuilder/start_rules.py`` tests ``location_potential`` and ``allow`` only), so a gated crop's
location gate alone decides where it may be placed at game start.

Staple sites (2026-12-01, Jan): an upgrade tier may stand on more locations than the tier below it, never on fewer
("the same set of locations plus more"). ``[[crops.sites]]`` gives a tier the sites it adds (a location rule on what
never changes: climate, vegetation, topography, soil, river, coast, lake, raw material, geography) and the sentence its
description gets; it is rendered as the trigger ``pp_<building>_new_sites``, and the tier's ``location_potential`` is
an OR of the first tier's trigger and the new-sites triggers of every tier up to it. The first tier keeps its rule, so
the start placement (first tiers only) does not move. ``[[site_lines]]`` renders the same kind of trigger for the
hand-kept orchard and sheep tiers, whose blueprints name it. ``tests/test_staple_sites.py`` proves every tier a
superset of the one below it.

Own farm on farm land (2026-12-25): ``[own_land]`` lists the farm raw materials and the 12 basic buildings that, on one
of them, may stand only where it is their own good. It is rendered as ``pp_exclusive_farm_rgo`` and one
``pp_farm_land_for_<good>`` per building; the first tiers ask for theirs beside their site trigger (the hand-kept
orchard, sheep, horse and fiber blueprints name it), the upgrades never do.
"""

from __future__ import annotations

import difflib
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import polars as pl
import yaml

from prosper_or_perish_constructor import yaml_io

TABLE_RELATIVE_PATH = Path("config/crop_farms.toml")
BLUEPRINT_ROOT_RELATIVE = Path("blueprints/accepted/buildings")
ICON_ROOT_RELATIVE = Path("blueprints/accepted/assets/icons")
MANIFEST_RELATIVE_PATH = Path("blueprints/buildings.manifest.yml")
EXCLUSIVE_LAND_TRIGGER = "pp_exclusive_farm_rgo"   # the location's raw material is a farm raw material ([own_land])
TRIGGERS_RELATIVE_PATH = Path("in_game/common/scripted_triggers/pp_crop_farm_triggers.txt")
# location-scope script values pp_cf_spare_<tier 1-3 building>: hands of the line left for one more level of the tier
STAFFING_RELATIVE_PATH = Path("in_game/common/script_values/pp_crop_farm_staffing.txt")
GOODS_CATEGORIES_RELATIVE = Path("config/goods_categories.csv")
GOODS_CATEGORY_SCALING_RELATIVE = Path("config/goods_category_scaling.toml")
TIERS = (0, 1, 2, 3)
# level counters rendered into raw_modifier (one per standing level, staffing ignored): the Cookshop cap reads them
RAW_COUNTERS = ("local_pp_farm_levels", "local_pp_staple_levels")
RETIRED_BLUEPRINTS = ("farming_village", "husbandry_farmstead", "farming_village_rotations", "model_farm")
LABOUR_GOOD = "manual_labor"
TIER_ADVANCE_HOST_STEM = "wheat"          # each tier advance is rendered once, in the wheat blueprint of its tier
STAPLE_LINE_VALUE = "pp_stored_food_staple_line"   # stored_food.py: the crop line of the province's Stored Food step
# The cultivation advances are rendered once, in the same wheat blueprints: in the tier whose tier advance they require,
# tier 0 otherwise. The game resolves `requires` in load order (the files alphabetically), so an advance in
# pp_wheat_farm_tier0.txt cannot require one defined in pp_wheat_farm_tier2.txt ("Failed to read key reference").


# ---------------------------------------------------------------------------------------------------------- table


@dataclass(frozen=True)
class CropMethod:
    tier: int
    key: str
    name: str
    desc: str
    inputs: dict[str, float]
    output: float
    labour_class: str
    advance: str


@dataclass(frozen=True)
class Crop:
    stem: str
    good: str
    gated: bool
    land_class: str
    names: dict[int, str]
    descs: dict[int, str]
    slot0_name: str
    provision_name: str
    beekeeping: bool
    side_modifiers: dict[str, float]
    location_rule: str
    location_rule_standalone: bool
    base_labour: dict[int, float] | None
    methods: tuple[CropMethod, ...]
    # staple sites (2026-12-01, Jan): tier -> the sites that tier adds to the ones below it ([[crops.sites]])
    sites: dict[int, "SiteStage"] = field(default_factory=dict)

    def tier_methods(self, tier: int) -> tuple[CropMethod, ...]:
        return tuple(method for method in self.methods if method.tier == tier)


@dataclass(frozen=True)
class SiteStage:
    """Sites one upgrade tier adds to its line: a location rule (only what never changes for a location) and the
    sentence the building's description gets."""

    building: str
    rule: str
    text: str


@dataclass(frozen=True)
class CropTable:
    raw: dict[str, Any]
    crops: tuple[Crop, ...]

    @property
    def general(self) -> dict[str, Any]:
        return self.raw["general"]

    def tier_value(self, name: str, tier: int) -> Any:
        return _tiered(self.general[name], f"general.{name}")[tier]

    def building(self, crop: Crop, tier: int) -> str:
        return f"{crop.stem}_{self.tier_value('tier_suffix', tier)}"

    def tier_advance(self, tier: int) -> str | None:
        return None if tier == 0 else _tiered(self.general["tier_advances"], "general.tier_advances")[tier]

    @property
    def unlocks(self) -> dict[str, Any]:
        return self.raw.get("unlocks", {})

    @property
    def own_land_goods(self) -> tuple[str, ...]:
        """The farm raw materials: on one of them only its own basic farm may be built."""
        return tuple(str(good) for good in self.raw["own_land"]["raw_materials"])

    @property
    def own_land_buildings(self) -> dict[str, str]:
        """Basic building -> its good, the ones that ask for ``land_trigger``."""
        return {str(building): str(good) for building, good in self.raw["own_land"]["buildings"].items()}

    @property
    def gated_goods(self) -> tuple[str, ...]:
        return tuple(str(good) for good in self.unlocks.get("goods", ()))

    @property
    def threshold(self) -> float:
        return float(self.unlocks.get("subcontinent_region_threshold", 0.60))

    def general_advance(self, crop: Crop) -> str:
        pattern = str(self.unlocks.get("advance_key_pattern", "pp_{good}_farm_advance_{kind}"))
        return pattern.format(good=crop.good, stem=crop.stem, kind="general")

    def crop(self, stem: str) -> Crop:
        return next(crop for crop in self.crops if crop.stem == stem)


def load_crop_table(repo: Path) -> CropTable:
    raw = tomllib.loads((repo / TABLE_RELATIVE_PATH).read_text(encoding="utf-8-sig"))
    crops: list[Crop] = []
    for index, item in enumerate(raw.get("crops", [])):
        name = f"crops[{index}]"
        methods = tuple(
            CropMethod(
                tier=int(method["tier"]),
                key=str(method["key"]),
                name=str(method["name"]),
                desc=str(method.get("desc", "")),
                inputs={str(k): float(v) for k, v in dict(method.get("inputs", {})).items()},
                output=float(method["output"]),
                labour_class=str(method.get("labour_class", "")),
                advance=str(method.get("advance", "")),
            )
            for method in item.get("methods", [])
        )
        base_labour = item.get("base_labour")
        crops.append(
            Crop(
                stem=str(item["stem"]),
                good=str(item["good"]),
                gated=bool(item.get("gated", False)),
                land_class=str(item.get("land_class", "arable")),
                names=_tiered(item["names"], f"{name}.names"),
                descs=_tiered(item["descs"], f"{name}.descs"),
                slot0_name=str(item["slot0_name"]),
                provision_name=str(item["provision_name"]),
                beekeeping=bool(item.get("beekeeping", False)),
                side_modifiers={str(k): float(v) for k, v in dict(item.get("side_modifiers", {})).items()},
                location_rule=str(item["location_rule"]).strip("\n"),
                location_rule_standalone=bool(item.get("location_rule_standalone", False)),
                base_labour=None
                if base_labour is None
                else {k: float(v) for k, v in _tiered(base_labour, f"{name}.base_labour").items()},
                methods=methods,
                sites={
                    int(site["tier"]): SiteStage(
                        building=f"{item['stem']}_{_tiered(raw['general']['tier_suffix'], 'general.tier_suffix')[int(site['tier'])]}",
                        rule=str(site["rule"]).strip("\n"),
                        text=str(site["text"]),
                    )
                    for site in item.get("sites", [])
                },
            )
        )
    table = CropTable(raw=raw, crops=tuple(crops))
    _validate_table(table)
    return table


def crop_buildings(table: CropTable) -> tuple[str, ...]:
    """The 32 building keys in chain order: stem-major, tier 0..3 within a chain (the crop table's crop order)."""
    return tuple(table.building(crop, tier) for crop in table.crops for tier in TIERS)


def crop_building_goods(table: CropTable) -> dict[str, str]:
    """Building -> the crop good it grows (and provisions with)."""
    return {table.building(crop, tier): crop.good for crop in table.crops for tier in TIERS}


def _validate_table(table: CropTable) -> None:
    stems = [crop.stem for crop in table.crops]
    if len(set(stems)) != len(stems):
        raise ValueError(f"{TABLE_RELATIVE_PATH}: duplicate crop stems")
    advances = set(table.raw.get("advances", {}))
    for crop in table.crops:
        for tier in TIERS:
            if not crop.tier_methods(tier):
                raise ValueError(f"{TABLE_RELATIVE_PATH}: crop {crop.stem} has no tier {tier} cultivation method")
        keys = [(method.tier, method.key) for method in crop.methods]
        if len(set(keys)) != len(keys):
            raise ValueError(f"{TABLE_RELATIVE_PATH}: crop {crop.stem} repeats a method key within a tier")
        for method in crop.methods:
            if method.advance and method.advance not in advances:
                raise ValueError(f"{TABLE_RELATIVE_PATH}: {crop.stem}.{method.key} names unknown advance {method.advance}")
        if crop.gated and crop.good not in table.gated_goods:
            raise ValueError(f"{TABLE_RELATIVE_PATH}: gated crop {crop.stem} is missing from [unlocks].goods")
        for tier in crop.sites:
            if tier not in TIERS or tier == 0:
                raise ValueError(f"{TABLE_RELATIVE_PATH}: crop {crop.stem} sites name tier {tier}; the first tier keeps its rule")
        if len(crop.sites) != len(table.raw["crops"][stems.index(crop.stem)].get("sites", [])):
            raise ValueError(f"{TABLE_RELATIVE_PATH}: crop {crop.stem} lists a tier's sites twice")
    lines = [str(line["building"]) for line in table.raw.get("site_lines", [])]
    if len(set(lines)) != len(lines):
        raise ValueError(f"{TABLE_RELATIVE_PATH}: [[site_lines]] lists a building twice")
    goods, own = table.own_land_goods, table.own_land_buildings
    if len(set(goods)) != len(goods) or len(set(own.values())) != len(own) or not set(own.values()) <= set(goods):
        raise ValueError(f"{TABLE_RELATIVE_PATH}: [own_land] repeats a good or names a building's good that is not listed")
    for crop in table.crops:
        if own.get(table.building(crop, 0)) != crop.good:
            raise ValueError(f"{TABLE_RELATIVE_PATH}: [own_land.buildings] must give {table.building(crop, 0)} = {crop.good}")
    for good in table.gated_goods:
        if not any(crop.good == good and crop.gated for crop in table.crops):
            raise ValueError(f"{TABLE_RELATIVE_PATH}: [unlocks].goods names {good}, which is not a gated crop")


def _tiered(value: Any, name: str) -> dict[int, Any]:
    if not isinstance(value, Mapping):
        raise ValueError(f"{TABLE_RELATIVE_PATH}: {name} must be a table keyed by tier")
    return {int(key): item for key, item in value.items()}


# ---------------------------------------------------------------------------------------------------------- gates


@dataclass(frozen=True)
class RgoUnlockGate:
    good: str
    subcontinents: tuple[str, ...]
    regions: tuple[str, ...]

    @property
    def empty(self) -> bool:
        return not self.subcontinents and not self.regions


def derive_rgo_unlock_gates(
    locations: pl.DataFrame,
    goods: Sequence[str],
    threshold: float,
) -> tuple[RgoUnlockGate, ...]:
    """Per good, the sub-continents where the good is the RGO in at least ``threshold`` of the regions (that carry
    any RGO), and outside them the single regions where it is an RGO at all."""
    _require_columns(locations, ("raw_material", "region", "macro_region"))
    rgo_regions = _rgo_region_frame(locations)
    totals = {
        str(row["macro_region"]): int(row["total_regions"])
        for row in rgo_regions.select("macro_region", "region")
        .unique()
        .group_by("macro_region")
        .len()
        .rename({"len": "total_regions"})
        .to_dicts()
    }

    gates: list[RgoUnlockGate] = []
    for good in goods:
        good_regions = rgo_regions.filter(pl.col("raw_material") == good).select("macro_region", "region").unique()
        subcontinents: list[str] = []
        regions: list[str] = []
        for macro_region in sorted(str(value) for value in good_regions["macro_region"].unique().to_list()):
            macro_regions = sorted(
                str(value)
                for value in good_regions.filter(pl.col("macro_region") == macro_region)["region"].unique().to_list()
            )
            total = totals.get(macro_region, 0)
            if total > 0 and len(macro_regions) / total >= threshold:
                subcontinents.append(macro_region)
            else:
                regions.extend(macro_regions)
        gates.append(RgoUnlockGate(good=good, subcontinents=tuple(sorted(subcontinents)), regions=tuple(sorted(regions))))
    return tuple(gates)


def current_gates(repo: Path, project: Path, table: CropTable) -> dict[str, RgoUnlockGate]:
    """The gates of the crop table's gated goods from the current (vanilla + mod) location data."""
    from prosper_or_perish_constructor.location_baseline import load_current_location_frame

    locations = load_current_location_frame(repo, project)
    return {gate.good: gate for gate in derive_rgo_unlock_gates(locations, table.gated_goods, table.threshold)}


def _rgo_region_frame(locations: pl.DataFrame) -> pl.DataFrame:
    return (
        locations.with_columns(
            pl.col("raw_material").cast(pl.String).str.strip_chars().alias("raw_material"),
            pl.col("region").cast(pl.String).str.strip_chars().alias("region"),
            pl.col("macro_region").cast(pl.String).str.strip_chars().alias("macro_region"),
        )
        .filter(
            pl.col("raw_material").is_not_null()
            & (pl.col("raw_material") != "")
            & pl.col("region").is_not_null()
            & (pl.col("region") != "")
            & pl.col("macro_region").is_not_null()
            & (pl.col("macro_region") != "")
        )
        .select("raw_material", "macro_region", "region")
        .unique()
    )


def _require_columns(frame: pl.DataFrame, columns: Sequence[str]) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"Location data is missing required columns: {', '.join(missing)}")


def _gate_lines(gate: RgoUnlockGate, *, indent: str) -> list[str]:
    return [
        *[f"{indent}sub_continent = sub_continent:{subcontinent}" for subcontinent in gate.subcontinents],
        *[f"{indent}region = region:{region}" for region in gate.regions],
    ]


def native_trigger(crop: Crop) -> str:
    return f"pp_{crop.stem}_native_country"


def location_trigger(crop: Crop) -> str:
    return f"pp_{crop.stem}_farm_location_potential"


def site_trigger(building: str) -> str:
    """The scripted trigger with the sites an upgrade tier adds to its line (staple sites, 2026-12-01)."""
    return f"pp_{building}_new_sites"


def land_trigger(good: str) -> str:
    """The scripted trigger a basic farm asks for beside its site rule: its own land, or no farm raw material."""
    return f"pp_farm_land_for_{good}"


def location_potential_entries(table: CropTable, crop: Crop, tier: int) -> list[str]:
    """The tier's location rule as an OR of triggers: the first tier's rule, then the sites every tier up to this one
    adds. Each tier repeats the entries of the tier below it, so its sites are always a superset of them: an
    ``obsolete`` successor is refused nowhere its predecessor could stand."""
    return [location_trigger(crop)] + [site_trigger(crop.sites[t].building) for t in TIERS if 0 < t <= tier and t in crop.sites]


def site_lines(table: CropTable) -> list[SiteStage]:
    """The sites the hand-kept orchard and sheep tiers add ([[site_lines]]; their blueprints name the triggers)."""
    return [SiteStage(building=str(item["building"]), rule=str(item["rule"]).strip("\n"), text=str(item.get("text", "")))
            for item in table.raw.get("site_lines", [])]


# ---------------------------------------------------------------------------------------------------------- context


@dataclass
class RenderContext:
    prices: dict[str, float]
    labour: Any  # production_labour.LabourConfig
    provisioning: Any  # provisioning.ProvisioningConfig
    category_costs: dict[str, str]  # good -> scaled increase_per_level_cost text
    farm_land: dict[str, dict[str, float]]  # class -> {land, reserve}
    farm_classes: dict[str, tuple[str, ...]]  # class -> member buildings
    gates: dict[str, RgoUnlockGate] = field(default_factory=dict)
    gate_config: Any = None  # production_gate.GateConfig
    gate_prices: dict[str, float] = field(default_factory=dict)  # base prices with the evaluation overrides
    farm_cost_factor: tuple[Any, frozenset[str]] = (1, frozenset())  # [farm_level_cost] factor, footprints
    age_food: Any = None  # age_food.AgeFoodConfig: flat food and method throughput per age (None: the table's own values)
    price_raise: dict[str, float] = field(default_factory=dict)  # [stockpile_prices]: engine default / the `prices` one

    def land_class(self, building: str) -> str:
        """The [worldbuilder.farm_land] class of a farm building, as ``worldbuilder.buildings.farm_constants`` finds it."""
        return next((cls for cls, members in self.farm_classes.items() if building in members), "arable")

    def land(self, building: str) -> float:
        return float(self.farm_land[self.land_class(building)]["land"])


def load_context(repo: Path, project: Path, table: CropTable, *, gates: bool = True) -> RenderContext:
    from prosper_or_perish_constructor import production_gate, production_labour, provisioning
    from prosper_or_perish_constructor.goods_categories import (
        farm_level_cost_factor,
        farm_level_cost_text,
        load_good_category_costs,
        load_increase_per_level_cost_band,
    )

    raw = tomllib.loads(project.read_text(encoding="utf-8-sig"))
    farm_land_section = dict(raw.get("worldbuilder", {}).get("farm_land", {}))
    classes = {str(k): tuple(str(b) for b in v) for k, v in dict(farm_land_section.pop("classes", {})).items()}
    band = load_increase_per_level_cost_band(repo / GOODS_CATEGORY_SCALING_RELATIVE)
    costs = load_good_category_costs(repo / GOODS_CATEGORIES_RELATIVE, band)
    context = RenderContext(
        prices=production_labour.load_prices(repo, project),
        labour=production_labour.load_config(project),
        provisioning=provisioning.load_provisioning_config(project),
        category_costs={good: cost.scaled_cost_text for good, cost in costs.items()},
        farm_cost_factor=farm_level_cost_factor(project),
        farm_land={str(k): {"land": float(v["land"]), "reserve": float(v["reserve"])} for k, v in farm_land_section.items()},
        farm_classes=classes,
        price_raise={crop.good: production_labour.stockpile_price_raise(raw, crop.good) for crop in table.crops},
    )
    context.gate_config = production_gate.load_config(project)
    from prosper_or_perish_constructor import age_food

    context.age_food = age_food.load_config(project)
    context.gate_prices = production_gate.gate_prices(context.prices, context.gate_config)
    for crop in table.crops:
        for tier in TIERS:
            building = table.building(crop, tier)
            expected = tier_land_class(table, crop, tier)
            if context.land_class(building) != expected:
                raise ValueError(
                    f"{building}: crop table land class {expected!r} (land_class / tier_land_class), but "
                    f"[worldbuilder.farm_land.classes] puts it in {context.land_class(building)!r}"
                )
            if expected not in context.farm_land:
                raise ValueError(f"{building}: land class {expected!r} is not in [worldbuilder.farm_land]")
    if gates:
        context.gates = current_gates(repo, project, table)
    return context


# ---------------------------------------------------------------------------------------------------------- methods


@dataclass
class RenderedMethod:
    name: str
    inputs: dict[str, float]  # goods (table order) then labour; zero-amount goods kept
    produced: str | None
    output: float | None
    labour_class: str | None  # None: a selector without output (no labour pass)
    kind: str  # base | none | cultivation | beekeeping
    worked: bool = True  # carries debug_max_profit = 0

    def lines(self) -> list[str]:
        lines = [f"{self.name} = {{"]
        lines.extend(f"    {good} = {_num(amount)}" for good, amount in self.inputs.items())
        if self.produced is not None:
            lines.append(f"    produced = {self.produced}")
            lines.append(f"    output = {_num(self.output or 0.0)}")
            if self.worked:
                lines.append("    debug_max_profit = 0")
        lines.append("    category = building_maintenance")
        lines.append("}")
        return lines


def _labour_pass(method: RenderedMethod, building: str, context: RenderContext) -> RenderedMethod:
    """Apply the production-labour pass until it has nothing left to change (the fixed point ``ppc labour`` keeps)."""
    from prosper_or_perish_constructor import production_labour

    if method.labour_class is None or method.produced is None:
        return method
    labour_class = context.labour.classes.get(method.labour_class)
    if labour_class is None:
        raise ValueError(f"{method.name}: labour class {method.labour_class!r} is not in [production_labour.classes]")
    good = context.labour.good
    current = dict(method.inputs)
    for _ in range(8):
        plan = production_labour.plan_method(
            production_labour.Method(
                blueprint=Path(f"{building}.yml"),
                building=building,
                name=method.name,
                inputs=current,
                produced=method.produced,
                output=method.output,
            ),
            labour_class,
            context.labour,
            context.prices,
        )
        if plan.problem:
            raise ValueError(f"{building}: {method.name}: {plan.problem}")
        if not plan.changed:
            method.inputs = current
            return method
        updated: dict[str, float] = {}
        for item, amount in current.items():
            if item == good:
                continue
            if amount == 0:
                updated[item] = amount  # zero-amount goods lines stay
            elif item in plan.amounts:
                updated[item] = plan.amounts[item]
        if plan.amounts.get(good):
            updated[good] = plan.amounts[good]
        current = updated
    raise ValueError(f"{building}: {method.name}: the labour pass does not settle")


def tier_age(table: CropTable, tier: int) -> str:
    """The age a tier belongs to: age 1 for the farm, else the age of its tier advance."""
    if tier == 0:
        return "age_1_traditions"
    return str(table.raw["tier_advance"][str(table.tier_advance(tier))]["age"])


def tier_throughput(table: CropTable, tier: int, context: "RenderContext | None") -> float:
    """[age_food] throughput of the tier's age (1 without the table or the age)."""
    config = getattr(context, "age_food", None)
    if config is None or tier_age(table, tier) not in config.ages:
        return 1.0
    return config.ages[tier_age(table, tier)].throughput


def cultivation_throughput(table: CropTable, tier: int) -> float:
    """``tier_cultivation_throughput`` of the tier: a factor on its cultivation methods, goods in and out, on top of the
    [age_food] factor (farm trade-off, 2026-10-03: the late tiers run a smaller cultivation); 1 when not listed."""
    value = float(dict(table.general.get("tier_cultivation_throughput", {})).get(str(tier), 1.0))
    if not 0 < value <= 1:
        raise ValueError(f"general.tier_cultivation_throughput.{tier} must be in (0, 1]: {value}")
    return value


def output_scale(table: CropTable, tier: int) -> float:
    """``tier_output_scale`` of the tier (2026-11-28, Jan, farm tiers): a factor on everything the tier makes and uses
    per level, every method (goods in and out), the flat food and the Provisioning, on top of the [age_food] and
    cultivation factors; 1 when not listed."""
    value = float(dict(table.general.get("tier_output_scale", {})).get(str(tier), 1.0))
    if not 0 < value <= 1:
        raise ValueError(f"general.tier_output_scale.{tier} must be in (0, 1]: {value}")
    return value


def tier_land_class(table: CropTable, crop: Crop, tier: int) -> str:
    """The [worldbuilder.farm_land] class of a crop farm tier: ``tier_land_class`` by the crop's land_class, else the
    crop's land_class (2026-11-28, Jan: the later arable tiers take less land per level)."""
    by_class = dict(table.general.get("tier_land_class", {})).get(crop.land_class, {})
    return str(dict(by_class).get(str(tier), crop.land_class))


def _scale(value: float, factor: float) -> float:
    from prosper_or_perish_constructor.age_food import scaled

    return value if factor == 1.0 else scaled(value, factor)


def _base_method(table: CropTable, crop: Crop, tier: int, building: str, factor: float = 1.0) -> RenderedMethod:
    labour = crop.base_labour[tier] if crop.base_labour else float(table.tier_value("tier_base_labour", tier))
    return RenderedMethod(
        name=f"pp_{building}_base",
        inputs={LABOUR_GOOD: _scale(labour, factor)},
        produced=crop.good,
        output=_scale(float(table.tier_value("tier_base_output", tier)), factor),
        labour_class=str(table.general.get("base_labour_class", "base")),
        kind="base",
        worked=False,
    )


def _selector(name: str) -> RenderedMethod:
    return RenderedMethod(name=name, inputs={}, produced=None, output=None, labour_class=None, kind="none", worked=False)


def _cultivation_method(table: CropTable, crop: Crop, method: CropMethod, building: str, factor: float = 1.0) -> RenderedMethod:
    return RenderedMethod(
        name=f"pp_{building}_{method.key}",
        inputs={good: _scale(amount, factor) for good, amount in method.inputs.items()},
        produced=crop.good,
        output=_scale(method.output, factor) if method.output is not None else None,
        labour_class=method.labour_class or str(table.tier_value("tier_labour_class", method.tier)),
        kind="cultivation",
    )


def _hive_method(table: CropTable, tier: int, building: str, factor: float = 1.0) -> RenderedMethod:
    hive = table.raw["beekeeping"][str(tier)]
    inputs = {str(k): _scale(float(v), factor) for k, v in dict(hive.get("inputs", {})).items()}
    if float(hive.get("manual_labor", 0) or 0):
        inputs[LABOUR_GOOD] = _scale(float(hive["manual_labor"]), factor)
    return RenderedMethod(
        name=f"pp_{building}_{hive['key']}",
        inputs=inputs,
        produced="beeswax",
        output=_scale(float(hive["output"]), factor),
        labour_class=str(hive.get("labour_class") or table.tier_value("tier_labour_class", tier)),
        kind="beekeeping",
    )


def has_beekeeping(table: CropTable, crop: Crop, tier: int) -> bool:
    return crop.beekeeping and str(tier) in table.raw.get("beekeeping", {})


# ---------------------------------------------------------------------------------------------------------- render


def render_blueprint(table: CropTable, crop: Crop, tier: int, context: RenderContext) -> dict[str, Any]:
    """The accepted blueprint of one crop farm tier, as a mapping in file order."""
    from prosper_or_perish_constructor import provisioning

    general = table.general
    building = table.building(crop, tier)
    previous = table.building(crop, tier - 1) if tier > 0 else None
    following = table.building(crop, tier + 1) if tier + 1 in TIERS else None
    loc = table.raw.get("loc", {})

    # ---- slots (the provisioning slot is rendered by provisioning.py and comes last)
    slots: list[tuple[str, list[RenderedMethod]]] = []
    factor = tier_throughput(table, tier, context)   # [age_food]: the tier's age scales every crop method
    cultivation_factor = cultivation_throughput(table, tier)   # farm trade-off: the late tiers' smaller cultivation
    scale = output_scale(table, tier)   # farm tiers (2026-11-28): less per level on less land, every method and the food
    slots.append(("base", [_labour_pass(_base_method(table, crop, tier, building, factor * scale), building, context)]))
    cultivation = [_selector(f"pp_{building}_no_cultivation")]
    cultivation += [
        _labour_pass(_cultivation_method(table, crop, method, building, factor * cultivation_factor * scale), building, context)
        for method in crop.tier_methods(tier)
    ]
    slots.append(("cultivation", cultivation))
    if has_beekeeping(table, crop, tier):
        hives = _labour_pass(_hive_method(table, tier, building, scale), building, context)
        slots.append(("beekeeping", [_selector(f"pp_{building}_no_beekeeping"), hives]))
    base_output = Decimal(str(_scale(float(table.tier_value("tier_base_output", tier)), factor * scale)))
    price = Decimal(str(context.prices.get(crop.good, 1.0)))
    ages = getattr(context.age_food, "ages", {}) if context.age_food is not None else {}
    flat_food = (ages[tier_age(table, tier)].flat_food if tier_age(table, tier) in ages   # [age_food]: the age's flat food
                 else float(dict(general.get("tier_modifier", {}).get(str(tier), {})).get("local_monthly_food", 0.0)))
    flat_food = _scale(float(flat_food), scale)   # the crop tiers' own factor; [age_food] keeps the other buildings' food
    # the tier's flat food and Provision; a tier with tier_province_food_share makes that share of the two as Province Food
    amounts, flat_food = provisioning.crop_food_split(base_output, Decimal(str(flat_food)), good_price=price,
                                                      config=context.provisioning,
                                                      share=provisioning.crop_province_food_share(tier, table.raw),
                                                      food_scale=provisioning.crop_tier_food_scale(tier, table.raw))

    # ---- body
    shared = dict(general.get("body", {}))
    body: list[str] = []
    if tier == 0:
        body.extend(f"{key} = {_value(value)}" for key, value in dict(general.get("body_tier0", {})).items())
    body.append(f"is_foreign = {_value(shared.get('is_foreign', 'no'))}")
    body.append(f"increase_per_level_cost = {_increase_cost(crop, slots, context, str(general.get("footprint", "farm_land")))}")
    body.append(f"max_levels = {str(general.get('max_levels_pattern', 'farm_capacity_max_{building}')).format(building=building)}")
    body.append(f"pop_type = {table.tier_value('tier_pop_type', tier)}")
    body.append(f"employment_size = {_value(table.tier_value('tier_employment_size', tier))}")
    body.append(f"category = {_value(shared.get('category', 'village_category'))}")
    body.append("custom_tags = { " + " ".join(str(tag) for tag in shared.get("custom_tags", ())) + " }")
    body.append(f"icon = {building}")
    for rank in ("rural_settlement", "town", "city", "megalopolis"):
        if rank in shared:
            body.append(f"{rank} = {_value(shared[rank])}")
    if previous is not None and bool(table.tier_value("tier_obsoletes_previous", tier)):
        body.append(f"obsolete = {previous}")
    body.append(f"forbidden_for_estates = {_value(shared.get('forbidden_for_estates', 'yes'))}")
    body.append(f"ai_forbid_shutdown = {_value(shared.get('ai_forbid_shutdown', 'no'))}")
    if bool(table.tier_value("tier_can_close", tier)):
        body.append("can_close = yes")  # tier 0 keeps the engine default, as farming_village did
    body.append(f"build_time = {table.tier_value('tier_build_time', tier)}")
    body.append(f"construction_demand = {table.tier_value('tier_construction_demand', tier)}")
    body.append("")
    potential = location_potential_entries(table, crop, tier)
    if len(potential) == 1:
        # the basic farm alone keeps to its own land ([own_land]); an upgrade without new sites has the bare rule
        own = [f"    {land_trigger(crop.good)} = yes"] if tier == 0 else []
        body.extend(["location_potential = {", f"    {potential[0]} = yes", *own, "}"])
    else:
        body.extend(["location_potential = {", "    OR = {", *(f"        {entry} = yes" for entry in potential), "    }", "}"])
    if crop.gated:
        body.extend(
            [
                "country_potential = {",
                "    OR = {",
                f"        {native_trigger(crop)} = yes",
                f"        has_advance = {table.general_advance(crop)}",
                "    }",
                "}",
            ]
        )
    body.extend(ai_construct_weight_lines(table, crop, tier, context))
    body.append("")
    for _, methods in slots:
        body.append("unique_production_methods = {")
        for method in methods:
            body.extend(f"    {line}" for line in method.lines())
        body.append("}")
    body.append(provisioning.render_slot(building, crop.good, amounts))
    body.append("")
    modifier = dict(general.get("tier_modifier", {}).get(str(tier), {}))
    modifier["local_monthly_food"] = float(flat_food)   # the age's flat food, less what the tier makes as Province Food
    modifier.update(crop.side_modifiers)
    # level counters go to raw_modifier: they count every standing level, not its staffing (Cookshop caps, 2026-10-03)
    counters = {key: modifier.pop(key) for key in RAW_COUNTERS if key in modifier}
    body.extend(
        [
            "raw_modifier = {",
            f"  {str(general.get('farm_level_line_pattern', 'pp_levels_{building} = 1')).format(building=building)}",
            # after the level counter, where the World Builder land merge (worldbuilder/buildings.py) keeps it
            *(f"  {key} = {_num(value)}" for key, value in counters.items()),
            f"  local_population_capacity = {_land_text(-context.land(building))}",
            "}",
            "",
            "modifier = {",
        ]
    )
    body.extend(f"    {key} = {_num(value)}" for key, value in modifier.items())
    body.append("}")

    # ---- slot metadata
    (provision,) = provisioning.slot_methods(building)
    slot_methods = [[method.name for method in methods] for _, methods in slots]
    slot_methods.append([provision])
    production_method_slots = [{"name": f"slot_{index}", "methods": methods} for index, methods in enumerate(slot_methods)]

    # ---- labour tag: the tier class by default, per-method overrides (base, hand_work, household hives)
    tier_class = str(table.tier_value("tier_labour_class", tier))
    labour_methods: dict[str, str] = {}
    for _, methods in slots:
        for method in methods:
            if method.labour_class is not None and method.labour_class != tier_class:
                labour_methods[method.name] = method.labour_class
    labour_methods[provision] = "keep"

    # ---- localization
    site_text = f"{crop.sites[tier].text} " if tier in crop.sites else ""
    entries: dict[str, str] = {building: crop.names[tier],
                               f"{building}_desc": f"{crop.descs[tier]} {site_text}{provisioning.STORE_DESC}"}
    slot_labels = {
        "base": crop.slot0_name,
        "cultivation": str(loc.get("slot_cultivation", "Cultivation")),
        "beekeeping": str(loc.get("slot_beekeeping", "Beekeeping")),
    }
    for index, (kind, _) in enumerate(slots):
        entries[f"{building}_slot_{index}"] = slot_labels[kind]
    entries[f"{building}_slot_{len(slots)}"] = str(loc.get("slot_provisioning", provisioning.SLOT_LABEL))
    entries[f"pp_{building}_base"] = crop.slot0_name
    base_desc = dict(loc.get("base_desc", {})).get(crop.slot0_name)
    if base_desc:
        entries[f"pp_{building}_base_desc"] = str(base_desc)
    entries[f"pp_{building}_no_cultivation"] = str(loc.get("no_cultivation", "No Cultivation"))
    if loc.get("no_cultivation_desc"):
        entries[f"pp_{building}_no_cultivation_desc"] = str(loc["no_cultivation_desc"])
    for method in crop.tier_methods(tier):
        entries[f"pp_{building}_{method.key}"] = method.name
        if method.desc:
            entries[f"pp_{building}_{method.key}_desc"] = method.desc
    if has_beekeeping(table, crop, tier):
        hive = table.raw["beekeeping"][str(tier)]
        entries[f"pp_{building}_no_beekeeping"] = str(loc.get("no_beekeeping", "No Beekeeping"))
        if loc.get("no_beekeeping_desc"):
            entries[f"pp_{building}_no_beekeeping_desc"] = str(loc["no_beekeeping_desc"])
        entries[f"pp_{building}_{hive['key']}"] = str(hive["name"])
        if hive.get("desc"):
            entries[f"pp_{building}_{hive['key']}_desc"] = str(hive["desc"])
    entries[provision] = crop.provision_name
    entries[f"{provision}_desc"] = str(loc.get("provision_desc", provisioning.PROVISION_DESC.format(noun="crop")))

    # ---- advancements
    advancements: list[dict[str, str]] = []
    if crop.stem == TIER_ADVANCE_HOST_STEM and tier > 0:
        key = str(table.tier_advance(tier))
        spec = table.raw["tier_advance"][key]
        advancements.append({"key": key, "body": _tier_advance_body(table, key, tier)})
        entries[key] = str(spec["name"])
        entries[f"{key}_desc"] = str(spec["desc"])
    if crop.gated and tier == 0:
        key = table.general_advance(crop)
        spec = table.unlocks["general"][crop.good]
        advancements.append({"key": key, "body": _general_advance_body(table, crop, context.gates.get(crop.good))})
        entries[key] = str(spec["name"])
        entries[f"{key}_desc"] = str(spec["desc"])
        entries[f"{key}_tt"] = f"Unlocks [ShowBuildingTypeName('{building}')|e]"
    if crop.stem == TIER_ADVANCE_HOST_STEM:
        for key, spec in table.raw.get("advances", {}).items():
            if cultivation_advance_tier(table, spec) != tier:
                continue
            advancements.append({"key": key, "body": _cultivation_advance_body(table, key, spec)})
            entries[key] = str(spec["name"])
            entries[f"{key}_desc"] = str(spec["desc"])

    # ---- evaluation
    evaluation = dict(table.raw.get("evaluation", {}).get(str(tier), {}))
    efficiency = dict(evaluation.get("production_efficiency", {}))
    per_method: dict[str, dict[str, Any]] = {}
    for _, methods in slots:
        for method in methods:
            entry: dict[str, Any] = {"production_efficiency": float(efficiency.get(method.kind, 1.0))}
            rules: dict[str, str] = {}
            if method.kind == "base":
                rules = dict(evaluation.get("herd_base_allow_rules" if crop.land_class == "herd" else "base_allow_rules", {}))
                if abs(scale - 1.0) > 1e-9:
                    # farm tiers (2026-11-28, Jan): more workers, a smaller passive output per level
                    rules.setdefault("base_output_per_1k", (
                        f"Farm tiers (crop_farms.toml tier_output_scale x{_num(scale)}): the passive baseline is smaller "
                        "per level and the tier has more workers per level, on purpose."))
            elif method.kind == "beekeeping":
                rules = dict(evaluation.get("beekeeping_allow_rules", {}))
            if rules:
                entry["allow_rules"] = rules
            per_method[method.name] = entry
    per_method.update(provisioning.evaluation_rules(building))

    blueprint: dict[str, Any] = {
        "version": 2,
        "tag": building,
        "output_tag": f"{crop.stem}_farm_tier{tier}",
        "footprint": str(general.get("footprint", "farm_land")),
        "labour": {"class": tier_class, "methods": labour_methods},
        "upgrade_chain": {
            "family": f"{crop.stem}_farm",
            "tier": tier,
            "previous": previous,
            "next": following,
            "unlock_advance": table.tier_advance(tier),
        },
        "building": {
            "key": building,
            "mode": "CREATE",
            "source": "pp_new_buildings.txt",
            "production_method_slots": production_method_slots,
            "possible_production_methods": [],
            "body": "\n".join(body),
        },
    }
    if advancements:
        blueprint["advancements"] = advancements
    blueprint["localization"] = {"entries": entries}
    blueprint["icon"] = {"source_png": f"../assets/icons/{building}.png", "output_dds": f"{building}.dds", "size": 512}
    allow_rules = dict(evaluation.get("allow_rules", {}))
    if abs(factor - 1.0) > 1e-9:
        from prosper_or_perish_constructor.age_food import throughput_allow_rules

        allow_rules.update(throughput_allow_rules(tier_age(table, tier), factor))
    if abs(cultivation_factor - 1.0) > 1e-9:
        # plain YAML scalar: no leading bracket, no ": "
        reason = (f"Farm trade-off (crop_farms.toml tier_cultivation_throughput x{_num(cultivation_factor)}) runs a smaller "
                  "cultivation on purpose, so the store curve's crop line cannot cost the crew more than its Province "
                  "Food earns at a low store")
        if abs(factor - 1.0) > 1e-9:
            reason += f"; food relief of {tier_age(table, tier)} (age_food.py, throughput x{_num(factor)}) on top"
        allow_rules.update({"input_throughput": reason + ".", "output_throughput": reason + "."})
    if abs(scale - 1.0) > 1e-9:
        # farm tiers (2026-11-28, Jan): the tier makes less per level on less land, with more hands
        reason = (f"Farm tiers (crop_farms.toml tier_output_scale x{_num(scale)}): the tier makes less per level on less "
                  "land with more workers, so the same land holds more levels and more peasant jobs")
        for key in ("input_throughput", "output_throughput"):
            allow_rules[key] = (allow_rules[key].rstrip(".") + "; " + reason + ".") if key in allow_rules else reason + "."
    blueprint["evaluation"] = {"allow_rules": allow_rules, "production_methods": per_method}
    if context.gate_config is not None:
        from prosper_or_perish_constructor import production_gate

        production_gate.order_mapping(blueprint, context.gate_config, context.gate_prices, gate=provision)
    return blueprint


# Location-scope script value (script_values/pp_food_building_values.txt): the AI's food urgency, 7.5 per stored
# month below 12; added flat to every food building's ai_construct_weight (2026-10-04).
FOOD_URGENCY_WEIGHT = "pp_food_urgency_weight"
# farm set 2026-12-08: the last lines of the farm weight; market_short_weight.py puts its term before this comment
NO_HANDS_MARKER = "# no hands"


def staffing_value(building: str) -> str:
    """Name of the location-scope script value: hands of the building's crop line left for one more level of it."""
    return f"pp_cf_spare_{building}"


def render_staffing_values(table: CropTable) -> str:
    """pp_cf_spare_<building> for every tier above the first (location scope, thousands of people):

    subsistence peasants + the workers of every tier of the crop line in the location
    - the places of this tier: standing levels (building_employment_size_amount) and levels under construction x the
      tier's employment size.
    An upgrade moves the line's workers into the new tier; once its places reach them, a further level or upgrade adds
    places nobody can fill. The farm weight vetoes the tier at 0 or below, so at most one level goes over."""
    lines = [
        "# Prosper or Perish - crop farm staffing (generated by crop_farms.py, do not edit).",
        "# pp_cf_spare_<building> (location scope, thousand people) = subsistence peasants + workers of every tier of the",
        "# crop line here - this tier's places (standing levels and levels under construction). The farm weight vetoes",
        "# the tier at 0 or below (2026-12-16, Jan: an upgrade makes sense only while the line's workers can fill it).",
        "",
    ]
    for crop in table.crops:
        line_types = " ".join(f"building_type = building_type:{table.building(crop, t)}" for t in TIERS)
        for tier in TIERS[1:]:
            building = table.building(crop, tier)
            size = _num(float(table.tier_value("tier_employment_size", tier)))
            lines += [
                f"{staffing_value(building)} = {{",
                "\tvalue = pp_subsistence_peasants",
                f"\tevery_buildings_in_location = {{ limit = {{ OR = {{ {line_types} }} }} add = building_employed_amount }}",
                "\tevery_buildings_in_location = {",
                f"\t\tlimit = {{ building_type = building_type:{building} }}",
                "\t\tsubtract = building_employment_size_amount",
                f"\t\tsubtract = {{ value = building_levels_under_construction multiply = {size} }}",
                "\t}",
                "}",
                "",
            ]
    return "\n".join(lines)


def ai_construct_weight_lines(table: CropTable, crop: Crop, tier: int = 0, context: "RenderContext | None" = None) -> list[str]:
    """The farm's ``ai_construct_weight`` (EU5 1.4, location scope, scope:owner): the AI's farm choice.

    (slope x ((1 + local crop output modifier - the store curve's crop line) x market price / default price - 1),
    0 outside a market,
    + store_bonus x the share the province's store is below store_full_months,
    - crowding_per_level x the farm levels already in the location (capped))
    / (owner monthly income + offset)
    + the food urgency (``pp_food_urgency_weight``, flat: 7.5 per stored month below 12).
    The crop line of the province's Stored Food step (``pp_stored_food_staple_line``, stored_food.py) is part of the
    location's crop output modifier but says nothing about the land: without taking it out, a full store would read as
    good land and a hungry province as bad land."""
    spec = dict(table.general.get("ai_construct_weight", {}))
    slope = float(spec.get("slope", 400))
    offset = float(spec.get("income_offset", 10))
    store_bonus = float(spec.get("store_bonus", 0))
    full = float(spec.get("store_full_months", 14))
    crowding = float(spec.get("crowding_per_level", 0))
    cap = float(spec.get("crowding_cap_levels", 30))
    idle_min = float(spec.get("idle_min", 0))          # farm set 2026-12-08: thousand subsistence peasants
    idle_veto = float(spec.get("idle_veto", 0))
    hands_bonus = float(spec.get("hands_bonus", 0))
    hands_full = float(spec.get("hands_full", 5))
    lower = [table.building(crop, t) for t in range(tier)]
    good = crop.good
    lines = [
        "ai_construct_weight = {",
        "    value = 0",
        "    if = {",
        "        limit = { exists = market }",
        "        add = {",
        f'            value = "market.market_price(goods:{good})"',
        f'            divide = "default_price(goods:{good})"',
    ]
    mult = context.price_raise.get(good, 1.0) if context is not None else 1.0
    if abs(mult - 1.0) > 1e-9:
        # [stockpile_prices]: the engine's default price is raised; the weight keeps reading price / the old default
        lines.append(f"            multiply = {_num(mult)}")
    lines += [
        f"            multiply = {{ value = 1 add = modifier:local_{good}_output_modifier subtract = {STAPLE_LINE_VALUE} }}",
        "            subtract = 1",
        f"            multiply = {_num(slope)}",
        "        }",
        "    }",
    ]
    if store_bonus:
        lines += [
            "    # a province short of food wants farms first",
            f"    add = {{ value = {_num(full)} subtract = pp_location_stored_months divide = {_num(full)} min = 0 max = 1 "
            f"multiply = {_num(store_bonus)} }}",
        ]
    if crowding:
        lines += [
            "    # spread out: every farm level already here makes the next one less wanted",
            f"    subtract = {{ value = modifier:local_pp_farm_levels max = {_num(cap)} multiply = {_num(crowding)} }}",
        ]
    if hands_bonus:
        lines += [
            "    # hands: the more subsistence peasants live here, the more a farm is wanted",
            f"    add = {{ value = pp_subsistence_peasants divide = {_num(hands_full)} max = 1 multiply = {_num(hands_bonus)} }}",
        ]
    upgrade = float(getattr(getattr(context, "age_food", None), "upgrade_weight", 0.0) or 0.0)
    stands = " ".join(f"has_building = building_type:{name}" for name in lower)
    if tier > 0 and upgrade:
        lines += [
            "    # upgrade where a lower tier of the line stands ([age_food] upgrade_weight): the engine scores a replacement",
            "    # with a near-zero upgrade utility, so the weight carries it; only while the line's workers and the",
            "    # subsistence peasants can fill this tier's places (staffing_value)",
            f"    if = {{ limit = {{ OR = {{ {stands} }} {staffing_value(table.building(crop, tier))} > 0 }} add = {_num(upgrade)} }}",
        ]
    lines += [
        f"    divide = {{ value = scope:owner.monthly_income_total add = {_num(offset)} }}",
        f"    # the AI answers a low province store ({FOOD_URGENCY_WEIGHT}, flat)",
        f"    add = {FOOD_URGENCY_WEIGHT}",
    ]
    if idle_min and idle_veto:
        added = f" NOR = {{ {stands} }}" if lower else ""
        lines += [
            f"    {NO_HANDS_MARKER}: where no subsistence peasants are left the AI adds no farm level (" + ("an upgrade: the next rule)" if tier else "an upgrade is judged above)"),
            f"    if = {{ limit = {{ pp_subsistence_peasants < {_num(idle_min)}{added} }} multiply = 0 subtract = {_num(idle_veto)} }}",
        ]
    if tier > 0 and idle_veto:
        # 2026-12-16 (Jan, after Venice queued model farm levels for 7.6 M jobs with 1.7 M workers): the engine skips its
        # own worker check while a predecessor stands, so an upgrade line could stack levels nobody can work
        lines += [
            "    # no hands for the upgrade: once this tier's places (built and under construction) reach the workers of the",
            "    # whole line plus the subsistence peasants, no further level or upgrade of the tier",
            f"    if = {{ limit = {{ {staffing_value(table.building(crop, tier))} <= 0 }} multiply = 0 subtract = {_num(idle_veto)} }}",
        ]
    lines.append("}")
    return lines


def _increase_cost(crop: Crop, slots: Sequence[tuple[str, Sequence[RenderedMethod]]], context: RenderContext, footprint: str) -> str:
    """The goods-category cost of the building's main good: the producing method with the highest output value, as
    ``goods_categories.building_increase_cost_assignments`` picks it (so the cost test holds by construction)."""
    candidates = []
    for _, methods in slots:
        for method in methods:
            if method.produced is None or method.produced not in context.category_costs or not method.output:
                continue
            value = float(method.output) * float(context.prices.get(method.produced, 0.0))
            candidates.append((value, float(method.output), method.produced, method.name))
    good = max(candidates)[2] if candidates else crop.good
    from prosper_or_perish_constructor.goods_categories import farm_level_cost_text

    factor, footprints = context.farm_cost_factor
    if footprint in footprints:  # [farm_level_cost]: farms repeat their levels cheaper
        return farm_level_cost_text(context.category_costs[good], factor)
    return context.category_costs[good]


def _tier_advance_body(table: CropTable, key: str, tier: int) -> str:
    spec = table.raw["tier_advance"][key]
    lines = []
    if spec.get("icon"):
        lines.append(f"icon = {spec['icon']}")
    lines.append(f"age = {spec['age']}")
    lines.append(f"requires = {spec['requires']}")
    lines.extend(f"unlock_building = {table.building(crop, tier)}" for crop in table.crops)
    staple = float(spec.get("crop_farm_output", 0) or 0)
    if staple:   # farm trade-off: a little more of every crop farm good, wherever it grows
        lines.extend(f"global_{good}_output_modifier = {_num(staple)}" for good in crop_farm_output_goods(table))
    lines.append(f"ai_weight = {{ add = {int(spec.get('ai_weight', 125))} }}")
    return "\n".join(lines)


def crop_farm_output_goods(table: CropTable) -> tuple[str, ...]:
    """The crop farm goods, each once, in chain order: the goods of the tier advances' ``crop_farm_output`` (farming
    advances, so only the crop farms' goods; every one is a staple food and shares the store curve's crop line)."""
    return tuple(dict.fromkeys(crop.good for crop in table.crops))


def _general_advance_body(table: CropTable, crop: Crop, gate: RgoUnlockGate | None) -> str:
    spec = table.unlocks["general"][crop.good]
    lines = [
        f"age = {spec['age']}",
        f"requires = {spec['requires']}",
        # other buildings' methods that come with the crop (the Victualling Yard's maize shipment)
        *(f"unlock_production_method = {method}" for method in spec.get("unlock_production_methods", ())),
        # a card line where nothing else shows (the tooltip entry below shows in the tooltip's header only)
        *([f"global_{crop.good}_output_modifier = {_num(float(spec['output']))}"] if spec.get("output") else []),
        # the farm line asks has_advance in country_potential: an unlock_building would lock out the native lands
        f"pure_tooltip_entry = {table.general_advance(crop)}_tt",
        f"ai_weight = {{ add = {int(table.unlocks.get('ai_weight', 50))} }}",
        "potential = {",
        "    exists = capital",
    ]
    if gate is not None and not gate.empty:
        lines.extend(
            [
                "    NOT = {",
                "        original_capital ?= {",
                "            OR = {",
                *_gate_lines(gate, indent="                "),
                "            }",
                "        }",
                "    }",
            ]
        )
    lines.append("}")
    return "\n".join(lines)


def cultivation_advance_methods(table: CropTable) -> dict[str, list[str]]:
    """Advance -> every cultivation method (across all chains) that names it, in chain order."""
    methods: dict[str, list[str]] = {key: [] for key in table.raw.get("advances", {})}
    for crop in table.crops:
        for tier in TIERS:
            building = table.building(crop, tier)
            for method in crop.tier_methods(tier):
                if method.advance:
                    methods[method.advance].append(f"pp_{building}_{method.key}")
    return methods


def cultivation_advance_tier(table: CropTable, spec: Mapping[str, Any]) -> int:
    """The tier whose wheat blueprint renders a cultivation advance: the tier of the tier advance it requires, else 0."""
    return next((tier for tier in TIERS if tier > 0 and table.tier_advance(tier) == str(spec["requires"])), 0)


def _cultivation_advance_body(table: CropTable, key: str, spec: Mapping[str, Any]) -> str:
    lines = [f"age = {spec['age']}", f"requires = {spec['requires']}"]
    lines.extend(f"unlock_production_method = {method}" for method in cultivation_advance_methods(table)[key])
    lines.append(f"ai_weight = {{ add = {int(spec.get('ai_weight', table.unlocks.get('ai_weight', 50)))} }}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------------------------------------- triggers


def render_triggers(table: CropTable, gates: Mapping[str, RgoUnlockGate]) -> str:
    base = str(table.general.get("location_potential_base", "pp_general_farmable_food_location_potential"))
    lines = [
        "# Prosper or Perish - crop farm location and country gates.",
        "# Generated by `ppc crop-farms --write` from config/crop_farms.toml; do not edit by hand.",
        "",
    ]
    for crop in table.crops:
        lines.append(f"{location_trigger(crop)} = {{")
        lines.append("\tis_ownable = yes")
        if not crop.location_rule_standalone:
            lines.append(f"\t{base} = yes")
        lines.extend(f"\t{line}" if line.strip() else "" for line in crop.location_rule.splitlines())
        lines.append("}")
        lines.append("")
    # staple sites (2026-12-01, Jan): what each upgrade tier adds to the sites of the tier below it
    stages = [crop.sites[tier] for crop in table.crops for tier in TIERS if tier in crop.sites] + site_lines(table)
    for stage in stages:
        lines.append(f"{site_trigger(stage.building)} = {{")
        lines.append("\tis_ownable = yes")
        lines.extend(f"\t{line}" if line.strip() else "" for line in stage.rule.splitlines())
        lines.append("}")
        lines.append("")
    # own farm on farm land ([own_land]): the basic buildings' extra condition
    lines.append(f"{EXCLUSIVE_LAND_TRIGGER} = {{")
    lines.append("\tOR = {")
    lines.extend(f"\t\traw_material = goods:{good}" for good in table.own_land_goods)
    lines.extend(["\t}", "}", ""])
    for good in table.own_land_buildings.values():
        lines.append(f"{land_trigger(good)} = {{")
        lines.extend(["\tOR = {", f"\t\traw_material = goods:{good}", f"\t\t{EXCLUSIVE_LAND_TRIGGER} = no", "\t}", "}", ""])
    for crop in table.crops:
        if not crop.gated:
            continue
        gate = gates.get(crop.good)
        lines.append(f"{native_trigger(crop)} = {{")
        if gate is None or gate.empty:
            lines.append("\talways = no")
        else:
            lines.append("\toriginal_capital ?= {")
            lines.append("\t\tOR = {")
            lines.extend(_gate_lines(gate, indent="\t\t\t"))
            lines.append("\t\t}")
            lines.append("\t}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------------------------------------- write / check


def expected_outputs(repo: Path, project: Path) -> tuple[CropTable, dict[str, dict[str, Any]], str]:
    table = load_crop_table(repo)
    context = load_context(repo, project, table)
    blueprints = {
        table.building(crop, tier): render_blueprint(table, crop, tier, context) for crop in table.crops for tier in TIERS
    }
    return table, blueprints, render_triggers(table, context.gates)


def write(repo: Path, project: Path) -> list[str]:
    """Write the 32 blueprints, the triggers and the manifest; delete the retired blueprints.
    Returns what changed (paths relative to the repo)."""
    table, blueprints, triggers = expected_outputs(repo, project)
    missing = [
        str(ICON_ROOT_RELATIVE / f"{building}.png")
        for building in crop_buildings(table)
        if not (repo / ICON_ROOT_RELATIVE / f"{building}.png").is_file()
    ]
    if missing:
        raise FileNotFoundError("crop farm icons missing (run tools/build_crop_farm_icons.py): " + ", ".join(missing))
    changed: list[str] = []
    for building, data in blueprints.items():
        path = repo / BLUEPRINT_ROOT_RELATIVE / f"{building}.yml"
        text = dump_blueprint(data)
        if not path.is_file() or path.read_bytes() != text.encode("utf-8"):
            path.write_text(text, encoding="utf-8", newline="\n")
            changed.append(str(path.relative_to(repo)))
    for building in RETIRED_BLUEPRINTS:
        path = repo / BLUEPRINT_ROOT_RELATIVE / f"{building}.yml"
        if path.exists():
            path.unlink()
            changed.append(f"{path.relative_to(repo)} (deleted)")
    manifest = repo / MANIFEST_RELATIVE_PATH
    manifest_text = manifest.read_text(encoding="utf-8")
    new_manifest = _updated_manifest(manifest_text, crop_buildings(table))
    if new_manifest != manifest_text:
        manifest.write_text(new_manifest, encoding="utf-8", newline="\n")
        changed.append(str(MANIFEST_RELATIVE_PATH))
    for relative, text in ((TRIGGERS_RELATIVE_PATH, triggers), (STAFFING_RELATIVE_PATH, render_staffing_values(table))):
        path = _mod_root(repo, project) / relative
        data = ("\ufeff" + text).encode("utf-8")
        if not path.is_file() or path.read_bytes() != data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            changed.append(str(path.relative_to(repo)))
    return changed


def check(repo: Path, project: Path) -> list[str]:
    """Differences between the repo and what ``write`` would produce (empty = current)."""
    table, blueprints, triggers = expected_outputs(repo, project)
    problems: list[str] = []
    for building, data in blueprints.items():
        path = repo / BLUEPRINT_ROOT_RELATIVE / f"{building}.yml"
        if not path.is_file():
            problems.append(f"{path.relative_to(repo)}: missing")
            continue
        current = yaml_io.safe_load(path.read_text(encoding="utf-8-sig"))
        expected = yaml_io.safe_load(dump_blueprint(data))
        if current != expected:
            problems.append(f"{path.relative_to(repo)}: stale\n" + _mapping_diff(current, expected))
    for building in RETIRED_BLUEPRINTS:
        path = repo / BLUEPRINT_ROOT_RELATIVE / f"{building}.yml"
        if path.exists():
            problems.append(f"{path.relative_to(repo)}: retired blueprint still present")
    manifest_text = (repo / MANIFEST_RELATIVE_PATH).read_text(encoding="utf-8")
    if _updated_manifest(manifest_text, crop_buildings(table)) != manifest_text:
        problems.append(f"{MANIFEST_RELATIVE_PATH}: crop farm entries missing or retired entries present")
    for relative, text in ((TRIGGERS_RELATIVE_PATH, triggers), (STAFFING_RELATIVE_PATH, render_staffing_values(table))):
        path = _mod_root(repo, project) / relative
        current = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
        if current.replace("\r\n", "\n") != text:
            diff = difflib.unified_diff(current.splitlines(True), text.splitlines(True), "current", "expected")
            problems.append(f"{path.relative_to(repo)}: stale\n" + "".join(list(diff)[:60]))
    return problems


def dump_blueprint(data: Mapping[str, Any]) -> str:
    return yaml.dump(dict(data), Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=10_000)


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data: Any) -> bool:  # noqa: ARG002 - never write anchors
        return True


def _str_presenter(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_presenter)


_MANIFEST_ENTRY_RE = re.compile(r"^  (?P<entry>buildings/[^:]+\.yml):\s*(?P<value>\S+)\s*$")


def _updated_manifest(text: str, buildings: Sequence[str]) -> str:
    """The manifest with the retired blueprints removed and every crop farm enabled (inserted before the first one)."""
    retired = {f"buildings/{key}.yml" for key in RETIRED_BLUEPRINTS}
    wanted = [f"buildings/{key}.yml" for key in buildings]
    present: dict[str, str] = {}
    kept: list[str] = []
    for line in text.splitlines(keepends=True):
        match = _MANIFEST_ENTRY_RE.match(line.rstrip("\r\n"))
        if match and match.group("entry") in retired:
            continue
        if match:
            present[match.group("entry")] = match.group("value")
        kept.append(line)
    if all(present.get(entry) == "true" for entry in wanted):
        return "".join(kept)

    def is_wanted(line: str) -> bool:
        return bool((match := _MANIFEST_ENTRY_RE.match(line.rstrip("\r\n"))) and match.group("entry") in wanted)

    first = next((i for i, line in enumerate(kept) if is_wanted(line)), None)
    if first is None:
        anchor = max((i for i, line in enumerate(kept) if _MANIFEST_ENTRY_RE.match(line.rstrip("\r\n"))), default=len(kept) - 1) + 1
    else:
        anchor = first
    head = [line for line in kept[:anchor] if not is_wanted(line)]
    tail = [line for line in kept[anchor:] if not is_wanted(line)]
    return "".join(head + [f"  {entry}: true\n" for entry in wanted] + tail)


def _mapping_diff(current: Any, expected: Any) -> str:
    lines: list[str] = []

    def walk(a: Any, b: Any, where: str) -> None:
        if len(lines) > 60:
            return
        if isinstance(a, Mapping) and isinstance(b, Mapping):
            for key in dict.fromkeys([*a.keys(), *b.keys()]):
                if key not in a:
                    lines.append(f"  {where}.{key}: missing")
                elif key not in b:
                    lines.append(f"  {where}.{key}: unexpected")
                else:
                    walk(a[key], b[key], f"{where}.{key}")
        elif isinstance(a, str) and isinstance(b, str) and "\n" in a + b and a != b:
            diff = difflib.unified_diff(a.splitlines(), b.splitlines(), "current", "expected", lineterm="", n=1)
            lines.append(f"  {where}:")
            lines.extend(f"    {line}" for line in list(diff)[:40])
        elif a != b:
            lines.append(f"  {where}: {a!r} -> {b!r}")

    walk(current, expected, "")
    return "\n".join(lines)


def _mod_root(repo: Path, project: Path) -> Path:
    raw = tomllib.loads(project.read_text(encoding="utf-8-sig"))
    return repo / str(raw.get("project", {}).get("mod_root", "mod"))


# ---------------------------------------------------------------------------------------------------------- formatting


def _num(value: float | int | str) -> str:
    text = format(Decimal(str(value)).normalize(), "f")
    return "0" if text in {"-0", "0"} else text


def _land_text(value: float) -> str:
    """As ``worldbuilder.buildings._fmt`` writes the land line, so the farm-land patch finds nothing to change."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def _value(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        return _num(value)
    return str(value)
