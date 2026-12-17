"""Fortification Cost (group forts): a squat round stone tower with a crenellated crown on
machicolation corbels, a battered foot, and a stub of crenellated curtain wall to its right with a
red pennon flying from its walk.

Identity: the round crenellated crown and the corbel ring read as "fortification" at 64 px; the
round drum, corbels and wall stub keep it apart from vanilla's square sandstone fort tower. The
pennon sits on the wall, not the tower, so it fills the empty upper right without shrinking the
tower; the coin stack of the shared finish lands on the lower curtain wall.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon

SEED = 11

# ---- layout (1024 canvas) ------------------------------------------------------------------------
DY = 100
BANNER = "wall"      # "tower", "wall" or None
CX = 380            # tower axis
R = 196             # shaft radius
RP = 236            # parapet outer radius (overhangs the shaft on the corbels)
TH = 32             # parapet thickness
RI = RP - TH        # parapet inner radius
K = 0.22            # ellipse ratio of horizontal circles (camera slightly above)
YT = 250 + DY       # parapet top rim (ellipse centre)
YPB = 370 + DY      # parapet foot
CORB = 64           # corbel depth below the parapet
YB = 720 + DY       # shaft foot (cordon)
YF = 806 + DY       # batter foot
RB = 228            # batter foot radius
HM = 88             # merlon height
FRONT = (-1.30, -0.65, 0.0, 0.65, 1.30)      # front merlon centres (rad from the front)
BACK = (2.20, 2.85, 3.43, 4.08)              # back merlons, between the front ones
MERLON = 0.21                                 # merlon half width (rad)

# curtain wall
WX0, WX1 = 540, 960
YM = 476 + DY       # merlon tops (front face)
YC = 552 + DY       # crenel sill / wall face top
YWB = YC - 28       # back edge of the wall walk
WMERL = ((614, 676), (722, 784), (830, 892), (938, 960))

# ---- palette -----------------------------------------------------------------------------------
STONE = [(0.00, (36, 27, 30)), (0.20, (76, 52, 38)), (0.42, (142, 102, 58)), (0.66, (200, 156, 90)),
         (0.86, (232, 196, 130)), (1.00, (248, 228, 172))]
TOP = (232, 214, 168)
TOP_DK = (190, 168, 124)
LX, LZ = -0.62, 0.78          # light direction in the horizontal plane (x right, z towards viewer)


# ---- helpers -----------------------------------------------------------------------------------
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def layer() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    lay = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    return lay, ImageDraw.Draw(lay)


def composite(ic: Icon, lay: Image.Image, mask: Image.Image | None = None) -> None:
    if mask is not None:
        clip = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
        clip.paste(lay, (0, 0), mask)
        lay = clip
    ic.image.alpha_composite(lay)


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def lit_out(u):
    """Light on the outside of a vertical drum; u = sin(angle from the front), -1 left .. 1 right."""
    u = np.clip(u, -1, 1)
    c = np.sqrt(np.clip(1 - u * u, 0, 1))
    d = np.clip(LX * u + LZ * c, 0, 1)
    bounce = 0.07 * np.clip((u - 0.80) / 0.2, 0, 1)          # reflected light on the far right edge
    return 0.06 + 0.92 * d ** 1.35 + bounce


def lit_in(u):
    """Light on the inner face of the far parapet (faces the viewer): brightest right of centre."""
    u = np.clip(u, -1, 1)
    c = np.sqrt(np.clip(1 - u * u, 0, 1))
    return 0.08 + 0.80 * np.clip(-LX * u + LZ * c, 0, 1)


def ramp(f, stops=STONE) -> np.ndarray:
    f = np.clip(f, 0, 1)
    xs = [s[0] for s in stops]
    return np.stack([np.interp(f, xs, [s[1][i] for s in stops]) for i in range(3)], -1)


def paint(ic: Icon, mask: Image.Image, f, stops=STONE, noise: float = 0.14, chroma: float = 0.05) -> None:
    """Paint a mask with a per-pixel light value f (0 dark .. 1 lit) through the stone ramp."""
    col = ramp(f, stops) * (1 + noise * ic.noise)[..., None] * (1 + chroma * ic.chroma)
    ic.image.paste(ic._layer(col), (0, 0), mask)


def arc(cx: float, r: float, yc: float, t0: float, t1: float, n: int = 48) -> list[tuple[float, float]]:
    """Points of a horizontal circle (radius r, centre height yc) from angle t0 to t1 (0 = front)."""
    return [(cx + r * math.sin(t), yc + K * r * math.cos(t)) for t in np.linspace(t0, t1, n)]


def drum_masonry(ic: Icon, clip: Image.Image, r_at, y0: float, y1: float, course=(30, 40),
                 step=(0.17, 0.30), lit: int = 90, shadow: int = 120, light=lit_out) -> None:
    """Ashlar courses wrapped round a drum: blocks compress towards the edges, every block has its
    own tone, a lit top edge (by the light at its angle) and a dark lower edge and joint."""
    rnd = ic.random
    lay, d = layer()
    y, k = y0, 0
    while y < y1:
        yb = y + rnd.uniform(*course)
        t = -math.pi / 2 - rnd.uniform(0, step[1] * (0.9 if k % 2 else 0.4))
        while t < math.pi / 2:
            w = rnd.uniform(*step)
            ta, tb = max(t, -math.pi / 2), min(t + w, math.pi / 2)
            if tb - ta > 0.03:
                ra, rb = r_at(y), r_at(yb)
                top = [(CX + ra * math.sin(s), y + K * ra * math.cos(s)) for s in np.linspace(ta, tb, 8)]
                bot = [(CX + rb * math.sin(s), yb + K * rb * math.cos(s)) for s in np.linspace(tb, ta, 8)]
                f = float(light(math.sin((ta + tb) / 2)))
                tone = rnd.uniform(-1, 1)
                if rnd.random() < 0.05:
                    d.polygon(top + bot, fill=(92, 98, 58, 50))
                elif tone > 0:
                    d.polygon(top + bot, fill=(255, 238, 205, int(tone * 34 * (0.4 + f))))
                else:
                    d.polygon(top + bot, fill=(26, 18, 12, int(-tone * 52)))
                d.line(top[1:-1], fill=(255, 244, 220, int(lit * min(1.0, f * 1.1))), width=4)
                d.line(bot, fill=(26, 20, 16, shadow), width=5)
                d.line([top[-1], bot[0]], fill=(26, 20, 16, int(shadow * 0.75)), width=4)
                d.line([bot[-1], top[0]], fill=(255, 244, 220, int(lit * 0.45 * f)), width=3)
            t += w
        y, k = yb, k + 1
    composite(ic, lay, clip)


def flat_masonry(ic: Icon, box, clip: Image.Image, course: float = 36, lit: int = 70, shadow: int = 125) -> None:
    """Ashlar on a flat face square to the viewer (the curtain wall)."""
    x0, y0, x1, y1 = box
    rnd = ic.random.uniform
    lay, d = layer()
    y = y0 + rnd(-course * 0.5, 0)
    while y < y1:
        h = course * rnd(0.85, 1.12)
        x = x0 - rnd(0, course * 1.6)
        while x < x1:
            w = course * rnd(1.4, 2.6)
            j = lambda: rnd(-2, 2)  # noqa: E731
            q = [(x + 2 + j(), y + 2 + j()), (x + w - 2 + j(), y + 2 + j()), (x + w - 2 + j(), y + h - 2 + j()),
                 (x + 2 + j(), y + h - 2 + j())]
            t = rnd(-1, 1)
            if ic.random.random() < 0.05:
                d.polygon(q, fill=(92, 98, 58, 50))
            elif t < 0:
                d.polygon(q, fill=(24, 16, 10, int(-t * 55)))
            else:
                d.polygon(q, fill=(255, 240, 215, int(t * 34)))
            d.line([q[3], q[0], q[1]], fill=(255, 244, 225, lit), width=4)
            d.line([q[1], q[2], q[3]], fill=(28, 20, 15, shadow), width=5)
            x += w
        y += h
    composite(ic, lay, clip)


def streaks(ic: Icon, clip: Image.Image, x0: float, x1: float, y0: float, n: int, length=(80, 260)) -> None:
    """Rain grime running down from a ledge."""
    rnd = ic.random
    for _ in range(n):
        sx = rnd.uniform(x0, x1)
        ln = rnd.uniform(*length)
        w = rnd.uniform(5, 13)
        tint(ic, ic.poly_mask([(sx - w, y0), (sx + w, y0), (sx + w * 0.4, y0 + ln), (sx - w * 0.4, y0 + ln)]), clip,
             (34, 28, 22), rnd.uniform(0.10, 0.22), blur=6)


def slit(ic: Icon, x: float, y0: float, y1: float, w: float, cross: bool = False) -> None:
    """Arrow loop: dark slot with a lit right splay and a shadowed left splay (light from the left)."""
    s = w * 0.9
    ic.fill(ic.poly_mask([(x + w / 2, y0 - 6), (x + w / 2 + s, y0 + 4), (x + w / 2 + s, y1 - 4), (x + w / 2, y1 + 6)]),
            (214, 192, 146), (160, 136, 98), (y0, y1), noise=0.12)
    ic.fill(ic.poly_mask([(x - w / 2 - s, y0 + 4), (x - w / 2, y0 - 6), (x - w / 2, y1 + 6), (x - w / 2 - s, y1 - 4)]),
            (88, 74, 58), (64, 54, 44), (y0, y1), noise=0.12)
    ic.fill(ic.mask("rectangle", (x - w / 2, y0, x + w / 2, y1)), (30, 24, 22), (14, 11, 10), (y0, y1), noise=0.05)
    if cross:
        ym = (y0 + y1) / 2 - (y1 - y0) * 0.06
        ic.fill(ic.mask("rectangle", (x - w * 2.2, ym - w * 0.42, x + w * 2.2, ym + w * 0.42)), (30, 24, 22),
                (14, 11, 10), (ym - w, ym + w), noise=0.05)
        ic.line([(x - w * 2.2, ym + w * 0.5), (x + w * 2.2, ym + w * 0.5)], 3, (240, 224, 186, 120))


RED = [(0.00, (52, 8, 12)), (0.30, (118, 18, 22)), (0.62, (176, 34, 30)), (0.86, (214, 70, 50)), (1.00, (236, 118, 86))]


def banner(ic: Icon, x: float, ybase: float, ytop: float, length: float = 330, height: float = 124) -> None:
    """Swallow-tailed pennon on a pole standing inside the crown, flying to the right in folds."""
    xx, yy = ic._xx, ic._yy
    pole = ic.poly_mask([(x - 7, ytop), (x + 7, ytop), (x + 8, ybase), (x - 8, ybase)])
    ic.fill(pole, (132, 92, 56), (56, 36, 22), (x - 8, x + 8), vertical=False, noise=0.1)
    y0 = ytop + 16

    def centre(t):
        return y0 + height / 2 + 46 * t + 22 * math.sin(2 * math.pi * 0.95 * t + 0.5) * t ** 0.7

    def half(t):
        return height / 2 * (1 - 0.30 * t)

    ts = np.linspace(0, 1, 64)
    top = [(x + 6 + length * t, centre(t) - half(t)) for t in ts]
    bot = [(x + 6 + length * t, centre(t) + half(t)) for t in ts[::-1]]
    notch = (x + 6 + length * 0.78, centre(0.78))
    cloth = ic.poly_mask(top + [notch] + bot)
    t = np.clip((xx - x - 6) / length, 0, 1)
    fold = np.cos(2 * math.pi * 0.95 * t + 0.5 + 0.9)
    cy = np.array([centre(v) for v in np.linspace(0, 1, 256)])[np.clip((t * 255).astype(int), 0, 255)]
    vert = np.clip((yy - cy) / height, -0.5, 0.5)
    f = 0.70 + 0.26 * fold - 0.22 * t - 0.30 * vert
    paint(ic, cloth, f, RED, noise=0.10, chroma=0.04)
    # a gold border along the hoist and a fine gold edge on top
    ic.fill(ic.intersect(cloth, ic.mask("rectangle", (x + 4, 0, x + 30, SIZE))), (236, 196, 96), (150, 102, 34),
            (y0, y0 + height), noise=0.1)
    ic.line(top[2:-4], 4, (255, 220, 150, 120))
    ic.ellipse((x - 17, ytop - 30, x + 17, ytop + 4), "#f4d47c", "#8a5c18", edge=3)

def draw(ic: Icon) -> None:
    xx, yy = ic._xx, ic._yy

    # silhouettes
    shaft = ic.poly_mask([(CX - R, YPB), (CX + R, YPB)] + arc(CX, R, YB, math.pi / 2, -math.pi / 2))
    batter = ic.poly_mask(arc(CX, R, YB, -math.pi / 2, math.pi / 2) + arc(CX, RB, YF, math.pi / 2, -math.pi / 2))
    parapet = ic.poly_mask(arc(CX, RP, YT, -math.pi / 2, math.pi / 2) + arc(CX, RP, YPB, math.pi / 2, -math.pi / 2))
    crown_top = ic.mask("ellipse", (CX - RP, YT - K * RP, CX + RP, YT + K * RP))
    tower = union(shaft, batter, parapet, crown_top)

    # ---------------------------------------------------------------- curtain wall (behind the tower)
    face = ic.mask("rectangle", (WX0, YC, WX1, YF + 30))
    walk = ic.mask("rectangle", (WX0, YWB, WX1, YC))
    merl = union(*[ic.mask("rectangle", (a, YM, b, YC)) for a, b in WMERL])
    caps = union(*[ic.mask("rectangle", (a, YM - 18, b, YM)) for a, b in WMERL])
    fw = 0.60 - 0.16 * np.clip((xx - WX0) / (WX1 - WX0), 0, 1) - 0.12 * np.clip((yy - YC) / 400, 0, 1)
    paint(ic, walk, np.full((SIZE, SIZE), 0.80))
    if BANNER == "wall":     # a banner on the wall walk, flying over the curtain
        banner(ic, 699, YC, 246, length=256, height=134)
    tint(ic, ic.mask("rectangle", (WX0, YC - 10, WX1, YC)), walk, (40, 30, 20), 0.35, blur=3)
    paint(ic, union(face, merl), fw)
    flat_masonry(ic, (WX0, YM, WX1, YF + 30), union(face, merl), course=44)
    paint(ic, caps, np.full((SIZE, SIZE), 0.92))
    for a, b in WMERL:      # each merlon shades the walk to its right, the cap lip shades the face
        tint(ic, ic.mask("rectangle", (b, YWB, b + 26, YC)), walk, (30, 22, 16), 0.45, blur=4)
        tint(ic, ic.mask("rectangle", (a, YM, b, YM + 12)), merl, (30, 22, 16), 0.30, blur=4)
        ic.line([(a + 3, YM - 16), (b - 3, YM - 16)], 3, (255, 246, 222, 130))
    tint(ic, ic.mask("rectangle", (WX0, YC, WX1, YC + 14)), face, (30, 22, 16), 0.28, blur=5)
    streaks(ic, face, WX0 + 40, WX1, YC + 10, 9, (60, 200))
    tint(ic, ic.mask("rectangle", (WX0, YF - 80, WX1, YF + 40)), face, (26, 32, 22), 0.40, blur=26)
    # cast shadow of the tower on the wall (light from the upper left)
    sh = Image.new("L", (SIZE, SIZE), 0)
    sh.paste(tower, (70, 46))
    tint(ic, sh, union(face, merl, walk, caps), (24, 18, 14), 0.55, blur=16)

    # ---------------------------------------------------------------- crown: top ring, inside, back merlons
    paint(ic, crown_top, 0.86 - 0.10 * np.clip((xx - CX) / RP, -1, 1), noise=0.14)
    inner = ic.mask("ellipse", (CX - RI, YT - K * RI, CX + RI, YT + K * RI))
    u = (xx - CX) / RI
    c = np.sqrt(np.clip(1 - u * u, 0, 1))
    tv = np.clip((yy - (YT - K * RI * c)) / np.maximum(2 * K * RI * c, 1), 0, 1)
    paint(ic, inner, lit_in(u) * 0.78 * (1 - 0.70 * tv))
    for tc in BACK:         # inner faces of the far merlons, their caps above them
        ta, tb = tc - MERLON, tc + MERLON
        base = arc(CX, RI, YT, ta, tb, 16)
        face_pts = [(x, y - HM) for x, y in base] + base[::-1]
        fm = ic.poly_mask(face_pts)
        uu = (xx - CX) / RI
        paint(ic, fm, lit_in(uu) * 0.92)
        cap = [(x, y - HM) for x, y in arc(CX, RP, YT, ta, tb, 16)] + [(x, y - HM) for x, y in base[::-1]]
        paint(ic, ic.poly_mask(cap), np.full((SIZE, SIZE), 0.90))
        tint(ic, ic.poly_mask([(x, y + 4) for x, y in base] + [(x, y - 30) for x, y in base[::-1]]), fm,
             (20, 14, 10), 0.30, blur=8)
    if BANNER == "tower":
        banner(ic, CX + 112, YT + 60, 96, length=350, height=140)

    # ---------------------------------------------------------------- shaft and batter
    uS = (xx - CX) / R
    paint(ic, shaft, lit_out(uS) - 0.05 * np.clip((yy - YPB) / (YB - YPB), 0, 1))
    drum_masonry(ic, shaft, lambda y: R, YPB - 10, YB + 10)
    rr = R + (RB - R) * np.clip((yy - YB) / (YF - YB), 0, 1)
    paint(ic, batter, lit_out((xx - CX) / rr) * 0.93 + 0.04)
    drum_masonry(ic, batter, lambda y: R + (RB - R) * min(max((y - YB) / (YF - YB), 0), 1), YB - 4, YF + 50,
                 course=(26, 34))
    # cordon (rounded string course) at the shaft foot
    cord = ic.poly_mask(arc(CX, R + 12, YB - 16, -math.pi / 2, math.pi / 2) + arc(CX, R + 12, YB + 10, math.pi / 2, -math.pi / 2))
    paint(ic, cord, lit_out((xx - CX) / (R + 12)) * 1.05 + 0.04, noise=0.12)
    tint(ic, ic.poly_mask(arc(CX, R + 12, YB - 2, -math.pi / 2, math.pi / 2) + arc(CX, R + 12, YB + 12, math.pi / 2, -math.pi / 2)),
         cord, (24, 18, 14), 0.45, blur=3)
    tint(ic, ic.poly_mask(arc(CX, RB, YB + 8, -math.pi / 2, math.pi / 2) + arc(CX, RB, YB + 36, math.pi / 2, -math.pi / 2)),
         batter, (20, 14, 10), 0.45, blur=8)
    # damp foot and moss
    tint(ic, ic.poly_mask(arc(CX, RB, YF - 70, -math.pi / 2, math.pi / 2) + arc(CX, RB + 10, YF + 60, math.pi / 2, -math.pi / 2)),
         batter, (28, 34, 22), 0.45, blur=20)
    for _ in range(9):
        t = ic.random.uniform(-1.3, 1.0)
        mx = CX + RB * math.sin(t)
        my = YF + K * RB * math.cos(t) - ic.random.uniform(10, 50)
        tint(ic, ic.poly_mask(ic.jitter(mx, my, ic.random.uniform(18, 34), ic.random.uniform(8, 16), 8, 0.3)), batter,
             (88, 104, 50), ic.random.uniform(0.25, 0.45), blur=4)

    # arrow loops
    slit(ic, CX - 58, YPB + 150, YPB + 270, 16)
    slit(ic, CX + 100, YPB + 230, YPB + 300, 11)

    # weathering
    streaks(ic, shaft, CX - R + 30, CX + R - 20, YPB + CORB, 12, (90, 330))
    tint(ic, ic.mask("rectangle", (CX - R - 20, YB - 120, CX + R + 20, YB)), shaft, (30, 28, 20), 0.18, blur=30)

    # ---------------------------------------------------------------- corbel ring under the parapet
    band = ic.poly_mask(arc(CX, R, YPB - 30, -math.pi / 2, math.pi / 2) + arc(CX, R, YPB + CORB + 46, math.pi / 2, -math.pi / 2))
    tint(ic, band, shaft, (14, 10, 8), 0.72, blur=10)
    # the outermost corbels in profile close the step from parapet to shaft
    for sgn, f in ((-1, 0.62), (1, 0.16)):
        prof = [(CX + sgn * RP, YPB - 8), (CX + sgn * (R - 2), YPB - 8), (CX + sgn * (R - 2), YPB + CORB),
                (CX + sgn * (R + 4), YPB + CORB), (CX + sgn * (R + 14), YPB + CORB * 0.62),
                (CX + sgn * (R + 26), YPB + CORB * 0.30), (CX + sgn * RP, YPB + 6)]
        paint(ic, ic.poly_mask(prof), np.full((SIZE, SIZE), f))
    for tc in np.arange(-1.46, 1.47, 0.205):
        top = arc(CX, RP - 4, YPB - 6, tc - 0.06, tc + 0.06, 8)
        bot = arc(CX, R + 6, YPB + CORB, tc + 0.035, tc - 0.035, 8)
        cm = ic.poly_mask(top + bot)
        f = float(lit_out(math.sin(tc)))
        ic.fill(cm, tuple(int(v) for v in ramp(min(1, f + 0.08))), tuple(int(v) for v in ramp(f * 0.62)),
                (YPB - 6, YPB + CORB + 30), noise=0.12)
        ic.line([top[0], bot[-1]], 3, (255, 244, 220, int(110 * f)))

    # ---------------------------------------------------------------- parapet face
    uP = (xx - CX) / RP
    paint(ic, parapet, lit_out(uP) + 0.02)
    drum_masonry(ic, parapet, lambda y: RP, YT - 30, YPB + 30, course=(28, 36), step=(0.16, 0.26))
    tint(ic, ic.poly_mask(arc(CX, RP, YPB - 22, -math.pi / 2, math.pi / 2) + arc(CX, RP, YPB + 4, math.pi / 2, -math.pi / 2)),
         parapet, (24, 18, 14), 0.35, blur=6)
    ic.line(arc(CX, RP, YT + 3, -1.5, 1.5), 4, (255, 246, 222, 120))
    streaks(ic, parapet, CX - RP + 30, CX + RP - 30, YT + 30, 10, (40, 110))

    # ---------------------------------------------------------------- front merlons
    for tc in FRONT:
        ta, tb = max(tc - MERLON, -math.pi / 2), min(tc + MERLON, math.pi / 2)
        base = arc(CX, RP, YT, ta, tb, 16)
        fpts = [(x, y - HM) for x, y in base] + base[::-1]
        fm = ic.poly_mask(fpts)
        paint(ic, fm, lit_out(uP) + 0.03)
        drum_masonry(ic, fm, lambda y: RP, YT - HM - 60, YT + 60, course=(28, 34), step=(0.14, 0.22))
        # visible cut face towards the centre of the picture
        tend = tb if tc < 0 else ta
        if abs(tc) > 0.1:
            o = (CX + RP * math.sin(tend), YT + K * RP * math.cos(tend))
            i = (CX + RI * math.sin(tend), YT + K * RI * math.cos(tend))
            end = [(o[0], o[1] - HM), (i[0], i[1] - HM), i, o]
            fe = 0.42 if tc < 0 else 0.95
            paint(ic, ic.poly_mask(end), np.full((SIZE, SIZE), fe))
        cap = [(x, y - HM) for x, y in arc(CX, RP, YT, ta, tb, 16)] + \
              [(x, y - HM) for x, y in arc(CX, RI, YT, tb, ta, 16)]
        paint(ic, ic.poly_mask(cap), np.full((SIZE, SIZE), 0.95))
        ic.line([(x, y - HM) for x, y in arc(CX, RP, YT, ta + 0.02, tb - 0.02, 12)], 3, (255, 248, 226, 150))
        tint(ic, ic.poly_mask([(x, y - HM) for x, y in base] + [(x, y - HM + 14) for x, y in base[::-1]]), fm,
             (24, 18, 14), 0.25, blur=4)

    ic.grade = {"mute": 1.0, "gamma": 0.86, "light": 0.10, "rim": 0.22, "soften": 1.0}
