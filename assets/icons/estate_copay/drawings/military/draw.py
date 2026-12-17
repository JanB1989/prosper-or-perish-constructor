"""Army Works (military): an armoury weapon rack with two halberds and a pike, a morion helmet in front.

Modifier icon for "Army Works Cost, Paid by the <Estate>" (barracks, armory, conscription centre,
city guard, cantonments, regimental camps ...). The identity is the row of polished steel polearm
heads with red tassels above the rack's crossbar and the crested, boat-brimmed morion: the armoury
and its soldiers, without a soldier figure (vanilla) or a gun (Arms and Tool Works: cannon + hammer).
The shared finish (modicon.py) adds the coin stack in the bottom-right corner.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SEED = 11

LINE_STEEL = (26, 28, 32, 210)
LINE_WOOD = (38, 22, 12, 190)


# ---------------------------------------------------------------- helpers
def union(*masks):
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a, b):
    return Image.fromarray(((np.asarray(a) > 0) & (np.asarray(b) == 0)).astype("uint8") * 255)


def tint(ic, mask, clip, color, alpha, blur=0):
    """Blurred colour patch kept inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def strip(p0, p1, w0, w1=None):
    """Quadrilateral band from p0 to p1, width w0 at p0 and w1 at p1."""
    w1 = w0 if w1 is None else w1
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    return [(x0 - nx * w0 / 2, y0 - ny * w0 / 2), (x1 - nx * w1 / 2, y1 - ny * w1 / 2),
            (x1 + nx * w1 / 2, y1 + ny * w1 / 2), (x0 + nx * w0 / 2, y0 + ny * w0 / 2)]


def steel_plate(ic, pts, light, r, hi="#f1f5f7", lo="#35485c", edge=True):
    """Flat polished steel: radial sheen from ``light`` outwards."""
    m = ic.poly_mask(pts)
    ic.fill(m, hi, lo, radial=(light[0], light[1], r), noise=0.07, chroma=0.03)
    if edge:
        ic.outline(pts, 4, LINE_STEEL)
    return m


def ridged(ic, pts, axis_top, axis_bot, hi="#eef3f6", mid="#9eb0bf", lo="#2f4054"):
    """Diamond-section steel (spike, pike point): lit left half, dark right half, bright ridge."""
    m = ic.poly_mask(pts)
    ys = [p[1] for p in pts]
    ic.fill(m, hi, mid, (min(ys), max(ys)), noise=0.06, chroma=0.03)
    (tx, ty), (bx, by) = axis_top, axis_bot
    right = ic.poly_mask([(tx, ty - 400), (tx + 400, ty - 400), (bx + 400, by + 400), (bx, by + 400)])
    tint(ic, right, m, (16, 22, 30), 0.55, 2)
    ic.line([(tx, ty + 6), (bx, by)], 4, (255, 255, 255, 170))
    ic.outline(pts, 4, LINE_STEEL)
    return m


def wood_pole(ic, p0, p1, w, c1="#cc8a4c", c2="#4c2a12"):
    """Round turned shaft: lit left, dark right, a highlight stripe and grain."""
    pts = strip(p0, p1, w)
    m = ic.poly_mask(pts)
    xs = [p[0] for p in pts]
    ic.fill(m, c1, c2, (min(xs), max(xs)), vertical=False, noise=0.14)
    (x0, y0), (x1, y1) = p0, p1
    ic.line([(x0 - w * 0.2, y0), (x1 - w * 0.2, y1)], max(3, int(w * 0.16)), (255, 226, 180, 95))
    ic.line([(x0 + w * 0.33, y0), (x1 + w * 0.33, y1)], max(3, int(w * 0.18)), (26, 12, 4, 90))
    R = ic.random
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(5):
        f = R.uniform(-0.3, 0.3)
        a, b = R.uniform(0, 0.5), R.uniform(0.5, 1)
        d.line([(x0 + (x1 - x0) * a + f * w, y0 + (y1 - y0) * a), (x0 + (x1 - x0) * b + f * w, y0 + (y1 - y0) * b)],
               fill=(50, 26, 10, 70), width=2)
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)
    ic.outline(pts, 4, LINE_WOOD)
    return m


def timber(ic, box, c1="#a46f40", c2="#4f2f17", top=None, top_c=("#c89462", "#8e6036")):
    """Squared rack timber: front face with grain, optional lit top face (seen from slightly above)."""
    x0, y0, x1, y1 = box
    m = ic.mask("rectangle", box)
    ic.fill(m, c1, c2, (y0, y1), noise=0.18)
    R = ic.random
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    horizontal = (x1 - x0) > (y1 - y0)
    for _ in range(7 if horizontal else 5):
        if horizontal:
            y = R.uniform(y0 + 6, y1 - 6)
            a = R.uniform(x0, x1 - 120)
            d.line([(a, y), (a + R.uniform(80, 260), y + R.uniform(-3, 3))], fill=(44, 24, 10, 80), width=3)
        else:
            x = R.uniform(x0 + 6, x1 - 6)
            a = R.uniform(y0, y1 - 120)
            d.line([(x, a), (x + R.uniform(-3, 3), a + R.uniform(80, 260))], fill=(44, 24, 10, 80), width=3)
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)
    # lit upper-left edge, dark lower-right edge
    ic.line([(x0 + 3, y1), (x0 + 3, y0 + 3), (x1, y0 + 3)], 5, (255, 226, 186, 90))
    ic.line([(x0, y1 - 3), (x1 - 3, y1 - 3), (x1 - 3, y0)], 6, (20, 10, 4, 110))
    ic.outline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 4, LINE_WOOD)
    if top:
        tp = [(x0 + top, y0 - top), (x1 + top * 0.2, y0 - top), (x1, y0), (x0, y0)]
        tm = ic.poly_mask(tp)
        ic.fill(tm, top_c[0], top_c[1], (x0, x1), vertical=False, noise=0.15)
        ic.outline(tp, 4, LINE_WOOD)
    return m


def tassel(ic, cx, y, w=96, h=124, red=("#de3424", "#600c06")):
    """Red silk tassel hanging from a gilt cord ring round the socket."""
    R = ic.random
    body = [(cx - w * 0.32, y), (cx + w * 0.32, y), (cx + w * 0.52, y + h * 0.75), (cx + w * 0.4, y + h),
            (cx - w * 0.42, y + h * 0.98), (cx - w * 0.52, y + h * 0.72)]
    m = ic.poly_mask(body)
    ic.fill(m, red[0], red[1], radial=(cx - w * 0.35, y + h * 0.1, h * 1.15), noise=0.18, chroma=0.06)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for k in range(12):
        x = cx - w * 0.45 + k * w * 0.9 / 11 + R.uniform(-3, 3)
        d.line([(x, y + h * 0.25), (x + R.uniform(-4, 4), y + h * R.uniform(0.85, 1.0))],
               fill=(40, 4, 2, 120) if k % 2 else (255, 170, 150, 70), width=3)
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)
    tint(ic, ic.mask("rectangle", (cx + w * 0.05, y, cx + w, y + h)), m, (30, 0, 0), 0.35, 10)
    ic.outline(body, 4, (40, 6, 4, 200))
    # gilt binding knot
    kb = (cx - w * 0.36, y - 12, cx + w * 0.36, y + 22)
    km = ic.mask("ellipse", kb)
    ic.fill(km, "#f4d27a", "#8c5c16", radial=(kb[0] + 10, kb[1] + 4, w * 0.8), noise=0.12)
    ic.overlay(lambda d: d.ellipse(kb, outline=(52, 32, 8, 210), width=4))


def socket(ic, P, top, bot, w0=40, w1=34):
    """Steel socket with collar rings, in local coordinates through ``P``."""
    pts = P([(-w0 / 2, top), (w0 / 2, top), (w1 / 2, bot), (-w1 / 2, bot)])
    xs = [p[0] for p in pts]
    m = ic.poly_mask(pts)
    ic.fill(m, "#dfe6ea", "#2f3f50", (min(xs), max(xs)), vertical=False, noise=0.06)
    ic.outline(pts, 4, LINE_STEEL)
    for yy, ww in ((top + 6, w0 + 10), (bot - 4, w1 + 8)):
        ring = P([(-ww / 2, yy - 7), (ww / 2, yy - 7), (ww / 2, yy + 7), (-ww / 2, yy + 7)])
        rx = [p[0] for p in ring]
        ic.fill(ic.poly_mask(ring), "#f0f4f6", "#283646", (min(rx), max(rx)), vertical=False, noise=0.05)
        ic.outline(ring, 3, LINE_STEEL)


def halberd(ic, x, ys, length, face=-1, lean=0.0, tassel_on=True):
    """Halberd standing in the rack: spike, axe blade towards ``face`` (-1 left), back beak, socket, shaft."""
    s = face * -1  # local blade drawn towards -x; s flips it

    def P(local):
        return ic.rotate([(px * s, py) for px, py in local], (x, ys), lean)

    wood_pole(ic, P([(0, 30)])[0], P([(0, length)])[0], 38)
    # langets down the shaft
    for lx in (-7,):
        lg = P([(lx - 6, 40), (lx + 6, 40), (lx + 5, 200), (lx - 5, 200)])
        steel_plate(ic, lg, P([(lx - 6, 40)])[0], 200, hi="#e6ecef", lo="#45586a")
    # axe blade
    blade = P([(-14, -134), (-45, -138), (-85, -152), (-120, -176), (-146, -214), (-152, -184), (-158, -144),
               (-160, -102), (-155, -62), (-144, -30), (-128, -6), (-104, -26), (-70, -42), (-40, -48),
               (-14, -46)])
    bx = [p[0] for p in blade]
    by = [p[1] for p in blade]
    bm = steel_plate(ic, blade, (min(bx) + 10, min(by)), 210)
    # bevelled cutting edge: bright inside the edge, a darker band behind it
    edge_line = P([(-144, -202), (-148, -180), (-152, -142), (-153, -102), (-148, -64), (-138, -34), (-127, -15)])
    ic.line(edge_line, 9, (255, 255, 255, 160))
    inner = P([(-122, -170), (-130, -138), (-133, -100), (-128, -64), (-118, -36)])
    ic.line(inner, 12, (30, 40, 50, 80))
    # back beak, hooked down
    beak = P([(12, -138), (46, -136), (78, -124), (100, -100), (110, -62), (90, -80), (66, -96), (40, -102),
              (12, -100)])
    kx = [p[0] for p in beak]
    ky = [p[1] for p in beak]
    steel_plate(ic, beak, (min(kx), min(ky)), 170)
    # central spike, over the joins
    spike = P([(-17, -20), (-15, -150), (-10, -205), (0, -290), (10, -205), (15, -150), (17, -20)])
    ridged(ic, spike, P([(0, -286)])[0], P([(0, -20)])[0])
    socket(ic, P, -26, 46)
    if tassel_on:
        tx, ty = P([(0, 46)])[0]
        tassel(ic, tx, ty + 8)
    return bm


def pike(ic, x, ys, length, lean=0.0, tassel_on=False):
    def P(local):
        return ic.rotate(list(local), (x, ys), lean)

    wood_pole(ic, P([(0, 30)])[0], P([(0, length)])[0], 34, c1="#c4824a", c2="#46260f")
    for lx in (-6,):
        lg = P([(lx - 5, 40), (lx + 5, 40), (lx + 4, 240), (lx - 4, 240)])
        steel_plate(ic, lg, P([(lx - 5, 40)])[0], 220, hi="#e6ecef", lo="#45586a")
    leaf = P([(0, -238), (20, -186), (31, -128), (29, -72), (16, -26), (-16, -26), (-29, -72), (-31, -128),
              (-20, -186)])
    ridged(ic, leaf, P([(0, -234)])[0], P([(0, -26)])[0])
    socket(ic, P, -28, 40, 34, 30)
    if tassel_on:
        tx, ty = P([(0, 40)])[0]
        tassel(ic, tx, ty + 8, 84, 110)


def morion(ic, cx, y0, W):
    """Crested morion seen from the side and a little above: steel comb, round skull, boat brim."""
    ts = np.linspace(-1, 1, 61)
    hfront, hback = 0.23, 0.29

    def lower(t):
        h = hfront if t < 0 else hback
        return cx + 0.5 * W * t, y0 - h * W * abs(t) ** 2.1

    def upper(t):
        x, y = lower(t)
        return x * 0.995 + cx * 0.005, y - 0.13 * W * (1 - abs(t) ** 1.8) - 0.035 * W * (1 - abs(t) ** 6)

    low = [lower(t) for t in ts]
    up = [upper(t) for t in ts]
    brim_pts = low + up[::-1]
    above_low = ic.poly_mask(low + [(cx + 0.6 * W, y0 - 2 * W), (cx - 0.6 * W, y0 - 2 * W)])

    # cast shadow onto the rack behind (down and right)
    sh = ic.mask("ellipse", (cx - 0.15 * W, y0 - 0.5 * W, cx + 0.72 * W, y0 + 0.06 * W))
    ic.shade(sh, (14, 8, 4), 0.55, blur=26)

    # comb: a flat fin in the view plane, behind the near half of the skull
    # profile: rises steeply from the brow, a high rounded crest, a longer slope to the nape
    ang = np.linspace(math.pi, 0, 40)
    crest = [(cx + 0.235 * W * math.cos(a) - 0.035 * W * math.sin(a) ** 3,
              y0 - 0.30 * W - 0.41 * W * math.sin(a) ** 1.1) for a in ang]
    comb_pts = crest + [(cx + 0.22 * W, y0 - 0.1 * W), (cx - 0.25 * W, y0 - 0.1 * W)]
    comb = ic.poly_mask(comb_pts)
    # a flat plate: one even mid tone (darker than the lit skull) with a soft sheen to the upper left
    ic.fill(comb, "#a6b6c4", "#3a4c5e", radial=(cx - 0.16 * W, y0 - 0.66 * W, 0.5 * W), noise=0.07, chroma=0.03)
    # rolled edge: a bright bead just inside the crest, a dark one outside it
    bead = [(x + (cx - x) * 0.07, y + 0.028 * W) for x, y in crest[2:-2]]
    ic.line(crest[1:-1], 10, (26, 30, 36, 235))
    ic.line(bead[:22], 9, (255, 255, 255, 220))
    ic.line(bead[21:], 7, (176, 186, 194, 200))
    # embossed ribs fanning on the plate (etched comb), texture only
    for k in range(3):
        f = 0.35 + k * 0.2
        p0 = (cx - 0.12 * W + k * 0.1 * W, y0 - 0.44 * W)
        p1 = (cx - 0.14 * W + k * 0.12 * W, y0 - (0.44 + 0.2 * f) * W)
        ic.line([p0, p1], 4, (255, 255, 255, 60))

    # skull
    sk_box = (cx - 0.31 * W, y0 - 0.47 * W, cx + 0.32 * W, y0 + 0.20 * W)
    skull = ic.intersect(ic.mask("ellipse", sk_box), above_low)
    ic.fill(skull, "#eef2f4", "#1e2c3c", radial=(cx - 0.17 * W, y0 - 0.38 * W, 0.56 * W), noise=0.07, chroma=0.03)
    # core shadow on the right, reflected warm light at the rim
    core = ic.mask("ellipse", (cx + 0.02 * W, y0 - 0.44 * W, cx + 0.44 * W, y0 + 0.16 * W))
    tint(ic, core, skull, (10, 14, 20), 0.5, 18)
    rimm = minus(skull, ic.mask("ellipse", (sk_box[0] - 0.02 * W, sk_box[1] - 0.03 * W, sk_box[2] - 0.05 * W,
                                            sk_box[3] - 0.02 * W)))
    tint(ic, rimm, skull, (214, 160, 104), 0.5, 4)
    # the warm room reflected low on the skull, then the specular highlight
    band = ic.mask("ellipse", (cx - 0.30 * W, y0 - 0.22 * W, cx + 0.30 * W, y0 + 0.02 * W))
    tint(ic, band, skull, (150, 96, 52), 0.38, 12)
    spec = ic.mask("ellipse", (cx - 0.22 * W, y0 - 0.40 * W, cx - 0.06 * W, y0 - 0.30 * W))
    tint(ic, spec, skull, (255, 255, 255), 0.95, 9)
    spec2 = ic.mask("ellipse", (cx - 0.25 * W, y0 - 0.30 * W, cx - 0.19 * W, y0 - 0.20 * W))
    tint(ic, spec2, skull, (255, 255, 255), 0.55, 6)
    # where the comb meets the skull: a firm dark seam
    ic.overlay(lambda d: d.arc(sk_box, 190, 352, fill=(22, 26, 32, 235), width=9))

    # gilt band with brass rivets along the skull's foot
    band_low = [(x, y - 0.035 * W) for x, y in up if abs(x - cx) <= 0.315 * W]
    band_up = [(x, y - 0.075 * W) for x, y in band_low]
    gilt = ic.intersect(ic.poly_mask(band_low + band_up[::-1]), skull)
    ic.fill(gilt, "#f0c868", "#7a4c10", radial=(cx - 0.3 * W, y0 - 0.3 * W, 0.7 * W), noise=0.12)
    for k in range(7):
        t = -0.82 + k * 1.64 / 6
        px = cx + 0.5 * W * t * 0.6
        idx = int(np.argmin([abs(p[0] - px) for p in band_low]))
        rx, ry = band_low[idx][0], band_low[idx][1] - 0.037 * W
        r = 0.016 * W
        rb = (rx - r, ry - r, rx + r, ry + r)
        ic.fill(ic.mask("ellipse", rb), "#fff0b8", "#6a400c", radial=(rx - r * 0.5, ry - r * 0.5, r * 2.2), noise=0.05)

    # brim
    bm = ic.poly_mask(brim_pts)
    ic.fill(bm, "#e4eaee", "#2a3a4c", radial=(cx - 0.46 * W, y0 - 0.26 * W, 1.0 * W), noise=0.07, chroma=0.03)
    # the skull shades the brim where it sits on it; the turned-down edge catches a rim of light
    seam = [(x, y + 4) for x, y in up if abs(x - cx) <= 0.33 * W]
    tint(ic, ic.poly_mask(seam + [(x, y + 0.06 * W) for x, y in seam[::-1]]), bm, (12, 16, 22), 0.45, 10)
    rolled = [(x, y - 8) for x, y in low[2:-2]]
    ic.line(rolled, 12, (238, 244, 246, 190))
    ic.line([(x, y + 1) for x, y in low[4:-4]], 6, (20, 24, 30, 160))
    tint(ic, ic.mask("rectangle", (cx + 0.05 * W, y0 - W, cx + W, y0 + 20)), bm, (10, 14, 20), 0.30, 30)
    tint(ic, ic.mask("ellipse", (cx - 0.52 * W, y0 - 0.32 * W, cx - 0.30 * W, y0 - 0.12 * W)), bm,
         (255, 255, 255), 0.6, 10)
    ic.outline(brim_pts, 6, LINE_STEEL)


def draw(icon):
    ic = icon
    FLOOR = 912
    # ---- rack uprights and back rail (behind the weapons)
    for x0 in (196, 726):
        timber(ic, (x0, 452, x0 + 54, FLOOR), "#b0622e", "#4e200a")
        cap = (x0 - 6, 424, x0 + 60, 470)
        ic.fill(ic.mask("ellipse", cap), "#cc8e58", "#5a3016", radial=(x0, 428, 80), noise=0.15)
        ic.overlay(lambda d, cap=cap: d.ellipse(cap, outline=LINE_WOOD, width=4))
    timber(ic, (230, 780, 750, 812), "#8a4a1e", "#3e1c08")

    # ---- the weapons, back to front
    pike(ic, 480, 270, 620, lean=-1.0, tassel_on=True)
    halberd(ic, 326, 350, 540, face=-1, lean=-2.5)
    halberd(ic, 636, 368, 522, face=1, lean=2.0)

    # ---- crossbar in front of the shafts, with its shadow on them
    shadow = ic.mask("rectangle", (180, 520, 800, 556))
    ic.shade(shadow, (14, 8, 4), 0.55, blur=10)
    timber(ic, (178, 478, 802, 528), "#c4763a", "#622c0e", top=16, top_c=("#d29a62", "#94602e"))

    # ---- trough at the foot
    ic.shade(ic.mask("rectangle", (200, 828, 790, 860)), (14, 8, 4), 0.5, blur=10)
    timber(ic, (184, 850, 798, FLOOR), "#ba6e36", "#52240c", top=22, top_c=("#d29a62", "#94602e"))
    for x0 in (170, 752):
        timber(ic, (x0, FLOOR - 4, x0 + 82, FLOOR + 22), "#8e5630", "#3c200c")

    # ---- the morion on the trough, front left
    morion(ic, 306, 884, 530)

    icon.grade = {"mute": 1.0, "gamma": 0.73, "light": 0.12, "rim": 0.22, "soften": 1.0}
