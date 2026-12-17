"""Court and Palace (copay group ``courts``): a gilded throne with red velvet on a marble dais under a
blue cloth of estate.

Identity: the throne room of a palace. The bare throne is vanilla's ``court_spending_cost``, so the
dais (marble steps with a red runner) and the canopy with its hanging back cloth make it the hall,
the building, rather than the spending.

Local helpers: ``chaikin`` (smooth a control polygon), ``tube`` (variable-width curved member),
``bevel`` (lit upper-left / dark lower-right edge band clipped to a mask, the carved-gold look),
``gold``, ``velvet``, ``marble``, ``tint``.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.canvas import SIZE

SEED = 11

CX = 500
GOLD = ("#f4c65a", "#6a3a0a")
GOLD_DIM = ("#b98a34", "#4a2a06")
RED = ("#c8302e", "#480810")
BLUE = ("#3f63b4", "#101a44")
MARBLE = ("#f1e9da", "#c4b7a0")
MARBLE_RISER = ("#cdbfa6", "#8e806a")


# ---------------------------------------------------------------- helpers
def blank() -> Image.Image:
    return Image.new("L", (SIZE, SIZE), 0)


def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.subtract(a, b)


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha, clip=False)


def chaikin(pts, it: int = 4, closed: bool = True):
    pts = [tuple(p) for p in pts]
    for _ in range(it):
        out = []
        n = len(pts)
        rng = range(n) if closed else range(n - 1)
        for i in rng:
            p, q = pts[i], pts[(i + 1) % n]
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        if not closed:
            out = [pts[0]] + out + [pts[-1]]
        pts = out
    return pts


def mirror(pts):
    """Left half (top to bottom order irrelevant) + its mirror about CX, as one closed outline."""
    return list(pts) + [(2 * CX - x, y) for x, y in reversed(pts)]


def smooth_mask(ic: Icon, ctrl, it: int = 4) -> Image.Image:
    return ic.poly_mask(chaikin(ctrl, it))


def tube(ic: Icon, ctrl, widths) -> Image.Image:
    """Curved member along a smoothed spine with interpolated widths and round ends."""
    spine = np.array(chaikin(ctrl, 4, closed=False), float)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(spine, axis=0).T))]
    t = seg / max(seg[-1], 1)
    w = np.interp(t, np.linspace(0, 1, len(widths)), widths)
    left, right = [], []
    for i, p in enumerate(spine):
        q0, q1 = spine[max(i - 1, 0)], spine[min(i + 1, len(spine) - 1)]
        d = q1 - q0
        d = d / (np.hypot(*d) or 1)
        nrm = np.array([-d[1], d[0]])
        left.append(tuple(p + nrm * w[i] / 2))
        right.append(tuple(p - nrm * w[i] / 2))
    m = ic.poly_mask(left + right[::-1])
    for p, r in ((spine[0], w[0] / 2), (spine[-1], w[-1] / 2)):
        m = union(m, ic.mask("ellipse", (p[0] - r, p[1] - r, p[0] + r, p[1] + r)))
    return m


def bbox(mask: Image.Image):
    return mask.getbbox() or (0, 0, SIZE, SIZE)


def bevel(ic: Icon, mask: Image.Image, d: int, light, la: float, dark, da: float, blur: float = 2) -> None:
    """Edge band facing the light (upper left) lit, the one facing away darkened; clipped to mask."""
    a = np.asarray(mask) > 127
    up = np.zeros_like(a)
    up[d:, d:] = a[:-d, :-d]
    dn = np.zeros_like(a)
    dn[:-d, :-d] = a[d:, d:]
    lit = Image.fromarray(((a & ~up) * 255).astype("uint8"))
    drk = Image.fromarray(((a & ~dn) * 255).astype("uint8"))
    if la:
        tint(ic, lit, mask, light, la, blur)
    if da:
        tint(ic, drk, mask, dark, da, blur)


def gold(ic: Icon, mask: Image.Image, colors=GOLD, gleam: float = 1.0) -> None:
    """Carved gilt: warm gradient from the upper left, bright rim light, deep core shadow, glints."""
    x0, y0, x1, y1 = bbox(mask)
    w, h = x1 - x0, y1 - y0
    ic.fill(mask, colors[0], colors[1], radial=(x0 + w * 0.2, y0 + h * 0.1, max(w, h) * 0.9), noise=0.2,
            chroma=0.06)
    bevel(ic, mask, 18, (255, 232, 150), 0.25 * gleam, (48, 22, 2), 0.5, 7)
    bevel(ic, mask, 5, (255, 246, 200), 0.8 * gleam, (36, 16, 0), 0.6, 1.5)


def volute(ic: Icon, cx: float, cy: float, r: float, sign: int = 1) -> None:
    """Carved scroll seen end-on: a dark spiral groove with a lit lip beside it."""
    ts = np.linspace(0, 1, 60)
    pts = [(cx + sign * math.cos(-math.pi / 2 + sign * t * 3.4 * math.pi) * r * (1 - 0.75 * t),
            cy + math.sin(-math.pi / 2 + sign * t * 3.4 * math.pi) * r * (1 - 0.75 * t)) for t in ts]
    ic.line(pts, max(3, int(r * 0.22)), (64, 32, 2, 230))
    ic.line([(x - 3, y - 3) for x, y in pts[:30]], max(2, int(r * 0.12)), (255, 240, 190, 150))


def rosette(ic: Icon, x: float, y: float, r: float) -> None:
    """Carved boss: sunk dark ring, domed lit centre."""
    ic.overlay(lambda d: d.ellipse((x - r, y - r, x + r, y + r), outline=(70, 36, 4, 220), width=max(3, int(r * 0.35))))
    ic.overlay(lambda d: d.ellipse((x - r * 0.45, y - r * 0.5, x + r * 0.35, y + r * 0.3), fill=(255, 240, 190, 200)))


def velvet(ic: Icon, mask: Image.Image, colors=RED, sheen=(255, 150, 140)) -> None:
    """Plush velvet: soft puffed edges, a broad sheen towards the light."""
    x0, y0, x1, y1 = bbox(mask)
    w, h = x1 - x0, y1 - y0
    ic.fill(mask, colors[0], colors[1], radial=(x0 + w * 0.3, y0 + h * 0.25, max(w, h) * 0.95), noise=0.14,
            chroma=0.05)
    bevel(ic, mask, 16, sheen, 0.22, (24, 0, 4), 0.55, 9)


def marble(ic: Icon, mask: Image.Image, colors, span, veins: int = 6) -> None:
    ic.fill(mask, colors[0], colors[1], span, noise=0.12, chroma=0.04)
    x0, y0, x1, y1 = bbox(mask)
    rnd = ic.random

    def paint(d: ImageDraw.ImageDraw) -> None:
        for _ in range(veins):
            x = rnd.uniform(x0, x1)
            y = rnd.uniform(y0, y1)
            pts = [(x, y)]
            for _ in range(5):
                x += rnd.uniform(20, 60)
                y += rnd.uniform(-10, 10)
                pts.append((x, y))
            d.line(pts, fill=(120, 108, 96, int(rnd.uniform(40, 90))), width=int(rnd.uniform(2, 4)), joint="curve")

    ic.overlay(paint, mask)


# ---------------------------------------------------------------- the dais
STEPS = (  # (back y, front y, riser bottom, back half width, front half width)
    (742, 794, 830, 286, 298),
    (830, 852, 884, 344, 352),
    (884, 904, 938, 402, 410),
)
RUN = (70, 78, 80, 84, 86, 90)  # half width of the carpet on each tread / riser, back to front


def dais(ic: Icon) -> Image.Image:
    whole = blank()
    k = 0
    for back, front, bottom, hb, hf in STEPS:
        tread = ic.poly_mask([(CX - hb, back), (CX + hb, back), (CX + hf, front), (CX - hf, front)])
        riser = ic.mask("rectangle", (CX - hf, front, CX + hf, bottom))
        marble(ic, tread, MARBLE, (back, front), veins=5)
        marble(ic, riser, MARBLE_RISER, (front, bottom), veins=6)
        # the right end of every step turns away from the light
        tint(ic, ic.mask("rectangle", (CX + hf - 120, back, CX + hf + 10, bottom)), union(tread, riser),
             (20, 12, 6), 0.32, 30)
        tint(ic, ic.mask("rectangle", (CX - hf - 10, back, CX - hf + 80, bottom)), union(tread, riser),
             (255, 250, 236), 0.18, 26)
        # lit nosing, shadow under it
        tint(ic, ic.mask("rectangle", (CX - hf, front - 6, CX + hf, front + 1)), tread, (255, 252, 240), 0.6, 2)
        tint(ic, ic.mask("rectangle", (CX - hf, front, CX + hf, front + 14)), riser, (40, 28, 16), 0.45, 5)
        # carpet runner
        for part, (y0, y1) in ((tread, (back, front)), (riser, (front, bottom))):
            hw = RUN[k]
            k += 1
            strip = ic.intersect(ic.mask("rectangle", (CX - hw, y0 - 2, CX + hw, y1 + 2)), part)
            lit = part is tread
            ic.fill(strip, "#c43a34" if lit else "#93222a", "#8a1c22" if lit else "#5a0e16", (y0, y1), noise=0.14)
            for sx in (CX - hw + 10, CX + hw - 10):
                ic.line([(sx, y0), (sx, y1)], 7, (226, 178, 74, 230))
            tint(ic, ic.mask("rectangle", (CX + hw - 40, y0, CX + hw + 4, y1)), strip, (20, 0, 4), 0.35, 10)
            if not lit:
                tint(ic, ic.mask("rectangle", (CX - hw, y0, CX + hw, y0 + 14)), strip, (20, 0, 4), 0.45, 5)
        whole = union(whole, tread, riser)
    # the carpet's fringe at the foot of the dais
    hw = RUN[-1]
    for x in np.arange(CX - hw + 6, CX + hw - 4, 9):
        ic.line([(x, 936), (x + 1, 952)], 5, (214, 160, 66))
    return whole


# ---------------------------------------------------------------- canopy and cloth of estate
DX0, DX1, DTOP, DBOT = 238, 762, 160, 760


BLUE_BACK = ("#2a4185", "#0a1130")
CURTAIN_L = [(190, 116), (336, 116), (322, 236), (294, 336), (262, 432), (240, 500), (250, 566), (268, 656),
             (288, 762), (230, 770), (150, 760), (172, 652), (196, 562), (210, 500), (206, 400), (196, 260)]
CURTAIN_INNER = [(336, 116), (322, 236), (294, 336), (262, 432), (240, 500), (250, 566), (268, 656), (288, 762)]


def cloth(ic: Icon) -> Image.Image:
    """Cloth of estate: a dark back cloth powdered with gold, two blue curtains tied back at the sides."""
    pts = [(DX0, DTOP), (DX1, DTOP), (DX1 + 14, DBOT), (DX0 - 14, DBOT)]
    m = ic.poly_mask(pts)
    ic.fill(m, BLUE_BACK[0], BLUE_BACK[1], (DX0 - 40, DX1 + 60), vertical=False, noise=0.12, chroma=0.05)
    tint(ic, ic.mask("rectangle", (0, DBOT - 220, SIZE, DBOT)), m, (6, 8, 24), 0.35, 40)
    for i, x in enumerate(np.linspace(DX0 + 60, DX1 - 60, 6)):
        ridge = ic.poly_mask([(x - 12, DTOP), (x + 12, DTOP), (x + 18, DBOT), (x - 18, DBOT)])
        tint(ic, ridge, m, (4, 6, 20) if i % 2 else (150, 175, 235), 0.4 if i % 2 else 0.12, 14)

    def semis(d: ImageDraw.ImageDraw) -> None:  # powdering of small gold lozenges (texture only)
        for r, y in enumerate(range(DTOP + 70, DBOT, 64)):
            for x in range(DX0 + 24 + (r % 2) * 32, DX1, 64):
                s = 7
                d.polygon([(x, y - s), (x + s * 0.5, y), (x, y + s), (x - s * 0.5, y)], fill=(236, 194, 92, 140))

    ic.overlay(semis, m)
    whole = m
    for side in (-1, 1):
        flip = (lambda p: p) if side < 0 else (lambda p: (2 * CX - p[0], p[1]))
        outline = chaikin([flip(p) for p in CURTAIN_L], 3)
        cm = ic.poly_mask(outline)
        xs = [p[0] for p in outline]
        # the left curtain faces the light, the right one turns from it
        hi, lo = ("#5276c8", "#1a2a66") if side < 0 else ("#3f60b0", "#101a48")
        ic.fill(cm, hi, lo, (min(xs) - 40, max(xs) + 40), vertical=False, noise=0.12, chroma=0.05)
        # folds gather into the tie-back and spread again below it
        tops = np.linspace(200, 326, 6)
        ties = np.linspace(212, 238, 6)
        feet = np.linspace(160, 280, 6)
        folds = blank()
        lit = blank()
        fd, ld = ImageDraw.Draw(folds), ImageDraw.Draw(lit)
        for i, (a, b, c) in enumerate(zip(tops, ties, feet)):
            path = [flip(p) for p in chaikin([(a, 150), (b + (a - b) * 0.4, 360), (b, 500), (c + (b - c) * 0.5, 600),
                                               (c, 766)], 3, closed=False)]
            (fd if i % 2 else ld).line(path, fill=255, width=16 if i % 2 else 12, joint="curve")
        tint(ic, folds, cm, (4, 8, 26), 0.5, 9)
        tint(ic, lit, cm, (170, 195, 245), 0.22, 9)
        tint(ic, ic.mask("rectangle", (0, 460, SIZE, 540)), cm, (4, 8, 26), 0.35, 16)  # gathered at the tie
        # gold galloon along the inner edge, then the tie-back cord and its tassel
        gal = blank()
        ImageDraw.Draw(gal).line([flip(p) for p in chaikin(CURTAIN_INNER, 3, closed=False)], fill=255, width=26,
                                 joint="curve")
        gold(ic, ic.intersect(gal, cm), ("#ecc86c", "#7a4c12"), gleam=0.7)
        # the reveal: each curtain shades the back cloth next to its inner edge
        sh = blank()
        ImageDraw.Draw(sh).line([(flip(p)[0] + 26 * -side, p[1] + 10) for p in chaikin(CURTAIN_INNER, 3, False)],
                                fill=255, width=40, joint="curve")
        tint(ic, minus(sh, cm), m, (2, 4, 14), 0.5, 12)
        cord = tube(ic, [flip(p) for p in [(204, 494), (226, 504), (246, 500)]], [16, 18, 16])
        gold(ic, cord)
        tx = flip((200, 0))[0]
        tassel = union(ic.mask("ellipse", (tx - 13, 500, tx + 13, 528)),
                       smooth_mask(ic, [(tx - 10, 522), (tx + 10, 522), (tx + 20, 590), (tx - 20, 590)], 2))
        gold(ic, tassel, ("#f0cc70", "#7a4a10"), gleam=0.7)
        for k in range(-2, 3):
            ic.line([(tx + k * 7, 540), (tx + k * 9, 588)], 3, (90, 52, 8, 170))
        whole = union(whole, cm)
    return whole


def canopy(ic: Icon, back: Image.Image) -> Image.Image:
    """Valance with a scalloped hem and gold fringe under a gilded cornice."""
    x0, x1, top, hem = 184, 816, 100, 166
    n = 6
    edge = []
    for i in range(n):
        a, b = x1 - (x1 - x0) * i / n, x1 - (x1 - x0) * (i + 1) / n
        for t in np.linspace(0, 1, 12):
            edge.append((a + (b - a) * t, hem + 26 * math.sin(math.pi * t)))
    pts = [(x0, top), (x1, top)] + edge
    val = ic.poly_mask(pts)
    # the valance's shadow on the back cloth
    tint(ic, ic.poly_mask([(x0, hem), (x1, hem), (x1, hem + 90), (x0, hem + 60)]), back, (2, 4, 16), 0.6, 18)
    ic.fill(val, "#3b5cac", "#14204c", (x0, x1 + 80), vertical=False, noise=0.12, chroma=0.05)
    tint(ic, ic.mask("rectangle", (x0, top, x1, top + 30)), val, (4, 6, 20), 0.35, 10)
    # galloon along the hem
    gal = blank()
    gd = ImageDraw.Draw(gal)
    gd.line([(x, y - 22) for x, y in edge], fill=255, width=14, joint="curve")
    gold(ic, ic.intersect(gal, val), ("#ebc76c", "#7a4c12"), gleam=0.7)
    # fringe

    def fringe(d: ImageDraw.ImageDraw) -> None:
        for j, (x, y) in enumerate(edge[::2]):
            L = 26 + 4 * math.sin(j * 1.7)
            col = (240, 200, 110, 255) if j % 2 else (168, 112, 34, 255)
            d.line([(x, y - 2), (x + 2, y + L)], fill=col, width=7)

    ic.overlay(fringe)
    fr = blank()
    ImageDraw.Draw(fr).line([(x, y + 14) for x, y in edge], fill=255, width=30)
    bevel(ic, fr, 6, (255, 240, 190), 0.0, (40, 20, 0), 0.4, 3)
    # cornice: a gilded moulded box with its lit top
    cor = ic.mask("rectangle", (x0 - 18, top - 34, x1 + 18, top + 4))
    gold(ic, cor)
    ic.line([(x0 - 18, top - 14), (x1 + 18, top - 14)], 5, (90, 56, 12, 190))
    ic.line([(x0 - 18, top - 10), (x1 + 18, top - 10)], 3, (255, 236, 170, 160))
    lid = ic.poly_mask([(x0 - 8, top - 48), (x1 + 8, top - 48), (x1 + 18, top - 34), (x0 - 18, top - 34)])
    ic.fill(lid, "#fbe7a4", "#d8ac52", (top - 48, top - 34), noise=0.12)
    return union(val, cor, lid)


# ---------------------------------------------------------------- the throne
def throne_masks(ic: Icon) -> dict:
    m = {}
    m["back"] = smooth_mask(ic, mirror([(374, 600), (372, 430), (368, 338), (388, 316), (430, 304), (466, 290),
                                        (490, 270)]))
    m["panel"] = smooth_mask(ic, mirror([(404, 588), (404, 430), (402, 360), (428, 342), (468, 330), (494, 316)]))
    m["crest"] = smooth_mask(ic, [(432, 286), (440, 252), (464, 222), (500, 206), (536, 222), (560, 252), (568, 286),
                                  (500, 296)], 3)
    m["scrolls"] = union(*(ic.mask("ellipse", (x - 22, 268, x + 22, 306)) for x in (430, 570)))
    m["finials"] = union(*(union(ic.mask("rectangle", (x - 9, 296, x + 9, 330)),
                                 ic.mask("ellipse", (x - 21, 262, x + 21, 304))) for x in (380, 620)))
    arm_l = tube(ic, [(382, 470), (356, 486), (334, 514), (322, 548)], [34, 34, 36, 44])
    post_l = tube(ic, [(326, 560), (328, 598), (342, 632), (356, 660)], [30, 26, 24, 28])
    pad_l = tube(ic, [(384, 462), (358, 476), (340, 500), (330, 524)], [26, 26, 26, 22])
    m["arms"] = union(arm_l, post_l, arm_l.transpose(Image.FLIP_LEFT_RIGHT), post_l.transpose(Image.FLIP_LEFT_RIGHT))
    m["pads"] = union(pad_l, pad_l.transpose(Image.FLIP_LEFT_RIGHT))
    m["scroll_ends"] = union(*(ic.mask("ellipse", (x - 26, 532, x + 26, 582)) for x in (322, 678)))
    m["cushion"] = smooth_mask(ic, [(362, 604), (380, 582), (500, 576), (620, 582), (638, 604), (648, 640), (622, 664),
                                    (500, 670), (378, 664), (352, 640)], 4)
    m["apron"] = smooth_mask(ic, [(346, 652), (654, 652), (650, 694), (600, 700), (540, 704), (500, 716), (460, 704),
                                  (400, 700), (350, 694)], 3)
    # cabriole legs: swelling knee, slim ankle, lion's paw
    leg_l = ic.poly_mask(chaikin([(352, 684), (384, 684), (380, 706), (366, 728), (362, 752), (360, 772), (340, 774),
                                  (342, 750), (338, 724), (330, 704)], 3))
    paw = smooth_mask(ic, [(318, 798), (312, 780), (326, 764), (352, 762), (366, 774), (364, 798)], 3)
    m["legs"] = union(leg_l, leg_l.transpose(Image.FLIP_LEFT_RIGHT))
    m["feet"] = union(paw, paw.transpose(Image.FLIP_LEFT_RIGHT))
    back_leg = tube(ic, [(408, 696), (404, 730), (400, 760)], [22, 16, 22])
    m["back_legs"] = union(back_leg, back_leg.transpose(Image.FLIP_LEFT_RIGHT))
    m["all"] = union(*m.values())
    return m


def tufting(ic: Icon, panel: Image.Image) -> None:
    """Buttoned upholstery: a diamond lattice of creases with dimpled buttons (texture only)."""
    x0, y0, x1, y1 = bbox(panel)
    pts = []
    for r, y in enumerate(np.arange(y0 + 54, y1 - 20, 52)):
        for x in np.arange(x0 + 30 + (r % 2) * 32, x1 - 10, 64):
            pts.append((x, y))
    crease = blank()
    cd = ImageDraw.Draw(crease)
    for x, y in pts:
        for dx, dy in ((32, 52), (-32, 52)):
            cd.line([(x, y), (x + dx, y + dy)], fill=255, width=5)
    tint(ic, crease, panel, (30, 0, 6), 0.4, 2)
    puffs = blank()
    pd = ImageDraw.Draw(puffs)
    for x, y in pts:
        pd.ellipse((x - 18, y + 8, x + 10, y + 34), fill=255)
    tint(ic, puffs, panel, (255, 160, 150), 0.18, 8)
    for x, y in pts:
        tint(ic, ic.mask("ellipse", (x - 8, y - 7, x + 8, y + 7)), panel, (40, 0, 8), 0.65, 2)
        tint(ic, ic.mask("ellipse", (x - 6, y - 6, x + 1, y)), panel, (255, 210, 150), 0.6, 1)


def throne(ic: Icon, m: dict) -> None:
    gold(ic, m["back_legs"], GOLD_DIM, gleam=0.4)
    tint(ic, m["back_legs"], m["back_legs"], (20, 10, 0), 0.3)
    # back frame and its velvet panel (sunk: the frame shades its upper left)
    gold(ic, m["back"])
    velvet(ic, m["panel"])
    tufting(ic, m["panel"])
    bevel(ic, m["panel"], 14, (30, 0, 6), 0.55, (255, 170, 150), 0.2, 6)
    # carved beading around the frame
    bead = minus(m["back"], m["panel"].filter(ImageFilter.MaxFilter(13)))
    beads = blank()
    bd = ImageDraw.Draw(beads)
    outline_pts = chaikin(mirror([(388, 596), (388, 430), (385, 348), (408, 328), (448, 316), (480, 302),
                                  (497, 290)]), 4)
    for x, y in outline_pts[::3]:
        bd.ellipse((x - 4, y - 4, x + 4, y + 4), fill=255)
    tint(ic, beads, bead, (255, 244, 200), 0.45, 1)
    # crest, scrolls and finials
    gold(ic, m["scrolls"])
    for x in (430, 570):
        rosette(ic, x, 287, 11)
    gold(ic, m["crest"])
    for a in np.linspace(205, 335, 9):
        r = math.radians(a)
        ic.line([(CX, 290), (CX + math.cos(r) * 62, 290 + math.sin(r) * 78)], 4, (100, 60, 10, 170))
    tint(ic, ic.mask("ellipse", (CX - 20, 278, CX + 20, 300)), m["crest"], (60, 34, 4), 0.5, 2)
    gold(ic, m["finials"])
    # shadow of the cushion and arms on the back panel
    tint(ic, m["cushion"].transform(m["cushion"].size, Image.AFFINE, (1, 0, -14, 0, 1, 22)), m["panel"],
         (20, 0, 4), 0.55, 10)
    # arms, then their red pads and scroll ends
    gold(ic, m["arms"])
    velvet(ic, m["pads"], RED)
    gold(ic, m["scroll_ends"])
    for x, sg in ((322, -1), (678, 1)):
        volute(ic, x, 557, 20, sg)
    # seat cushion with gold piping and tassels
    velvet(ic, m["cushion"], ("#d23a36", "#520a12"))
    top = ic.intersect(m["cushion"], ic.mask("rectangle", (0, 0, SIZE, 622)))
    tint(ic, top, m["cushion"], (255, 190, 170), 0.18, 10)
    pipe = blank()
    ImageDraw.Draw(pipe).line(chaikin([(360, 640), (380, 656), (500, 662), (620, 656), (640, 640)], 3, False),
                              fill=255, width=9, joint="curve")
    gold(ic, pipe, ("#f2d27a", "#8a5716"), gleam=0.7)
    # apron (the cushion's shadow on it), legs and feet
    gold(ic, m["apron"])
    tint(ic, m["cushion"].transform(m["cushion"].size, Image.AFFINE, (1, 0, -6, 0, 1, -16)), m["apron"],
         (40, 18, 0), 0.45, 8)
    tint(ic, ic.mask("ellipse", (CX - 30, 670, CX + 30, 706)), m["apron"], (60, 34, 4), 0.35, 4)
    ic.overlay(lambda d: d.ellipse((CX - 18, 676, CX + 18, 700), outline=(255, 236, 170, 190), width=4))
    gold(ic, m["legs"])
    for x, sg in ((356, -1), (644, 1)):  # acanthus scroll on the knee
        volute(ic, x, 704, 13, sg)
    gold(ic, m["feet"])
    for x in (330, 344, 670, 656):  # toes
        ic.line([(x, 782), (x - 2, 796)], 4, (70, 36, 4, 200))
    for x in (352, 648):  # tassels at the cushion's front corners
        t = smooth_mask(ic, [(x - 8, 652), (x + 8, 652), (x + 14, 690), (x - 14, 690)], 2)
        gold(ic, t, ("#f0cc70", "#7a4a10"), gleam=0.6)


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 0.92, "gamma": 0.72, "light": 0.12, "rim": 0.22, "soften": 1.0})
    back = cloth(ic)
    canopy(ic, back)
    floor = dais(ic)
    # the throne is painted on its own canvas and set in a little larger, standing on the dais
    ti = Icon(seed=SEED + 1)
    m = throne_masks(ti)
    throne(ti, m)
    s, ax, ay = THRONE_SCALE, CX, 786
    grow = (1 / s, 0, ax - ax / s, 0, 1 / s, ay - ay / s)
    layer = ti.image.transform(ti.image.size, Image.AFFINE, grow, Image.BICUBIC)
    shape = m["all"].transform(m["all"].size, Image.AFFINE, grow, Image.BILINEAR)
    # contact shadow on the dais, cast shadow on the back cloth (light from the upper left)
    tint(ic, ic.mask("ellipse", (CX - 210, 752, CX + 230, 808)), floor, (20, 12, 6), 0.55, 14)
    cast = shape.transform(shape.size, Image.AFFINE, (1, 0, -46, 0, 1, -30))
    tint(ic, cast, back, (2, 4, 14), 0.55, 14)
    tint(ic, ic.mask("rectangle", (0, 730, SIZE, 760)), floor, (20, 12, 6), 0.35, 8)  # where cloth meets dais
    ic.image.alpha_composite(layer)


THRONE_SCALE = 1.1
