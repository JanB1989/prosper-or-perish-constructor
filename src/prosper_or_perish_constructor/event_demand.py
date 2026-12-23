"""Temporary demand from events, kept in proportion to the mod's world (2026-12-23, Jan: "you liked spice for like one
and now you want 500 of it when global production is like 12").

Vanilla's events add goods demand to markets for months or decades through the baskets in goods_demand/from_events.txt
(and the DLCs' files). Their amounts fit vanilla's volumes; the mod makes far less of many goods, so the spice trade event
asked for fifty times the world's cloves. This pass writes a copy of every such basket with each amount limited by what
the world makes of the good in the event's time (config/event_demand_reference.csv, from full runs):

- a basket with a fixed amount: all its markets together ask for at most ``fixed_share`` of the world's production;
- a basket that scales with people: they ask at most ``people_share`` times the world's average use per person on top;
- a basket that lowers demand takes at most ``cut_share`` of the same measure.

Amounts below the limit stay vanilla's; no amount is ever raised. ``config/event_demand.csv`` has one row per basket: the
year the event belongs to, the number of markets a fixed basket goes to, the scale a people basket is called with, and an
optional ``share`` that replaces the general one. A basket an event uses without a row is an error, so a game update that
brings a new one is seen.
"""

from __future__ import annotations

import csv
import re
import tomllib
from bisect import bisect_left
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

ROWS = Path("config/event_demand.csv")
REFERENCE = Path("config/event_demand_reference.csv")
SETTINGS = Path("config/event_demand.toml")
OUTPUT = Path("in_game/common/goods_demand/zz_pp_event_demands.txt")
PEOPLE = "people_k"
_KEYS = ("hidden", "category")


@dataclass
class Result:
    baskets: int = 0
    limited: list[tuple[str, str, float, float]] = field(default_factory=list)  # basket, good, vanilla, ours
    problems: list[str] = field(default_factory=list)
    changed: bool = False


def _strip(text: str) -> str:
    return re.sub(r"#[^\n]*", "", text)


def _block(text: str, start: int) -> str:
    depth, i = 1, start
    while depth and i < len(text):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        i += 1
    return text[start:i - 1]


def vanilla_baskets(game: Path) -> dict[str, list[tuple[str, str]]]:
    """Every event basket of the base game and the DLCs: name -> [(key, value)] in file order."""
    out: dict[str, list[tuple[str, str]]] = {}
    files = [game / "in_game/common/goods_demand/from_events.txt", *sorted(game.glob("dlc/*/in_game/common/goods_demand/*.txt"))]
    for path in files:
        text = _strip(path.read_text(encoding="utf-8-sig"))
        for m in re.finditer(r"(?m)^(\w+)\s*=\s*\{", text):
            body = re.findall(r"(\w+)\s*=\s*([-\w.]+)", _block(text, m.end()))
            if dict(body).get("category") == "special_demands":
                out[m.group(1)] = body
    return out


def used_baskets(game: Path, mod_root: Path) -> set[str]:
    """Baskets any script adds to a market (localization and the debug event excluded)."""
    used: set[str] = set()
    for root in (game, mod_root):
        for path in root.rglob("*.txt"):
            rel = path.relative_to(root).as_posix()
            if "in_game/" not in rel or "localization/" in rel or "/debug/" in rel:
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if "add_temporary_demand" not in text:
                continue
            text = _strip(text)
            for m in re.finditer(r"add_temporary_demand\s*=\s*\{", text):
                kind = re.search(r"type\s*=\s*demand:(\w+)", _block(text, m.end()))
                if kind:
                    used.add(kind.group(1))
    return used


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class Reference:
    """World production a month per good and people (thousands) by year; the median of the save and its neighbours, so
    a boom that an event itself made in the run does not become the yardstick."""

    def __init__(self, rows: list[dict[str, str]]) -> None:
        self.years = sorted(int(k) for k in rows[0] if k != "good")
        self.rows = {r["good"]: [float(r[str(y)]) for y in self.years] for r in rows}

    def at(self, good: str, year: int) -> float:
        values = self.rows[good]
        i = min(range(len(self.years)), key=lambda k: abs(self.years[k] - year))
        value = values[i] if good == PEOPLE else median(values[max(0, i - 1):i + 2])
        # a good nobody makes yet (firearms in 1342): the first year it is made
        return value or next((v for v in values[bisect_left(self.years, year):] if v), 0.0)


def plan(rows: list[dict[str, str]], reference: Reference, settings: dict[str, float],
         baskets: dict[str, list[tuple[str, str]]]) -> tuple[dict[str, dict[str, float]], list[str]]:
    out: dict[str, dict[str, float]] = {}
    problems: list[str] = []
    for row in rows:
        name = row["basket"]
        if name not in baskets:
            problems.append(f"{name}: not a vanilla event basket")
            continue
        year, scale, markets = int(row["year"]), float(row["people_scale"] or 0), float(row["markets"] or 1)
        amounts: dict[str, float] = {}
        for good, raw in baskets[name]:
            if good in _KEYS:
                continue
            value = float(raw)
            if good not in reference.rows:
                problems.append(f"{name}: no reference for {good}")
                continue
            made = reference.at(good, year)
            if scale:
                share = float(row["share"] or settings["people_share"]) if value > 0 else settings["cut_share"]
                limit = share * made / reference.at(PEOPLE, year) / scale
            else:
                share = float(row["share"] or settings["fixed_share"]) if value > 0 else settings["cut_share"] * settings["fixed_share"]
                limit = share * made / markets
            limited = min(abs(value), limit)
            amounts[good] = max(round(limited, 5 if limited < 0.1 else 2), 0.00001) * (1 if value > 0 else -1)
        out[name] = amounts
    return out, problems


def render(baskets: dict[str, list[tuple[str, str]]], amounts: dict[str, dict[str, float]]) -> str:
    lines = [
        "# GENERATED by `uv run ppc event-demand apply` (src/prosper_or_perish_constructor/event_demand.py); do not edit.",
        "# The goods events ask for, limited to a share of what the mod's world makes of them (config/event_demand.toml).",
        "",
    ]
    for name in sorted(amounts):
        lines.append(f"TRY_REPLACE:{name} = {{")
        for key, raw in baskets[name]:
            if key in _KEYS:
                lines.append(f"\t{key} = {raw}")
                continue
            ours = amounts[name][key]
            lines.append(f"\t{key} = {ours:.5f}".rstrip("0").rstrip(".") + (f" # {raw}" if ours != float(raw) else ""))
        lines += ["}", ""]
    return "\n".join(lines)


def apply(repo: Path, game: Path, mod_root: Path, *, write: bool = True) -> Result:
    baskets = vanilla_baskets(game)
    rows = _csv(repo / ROWS)
    settings = tomllib.loads((repo / SETTINGS).read_text(encoding="utf-8"))
    amounts, problems = plan(rows, Reference(_csv(repo / REFERENCE)), settings, baskets)
    listed = [r["basket"] for r in rows]
    problems += [f"{n}: two rows" for n in sorted({n for n in listed if listed.count(n) > 1})]
    problems += [f"{n}: used by an event, no row in {ROWS}" for n in sorted((used_baskets(game, mod_root) & set(baskets)) - set(listed))]
    result = Result(baskets=len(amounts), problems=problems)
    for name, ours in amounts.items():
        for good, raw in baskets[name]:
            if good in ours and ours[good] != float(raw):
                result.limited.append((name, good, float(raw), ours[good]))
    text = "\ufeff" + render(baskets, amounts)
    target = mod_root / OUTPUT
    result.changed = not target.is_file() or target.read_text(encoding="utf-8") != text
    if write and result.changed and not problems:
        target.write_text(text, encoding="utf-8", newline="\n")
    return result


def summary(result: Result, action: str = "apply") -> str:
    state = "unchanged" if not result.changed else ("written" if action == "apply" and not result.problems else "OUT OF DATE")
    text = f"Event demand: {result.baskets} baskets, {len(result.limited)} amounts limited, {len(result.problems)} problems; {state}."
    return "\n".join([text, *(f"  {p}" for p in result.problems)])
