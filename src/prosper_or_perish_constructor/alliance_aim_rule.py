"""Alliance aim rule (2026-11-28, Jan): a dominant realm does not ally the far weaker holder of the land it aims at.

Why: in run 2ae8dd7a Muscovy, 4-10 times stronger, stayed allied 1621-1763 with Bryansk, whose union junior Yaroslavl
held Tver, one of the three cities Russia needs; an ally is never a conquest target, so Russia never formed. Jan: "an
imperial power would not just allow this minor country to exist there ... it was just dominated", and, worried about
historic partnerships, the rule holds only for a realm "already dominant in the region and not just some OPM".

The rule, one for AI and player, checked both ways: a country cannot ally or guarantee another when it holds an
explicit conquest aim (a positive conquest area preference that lists areas or regions; the generic home-region
preference lists none, so it is out by construction) on land that the other country, its union partners or its direct
subjects own, AND it has at least three times their combined locations, AND it already owns at least a third of the
ownable locations of the aimed area or region that holds that land. Standing alliances and guarantees end when it
becomes true (``will_expire_trigger``), without turning into a guarantee or an alliance.

Generated here: ``scripted_triggers/pp_alliance_aim_land_triggers.txt`` (one branch per aim, read from vanilla's and
the mod's area preference files). Hand-written: ``scripted_triggers/pp_alliance_aim_rule_triggers.txt`` (the size test
and the two directions), ``script_values/pp_alliance_aim_rule_values.txt``, the REPLACE copies of ``alliance_can_exist``
(``scripted_triggers/pp_alliance_can_exist.txt``) and of the ``alliance`` and ``guarantee`` relations
(``scripted_relations/pp_alliance_aim_rule_relations.txt``), text ``pp_alliance_aim_rule_l_english.yml``.
``tests/test_alliance_aim_rule.py`` fails when the generated file is stale (a new or changed aim in vanilla or the mod).
Rewrite it with ``uv run python -m prosper_or_perish_constructor.alliance_aim_rule``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from eu5gameparser.clausewitz.parser import parse_file
from eu5gameparser.clausewitz.syntax import CList

from prosper_or_perish_constructor.update_audit import _entry_mode

PREFERENCES = Path("in_game/common/area_preferences")
OUTPUT = Path("in_game/common/scripted_triggers/pp_alliance_aim_land_triggers.txt")
TRIGGER = "pp_alliance_aim_land_dominated"
SHARE = "0.333"


@dataclass(frozen=True)
class Aim:
    name: str
    modifier: float
    areas: tuple[str, ...]
    regions: tuple[str, ...]


def _files(game_root: Path, mod_root: Path) -> list[Path]:
    """Vanilla, then each DLC, then the mod: a later definition of the same key wins (same-path mod files replace)."""
    roots = [game_root]
    dlc = game_root / "dlc"
    if dlc.is_dir():
        roots += sorted(path for path in dlc.iterdir() if path.is_dir())
    mod_files = {path.name: path for path in sorted((mod_root / PREFERENCES).glob("*.txt"))}
    files = [path for root in roots for path in sorted((root / PREFERENCES).glob("*.txt")) if path.name not in mod_files]
    return files + list(mod_files.values())


def _number(value: object) -> float:
    try:
        return float(str(value))
    except ValueError:
        return 0.0


def explicit_aims(game_root: Path, mod_root: Path) -> list[Aim]:
    """Positive conquest preferences that list areas or regions, by name."""
    found: dict[str, Aim | None] = {}
    for path in _files(game_root, mod_root):
        for entry in parse_file(path).entries:
            _, key = _entry_mode(entry.key)
            body = entry.value
            if not isinstance(body, CList):
                continue
            if str(body.first("preference_type")) != "conquest":
                found[key] = None
                continue
            areas = tuple(str(e.value) for e in body.entries if e.key == "area")
            regions = tuple(str(e.value) for e in body.entries if e.key == "region")
            modifier = _number(body.first("modifier"))
            found[key] = Aim(key, modifier, areas, regions) if modifier > 0 and (areas or regions) else None
    return sorted((aim for aim in found.values() if aim is not None), key=lambda aim: aim.name)


def _unit(kind: str, name: str) -> str:
    # The target side's land in the unit first (small: at most a third of the holder), then the holder's share.
    return (
        f"\t\t\t\tAND = {{\n"
        f"\t\t\t\t\tpp_alliance_aim_side_owns_in_{kind} = {{ target = $target$ {kind} = {name} }}\n"
        f"\t\t\t\t\t{kind}:{name} = {{ any_ownable_location_in_{kind} = {{ owner ?= $holder$ percent >= {SHARE} }} }}\n"
        f"\t\t\t\t}}\n"
    )


def trigger_text(aims: list[Aim]) -> str:
    lines = [
        "# PP: written by `uv run python -m prosper_or_perish_constructor.alliance_aim_rule` (alliance_aim_rule.py); do not edit.",
        "# Alliance aim rule: true when $holder$ holds an explicit conquest aim on land of $target$, its union partners or",
        "# its direct subjects, and $holder$ owns at least a third of the ownable locations of the aimed area or region",
        "# that holds that land. The size test is in pp_alliance_aim_rule_triggers.txt and runs first.",
        f"{TRIGGER} = {{",
        "\tOR = {",
    ]
    for aim in aims:
        lines.append(f"\t\tAND = {{ # {aim.name}, modifier {aim.modifier:g}")
        lines.append(f"\t\t\t$holder$ = {{ has_area_preference = {aim.name} }}")
        lines.append("\t\t\tOR = {")
        body = "".join(_unit("area", area) for area in aim.areas) + "".join(_unit("region", region) for region in aim.regions)
        lines.append(body.rstrip("\n"))
        lines.append("\t\t\t}")
        lines.append("\t\t}")
    lines += ["\t}", "}", ""]
    return "\n".join(lines)


def game_root() -> Path:
    from eu5gameparser.load_order import LoadOrderConfig

    repo = Path(__file__).resolve().parents[2]
    return LoadOrderConfig.load(repo / "constructor.load_order.toml").vanilla_root / "game"


def write(mod_root: Path, game: Path) -> Path:
    path = mod_root / OUTPUT
    path.write_text(trigger_text(explicit_aims(game, mod_root)), encoding="utf-8-sig")
    return path


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[2]
    print(write(repo / "mod" / "pp", game_root()))
