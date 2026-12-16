"""Requirements on RGO size, rewritten as requirements on what a location produces (2026-12-16, Jan).

RGOs stay at one worker for the whole game (Zero RGO Output), so vanilla's gates on RGO size (`rgo_workers >= N`,
`is_full_expanded_rgo`, `raw_material_output`) are never or always met. Each gate becomes the vanilla trigger
`goods_output = { goods = goods:<good> value >= T }`: the location's output of the good from every producer. The
thresholds sit below what the AI reached in six full runs of December 2026 (5587f7ce, 589c5242, a3a021fe, 606e3392,
e2d3fcde, f00d1453; Jan: rather undershoot than overshoot); "levels" below means levels of the good's main building
at the output per level of `config/raw_material_output_per_level.csv` (allocated output per level, run 5587f7ce
1400-1700). Effects in the same events that grew or cut RGO size give building levels or a timed location modifier.

The mod's files are vanilla's same-path files with these replacements; `render_*` builds them from vanilla and
`tests/test_rgo_requirements.py` keeps them equal. Rewrite them with `uv run python -m
prosper_or_perish_constructor.rgo_requirements` after a game update changes the vanilla files.
"""

from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from pathlib import Path

PER_LEVEL_CSV = Path("config/raw_material_output_per_level.csv")
TRIGGERS = Path("in_game/common/scripted_triggers/pp_raw_material_output_triggers.txt")

# The traditional economy mission's "Expand Resource Production": the target location makes its raw material at the
# output of this many levels of the main building (vanilla: the RGO fully expanded). Half of the owned rural locations
# of run 5587f7ce did, 1352-1802.
WORKED_LEVELS = 2
# The capital economy mission's "Expand Construction Materials": one location makes lumber, clay, sand or stone at the
# output of this many levels (vanilla: +25 % RGO output in one location). 67-94 % of countries with 10+ locations had
# one, 1352-1802.
CONSTRUCTION_LEVELS = 4
CONSTRUCTION_GOODS = ("lumber", "clay", "sand", "stone")


def goods_output(good: str, value: float) -> str:
    return f"goods_output = {{ goods = goods:{good} value >= {value:g} }}"


@dataclass(frozen=True)
class Rule:
    pattern: str  # regex on vanilla's text
    replacement: str
    count: int = 1


def _gate(good: str, op_value: str, threshold: float, raw_material_line: bool = True) -> Rule:
    """`raw_material = goods:<good>` (if any) and `rgo_workers <op_value>` on the next line -> goods_output."""
    raw = rf"raw_material \??= goods:{good}\n\t+" if raw_material_line else ""
    return Rule(rf"(\t+){raw}rgo_workers {re.escape(op_value)}\n", rf"\g<1>{goods_output(good, threshold)}\n")


def _modifier(name: str, years: int) -> str:
    return f"add_location_modifier = {{ modifier = {name} years = {years} mode = extend }}"


EVENTS: dict[str, tuple[Rule, ...]] = {
    # Schwaz silver mine (1400-1440): vanilla RGO size 6; TIR's Schwaz made 0.29-0.38 silver in 3 of 5 runs (its
    # raw material is fur in 5 of 6 runs: the silver comes from its site, so the raw material check went too).
    # Linz (Muehlviertel textile push, option b): +2 RGO size -> two levels of the raw material building.
    "DHE/flavor_HAB.txt": (
        _gate("silver", ">= 6", 0.15),
        Rule(r"change_max_raw_material_workers = 2\n", "pp_raw_material_building_levels = { LEVELS = 2 }\n"),
    ),
    # Mirbat frankincense (1500-1700): vanilla RGO size 2; Mirbat made 0.33-1.6 in the three runs where it was worked.
    "DHE/flavor_OMA.txt": (
        _gate("incense", ">= 2", 0.15),
        Rule(r"change_max_raw_material_workers = 2\n", "pp_raw_material_building_levels = { LEVELS = 2 }\n"),
    ),
    # Falun's Great Pit collapse (1680-1700): vanilla RGO size > 2; Falun made 3.9-12 copper in every run.
    "DHE/flavor_SWE.txt": (
        _gate("copper", "> 2", 1.0, raw_material_line=False),
        Rule(r"change_max_raw_material_workers = -2\n", _modifier("pp_falun_great_pit_collapse", 25) + "\n"),
    ),
    # End of the Skane herring market: vanilla RGO size 5; Malmo made at least 1.3 fish in every run.
    "DHE/flavor_dan.txt": (_gate("fish", ">= 5", 1.0, raw_material_line=False),),
    # Madeira wine (1530-1630): a Brazilian location with sugar, vanilla RGO size 3; the best Brazilian sugar
    # location made 1.6-16 in 1530-1630 (0.7-3.1 in one run). The El Dorado gold find gives building levels.
    "DHE/flavor_por.txt": (
        _gate("sugar", ">= 3", 0.5),
        Rule(r"change_max_raw_material_workers = 3\n", "pp_raw_material_building_levels = { LEVELS = 3 }\n"),
    ),
    # Colonial cash-crop land returned to the peasants: vanilla RGO size > 2; 75-99 % of owners of American land had
    # a location making 0.3+ sugar, cotton or tobacco after 1500.
    "colonization/conquest_of_paradise.txt": (
        Rule(
            r"(\t+)OR = \{\n\t+raw_material \?= goods:sugar\n\t+raw_material \?= goods:cotton\n"
            r"\t+raw_material \?= goods:tobacco\n(\t+)\}\n\t+rgo_workers > 2\n",
            "\\g<1>OR = {\n"
            + "".join(f"\\g<1>\t{goods_output(g, 0.3)}\n" for g in ("sugar", "cotton", "tobacco"))
            + "\\g<2>}\n",
            count=2,
        ),
        Rule(r"change_max_raw_material_workers = -2 ?\n", _modifier("pp_cash_crop_fields_returned", 20) + "\n"),
    ),
    # Elephants decline (after 1700): vanilla RGO size 2; 96 % of elephant producers' best location made 0.04+.
    "economy/prices.txt": (
        Rule(
            r"(\t+)raw_material = goods:elephants\n\t+rgo_workers >= 2\n",
            rf"\g<1>{goods_output('elephants', 0.04)}\n",
            count=2,
        ),
        Rule(r"change_max_raw_material_workers = -1\n", _modifier("pp_elephant_herds_thinned", 30) + "\n"),
    ),
}

MISSIONS: dict[str, tuple[Rule, ...]] = {
    "generic_capital_economy_mission_pack.txt": (
        Rule(
            r"(\t+)trigger_if = \{\n\t+limit = \{ root = \{ has_variable = mission_task_construction_material_output \} \}\n"
            r"\t+raw_material_output < root\.var:mission_task_construction_material_output\n\t+\}\n"
            r"\t+is_full_expanded_rgo = no\n",
            "\\g<1>NOT = { pp_construction_material_worked = yes }\n",
        ),
        Rule(
            r"(\t+)trigger_if = \{\n\t+limit = \{ has_variable = mission_task_construction_material_output \}\n"
            r"\t+any_owned_location = \{\n(?:.*\n)*?\t+raw_material_output >= root\.var:mission_task_construction_material_output\n"
            r"\t+is_full_expanded_rgo = yes\n\t+\}\n\t+\}\n\t+\}\n\t+trigger_else = \{ always = no \}\n",
            "\\g<1>any_owned_location = { pp_construction_material_worked = yes }\n",
        ),
    ),
    "generic_traditional_economy_mission_pack.txt": (
        Rule(r"(\t+)is_full_expanded_rgo = yes\n(\t+NOT = \{\n\t+any_buildings_in_location)",
             "\\g<1>pp_location_raw_material_worked = yes\n\\g<2>"),
    ),
}

# Constantinople's silk monopoly: vanilla a fully expanded RGO; Constantinople made 0.1+ silk in 67-100 % of the years
# Byzantium held it in five runs. One object replaced (the literacy pass replaces another right of the same file).
TOWN_RIGHT = "constantinopolitan_silk_monopoly_rights"
TOWN_RIGHT_SOURCE = "in_game/common/town_rights/byzantine_greek_roman.txt"
TOWN_RIGHT_FILE = Path("in_game/common/town_rights/pp_rgo_requirement_town_rights.txt")
TOWN_RIGHT_RULES = (Rule(r"(\t+)is_full_expanded_rgo = yes\n", rf"\g<1>{goods_output('silk', 0.15)}\n"),)


GROUPS = {"in_game/events": EVENTS, "in_game/common/missions": MISSIONS}


def apply_rules(text: str, rules: tuple[Rule, ...], where: str) -> str:
    for rule in rules:
        text, n = re.subn(rule.pattern, rule.replacement, text)
        if n != rule.count:
            raise ValueError(f"{where}: {rule.pattern!r} matched {n} times, expected {rule.count}")
    return text


def per_level(repo: Path) -> dict[str, float]:
    with (Path(repo) / PER_LEVEL_CSV).open(newline="") as fh:
        return {row["raw_material"]: float(row["output_per_level"]) for row in csv.DictReader(fh)}


def _floor(value: float) -> float:
    """Round down to two significant digits (an undershoot), at most 5 decimals."""
    digits = 1 - math.floor(math.log10(value))
    return max(math.floor(value * 10**digits) / 10**digits, 0.00001)


def render_triggers(repo: Path) -> str:
    table = per_level(repo)
    lines = [
        "# Generated by prosper_or_perish_constructor/rgo_requirements.py from config/raw_material_output_per_level.csv.",
        "# Requirements that vanilla set on RGO size, as output of the good (RGOs stay at one worker).",
        "",
        f"# location scope: the location makes its raw material at the output of {WORKED_LEVELS} levels of its main building",
        "pp_location_raw_material_worked = {",
    ]
    for i, good in enumerate(sorted(table)):
        key = "trigger_if" if i == 0 else "trigger_else_if"
        lines += [
            f"\t{key} = {{",
            f"\t\tlimit = {{ raw_material ?= goods:{good} }}",
            f"\t\t{goods_output(good, _floor(WORKED_LEVELS * table[good]))}",
            "\t}",
        ]
    lines += ["\ttrigger_else = { always = no }", "}", ""]
    lines += [
        f"# location scope: the location makes lumber, clay, sand or stone at the output of {CONSTRUCTION_LEVELS} levels",
        "pp_construction_material_worked = {",
        "\tOR = {",
        *(f"\t\t{goods_output(g, _floor(CONSTRUCTION_LEVELS * table[g]))}" for g in CONSTRUCTION_GOODS),
        "\t}",
        "}",
        "",
    ]
    return "\n".join(lines)


def render(vanilla_game: Path, folder: str, name: str) -> str:
    rules = GROUPS[folder][name]
    text = (Path(vanilla_game) / folder / name).read_text(encoding="utf-8-sig")
    return apply_rules(text, rules, f"{folder}/{name}")


def render_town_right(vanilla_game: Path) -> str:
    text = (Path(vanilla_game) / TOWN_RIGHT_SOURCE).read_text(encoding="utf-8-sig")
    block = re.search(rf"(?ms)^{TOWN_RIGHT} = \{{.*?^\}}\n", text)
    if block is None:
        raise ValueError(f"{TOWN_RIGHT} not found in {TOWN_RIGHT_SOURCE}")
    body = apply_rules(block[0], TOWN_RIGHT_RULES, TOWN_RIGHT)
    return (
        "# Generated by prosper_or_perish_constructor/rgo_requirements.py: vanilla's right with its RGO size requirement\n"
        "# read as silk output (RGOs stay at one worker).\n\n" + "REPLACE:" + body
    )


def write(repo: Path, vanilla_game: Path, mod_root: Path) -> list[Path]:
    """Rewrite the missions, the town right and the triggers from vanilla; apply the event rules to the mod's event copies
    (they carry other PP edits, so they are patched, not rebuilt)."""
    written: list[Path] = []
    for folder, group in GROUPS.items():
        for name, rules in group.items():
            target = Path(mod_root) / folder / name
            if folder == "in_game/events":
                text = target.read_text(encoding="utf-8-sig")
                if "goods_output = {" in text and "rgo_workers >= 0" not in text:
                    continue
                text = apply_rules(_vanilla_gates(Path(vanilla_game) / folder / name, text), rules, str(target))
            else:
                text = render(vanilla_game, folder, name)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\ufeff" + text, encoding="utf-8")
            written.append(target)
    town_right = Path(mod_root) / TOWN_RIGHT_FILE
    town_right.write_text("\ufeff" + render_town_right(vanilla_game), encoding="utf-8")
    written.append(town_right)
    triggers = Path(mod_root) / TRIGGERS
    triggers.write_text("\ufeff" + render_triggers(repo), encoding="utf-8")
    written.append(triggers)
    return written


def _vanilla_gates(vanilla_file: Path, copy: str) -> str:
    """The mod's event copies had every gate flattened to `rgo_workers >= 0`; put vanilla's numbers back in order so
    the rules (written against vanilla) match."""
    copy = copy.replace("\t\t\t# Prosper or Perish: keep the Schwaz silver mine event reachable under our RGO setup.\n", "")
    gates = re.findall(r"rgo_workers (?:>=|>) \d+", vanilla_file.read_text(encoding="utf-8-sig"))
    it = iter(gates)
    return re.sub(r"rgo_workers >= 0", lambda m: next(it), copy)


if __name__ == "__main__":
    from eu5gameparser.load_order import LoadOrderConfig

    repo = Path.cwd()
    game = LoadOrderConfig.load(repo / "constructor.load_order.toml").vanilla_root / "game"
    for path in write(repo, game, repo / "mod" / "pp"):
        print(path)
