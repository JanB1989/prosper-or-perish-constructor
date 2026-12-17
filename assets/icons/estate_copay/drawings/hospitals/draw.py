"""Care of the Sick (building group `hospitals`): rolled linen bandages, a brass basin of water and a
bundle of healing herbs (sage, lavender) leaning in it.

Identity at 64 px: the ecru bandage rolls with their spiral ends and an unrolled tail (light, low
left), the bright brass basin (gold, middle) and the green and purple herb spray (top). Not a mortar
and pestle (vanilla medicaments), no red cross.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageFilter

SEED = 11
S = 1024

LINEN = ("#fbf1da", "#cdb68a", "#6a4e2c")
FACE = ("#fffaec", "#b49c72")
SAGE = ("#a3bd78", "#2c4416")
GREEN = ("#7fb236", "#173a08")
LAVENDER = ("#a58ae6", "#3a2276")


# ---------------------------------------------------------------- helpers
def union(*masks):
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a, b):
    return ImageChops.subtract(a, b)


def tint(ic, mask, clip, color, alpha, blur=0):
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def E(cx, cy, rx, ry):
    return (cx - rx, cy - ry, cx + rx, cy + ry)


def spiral(ic, cx, cy, rx, ry, turns, r0, col, width, clip=None, rot=0.0, shift=(0, 0)):
    th = np.linspace(0, 2 * math.pi * turns, 600)
    rr = r0 + (1 - r0) * th / th[-1]
    pts = [(cx + shift[0] + math.cos(t + rot) * rx * r, cy + shift[1] + math.sin(t + rot) * ry * r)
           for t, r in zip(th, rr)]
    ic.overlay(lambda d: d.line(pts, fill=col, width=width, joint="curve"), clip)


# ---------------------------------------------------------------- basin
def basin(ic, cx, cy, rx, ry, depth):
    """Wide brass barber-surgeon's basin with a broad brim, water inside."""
    brx = rx * 0.80
    bcy = cy + ry * 0.2
    # foot ring
    fy = bcy + depth - ry * 0.10
    foot = ic.mask("ellipse", E(cx + 8, fy, brx * 0.46, ry * 0.22))
    ic.fill(foot, "#b07a26", "#3a2206", span=(fy - ry * 0.22, fy + ry * 0.22), noise=0.10, chroma=0.04)
    # bowl below the brim: lit upper left, core shadow right, reflected light at the right edge
    bowl = ic.intersect(ic.mask("ellipse", E(cx, bcy, brx, depth)), ic.mask("rectangle", (0, cy, S, S)))
    ic.fill(bowl, "#f2c25a", "#4a2a04", radial=(cx - brx * 0.62, bcy + depth * 0.05, brx * 1.5), noise=0.10, chroma=0.04)
    tint(ic, ic.mask("ellipse", E(cx + brx * 0.92, bcy + depth * 0.35, brx * 0.16, depth * 0.7)), bowl,
         (236, 160, 60), 0.35, 24)
    tint(ic, ic.mask("ellipse", E(cx - brx * 0.55, bcy + depth * 0.42, brx * 0.09, depth * 0.36)), bowl,
         (255, 246, 210), 0.7, 14)
    tint(ic, ic.mask("rectangle", (0, cy, S, cy + ry * 1.45)), bowl, (40, 20, 2), 0.6, 18)  # brim shadow
    # brim: its edge (thickness) then the flat top
    th = 18
    edge = ic.mask("ellipse", E(cx, cy + th, rx, ry))
    ic.fill(edge, "#c88a2a", "#4a2604", span=(cx - rx, cx + rx), vertical=False, noise=0.08, chroma=0.04)
    top = ic.mask("ellipse", E(cx, cy, rx, ry))
    ic.fill(top, "#fcd774", "#9a5e10", radial=(cx - rx * 0.7, cy - ry * 0.4, rx * 1.9), noise=0.10, chroma=0.04)
    for k, a in ((0.95, 80), (0.88, 70)):  # turned rings
        ic.overlay(lambda d, k=k, a=a: d.ellipse(E(cx, cy + 2, rx * k, ry * k), outline=(110, 62, 10, a), width=3))
    # specular sheen on the front-left of the brim, darker back right
    tint(ic, ic.mask("ellipse", E(cx - rx * 0.55, cy + ry * 0.62, rx * 0.30, ry * 0.30)), top,
         (255, 250, 220), 0.6, 16)
    tint(ic, ic.mask("ellipse", E(cx + rx * 0.62, cy - ry * 0.55, rx * 0.40, ry * 0.40)), top, (70, 36, 4), 0.3, 24)
    # well: back wall lit on the right, the left wall in shadow
    wrx, wry, wcy = rx * 0.76, ry * 0.66, cy + ry * 0.06
    well = ic.mask("ellipse", E(cx, wcy, wrx, wry))
    ic.fill(well, "#4e2c04", "#eab858", span=(cx - wrx, cx + wrx * 0.8), vertical=False, noise=0.10, chroma=0.04)
    # water
    water = ic.intersect(ic.mask("ellipse", E(cx + 8, wcy + wry * 0.34, wrx * 0.88, wry * 0.64)), well)
    ic.fill(water, "#9ed6d2", "#1e5468", span=(wcy - wry * 0.3, wcy + wry), noise=0.06, chroma=0.05)
    tint(ic, ic.mask("ellipse", E(cx - wrx * 0.9, wcy + wry * 0.2, wrx * 0.45, wry * 1.2)), well, (30, 16, 4), 0.5, 20)
    for x0, y0, ln in ((-0.35, 0.25, 0.28), (-0.05, 0.42, 0.22), (0.25, 0.30, 0.16)):
        x, y = cx + wrx * x0, wcy + wry * y0
        ic.overlay(lambda d, x=x, y=y, ln=ln: d.line([(x, y), (x + wrx * ln, y + 2)], fill=(240, 252, 250, 150),
                                                     width=5), water)
    # lips: the back lip dark, the front lip catches the light
    ic.overlay(lambda d: d.arc(E(cx, wcy, wrx, wry), 180, 360, fill=(60, 34, 4, 200), width=5))
    ic.overlay(lambda d: d.arc(E(cx, wcy + 2, wrx, wry), 10, 170, fill=(255, 236, 180, 170), width=5))
    ic.overlay(lambda d: d.arc(E(cx, cy, rx - 2, ry - 2), 95, 175, fill=(255, 244, 200, 150), width=5))
    return union(bowl, edge, top, foot)


# ---------------------------------------------------------------- herbs
def hleaf(ic, base, deg, length, width, colors, droop=0.05):
    """Matte herb leaf (sage-like): oval, lit and shadow halves by tone, soft midrib."""
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    b = np.array(base, float)
    ts = np.linspace(0, 1, 20)
    spine = [b + d * length * t + np.array([0, droop * length * t * t]) for t in ts]
    hw = [width / 2 * math.sin(math.pi * t ** 0.7) for t in ts]
    s1 = [p + n * w for p, w in zip(spine, hw)]
    s2 = [p - n * w for p, w in zip(spine, hw)]
    pts = [tuple(p) for p in s1 + s2[::-1]]
    m = ic.poly_mask(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    k = ic.random.uniform(0.85, 1.1)
    c0 = tuple(min(255, int(v * k)) for v in _rgb(colors[0]))
    ic.fill(m, c0, colors[1], radial=(min(xs), min(ys), length * 1.3), noise=0.2, chroma=0.10)
    lower = s1 if n[1] > 0 else s2
    ic.shade(ic.poly_mask([tuple(p) for p in spine] + [tuple(p) for p in lower[::-1]]), (8, 16, 4), 0.32)
    ic.line([tuple(p) for p in spine[1:-4]], 3, (200, 220, 160, 70))
    ic.outline(pts, 3, (16, 26, 8, 110))


def _rgb(c):
    h = c.lstrip("#")
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def sprig(ic, base, deg, length, bend, leaf_len, pairs, colors, tip=True):
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    b = np.array(base, float)
    ts = np.linspace(0, 1, 30)
    spine = [b + d * length * t + n * bend * length * t * t for t in ts]
    ic.line([tuple(p) for p in spine], 10, (40, 52, 22))
    ic.line([tuple(p) for p in spine], 4, (118, 140, 70))
    for k in range(pairs):
        t = 0.30 + 0.62 * k / max(pairs - 1, 1)
        i = int(t * (len(ts) - 1))
        p = spine[i]
        q = spine[min(i + 1, len(ts) - 1)] - spine[max(i - 1, 0)]
        ang = math.degrees(math.atan2(q[1], q[0]))
        ln = leaf_len * (1.05 - 0.40 * t) * ic.random.uniform(0.9, 1.1)
        for sgn in (-1, 1):
            hleaf(ic, tuple(p), ang + sgn * ic.random.uniform(36, 50), ln, ln * 0.52, colors)
    if tip:
        p = spine[-1]
        q = spine[-1] - spine[-3]
        ang = math.degrees(math.atan2(q[1], q[0]))
        hleaf(ic, tuple(p - q * 0.5), ang, leaf_len * 0.65, leaf_len * 0.34, colors)


def lavender(ic, base, deg, length, bend):
    """Lavender stalk: a tight spike of small violet buds on its upper third."""
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    b = np.array(base, float)
    ts = np.linspace(0, 1, 40)
    spine = [b + d * length * t + n * bend * length * t * t for t in ts]
    ic.line([tuple(p) for p in spine], 7, (40, 52, 22))
    ic.line([tuple(p) for p in spine], 3, (120, 138, 80))
    ang = math.degrees(math.atan2(d[1], d[0]))
    for k, t in enumerate(np.linspace(0.52, 1.0, 22)):
        i = min(int(t * (len(ts) - 1)), len(ts) - 1)
        p = spine[i]
        r = 9 * (1.2 - 0.5 * t)
        side = 1 if k % 2 else -1
        c = p + n * (r * 0.75) * side
        bud = [(math.cos(u) * r * 1.7, math.sin(u) * r) for u in np.linspace(0, 2 * math.pi, 16, endpoint=False)]
        pts = ic.rotate(bud, tuple(c), ang + side * 28)
        ic.fill(ic.poly_mask(pts), LAVENDER[0], LAVENDER[1], radial=(c[0] - r, c[1] - r, r * 3.0), noise=0.15)
        ic.outline(pts, 2, (40, 20, 60, 110))


def herbs(ic, tie, stem_end, lean=-120, spread=1.0, size=1.0):
    """Tied bundle: cut stems run from the tie to ``stem_end``, the sprigs fan out around ``lean`` degrees."""
    tx, ty = tie
    ex, ey = stem_end
    ang = math.atan2(ey - ty, ex - tx)
    nx, ny = -math.sin(ang), math.cos(ang)
    for k in range(7):
        o = (k - 3) * 9
        p0, p1 = (tx + nx * o, ty + ny * o), (ex + nx * o * 1.3, ey + ny * o * 1.3)
        ic.line([p0, p1], 10, (40, 52, 22))
        ic.line([p0, p1], 4, (122, 140, 72))
        ic.draw.ellipse(E(p1[0], p1[1], 6, 5), fill=(196, 206, 150, 255))
    L, k = lean, size
    sprig(ic, tie, L - 36 * spread, 220 * k, 0.12, 112, 3, SAGE)
    sprig(ic, tie, L + 36 * spread, 220 * k, -0.12, 112, 3, GREEN)
    sprig(ic, tie, L - 16 * spread, 260 * k, 0.08, 120, 4, GREEN)
    lavender(ic, tie, L - 26 * spread, 300 * k, 0.04)
    sprig(ic, tie, L + 18 * spread, 255 * k, 0.05, 122, 4, SAGE)
    lavender(ic, tie, L - 2 * spread, 330 * k, -0.06)
    sprig(ic, tie, L + 4 * spread, 215 * k, -0.04, 108, 3, SAGE)
    lavender(ic, tie, L + 28 * spread, 290 * k, 0.08)
    sprig(ic, tie, L + 50 * spread, 170 * k, -0.10, 100, 2, GREEN)
    # twine wrapped round the bundle, across the stems
    dx, dy = math.cos(ang), math.sin(ang)
    for k in range(3):
        c = (tx + dx * (k * 11 - 6), ty + dy * (k * 11 - 6))
        a, b = (c[0] - nx * 40, c[1] - ny * 40), (c[0] + nx * 40, c[1] + ny * 40)
        ic.line([a, b], 11, (60, 26, 14))
        ic.line([(a[0] + 2, a[1] - 2), (b[0] - 4, b[1] - 3)], 4, (200, 110, 64))
    c = (tx + nx * 38, ty + ny * 38)
    ic.line([c, (c[0] + 30, c[1] + 34), (c[0] + 22, c[1] + 66)], 7, (130, 60, 34))


# ---------------------------------------------------------------- linen
def roll_lying(ic, F, rx, ry, v, turns=4.5):
    """Bandage roll lying with its spiral end towards the viewer; the body runs back along ``v``."""
    fx, fy = F
    body = Image.new("L", (S, S), 0)
    for t in np.linspace(0, 1, 28):
        body = ImageChops.lighter(body, ic.mask("ellipse", E(fx + v[0] * t, fy + v[1] * t, rx, ry)))
    face = ic.mask("ellipse", E(fx, fy, rx, ry))
    side = minus(body, face)
    bx, by = fx + v[0], fy + v[1]
    ic.fill(body, LINEN[0], LINEN[2], radial=(bx - rx * 0.3, by - ry * 1.0, ry * 2.2), noise=0.07, chroma=0.03)
    tint(ic, ic.mask("ellipse", E(bx + rx * 0.75, by + ry * 0.55, rx * 0.8, ry * 0.95)), side, (60, 36, 12), 0.6, 30)
    tint(ic, ic.mask("ellipse", E(bx - rx * 0.35, by - ry * 0.72, rx * 0.75, ry * 0.22)), side, (255, 252, 238), 0.45, 26)
    # weave: faint threads running round the roll, generator lines give the cylinder its turn
    for th in np.linspace(math.radians(-150), math.radians(60), 26):
        p = (fx + math.cos(th) * rx, fy + math.sin(th) * ry)
        ic.overlay(lambda d, p=p: d.line([p, (p[0] + v[0], p[1] + v[1])], fill=(110, 86, 50, 24), width=3), side)
    for t in np.linspace(0.15, 0.9, 5):  # the wraps' edges show as faint rings near the face
        ic.overlay(lambda d, t=t: d.arc(E(fx + v[0] * t, fy + v[1] * t, rx, ry), 230, 430,
                                        fill=(120, 96, 60, 30), width=3), side)
    # face
    ic.fill(face, FACE[0], FACE[1], radial=(fx - rx * 0.55, fy - ry * 0.65, ry * 2.1), noise=0.06, chroma=0.03)
    # wound tight, no core: one fine spiral of layers from the centre out
    spiral(ic, fx, fy, rx * 0.97, ry * 0.97, turns, 0.07, (104, 78, 44, 165), 6, face, rot=0.6)
    spiral(ic, fx, fy, rx * 0.97, ry * 0.97, turns, 0.07, (255, 250, 232, 120), 3, face, rot=0.6, shift=(-5, -5))
    tint(ic, ic.mask("ellipse", E(fx + rx * 0.45, fy + ry * 0.5, rx * 0.85, ry * 0.8)), face, (70, 46, 20), 0.32, 26)
    tint(ic, ic.mask("ellipse", E(fx + 2, fy + 2, rx * 0.09, ry * 0.08)), face, (70, 50, 26), 0.85, 3)
    ic.overlay(lambda d: d.ellipse(E(fx, fy, rx, ry), outline=(96, 72, 40, 200), width=6))
    return body


def smooth(pts, n=12):
    """Catmull-Rom curve through ``pts`` (end points kept)."""
    P = [np.array(pts[0], float)] + [np.array(p, float) for p in pts] + [np.array(pts[-1], float)]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                                    + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)))
    out.append(tuple(P[-2]))
    return out


def soft_tail(ic, near, far, near2, far2):
    """The bandage's loose end lying on the ground: soft wavy edges and ripples, lit on top, then a
    half twist that shows the shaded underside up to the frayed cut end."""
    a, b = smooth(near), smooth(far)
    m1 = ic.poly_mask(a + b[::-1])
    xs = [p[0] for p in a + b]
    ic.fill(m1, "#fff8e8", "#d6c098", span=(min(xs), max(xs)), vertical=False, noise=0.07, chroma=0.03)
    x0, x1 = min(xs), max(xs)
    for f, k in ((0.3, 1), (0.48, -1), (0.66, 1)):  # soft ripples across the strip
        x = x0 + (x1 - x0) * f
        band = ic.poly_mask([(x - 10, 820), (x + 16, 820), (x - 14, 1000), (x - 40, 1000)])
        tint(ic, band, m1, (90, 64, 30) if k > 0 else (255, 252, 240), 0.16 if k > 0 else 0.35, 10)
    ic.line(a, 7, (100, 76, 44, 215))
    ic.line(b, 4, (130, 104, 66, 150))
    c, d = smooth(near2, 8), smooth(far2, 8)
    m2 = ic.poly_mask(c + d[::-1])
    xs2 = [p[0] for p in c + d]
    ic.fill(m2, "#a68e68", "#eadcbc", span=(min(xs2), max(xs2)), vertical=False, noise=0.07, chroma=0.03)
    ic.line(c, 5, (90, 68, 38, 210))
    ic.line(d, 5, (255, 248, 228, 180))
    ic.line([c[-1], d[-1]], 5, (90, 68, 38, 210))
    e0, e1 = np.array(c[-1]), np.array(d[-1])
    for t in (0.12, 0.32, 0.52, 0.72, 0.9):
        q = e0 + (e1 - e0) * t
        ic.line([tuple(q), (q[0] + ic.random.uniform(14, 24), q[1] + ic.random.uniform(-4, 6))], 3,
                (232, 214, 176, 230))
    return union(m1, m2)


# ---------------------------------------------------------------- drawing
def draw(ic):
    ic.grade.update({"mute": 1.0, "gamma": 0.88, "light": 0.12, "rim": 0.22, "soften": 1.0})
    cx, cy, rx, ry, depth = 600, 420, 370, 128, 210
    bmask = basin(ic, cx, cy, rx, ry, depth)

    # a tied bundle of herbs laid across the back of the basin, leaves spilling to the left
    herbs(ic, (690, 318), (850, 345), lean=194, spread=0.95, size=1.05)

    # the roll's loose end on the ground in front, running right, one half twist before its frayed end
    near = [(300, 905), (420, 935), (520, 948), (590, 940), (616, 924)]
    far = [(460, 839), (530, 866), (580, 886), (606, 906), (616, 924)]
    near2 = [(616, 924), (650, 946), (690, 952)]
    far2 = [(616, 924), (656, 906), (700, 900)]
    tmask = soft_tail(ic, near, far, near2, far2)

    # bandage roll, spiral end to the viewer
    tint(ic, ic.mask("ellipse", E(480, 620, 230, 180)), bmask, (30, 14, 0), 0.55, 30)
    tint(ic, ic.mask("ellipse", E(480, 870, 90, 24)), tmask, (60, 40, 16), 0.22, 16)
    tint(ic, ic.mask("ellipse", E(330, 906, 120, 18)), tmask, (60, 40, 16), 0.4, 10)
    roll_lying(ic, (310, 715), 124, 188, (150, -62), turns=4.2)
