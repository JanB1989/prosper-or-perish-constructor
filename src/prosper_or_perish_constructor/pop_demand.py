"""Pop goods demand from one table (2026-12-08, Jan's demand overhaul): `config/pop_demand.csv`,
`config/pop_demand_regions.csv` and `[pop_demand] pops_pay` in constructor.toml; the cultural layer (religions,
religion groups, cultures, culture groups, clergy, countries) from `config/pop_demand_groups.csv` through
`pop_demand_groups.py` (written by the same `apply`).

What the table owns. A good with mode `set` gets exactly the table's base demand per pop type (`demand_add`), its
wealth gate per pop type (`wealth_impact_threshold`: `threshold_upper` for the pop types with `upper = yes`, nobles,
clergy and burghers, `threshold_lower` for the other five; empty = no gate) and the region factors of the regions file,
whatever vanilla or any other layer of the mod said. A regions row OWNS its good's block of that scope (continent,
sub-continent, region, climate, winter, topography): the written block holds exactly the table's keys of that scope,
and no other line of that scope survives, from vanilla or from a hand-written mod file. A good with mode `keep`, or not in the table, is left exactly as
vanilla and the mod's other files make it (the staple foods). `pops_pay` is the define `NPop.POP_NEEDS_INCOME_SCALE`
(what an estate pays: consumed x price x this). The numbers of the `REPLACE:pop_demand` list are 1 for every `set` good
(measured: the engine does not apply them; the list's membership is what puts a good into the pops' demand lists).

Write form, and why. Every vanilla goods file that defines a `set` good gets a same-name copy in the mod (the same
mechanism and the same writer as the copies without `location_potential`, `worldbuilder/raw_material_placement.py`; a
file of the same relative path replaces vanilla's file, a `REPLACE:` of a good is ignored by the engine). In the copy,
each `set` good's own `demand_add`, `demand_multiply` and `wealth_impact_threshold` statements are removed and ONE
plain `demand_add` block with the final value of all eight pop types (0 written out) and one
`wealth_impact_threshold` block are written instead; each scope the regions file names for the good is written as one
block with exactly the table's keys (the good's own block of that scope is removed). No other file may write those keys
for a `set` good: the hand-written injects (pp_goods_adjustments.txt),
the stockpile prices pass (its per-good `demand_multiply all`) and the peasant pass (`demand_multiply peasants`) skip
`set` goods, and `apply`/`check` report any file that still does. So for a `set` good the engine sees one add per pop
type and no multiply at all.
The engine reading (private notes `pop_goods_demand_141.md`): add (+=) and multiply (*=) on one per-pop-type array,
"applied in file order" is marked [M], i.e. not proven against a later normalisation pass; measured in game
(2026-11-30) only that injected adds add and injected multiplies multiply. A delta written last against the earlier
layers would be right only under the file-order reading for every good with a vanilla multiply (coal `upper` 25 ...),
and `demand_multiply = { all = 0 }` followed by adds would give 0 under an adds-then-multiplies reading. The single
plain add per pop type is right under every reading; the wealth threshold is additive per pop type, and with vanilla's
line removed the written value is the final one. In-game check still worth doing once: the pop needs tooltip of one
noble and one peasant for a `set` good with a vanilla multiply (coal, beer) shows exactly the table's base.

Fixed point. The engine stores every number x 1e5, drops a number with more than five decimals (measured) and
truncates every multiplication to five decimals (population capacity code, notes `population_capacity_143.md`).
`effective()` evaluates the goods files the same way (integer units of 1e-5, in file order), so the seed table
(today's effective values) reproduces today's game exactly where the engine evaluates in file order.
The table: at most five decimals, no negative number; a non-zero value below 0.00001 is an error.
"""

from __future__ import annotations

import csv
import re
import tomllib
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

TABLE = Path("config/pop_demand.csv")
REGIONS = Path("config/pop_demand_regions.csv")
GOODS_DIR = Path("in_game/common/goods")
POP_DEMAND_LIST = Path("in_game/common/goods_demand/pp_new_goods_demands.txt")
DEFINES = Path("loading_screen/common/defines/pp_defines_adjustments.txt")
DEFINE_NAMESPACE = "NPop"
DEFINE_KEY = "POP_NEEDS_INCOME_SCALE"
DEFINE_BEGIN = "\t# >>> pop_demand: what an estate pays for its pops' goods ([pop_demand] pops_pay; generated)"
DEFINE_END = "\t# <<< pop_demand"
VANILLA_DEFINES = Path("loading_screen/common/defines/00_defines.txt")
MAP_DEFINITIONS = Path("in_game/map_data/definitions.txt")
CLIMATES = Path("in_game/common/climates")
TOPOGRAPHY = Path("in_game/common/topography")

POP_TYPES = ("nobles", "clergy", "burghers", "laborers", "soldiers", "peasants", "tribesmen", "slaves")
COLUMNS = ("good", "mode", *POP_TYPES, "threshold_upper", "threshold_lower", "note")
# optional last column: per pop type thresholds that differ from their group's ("burghers=1.5 clergy=0"); the seed needs it
# where vanilla gates one upper class differently (amber, pearls: nobles 1, burghers 1.5)
OVERRIDE_COLUMN = "threshold_by_type"
REGION_COLUMNS = ("good", "scope", "key", "factor")
# optional columns after the four (any subset, this order): kept by the file, ignored by the writer
REGION_OPTIONAL = ("confidence", "note", "source")
SCOPE_KEYS = {
    "continent": "continent_demand_modifier",
    "sub_continent": "sub_continent_demand_modifier",
    "region": "region_demand_modifier",
    "climate": "climate_demand_modifier",
    "winter": "winter_demand_modifier",
    "topography": "topography_demand_modifier",
}
WINTER = ("none", "mild", "normal", "severe")
BASE_KEYS = ("demand_add", "demand_multiply", "wealth_impact_threshold")
MAP_KEYS = ("winter_demand_modifier", "climate_demand_modifier", "topography_demand_modifier",
            "region_demand_modifier", "sub_continent_demand_modifier", "continent_demand_modifier")
LIST_KEYS = ("demand_only_in_region", "demand_only_in_sub_continent", "demand_only_in_continent")
PREFIXES = ("REPLACE_OR_CREATE", "INJECT_OR_CREATE", "TRY_REPLACE", "TRY_INJECT", "REPLACE", "INJECT")
UNIT = 100000
MARK = "# pop demand from config/pop_demand.csv (pop_demand.py, `ppc pop-demand apply`); do not edit"


class PopDemandError(ValueError):
    pass


# ---------------------------------------------------------------------------------------------- numbers
def units(text: str) -> int | None:
    """A script number in units of 1e-5, or None when the engine drops it (more than five decimals) or it is no number."""
    s = str(text).strip().strip('"')
    match = re.fullmatch(r"[+-]?(\d*)(?:\.(\d*))?", s)
    if not match or not (match.group(1) or match.group(2)):
        return None
    if match.group(2) and len(match.group(2)) > 5:
        return None
    return int((Decimal(s) * UNIT).to_integral_value())


def fixed_mul(value: int, factor: int) -> int:
    """The engine's fixed-point multiply: truncated toward zero to five decimals."""
    product = value * factor
    return (abs(product) // UNIT) * (1 if product >= 0 else -1)


def fmt_units(value: int) -> str:
    """Units of 1e-5 as the shortest script number (at most five decimals)."""
    text = format(Decimal(value) / UNIT, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _decimal(text: str, where: str) -> Decimal:
    try:
        value = Decimal(text.strip())
    except InvalidOperation as exc:
        raise PopDemandError(f"{where}: {text!r} is no number") from exc
    if value < 0:
        raise PopDemandError(f"{where}: {text} is negative")
    exponent = value.normalize().as_tuple().exponent
    if isinstance(exponent, int) and exponent < -5:
        raise PopDemandError(f"{where}: {text} has more than five decimals (the game drops it)")
    if value != 0 and value < Decimal("0.00001"):
        raise PopDemandError(f"{where}: {text} is below 0.00001, the game's resolution")
    return value


# ---------------------------------------------------------------------------------------------- script text
_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"|[{}]|[<>!?]?=|[<>]|#[^\n]*|[^\s{}=<>"#]+')


def _tokens(text: str, start: int = 0, end: int | None = None):
    for match in _TOKEN.finditer(text, start, len(text) if end is None else end):
        if not match.group(0).startswith("#"):
            yield match.group(0), match.start(), match.end()


def statements(text: str, start: int = 0, end: int | None = None) -> list[tuple[str | None, int, int, object]]:
    """Depth-0 statements of text[start:end]: (key, start, end, value); value is a token string or (open, close) of a block."""
    toks = list(_tokens(text, start, end))
    out: list[tuple[str | None, int, int, object]] = []
    i = 0
    while i < len(toks):
        tok, a, b = toks[i]
        if tok == "{":
            close = _close(toks, i)
            out.append((None, a, toks[close][2], (b, toks[close][1])))
            i = close + 1
            continue
        if i + 1 < len(toks) and toks[i + 1][0] in ("=", "?=", "<", ">", "<=", ">=", "!="):
            if i + 2 >= len(toks):
                break
            vtok, va, vb = toks[i + 2]
            if vtok == "{":
                close = _close(toks, i + 2)
                out.append((tok, a, toks[close][2], (vb, toks[close][1])))
                i = close + 1
            else:
                out.append((tok, a, vb, vtok.strip('"')))
                i += 3
            continue
        out.append((None, a, b, tok))
        i += 1
    return out


def _close(toks, open_index: int) -> int:
    depth = 0
    for j in range(open_index, len(toks)):
        if toks[j][0] == "{":
            depth += 1
        elif toks[j][0] == "}":
            depth -= 1
            if depth == 0:
                return j
    raise PopDemandError("unbalanced braces")


def _split_prefix(key: str) -> tuple[str, str]:
    for prefix in PREFIXES:
        if key.startswith(prefix + ":"):
            return prefix, key[len(prefix) + 1:]
    return "CREATE", key


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


# ---------------------------------------------------------------------------------------------- load order
def game_root(vanilla_root: Path) -> Path:
    vanilla_root = Path(vanilla_root)
    return vanilla_root / "game" if (vanilla_root / "game" / "in_game").is_dir() else vanilla_root


def _layers(game: Path, mod_root: Path | None) -> list[Path]:
    out = [game]
    dlc = game / "dlc"
    if dlc.is_dir():
        out += [d for d in sorted(dlc.iterdir()) if d.is_dir()]
    if mod_root is not None:
        out.append(Path(mod_root))
    return out


def merged_files(game: Path, mod_root: Path | None, rel: Path, overrides: dict[str, str] | None = None) -> list[tuple[str, str]]:
    """(file name, text) in the game's order: later layers replace same-name files, then sorted by name.
    ``overrides`` replaces the text of named files (the test's "without this pass" view)."""
    files: dict[str, Path] = {}
    for root in _layers(game, mod_root):
        folder = root / rel
        if folder.is_dir():
            for path in folder.glob("*.txt"):
                files[path.name] = path
    out = []
    for name in sorted(files, key=str.lower):
        out.append((name, (overrides or {}).get(name) if name in (overrides or {}) else _read(files[name])))
    return out


def load_objects(files: list[tuple[str, str]]) -> dict[str, list]:
    """name -> its statements after the object prefixes (an inject into a REPLACE-rewritten object is ignored)."""
    objs: dict[str, dict] = {}
    for _, text in files:
        for key, _, _, value in statements(text):
            if key is None or not isinstance(value, tuple):
                continue
            mode, name = _split_prefix(key)
            body = [(k, v, text) for k, _, _, v in statements(text, *value)]
            cur = objs.get(name)
            if mode == "CREATE":
                objs[name] = {"stmts": body, "replaced": False}
            elif mode in ("REPLACE", "TRY_REPLACE", "REPLACE_OR_CREATE"):
                if cur is None and mode != "REPLACE_OR_CREATE":
                    continue
                objs[name] = {"stmts": body, "replaced": True}
            else:
                if cur is None:
                    if mode == "INJECT_OR_CREATE":
                        objs[name] = {"stmts": body, "replaced": False}
                    continue
                if not cur["replaced"]:
                    cur["stmts"] = cur["stmts"] + body
    return {name: o["stmts"] for name, o in objs.items()}


@dataclass
class Demand:
    base: dict[str, int] = field(default_factory=dict)          # pop type -> units of 1e-5
    threshold: dict[str, int] = field(default_factory=dict)     # pop type -> units
    has_threshold: bool = False
    has_demand: bool = False                                    # any demand_add / demand_multiply
    maps: dict[str, dict[str, str]] = field(default_factory=dict)
    lists: dict[str, list[str]] = field(default_factory=dict)
    scalars: dict[str, str] = field(default_factory=dict)


def upper_types(game: Path, mod_root: Path | None) -> dict[str, bool]:
    out = {}
    for name, stmts in load_objects(merged_files(game, mod_root, Path("in_game/common/pop_types"))).items():
        last = [v for k, v, _ in stmts if k == "upper"]
        out[name] = bool(last) and last[-1] == "yes"
    return {t: out.get(t, False) for t in POP_TYPES}


def evaluate(stmts: list, upper: dict[str, bool]) -> Demand:
    d = Demand(base={t: 0 for t in POP_TYPES}, threshold={t: 0 for t in POP_TYPES},
               maps={k: {} for k in MAP_KEYS}, lists={k: [] for k in LIST_KEYS})

    def targets(sub: str) -> list[str]:
        if sub == "all":
            return list(POP_TYPES)
        if sub == "upper":
            return [t for t in POP_TYPES if upper[t]]
        return [sub] if sub in d.base else []

    for key, value, text in stmts:
        if key in BASE_KEYS and isinstance(value, tuple):
            for sub, _, _, v in statements(text, *value):
                x = units(v) if isinstance(v, str) and sub else None
                if x is None:
                    continue
                for t in targets(sub):
                    if key == "demand_add":
                        d.base[t] += x
                    elif key == "demand_multiply":
                        d.base[t] = fixed_mul(d.base[t], x)
                    else:
                        d.threshold[t] += x
                if key == "wealth_impact_threshold":
                    d.has_threshold = True
                else:
                    d.has_demand = True
        elif key in MAP_KEYS and isinstance(value, tuple):
            for sub, _, _, v in statements(text, *value):
                if sub and isinstance(v, str):
                    d.maps[key][sub] = v
        elif key in LIST_KEYS:
            d.lists[key].append(value if isinstance(value, str) else text[value[0]:value[1]].strip())
        elif key and isinstance(value, str):
            d.scalars[key] = value
    return d


def effective(vanilla_root: Path, mod_root: Path | None, overrides: dict[str, str] | None = None) -> dict[str, Demand]:
    """Good -> its pop demand as the engine evaluates the goods folder (vanilla, DLC folders, then the mod)."""
    game = game_root(vanilla_root)
    upper = upper_types(game, mod_root)
    objs = load_objects(merged_files(game, mod_root, GOODS_DIR, overrides))
    return {name: evaluate(stmts, upper) for name, stmts in objs.items()}


def pop_demand_list(vanilla_root: Path, mod_root: Path | None) -> dict[str, str]:
    """The `pop_demand` object's goods and their numbers (as written)."""
    game = game_root(vanilla_root)
    objs = load_objects(merged_files(game, mod_root, Path("in_game/common/goods_demand")))
    return {k: v for k, v, _ in objs.get("pop_demand", []) if k and isinstance(v, str) and units(v) is not None
            and k not in ("category",)}


# ---------------------------------------------------------------------------------------------- the table
@dataclass(frozen=True)
class Row:
    good: str
    mode: str
    values: dict[str, Decimal]
    threshold_upper: Decimal | None
    threshold_lower: Decimal | None
    note: str = ""
    threshold_by_type: tuple[tuple[str, Decimal], ...] = ()

    def base_units(self) -> dict[str, int]:
        return {t: int(self.values[t] * UNIT) for t in POP_TYPES}

    def threshold_units(self, upper: dict[str, bool]) -> dict[str, int]:
        out = {}
        by_type = dict(self.threshold_by_type)
        for t in POP_TYPES:
            value = by_type.get(t, self.threshold_upper if upper[t] else self.threshold_lower)
            out[t] = int(value * UNIT) if value is not None else 0
        return out


@dataclass(frozen=True)
class RegionRow:
    good: str
    scope: str
    key: str
    factor: Decimal


@dataclass(frozen=True)
class Table:
    rows: dict[str, Row]
    regions: tuple[RegionRow, ...]
    pops_pay: Decimal

    @property
    def owned(self) -> dict[str, Row]:
        return {g: r for g, r in self.rows.items() if r.mode == "set"}

    def regions_of(self, good: str) -> dict[str, dict[str, Decimal]]:
        out: dict[str, dict[str, Decimal]] = {}
        for r in self.regions:
            if r.good == good:
                out.setdefault(SCOPE_KEYS[r.scope], {})[r.key] = r.factor
        return out


def owned_goods(repo: Path) -> frozenset[str]:
    """The `set` goods (what the stockpile and peasant passes leave alone); empty without a table."""
    path = Path(repo) / TABLE
    if not path.is_file():
        return frozenset()
    with path.open(encoding="utf-8", newline="") as fh:
        return frozenset(r["good"].strip() for r in csv.DictReader(_rows(fh)) if (r.get("mode") or "").strip() == "set")


def _rows(fh):
    return (line for line in fh if line.strip() and not line.lstrip().startswith("#"))


def load_table(repo: Path, project: Path | None) -> Table:
    """The table, the region factors and (with ``project``) pops_pay; without ``project`` pops_pay is 0."""
    repo = Path(repo)
    rows: dict[str, Row] = {}
    with (repo / TABLE).open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(_rows(fh))
        if tuple(reader.fieldnames or ()) not in (COLUMNS, (*COLUMNS, OVERRIDE_COLUMN)):
            raise PopDemandError(f"{TABLE}: columns must be {','.join(COLUMNS)}[,{OVERRIDE_COLUMN}]")
        for n, raw in enumerate(reader, start=2):
            good = raw["good"].strip()
            where = f"{TABLE} {good or f'row {n}'}"
            mode = raw["mode"].strip()
            if mode not in ("set", "keep"):
                raise PopDemandError(f"{where}: mode must be set or keep, not {mode!r}")
            if good in rows:
                raise PopDemandError(f"{where}: listed twice")
            if mode == "set":
                values = {t: _decimal(raw[t] or "0", f"{where} {t}") for t in POP_TYPES}
                thresholds = [(_decimal(raw[c], f"{where} {c}") if (raw[c] or "").strip() else None)
                              for c in ("threshold_upper", "threshold_lower")]
            else:
                values, thresholds = {t: Decimal(0) for t in POP_TYPES}, [None, None]
            by_type = []
            for item in (raw.get(OVERRIDE_COLUMN) or "").split() if mode == "set" else ():
                pop, _, value = item.partition("=")
                if pop not in POP_TYPES:
                    raise PopDemandError(f"{where} {OVERRIDE_COLUMN}: {pop!r} is no pop type")
                by_type.append((pop, _decimal(value, f"{where} {OVERRIDE_COLUMN} {pop}")))
            rows[good] = Row(good, mode, values, thresholds[0], thresholds[1], (raw.get("note") or "").strip(),
                             tuple(by_type))
    regions: list[RegionRow] = []
    seen = set()
    with (repo / REGIONS).open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(_rows(fh))
        names = tuple(reader.fieldnames or ())
        extra = names[len(REGION_COLUMNS):]
        if names[:len(REGION_COLUMNS)] != REGION_COLUMNS or extra != tuple(c for c in REGION_OPTIONAL if c in extra):
            raise PopDemandError(f"{REGIONS}: columns must be {','.join(REGION_COLUMNS)} and optionally, in this order, "
                                 f"{','.join(REGION_OPTIONAL)}")
        for raw in reader:
            good, scope, key = raw["good"].strip(), raw["scope"].strip(), raw["key"].strip()
            where = f"{REGIONS} {good} {scope} {key}"
            if scope not in SCOPE_KEYS:
                raise PopDemandError(f"{where}: scope must be one of {', '.join(SCOPE_KEYS)}")
            if rows.get(good) is None or rows[good].mode != "set":
                raise PopDemandError(f"{where}: region factors only for a `set` good of {TABLE}")
            if (good, scope, key) in seen:
                raise PopDemandError(f"{where}: listed twice")
            seen.add((good, scope, key))
            regions.append(RegionRow(good, scope, key, _decimal(raw["factor"], where)))
    if project is None:
        return Table(rows, tuple(regions), Decimal(0))
    section = tomllib.loads(Path(project).read_text(encoding="utf-8")).get("pop_demand") or {}
    if "pops_pay" not in section:
        raise PopDemandError("[pop_demand] pops_pay is missing in constructor.toml")
    pops_pay = _decimal(str(section["pops_pay"]), "[pop_demand] pops_pay")
    return Table(rows, tuple(regions), pops_pay)


def geography(vanilla_root: Path, mod_root: Path) -> dict[str, frozenset[str]]:
    """Valid keys per scope: vanilla's continents / sub-continents / regions (map definitions, depth 1-3), the
    climates and topographies of vanilla and the mod, the four winter classes."""
    game = game_root(vanilla_root)
    text = _read(game / MAP_DEFINITIONS)
    levels: dict[int, set[str]] = {1: set(), 2: set(), 3: set()}

    def walk(start: int, end: int, depth: int) -> None:
        for key, _, _, value in statements(text, start, end):
            if key and isinstance(value, tuple) and depth <= 3:
                levels[depth].add(key)
                walk(value[0], value[1], depth + 1)

    walk(0, len(text), 1)
    climates = set(load_objects(merged_files(game, mod_root, CLIMATES)))
    topographies = set(load_objects(merged_files(game, mod_root, TOPOGRAPHY)))
    return {"continent": frozenset(levels[1]), "sub_continent": frozenset(levels[2]), "region": frozenset(levels[3]),
            "climate": frozenset(climates), "winter": frozenset(WINTER), "topography": frozenset(topographies)}


def validate(table: Table, vanilla_root: Path, mod_root: Path) -> list[str]:
    """Hard errors: unknown goods, unknown region keys, a `set` good with demand outside the pop_demand list."""
    problems = []
    goods = effective(vanilla_root, mod_root)
    for good in table.rows:
        if good not in goods:
            problems.append(f"{TABLE}: {good} is no good")
    valid = geography(vanilla_root, mod_root)
    for r in table.regions:
        if r.key not in valid[r.scope]:
            problems.append(f"{REGIONS}: {r.good} {r.scope} key {r.key!r} does not exist in vanilla or the mod")
    listed = pop_demand_list(vanilla_root, mod_root)
    for good, row in table.owned.items():
        if good not in listed and any(v > 0 for v in row.values.values()):
            problems.append(f"{TABLE}: {good} has demand but is not in the pop_demand list ({POP_DEMAND_LIST})")
    return problems


# ---------------------------------------------------------------------------------------------- the goods copies
def _line_span(text: str, start: int, end: int) -> tuple[int, int]:
    """Widen a statement to whole lines when nothing but blanks (and a trailing comment) shares its lines."""
    line_start = text.rfind("\n", 0, start) + 1
    if text[line_start:start].strip():
        return start, end
    line_end = text.find("\n", end)
    line_end = len(text) if line_end < 0 else line_end + 1
    rest = text[end:line_end]
    if rest.strip() and not rest.strip().startswith("#"):
        return line_start, end
    return line_start, line_end


def rewrite_good(text: str, body: tuple[int, int], row: Row, regions: dict[str, dict[str, Decimal]],
                 upper: dict[str, bool], indent: str = "\t") -> str:
    """The good's body (text[body[0]:body[1]]) with its demand lines replaced by the table's: every block of a scope the
    table names for the good is removed and written again with exactly the table's keys (the table owns the scope)."""
    start, end = body
    cuts: list[tuple[int, int]] = []
    for key, a, b, value in statements(text, start, end):
        if key in BASE_KEYS or key in regions:
            cuts.append(_line_span(text, a, b))
    inner = text[start:end]
    for a, b in sorted(cuts, reverse=True):
        inner = inner[:a - start] + inner[b - start:]
    inner = "".join(line for line in inner.splitlines(keepends=True) if line.strip() != MARK)
    lines = [f"{indent}{MARK}", f"{indent}demand_add = {{"]
    lines += [f"{indent}\t{t} = {fmt_units(v)}" for t, v in row.base_units().items()]
    lines.append(f"{indent}}}")
    gates = {t: v for t, v in row.threshold_units(upper).items() if v}
    if gates:
        lines.append(f"{indent}wealth_impact_threshold = {{")
        lines += [f"{indent}\t{t} = {fmt_units(v)}" for t, v in gates.items()]
        lines.append(f"{indent}}}")
    for key, factors in regions.items():
        lines.append(f"{indent}{key} = {{")
        lines += [f"{indent}\t{k} = {fmt_units(int(v * UNIT))}" for k, v in factors.items()]
        lines.append(f"{indent}}}")
    inner = inner.rstrip() + "\n"
    return text[:start] + inner + "\n".join(lines) + "\n" + text[end:]


def rewrite_goods_text(text: str, table: Table, upper: dict[str, bool]) -> tuple[str, list[str]]:
    """A goods file with every `set` good's demand lines from the table; returns (text, goods rewritten)."""
    owned = table.owned
    done: list[str] = []
    for key, a, b, value in sorted(statements(text), key=lambda s: -s[1]):
        if key is None or not isinstance(value, tuple):
            continue
        mode, name = _split_prefix(key)
        if name not in owned:
            continue
        if mode != "CREATE":
            raise PopDemandError(f"goods file: {key} is not a plain definition; the pass rewrites only definitions")
        text = rewrite_good(text, value, owned[name], table.regions_of(name), upper)
        done.append(name)
    return text, sorted(done)


def goods_transform(repo: Path, mod_root: Path, vanilla_root: Path):
    """The transform the goods-copy writer applies (None without a table)."""
    if not (Path(repo) / TABLE).is_file():
        return None
    table = load_table(repo, None)
    upper = upper_types(game_root(vanilla_root), mod_root)
    return lambda text: rewrite_goods_text(text, table, upper)


def other_layers(table: Table, mod_root: Path, generated: set[str]) -> list[str]:
    """Mod goods files (not the generated copies) that still write a `set` good's demand keys or a block of a scope the
    regions table owns for that good (a second block of the scope would add to or override the table's)."""
    problems = []
    folder = Path(mod_root) / GOODS_DIR
    for path in sorted(folder.glob("*.txt")):
        if path.name in generated:
            continue
        text = _read(path)
        for key, _, _, value in statements(text):
            if key is None or not isinstance(value, tuple):
                continue
            _, name = _split_prefix(key)
            if name not in table.owned:
                continue
            owned_regions = table.regions_of(name)
            for k, _, _, _ in statements(text, *value):
                if k in BASE_KEYS or k in owned_regions:
                    problems.append(f"{path.name}: {key} writes {k}, which {TABLE} owns for {name}")
    return problems


# ---------------------------------------------------------------------------------------------- list and define
_LIST_LINE = re.compile(r"^(?P<indent>[ \t]*)(?P<good>[a-z_]+)(?P<eq>\s*=\s*)(?P<value>[0-9.]+)(?P<rest>[^\n]*)$", re.M)


def render_list(text: str, table: Table) -> str:
    """The pop_demand REPLACE with 1 for every `set` good (the number is not applied; membership kept as it is)."""
    head, sep, tail = text.partition("REPLACE:pop_demand")
    if not sep:
        raise PopDemandError(f"{POP_DEMAND_LIST}: no REPLACE:pop_demand")
    close = statements(sep + tail)[0][2] if statements(sep + tail) else len(tail)
    block, after = (sep + tail)[:close], (sep + tail)[close:]

    def one(match: re.Match) -> str:
        if match["good"] not in table.owned or match["value"] == "1":
            return match.group(0)
        return f"{match['indent']}{match['good']}{match['eq']}1"

    return head + _LIST_LINE.sub(one, block) + after


def render_define(text: str, table: Table, vanilla: str) -> str:
    block = [DEFINE_BEGIN, f"\t{DEFINE_KEY} = {fmt_units(int(table.pops_pay * UNIT))} # vanilla {vanilla}", DEFINE_END]
    lines = text.split("\n")
    if DEFINE_BEGIN in lines:
        a, b = lines.index(DEFINE_BEGIN), lines.index(DEFINE_END)
        lines[a:b + 1] = block
    else:
        start = next((i for i, x in enumerate(lines) if re.match(rf"^{DEFINE_NAMESPACE}\s*=\s*\{{", x)), None)
        if start is None:
            raise PopDemandError(f"{DEFINES}: no {DEFINE_NAMESPACE} block")
        depth = 0
        for i in range(start, len(lines)):
            code = lines[i].split("#", 1)[0]
            depth += code.count("{") - code.count("}")
            if depth == 0:
                lines[i:i] = block
                break
    outside = [x for i, x in enumerate(lines) if re.match(rf"^\s*{DEFINE_KEY}\s*=", x)
               and not (lines.index(DEFINE_BEGIN) < i < lines.index(DEFINE_END))]
    if outside:
        raise PopDemandError(f"{DEFINES}: {DEFINE_KEY} is set outside the pass's block")
    return "\n".join(lines)


def vanilla_define(vanilla_root: Path) -> str:
    match = re.search(rf"^\s*{DEFINE_KEY}\s*=\s*([0-9.]+)", _read(game_root(vanilla_root) / VANILLA_DEFINES), re.M)
    if not match:
        raise PopDemandError(f"vanilla defines: no {DEFINE_KEY}")
    return match.group(1)


# ---------------------------------------------------------------------------------------------- apply
@dataclass
class Result:
    owned: int = 0
    kept: int = 0
    regions: int = 0
    rewritten: dict[str, list[str]] = field(default_factory=dict)   # goods file -> goods rewritten
    files_changed: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    groups: int = 0                                                  # rows of config/pop_demand_groups.csv
    group_objects: dict[str, int] = field(default_factory=dict)      # write form -> objects
    countries: int = 0


def _write(path: Path, text: str, write: bool, bom: bool = True) -> bool:
    current = path.read_text(encoding="utf-8-sig") if path.is_file() else None
    if current == text:
        return False
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(("﻿" if bom else "") + text, encoding="utf-8", newline="\n")
    return True


def apply(repo: Path, project: Path, mod_root: Path, vanilla_root: Path, *, write: bool = True,
          literacy: bool = True) -> Result:
    """``literacy``: also run the literacy sources pass first (it writes the religions it replaces whole, and carries
    the groups table's lines into them); finalize runs it just before and passes False."""
    from prosper_or_perish_constructor import pop_demand_groups as pdg
    from prosper_or_perish_constructor.worldbuilder import raw_material_placement as rmp

    repo, mod_root = Path(repo), Path(mod_root)
    table = load_table(repo, project)
    result = Result(owned=len(table.owned), kept=len(table.rows) - len(table.owned), regions=len(table.regions))
    result.problems += validate(table, vanilla_root, mod_root)
    if result.problems:
        return result
    upper = upper_types(game_root(vanilla_root), mod_root)
    copies = rmp.goods_copies(vanilla_root, lambda text: rewrite_goods_text(text, table, upper))
    for name, (text, info) in copies.items():
        if _write(mod_root / GOODS_DIR / name, text, write):
            result.files_changed.append(str(GOODS_DIR / name))
        if info.get("pop_demand"):
            result.rewritten[name] = info["pop_demand"]
    if write:
        result.files_changed += [str(GOODS_DIR / n) for n in rmp.remove_stale_goods_copies(mod_root, vanilla_root, set(copies))]
    missing = sorted(set(table.owned) - {g for goods in result.rewritten.values() for g in goods})
    if missing:
        result.problems.append(f"{TABLE}: no vanilla goods file defines {', '.join(missing)} (the pass rewrites vanilla definitions)")
    result.problems += other_layers(table, mod_root, set(copies))
    list_path = mod_root / POP_DEMAND_LIST
    if _write(list_path, render_list(_read(list_path), table), write):
        result.files_changed.append(str(POP_DEMAND_LIST))
    define_path = mod_root / DEFINES
    if _write(define_path, render_define(_read(define_path), table, vanilla_define(vanilla_root)), write):
        result.files_changed.append(str(DEFINES))
    # the cultural layer
    if literacy:
        from prosper_or_perish_constructor import literacy_sources

        result.files_changed += [str(p) for p in literacy_sources.apply(repo, project, mod_root, vanilla_root,
                                                                       write=write).changed]
    try:
        changed, problems, plan = pdg.apply(repo, mod_root, vanilla_root, set(table.owned), write=write)
    except pdg.PopDemandGroupsError as exc:
        result.problems.append(str(exc))
        return result
    result.files_changed += changed
    result.problems += problems
    result.groups, result.countries = len(plan.rows), len(plan.countries)
    for how in plan.written.values():
        form = "carried by another pass" if how.startswith("carried") else how
        result.group_objects[form] = result.group_objects.get(form, 0) + 1
    if not plan.problems and (write or not changed):
        result.problems += pdg.landed(plan.rows, vanilla_root, mod_root)
    return result


def summary(result: Result, action: str = "apply") -> str:
    n = len(result.files_changed)
    state = (f"{n} files " + ("written" if action != "check" else "OFF (run ppc pop-demand apply)")) if n else "files in step"
    forms = ", ".join(f"{n} {form}" for form, n in sorted(result.group_objects.items())) or "none"
    text = (f"Pop demand: {result.owned} goods set by {TABLE}, {result.kept} kept, {result.regions} region factors; "
            f"{sum(len(g) for g in result.rewritten.values())} goods in {len(result.rewritten)} goods copies; "
            f"{result.groups} group factors (objects: {forms}; {result.countries} national modifiers); {state}")
    if result.problems:
        text += f"; {len(result.problems)} PROBLEMS:\n  " + "\n  ".join(result.problems)
    return text + "."
