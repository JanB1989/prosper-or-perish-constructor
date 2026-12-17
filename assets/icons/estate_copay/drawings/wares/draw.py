"""Household Wares Works (group `wares`): co-payment modifier icon.

Subject: a blue-and-white porcelain ginger jar (domed lid with a bud knob, ruyi-lappet collar,
peony scroll, lotus-panel foot band) with a green forest-glass roemer (prunted stem, coiled foot)
standing in front of its left side. Porcelain and glass name the group (porcelain, pottery and
glass guilds and works; furniture, jewelry and lacquer are the rest of the household wares).

Technique: both vessels are surfaces of revolution seen from slightly above. ``Geo`` maps every
pixel of the front half to its height on the profile and its angle round the axis, so the jar can
be lit as a glazed form (diffuse + sharp glaze highlight + cool bounce light) and its decoration,
painted on an unrolled texture, wraps round the body and foreshortens towards the edges. The
roemer is transparent: it tints whatever lies behind it (the jar, or a grey backdrop) green.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SEED = 5
TILT = 0.14  # camera elevation: a horizontal circle of radius r shows as an ellipse of height 2 * TILT * r


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


LIGHT = _unit((-0.55, -0.62, 0.58))  # upper left, towards the viewer (y grows downwards)
VIEW = _unit((0.0, -0.14, 1.0))
HALF = _unit(LIGHT + VIEW)
BOUNCE = _unit((0.85, 0.30, 0.40))  # cool reflected light from the right

WHITE = np.array([234, 238, 240], float)  # porcelain body, a little cool
DEEP = (18, 38, 132, 255)  # cobalt, heavy
MID = (32, 70, 172, 255)
WASH = (82, 128, 210, 255)  # cobalt wash

# ginger jar
JCX, JTOP, JBOT, JW = 600, 255, 905, 540
BODY_S = [0, 0.045, 0.07, 0.10, 0.14, 0.20, 0.27, 0.38, 0.52, 0.66, 0.80, 0.92, 0.97, 1.0]
BODY_F = [0.215, 0.218, 0.25, 0.32, 0.385, 0.44, 0.475, 0.50, 0.49, 0.455, 0.40, 0.34, 0.32, 0.305]
LID = [(158, 1), (162, 18), (168, 36), (180, 68), (196, 98), (214, 118), (234, 131), (252, 138), (262, 141),
       (284, 141), (292, 137)]
KNOB = [(102, 1), (106, 16), (114, 26), (126, 31), (138, 29), (148, 21), (156, 15), (164, 15), (168, 18)]

# roemer
GCX, RIM_Y, RIM_R, BOWL_END = 268, 300, 118, 575
GOBLET = [(300, 118), (312, 127), (330, 135), (360, 141), (400, 142), (440, 137), (480, 124), (515, 104),
          (540, 84), (558, 66), (572, 56), (585, 52), (700, 52), (745, 55), (765, 60), (780, 70), (800, 86),
          (825, 104), (850, 118), (864, 123), (872, 121)]
BACKDROP = np.array([112, 124, 104], float)  # what the glass shows where nothing stands behind it


# ---------------------------------------------------------------- geometry
def hermite(ys, rs, grid):
    """Smooth profile through the knots (cubic Hermite, finite-difference tangents): the slope has no
    steps, so the lit body shows no light bands at the knots."""
    ys, rs = np.asarray(ys, float), np.asarray(rs, float)
    m = np.gradient(rs, ys)
    i = np.clip(np.searchsorted(ys, grid) - 1, 0, len(ys) - 2)
    h = ys[i + 1] - ys[i]
    t = (grid - ys[i]) / h
    h00, h10 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t
    h01, h11 = -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
    return h00 * rs[i] + h10 * h * m[i] + h01 * rs[i + 1] + h11 * h * m[i + 1]


class Geo:
    """Per-pixel geometry of the front half of a surface of revolution seen from slightly above."""

    def __init__(self, cx, ys, rs, tilt=TILT, smooth=0.0, spline=False):
        ys, rs = np.asarray(ys, float), np.asarray(rs, float)
        grid = np.linspace(ys[0], ys[-1], int((ys[-1] - ys[0]) * 4) + 1)
        rg = hermite(ys, rs, grid) if spline else np.interp(grid, ys, rs)
        if smooth:  # round off the knots of the profile (they show as light bands otherwise)
            k = np.arange(-int(smooth * 12), int(smooth * 12) + 1) / 4.0
            ker = np.exp(-0.5 * (k / smooth) ** 2)
            pad = len(k) // 2
            rg = np.convolve(np.pad(rg, pad, mode="edge"), ker / ker.sum(), mode="valid")
            rg[0] = rs[0]
        ys, rs = grid, rg
        rmax = rs.max()
        self.x0, self.x1 = int(cx - rmax) - 3, int(cx + rmax) + 4
        self.ya, self.yb = int(ys[0]) - 3, int(ys[-1] + tilt * rmax) + 4
        self.box = (self.x0, self.ya, self.x1, self.yb)
        h, w = self.yb - self.ya, self.x1 - self.x0
        rows = np.arange(self.ya, self.yb, dtype=float)
        y0 = np.full((h, w), np.nan)
        for j in range(w):
            dx = self.x0 + j + 0.5 - cx
            idx = np.flatnonzero(rg > abs(dx))
            if len(idx) < 2:
                continue
            for run in np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1):
                if len(run) < 2:
                    continue
                g = grid[run]
                yy = np.maximum.accumulate(g + tilt * np.sqrt(rg[run] ** 2 - dx * dx))
                sel = (rows >= yy[0]) & (rows <= yy[-1])
                y0[sel, j] = np.interp(rows[sel], yy, g)
        self.inside = ~np.isnan(y0)
        self.y0 = np.where(self.inside, y0, ys[0])
        r = np.interp(self.y0, ys, rs)
        dx = np.broadcast_to(np.arange(self.x0, self.x1, dtype=float)[None, :] + 0.5 - cx, (h, w))
        self.u = np.clip(dx / np.maximum(r, 1e-3), -1, 1)  # sin of the angle round the axis
        rp = (np.interp(self.y0 + 2, ys, rs) - np.interp(self.y0 - 2, ys, rs)) / 4
        n = np.stack([self.u, -rp, np.sqrt(np.maximum(1 - self.u ** 2, 0))], -1)
        self.n = n / np.linalg.norm(n, axis=-1, keepdims=True)

    def mask(self, sel=None) -> Image.Image:
        m = self.inside if sel is None else (self.inside & sel)
        full = np.zeros((1024, 1024), np.uint8)
        full[self.ya:self.yb, self.x0:self.x1] = m.astype(np.uint8) * 255
        return Image.fromarray(full)

    def noise(self, icon):
        return icon.noise[self.ya:self.yb, self.x0:self.x1]


def paste(icon, geo, rgb, sel=None) -> None:
    m = geo.inside if sel is None else (geo.inside & sel)
    region = np.asarray(icon.image.crop(geo.box)).copy()
    region[..., :3][m] = np.clip(rgb[m], 0, 255).astype(np.uint8)
    region[..., 3][m] = 255
    icon.image.paste(Image.fromarray(region, "RGBA"), (geo.x0, geo.ya))


def wrap(geo, tex, y_top, y_bot):
    """Albedo from an unrolled texture: columns = angle -90..90 deg, rows = profile height."""
    th, tw = tex.shape[:2]
    theta = np.degrees(np.arcsin(geo.u))
    col = np.clip(((theta + 90) / 180 * (tw - 1)).astype(int), 0, tw - 1)
    row = np.clip(((geo.y0 - y_top) / (y_bot - y_top) * (th - 1)).astype(int), 0, th - 1)
    t = tex[row, col]
    a = t[..., 3:] / 255
    return WHITE * (1 - a) + t[..., :3] * a


def blotches(icon, shape, cell):
    """Soft painterly value field (-0.5..0.5) with blobs about ``cell`` px wide (no brush direction)."""
    h, w = shape
    small = (icon.rng.random((h // cell + 2, w // cell + 2)) * 255).astype(np.uint8)
    return np.asarray(Image.fromarray(small).resize((w, h), Image.BICUBIC), float) / 255 - 0.5


def glaze(icon, geo, albedo, spec=0.95, shine=55, amb=0.36, sheen=0.06, grain=0.06) -> None:
    """Glazed ceramic: warm key light, cool shadow and bounce, a sharp glaze highlight, and a soft
    uneven tone, as if laid in with a brush."""
    n = geo.n
    ndl = np.clip(n @ LIGHT, 0, 1)[..., None]
    ndh = np.clip(n @ HALF, 0, 1)
    bounce = np.clip(n @ BOUNCE, 0, 1)[..., None] ** 2
    col = albedo * (amb * np.array([0.82, 0.90, 1.08]) + 0.84 * ndl * np.array([1.05, 1.0, 0.91]))
    col += bounce * np.array([24, 30, 48])
    col += 255 * (spec * ndh ** shine + sheen * ndh ** 6)[..., None]
    tone = 0.7 * blotches(icon, geo.inside.shape, 46) + 0.3 * blotches(icon, geo.inside.shape, 14)
    col *= (1 + grain * tone)[..., None]
    col[..., 2] *= 1 + 0.03 * blotches(icon, geo.inside.shape, 60)  # a little hue drift in the glaze
    paste(icon, geo, col)


# ---------------------------------------------------------------- porcelain decoration
def ruyi(c, top, bottom, half):
    """Cloud-collar lappet hanging from the shoulder band, ending in a three-lobed ruyi head."""
    h = bottom - top
    right = [(0.94, 0.20), (0.76, 0.40), (0.60, 0.54), (0.66, 0.68), (0.54, 0.81), (0.36, 0.79), (0.24, 0.91),
             (0.0, 1.0)]
    pts = [(c - half, top), (c + half, top)] + [(c + half * fx, top + h * fy) for fx, fy in right]
    return pts + [(c - half * fx, top + h * fy) for fx, fy in reversed(right[:-1])]


def panel(c, top, bottom, half):
    """Upright lotus panel (pointed arch) of the foot band."""
    h = bottom - top
    return [(c - half, bottom), (c - half, top + h * 0.5), (c - half * 0.72, top + h * 0.2),
            (c - half * 0.32, top + h * 0.05), (c, top), (c + half * 0.32, top + h * 0.05),
            (c + half * 0.72, top + h * 0.2), (c + half, top + h * 0.5), (c + half, bottom)]


def scallop(cx, cy, rx, ry, lobes, depth, phase=0.0, n=120):
    out = []
    for a in np.linspace(0, 2 * math.pi, n, endpoint=False):
        k = 1 + depth * math.cos(lobes * a + phase)
        out.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return out


def peony(d, cx, cy, r) -> None:
    outer = scallop(cx, cy, r, r * 0.84, 7, 0.13)
    d.polygon(outer, fill=WASH)
    d.line(outer + [outer[0]], fill=DEEP, width=9)
    inner = scallop(cx, cy + r * 0.10, r * 0.66, r * 0.52, 6, 0.16, 0.5)
    d.polygon(inner, fill=MID)
    d.line(inner + [inner[0]], fill=DEEP, width=7)
    d.polygon(scallop(cx, cy + r * 0.14, r * 0.34, r * 0.28, 5, 0.2), fill=DEEP)
    for a in (-2.4, -1.9, -1.25, -0.7):
        d.line([(cx + math.cos(a) * r * 0.42, cy + math.sin(a) * r * 0.36),
                (cx + math.cos(a) * r * 0.86, cy + math.sin(a) * r * 0.72)], fill=DEEP, width=6)


def leafpoly(x, y, ang, length, width):
    a = math.radians(ang)
    d = (math.cos(a), math.sin(a))
    nrm = (-d[1], d[0])
    ts = np.linspace(0, 1, 18)
    side1 = [(x + d[0] * length * t + nrm[0] * width / 2 * math.sin(math.pi * t) ** 0.8,
              y + d[1] * length * t + nrm[1] * width / 2 * math.sin(math.pi * t) ** 0.8) for t in ts]
    side2 = [(x + d[0] * length * t - nrm[0] * width / 2 * math.sin(math.pi * t) ** 0.8,
              y + d[1] * length * t - nrm[1] * width / 2 * math.sin(math.pi * t) ** 0.8) for t in ts[::-1]]
    return side1 + side2, [(x, y), (x + d[0] * length * 0.9, y + d[1] * length * 0.9)]


def leaf(d, x, y, ang, length, width) -> None:
    pts, vein = leafpoly(x, y, ang, length, width)
    d.polygon(pts, fill=MID)
    d.line(pts + [pts[0]], fill=DEEP, width=6)
    d.line(vein, fill=DEEP, width=6)


def blossom(d, cx, cy, r) -> None:
    for k in range(5):
        a = -math.pi / 2 + k * 2 * math.pi / 5
        px, py = cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.55
        d.ellipse((px - r * 0.48, py - r * 0.42, px + r * 0.48, py + r * 0.42), fill=WASH, outline=DEEP, width=5)
    d.ellipse((cx - r * 0.3, cy - r * 0.26, cx + r * 0.3, cy + r * 0.26), fill=DEEP)


def finish_texture(icon, img):
    """Soft glaze bleed and 'heaping and piling': the cobalt pools darker in blotches."""
    arr = np.asarray(img.filter(ImageFilter.GaussianBlur(1.4)), float)
    th, tw = arr.shape[:2]
    blot = Image.fromarray((icon.rng.random((36, 52)) * 255).astype(np.uint8)).resize((tw, th), Image.BICUBIC)
    b = np.asarray(blot, float) / 255 - 0.5
    arr[..., :3] *= (1 + 0.45 * b)[..., None]
    return arr


def jar_texture(icon):
    tw, th = 1440, 1000
    img = Image.new("RGBA", (tw, th), WASH[:3] + (0,))
    d = ImageDraw.Draw(img)

    def X(deg):
        return (deg + 90) * tw / 180

    d.rectangle((0, 46, tw, 98), fill=DEEP)  # collar under the lid
    d.line([(0, 110), (tw, 110)], fill=DEEP, width=6)
    for k in range(-3, 4):
        pts = ruyi(X(k * 36), 118, 254, 136)
        d.polygon(pts, fill=WASH)
        d.line(pts + [pts[0]], fill=DEEP, width=10)
        c = X(k * 36)
        d.ellipse((c - 30, 146, c + 30, 196), fill=DEEP)
    d.line([(0, 268), (tw, 268)], fill=DEEP, width=10)
    d.line([(0, 284), (tw, 284)], fill=DEEP, width=4)
    # peony scroll round the body: a wavy stem, a big flower in front, smaller ones to the sides
    stem = [(x, 530 + 115 * math.cos(2 * math.pi * (x - 720) / 720)) for x in range(-60, tw + 61, 6)]
    d.line(stem, fill=DEEP, width=16, joint="curve")
    for x in (180, 540, 900, 1260):
        y = 530 + 115 * math.cos(2 * math.pi * (x - 720) / 720)
        up = math.sin(2 * math.pi * (x - 720) / 720) > 0
        leaf(d, x, y, -125 if up else -55, 175, 72)
        leaf(d, x, y, 55 if up else 125, 160, 66)
        d.arc((x - 40, y - 95, x + 30, y - 35), 90, 400, fill=DEEP, width=7)
    for x in (360, 1080):
        peony(d, x, 585, 132)
    for x in (0, 1440):
        peony(d, x, 500, 150)
    peony(d, 720, 494, 180)
    d.line([(0, 792), (tw, 792)], fill=DEEP, width=4)
    d.rectangle((0, 806, tw, 848), fill=DEEP)
    for k in range(-5, 6):
        pts = panel(X(k * 24), 862, 988, 82)
        d.polygon(pts, fill=WASH)
        d.line(pts + [pts[0]], fill=DEEP, width=8)
    d.line([(0, 994), (tw, 994)], fill=DEEP, width=8)
    return finish_texture(icon, img)


def lid_texture(icon):
    tw, th = 1440, 1000
    img = Image.new("RGBA", (tw, th), WASH[:3] + (0,))
    d = ImageDraw.Draw(img)

    def X(deg):
        return (deg + 90) * tw / 180

    d.rectangle((0, 0, tw, 70), fill=DEEP)
    for k in range(-4, 5):
        pts = ruyi(X(k * 30), 84, 330, 112)
        d.polygon(pts, fill=MID)
        d.line(pts + [pts[0]], fill=DEEP, width=8)
    for x, y in ((X(-45), 500), (X(15), 500), (X(75), 500), (X(-15), 600), (X(45), 600)):
        blossom(d, x, y, 70)
    d.rectangle((0, 690, tw, 712), fill=DEEP)
    d.rectangle((0, 760, tw, 930), fill=DEEP)
    d.line([(0, 845), (tw, 845)], fill=WASH, width=8)
    return finish_texture(icon, img)


def knob_texture(icon):
    tw, th = 1440, 1000
    img = Image.new("RGBA", (tw, th), WASH[:3] + (0,))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, tw, 430), fill=DEEP)
    d.rectangle((0, 430, tw, 1000), fill=WASH)
    for k in range(-6, 7):
        x = (k * 20 + 90) * tw / 180
        d.line([(x, 430), (x, 1000)], fill=DEEP, width=16)
    return finish_texture(icon, img)


# ---------------------------------------------------------------- glass
def glass(icon, geo) -> None:
    """Forest glass: tints what is behind it (twice in the bowl: front and back wall), darker and
    greener where the wall is seen edge-on, a glow where light passes through, sharp highlights."""
    region = np.asarray(icon.image.crop(geo.box)).astype(float)
    a = region[..., 3:] / 255
    behind = region[..., :3] * a + BACKDROP * (1 - a)
    tint = np.array([0.38, 0.66, 0.32])
    add = np.array([22, 46, 12])
    col = behind * tint + add
    bowl = (geo.y0 < BOWL_END)[..., None]
    col = np.where(bowl, col * np.array([0.78, 0.92, 0.70]) + add * 0.35, col)
    n = geo.n
    fres = ((1 - np.clip(n[..., 2], 0, 1)) ** 2)[..., None]
    col = col * (1 - 0.6 * fres) + np.array([16, 44, 14]) * 0.6 * fres
    glow = np.exp(-((geo.u - 0.42) / 0.26) ** 2) * np.exp(-((geo.y0 - 470) / 75) ** 2)
    col += glow[..., None] * np.array([22, 44, 10])
    ndh = np.clip(n @ HALF, 0, 1)
    col += 255 * (1.5 * ndh ** 160 + 0.14 * ndh ** 18)[..., None]
    col *= (1 + 0.03 * geo.noise(icon))[..., None]
    paste(icon, geo, col)


def prunt(icon, x, y, rx, ry) -> None:
    """Raspberry prunt on the roemer stem: a glass knob with a glint."""
    box = (x - rx, y - ry, x + rx, y + ry)
    m = icon.mask("ellipse", box)
    icon.fill(m, "#8ed05a", "#1a4a10", radial=(x - rx * 0.45, y - ry * 0.5, max(rx, ry) * 1.7), noise=0.06,
              chroma=0.0)
    icon.shade(icon.intersect(m, icon.mask("ellipse", (x - rx * 0.3, y - ry * 0.1, x + rx * 1.3, y + ry * 1.3))),
               (8, 30, 6), 0.4, blur=3)
    # light gathered by the knob shows on its far side
    icon.shade(icon.intersect(m, icon.mask("ellipse", (x + rx * 0.05, y + ry * 0.2, x + rx * 0.75, y + ry * 0.8))),
               (170, 240, 110), 0.55, blur=3)
    icon.shade(icon.mask("ellipse", (x - rx * 0.6, y - ry * 0.66, x - rx * 0.05, y - ry * 0.18)), (246, 255, 230),
               0.9, blur=2)
    icon.overlay(lambda d: d.ellipse(box, outline=(14, 38, 10, 180), width=3))


# ---------------------------------------------------------------- the picture
def draw(icon) -> None:
    icon.grade = {"mute": 1.0, "gamma": 0.84, "light": 0.12, "rim": 0.2, "soften": 1.0}

    # -- ginger jar body
    ys = [JTOP + s * (JBOT - JTOP) for s in BODY_S]
    rs = [f * JW for f in BODY_F]
    body = Geo(JCX, ys, rs, smooth=4, spline=True)
    glaze(icon, body, wrap(body, jar_texture(icon), JTOP, JBOT))
    # a soft window reflection down the lit side, darker foot
    icon.shade(body.mask((np.abs(body.u + 0.47) < 0.05) & (body.y0 > 400) & (body.y0 < 780)), (255, 255, 252),
               0.42, blur=7)
    icon.shade(icon.mask("rectangle", (0, JBOT - 30, 1024, 1024)), (10, 14, 30), 0.28, blur=16)
    # the lid's flange shades the shoulder
    xs = np.arange(JCX - 150, JCX + 151, 4)
    f = 292 + TILT * np.sqrt(np.maximum(141 ** 2 - (xs - JCX) ** 2, 0))
    band = [(x + 16, y - 6) for x, y in zip(xs, f)] + [(x + 16, y + 34) for x, y in zip(xs[::-1], f[::-1])]
    icon.shade(icon.poly_mask(band), (10, 16, 44), 0.5, blur=12)

    # -- lid and knob
    lid = Geo(JCX, [p[0] for p in LID], [p[1] for p in LID], smooth=2, spline=True)
    glaze(icon, lid, wrap(lid, lid_texture(icon), LID[0][0], LID[-1][0]))
    icon.shade(icon.mask("ellipse", (JCX - 18, 148, JCX + 56, 184)), (10, 16, 44), 0.45, blur=8)
    knob = Geo(JCX, [p[0] for p in KNOB], [p[1] for p in KNOB], smooth=1, spline=True)
    glaze(icon, knob, wrap(knob, knob_texture(icon), KNOB[0][0], KNOB[-1][0]))

    # -- roemer
    gy = np.arange(GOBLET[0][0], GOBLET[-1][0] + 1, 1.0)
    gr = hermite([p[0] for p in GOBLET], [p[1] for p in GOBLET], gy)
    foot = gy >= 782
    gr[foot] += 4.5 * np.abs(np.sin(math.pi * (gy[foot] - 782) / 15))  # spun glass thread of the foot
    gob = Geo(GCX, gy, gr, smooth=2.5)
    # its shadow on the jar, falling to the right
    sh = Image.new("L", (1024, 1024), 0)
    sh.paste(gob.mask(), (48, 26))
    icon.shade(sh, (12, 30, 40), 0.4, blur=16)
    glass(icon, gob)
    # looking into the bowl: the inner back wall, lit on the right
    ell = (GCX - RIM_R, RIM_Y - RIM_R * TILT, GCX + RIM_R, RIM_Y + RIM_R * TILT)
    opening = ImageChops.subtract(icon.mask("ellipse", ell), gob.mask())
    icon.fill(opening, "#3f6a2e", "#a8d080", (ell[0], ell[2]), vertical=False, noise=0.06)
    icon.overlay(lambda d: d.arc(ell, 180, 360, fill=(226, 250, 206, 210), width=6))
    icon.overlay(lambda d: d.arc(ell, 10, 170, fill=(206, 238, 180, 190), width=7))
    # highlights: window reflections on the lit side, a reflected rim on the right
    u, y0 = gob.u, gob.y0
    icon.shade(gob.mask((np.abs(u + 0.62) < 0.06) & (y0 > 318) & (y0 < 515)), (252, 255, 244), 0.85, blur=3)
    icon.shade(gob.mask((np.abs(u + 0.36) < 0.03) & (y0 > 336) & (y0 < 465)), (250, 255, 240), 0.45, blur=2)
    icon.shade(gob.mask((u > 0.76) & (u < 0.87) & (y0 > 330) & (y0 < 545)), (206, 244, 186), 0.38, blur=3)
    icon.shade(gob.mask((np.abs(u + 0.52) < 0.08) & (y0 > 590) & (y0 < 770)), (240, 255, 230), 0.45, blur=3)
    # prunts on the stem, far ones first
    rstem = 53
    for th, yy in sorted(((-62, 632), (4, 632), (66, 632), (-30, 704), (34, 704)), key=lambda p: -abs(p[0])):
        a = math.radians(th)
        x = GCX + (rstem + 4) * math.sin(a)
        y = yy + TILT * rstem * math.cos(a)
        prunt(icon, x, y, 20 * (0.5 + 0.5 * math.cos(a)), 21)
