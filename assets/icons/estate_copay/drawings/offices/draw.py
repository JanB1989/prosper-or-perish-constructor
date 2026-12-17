"""Office Cost (co-payment group ``offices``: chancery, council halls, counting house, minting office, tax assessor,
central bank, admiralty, patrician hall, urban parliament seat).

A clerk's still life: an open account ledger in a brown calf binding with brass corners, its pages ruled in red
columns and kept in a brown hand; a rolled parchment charter lies across the left page, tied with a green silk cord
from which a big red wax seal hangs over the book's front edge; a goose quill stands in a glazed inkwell behind.

Flat objects are painted from above on their own layer and tipped into view with a perspective warp (``tip``), then
turned into place; front objects shade the ones behind (``cast``). Technique from the constructor's
``pp_reckoning_schools_advance`` drawing (ledger, inkwell, quill), without any lettering.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.finalize import rim

SEED = 23
INK = (58, 34, 18)
RED = (168, 40, 28)
EDGE = (36, 22, 12, 230)


# ---------------------------------------------------------------- helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tip(img: Image.Image, src, dst) -> Image.Image:
    """Perspective warp: the quad ``src`` of ``img`` lands on the quad ``dst``."""
    rows = []
    for (xs, ys), (xd, yd) in zip(src, dst):
        rows.append([xd, yd, 1, 0, 0, 0, -xs * xd, -xs * yd])
        rows.append([0, 0, 0, xd, yd, 1, -ys * xd, -ys * yd])
    coeffs = np.linalg.solve(np.array(rows, float), np.array(src, float).reshape(8))
    return img.transform(img.size, Image.PERSPECTIVE, tuple(coeffs), Image.BICUBIC)


def turned(img: Image.Image, degrees: float, at) -> Image.Image:
    return img.rotate(degrees, resample=Image.BICUBIC, center=(512, 512), translate=(at[0] - 512, at[1] - 512))


def to_canvas(p, degrees: float, at):
    """Where the layer point ``p`` lands after ``turned(.., degrees, at)`` (counter-clockwise on screen)."""
    a = math.radians(degrees)
    dx, dy = p[0] - 512, p[1] - 512
    return (at[0] + dx * math.cos(a) + dy * math.sin(a), at[1] - dx * math.sin(a) + dy * math.cos(a))


def cast(ic: Icon, placed: Image.Image, dx: float, dy: float, blur: float, alpha: float) -> None:
    """Shadow of an object about to be laid on top, falling onto what is already there."""
    m = ImageChops.offset(placed.getchannel("A"), int(dx), int(dy))
    ic.shade(m, (12, 6, 2), alpha, blur=blur)


def bevel(ic: Icon, mask: Image.Image, width: int = 12, lit: float = 0.35, dark: float = 0.45) -> None:
    """Rounded edge on a flat object: light along the upper left rim, shade along the lower right rim."""
    inner = mask.filter(ImageFilter.MinFilter(width | 1))
    ring = ImageChops.subtract(mask, inner)
    up = ImageChops.subtract(ring, ImageChops.offset(ring, -width // 2, -width // 2))
    down = ImageChops.subtract(ring, ImageChops.offset(ring, width // 2, width // 2))
    ic.shade(ic.intersect(up, mask), (255, 238, 206), lit, blur=2)
    ic.shade(ic.intersect(down, mask), (14, 8, 4), dark, blur=2)


def contour(ob: Icon, alpha: float = 0.85) -> None:
    """Thin dark painted edge round everything on the layer."""
    a = ob.alpha().point(lambda v: 255 if v > 40 else 0)
    ob.shade(ImageChops.subtract(a.filter(ImageFilter.MaxFilter(5)), a), EDGE[:3], alpha, clip=False)


def scribble(d, x0, x1, y, rnd, amp=5, width=4, col=INK + (210,)):
    """A run of handwriting: a wavy stroke broken into words."""
    x = x0
    while x < x1 - 20:
        w = rnd.uniform(30, 90)
        xe = min(x + w, x1)
        ph = rnd.uniform(0, 6.3)
        pts = [(xx, y + amp * math.sin(ph + xx / rnd.uniform(5, 9)) - rnd.uniform(0, 2))
               for xx in np.arange(x, xe, 4)]
        if len(pts) > 1:
            d.line(pts, fill=col, width=width)
        x = xe + rnd.uniform(14, 26)


# ---------------------------------------------------------------- objects
def ledger(ob: Icon) -> None:
    """An open account book from above: calf boards with brass corners, two curved pages ruled in red money columns,
    entries in a brown hand, double-ruled totals."""
    cx, cy = 512, 512
    W, H = 760, 500
    x0, y0, x1, y1 = cx - W / 2, cy - H / 2, cx + W / 2, cy + H / 2
    cb = (x0 - 40, y0 - 30, x1 + 40, y1 + 62)
    cover = ob.mask("rounded_rectangle", cb, radius=18)
    ob.fill(cover, "#a84e26", "#2e1006", radial=(x0, y0, W * 1.1), noise=0.16, chroma=0.08)
    bevel(ob, cover, 14, 0.32, 0.5)
    # blind-tooled fillet round the board
    ob.overlay(lambda d: d.rounded_rectangle((cb[0] + 14, cb[1] + 12, cb[2] - 14, cb[3] - 12), radius=10,
                                             outline=(40, 14, 4, 150), width=4), cover)
    # brass corner pieces
    for (ax, ay, sx, sy) in ((cb[0], cb[1], 1, 1), (cb[2], cb[1], -1, 1), (cb[0], cb[3], 1, -1), (cb[2], cb[3], -1, -1)):
        tri = ob.poly_mask([(ax, ay), (ax + sx * 96, ay), (ax, ay + sy * 96)])
        piece = ob.intersect(tri, cover)
        ob.fill(piece, "#f2ce74", "#6e4410", radial=(ax + sx * 10, ay + sy * 10, 130), noise=0.06)
        ob.overlay(lambda d, ax=ax, ay=ay, sx=sx, sy=sy: d.line([(ax + sx * 96, ay), (ax, ay + sy * 96)],
                                                                fill=(60, 36, 8, 220), width=5), cover)
    # page block below the open pages (seen from the front once tipped)
    block = ob.mask("rectangle", (x0 + 4, y1 - 6, x1 - 4, y1 + 28))
    ob.fill(block, "#ecdcb2", "#9a8460", noise=0.06)
    ob.overlay(lambda d: [d.line([(x0 + 6, y), (x1 - 6, y)], fill=(120, 100, 70, 150), width=2)
                          for y in np.arange(y1 - 2, y1 + 28, 5)], block)
    ob.shade(ob.intersect(ob.mask("rectangle", (cx - 30, y1 - 6, cx + 30, y1 + 28)), block), (40, 24, 10), 0.5, blur=8)
    for side in (-1, 1):  # the stacked leaves under each page show at the outer edges
        xa, xb = (x0 - 12, x0 + 6) if side < 0 else (x1 - 6, x1 + 12)
        edge = ob.poly_mask([(xa, y0 - 4), (xb, y0 - 8), (xb, y1 + 24), (xa, y1 + 26)])
        ob.fill(edge, "#eadab4", "#9a8460", noise=0.06)
        ob.overlay(lambda d, xa=xa, xb=xb: [d.line([(x, y0), (x, y1 + 22)], fill=(120, 100, 70, 150), width=2)
                                            for x in np.arange(xa + 3, xb, 4)], edge)
    rnd = ob.random
    for side in (-1, 1):
        ts = np.linspace(0, 1, 30)
        top = [(cx + side * (6 + (W / 2 - 6) * t), y0 + 26 - 34 * t ** 1.4) for t in ts]
        bot = [(cx + side * (6 + (W / 2 - 6) * t), y1 - 2 * t) for t in ts[::-1]]
        page = ob.poly_mask(top + bot)
        ob.fill(page, "#f2e2b6", "#ac8a58", radial=(cx + side * W * 0.1 - W * 0.2, y0, W * 0.85), noise=0.07,
                chroma=0.05)
        for _ in range(6):  # foxing and thumb marks
            x, y, r = cx + side * rnd.uniform(40, W / 2 - 40), rnd.uniform(y0 + 40, y1 - 40), rnd.uniform(14, 40)
            ob.shade(ob.intersect(ob.mask("ellipse", (x - r, y - r * 0.8, x + r, y + r * 0.8)), page), (170, 120, 60),
                     rnd.uniform(0.05, 0.12), blur=10)
        pa, pb = (cx - W / 2 + 22, cx - 30) if side < 0 else (cx + 30, cx + W / 2 - 22)
        cols = (pb - 150, pb - 96, pb - 50)

        def page_ink(d, pa=pa, pb=pb, cols=cols, side=side):
            for k in range(9):  # horizontal rules
                y = y0 + 70 + k * 48
                d.line([(pa, y), (pb, y)], fill=(150, 120, 84, 120), width=3)
            d.line([(pa + 40, y0 + 30), (pa + 40, y1 - 24)], fill=RED + (170,), width=5)  # margin
            for x in cols:  # money columns
                d.line([(x, y0 + 30), (x, y1 - 24)], fill=RED + (190,), width=5)
            d.line([(pa, y0 + 64), (pb, y0 + 64)], fill=RED + (190,), width=5)  # head rule
            scribble(d, pa + 50, cols[0] - 30, y0 + 40, rnd, amp=6, width=6, col=RED + (220,))  # heading
            n = 7 if side < 0 else 6
            for k in range(n):
                y = y0 + 98 + k * 48
                scribble(d, pa + 52, cols[0] - rnd.uniform(14, 90), y, rnd)
                for a, b in zip((pa + 44,) + cols, cols + (pb,)):
                    if a == pa + 44:
                        continue
                    w = rnd.uniform(14, b - a - 12)
                    scribble(d, b - 8 - w, b - 8, y, rnd, amp=4, width=5)
            yt = y0 + 98 + n * 48 - 18
            for dy in (0, 9):  # totals, double ruled
                d.line([(cols[0] - 6, yt + dy), (pb - 4, yt + dy)], fill=INK + (220,), width=4)
            for a, b in zip(cols, cols[1:] + (pb,)):
                scribble(d, a + 8, b - 8, yt + 34, rnd, amp=4, width=6)

        ob.overlay(page_ink, page)
        # the page curls up out of the gutter: shade near the spine, a lit swell beside it
        g = ob.mask("rectangle", (cx - 70, y0 - 20, cx + 70, y1 + 10))
        ob.shade(ob.intersect(g, page), (70, 40, 14), 0.45, blur=26)
        swell = ob.mask("rectangle", (cx + side * 84 - 30, y0, cx + side * 84 + 30, y1))
        ob.shade(ob.intersect(swell, page), (255, 252, 238), 0.22, blur=20)
        if side > 0:  # the right page turns a little away from the light
            ob.shade(ob.intersect(ob.mask("rectangle", (cx + W * 0.22, y0 - 20, x1 + 20, y1 + 20)), page),
                     (60, 30, 8), 0.22, blur=40)
        ob.overlay(lambda d, p=top + bot: d.line(p + [p[0]], fill=(120, 96, 64, 200), width=3))
    contour(ob)


def charter(ob: Icon, L: float = 560, r: float = 62) -> tuple[float, float]:
    """A rolled parchment charter lying along x, seen a little from above: the near end shows the roll, a green silk
    cord is wrapped round it. Returns the layer point where the cord leaves the roll underneath."""
    cx, cy = 512, 512
    xa, xb = cx - L / 2, cx + L / 2
    e = r * 0.40
    body = union(ob.mask("rectangle", (xa, cy - r, xb, cy + r)), ob.mask("ellipse", (xa - e, cy - r, xa + e, cy + r)))
    ob.fill(body, "#fadc94", "#9a6222", span=(cy - r, cy + r), noise=0.08, chroma=0.05)
    ob.shade(ob.intersect(ob.mask("rectangle", (xa - e, cy - r * 0.62, xb, cy - r * 0.3)), body), (255, 252, 236), 0.65,
             blur=10)
    ob.shade(ob.intersect(ob.mask("rectangle", (xa - e, cy + r * 0.25, xb, cy + r * 0.8)), body), (64, 34, 8), 0.5,
             blur=14)
    ob.shade(ob.intersect(ob.mask("rectangle", (xa - e, cy + r * 0.8, xb, cy + r + 4)), body), (200, 150, 80), 0.3,
             blur=6)  # light bounced off the page under the roll
    # the outer sheet's edge runs along the roll, with a little lip and the sheet's corner turned up at the far end
    lip = ob.poly_mask([(xa + 30, cy + r * 0.42), (xb, cy + r * 0.38), (xb, cy + r * 0.52), (xa + 30, cy + r * 0.56)])
    ob.shade(ob.intersect(lip, body), (60, 34, 10), 0.45, blur=3)
    ob.line([(xa + 30, cy + r * 0.40), (xb - 4, cy + r * 0.36)], 4, (255, 244, 214, 180))
    # stains and wear
    for _ in range(5):
        x, y, rr = ob.random.uniform(xa, xb), ob.random.uniform(cy - r, cy + r), ob.random.uniform(12, 30)
        ob.shade(ob.intersect(ob.mask("ellipse", (x - rr, y - rr * 0.7, x + rr, y + rr * 0.7)), body), (150, 100, 40),
                 ob.random.uniform(0.06, 0.14), blur=8)
    # the near end: the roll's spiral
    end = ob.mask("ellipse", (xb - e, cy - r, xb + e, cy + r))
    ob.fill(end, "#f6dc9e", "#a6783a", radial=(xb - e * 0.6, cy - r * 0.7, r * 2.0), noise=0.06)

    def spiral(d):
        for k, f in enumerate((0.82, 0.62, 0.44, 0.27)):
            ox = e * (1 - f) * 0.25
            d.arc((xb - e * f + ox, cy - r * f + k * 2, xb + e * f + ox, cy + r * f + k * 2), 60 + k * 30, 400 + k * 20,
                  fill=(120, 86, 40, 210), width=4)
        d.ellipse((xb - e * 0.14, cy - r * 0.14, xb + e * 0.14, cy + r * 0.14), fill=(58, 36, 14, 230))

    ob.overlay(spiral, end)
    ob.overlay(lambda d: d.ellipse((xb - e, cy - r, xb + e, cy + r), outline=EDGE, width=4))
    # green silk cord wrapped twice round the middle, knotted underneath
    wx = cx + 40
    for dx in (-16, 14):
        band = ob.poly_mask([(wx + dx - 9, cy - r - 3), (wx + dx + 9, cy - r - 3), (wx + dx + 15, cy + r + 3),
                             (wx + dx - 3, cy + r + 3)])
        ob.fill(band, "#4aa05a", "#123a1a", span=(cy - r, cy + r), noise=0.08)
        ob.shade(ob.intersect(band, ob.mask("rectangle", (0, cy - r * 0.7, 1024, cy - r * 0.2))), (230, 255, 220), 0.35,
                 blur=4)
        ob.overlay(lambda d, b=band: d.line([(wx + dx - 9, cy - r - 3), (wx + dx - 3, cy + r + 3)], fill=EDGE, width=3))
    contour(ob)
    return (wx + 4, cy + r * 0.92)


def seal(ic: Icon, sx: float, sy: float, R: float) -> None:
    """A pendant wax seal in red, hanging face on: an uneven poured rim, the pressed matrix with a lit lower edge and a
    shaded upper edge, a small device in the middle, a glint on the rim."""
    pts = ic.jitter(sx, sy, R, R * 0.95, 26, 0.04)
    blob = ic.poly_mask(pts).filter(ImageFilter.GaussianBlur(10)).point(lambda v: 255 if v > 128 else 0)
    ic.fill(blob, "#ec5a40", "#5a0a06", radial=(sx - R * 0.55, sy - R * 0.6, R * 2.0), noise=0.08, chroma=0.05)
    # the matrix pressed into the wax
    rr = R * 0.66
    press = ic.mask("ellipse", (sx - rr, sy - rr, sx + rr, sy + rr))
    ic.fill(press, "#b8281c", "#781008", radial=(sx + rr * 0.3, sy + rr * 0.4, rr * 1.8), noise=0.06)
    upper = ic.intersect(press, ic.mask("ellipse", (sx - rr - 14, sy - rr - 14, sx + rr - 14, sy + rr - 14)))
    ic.shade(ImageChops.subtract(press, upper), (255, 170, 140), 0.45, blur=3)  # lit lower right inner edge
    ic.shade(ImageChops.subtract(press, ic.mask("ellipse", (sx - rr + 12, sy - rr + 12, sx + rr + 12, sy + rr + 12))),
             (40, 2, 0), 0.55, blur=3)  # shaded upper left inner edge
    # the device: a small raised tower (a town seal), lit on its left
    t = rr * 0.42
    tower = ic.poly_mask([(sx - t * 0.7, sy + t), (sx - t * 0.7, sy - t * 0.45), (sx - t * 0.9, sy - t * 0.45),
                          (sx - t * 0.9, sy - t), (sx - t * 0.45, sy - t), (sx - t * 0.45, sy - t * 0.7),
                          (sx - t * 0.15, sy - t * 0.7), (sx - t * 0.15, sy - t), (sx + t * 0.15, sy - t),
                          (sx + t * 0.15, sy - t * 0.7), (sx + t * 0.45, sy - t * 0.7), (sx + t * 0.45, sy - t),
                          (sx + t * 0.9, sy - t), (sx + t * 0.9, sy - t * 0.45), (sx + t * 0.7, sy - t * 0.45),
                          (sx + t * 0.7, sy + t)])
    ic.fill(tower, "#d8402e", "#7a120a", span=(sx - t, sx + t), vertical=False, noise=0.05)
    ic.shade(ImageChops.subtract(tower, ImageChops.offset(tower, 5, 5)), (255, 190, 160), 0.5, blur=1)
    ic.shade(ImageChops.subtract(tower, ImageChops.offset(tower, -5, -5)), (40, 2, 0), 0.5, blur=1)
    # a ring of beading round the matrix
    for k in range(22):
        a = 2 * math.pi * k / 22
        bx, by = sx + math.cos(a) * rr * 0.84, sy + math.sin(a) * rr * 0.84
        lit = math.cos(a + math.pi * 0.75) > 0
        ic.shade(ic.mask("ellipse", (bx - 6, by - 6, bx + 6, by + 6)), (255, 180, 150) if lit else (50, 4, 0), 0.45,
                 blur=1)
    # glint on the rim and a dark lower rim
    ic.shade(ic.intersect(blob, ic.mask("ellipse", (sx - R * 0.9, sy - R * 0.92, sx - R * 0.25, sy - R * 0.5))),
             (255, 236, 220), 0.6, blur=10)
    ic.shade(ic.intersect(blob, ImageChops.subtract(blob, ImageChops.offset(blob, -14, -16))), (40, 0, 0), 0.5, blur=6)
    ic.shade(ImageChops.subtract(blob.filter(ImageFilter.MaxFilter(5)), blob), EDGE[:3], 0.9, clip=False)


def cord(ic: Icon, pts, width: int = 16) -> None:
    """A twisted green silk cord along ``pts``: dark rim, body, lit twist marks."""
    pts = [tuple(p) for p in pts]
    ic.line(pts, width + 8, (14, 34, 16))
    ic.line(pts, width, (44, 118, 58))
    ic.line([(x + width * 0.22, y + 2) for x, y in pts], max(3, width // 3), (16, 58, 26, 200))
    ic.line([(x - width * 0.22, y - 2) for x, y in pts], max(3, width // 4), (140, 210, 140, 190))
    arr = np.array(pts, float)
    for i in range(len(arr) - 1):  # a few twist marks
        p, q = arr[i], arr[i + 1]
        n = max(1, int(np.hypot(*(q - p)) / 34))
        for k in range(n):
            c = p + (q - p) * (k + 0.5) / n
            ic.line([(c[0] - width * 0.3, c[1] - 5), (c[0] + width * 0.3, c[1] + 5)], 3, (20, 60, 28, 110))


def inkwell(ic: Icon, cx, base, w, h) -> None:
    """A squat stoneware inkwell in a dark glaze: broad body, rounded shoulder, a short collar round the inky mouth."""
    tilt = 0.3
    knots = [(0.0, 0.5), (0.1, 0.5), (0.5, 0.49), (0.7, 0.44), (0.84, 0.32), (0.93, 0.2), (1.0, 0.19)]
    ss = np.linspace(0, 1, 40)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots]) * w
    side = [(cx - v, base - h * s) for s, v in zip(ss, hw)] + [(cx + v, base - h * s) for s, v in zip(ss[::-1], hw[::-1])]
    body = ImageChops.lighter(ic.poly_mask(side), ic.mask("ellipse", (cx - w / 2, base - w * tilt / 2, cx + w / 2,
                                                                      base + w * tilt / 2)))
    ic.fill(body, "#4a6a8a", "#0a1018", (cx - w * 0.42, cx + w * 0.5), vertical=False, noise=0.05, chroma=0.03)
    ic.shade(ic.intersect(ic.mask("ellipse", (cx - w * 0.38, base - h * 0.95, cx - w * 0.12, base - h * 0.42)), body),
             (240, 248, 255), 0.7, blur=7)
    ic.shade(ic.intersect(ic.mask("rectangle", (cx + w * 0.3, base - h, cx + w * 0.5, base + 20)), body),
             (220, 150, 80), 0.25, blur=8)  # warm light bounced off the ledger
    collar = (cx - w * 0.21, base - h - w * 0.065, cx + w * 0.21, base - h + w * 0.065)
    ic.fill(ic.mask("ellipse", collar), "#6a8aa8", "#1a2a3a", radial=(cx - w * 0.08, base - h - 6, w * 0.3), noise=0.05)
    mouth = (cx - w * 0.12, base - h - w * 0.038, cx + w * 0.12, base - h + w * 0.038)
    ic.fill(ic.mask("ellipse", mouth), "#101016", "#040406", noise=0.04)
    ic.overlay(lambda d: d.line(side + [side[0]], fill=EDGE, width=4))
    ic.overlay(lambda d: d.arc((cx - w / 2, base - w * tilt / 2, cx + w / 2, base + w * tilt / 2), 0, 180, fill=EDGE,
                               width=4))
    ic.overlay(lambda d: d.ellipse(collar, outline=EDGE, width=3))


def quill(ic: Icon, nib, tip_pt, width=46, bend=0.10, start=0.36) -> None:
    """A goose quill on a gently curved rachis: a bare horn shaft out of the ink, then a long pale vane, broad on the
    upper side and narrow below, barbs combed towards the tip, a split or two in the vane."""
    p0, p2 = np.array(nib, float), np.array(tip_pt, float)
    L = np.linalg.norm(p2 - p0)
    d = (p2 - p0) / L
    up = np.array([d[1], -d[0]])  # the normal on the upper side of the quill
    if up[1] > 0:
        up = -up
    c = (p0 + p2) / 2 + up * bend * L

    def at(t):
        return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * c + t * t * p2

    def normal(t):
        tg = 2 * (1 - t) * (c - p0) + 2 * t * (p2 - c)
        tg = tg / np.linalg.norm(tg)
        nn = np.array([tg[1], -tg[0]])
        return nn if nn @ up > 0 else -nn

    ts = np.linspace(start, 1, 30)
    us = (ts - start) / (1 - start)
    prof = [min(1.0, 3.2 * u) ** 0.7 * (1 - u ** 2.2) ** 0.5 for u in us]  # quick swell, long even run, round tip
    upper = [tuple(at(t) + normal(t) * width * w) for t, w in zip(ts, prof)]
    lower = [tuple(at(t) - normal(t) * width * 0.55 * w) for t, w in zip(ts, prof)]
    vane = upper + lower[::-1]
    vm = ic.poly_mask(vane)
    mid = at(0.62) + normal(0.62) * width * 0.4
    ic.fill(vm, "#fdfaf0", "#9e9686", radial=(mid[0] - width * 0.6, mid[1] - width * 0.6, L * 0.5), noise=0.05)
    ic.shade(ic.intersect(ic.poly_mask([tuple(at(t)) for t in ts] + lower[::-1]), vm), (50, 46, 40), 0.3, blur=5)

    def barbs(dr):
        for t in np.linspace(start + 0.03, 0.96, 40):
            p, nn = at(t), normal(t)
            tg = at(min(1, t + 0.01)) - p
            tg = tg / max(np.linalg.norm(tg), 1e-6)
            dr.line([tuple(p), tuple(p + tg * L * 0.08 + nn * width * 0.95)], fill=(140, 130, 112, 60), width=2)
            dr.line([tuple(p), tuple(p + tg * L * 0.06 - nn * width * 0.4)], fill=(140, 130, 112, 50), width=2)

    ic.overlay(barbs, vm)
    for t0, t1 in ((0.55, 0.62), (0.76, 0.81)):  # splits in the vane
        ic.line([tuple(at(t0) + normal(t0) * width * 0.85), tuple(at(t1) + normal(t1) * width * 0.15)], 3,
                (110, 100, 86, 200))
    ic.overlay(lambda dr: dr.line(vane + [vane[0]], fill=(80, 72, 60, 210), width=3))
    # the shaft: translucent horn below the vane, the rachis running on to the tip
    shaft = [tuple(at(t)) for t in np.linspace(0, start + 0.02, 12)]
    ic.line(shaft, 15, (70, 56, 36))
    ic.line(shaft, 9, (226, 206, 160))
    ic.line([(x - 2, y - 2) for x, y in shaft], 3, (255, 248, 228))
    ic.line([tuple(at(t)) for t in np.linspace(start, 0.98, 20)], 4, (196, 184, 156))
    ic.line(shaft[:3], 9, (30, 22, 16))  # inked nib


# ---------------------------------------------------------------- composition
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 1.0, "gamma": 0.98, "light": 0.12, "rim": 0.2, "soften": 1.0})
    # inkwell and quill at the back right
    quill(ic, (790, 240), (464, 26), width=52, bend=0.08, start=0.30)
    inkwell(ic, 778, 312, 224, 116)
    # the ledger, tipped back and turned a little, in front
    lg = Icon(seed=SEED + 2)
    ledger(lg)
    limg = tip(rim(lg.image, 0.2, 20), [(86, 226), (938, 226), (938, 826), (86, 826)],
               [(226, 250), (806, 250), (940, 766), (86, 766)])
    lp = turned(limg, -4, (520, 532))
    cast(ic, lp, 16, 24, 18, 0.5)
    ic.image.alpha_composite(lp)
    # the charter on the left page, rising to the right
    ch = Icon(seed=SEED + 3)
    knot = charter(ch, 540, 64)
    deg, at = 16, (370, 470)
    cp = turned(ch.image, deg, at)
    cast(ic, cp, 18, 30, 16, 0.55)
    ic.image.alpha_composite(cp)
    # cord down from the knot to the seal, which hangs over the ledger's front edge
    kx, ky = to_canvas(knot, deg, at)
    sx, sy, R = 286, 802, 126
    ic.shade(ic.mask("ellipse", (sx - R + 24, sy - R + 30, sx + R + 24, sy + R + 30)), (10, 4, 2), 0.5, blur=18)
    cord(ic, [(kx - 6, ky - 4), (kx - 30, ky + 40), (sx + 8, sy - R * 0.6)], 16)
    cord(ic, [(kx + 8, ky - 2), (kx - 4, ky + 50), (sx + 34, sy - R * 0.5)], 14)
    # tails of the cord below the seal
    cord(ic, [(sx - 14, sy + R * 0.6), (sx - 30, sy + R + 34)], 14)
    cord(ic, [(sx + 18, sy + R * 0.6), (sx + 28, sy + R + 28)], 14)
    seal(ic, sx, sy, R)
