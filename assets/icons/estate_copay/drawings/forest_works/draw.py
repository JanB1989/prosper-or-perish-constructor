"""Co-payment modifier icon: Forest and Herd Works (group forest_works).

Lumber mills, sawmills, tar kilns, managed forest villages, stud farms, elephant kraal, ivory camp,
tannery mill. Subject: one big sawn log lying towards the back right, its pale cut end with growth
rings facing the viewer; a felling axe bitten into the log just behind the cut end, its handle
rising to the upper left; a horseshoe hangs from the handle on a leather thong (the herd works).

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/forest_works/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon, rgb

SEED = 23

# ---- geometry ---------------------------------------------------------------------------------
F = np.array([430.0, 660.0])          # centre of the cut face
R = 180.0                             # log radius at the face
TAPER = 0.92                          # radius at the back / at the face (a little perspective)
K_FACE = 0.62                         # foreshortening of the face along the log axis
L_LOG = 390.0                         # visible length of the log
A_LOG = math.radians(-18)             # log axis, rising to the back right
U = np.array([math.cos(A_LOG), math.sin(A_LOG)])   # along the log, towards the back
N = np.array([-U[1], U[0]])                        # across the log, pointing down (towards its underside)
B = F + L_LOG * U                     # centre of the hidden back end
RB = R * TAPER

A_HANDLE = math.radians(36)           # handle rises to the upper left
H = np.array([-math.cos(A_HANDLE), -math.sin(A_HANDLE)])   # along the handle, towards the butt
BIT = np.array([-math.sin(A_HANDLE), math.cos(A_HANDLE)])   # down the axe head, into the wood
SLIT_Y = 100.0                        # head local y of the wood surface
LH = 370.0                            # handle length beyond the eye


def radius_at(s: float) -> float:
    return R + (RB - R) * max(0.0, min(1.0, s / L_LOG))


# ---- small helpers ----------------------------------------------------------------------------
def layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    lay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def composite(ic: Icon, lay: Image.Image, mask: Image.Image | None = None) -> None:
    if mask is not None:
        clip = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        clip.paste(lay, (0, 0), mask)
        lay = clip
    ic.image.alpha_composite(lay)


def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def minus(a: Image.Image, b: Image.Image) -> Image.Image:
    return ImageChops.subtract(a, b)


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def dfill(ic: Icon, mask: Image.Image, stops, p0, p1, noise: float = 0.18, chroma: float = 0.10) -> None:
    """Multi-stop gradient along the direction p0 -> p1 (t = 0 at p0, 1 at p1)."""
    d = np.asarray(p1, float) - np.asarray(p0, float)
    t = ((ic._xx - p0[0]) * d[0] + (ic._yy - p0[1]) * d[1]) / max(d @ d, 1e-6)
    t = np.clip(t, 0, 1)
    ts = [s[0] for s in stops]
    cols = np.array([rgb(s[1]) for s in stops])
    out = np.stack([np.interp(t, ts, cols[:, k]) for k in range(3)], -1)
    out = out * (1 + noise * ic.noise)[..., None] * (1 + chroma * ic.chroma)
    ic.image.paste(ic._layer(out), (0, 0), mask)


def ell(c, e1, ra: float, rb: float, n: int = 120, t0: float = 0.0, t1: float = 2 * math.pi, wob=None):
    """Points of an ellipse centred at c with semi-axis ra along unit e1 and rb across it."""
    c, e1 = np.asarray(c, float), np.asarray(e1, float)
    e2 = np.array([-e1[1], e1[0]])
    pts = []
    for t in np.linspace(t0, t1, n):
        f = 1.0 if wob is None else wob(t)
        p = c + ra * f * math.cos(t) * e1 + rb * f * math.sin(t) * e2
        pts.append((float(p[0]), float(p[1])))
    return pts


def local(origin, ex, ey, pts):
    """Local (x along ex, y along ey) to canvas."""
    o, ex, ey = np.asarray(origin, float), np.asarray(ex, float), np.asarray(ey, float)
    return [tuple(map(float, o + x * ex + y * ey)) for x, y in pts]


def on_log(s: float, w: float) -> np.ndarray:
    """Point on the bark: s along the log from the face, w = -1 top silhouette .. 1 bottom silhouette."""
    return F + s * U + w * radius_at(s) * N


# ---- the log ----------------------------------------------------------------------------------
def log_body(ic: Icon) -> tuple[Image.Image, Image.Image]:
    back = [tuple(map(float, B + RB * math.cos(t) * N + K_FACE * RB * math.sin(t) * U))
            for t in np.linspace(math.pi, 0, 60)]
    pts = [tuple(F - R * N)] + back + [tuple(F + R * N)]
    body = ic.poly_mask(pts)
    face = ic.poly_mask(ell(F, N, R, K_FACE * R))
    # cylinder shading across the log: lit upper flank, core shadow low, a little reflected light
    dfill(ic, body, [(0.0, "#8a5c36"), (0.14, "#d49c62"), (0.32, "#b47a48"), (0.62, "#7a4a2a"),
                     (0.86, "#3a2212"), (1.0, "#4c2e1a")], F - R * N, F + R * N, noise=0.26, chroma=0.14)
    R_ = ic.random
    lay, d = layer()
    # furrowed bark: long wavering fissures along the log, crowding towards the silhouette like on a
    # real cylinder, each with a lit ridge on its upper side where the light reaches
    for _ in range(230):
        phi = R_.uniform(0.04, 0.96) * math.pi
        w = -math.cos(phi)
        squash = max(0.3, math.sin(phi))
        lit = max(0.0, 0.62 - (w + 1) * 0.5)
        s = R_.uniform(-40, L_LOG + K_FACE * RB - 40)
        ln = R_.uniform(40, 210)
        pts = []
        for k in range(6):
            pts.append(on_log(s + ln * k / 5, w + R_.uniform(-0.015, 0.015)))
        fw = max(3, int(R_.uniform(5, 11) * squash))
        d.line([tuple(p) for p in pts], fill=(34, 18, 8, int(R_.uniform(80, 150) * (0.55 + 0.45 * (w + 1) / 2))), width=fw, joint="curve")
        if lit > 0.02 and R_.random() < 0.8:
            off = -N * (fw * 0.8 + 3)
            d.line([tuple(p + off) for p in pts[1:-1]], fill=(244, 210, 160, int(40 + 130 * lit)),
                   width=max(2, int(4 * squash)), joint="curve")
    # a few cross fissures breaking the ridges into plates
    for _ in range(30):
        s = R_.uniform(0, L_LOG)
        w = R_.uniform(-0.8, 0.9)
        a = on_log(s, w)
        b = on_log(s + R_.uniform(-6, 6), w + R_.uniform(0.05, 0.11))
        d.line([tuple(a), tuple(b)], fill=(34, 18, 8, 90), width=4)
    composite(ic, lay.filter(ImageFilter.GaussianBlur(1.3)), body)
    # a knot where a branch was trimmed off, on the near flank
    kc = on_log(L_LOG * 0.80, 0.30)
    km = ic.poly_mask(ell(kc, N, 30, 22, n=40))
    ic.fill(km, "#8a5a34", "#3a2010", radial=(kc[0] - 14, kc[1] - 16, 50), noise=0.2)
    ic.fill(ic.poly_mask(ell(kc + np.array([3.0, 3.0]), N, 12, 8, n=30)), "#8e5e32", "#7a4a24",
            radial=(kc[0] - 6, kc[1] - 6, 26), noise=0.1)
    tint(ic, ic.poly_mask(ell(kc + np.array([10.0, 22.0]), N, 34, 26, n=40)), minus(body, km), (20, 8, 0), 0.35, 6)
    # lichen and moss on the top of the log, a few grey-green patches
    for _ in range(6):
        s = R_.uniform(0.25, 0.95) * L_LOG
        w = R_.uniform(-0.9, -0.5)
        c = on_log(s, w)
        blob = ic.poly_mask(ic.jitter(c[0], c[1], R_.uniform(18, 36), R_.uniform(10, 20), 9, 0.35))
        tint(ic, blob, body, (118, 144, 64) if R_.random() < 0.6 else (168, 176, 132), 0.42, 4)
    # the back of the log a little darker
    back_part = ic.poly_mask([tuple(F + L_LOG * 0.55 * U - R * 1.3 * N), tuple(B + R * U - R * 1.3 * N),
                              tuple(B + R * U + R * 1.3 * N), tuple(F + L_LOG * 0.55 * U + R * 1.3 * N)])
    tint(ic, back_part, body, (20, 10, 4), 0.22, 60)
    # the near rim of the bark just behind the face catches some light from the face side
    return body, face


def log_face(ic: Icon, face: Image.Image) -> None:
    R_ = ic.random
    # bark ring
    ic.fill(face, "#7a5434", "#26160a", radial=(F[0] - 80, F[1] - 140, R * 2.1), noise=0.26)
    inner_bark = ic.poly_mask(ell(F, N, R * 0.93, K_FACE * R * 0.90))
    ic.fill(inner_bark, "#a8683a", "#4e2c14", radial=(F[0] - 70, F[1] - 130, R * 1.9), noise=0.2)
    wood = ic.poly_mask(ell(F, N, R * 0.885, K_FACE * R * 0.85))
    lx, ly = F[0] - 64, F[1] - 110
    ic.fill(wood, "#f4cf8c", "#b4733a", radial=(lx, ly, R * 1.75), noise=0.12, chroma=0.12)
    pith = F + 0.07 * R * N - 0.04 * R * U
    # heartwood: warmer, a little darker
    heart = ic.poly_mask(ell(pith, N, R * 0.56, K_FACE * R * 0.53))
    tint(ic, heart, wood, (204, 118, 52), 0.50, 14)
    # growth rings, slightly irregular, latewood bands darker
    phase = [R_.uniform(0, 6.3) for _ in range(3)]

    def wobble(f):
        return lambda t: 1 + 0.025 * math.sin(3 * t + phase[0]) + 0.018 * math.sin(5 * t + phase[1]) * f

    lay, d = layer()
    for i, f in enumerate(np.linspace(0.09, 0.84, 12)):
        f = f * R_.uniform(0.97, 1.03)
        pts = ell(pith, N, R * f, K_FACE * R * f * 0.97, n=90, wob=wobble(f))
        a = 105 if i % 3 else 165
        d.line(pts + [pts[0]], fill=(126, 72, 32, a), width=4 if i % 3 else 5)
    composite(ic, lay, wood)
    # sapwood band paler
    sap = minus(wood, ic.poly_mask(ell(pith, N, R * 0.70, K_FACE * R * 0.67)))
    tint(ic, sap, wood, (255, 240, 200), 0.16, 6)
    # saw marks: faint straight scores across the face
    lay, d = layer()
    sdir = np.array([math.cos(math.radians(76)), math.sin(math.radians(76))])
    perp = np.array([-sdir[1], sdir[0]])
    for k in range(-14, 15):
        c = F + perp * k * 14
        a = int(R_.uniform(14, 30))
        col = (255, 245, 220, a) if k % 2 else (90, 56, 28, a)
        d.line([tuple(c - sdir * 240), tuple(c + sdir * 240)], fill=col, width=4)
    composite(ic, lay, wood)
    # drying checks from the pith outwards
    e2 = np.array([-N[1], N[0]])
    for ang, ln in ((-0.58 * math.pi, 0.80), (0.10 * math.pi, 0.52)):
        e = math.cos(ang) * N * R + math.sin(ang) * K_FACE * R * e2
        tip = pith + e * ln
        side = np.array([-e[1], e[0]]) / np.linalg.norm(e)
        crack = [tuple(pith + e * 0.08), tuple(tip + side * 6), tuple(pith + e * (ln * 0.6) + side * 3),
                 tuple(tip - side * 2)]
        ic.overlay(lambda d, c=crack: d.polygon(c, fill=(60, 30, 10, 210)), wood)
    ic.draw.ellipse((pith[0] - 6, pith[1] - 7, pith[0] + 6, pith[1] + 7), fill=(112, 60, 24, 255))
    # light falls from the upper left: the lower right of the face a little shaded
    low = ic.poly_mask(ell(F + R * 0.55 * N + 0.25 * R * U, N, R * 0.9, K_FACE * R * 1.1))
    tint(ic, low, wood, (70, 32, 8), 0.30, 40)
    # the sawn arris catches the light along the upper left of the face
    rim = minus(wood, ic.poly_mask(ell(F + np.array([8.0, 10.0]), N, R * 0.885, K_FACE * R * 0.85)))
    upper_left = ic.mask("rectangle", (0, 0, F[0] + 30, F[1] - 10))
    tint(ic, ic.intersect(rim, upper_left), wood, (255, 248, 222), 0.6, 2)


# ---- the axe ----------------------------------------------------------------------------------
P_SLIT = on_log(1.10 * R, -0.50)                   # where the bit enters the bark, just behind the face
EYE = P_SLIT + (-5.0 - SLIT_Y) * BIT              # head origin: handle centre line through the eye
HS = 1.12                                          # head scale
HEAD_OUT = [(x * HS, y * HS) for x, y in
            [(-30, -62), (30, -62), (35, -55), (36, -28), (38, 20), (52, 70), (64, 118), (-82, 118),
             (-60, 70), (-40, 20), (-38, -28), (-36, -55)]]
SLIT_L = SLIT_Y


def head_full():
    return local(EYE, H, BIT, HEAD_OUT)


def above_bark(ic: Icon, lift: float = 0.0) -> Image.Image:
    """Half plane above the slit (head local y < SLIT_L - lift): the part of the head out of the wood."""
    p = P_SLIT - BIT * lift
    return ic.poly_mask([tuple(p - H * 2000), tuple(p + H * 2000), tuple(p + H * 2000 - BIT * 2000),
                         tuple(p - H * 2000 - BIT * 2000)])


def head_mask(ic: Icon, shift=(0.0, 0.0)) -> Image.Image:
    pts = [(x + shift[0], y + shift[1]) for x, y in head_full()]
    return ic.intersect(ic.poly_mask(pts), above_bark(ic))


def axe_shadow(ic: Icon, body: Image.Image) -> None:
    sh = ic.poly_mask([(x + 30.0, y + 26.0) for x, y in head_full()])
    tint(ic, ic.intersect(sh, above_bark(ic, -30)), body, (14, 6, 0), 0.55, 14)
    hs = local(EYE + np.array([26.0, 34.0]), H, BIT, [(30, -16), (150, -16), (150, 16), (30, 16)])
    tint(ic, ic.poly_mask(hs), body, (14, 6, 0), 0.30, 16)


def axe_head(ic: Icon) -> Image.Image:
    m = head_mask(ic)
    lp = local(EYE, H, BIT, [(-50, -90)])[0]
    ic.fill(m, "#e2e6ea", "#3c4047", radial=(lp[0], lp[1], 230), noise=0.16, chroma=0.05)
    k = HS
    poll = ic.poly_mask(local(EYE, H, BIT, [(-36 * k, -62 * k), (36 * k, -62 * k), (36 * k, -48 * k),
                                             (-36 * k, -48 * k)]))
    tint(ic, poll, m, (246, 248, 252), 0.45, 3)
    collar = ic.poly_mask(local(EYE, H, BIT, [(-42 * k, 14 * k), (42 * k, 14 * k), (44 * k, 28 * k),
                                               (-44 * k, 28 * k)]))
    tint(ic, collar, m, (10, 10, 14), 0.40, 5)
    # the ground bevel towards the (buried) edge, a lighter band just above the bark
    bevel = ic.intersect(m, minus(above_bark(ic), above_bark(ic, 34)))
    tint(ic, bevel, m, (236, 240, 246), 0.30, 6)
    right = ic.poly_mask(local(EYE, H, BIT, [(-100, -80), (-16, -80), (-16, 160), (-100, 160)]))
    tint(ic, right, m, (8, 8, 12), 0.36, 16)
    # the cheek's upper-left flank catches the light in a crisp streak; forge scale low on the far side
    k = HS
    streak = local(EYE, H, BIT, [(30 * k, -46 * k), (35 * k, -46 * k), (40 * k, 20 * k), (55 * k, 72 * k),
                                 (64 * k, 118 * k), (50 * k, 118 * k), (40 * k, 72 * k), (26 * k, 20 * k)])
    tint(ic, ic.poly_mask(streak), m, (252, 252, 255), 0.55, 3)
    q = local(EYE, H, BIT, [(-24, -30)])[0]
    tint(ic, ic.mask("ellipse", (q[0] - 12, q[1] - 10, q[0] + 12, q[1] + 10)), m, (120, 58, 26), 0.30, 5)
    stub = local(EYE, H, BIT, [(-40, -12), (-50, -11), (-51, 9), (-40, 10)])
    ic.poly(stub, "#d8b47a", "#7a5228", edge=3)
    # outline only along the iron's free edges (the bark line is drawn by the slit)
    edge = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(edge).line(head_full() + [head_full()[0]], fill=255, width=4)
    ic.overlay(lambda d: d.bitmap((0, 0), ic.intersect(edge, above_bark(ic, 3)), fill=(20, 20, 24, 200)))
    return m


def slit(ic: Icon) -> None:
    """The wound in the bark where the bit went in: a dark split, and fresh wood opened below it."""
    x0, x1 = -77.0 - 8, 64.0 + 6          # the bit's width at the bark, a little wider
    y = SLIT_L
    ic.line(local(EYE, H, BIT, [(x0, y + 1), (x1, y + 1)]), 11, (26, 14, 6, 235))
    lip = local(EYE, H, BIT, [(x0 + 14, y + 7), (x1 - 10, y + 7), (x1 - 18, y + 13), (x0 + 22, y + 13)])
    ic.poly(lip, "#d8b47e", "#b48650", edge=0)


def chips(ic: Icon) -> None:
    for base, ang, sz in ((P_SLIT + U * 150 + N * 20, -14, 18),):
        pts = [(-sz, -sz * 0.3), (sz * 0.6, -sz * 0.5), (sz, sz * 0.1), (-sz * 0.4, sz * 0.4)]
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        q = [(base[0] + x * c - y * s, base[1] + x * s + y * c) for x, y in pts]
        ic.shade(ic.poly_mask([(x + 6, y + 8) for x, y in q]), (10, 4, 0), 0.5, blur=3)
        ic.poly(q, "#e2c690", "#9a6e40", edge=3)


def handle(ic: Icon) -> None:
    x0 = 30.0
    xs = np.linspace(x0, x0 + LH, 40)

    def half(x):
        t = (x - x0) / LH
        w = 21 - 3 * t
        if t > 0.88:   # swelled knob at the butt
            w += 8 * math.sin(math.pi * 0.5 * (t - 0.88) / 0.12) ** 0.6
        return w

    top = [(x, -half(x)) for x in xs] + [(x0 + LH + 7, -11), (x0 + LH + 10, 0)]
    bot = [(x0 + LH + 7, 11)] + [(x, half(x)) for x in xs[::-1]]
    pts = local(EYE, H, BIT, top + bot)
    m = ic.poly_mask(pts)
    dfill(ic, m, [(0.0, "#b88a52"), (0.25, "#ecca92"), (0.5, "#cf9e5e"), (0.8, "#80522a"), (1.0, "#5a3618")],
          EYE - 22 * BIT, EYE + 22 * BIT, noise=0.12)
    R_ = ic.random
    lay, d = layer()
    for _ in range(24):   # long grain along the handle
        y = R_.uniform(-14, 14)
        a = R_.uniform(x0, x0 + LH * 0.8)
        b = a + R_.uniform(60, 180)
        q = local(EYE, H, BIT, [(a, y), (b, y + R_.uniform(-2, 2))])
        d.line(q, fill=(96, 58, 26, int(R_.uniform(40, 90))), width=3)
    composite(ic, lay, m)
    grip = ic.poly_mask(local(EYE, H, BIT, [(x0 + LH * 0.68, -30), (x0 + LH + 14, -30), (x0 + LH + 14, 30),
                                             (x0 + LH * 0.68, 30)]))
    tint(ic, grip, m, (70, 40, 18), 0.28, 18)
    ic.line(pts + [pts[0]], 4, (44, 26, 12, 170))


# ---- the horseshoe and its thong --------------------------------------------------------------
HANG = EYE + (30 + LH * 0.86) * H                 # where the thong loops over the handle
SHOE_C = HANG + np.array([-6.0, 156.0])
SHOE_TILT = math.radians(-4)
SRX, SRY = 108.0, 118.0                            # outer half width / height
IRX, IRY = 64.0, 72.0                             # inner
HEEL = math.radians(30)                           # half opening at the top, from the vertical


def shoe_pts(rx: float, ry: float, t0: float, t1: float, n: int = 50):
    """Horseshoe curve, opening at the top: angle 270 deg is the toe; the branches close in near the heels."""
    out = []
    for t in np.linspace(t0, t1, n):
        squeeze = 1 - 0.10 * max(0.0, math.sin(t))
        x, y = rx * math.cos(t) * squeeze, -ry * math.sin(t)
        c, s = math.cos(SHOE_TILT), math.sin(SHOE_TILT)
        out.append((SHOE_C[0] + x * c - y * s, SHOE_C[1] + x * s + y * c))
    return out


T0 = math.pi / 2 + HEEL                           # left heel
T1 = math.pi / 2 - HEEL + 2 * math.pi             # right heel, going round through the toe


def heel_tips():
    a = shoe_pts((SRX + IRX) / 2, (SRY + IRY) / 2, T0, T0, 1)[0]
    b = shoe_pts((SRX + IRX) / 2, (SRY + IRY) / 2, T1, T1, 1)[0]
    return np.array(a), np.array(b)


def horseshoe(ic: Icon) -> None:
    outer = shoe_pts(SRX, SRY, T0, T1)
    inner = shoe_pts(IRX, IRY, T1, T0)
    pts = outer + inner
    m = ic.poly_mask(pts)
    ic.fill(m, "#dfe3e8", "#43464e", radial=(SHOE_C[0] - 90, SHOE_C[1] - 110, 280), noise=0.18, chroma=0.06)
    mid_rx, mid_ry = (SRX + IRX) / 2, (SRY + IRY) / 2
    groove = shoe_pts(mid_rx, mid_ry, T0 + 0.12, T1 - 0.12, 60)
    ic.line(groove, 8, (28, 26, 30, 170))
    for deg in (122, 160, 200, 340, 20, 58):
        t = math.radians(deg)
        q = shoe_pts(mid_rx, mid_ry, t, t, 1)[0]
        ic.draw.rectangle((q[0] - 5, q[1] - 6, q[0] + 5, q[1] + 6), fill=(14, 12, 14, 255))
    # lit outer arc on the upper left, shadowed inner edge and right branch
    lit = minus(m, ic.poly_mask(shoe_pts(SRX - 9, SRY - 9, 0, 2 * math.pi, 80)))
    tint(ic, ic.intersect(lit, ic.mask("rectangle", (0, 0, SHOE_C[0] + 10, SHOE_C[1] + 40))), m,
         (240, 244, 250), 0.5, 3)
    inner_rim = minus(ic.poly_mask(shoe_pts(IRX + 10, IRY + 10, 0, 2 * math.pi, 80)),
                      ic.poly_mask(shoe_pts(IRX, IRY, 0, 2 * math.pi, 80)))
    tint(ic, inner_rim, m, (6, 6, 10), 0.35, 3)
    tint(ic, ic.mask("rectangle", (SHOE_C[0] + 30, SHOE_C[1] - 140, SHOE_C[0] + 160, SHOE_C[1] + 140)), m,
         (6, 6, 10), 0.30, 24)
    for deg, r_ in ((210, 22), (300, 18), (40, 16)):
        t = math.radians(deg)
        q = shoe_pts(mid_rx, mid_ry, t, t, 1)[0]
        tint(ic, ic.mask("ellipse", (q[0] - r_, q[1] - r_, q[0] + r_, q[1] + r_)), m, (138, 68, 30), 0.40, 6)
    ic.line(pts + [pts[0]], 4, (18, 18, 22, 200))


def strap(ic: Icon, a, b, w: int = 13) -> None:
    ic.line([tuple(a), tuple(b)], w + 5, (40, 22, 10, 255))
    ic.line([tuple(a), tuple(b)], w - 1, (150, 92, 48, 255))
    n = np.array(b, float) - np.array(a, float)
    n = np.array([-n[1], n[0]]) / max(np.linalg.norm(n), 1)
    ic.line([tuple(np.array(a) - n * 2), tuple(np.array(b) - n * 2)], 3, (222, 170, 116, 200))


def thong(ic: Icon, front: bool) -> None:
    """Leather thong: a loop over the handle and two straps down to the heels of the shoe."""
    la, lb = heel_tips()
    top = HANG + np.array([0.0, 10.0])
    if not front:
        strap(ic, top + np.array([-6, 0]), la)
        strap(ic, top + np.array([6, 0]), lb)
        return
    # the straps knotted through the heel nail holes
    for p in (la, lb):
        ic.ellipse((p[0] - 13, p[1] - 11, p[0] + 13, p[1] + 11), "#a86a36", "#5a3418", edge=4)
    loop = local(HANG, H, BIT, [(-15, -25), (15, -25), (17, 24), (-17, 24)])
    ic.poly(loop, "#b8783e", "#5a3418", edge=4)
    ic.line(local(HANG, H, BIT, [(-11, -19), (9, -19)]), 3, (230, 186, 134, 170))


# ---- the drawing ------------------------------------------------------------------------------
def draw(ic: Icon) -> None:
    ic.grade = {"mute": 1.0, "gamma": 0.72, "light": 0.14, "rim": 0.22, "soften": 1.0}
    body, face = log_body(ic)
    log_face(ic, face)
    axe_shadow(ic, body)
    handle(ic)
    thong(ic, front=False)
    horseshoe(ic)
    thong(ic, front=True)
    axe_head(ic)
    slit(ic)
    # (no loose chips: they read as specks at 64 px)
