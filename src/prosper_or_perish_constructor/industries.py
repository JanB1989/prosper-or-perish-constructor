"""Promote Industry from one table (2026-12-08, Jan's demand overhaul): `config/industries.csv` owns the industry
types (`in_game/common/industry_types`).

What the engine does with an industry type (vanilla `industry_types/readme.txt`, private notes, measured in run
4d1153be; pp_workspace/demand_overhaul/industry/mechanics.txt): per good of its `goods` list it generates
`local_<good>_output_modifier = output` for the locations of the granted area the granting country owns, and
`global_<good>_pop_demand = pop_demand` on the granting country. A country may hold the same industry in several areas,
and the country line stacks per grant (+pop_demand per grant per good). `location_modifier` / `country_modifier`
blocks are "still honored" for bespoke lines (readme); none of vanilla's uses them.

Write form, and why: vanilla has one file, `01_industries.txt`; the mod writes a file of the same relative path, which
replaces vanilla's file wholesale (the safe form this mod uses for vanilla files: the goods copies, the institutions,
the disasters). That is the only form that can take vanilla's `luxury` and `beverages` away (a REPLACE cannot remove
an object), and it makes the table the single source: an industry not in the table does not exist.

Per industry the file carries: `color`, `potential = { num_locations > 0 }` (vanilla's), `allow` with
`NOT = { has_industry_promotion = industry_type:<self> }` when `once_per_country` (so the grants cannot stack the
country-wide demand line; root = country, readme), the one gate rule (2026-12-08, Jan): in `allow`, the country holds the
industry's `advance` OR one of the industry's goods is produced in a market present in the country (an industry without
goods: the advance alone); the picker greys the industry out with the failed condition as the reason, nothing is hidden),
`goods`, numeric `output` and `pop_demand` (no goods list and no
numbers for an industry without goods), and the optional blocks. Its name and description are the localization keys
`<industry>` and `<industry>_desc` (vanilla's pattern, `game_industry_type_struct: "$KEY_LOC$"`): keys vanilla defines
go to `localization/replace/english`, new keys to `localization/english`. The Industry Promotion concept's description
is overridden there too (one area per industry, other effects, industries without goods).

`tests/industries_vanilla_pins.csv` holds a hash of each vanilla file this pass replaces or reads for its text
(`ppc industries pin`); a test fails when a game update changes one.
"""

from __future__ import annotations

import csv
import hashlib
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from prosper_or_perish_constructor import pop_demand as pd

TABLE = Path("config/industries.csv")
COLUMNS = ("industry", "goods", "output", "pop_demand", "once_per_country", "location_modifier", "country_modifier",
           "advance", "name", "description", "note", "color")
# The gate (2026-12-08, Jan: one simple rule for every industry): it can be promoted when the country holds `advance` OR
# one of the industry's goods is produced in a market present in the country. Written whole in `allow`, so the picker
# greys the industry out and names the reason; `potential` stays vanilla's. An industry without goods: the advance alone.
# An advance of the first age may be any (the starting technology ladder hands them out by group); from the second age
# on it must hang under an institution (AGENTS.md "No Economy in the Free Trees").
FIRST_AGE = "age_1_traditions"
INDUSTRY_FILE = Path("in_game/common/industry_types/01_industries.txt")
VANILLA_README = Path("in_game/common/industry_types/readme.txt")
VANILLA_LOC = Path("main_menu/localization/english/industry_types_l_english.yml")
LOC_NEW = Path("main_menu/localization/english/pp_industries_l_english.yml")
LOC_REPLACE = Path("main_menu/localization/replace/english/pp_industries_l_english.yml")
MODIFIER_TYPES = Path("main_menu/common/modifier_type_definitions")
PINS_PATH = Path("tests") / "industries_vanilla_pins.csv"
CONCEPT_KEY = "game_concept_industry_promotion_desc"
CONCEPT_DESC = (
    "An Industry Promotion dedicates one [area|e] to a branch of industry. Most industries cover a set of [goods|e]: "
    "promoting one raises the [output|e] of those [goods] in that [area], and raises the demand your [pops|e] have for "
    "them across your whole [country|e]. Each industry can be promoted in only one [area] of a country at a time. Some "
    "industries also improve their [area] or the [country] in other ways, and a few cover no [goods] at all and improve "
    "the land and farming of their [area] instead. Each industry opens with an [advance] of its own, or earlier where "
    "one of its [goods] is produced in one of your [markets|e].\\n\\n"
    "Promoting industry requires the [advance_icon][ShowAdvanceName('industry_promotion_advance')] [advance|e]. How "
    "many industries you can promote at once is set by $MODIFIER_TYPE_NAME_possible_industry_promotions$, which grows "
    "with your [country] rank, your [government_reforms|e], and later [advances]. A promotion can be revoked at any "
    "time to free its slot."
)
# Lines no industry may carry: a merchant capacity line on a static modifier once crashed the AI's valuation
# (AGENTS.md "Raw-material trade"); an industry's modifiers are valued by the same code.
FORBIDDEN = {"local_merchant_capacity": "merchant capacity crashed the AI valuation on a static modifier",
             "global_merchant_capacity": "merchant capacity crashed the AI valuation on a static modifier",
             "merchant_capacity": "merchant capacity crashed the AI valuation on a static modifier"}
LOCATION_CATEGORIES = {"location", "all"}
COUNTRY_CATEGORIES = {"country", "all"}
_KEY = re.compile(r"[a-z][a-z0-9_]*")
HEADER = ("# GENERATED by `uv run ppc industries apply` from config/industries.csv (src/prosper_or_perish_constructor/"
          "industries.py); do not edit.\n# Replaces vanilla's file of the same name: the industries below are all there "
          "are. Format: vanilla's readme.txt in this folder.\n")
LOC_HEADER = " # GENERATED by `uv run ppc industries apply` from config/industries.csv (industries.py); do not edit.\n"


class IndustriesError(ValueError):
    pass


@dataclass(frozen=True)
class Industry:
    key: str
    goods: tuple[str, ...]
    output: Decimal | None
    pop_demand: Decimal | None
    once_per_country: bool
    location_modifier: tuple[tuple[str, str], ...]
    country_modifier: tuple[tuple[str, str], ...]
    name: str
    description: str
    color: tuple[str, str, str]
    note: str = ""
    advance: str = ""


# ---------------------------------------------------------------------------------------------- the table
def _number(text: str, where: str, *, negative: bool = False) -> Decimal:
    try:
        value = Decimal(text.strip())
    except InvalidOperation as exc:
        raise IndustriesError(f"{where}: {text!r} is no number") from exc
    if value < 0 and not negative:
        raise IndustriesError(f"{where}: {text} is negative")
    exponent = value.normalize().as_tuple().exponent
    if isinstance(exponent, int) and exponent < -5:
        raise IndustriesError(f"{where}: {text} has more than five decimals (the game drops it)")
    return value


def _modifiers(text: str, where: str) -> tuple[tuple[str, str], ...]:
    out: list[tuple[str, str]] = []
    for part in (text or "").split(";"):
        if not part.strip():
            continue
        key, eq, value = part.partition("=")
        key = key.strip()
        if not eq or not _KEY.fullmatch(key):
            raise IndustriesError(f"{where}: {part.strip()!r} is not `key = value`")
        if key in (k for k, _ in out):
            raise IndustriesError(f"{where}: {key} listed twice")
        out.append((key, pd.fmt_units(int(_number(value, f"{where} {key}", negative=True) * pd.UNIT))))
    return tuple(out)


def load_table(repo: Path) -> tuple[Industry, ...]:
    """The table, checked for form (goods, keys and loc against the game: ``validate``)."""
    path = Path(repo) / TABLE
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(line for line in fh if line.strip() and not line.lstrip().startswith("#"))
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise IndustriesError(f"{TABLE}: columns must be {','.join(COLUMNS)}")
        rows = list(reader)
    out: list[Industry] = []
    seen_keys: set[str] = set()
    seen_names: set[str] = set()
    seen_colors: set[tuple[str, str, str]] = set()
    seen_goods: dict[str, str] = {}
    for n, raw in enumerate(rows, start=2):
        key = (raw["industry"] or "").strip()
        where = f"{TABLE} {key or f'row {n}'}"
        if not _KEY.fullmatch(key):
            raise IndustriesError(f"{where}: industry must be a lower-case key")
        if key in seen_keys:
            raise IndustriesError(f"{where}: listed twice")
        seen_keys.add(key)
        goods = tuple((raw["goods"] or "").split())
        for good in goods:
            if good in seen_goods:
                raise IndustriesError(f"{where}: {good} is in {seen_goods[good]} already (a good belongs to one industry)")
            seen_goods[good] = key
        output = (raw["output"] or "").strip()
        demand = (raw["pop_demand"] or "").strip()
        if goods:
            if not output or not demand:
                raise IndustriesError(f"{where}: an industry with goods needs output and pop_demand")
            out_value, demand_value = _number(output, f"{where} output"), _number(demand, f"{where} pop_demand")
        else:
            if output or demand:
                raise IndustriesError(f"{where}: output and pop_demand need a goods list")
            out_value = demand_value = None
        once = (raw["once_per_country"] or "").strip()
        if once not in ("yes", "no"):
            raise IndustriesError(f"{where}: once_per_country must be yes or no")
        location = _modifiers(raw["location_modifier"], f"{where} location_modifier")
        country = _modifiers(raw["country_modifier"], f"{where} country_modifier")
        if not goods and not location and not country:
            raise IndustriesError(f"{where}: an industry without goods needs a location or country modifier")
        for k, _ in (*location, *country):
            if k in FORBIDDEN:
                raise IndustriesError(f"{where}: {k} is not allowed ({FORBIDDEN[k]})")
        name, desc = (raw["name"] or "").strip(), (raw["description"] or "").strip()
        for label, text in (("name", name), ("description", desc)):
            if not text:
                raise IndustriesError(f"{where}: {label} is empty")
            if '"' in text or re.search(r"\d", text) or not text.isascii():
                raise IndustriesError(f"{where}: {label} must be plain ASCII text without numbers or double quotes")
        if name.lower() in seen_names:
            raise IndustriesError(f"{where}: name {name!r} is used twice")
        seen_names.add(name.lower())
        color = tuple((raw["color"] or "").split())
        if len(color) != 3 or any(not (0 <= _number(c, f"{where} color") <= 1) for c in color):
            raise IndustriesError(f"{where}: color must be three hsv numbers between 0 and 1")
        if color in seen_colors:
            raise IndustriesError(f"{where}: color {' '.join(color)} is used twice")
        seen_colors.add(color)
        advance = (raw["advance"] or "").strip()
        if not _KEY.fullmatch(advance):
            raise IndustriesError(f"{where}: advance must be an advance key (every industry has one)")
        out.append(Industry(key, goods, out_value, demand_value, once == "yes", location, country, name, desc,
                            color, (raw["note"] or "").strip(), advance))
    return tuple(out)


# ---------------------------------------------------------------------------------------------- the game
def modifier_categories(game: Path, mod_root: Path | None) -> dict[str, str]:
    """Modifier type -> its category (vanilla, DLC folders, the mod)."""
    out: dict[str, str] = {}
    for _, text in pd.merged_files(game, mod_root, MODIFIER_TYPES):
        for key, _, _, value in pd.statements(text):
            if key is None or not isinstance(value, tuple):
                continue
            category = "all"
            for k, _, _, v in pd.statements(text, *value):
                if k == "game_data" and isinstance(v, tuple):
                    for k2, _, _, v2 in pd.statements(text, *v):
                        if k2 == "category" and isinstance(v2, str):
                            category = v2
            out[pd._split_prefix(key)[1]] = category
    return out


def vanilla_industries(game: Path) -> dict[str, tuple[str, ...]]:
    """Vanilla's industry types and their goods."""
    text = pd._read(Path(game) / INDUSTRY_FILE)
    out = {}
    for key, _, _, value in pd.statements(text):
        if key and isinstance(value, tuple):
            goods: tuple[str, ...] = ()
            for k, _, _, v in pd.statements(text, *value):
                if k == "goods" and isinstance(v, tuple):
                    goods = tuple(tok for k2, _, _, tok in pd.statements(text, *v) if k2 is None and isinstance(tok, str))
            out[key] = goods
    return out


def validate(industries: tuple[Industry, ...], vanilla_root: Path, mod_root: Path) -> list[str]:
    """Problems against the game: unknown goods and modifier keys, a modifier in the wrong category, an industry key
    that is another vanilla text key, a vanilla industry good left in no industry."""
    from prosper_or_perish_constructor import loc_replace

    game = pd.game_root(vanilla_root)
    problems: list[str] = []
    goods = set(pd.load_objects(pd.merged_files(game, mod_root, pd.GOODS_DIR)))
    categories = modifier_categories(game, mod_root)
    vanilla = vanilla_industries(game)
    vanilla_loc = loc_replace.vanilla_english(game)
    industry_loc = set(loc_replace.read_entries(game / VANILLA_LOC)) if (game / VANILLA_LOC).is_file() else set()
    listed = {g for i in industries for g in i.goods}
    advances: dict = {}
    inside: set[str] = set()
    if any(i.advance for i in industries):
        from prosper_or_perish_constructor import institution_trees as it
        from prosper_or_perish_constructor import start_technology as st

        advances = st.effective_advances(vanilla_root, mod_root, skip=(), mod_last=True)
        inside = it.inside_institutions(advances)
    for ind in industries:
        for good in ind.goods:
            if good not in goods:
                problems.append(f"{TABLE} {ind.key}: {good} is no good")
        if ind.advance:
            if ind.advance not in advances:
                problems.append(f"{TABLE} {ind.key}: {ind.advance} is no advance")
            elif ind.advance not in inside and advances[ind.advance].age != FIRST_AGE:
                problems.append(f"{TABLE} {ind.key}: {ind.advance} hangs under no institution (from the second age on "
                                "the free trees hold no economy)")
        for label, lines, allowed in (("location_modifier", ind.location_modifier, LOCATION_CATEGORIES),
                                      ("country_modifier", ind.country_modifier, COUNTRY_CATEGORIES)):
            for key, _ in lines:
                if key not in categories:
                    problems.append(f"{TABLE} {ind.key} {label}: {key} is no modifier type")
                elif categories[key] not in allowed:
                    problems.append(f"{TABLE} {ind.key} {label}: {key} is a {categories[key]} modifier")
        for loc_key in (ind.key, f"{ind.key}_desc"):
            if loc_key in vanilla_loc and loc_key not in industry_loc:
                problems.append(f"{TABLE} {ind.key}: the text key {loc_key} is another vanilla text (rename the industry)")
    for key, vgoods in vanilla.items():
        for good in vgoods:
            if good not in listed:
                problems.append(f"{TABLE}: {good} (vanilla {key}) is in no industry")
    return problems


# ---------------------------------------------------------------------------------------------- the files
def gate(ind: Industry) -> list[str]:
    """The gate in `allow`: the advance OR one of the goods produced in a market of the country (vanilla's form,
    advances/2_army_unlocks.txt); the advance alone for an industry without goods."""
    if not ind.goods:
        return [f"\t\thas_advance = {ind.advance}"]
    return ["\t\tOR = {", f"\t\t\thas_advance = {ind.advance}", "\t\t\tany_market_present_in_country = {", "\t\t\t\tOR = {",
            *[f"\t\t\t\t\tis_produced_in_market = goods:{good}" for good in ind.goods], "\t\t\t\t}", "\t\t\t}", "\t\t}"]


def render(industries: tuple[Industry, ...]) -> str:
    out = [HEADER]
    for ind in industries:
        lines = [f"{ind.key} = {{", f"\tcolor = hsv {{ {' '.join(ind.color)} }}", "",
                 "\tpotential = { num_locations > 0 }"]
        allow: list[str] = []
        if ind.once_per_country:
            allow.append(f"\t\tNOT = {{ has_industry_promotion = industry_type:{ind.key} }}")
        allow += gate(ind)
        lines += ["\tallow = {", *allow, "\t}"]
        if ind.goods:
            lines += ["", f"\tgoods = {{ {' '.join(ind.goods)} }}",
                      f"\toutput = {pd.fmt_units(int(ind.output * pd.UNIT))}",
                      f"\tpop_demand = {pd.fmt_units(int(ind.pop_demand * pd.UNIT))}"]
        for block, entries in (("location_modifier", ind.location_modifier), ("country_modifier", ind.country_modifier)):
            if entries:
                lines += [f"\t{block} = {{", *[f"\t\t{k} = {v}" for k, v in entries], "\t}"]
        lines.append("}")
        out.append("\n".join(lines) + "\n")
    return "\n".join(out)


def full_description(ind: Industry) -> str:
    """The table's text and the gate in plain words (the advance by its in-game name, the goods by their names)."""
    advance = f"[advance_icon][ShowAdvanceName('{ind.advance}')]"
    if not ind.goods:
        return f"{ind.description} It can be promoted once we have researched {advance}."
    goods = [f"[ShowGoodsName('{g}')|e]" for g in ind.goods]
    listed = goods[0] if len(goods) == 1 else ", ".join(goods[:-1]) + " or " + goods[-1]
    return (f"{ind.description} It can be promoted once we have researched {advance}, or as soon as {listed} is produced "
            "in one of our [markets|e].")


def loc_entries(industries: tuple[Industry, ...]) -> dict[str, str]:
    out = {}
    for ind in industries:
        out[ind.key] = ind.name
        out[f"{ind.key}_desc"] = full_description(ind)
    out[CONCEPT_KEY] = CONCEPT_DESC
    return out


def render_loc(entries: dict[str, str]) -> str:
    return "l_english:\n" + LOC_HEADER + "".join(f' {k}: "{v}"\n' for k, v in entries.items())


def split_loc(entries: dict[str, str], vanilla: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """(new keys, vanilla keys the mod overrides); a key whose text is vanilla's word for word is not written."""
    new = {k: v for k, v in entries.items() if k not in vanilla}
    replace = {k: v for k, v in entries.items() if k in vanilla and vanilla[k] != v}
    return new, replace


# ---------------------------------------------------------------------------------------------- pins
def file_hash(path: Path) -> str:
    text = Path(path).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def current_pins(vanilla_root: Path) -> dict[str, str]:
    game = pd.game_root(vanilla_root)
    return {str(rel): file_hash(game / rel) for rel in (INDUSTRY_FILE, VANILLA_README, VANILLA_LOC)}


def read_pins(repo: Path) -> dict[str, str]:
    path = Path(repo) / PINS_PATH
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        return {row["file"]: row["vanilla_hash"] for row in csv.DictReader(fh)}


def write_pins(repo: Path, vanilla_root: Path) -> dict[str, str]:
    pins = current_pins(vanilla_root)
    with (Path(repo) / PINS_PATH).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(["file", "vanilla_hash"])
        for name in sorted(pins):
            writer.writerow([name, pins[name]])
    return pins


# ---------------------------------------------------------------------------------------------- apply
@dataclass
class Result:
    industries: int = 0
    goods: int = 0
    files_changed: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _write(path: Path, text: str, write: bool) -> bool:
    # the estate co-payment adds marked display lines to this file after this pass (estate_copay.without_show)
    current = re.sub(r"^[^\n]*# estate_copay show[ \t]*\n", "", path.read_text(encoding="utf-8-sig"), flags=re.M) if path.is_file() else None
    if current == text:
        return False
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("﻿" + text, encoding="utf-8", newline="\n")
    return True


def apply(repo: Path, mod_root: Path, vanilla_root: Path, *, write: bool = True) -> Result:
    from prosper_or_perish_constructor import loc_replace

    repo, mod_root = Path(repo), Path(mod_root)
    try:
        industries = load_table(repo)
    except IndustriesError as exc:
        return Result(problems=[str(exc)])
    result = Result(industries=len(industries), goods=sum(len(i.goods) for i in industries))
    result.problems += validate(industries, vanilla_root, mod_root)
    if result.problems:
        return result
    new, replace = split_loc(loc_entries(industries), loc_replace.vanilla_english(pd.game_root(vanilla_root)))
    for rel, text in ((INDUSTRY_FILE, render(industries)), (LOC_NEW, render_loc(new)), (LOC_REPLACE, render_loc(replace))):
        if _write(mod_root / rel, text, write):
            result.files_changed.append(str(rel))
    return result


def summary(result: Result, action: str = "apply") -> str:
    n = len(result.files_changed)
    state = (f"{n} files " + ("written" if action != "check" else "OFF (run ppc industries apply)")) if n else "files in step"
    text = f"Industries: {result.industries} industry types, {result.goods} goods, from {TABLE}; {state}"
    if result.problems:
        text += f"; {len(result.problems)} PROBLEMS:\n  " + "\n  ".join(result.problems)
    return text + "."
