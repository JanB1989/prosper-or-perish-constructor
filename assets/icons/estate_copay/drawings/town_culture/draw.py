"""Theatre and Academy (town_culture): comedy and tragedy masks tied with a silk ribbon.

Modifier icon for "Theatre and Academy Cost, Paid by the Burghers" (theatres, opera houses, art schools,
academies, observatories, museums). Vanilla draws its culture modifiers with a gilded comedy mask and a
teal tragedy mask; this pair is told apart by its materials: a gessoed ivory comedy mask and a crimson
lacquer tragedy mask with gold-leaf brows, tied together at the temples by a blue silk bow.

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/town_culture/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SEED = 11

DARK_HOLE = ("#2a1a14", "#0b0604")


# ---------------------------------------------------------------- small helpers
def minus(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.subtract(a, b)


def shift(m: Image.Image, dx: float, dy: float) -> Image.Image:
    return ImageChops.offset(m, int(round(dx)), int(round(dy)))


def tint(ic, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch kept inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def ell(cx: float, cy: float, rx: float, ry: float, n: int = 40) -> list:
    return [(cx + math.cos(a) * rx, cy + math.sin(a) * ry) for a in np.linspace(0, 2 * math.pi, n, endpoint=False)]


def bez(p0, p1, p2, n: int = 24) -> list:
    """Quadratic Bezier from p0 to p2 pulled towards p1."""
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in np.linspace(0, 1, n)]


def cubic(p0, p1, p2, p3, n: int = 40) -> list:
    out = []
    for t in np.linspace(0, 1, n):
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


# ---------------------------------------------------------------- the mask
class Face:
    """One theatre mask: local coordinates in units of the half-width W, y down, turned by ``deg``."""

    def __init__(self, ic, cx: float, cy: float, W: float, deg: float, xs: float = 0.86):
        self.ic, self.cx, self.cy, self.W, self.deg, self.xs = ic, cx, cy, W, deg, xs

    def T(self, pts) -> list:
        return self.ic.rotate([(x * self.W * self.xs, y * self.W) for x, y in pts], (self.cx, self.cy), self.deg)

    def m(self, pts) -> Image.Image:
        return self.ic.poly_mask(self.T(pts))

    @staticmethod
    def outline_local(sx: float = 1.0, sy: float = 1.0, n: int = 120) -> list:
        """Egg-shaped face: broad round brow, full cheeks, tapering to a rounded chin."""
        out = []
        for a in np.linspace(0, 2 * math.pi, n, endpoint=False):
            s, c = math.sin(a), math.cos(a)
            if s > 0:
                x = c * (1 - 0.30 * s ** 2)
                y = s * 1.20
            else:
                x = c * (1 + 0.03 * s)
                y = s * 0.92
            out.append((x * sx, y * sy))
        return out

    def body(self, light, mid, dark, rimlight=(255, 226, 196)):
        ic, W = self.ic, self.W
        shape = self.m(self.outline_local())
        self.shape = shape
        lx, ly = self.T([(-0.5, -0.6)])[0]
        ic.fill(shape, light, mid, radial=(lx, ly, W * 2.15), noise=0.035, chroma=0.04)
        # the shell turns away at both sides (a curved face, not a plate)
        sides = minus(shape, self.m(self.outline_local(0.72, 0.9)))
        tint(ic, sides, shape, dark, 0.30, 34)
        # core shadow: the lower-right crescent of the dome
        core = minus(shape, shift(shape, -0.30 * W, -0.20 * W))
        tint(ic, core, shape, dark, 0.55, 30)
        # reflected light just inside the shadowed edge
        refl = minus(shape, shift(shape, -0.06 * W, -0.05 * W))
        tint(ic, refl, shape, rimlight, 0.16, 5)
        # broad forehead highlight
        tint(ic, self.m(ell(-0.30, -0.55, 0.40, 0.20)), shape, (255, 252, 240), 0.38, 24)
        return shape

    def gold(self, m: Image.Image) -> None:
        """Gold leaf: lit towards the upper left, dark towards the lower right."""
        lx, ly = self.T([(-0.6, -0.7)])[0]
        self.ic.fill(m, "#f5d775", "#7a5210", radial=(lx, ly, self.W * 2.2), noise=0.2, chroma=0.04)

    def ridge(self, upper: list, lower: list, color=None, lit=(255, 250, 235), dark=(40, 20, 10)) -> Image.Image:
        """A raised band (brow): fill (gold if no colour), lit top edge, shadow cast below it."""
        ic, W = self.ic, self.W
        band = self.m(upper + lower)
        tint(ic, shift(band, 0.04 * W, 0.06 * W), self.shape, dark, 0.45, 8)
        if color is None:
            self.gold(band)
        else:
            ys = [p[1] for p in self.T(upper + lower)]
            ic.fill(band, color[0], color[1], (min(ys), max(ys)), noise=0.08)
        tint(ic, minus(band, shift(band, 0.02 * W, 0.035 * W)), band, lit, 0.55, 2)
        return band

    def hole(self, pts, lip=None, lip_scale=(1.1, 1.35), lip_c=("#c23a2e", "#5a1210"), lip_gold=False):
        """Dark opening cut through the shell, optionally rimmed by painted lips; returns the hole mask."""
        ic, W = self.ic, self.W
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        if lip is not None:
            big = [(cx + (x - cx) * lip_scale[0], cy + (y - cy) * lip_scale[1]) for x, y in pts]
            lm = self.m(big)
            tint(ic, shift(lm, 0.03 * W, 0.05 * W), self.shape, (30, 10, 6), 0.4, 6)
            if lip_gold:
                self.gold(lm)
            else:
                lx, ly = self.T([(cx - 0.3, cy - 0.25)])[0]
                ic.fill(lm, lip_c[0], lip_c[1], radial=(lx, ly, W * 0.95), noise=0.1)
            # the lower lip catches light on its upper-left
            tint(ic, minus(lm, shift(lm, -0.02 * W, -0.04 * W)), lm, (255, 235, 220), 0.0)
        hm = self.m(pts)
        ys = [p[1] for p in self.T(pts)]
        ic.fill(hm, DARK_HOLE[0], DARK_HOLE[1], (min(ys), max(ys)), noise=0.08)
        # the cut edge of the shell catches the light on the lower right inside the hole
        edge = minus(hm, shift(hm, -0.035 * W, -0.05 * W))
        tint(ic, edge, hm, (230, 196, 160), 0.6, 2)
        # a soft dark ring where the shell bends in towards the opening
        ring = minus(hm.filter(ImageFilter.MaxFilter(11)), hm)
        tint(ic, ring, self.shape, (24, 10, 4), 0.45, 4)
        return hm


def comedy(ic, f: Face) -> None:
    W = f.W
    shape = f.body("#f3e2bf", "#c2a070", (88, 52, 28))
    # eye sockets
    for sx in (-1, 1):
        tint(ic, f.m(ell(0.40 * sx, -0.20, 0.30, 0.19)), shape, (96, 58, 34), 0.40, 16)
    # round cheeks pushed up by the grin: a rosy ball, lit on its upper left, shadowed under it
    for sx in (-1, 1):
        cx, cy = 0.50 * sx, 0.18
        tint(ic, f.m(ell(cx + 0.04, cy + 0.16, 0.26, 0.14)), shape, (96, 56, 34), 0.35, 16)
        tint(ic, f.m(ell(cx, cy, 0.25, 0.19)), shape, (212, 96, 82), 0.32, 18)
        tint(ic, f.m(ell(cx - 0.08, cy - 0.07, 0.12, 0.07)), shape, (255, 250, 238), 0.55, 9)
    # brows: high gold arches
    for sx in (-1, 1):
        up = bez((0.13 * sx, -0.40), (0.40 * sx, -0.74), (0.72 * sx, -0.36), 20)
        lo = bez((0.72 * sx, -0.36), (0.42 * sx, -0.60), (0.13 * sx, -0.40), 20)
        f.ridge(up, lo)
    # nose: lit left flank, shadowed right flank, cast shadow under the tip
    tint(ic, f.m([(0.0, -0.34), (0.06, -0.34), (0.15, 0.12), (0.11, 0.24), (0.0, 0.26)]), shape, (78, 46, 26), 0.5, 6)
    tint(ic, f.m([(-0.06, -0.34), (0.0, -0.34), (0.0, 0.20), (-0.13, 0.15)]), shape, (255, 252, 240), 0.5, 4)
    tint(ic, f.m(ell(0.07, 0.31, 0.17, 0.055)), shape, (78, 42, 22), 0.55, 6)
    # eyes: upturned crescents
    for sx in (-1, 1):
        cx = 0.40 * sx
        top = bez((cx - 0.25, -0.12), (cx, -0.44), (cx + 0.25, -0.12), 18)
        bot = bez((cx + 0.25, -0.12), (cx, -0.23), (cx - 0.25, -0.12), 18)
        f.hole(top + bot)
    # the grin: a wide open crescent with red lips
    outer = bez((-0.58, 0.40), (0.0, 1.10), (0.58, 0.40), 30)
    inner = bez((0.58, 0.40), (0.0, 0.64), (-0.58, 0.40), 30)
    f.hole(outer + inner, lip=True, lip_scale=(1.08, 1.32))
    # chin ball and a stronger light on the lit half of the brow and cheek
    tint(ic, f.m(ell(-0.04, 0.98, 0.18, 0.09)), shape, (255, 250, 238), 0.35, 10)
    tint(ic, f.m(ell(-0.42, -0.50, 0.30, 0.16)), shape, (255, 253, 245), 0.45, 18)
    tint(ic, f.m(ell(-0.70, 0.30, 0.16, 0.40)), shape, (255, 248, 232), 0.22, 20)
    # laugh folds from the nose wings round the corners of the grin
    for sx in (-1, 1):
        fold = bez((0.17 * sx, 0.16), (0.52 * sx, 0.18), (0.70 * sx, 0.50), 16)
        back = bez((0.66 * sx, 0.50), (0.48 * sx, 0.25), (0.17 * sx, 0.22), 16)
        tint(ic, f.m(fold + back), shape, (92, 52, 30), 0.35, 7)
    # satin sheen of the gesso
    tint(ic, f.m(ell(-0.40, -0.58, 0.12, 0.05)), shape, (255, 255, 250), 0.45, 6)


def tragedy(ic, f: Face) -> None:
    W = f.W
    shape = f.body("#e2553f", "#9a1d1b", (48, 4, 8), rimlight=(255, 150, 120))
    # grief furrows on the brow
    for y in (-0.70, -0.60):
        band = f.m(bez((-0.20, y + 0.03), (0.0, y - 0.06), (0.20, y + 0.03), 14)
                   + bez((0.20, y + 0.055), (0.0, y - 0.035), (-0.20, y + 0.055), 14))
        tint(ic, band, shape, (60, 6, 10), 0.45, 3)
    # sunken cheeks under the cheekbones
    for sx in (-1, 1):
        tint(ic, f.m(ell(0.42 * sx, 0.44, 0.22, 0.28)), shape, (50, 4, 8), 0.42, 20)
        tint(ic, f.m(ell(0.52 * sx - 0.08, 0.08, 0.20, 0.08)), shape, (255, 196, 170), 0.32, 12)
    # eye sockets
    for sx in (-1, 1):
        tint(ic, f.m(ell(0.40 * sx, -0.16, 0.30, 0.22)), shape, (46, 4, 8), 0.45, 16)
    # brows: gold, raised at the inner ends
    for sx in (-1, 1):
        up = bez((0.10 * sx, -0.58), (0.36 * sx, -0.58), (0.70 * sx, -0.27), 20)
        lo = bez((0.70 * sx, -0.27), (0.38 * sx, -0.46), (0.12 * sx, -0.45), 20)
        f.ridge(up, lo)
    # nose
    tint(ic, f.m([(0.0, -0.32), (0.06, -0.32), (0.15, 0.14), (0.11, 0.25), (0.0, 0.27)]), shape, (46, 4, 8), 0.55, 6)
    tint(ic, f.m([(-0.06, -0.32), (0.0, -0.32), (0.0, 0.2), (-0.13, 0.16)]), shape, (255, 200, 180), 0.4, 4)
    tint(ic, f.m(ell(0.07, 0.32, 0.16, 0.05)), shape, (46, 4, 8), 0.55, 6)
    # eyes: drooping towards the outer corners
    for sx in (-1, 1):
        a, b = (0.13 * sx, -0.24), (0.68 * sx, -0.02)
        top = bez(a, (0.40 * sx, -0.32), b, 18)
        bot = bez(b, (0.36 * sx, 0.07), a, 18)
        f.hole(top + bot)
    # the frown: open, corners pulled down
    outer = bez((-0.50, 0.90), (0.0, 0.20), (0.50, 0.90), 30)
    inner = bez((0.50, 0.90), (0.0, 0.56), (-0.50, 0.90), 30)
    f.hole(outer + inner, lip=True, lip_scale=(1.06, 1.22), lip_gold=True)
    # lacquer glints on the brow and the cheekbone
    tint(ic, f.m(ell(-0.36, -0.66, 0.13, 0.05)), shape, (255, 236, 226), 0.65, 5)
    tint(ic, f.m(ell(-0.60, 0.10, 0.07, 0.04)), shape, (255, 226, 214), 0.45, 4)


# ---------------------------------------------------------------- ribbon
def ribbon(ic, path, width: float, colors=("#5b80d8", "#1b2a66"), phase0: float = 0.0, turns: float = 1.0,
           min_w: float = 0.3) -> Image.Image:
    """Silk ribbon along ``path``: the strip narrows where it twists and its tone follows the turn."""
    pts = np.array(path, float)
    n = len(pts)
    d = np.gradient(pts, axis=0)
    d /= np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-6)[:, None]
    nrm = np.stack([-d[:, 1], d[:, 0]], 1)
    face = np.cos(phase0 + np.linspace(0, turns * math.pi, n))
    hw = width / 2 * (min_w + (1 - min_w) * np.abs(face))
    s1 = pts + nrm * hw[:, None]
    s2 = pts - nrm * hw[:, None]
    full = ic.poly_mask([tuple(p) for p in s1] + [tuple(p) for p in s2[::-1]])
    ys = pts[:, 1]
    ic.fill(full, colors[0], colors[1], (ys.min() - width, ys.max() + width), noise=0.08, chroma=0.05)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    for i in range(n - 1):
        q = [tuple(s1[i]), tuple(s1[i + 1]), tuple(s2[i + 1]), tuple(s2[i])]
        f = face[i]
        if f > 0:   # the front of the silk, brighter where it faces the upper-left light
            lit = f * (0.5 + 0.5 * max(0.0, -nrm[i, 0] - nrm[i, 1]) / 1.4)
            dr.polygon(q, fill=(230, 240, 255, int(min(1, lit) * 110)))
        else:       # the back of the silk where the strip has turned over
            dr.polygon(q, fill=(4, 6, 26, int(min(1, -f) * 160)))
    clipm = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clipm.paste(lay, (0, 0), full)
    ic.image.alpha_composite(clipm)
    sheen = Image.new("L", (ic.size, ic.size), 0)
    sd = ImageDraw.Draw(sheen)
    for i in range(n - 1):
        if face[i] > 0.7:
            sd.line([tuple(pts[i] - nrm[i] * hw[i] * 0.25), tuple(pts[i + 1] - nrm[i + 1] * hw[i + 1] * 0.25)],
                    fill=255, width=int(max(3, width * 0.18)))
    tint(ic, sheen, full, (240, 246, 255), 0.5, 4)
    for side in (s1, s2):
        ic.overlay(lambda dd, side=side: dd.line([tuple(p) for p in side], fill=(8, 12, 36, 160), width=4))
    return full


def tail_end(ic, p, d_deg: float, width: float, colors=("#4a6cc4", "#18255c")) -> None:
    """Swallow-tail cut at the end of a ribbon tail, pointing along ``d_deg``."""
    local = [(-4, -width / 2), (width * 0.55, -width / 2), (width * 0.18, 0), (width * 0.55, width / 2), (-4, width / 2)]
    pts = ic.rotate(local, p, d_deg)
    ys = [q[1] for q in pts]
    ic.fill(ic.poly_mask(pts), colors[0], colors[1], (min(ys), max(ys)), noise=0.08)
    ic.overlay(lambda dd: dd.line(pts, fill=(8, 12, 36, 160), width=4))


# ---------------------------------------------------------------- composition
def loop_inside(ic, path, color=("#22336e", "#0c1434")) -> None:
    """The inside of a bow loop: the back of the silk seen through the loop, dark and shadowed."""
    pts = [tuple(p) for p in path]
    ys = [p[1] for p in pts]
    ic.fill(ic.poly_mask(pts), color[0], color[1], (min(ys), max(ys)), noise=0.08)


def draw(icon) -> None:
    icon.grade = {"mute": 1.0, "gamma": 0.84, "light": 0.14, "rim": 0.22, "soften": 1.0}
    trag = Face(icon, 700, 392, 236, 18)
    com = Face(icon, 392, 520, 258, -11)

    # knot where the two temples meet
    kx, ky = np.mean([com.T([(0.80, -0.60)])[0], trag.T([(-0.86, -0.52)])[0]], axis=0)

    # ribbon tails behind both masks
    tail_l = cubic((kx - 10, ky + 10), (kx - 170, ky + 20), (165, 470), (190, 760), 50)
    ribbon(icon, tail_l, 70, phase0=0.25, turns=1.7)
    (ax, ay), (bx, by) = tail_l[-3], tail_l[-1]
    tail_end(icon, tail_l[-1], math.degrees(math.atan2(by - ay, bx - ax)), 66)
    tail_r = cubic((kx + 10, ky + 10), (kx + 240, ky - 30), (935, 360), (915, 640), 50)
    ribbon(icon, tail_r, 66, phase0=0.9, turns=1.6)

    tragedy(icon, trag)
    icon.outline(trag.T(trag.outline_local()), 5, (40, 8, 6, 170))
    # the comedy mask casts a soft shadow onto the tragedy mask
    cshape = com.m(com.outline_local())
    tint(icon, shift(cshape, 40, 30), trag.shape, (26, 0, 4), 0.6, 20)
    comedy(icon, com)
    icon.outline(com.T(com.outline_local()), 6, (40, 18, 10, 220))

    # bow: two loops and the knot on top
    loop_l = cubic((kx, ky), (kx - 260, ky + 50), (kx - 250, ky - 260), (kx - 10, ky - 14), 44)
    loop_r = cubic((kx, ky), (kx + 50, ky - 290), (kx + 330, ky - 170), (kx + 14, ky - 10), 44)
    # the bow shades the brows below it
    bow = icon.poly_mask(loop_l + loop_r[::-1])
    tint(icon, shift(bow, 30, 46), None, (20, 6, 4), 0.35, 22)
    loop_inside(icon, loop_l)
    loop_inside(icon, loop_r)
    ribbon(icon, loop_l, 84, phase0=0.15, turns=1.0, min_w=0.5)
    ribbon(icon, loop_r, 84, phase0=0.15, turns=1.0, min_w=0.5)
    kn = icon.rotate(ell(0, 0, 38, 46, 32), (kx, ky - 8), 22)
    knot = icon.poly_mask(kn)
    icon.fill(knot, "#6a8ee0", "#1a2860", radial=(kx - 26, ky - 44, 96), noise=0.08)
    for dx in (-14, 12):   # folds where the silk is gathered
        fold = icon.rotate([(dx - 3, -40), (dx + 3, -40), (dx + 4, 40), (dx - 4, 40)], (kx, ky - 8), 22)
        tint(icon, icon.poly_mask(fold), knot, (6, 8, 30), 0.30, 4)
    tint(icon, icon.poly_mask(icon.rotate(ell(-14, -18, 12, 18), (kx, ky - 8), 22)), knot, (236, 244, 255), 0.5, 5)
    icon.overlay(lambda dd: dd.line(kn + [kn[0]], fill=(8, 12, 36, 190), width=5))
