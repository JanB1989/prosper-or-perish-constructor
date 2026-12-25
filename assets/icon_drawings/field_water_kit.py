"""Shared helpers of the four later field-water tiers: double_cropped_fields, garden_fields,
winter_cropped_paddies and double_rice_paddies. No icon by itself; each draw.py loads it from this folder.

First part: helpers copied from the older drawings (paddy_water_control, irrigated_fields, rice_rotations,
market_cotton_farm, regulated_sericulture_farm, wheat_rotations, legume_rotations, field_management_improved), so an edit here never changes an older icon. Second part: the new crops and
props (milk vetch, stubble, straw stacks, lifting wheel, trellis, jars, bean cakes, cart).
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.canvas import SIZE, rgb

# ---- palette (irrigation and rice families) ------------------------------------------------------
EARTH, EARTH_DK = "#8a6e4c", "#4e3a26"
BUND_C = (132, 110, 70)
BUND_LIT = (150, 164, 96, 190)
W_FAR, W_NEAR = "#a2d4d0", "#3a7680"
W_LIGHT, W_DEEP = "#7cc0cc", "#2a6070"
WOOD, WOOD_DK = "#86603e", "#4e3522"
STONE, STONE_DK = "#a08a70", "#665646"
GRASS, GRASS_DK = "#8e9c4e", "#526228"
SOIL, SOIL_DK = "#6e5236", "#4a3622"
IRON = ("#8e8e8a", "#3a3a3a")
YOUNG = ((160, 212, 70), (98, 160, 40), (40, 80, 18))
GROWN = ((140, 192, 58), (82, 140, 34), (30, 64, 14))
RIPE = ((236, 182, 62), (188, 132, 40), (96, 64, 18))
POD = ("#8cc83a", "#4a8a1a")
GOLD = ((204, 146, 50), (238, 192, 96), (100, 60, 20))  # ear: mid, lit, dark


# ==== copied helpers ==============================================================================
class Block:
    """Flat field block seen from the raised camera: top plane is a trapezoid.

    u runs across (0 left .. 1 right), v into depth (0 back edge .. 1 front edge)."""

    def __init__(self, bx0, bx1, by, fx0, fx1, fy, k=1.0):
        self.bx0, self.bx1, self.by, self.fx0, self.fx1, self.fy = bx0, bx1, by, fx0, fx1, fy
        self.k = k

    def P(self, u, v):
        xl = self.bx0 + (self.fx0 - self.bx0) * v
        xr = self.bx1 + (self.fx1 - self.bx1) * v
        return (xl + (xr - xl) * u, self.by + (self.fy - self.by) * v)

    def s(self, v):
        wb, wf = self.bx1 - self.bx0, self.fx1 - self.fx0
        return (wb + (wf - wb) * v) / wf * self.k

    def quad(self, u0, u1, v0, v1, n=8):
        top = [self.P(u0 + (u1 - u0) * t, v0) for t in np.linspace(0, 1, n)]
        bot = [self.P(u0 + (u1 - u0) * t, v1) for t in np.linspace(1, 0, n)]
        return top + bot


def layer():
    lay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def composite(ic: Icon, lay, mask=None) -> None:
    if mask is not None:
        clip = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        clip.paste(lay, (0, 0), mask)
        lay = clip
    ic.image.alpha_composite(lay)


def union(*ms):
    out = ms[0]
    for m in ms[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a, b):
    return ImageChops.subtract(a, b)


def timber(ic: Icon, p0, p1, width: float, c1=WOOD, c2=WOOD_DK) -> Image.Image:
    """Squared beam as a polygon: lit upper half, darker lower half, faint lit edge."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    if ny < 0 or (ny == 0 and nx < 0):
        nx, ny = -nx, -ny
    h = width / 2
    pts = [(x0 - nx * h, y0 - ny * h), (x1 - nx * h, y1 - ny * h), (x1 + nx * h, y1 + ny * h), (x0 + nx * h, y0 + ny * h)]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(y0, y1) - h, max(y0, y1) + h), noise=0.18)
    ic.shade(ic.poly_mask([(x0, y0), (x1, y1), pts[2], pts[3]]), (20, 12, 6), 0.32)
    ic.line([(x0 - nx * h * 0.45, y0 - ny * h * 0.45), (x1 - nx * h * 0.45, y1 - ny * h * 0.45)], 3, (255, 225, 180, 70))
    ic.outline(pts, 4, (40, 26, 16, 170))
    return m


def post(ic: Icon, x, top, base, w=26, c1="#8a6644", c2="#4e3624") -> None:
    """Round upright pole: lit left edge, dark right edge, weathered top."""
    ic.rect((x - w / 2, top, x + w / 2, base), c1, c2, vertical=False, noise=0.2, edge=4)
    ic.line([(x - w * 0.22, top + 6), (x - w * 0.22, base - 4)], 3, (255, 230, 190, 70))
    ic.fill(ic.mask("ellipse", (x - w / 2, top - w * 0.25, x + w / 2, top + w * 0.25)), "#b89a78", "#7a6048",
            radial=(x - w * 0.2, top - 4, w * 0.6), noise=0.2)


def ashlar(ic: Icon, box, base=STONE, dark=STONE_DK, course=(30, 44), width=(50, 110), clip=None) -> Image.Image:
    """Weathered ashlar face: per-block tint, soft bevels, faint mortar, damp mossy base."""
    x0, y0, x1, y1 = box
    m = ic.mask("rectangle", box)
    if clip is not None:
        m = ic.intersect(m, clip)
    ic.fill(m, base, dark, (x0 - 160, x1 + 160), vertical=False, noise=0.22, chroma=0.14)
    R = ic.random
    lay, d = layer()
    y = y0
    while y < y1:
        yb = min(y + R.randint(*course), y1)
        x = x0 - R.randint(0, width[0])
        while x < x1:
            xb = x + R.randint(*width)
            bx0, bx1 = max(x, x0), min(xb, x1)
            if bx1 - bx0 > 8:
                t = R.uniform(-1, 1)
                d.rectangle((bx0, y, bx1, yb), fill=(255, 240, 215, int(34 * t)) if t > 0 else (30, 22, 14, int(-52 * t)))
                d.line([(bx0 + 4, y + 4), (bx1 - 5, y + 4)], fill=(255, 246, 228, 70), width=4)
                d.line([(bx0 + 4, y + 4), (bx0 + 4, yb - 5)], fill=(255, 246, 228, 40), width=3)
                d.line([(bx0 + 3, yb - 2), (bx1 - 2, yb - 2)], fill=(30, 22, 15, 120), width=4)
                d.line([(bx1 - 2, y + 2), (bx1 - 2, yb - 2)], fill=(30, 22, 15, 95), width=4)
            x = xb
        y = yb
    composite(ic, lay, m)
    ic.shade(ic.intersect(m, ic.mask("rectangle", (x0, y1 - (y1 - y0) * 0.45, x1, y1 + 40))), (22, 30, 20), 0.4, blur=16)
    for _ in range(int((x1 - x0) / 40)):
        mx = R.uniform(x0, x1)
        my = y1 - R.uniform(8, (y1 - y0) * 0.4)
        blob = ic.intersect(m, ic.poly_mask(ic.jitter(mx, my, R.uniform(12, 28), R.uniform(8, 14), 8, 0.3)))
        ic.shade(blob, (86, 104, 48), R.uniform(0.25, 0.45), blur=4)
    return m


def planks(ic: Icon, pts, c1=WOOD, c2=WOOD_DK, board: float = 26) -> Image.Image:
    """Vertical board panel: per-board tone, a few grain strokes, soft joints; returns the mask."""
    m = ic.poly_mask(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ic.fill(m, c1, c2, (min(ys), max(ys)), noise=0.2)
    R = ic.random
    lay, d = layer()
    v = min(xs)
    while v < max(xs):
        w = board * R.uniform(0.8, 1.2)
        t = R.uniform(-1, 1)
        d.rectangle((v, min(ys), v + w, max(ys)), fill=(255, 225, 180, int(28 * t)) if t > 0 else (20, 12, 6, int(-40 * t)))
        gx = v + R.uniform(4, max(5, w - 4))
        d.line([(gx, min(ys)), (gx + R.uniform(-4, 4), max(ys))], fill=(40, 24, 12, 60), width=2)
        d.line([(v, min(ys)), (v, max(ys))], fill=(35, 22, 12, 130), width=3)
        v += w
    composite(ic, lay, m)
    return m


def turf(ic: Icon, m, light=GRASS, dark=GRASS_DK, span=None, density: float = 380) -> None:
    """Grass-covered earth: gradient, short blade strokes lit and shadowed."""
    box = m.getbbox()
    if not box:
        return
    x0, y0, x1, y1 = box
    ic.fill(m, light, dark, span or (y0, y1), noise=0.3, chroma=0.14)
    R = ic.random
    lay, d = layer()
    for _ in range(int((x1 - x0) * (y1 - y0) / density)):
        x, y = R.uniform(x0, x1), R.uniform(y0, y1)
        h = R.uniform(8, 18)
        t = R.uniform(-1, 1)
        col = (228, 236, 170, int(60 * t)) if t > 0 else (18, 28, 8, int(-80 * t))
        d.line([(x, y), (x + R.uniform(-5, 5), y - h)], fill=col, width=3)
    composite(ic, lay, m)


def weeds(ic: Icon, x: float, y: float, w: float, hang: bool = True) -> None:
    """Tuft of grass and weeds, a few blades hanging over an edge."""
    R = ic.random
    lay, d = layer()
    for _ in range(int(w / 5)):
        bx = x + R.uniform(-w / 2, w / 2)
        h = R.uniform(14, 32)
        down = hang and R.random() < 0.45
        tip = (bx + R.uniform(-12, 12), y + (h * 0.9 if down else -h))
        col = (R.randint(90, 130), R.randint(110, 140), R.randint(50, 70), 230)
        d.line([(bx, y), ((bx + tip[0]) / 2 + R.uniform(-4, 4), (y + tip[1]) / 2), tip], fill=col, width=4, joint="curve")
    ic.image.alpha_composite(lay)


def rim_darken(ic: Icon, width: int = 22, alpha: float = 0.36) -> None:
    """Darken a soft band just inside the silhouette, like the dark rim vanilla icons have."""
    sil = ic.alpha().point(lambda v: 255 if v > 30 else 0)
    inner = sil.filter(ImageFilter.MinFilter(2 * width + 1))
    ring = Image.fromarray(((np.asarray(sil) > 0) & (np.asarray(inner) == 0)).astype("uint8") * 255)
    ic.shade(ring, alpha=alpha, blur=6)


def earth_face(ic: Icon, top_pts, depth: float, c1=EARTH, c2=EARTH_DK, seep: bool = True):
    """Cut earth face hanging below a top edge: strata, clods, pebbles, darker damp foot."""
    R = ic.random
    bottom = [(x + R.uniform(-3, 3), y + depth + R.uniform(-6, 6)) for x, y in top_pts[::-1]]
    pts = list(top_pts) + bottom
    m = ic.poly_mask(pts)
    ys = [p[1] for p in pts]
    xs = [p[0] for p in pts]
    ic.fill(m, c1, c2, (min(ys), max(ys)), noise=0.3, chroma=0.14)
    lay, d = layer()
    for k in range(4):
        f = (k + 0.6) / 4.5
        d.line([(x, y + depth * f + R.uniform(-3, 3)) for x, y in top_pts],
               fill=(40, 28, 16, 60) if k % 2 else (220, 190, 140, 40), width=R.randint(3, 6))
    tx, ty = [p[0] for p in top_pts], [p[1] for p in top_pts]
    for _ in range(int((max(xs) - min(xs)) / 8)):
        x = R.uniform(min(xs), max(xs))
        y = float(np.interp(x, tx, ty)) + R.uniform(6, depth - 6)
        r = R.uniform(4, 10)
        d.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), fill=(30, 20, 12, 110))
        d.ellipse((x - r * 0.9, y - r * 0.8, x + r * 0.5, y + r * 0.3),
                  fill=(214, 186, 140, 90) if R.random() < 0.5 else (150, 130, 110, 110))
    composite(ic, lay, m)
    ic.shade(ic.intersect(m, ic.poly_mask([(x, y + depth * 0.55) for x, y in top_pts] + bottom)), (20, 14, 8), 0.3, blur=14)
    if seep:
        lay, d = layer()
        for _ in range(int((max(xs) - min(xs)) / 60)):
            x = R.uniform(min(xs) + 10, max(xs) - 10)
            y = float(np.interp(x, tx, ty))
            d.line([(x, y + 4), (x + R.uniform(-4, 4), y + depth * R.uniform(0.3, 0.7))], fill=(30, 26, 18, 70),
                   width=R.randint(6, 12))
        composite(ic, lay, m)
    return m


def flood(ic: Icon, mask, y0: float, y1: float, far=W_FAR, near=W_NEAR, glints: int = 30) -> None:
    """Shallow flooded paddy: sky reflection lighter at the far edge, silt clouds, glints."""
    R = ic.random
    ic.fill(mask, far, near, (y0, y1 + 60), noise=0.10, chroma=0.10)
    box = mask.getbbox()
    if not box:
        return
    x0, yy0, x1, yy1 = box
    for _ in range(int((x1 - x0) * (yy1 - yy0) / 9000)):
        x, y = R.uniform(x0, x1), R.uniform(yy0, yy1)
        r = R.uniform(20, 50)
        ic.shade(ic.intersect(mask, ic.mask("ellipse", (x - r * 1.8, y - r * 0.5, x + r * 1.8, y + r * 0.5))),
                 (92, 78, 46), 0.16, blur=10)
    lay, d = layer()
    for _ in range(glints):
        x, y = R.uniform(x0, x1), R.uniform(yy0, yy1)
        L = R.uniform(20, 60)
        d.line([(x, y), (x + L, y)], fill=(240, 250, 246, R.randint(90, 170)), width=4)
        d.line([(x + 6, y + 6), (x + L - 6, y + 6)], fill=(30, 60, 64, 70), width=3)
    composite(ic, lay, mask)


def bund(ic: Icon, pts, w: float, grass: bool = True) -> None:
    """Low earthen bund: cast shadow on the water, dark foot, earth body, lit crest, grass."""
    R = ic.random
    ic.overlay(lambda d: d.line([(x + w * 0.35, y + w * 0.55) for x, y in pts], fill=(18, 36, 34, 110),
                                width=int(w * 1.1), joint="curve"))
    ic.line(pts, int(w + 6), (56, 42, 26, 230))
    ic.line(pts, int(w), BUND_C)
    ic.line([(x + 1, y + w * 0.25) for x, y in pts], max(3, int(w * 0.3)), (84, 64, 40, 200))
    ic.line([(x - 1, y - w * 0.22) for x, y in pts], max(3, int(w * 0.38)), BUND_LIT)
    if grass:
        lay, d = layer()
        for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
            seg = math.hypot(xb - xa, yb - ya)
            for _ in range(int(seg / 14)):
                t = R.random()
                x, y = xa + (xb - xa) * t, ya + (yb - ya) * t + R.uniform(-w * 0.35, w * 0.2)
                g = (R.randint(92, 130), R.randint(118, 150), R.randint(52, 70), 200)
                d.line([(x, y), (x + R.uniform(-5, 5), y - R.uniform(6, 12))], fill=g, width=3)
        composite(ic, lay)


def falls(ic: Icon, x0: float, x1: float, y0: float, y1: float, splash: float = 1.0) -> None:
    """Sheet of water falling over an edge: pale body, streaks, white splash at the foot."""
    R = ic.random
    lay, d = layer()
    d.polygon([(x0, y0), (x1, y0), (x1 + 6, y1), (x0 - 6, y1)], fill=(176, 214, 220, 235))
    for x in np.arange(x0 + 4, x1 - 2, 8):
        d.line([(x, y0 + 2), (x + (x - (x0 + x1) / 2) * 0.12, y1 - 4)], fill=(250, 254, 254, R.randint(150, 220)), width=4)
    for _ in range(int(14 * splash)):
        r = R.uniform(6, 13) * splash
        sx, sy = R.uniform(x0 - 16, x1 + 16), y1 + R.uniform(-8, 8)
        d.ellipse((sx - r * 1.6, sy - r * 0.6, sx + r * 1.6, sy + r * 0.6), fill=(240, 248, 248, 225))
    ic.image.alpha_composite(lay)


def chain_pump(ic: Icon, foot, head, k: float = 1.0) -> None:
    """Dragon-backbone pump: a long open timber trough up the dike, square pallets on an endless
    chain (the working run inside the trough, the return run above it), a foot roller in the canal
    and the treadle wheel at the head."""
    R = ic.random
    ax, ay = foot
    bx, by = head
    L = math.hypot(bx - ax, by - ay)
    dx, dy = (bx - ax) / L, (by - ay) / L
    nx, ny = -dy, dx                       # normal pointing down (towards the viewer)
    if ny < 0:
        nx, ny = -nx, -ny

    def at(t, off):
        off *= 1.25 * k                        # trough scale
        return (ax + (bx - ax) * t + nx * off, ay + (by - ay) * t + ny * off)

    # cast shadow of the trough on the dike face (light from the upper left)
    ic.shade(ic.poly_mask([at(0.05, 30), at(1.0, 30), at(1.0, 86), at(0.05, 86)]), alpha=0.38, blur=12)

    # return run of the chain above the trough, carried on a few short trestles
    for t in (0.3, 0.62, 0.9):
        timber(ic, at(t, -14), at(t, -74), 10, "#6e4e32", "#3e2a1a")
    ret = [at(t, -66) for t in np.linspace(0.04, 0.98, 2)]
    ic.line(ret, 9, (52, 40, 30))
    for t in np.arange(0.06, 0.97, 0.062):
        cx, cy = at(t, -66)
        s = 19
        sq = [(cx - dx * 6 - nx * s, cy - dy * 6 - ny * s), (cx + dx * 6 - nx * s, cy + dy * 6 - ny * s),
              (cx + dx * 6 + nx * s, cy + dy * 6 + ny * s), (cx - dx * 6 + nx * s, cy - dy * 6 + ny * s)]
        ic.fill(ic.poly_mask(sq), "#a07a50", "#5a3e26", (cy - s, cy + s), noise=0.2)
        ic.outline(sq, 3, (40, 26, 16, 200))

    # trough: far wall (top edge seen), open channel with water and the working pallets, near side board
    far = [at(t, o) for t, o in ((0, -40), (1, -40), (1, -28), (0, -28))]
    ic.fill(ic.poly_mask(far), "#b48c5e", "#7a5a38", (by - 40, ay), noise=0.2)
    chan = [at(0, -28), at(1, -28), at(1, 0), at(0, 0)]
    cm = ic.poly_mask(chan)
    ic.fill(cm, "#5e9aa4", "#24484e", (by - 40, ay), noise=0.1)
    ic.shade(ic.intersect(cm, ic.poly_mask([at(0, -28), at(1, -28), at(1, -18), at(0, -18)])), (10, 14, 10), 0.45)
    lay, d = layer()
    for t in np.arange(0.03, 1.0, 0.05):
        p0, p1 = at(t, -27), at(t, -1)
        d.line([p0, p1], fill=(70, 48, 28, 255), width=9)
        d.line([(p0[0] - dx * 3, p0[1] - dy * 3), (p1[0] - dx * 3, p1[1] - dy * 3)], fill=(190, 150, 100, 160), width=3)
        g0 = at(t + 0.02, -18)
        d.line([g0, (g0[0] + dx * 10, g0[1] + dy * 10)], fill=(230, 244, 244, 170), width=3)
    composite(ic, lay, cm)
    side = [at(0, 0), at(1, 0), at(1, 44), at(0, 44)]
    sm = ic.poly_mask(side)
    ic.fill(sm, "#a2784c", "#5a3c22", (by, ay + 44), noise=0.2)
    lay, d = layer()
    for off in (14, 29):                    # board joints along the trough
        d.line([at(0, off), at(1, off)], fill=(40, 26, 14, 120), width=3)
    for t in np.arange(0.0, 1.0, 0.11):     # cleats binding the boards
        d.line([at(t, 1), at(t, 43)], fill=(60, 40, 22, 200), width=8)
        d.line([at(t - 0.006, 2), at(t - 0.006, 42)], fill=(214, 176, 124, 90), width=3)
    for _ in range(18):
        t = R.uniform(0, 1)
        d.line([at(t, R.uniform(4, 40)), at(t + R.uniform(0.03, 0.08), R.uniform(4, 40))], fill=(40, 24, 12, 50), width=2)
    composite(ic, lay, sm)
    ic.line([at(0, 1), at(1, 1)], 5, (232, 196, 140, 170))         # lit top edge of the near board
    ic.shade(ic.intersect(sm, ic.poly_mask([at(0, 26), at(1, 26), at(1, 44), at(0, 44)])), (20, 12, 6), 0.3, blur=4)
    ic.outline([at(0, -40), at(1, -40), at(1, 44), at(0, 44)], 4, (40, 26, 16, 200))

    # foot roller in the canal
    fx, fy = at(0.02, -10)
    ic.ellipse((fx - 30, fy - 30, fx + 30, fy + 30), "#8a6644", "#3e2a18", noise=0.2, edge=4)
    ic.fill(ic.mask("ellipse", (fx - 9, fy - 9, fx + 9, fy + 9)), "#3a2a1c", "#1e140c", noise=0.1)


def sluice(ic: Icon, x0: float, x1: float, crest: float, foot_y: float, rise: float = 190) -> None:
    """Timber sluice gate in a stone footing set into the dike, raised, paddy water pouring out."""
    R = ic.random
    ox0, ox1 = x0 + 62, x1 - 62          # opening
    otop = crest + 66
    foot = ashlar(ic, (x0, crest + 4, x1, foot_y + 30))
    ic.outline([(x0, crest + 4), (x1, crest + 4), (x1, foot_y + 30), (x0, foot_y + 30)], 4, (40, 30, 22, 200))
    # coping stones on the footing
    ic.rect((x0 - 10, crest - 6, x1 + 10, crest + 12), "#c8b496", "#94806a", edge=4)
    ic.line([(x0 - 6, crest - 2), (x1 + 6, crest - 2)], 3, (255, 248, 228, 110))
    # opening: dark culvert mouth with the outflow
    om = ic.mask("rectangle", (ox0, otop, ox1, foot_y + 10))
    ic.fill(om, "#1e2220", "#121412", (otop, foot_y), noise=0.05)
    ic.overlay(lambda d: d.rectangle((ox0, otop, ox1, foot_y + 10), outline=(30, 24, 18, 230), width=4))
    lay, d = layer()
    d.polygon([(ox0 + 4, otop + 18), (ox1 - 4, otop + 18), (ox1 + 8, foot_y + 6), (ox0 - 8, foot_y + 6)], fill=(170, 210, 216, 240))
    for x in np.arange(ox0 + 8, ox1 - 4, 9):
        d.line([(x, otop + 22), (x + (x - (ox0 + ox1) / 2) * 0.25, foot_y)], fill=(248, 252, 252, R.randint(160, 230)), width=4)
    ic.image.alpha_composite(lay)
    # grooved posts, lintel and the raised gate
    gtop, gbot = crest - rise, otop + 2
    ic.shade(ic.mask("rectangle", (ox0 - 20, gtop + 40, ox1 + 60, otop)), alpha=0.25, blur=14)
    gate = [(ox0 - 4, crest - rise * 0.48), (ox1 + 4, crest - rise * 0.48), (ox1 + 4, gbot - 52), (ox0 - 4, gbot - 52)]
    gm = planks(ic, gate, "#aa7e4a", "#5a3e26", board=22)
    ic.shade(ic.intersect(gm, ic.mask("rectangle", (0, gbot - 80, SIZE, SIZE))), (20, 34, 26), 0.4, blur=10)
    timber(ic, (ox0 - 6, crest - rise * 0.35), (ox1 + 6, crest - rise * 0.35), 12, "#8a603a", "#4c3420")
    ic.outline(gate, 4, (40, 26, 16, 200))
    for x in (ox0 - 18, ox1 + 18):
        timber(ic, (x, gtop), (x, otop + 2), 30, "#936a46", "#523823")
    timber(ic, (ox0 - 44, gtop + 12), (ox1 + 44, gtop + 8), 26, "#a07850", "#573b24")
    # windlass on the lintel, ropes to the gate
    wy = gtop - 14
    ic.rect((ox0 - 10, wy - 14, ox1 + 10, wy + 14), "#8a6644", "#4a321e", vertical=True, noise=0.2, edge=4)
    ic.line([(ox0 - 6, wy - 6), (ox1 + 6, wy - 6)], 3, (255, 230, 190, 100))
    for x in (ox1 + 22,):
        timber(ic, (x, wy), (x + 26, wy - 34), 10, "#7a5a3a", "#3e2a1a")
    for x in (ox0 + 10, ox1 - 10):
        ic.line([(x, wy + 14), (x, crest - rise * 0.48)], 4, (70, 56, 40))


def const(v):
    return lambda u: v


def wavy(v, amp, freq, phase):
    return lambda u: v + amp * math.sin(freq * u * 2 * math.pi + phase)


def blank():
    return Image.new("L", (SIZE, SIZE), 0)


def scale_c(c, f):
    return tuple(int(max(0, min(255, v * f))) for v in rgb(c))


def tuft(d_ref, d_blade, x: float, y: float, s: float, stage: str, R) -> None:
    """One transplanted rice hill: fan of blades from a point at the water surface.

    ``d_ref`` gets the dark reflection and ripple, ``d_blade`` the blades."""
    if stage == "young":
        n, h, spread, w, pal = R.randint(5, 6), R.uniform(34, 44), 30, 5, YOUNG
    elif stage == "grown":
        n, h, spread, w, pal = R.randint(8, 10), R.uniform(56, 70), 38, 6, GROWN
    else:
        n, h, spread, w, pal = R.randint(8, 10), R.uniform(58, 70), 40, 6, RIPE
    h *= s
    w = max(3, int(round(w * s + 0.4)))
    # reflection and ripple on the water
    d_ref.line([(x, y + 2), (x + R.uniform(-2, 2), y + h * 0.42)], fill=(20, 44, 30, 90), width=int(w * 2.2))
    d_ref.arc((x - 14 * s, y - 4 * s, x + 14 * s, y + 6 * s), 10, 170, fill=(230, 244, 236, 130), width=3)
    lit, mid, dk = pal
    blades = []
    for i in range(n):
        t = (i / (n - 1)) * 2 - 1 if n > 1 else 0
        a = math.radians(t * spread + R.uniform(-8, 8))
        hh = h * R.uniform(0.7, 1.0) * (1 - 0.18 * abs(t))
        tipx = x + math.sin(a) * hh * 0.75 + t * 10 * s
        tipy = y - math.cos(a) * hh
        midp = (x + (tipx - x) * 0.45, y + (tipy - y) * 0.55)
        tip = (tipx + t * 8 * s, tipy + abs(t) * 10 * s)  # tips bend outwards and over
        blades.append((t, midp, tip))
    blades.sort(key=lambda b: -abs(b[0]))  # outer blades first, inner on top
    for t, midp, tip in blades:
        base_col = dk
        top_col = lit if t < -0.15 else (mid if t < 0.35 else tuple(int((m + k) / 2) for m, k in zip(mid, dk)))
        d_blade.line([(x, y), midp], fill=base_col + (255,), width=w + 1)
        d_blade.line([midp, tip], fill=top_col + (255,), width=w)
        d_blade.line([(x + (midp[0] - x) * 0.4, y + (midp[1] - y) * 0.4), midp],
                     fill=tuple(int((a + b) / 2) for a, b in zip(base_col, top_col)) + (255,), width=w)
    if stage == "ripe":  # nodding golden panicles
        for _ in range(R.randint(3, 4)):
            px, py = x + R.uniform(-14, 14) * s, y - h * R.uniform(0.78, 0.98)
            dirx = R.choice((-1, 1))
            pts = [(px, py), (px + dirx * 12 * s, py - 6 * s), (px + dirx * 22 * s, py + 6 * s), (px + dirx * 24 * s, py + 18 * s)]
            d_blade.line(pts, fill=(150, 112, 40, 255), width=max(3, int(4 * s)))
            for k, (gx, gy) in enumerate(pts[1:]):
                r = 5 * s
                d_blade.ellipse((gx - r, gy - r, gx + r, gy + r), fill=(236, 204, 110, 255) if k % 2 == 0 else (206, 164, 70, 255))


def rice(ic: Icon, blk: Block, inside, stage: str, v0: float, v1: float, u0: float = 0.0, u1: float = 1.0,
         dv: float = 0.075, du: float = 0.045, jitter: float = 0.18, clip=None, bclip=None) -> None:
    """Rows of rice hills over [u0,u1] x [v0,v1] where ``inside(u, v)`` holds, back to front."""
    R = ic.random
    ref, dr = layer()
    bl, db = layer()
    v = v0 + dv * 0.5
    row = 0
    while v < v1:
        s = blk.s(v)
        u = u0 + du * (0.3 + 0.5 * (row % 2)) / max(s, 0.3)
        while u < u1:
            uu, vv = u + R.uniform(-jitter, jitter) * du, v + R.uniform(-jitter, jitter) * dv * 0.4
            if inside(uu, vv):
                x, y = blk.P(uu, vv)
                tuft(dr, db, x, y, s, stage, R)
            u += du / max(s, 0.3) * R.uniform(0.9, 1.1)
        v += dv
        row += 1
    composite(ic, ref, clip)
    composite(ic, bl, bclip)


def stook(ic: Icon, x: float, base: float, h: float, w: float) -> None:
    """Stook of rice sheaves leaning together: long tied bundles, butts spread on the ground,
    golden heads meeting and nodding at the top. Back sheaves darker, lit from the left."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (x - w * 0.7, base - 12, x + w * 0.9, base + 14)), alpha=0.45, blur=8)
    tops = []
    for k, (off, dark) in enumerate(((-0.12, 0.75), (0.16, 0.72), (-0.42, 0.95), (0.44, 0.88), (0.02, 1.0))):
        bx = x + off * w
        tx, ty = x + off * w * 0.18 + R.uniform(-4, 4), base - h * R.uniform(0.9, 1.0)
        tie = (bx + (tx - bx) * 0.62, base + (ty - base) * 0.62)
        L = math.hypot(tx - bx, ty - base)
        ux, uy = (tx - bx) / L, (ty - base) / L
        nx, ny = -uy, ux
        wb, wt, wh = w * 0.20, w * 0.10, w * 0.20
        pts = [(bx - nx * wb, base - ny * wb), (tie[0] - nx * wt, tie[1] - ny * wt), (tx - nx * wh, ty - ny * wh),
               (tx + nx * wh, ty + ny * wh), (tie[0] + nx * wt, tie[1] + ny * wt), (bx + nx * wb, base + ny * wb)]
        m = ic.poly_mask(pts)
        ic.fill(m, scale_c("#c89a50", dark), scale_c("#6a4a1e", dark), (bx - wb, bx + wb), vertical=False, noise=0.3)
        lay, d = layer()
        for j in range(7):
            f = (j + 0.5) / 7 * 2 - 1
            d.line([(bx + nx * wb * f, base + ny * wb * f), (tx + nx * wh * f, ty + ny * wh * f)],
                   fill=(90, 62, 24, 90) if j % 2 else (236, 204, 130, 70), width=3)
        composite(ic, lay, m)
        ic.outline(pts, 3, (60, 40, 16, 150))
        ic.line([(tie[0] - nx * wt * 1.3, tie[1] - ny * wt * 1.3), (tie[0] + nx * wt * 1.3, tie[1] + ny * wt * 1.3)], 7,
                scale_c((110, 80, 40), dark))
        tops.append((tx, ty, dark))
    lay, d = layer()
    for tx, ty, dark in tops:  # nodding heads spilling over the top
        for _ in range(9):
            side = R.choice((-1, 1))
            sx, sy = tx + R.uniform(-8, 8), ty + R.uniform(-6, 6)
            ex, ey = sx + side * R.uniform(14, 26), sy + R.uniform(10, 26)
            col = (230, 190, 90) if side < 0 else (160, 116, 44)
            d.line([(sx, sy), ((sx + ex) / 2, sy - 6), (ex, ey)], fill=tuple(int(c * dark) for c in col) + (255,), width=5)
    composite(ic, lay)


def seed_basket(ic: Icon, x0, y0, x1, y1) -> None:
    """Shallow carrying basket heaped with seedling bundles."""
    ic.shade(ic.mask("ellipse", (x0 - 10, y1 - 12, x1 + 20, y1 + 14)), alpha=0.45, blur=8)
    lay, d = layer()
    R = ic.random
    cx = (x0 + x1) / 2
    for k in range(26):
        bx = R.uniform(x0 + 10, x1 - 10)
        a = R.uniform(-0.6, 0.6)
        L = R.uniform(40, 70)
        col = YOUNG[k % 3]
        d.line([(bx, y0 + 10), (bx + math.sin(a) * L, y0 + 10 - math.cos(a) * L)], fill=col + (255,), width=6)
    composite(ic, lay)
    ic.basket(x0, y0, x1, y1)


def bund_u(blk: Block, f, u0=0.0, u1=1.0, n=24):
    return [blk.P(u, f(u)) for u in np.linspace(u0, u1, n)]


def _ell(cx, cy, L, w, ang, n=10):
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    out = []
    for k in range(n):
        t = 2 * math.pi * k / n
        x, y = math.cos(t) * L / 2, math.sin(t) * w / 2
        out.append((cx + x * c - y * s, cy + x * s + y * c))
    return out


def ears(ic: Icon, items, clip: Image.Image | None = None, awns: bool = False) -> None:
    """Wheat ears (x, y, length, width, degrees, tone) in one blended layer; -90 points up.

    Dark body offset down-right, mid body, lit sliver on the upper-left side, grain notches, awns."""

    def paint(dr):
        for x, y, L, w, ang, f in items:
            mid, lit, dk = (tuple(int(min(255, v * f)) for v in c) for c in GOLD)
            a = math.radians(ang)
            if awns and L > 14:
                tip = (x + math.cos(a) * L * 0.45, y + math.sin(a) * L * 0.45)
                for da in (-12, 0, 12):
                    b = math.radians(ang + da)
                    dr.line([tip, (tip[0] + math.cos(b) * L * 0.5, tip[1] + math.sin(b) * L * 0.5)],
                            fill=lit + (140,), width=max(1, int(w * 0.13)))
            dr.polygon(_ell(x + w * 0.12, y + w * 0.12, L, w, ang), fill=dk + (255,))
            dr.polygon(_ell(x, y, L * 0.92, w * 0.84, ang), fill=mid + (255,))
            dr.polygon(_ell(x - w * 0.16, y - w * 0.1, L * 0.78, w * 0.4, ang), fill=lit + (215,))
            if L > 14:
                nx, ny = -math.sin(a), math.cos(a)
                for k in (-0.26, -0.02, 0.22):
                    cx, cy = x + math.cos(a) * L * k, y + math.sin(a) * L * k
                    dr.line([(cx - nx * w * 0.42, cy - ny * w * 0.42), (cx + nx * w * 0.1, cy + ny * w * 0.1)],
                            fill=dk + (130,), width=max(1, int(w * 0.12)))

    ic.overlay(paint, clip)


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip`` (shade blurs past mask edges otherwise)."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def bolls(ic: Icon, items, clip: Image.Image | None = None) -> None:
    """Open cotton bolls (x, y, r): a dark brown star of bracts behind three or four fluffy lobes,
    each lobe with a grey shadow side, a warm white body and a bright lit top."""
    rnd = ic.random

    def paint(d):
        for it in items:
            x, y, r = it[:3]
            half = len(it) > 3 and it[3]
            a0 = rnd.uniform(0, math.pi)
            for k in range(5):
                a = a0 + k * 2 * math.pi / 5
                tip = (x + math.cos(a) * r * 1.25, y + math.sin(a) * r * 1.1)
                s1 = (x + math.cos(a + 0.5) * r * 0.5, y + math.sin(a + 0.5) * r * 0.5)
                s2 = (x + math.cos(a - 0.5) * r * 0.5, y + math.sin(a - 0.5) * r * 0.5)
                d.polygon([s1, tip, s2], fill=(78, 50, 30, 255))
            if half:  # half-open boll: a greenish-brown capsule split at the top, a sliver of lint
                rr = r * 0.5
                cap = lambda ox, oy: [(x + ox + math.sin(a) * rr * 0.8 * (1 - 0.3 * math.cos(a)), y + oy - math.cos(a) * rr * 1.1)
                                      for a in np.linspace(0, 2 * math.pi, 20)]
                d.polygon(cap(3, 4), fill=(46, 34, 18, 255))
                d.polygon(cap(0, 0), fill=(108, 90, 44, 255))
                d.ellipse((x - rr * 0.6, y - rr * 0.7, x + rr * 0.05, y + rr * 0.4), fill=(142, 126, 70, 180))
                d.ellipse((x - rr * 0.1, y - rr * 1.2, x + rr * 0.6, y - rr * 0.45), fill=(232, 226, 210, 255))
                d.line([(x - rr * 0.1, y - rr * 0.6), (x - rr * 0.25, y + rr * 0.8)], fill=(50, 38, 18, 200), width=3)
                continue
            lobes = [(-0.42, 0.08), (0.42, 0.1), (0.02, -0.34), (0.0, 0.36)][: rnd.choice((3, 4, 4))]
            lobes.sort(key=lambda p: p[1])
            for dx, dy in lobes:
                lr = r * rnd.uniform(0.54, 0.68)
                px, py = x + dx * r, y + dy * r
                d.ellipse((px - lr + lr * 0.18, py - lr * 0.9 + lr * 0.24, px + lr + lr * 0.18, py + lr * 0.9 + lr * 0.24),
                          fill=(138, 118, 92, 255))
                d.ellipse((px - lr, py - lr * 0.9, px + lr, py + lr * 0.9), fill=(222, 214, 196, 255))
                d.ellipse((px - lr * 0.8, py - lr * 0.2, px + lr * 0.9, py + lr * 0.9), fill=(196, 176, 146, 150))
                d.ellipse((px - lr * 0.75, py - lr * 0.8, px + lr * 0.3, py + lr * 0.1), fill=(252, 250, 242, 235))

    ic.overlay(paint, clip)


def cotton_bush(ic: Icon, cx: float, base: float, h: float, w: float, density: float = 1.0,
                boll_r: float = 20) -> Image.Image:
    """Cotton plant at picking time: woody red-brown stems, a loose mass of dark palmate leaves (some
    turning bronze), open white bolls all over its upper half. Returns the plant mask."""
    rnd = ic.random
    acc = [blank()]
    for _ in range(6):
        tx, ty = cx + rnd.uniform(-w * 0.3, w * 0.3), base - h * rnd.uniform(0.4, 0.7)
        b0 = base - h * 0.16
        ic.line([(cx + rnd.uniform(-8, 8), b0), ((cx + tx) / 2, (b0 + ty) / 2 + 10), (tx, ty)], 9, (70, 44, 30))
    blobs = []
    for _ in range(16):
        u = rnd.uniform(-1, 1)
        bx = cx + u * w * 0.36
        by = base - h * (0.3 + 0.44 * rnd.random()) * (1 - 0.3 * abs(u))
        br = w * rnd.uniform(0.16, 0.25)
        blobs.append((by, bx, br))
    for _ in range(6):  # low leaves that hang to the ground and break the lower edge
        u = rnd.uniform(-0.9, 0.9)
        blobs.append((base - h * rnd.uniform(0.03, 0.12), cx + u * w * 0.42, w * rnd.uniform(0.11, 0.16)))
    blobs.sort()
    for by, bx, br in blobs:
        bm = ic.poly_mask(ic.jitter(bx, by, br * 1.25, br, 14, 0.22))
        if rnd.random() < 0.22:
            c1, c2 = "#7c6a36", "#2c2210"
        else:
            c1, c2 = "#5f7a36", "#16220a"
        ic.fill(bm, c1, c2, radial=(bx - br * 0.7, by - br * 0.8, br * 2.3), noise=0.3, chroma=0.14)
        acc[0] = union(acc[0], bm)
    m = acc[0]

    def leaves(d):  # palmate leaf dabs: three small lobes each
        for _ in range(int(w * h / 1600)):
            x, y = cx + rnd.uniform(-w * 0.5, w * 0.5), base - h * rnd.uniform(0.2, 0.8)
            s = rnd.uniform(9, 15)
            lit = rnd.random() < 0.5
            col = (126, 150, 72, 110) if lit else (18, 30, 8, 110)
            for a in (-0.9, 0, 0.9):
                ax, ay = x + math.sin(a) * s, y - math.cos(a) * s
                d.ellipse((ax - s * 0.55, ay - s * 0.55, ax + s * 0.55, ay + s * 0.55), fill=col)

    ic.overlay(leaves, m)
    ic.shade(ic.intersect(m, ic.mask("rectangle", (0, base - h * 0.35, SIZE, SIZE))), (8, 14, 4), 0.35, blur=18)
    ic.shade(ic.intersect(m, ic.mask("ellipse", (cx - w * 0.05, base - h * 0.75, cx + w * 0.9, base + h * 0.3))), (8, 14, 4),
             0.3, blur=24)
    items = []
    for _ in range(int(9 * density * w / 160)):
        u = rnd.uniform(-1, 1)
        x = cx + u * w * 0.4
        y = base - h * (0.35 + 0.55 * rnd.random()) * (1 - 0.35 * u * u)
        items.append((x, y, boll_r * rnd.uniform(0.66, 1.3), rnd.random() < 0.13))
    items.sort(key=lambda it: it[1])
    bolls(ic, items)
    return m


def wheel(ic: Icon, cx, cy, r, spokes: int = 8, rim: float = 18, wood=((150, 108, 66), (74, 50, 30))) -> None:
    """Spoked wooden wheel seen face-on: shaded rim, turned spokes, hub; light from the upper left."""
    outer = ic.mask("ellipse", (cx - r, cy - r, cx + r, cy + r))
    inner = ic.mask("ellipse", (cx - r + rim, cy - r + rim, cx + r - rim, cy + r - rim))
    ring = ImageChops.subtract(outer, inner)
    for k in range(spokes):
        a = k * 2 * math.pi / spokes + 0.2
        p1 = (cx + math.cos(a) * (r - rim * 0.6), cy + math.sin(a) * (r - rim * 0.6))
        ic.line([(cx, cy), p1], 13, (44, 30, 18))
        ic.line([(cx, cy), p1], 8, wood[0])
    ic.fill(ring, wood[0], wood[1], radial=(cx - r * 0.7, cy - r * 0.7, r * 2.2), noise=0.18)
    ic.overlay(lambda d: d.arc((cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5), 160, 290, fill=(240, 210, 160, 110), width=4))
    ic.overlay(lambda d: d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(40, 26, 16, 200), width=5))
    ic.overlay(lambda d: d.ellipse((cx - r + rim, cy - r + rim, cx + r - rim, cy + r - rim), outline=(40, 26, 16, 160), width=4))
    hr = rim * 1.2
    ic.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), wood[0], wood[1], edge=4)


def dk(c, f: float):
    return tuple(int(v * f) for v in rgb(c))


def pod(ic: Icon, top, deg: float, length: float, width: float, colors=POD, peas: int = 4, curl: float = 0.22) -> None:
    """A hanging pea/bean pod from its stalk at ``top`` towards ``deg`` (90 = straight down): a short fat
    crescent, rounded at the stalk and beaked at the tip, bulging over each seed. Fresh green body, a
    darker green edge on the shadow side, a small light highlight on the lit side. ``curl`` < 0 bows it
    the other way."""
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    if n[0] > 0:  # n points to the viewer's left (the lit side)
        n = -n
    b = np.array(top, float)
    ts = np.linspace(0, 1, 40)
    spine = [b + d * length * t + n * curl * length * math.sin(math.pi * t) for t in ts]

    def body(t):
        if t < 0.16:
            return 0.35 + 0.65 * math.sqrt(t / 0.16)
        if t > 0.72:
            return max(0.0, (1 - t) / 0.28) ** 0.85
        return 1.0

    def bump(t):
        if not 0.12 < t < 0.8:
            return 1.0
        return 0.93 + 0.14 * (0.5 + 0.5 * math.cos(2 * math.pi * peas * (t - 0.12) / 0.68 + math.pi))

    hw = [width / 2 * body(t) for t in ts]
    bb = [bump(t) for t in ts]
    s1 = [p + n * w * k for p, w, k in zip(spine, hw, bb)]  # lit side
    s2 = [p - n * w for p, w in zip(spine, hw)]  # shadow side
    pts = [tuple(p) for p in s1 + s2[::-1]]
    m = ic.poly_mask(pts)
    ys = [p[1] for p in pts]
    ic.fill(m, colors[0], colors[1], (min(ys), max(ys)), noise=0.1, chroma=0.06)
    # shadow half, then a darker band right along the shadow edge
    shadow = [tuple(p - n * w * 0.05) for p, w in zip(spine, hw)] + [tuple(p) for p in s2[::-1]]
    ic.shade(ic.intersect(ic.poly_mask(shadow), m), (16, 40, 6), 0.42)
    edge = [tuple(p - n * w * 0.55) for p, w in zip(spine, hw)] + [tuple(p) for p in s2[::-1]]
    ic.shade(ic.intersect(ic.poly_mask(edge), m), (10, 30, 4), 0.5)
    # the bulge over each seed: a light cap on the lit half, a dark crease between seeds
    for k in range(peas):
        t = 0.12 + 0.68 * (k + 0.5) / peas
        i = int(t * 39)
        p = spine[i] + n * hw[i] * 0.28
        r = hw[i] * 0.5
        ic.shade(ic.intersect(ic.mask("ellipse", (p[0] - r, p[1] - r, p[0] + r, p[1] + r)), m), (226, 248, 160), 0.3, blur=1.5)
    hi = [tuple(spine[i] + n * hw[i] * 0.5 * bb[i]) for i in range(int(0.2 * 39), int(0.55 * 39))]
    ic.line(hi, max(3, int(width * 0.16)), (232, 250, 184, 170))
    ic.outline(pts, 3, (18, 40, 8, 190))
    ic.line([tuple(b - d * 14 + n * 5), tuple(b + d * 6)], 5, (58, 84, 30))


def wheat(ic: Icon, blk, v0: float, v1: float, u0: float, u1: float) -> None:
    """Ripe wheat bed: dense stalks with ears, rows smaller to the back, shaded lower stalks."""
    poly = blk.quad(u0, u1, v0, v1)
    m = ic.poly_mask(poly)
    ys = [p[1] for p in poly]
    ic.fill(m, "#b08a44", "#6e5024", (min(ys), max(ys)), noise=0.3)
    R = ic.random
    lay, d = layer()
    v = v0 + 0.02
    while v < v1 + 0.02:
        s = blk.s(v)
        xa, ya = blk.P(u0, v)
        xb, yb = blk.P(u1, v)
        d.line([(xa, ya + 2), (xb, yb + 2)], fill=(52, 34, 14, 150), width=int(12 * s))
        u = u0 + R.uniform(0, 0.008)
        while u < u1 - 0.004:
            x, y = blk.P(u, v)
            h = R.uniform(44, 60) * s
            tx = x + R.uniform(-4, 9) * s
            tone = R.uniform(0.82, 1.1)
            d.line([(x, y), (tx, y - h)], fill=(int(128 * tone), int(100 * tone), 42, 240), width=max(3, int(5 * s)))
            ew, eh = 7.5 * s, 19 * s
            d.ellipse((tx - ew, y - h - eh, tx + ew, y - h + eh * 0.6), fill=(int(190 * tone), int(142 * tone), int(56 * tone), 255))
            d.ellipse((tx - ew * 0.85, y - h - eh * 0.9, tx + ew * 0.1, y - h), fill=(236, 200, 118, 170))
            d.line([(tx + ew * 0.3, y - h - eh * 0.6), (tx + ew * 0.5, y - h + eh * 0.4)], fill=(110, 76, 30, 150), width=2)
            u += R.uniform(0.009, 0.014) / s
        v += 0.028
    composite(ic, lay)


def mleaf2(ic: Icon, base, deg: float, length: float, lit: float) -> None:
    """Large glossy mulberry leaf: heart-shaped with a serrated edge, tone set by ``lit`` (0 shade .. 1 sun),
    a darker shadow half, a pale midrib and a small gloss streak."""
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    n = np.array([-d[1], d[0]])
    b = np.array(base, float)
    ts = np.linspace(0, 1, 30)
    hw = [length * 0.46 * (math.sin(math.pi * min(1, t * 1.05)) ** 0.6) * (1 - 0.4 * t) for t in ts]
    spine = [b + d * length * t for t in ts]
    s1 = [p + n * w * (1.1 if k % 2 else 0.94) for k, (p, w) in enumerate(zip(spine, hw))]
    s2 = [p - n * w * (1.1 if k % 2 else 0.94) for k, (p, w) in enumerate(zip(spine, hw))]
    lobe = [b - d * length * 0.06 + n * length * 0.12, b - d * length * 0.02, b - d * length * 0.06 - n * length * 0.12]
    pts = [tuple(p) for p in s1 + s2[::-1]] + [tuple(p) for p in lobe[::-1]]
    c1 = tuple(int(v) for v in np.array((30, 50, 16)) + lit * np.array((116, 124, 50)))
    c2 = tuple(int(v) for v in np.array((10, 20, 6)) + lit * np.array((50, 66, 20)))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, radial=(min(xs), min(ys), length * 1.3), noise=0.16, chroma=0.1)
    lower = s1 if n[1] > 0 else s2
    ic.shade(ic.poly_mask([tuple(p) for p in spine] + [tuple(p) for p in lower[::-1]]), (6, 12, 2), 0.3)
    ic.line([tuple(p) for p in spine[1:-4]], 2, (180, 204, 130, int(20 + 60 * lit)))
    if lit > 0.5:
        g0, g1 = spine[6] + n * hw[6] * 0.4, spine[14] + n * hw[14] * 0.45
        ic.line([tuple(g0), tuple(g1)], 4, (240, 250, 210, int(90 * lit)))
    ic.outline(pts, 2, (12, 24, 6, int(40 + 70 * lit)))


def mulberry_crown(ic: Icon, cx, cy, rx, ry, fruit: int = 6, leaves: int = 60, seed_shift: float = 0.0) -> Image.Image:
    """Mulberry crown painted as a volume lit from the upper left: lumpy mass with a lit upper-left,
    a dark core and underside, large serrated leaves breaking the outline, a few dark fruit clusters."""
    rnd = ic.random
    m = blank()
    md = ImageDraw.Draw(m)
    for _ in range(13):
        u = rnd.uniform(-0.72, 0.72)
        bx, by = cx + u * rx, cy + rnd.uniform(-0.45, 0.3) * ry * (1 - abs(u) * 0.5)
        br = rnd.uniform(0.5, 0.64) * ry
        md.ellipse((bx - br * 1.2, by - br, bx + br * 1.2, by + br), fill=255)
    ic.fill(m, "#5e8a32", "#0e1a08", radial=(cx - rx * 0.6, cy - ry * 0.8, max(rx, ry) * 1.8), noise=0.28, chroma=0.12)
    tint(ic, ic.mask("ellipse", (cx - rx * 0.5, cy - ry * 0.2, cx + rx * 1.2, cy + ry * 1.4)), m, (4, 10, 2), 0.5, 34)
    tint(ic, ic.mask("ellipse", (cx - rx * 1.1, cy - ry * 1.2, cx + rx * 0.2, cy + ry * 0.05)), m, (230, 240, 150), 0.16, 34)
    items = []
    for _ in range(leaves):
        a = rnd.uniform(0, 2 * math.pi)
        rr = rnd.random() ** 0.5
        x = cx + math.cos(a) * rx * rr * 0.98
        y = cy + math.sin(a) * ry * rr * (0.95 if math.sin(a) < 0 else 0.7)
        lit = 0.6 - (x - cx) / (rx * 1.2) - (y - cy) / (ry * 1.0) + rnd.uniform(-0.15, 0.15)
        lit = max(0.0, min(1.0, lit)) ** 1.2
        size = rnd.uniform(46, 62) if rr > 0.8 else rnd.uniform(32, 46)
        items.append((lit, x, y, math.degrees(a) + rnd.uniform(-50, 50), size))
    items.sort(key=lambda it: it[0])  # shaded leaves first, sunlit ones on top
    for lit, x, y, deg, L in items:
        mleaf2(ic, (x, y), deg, L, lit)
    for _ in range(fruit):
        fx, fy = cx + rnd.uniform(-0.7, 0.6) * rx, cy + rnd.uniform(-0.2, 0.7) * ry

        def berries(d, fx=fx, fy=fy):
            d.line([(fx, fy - 14), (fx + 2, fy - 4)], fill=(60, 80, 30, 255), width=3)
            for k in range(7):
                bx, by = fx + rnd.uniform(-7, 7), fy + k * 3.5 + rnd.uniform(-2, 2)
                d.ellipse((bx - 6, by - 6, bx + 6, by + 6), fill=(58, 12, 34, 255))
                d.ellipse((bx - 4, by - 5, bx, by - 1), fill=(170, 60, 90, 200))

        ic.overlay(berries)
    return m


def pollard2(ic: Icon, cx: float, base: float, h: float, rx: float, ry: float) -> None:
    """Pollarded mulberry: short knobbly trunk, a swollen knuckled head, straight new shoots rising
    from it (some above the crown) and a volumetric crown of large leaves with fruit."""
    rnd = ic.random
    top = base - h * 0.52
    trunk = [(cx - 40, base), (cx - 28, base - 34), (cx - 34, base - h * 0.3), (cx - 26, top + 34), (cx - 46, top + 6),
             (cx - 30, top - 14), (cx + 34, top - 12), (cx + 48, top + 8), (cx + 28, top + 34), (cx + 34, base - h * 0.28),
             (cx + 28, base - 34), (cx + 44, base)]
    ic.poly(trunk, "#a08868", "#2e2218", span=(cx - 44, cx + 44), vertical=False, noise=0.34, edge=3)
    for _ in range(9):
        x, y = cx + rnd.uniform(-26, 26), rnd.uniform(top, base - 10)
        light = rnd.random() < 0.4
        ic.shade(ic.mask("ellipse", (x - 8, y - 12, x + 8, y + 12)), (230, 220, 190) if light else (20, 14, 10),
                 0.2 if light else 0.3, blur=3)
    for dx in (-30, 0, 30):  # knuckles of the pollard head
        k = (cx + dx, top - 6 + abs(dx) * 0.3)
        ic.ellipse((k[0] - 22, k[1] - 16, k[0] + 22, k[1] + 16), "#a88e6c", "#3e2e20", edge=3)
    shoots = []
    for _ in range(9):
        x0 = cx + rnd.uniform(-34, 34)
        tip = (x0 + (x0 - cx) * rnd.uniform(1.5, 3.5), top - ry * rnd.uniform(1.1, 1.6))
        shoots.append(((x0, top - 12), tip))
        ic.line([(x0, top - 12), tip], 6, (96, 72, 48))
    mulberry_crown(ic, cx, top - ry * 0.85, rx, ry, fruit=4, leaves=int(rx * ry / 150))


def plough(ic: Icon, x: float, g: float, k: float = 1.0, flip: bool = False, iron: bool = False,
           angle: float = 0.0) -> callable:
    """Wooden swing plough side-on, pointing right (left if ``flip``): sole in the furrow, a dark
    twisted mouldboard (weathered wood, or cast iron if ``iron``), iron share and coulter, long beam
    forward, two handles rising back. (x, g) = heel. ``angle`` turns the plough back into depth (the
    point runs up the picture). Returns the local-to-canvas mapping."""
    sx = -1 if flip else 1
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def P(a, b):
        return (x + sx * a * k * ca, g + b * k - a * k * sa)

    def box(a0, b0, a1, b1):
        (x0, y0), (x1, y1) = P(a0, b0), P(a1, b1)
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        r = abs(b1 - b0) * k / 2
        return (c[0] - r, c[1] - r, c[0] + r, c[1] + r)

    lw, dw = "#bc9060", "#5e4028"  # weathered, sun-bleached ash
    ic.shade(ic.poly_mask([P(-60, -6), P(300, -6), P(320, 18), P(-40, 18)]), alpha=0.55, blur=10 * k)
    timber(ic, P(-4, -20), P(-150, -300), 20 * k, "#86603c", "#44301c")  # far handle, in shade
    timber(ic, P(-20, -10), P(160, -8), 20 * k, "#86603c", "#44301c")  # sole in the furrow
    ic.poly([P(140, -2), P(214, 6), P(132, -30)], "#c4c4bc", IRON[1], edge=3)  # share
    board = [P(20, -14), P(148, -8), P(146, -40), P(92, -88), P(38, -80)]  # twisted mouldboard
    ic.poly(board, *(("#8a9094", "#23272a") if iron else ("#7a5a3a", "#2a1c10")), vertical=False, edge=3)
    ic.shade(ic.poly_mask([P(96, -10), P(148, -8), P(146, -40), P(110, -70)]), (0, 0, 0), 0.4, blur=3)
    ic.shade(ic.poly_mask([P(40, -74), P(58, -84), P(98, -58), P(72, -48)]), (255, 236, 196), 0.28, blur=4)
    ic.line([P(40, -80), P(92, -86), P(144, -42)], max(3, int(5 * k)), (230, 214, 186, 150) if iron else (196, 160, 112, 150))
    timber(ic, P(96, -20), P(106, -132), 14 * k, lw, dw)  # standard
    timber(ic, P(-60, -154), P(300, -104), 24 * k, lw, dw)  # beam
    timber(ic, P(214, -114), P(184, -10), 11 * k, "#b4b4ae", IRON[1])  # coulter
    ic.overlay(lambda d: d.ellipse(box(292, -124, 322, -94), outline=(52, 52, 54, 255), width=max(4, int(8 * k))))
    timber(ic, P(8, -18), P(-120, -306), 22 * k, lw, dw)  # near handle
    timber(ic, P(-88, -236), P(-140, -250), 12 * k, lw, dw)  # rung between the handles
    ic.line([P(-128, -300), P(-112, -306)], max(3, int(8 * k)), (220, 186, 136, 170))  # worn grip
    return P


def treadle_wheel(ic: Icon, cx: float, cy: float, r: float = 80) -> None:
    """Head sprocket with its treadle hub: a ring of spokes ending in foot blocks, iron-bound hub."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (cx - r + 18, cy - r + 22, cx + r + 30, cy + r + 30)), alpha=0.3, blur=14)
    ic.ellipse((cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72), "#7a5636", "#3e2a18", noise=0.2, edge=4)
    ic.shade(ic.intersect(ic.mask("ellipse", (cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72)),
                          ic.mask("ellipse", (cx - r * 0.5, cy - r * 0.5, cx + r * 0.6, cy + r * 0.6))), (20, 12, 6), 0.35)
    for k in range(8):
        a = math.radians(k * 45 + 12)
        p0 = (cx + math.cos(a) * r * 0.2, cy + math.sin(a) * r * 0.2)
        p1 = (cx + math.cos(a) * r, cy + math.sin(a) * r)
        timber(ic, p0, p1, 17, "#9a7450", "#56402a")
        # foot block at the tip, square to the spoke
        tx, ty = -math.sin(a), math.cos(a)
        bw, bh = 22, 11
        ex, ey = p1
        blk = [(ex - tx * bw - math.cos(a) * bh, ey - ty * bw - math.sin(a) * bh),
               (ex + tx * bw - math.cos(a) * bh, ey + ty * bw - math.sin(a) * bh),
               (ex + tx * bw + math.cos(a) * bh, ey + ty * bw + math.sin(a) * bh),
               (ex - tx * bw + math.cos(a) * bh, ey - ty * bw + math.sin(a) * bh)]
        ic.fill(ic.poly_mask(blk), "#b08860", "#6a4a2c", (ey - bw, ey + bw), noise=0.2)
        ic.outline(blk, 3, (40, 26, 16, 210))
    ic.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), "#8a6a48", "#3e2a18", noise=0.2, edge=4)
    ic.overlay(lambda d: d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), outline=(46, 44, 44, 255), width=7))
    ic.fill(ic.mask("ellipse", (cx - 8, cy - 8, cx + 8, cy + 8)), "#2c2420", "#14100c", noise=0.05)
    ic.line([(cx - 16, cy - 10), (cx - 6, cy - 18)], 3, (255, 230, 190, 120))


# ==== new crops ===================================================================================
class Curved(Block):
    """Terrace whose edges follow the hill: the front bows down by ``sag`` px, waves by ``amp`` px."""

    def __init__(self, *args, sag=0.0, amp=0.0, freq=1.0, phase=0.0, **kw):
        super().__init__(*args, **kw)
        self.sag, self.amp, self.freq, self.phase = sag, amp, freq, phase

    def P(self, u, v):
        x, y = super().P(u, v)
        return (x, y + self.sag * (1 - (2 * u - 1) ** 2) + self.amp * math.sin(2 * math.pi * self.freq * u + self.phase))


def ground(ic: Icon, blk: Block, u0, u1, v0, v1, c1, c2, noise=0.3) -> Image.Image:
    m = ic.poly_mask(blk.quad(u0, u1, v0, v1, 16))
    ys = [blk.P(u0, v0)[1], blk.P(u0, v1)[1]]
    ic.fill(m, c1, c2, (min(ys), max(ys)), noise=noise, chroma=0.12)
    return m


def canal(ic: Icon, blk: Block, u0, u1, v0, v1, spark: int = 18) -> Image.Image:
    """Feeder channel: dark wet banks, teal water with a lit far edge, broken glints."""
    pts = blk.quad(u0, u1, v0, v1, 16)
    m = ic.poly_mask(pts)
    ic.fill(m.filter(ImageFilter.MaxFilter(11)), "#4a3a26", "#2e2216", noise=0.2)
    ic.fill(m, W_LIGHT, W_DEEP, (blk.by - 160, blk.fy + 190), noise=0.08, chroma=0.06)
    R = ic.random
    lay, d = layer()
    for _ in range(spark):
        x, y = blk.P(R.uniform(u0, u1), R.uniform(v0, v1))
        n = R.uniform(12, 34)
        d.line([(x - n / 2, y), (x + n / 2, y)], fill=(238, 249, 249, R.randint(120, 205)), width=4)
    composite(ic, lay, m)
    return m


def lush(ic: Icon, blk: Block, v0, v1, u0, u1, rows: int = 7, h: float = 60, pal=GROWN, soil=("#5a4228", "#3a2a18")) -> None:
    """Second crop standing thick and green: rows of leafy tufts, dark soil just showing between them."""
    m = ground(ic, blk, u0, u1, v0, v1, *soil)
    R = ic.random
    lay, d = layer()
    lit, mid, dark = pal
    for k in range(rows):
        v = v0 + (v1 - v0) * (k + 0.75) / rows
        s = blk.s(v)
        (xa, ya), (xb, yb) = blk.P(u0 + 0.01, v), blk.P(u1 - 0.01, v)
        d.line([(xa, ya + 4), (xb, yb + 4)], fill=(20, 24, 8, 235), width=int(24 * s))
        x = xa
        while x < xb:
            t = (x - xa) / max(xb - xa, 1)
            y = ya + (yb - ya) * t
            hh = h * s * R.uniform(0.75, 1.1)
            for _ in range(4):
                a = R.uniform(-0.75, 0.75)
                tip = (x + math.sin(a) * hh * 0.42, y - math.cos(a) * hh)
                tone = R.random()
                col = lit if tone < 0.36 else (mid if tone < 0.8 else dark)
                d.line([(x, y), ((x + tip[0]) / 2 - 2, (y + tip[1]) / 2), tip], fill=col + (255,), width=max(4, int(7 * s)))
            x += R.uniform(8, 13) * s
    composite(ic, lay)
    ic.shade(ic.intersect(m, ic.poly_mask(blk.quad((u0 + u1) / 2, u1, v0, v1))), (12, 22, 6), 0.14, blur=20)


def turned_in(ic: Icon, blk: Block, v0, v1, u0, u1, rows: int = 5) -> None:
    """Green crop being ploughed in: dark moist furrow slices with green leaves sticking out of them."""
    ground(ic, blk, u0, u1, v0, v1, "#5e4229", "#362414")
    R = ic.random
    lay, d = layer()
    for k in range(rows):
        v = v0 + (v1 - v0) * (k + 0.55) / rows
        s = blk.s(v)
        dv = (v1 - v0) / rows
        us = np.linspace(u0, u1, 22)
        ridge = [blk.P(u, v + R.uniform(-0.12, 0.12) * dv) for u in us]
        w = abs(blk.P(0, v + dv)[1] - blk.P(0, v)[1])
        d.line([(x, y + w * 0.32) for x, y in ridge], fill=(30, 18, 10, 230), width=int(w * 0.42))
        d.line(ridge, fill=(112, 80, 50, 255), width=int(w * 0.42), joint="curve")
        d.line([(x, y - w * 0.14) for x, y in ridge], fill=(158, 120, 80, 190), width=max(3, int(w * 0.13)))
        for _ in range(int((u1 - u0) * 70)):
            x, y = blk.P(R.uniform(u0 + 0.01, u1 - 0.01), v)
            y += R.uniform(-0.1, 0.35) * w
            r = R.uniform(7, 13) * s
            a = R.uniform(-1.3, 1.3)
            col = R.choice(((132, 176, 66), (92, 140, 46), (60, 100, 30)))
            d.line([(x, y), (x + math.sin(a) * r * 1.6, y - math.cos(a) * r * 1.1)], fill=col + (255,), width=max(4, int(7 * s)))
    composite(ic, lay, ic.poly_mask(blk.quad(u0, u1, v0, v1, 16)))


def stubble(ic: Icon, blk: Block, v0, v1, u0, u1, wet: bool = False, step: float = 0.05) -> Image.Image:
    """Reaped ground: rows of short straw stumps; ``wet`` = rice stubble on dark drained mud."""
    m = ground(ic, blk, u0, u1, v0, v1, *(("#8a7250", "#5c4830") if wet else ("#8a6a42", "#584026")))
    R = ic.random
    lay, d = layer()
    v = v0 + step * 0.6
    while v < v1:
        s = blk.s(v)
        u = u0 + 0.008 + R.uniform(0, 0.012)
        while u < u1 - 0.006:
            x, y = blk.P(u, v + R.uniform(-0.2, 0.2) * step)
            d.ellipse((x - 9 * s, y - 3 * s, x + 12 * s, y + 5 * s), fill=(48, 32, 16, 120))
            for _ in range(4):
                dx = R.uniform(-8, 8) * s
                d.line([(x + dx * 0.5, y), (x + dx, y - R.uniform(14, 24) * s)],
                       fill=R.choice(((214, 184, 116, 255), (176, 138, 74, 255), (120, 86, 42, 255))), width=max(3, int(5 * s)))
            u += R.uniform(0.019, 0.027) / s
        v += step
    composite(ic, lay)
    return m


def milk_vetch(ic: Icon, blk: Block, v0, v1, u0, u1, bloom: float = 0.5, k: float = 1.0) -> Image.Image:
    """Chinese milk vetch in flower: a low green carpet under purple-pink umbels on short stalks,
    flowers massed in drifts so the ground reads purple from afar."""
    m = ground(ic, blk, u0, u1, v0, v1, "#5a7a34", "#2c4418")
    R = ic.random
    lay, d = layer()
    drift = [(R.uniform(u0, u1), R.uniform(v0, v1), R.uniform(0.08, 0.17)) for _ in range(7)]
    v = v0 + 0.015
    while v < v1 - 0.005:
        s = blk.s(v) * k
        u = u0 + R.uniform(0.004, 0.015)
        while u < u1 - 0.006:
            x, y = blk.P(u, v + R.uniform(-0.008, 0.008))
            for _ in range(3):  # leaflets
                lx, ly, r = x + R.uniform(-14, 14) * s, y + R.uniform(-7, 5) * s, R.uniform(5, 9) * s
                g = R.uniform(0.65, 1.2)
                d.ellipse((lx - r * 1.3, ly - r * 0.7, lx + r * 1.3, ly + r * 0.7),
                          fill=(int(98 * g), int(144 * g), int(56 * g), 235))
            near = max((1 - math.hypot((u - a) * 1.0, (v - b) * 0.8) / (2.2 * c) for a, b, c in drift), default=0)
            if R.random() < bloom * (0.55 + 0.9 * max(near, 0)):
                r = R.uniform(7, 12.5) * s
                fy = y - 13 * s
                d.line([(x, y + 4 * s), (x, fy)], fill=(70, 100, 40, 255), width=max(3, int(3 * s)))
                d.ellipse((x - r + 3, fy - r * 0.7 + 5, x + r + 3, fy + r * 0.7 + 5), fill=(46, 26, 44, 170))
                pal = R.choice((((138, 60, 128), (190, 106, 174)), ((116, 56, 134), (170, 100, 184)), ((160, 74, 130), (212, 134, 182))))
                for a in range(0, 360, 45):  # keeled florets in a crown
                    px, py = x + math.cos(math.radians(a)) * r * 0.75, fy + math.sin(math.radians(a)) * r * 0.42
                    q = r * 0.42
                    d.ellipse((px - q, py - q, px + q, py + q * 0.8), fill=(pal[1] if a in (180, 225, 270) else pal[0]) + (255,))
                q = r * 0.36
                d.ellipse((x - q, fy - q * 1.2, x + q, fy + q * 0.6), fill=(236, 200, 224, 230))
            u += R.uniform(0.017, 0.026) / max(s, 0.35)
        v += 0.028 * k
    composite(ic, lay)
    for a, b, c in drift:  # drifts in sun, hollows in shade
        x, y = blk.P(a, b)
        tint(ic, ic.mask("ellipse", (x - 70, y - 20, x + 70, y + 20)), m, (255, 226, 244), 0.16, 14)
        x, y = blk.P(R.uniform(u0, u1), R.uniform(v0, v1))
        tint(ic, ic.mask("ellipse", (x - 60, y - 16, x + 60, y + 16)), m, (24, 14, 34), 0.3, 12)
    return m


def winter_wheat(ic: Icon, blk: Block, v0, v1, u0, u1, beds: int = 4) -> None:
    """Young wheat on raised ridges with open drain furrows between them, running front to back."""
    ground(ic, blk, u0, u1, v0, v1, "#6a4e32", "#3e2c1a")
    R = ic.random
    w = (u1 - u0) / beds
    for k in range(beds):
        a, b = u0 + w * k + w * 0.17, u0 + w * (k + 1) - w * 0.17
        m = ground(ic, blk, a, b, v0, v1, "#8a6844", "#62462a")
        ic.shade(ic.intersect(m, ic.poly_mask(blk.quad(b - w * 0.16, b, v0, v1))), (20, 12, 6), 0.4, blur=3)
        lay, d = layer()
        v = v0 + 0.03
        while v < v1:
            s = blk.s(v)
            for u in np.linspace(a + w * 0.09, b - w * 0.09, 3):
                x, y = blk.P(u + R.uniform(-0.004, 0.004), v)
                d.ellipse((x - 12 * s, y - 3 * s, x + 14 * s, y + 6 * s), fill=(26, 26, 10, 130))
                for _ in range(5):
                    an = R.uniform(-0.7, 0.7)
                    hh = R.uniform(16, 27) * s
                    col = R.choice(((150, 196, 72), (108, 160, 48), (66, 112, 32)))
                    d.line([(x, y), (x + math.sin(an) * hh * 0.8, y - math.cos(an) * hh)], fill=col + (255,), width=max(3, int(5 * s)))
            v += 0.055
        composite(ic, lay)


def leeks(ic: Icon, blk: Block, v0, v1, u0, u1, rows: int = 4) -> None:
    """Bed of leeks / onions: upright blue-green blades from white shanks in close rows."""
    ground(ic, blk, u0, u1, v0, v1, SOIL, SOIL_DK)
    R = ic.random
    lay, d = layer()
    for k in range(rows):
        v = v0 + (v1 - v0) * (k + 0.85) / rows
        s = blk.s(v)
        u = u0 + 0.018
        while u < u1 - 0.012:
            x, y = blk.P(u, v)
            d.ellipse((x - 10 * s, y - 4 * s, x + 16 * s, y + 6 * s), fill=(24, 16, 8, 170))
            d.line([(x, y), (x, y - 14 * s)], fill=(226, 226, 190, 255), width=max(4, int(8 * s)))
            for a in (-0.6, -0.25, 0.1, 0.5):
                hh = R.uniform(40, 56) * s
                tip = (x + math.sin(a) * hh * 0.8, y - 12 * s - math.cos(a) * hh)
                col = (150, 188, 128) if a < 0 else (84, 132, 84)
                d.line([(x, y - 12 * s), tip], fill=col + (255,), width=max(4, int(7 * s)))
            u += 0.034 / s
    composite(ic, lay)


def cabbage_heads(ic: Icon, blk: Block, v0, v1, u0, u1, r0: float = 28, step: float = 0.09,
                  pal=((156, 186, 116), (86, 126, 66), (30, 50, 24))) -> None:
    """Rows of cabbages: a rosette of ruffled, veined outer leaves around a paler folded heart."""
    ground(ic, blk, u0, u1, v0, v1, SOIL, SOIL_DK)
    R = ic.random
    lit, mid, dark = pal
    lay, d = layer()
    v, row = v0 + step * 0.75, 0
    while v < v1:
        s = blk.s(v)
        u = u0 + step * (0.42 if row % 2 else 0.24)
        while u < u1 - step * 0.1:
            x, y = blk.P(u + R.uniform(-0.004, 0.004), v)
            r = r0 * s * R.uniform(0.82, 1.1)
            d.ellipse((x - r * 1.2, y - r * 0.35, x + r * 1.65, y + r * 0.72), fill=(26, 16, 8, 190))
            order = sorted((R.uniform(-9, 9) + a for a in range(0, 360, 45)), key=lambda a: math.sin(math.radians(a)))
            for a in order:
                ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
                lx, ly = x + ca * r * 0.72, y - r * 0.25 + sa * r * 0.4
                f = max(0.0, min(1.0, 0.5 - ca * 0.35 - sa * 0.45 + R.uniform(-0.12, 0.12)))
                c = tuple(int(p + (q - p) * f) for p, q in zip(dark, lit))
                rim = [(lx + math.cos(t) * r * 0.58 * (1.1 if k % 2 else 0.92), ly + math.sin(t) * r * 0.42 * (1.1 if k % 2 else 0.92))
                       for k, t in enumerate(np.linspace(0, 2 * math.pi, 15)[:-1])]
                d.polygon(rim, fill=c + (255,), outline=tuple(int(p * 0.6) for p in c) + (255,))
                d.line([(x + ca * r * 0.2, y - r * 0.25 + sa * r * 0.12), (lx + ca * r * 0.34, ly + sa * r * 0.22)],
                       fill=(206, 220, 176, 170), width=3)
            hy = y - r * 0.42
            d.ellipse((x - r * 0.62, hy - r * 0.52, x + r * 0.62, hy + r * 0.48), fill=dark + (255,))
            d.ellipse((x - r * 0.6, hy - r * 0.54, x + r * 0.5, hy + r * 0.36), fill=mid + (255,))
            d.ellipse((x - r * 0.52, hy - r * 0.5, x + r * 0.18, hy + r * 0.1), fill=lit + (255,))
            d.arc((x - r * 0.5, hy - r * 0.42, x + r * 0.62, hy + r * 0.6), 190, 300, fill=(214, 226, 180, 200), width=3)
            d.arc((x - r * 0.2, hy - r * 0.5, x + r * 0.9, hy + r * 0.5), 130, 230, fill=dark + (190,), width=3)
            u += step / s * R.uniform(0.94, 1.08)
        v += step * 1.12
        row += 1
    composite(ic, lay)


# ==== new props ===================================================================================
def trellis(ic: Icon, p0, p1, h: float, frames: int = 4, pods: int = 9, cover: float = 1.0) -> None:
    """Row of crossed bean poles with a ridge pole, climbed by beans: leaf masses up the poles, long pods."""
    R = ic.random
    (x0, y0), (x1, y1) = p0, p1
    ic.shade(ic.poly_mask([(x0 - 20, y0 - 4), (x1 + 20, y1 - 4), (x1 + 50, y1 + 22), (x0 + 6, y0 + 22)]), alpha=0.45, blur=8)
    tops, feet = [], []
    for t in np.linspace(0, 1, frames):
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        sp = h * 0.2
        tx, ty = x + R.uniform(-4, 4), y - h + R.uniform(-6, 6)
        for sx, dy in ((-sp, -10), (sp, 6)):
            foot = (x + sx, y + dy)
            tip = (tx - sx * 0.28, ty - h * 0.1)
            timber(ic, foot, tip, 11, "#a8865a", "#5e4428")
            feet.append((foot, tip))
        tops.append((tx, ty))
    timber(ic, (tops[0][0] - 26, tops[0][1] + 2), (tops[-1][0] + 26, tops[-1][1] - 2), 11, "#a8865a", "#5e4428")
    leaves = []
    for foot, tip in feet:
        for t in np.linspace(0.05, 0.92, int(15 * cover)):
            for _ in range(2):
                leaves.append((foot[0] + (tip[0] - foot[0]) * t + R.gauss(0, 9 * (1.2 - 0.4 * t)),
                               foot[1] + (tip[1] - foot[1]) * t + R.gauss(0, 7)))
    for _ in range(int(16 * frames * cover)):
        t = round(R.random() * (frames - 1)) / (frames - 1) + R.gauss(0, 0.035)
        leaves.append((tops[0][0] + (tops[-1][0] - tops[0][0]) * t, tops[0][1] + R.uniform(-14, 30)))
    leaves.sort(key=lambda p: p[1])
    mx = (x0 + x1) / 2
    lay, d = layer()
    for x, y in leaves:
        r = R.uniform(9, 15) * h / 170
        lit = 0.55 - (x - mx) / (abs(x1 - x0) + 1) * 0.35 - (y - (y0 - h / 2)) / h * 0.7 + R.uniform(-0.25, 0.25)
        lit = max(0.0, min(1.0, lit))
        c = tuple(int(a + (b - a) * lit) for a, b in zip((34, 62, 22), (150, 190, 84)))
        d.ellipse((x - r + 3, y - r * 0.8 + 5, x + r + 3, y + r * 0.8 + 5), fill=(14, 26, 8, 150))
        d.polygon([(x - r, y - r * 0.4), (x, y - r * 0.9), (x + r, y - r * 0.35), (x + r * 0.3, y + r), (x - r * 0.4, y + r * 0.8)], fill=c + (255,))
        d.line([(x - r * 0.1, y - r * 0.7), (x, y + r * 0.6)], fill=tuple(min(255, v + 34) for v in c) + (150,), width=2)
    composite(ic, lay)
    for _ in range(pods):
        t = R.random()
        px, py = x0 + (x1 - x0) * t + R.uniform(-h * 0.14, h * 0.14), y0 + (y1 - y0) * t - h * R.uniform(0.42, 0.86)
        n = h * R.uniform(0.2, 0.28)
        pod(ic, (px, py), 90 + R.uniform(-10, 10), n, 13 * h / 170, R.choice((("#a6cc50", "#4e7c1e"), ("#a4507a", "#5a2444"))), 4, 0.08)


def straw_stack(ic: Icon, x: float, base: float, h: float, w: float) -> Image.Image:
    """Straw stack built round a pole after the rice harvest: swelling body, eaves, pointed cap, pole tip."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (x - w * 0.55, base - 16, x + w * 0.8, base + 22)), alpha=0.5, blur=9)
    timber(ic, (x + 2, base - h * 0.8), (x + 4, base - h * 1.14), 13)
    knots = [(0.0, 0.40), (0.2, 0.47), (0.42, 0.52), (0.5, 0.5), (0.7, 0.33), (0.88, 0.15), (1.0, 0.03)]
    ts = np.linspace(0, 1, 34)
    prof = np.interp(ts, [k[0] for k in knots], [k[1] for k in knots])
    left = [(x - p * w * R.uniform(0.96, 1.04), base - h * t) for t, p in zip(ts, prof)]
    right = [(x + p * w * R.uniform(0.96, 1.04), base - h * t) for t, p in zip(ts, prof)]
    pts = left + right[::-1]
    m = ic.poly_mask(pts)
    ic.fill(m, "#ecc674", "#76521f", (x - w * 0.42, x + w * 0.56), vertical=False, noise=0.3, chroma=0.12)
    lay, d = layer()
    for _ in range(int(w * h / 42)):
        t = R.random()
        p = float(np.interp(t, ts, prof))
        f = R.uniform(-1, 1)
        sx, sy = x + f * p * w, base - h * t
        n = R.uniform(18, 42)
        t2 = max(0.0, t - n / h)
        p2 = float(np.interp(t2, ts, prof)) if t > 0.5 else p
        ex = x + f * max(p, p2) * w + R.uniform(-4, 4)
        lit = R.random() < 0.62 - 0.35 * f
        d.line([(sx, sy), (ex, sy + n)], fill=(252, 228, 158, R.randint(80, 170)) if lit else (78, 50, 18, R.randint(70, 150)), width=R.choice((3, 3, 4)))
    composite(ic, lay, m)
    eave = ic.poly_mask([(x - w * 0.6, base - h * 0.44), (x + w * 0.6, base - h * 0.44), (x + w * 0.6, base - h * 0.3), (x - w * 0.6, base - h * 0.3)])
    tint(ic, eave, m, (50, 30, 10), 0.42, 8)
    tint(ic, ic.mask("rectangle", (x - w, base - h * 0.1, x + w, base + 20)), m, (40, 24, 8), 0.4, 8)
    tint(ic, ic.mask("ellipse", (x - w * 0.5, base - h * 0.95, x + w * 0.02, base - h * 0.45)), m, (255, 240, 190), 0.25, 14)
    lay, d = layer()
    for _ in range(int(w / 4)):  # ragged butt and loose straws
        bx = x + R.uniform(-0.46, 0.5) * w
        d.line([(bx, base - R.uniform(4, 16)), (bx + R.uniform(-16, 16), base + R.uniform(0, 10))], fill=(214, 172, 90, 255), width=4)
    composite(ic, lay)
    ic.outline(pts, 3, (64, 42, 16, 150))
    return m


def noria(ic: Icon, cx: float, cy: float, r: float, foot: float, pots: int = 12) -> None:
    """Water-lifting wheel seen face-on: double wooden rim, spokes, clay pots lashed on, timber stand."""
    ic.shade(ic.mask("ellipse", (cx - r * 0.9, foot - 16, cx + r * 1.1, foot + 20)), alpha=0.4, blur=10)
    for sx in (-1, 1):  # back legs
        timber(ic, (cx + sx * r * 0.52, foot - 14), (cx + sx * 14, cy - 8), 24, "#6e4e32", "#3a2818")
    for rr, w in ((r, 21), (r * 0.72, 13)):
        ring = minus(ic.mask("ellipse", (cx - rr, cy - rr, cx + rr, cy + rr)),
                     ic.mask("ellipse", (cx - rr + w, cy - rr + w, cx + rr - w, cy + rr - w)))
        ic.fill(ring, "#b88c5a", "#5a3e24", radial=(cx - rr * 0.7, cy - rr * 0.7, rr * 2.2), noise=0.2)
        ic.overlay(lambda d, rr=rr: d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(36, 24, 14, 210), width=4))
        ic.overlay(lambda d, rr=rr, w=w: d.ellipse((cx - rr + w, cy - rr + w, cx + rr - w, cy + rr - w), outline=(36, 24, 14, 190), width=4))
    for k in range(5):
        a = math.radians(k * 36 + 9)
        c, s = math.cos(a) * (r - 12), math.sin(a) * (r - 12)
        timber(ic, (cx - c, cy - s), (cx + c, cy + s), 14, "#a07850", "#5a4028")
    for k in range(pots):
        a = 2 * math.pi * (k + 0.5) / pots
        px, py = cx + math.cos(a) * (r + 7), cy + math.sin(a) * (r + 7)
        ca, sa = -math.sin(a), math.cos(a)  # tangent = pot axis (mouth forward)
        q = r * 0.115
        loc = [(-1.25, -0.5), (-0.6, -0.95), (0.3, -0.85), (0.75, -0.45), (1.2, -0.62), (1.2, 0.62), (0.75, 0.45), (0.3, 0.85), (-0.6, 0.95), (-1.25, 0.5)]
        pts = [(px + (u * ca - w * sa) * q * 1.25, py + (u * sa + w * ca) * q * 1.25) for u, w in loc]
        ic.fill(ic.poly_mask(pts), "#cc8a5a", "#74402a", radial=(px - q, py - q, q * 2.6), noise=0.2)
        ic.outline(pts, 3, (50, 26, 14, 210))
    for sx in (-1, 1):  # front legs
        timber(ic, (cx + sx * r * 0.66, foot + 4), (cx + sx * 8, cy - 12), 27, "#94693f", "#4e3522")
    ic.ellipse((cx - 27, cy - 27, cx + 27, cy + 27), "#a07850", "#432d1a", noise=0.2, edge=4)
    ic.fill(ic.mask("ellipse", (cx - 9, cy - 9, cx + 9, cy + 9)), "#2c2420", "#14100c", noise=0.05)


def jar(ic: Icon, x: float, base: float, w: float, h: float, c=("#a4643a", "#3e2014"), lid: bool = False) -> None:
    """Big-bellied glazed storage jar; open mouth, or a wooden lid."""
    ic.shade(ic.mask("ellipse", (x - w * 0.55, base - 12, x + w * 0.75, base + 14)), alpha=0.5, blur=7)
    ts = np.linspace(0, 1, 24)
    prof = np.interp(ts, [0, 0.15, 0.45, 0.68, 0.86, 0.93, 1.0], [0.29, 0.37, 0.49, 0.5, 0.35, 0.3, 0.34])
    pts = [(x - p * w, base - h * t) for t, p in zip(ts, prof)] + [(x + p * w, base - h * t) for t, p in zip(ts[::-1], prof[::-1])]
    m = ic.poly_mask(pts)
    ic.fill(m, c[0], c[1], radial=(x - w * 0.3, base - h * 0.7, w * 1.05), noise=0.2)
    tint(ic, ic.mask("rectangle", (x - w, base - h * 0.62, x + w, base - h * 0.55)), m, (240, 200, 150), 0.2, 3)
    tint(ic, ic.mask("ellipse", (x - w * 0.38, base - h * 0.8, x - w * 0.18, base - h * 0.42)), m, (255, 240, 214), 0.5, 5)
    ic.outline(pts, 4, (40, 22, 12, 200))
    top = base - h
    rx = w * 0.34
    if lid:
        ic.fill(ic.mask("ellipse", (x - rx * 1.2, top - rx * 0.42, x + rx * 1.2, top + rx * 0.36)), "#b48a58", "#6a4a2c", noise=0.25)
        ic.overlay(lambda d: d.ellipse((x - rx * 1.2, top - rx * 0.42, x + rx * 1.2, top + rx * 0.36), outline=(50, 32, 18, 200), width=4))
    else:
        ic.fill(ic.mask("ellipse", (x - rx, top - rx * 0.32, x + rx, top + rx * 0.32)), "#2e2016", "#1a120a", noise=0.1)
        ic.overlay(lambda d: d.ellipse((x - rx, top - rx * 0.32, x + rx, top + rx * 0.32), outline=(188, 124, 78, 255), width=7))


def cake_stack(ic: Icon, x: float, base: float, w: float, th: float, n: int) -> None:
    """Stack of pressed bean cakes: thick round discs, slightly out of line, rope-marked rims."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (x - w * 0.6, base - 14, x + w * 0.75, base + 18)), alpha=0.5, blur=8)
    ry = w * 0.17
    for k in range(n):
        cx, b = x + R.uniform(-5, 5), base - k * th
        body = union(ic.mask("rectangle", (cx - w / 2, b - th, cx + w / 2, b)), ic.mask("ellipse", (cx - w / 2, b - ry, cx + w / 2, b + ry)))
        ic.fill(body, "#d2a864", "#6a4a24", (cx - w * 0.45, cx + w * 0.55), vertical=False, noise=0.28)
        lay, d = layer()
        for y in (b - th * 0.62, b - th * 0.3):
            d.arc((cx - w / 2, y - ry, cx + w / 2, y + ry), 0, 180, fill=(80, 54, 24, 130), width=3)
        d.arc((cx - w / 2, b - ry, cx + w / 2, b + ry), 0, 180, fill=(44, 28, 12, 230), width=6)
        composite(ic, lay)
        top = (cx - w / 2, b - th - ry, cx + w / 2, b - th + ry)
        ic.fill(ic.mask("ellipse", top), "#e6c484", "#a47c42", radial=(cx - w * 0.3, b - th - ry, w), noise=0.3)
        ic.overlay(lambda d, top=top: d.ellipse(top, outline=(76, 50, 22, 190), width=4))


def harvest_cart(ic: Icon, x: float, base: float, k: float = 1.0) -> None:
    """Two-wheeled cart heaped with sheaves, shafts down to the right."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (x - 170 * k, base - 16, x + 190 * k, base + 18)), alpha=0.45, blur=10)
    timber(ic, (x + 60 * k, base - 78 * k), (x + 250 * k, base - 20 * k), 17 * k)
    heap = [(x - 178 * k, base - 104 * k), (x - 186 * k, base - 170 * k), (x - 140 * k, base - 226 * k), (x - 50 * k, base - 262 * k),
            (x + 44 * k, base - 250 * k), (x + 120 * k, base - 206 * k), (x + 152 * k, base - 150 * k), (x + 140 * k, base - 104 * k)]
    m = ic.poly_mask(heap)
    ic.fill(m, "#e2b054", "#704a1a", radial=(x - 130 * k, base - 240 * k, 330 * k), noise=0.3)
    lay, d = layer()
    for row in range(6):  # butts and heads of the stacked sheaves
        y = base - (112 + row * 27) * k
        for _ in range(46):
            sx = x + R.uniform(-180, 150) * k
            n = R.uniform(26, 52) * k
            lit = R.random() < 0.55
            d.line([(sx, y + R.uniform(-8, 8)), (sx + n, y + R.uniform(-2, 14) * k)],
                   fill=(250, 220, 136, 150) if lit else (92, 58, 20, 130), width=4)
        d.line([(x - 180 * k, y + 13 * k), (x + 150 * k, y + 13 * k)], fill=(74, 46, 16, 110), width=int(6 * k))
    composite(ic, lay, m)
    items = [(px + R.uniform(-10, 10), py + R.uniform(-8, 14), 36 * k, 13 * k, R.uniform(-170, -10), R.uniform(0.9, 1.1))
             for (ax, ay), (bx, by) in zip(heap[:-1], heap[1:]) for t in np.linspace(0, 1, 7)
             for px, py in [(ax + (bx - ax) * t, ay + (by - ay) * t)]]
    ears(ic, items)
    for off in (-96, 40):  # ropes over the load
        ic.line([(x + off * k, base - 104 * k), (x + (off + 14) * k, base - 180 * k), (x + (off + 34) * k, base - 250 * k)], int(7 * k), (92, 66, 34, 230))
    bed = [(x - 170 * k, base - 112 * k), (x + 146 * k, base - 112 * k), (x + 138 * k, base - 72 * k), (x - 162 * k, base - 72 * k)]
    planks(ic, bed, "#a07448", "#523620", board=34)
    ic.outline(bed, 4, (40, 26, 16, 200))
    timber(ic, (x - 180 * k, base - 112 * k), (x + 156 * k, base - 112 * k), 15 * k, "#aa7e50", "#5a3e26")
    wheel(ic, x - 22 * k, base - 62 * k, 66 * k, rim=int(15 * k))


def bamboo_grove(ic: Icon, x: float, base: float, h: float, w: float, culms: int = 8) -> None:
    """Clump of bamboo: arching jointed culms, sprays of narrow drooping leaves massed into plumes."""
    R = ic.random
    ic.shade(ic.mask("ellipse", (x - w * 0.4, base - 12, x + w * 0.5, base + 12)), alpha=0.4, blur=6)
    paths = []
    for k in range(culms):
        f = (k + 0.5) / culms * 2 - 1
        bx, H = x + f * w * 0.13, h * R.uniform(0.72, 1.0) * (1 - 0.3 * abs(f))
        lean = f * w * 0.40 + R.uniform(-16, 16)
        paths.append((f, [(bx + lean * t ** 2.1, base - H * (t - 0.22 * abs(f) * t ** 4)) for t in np.linspace(0, 1, 14)]))
    paths.sort(key=lambda p: -abs(p[0]))
    for f, p in paths:
        ic.line(p, 12, (62, 84, 34))
        ic.line([(a - 2, b) for a, b in p], 7, (146, 172, 84) if f < 0.3 else (108, 136, 62))
        for q in p[2:-2:2]:
            ic.line([(q[0] - 6, q[1]), (q[0] + 6, q[1])], 3, (56, 72, 30))
    leaves = []
    for f, p in paths:
        for t in np.linspace(0.6, 1.0, 11):
            a, b = p[min(13, int(t * 13))]
            for _ in range(8):
                leaves.append((a + R.gauss(0, w * 0.085), b + R.gauss(0, h * 0.045)))
    m = blank()  # the plumes' solid body, so the outline runs round the clump and not round each leaf
    md = ImageDraw.Draw(m)
    for f, p in paths:
        for t in (0.6, 0.7, 0.8, 0.9, 1.0):
            if t < 0.75 and R.random() < 0.55:
                continue
            a, b = p[min(13, int(t * 13))]
            q = w * R.uniform(0.075, 0.115)
            md.polygon(ic.jitter(a + f * q * 0.5, b + q * 0.5, q * 1.2, q * 1.05, 18, 0.14), fill=255)
    ic.fill(m, "#6a8a3c", "#1c3010", radial=(x - w * 0.35, base - h, h * 0.95), noise=0.3, chroma=0.12)
    leaves.sort(key=lambda q: q[1])
    solid = m.filter(ImageFilter.MaxFilter(15))
    lay, d = layer()
    for a, b in leaves:
        side = 1 if a > x + R.uniform(-w * 0.2, w * 0.2) else -1
        n = R.uniform(24, 42) * h / 230
        ang = math.radians(R.uniform(15, 75))
        tip = (a + side * math.cos(ang) * n, b + math.sin(ang) * n)
        lit = max(0.0, min(1.0, 0.62 - (a - x) / w * 0.7 - (b - (base - h * 0.72)) / h * 0.9 + R.uniform(-0.28, 0.28)))
        c = tuple(int(p + (q - p) * lit) for p, q in zip((30, 52, 20), (164, 190, 92)))
        nx, ny = -math.sin(ang) * side, math.cos(ang)
        q = n * 0.15
        d.polygon([(a, b), (a + (tip[0] - a) * 0.4 + nx * q, b + (tip[1] - b) * 0.4 + ny * q), tip,
                   (a + (tip[0] - a) * 0.4 - nx * q, b + (tip[1] - b) * 0.4 - ny * q)], fill=c + (255,))
    composite(ic, lay, solid)


def back_ears(ic: Icon, blk: Block, u0, u1, v, h: float, c=("#c8923e", "#7c5422")) -> None:
    """Solid ragged top of a grain stand behind its first row, so the skyline is one edge."""
    R = ic.random
    n = int((u1 - u0) * 60)
    base = [blk.P(u, v) for u in np.linspace(u0, u1, n)]
    ic.fill(ic.poly_mask([(x, y - h * R.uniform(0.82, 1.05)) for x, y in base] + base[::-1]), *c, (base[0][1] - h, base[0][1]), noise=0.35)
