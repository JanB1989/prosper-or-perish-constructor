"""Labour thresholds: peasant buildings let their people go when labour gets dear.

2026-12-01, Jan: peasant buildings carry labour sized to a threshold, "so that these things can become unprofitable
and the labour leaves these buildings at certain labour prices ... not all at once"; a market where labour got dear
recovers because its farms fire people.

Every peasant building with a goods output gets one more slot with one method, Hired Hands: it buys labour and is
paid in the floor-pinned dummy good (``offset``). At the neutral labour price the slot nets nothing, so the building's
profit is what it was; every step of the labour price above it costs the building ``labour x step``. The labour per
level is sized so that the median building of its kind (median profit per level, measured in the runs) turns
unprofitable at its group's leave price:

    labour = median profit / (leave price - neutral price)        paid = labour x neutral price

A building with a better profit than the median (good land, high production efficiency) leaves later, a poorer one
earlier, so a market sheds its peasant buildings step by step. A building at a loss lays workers off (the engine's
monthly employment routine; nobody may close a producer); laid-off peasants are idle peasants, who make the common
good labour, and the slot's own labour demand falls with the staffing. Higher farm tiers have higher leave prices.

Why the dummy good pays: both goods start a new game at their default price and fall to their floor at the same
monthly rate, so the slot is neutral through the start of the game.

The slot is never the last one: the AI's profit margin check reads the last method with an output (production_gate).

``[labour_threshold]`` in constructor.toml holds the prices and one row per building (group, median profit). The
finalize step of ``ppc build`` / ``ppc sync`` writes the slot into the block that owns each building in the compiled
mod, between marker lines, and the method texts into one localization file. The slot goes before the building's last
slot, so the game's slot names (``<building>_slot_<n>``, by position) move with it: the same file names the new slot
Hired Hands and gives the last slot the name its position had before; the old line is taken out of the English file
that had it (2026-12-17, Discord: ``cattle_farm_slot_3`` had no name and Hired Hands read "Provisioning").
tests/test_labour_threshold.py checks the compiled mod. Sizing: pp_workspace/labour_study/threshold_model.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import tomllib

from prosper_or_perish_constructor.building_footprint import _INJECT_MODES, _depth_zero_opens, _read, owner_blocks

CONFIG_SECTION = "labour_threshold"
BEGIN, END = "# >>> labour_threshold", "# <<< labour_threshold"
LOC_FILE = Path("main_menu/localization/english/pp_labour_threshold_l_english.yml")
METHOD_NAME = "Hired Hands"
METHOD_DESC = (
    "Day labourers taken on for ploughing, harvest and the heavy work of the year. Where hands are easy to find the "
    "holding hardly notices their wage; where every town bids for them, the wage eats what the holding earns."
)
_MARKED_RE = re.compile(rf"[ \t]*{re.escape(BEGIN)}.*?{re.escape(END)}[^\n]*\n?", re.DOTALL)
_UNIQUE_RE = re.compile(r"unique_production_methods\s*=\s*\{")


@dataclass(frozen=True)
class Building:
    key: str
    group: str
    profit: float  # median profit per level a month in the runs


@dataclass(frozen=True)
class ThresholdConfig:
    good: str
    paid_in: str
    neutral_price: float
    method: str                       # method name suffix: pp_<building>_<method>
    groups: dict[str, float]          # group -> leave price of the median building
    buildings: dict[str, Building]


@dataclass
class ThresholdResult:
    written: list[str] = field(default_factory=list)
    not_in_mod: list[str] = field(default_factory=list)
    files_changed: int = 0
    slot_index: dict[str, int] = field(default_factory=dict)  # building -> position of its Hired Hands slot


def load_config(project: Path) -> ThresholdConfig:
    raw = tomllib.loads(project.read_text(encoding="utf-8-sig")).get(CONFIG_SECTION)
    if not isinstance(raw, dict):
        raise ValueError(f"{project}: [{CONFIG_SECTION}] is missing")
    groups = {str(k): float(v) for k, v in dict(raw.get("groups") or {}).items()}
    neutral = float(raw["neutral_price"])
    buildings: dict[str, Building] = {}
    for key, row in dict(raw.get("buildings") or {}).items():
        group, profit = str(row["group"]), float(row["profit"])
        if group not in groups:
            raise ValueError(f"{project}: {CONFIG_SECTION}.buildings.{key}: group {group!r} is not in [{CONFIG_SECTION}.groups]")
        if profit <= 0:
            raise ValueError(f"{project}: {CONFIG_SECTION}.buildings.{key}: profit must be above 0")
        buildings[str(key)] = Building(str(key), group, profit)
    for group, leave in groups.items():
        if leave <= neutral:
            raise ValueError(f"{project}: {CONFIG_SECTION}.groups.{group} must be above neutral_price {neutral}")
    return ThresholdConfig(
        good=str(raw["good"]), paid_in=str(raw["paid_in"]), neutral_price=neutral, method=str(raw.get("method", "hired_hands")),
        groups=groups, buildings=buildings,
    )


def method_name(config: ThresholdConfig, building: str) -> str:
    return f"pp_{building}_{config.method}"


def amounts(config: ThresholdConfig, building: Building) -> tuple[float, float]:
    """(labour per level, dummy good paid per level), three decimals."""
    labour = round(building.profit / (config.groups[building.group] - config.neutral_price), 3)
    return labour, round(labour * config.neutral_price, 3)


def leave_price(config: ThresholdConfig, building: Building, profit: float | None = None) -> float:
    """Labour price at which a building with this profit per level (default: the configured median) breaks even,
    with the dummy good at 1 gold."""
    labour, paid = amounts(config, building)
    return (paid + (building.profit if profit is None else profit)) / labour


def slot_text(config: ThresholdConfig, building: Building, indent: str) -> str:
    labour, paid = amounts(config, building)
    inner = indent + "    "
    lines = [
        f"{indent}{BEGIN}",
        f"{indent}unique_production_methods = {{",
        f"{inner}{method_name(config, building.key)} = {{",
        f"{inner}    icon_type = goods",
        f"{inner}    icon = {config.good}",
        f"{inner}    {config.good} = {labour:g}",
        f"{inner}    produced = {config.paid_in}",
        f"{inner}    output = {paid:g}",
        f"{inner}    category = building_maintenance",
        f"{inner}}}",
        f"{indent}}}",
        f"{indent}{END}",
    ]
    return "\n".join(lines) + "\n"


def top_level_slots(body: str) -> list[int]:
    """Start index of every top-level ``unique_production_methods`` block of a building body."""
    tops = _depth_zero_opens(body)
    return [m.start() for m in _UNIQUE_RE.finditer(body) if m.end() - 1 in tops]


def with_slot(body: str, config: ThresholdConfig, building: Building) -> str:
    """The building body with the marked slot written before its last production slot (the AI's gate)."""
    body = _MARKED_RE.sub("", body)
    slots = top_level_slots(body)
    if not slots:
        raise ValueError(f"labour threshold: {building.key} has no unique_production_methods block of its own")
    line_start = body.rfind("\n", 0, slots[-1]) + 1
    indent = body[line_start: slots[-1]]
    indent = indent if not indent.strip() else ""
    return body[:line_start] + slot_text(config, building, indent) + body[line_start:]


def apply(repo: Path, mod_root: Path, project: Path, vanilla_root: Path) -> ThresholdResult:
    config = load_config(project)
    owners = owner_blocks(mod_root, vanilla_root)
    result = ThresholdResult()
    edits: dict[Path, list[tuple[object, Building]]] = {}
    for key, building in sorted(config.buildings.items()):
        block = owners.get(key)
        if block is None:
            result.not_in_mod.append(key)
            continue
        edits.setdefault(block.path, []).append((block, building))
        result.written.append(key)
    for path, items in edits.items():
        original = _read(path)
        text = original
        for block, building in sorted(items, key=lambda item: -item[0].open):
            body = text[block.open + 1: block.close]
            if block.mode not in _INJECT_MODES:  # an INJECT's slots follow vanilla's: their positions are not known here
                result.slot_index[building.key] = len(top_level_slots(_MARKED_RE.sub("", body))) - 1
            text = text[: block.open + 1] + with_slot(body, config, building) + text[block.close:]
        if text != original:
            path.write_text(text, encoding="utf-8-sig", newline="\n")
            result.files_changed += 1
    write_localization(mod_root, config, result.written, slot_labels(mod_root, vanilla_root, result.slot_index))
    return result


_LOC_LINE = r"^[ \t]*{key}:(?P<rest>[^\n]*)\n?"


def _english_files(root: Path) -> list[Path]:
    folder = root / "main_menu/localization/english"
    return sorted(folder.rglob("*.yml")) if folder.is_dir() else []


def slot_labels(mod_root: Path, vanilla_root: Path, slot_index: dict[str, int]) -> dict[str, str]:
    """Slot name lines (key -> the text after ``key:``) for the positions the Hired Hands slot moved: the new slot is
    Hired Hands, the slot after it (the old last one) takes the name its position had. That name is taken out of the
    mod's English file that had it (a blueprint render block or a hand-written file; else this file's own line from
    the last build, the line loc_replace moved, or vanilla's text)."""
    if not slot_index:
        return {}
    own = mod_root / LOC_FILE
    replaced = mod_root / "main_menu/localization/replace/english/pp_vanilla_overrides_l_english.yml"
    found: dict[str, str] = {}
    wanted = {f"{b}_slot_{k}": f"{b}_slot_{k + 1}" for b, k in slot_index.items()}
    for path in _english_files(mod_root):
        if path == own:
            continue
        text = _read(path)
        new = text
        for old in wanted:
            pattern = re.compile(_LOC_LINE.format(key=re.escape(old)), re.MULTILINE)
            m = pattern.search(new)
            if m:
                found[old] = m.group("rest").rstrip()
                new = pattern.sub("", new)
        if new != text:
            path.write_text(new, encoding="utf-8-sig", newline="\n")

    def lookup(path: Path, key: str) -> str | None:
        if not path.is_file():
            return None
        m = re.search(_LOC_LINE.format(key=re.escape(key)), _read(path), re.MULTILINE)
        return m.group("rest").rstrip() if m else None

    vanilla_text = "\n".join(_read(p) for p in _english_files(vanilla_root) + _english_files(vanilla_root / "game"))
    labels: dict[str, str] = {}
    for old, new in sorted(wanted.items()):
        rest = found.get(old) or lookup(own, new) or lookup(replaced, new)
        if rest is None:
            m = re.search(_LOC_LINE.format(key=re.escape(old)), vanilla_text, re.MULTILINE)
            rest = m.group("rest").rstrip() if m else None
        labels[old] = f' "{METHOD_NAME}"'
        if rest:
            labels[new] = rest
    return labels


def write_localization(mod_root: Path, config: ThresholdConfig, buildings: list[str], slots: dict[str, str] | None = None) -> None:
    lines = ["l_english:"]
    for key in sorted(buildings):
        name = method_name(config, key)
        lines.append(f' {name}: "{METHOD_NAME}"')
        lines.append(f' {name}_desc: "{METHOD_DESC}"')
    for key, rest in sorted((slots or {}).items()):
        lines.append(f" {key}:{rest}")
    path = mod_root / LOC_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(lines) + "\n"
    if not path.is_file() or _read(path) != text:
        path.write_text(text, encoding="utf-8-sig", newline="\n")


def peasant_producers(mod_root: Path, vanilla_root: Path, good: str) -> list[str]:
    """Buildings the mod owns that employ peasants and make goods, without the makers of labour itself."""
    out: list[str] = []
    for key, block in sorted(owner_blocks(mod_root, vanilla_root).items()):
        body = _MARKED_RE.sub("", _read(block.path)[block.open + 1: block.close])
        if not re.search(r"^\s*pop_type\s*=\s*peasants\b", body, re.MULTILINE):
            continue
        produced = set(re.findall(r"\bproduced\s*=\s*(\w+)", body))
        if produced and good not in produced:
            out.append(key)
    return out


def check(repo: Path, mod_root: Path, project: Path, vanilla_root: Path) -> list[str]:
    """Problems: a peasant producer without a row, a row whose slot is not in the compiled mod or is its last slot."""
    config = load_config(project)
    problems: list[str] = []
    owners = owner_blocks(mod_root, vanilla_root)
    for key in peasant_producers(mod_root, vanilla_root, config.good):
        if key not in config.buildings:
            problems.append(f"{key}: employs peasants and makes goods, but has no row in [{CONFIG_SECTION}.buildings]")
    for key, building in sorted(config.buildings.items()):
        block = owners.get(key)
        if block is None:
            continue
        body = _read(block.path)[block.open + 1: block.close]
        name = method_name(config, key)
        slots = top_level_slots(body)
        holder = [start for start in slots if re.match(r"unique_production_methods\s*=\s*\{\s*" + re.escape(name) + r"\b", body[start:])]
        if not holder:
            problems.append(f"{key}: the {name} slot is not written (run ppc build)")
        elif holder[0] == slots[-1]:
            problems.append(f"{key}: the {name} slot is the last slot, the AI's profit gate would read it")
    return problems
