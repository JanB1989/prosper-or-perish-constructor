"""Schooling Cost, Paid by the Clergy (copay group ``schools``).

Subject: a hornbook (the school tablet of the 15th-18th centuries: an oak paddle holding a sheet
with the cross-row, the alphabet and the Lord's Prayer under a leaf of clear horn, framed by nailed
brass strips, a cord through the handle) leaning against a small stack of bound schoolbooks.

Distinct from vanilla's book stack (books good), its open book (literacy) and the mod's ledger
(Office) and printed sheets (Paper, Print and Dye Works): the hornbook with its handle and cord
carries the identity, the books only say "learning".

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/schools/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SEED = 11

LEATHER_DARK = (34, 20, 12)
GOLD = ("#e9c76a", "#9a6b1e")


# ---------------------------------------------------------------- small helpers
def union(*masks):
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a, b):
    return ImageChops.subtract(a, b)


def tint(ic, mask, clip, color, alpha, blur=0):
    """Blurred colour patch kept inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def paste_clipped(ic, lay, m):
    clipped = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clipped.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clipped)


def quad(ic, pts):
    return ic.poly_mask([tuple(p) for p in pts])


def darker(c, f):
    return tuple(int(v * f) for v in c)


def hexrgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


# ---------------------------------------------------------------- books
def page_block(ic, m, box, base=("#efe2bf", "#b9a479"), lines=True, vertical=False):
    """Cream page edges with fine page lines along the block."""
    x0, y0, x1, y1 = box
    ic.fill(m, base[0], base[1], (y0, y1), noise=0.08, chroma=0.04)
    if not lines:
        return
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    R = ic.random
    if vertical:
        x = x0 + 3
        while x < x1:
            d.line([(x, y0), (x, y1)], fill=(120, 96, 60, R.randint(40, 90)), width=2)
            x += R.uniform(5, 9)
    else:
        y = y0 + 3
        while y < y1:
            d.line([(x0, y), (x1, y + R.uniform(-1.5, 1.5))], fill=(120, 96, 60, R.randint(40, 90)), width=2)
            y += R.uniform(5, 9)
    paste_clipped(ic, lay, m)


def book(ic, x0, x1, y, th, cover, face="spine", depth=70, skew=26, end=True, edge_col=None, clasps=False,
         bands=5, label=None):
    """A book lying flat, seen from the front and a little above and to the left.

    ``y`` is the top of the front face, ``th`` its thickness. ``face`` = "spine" (rounded leather
    spine with raised bands toward the viewer) or "edge" (fore-edge: boards and page block).
    Returns the union mask of the book.
    """
    c = hexrgb(cover)
    hi = tuple(min(255, int(v * 1.45 + 18)) for v in c)
    lo = darker(c, 0.45)
    board = max(10, th * 0.13)
    # --- top face (cover board seen from above): back edge shifted right
    top = [(x0, y), (x1, y), (x1 + skew, y - depth), (x0 + skew, y - depth)]
    mt = quad(ic, top)
    ic.fill(mt, hi, c, (y - depth, y), noise=0.18, chroma=0.06)
    # blind-tooled frame on the cover
    ins = 0.16
    fr = [(x0 + (x1 - x0) * 0.06 + skew * (1 - ins), y - depth * ins), (x1 - (x1 - x0) * 0.06 + skew * (1 - ins), y - depth * ins),
          (x1 - (x1 - x0) * 0.06 + skew * ins, y - depth * (1 - ins)), (x0 + (x1 - x0) * 0.06 + skew * ins, y - depth * (1 - ins))]
    fr = [(p[0], p[1]) for p in fr]
    ic.overlay(lambda d: d.polygon(fr, outline=(*darker(c, 0.55), 150), width=4), mt)
    ic.overlay(lambda d: d.line([(fr[0][0] + 3, fr[0][1] + 4), (fr[1][0] + 3, fr[1][1] + 4)],
                                fill=(*hi, 110), width=3), mt)
    # front edge of the cover catches the light
    ic.line([(x0 + 4, y + 2), (x1 - 4, y + 2)], 5, (*hi, 150))
    masks = [mt]
    # --- right end (head or tail, in shade): board edges and page block
    if end:
        en = [(x1, y), (x1 + skew, y - depth), (x1 + skew, y - depth + th), (x1, y + th)]
        me = quad(ic, en)
        ic.fill(me, "#d8c79c", "#9a8458", (y - depth, y + th), noise=0.08, chroma=0.04)
        lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        yy = y + 3
        while yy < y + th:
            d.line([(x1, yy), (x1 + skew, yy - depth)], fill=(110, 86, 52, ic.random.randint(50, 100)), width=2)
            yy += ic.random.uniform(5, 9)
        paste_clipped(ic, lay, me)
        tb = quad(ic, [(x1, y), (x1 + skew, y - depth), (x1 + skew, y - depth + board), (x1, y + board)])
        bb = quad(ic, [(x1, y + th - board), (x1 + skew, y - depth + th - board), (x1 + skew, y - depth + th),
                       (x1, y + th)])
        ic.fill(union(tb, bb), lo, darker(c, 0.3), (y - depth, y + th), noise=0.18)
        tint(ic, me, me, (30, 18, 8), 0.22)
        masks.append(me)
    # --- front face
    fm = ic.mask("rectangle", (x0, y, x1, y + th))
    if face == "spine":
        # rounded spine: highlight band high, core shadow low
        ic.fill(fm, hi, lo, (y, y + th), noise=0.2, chroma=0.07)
        tint(ic, ic.mask("rectangle", (x0, y + th * 0.18, x1, y + th * 0.42)), fm, (255, 236, 200), 0.22, blur=th * 0.12)
        tint(ic, ic.mask("rectangle", (x0, y + th * 0.72, x1, y + th + 10)), fm, LEATHER_DARK, 0.45, blur=th * 0.12)
        # raised bands across the spine, gilt fillets beside them
        xs = np.linspace(x0, x1, bands + 2)[1:-1]
        for bx in xs:
            bx += ic.random.uniform(-6, 6)
            w = max(10, th * 0.10)
            tint(ic, ic.mask("rectangle", (bx - w / 2, y, bx, y + th)), fm, (255, 232, 196), 0.2)
            tint(ic, ic.mask("rectangle", (bx, y, bx + w / 2 + 3, y + th)), fm, LEATHER_DARK, 0.34)
            for gx in (bx - w / 2 - 7, bx + w / 2 + 7):
                ic.line([(gx, y + th * 0.12), (gx, y + th * 0.88)], 3, (233, 196, 104, 120))
        if label is not None:
            # title label in the second panel: darker leather with gilt rules
            lx0, lx1 = xs[0] + th * 0.15, xs[1] - th * 0.15
            lab = ic.mask("rectangle", (lx0, y + th * 0.2, lx1, y + th * 0.8))
            ic.fill(lab, label[0], label[1], (y, y + th), noise=0.15)
            tint(ic, ic.mask("rectangle", (lx0, y + th * 0.2, lx1, y + th * 0.38)), lab, (255, 236, 200), 0.2, blur=4)
            for yy in (y + th * 0.3, y + th * 0.5, y + th * 0.68):
                ic.line([(lx0 + 12, yy), (lx1 - 12 - ic.random.uniform(0, 30), yy)], 3, (233, 196, 104, 150))
        # gilt end rules
        for gx in (x0 + th * 0.12, x1 - th * 0.12):
            ic.line([(gx, y + th * 0.1), (gx, y + th * 0.9)], 3, (233, 196, 104, 140))
    else:
        # fore-edge: boards top and bottom, concave page block between, coloured edge
        ic.fill(fm, c, lo, (y, y + th), noise=0.18)
        pb = (x0 + 6, y + board, x1 - 8, y + th - board)
        sag = th * 0.10
        pts = [(pb[0], pb[1])]
        pts += [(pb[0] + (pb[2] - pb[0]) * t, pb[1]) for t in np.linspace(0, 1, 12)]
        pts += [(pb[2] - sag * math.sin(math.pi * t) * 0.6, pb[1] + (pb[3] - pb[1]) * t) for t in np.linspace(0, 1, 12)]
        pts += [(pb[0] + (pb[2] - pb[0]) * t, pb[3]) for t in np.linspace(1, 0, 12)]
        mp = ic.poly_mask(pts)
        ec = edge_col or ("#efe2bf", "#b9a479")
        page_block(ic, mp, pb, base=ec)
        # recess shadow under the top board, light on the lower board's lip
        tint(ic, ic.mask("rectangle", (pb[0], pb[1], pb[2], pb[1] + th * 0.18)), mp, (40, 24, 10), 0.45, blur=6)
        tint(ic, ic.mask("rectangle", (pb[0], pb[3] - 6, pb[2], pb[3])), mp, (40, 24, 10), 0.25, blur=3)
        ic.line([(x0 + 4, y + th - board + 3), (x1 - 4, y + th - board + 3)], 4, (*hi, 120))
        if clasps:
            for fx in (0.22, 0.74):
                cx = x0 + (x1 - x0) * fx
                cm = ic.mask("rectangle", (cx - th * 0.13, y + 4, cx + th * 0.13, y + th - 4))
                ic.fill(cm, GOLD[0], GOLD[1], (y, y + th), noise=0.15)
                tint(ic, ic.mask("rectangle", (cx - th * 0.13, y, cx - th * 0.02, y + th)), cm, (255, 246, 200), 0.35)
                tint(ic, ic.mask("rectangle", (cx + th * 0.05, y, cx + th * 0.14, y + th)), cm, (60, 36, 6), 0.4)
                ic.outline([(cx - th * 0.13, y + 4), (cx + th * 0.13, y + 4), (cx + th * 0.13, y + th - 4),
                            (cx - th * 0.13, y + th - 4)], 3, (60, 38, 10, 200))
                ic.ellipse((cx - 7, y + th * 0.5 - 7, cx + 7, y + th * 0.5 + 7), "#fff0b8", "#8a5e18", edge=2)
    masks.append(fm)
    # soft contact shadow along the bottom of the front face
    tint(ic, ic.mask("rectangle", (x0, y + th - 8, x1, y + th)), fm, LEATHER_DARK, 0.35, blur=4)
    return union(*masks)


# ---------------------------------------------------------------- hornbook
def hornbook(ic, ox, oy, deg, W=300, H=400, HL=230):
    """Oak hornbook with nailed brass frame and horn-covered lesson sheet; origin = top centre."""
    R = ic.random

    def T(pts):
        return ic.rotate(pts, (ox, oy), deg)

    def board_outline(dx=0.0, dy=0.0):
        r = W * 0.12
        pts = []
        # top edge with rounded corners
        for a in np.linspace(180, 270, 8):
            pts.append((-W / 2 + r + r * math.cos(math.radians(a)), r + r * math.sin(math.radians(a))))
        for a in np.linspace(270, 360, 8):
            pts.append((W / 2 - r + r * math.cos(math.radians(a)), r + r * math.sin(math.radians(a))))
        # right side down to the shoulder, concave shoulder into the handle
        hw = W * 0.19
        sr = W / 2 - hw          # concave shoulder: quarter circle from the panel edge into the handle
        for a in np.linspace(270, 180, 12):
            pts.append((W / 2 + sr * math.cos(math.radians(a)) * 1.0, H - sr * 0.0 + sr * 0.55 * (1 + math.sin(math.radians(a)))))
        # handle, slight taper, rounded end
        hw2 = W * 0.165
        pts.append((hw2, H + HL - hw2))
        for a in np.linspace(0, 180, 12):
            pts.append((hw2 * math.cos(math.radians(a)), H + HL - hw2 + hw2 * math.sin(math.radians(a))))
        pts.append((-hw2, H + HL - hw2))
        for a in np.linspace(0, -90, 12):
            pts.append((-W / 2 + sr * math.cos(math.radians(a)), H + sr * 0.55 * (1 + math.sin(math.radians(a)))))
        return [(x + dx, y + dy) for x, y in pts]

    # board thickness (right and lower side), drawn as an offset darker copy
    th = quad(ic, T(board_outline(16, 10)))
    ic.fill(th, "#5a3a20", "#2e1d10", (oy, oy + H + HL), noise=0.2)
    mb = quad(ic, T(board_outline()))
    ys = [p[1] for p in T(board_outline())]
    ic.fill(mb, "#a5662f", "#4a2a12", (min(ys), max(ys)), noise=0.24, chroma=0.08)
    # wood grain along the board
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(46):
        x = R.uniform(-W / 2, W / 2)
        y0 = R.uniform(-10, H + HL * 0.6)
        L = R.uniform(80, 260)
        wob = R.uniform(-6, 6)
        seg = T([(x, y0), (x + wob, y0 + L * 0.5), (x + wob * 0.4, y0 + L)])
        dark = R.random() < 0.6
        d.line(seg, fill=(54, 32, 16, R.randint(40, 90)) if dark else (240, 200, 150, R.randint(25, 55)),
               width=R.choice((2, 3, 4)))
    paste_clipped(ic, lay, mb)
    # worn, lit arris along the top and left edges (the board is a thick slab)
    rim_band = minus(mb, quad(ic, T(board_outline(9, 9))))
    tint(ic, rim_band, mb, (255, 226, 176), 0.4, blur=2)
    # light from the upper left: lit left edge, darker right side and handle end
    tint(ic, quad(ic, T([(-W / 2, 0), (-W / 2 + 26, 0), (-W / 2 + 26, H + HL), (-W / 2, H + HL)])), mb,
         (255, 230, 190), 0.28, blur=8)
    tint(ic, quad(ic, T([(W / 2 - 40, 0), (W / 2 + 10, 0), (W / 2 + 10, H + HL), (W / 2 - 40, H + HL)])), mb,
         (30, 16, 6), 0.35, blur=14)
    tint(ic, quad(ic, T([(-W, H + HL * 0.55), (W, H + HL * 0.55), (W, H + HL + 20), (-W, H + HL + 20)])), mb,
         (30, 16, 6), 0.3, blur=24)
    # handle hole with a red cord
    hx, hy = T([(0, H + HL - W * 0.18)])[0]
    hole = ic.mask("ellipse", (hx - 17, hy - 17, hx + 17, hy + 17))
    ic.fill(hole, "#1c120a", "#0c0805", (hy - 17, hy + 17), noise=0.05)
    # cord: a short loop out of the hole, hanging close beside the handle
    hy0 = H + HL - W * 0.18
    cord_pts = []
    for t in np.linspace(0, 1, 40):
        a = math.pi * 2 * t
        cord_pts.append((-W * 0.24 * math.sin(a / 2) - W * 0.06 * math.sin(a), hy0 + W * 0.30 * math.sin(a / 2) ** 1.6))
    cp = T(cord_pts)
    ic.line(cp, 20, (52, 10, 8))
    ic.line(cp, 12, (184, 44, 32))
    ic.line([(x - 2, y - 3) for x, y in cp[: len(cp) // 2]], 4, (240, 130, 100, 170))

    # brass frame and lesson sheet
    m_in = 0.10 * W
    fx0, fx1, fy0, fy1 = -W / 2 + m_in, W / 2 - m_in, m_in, H - m_in * 0.4
    frame = quad(ic, T([(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1)]))
    bw = W * 0.07
    sx0, sx1, sy0, sy1 = fx0 + bw, fx1 - bw, fy0 + bw, fy1 - bw
    sheet = quad(ic, T([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1)]))
    brass = minus(frame, sheet)
    sy = [p[1] for p in T([(fx0, fy0), (fx1, fy1)])]
    ic.fill(brass, "#f0cf78", "#8e6218", (min(sy), max(sy)), noise=0.18, chroma=0.05)
    # brass strips: lit top/left strips, darker bottom/right
    tint(ic, quad(ic, T([(fx0, fy0), (fx1, fy0), (sx1, sy0), (sx0, sy0)])), brass, (255, 248, 210), 0.3)
    tint(ic, quad(ic, T([(fx0, fy0), (sx0, sy0), (sx0, sy1), (fx0, fy1)])), brass, (255, 248, 210), 0.18)
    tint(ic, quad(ic, T([(sx1, sy0), (fx1, fy0), (fx1, fy1), (sx1, sy1)])), brass, (70, 40, 6), 0.35)
    tint(ic, quad(ic, T([(sx0, sy1), (sx1, sy1), (fx1, fy1), (fx0, fy1)])), brass, (70, 40, 6), 0.45)
    ic.outline(T([(fx0, fy0), (fx1, fy0), (fx1, fy1), (fx0, fy1)]), 4, (60, 36, 10, 200))
    # nail heads along the strips
    def nail(px, py):
        (nx, ny), = T([(px, py)])
        r = W * 0.024
        ic.fill(ic.mask("ellipse", (nx - r, ny - r, nx + r, ny + r)), "#fff2b8", "#6e4810",
                radial=(nx - r * 0.4, ny - r * 0.5, r * 1.8), noise=0.05)
    mid = bw / 2
    for t in np.linspace(0, 1, 5):
        nail(fx0 + mid + (fx1 - fx0 - 2 * mid) * t, fy0 + mid)
        nail(fx0 + mid + (fx1 - fx0 - 2 * mid) * t, fy1 - mid)
    for t in np.linspace(0, 1, 6)[1:-1]:
        nail(fx0 + mid, fy0 + mid + (fy1 - fy0 - 2 * mid) * t)
        nail(fx1 - mid, fy0 + mid + (fy1 - fy0 - 2 * mid) * t)

    # the lesson sheet: aged paper
    spts = T([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1)])
    ic.fill(sheet, "#f2dfae", "#c19f66", (min(p[1] for p in spts), max(p[1] for p in spts)), noise=0.1, chroma=0.05)
    tint(ic, quad(ic, T([(sx0, sy0 + (sy1 - sy0) * 0.6), (sx1, sy0 + (sy1 - sy0) * 0.45), (sx1, sy1), (sx0, sy1)])),
         sheet, (120, 80, 30), 0.18, blur=30)
    # rows of black-letter: cross-row first (red cross), then alphabet and prayer lines
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    rows = 6
    gap = (sy1 - sy0 - 30) / rows
    for r_ in range(rows):
        yb = sy0 + 26 + gap * (r_ + 0.72)
        big = r_ == 0
        gh = gap * (0.62 if big else 0.48)
        x = sx0 + 18
        right = sx1 - 16 - (R.uniform(0, 26) if r_ >= 3 else 0)
        if r_ == 0:
            # the cross that opens the cross-row
            cxr = x + gh * 0.35
            for seg in ([(cxr, yb - gh), (cxr, yb + 2)], [(cxr - gh * 0.34, yb - gh * 0.62), (cxr + gh * 0.34, yb - gh * 0.62)]):
                d.line(T(seg), fill=(168, 30, 22, 255), width=9)
            x += gh * 0.9
        while x < right - gh * 0.3:
            w = gh * R.uniform(0.45, 0.7)
            if R.random() < 0.12 and not big and r_ >= 3:
                x += gh * 0.45      # word space
                continue
            # one glyph: a stem plus a short stroke or bowl, black-letter weight
            stroke = (34, 24, 16, R.randint(200, 245))
            d.line(T([(x, yb - gh * R.uniform(0.75, 1.0)), (x + R.uniform(-2, 2), yb)]), fill=stroke, width=9 if big else 8)
            k = R.random()
            if k < 0.45:
                d.line(T([(x, yb - gh * 0.55), (x + w * 0.85, yb - gh * 0.62), (x + w * 0.85, yb)]), fill=stroke, width=8 if big else 7)
            elif k < 0.75:
                d.line(T([(x, yb), (x + w * 0.8, yb - gh * 0.1), (x + w * 0.8, yb - gh * 0.7)]), fill=stroke, width=8 if big else 7)
            else:
                d.line(T([(x, yb - gh * 0.75), (x + w * 0.8, yb - gh * 0.4)]), fill=stroke, width=4)
            x += w + gh * 0.22
        if r_ == 2:
            # a ruled line under the vowels before the prayer
            d.line(T([(sx0 + 14, yb + gap * 0.26), (sx1 - 14, yb + gap * 0.26)]), fill=(90, 60, 30, 120), width=3)
    paste_clipped(ic, lay, sheet)
    # the horn leaf: faint amber glaze, glossy streak, frame shadow on the sheet
    tint(ic, sheet, sheet, (200, 140, 50), 0.2)
    tint(ic, quad(ic, T([(sx0, sy0), (sx1, sy0), (sx1, sy0 + 26), (sx0, sy0 + 26)])), sheet, (60, 36, 10), 0.4, blur=8)
    tint(ic, quad(ic, T([(sx0, sy0), (sx0 + 22, sy0), (sx0 + 22, sy1), (sx0, sy1)])), sheet, (60, 36, 10), 0.3, blur=8)
    gl = T([(sx0 + (sx1 - sx0) * 0.08, sy0), (sx0 + (sx1 - sx0) * 0.42, sy0), (sx0, sy0 + (sy1 - sy0) * 0.55),
            (sx0, sy0 + (sy1 - sy0) * 0.32)])
    tint(ic, quad(ic, gl), sheet, (255, 252, 236), 0.34, blur=16)
    gl2 = T([(sx0 + (sx1 - sx0) * 0.56, sy0), (sx0 + (sx1 - sx0) * 0.66, sy0), (sx0 + (sx1 - sx0) * 0.08, sy1),
             (sx0, sy1), (sx0, sy1 - 30)])
    tint(ic, quad(ic, gl2), sheet, (255, 252, 236), 0.16, blur=10)
    ic.outline(T(board_outline()), 5, (40, 24, 12, 220))
    return union(th, mb)


# ---------------------------------------------------------------- the icon
def draw(icon):
    icon.grade = {"mute": 1.0, "gamma": 0.74, "light": 0.14, "rim": 0.2, "soften": 1.0}

    # stack of four schoolbooks behind, to the right (bottom first)
    b1 = book(icon, 360, 900, 690, 124, "#226a4e", face="spine", depth=48, skew=24, bands=4,
              label=("#8a2418", "#3e0e08"))
    b2 = book(icon, 384, 872, 590, 100, "#a5281a", face="edge", depth=46, skew=24, clasps=True,
              edge_col=("#e0604a", "#902a1c"))
    b3 = book(icon, 366, 846, 504, 86, "#a8662a", face="spine", depth=44, skew=22, bands=3,
              label=("#22386a", "#0e1630"))
    b4 = book(icon, 396, 800, 434, 70, "#24448e", face="edge", depth=42, skew=22, edge_col=("#f0cc6a", "#a87a22"))
    books = union(b1, b2, b3, b4)

    # cast shadow of the hornbook on the books (it stands in front, light from the upper left)
    ox, oy, deg = 420, 190, 13
    W, H, HL = 330, 420, 250
    shadow_pts = icon.rotate([(-W / 2 + 40, 0), (W / 2 + 40, 0), (W / 2 + 40, H + HL), (-W / 2 + 40, H + HL)],
                             (ox + 46, oy + 10), deg)
    tint(icon, icon.poly_mask(shadow_pts), books, (20, 10, 4), 0.55, blur=22)

    hornbook(icon, ox, oy, deg, W, H, HL)
