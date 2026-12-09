"""Church Kitchen (church_kitchen): a religious house's town kitchen that hands out meals to the poor.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script <this folder>/draw.py --out <out dir>
Standalone (writes pp_alms_kitchen.png at 512 px and pp_alms_kitchen_64.png next to this script):
  uv run python draw.py      (from a repo whose environment has eu5_building_pipeline)

Identity: a plain pale-stone gable house with a bellcote and its bronze bell on the apex (a
religious house of any faith: no symbol), a big iron cauldron of pottage steaming in front of the
dark arched doorway with a ladle in it, a basket of round loaves on the left and a lean-to almonry
hatch on the right with loaves on its sill and a stack of wooden bowls on a bench below.

Helpers copied from the Cookshop / Public Kitchen so the food family shares one finish: ``union``,
``tint``, ``stones``, ``shingles``, ``loaf``, ``steam``, ``bowl``, ``flame``. New: ``bell``.
"""

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon

SEED = 7
REFS = ("monastery", "parish_church", "hospital", "granary")

BASE = 900
L, R, CX = 150, 700, 425  # main gable house
EAVE, APEX = 520, 300  # wall top at the sides, gable apex (wall)
DX0, DX1, DTOP = 335, 515, 600  # arched doorway
DW = DX1 - DX0
DCX = (DX0 + DX1) / 2
WX0, WX1, WTOP, WFRONT = 700, 940, 586, 660  # lean-to almonry wing
STONE = ("#ccb592", "#846e52")
DRESSED = ("#d8c8a8", "#94846a")
IRON = (34, 31, 30)


# ---------------------------------------------------------------- helpers (shared with the Cookshop)
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip`` (shade blurs past mask edges otherwise)."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def stones(ic: Icon, box, base="#a39889", dark="#756c60", course: float = 38, clip: Image.Image | None = None,
           lit: int = 70, shadow: int = 130, moss: float = 0.06) -> None:
    """Rubble/ashlar wall where every block is a form: tone variation, lit top-left edge, shadowed
    bottom-right edge, no outlines. One blended layer, so it is cheap."""
    x0, y0, x1, y1 = box
    m = clip if clip is not None else ic.mask("rectangle", box)
    ic.fill(m, base, dark, (y0, y1), noise=0.2, chroma=0.04)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = ic.random.uniform
    y = y0 + rnd(-course * 0.5, 0)
    while y < y1:
        h = course * rnd(0.8, 1.15)
        x = x0 - rnd(0, course * 1.4)
        while x < x1:
            w = course * rnd(1.2, 2.5)
            j = lambda: rnd(-3, 3)  # noqa: E731
            q = [(x + 3 + j(), y + 3 + j()), (x + w - 3 + j(), y + 3 + j()), (x + w - 3 + j(), y + h - 3 + j()),
                 (x + 3 + j(), y + h - 3 + j())]
            t = rnd(-1, 1)
            if ic.random.random() < moss:
                d.polygon(q, fill=(96, 104, 60, int(rnd(30, 60))))
            elif t < 0:
                d.polygon(q, fill=(24, 16, 10, int(-t * 55)))
            else:
                d.polygon(q, fill=(255, 240, 215, int(t * 40)))
            d.line([q[3], q[0], q[1]], fill=(255, 244, 225, lit), width=4)
            d.line([q[1], q[2], q[3]], fill=(30, 22, 16, shadow), width=5)
            x += w
        y += h
    clipped = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clipped.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clipped)


def shingles(ic: Icon, pts, c1, c2, course: float = 32, stagger: float = 42, edge: int = 7) -> Image.Image:
    """Roof plane of overlapping tiles: every tile has its own tone, every course has a lit lower lip
    and casts a soft shadow onto the course below; courses waver slightly. Returns the roof mask."""
    pts = [tuple(p) for p in pts]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(p[1] for p in pts), max(p[1] for p in pts)), noise=0.18, chroma=0.05)
    ys = [p[1] for p in pts]
    xs = [p[0] for p in pts]
    tone = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    shadow = Image.new("L", (ic.size, ic.size), 0)
    td, sd = ImageDraw.Draw(tone), ImageDraw.Draw(shadow)
    rnd = ic.random.uniform
    y, k = min(ys), 0
    while y < max(ys):
        off = (k % 2) * stagger / 2 + rnd(-6, 6)
        x = min(xs) - stagger + off
        while x < max(xs):
            w = stagger * rnd(0.85, 1.15)
            q = [(x + 2, y + 2), (x + w - 2, y + 2), (x + w - 2, y + course), (x + 2, y + course)]
            t = rnd(-1, 1)
            td.polygon(q, fill=(20, 10, 6, int(-t * 60)) if t < 0 else (255, 236, 210, int(t * 40)))
            td.line([(x + w - 2, y + 6), (x + w - 2, y + course - 2)], fill=(40, 22, 14, 90), width=3)
            x += w
        yl = y + course + rnd(-2, 2)
        td.line([(0, yl - 4), (ic.size, yl - 4 + rnd(-3, 3))], fill=(255, 232, 205, 55), width=4)
        sd.line([(0, yl + 3), (ic.size, yl + 3 + rnd(-3, 3))], fill=255, width=9)
        y += course
        k += 1
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(tone, (0, 0), m)
    ic.image.alpha_composite(clip)
    tint(ic, shadow, m, (18, 8, 4), 0.55, 3)
    ic.outline(pts, edge)
    return m


def flame(ic: Icon, cx, base, w, h, lean=0.0, outer=("#ffbe55", "#c9451c"), inner=("#fff3c4", "#ffb449")) -> None:
    """Tongue of flame; the brighter inner tongue sits low in the outer one. No edge lines."""
    for (c1, c2), sw, sh in ((outer, 1.0, 1.0), (inner, 0.5, 0.62)):
        ts = np.linspace(0, 1, 24)
        g = np.sin(np.pi * (ts * 0.8 + 0.2))
        left = [(cx - w * sw / 2 * gi + lean * sh * t * t, base - h * sh * t) for t, gi in zip(ts, g)]
        right = [(cx + w * sw / 2 * gi + lean * sh * t * t, base - h * sh * t) for t, gi in zip(ts, g)]
        ic.fill(ic.poly_mask(left + right[::-1]), c1, c2, (base, base - h * sh), noise=0.08, chroma=0.04)


def loaf(ic: Icon, cx, base, w, h) -> None:
    """Round loaf: golden dome lit from the upper left with two score cuts."""
    pts = [(cx + math.cos(a) * w / 2, base + math.sin(a) * h) for a in np.linspace(math.pi, 2 * math.pi, 20)]
    pts += [(cx + w * 0.46, base + 4), (cx - w * 0.46, base + 4)]
    ic.fill(ic.poly_mask(pts), "#e0ae6a", "#74441c", radial=(cx - w * 0.22, base - h * 0.85, w * 0.95), noise=0.12)
    for dx in (-0.14, 0.12):
        x = cx + w * dx
        ic.line([(x - w * 0.08, base - h * 0.45), (x + w * 0.08, base - h * 0.8)], 3, (110, 64, 26, 200))
    ic.outline(pts, 3, (60, 34, 14, 170))


def steam(ic: Icon, paths, alpha=0.5) -> None:
    """Soft rising steam: thick blurred wisps along the given polylines."""
    lay = Image.new("L", (ic.size, ic.size), 0)
    d = ImageDraw.Draw(lay)
    for pts, w in paths:
        d.line(pts, fill=255, width=w, joint="curve")
    ic.shade(lay, (238, 232, 222), alpha, blur=8)


def bowl(ic: Icon, cx, base, w, h, col=("#a67a50", "#4e321c")) -> None:
    """Turned wooden bowl seen from slightly above."""
    top = base - h
    pts = [(cx + math.cos(a) * w / 2, top + math.sin(a) * h) for a in np.linspace(0, math.pi, 16)]
    ic.fill(ic.poly_mask(pts), col[0], col[1], radial=(cx - w * 0.25, top, w * 0.8), noise=0.12)
    ic.outline(pts, 3, (50, 32, 18, 170))
    ic.ellipse((cx - w / 2, top - h * 0.25, cx + w / 2, top + h * 0.25), "#5a3a20", "#3a2412", edge=3)


# ---------------------------------------------------------------- local helpers
def bell(ic: Icon, cx, top, w, h) -> None:
    """Cast bronze bell hanging from its crown: flared lip, lit upper left, dark mouth, clapper."""
    knots = [(0, 0.20), (0.1, 0.30), (0.45, 0.34), (0.75, 0.40), (0.92, 0.5), (1, 0.52)]
    ss = np.linspace(0, 1, 26)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots]) * w
    pts = [(cx - v, top + h * s) for s, v in zip(ss, hw)] + [(cx + v, top + h * s) for s, v in zip(ss[::-1], hw[::-1])]
    m = ic.poly_mask(pts)
    ic.fill(m, "#e2b866", "#5a3812", radial=(cx - w * 0.22, top + h * 0.3, w * 1.0), noise=0.10, chroma=0.05)
    tint(ic, ic.mask("rectangle", (cx + w * 0.1, top, cx + w, top + h)), m, (20, 10, 2), 0.35, 8)
    tint(ic, ic.mask("ellipse", (cx - w * 0.24, top + h * 0.2, cx - w * 0.1, top + h * 0.75)), m, (255, 244, 210),
         0.55, 4)
    ic.line([(cx - w * 0.44, top + h * 0.82), (cx + w * 0.44, top + h * 0.83)], 4, (70, 40, 10, 170))
    ic.outline(pts, 4, (50, 30, 10, 200))
    ic.ellipse((cx - w * 0.5, top + h - 8, cx + w * 0.5, top + h + 8), "#3a2408", "#1a1004", edge=3)
    ic.ellipse((cx - 8, top + h - 2, cx + 8, top + h + 16), "#5a4a3a", "#201810", edge=3)  # clapper
    ic.ellipse((cx - w * 0.12, top - 14, cx + w * 0.12, top + 4), "#a07a3c", "#4a3010", edge=3)  # crown


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade["mute"] = 0.84  # keep bread, bronze and fire warm after grading

    # ---- lean-to almonry wing behind the right side of the house
    wall_w = ic.mask("rectangle", (WX0 - 20, WFRONT, WX1, BASE))
    stones(ic, (WX0 - 20, WFRONT, WX1, BASE), "#b4a286", "#706048", course=34)
    tint(ic, ic.mask("rectangle", (WX0 - 20, WFRONT, WX1, WFRONT + 50)), wall_w, (0, 0, 0), 0.45, 10)
    tint(ic, ic.mask("rectangle", (WX0 - 20, BASE - 80, WX1, BASE)), wall_w, (40, 44, 20), 0.22, 20)
    ic.outline([(WX0 - 20, WFRONT), (WX1, WFRONT), (WX1, BASE), (WX0 - 20, BASE)], 5)
    wroof = [(WX0 - 30, WTOP), (WX1 + 4, WTOP + 10), (WX1 + 30, WFRONT + 8), (WX0 - 30, WFRONT + 8)]
    shingles(ic, wroof, "#9a604a", "#4e2e20", course=26, stagger=34, edge=6)
    # almonry hatch: arched opening with a sill
    hx0, hx1, htop, hsill = 752, 892, 700, 812
    hw = hx1 - hx0
    hole = union(ic.mask("ellipse", (hx0, htop, hx1, htop + hw)), ic.mask("rectangle", (hx0, htop + hw / 2, hx1, hsill)))
    p = 22
    ring = union(ic.mask("ellipse", (hx0 - p, htop - p, hx1 + p, htop + hw + p)),
                 ic.mask("rectangle", (hx0 - p, htop + hw / 2, hx1 + p, hsill)))
    ic.fill(ring, DRESSED[0], DRESSED[1], (htop - p, hsill), noise=0.14)
    ic.overlay(lambda d: d.arc((hx0 - p, htop - p, hx1 + p, htop + hw + p), 180, 360, fill=(40, 28, 20, 190),
                               width=5))
    ic.fill(hole, "#2a1c12", "#0e0806", (htop, hsill), noise=0.12)
    tint(ic, ic.mask("ellipse", (hx0 + 10, hsill - 70, hx1 + 30, hsill + 40)), hole, (255, 150, 70), 0.22, 20)
    ic.rect((hx0 - 30, hsill, hx1 + 30, hsill + 20), "#d4c4a4", "#8e7e64", edge=4)
    tint(ic, ic.mask("rectangle", (hx0 - 30, hsill + 20, hx1 + 30, hsill + 50)), wall_w, (0, 0, 0), 0.35, 8)
    loaf(ic, 786, hsill + 2, 58, 34)
    loaf(ic, 846, hsill + 2, 52, 30)
    loaf(ic, 816, hsill - 24, 46, 26)

    # ---- main roof: gable seen front-on, tile verges overhanging the wall
    roof = [(L - 56, EAVE + 26), (CX, APEX - 82), (R + 56, EAVE + 26), (R + 56, EAVE + 50), (L - 56, EAVE + 50)]
    rmask = shingles(ic, roof, "#9a604a", "#4e2e20", course=30, stagger=40)
    tint(ic, ic.poly_mask([(CX, APEX - 90), (R + 60, EAVE + 26), (R + 60, EAVE + 60), (CX, EAVE)]), rmask,
         (0, 0, 0), 0.18, 30)

    # ---- bellcote on the apex: two stone piers, an open arch, a small gabled cap, the bell
    bx0, bx1, btop, bbot = CX - 92, CX + 92, 96, APEX - 30
    cote = ic.mask("rectangle", (bx0, btop, bx1, bbot))
    tint(ic, ic.poly_mask([(bx1, btop + 30), (bx1 + 50, btop + 60), (bx1 + 50, bbot + 40), (bx1, bbot + 20)]),
         rmask, (0, 0, 0), 0.35, 12)
    stones(ic, (bx0, btop, bx1, bbot), "#ccbca0", "#867660", course=28, moss=0.03)
    tint(ic, ic.mask("rectangle", (CX + 40, btop, bx1 + 10, bbot)), cote, (0, 0, 0), 0.25, 12)
    ox0, ox1, otop, obot = CX - 56, CX + 56, 128, bbot - 14
    opening = union(ic.mask("ellipse", (ox0, otop, ox1, otop + (ox1 - ox0))),
                    ic.mask("rectangle", (ox0, otop + (ox1 - ox0) / 2, ox1, obot)))
    ic.fill(opening, "#3a3632", "#1a1816", (otop, obot), noise=0.1)
    ic.overlay(lambda d: d.arc((ox0, otop, ox1, otop + (ox1 - ox0)), 180, 360, fill=(40, 28, 20, 200), width=5))
    ic.beam((ox0 - 4, otop + 40), (ox1 + 4, otop + 40), 14, (96, 66, 42))  # headstock
    bell(ic, CX, otop + 52, 84, 92)
    ic.outline([(bx0, btop), (bx1, btop), (bx1, bbot), (bx0, bbot)], 5)
    cap = [(bx0 - 22, btop + 6), (CX, btop - 52), (bx1 + 22, btop + 6), (bx1 + 22, btop + 22), (bx0 - 22, btop + 22)]
    ic.poly(cap, "#b8a88c", "#76684e", edge=5)
    ic.line([(bx0 - 20, btop + 8), (CX, btop - 48)], 4, (255, 244, 225, 90))

    # ---- gable wall of pale ashlar
    gable = [(L, EAVE), (CX, APEX), (R, EAVE), (R, BASE), (L, BASE)]
    wall = ic.poly_mask(gable)
    stones(ic, (L, APEX, R, BASE), STONE[0], STONE[1], course=40, clip=wall)
    tint(ic, ic.poly_mask([(L, EAVE), (CX, APEX), (R, EAVE), (R, EAVE + 40), (CX, APEX + 44), (L, EAVE + 40)]), wall,
         (0, 0, 0), 0.42, 12)  # shadow of the verge
    tint(ic, ic.mask("rectangle", (L, BASE - 90, R, BASE)), wall, (40, 44, 20), 0.22, 24)
    tint(ic, ic.mask("rectangle", (R - 90, APEX, R + 40, BASE)), wall, (0, 0, 0), 0.16, 30)
    streaks = Image.new("L", (ic.size, ic.size), 0)
    sd = ImageDraw.Draw(streaks)
    for _ in range(12):
        x = ic.random.uniform(L + 10, R - 10)
        y = EAVE + ic.random.uniform(0, 60)
        sd.line([(x, y), (x + ic.random.uniform(-4, 4), y + ic.random.uniform(40, 120))], fill=255,
                width=int(ic.random.uniform(4, 9)))
    tint(ic, streaks, wall, (30, 24, 16), 0.2, 4)
    ic.outline(gable, 5)
    # round window in the gable, two narrow arched windows low
    ic.ellipse((CX - 40, 392, CX + 40, 472), DRESSED[0], DRESSED[1], edge=4)
    ic.ellipse((CX - 26, 406, CX + 26, 458), "#2a221c", "#120e0a", edge=3)
    for x0 in (208, 600):
        w = 46
        ic.fill(union(ic.mask("ellipse", (x0 - 12, 600 - 12, x0 + w + 12, 600 + w + 12)),
                      ic.mask("rectangle", (x0 - 12, 600 + w / 2, x0 + w + 12, 712))), DRESSED[0], DRESSED[1],
                (588, 712), noise=0.12)
        ic.fill(union(ic.mask("ellipse", (x0, 600, x0 + w, 600 + w)),
                      ic.mask("rectangle", (x0, 600 + w / 2, x0 + w, 700))), "#2a221c", "#100c08", (600, 700))
        ic.rect((x0 - 16, 700, x0 + w + 16, 714), "#d4c4a4", "#8e7e64", edge=3)

    # ---- arched doorway: dressed voussoirs, dark hall inside with a warm glow
    hole = union(ic.mask("ellipse", (DX0, DTOP, DX1, DTOP + DW)), ic.mask("rectangle", (DX0, DTOP + DW / 2, DX1, BASE)))
    p = 30
    dring = union(ic.mask("ellipse", (DX0 - p, DTOP - p, DX1 + p, DTOP + DW + p)),
                  ic.mask("rectangle", (DX0 - p, DTOP + DW / 2, DX1 + p, BASE)))
    ic.fill(dring, DRESSED[0], DRESSED[1], (DTOP - p, BASE), noise=0.14)
    cy = DTOP + DW / 2

    def joints(d: ImageDraw.ImageDraw) -> None:
        r0, r1 = DW / 2, DW / 2 + p
        for a in np.linspace(math.pi, 2 * math.pi, 9)[1:-1]:
            c, s = math.cos(a), math.sin(a)
            d.line([(DCX + c * r0, cy + s * r0), (DCX + c * r1, cy + s * r1)], fill=(40, 30, 22, 150), width=4)
        for y in np.arange(cy + 44, BASE, 46):
            for x0, x1 in ((DX0 - p, DX0), (DX1, DX1 + p)):
                d.line([(x0, y), (x1, y)], fill=(40, 30, 22, 150), width=4)

    ic.overlay(joints, dring)
    ic.overlay(lambda d: d.arc((DX0 - p, DTOP - p, DX1 + p, DTOP + DW + p), 180, 360, fill=(40, 28, 20, 190),
                               width=5))
    with ic.clipped(hole):
        ic.fill(hole, "#2a1c12", "#0c0604", (DTOP, BASE), noise=0.12)
        tint(ic, ic.mask("ellipse", (DCX - 140, BASE - 160, DCX + 140, BASE + 60)), None, (255, 130, 50), 0.35, 30)

    # ---- the pottage cauldron in front of the door, on a fire
    pcx, ptop, pbot = 404, 724, 872
    pw = 272
    ic.beam((pcx - 130, 902), (pcx + 70, 884), 20, (74, 46, 26))
    ic.beam((pcx - 60, 884), (pcx + 130, 902), 20, (64, 40, 22))
    for fx, fw, fh, ln in ((-112, 50, 96, -12), (112, 50, 104, 12)):
        flame(ic, pcx + fx, 900, fw, fh, ln)
    for sx in (-1, 1):  # short iron legs
        ic.line([(pcx + sx * 70, pbot - 30), (pcx + sx * 92, 904)], 12, IRON)
    pot = ic.intersect(ic.mask("ellipse", (pcx - pw / 2, ptop - 20, pcx + pw / 2, pbot)),
                       ic.mask("rectangle", (0, ptop + 20, ic.size, ic.size)))
    ic.fill(pot, "#787068", "#121010", radial=(pcx - pw * 0.25, ptop + 50, pw * 0.85), noise=0.10)
    tint(ic, ic.mask("ellipse", (pcx - pw * 0.56, pbot - 60, pcx + pw * 0.56, pbot + 40)), pot, (255, 120, 40), 0.5, 12)
    tint(ic, ic.mask("ellipse", (pcx - pw * 0.36, ptop + 50, pcx - pw * 0.2, ptop + 110)), pot, (230, 220, 206), 0.38, 6)
    ic.line([(pcx - pw * 0.46, ptop + 50), (pcx + pw * 0.46, ptop + 52)], 4, (20, 18, 18, 150))
    rim = (pcx - pw * 0.5, ptop + 4, pcx + pw * 0.5, ptop + 40)
    ic.fill(ic.mask("ellipse", rim), "#7a726a", "#2a2624", (rim[1], rim[3]), noise=0.08)
    inner = (pcx - pw * 0.42, ptop + 10, pcx + pw * 0.42, ptop + 34)
    ic.fill(ic.mask("ellipse", inner), "#dcaa5e", "#7a4e22", (inner[1], inner[3]), noise=0.2)
    ic.overlay(lambda d: d.arc(rim, 160, 290, fill=(236, 226, 212, 150), width=5))  # lit rim
    for x in (pcx - pw * 0.52, pcx + pw * 0.5):
        ic.draw.ellipse((x - 9, ptop + 14, x + 9, ptop + 32), fill=IRON + (255,))
    # ladle: wooden handle leaning out to the upper right
    ic.line([(pcx + 30, ptop + 24), (pcx + 150, ptop - 130)], 14, (70, 46, 26))
    ic.line([(pcx + 26, ptop + 20), (pcx + 144, ptop - 132)], 5, (180, 136, 90, 140))
    flame(ic, pcx - 20, 902, 70, 46, -4)
    flame(ic, pcx + 34, 902, 60, 38, 6)
    fire = ic.mask("ellipse", (pcx - 150, 868, pcx + 150, 924))
    ic.shade(fire, (255, 190, 90), 0.3, blur=16)
    tint(ic, ic.mask("ellipse", (pcx - 240, BASE - 160, pcx + 240, BASE + 40)), dring, (255, 140, 50), 0.22, 30)
    steam(ic, [([(pcx - 50, ptop + 10), (pcx - 74, ptop - 50), (pcx - 40, ptop - 110), (pcx - 70, ptop - 180)], 30),
               ([(pcx + 10, ptop + 10), (pcx + 30, ptop - 60), (pcx + 4, ptop - 120), (pcx + 26, ptop - 190)], 24),
               ([(pcx - 10, ptop), (pcx - 20, ptop - 30)], 40)], alpha=0.75)

    # ---- plinth
    stones(ic, (L - 10, BASE - 12, WX1 + 10, BASE + 12), "#8a7e6c", "#5a5046", course=26, moss=0.0)
    ic.outline([(L - 10, BASE - 12), (WX1 + 10, BASE - 12), (WX1 + 10, BASE + 12), (L - 10, BASE + 12)], 4)

    # ---- bottom left: a wicker basket heaped with round loaves
    kx0, kx1, ktop = 60, 260, 836
    for cx, b, w, h in ((104, 842, 78, 46), (168, 838, 84, 50), (230, 844, 70, 42), (136, 806, 70, 42),
                        (198, 808, 66, 40)):
        loaf(ic, cx, b, w, h)
    ic.basket(kx0, ktop, kx1, 954)

    # ---- bottom right: a bench with a stack of wooden bowls and one filled bowl
    ic.rect((776, 878, 1010, 900), "#8a6242", "#5a3c24", edge=4)
    for x in (796, 988):
        ic.line([(x, 900), (x - 6 if x < 900 else x + 6, 964)], 14, (90, 62, 40))
    tint(ic, ic.mask("rectangle", (780, 900, 1006, 934)), None, (0, 0, 0), 0.3, 8)
    for i, (dx, w) in enumerate(((0, 112), (2, 106), (-2, 100))):
        bowl(ic, 940 + dx, 878 - i * 20, w, 40)
    bowl(ic, 834, 878, 96, 40)
    ic.ellipse((794, 830, 874, 846), "#c8924a", "#6a4420", edge=0)
    steam(ic, [([(830, 832), (820, 796), (838, 762)], 16)], alpha=0.5)


if __name__ == "__main__":
    from eu5_building_pipeline.iconkit.finalize import finalize

    icon = Icon(seed=SEED)
    draw(icon)
    images = finalize(icon)
    here = Path(__file__).resolve().parent
    images[512].save(here / "pp_alms_kitchen.png")
    images[1024].resize((64, 64), Image.LANCZOS).filter(ImageFilter.UnsharpMask(0.6, 60, 2)).save(
        here / "pp_alms_kitchen_64.png")
