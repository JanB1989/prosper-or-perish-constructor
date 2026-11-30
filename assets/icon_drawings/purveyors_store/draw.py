"""Purveyor's Store (purveyors_store): the early tier of the Victualling Yard, a timber storehouse of the provision buyers.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script ../ProsperOrPerishConstructor-locplan/assets/icon_drawings/purveyors_store/draw.py \
    --out ../ProsperOrPerishConstructor-locplan/artifacts/icons/purveyors_store

Identity (2026-11-30): a plain, low timber storehouse under one broad shingled gable, a wide double door open on
sacks, a loft hatch with a hoist beam, a heap of grain and biscuit sacks before it and a single standing cask.
Simpler than the Victualling Yard it leads to: no brick, no crow steps, no wall crane, no pennant, no cask pyramid.
Helpers copied from the Yard's drawing (shared food-family finish).
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon

SEED = 7
REFS = ("market_warehouse", "granary")

BASE = 872  # foot of the walls
GROUND = 918  # where the front props stand on the quay paving
GL, GR = 330, 690  # packhouse gable wall
GEAVE = 392  # height where the crow steps start
WX0, WX1 = 40, GL  # cooperage shed
IRON = (40, 38, 36)


# ---------------------------------------------------------------- helpers (shared food-family finish)
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip`` (shade blurs past mask edges otherwise)."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def paste_clipped(ic: Icon, lay: Image.Image, m: Image.Image) -> None:
    clipped = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clipped.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clipped)


def stones(ic: Icon, box, base="#a39889", dark="#756c60", course: float = 38, clip: Image.Image | None = None,
           lit: int = 70, shadow: int = 130, moss: float = 0.06) -> None:
    """Rubble/ashlar where every block is a form: tone variation, lit top-left edge, shadowed
    bottom-right edge, no outlines."""
    x0, y0, x1, y1 = box
    m = clip if clip is not None else ic.mask("rectangle", box)
    ic.fill(m, base, dark, (y0, y1), noise=0.2, chroma=0.04)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = ic.random.uniform
    y = y0 + rnd(-course * 0.5, 0)
    while y < y1:
        h = course * rnd(0.8, 1.15)
        x = x0 - rnd(0, course * 1.4)
        while x < x1:
            w = course * rnd(1.2, 2.5)
            j = lambda: rnd(-3, 3)  # noqa: E731
            q = [(x + 3 + j(), y + 3 + j()), (x + w - 3 + j(), y + 3 + j()), (x + w - 3 + j(), y + h - 3 + j()),
                 (x + 3 + j(), y + h - 3 + j())]
            t = rnd(-1, 1)
            if ic.random.random() < moss:
                d.polygon(q, fill=(96, 104, 60, int(rnd(30, 60))))
            elif t < 0:
                d.polygon(q, fill=(24, 16, 10, int(-t * 55)))
            else:
                d.polygon(q, fill=(255, 240, 215, int(t * 40)))
            d.line([q[3], q[0], q[1]], fill=(255, 244, 225, lit), width=4)
            d.line([q[1], q[2], q[3]], fill=(30, 22, 16, shadow), width=5)
            x += w
        y += h
    paste_clipped(ic, lay, m)


def shingles(ic: Icon, pts, c1, c2, course: float = 32, stagger: float = 42, edge: int = 7) -> Image.Image:
    """Roof plane of overlapping tiles: per-tile tone, lit lower lip, soft course shadow. Returns the mask."""
    pts = [tuple(p) for p in pts]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(p[1] for p in pts), max(p[1] for p in pts)), noise=0.18, chroma=0.05)
    ys = [p[1] for p in pts]
    xs = [p[0] for p in pts]
    tone = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    shadow = Image.new("L", (ic.size, ic.size), 0)
    td, sd = ImageDraw.Draw(tone), ImageDraw.Draw(shadow)
    rnd = ic.random.uniform
    y, k = min(ys), 0
    while y < max(ys):
        off = (k % 2) * stagger / 2 + rnd(-6, 6)
        x = min(xs) - stagger + off
        while x < max(xs):
            w = stagger * rnd(0.85, 1.15)
            q = [(x + 2, y + 2), (x + w - 2, y + 2), (x + w - 2, y + course), (x + 2, y + course)]
            t = rnd(-1, 1)
            td.polygon(q, fill=(20, 10, 6, int(-t * 60)) if t < 0 else (255, 236, 210, int(t * 40)))
            td.line([(x + w - 2, y + 6), (x + w - 2, y + course - 2)], fill=(40, 22, 14, 90), width=3)
            x += w
        yl = y + course + rnd(-2, 2)
        td.line([(0, yl - 4), (ic.size, yl - 4 + rnd(-3, 3))], fill=(255, 232, 205, 55), width=4)
        sd.line([(0, yl + 3), (ic.size, yl + 3 + rnd(-3, 3))], fill=255, width=9)
        y += course
        k += 1
    paste_clipped(ic, tone, m)
    tint(ic, shadow, m, (18, 8, 4), 0.55, 3)
    if edge:
        ic.outline(pts, edge)
    return m


def timber(ic: Icon, p0, p1, width: float, c1="#86603e", c2="#4e3522") -> None:
    """Squared beam as a polygon: lit upper half, darker lower half, grain along it (no heavy rim)."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    if ny < 0:
        nx, ny = -nx, -ny
    h = width / 2
    pts = [(x0 - nx * h, y0 - ny * h), (x1 - nx * h, y1 - ny * h), (x1 + nx * h, y1 + ny * h), (x0 + nx * h, y0 + ny * h)]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(y0, y1) - h, max(y0, y1) + h), noise=0.18)
    lower = [(x0, y0), (x1, y1), pts[2], pts[3]]
    ic.shade(ic.intersect(ic.poly_mask(lower), m), (20, 12, 6), 0.32)
    ic.line([(x0 - nx * h * 0.45, y0 - ny * h * 0.45), (x1 - nx * h * 0.45, y1 - ny * h * 0.45)], 3, (255, 225, 180, 70))
    ic.outline(pts, 4, (40, 26, 16, 170))


def planks(ic: Icon, pts, c1="#86603e", c2="#4e3522", board: float = 26) -> Image.Image:
    """Vertical board panel: per-board tone, a few grain strokes, soft joints; returns the mask."""
    m = ic.poly_mask(pts)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ic.fill(m, c1, c2, (min(ys), max(ys)), noise=0.2)
    R = ic.random
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    v = min(xs)
    while v < max(xs):
        w = board * R.uniform(0.8, 1.2)
        t = R.uniform(-1, 1)
        d.rectangle((v, min(ys), v + w, max(ys)), fill=(255, 225, 180, int(28 * t)) if t > 0 else (20, 12, 6, int(-40 * t)))
        for _ in range(2):
            gx = v + R.uniform(4, w - 4)
            d.line([(gx, min(ys)), (gx + R.uniform(-4, 4), max(ys))], fill=(40, 24, 12, 60), width=2)
        d.line([(v, min(ys)), (v, max(ys))], fill=(35, 22, 12, 130), width=3)
        v += w
    paste_clipped(ic, lay, m)
    return m


def bricks(ic: Icon, m: Image.Image, box, base="#94604a", dark="#5c3a2c", course: float = 17, length: float = 40) -> None:
    """Brick face: per-brick tone, pale mortar joints, a lit top and a shadowed bottom per course."""
    x0, y0, x1, y1 = box
    ic.fill(m, base, dark, (y0, y1), noise=0.22, chroma=0.08)
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rnd = ic.random.uniform
    y, k = y0, 0
    while y < y1:
        x = x0 - (k % 2) * length / 2 - rnd(0, 6)
        while x < x1:
            w = length * rnd(0.9, 1.1)
            t = rnd(-1, 1)
            if ic.random.random() < 0.07:  # over-burnt header
                col = (40, 22, 18, 90)
            else:
                col = (255, 214, 176, int(t * 40)) if t > 0 else (30, 12, 6, int(-t * 64))
            d.rectangle((x + 2, y + 2, x + w - 2, y + course - 2), fill=col)
            d.line([(x + w - 1, y + 1), (x + w - 1, y + course - 1)], fill=(196, 176, 150, 38), width=3)
            x += w
        d.line([(x0, y + course - 1), (x1, y + course - 1)], fill=(196, 176, 150, 46), width=3)
        d.line([(x0, y + course + 2), (x1, y + course + 2)], fill=(24, 12, 8, 50), width=2)
        y += course
        k += 1
    paste_clipped(ic, lay, m)


def crock(ic: Icon, cx, base, w, h, body=("#a98a6a", "#4a3727"), cloth=("#ddd0b4", "#978667")) -> None:
    """Stoneware crock sealed with a tied cloth: preserved victuals."""
    knots = [(0, 0.30), (0.1, 0.31), (0.2, 0.44), (0.38, 0.5), (0.62, 0.49), (0.9, 0.42), (1.0, 0.37)]
    ss = np.linspace(0, 1, 26)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots]) * w
    ty = base - h
    pts = [(cx - v, ty + h * s) for s, v in zip(ss, hw)] + [(cx + v, ty + h * s) for s, v in zip(ss[::-1], hw[::-1])]
    m = ic.poly_mask(pts)
    ic.fill(m, body[0], body[1], radial=(cx - w * 0.28, ty + h * 0.4, w * 1.05), noise=0.14)
    tint(ic, ic.mask("rectangle", (cx + w * 0.12, ty, cx + w, base)), m, (20, 12, 6), 0.3, 12)
    tint(ic, ic.mask("ellipse", (cx - w * 0.36, ty + h * 0.3, cx - w * 0.2, ty + h * 0.62)), m, (255, 240, 220),
         0.3, 5)
    ic.line([(cx - w * 0.47, ty + h * 0.42), (cx + w * 0.47, ty + h * 0.44)], 3, (60, 40, 24, 120))
    ic.outline(pts, 4, (44, 30, 20, 170))
    lid = [(cx - w * 0.38, ty + h * 0.2), (cx - w * 0.36, ty + h * 0.04), (cx - w * 0.2, ty - h * 0.08),
           (cx + w * 0.02, ty - h * 0.11), (cx + w * 0.24, ty - h * 0.07), (cx + w * 0.37, ty + h * 0.04),
           (cx + w * 0.4, ty + h * 0.22), (cx + w * 0.1, ty + h * 0.16), (cx - w * 0.12, ty + h * 0.23)]
    ic.fill(ic.poly_mask(lid), cloth[0], cloth[1], radial=(cx - w * 0.2, ty - h * 0.08, w * 0.8), noise=0.1)
    ic.outline(lid, 3, (70, 58, 40, 170))
    ic.line([(cx - w * 0.34, ty + h * 0.08), (cx + w * 0.35, ty + h * 0.09)], 5, (92, 62, 38))


def cask(ic: Icon, x0, y0, x1, y1, wood=("#a4764c", "#4c3120"), hoops=(0.14, 0.34, 0.66, 0.86)) -> Image.Image:
    """Standing coopered cask: bulged staves shaded as a cylinder, iron hoops curving with the raised
    camera, lit head on top. Returns the body mask."""
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    bul = w * 0.09
    lip = h * 0.07  # half-height of the head ellipse
    ts = np.linspace(0, 1, 32)
    left = [(x0 - bul * math.sin(math.pi * t), y0 + h * t) for t in ts]
    right = [(x1 + bul * math.sin(math.pi * t), y0 + h * t) for t in ts[::-1]]
    bottom = [(cx + math.cos(a) * w / 2, y1 + math.sin(a) * lip) for a in np.linspace(0, math.pi, 16)]
    pts = left + [(x0, y1)] + bottom[::-1] + [(x1, y1)] + right
    m = ic.poly_mask(pts)
    ic.fill(m, wood[0], wood[1], radial=(x0 + w * 0.3, y0 + h * 0.35, w * 1.05), noise=0.16)
    tint(ic, ic.mask("rectangle", (x0 + w * 0.62, y0 - 10, x1 + bul + 10, y1 + lip + 10)), m, (16, 8, 4), 0.35, 14)
    tint(ic, ic.mask("rectangle", (x0 + w * 0.18, y0 + h * 0.1, x0 + w * 0.34, y1 - h * 0.1)), m, (255, 236, 200),
         0.16, 8)

    def staves(d: ImageDraw.ImageDraw) -> None:
        for f in (0.16, 0.36, 0.58, 0.8):
            x = x0 + w * f
            bend = (x - cx) / (w / 2) * bul
            d.line([(x, y0 + 4), (x + bend, y0 + h / 2), (x, y1)], fill=(44, 26, 14, 70), width=3, joint="curve")

    ic.overlay(staves, m)
    for f in hoops:
        y = y0 + h * f
        b = bul * math.sin(math.pi * f)
        arc = [(cx + math.cos(a) * (w / 2 + b), y + math.sin(a) * lip * 0.9) for a in np.linspace(0, math.pi, 18)]
        ic.line(arc, 10, (58, 54, 52))
        ic.line([(px, py - 3) for px, py in arc[9:]], 3, (170, 160, 150, 120))
    head = (x0 - 1, y0 - lip, x1 + 1, y0 + lip)
    ic.fill(ic.mask("ellipse", head), "#7e5a3a", "#4a3220", (y0 - lip, y0 + lip), noise=0.12)
    inner = (x0 + 8, y0 - lip + 5, x1 - 8, y0 + lip - 4)
    ic.fill(ic.mask("ellipse", inner), "#c49a6c", "#8a6440", radial=(x0 + w * 0.3, y0 - lip, w * 0.9), noise=0.14)
    ic.overlay(lambda d: [d.line([(cx + dx, y0 - lip + 7), (cx + dx, y0 + lip - 6)], fill=(70, 46, 26, 90), width=2)
                          for dx in (-w * 0.2, 0, w * 0.2)])
    ic.outline(pts, 4, (40, 26, 16, 170))
    return m


def cask_end(ic: Icon, cx, cy, r, depth: float = 0.32, tone: float = 1.0) -> None:
    """Cask lying on its side, seen end-on from the raised camera: the top of the bulged body recedes
    above the head; the head has a chime ring, an iron hoop, boards and a bung."""
    k = lambda c: tuple(int(v * tone) for v in c)  # noqa: E731
    d = r * depth
    body = union(ic.mask("ellipse", (cx - r * 0.98, cy - r * 0.98 - d, cx + r * 0.98, cy + r * 0.98 - d)),
                 ic.mask("rectangle", (cx - r * 0.98, cy - d, cx + r * 0.98, cy)))
    ic.fill(body, k((160, 110, 64)), k((66, 40, 22)), radial=(cx - r * 0.4, cy - r - d, r * 2.2), noise=0.16)
    for f in (0.35, 0.8):  # hoops going round the body behind the head
        y = cy - d * f
        ic.overlay(lambda dd, y=y: dd.arc((cx - r * 0.98, y - r * 0.98, cx + r * 0.98, y + r * 0.98), 190, 350,
                                          fill=(52, 48, 46, 230), width=8), body)
    ring = ic.mask("ellipse", (cx - r, cy - r, cx + r, cy + r))
    ic.fill(ring, k((104, 66, 38)), k((40, 24, 12)), radial=(cx - r * 0.5, cy - r * 0.6, r * 2), noise=0.14)
    ic.overlay(lambda dd: dd.ellipse((cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), outline=(56, 54, 54, 255),
                                     width=max(5, int(r * 0.1))))
    hr = r * 0.8
    head = ic.mask("ellipse", (cx - hr, cy - hr, cx + hr, cy + hr))
    ic.fill(head, k((188, 132, 80)), k((84, 52, 28)), radial=(cx - hr * 0.55, cy - hr * 0.65, hr * 1.9), noise=0.16)
    ic.overlay(lambda dd: [dd.line([(cx + f * hr, cy - hr), (cx + f * hr, cy + hr)], fill=(60, 38, 20, 90), width=3)
                           for f in (-0.45, 0.05, 0.5)], head)
    tint(ic, ic.mask("ellipse", (cx - hr * 0.2, cy - hr * 0.1, cx + hr * 1.5, cy + hr * 1.5)), head, (20, 10, 4), 0.4, 10)
    ic.draw.ellipse((cx - r * 0.1, cy + r * 0.25, cx + r * 0.1, cy + r * 0.43), fill=(46, 30, 18, 255))
    ic.overlay(lambda dd: dd.arc((cx - r + 4, cy - r + 4, cx + r - 4, cy + r - 4), 190, 260, fill=(220, 210, 196, 110),
                                 width=4))


def crate(ic: Icon, x0, y0, x1, y1, top: float = 26, c=("#8e6a46", "#4e3420")) -> None:
    """Sealed crate: lit lid seen from above, boarded front with corner battens, darker right end."""
    lid = [(x0 + 6, y0 - top), (x1 + 4, y0 - top), (x1, y0), (x0, y0)]
    ic.fill(ic.poly_mask(lid), "#b48e62", "#7e5e3c", (y0 - top, y0), noise=0.18)
    ic.overlay(lambda d: [d.line([(x0 + 4, y0 - top * f), (x1 + 2, y0 - top * f)], fill=(70, 46, 26, 110), width=3)
                          for f in (0.35, 0.7)])
    front = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    m = ic.poly_mask(front)
    ic.fill(m, c[0], c[1], (y0, y1), noise=0.2)
    ic.overlay(lambda d: [d.line([(x0, y), (x1, y + ic.random.uniform(-2, 2))], fill=(40, 24, 12, 120), width=3)
                          for y in np.linspace(y0, y1, 4)[1:-1]], m)
    for bx in (x0 + 10, x1 - 10):
        timber(ic, (bx, y0 + 2), (bx, y1 - 2), 16, "#8a6440", "#4e3522")
    tint(ic, ic.mask("rectangle", (x1 - (x1 - x0) * 0.3, y0, x1 + 20, y1)), m, (0, 0, 0), 0.25, 10)
    ic.outline(lid + [(x0, y1), (x1, y1), (x1, y0)], 4, (40, 26, 16, 170))
    ic.outline(front, 4, (40, 26, 16, 170))


def sack(ic: Icon, cx, base, w, h, c=("#d8cdb4", "#7e735e"), lean: float = 0) -> None:
    """Filled sack: slumped round body lit from the upper left, gathered neck tied with twine."""
    pts = []
    for a in np.linspace(0, 2 * math.pi, 48, endpoint=False):
        s, co = math.sin(a), math.cos(a)
        rx = w / 2 * (1 + 0.1 * math.sin(3 * a + 1))
        ry = h * 0.42
        y = base - h * 0.42 + s * ry
        if s > 0.6:  # flat where it sits
            y = min(y, base)
        pts.append((cx + co * rx + lean * (base - y) * 0.2, y))
    body = ic.poly_mask(pts)
    ic.fill(body, c[0], c[1], radial=(cx - w * 0.25, base - h * 0.7, w * 1.1), noise=0.16)
    tint(ic, ic.mask("ellipse", (cx - w * 0.1, base - h * 0.6, cx + w * 0.8, base + 10)), body, (20, 14, 8), 0.28, 12)
    for f in (-0.18, 0.12):
        ic.line([(cx + w * f, base - h * 0.78), (cx + w * f * 1.6, base - h * 0.2)], 3, (70, 58, 40, 90))
    nx = cx + lean * h * 0.2
    neck = [(nx - w * 0.14, base - h * 0.8), (nx - w * 0.1, base - h * 1.02), (nx - w * 0.2, base - h * 1.12),
            (nx + w * 0.02, base - h * 1.08), (nx + w * 0.2, base - h * 1.14), (nx + w * 0.12, base - h * 1.0),
            (nx + w * 0.15, base - h * 0.8)]
    ic.fill(ic.poly_mask(neck), c[0], c[1], radial=(nx - w * 0.1, base - h * 1.1, w * 0.5), noise=0.14)
    ic.outline(neck, 3, (60, 48, 32, 150))
    ic.line([(nx - w * 0.13, base - h * 0.96), (nx + w * 0.13, base - h * 0.95)], 6, (96, 72, 44))
    ic.outline(pts, 4, (56, 44, 30, 160))


def rope(ic: Icon, pts, width: int = 6) -> None:
    ic.line(pts, width + 4, (50, 38, 24, 220))
    ic.line(pts, width, (176, 146, 100))



BASE = 872  # foot of the walls
GROUND = 918  # where the front props stand
HL, HR = 200, 800  # storehouse walls
EAVE = 520
APEX = (500, 190)
IRON = (40, 38, 36)


def roof(ic: Icon) -> None:
    """One broad gable: two shingled planes seen from the front, a bargeboard on each edge."""
    left = [(HL - 70, EAVE + 14), APEX, (APEX[0], EAVE + 14)]
    right = [(APEX[0], EAVE + 14), APEX, (HR + 70, EAVE + 14)]
    shingles(ic, left, "#8e6a50", "#4e3428", course=28, stagger=36, edge=0)
    rm = shingles(ic, right, "#7e5c46", "#40291f", course=28, stagger=36, edge=0)
    tint(ic, ic.poly_mask(right), rm, (0, 0, 0), 0.22, 20)
    for p0, p1 in (((HL - 76, EAVE + 18), (APEX[0] + 6, APEX[1] - 8)), ((APEX[0] - 6, APEX[1] - 8), (HR + 76, EAVE + 18))):
        timber(ic, p0, p1, 22, "#7c5a3c", "#45301e")
    ic.outline([(HL - 70, EAVE + 14), APEX, (HR + 70, EAVE + 14)], 5)


def gable(ic: Icon) -> None:
    """Boarded gable face under the roof with a small loft hatch and its hoist beam."""
    face = [(HL, EAVE), (APEX[0], APEX[1] + 44), (HR, EAVE)]
    gm = planks(ic, face, "#94704e", "#5a3e28", board=28)
    tint(ic, ic.mask("rectangle", (APEX[0] + 40, 200, HR, EAVE)), gm, (0, 0, 0), 0.25, 30)
    tint(ic, ic.mask("rectangle", (HL, EAVE - 40, HR, EAVE)), gm, (0, 0, 0), 0.35, 14)
    hx0, hx1, hy0, hy1 = APEX[0] - 40, APEX[0] + 40, 330, 430
    hatch = ic.mask("rectangle", (hx0, hy0, hx1, hy1))
    ic.fill(hatch, "#261c14", "#0e0906", (hy0, hy1), noise=0.1)
    with ic.clipped(hatch):
        sack(ic, APEX[0], hy1 + 6, 70, 60, c=("#7c6a4c", "#3a2e1e"))
    for x in (hx0 - 6, hx1 + 6):
        timber(ic, (x, hy0 - 8), (x, hy1 + 6), 14, "#7c5a3c", "#4a3220")
    timber(ic, (hx0 - 14, hy1 + 8), (hx1 + 14, hy1 + 8), 14, "#7c5a3c", "#4a3220")
    timber(ic, (APEX[0] - 10, 290), (APEX[0] + 120, 290), 20, "#8a6444", "#4e3522")  # hoist beam
    rope(ic, [(APEX[0] + 108, 300), (APEX[0] + 110, 470)], 5)
    ic.draw.ellipse((APEX[0] + 100, 466, APEX[0] + 120, 486), outline=IRON + (255,), width=5)
    ic.outline(face, 5)


def walls(ic: Icon) -> None:
    """Plank walls framed by posts and a sill beam; a wide double door open on the sacks inside."""
    wall = [(HL, EAVE), (HR, EAVE), (HR, BASE), (HL, BASE)]
    wm = planks(ic, wall, "#8a664a", "#4a321f", board=32)
    tint(ic, ic.mask("rectangle", (HL, EAVE, HR, EAVE + 60)), wm, (0, 0, 0), 0.45, 14)   # under the eave
    tint(ic, ic.mask("rectangle", (600, EAVE, HR, BASE)), wm, (10, 4, 2), 0.3, 40)
    tint(ic, ic.mask("rectangle", (HL, BASE - 80, HR, BASE)), wm, (30, 36, 18), 0.28, 22)  # damp foot
    for x in (HL + 8, 360, 640, HR - 8):
        timber(ic, (x, EAVE), (x, BASE), 24, "#7a583a", "#45301e")
    timber(ic, (HL - 6, EAVE + 6), (HR + 6, EAVE + 6), 22, "#7a583a", "#45301e")
    stones(ic, (HL, BASE - 40, HR, BASE), "#9a8e7e", "#62584c", course=30, moss=0.1)
    # small shuttered windows either side
    for x0 in (250, 680):
        ic.rect((x0, 600, x0 + 60, 660), "#2c2420", "#161210", noise=0.06, edge=4)
        ic.line([(x0 + 30, 600), (x0 + 30, 660)], 5, (70, 50, 32))
        timber(ic, (x0 - 8, 594), (x0 + 68, 594), 12, "#7c5a3c", "#4a3220")
    # the open double door
    dx0, dx1, dy0 = 400, 600, 640
    door = ic.mask("rectangle", (dx0, dy0, dx1, BASE))
    ic.fill(door, "#241a12", "#0d0906", (dy0, BASE), noise=0.1)
    with ic.clipped(door):
        sack(ic, 450, BASE + 4, 96, 104, c=("#6e6048", "#30281a"))
        sack(ic, 548, BASE + 6, 90, 92, c=("#665840", "#2c2418"))
        sack(ic, 500, BASE - 70, 84, 80, c=("#5e5038", "#282014"))
        tint(ic, ic.mask("rectangle", (dx0, dy0, dx1, dy0 + 80)), None, (0, 0, 0), 0.6, 18)
    timber(ic, (dx0 - 12, dy0 - 8), (dx1 + 12, dy0 - 8), 20, "#7c5a3c", "#4a3220")
    for leaf in ([(dx0 - 8, dy0 + 4), (dx0 - 70, dy0 + 22), (dx0 - 70, BASE - 4), (dx0 - 8, BASE)],
                 [(dx1 + 8, dy0 + 4), (dx1 + 70, dy0 + 22), (dx1 + 70, BASE - 4), (dx1 + 8, BASE)]):
        planks(ic, leaf, "#7a5c40", "#44321f", board=16)
        ic.outline(leaf, 4, (40, 26, 16, 170))
    ic.outline(wall, 5)


def ground(ic: Icon) -> None:
    """Beaten earth before the store."""
    top = [(12, BASE - 10), (1012, BASE - 10), (1012, GROUND + 30), (12, GROUND + 30)]
    ic.fill(ic.poly_mask(top), "#9a8466", "#6a5840", (BASE - 10, GROUND + 30), noise=0.22, chroma=0.05)
    tint(ic, ic.mask("rectangle", (20, BASE - 10, 1004, BASE + 14)), None, (0, 0, 0), 0.4, 10)  # wall contact
    ic.outline(top, 5)


def sacks_heap(ic: Icon) -> None:
    """Grain and biscuit sacks heaped on the right, the purveyor's day of buying."""
    tint(ic, ic.mask("ellipse", (720, GROUND - 40, 1010, GROUND + 26)), None, (0, 0, 0), 0.45, 14)
    sack(ic, 790, GROUND, 110, 122, c=("#d0b484", "#76583a"))
    sack(ic, 905, GROUND + 2, 112, 116, c=("#dcd2bc", "#827a64"), lean=-0.2)
    sack(ic, 850, GROUND - 92, 100, 104, c=("#c8a674", "#6e5230"), lean=0.25)
    sack(ic, 960, GROUND - 70, 80, 84, c=("#d8cdb4", "#7e735e"))


def front_left(ic: Icon) -> None:
    """One standing cask and a sack beside it on the left."""
    tint(ic, ic.mask("ellipse", (20, GROUND - 30, 300, GROUND + 24)), None, (0, 0, 0), 0.4, 12)
    cask(ic, 70, 770, 170, GROUND - 4, wood=("#a87a50", "#4e3420"))
    sack(ic, 236, GROUND + 2, 96, 104, c=("#c8a674", "#6e5230"), lean=0.3)


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade["mute"] = 0.9
    roof(ic)
    gable(ic)
    walls(ic)
    ground(ic)
    front_left(ic)
    sacks_heap(ic)
