"""Co-payment modifier icon, group ``carriers`` ("Carrier Cost, Paid by the Burghers").

Subject: a two-wheeled carter's cart loaded with three roped bales, seen from the front-left and a little
above (cabinet view: the near side square to the viewer, depth running up and to the right). The big
spoked near wheel and the pale roped bales carry the meaning; the shafts run off to the lower right,
where the shared coin stack covers their tips.

Helpers adapted from the transport-family drawings (carrier_inn, logistics good): ``union``, ``tint``,
``paste_clipped``, ``rim``, ``hboards``, ``rope``, ``wheel``; new here: ``pr`` (cabinet projection),
``bowed`` (bulging quad), ``soften_in`` (blur colour inside a mask only), ``bale``, ``beam``.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon

SEED = 23
KX, KY = 0.42, 0.34          # one unit of depth moves 0.40 px right and 0.30 px up
IRON = (48, 46, 46)

# cart layout (screen px on the 1024 canvas, near side of the cart)
BX0, BX1 = 90, 590           # bed, rear to front
TOP, BOT = 455, 540          # near side board
DEPTH = 260                  # bed width
AXLE = (330, 600)
R = 196                      # wheel radius


def pr(x: float, y: float, z: float = 0.0) -> tuple[float, float]:
    return (x + z * KX, y - z * KY)


# ---------------------------------------------------------------- helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a: Image.Image, *bs: Image.Image) -> Image.Image:
    out = a
    for b in bs:
        out = ImageChops.subtract(out, b)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def paste_clipped(ic: Icon, lay: Image.Image, m: Image.Image) -> None:
    clipped = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clipped.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clipped)


def rim(ic: Icon, m: Image.Image, width: int = 4, color=(40, 24, 12), alpha: float = 0.75) -> None:
    """Soft dark edge just inside a mask (a form's contour without a hard outline)."""
    inner = m.filter(ImageFilter.MinFilter(2 * width + 1))
    tint(ic, ImageChops.subtract(m, inner), m, color, alpha, width * 0.6)


def soften_in(ic: Icon, mask: Image.Image, radius: float) -> None:
    """Blur the colour inside ``mask`` without pulling in colour from outside it (rounded, painted forms)."""
    rgb = np.asarray(ic.image.convert("RGB"), float)
    m = np.asarray(mask, float) / 255
    blur = lambda a: np.asarray(Image.fromarray(np.clip(a, 0, 255).astype("uint8")).filter(  # noqa: E731
        ImageFilter.GaussianBlur(radius)), float)
    den = blur(m * 255) / 255
    num = np.stack([blur(rgb[..., i] * m) for i in range(3)], -1)
    out = num / np.maximum(den, 1e-3)[..., None]
    lay = Image.fromarray(np.clip(out, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    ic.image.paste(lay, (0, 0), mask)


def round_mask(m: Image.Image, r: float) -> Image.Image:
    """Round the corners of a mask: blur, then a narrow threshold ramp."""
    return m.filter(ImageFilter.GaussianBlur(r)).point(lambda v: max(0, min(255, (v - 112) * 8)))


def bowed(quad, bulge: float, n: int = 14) -> list[tuple[float, float]]:
    """Quad whose edges bow outwards by ``bulge`` x edge length (a stuffed bale face)."""
    q = [np.array(p, float) for p in quad]
    c = sum(q) / 4
    out = []
    for i in range(4):
        p, r = q[i], q[(i + 1) % 4]
        d = r - p
        ln = float(np.hypot(*d))
        nrm = np.array([-d[1], d[0]]) / ln
        if np.dot(nrm, (p + r) / 2 - c) < 0:
            nrm = -nrm
        for t in np.linspace(0, 1, n, endpoint=False):
            out.append(tuple(p + d * t + nrm * bulge * ln * math.sin(math.pi * t)))
    return out


def rope(ic: Icon, pts, width: int = 10, dent: bool = True) -> None:
    """Twisted hemp rope: a soft dent shadow, dark core, light strand and twist ticks."""
    pts = [tuple(p) for p in pts]
    if dent:
        ic.overlay(lambda d: d.line([(x + 5, y + 6) for x, y in pts], fill=(20, 10, 2, 90), width=width + 8,
                                    joint="curve"))
    ic.line(pts, width + 6, (58, 38, 18))
    ic.line(pts, width, (200, 160, 98))
    seg = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / (width * 0.95)))
        for i in range(n):
            t = (i + 0.5) / n
            seg.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, math.atan2(y1 - y0, x1 - x0)))
    ic.overlay(lambda d: [d.line([(x - math.cos(a + 0.9) * width * 0.5, y - math.sin(a + 0.9) * width * 0.5),
                                  (x + math.cos(a + 0.9) * width * 0.5, y + math.sin(a + 0.9) * width * 0.5)],
                                 fill=(96, 62, 28, 190), width=3) for x, y, a in seg])
    ic.line([(x - 1, y - width * 0.28) for x, y in pts], max(2, width // 4), (246, 222, 170, 150))


def hboards(ic: Icon, pts, c1="#8a6442", c2="#4e3522", board: float = 24) -> Image.Image:
    """Horizontal boards (cart sides): per-board tone, lit top edge, dark joint below, grain."""
    m = ic.poly_mask(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ic.fill(m, c1, c2, (min(ys), max(ys)), noise=0.2)
    rnd = ic.random.uniform
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    y = min(ys)
    while y < max(ys):
        h = board * rnd(0.85, 1.15)
        t = rnd(-1, 1)
        d.rectangle((min(xs), y, max(xs), y + h), fill=(255, 225, 180, int(30 * t)) if t > 0 else (20, 12, 6, int(-44 * t)))
        for _ in range(5):
            gx = rnd(min(xs), max(xs))
            gy = y + rnd(4, max(5, h - 4))
            d.line([(gx, gy), (gx + rnd(50, 140), gy + rnd(-2, 2))], fill=(40, 24, 12, 70), width=2)
        d.line([(min(xs), y + 2), (max(xs), y + 2)], fill=(255, 232, 192, 60), width=3)
        d.line([(min(xs), y + h), (max(xs), y + h)], fill=(30, 18, 10, 160), width=4)
        y += h
    paste_clipped(ic, lay, m)
    return m


def beam(ic: Icon, p0, p1, w0: float, w1: float | None = None, c1="#9a6c42", c2="#4a3020") -> Image.Image:
    """Squared timber, optionally tapering from ``w0`` to ``w1``: lit upper face, dark lower half, grain."""
    w1 = w0 if w1 is None else w1
    (x0, y0), (x1, y1) = p0, p1
    ln = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / ln, (x1 - x0) / ln
    if ny < 0:
        nx, ny = -nx, -ny
    a, b = w0 / 2, w1 / 2
    pts = [(x0 - nx * a, y0 - ny * a), (x1 - nx * b, y1 - ny * b), (x1 + nx * b, y1 + ny * b), (x0 + nx * a, y0 + ny * a)]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(y0, y1) - a, max(y0, y1) + a), noise=0.18)
    ic.shade(ic.intersect(ic.poly_mask([(x0, y0), (x1, y1), pts[2], pts[3]]), m), (16, 8, 2), 0.38)
    ic.line([(x0 - nx * a * 0.55, y0 - ny * a * 0.55), (x1 - nx * b * 0.55, y1 - ny * b * 0.55)], 4, (255, 226, 176, 90))
    rnd = ic.random.uniform
    for _ in range(int(ln / 60)):
        t = rnd(0, 0.8)
        off = rnd(-0.4, 0.4)
        ic.line([(x0 + (x1 - x0) * t + nx * a * off, y0 + (y1 - y0) * t + ny * a * off),
                 (x0 + (x1 - x0) * (t + 0.18) + nx * a * off, y0 + (y1 - y0) * (t + 0.18) + ny * a * off)],
                2, (40, 22, 10, 90))
    ic.outline(pts, 4, (36, 22, 12, 190))
    return m


# ---------------------------------------------------------------- wheel
def wheel(ic: Icon, cx: float, cy: float, r: float, tone: float = 1.0, spokes: int = 10) -> Image.Image:
    """Big cart wheel square to the viewer: tread showing up-right (depth), felloes lit top-left, iron tyre,
    turned nave standing out towards the viewer."""
    k = lambda c: tuple(max(0, min(255, int(v * tone))) for v in c)  # noqa: E731

    def E(f, dx=0.0, dy=0.0):
        return (cx - r * f + dx, cy - r * f + dy, cx + r * f + dx, cy + r * f + dy)

    tx, ty = 15 * KX / 0.4, -15 * KY / 0.4 * 0.75  # tread depth
    tread = minus(ic.mask("ellipse", E(1, tx, ty)), ic.mask("ellipse", E(0.97)))
    tread = minus(tread, ic.mask("ellipse", E(0.86, tx, ty)))
    ic.fill(tread, k((92, 88, 86)), k((30, 28, 28)), (cy - r, cy + r), noise=0.12)
    ring = minus(ic.mask("ellipse", E(1)), ic.mask("ellipse", E(0.79)))
    sw = max(8, int(r * 0.105))
    for i in range(spokes):
        a = 2 * math.pi * i / spokes + 0.13
        p0 = (cx + math.cos(a) * r * 0.17, cy + math.sin(a) * r * 0.17)
        p1 = (cx + math.cos(a) * r * 0.84, cy + math.sin(a) * r * 0.84)
        ic.line([p0, p1], sw + 8, k((44, 26, 12)))
        lit = 0.5 + 0.5 * math.cos(a + 2.35)  # spokes facing the upper left catch the light
        ic.line([p0, p1], sw, k((int(112 + 96 * lit), int(70 + 66 * lit), int(34 + 40 * lit))))
        ic.line([(p0[0] - 3, p0[1] - 3), (p1[0] - 3, p1[1] - 3)], 3, k((255, 228, 176)) + (int(30 + 90 * lit),))
    ic.fill(ring, k((222, 160, 92)), k((84, 50, 22)), radial=(cx - r * 0.7, cy - r * 0.8, r * 2.2), noise=0.16)
    # inner edge of the felloes: dark below the lit upper left
    inner = minus(ic.mask("ellipse", E(0.83)), ic.mask("ellipse", E(0.79)))
    tint(ic, inner, ring, k((30, 16, 6)), 0.6, 2)
    for i in range(spokes // 2):  # felloe joints
        a = 2 * math.pi * i / (spokes // 2) + 0.4
        ic.line([(cx + math.cos(a) * r * 0.79, cy + math.sin(a) * r * 0.79),
                 (cx + math.cos(a) * r * 0.92, cy + math.sin(a) * r * 0.92)], 4, (44, 24, 10, 180))
    tw = max(8, int(r * 0.105))
    ic.overlay(lambda d: d.ellipse(E(1), outline=k((58, 56, 56)) + (255,), width=tw))
    ic.overlay(lambda d: d.arc(E(0.985), 195, 275, fill=k((214, 206, 196)) + (200,), width=5))
    for i in range(14):  # tyre nails
        a = 2 * math.pi * i / 14 + 0.1
        x, y = cx + math.cos(a) * (r - tw / 2), cy + math.sin(a) * (r - tw / 2)
        ic.draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=k((130, 124, 118)) + (255,))
    # nave: a short turned cylinder standing out towards the viewer (down-left), iron bands, dark axle end
    hr = r * 0.23
    nx, ny = -30 * KX / 0.4, 30 * KY / 0.4 * 0.75
    back = ic.mask("ellipse", (cx - hr, cy - hr, cx + hr, cy + hr))
    front = ic.mask("ellipse", (cx - hr * 0.86 + nx, cy - hr * 0.86 + ny, cx + hr * 0.86 + nx, cy + hr * 0.86 + ny))
    side = ic.poly_mask([(cx - hr * 0.7, cy - hr * 0.7), (cx + hr * 0.7, cy + hr * 0.7),
                         (cx + hr * 0.6 + nx, cy + hr * 0.6 + ny), (cx - hr * 0.6 + nx, cy - hr * 0.6 + ny)])
    body = union(back, side)
    ic.fill(body, k((150, 104, 60)), k((52, 32, 16)), radial=(cx - hr, cy - hr, hr * 2.6), noise=0.12)
    ic.fill(front, k((196, 146, 92)), k((92, 60, 30)), radial=(cx + nx - hr * 0.5, cy + ny - hr * 0.6, hr * 1.8), noise=0.1)
    ic.overlay(lambda d: d.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), outline=k((50, 48, 48)) + (255,), width=10))
    ic.overlay(lambda d: d.ellipse((cx - hr * 0.86 + nx, cy - hr * 0.86 + ny, cx + hr * 0.86 + nx, cy + hr * 0.86 + ny),
                                   outline=k((54, 52, 52)) + (255,), width=8))
    ax, ay = cx + nx, cy + ny
    ic.draw.ellipse((ax - hr * 0.34, ay - hr * 0.34, ax + hr * 0.34, ay + hr * 0.34), fill=k((40, 36, 34)) + (255,))
    ic.draw.ellipse((ax - hr * 0.28, ay - hr * 0.3, ax - hr * 0.04, ay - hr * 0.08), fill=k((150, 146, 140)) + (255,))
    whole = ic.mask("ellipse", E(1.02))
    # turned away from the light on the lower right
    tint(ic, ic.mask("ellipse", (cx - r * 0.1, cy - r * 0.05, cx + r * 1.7, cy + r * 1.7)), whole, (10, 4, 0), 0.32, r * 0.22)
    return union(whole, tread)


# ---------------------------------------------------------------- bales
def bale(ic: Icon, x0, x1, yb, h, z0, z1, colors, cords=(0.3, 0.72), band: float | None = 0.52,
         lean: float = 0.0) -> dict:
    """Roped bale (canvas-wrapped bundle) as a stuffed box: near, top and right faces with bulging edges,
    soft rounded transitions, cloth texture, cords tied round it."""
    light, mid, dark = colors

    def P(x, y, z):
        px, py = pr(x, y, z)
        return (px + lean * (yb - y), py)

    near = [P(x0, yb, z0), P(x1, yb, z0), P(x1, yb - h, z0), P(x0, yb - h, z0)]
    top = [P(x0, yb - h, z0), P(x1, yb - h, z0), P(x1, yb - h, z1), P(x0, yb - h, z1)]
    right = [P(x1, yb, z0), P(x1, yb, z1), P(x1, yb - h, z1), P(x1, yb - h, z0)]
    nm, tm, rm = (ic.poly_mask(bowed(q, b)) for q, b in ((near, 0.03), (top, 0.035), (right, 0.045)))
    sil = round_mask(union(nm, tm, rm), 11)
    nm = ic.intersect(nm, sil)
    tm = ic.intersect(minus(tm, nm), sil)
    rm = ic.intersect(minus(rm, nm, tm), sil)
    xs = [p[0] for p in near]
    ys = [p[1] for p in top]
    ic.fill(sil, mid, dark, radial=(min(xs), min(ys), (x1 - x0) * 1.6), noise=0.16)
    ic.fill(tm, light, mid, (min(xs), max(p[0] for p in top)), vertical=False, noise=0.14)
    ic.fill(nm, mid, dark, radial=(near[3][0] + (x1 - x0) * 0.25, near[3][1] + h * 0.2, (x1 - x0) * 1.15), noise=0.16)
    ic.fill(rm, dark, tuple(int(v * 0.62) for v in bytes.fromhex(dark.lstrip("#"))), (min(p[0] for p in right),
            max(p[0] for p in right)), vertical=False, noise=0.14)
    soften_in(ic, sil, 9)
    tint(ic, tm, tm, (255, 246, 224), 0.3, 6)
    tint(ic, rm, rm, (16, 6, 0), 0.22, 6)
    # rounded lit edge between near and top, soft dark turn into the right face
    edge = ic.mask("line", [near[3], near[2]], width=26)
    tint(ic, edge, sil, (255, 246, 222), 0.32, 10)
    tint(ic, ic.mask("line", [near[1], near[2]], width=30), sil, (10, 4, 0), 0.3, 12)
    # bulge highlight on the near face, upper left
    cx = near[3][0] + (x1 - x0) * 0.32
    cy = near[3][1] + h * 0.32
    tint(ic, ic.mask("ellipse", (cx - (x1 - x0) * 0.28, cy - h * 0.22, cx + (x1 - x0) * 0.22, cy + h * 0.2)), nm,
         (255, 244, 214), 0.16, 26)
    # cloth: fine weave and a few wrinkles drawn into the corners
    rnd = ic.random.uniform

    def weave(d: ImageDraw.ImageDraw) -> None:
        for y in np.arange(min(ys) - 40, yb + 40, 9):
            d.line([(0, y), (ic.size, y)], fill=(60, 40, 18, 14), width=2)
        for x in np.arange(0, ic.size, 9):
            d.line([(x, 0), (x, ic.size)], fill=(255, 240, 200, 9), width=2)

    ic.overlay(weave, sil)

    def wrinkles(d: ImageDraw.ImageDraw) -> None:
        for (ax, ay), (bx, by) in ((near[3], near[1]), (near[2], near[0]), (near[0], near[2]), (near[1], near[3])):
            for _ in range(3):
                t = rnd(0.10, 0.24)
                sx, sy = ax + (bx - ax) * rnd(0.0, 0.04), ay + (by - ay) * rnd(0.0, 0.04)
                ex, ey = ax + (bx - ax) * t + rnd(-22, 22), ay + (by - ay) * t + rnd(-22, 22)
                d.line([(sx, sy), (ex, ey)], fill=(40, 24, 8, 70), width=5)
                d.line([(sx - 4, sy - 4), (ex - 4, ey - 4)], fill=(255, 240, 210, 50), width=3)

    ic.overlay(wrinkles, nm)
    rim(ic, sil, 5, (40, 22, 8), 0.55)
    # cords: round the bale over the near face and the top, and a band round the middle
    for f in cords:
        x = x0 + (x1 - x0) * f
        rope(ic, [P(x, yb + 4, z0), P(x - 2, yb - h * 0.5, z0 - 6), P(x, yb - h + 8, z0), P(x + 4, yb - h, z0 + 30),
                  P(x + 2, yb - h, z1 - 10)], 9)
    if band is not None:
        y = yb - h * band
        rope(ic, [P(x0 + 6, y, z0), P((x0 + x1) / 2, y + 6, z0 - 4), P(x1 - 4, y, z0), P(x1, y - 4, z0 + 40),
                  P(x1, y - 2, z1 - 8)], 9)
    return {"sil": sil, "near": nm, "top": tm, "right": rm, "pts": (near, top, right)}


# ---------------------------------------------------------------- cart parts
def far_parts(ic: Icon) -> None:
    """Far shaft and far wheel (behind the bed), in shadow."""
    beam(ic, pr(BX1 - 10, BOT + 14, DEPTH), pr(BX1 + 160, BOT + 90, DEPTH), 24, 15, "#6a4a30", "#2e1e12")
    wheel(ic, AXLE[0] + DEPTH * KX, AXLE[1] - DEPTH * KY, R * 0.99, tone=0.52)
    # the bed's open top behind the bales: dark interior
    ic.fill(ic.poly_mask([pr(BX0, TOP, 0), pr(BX1, TOP, 0), pr(BX1, TOP, DEPTH), pr(BX0, TOP, DEPTH)]),
            "#3e2a1a", "#22160c", noise=0.12)


def load(ic: Icon) -> None:
    burlap = ("#f2e6c8", "#c8b48c", "#665638")
    burlap2 = ("#eadcb8", "#bea880", "#5e4e32")
    madder = ("#e07a4c", "#b44a2a", "#561c0c")
    a = bale(ic, 112, 352, TOP + 72, 196, 14, 244, burlap, cords=(0.28, 0.74))
    b = bale(ic, 352, 580, TOP + 72, 184, 14, 244, burlap2, cords=(0.3, 0.72))
    # crevice where the two lower bales press together
    tint(ic, ic.mask("line", [pr(352, TOP + 72, 14), pr(352, TOP - 112, 14)], width=22), union(a["sil"], b["sil"]),
         (16, 8, 0), 0.5, 8)
    # the top bale sits back a little; its contact and cast shadow on the lower bales
    yb = TOP + 72 - 190
    tint(ic, ic.mask("rectangle", (200, yb - 40, 520, yb + 26)), union(a["top"], b["top"]), (12, 6, 0), 0.55, 18)
    tint(ic, ic.poly_mask([pr(470, yb, 30), pr(560, yb, 30), pr(560, yb, 230), pr(470, yb, 230)]), b["top"],
         (12, 6, 0), 0.4, 20)
    bale(ic, 196, 468, yb + 4, 170, 32, 226, madder, cords=(0.15, 0.85), band=None, lean=-0.04)


def lashing(ic: Icon) -> None:
    """The carter's lashing: two ropes crossing over the load, hooked to the near rail."""
    rope(ic, [(118, TOP + 6), (170, 370), (262, 262), (380, 168), (430, 132)], 11)
    rope(ic, [(566, TOP + 6), (520, 372), (452, 286), (360, 180), (312, 146)], 11)


def bed(ic: Icon) -> None:
    """Front board, near side board with its rail and stakes, the sole beam under it."""
    # front (head) board: the end face, turned away from the light
    head = [pr(BX1, TOP, 0), pr(BX1, TOP, DEPTH), pr(BX1, BOT, DEPTH), pr(BX1, BOT, 0)]
    hm = ic.poly_mask(head)
    ic.fill(hm, "#7a5434", "#3a2614", (TOP - DEPTH * KY, BOT), noise=0.2)
    for f in (0.36, 0.7):  # board joints run across the cart (up and to the right)
        y = TOP + (BOT - TOP) * f
        ic.line([pr(BX1, y, 0), pr(BX1, y, DEPTH)], 4, (30, 18, 8, 170))
        ic.line([pr(BX1, y + 4, 0), pr(BX1, y + 4, DEPTH)], 2, (255, 226, 180, 50))
    beam(ic, pr(BX1, TOP, 0), pr(BX1, TOP, DEPTH), 18, 16, "#8a6040", "#4a3020")
    ic.outline(head, 4, (36, 22, 12, 190))
    # near side board
    side = [(BX0, TOP), (BX1, TOP), (BX1, BOT), (BX0, BOT)]
    sm = hboards(ic, side, "#ae7a4a", "#5e3c20", 28)
    tint(ic, ic.mask("rectangle", (BX0, BOT - 30, BX1, BOT + 10)), sm, (14, 6, 0), 0.3, 14)
    tint(ic, ic.mask("rectangle", (BX0, TOP, BX0 + 160, BOT)), sm, (255, 236, 200), 0.12, 40)
    ic.outline(side, 4, (36, 22, 12, 190))
    # sole beam (the frame) and the top rail
    beam(ic, (BX0 - 14, BOT + 16), (BX1 + 8, BOT + 16), 30, None, "#8a5e38", "#3e2614")
    beam(ic, (BX0 - 10, TOP - 4), (BX1 + 6, TOP - 4), 22, None, "#c08a56", "#6a4426")
    for x in (BX0 + 10, 336, BX1 - 12):  # stakes
        beam(ic, (x, TOP - 22), (x, BOT + 26), 22, None, "#a6744a", "#4e3220")
        for y in (TOP + 6, BOT - 6):
            ic.draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(70, 66, 62, 255))
    for x in (BX0 + 70, BX1 - 80):  # iron rope cleats on the rail
        ic.line([(x - 14, TOP - 4), (x - 6, TOP + 14), (x + 6, TOP + 14), (x + 14, TOP - 4)], 7, IRON)


def near_front(ic: Icon) -> None:
    """Crossbar between the shafts and the near shaft."""
    s0, s1 = (BX1 - 20, BOT + 16), (BX1 + 155, BOT + 92)
    t = 0.45
    cb = (s0[0] + (s1[0] - s0[0]) * t, s0[1] + (s1[1] - s0[1]) * t)
    beam(ic, cb, pr(cb[0], cb[1], DEPTH), 18, 16, "#7a5434", "#3e2816")
    beam(ic, s0, s1, 28, 17, "#b07c4c", "#4e3220")
    ic.line([(s1[0] - 30, s1[1] - 22), (s1[0] - 26, s1[1] + 6)], 7, IRON)  # tug iron


def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 1.0, "gamma": 0.68, "light": 0.14, "rim": 0.22, "soften": 1.0})
    far_parts(ic)
    load(ic)
    lashing(ic)
    bed(ic)
    near_front(ic)
    # the near wheel shades the side board behind it (light from the upper left)
    sh = ic.mask("ellipse", (AXLE[0] - R + 34, AXLE[1] - R + 26, AXLE[0] + R + 34, AXLE[1] + R + 26))
    tint(ic, sh, ic.alpha(), (8, 4, 0), 0.35, 16)
    wheel(ic, AXLE[0], AXLE[1], R)
