"""Paper, Print and Dye Works (copay group learned_crafts): modifier icon subject.

A stack of freshly printed sheets (two columns of black letter, red heading and initials) and a
glazed earthenware pot of indigo dye with a stirring stick and blue runs down its side.

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/learned_crafts/draw.py

Local helpers: a small orthographic projection (world x right, y away from the viewer, z up), a
lit ``lathe`` (per-pixel diffuse + glaze specular for turned vessels), ``sheet_stack`` and
``print_page`` (text columns, rubric heading and initials).
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SEED = 11
SIZE = 1024

S, C = 0.66, 0.75          # camera elevation ~41 deg: depth x S, height x C on screen
OX, OY = 470, 640          # screen position of the world origin
LIGHT = np.array([-0.55, 0.62, 0.56])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
LINE = (40, 28, 20, 200)


# ---------------------------------------------------------------- small helpers
def P(x, y, z=0.0):
    return (OX + x, OY - y * S - z * C)


def to_world(cx, cy, yaw, u, v):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return (cx + u * c - v * s, cy + u * s + v * c)


def union(*masks):
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a, b):
    return ImageChops.subtract(a, b)


def tint(ic, mask, clip, color, alpha, blur=0):
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def paint(ic, mask, arr, noise=0.12, chroma=0.06):
    """Paste a per-pixel RGB array through ``mask``, with the canvas' painterly noise."""
    arr = arr * (1 + noise * ic.noise)[..., None] * (1 + chroma * ic.chroma)
    lay = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    ic.image.paste(lay, (0, 0), mask)


def ramp(v, stops):
    """Map v (0..1 array) through colour stops [(pos, '#hex'), ...]."""
    pos = np.array([p for p, _ in stops])
    cols = np.array([[int(c.lstrip('#')[i:i + 2], 16) for i in (0, 2, 4)] for _, c in stops], float)
    out = np.empty(v.shape + (3,))
    for k in range(3):
        out[..., k] = np.interp(v, pos, cols[:, k])
    return out


# ---------------------------------------------------------------- turned vessel
def lathe(ic, cx, base_y, H, knots, stops, spec=0.55, shine=28, bounce=0.18):
    """Vertical solid of revolution standing at screen point (cx, base_y): knots = [(t, r)],
    t 0 (foot) .. 1 (lip). Returns (body mask, profile function, centre-y function)."""
    ts = np.linspace(0, 1, 240)
    rs = np.interp(ts, [k[0] for k in knots], [k[1] for k in knots])
    kern = np.exp(-0.5 * (np.arange(-30, 31) / 10.0) ** 2)
    pad = np.concatenate([np.full(30, rs[0]), rs, np.full(30, rs[-1])])
    rs = np.convolve(pad, kern / kern.sum(), mode="valid")      # smooth profile: no shading bands at knots
    m = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(m)
    for t, r in zip(ts, rs):
        yc = base_y - t * H * C
        d.ellipse((cx - r, yc - r * S, cx + r, yc + r * S), fill=255)
    X, Y = ic._xx.astype(float), ic._yy.astype(float)
    t = np.clip((base_y - Y) / (H * C), 0, 1)
    for _ in range(3):                      # the front surface lies r*S*sin(phi) below the ring centre
        r = np.interp(t, ts, rs)
        u = np.clip((X - cx) / np.maximum(r, 1), -0.999, 0.999)
        sphi = np.sqrt(1 - u * u)
        t = np.clip((base_y - Y + r * S * sphi) / (H * C), 0, 1)
    dr = np.interp(t, ts, np.gradient(rs, ts)) / H
    k = -dr                                 # surface slope -> vertical normal component
    n = np.stack([u, -S * sphi + C * k, C * sphi + S * k], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    diff = np.clip(n @ LIGHT, 0, 1)
    h = LIGHT + np.array([0, 0, 1.0])
    h /= np.linalg.norm(h)
    sp = np.clip(n @ h, 0, 1) ** shine * spec
    v = 0.10 + 0.90 * diff
    col = ramp(v, stops)
    col += bounce * 255 * np.clip((u - 0.62) / 0.38, 0, 1)[..., None] ** 2 * np.array([0.55, 0.38, 0.25])
    col += sp[..., None] * np.array([255, 246, 228])
    paint(ic, m, col, noise=0.045, chroma=0.04)

    def prof(tt):
        return float(np.interp(tt, ts, rs))

    def yc(tt):
        return base_y - tt * H * C

    return m, prof, yc


# ---------------------------------------------------------------- paper
def sheet_quad(cx, cy, w, d, yaw, z):
    c = [(-w / 2, d / 2), (w / 2, d / 2), (w / 2, -d / 2), (-w / 2, -d / 2)]   # BL BR FR FL
    return [P(*to_world(cx, cy, yaw, u, v), z) for u, v in c]


def sheet_stack(ic, cx, cy, z0, w, d, h, yaw, n=5, jitter=9):
    """A loose stack of paper: n bundles, each slightly shifted, edges striped by the sheets.
    Returns the top quad and the union mask of the stack."""
    zs = np.linspace(z0, z0 + h, n + 1)
    allm = Image.new("L", (SIZE, SIZE), 0)
    hi = None
    for i in range(n):
        dx, dy = ic.random.uniform(-jitter, jitter), ic.random.uniform(-jitter, jitter)
        yw = yaw + ic.random.uniform(-1.8, 1.8)
        lo = sheet_quad(cx + dx, cy + dy, w, d, yw, zs[i])
        hi = sheet_quad(cx + dx, cy + dy, w, d, yw, zs[i + 1])
        front = [hi[3], hi[2], lo[2], lo[3]]
        fm = ic.poly_mask(front)
        ic.fill(fm, "#e4cf9e", "#ad9060", (hi[3][1], lo[2][1]), noise=0.1)
        side_l = [hi[0], hi[3], lo[3], lo[0]]
        sm = ic.poly_mask(side_l)
        ic.fill(sm, "#f4e3b8", "#d2b884", (hi[0][1], lo[3][1]), noise=0.1)

        def lines(dr, lo=lo, hi=hi):
            k = 6
            for j in range(1, k):
                f = j / k + ic.random.uniform(-0.04, 0.04)
                a = (hi[3][0] + (lo[3][0] - hi[3][0]) * f, hi[3][1] + (lo[3][1] - hi[3][1]) * f)
                b = (hi[2][0] + (lo[2][0] - hi[2][0]) * f, hi[2][1] + (lo[2][1] - hi[2][1]) * f)
                c0 = (hi[0][0] + (lo[0][0] - hi[0][0]) * f, hi[0][1] + (lo[0][1] - hi[0][1]) * f)
                dr.line([c0, a, b], fill=(118, 98, 70, 130), width=2)
        ic.overlay(lines, union(fm, sm))
        ic.outline(front, 3, (70, 56, 40, 170))
        ic.outline(side_l, 3, (70, 56, 40, 150))
        tm = ic.poly_mask(hi)
        ic.fill(tm, "#f9e8bc", "#dabd86", radial=(hi[0][0], hi[0][1], w * 1.3), noise=0.08)
        ic.outline(hi, 3, (70, 56, 40, 170))
        # each bundle shades the one below near its front edge
        if i:
            tint(ic, ic.poly_mask([lo[3], lo[2], (lo[2][0], lo[2][1] + 12), (lo[3][0], lo[3][1] + 12)]),
                 None, (40, 30, 18), 0.3, 4)
        allm = union(allm, fm, sm, tm)
    return hi, allm


def print_page(ic, q, ink=(40, 32, 28, 240), red=(176, 36, 24, 250)):
    """Early printed page on quad q (BL BR FR FL): red heading, two columns of black letter with
    red initials, wide margins. a runs across the page, b from its head (far) to its foot (near)."""
    BL, BR, FR, FL = [np.array(p, float) for p in q]

    def at(a, b):
        p = BL + a * (BR - BL) + b * (FL - BL)
        return (float(p[0]), float(p[1]))

    def bar(a0, a1, b0, b1):
        return [at(a0, b0), at(a1, b0), at(a1, b1), at(a0, b1)]

    pitch, thick = 0.058, 0.03
    span = 3                                                              # an initial is three lines tall

    def paint_(d):
        d.polygon(bar(0.22, 0.78, 0.075, 0.12), fill=red)                # rubric heading
        for col0, col1, inits in ((0.11, 0.47, (0.165,)), (0.53, 0.89, (0.165 + 6 * 0.058,))):
            b = 0.165
            k = 0
            while b < 0.9:
                end = col1
                if ic.random.random() < 0.13 and k > 2:
                    end = col0 + (col1 - col0) * ic.random.uniform(0.3, 0.7)
                a0 = col0
                for ib in inits:
                    if ib - 0.001 <= b < ib + span * pitch - 0.001:
                        a0 = col0 + 0.135                                 # text wraps the initial
                d.polygon(bar(a0, end, b, b + thick), fill=ink)
                b += pitch
                k += 1
            for ib in inits:
                b0, b1 = ib - 0.006, ib + (span - 1) * pitch + thick + 0.006
                a1 = col0 + 0.11
                d.polygon(bar(col0, a1, b0, b1), fill=red)
                # the letter left in paper inside the red ground
                bm = (b0 + b1) / 2
                d.line([at(col0 + 0.03, b0 + 0.035), at(a1 - 0.03, b0 + 0.03)], fill=(238, 222, 186, 255), width=5)
                d.line([at((col0 + a1) / 2, b0 + 0.035), at((col0 + a1) / 2, b1 - 0.03)],
                       fill=(238, 222, 186, 255), width=6)
                d.line([at(col0 + 0.035, bm + 0.03), at((col0 + a1) / 2, b1 - 0.03)], fill=(238, 222, 186, 255),
                       width=4)

    ic.overlay(paint_)


# ---------------------------------------------------------------- drawing
def draw(ic):
    ic.grade.update({"mute": 1.0, "gamma": 0.78, "light": 0.12, "rim": 0.22, "soften": 1.0})

    # ---- stack of printed sheets, back right
    sx, sy, sw, sd, syaw = 45, 175, 420, 520, -11
    shq = sheet_quad(sx + 30, sy - 18, sw + 10, sd + 6, syaw, 0)
    top, stack = sheet_stack(ic, sx, sy, 0, sw, sd, 140, syaw, n=7, jitter=11)
    print_page(ic, top)
    tint(ic, ic.poly_mask([top[1], top[2], top[3]]), ic.poly_mask(top), (90, 70, 40), 0.14, 30)
    del shq

    # ---- dye pot, front left
    R, H = 175, 420
    pcx, pby = 265, 830
    # the pot's shadow falls on the stack's front face
    sh = ic.mask("ellipse", (pcx - R * 0.2, pby - 330, pcx + R * 1.7, pby - 40))
    tint(ic, sh, stack, (14, 8, 2), 0.42, 26)
    knots = [(0, 0.56 * R), (0.05, 0.72 * R), (0.2, 0.9 * R), (0.42, 1.0 * R), (0.6, 0.98 * R),
             (0.76, 0.86 * R), (0.85, 0.76 * R), (0.91, 0.75 * R), (0.96, 0.81 * R), (1.0, 0.84 * R)]
    stops = [(0.0, "#2a0c04"), (0.28, "#6c240e"), (0.58, "#b44a24"), (0.84, "#de7c48"), (1.0, "#f6bc92")]
    body, prof, yc = lathe(ic, pcx, pby, H, knots, stops, spec=0.55, shine=26)
    # shoulder groove and darker unglazed foot
    for tt, col, a in ((0.76, (60, 26, 6), 0.4), (0.72, (255, 220, 150), 0.14)):
        y = yc(tt)
        r = prof(tt)
        band = minus(ic.mask("ellipse", (pcx - r - 4, y - r * S - 6, pcx + r + 4, y + r * S + 6)),
                     ic.mask("ellipse", (pcx - r - 4, y - r * S - 18, pcx + r + 4, y + r * S - 6)))
        tint(ic, band, body, col, a, 2)
    tint(ic, ic.mask("rectangle", (0, yc(0.12), SIZE, SIZE)), body, (30, 12, 2), 0.4, 16)

    # mouth: inner wall, then the dye surface a little lower
    rl = prof(1.0)
    ty = yc(1.0)
    mouth = ic.mask("ellipse", (pcx - rl * 0.88, ty - rl * S * 0.88, pcx + rl * 0.88, ty + rl * S * 0.88))
    ic.fill(mouth, "#4a2408", "#180a02", radial=(pcx + rl * 0.5, ty - rl * S * 0.4, rl * 1.4), noise=0.15)
    ly = yc(0.95)
    rli = prof(0.95) * 0.87
    liquid = ic.intersect(ic.mask("ellipse", (pcx - rli, ly - rli * S, pcx + rli, ly + rli * S)), mouth)
    ic.fill(liquid, "#3f72dc", "#0b1a56", radial=(pcx - rli * 0.55, ly - rli * S * 0.5, rli * 1.75), noise=0.12,
            chroma=0.05)
    tint(ic, ic.mask("ellipse", (pcx - rli * 0.8, ly - rli * S * 0.6, pcx - rli * 0.05, ly - rli * S * 0.05)),
         liquid, (160, 200, 255), 0.5, 12)
    # lip: lit front rim, dark inner edge at the back
    ic.overlay(lambda dr: dr.arc((pcx - rl, ty - rl * S, pcx + rl, ty + rl * S), 20, 160,
                                 fill=(255, 222, 160, 210), width=7))
    ic.overlay(lambda dr: dr.arc((pcx - rl * 0.88, ty - rl * S * 0.88, pcx + rl * 0.88, ty + rl * S * 0.88),
                                 195, 345, fill=(40, 18, 4, 210), width=6))

    # blue runs down from the lip over the glaze: uneven width, a small bead at the end
    runs = []
    for phi, t_end, w0 in ((1.92, 0.50, 22), (1.42, 0.70, 15), (1.08, 0.56, 19), (2.38, 0.80, 12)):
        pts = []
        for tt in np.linspace(1.0, t_end, 36):
            r = prof(tt) + 2
            pts.append((pcx + r * math.cos(phi), yc(tt) + r * S * math.sin(phi), tt))
        runs.append((pts, w0))

    def width(f, w0):
        return w0 * (1.3 - 0.75 * f) if f < 0.88 else w0 * (0.64 + 1.2 * (f - 0.88))

    m = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(m)
    edges = []
    for pts, w0 in runs:
        n = len(pts)
        left = [(x - width(i / (n - 1), w0) / 2, y) for i, (x, y, _) in enumerate(pts)]
        right = [(x + width(i / (n - 1), w0) / 2, y) for i, (x, y, _) in enumerate(pts)]
        d.polygon(left + right[::-1], fill=255)
        x, y, _ = pts[-1]
        b = w0 * 0.46
        d.ellipse((x - b, y - b * 0.7, x + b, y + b * 1.15), fill=255)
        edges.append((left, right, (x, y, b)))
    # the lip itself is wet all round the front
    d.arc((pcx - rl - 2, ty - rl * S - 2, pcx + rl + 2, ty + rl * S + 2), 12, 168, fill=255, width=18)
    rm = ic.intersect(m, body)
    ic.fill(rm, "#2f62d8", "#0e2070", (ty, pby), noise=0.08)

    def run_light(dr):
        for left, right, (x, y, b) in edges:
            dr.line([(p[0] + 4, p[1]) for p in left[2:-3]], fill=(150, 192, 255, 200), width=4)
            dr.line([(p[0] - 3, p[1]) for p in right[2:]], fill=(6, 12, 46, 150), width=4)
            dr.ellipse((x - b * 0.55, y - b * 0.25, x - b * 0.05, y + b * 0.3), fill=(190, 214, 255, 220))
    with ic.clipped(rm):
        ic.overlay(run_light)
    ic.overlay(lambda dr: dr.arc((pcx - rl + 4, ty - rl * S + 4, pcx + rl - 4, ty + rl * S + 4), 40, 140,
                                 fill=(160, 200, 255, 190), width=4), rm)

    # stirring stick, leaning back to the upper left, wet blue at the dye
    p0 = (pcx + rli * 0.15, ly + 2)
    p1 = (pcx - 112, ty - 255)
    ic.line([p0, p1], 46, (34, 20, 10, 255))
    ic.line([p0, p1], 38, (128, 86, 48, 255))
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy)
    nx, ny = -dy / ln, dx / ln
    if nx > 0:
        nx, ny = -nx, -ny
    o = (nx * 8, ny * 8)
    ic.line([(p0[0] + o[0], p0[1] + o[1]), (p1[0] + o[0], p1[1] + o[1])], 9, (205, 160, 108, 230))
    o2 = (-nx * 9, -ny * 9)
    ic.line([(p0[0] + o2[0], p0[1] + o2[1]), (p1[0] + o2[0], p1[1] + o2[1])], 7, (60, 36, 18, 200))
    wet = (p0[0] + dx * 0.24, p0[1] + dy * 0.24)
    ic.line([p0, wet], 32, (32, 62, 160, 255))
    ic.line([(p0[0] + o[0], p0[1] + o[1]), (wet[0] + o[0], wet[1] + o[1])], 7, (130, 170, 245, 210))
    ic.fill(ic.intersect(ic.mask("ellipse", (p0[0] - 30, p0[1] - 13, p0[0] + 30, p0[1] + 13)), liquid),
            "#2c58bc", "#14286e", (p0[1] - 13, p0[1] + 13), noise=0.08)
