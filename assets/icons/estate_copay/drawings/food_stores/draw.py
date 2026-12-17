"""Co-payment modifier icon for the building group food_stores ("Kitchen and Store Cost, Paid by ...").

Cookshop, Public Kitchen, Tavern, Granary, Grange, Village Granary, Grain House: the kitchens and the
food stores. Still life: a big hammered copper stockpot full of stew with a wooden ladle and rising
steam (the kitchen), an open burlap sack heaped with grain behind it (the store), a round crusty
loaf in front. Distinct from Victualling (casks and crates on a pallet) and Drink Trades (alembic).

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/food_stores/draw.py

Helpers adapted from the Public Kitchen / Cookshop drawings (tint, union, smoke puffs) plus local
ones: Pot, grain_sack, loaf, ladle, steam.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon

SEED = 23
S = 1024
IRON = (38, 34, 32)


# ---------------------------------------------------------------- generic helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.subtract(a, b)


def shift(mask: Image.Image, dx: float, dy: float) -> Image.Image:
    return ImageChops.offset(mask, int(dx), int(dy))


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def ell(cx, cy, a, b, t0=0.0, t1=2 * math.pi, n=48):
    return [(cx + a * math.cos(t), cy + b * math.sin(t)) for t in np.linspace(t0, t1, n)]


def hexrgb(color):
    h = color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def speckle(ic: Icon, clip: Image.Image, box, n, rmin, rmax, colors, flat=0.7) -> None:
    """Many small dabs (grains, glints) blended inside ``clip``."""
    x0, y0, x1, y1 = box
    rnd = ic.random.uniform

    def paint(d):
        for _ in range(n):
            x, y, r = rnd(x0, x1), rnd(y0, y1), rnd(rmin, rmax)
            d.ellipse((x - r, y - r * flat, x + r, y + r * flat), fill=ic.random.choice(colors))

    ic.overlay(paint, clip)


# ---------------------------------------------------------------- grain sack (behind)
def grain_sack(ic: Icon, cx, base, w, h) -> Image.Image:
    """Big burlap sack with a rolled-down cuff, heaped with golden grain. Returns the sack mask."""
    top = base - h
    knots = [(0, 0.44), (0.08, 0.46), (0.3, 0.49), (0.6, 0.53), (0.88, 0.53), (1, 0.48)]
    ss = np.linspace(0, 1, 40)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots]) * w
    left = [(cx - v + ic.random.uniform(-3, 3), top + h * s) for s, v in zip(ss, hw)]
    right = [(cx + v + ic.random.uniform(-3, 3), top + h * s) for s, v in zip(ss[::-1], hw[::-1])]
    bot = ell(cx, base, hw[-1], 26, 0.05, math.pi - 0.05, 20)[::-1]
    pts = left + bot + right
    m = ic.poly_mask(pts)
    ic.fill(m, "#e4c98e", "#6a4824", radial=(cx - w * 0.32, top + h * 0.2, w * 1.1), noise=0.22, chroma=0.05)

    def weave(d):  # coarse burlap, faint
        for y in np.arange(top, base + 30, 9):
            d.line([(cx - w, y), (cx + w, y + 4)], fill=(70, 46, 20, 26), width=3)
        for x in np.arange(cx - w, cx + w, 9):
            d.line([(x, top), (x + 6, base + 30)], fill=(255, 236, 196, 18), width=3)

    ic.overlay(weave, m)
    folds = Image.new("L", (S, S), 0)
    fd = ImageDraw.Draw(folds)
    for f, k in ((-0.26, 1.0), (0.0, 0.7), (0.24, 1.0)):
        x = cx + w * f
        fd.line([(x, top + h * 0.2), (x + w * 0.06, top + h * 0.55), (x + w * 0.02, base - 10)], fill=255,
                width=int(16 * k))
    tint(ic, folds, m, (40, 24, 8), 0.30, 10)
    tint(ic, ic.mask("rectangle", (cx + w * 0.14, top, cx + w, base + 40)), m, (24, 12, 2), 0.40, 30)
    tint(ic, ic.mask("rectangle", (cx - w, base - h * 0.18, cx + w, base + 40)), m, (24, 12, 2), 0.35, 18)
    ic.outline(pts, 5, (60, 40, 18, 190))

    # cuff: the opening, the dark inside, the grain heap, then the front lip over the heap's foot
    ra, rb = hw[0] + 14, 44
    oy = top + 6
    outer = ic.mask("ellipse", (cx - ra, oy - rb, cx + ra, oy + rb))
    ic.fill(outer, "#f0dcaa", "#8a6a3e", radial=(cx - ra * 0.5, oy - rb, ra * 1.7), noise=0.18)
    ia, ib = ra - 30, rb - 16
    inner = ic.mask("ellipse", (cx - ia, oy - ib, cx + ia, oy + ib))
    ic.fill(inner, "#3c2810", "#1e1206", (oy - ib, oy + ib), noise=0.1)
    heap = ell(cx, oy, ia, ib, 0, math.pi, 20)
    heap += [(cx - ia, oy), (cx - ia * 0.8, oy - 34), (cx - ia * 0.45, oy - 66), (cx - ia * 0.05, oy - 80),
             (cx + ia * 0.35, oy - 70), (cx + ia * 0.72, oy - 40), (cx + ia, oy)]
    hm = ic.poly_mask(heap)
    ic.fill(hm, "#ffd877", "#94601c", radial=(cx - ia * 0.4, oy - 80, ia * 1.6), noise=0.22, chroma=0.06)
    speckle(ic, hm, (cx - ia, oy - 85, cx + ia, oy + ib), 520, 5, 8,
            [(255, 240, 175, 140), (120, 70, 16, 110), (196, 134, 40, 100)], 0.55)
    tint(ic, ic.mask("rectangle", (cx + ia * 0.25, oy - 90, cx + ia, oy + ib)), hm, (70, 34, 0), 0.32, 20)
    ic.outline(heap[19:], 4, (110, 70, 20, 150))
    lip = ic.intersect(minus(outer, shift(inner, 0, -6)), ic.mask("rectangle", (0, oy - 4, S, S)))
    ic.fill(lip, "#f2dfae", "#7c5e34", span=(oy, oy + rb), noise=0.18)
    tint(ic, ic.mask("ellipse", (cx - ra, oy + rb * 0.4, cx + ra, oy + rb * 1.5)), lip, (40, 24, 8), 0.4, 8)
    ic.overlay(lambda d: d.arc((cx - ra, oy - rb, cx + ra, oy + rb), 0, 180, fill=(60, 40, 18, 180), width=5))
    ic.overlay(lambda d: d.arc((cx - ia, oy - ib - 6, cx + ia, oy + ib - 6), 10, 170, fill=(255, 244, 210, 120),
                               width=4))
    return m


# ---------------------------------------------------------------- copper stockpot
class Pot:
    def __init__(self, ic: Icon, cx, base, w, h):
        self.ic, self.cx, self.base, self.w, self.h = ic, cx, base, w, h
        self.top = base - h
        knots = [(0, 0.445), (0.07, 0.47), (0.22, 0.505), (0.5, 0.525), (0.78, 0.495), (0.93, 0.42), (1.0, 0.32)]
        self.ks, self.kv = [k[0] for k in knots], [k[1] for k in knots]
        ss = np.linspace(0, 1, 44)
        hw = np.interp(ss, self.ks, self.kv) * w
        self.a_rim = hw[0]
        self.ry = 0.118 * w
        left = [(cx - v, self.top + h * s) for s, v in zip(ss, hw)]
        right = [(cx + v, self.top + h * s) for s, v in zip(ss[::-1], hw[::-1])]
        bw = hw[-1]
        bot = ell(cx, base, bw, self.ry * bw / self.a_rim, math.pi, 0, 24)
        self.body_pts = left + bot[1:-1] + right
        self.body = ic.poly_mask(self.body_pts)
        ao = self.a_rim + 0.022 * w
        self.rim_box = (cx - ao, self.top - self.ry * ao / self.a_rim, cx + ao, self.top + self.ry * ao / self.a_rim)
        self.silhouette = union(self.body, ic.mask("ellipse", self.rim_box))

    def hw(self, s):
        return float(np.interp(s, self.ks, self.kv)) * self.w

    def band(self, s, n=40):
        """Front half of the horizontal ring at height ``s`` (left to right)."""
        a = self.hw(s)
        return ell(self.cx, self.top + self.h * s, a, self.ry * a / self.a_rim, math.pi, 0, n)

    def paint_body(self) -> None:
        ic, cx, w, h, top, base = self.ic, self.cx, self.w, self.h, self.top, self.base
        m = self.body
        ic.fill(m, "#ff9c4e", "#641604", span=(cx - 0.5 * w, cx + 0.55 * w), vertical=False, noise=0.06, chroma=0.05)
        # cylinder: darker far left edge, broad sheen and a sharp specular streak left of centre,
        # core shadow right, warm bounce light on the far right rim
        tint(ic, ic.mask("rectangle", (cx - w, top, cx - 0.44 * w, base + 80)), m, (90, 22, 4), 0.45, 22)
        tint(ic, ic.mask("ellipse", (cx - 0.42 * w, top + 0.05 * h, cx - 0.06 * w, base - 0.05 * h)), m,
             (255, 178, 96), 0.30, 36)
        tint(ic, ic.mask("ellipse", (cx - 0.31 * w, top + 0.14 * h, cx - 0.23 * w, base - 0.18 * h)), m,
             (255, 248, 230), 0.92, 10)
        tint(ic, ic.mask("ellipse", (cx - 0.15 * w, top + 0.25 * h, cx - 0.115 * w, base - 0.3 * h)), m,
             (255, 236, 205), 0.35, 6)
        tint(ic, ic.mask("rectangle", (cx + 0.2 * w, top, cx + 0.42 * w, base + 80)), m, (60, 10, 2), 0.50, 28)
        tint(ic, ic.mask("rectangle", (cx + 0.45 * w, top + 0.1 * h, cx + 0.56 * w, base)), m, (255, 130, 60), 0.34, 10)
        tint(ic, ic.mask("rectangle", (cx - w, top - 10, cx + w, top + 0.14 * h)), m, (60, 14, 2), 0.50, 14)
        tint(ic, ic.mask("rectangle", (cx - w, base - 0.22 * h, cx + w, base + 80)), m, (40, 8, 2), 0.45, 24)
        # hammered surface: fine dimples, each lit top-left / dark bottom-right
        rnd = ic.random.uniform

        def dimples(d):
            for _ in range(700):
                x, y, r = rnd(cx - 0.55 * w, cx + 0.55 * w), rnd(top, base + 40), rnd(4, 9)
                d.ellipse((x - r, y - r * 0.8, x + r, y + r * 0.8), fill=(255, 220, 170, int(rnd(6, 18))))
                d.arc((x - r, y - r * 0.8, x + r, y + r * 0.8), 300, 130, fill=(70, 16, 2, int(rnd(16, 36))), width=2)

        ic.overlay(dimples, m)
        # riveted seam band
        ic.line(self.band(0.27), 7, (60, 18, 6, 120))
        ic.line(self.band(0.31), 4, (255, 205, 160, 120))
        for t in np.linspace(math.pi - 0.25, 0.25, 9):
            a = self.hw(0.29)
            x, y = cx + a * math.cos(t), top + 0.29 * h + self.ry * a / self.a_rim * math.sin(t)
            ic.draw.ellipse((x - 9, y - 8, x + 9, y + 8), fill=(110, 40, 16, 255))
            ic.draw.ellipse((x - 6, y - 6, x + 2, y + 1), fill=(250, 190, 140, 255))
        ic.outline(self.body_pts, 5, (50, 16, 6, 200))

    def handles(self) -> None:
        """Iron drop rings (drawn before the body so only their outer half shows)."""
        ic, cx, top, h = self.ic, self.cx, self.top, self.h
        for sgn in (-1, 1):
            a = self.hw(0.16)
            x = cx + sgn * (a + 10)
            y = top + 0.16 * h
            box = (x + sgn * 4 - 34, y + 4, x + sgn * 4 + 34, y + 96)
            ic.overlay(lambda d, box=box: d.ellipse(box, outline=IRON + (255,), width=17))
            lit = (box[0] + 4, box[1] + 4, box[2] - 4, box[3] - 4)
            ic.overlay(lambda d, lit=lit: d.arc(lit, 150, 250, fill=(150, 140, 130, 255), width=5))

    def lugs(self) -> None:
        ic, cx, top, h = self.ic, self.cx, self.top, self.h
        for sgn in (-1, 1):
            a = self.hw(0.16)
            x = cx + sgn * (a - 6)
            y = top + 0.16 * h
            ic.ellipse((x - 20, y - 16, x + 20, y + 22), "#8a5a40", "#2e1a12", edge=4)
            ic.draw.ellipse((x - 9, y - 6, x + 1, y + 2), fill=(220, 170, 130, 255))

    def paint_mouth(self) -> tuple:
        ic, cx, top, w = self.ic, self.cx, self.top, self.w
        ic.fill(ic.mask("ellipse", self.rim_box), "#ffc896", "#8a3414",
                radial=(cx - 0.35 * w, top - self.ry, w * 0.85), noise=0.08)
        ai = self.a_rim - 0.03 * w
        bi = self.ry * ai / self.a_rim
        inner = (cx - ai, top - bi + 2, cx + ai, top + bi + 2)
        im = ic.mask("ellipse", inner)
        ic.fill(im, "#4a1608", "#d27a42", span=(cx - ai, cx + ai), vertical=False, noise=0.08)
        sa, sb = ai * 0.97, bi * 0.86
        scy = top + bi * 0.42
        full = ic.mask("ellipse", (cx - sa, scy - sb, cx + sa, scy + sb))
        sm = ic.intersect(full, im)
        ic.fill(sm, "#dc8a44", "#6a2e10", radial=(cx - sa * 0.4, scy - sb, sa * 1.3), noise=0.2, chroma=0.08)
        rnd = ic.random.uniform
        for _ in range(24):  # carrot, leek, turnip and meat, each lit on top
            x, y = rnd(cx - sa * 0.85, cx + sa * 0.85), rnd(scy - sb * 0.5, scy + sb * 0.8)
            r = rnd(14, 24)
            col = ic.random.choice(["#f08a30", "#f08a30", "#9cae44", "#eadcae", "#8a3c1c", "#8a3c1c"])
            cm = ic.intersect(ic.poly_mask(ic.jitter(x, y, r, r * 0.62, 7, 0.2)), sm)
            ic.fill(cm, col, tuple(int(v * 0.55) for v in hexrgb(col)), radial=(x - r * 0.5, y - r * 0.6, r * 1.6),
                    noise=0.1)
            tint(ic, ic.mask("ellipse", (x - r * 0.6, y - r * 0.55, x + r * 0.1, y - r * 0.1)), cm,
                 (255, 245, 220), 0.45, 2)
        speckle(ic, sm, (cx - sa, scy - sb, cx + sa * 0.3, scy + sb), 22, 4, 8, [(255, 245, 225, 190)], 0.6)
        tint(ic, minus(sm, shift(full, 0, 22)), sm, (20, 6, 2), 0.55, 6)  # the back rim's shadow
        rb = self.rim_box
        ic.overlay(lambda d: d.arc((rb[0] + 6, rb[1] + 6, rb[2] - 6, rb[3] - 4), 95, 175, fill=(255, 240, 215, 220),
                                   width=8))
        ic.overlay(lambda d: d.arc((rb[0] + 6, rb[1] + 6, rb[2] - 6, rb[3] - 4), 20, 80, fill=(90, 26, 8, 160),
                                   width=6))
        ic.overlay(lambda d: d.ellipse(inner, outline=(60, 18, 6, 200), width=5))
        ic.overlay(lambda d: d.ellipse(rb, outline=(50, 16, 6, 210), width=5))
        return (cx, scy, sa, sb, sm)


# ---------------------------------------------------------------- ladle, steam, loaf
def ladle(ic: Icon, entry, angle_deg, length, stew_mask, w0=40, w1=32) -> None:
    ex, ey = entry
    a = math.radians(angle_deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    p0 = np.array(entry, float)
    p1 = p0 + d * length
    end = [tuple(p1 + d * w1 * 0.5 * math.sin(t) + n * w1 * 0.5 * math.cos(t)) for t in np.linspace(0, math.pi, 12)]
    pts = [tuple(p0 + n * w0 / 2), tuple(p1 + n * w1 / 2)] + end + [tuple(p1 - n * w1 / 2), tuple(p0 - n * w0 / 2)]
    m = ic.poly_mask(pts)
    ic.fill(m, "#e2ad70", "#7a4a22", span=(p1[1], p0[1]), noise=0.14)
    tint(ic, ic.poly_mask([tuple(p0 - n * w0 * 0.05), tuple(p1 - n * w1 * 0.05), tuple(p1 - n * w1 / 2 - d * 30),
                           tuple(p0 - n * w0 / 2)]), m, (40, 20, 6), 0.45, 4)
    ic.line([tuple(p0 + n * w0 * 0.24), tuple(p1 + n * w1 * 0.24)], 5, (255, 236, 200, 160))
    for k in (-0.12, 0.1):
        ic.line([tuple(p0 + n * w0 * k + d * 30), tuple(p1 + n * w1 * k - d * 20)], 2, (80, 46, 20, 100))
    ic.outline(pts, 5, (54, 30, 12, 210))
    r = (ex - 40, ey - 14, ex + 40, ey + 16)
    ic.overlay(lambda dr: dr.arc(r, 0, 180, fill=(255, 225, 180, 160), width=5), stew_mask)
    tint(ic, ic.mask("ellipse", (ex - 26, ey - 2, ex + 34, ey + 18)), stew_mask, (30, 10, 2), 0.4, 4)


def steam(ic: Icon, puffs, fade_y0, fade_y1) -> None:
    """Rising steam: round puffs fused into one soft cloud, every lobe lit top-left with a cool shadow
    under it. Opaque above ``fade_y0`` (part of the silhouette), thinning to translucent down to
    ``fade_y1`` so the stew shows through where the steam leaves it."""
    yy = np.arange(S, dtype=float)[:, None]
    fade = np.clip(1 - (yy - fade_y0) / max(fade_y1 - fade_y0, 1), 0.15, 1.0)
    lobes = []
    m = Image.new("L", (S, S), 0)
    for x, y, r in puffs:
        ph = [ic.random.uniform(0, 2 * math.pi) for _ in range(3)]
        pts = [(x + math.cos(a) * r * k, y + math.sin(a) * r * 0.86 * k)
               for a in np.linspace(0, 2 * math.pi, 72, endpoint=False)
               for k in [1 + 0.06 * math.sin(3 * a + ph[0]) + 0.05 * math.sin(5 * a + ph[1])]]
        lobe = ic.poly_mask(pts)
        lobes.append((x, y, r, lobe))
        m = ImageChops.lighter(m, lobe)
    m = m.filter(ImageFilter.GaussianBlur(9)).point(lambda v: 255 if v > 118 else 0).filter(ImageFilter.GaussianBlur(1.5))
    mf = Image.fromarray((np.asarray(m, float) * fade).astype("uint8"))
    ys, xs = np.nonzero(np.asarray(m) > 0)
    ic.fill(mf, "#fffef9", "#b8b8c4", radial=(xs.min(), ys.min(), (ys.max() - ys.min()) * 1.1), noise=0.04,
            chroma=0.02)
    for x, y, r, lobe in lobes:
        tint(ic, minus(shift(lobe, r * 0.22, r * 0.34), lobe), mf, (70, 72, 96), 0.30, 9)
        tint(ic, ic.mask("ellipse", (x - r * 0.75, y - r * 0.72, x + r * 0.15, y - r * 0.02)), mf, (255, 255, 255),
             0.55, 10)
    tint(ic, ic.mask("rectangle", (xs.max() - 50, 0, S, S)), mf, (70, 72, 96), 0.22, 26)


def loaf(ic: Icon, cx, base, w, h) -> Image.Image:
    """Round crusty loaf lit from the upper left: three slashes opened to pale crumb, floury top."""
    top_pts = []
    for t in np.linspace(math.pi, 2 * math.pi, 48):
        c, s = math.cos(t), math.sin(t)
        top_pts.append((cx + w / 2 * math.copysign(abs(c) ** 0.85, c), base - h * abs(s) ** 0.8))
    pts = top_pts + ell(cx, base, w / 2 * 0.985, h * 0.13, 0.0, math.pi, 22)[1:-1]
    m = ic.poly_mask(pts)
    ic.fill(m, "#f2b058", "#6e300a", radial=(cx - w * 0.2, base - h * 0.85, w * 1.05), noise=0.14, chroma=0.06)
    tint(ic, ic.mask("ellipse", (cx - w * 0.42, base - h * 1.05, cx + w * 0.12, base - h * 0.35)), m,
         (255, 214, 120), 0.55, 30)  # golden crown in the light
    tint(ic, ic.mask("rectangle", (cx + w * 0.2, base - h * 1.2, cx + w, base + h)), m, (70, 24, 2), 0.35, 26)
    tint(ic, ic.mask("rectangle", (cx - w, base - h * 0.2, cx + w, base + h)), m, (50, 16, 2), 0.5, 14)
    tint(ic, ic.mask("ellipse", (cx - w * 0.34, base - h * 1.0, cx - w * 0.02, base - h * 0.62)), m,
         (255, 250, 236), 0.16, 18)  # a little flour on the crown
    for f in (-0.24, 0.02, 0.27):  # slashes curving over the crown, opened to pale crumb
        x = cx + w * f
        u = min(abs(x - cx) / (w / 2), 0.95)
        y = base - h * (1 - u * u) ** 0.5 + h * 0.30
        slash(ic, m, (x - w * 0.11, y + h * 0.13), (x + w * 0.11, y - h * 0.15), -10, 22)
    ic.outline(pts, 5, (64, 28, 8, 210))
    return m


def slash(ic: Icon, clip, p0, p1, bend, width) -> None:
    """One baker's cut: a curved lens of crumb, the upper lip throwing a shadow into it, the lower
    lip (the ear) catching the light."""
    p0, p1 = np.array(p0, float), np.array(p1, float)
    d = p1 - p0
    n = np.array([-d[1], d[0]]) / np.hypot(*d)
    ts = np.linspace(0, 1, 24)
    centre = [p0 + d * t + n * bend * 4 * t * (1 - t) for t in ts]
    hw = [width / 2 * math.sin(math.pi * t) ** 0.7 for t in ts]
    upper = [tuple(c - n * v) for c, v in zip(centre, hw)]
    lower = [tuple(c + n * v) for c, v in zip(centre, hw)]
    if upper[len(upper) // 2][1] > lower[len(lower) // 2][1]:
        upper, lower = lower, upper
    lens = upper + lower[::-1]
    lm = ic.intersect(ic.poly_mask(lens), clip)
    ic.fill(lm, "#fff2cc", "#d6a462", span=(min(p[1] for p in lens), max(p[1] for p in lens)), noise=0.1)
    tint(ic, ic.poly_mask(upper + [tuple(c) for c in centre[::-1]]), lm, (90, 40, 8), 0.45, 3)
    ic.line(upper, 5, (90, 38, 8, 220))
    ic.line(lower, 5, (255, 226, 150, 170))


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade = {"mute": 0.88, "gamma": 0.86, "light": 0.14, "rim": 0.22, "soften": 1.0}

    pot = Pot(ic, cx=430, base=880, w=560, h=380)

    sack = grain_sack(ic, cx=752, base=800, w=330, h=460)
    tint(ic, shift(pot.silhouette, 46, 6), sack, (24, 12, 2), 0.5, 22)  # the pot's shadow on the sack

    pot.handles()
    pot.paint_body()
    pot.lugs()
    cx, scy, sa, sb, sm = pot.paint_mouth()
    ladle(ic, (cx + 0.14 * pot.w, scy + 8), -58, 320, sm)
    steam(ic, [
        (cx - 162, scy - 324, 58),
        (cx - 92, scy - 344, 54),
        (cx - 120, scy - 272, 68),
        (cx - 62, scy - 210, 60),
        (cx - 96, scy - 150, 54),
        (cx - 48, scy - 96, 48),
        (cx - 70, scy - 44, 44),
        (cx - 48, scy + 2, 40),
    ], pot.top - pot.ry * 0.6, scy - sb * 0.1)

    lcx, lbase, lw, lh = 236, 922, 300, 170
    lm = ic.poly_mask(ell(lcx, lbase, lw / 2, lh, math.pi, 2 * math.pi, 30))
    tint(ic, shift(lm, 44, -4), pot.body, (20, 6, 2), 0.55, 18)  # the loaf's shadow on the pot
    loaf(ic, lcx, lbase, lw, lh)
