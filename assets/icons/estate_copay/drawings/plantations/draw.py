"""Plantation Cost (building group `plantations`): a cash-crop still life.

Broad fresh tobacco leaves fan out behind a cotton branch with three open white bolls (one big one in
front, burrs curled back); two cut stalks of purple sugarcane lie across the foot, the cut end at the
left (the coin stack covers the right). Cotton, tobacco and sugar: the plantation trio, and nothing
that reads as grain, fish or a sack of food.

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/plantations/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon, rgb

SEED = 11

TOBACCO = ("#d6f25a", "#4c8c0e")       # fresh tobacco leaf: lit yellow-green to deep green
CANE = ("#b43a6c", "#3c0822")          # ripe purple cane (the colour of the old Batavian / chewing canes)
STEM = ((122, 72, 44), (62, 34, 20))


def blank() -> Image.Image:
    return Image.new("L", (SIZE, SIZE), 0)


def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def scale(c, f: float) -> tuple:
    return tuple(int(max(0, min(255, v * f))) for v in rgb(c))


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


# ---------------------------------------------------------------------------------------------- tobacco
def tleaf(ic: Icon, base, deg: float, length: float, width: float, droop: float = 0.08,
          colors=TOBACCO, bend: float = 0.0) -> Image.Image:
    """Broad tobacco leaf: ovate blade on a pale midrib, lit half and shadow half by tone, pale curved
    side veins, a soft gloss on the lit half, a gently waved edge. Returns the leaf mask."""
    rnd = ic.random
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    b = np.array(base, float)
    ts = np.linspace(0, 1, 48)
    spine = [b + d * length * t + n * bend * length * math.sin(math.pi * t) * 0.5 + np.array([0, droop * length * t * t])
             for t in ts]
    wave = [1 + 0.035 * math.sin(31 * t + rnd.uniform(0, 0.3)) for t in ts]
    hw = [width / 2 * (math.sin(math.pi * t ** 0.72) ** 0.85) * w for t, w in zip(ts, wave)]
    s1 = [p + n * w for p, w in zip(spine, hw)]
    s2 = [p - n * w for p, w in zip(spine, hw)]
    pts = [tuple(p) for p in s1 + s2[::-1]]
    m = ic.poly_mask(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ic.fill(m, colors[0], colors[1], radial=(min(xs) + 0.15 * (max(xs) - min(xs)), min(ys), length * 1.5),
            noise=0.12, chroma=0.10)
    # the half facing the lower right is in shade (light from the upper left)
    shade_side, lit_side, sgn = (s1, s2, 1) if (n[0] + n[1]) > 0 else (s2, s1, -1)
    half = ic.poly_mask([tuple(p) for p in spine] + [tuple(p) for p in shade_side[::-1]])
    ic.shade(ic.intersect(half, m), (16, 52, 0), 0.5)
    # soft fold: darker band just beside the midrib on the lit side, gloss further out
    fold = [tuple(spine[k] - n * sgn * hw[k] * 0.05) for k in range(2, 44)]
    fold += [tuple(spine[k] - n * sgn * hw[k] * 0.28) for k in range(43, 1, -1)]
    tint(ic, ic.poly_mask(fold), m, (20, 60, 0), 0.25, 6)
    gloss = [tuple(spine[k] - n * sgn * hw[k] * 0.38) for k in range(5, 34)]
    gloss += [tuple(spine[k] - n * sgn * hw[k] * 0.78) for k in range(33, 4, -1)]
    tint(ic, ic.poly_mask(gloss), m, (240, 252, 180), 0.34, 10)
    # puckered blade between the veins: soft lighter bulges and darker hollows
    for _ in range(14):
        k = rnd.randint(4, 40)
        s = rnd.uniform(-0.75, 0.75)
        q = spine[k] + n * hw[k] * s
        rr = hw[k] * rnd.uniform(0.18, 0.3)
        light = rnd.random() < 0.5
        tint(ic, ic.mask("ellipse", (q[0] - rr, q[1] - rr * 0.7, q[0] + rr, q[1] + rr * 0.7)), m,
             (230, 246, 160) if light else (14, 44, 0), 0.16 if light else 0.2, rr * 0.4)

    # side veins: pale curved ribs running forward to the edge, each with a thin shadow below
    def veins(dr):
        for k in range(5, 42, 4):
            p = spine[k]
            for s in (1, -1):
                pts_v = []
                for u in np.linspace(0, 1, 8):
                    q = p + d * length * 0.11 * u + n * s * hw[k] * 0.92 * (u ** 0.8)
                    pts_v.append(tuple(q))
                shade = s * sgn > 0
                dr.line([(x + 2, y + 3) for x, y in pts_v], fill=(14, 30, 6, 90), width=4, joint="curve")
                dr.line(pts_v, fill=(206, 228, 150, 70 if shade else 120), width=3, joint="curve")

    ic.overlay(veins, m)
    # midrib: thick pale rib, tapering
    for k in range(0, 44, 2):
        w = int(14 * (1 - ts[k]) + 3)
        ic.line([tuple(spine[k]), tuple(spine[k + 2])], w + 4, (34, 54, 12, 160))
    for k in range(0, 44, 2):
        w = int(11 * (1 - ts[k]) + 2)
        ic.line([tuple(spine[k] - n * sgn * 1.5), tuple(spine[k + 2] - n * sgn * 1.5)], w, (196, 214, 126))
    ic.outline(pts, 4, (20, 36, 6, 170))
    return m


# ---------------------------------------------------------------------------------------------- cotton
def lobe_mask(ic: Icon, cx, cy, r, squash=0.86) -> Image.Image:
    """Fluffy lobe outline: a round ball with a soft scalloped edge."""
    rnd = ic.random
    pts = []
    for k in range(40):
        a = 2 * math.pi * k / 40
        rr = r * (1 + 0.05 * math.sin(7 * a + rnd.uniform(0, 1)) + rnd.uniform(-0.025, 0.025))
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr * squash))
    return ic.poly_mask(pts)


def boll(ic: Icon, x: float, y: float, r: float, turn: float = 0.0) -> Image.Image:
    """Open cotton boll: dark brown pointed bracts behind four fluffy lobes (lit warm white on the upper
    left, cool grey-blue in shadow, deep creases between them). Returns the boll mask."""
    rnd = ic.random
    acc = [blank()]
    # burr: five dry carpel walls split open and curled back between the lobes; each a curved pointed
    # husk with a pale tan inner face (lit) and a dark brown outer rim, of uneven length
    for k in range(5):
        a = turn + k * 2 * math.pi / 5 + rnd.uniform(-0.18, 0.18)
        ln = rnd.uniform(1.2, 1.42)
        curl = rnd.choice((-1, 1)) * rnd.uniform(0.16, 0.3)
        tip = (x + math.cos(a + curl) * r * ln, y + math.sin(a + curl) * r * ln * 0.9)
        s1 = (x + math.cos(a + 0.5) * r * 0.6, y + math.sin(a + 0.5) * r * 0.6)
        s2 = (x + math.cos(a - 0.5) * r * 0.6, y + math.sin(a - 0.5) * r * 0.6)
        m1 = (x + math.cos(a + 0.26 + curl * 0.6) * r * 1.02, y + math.sin(a + 0.26 + curl * 0.6) * r * 0.94)
        m2 = (x + math.cos(a - 0.22 + curl * 0.6) * r * 1.04, y + math.sin(a - 0.22 + curl * 0.6) * r * 0.96)
        poly = [s1, m1, tip, m2, s2]
        bm = ic.poly_mask(poly)
        ic.fill(bm, "#a87444", "#3a200e", radial=(x - r * 0.9, y - r * 0.9, r * 2.6), noise=0.25)
        inner = [((px - x) * 0.82 + x, (py - y) * 0.82 + y) for px, py in (s1, m1, tip, m2, s2)]
        tint(ic, ic.poly_mask(inner), bm, (232, 196, 140), 0.32 if math.cos(a + 0.8) < 0 else 0.14, 3)
        ic.shade(ic.intersect(ic.poly_mask([(x, y), tip, s2, m2]), bm), (24, 12, 4), 0.32)
        ic.outline(poly, 3, (34, 18, 6, 200))
        acc[0] = union(acc[0], bm)
    # lobes, back to front: the back lobe smaller and darker, the front lobe the largest and brightest
    lobes = [(0.04, -0.38, 0.56, 0.86), (-0.44, -0.04, 0.6, 0.95), (0.46, 0.0, 0.58, 0.92), (-0.02, 0.32, 0.66, 1.0)]
    for dx, dy, f, lightness in lobes:
        lx, ly, lr = x + dx * r, y + dy * r, r * f * rnd.uniform(0.95, 1.05)
        lm = lobe_mask(ic, lx, ly, lr)
        # deep crease: the lobe shades what is behind it, down and to the right
        ic.shade(ic.intersect(lobe_mask(ic, lx + lr * 0.12, ly + lr * 0.16, lr * 1.05), acc[0]), (34, 30, 36), 0.6, blur=5)
        hi = scale("#fffaf0", lightness)
        ic.fill(lm, hi, "#8e8a88", radial=(lx - lr * 0.5, ly - lr * 0.62, lr * 2.05), noise=0.07, chroma=0.04)
        # core shadow on the lower right, cool reflected light at the very rim, a warm bright cap
        tint(ic, ic.mask("ellipse", (lx - lr * 0.2, ly - lr * 0.15, lx + lr * 1.3, ly + lr * 1.25)), lm,
             (70, 74, 86), 0.42, lr * 0.28)
        tint(ic, ic.mask("ellipse", (lx - lr * 0.82, ly - lr * 0.86, lx + lr * 0.18, ly + lr * 0.0)), lm,
             (255, 252, 238), 0.75 * lightness, lr * 0.22)

        def fibres(dr, lx=lx, ly=ly, lr=lr):
            for _ in range(7):
                a0 = rnd.uniform(0, 2 * math.pi)
                rr = lr * rnd.uniform(0.35, 0.8)
                box = (lx - rr, ly - rr * 0.85, lx + rr, ly + rr * 0.85)
                lit = math.cos(a0 + 0.8) < 0
                dr.arc(box, math.degrees(a0), math.degrees(a0) + rnd.uniform(30, 70),
                       fill=(255, 255, 250, 60) if lit else (90, 90, 100, 45), width=3)

        ic.overlay(fibres, lm)
        acc[0] = union(acc[0], lm)
    return acc[0]


def twig(ic: Icon, pts, w0: float, w1: float) -> None:
    """Woody stem with a lit upper edge, tapering from w0 to w1 along the points."""
    pts = [tuple(p) for p in pts]
    for i in range(len(pts) - 1):
        t = i / max(len(pts) - 2, 1)
        w = w0 + (w1 - w0) * t
        ic.line([pts[i], pts[i + 1]], int(w + 6), (30, 16, 8))
    for i in range(len(pts) - 1):
        t = i / max(len(pts) - 2, 1)
        w = w0 + (w1 - w0) * t
        ic.line([pts[i], pts[i + 1]], int(w), STEM[0])
    for i in range(len(pts) - 1):
        t = i / max(len(pts) - 2, 1)
        w = w0 + (w1 - w0) * t
        ic.line([(pts[i][0] - w * 0.15, pts[i][1] - w * 0.22), (pts[i + 1][0] - w * 0.15, pts[i + 1][1] - w * 0.22)],
                max(2, int(w * 0.3)), (196, 140, 96, 160))


# ---------------------------------------------------------------------------------------------- sugarcane
def cylinder(ic: Icon, mask: Image.Image, p0, n, h: float, light: float = 0.55, spec: float = 0.32) -> None:
    """Shade the painted pixels inside ``mask`` as a round stalk whose axis runs through ``p0`` and whose
    upward normal is ``n`` (half width ``h``): lit upper flank with a soft specular streak, core shadow
    below the middle, a faint reflected light on the lower rim."""
    yy, xx = np.mgrid[0:SIZE, 0:SIZE]
    s = np.clip(((xx - p0[0]) * n[0] + (yy - p0[1]) * n[1]) / h, -1, 1)
    th = np.arcsin(s)
    tl = math.asin(light)
    diffuse = np.clip(np.cos(th - tl), 0, 1)
    factor = 0.42 + 0.78 * diffuse + 0.14 * np.exp(-((s + 0.88) / 0.1) ** 2)
    sp = spec * np.exp(-((th - tl) / 0.16) ** 2)
    arr = np.asarray(ic.image, float).copy()
    k = (np.asarray(mask, float) / 255)[..., None]
    rgbv = arr[..., :3]
    shaded = rgbv * factor[..., None]
    shaded = shaded + (255 - shaded) * sp[..., None] * 0.8
    arr[..., :3] = rgbv * (1 - k) + np.clip(shaded, 0, 255) * k
    ic.image.paste(Image.fromarray(arr.astype("uint8"), "RGBA"), (0, 0))


def cane(ic: Icon, p0, p1, w: float, colors=CANE) -> Image.Image:
    """Cut sugarcane stalk: short swollen joints pinched at dark ringed nodes, a pale waxy band below
    each node, lit along the upper edge, a slanting cut at p1 showing the pale juicy pith."""
    rnd = ic.random
    p0, p1 = np.array(p0, float), np.array(p1, float)
    L = float(np.hypot(*(p1 - p0)))
    d = (p1 - p0) / L
    n = np.array([-d[1], d[0]])
    if n[1] > 0:
        n = -n  # n points up (towards the light)
    h = w / 2
    # node positions along the stalk, then a profile that bulges between nodes and pinches at them
    nodes = [0.0]
    while nodes[-1] < 0.9:
        nodes.append(nodes[-1] + rnd.uniform(0.19, 0.23))
    nodes = [k for k in nodes[1:] if k < 0.95]
    ts = np.linspace(0, 1, 160)

    def prof(t):
        dist = min(abs(t - k) for k in nodes) * L
        return h * (0.9 + 0.1 * min(1.0, dist / (w * 0.55)))

    up = [tuple(p0 + d * L * t + n * prof(t)) for t in ts]
    lo = [tuple(p0 + d * L * t - n * prof(t)) for t in ts]
    pts = up + lo[::-1]
    m = ic.poly_mask(pts)
    ic.fill(m, colors[0], colors[1], (min(p[1] for p in pts), max(p[1] for p in pts)), noise=0.12, chroma=0.10)
    cylinder(ic, m, p0, n, h)
    for k in nodes:
        c = p0 + d * L * k
        # waxy bloom band just below the node, then the dark growth ring and the root-band shadow
        band = [tuple(c + n * h + d * 6), tuple(c + n * h + d * 26), tuple(c - n * h + d * 26), tuple(c - n * h + d * 6)]
        tint(ic, ic.poly_mask(band), m, (226, 216, 226), 0.28, 5)
        ic.line([tuple(c + n * h * 1.0), tuple(c - n * h * 1.0)], 8, (40, 10, 22, 200))
        ic.line([tuple(c + n * h * 0.95 - d * 7), tuple(c + n * h * 0.1 - d * 7)], 3, (250, 200, 214, 110))
        tint(ic, ic.poly_mask([tuple(c + n * h - d * 22), tuple(c + n * h - d * 4), tuple(c - n * h - d * 4),
                               tuple(c - n * h - d * 22)]), m, (40, 8, 20), 0.22, 6)
        # a flat bud on alternate sides, same skin colour, just a shadowed bump
        side = 1 if rnd.random() < 0.5 else -1
        bud = c + d * 14 + n * h * 0.35 * side
        tint(ic, ic.mask("ellipse", (bud[0] - 10, bud[1] - 12, bud[0] + 10, bud[1] + 10)), m, (40, 8, 20), 0.4, 2)
        tint(ic, ic.mask("ellipse", (bud[0] - 9, bud[1] - 12, bud[0] + 3, bud[1] - 2)), m, (255, 210, 224), 0.4, 2)

    # fine lengthwise striations
    def stri(dr):
        for f in (-0.55, -0.2, 0.15, 0.5):
            dr.line([tuple(p0 + n * h * f), tuple(p1 + n * h * f)], fill=(40, 10, 24, 45), width=2)

    ic.overlay(stri, m)
    ic.outline(pts, 4, (36, 10, 20, 190))
    # slanting cut at p1: pale juicy pith with a darker rind ring and fibre dots
    e = p1
    cut = [tuple(e + n * h * 0.95 + d * 4), tuple(e + n * h * 0.4 + d * h * 0.55), tuple(e - n * h * 0.4 + d * h * 0.7),
           tuple(e - n * h * 0.95 + d * h * 0.3), tuple(e - n * h * 0.9 - d * 6), tuple(e + n * h * 0.9 - d * 10)]
    ic.poly(cut, "#7a2c48", "#3a1020", edge=4)
    face = [(x * 0.82 + e[0] * 0.18 + d[0] * 2, y * 0.82 + e[1] * 0.18 + d[1] * 2) for x, y in cut]
    ic.poly(face, "#fbf4d4", "#d2c48a", edge=0)

    def dots(dr):
        for _ in range(26):
            q = e + n * h * rnd.uniform(-0.65, 0.65) + d * rnd.uniform(-2, h * 0.4)
            dr.ellipse((q[0] - 2, q[1] - 2, q[0] + 2, q[1] + 2), fill=(150, 130, 70, 120))

    ic.overlay(dots, ic.poly_mask(face))
    return m


# ---------------------------------------------------------------------------------------------- draw
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 1.0, "gamma": 0.8, "light": 0.14, "rim": 0.22, "soften": 1.0})

    # ---- tobacco leaves fanning up behind everything (back ones first)
    leaves = [
        ((600, 780), -40, 520, 300, 0.16, 0.06),     # right, reaching out to the right
        ((500, 790), -148, 520, 300, 0.16, -0.06),   # left, reaching out to the left
        ((550, 800), -94, 700, 360, 0.04, 0.04),     # centre, tallest
    ]
    lm = blank()
    for b, deg, L, W, droop, bend in leaves:
        lm = union(lm, tleaf(ic, b, deg, L, W, droop, bend=bend))
    # depth: the leaves darken towards their bases, where the cotton sits in front
    tint(ic, ic.mask("ellipse", (300, 620, 820, 1040)), lm, (10, 40, 0), 0.42, 60)

    # ---- sugarcane: one thick cut stalk lying across the foot, a second short piece behind it
    cane(ic, (940, 760), (330, 838), 92)
    cane(ic, (900, 850), (96, 952), 118)

    # ---- cotton branch in front of the leaves: two smaller bolls behind, one big boll in front
    twig(ic, [(780, 930), (640, 810), (520, 700), (430, 560), (330, 390)], 36, 18)
    twig(ic, [(640, 810), (700, 640), (720, 480)], 22, 14)
    shadow = blank()
    for x, y, r in ((300, 320, 136), (730, 440, 140)):
        shadow = union(shadow, ic.mask("ellipse", (x - r * 0.9, y - r * 0.6, x + r * 1.5, y + r * 1.5)))
    tint(ic, shadow, None, (2, 8, 0), 0.45, 34)
    boll(ic, 300, 320, 136, 0.3)
    boll(ic, 730, 440, 140, 0.9)
    twig(ic, [(560, 740), (470, 690), (400, 640)], 24, 18)
    tint(ic, ic.mask("ellipse", (300, 520, 660, 920)), None, (2, 8, 0), 0.5, 40)
    boll(ic, 395, 620, 196, 0.15)
