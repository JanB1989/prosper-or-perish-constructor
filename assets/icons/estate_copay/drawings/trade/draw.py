"""Co-payment modifier icon, group `trade` (Trade Building Cost, Paid by the Burghers).

Subject: a merchant's market stall seen front-on and a little from the right: a green-and-cream striped
awning with scalloped valances on turned posts, a dark booth behind, and a plank counter laid with
traded goods (a basket heaped with oranges, an open sack of red spice, a turquoise-glazed jar) and a
knotted rug hung over its front.
The shared finish (kit/modicon.py) adds the outline and the coin stack in the bottom-right corner.

Vanilla draws its marketplace buildings with a red-and-cream stall (create_market_cost_modifier,
market_building_levels); this one keeps the stall, the vanilla sign for the Marketplace line, but in
green and cream, seen from the side, with foreign goods, so it does not read as Create Market Cost.

Build:
  wsl.exe -d Ubuntu -e bash -lc 'cd ~/development/eu5-building-pipeline && uv run python \
    ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/trade/draw.py'
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.canvas import rgb

SEED = 11

# oblique depth: going back moves right and up on the screen (the right side is seen, in shadow)
DX, DY = 120, -80
RISE = 150                      # the awning climbs this much from front to back
AX0, AX1, AFY = 70, 790, 300    # awning front edge
ABY = AFY + DY - RISE           # awning back edge y
NSTRIPE = 9
PL, PR = 118, 722               # front-left / front-right post (counter corners)
CTOP, CBASE = 600, 830          # counter front face
VAL = 70                        # valance depth
GREEN = ("#4fa63e", "#1f5a1c")
CREAM = ("#f2e6c6", "#b9a47c")
WOOD = ("#c88a46", "#663a16")


# ---------------------------------------------------------------- helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def boards(ic: Icon, m: Image.Image, box, c1, c2, board: float = 34, vertical: bool = False, span=None) -> None:
    """Planks inside mask ``m``: per-board tone, grain streaks, a dark gap and a lit lip per board."""
    x0, y0, x1, y1 = box
    ic.fill(m, c1, c2, span or (y0, y1), noise=0.2, chroma=0.05)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = ic.random.uniform
    if vertical:
        x = x0 - rnd(0, board)
        while x < x1:
            w = board * rnd(0.8, 1.2)
            t = rnd(-1, 1)
            d.rectangle((x, y0, x + w, y1), fill=(24, 14, 8, int(-t * 60)) if t < 0 else (255, 240, 214, int(t * 34)))
            for _ in range(3):
                gx, gy = x + rnd(4, max(w - 4, 5)), rnd(y0, y1)
                d.line([(gx, gy), (gx + rnd(-2, 2), gy + rnd(40, 140))], fill=(40, 26, 14, 60), width=2)
            d.line([(x + w - 2, y0), (x + w - 2, y1)], fill=(28, 18, 10, 150), width=4)
            d.line([(x + 3, y0), (x + 3, y1)], fill=(255, 238, 210, 36), width=3)
            x += w
    else:
        y = y0
        while y < y1:
            h = board * rnd(0.85, 1.15)
            t = rnd(-1, 1)
            d.rectangle((x0, y, x1, y + h), fill=(24, 14, 8, int(-t * 60)) if t < 0 else (255, 240, 214, int(t * 34)))
            for _ in range(int((x1 - x0) / 60)):
                gx, gy = rnd(x0, x1), y + rnd(4, max(h - 4, 5))
                d.line([(gx, gy), (gx + rnd(50, 160), gy + rnd(-2, 2))], fill=(40, 26, 14, 55), width=2)
            d.line([(x0, y + h - 2), (x1, y + h - 2)], fill=(28, 18, 10, 160), width=5)
            d.line([(x0, y + 3), (x1, y + 3)], fill=(255, 238, 210, 50), width=3)
            y += h
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)


def post(ic: Icon, x, y0, y1, w=40, c=WOOD) -> None:
    """Turned wooden post: lit left flank, core shadow right, a collar near the top."""
    m = ic.mask("rectangle", (x - w / 2, y0, x + w / 2, y1))
    ic.fill(m, c[0], c[1], (x - w / 2, x + w / 2), vertical=False, noise=0.15)
    tint(ic, ic.mask("rectangle", (x - w * 0.32, y0, x - w * 0.12, y1)), m, (255, 236, 200), 0.32, 3)
    tint(ic, ic.mask("rectangle", (x + w * 0.18, y0, x + w / 2, y1)), m, (10, 4, 0), 0.4, 4)
    ic.outline([(x - w / 2, y0), (x + w / 2, y0), (x + w / 2, y1), (x - w / 2, y1)], 4, (40, 26, 14, 180))


def orange(ic: Icon, cx, cy, r, dark: float = 1.0) -> None:
    """An orange: glossy sphere lit from the upper left, pitted skin, small glint."""
    m = ic.mask("ellipse", (cx - r, cy - r, cx + r, cy + r))
    lo = tuple(int(v * dark) for v in (255, 176, 60))
    hi = tuple(int(v * dark) for v in (140, 52, 8))
    ic.fill(m, lo, hi, radial=(cx - r * 0.45, cy - r * 0.5, r * 1.75), noise=0.12, chroma=0.04)
    tint(ic, ic.mask("ellipse", (cx - r * 0.1, cy - r * 0.05, cx + r * 1.3, cy + r * 1.3)), m, (70, 16, 0), 0.32, r * 0.3)
    tint(ic, ic.mask("ellipse", (cx - r * 0.62, cy - r * 0.66, cx - r * 0.18, cy - r * 0.3)), m, (255, 246, 214),
         0.6, r * 0.12)
    ic.overlay(lambda d: d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(90, 34, 6, 170), width=3))


def basket_of_oranges(ic: Icon, x0, x1, base, rim) -> None:
    w = x1 - x0
    # oranges heaped above the rim, back rows first
    rows = ((rim - w * 0.3, 0.5, 2, 0.8), (rim - w * 0.16, 0.78, 3, 0.9), (rim - w * 0.03, 1.0, 4, 1.0))
    for y, spread, n, dk in rows:
        half = w * 0.46 * spread
        for j in range(n):
            x = (x0 + x1) / 2 - half + (j + 0.5) * 2 * half / n + ic.random.uniform(-5, 5)
            orange(ic, x, y + ic.random.uniform(-5, 5), w * 0.18 * ic.random.uniform(0.92, 1.06), dk)
    body = [(x0, rim), (x1, rim), (x1 - w * 0.08, base - 16), (x1 - w * 0.16, base), (x0 + w * 0.16, base),
            (x0 + w * 0.08, base - 16)]
    bm = ic.poly_mask(body)
    ic.fill(bm, "#c99c5c", "#5c3e1e", (x0, x1), vertical=False, noise=0.2)

    def weave(d: ImageDraw.ImageDraw) -> None:
        for y in np.arange(rim + 14, base, 15):
            d.line([(x0, y), (x1, y)], fill=(60, 38, 18, 150), width=4)
            d.line([(x0, y - 5), (x1, y - 5)], fill=(255, 236, 196, 50), width=3)
        for k, x in enumerate(np.arange(x0 + 12, x1, 20)):
            d.line([(x, rim), (x + ((x0 + x1) / 2 - x) * 0.14, base)], fill=(60, 38, 18, 90), width=3)

    ic.overlay(weave, bm)
    tint(ic, ic.mask("rectangle", ((x0 + x1) / 2 + w * 0.1, rim, x1 + 10, base)), bm, (16, 8, 2), 0.38, 14)
    ic.outline(body, 4, (44, 28, 12, 180))
    # rim band
    rimbox = (x0 - 6, rim - 10, x1 + 6, rim + 12)
    ic.fill(ic.mask("rounded_rectangle", rimbox, radius=10), "#d8b070", "#7a5428", (rim - 10, rim + 12), noise=0.15)
    ic.overlay(lambda d: d.rounded_rectangle(rimbox, radius=10, outline=(44, 28, 12, 180), width=4))


def spice_sack(ic: Icon, cx, base, w, h, spice=("#d4502a", "#6a1608")) -> None:
    """Open burlap sack with a rolled-down rim, heaped with ground red spice."""
    rim = base - h
    body = []
    for t in np.linspace(0, 1, 30):
        # profile: narrower at the rim, bellied lower down, flat foot
        hw = w / 2 * (0.86 + 0.16 * math.sin(math.pi * min(1, t * 1.15)))
        body.append((cx - hw, rim + h * t))
    body += [(2 * cx - x + 4, y) for x, y in body[::-1]]
    bm = ic.poly_mask(body)
    ic.fill(bm, "#d8c49a", "#6e5a3a", radial=(cx - w * 0.35, rim + h * 0.25, w * 1.15), noise=0.25)
    tint(ic, ic.mask("ellipse", (cx, rim, cx + w, base + 20)), bm, (20, 12, 4), 0.32, 16)

    def weave(d: ImageDraw.ImageDraw) -> None:
        for k in range(9):
            y = rim + 22 + k * (h - 22) / 9
            d.line([(cx - w / 2, y), (cx + w / 2, y + 3)], fill=(60, 44, 24, 60), width=2)
        for f in (-0.22, 0.05, 0.3):
            d.line([(cx + w * f, rim + 30), (cx + w * f * 1.2, base - 6)], fill=(70, 52, 28, 90), width=3)

    ic.overlay(weave, bm)
    ic.outline(body, 4, (50, 36, 20, 170))
    # the spice heap, rising out of the mouth
    mouth = (cx - w * 0.44, rim - 14, cx + w * 0.44, rim + 16)
    heap = [(cx - w * 0.44, rim + 2)]
    for t in np.linspace(0, 1, 24):
        x = cx - w * 0.44 + w * 0.88 * t
        heap.append((x, rim + 2 - 62 * math.sin(math.pi * t) ** 0.8 - 6 * math.sin(7 * t)))
    heap.append((cx + w * 0.44, rim + 2))
    hm = union(ic.poly_mask(heap), ic.mask("ellipse", mouth))
    ic.fill(hm, spice[0], spice[1], radial=(cx - w * 0.2, rim - 52, w * 0.75), noise=0.3, chroma=0.06)
    tint(ic, ic.poly_mask([(cx + 6, rim - 66), (cx + w * 0.5, rim - 10), (cx + w * 0.5, rim + 20), (cx + 4, rim + 20)]),
         hm, (40, 6, 0), 0.35, 10)

    def grains(d: ImageDraw.ImageDraw) -> None:
        for _ in range(140):
            x, y = cx + ic.random.uniform(-w * 0.44, w * 0.44), rim + ic.random.uniform(-62, 14)
            c = (255, 170, 110, 120) if ic.random.random() < 0.5 else (70, 10, 0, 110)
            d.ellipse((x - 3, y - 2, x + 3, y + 2), fill=c)

    ic.overlay(grains, hm)
    ic.overlay(lambda d: d.line(heap, fill=(70, 14, 2, 150), width=3))
    # rolled burlap rim in front of the heap foot
    roll = [(cx - w * 0.5, rim + 4), (cx - w * 0.2, rim + 20), (cx + w * 0.2, rim + 22), (cx + w * 0.52, rim + 6),
            (cx + w * 0.52, rim + 30), (cx + w * 0.2, rim + 46), (cx - w * 0.2, rim + 44), (cx - w * 0.5, rim + 28)]
    rm = ic.poly_mask(roll)
    ic.fill(rm, "#e6d4aa", "#8a7450", (cx - w / 2, cx + w / 2), vertical=False, noise=0.2)
    tint(ic, ic.mask("rectangle", (cx - w, rim + 30, cx + w, rim + 50)), rm, (40, 28, 12), 0.35, 6)
    ic.outline(roll, 4, (60, 44, 24, 170))


def rug(ic: Icon, x0, x1, y0, y1, field=("#b4322a", "#4e0e0a"), border=("#e8c878", "#7a5a22")) -> None:
    """A knotted rug draped over the counter's edge: wide border, dark field with a medallion, fringe."""
    sag = 10
    pts = [(x0, y0), (x1, y0), (x1 + 6, y1 - 6), ((x0 + x1) / 2 + 20, y1 + sag), (x0 - 4, y1)]
    m = ic.poly_mask(pts)
    ic.fill(m, border[0], border[1], (y0, y1 + sag), noise=0.16, chroma=0.05)
    b = 22
    inner = [(x0 + b, y0 + 10), (x1 - b, y0 + 10), (x1 - b + 4, y1 - b), ((x0 + x1) / 2 + 18, y1 - b + sag - 4),
             (x0 + b - 2, y1 - b)]
    im = ic.poly_mask(inner)
    ic.fill(im, field[0], field[1], (y0, y1), noise=0.16, chroma=0.06)
    cx, cy = (x0 + x1) / 2 + 4, (y0 + y1) / 2 + 4
    med = [(cx, cy - 46), (cx + 40, cy), (cx, cy + 46), (cx - 40, cy)]
    ic.fill(ic.poly_mask(med), "#2a4a7a", "#10203c", (cy - 46, cy + 46), noise=0.12)
    ic.overlay(lambda d: d.polygon(med, outline=(232, 200, 120, 200), width=5))
    ic.overlay(lambda d: d.polygon(inner, outline=(30, 10, 6, 180), width=4))
    # folds: the rug bends over the counter edge, lit on top, shaded in the troughs
    tint(ic, ic.mask("rectangle", (x0 - 10, y0, x1 + 10, y0 + 22)), m, (255, 240, 210), 0.35, 6)
    for fx in (x0 + (x1 - x0) * 0.33, x0 + (x1 - x0) * 0.7):
        tint(ic, ic.mask("rectangle", (fx, y0 + 20, fx + 24, y1 + sag)), m, (20, 6, 0), 0.32, 10)
    tint(ic, ic.mask("rectangle", (x0 - 10, y1 - 40, x1 + 10, y1 + sag)), m, (20, 6, 0), 0.25, 14)
    ic.outline(pts, 4, (40, 14, 8, 190))

    def fringe(d: ImageDraw.ImageDraw) -> None:
        for k in range(int((x1 - x0) / 9)):
            t = k / max(1, int((x1 - x0) / 9) - 1)
            x = x0 + (x1 - x0) * t
            y = y1 + sag * math.sin(math.pi * t) * 0.9
            d.line([(x, y), (x + 1, y + 16)], fill=(236, 222, 190, 230), width=3)

    ic.overlay(fringe)


def amphora(ic: Icon, cx, base, w, h, body=("#c8784a", "#4e2412"), handle=((160, 88, 50), (110, 52, 28)),
            band_col=(34, 18, 12)) -> None:
    """Tall two-handled storage jar lit from the upper left: glossy glaze, a painted band, a glint."""
    knots = [(0.0, 0.12), (0.06, 0.2), (0.25, 0.42), (0.45, 0.5), (0.62, 0.46), (0.78, 0.3), (0.86, 0.17),
             (0.9, 0.15), (0.96, 0.16), (1.0, 0.18)]
    ss = np.linspace(0, 1, 40)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots]) * w
    ys = base - h * ss
    left = [(cx - v, y) for v, y in zip(hw, ys)]
    right = [(cx + v, y) for v, y in zip(hw, ys)]
    pts = left + right[::-1]
    m = ic.poly_mask(pts)
    # loop handles from the neck down to the shoulders
    for sgn in (-1, 1):
        loop = [(cx + sgn * w * 0.12, base - h * 0.86), (cx + sgn * w * 0.3, base - h * 0.9),
                (cx + sgn * w * 0.42, base - h * 0.84), (cx + sgn * w * 0.44, base - h * 0.74),
                (cx + sgn * w * 0.36, base - h * 0.64)]
        ic.line(loop, 26, (16, 30, 32))
        ic.line(loop, 14, handle[0] if sgn < 0 else handle[1])
        ic.line(loop[:3], 4, (220, 250, 240, 120))
    ic.fill(m, body[0], body[1], radial=(cx - w * 0.22, base - h * 0.62, w * 0.95), noise=0.1, chroma=0.05)
    tint(ic, ic.mask("rectangle", (cx + w * 0.14, base - h, cx + w, base)), m, (4, 8, 10), 0.4, 14)
    for y0, y1 in ((0.5, 0.42), (0.38, 0.35)):
        tint(ic, ic.mask("rectangle", (cx - w, base - h * y0, cx + w, base - h * y1)), m, band_col, 0.7, 2)
    # reflected light low on the shadow side, and the glossy glint
    tint(ic, ic.mask("ellipse", (cx + w * 0.18, base - h * 0.5, cx + w * 0.5, base - h * 0.1)), m, (200, 230, 220),
         0.12, 10)
    tint(ic, ic.mask("ellipse", (cx - w * 0.33, base - h * 0.72, cx - w * 0.17, base - h * 0.52)), m, (255, 252, 240),
         0.75, 5)
    ic.outline(pts, 4, (20, 20, 20, 190))
    top = (cx - w * 0.19, base - h - 8, cx + w * 0.19, base - h + 8)
    ic.fill(ic.mask("ellipse", top), "#1c140c", "#0a0604", (top[1], top[3]))
    ic.overlay(lambda d: d.ellipse(top, outline=tuple(rgb(body[0]).astype(int)) + (255,), width=6))


# ---------------------------------------------------------------- parts
def awning_points(i: int, n: int = NSTRIPE):
    w = (AX1 - AX0) / n
    xf0, xf1 = AX0 + i * w, AX0 + (i + 1) * w
    return [(xf0, AFY), (xf1, AFY), (xf1 + DX, ABY), (xf0 + DX, ABY)], xf0, xf1


def booth(ic: Icon) -> None:
    """Back and inside of the booth, the right side wall and the back-right post."""
    inside = ic.poly_mask([(PL, AFY), (PR, AFY), (PR, CTOP), (PL, CTOP)])
    ic.fill(inside, "#46301c", "#24160a", (AFY, CTOP), noise=0.18)
    back = ic.poly_mask([(PL + DX, AFY + DY), (PR + DX, AFY + DY), (PR + DX, CTOP), (PL + DX, CTOP)])
    boards(ic, ic.intersect(back, inside), (PL + DX, AFY + DY, PR + DX, CTOP), "#5a4028", "#2a1c10", 40,
           vertical=True)
    # left inner face of the side wall, a little lighter (catches light through the front)
    linner = ic.poly_mask([(PL, AFY), (PL + DX, AFY + DY), (PL + DX, CTOP + DY), (PL, CTOP)])
    tint(ic, linner, inside, (120, 86, 52), 0.35, 4)
    # shadow of the awning across the inside
    tint(ic, ic.mask("rectangle", (0, AFY, ic.size, AFY + 170)), inside, (6, 2, 0), 0.6, 40)

    # right side wall: vertical planks in shadow
    wall_pts = [(PR, AFY), (PR + DX, AFY + DY - RISE), (PR + DX, CBASE + DY), (PR, CBASE)]
    wm = ic.poly_mask(wall_pts)
    boards(ic, wm, (PR, ABY, PR + DX, CBASE), "#94603a", "#442610", 34, vertical=True)
    tint(ic, wm, None, (20, 8, 2), 0.25)
    ic.outline(wall_pts, 4, (40, 26, 14, 180))
    post(ic, PR + DX - 6, ABY + 30, CBASE + DY, 34, ("#8a5a30", "#38200c"))


def counter(ic: Icon) -> Image.Image:
    """Plank counter: front face in light, a thick lit top board, the goods' footing."""
    front = ic.mask("rectangle", (PL - 10, CTOP, PR, CBASE))
    boards(ic, front, (PL - 10, CTOP, PR, CBASE), WOOD[0], WOOD[1], 46)
    tint(ic, ic.mask("rectangle", (PL - 10, CBASE - 90, PR, CBASE)), front, (14, 8, 2), 0.35, 26)
    tint(ic, ic.mask("rectangle", (PL - 10, CTOP, PR, CTOP + 40)), front, (10, 4, 0), 0.45, 10)
    # counter top (shallow, seen from above) and its front lip
    top = [(PL - 18, CTOP - 4), (PR, CTOP - 4), (PR, CTOP - 4 + DY * 0.42),
           (PL - 18 + DX * 0.42, CTOP - 4 + DY * 0.42)]
    tm = ic.poly_mask(top)
    ic.fill(tm, "#e6b070", "#a06830", (CTOP - 40, CTOP), noise=0.18)
    lip = ic.mask("rectangle", (PL - 18, CTOP - 6, PR + 8, CTOP + 18))
    ic.fill(lip, "#dc9c52", "#8e5626", (CTOP - 6, CTOP + 18), noise=0.16)
    tint(ic, ic.mask("rectangle", (PL - 18, CTOP - 6, PR + 8, CTOP)), lip, (255, 236, 200), 0.4, 2)
    ic.outline([(PL - 18, CTOP - 6), (PR + 8, CTOP - 6), (PR + 8, CTOP + 18), (PL - 18, CTOP + 18)], 4,
               (40, 26, 14, 180))
    ic.outline([(PL - 10, CTOP + 18), (PR, CTOP + 18), (PR, CBASE), (PL - 10, CBASE)], 4, (40, 26, 14, 180))
    return tm


def goods(ic: Icon) -> None:
    gb = CTOP - 2
    # contact shadows on the counter top
    for x0, x1 in ((140, 350), (370, 530), (540, 690)):
        tint(ic, ic.mask("ellipse", (x0, gb - 20, x1 + 30, gb + 8)), None, (10, 4, 0), 0.45, 10)
    amphora(ic, 616, gb + 4, 152, 214, body=("#4cb6b0", "#0c3a44"), handle=((70, 150, 146), (24, 80, 84)),
            band_col=(20, 30, 60))
    spice_sack(ic, 458, gb + 6, 178, 116)
    basket_of_oranges(ic, 138, 352, gb + 2, gb - 84)
    rug(ic, 150, 360, CTOP + 12, CTOP + 178)


def awning(ic: Icon) -> None:
    """Striped canvas awning: top surface, front valance with scalloped tongues, side valance."""
    w = (AX1 - AX0) / NSTRIPE
    top_m = ic.poly_mask([(AX0, AFY), (AX1, AFY), (AX1 + DX, ABY), (AX0 + DX, ABY)])
    for i in range(NSTRIPE):
        pts, _, _ = awning_points(i)
        c = GREEN if i % 2 == 0 else CREAM
        ic.fill(ic.poly_mask(pts), c[1], c[0], (ABY - 20, AFY + 10), noise=0.12, chroma=0.04)
    # sag between the rafters: a soft trough in each bay (lit left slope, shaded right slope)
    for b0 in (0, 3, 6):
        f0 = AX0 + (b0 + 1.5) * w
        for off, col, a in ((-38, (255, 248, 225), 0.18), (34, (10, 16, 4), 0.26)):
            lm = Image.new("L", (ic.size, ic.size), 0)
            ImageDraw.Draw(lm).line([(f0 + off, AFY), (f0 + off + DX, ABY)], fill=255, width=60)
            tint(ic, lm, top_m, col, a, 24)
    for b in (0, 3, 6, 9):  # rafters pressing the canvas up
        f = AX0 + b * w
        lm = Image.new("L", (ic.size, ic.size), 0)
        ImageDraw.Draw(lm).line([(f, AFY), (f + DX, ABY)], fill=255, width=14)
        tint(ic, lm, top_m, (255, 250, 230), 0.22, 5)
    # darker towards the back and the right, the roll over the front beam lit
    tint(ic, ic.mask("rectangle", (0, ABY - 10, ic.size, ABY + 70)), top_m, (10, 14, 4), 0.25, 30)
    tint(ic, ic.poly_mask([(AX1 - 160, AFY), (AX1, AFY), (AX1 + DX, ABY), (AX1 - 40, ABY)]), top_m, (10, 10, 4), 0.18, 40)
    tint(ic, ic.mask("rectangle", (0, AFY - 26, ic.size, AFY - 4)), top_m, (255, 250, 228), 0.35, 8)
    ic.outline([(AX0, AFY), (AX1, AFY), (AX1 + DX, ABY), (AX0 + DX, ABY)], 5, (40, 30, 16, 190))

    # side valance (shadow side) hanging from the right edge: three slanted scalloped tongues
    for j in range(3):
        a, b = j / 3, (j + 1) / 3
        p0 = (AX1 + DX * a, AFY + (ABY - AFY) * a)
        p1 = (AX1 + DX * b, AFY + (ABY - AFY) * b)
        drop = VAL - 22
        pts = [p0, p1]
        for t in np.linspace(1, 0, 14):
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t + drop + 30 * math.sin(math.pi * t)
            pts.append((x, y))
        tongue = ic.poly_mask(pts)
        c = CREAM if j % 2 == 0 else GREEN
        ic.fill(tongue, tuple(int(v * 0.66) for v in rgb(c[0])), tuple(int(v * 0.55) for v in rgb(c[1])),
                (p1[1], p0[1] + VAL + 10), noise=0.12)
        tint(ic, ic.poly_mask(pts[2:] + [(x, y - 30) for x, y in pts[:1:-1]]), tongue, (0, 0, 0), 0.3, 6)
        ic.outline(pts, 3, (30, 22, 12, 170))

    # front valance: one scalloped tongue per stripe
    tongues = []
    for i in range(NSTRIPE):
        _, x0, x1 = awning_points(i)
        tm = union(ic.mask("rectangle", (x0, AFY, x1, AFY + VAL - 26)),
                   ic.mask("ellipse", (x0, AFY + VAL - 58, x1, AFY + VAL + 8)))
        c = GREEN if i % 2 == 0 else CREAM
        c1 = tuple(int(v * 0.92) for v in rgb(c[0]))
        ic.fill(tm, c1, c[1], (AFY, AFY + VAL + 8), noise=0.12, chroma=0.04)
        tint(ic, ic.mask("ellipse", (x0 - 6, AFY + VAL - 30, x1 + 6, AFY + VAL + 26)), tm, (10, 6, 2), 0.32, 8)
        tongues.append(tm)
    vm = union(*tongues)
    tint(ic, ic.mask("rectangle", (AX1 - 200, AFY, AX1 + 10, AFY + VAL + 10)), vm, (6, 6, 2), 0.16, 30)
    tint(ic, ic.mask("rectangle", (0, AFY - 2, ic.size, AFY + 8)), vm, (255, 250, 228), 0.3, 3)
    ic.overlay(lambda d: [d.line([(AX0 + k * w, AFY + VAL - 40), (AX0 + k * w, AFY + VAL - 4)],
                                 fill=(40, 28, 14, 150), width=3) for k in range(1, NSTRIPE)])
    # a valance ties the two together at the corner
    ic.line([(AX0, AFY), (AX1, AFY)], 4, (60, 44, 24, 160))


def draw(ic: Icon) -> None:
    ic.grade["mute"] = 1.0
    ic.grade["gamma"] = 0.72
    booth(ic)
    counter(ic)
    goods(ic)
    # cast shadow of the valance onto the inside, posts and wall
    post(ic, PL, AFY + 20, CBASE, 42)
    post(ic, PR - 4, AFY + 20, CBASE, 42)
    tint(ic, ic.mask("rectangle", (PL - 30, AFY + VAL - 10, PR + DX, AFY + VAL + 40)), None, (6, 2, 0), 0.4, 14)
    awning(ic)
