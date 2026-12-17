"""Farm and Fishery Cost (building group `farms`): a bound wheat sheaf with a fish laid across its foot.

The sheaf (heraldic "garb" silhouette: a fan of ripe ears, a narrow waist bound with a twisted cord,
the cut stalks splayed at the foot) stands for every crop farm, orchard and herd of the group; the
silver sea fish lying diagonally across its foot stands for the fishing villages and fisheries.
Light from the upper left. The shared finish adds the outline, the halo and the coin stack.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon, rgb

SEED = 11

BX, BY = 520, 560          # centre of the binding cord (the sheaf's waist)
FOOT_Y = 845               # front of the splayed foot
LIGHT = np.array([-0.6, -0.8])   # direction towards the light (upper left)


# ---------------------------------------------------------------- generic helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def subtract(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.subtract(a, b)


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch kept inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def layer_into(ic: Icon, paint, clip: Image.Image | None = None) -> None:
    """Paint semi-transparent strokes on a scratch layer and blend them, optionally inside ``clip``."""
    lay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    paint(ImageDraw.Draw(lay))
    if clip is not None:
        c = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        c.paste(lay, (0, 0), clip)
        lay = c
    ic.image.alpha_composite(lay)


def fill_axis(ic: Icon, mask: Image.Image, stops, p0, p1, noise: float = 0.16, chroma: float = 0.08) -> None:
    """Multi-stop gradient along the direction p0 -> p1 (any angle), painted inside ``mask``."""
    box = mask.getbbox()
    if not box:
        return
    x0, y0, x1, y1 = box
    yy, xx = np.mgrid[y0:y1, x0:x1]
    vx, vy = p1[0] - p0[0], p1[1] - p0[1]
    t = np.clip(((xx - p0[0]) * vx + (yy - p0[1]) * vy) / max(vx * vx + vy * vy, 1e-6), 0, 1)
    ts = [s[0] for s in stops]
    cols = np.array([rgb(s[1]) for s in stops])
    lay = np.stack([np.interp(t, ts, cols[:, c]) for c in range(3)], -1)
    lay = lay * (1 + noise * ic.noise[y0:y1, x0:x1])[..., None] * (1 + chroma * ic.chroma[y0:y1, x0:x1])
    img = Image.fromarray(np.clip(lay, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    ic.image.paste(img, (x0, y0), mask.crop(box))


def ellipse_pts(c, ang: float, a: float, b: float, n: int = 16, point: float = 0.0):
    """Ellipse (or, with ``point`` > 0, a grain shape pointed towards +x) turned by ``ang``."""
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for th in np.linspace(0, 2 * math.pi, n, endpoint=False):
        x, y = a * math.cos(th), b * math.sin(th) * (1 - point * math.cos(th))
        out.append((c[0] + x * ca - y * sa, c[1] + x * sa + y * ca))
    return out


def scaled(color, f: float):
    c = rgb(color) * f
    return tuple(int(min(255, v)) for v in c)


# ---------------------------------------------------------------- the sheaf
def ear(ic: Icon, base, deg: float, length: float, width: float, droop: float = 0.0, tone: float = 1.0,
        kernels: int = 8) -> Image.Image:
    """One ripe wheat ear: two rows of plump kernels along a curving spine, lit from the upper left."""
    a = math.radians(deg)
    d = np.array([math.cos(a), math.sin(a)])
    b = np.array(base, float)

    def P(t):
        return b + d * length * t + np.array([0.0, droop * length * t * t])

    def T(t):
        v = d * length + np.array([0.0, 2 * droop * length * t])
        return v / np.linalg.norm(v)

    ks = []
    n = 2 * kernels
    for k in range(n):
        t = 0.05 + 0.88 * k / (n - 1)
        s = 1 if k % 2 else -1
        w = width * 0.5 * max(math.sin(math.pi * (0.10 + t * 0.78)) ** 0.45, 0.45) * (1 - 0.3 * t)
        tg = T(t)
        nm = np.array([-tg[1], tg[0]])
        c = P(t) + nm * s * w * 0.40
        ang = math.atan2(tg[1], tg[0]) + s * math.radians(24)
        ka = length / kernels * 0.62
        kb = w * 0.52
        ks.append((c, ang, ka, kb))
    m = Image.new("L", (SIZE, SIZE), 0)
    md = ImageDraw.Draw(m)
    for c, ang, ka, kb in ks:
        md.polygon(ellipse_pts(c, ang, ka, kb, 18, 0.45), fill=255)
    spine = [tuple(P(t)) for t in np.linspace(0.0, 0.9, 12)]
    md.line(spine, fill=255, width=int(width * 0.35))
    # the ear casts a soft shadow down and right onto the ears and stalks already painted behind it
    ic.shade(m.transform(m.size, Image.AFFINE, (1, 0, -12, 0, 1, -16)), (40, 16, 0), 0.5, blur=9)
    # body: pale gold lit side to deep amber away from the light
    xs0, ys0, xs1, ys1 = m.getbbox()
    lit = scaled("#ffd66c", tone)
    mid = scaled("#d98a22", tone)
    dark = scaled("#5c2e06", tone)
    p0 = (xs0 + (xs1 - xs0) * 0.15, ys0 + (ys1 - ys0) * 0.1)
    p1 = (xs1, ys1)
    fill_axis(ic, m, [(0, lit), (0.5, mid), (1, dark)], p0, p1, noise=0.18)

    def kernel_detail(dr: ImageDraw.ImageDraw) -> None:
        for c, ang, ka, kb in ks:
            pts = ellipse_pts(c, ang, ka, kb, 20, 0.45)
            ca, sa = math.cos(ang), math.sin(ang)
            far = []
            for i, th in enumerate(np.linspace(0, 2 * math.pi, 20, endpoint=False)):
                nx, ny = math.cos(th) / ka, math.sin(th) / kb
                wx, wy = nx * ca - ny * sa, nx * sa + ny * ca
                if wx * LIGHT[0] + wy * LIGHT[1] < -0.1 * math.hypot(wx, wy):
                    far.append(pts[i])
            if len(far) > 1:
                dr.line(far, fill=(70, 38, 8, 150), width=6)
            hc = (c[0] + LIGHT[0] * kb * 0.35, c[1] + LIGHT[1] * kb * 0.35)
            dr.polygon(ellipse_pts(hc, ang, ka * 0.5, kb * 0.32, 12), fill=(255, 246, 205, 95))
        dr.line(spine[1:], fill=(90, 52, 12, 70), width=4)

    layer_into(ic, kernel_detail, m)
    return m


def stalk_paths():
    """Straight stalks: band position -> foot (lower fan). Returned as (band_x, foot_x, foot_y)."""
    out = []
    n = 34
    for j in range(n):
        u = j / (n - 1) - 0.5
        bx = BX + u * 96
        fx = BX + 4 + u * 330
        fy = FOOT_Y - 34 * (2 * u) ** 2
        out.append((bx, fx, fy))
    return out


def sheaf(ic: Icon, rnd) -> None:
    # ---- ear layout: (phi = lean from vertical in degrees, layer 0 back .. 2 front)
    ears = []
    for layer, phis in ((0, (-74, -52, -30, -8, 12, 34, 56)),
                        (1, (-63, -41, -19, 3, 24, 46, 68)),
                        (2, (-40, -20, 0, 18, 37))):
        for phi in phis:
            phi = phi + rnd(-2.5, 2.5)
            r = math.radians(phi)
            rs = 74 + 100 * math.cos(r) ** 2 - 20 * layer + rnd(-8, 8)
            base = (BX + 2 + math.sin(r) * rs * 1.25, BY - 32 - math.cos(r) * rs)
            ears.append(dict(phi=phi, layer=layer, base=base,
                             deg=-90 + phi * 1.22, droop=0.5 * (abs(phi) / 72) ** 1.6,
                             length=rnd(168, 186) * (1 + 0.03 * layer), width=rnd(70, 76)))

    # ---- stalks: the upper ones from the waist to each ear, the lower fan to the foot
    lower = stalk_paths()
    bundle = Image.new("L", (SIZE, SIZE), 0)
    bd = ImageDraw.Draw(bundle)
    for e in ears:
        bx = BX + e["phi"] * 0.55
        bd.line([(bx, BY), e["base"]], fill=255, width=17)
    for bx, fx, fy in lower:
        bd.line([(bx, BY), (fx, fy)], fill=255, width=17)
    bd.polygon([(BX - 50, BY - 30), (BX + 50, BY - 30), (BX + 50, BY + 30), (BX - 50, BY + 30)], fill=255)
    fill_axis(ic, bundle, [(0, "#eec062"), (0.45, "#c78f30"), (1, "#6e4410")], (BX - 190, BY), (BX + 170, BY),
              noise=0.2)

    def streaks(dr: ImageDraw.ImageDraw) -> None:
        for e in ears:
            bx = BX + e["phi"] * 0.55
            t = rnd(-1, 1)
            col = (255, 240, 190, int(t * 90)) if t > 0 else (70, 40, 8, int(-t * 110))
            dr.line([(bx, BY), e["base"]], fill=col, width=5)
        for bx, fx, fy in lower:
            t = rnd(-1, 1)
            col = (255, 240, 190, int(t * 100)) if t > 0 else (70, 40, 8, int(-t * 120))
            dr.line([(bx + rnd(-3, 3), BY), (fx, fy)], fill=col, width=int(rnd(4, 7)))
            dr.line([(bx + 5, BY), (fx + 6, fy)], fill=(60, 34, 6, 70), width=3)

    layer_into(ic, streaks, bundle)
    # core shadow on the right of the lower fan, deep shade pinching into the waist
    right = ic.poly_mask([(BX + 10, BY), (BX + 200, FOOT_Y + 20), (BX + 260, FOOT_Y + 20), (BX + 60, BY)])
    tint(ic, right, bundle, (40, 20, 0), 0.38, 30)
    waist = ic.mask("ellipse", (BX - 120, BY - 120, BX + 120, BY + 120))
    tint(ic, waist, bundle, (40, 20, 0), 0.30, 40)
    # cut stalk ends at the foot: small hollow ovals along the splayed edge
    def ends(dr: ImageDraw.ImageDraw) -> None:
        for bx, fx, fy in sorted(lower, key=lambda s: s[2]):
            ex, ey = fx + rnd(-3, 3), fy + rnd(-2, 4)
            dr.ellipse((ex - 9, ey - 6, ex + 9, ey + 6), fill=(236, 206, 132, 255))
            dr.ellipse((ex - 4, ey - 3, ex + 4, ey + 3), fill=(90, 58, 18, 230))
    layer_into(ic, ends)

    # ---- ears, back to front (back ones darker: they sit in the crown's shadow)
    crown = Image.new("L", (SIZE, SIZE), 0)
    for e in sorted(ears, key=lambda e: (e["layer"], abs(e["phi"]) * -1)):
        tone = (0.6, 0.82, 1.05)[e["layer"]]
        m = ear(ic, e["base"], e["deg"], e["length"], e["width"], e["droop"], tone)
        crown = union(crown, m)
    # the crown shades its own lower right and the stalks under it
    low_right = ic.poly_mask([(BX - 40, BY - 40), (BX + 320, BY - 120), (BX + 320, BY + 40), (BX - 40, BY + 40)])
    tint(ic, low_right, crown, (40, 18, 0), 0.22, 60)
    under = ic.mask("rectangle", (BX - 200, BY - 120, BX + 200, BY - 10))
    tint(ic, subtract(under, crown), bundle, (30, 14, 0), 0.35, 25)

    # ---- the binding: a twisted russet cord round the waist (front arc sags towards us)
    hw, th, sag = 68, 54, 14
    xs = np.linspace(BX - hw, BX + hw, 40)
    top = [(x, BY - th / 2 + sag * (1 - ((x - BX) / hw) ** 2)) for x in xs]
    bot = [(x, BY + th / 2 + sag * (1 - ((x - BX) / hw) ** 2)) for x in xs[::-1]]
    band = ic.poly_mask(top + bot)
    # cast shadow of the cord on the stalks below it
    shadow = band.transform(band.size, Image.AFFINE, (1, 0, -8, 0, 1, -20))
    tint(ic, subtract(shadow, band), bundle, (30, 12, 0), 0.55, 10)
    fill_axis(ic, band, [(0, "#c0663a"), (0.5, "#8a3a1c"), (1, "#3e160a")], (BX - hw, BY - 30), (BX + hw, BY + 30),
              noise=0.15)

    def twist(dr: ImageDraw.ImageDraw) -> None:
        x = BX - hw - 20
        while x < BX + hw + 20:
            y0 = BY - th / 2 + sag * (1 - ((x - BX) / hw) ** 2)
            dr.line([(x, y0 - 4), (x + 22, y0 + th + 4)], fill=(30, 8, 0, 170), width=7)
            dr.line([(x + 8, y0 - 4), (x + 26, y0 + th * 0.55)], fill=(255, 196, 150, 110), width=5)
            x += 19

    layer_into(ic, twist, band)
    tint(ic, ic.mask("rectangle", (BX - hw, BY - 40, BX + hw, BY - 6)), band, (255, 220, 180), 0.18, 6)



# ---------------------------------------------------------------- the fish
def translucent(ic: Icon, mask: Image.Image, alpha: float, paint) -> None:
    """Run ``paint()`` and keep only ``alpha`` of it inside ``mask`` (fins: the straw shows through)."""
    before = ic.image.copy()
    paint()
    m = mask.point(lambda v: int(v * alpha))
    ic.image.paste(Image.composite(ic.image, before, m), (0, 0))


def fish(ic: Icon, snout, length: float, deg: float, bend: float = 0.05) -> None:
    """Silver sea fish lying on its side: steel-blue back, silver flank, pale belly, forked tail.

    Local frame: x from the snout (0) to the tail tip (L), y down; ``bend`` curls the tail up a little.
    """
    L = length
    H = 0.125 * L          # half the body height at its deepest
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    ox, oy = snout

    def R(pts):
        out = []
        for x, y in pts:
            y = y - bend * L * (x / L) ** 2
            out.append((ox + x * ca - y * sa, oy + x * sa + y * ca))
        return out

    body_len = 0.84 * L
    ctrl_u = [0, 0.03, 0.10, 0.22, 0.38, 0.55, 0.70, 0.84, 1.0]
    top_h = [0.05, 0.42, 0.76, 0.96, 1.0, 0.88, 0.60, 0.34, 0.28]
    bot_h = [0.10, 0.48, 0.78, 0.86, 0.84, 0.72, 0.50, 0.30, 0.26]

    def back(x):
        return -H * float(np.interp(x / body_len, ctrl_u, top_h))

    def belly(x):
        return H * float(np.interp(x / body_len, ctrl_u, bot_h))

    us = np.linspace(0, 1, 48)
    outline = [(u * body_len, back(u * body_len)) for u in us] + [(u * body_len, belly(u * body_len)) for u in us[::-1]]
    body = R(outline)
    body_m = ic.poly_mask(body)

    # cast shadow onto the stalks (down and right of the fish)
    sh = ic.poly_mask([(x + 14, y + 24) for x, y in body])
    ic.shade(sh, (25, 12, 0), 0.55, blur=18)

    def fin(pts, root, edge, dark="#4f5856", lit="#d2c2a6", alpha=0.88, rays=7):
        m = ic.poly_mask(R(pts))
        r0, r1 = R([root, edge])

        def paint():
            fill_axis(ic, m, [(0, dark), (1, lit)], r0, r1, noise=0.14)

            def strokes(dr):
                n = len(pts)
                for f in np.linspace(0.08, 0.92, rays):
                    i = f * (n - 1)
                    p = np.array(pts[int(i)]) + (np.array(pts[min(int(i) + 1, n - 1)]) - np.array(pts[int(i)])) * (i % 1)
                    q0, q1 = R([root, tuple(p)])
                    q0 = (q0[0] + (q1[0] - q0[0]) * 0.1, q0[1] + (q1[1] - q0[1]) * 0.1)
                    dr.line([q0, q1], fill=(34, 40, 42, 110), width=3)
            layer_into(ic, strokes, m)
        translucent(ic, m, alpha, paint)
        return m

    # tail: peduncle into two lobes with a shallow fork (curved edges)
    pd = body_len - 8
    up = [(pd, -0.32 * H)] + [(pd + (L - pd) * t, -0.32 * H - 1.05 * H * t ** 1.3) for t in np.linspace(0.15, 1, 6)]
    notch = [(L - 0.012 * L, -0.6 * H), (0.945 * L, -0.08 * H), (0.945 * L, 0.08 * H), (L - 0.012 * L, 0.6 * H)]
    lo = [(pd + (L - pd) * t, 0.30 * H + 0.98 * H * t ** 1.3) for t in np.linspace(1, 0.15, 6)] + [(pd, 0.30 * H)]
    tail = up + notch + lo
    tm = ic.poly_mask(R(tail))
    t0, t1 = R([(pd, 0), (L, 0)])

    def paint_tail():
        fill_axis(ic, tm, [(0, "#3e5258"), (0.6, "#8c938e"), (1, "#c7bda6")], t0, t1, noise=0.16)

        def tail_rays(dr):
            for f in np.linspace(-1.25, 1.25, 11):
                q0, q1 = R([(pd + 10, f * 0.24 * H), (L * 0.985 - abs(f) * 0.01 * L, f * H)])
                dr.line([q0, q1], fill=(30, 38, 42, 120), width=3)
        layer_into(ic, tail_rays, tm)
    translucent(ic, tm, 0.92, paint_tail)

    # dorsal and anal fins behind the body
    dx = [0.37 * L, 0.42 * L, 0.47 * L, 0.53 * L, 0.585 * L]
    fin([(dx[0], back(dx[0]) + 0.15 * H), (dx[1], back(dx[1]) - 0.62 * H), (dx[2], back(dx[2]) - 0.58 * H),
         (dx[3], back(dx[3]) - 0.38 * H), (dx[4], back(dx[4]) - 0.12 * H), (dx[4] + 0.02 * L, back(dx[4]) + 0.2 * H)],
        (0.47 * L, back(0.47 * L) + 0.2 * H), (0.45 * L, back(0.45 * L) - 0.6 * H))
    ax = [0.60 * L, 0.64 * L, 0.70 * L, 0.745 * L]
    fin([(ax[0], belly(ax[0]) - 0.2 * H), (ax[1], belly(ax[1]) + 0.40 * H), (ax[2], belly(ax[2]) + 0.36 * H),
         (ax[3], belly(ax[3]) + 0.12 * H), (ax[3] + 0.01 * L, belly(ax[3]) - 0.2 * H)],
        (0.67 * L, belly(0.67 * L) - 0.1 * H), (0.67 * L, belly(0.67 * L) + 0.4 * H), rays=5)

    # body: dark steel-blue back, silver flank, warm pale belly (gradient across the body)
    b0, b1 = R([(0.35 * L, -H), (0.35 * L, H)])
    fill_axis(ic, body_m, [(0, "#1d4458"), (0.2, "#346a7e"), (0.42, "#9fb7bb"), (0.6, "#d8ddd4"),
                           (0.84, "#f4eedb"), (1, "#b7aa8c")], b0, b1, noise=0.12, chroma=0.06)
    # faint iridescence along the mid flank
    irid = ic.poly_mask(R([(0.2 * L, -0.05 * H), (0.5 * L, -0.12 * H), (0.8 * L, 0.0), (0.5 * L, 0.25 * H),
                           (0.2 * L, 0.3 * H)]))
    tint(ic, irid, body_m, (214, 168, 196), 0.16, 24)
    # the tail end of the body turns away from the light; the head end catches it
    tail_half = ic.poly_mask(R([(0.5 * L, -2 * H), (L, -2 * H), (L, 2 * H), (0.5 * L, 2 * H)]))
    tint(ic, tail_half, body_m, (16, 26, 36), 0.32, 60)
    head_top = ic.poly_mask(R([(0.0, -2 * H), (0.24 * L, -2 * H), (0.24 * L, -0.55 * H), (0.0, -0.3 * H)]))
    tint(ic, head_top, body_m, (12, 30, 44), 0.35, 16)

    # scales: soft rims open towards the head, texture only
    def scales(dr):
        step = 24
        for i, u in enumerate(np.arange(0.24 * L, 0.82 * L, step)):
            for v in np.arange(-H, H, step * 0.82):
                vv = v + (step * 0.41 if i % 2 else 0) + ic.random.uniform(-3, 3)
                (cx, cy), = R([(u + ic.random.uniform(-3, 3), vv)])
                r = 14
                dr.arc((cx - r, cy - r, cx + r, cy + r), deg - 75, deg + 75, fill=(24, 44, 56, 40), width=3)
                dr.arc((cx - r + 3, cy - r + 3, cx + r - 3, cy + r - 3), deg - 60, deg + 10,
                       fill=(255, 255, 245, 30), width=2)
    layer_into(ic, scales, body_m)
    # wet sheen along the upper flank and a core shadow along the belly
    sheen = ic.poly_mask(R([(0.12 * L, -0.30 * H), (0.30 * L, -0.56 * H), (0.62 * L, -0.42 * H),
                            (0.80 * L, -0.16 * H), (0.62 * L, -0.16 * H), (0.30 * L, -0.14 * H)]))
    tint(ic, sheen, body_m, (255, 253, 240), 0.62, 12)
    spark = ic.poly_mask(R([(0.26 * L, -0.40 * H), (0.40 * L, -0.48 * H), (0.46 * L, -0.40 * H),
                            (0.32 * L, -0.34 * H)]))
    tint(ic, spark, body_m, (255, 255, 255), 0.7, 6)
    low = ic.poly_mask(R([(0.05 * L, 0.62 * H), (0.6 * L, 0.56 * H), (0.84 * L, 0.3 * H), (0.84 * L, 2 * H),
                          (0.05 * L, 2 * H)]))
    tint(ic, low, body_m, (70, 52, 26), 0.38, 16)
    # lateral line
    ic.line(R([(0.23 * L, -0.20 * H), (0.45 * L, -0.13 * H), (0.70 * L, -0.03 * H), (0.83 * L, 0.0)]), 4,
            (34, 56, 64, 130))

    # head: gill cover with the shadow behind it, mouth, eye
    gx = 0.205 * L
    gill = R([(gx + 0.035 * L * math.cos(t), 0.9 * H * math.sin(t)) for t in np.linspace(-1.3, 1.25, 16)])
    behind = ic.poly_mask(gill + R([(gx + 0.035 * L * math.cos(t) + 0.05 * L, 0.9 * H * math.sin(t))
                                    for t in np.linspace(1.25, -1.3, 16)]))
    tint(ic, behind, body_m, (20, 36, 46), 0.30, 10)
    ic.line(gill, 6, (36, 46, 52, 190))
    ic.line(R([(gx - 0.035 * L + 0.03 * L * math.cos(t), 0.6 * H * math.sin(t)) for t in np.linspace(-0.9, 1.0, 10)]),
            3, (50, 62, 70, 90))
    gill_lit = ic.poly_mask(R([(0.04 * L, -0.45 * H), (0.16 * L, -0.80 * H), (0.21 * L, -0.40 * H),
                               (0.14 * L, 0.0)]))
    tint(ic, gill_lit, body_m, (255, 250, 232), 0.28, 14)
    ic.line(R([(0.0, 0.06 * H), (0.075 * L, 0.20 * H)]), 5, (36, 28, 28, 200))
    (ex, ey), = R([(0.082 * L, -0.30 * H)])
    er = 0.029 * L
    ic.fill(ic.mask("ellipse", (ex - er, ey - er, ex + er, ey + er)), "#ddd2a8", "#7a6638",
            span=(ey - er, ey + er), noise=0.05)
    pr = er * 0.72
    ic.fill(ic.mask("ellipse", (ex - pr + 2, ey - pr + 2, ex + pr + 2, ey + pr + 2)), "#141414", "#050505",
            noise=0.02)
    ic.shade(ic.mask("ellipse", (ex - pr * 0.6, ey - pr * 0.7, ex - pr * 0.05, ey - pr * 0.15)), (255, 255, 255),
             0.9)

    # pectoral and pelvic fins in front of the body
    fin([(0.245 * L, 0.02 * H), (0.29 * L, -0.02 * H), (0.36 * L, 0.18 * H), (0.42 * L, 0.46 * H),
         (0.39 * L, 0.56 * H), (0.30 * L, 0.36 * H), (0.25 * L, 0.24 * H)],
        (0.26 * L, 0.12 * H), (0.41 * L, 0.52 * H), alpha=0.8, rays=6)
    fin([(0.37 * L, belly(0.37 * L) - 0.12 * H), (0.41 * L, belly(0.41 * L) - 0.1 * H),
         (0.48 * L, belly(0.48 * L) + 0.32 * H), (0.43 * L, belly(0.43 * L) + 0.36 * H)],
        (0.39 * L, belly(0.39 * L) - 0.1 * H), (0.46 * L, belly(0.46 * L) + 0.34 * H), alpha=0.85, rays=4)


def draw(ic: Icon) -> None:
    ic.grade = {"mute": 0.87, "gamma": 0.84, "light": 0.14, "rim": 0.22, "soften": 1.0}
    rnd = ic.random.uniform
    sheaf(ic, rnd)
    fish(ic, (180, 806), 565, -21, bend=0.05)
