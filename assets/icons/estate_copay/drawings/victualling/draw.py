"""Victualling (group key victualling): ship's stores lashed on a loading pallet.

"Victualling Cost, Paid by the <Estate>" covers the Purveyor's Store and the Victualling Yard, which
pack grain, salt fish and salt beef into victuals, the food traded between provinces. The icon
shows the packed goods ready to go aboard: a big coopered provision cask, a sealed crate behind it
and a striped biscuit sack on the crate, roped down on a timber loading pallet. Distinct from Kitchen
and Store (cooking pot), Carrier (cart) and Harbour Works (anchor).

Helpers ``union``, ``tint``, ``paste_clipped``, ``timber``, ``cask``, ``sack`` are adapted from the
mod's victualling_yard building drawing; ``bez``, ``resample``, ``pallet``, ``crate_front``, ``rope``
(twisted, with lay ticks) and ``knot`` are new.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon

SEED = 11

DECK = 772       # where the goods stand on the pallet deck
IRON = (46, 42, 40)


# ---------------------------------------------------------------- helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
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


def bez(p0, p1, p2, n: int = 24):
    """Quadratic Bezier points."""
    out = []
    for t in np.linspace(0, 1, n):
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        out.append((x, y))
    return out


def resample(pts, step: float):
    """Points every ``step`` px along a polyline, with the local direction."""
    pts = np.array(pts, float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    ends = np.cumsum(seg)
    out = []
    for d in np.arange(step / 2, ends[-1], step):
        i = min(int(np.searchsorted(ends, d)), len(seg) - 1)
        t = (d - (ends[i] - seg[i])) / max(seg[i], 1e-6)
        p = pts[i] + (pts[i + 1] - pts[i]) * t
        v = (pts[i + 1] - pts[i]) / max(seg[i], 1e-6)
        out.append((p, v))
    return out


def timber(ic: Icon, p0, p1, width: float, c1="#86603e", c2="#4e3522") -> None:
    """Squared batten: lit upper half, darker lower half, a soft lit edge."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    if ny < 0 or (ny == 0 and nx < 0):
        nx, ny = -nx, -ny
    h = width / 2
    pts = [(x0 - nx * h, y0 - ny * h), (x1 - nx * h, y1 - ny * h), (x1 + nx * h, y1 + ny * h), (x0 + nx * h, y0 + ny * h)]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(y0, y1) - h, max(y0, y1) + h), noise=0.2)
    lower = [(x0, y0), (x1, y1), pts[2], pts[3]]
    ic.shade(ic.intersect(ic.poly_mask(lower), m), (20, 12, 6), 0.34)
    ic.line([(x0 - nx * h * 0.55, y0 - ny * h * 0.55), (x1 - nx * h * 0.55, y1 - ny * h * 0.55)], 4, (255, 228, 186, 90))
    ic.outline(pts, 4, (40, 26, 16, 180))


def rope(ic: Icon, pts, width: int = 16, color=(196, 156, 92)) -> None:
    """Twisted hemp rope: dark rim, lit core, a highlight on the upper side and diagonal lay ticks."""
    pts = [tuple(p) for p in pts]
    ic.line(pts, width + 8, (52, 36, 20, 235))
    ic.line(pts, width, color)
    dark = tuple(int(v * 0.6) for v in color)
    ic.line([(x + 1, y + width * 0.25) for x, y in pts], max(3, width // 3), dark + (170,))
    ic.line([(x - 1, y - width * 0.22) for x, y in pts], max(3, width // 4), (255, 236, 190, 150))

    def ticks(d: ImageDraw.ImageDraw) -> None:
        for p, v in resample(pts, width * 0.85):
            n = np.array([-v[1], v[0]])
            a = p + n * width * 0.5 - v * width * 0.25
            b = p - n * width * 0.5 + v * width * 0.25
            d.line([tuple(a), tuple(b)], fill=(70, 48, 24, 190), width=3)

    ic.overlay(ticks)


def cask(ic: Icon, x0, y0, x1, y1, wood=("#c27c40", "#5a3014"), hoops=(0.12, 0.3, 0.7, 0.88),
         hoop_w: int = 20) -> Image.Image:
    """Standing coopered cask: bulged staves shaded as a cylinder, iron hoops curving with the raised
    camera, lit head on top. Returns the body mask."""
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    bul = w * 0.09
    lip = w * 0.11  # half-height of the head ellipse
    ts = np.linspace(0, 1, 40)
    left = [(x0 - bul * math.sin(math.pi * t), y0 + h * t) for t in ts]
    right = [(x1 + bul * math.sin(math.pi * t), y0 + h * t) for t in ts[::-1]]
    bottom = [(cx + math.cos(a) * w / 2, y1 + math.sin(a) * lip) for a in np.linspace(0, math.pi, 20)]
    pts = left + [(x0, y1)] + bottom[::-1] + [(x1, y1)] + right
    m = ic.poly_mask(pts)
    ic.fill(m, wood[0], wood[1], radial=(x0 + w * 0.28, y0 + h * 0.3, w * 1.1), noise=0.16, chroma=0.12)
    # per-stave tone: staves are separate boards
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    fs = np.linspace(0, 1, 9)
    for a, b in zip(fs, fs[1:]):
        t = ic.random.uniform(-1, 1)
        xa, xb = x0 + w * a, x0 + w * b
        ba, bb = (xa - cx) / (w / 2) * bul * 1.05, (xb - cx) / (w / 2) * bul * 1.05
        poly = [(xa, y0), (xb, y0), (xb + bb, y0 + h / 2), (xb, y1 + lip), (xa, y1 + lip), (xa + ba, y0 + h / 2)]
        d.polygon(poly, fill=(255, 226, 180, int(t * 34)) if t > 0 else (30, 14, 4, int(-t * 46)))
    paste_clipped(ic, lay, m)
    # cylinder light: a broad highlight left of centre, core shadow on the right
    tint(ic, ic.mask("rectangle", (x0 + w * 0.6, y0 - 20, x1 + bul + 20, y1 + lip + 20)), m, (14, 6, 2), 0.42, 26)
    tint(ic, ic.mask("rectangle", (x0 + w * 0.86, y0 - 20, x1 + bul + 20, y1 + lip + 20)), m, (14, 6, 2), 0.25, 10)
    tint(ic, ic.mask("rectangle", (x0 + w * 0.14, y0 + h * 0.06, x0 + w * 0.34, y1 - h * 0.04)), m, (255, 232, 190),
         0.2, 18)
    tint(ic, ic.mask("rectangle", (x0 + w * 0.2, y0 + h * 0.08, x0 + w * 0.27, y1 - h * 0.08)), m, (255, 244, 220),
         0.3, 7)  # sheen on the oiled staves
    tint(ic, ic.mask("rectangle", (x0 - bul, y0, x0 + w * 0.05, y1 + lip)), m, (255, 220, 170), 0.10, 8)  # rim light

    def staves(dd: ImageDraw.ImageDraw) -> None:
        for f in fs[1:-1]:
            x = x0 + w * f
            bend = (x - cx) / (w / 2) * bul
            dd.line([(x, y0 + 4), (x + bend, y0 + h / 2), (x, y1 + lip * 0.8)], fill=(44, 22, 8, 80), width=3,
                    joint="curve")

    ic.overlay(staves, m)
    with ic.clipped(m.filter(ImageFilter.MaxFilter(5))):
        for f in hoops:
            y = y0 + h * f
            b = bul * math.sin(math.pi * f)
            arc = [(cx + math.cos(a) * (w / 2 + b + 6), y + math.sin(a) * lip * 0.95) for a in np.linspace(0, math.pi, 24)]
            ic.line(arc, hoop_w + 6, (30, 22, 16, 230))
            ic.line(arc, hoop_w, (74, 66, 62))
            ic.line([(px, py - hoop_w * 0.28) for px, py in arc[11:23]], max(3, hoop_w // 4), (206, 198, 186, 200))
            ic.line([(px, py + hoop_w * 0.3) for px, py in arc[:10]], max(3, hoop_w // 4), (18, 14, 12, 170))
            for k in (5, 15):  # rivets
                px, py = arc[k]
                ic.draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=(36, 30, 28, 255))
    # head: lit stave ends (the chime) round a recessed head shaded by the far rim
    head = (x0 - 2, y0 - lip, x1 + 2, y0 + lip)
    hm = ic.mask("ellipse", head)
    ic.fill(hm, "#e8b47a", "#9a6436", radial=(x0 + w * 0.25, y0 - lip, w * 1.0), noise=0.14)
    inner = (x0 + 16, y0 - lip + 12, x1 - 16, y0 + lip - 6)
    im = ic.mask("ellipse", inner)
    ic.fill(im, "#c48a52", "#7c5030", radial=(x0 + w * 0.35, y0, w * 0.9), noise=0.16)
    ic.overlay(lambda dd: [dd.line([(cx + dx, y0 - lip), (cx + dx, y0 + lip)], fill=(70, 40, 18, 120), width=3)
                           for dx in (-w * 0.22, -w * 0.07, w * 0.08, w * 0.23)], im)
    down = ic.mask("ellipse", (x0 + 16, y0 - lip + 12 + lip * 0.45, x1 - 16, y0 + lip - 6 + lip * 0.45))
    tint(ic, ImageChops.subtract(im, down), im, (24, 10, 2), 0.5, 6)  # the far chime shades the head's back edge
    tint(ic, ic.mask("rectangle", (cx + w * 0.15, y0 - lip, x1 + 10, y0 + lip + 10)), im, (24, 10, 2), 0.25, 14)
    # bung and a branded broad arrow
    ic.draw.ellipse((cx + w * 0.1, y0 + lip * 0.1, cx + w * 0.2, y0 + lip * 0.5), fill=(52, 30, 14, 255))
    ic.line([(cx - w * 0.16, y0 + lip * 0.45), (cx - w * 0.1, y0 - lip * 0.3), (cx - w * 0.04, y0 + lip * 0.45)], 6,
            (60, 30, 12, 170))
    ic.line([(cx - w * 0.1, y0 - lip * 0.3), (cx - w * 0.1, y0 + lip * 0.55)], 6, (60, 30, 12, 170))
    ic.overlay(lambda dd: dd.arc(head, 160, 300, fill=(255, 238, 205, 170), width=6))
    ic.overlay(lambda dd: dd.ellipse(inner, outline=(60, 34, 14, 170), width=4))
    ic.outline(pts, 4, (40, 24, 12, 180))
    return m


def sack(ic: Icon, cx, base, w, h, c=("#f4e6c2", "#96784c"), lean: float = 0,
         stripe=("#3c6ab4", "#1a2f62")) -> Image.Image:
    """Filled biscuit sack: slumped round body lit from the upper left, painted stripe, gathered neck."""
    pts = []
    for a in np.linspace(0, 2 * math.pi, 56, endpoint=False):
        s, co = math.sin(a), math.cos(a)
        rx = w / 2 * (1 + 0.08 * math.sin(3 * a + 1))
        ry = h * 0.42
        y = base - h * 0.42 + s * ry
        if s > 0.55:
            y = min(y, base)
        pts.append((cx + co * rx + lean * (base - y) * 0.3, y))
    body = ic.poly_mask(pts)
    ic.fill(body, c[0], c[1], radial=(cx - w * 0.28, base - h * 0.78, w * 1.05), noise=0.12, chroma=0.04)
    # painted stripes down the front, bending with the round body
    if stripe:
        for off in (-0.13, 0.03):
            sp = []
            for t in np.linspace(0, 1, 16):
                y = base - h * 0.86 + h * 0.86 * t
                bulge = math.sin(math.pi * t) * w * 0.05
                sp.append((cx + w * off - bulge * 0.4 + lean * (base - y) * 0.3, y))
            sw = w * 0.07
            band = [(x - sw / 2, y) for x, y in sp] + [(x + sw / 2, y) for x, y in sp[::-1]]
            bm = ic.intersect(ic.poly_mask(band), body)
            ic.fill(bm, stripe[0], stripe[1], radial=(cx - w * 0.3, base - h * 0.8, w * 1.1), noise=0.12)
    # folds and the shadow side
    tint(ic, ic.mask("ellipse", (cx - w * 0.02, base - h * 0.62, cx + w * 0.85, base + 14)), body, (24, 14, 6), 0.34, 16)
    tint(ic, ic.mask("ellipse", (cx - w * 0.42, base - h * 0.86, cx - w * 0.05, base - h * 0.5)), body, (255, 248, 230),
         0.22, 14)
    for f, g in ((-0.3, -0.42), (0.22, 0.34), (0.05, 0.1)):
        ic.line(bez((cx + w * f, base - h * 0.8), (cx + w * (f + g) * 0.6, base - h * 0.5), (cx + w * g, base - h * 0.16)),
                4, (80, 64, 40, 100))
    nx = cx + lean * h * 0.3
    # gathered neck flaring into a soft ruffled crown of cloth
    crown = []
    for t in np.linspace(0, 1, 30):
        x = nx - w * 0.2 + w * 0.4 * t
        y = base - h * 1.1 - h * 0.05 * math.sin(math.pi * t) - h * 0.045 * abs(math.sin(3 * math.pi * t))
        crown.append((x, y))
    neck = [(nx - w * 0.13, base - h * 0.78), (nx - w * 0.09, base - h * 0.95)] + crown + \
           [(nx + w * 0.1, base - h * 0.95), (nx + w * 0.14, base - h * 0.78)]
    nm = ic.poly_mask(neck)
    ic.fill(nm, c[0], c[1], radial=(nx - w * 0.14, base - h * 1.14, w * 0.5), noise=0.12, chroma=0.04)
    tint(ic, ic.mask("rectangle", (nx + w * 0.03, base - h * 1.3, nx + w * 0.3, base - h * 0.7)), nm, (24, 14, 6), 0.3, 8)
    for f in (-0.1, 0.0, 0.09):  # gathers
        ic.line([(nx + w * f * 1.6, base - h * 1.1), (nx + w * f * 0.6, base - h * 0.94)], 3, (70, 54, 34, 130))
    ic.outline(neck, 4, (60, 46, 30, 170))
    rope(ic, [(nx - w * 0.15, base - h * 0.94), (nx, base - h * 0.91), (nx + w * 0.15, base - h * 0.93)], 10)
    ic.outline(pts, 4, (56, 42, 26, 170))
    return body


def crate_front(ic: Icon, x0, y0, x1, y1, top: float = 44) -> Image.Image:
    """Sealed provision crate: lit lid seen from above, boarded front framed by battens with a
    diagonal brace. Returns the front mask."""
    lid = [(x0 + 10, y0 - top), (x1 - 4, y0 - top), (x1, y0), (x0, y0)]
    lm = ic.poly_mask(lid)
    ic.fill(lm, "#e4c088", "#a6804e", (y0 - top, y0), noise=0.18)
    ic.overlay(lambda d: [d.line([(x0 + 6, y0 - top * f), (x1 - 2, y0 - top * f)], fill=(90, 60, 30, 120), width=3)
                          for f in (0.34, 0.68)], lm)
    front = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    m = ic.poly_mask(front)
    ic.fill(m, "#b47c46", "#5a3618", (y0, y1), noise=0.2, chroma=0.1)
    # boards: per-board tone and joints
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ys = np.linspace(y0, y1, 6)
    for a, b in zip(ys, ys[1:]):
        t = ic.random.uniform(-1, 1)
        d.rectangle((x0, a, x1, b), fill=(255, 230, 190, int(t * 30)) if t > 0 else (30, 16, 6, int(-t * 44)))
        d.line([(x0, b), (x1, b + ic.random.uniform(-2, 2))], fill=(50, 30, 14, 150), width=4)
        d.line([(x0, b + 4), (x1, b + 4)], fill=(255, 236, 200, 50), width=2)
        for _ in range(3):
            gx = ic.random.uniform(x0, x1)
            d.line([(gx, a + ic.random.uniform(6, 14)), (gx + ic.random.uniform(40, 120), a + ic.random.uniform(10, 26))],
                   fill=(70, 44, 20, 50), width=2)
    paste_clipped(ic, lay, m)
    bw = 30
    timber(ic, (x0 + bw, y1 - bw * 0.6), (x1 - bw, y0 + bw * 0.6), 26, "#cc9a62", "#6c4620")
    for y in (y0 + bw / 2, y1 - bw / 2):
        timber(ic, (x0, y), (x1, y), bw, "#d4a46c", "#74502a")
    for x in (x0 + bw / 2, x1 - bw / 2):
        timber(ic, (x, y0), (x, y1), bw, "#d4a46c", "#74502a")
    for x, y in ((x0 + bw / 2, y0 + bw / 2), (x1 - bw / 2, y0 + bw / 2), (x0 + bw / 2, y1 - bw / 2),
                 (x1 - bw / 2, y1 - bw / 2)):
        ic.draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(40, 34, 30, 255))
    tint(ic, ic.mask("rectangle", (x1 - (x1 - x0) * 0.22, y0, x1 + 20, y1)), m, (0, 0, 0), 0.22, 16)
    ic.outline(lid, 4, (40, 26, 16, 180))
    ic.outline(front, 4, (40, 26, 16, 180))
    return m


def pallet(ic: Icon, x0, x1, y_back, y_front, y_bot) -> Image.Image:
    """Loading pallet: deck boards seen from above, a front board, three blocks and a bottom board,
    with dark slots between the blocks. Returns the deck mask."""
    inset = 18
    deck = [(x0 + inset, y_back), (x1 - inset, y_back), (x1, y_front), (x0, y_front)]
    dm = ic.poly_mask(deck)
    ic.fill(dm, "#a88660", "#7a5a3a", (y_back, y_front), noise=0.2)
    ic.overlay(lambda d: d.line([(x0 + 8, (y_back + y_front) / 2), (x1 - 8, (y_back + y_front) / 2)],
                                fill=(50, 32, 16, 150), width=4), dm)
    ft = y_front + 34
    fm = ic.mask("rectangle", (x0, y_front, x1, ft))
    ic.fill(fm, "#8a6642", "#56391e", (y_front, ft), noise=0.22)
    ic.overlay(lambda d: [d.line([(gx, y_front + 8), (gx + 90, y_front + 12)], fill=(60, 36, 16, 60), width=2)
                          for gx in np.linspace(x0 + 20, x1 - 120, 8)], fm)
    ic.line([(x0 + 4, y_front + 3), (x1 - 4, y_front + 3)], 4, (255, 232, 190, 110))
    slot = ic.mask("rectangle", (x0 + 6, ft, x1 - 6, y_bot - 18))
    ic.fill(slot, "#2a1a0e", "#140c06", (ft, y_bot), noise=0.1)
    bw = 92
    for bx in (x0, (x0 + x1) / 2 - bw / 2, x1 - bw):
        bm = ic.mask("rectangle", (bx, ft, bx + bw, y_bot - 18))
        ic.fill(bm, "#866040", "#4a301a", (bx, bx + bw), vertical=False, noise=0.2)
        ic.outline([(bx, ft), (bx + bw, ft), (bx + bw, y_bot - 18), (bx, y_bot - 18)], 4, (40, 26, 16, 180))
        # end grain rings on the block
        ic.overlay(lambda d, bx=bx: [d.arc((bx + bw * 0.5 - r, ft + 6 - r * 0.6, bx + bw * 0.5 + r, ft + 6 + r * 0.6),
                                           10, 170, fill=(60, 38, 16, 80), width=2) for r in (14, 26, 38)], bm)
    tint(ic, ic.mask("rectangle", (x0, ft, x1, ft + 14)), slot, (0, 0, 0), 0.5, 6)
    bot = ic.mask("rectangle", (x0 - 4, y_bot - 18, x1 + 4, y_bot))
    ic.fill(bot, "#8a6440", "#5a3c1e", (y_bot - 18, y_bot), noise=0.2)
    ic.outline([(x0 - 4, y_bot - 18), (x1 + 4, y_bot - 18), (x1 + 4, y_bot), (x0 - 4, y_bot)], 4, (40, 26, 16, 180))
    ic.outline(deck + [(x0, ft), (x1, ft), (x1, y_front)], 4, (40, 26, 16, 180))
    ic.outline([(x0, y_front), (x1, y_front), (x1, ft), (x0, ft)], 4, (40, 26, 16, 180))
    return dm


# ---------------------------------------------------------------- drawing
def knot(ic: Icon, kx, ky, s: float = 1.0) -> None:
    """Reef knot with two short hanging ends."""
    rope(ic, bez((kx + 4, ky + 10), (kx - 14 * s, ky + 70 * s), (kx + 2, ky + 124 * s)), 14)
    rope(ic, bez((kx + 12, ky + 10), (kx + 36 * s, ky + 62 * s), (kx + 42 * s, ky + 102 * s)), 14)
    rope(ic, bez((kx - 26 * s, ky + 4), (kx - 4, ky - 30 * s), (kx + 22 * s, ky + 2)), 15)
    rope(ic, bez((kx - 20 * s, ky + 10), (kx + 4, ky + 34 * s), (kx + 28 * s, ky + 6)), 15)


def draw(ic: Icon) -> None:
    ic.grade.update(mute=1.0, gamma=0.8, light=0.18)

    X0, X1 = 110, 800
    dm = pallet(ic, X0, X1, 736, DECK + 30, 890)
    # contact shadows on the deck where the goods stand
    tint(ic, ic.mask("ellipse", (X0 + 20, DECK - 30, X1 - 20, DECK + 40)), dm, (10, 4, 0), 0.6, 16)

    # crate behind, on the right
    CX0, CX1 = 404, 770
    cm = crate_front(ic, CX0, 500, CX1, DECK + 14, top=46)
    # biscuit sack lying on the crate lid, leaning on the cask
    tint(ic, ic.mask("ellipse", (440, 466, 776, 520)), None, (10, 4, 0), 0.6, 10)
    sm = sack(ic, 600, 502, 316, 266, lean=-0.3)
    # the cask's cast shadow falls right onto the crate and the sack
    shadow = ic.poly_mask([(420, 300), (520, 320), (540, DECK + 20), (420, DECK + 20)])
    tint(ic, shadow, union(cm, sm), (10, 4, 0), 0.6, 20)

    # the hero: a big provision cask in front on the left
    cask(ic, 140, 330, 436, DECK - 8)

    # lashing rope round the cask and across the crate, knotted at the crate's corner
    y = 330 + (DECK - 8 - 330) * 0.5
    w = 296
    arc = [(288 + math.cos(a) * (w / 2 + 27), y + math.sin(a) * 32) for a in np.linspace(math.pi, 0, 24)]
    rope(ic, arc + [(560, y + 8), (CX1 + 2, y + 14)], 17)
    knot(ic, 488, y + 4)
