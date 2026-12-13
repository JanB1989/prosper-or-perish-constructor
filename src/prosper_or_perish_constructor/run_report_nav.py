"""One navigation bar on every page of the run report (Jan, 2026-12-10: short names, grouped, no sentences).

`apply` runs last in the build: every page that exists gets the bar right after <body> and loses its own
"← Run report" link. The bar lists only the pages the build wrote, the current one marked.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

# (group, file, name): the report's pages in reading order; the overview has no group
PAGES: tuple[tuple[str, str, str], ...] = (
    ("", "index.html", "Overview"),
    ("Economy", "goods.html", "Goods"),
    ("Economy", "trade.html", "Trade"),
    ("Economy", "prices.html", "Prices"),
    ("Economy", "towns.html", "Towns and industry"),
    ("Economy", "budget.html", "Budget"),
    ("Economy", "estates.html", "Estates"),
    ("Economy", "incentives.html", "Incentives"),
    ("People", "food.html", "Food"),
    ("People", "knowledge.html", "Knowledge and work"),
    ("People", "migration.html", "Migration"),
    ("People", "disease.html", "Disease and war"),
    ("People", "society.html", "Society"),
    ("World", "maps.html", "Maps"),
    ("World", "sites.html", "Resource sites"),
)
MARK = "<!--pp-sitenav-->"
BACK_LINKS = (
    re.compile(r"<p><a href=\"index\.html\">← Run report</a></p>\s*"),
    re.compile(r"\s*<a class=back href=\"index\.html\">← Run report</a>"),
)
NAV_CSS = """
.sitenav{display:flex;flex-wrap:wrap;align-items:center;gap:4px 20px;padding:7px 16px;border-bottom:1px solid var(--line);background:var(--card);font:13px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.sitenav .grp{display:flex;flex-wrap:wrap;align-items:center;gap:2px}
.sitenav .grp b{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);font-weight:600;margin-right:4px}
.sitenav a{padding:3px 9px;border-radius:6px;color:var(--ink);text-decoration:none;white-space:nowrap;background:none}
.sitenav a:hover{background:var(--chip)} .sitenav a.on{background:var(--accent);color:#fff}
.sitenav a.home{font-weight:600}
"""


def nav_html(current: str, existing: set[str]) -> str:
    esc = html.escape
    groups: dict[str, list[str]] = {}
    for group, page, name in PAGES:
        if page not in existing:
            continue
        cls = " ".join(c for c in ("home" if not group else "", "on" if page == current else "") if c)
        groups.setdefault(group, []).append(f"<a href='{esc(page)}'{f' class={chr(39)}{cls}{chr(39)}' if cls else ''}>{esc(name)}</a>")
    parts = "".join(f"<span class=grp>{f'<b>{esc(group)}</b>' if group else ''}{''.join(links)}</span>" for group, links in groups.items())
    return f"{MARK}<style>{NAV_CSS}</style><div class=sitenav role=navigation aria-label='Report pages'>{parts}</div>"


def apply(out: Path) -> list[str]:
    """The bar into every page of `out`; returns the pages it went into."""
    existing = {page for _, page, _ in PAGES if (out / page).is_file()}
    done = []
    for _, page, _ in PAGES:
        if page not in existing:
            continue
        path = out / page
        text = path.read_text(encoding="utf-8")
        if MARK in text:
            continue
        for pattern in BACK_LINKS:
            text = pattern.sub("", text, count=1)
        text, n = re.subn(r"(<body[^>]*>)", lambda m: m.group(1) + nav_html(page, existing), text, count=1)
        if n:
            path.write_text(text, encoding="utf-8")
            done.append(page)
    return done
