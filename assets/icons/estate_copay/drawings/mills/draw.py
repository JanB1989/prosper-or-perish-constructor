"""Mill and Rural Works Cost (co-payment group `mills`): an overshot water wheel, water pouring onto
its top paddles from a wooden flume and spilling off the paddles on its descending side, a dressed
millstone leaning against its foot.

Build (about 5 s):
  wsl.exe -d Ubuntu -e bash -lc 'cd ~/development/eu5-building-pipeline && uv run python \
    ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/mills/draw.py'

The wheel is projected from a small 3D model: its front face turned a little, its back up and to the
right (so the viewer stands front right, the light comes from the upper left). The paddles show their
boards between the two rims and stick out past them; with the water on them that toothed rim is what
tells it apart from a cart wheel or a crane's treadwheel. Helpers ``layer``, ``composite``, ``union``,
``tint``, ``timber`` come from the Water Sawmill drawing.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon

SEED = 11

# ---- wheel geometry ----------------------------------------------------------------------------
CX, CY = 600, 548
R = 350            # paddle tips
KX = 0.91          # face foreshortening (wheel turned a little)
DX, DY = 84, -44   # where the back of the wheel lies on screen (axle direction)
RIM0, RIM1 = 0.61, 0.80   # rim boards between these radii (share of R)
PAD0 = 0.58        # paddles run from PAD0 to 1.0
T = 0.18           # rim board thickness as a share of the wheel's depth
NP = 14            # paddles
NS = 8             # spokes
PHASE = math.radians(296 - 11 * 360 / 14)   # one paddle sits at 296 deg, under the pour

WOOD = ("#cc8e4c", "#5c3416")       # lit, dark
WOOD_EDGE = ("#7e4e28", "#3a2210")
IRON = (44, 40, 38)

# light from the upper left; the viewer stands front right and above (both in the wheel's plane)
L_IN = np.array([-0.70, -0.72])
V_IN = np.array([0.55, -0.30])

W_LIGHT, W_MID, W_DEEP = (176, 226, 244), (64, 150, 204), (26, 92, 150)


# ---- generic helpers (water sawmill) ----------------------------------------------------------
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
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def timber(ic: Icon, p0, p1, width: float, c1, c2, grain: bool = True) -> Image.Image:
    """Squared beam: lit upper half, darker lower half, grain along it; returns its mask."""
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / L, (x1 - x0) / L
    if ny < 0 or (abs(ny) < 1e-6 and nx < 0):
        nx, ny = -nx, -ny
    h = width / 2
    pts = [(x0 - nx * h, y0 - ny * h), (x1 - nx * h, y1 - ny * h), (x1 + nx * h, y1 + ny * h), (x0 + nx * h, y0 + ny * h)]
    m = ic.poly_mask(pts)
    ic.fill(m, c1, c2, (min(y0, y1) - h, max(y0, y1) + h), noise=0.18)
    ic.shade(ic.poly_mask([(x0, y0), (x1, y1), pts[2], pts[3]]), (20, 12, 6), 0.34)
    ic.line([(x0 - nx * h * 0.5, y0 - ny * h * 0.5), (x1 - nx * h * 0.5, y1 - ny * h * 0.5)], 4, (255, 228, 186, 90))
    if grain:
        R_ = ic.random
        lay, d = layer()
        for _ in range(3):
            t = R_.uniform(-0.6, 0.6)
            a, b = R_.uniform(0, 0.3), R_.uniform(0.6, 1.0)
            d.line([(x0 + (x1 - x0) * a + nx * h * t, y0 + (y1 - y0) * a + ny * h * t),
                    (x0 + (x1 - x0) * b + nx * h * t, y0 + (y1 - y0) * b + ny * h * t)], fill=(40, 22, 10, 70), width=3)
        composite(ic, lay, m)
    ic.outline(pts, 4, (40, 26, 16, 170))
    return m


def alpha_fill(ic: Icon, mask: Image.Image, c1, c2, span, alpha: float, noise: float = 0.10) -> None:
    """Translucent vertical gradient inside ``mask`` (water you can see the wood through)."""
    a, b = np.array(c1, float), np.array(c2, float)
    t = np.clip((ic._yy - span[0]) / max(span[1] - span[0], 1), 0, 1)[..., None]
    rgbv = (a * (1 - t) + b * t) * (1 + noise * ic.noise)[..., None]
    al = np.asarray(mask, float) / 255 * alpha
    arr = np.dstack([np.clip(rgbv, 0, 255), al * 255]).astype("uint8")
    ic.image.alpha_composite(Image.fromarray(arr, "RGBA"))


# ---- wheel ------------------------------------------------------------------------------------
def P(r: float, th: float, z: float = 0.0) -> tuple[float, float]:
    """Screen point of a wheel point at radius ``r``, screen angle ``th`` (0 right, 90 deg down), depth
    ``z`` (0 = front face, 1 = back face)."""
    return (CX + r * math.cos(th) * KX + z * DX, CY + r * math.sin(th) + z * DY)


def ellm(ic: Icon, r: float, z: float) -> Image.Image:
    x, y = CX + z * DX, CY + z * DY
    return ic.mask("ellipse", (x - r * KX, y - r, x + r * KX, y + r))


def ring(ic: Icon, r0: float, r1: float, z: float) -> Image.Image:
    return minus(ellm(ic, r1, z), ellm(ic, r0, z))


def sweep(ic: Icon, r0: float, r1: float, z0: float, z1: float, n: int = 10) -> Image.Image:
    return union(*[ring(ic, r0, r1, z) for z in np.linspace(z0, z1, n)])


def rim_texture(ic: Icon, m: Image.Image, z: float, joints: int, strength: float = 1.0) -> None:
    """Felloe joints, grain arcs and iron bolts on a rim face."""
    R_ = ic.random
    lay, d = layer()
    for k in range(joints):
        th = PHASE + 2 * math.pi * (k + 0.5) / joints
        d.line([P(RIM0 * R - 4, th, z), P(RIM1 * R + 4, th, z)], fill=(30, 16, 8, int(200 * strength)), width=6)
        d.line([P(RIM0 * R, th + 0.012, z), P(RIM1 * R, th + 0.012, z)], fill=(255, 226, 180, int(60 * strength)), width=3)
        for f in (0.3, 0.7):
            rr = (RIM0 + (RIM1 - RIM0) * f) * R
            x, y = P(rr, th + 0.07, z)
            d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=IRON + (int(230 * strength),))
            d.ellipse((x - 5, y - 6, x - 1, y - 2), fill=(170, 160, 150, int(150 * strength)))
    for _ in range(60):
        th = R_.uniform(0, 2 * math.pi)
        rr = R_.uniform(RIM0 + 0.02, RIM1 - 0.02) * R
        a = R_.uniform(0.05, 0.16)
        pts = [P(rr, th + a * t, z) for t in np.linspace(0, 1, 6)]
        d.line(pts, fill=(36, 20, 8, int(R_.uniform(50, 100) * strength)) if R_.random() < 0.7
               else (255, 230, 190, int(50 * strength)), width=3)
    composite(ic, lay, m)


def paddle(ic: Icon, th: float, wet: float) -> Image.Image:
    """One float board: a quad between the rims, from PAD0 out to the tips, lit by the face we see."""
    q = [P(PAD0 * R, th, 0.03), P(R, th, 0.03), P(R, th, 0.97), P(PAD0 * R, th, 0.97)]
    n = np.array([-math.sin(th), math.cos(th)])
    if n @ V_IN < 0:
        n = -n
    lit = max(0.0, float(n @ L_IN) / np.linalg.norm(L_IN))
    k = 0.56 + 0.52 * lit
    base = np.array([192, 130, 70]) * k
    dark = base * 0.6
    m = ic.poly_mask(q)
    ic.fill(m, tuple(int(v) for v in np.clip(base, 0, 255)), tuple(int(v) for v in dark),
            (min(p[0] for p in q), max(p[0] for p in q)), vertical=False, noise=0.2)
    lay, d = layer()
    for f in (0.3, 0.55, 0.8):
        d.line([P((PAD0 + (1 - PAD0) * f) * R, th, 0.05), P((PAD0 + (1 - PAD0) * f) * R, th, 0.95)],
               fill=(40, 22, 10, 60), width=3)
    composite(ic, lay, m)
    tint(ic, ic.poly_mask([q[0], P(0.78 * R, th, 0.03), P(0.78 * R, th, 0.97), q[3]]), m, (14, 8, 4), 0.35, 6)
    ic.line([P(R, th, 0.03), P(R, th, 0.97)], 7, (236, 200, 150, int(110 + 110 * lit)))
    if wet:
        tint(ic, m, m, (16, 30, 40), 0.3 * wet)
        ic.line([P(0.94 * R, th, 0.12), P(0.94 * R, th, 0.88)], 5, (230, 246, 250, int(190 * wet)))
    ic.outline(q, 4, (36, 22, 12, 180))
    return m


def spoke(ic: Icon, th: float, z: float, width: float, c1, c2) -> None:
    timber(ic, P(0.10 * R, th, z), P(RIM0 * R + 6, th, z), width, c1, c2)


def wheel(ic: Icon) -> Image.Image:
    # back rim: edge sweep then its face (in the wheel's own shadow)
    back_edge = sweep(ic, RIM0 * R, RIM1 * R, 1 - T, 1.0)
    ic.fill(back_edge, *WOOD_EDGE, (CY - R, CY + R), noise=0.2)
    back = ring(ic, RIM0 * R, RIM1 * R, 1 - T)
    ic.fill(back, "#8a5e38", "#3e2614", radial=(CX - R * 0.6, CY - R * 0.8, R * 2.4), noise=0.22)
    rim_texture(ic, back, 1 - T, 7, 0.6)
    tint(ic, back, back, (10, 6, 2), 0.35)
    # back spokes and the axle shaft running back
    for k in range(NS):
        th = PHASE + 2 * math.pi * (k + 0.5) / NS
        spoke(ic, th, 1 - T * 0.5, 24, "#6a4628", "#2e1c0e")
    timber(ic, P(0, 0, -0.25), P(0, 0, 1.45), 62, "#7a5636", "#3a2414")
    # paddles, far ones first (the left side and the top lie farther back for a viewer front right)
    ths = [PHASE + 2 * math.pi * k / NP for k in range(NP)]
    for th in sorted(ths, key=lambda t: math.cos(t) * 0.8 - math.sin(t) * 0.4):
        deg = math.degrees(th) % 360
        wet = 1.0 if (deg > 280 or deg < 60) else 0.25
        paddle(ic, th, wet)
    # front rim: edge thickness, face, texture, light and wet shine
    edge = sweep(ic, RIM0 * R, RIM1 * R, 0, T)
    ic.fill(edge, *WOOD_EDGE, (CY - R, CY + R), noise=0.2)
    face = ring(ic, RIM0 * R, RIM1 * R, 0)
    ic.fill(face, WOOD[0], WOOD[1], radial=(CX - R * 0.75, CY - R * 0.8, R * 2.3), noise=0.22, chroma=0.12)
    rim_texture(ic, face, 0, 7)
    lay, d = layer()
    box = (CX - RIM1 * R * KX + 10, CY - RIM1 * R + 10, CX + RIM1 * R * KX - 10, CY + RIM1 * R - 10)
    d.arc(box, 185, 275, fill=(255, 236, 200, 130), width=9)
    d.arc((CX - RIM0 * R * KX - 6, CY - RIM0 * R - 6, CX + RIM0 * R * KX + 6, CY + RIM0 * R + 6), 20, 110,
          fill=(20, 10, 4, 120), width=10)
    composite(ic, lay, face)
    for rr in (RIM1, RIM0):
        ic.overlay(lambda d, rr=rr: d.ellipse((CX - rr * R * KX, CY - rr * R, CX + rr * R * KX, CY + rr * R),
                                              outline=(36, 20, 10, 190), width=5))
    # front spokes and hub
    for k in range(NS):
        th = PHASE + 2 * math.pi * k / NS
        spoke(ic, th, 0, 34, "#b07c4a", "#5c3a1e")
    hr = 0.16 * R
    hub = ic.mask("ellipse", (CX - hr * KX, CY - hr, CX + hr * KX, CY + hr))
    ic.fill(hub, "#9a6c42", "#3a2412", radial=(CX - hr * 0.6, CY - hr * 0.6, hr * 2.0), noise=0.2)
    ic.overlay(lambda d: d.ellipse((CX - hr * KX, CY - hr, CX + hr * KX, CY + hr), outline=IRON + (255,), width=12))
    ic.overlay(lambda d: d.arc((CX - hr * KX + 3, CY - hr + 3, CX + hr * KX - 3, CY + hr - 3), 190, 280,
                               fill=(190, 184, 176, 200), width=4))
    a = 0.06 * R
    sq = [(CX - a, CY - a * 0.9), (CX + a * 0.9, CY - a), (CX + a, CY + a * 0.9), (CX - a * 0.9, CY + a)]
    ic.poly(sq, "#5a524c", "#221e1c", edge=4)
    ic.shade(ic.poly_mask(sq[:2] + [(CX, CY)]), (230, 225, 215), 0.3)
    return union(ellm(ic, R + 8, 0), ellm(ic, R + 8, 1))


# ---- flume and water --------------------------------------------------------------------------
FZ0, FZ1 = 0.08, 0.92           # the trough spans the wheel's depth
FX0, FX1 = 300, 640             # closed left end, open right end (front edge)
FY_TOP0, FY_TOP1 = 84, 116      # rim of the front board at the left and right end (it slopes down)
FH = 54                         # front board height


def fy(x: float) -> float:
    return FY_TOP0 + (FY_TOP1 - FY_TOP0) * (x - FX0) / (FX1 - FX0)


def flume(ic: Icon) -> None:
    """Board trough sloping down to the wheel: water surface seen from above inside, front board,
    an iron strap, the open end with the bottom board's end grain."""
    ox, oy = (FZ1 - FZ0) * DX, (FZ1 - FZ0) * DY
    # back board's inner face (seen above the water) and the water surface
    inner = [(FX0, fy(FX0)), (FX1, fy(FX1)), (FX1 + ox, fy(FX1) + oy), (FX0 + ox, fy(FX0) + oy)]
    ic.fill(ic.poly_mask(inner), "#6e4a2a", "#3a2414", (fy(FX0) + oy, fy(FX1)), noise=0.2)
    wl = 12  # water level below the rim
    surf = [(FX0, fy(FX0) + wl), (FX1 + 20, fy(FX1) + wl + 4), (FX1 + ox + 20, fy(FX1) + oy + wl + 6),
            (FX0 + ox, fy(FX0) + oy + wl + 2)]
    sm = ic.poly_mask(surf)
    ic.fill(sm, W_MID, W_DEEP, (FX0, FX1), vertical=False, noise=0.12)
    lay, d = layer()
    R_ = ic.random
    for _ in range(12):
        x = R_.uniform(FX0 + 10, FX1 - 20)
        f = R_.uniform(0.15, 0.85)
        y = fy(x) + wl + oy * f + 2
        L = R_.uniform(30, 80)
        d.line([(x + ox * f, y), (x + ox * f + L, y + L * (FY_TOP1 - FY_TOP0) / (FX1 - FX0))],
               fill=(236, 248, 252, int(R_.uniform(120, 220))), width=int(R_.uniform(3, 6)))
    composite(ic, lay, sm)
    # closed left end: the end board's inner face above the water and its top edge
    ic.fill(ic.poly_mask([(FX0, fy(FX0)), (FX0 + ox, fy(FX0) + oy), (FX0 + ox + 14, fy(FX0) + oy + wl + 2),
                          (FX0 + 14, fy(FX0) + wl)]), "#9a6c42", "#5a3a20", noise=0.15)
    ic.line([(FX0, fy(FX0)), (FX0 + ox, fy(FX0) + oy)], 10, (166, 120, 74))
    # back board's top edge
    ic.line([(FX0 + ox, fy(FX0) + oy), (FX1 + ox, fy(FX1) + oy)], 9, (150, 108, 66))
    # front board
    fb = [(FX0, fy(FX0)), (FX1, fy(FX1)), (FX1, fy(FX1) + FH), (FX0, fy(FX0) + FH)]
    fm = ic.poly_mask(fb)
    ic.fill(fm, "#a87444", "#5e3a1c", (fy(FX0), fy(FX1) + FH), noise=0.22, chroma=0.1)
    lay, d = layer()
    for f in (0.36, 0.7):
        d.line([(FX0, fy(FX0) + FH * f), (FX1, fy(FX1) + FH * f)], fill=(40, 22, 10, 140), width=4)
    for _ in range(14):
        x = R_.uniform(FX0, FX1 - 60)
        f = R_.uniform(0.1, 0.9)
        d.line([(x, fy(x) + FH * f), (x + R_.uniform(40, 120), fy(x) + FH * f + 3)], fill=(40, 22, 10, 70), width=3)
    composite(ic, lay, fm)
    ic.line([(FX0, fy(FX0) + 3), (FX1, fy(FX1) + 3)], 5, (255, 228, 180, 150))
    tint(ic, ic.poly_mask([(FX0, fy(FX0) + FH * 0.6), (FX1, fy(FX1) + FH * 0.6), (FX1, fy(FX1) + FH),
                           (FX0, fy(FX0) + FH)]), fm, (10, 6, 2), 0.3, 6)
    for x in (FX0 + 40, FX0 + 180, FX1 - 36):     # iron straps
        ic.line([(x, fy(x) - 2), (x, fy(x) + FH + 2)], 12, IRON + (255,))
        ic.line([(x - 3, fy(x)), (x - 3, fy(x) + FH)], 3, (150, 144, 136, 160))
    ic.outline(fb, 5, (36, 22, 12, 200))
    # open end: the bottom board's end grain under the out-flowing water
    end_b = [(FX1, fy(FX1) + FH - 12), (FX1, fy(FX1) + FH), (FX1 + ox, fy(FX1) + FH + oy), (FX1 + ox, fy(FX1) + FH + oy - 12)]
    ic.fill(ic.poly_mask(end_b), "#c89868", "#7a5432", noise=0.15)
    ic.outline(end_b, 3, (36, 22, 12, 170))
    side = [(FX1 + ox - 10, fy(FX1) + oy), (FX1 + ox, fy(FX1) + oy), (FX1 + ox, fy(FX1) + FH + oy), (FX1 + ox - 10, fy(FX1) + FH + oy)]
    ic.fill(ic.poly_mask(side), "#8a6040", "#4a301a", noise=0.15)


def bezier(p0, p1, p2, n: int = 24) -> np.ndarray:
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * np.array(p0) + 2 * (1 - t) * t * np.array(p1) + t ** 2 * np.array(p2)


def pour(ic: Icon, p0, p1, p2, z0: float, z1: float) -> None:
    """Sheet of water leaving the flume: its front edge runs along a curve, its back edge the same curve
    shifted back along the axle; seen from above at first, from the front where it falls."""
    ox, oy = (z1 - z0) * DX, (z1 - z0) * DY
    front = bezier(p0, p1, p2)
    t = np.linspace(0, 1, len(front))[:, None]
    back = front + np.array([ox, oy]) * (1 + 0.22 * t ** 2) + np.array([10.0, 0]) * t ** 2   # the sheet spreads
    front = front - np.array([12.0, 0]) * t ** 2
    pts = [tuple(p) for p in front] + [tuple(p) for p in back[::-1]]
    m = ic.poly_mask(pts)
    alpha_fill(ic, m, W_MID, W_DEEP, (p0[1], p2[1] + 10), 1.0)
    R_ = ic.random
    lay, d = layer()
    for f in (0.22, 0.55, 0.8):
        line = [tuple(a + (b - a) * f) for a, b in zip(front, back)]
        s = int(len(line) * R_.uniform(0.05, 0.25))
        e = int(len(line) * R_.uniform(0.6, 0.9))
        d.line(line[s:e], fill=(236, 250, 255, int(R_.uniform(120, 190))), width=int(R_.uniform(4, 7)), joint="curve")
    d.line([tuple(p) for p in front[1:-1]], fill=(226, 246, 255, 235), width=10, joint="curve")
    d.line([tuple(p) for p in back[6:-1]], fill=(16, 58, 96, 190), width=6, joint="curve")
    composite(ic, lay, m)


def spray(ic: Icon, cx: float, cy: float, rx: float, ry: float, n: int = 26) -> None:
    """Foam and flung drops where the water strikes the paddles."""
    R_ = ic.random
    foam = ic.poly_mask(ic.jitter(cx, cy, rx * 0.6, ry * 0.5, 16, 0.35))
    alpha_fill(ic, foam.filter(ImageFilter.GaussianBlur(5)), (252, 255, 255), (170, 216, 236), (cy - ry * 0.5, cy + ry * 0.5), 1.0)
    for _ in range(5):   # foam lobes
        x, y = cx + R_.uniform(-rx * 0.6, rx * 0.6), cy + R_.uniform(-ry * 0.4, ry * 0.2)
        r = R_.uniform(14, 26)
        alpha_fill(ic, ic.mask("ellipse", (x - r, y - r * 0.8, x + r, y + r * 0.8)), (255, 255, 255), (196, 230, 242),
                   (y - r, y + r), 0.95)
    for _ in range(n):
        a = R_.uniform(-2.9, 0.4)
        dist = R_.uniform(0.4, 1.0)
        x, y = cx + math.cos(a) * rx * dist, cy + math.sin(a) * ry * dist
        rr = R_.uniform(3.5, 9) * (1.2 - dist * 0.5)
        box = (x - rr, y - rr, x + rr, y + rr)
        ic.fill(ic.mask("ellipse", box), "#f4fcfe", "#86c4da", (box[1], box[3]), noise=0.05)


def ribbon(ic: Icon, th: float, length: float, drift: float = 10, narrow: float = 0.4, body: float = 0.92) -> None:
    """Water spilling over the outer edge of a paddle and falling, narrowing and breaking into drops."""
    R_ = ic.random
    ax, ay = P(R + 2, th, 0.12)
    bx, by = P(R + 2, th, 0.88)
    w = bx - ax
    ts = np.linspace(0, 1, 22)

    def edge(x0, y0, side):
        return [(x0 + drift * t * t + side * narrow * w * 0.5 * t + R_.uniform(-2, 2), y0 + length * t) for t in ts]

    left, right = edge(ax, ay, 1), edge(bx, by, -1)
    m = ic.poly_mask(left + right[::-1])
    alpha_fill(ic, m, W_MID, W_DEEP, (by, ay + length), body)
    lay, d = layer()
    for f in (0.3, 0.7):
        line = [(lx + (rx - lx) * f, ly + (ry - ly) * f) for (lx, ly), (rx, ry) in zip(left, right)]
        cut = int(len(line) * R_.uniform(0.6, 0.95))
        d.line(line[1:cut], fill=(236, 250, 255, int(R_.uniform(120, 190))), width=int(R_.uniform(4, 7)), joint="curve")
    d.line(left[:-2], fill=(226, 246, 255, 230), width=8, joint="curve")
    d.line(right[2:-2], fill=(28, 80, 112, 170), width=5, joint="curve")
    composite(ic, lay, m)
    xe = (left[-1][0] + right[-1][0]) / 2
    ye = (left[-1][1] + right[-1][1]) / 2
    for _ in range(8):
        dx, dy = R_.uniform(-w * 0.3, w * 0.3), R_.uniform(6, 70)
        rr = R_.uniform(4, 8) * (1 - dy / 120)
        box = (xe + dx - rr, ye + dy - rr * 1.5, xe + dx + rr, ye + dy + rr * 1.5)
        ic.fill(ic.mask("ellipse", box), "#f2fcfe", "#7cc0d8", (box[1], box[3]), noise=0.05)


# ---- millstone --------------------------------------------------------------------------------
def millstone(ic: Icon, cx: float, cy: float, rx: float, ry: float, ex: float, ey: float) -> Image.Image:
    """Dressed runner stone standing on edge, face to the viewer and the light, its thick edge to the
    right; harp furrows, the eye with the rynd slot, pitted stone. Returns its mask."""
    R_ = ic.random
    edge = union(*[ic.mask("ellipse", (cx + ex * t - rx, cy + ey * t - ry, cx + ex * t + rx, cy + ey * t + ry))
                   for t in np.linspace(0, 1, 14)])
    ic.fill(edge, "#a89a84", "#4e4438", (cx, cx + rx + ex), vertical=False, noise=0.28, chroma=0.08)
    lay, d = layer()
    for _ in range(40):
        a = R_.uniform(-0.3, 2.0)
        x, y = cx + ex * 0.5 + math.cos(a) * rx, cy + ey * 0.5 + math.sin(a) * ry
        d.line([(x - ex * 0.4, y - ey * 0.4), (x + ex * 0.4, y + ey * 0.4)], fill=(30, 26, 22, 90), width=3)
    composite(ic, lay, edge)
    face = ic.mask("ellipse", (cx - rx, cy - ry, cx + rx, cy + ry))
    ic.fill(face, "#d4c2a0", "#6e5c46", radial=(cx - rx * 0.6, cy - ry * 0.7, max(rx, ry) * 2.2), noise=0.26, chroma=0.1)
    inner = ic.mask("ellipse", (cx - rx * 0.86, cy - ry * 0.86, cx + rx * 0.86, cy + ry * 0.86))
    tint(ic, minus(face, inner), face, (255, 248, 230), 0.12, 3)
    # harp dressing: four quarters of parallel furrows, each a dark groove with a lit lower lip
    lay, d = layer()
    for q in range(4):
        base_a = math.radians(-60 + 90 * q)
        ux, uy = math.cos(base_a), math.sin(base_a)
        vx, vy = -uy, ux
        for j in range(3):
            off = 0.2 + 0.22 * j
            L = 0.84 - 0.06 * j
            p0 = (cx + (ux * 0.18 + vx * (off - 0.14)) * rx, cy + (uy * 0.18 + vy * (off - 0.14)) * ry)
            p1 = (cx + (ux * L + vx * (off - 0.02)) * rx, cy + (uy * L + vy * (off - 0.02)) * ry)
            d.line([p0, p1], fill=(44, 36, 28, 180), width=10)
            d.line([(p0[0] + 4, p0[1] + 6), (p1[0] + 4, p1[1] + 6)], fill=(250, 244, 228, 80), width=4)
    composite(ic, lay, inner)
    lay, d = layer()
    for _ in range(120):
        a, rr = R_.uniform(0, 2 * math.pi), math.sqrt(R_.random()) * 0.95
        x, y = cx + math.cos(a) * rr * rx, cy + math.sin(a) * rr * ry
        s = R_.uniform(1.5, 4)
        d.ellipse((x - s, y - s, x + s, y + s), fill=(30, 26, 20, 110) if R_.random() < 0.7 else (255, 250, 236, 90))
    composite(ic, lay, face)
    # the eye with the rynd slot
    er = 0.18
    eye = ic.mask("ellipse", (cx - er * rx, cy - er * ry, cx + er * rx, cy + er * ry))
    ic.fill(eye, "#2a2622", "#0e0c0a", noise=0.1)
    ic.overlay(lambda d: d.arc((cx - er * rx, cy - er * ry, cx + er * rx, cy + er * ry), 20, 160,
                               fill=(230, 222, 204, 160), width=5))
    for sgn in (-1, 1):
        sl = [(cx + sgn * er * rx * 0.9, cy - 9), (cx + sgn * er * rx * 1.6, cy - 11),
              (cx + sgn * er * rx * 1.6, cy + 11), (cx + sgn * er * rx * 0.9, cy + 9)]
        ic.fill(ic.poly_mask(sl), "#2e2a26", "#12100e", noise=0.1)
    tint(ic, ic.mask("ellipse", (cx - rx * 0.1, cy - ry * 0.1, cx + rx * 1.5, cy + ry * 1.5)), face, (10, 8, 6), 0.35, 40)
    ic.overlay(lambda d: d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(36, 32, 28, 170), width=5))
    return union(edge, face)


# ---- drawing ----------------------------------------------------------------------------------
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 0.94, "gamma": 0.68, "light": 0.12, "rim": 0.2, "soften": 1.0})
    # the flume's trestle post, behind the wheel
    px = FX0 + 52 + 0.5 * DX
    timber(ic, (px, fy(FX0 + 52) + FH - 30), (px - 4, 640), 34, "#a87448", "#6a4424")
    wheel(ic)
    deg = lambda a: math.radians(a)  # noqa: E731

    # water spilling off the paddles on the descending (right) side
    ribbon(ic, deg(296 + 360 / 14), 150, drift=10)
    ribbon(ic, deg(296 + 2 * 360 / 14), 200, drift=14)

    # the flume above the wheel and the water pouring out of it onto the top paddles
    flume(ic)
    hit = P(0.86 * R, deg(300), FZ0 + 0.02)
    start = (FX1 - 2, fy(FX1) + 10)
    pour(ic, start, (start[0] + 92, start[1] - 6), hit, FZ0 + 0.02, FZ1 - 0.02)
    hx, hy = P(0.88 * R, deg(300), 0.5)
    spray(ic, hx + 14, hy - 2, 130, 66)

    # millstone leaning on the wheel's foot, its shadow on the wheel
    mcx, mcy, mrx, mry, ex, ey = 346, 770, 134, 152, 44, 8
    sh = ic.mask("ellipse", (mcx - mrx + 50, mcy - mry + 30, mcx + mrx + ex + 60, mcy + mry + 40))
    ic.shade(sh, (8, 6, 4), 0.55, blur=24)
    millstone(ic, mcx, mcy, mrx, mry, ex, ey)
