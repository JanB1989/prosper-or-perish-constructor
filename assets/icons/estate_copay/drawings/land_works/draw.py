"""Land Improvement Cost (copay group land_works): a wooden sluice gate in a stone-lined channel.

One compact object seen from the front, a little above and from the left: two ashlar piers form a
short stone channel; between them a plank shutter on two pegged stems is raised in its grooves, the
held-back water lies brim high behind it, white water bursts out under its foot and pours over the
front sill. A crossbeam on the pier heads carries the stems. The channel recedes up and to the left,
so the mass sits top left and the coin stack takes the lower right.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon, SIZE

SEED = 17

# oblique projection: depth z recedes up and to the left (we see the front, the tops and the
# left-facing sides, which the upper-left light catches)
DX, DY = -0.30, -0.46


def P(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    return (x + DX * z, y + DY * z)


# ---- world layout --------------------------------------------------------------------------------
XL0, XL1 = 178, 294        # left pier
XR0, XR1 = 712, 828        # right pier
TOP, FOOT = 300, 780       # pier head (world y) and foot of the front
ZB = 250                   # depth of the piers
ZG = 140                   # gate plane (front face of the shutter)
TH = 26                    # shutter thickness
GT, GB = 380, 536          # shutter top and foot (raised)
YU = 392                  # held-back water, just below the shutter head
YW = 646                   # downstream water = sill lip
STEMS = (XL1 + 104, XR0 - 104)

STONE, STONE_DK = "#c6a272", "#5a4026"
TOPS, TOPS_DK = "#f6dfae", "#c8a26a"
SIDE, SIDE_DK = "#e2c28e", "#987046"
WOOD, WOOD_DK = "#c87e36", "#5e3216"


# ---- helpers -------------------------------------------------------------------------------------
def layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    lay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def composite(ic: Icon, lay: Image.Image, mask: Image.Image | None = None) -> None:
    if mask is not None:
        clip = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        clip.paste(lay, (0, 0), mask)
        lay = clip
    ic.image.alpha_composite(lay)


def plane(o, eu, ev):
    """Point function of a flat face: o + u * eu + v * ev (projected)."""
    return lambda u, v: (o[0] + eu[0] * u + ev[0] * v, o[1] + eu[1] * u + ev[1] * v)


def quad(p, u0, u1, v0, v1):
    return [p(u0, v0), p(u1, v0), p(u1, v1), p(u0, v1)]


def masonry(ic: Icon, p, U: float, V: float, c1, c2, span, vertical=True, course=(50, 70), length=(80, 140),
            bevel: float = 1.0, grime: bool = True, damp: bool = True) -> Image.Image:
    """Dressed stone face on the plane ``p`` (u along the courses, v across them): per-block tone,
    lit top and left bevels, dark bottom and right joints, grime from the top, damp darker foot."""
    pts = quad(p, 0, U, 0, V)
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, span, vertical, noise=0.22, chroma=0.12)
    R = ic.random
    lay, d = layer()
    v, k = 0.0, 0
    while v < V - 4:
        vb = min(v + R.randint(*course), V)
        u = -R.uniform(0, length[0]) if k % 2 else -R.uniform(length[0] * 0.3, length[0] * 0.7)
        while u < U:
            ub = u + R.uniform(*length)
            a, b = max(u, 0), min(ub, U)
            if b - a > 8:
                t = R.uniform(-1, 1)
                d.polygon(quad(p, a, b, v, vb), fill=(255, 236, 200, int(40 * t)) if t > 0 else (40, 22, 8, int(-46 * t)))
                d.line([p(a + 6, v + 6), p(b - 6, v + 6)], fill=(255, 244, 220, int(110 * bevel)), width=6)
                d.line([p(a + 6, v + 6), p(a + 6, vb - 6)], fill=(255, 244, 220, int(60 * bevel)), width=5)
                d.line([p(a + 3, vb - 3), p(b - 2, vb - 3)], fill=(42, 24, 10, 130), width=6)
                d.line([p(b - 3, v + 2), p(b - 3, vb - 2)], fill=(42, 24, 10, 100), width=5)
            u = ub
        v = vb
        k += 1
    composite(ic, lay, m)
    if grime:
        for _ in range(int(U / 45)):
            su = R.uniform(0, U)
            ln = R.uniform(0.2, 0.6) * V
            w = R.uniform(6, 14)
            ic.shade(ic.intersect(m, ic.poly_mask(quad(p, su - w, su + w, 0, ln))), (40, 26, 12), R.uniform(0.1, 0.2), blur=7)
    if damp:
        ic.shade(ic.intersect(m, ic.poly_mask(quad(p, -20, U + 20, V * 0.7, V + 20))), (20, 34, 30), 0.4, blur=22)
        for _ in range(int(U / 40)):   # moss in the damp courses
            mu, mv = R.uniform(0, U), V - R.uniform(10, V * 0.25)
            cx, cy = p(mu, mv)
            ic.shade(ic.intersect(m, ic.poly_mask(ic.jitter(cx, cy, R.uniform(12, 30), R.uniform(7, 14), 8, 0.3))),
                     (70, 100, 34), R.uniform(0.3, 0.5), blur=4)
    ic.outline(pts, 5, (40, 24, 10, 200))
    return m


def planks(ic: Icon, pts, c1=WOOD, c2=WOOD_DK, board: float = 44) -> Image.Image:
    """Vertical board panel: per-board tone, grain strokes, dark joints with a lit edge."""
    m = ic.poly_mask(pts)
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    ic.fill(m, c1, c2, (min(xs) - 60, max(xs) + 120), vertical=False, noise=0.2, chroma=0.12)
    R = ic.random
    lay, d = layer()
    x = min(xs)
    while x < max(xs):
        w = board * R.uniform(0.85, 1.15)
        t = R.uniform(-1, 1)
        d.rectangle((x, min(ys), x + w, max(ys)), fill=(255, 216, 160, int(36 * t)) if t > 0 else (24, 10, 2, int(-54 * t)))
        for _ in range(3):
            gx = x + R.uniform(5, w - 5)
            d.line([(gx, min(ys)), (gx + R.uniform(-5, 5), max(ys))], fill=(56, 26, 6, 80), width=3)
        d.line([(x, min(ys)), (x, max(ys))], fill=(36, 18, 4, 200), width=6)
        d.line([(x + 6, min(ys)), (x + 6, max(ys))], fill=(255, 222, 170, 70), width=3)
        x += w
    composite(ic, lay, m)
    return m


def foam(ic: Icon, cx: float, cy: float, rx: float, ry: float, n: int, rmin=10, rmax=26,
         clip: Image.Image | None = None, under=(34, 112, 146)) -> Image.Image:
    """Churned white water as one soft mass: lumpy edge, lit tops, blue-grey undersides, spray."""
    R = ic.random
    m = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(m)
    blobs = []
    for _ in range(n):
        a = R.uniform(0, 2 * math.pi)
        rr = R.uniform(0, 1) ** 0.55
        x, y = cx + math.cos(a) * rx * rr, cy + math.sin(a) * ry * rr
        r = R.uniform(rmin, rmax)
        d.ellipse((x - r, y - r * 0.72, x + r, y + r * 0.72), fill=255)
        blobs.append((x, y, r))
    m = m.filter(ImageFilter.GaussianBlur(3)).point(lambda v: 255 if v > 100 else 0)
    if clip is not None:
        m = ic.intersect(m, clip)
    ic.fill(m, "#ffffff", "#bfe6f0", (cy - ry - rmax, cy + ry + rmax), noise=0.08, chroma=0.04)
    for x, y, r in blobs:
        ic.shade(ic.intersect(m, ic.mask("ellipse", (x - r * 0.9, y + r * 0.05, x + r, y + r * 0.85))), under, 0.22, blur=5)
    ic.shade(ic.intersect(m, ic.mask("rectangle", (0, cy + ry * 0.2, SIZE, SIZE))), under, 0.3, blur=12)
    lay, dd = layer()
    for _ in range(n // 3):
        x, y = cx + R.uniform(-rx, rx) * 1.05, cy - ry - R.uniform(0, rmax * 1.6)
        r = R.uniform(3, 7)
        dd.ellipse((x - r, y - r, x + r, y + r), fill=(240, 250, 252, 200))
    composite(ic, lay, clip)
    return m


# ---- parts ---------------------------------------------------------------------------------------
def pier_top(ic: Icon, x0: float, x1: float) -> Image.Image:
    """Coping slab on the pier head: lit, two joints across, a bright front arris."""
    topf = plane(P(x0, TOP, ZB), (1, 0), (-DX, -DY))   # u along x, v from the back to the front
    tp = quad(topf, -8, x1 - x0 + 8, -8, ZB + 10)
    tm = ic.poly_mask(tp)
    ic.fill(tm, TOPS, TOPS_DK, (P(0, TOP, ZB)[1], TOP + 10), noise=0.2, chroma=0.1)
    for v in (ZB * 0.36, ZB * 0.7):
        ic.line([topf(-8, v), topf(x1 - x0 + 8, v)], 5, (80, 50, 24, 170))
        ic.line([topf(-8, v + 7), topf(x1 - x0 + 8, v + 7)], 4, (255, 250, 226, 110))
    ic.line([topf(-6, ZB + 6), topf(x1 - x0 + 6, ZB + 6)], 5, (255, 252, 236, 170))
    ic.outline(tp, 5, (40, 24, 10, 210))
    # the slab's front edge, a thin dark band below the arris
    edge = [topf(-8, ZB + 10), topf(x1 - x0 + 8, ZB + 10), (topf(x1 - x0 + 8, ZB + 10)[0], TOP + 26),
            (topf(-8, ZB + 10)[0], TOP + 26)]
    ic.fill(ic.poly_mask(edge), "#a07848", "#6e4c2a", noise=0.2)
    ic.outline(edge, 4, (40, 24, 10, 210))
    return tm


def pier(ic: Icon, x0: float, x1: float, outer_side: bool) -> None:
    front = plane(P(x0, TOP + 26), (1, 0), (0, 1))
    if outer_side:   # the outer face of the left pier faces the light
        sidef = plane(P(x0, TOP, ZB), (-DX, -DY), (0, 1))
        masonry(ic, sidef, ZB, FOOT - TOP, SIDE, SIDE_DK, (P(x0, 0, ZB)[0] - 30, x0 + 20), vertical=False)
    masonry(ic, front, x1 - x0, FOOT - TOP - 26, STONE, STONE_DK, (TOP - 40, FOOT + 60))
    ic.shade(ic.poly_mask(quad(front, 0, x1 - x0, 0, 30)), (0, 0, 0), 0.45, blur=8)   # under the coping
    pier_top(ic, x0, x1)


def inner_face(ic: Icon) -> None:
    """Left-facing inner face of the right pier (lit), with the shutter groove and a wet water line."""
    p = plane(P(XR0, TOP, ZB), (-DX, -DY), (0, 1))
    V = YW + 40 - TOP
    m = masonry(ic, p, ZB, V, SIDE, SIDE_DK, (P(XR0, 0, ZB)[0], XR0), vertical=False, damp=False)
    zg0, zg1 = ZB - ZG - TH - 4, ZB - ZG + 8
    ic.shade(ic.poly_mask(quad(p, zg0, zg1, 26, V)), (24, 12, 4), 0.7, blur=2)
    ic.line([p(zg1, 26), p(zg1, V)], 3, (255, 240, 210, 110))
    ic.shade(ic.intersect(m, ic.poly_mask(quad(p, 0, ZB, YU - TOP - 16, V))), (14, 44, 50), 0.4, blur=10)
    ic.shade(ic.poly_mask(quad(p, 0, ZB, 0, 34)), (0, 0, 0), 0.4, blur=8)


def upstream(ic: Icon) -> None:
    """The held-back water, brim high behind the shutter, a lighter far edge, a few ripples."""
    pts = [P(XL1 - 30, YU, ZG + TH), P(XR0, YU, ZG + TH), P(XR0, YU, ZB), P(XL1 - 30, YU, ZB)]
    m = ic.poly_mask(pts)
    ic.fill(m, "#a6ecf6", "#1a6e98", (P(0, YU, ZB)[1] - 6, P(0, YU, ZG)[1] + 10), noise=0.08, chroma=0.06)
    lay, d = layer()
    R = ic.random
    for _ in range(12):
        z = R.uniform(ZG + TH + 10, ZB - 6)
        x = R.uniform(XL1, XR0 - 40)
        a, b = P(x, YU, z), P(x + R.uniform(30, 70), YU, z)
        d.line([a, b], fill=(240, 252, 255, 170), width=5)
        d.line([(a[0] + 4, a[1] + 6), (b[0] + 4, b[1] + 6)], fill=(10, 60, 90, 90), width=4)
    composite(ic, lay, m)
    ic.outline(pts, 4, (16, 40, 52, 170))


def shutter(ic: Icon) -> None:
    """Raised plank shutter with two iron straps; its lit top edge shows."""
    x0, y0 = P(XL1 - 30, GT, ZG)
    x1, y1 = P(XR0, GB, ZG)
    th = [P(XL1 - 30, GT, ZG), P(XR0, GT, ZG), P(XR0, GT, ZG + TH), P(XL1 - 30, GT, ZG + TH)]
    ic.fill(ic.poly_mask(th), "#f0bc7a", "#c08446", noise=0.18)
    ic.outline(th, 4, (40, 20, 6, 210))
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    m = planks(ic, pts)
    for f in (0.24, 0.8):
        y = y0 + (y1 - y0) * f
        band = [(x0, y - 14), (x1, y - 14), (x1, y + 14), (x0, y + 14)]
        ic.fill(ic.poly_mask(band), "#6a6a70", "#26262a", (y - 14, y + 14), noise=0.15)
        ic.line([(x0, y - 10), (x1, y - 10)], 3, (226, 226, 222, 120))
        for bx in np.arange(x0 + 30, x1, 58):
            ic.draw.ellipse((bx - 7, y - 7, bx + 7, y + 7), fill=(30, 28, 28, 255))
            ic.draw.ellipse((bx - 5, y - 6, bx + 1, y), fill=(180, 178, 170, 255))
        ic.outline(band, 3, (16, 14, 12, 210))
    ic.shade(ic.intersect(m, ic.mask("rectangle", (0, y1 - 60, SIZE, y1))), (14, 34, 40), 0.5, blur=12)   # wet foot
    lay, d = layer()   # drips off the foot
    for x in np.arange(x0 + 14, x1 - 6, 24):
        d.line([(x, y1 - 4), (x + 1, y1 + ic.random.uniform(8, 22))], fill=(206, 238, 246, 190), width=5)
    composite(ic, lay)
    ic.outline(pts, 5, (36, 18, 4, 220))


def stem(ic: Icon, x: float, y_from: float, y_to: float, w: float = 42, holes: bool = False) -> None:
    """Squared oak stem bolted to the shutter face, pierced with peg holes above the beam."""
    z = ZG - 12
    a = P(x - w / 2, y_to, z)
    b = P(x + w / 2, y_from, z)
    pts = [(a[0], a[1]), (b[0], a[1]), (b[0], b[1]), (a[0], b[1])]
    m = ic.poly_mask(pts)
    ic.fill(m, "#d8984e", "#6a3a14", (a[0], b[0]), vertical=False, noise=0.2)
    ic.line([(a[0] + w * 0.24, a[1] + 4), (a[0] + w * 0.24, b[1] - 4)], 5, (255, 226, 170, 130))
    ic.shade(ic.intersect(m, ic.mask("rectangle", (a[0] + w * 0.62, 0, b[0] + 2, SIZE))), (30, 12, 2), 0.4)
    if holes:
        cx = (a[0] + b[0]) / 2
        for yy in np.arange(a[1] + 26, b[1] - 12, 40):
            ic.draw.ellipse((cx - 8, yy - 8, cx + 8, yy + 8), fill=(28, 14, 4, 255))
        # the iron pin that holds the shutter up, resting on the beam
        py = b[1] - 16
        pin = [(cx - 40, py - 7), (cx + 38, py - 7), (cx + 38, py + 7), (cx - 40, py + 7)]
        ic.fill(ic.poly_mask(pin), "#9a9aa0", "#2a2a30", (py - 7, py + 7), noise=0.1)
        ic.outline(pin, 3, (16, 14, 12, 220))
    ic.outline(pts, 4, (36, 18, 4, 210))
    sh = [(b[0], a[1] + 24), (b[0] + 24, a[1] + 34), (b[0] + 24, b[1] + 10), (b[0], b[1])]
    ic.shade(ic.poly_mask(sh), (10, 4, 0), 0.35, blur=8)


def crossbeam(ic: Icon) -> None:
    """Heavy squared beam laid across the pier heads above the shutter grooves."""
    xa, xb = XL0 - 36, XR1 + 18
    za, zb = ZG - 30, ZG + 30
    yt, yb = TOP - 60, TOP
    front = [P(xa, yt, za), P(xb, yt, za), P(xb, yb, za), P(xa, yb, za)]
    topb = [P(xa, yt, za), P(xb, yt, za), P(xb, yt, zb), P(xa, yt, zb)]
    end = [P(xa, yt, za), P(xa, yt, zb), P(xa, yb, zb), P(xa, yb, za)]
    # contact shadow on the pier heads, cast shadow over the held-back water and the shutter head
    ic.shade(ic.poly_mask([P(xa, TOP - 4, za - 12), P(xb, TOP - 4, za - 12), P(xb + 30, TOP + 50, za - 12),
                           P(xa + 30, TOP + 50, za - 12)]), (10, 4, 0), 0.4, blur=14)
    ic.fill(ic.poly_mask(topb), "#eab06a", "#b47a40", (topb[2][1], topb[0][1]), noise=0.2)
    ic.outline(topb, 4, (40, 20, 6, 200))
    m = ic.poly_mask(front)
    ic.fill(m, "#b46e2c", "#5e3212", (yt - 63, yb - 50), noise=0.22, chroma=0.12)
    R = ic.random
    lay, d = layer()
    for _ in range(26):
        y = R.uniform(front[0][1] + 6, front[2][1] - 6)
        x = R.uniform(front[0][0], front[1][0] - 60)
        d.line([(x, y), (x + R.uniform(60, 170), y + R.uniform(-2, 2))], fill=(56, 26, 6, 90), width=3)
    d.line([(front[0][0] + 6, front[0][1] + 7), (front[1][0] - 6, front[1][1] + 7)], fill=(255, 224, 170, 120), width=4)
    composite(ic, lay, m)
    ic.outline(front, 5, (36, 18, 4, 220))
    ic.fill(ic.poly_mask(end), "#e4ac6c", "#a86c36", noise=0.2)
    ex, ey = P(xa, (yt + yb) / 2, (za + zb) / 2)
    for r in (8, 17):
        ic.overlay(lambda d, r=r: d.ellipse((ex - r * 0.6, ey - r, ex + r * 0.6, ey + r), outline=(120, 66, 26, 160), width=3))
    ic.outline(end, 4, (36, 18, 4, 210))


def outflow(ic: Icon) -> None:
    """Dark throat under the raised shutter, the water bursting out of it and racing to the sill."""
    xa, ya = P(XL1 - 30, GB, ZG)
    xb, yb = P(XR0, YW, ZG)
    ic.fill(ic.mask("rectangle", (xa, ya, xb, yb + 10)), "#0c2430", "#06141c", noise=0.05)
    # downstream surface from the shutter foot to the sill lip
    pts = [P(XL1, YW, ZG), P(XR0, YW, ZG), P(XR0, YW, 0), P(XL1, YW, 0)]
    wm = ic.poly_mask(pts)
    ic.fill(wm, "#2a9fd4", "#14689e", (P(0, YW, ZG)[1], YW), noise=0.1, chroma=0.06)
    lay, d = layer()
    R = ic.random
    for _ in range(40):
        z0 = R.uniform(14, ZG)
        x = R.uniform(XL1 - 30, XR0)
        L = R.uniform(40, 90)
        p0, p1 = P(x, YW, z0), P(x, YW, max(0, z0 - L))
        d.line([p0, p1], fill=(236, 250, 255, R.randint(130, 220)), width=5)
        d.line([(p0[0] + 8, p0[1]), (p1[0] + 8, p1[1])], fill=(8, 50, 80, 100), width=4)
    composite(ic, lay, wm)
    # the jet rolling out under the shutter foot: glassy blue tongue, white crest
    tongue = []
    for t in np.linspace(0, 1, 32):
        tongue.append((xa + (xb - xa) * t, ya + 34 + 7 * math.sin(t * 11)))
    tongue += [(xb, yb + 18), (xa, yb + 18)]
    tm = ic.poly_mask(tongue)
    ic.fill(tm, "#6cd0ee", "#16689e", (ya + 10, yb + 18), noise=0.1)
    lay, d = layer()
    d.line([(x, y + 10) for x, y in tongue[:32]], fill=(245, 254, 255, 235), width=12, joint="curve")
    d.line([(x, y + 26) for x, y in tongue[:32]], fill=(200, 240, 250, 120), width=6, joint="curve")
    for x in np.arange(xa + 20, xb, 38):
        y0 = ya + R.uniform(40, 56)
        d.line([(x, y0), (x + R.uniform(-4, 4), y0 + R.uniform(18, 36))], fill=(230, 250, 255, R.randint(90, 160)), width=4)
    composite(ic, lay, tm)
    ic.shade(ic.mask("rectangle", (xa, ya, xb, ya + 24)), (0, 0, 0), 0.55, blur=6)
    cx, cy = P((XL1 + XR0) / 2, YW, ZG - 20)
    foam(ic, cx - 20, cy + 2, (XR0 - XL1) * 0.56, 20, 56, 10, 24, clip=wm)


def cascade(ic: Icon) -> None:
    """The sill front between the piers, the water curling over the lip and pouring down it."""
    sill = plane(P(XL1, YW), (1, 0), (0, 1))
    masonry(ic, sill, XR0 - XL1, FOOT - YW, STONE, STONE_DK, (YW, FOOT), course=(40, 52))
    x0, x1 = XL1, XR0
    ts = np.linspace(0, 1, 24)
    left = [(x0 - 6 * math.sin(math.pi * t * 0.9), YW - 4 + (FOOT - YW) * t) for t in ts]
    right = [(x1 + 6 * math.sin(math.pi * t * 0.9), YW - 4 + (FOOT - YW) * t) for t in ts]
    pts = left + right[::-1]
    sm = ic.poly_mask(pts)
    ic.fill(sm, "#8ee2f6", "#125c94", (YW, FOOT - 10), noise=0.1, chroma=0.05)
    lay, d = layer()
    R = ic.random
    for x in np.arange(x0 + 8, x1, 17):
        y0 = YW + R.uniform(8, 34)
        d.line([(x, y0), (x + R.uniform(-4, 4), y0 + R.uniform(40, 110))],
               fill=(255, 255, 255, R.randint(90, 200)), width=R.choice((4, 5, 6)))
    for x in np.arange(x0 + 14, x1, 24):
        y0 = YW + R.uniform(24, 70)
        d.line([(x, y0), (x + R.uniform(-3, 3), y0 + R.uniform(40, 80))], fill=(10, 64, 100, 110), width=5)
    composite(ic, lay, sm)
    ic.line([(x0, YW + 2), (x1, YW + 2)], 10, (250, 254, 255, 240))    # glassy curl over the lip
    ic.line([(x0, YW + 15), (x1, YW + 15)], 4, (24, 96, 132, 150))
    foam(ic, (x0 + x1) / 2 - 10, FOOT - 4, (x1 - x0) * 0.56, 20, 80, 12, 28)


# ---- composition ---------------------------------------------------------------------------------
def draw(ic: Icon) -> None:
    ic.grade = {"mute": 1.0, "gamma": 0.86, "light": 0.14, "rim": 0.24, "soften": 1.0}
    # back to front
    pier(ic, XR0, XR1, outer_side=False)   # the right pier's outer side faces away
    inner_face(ic)
    upstream(ic)
    shutter(ic)
    for x in STEMS:
        stem(ic, x, GT + 140, TOP - 60)
    outflow(ic)
    cascade(ic)
    pier(ic, XL0, XL1, outer_side=True)
    # the left pier shades the left end of the shutter and the water in front of it
    ic.shade(ic.poly_mask([P(XL1, TOP + 30, ZG), P(XL1 + 60, TOP + 70, ZG), P(XL1 + 60, YW, ZG), P(XL1 + 30, YW, 0),
                           P(XL1, YW, 0)]), (4, 10, 24), 0.35, blur=18)
    crossbeam(ic)
    for x in STEMS:
        stem(ic, x, TOP - 60, TOP - 168, holes=True)
