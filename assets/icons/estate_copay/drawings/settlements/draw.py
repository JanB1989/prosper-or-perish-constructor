"""Village Founding Cost (group `settlements`: Settlement, Coastal Settlement).

A settlers' log hut being raised: fresh peeled log walls with round log ends at the corners, an open
doorway, and a bare roof frame (crossed rafter pairs and a ridge pole) with no covering yet, so the
dark inside of the new home shows through. In front a small pile of unpeeled logs, pale sawn ends to
the viewer, with a felling axe bitten into the top log.

Unlike vanilla's colonial log cabin (finished roof, chimney) the open roof frame says "being built";
unlike Forest and Herd Works (axe in a single sawn log end) the house is the main shape.

Every log, pole and rafter is a real cylinder in a small oblique projection (X right, Y up, Z away from
the viewer, depth going up and right), shaded per pixel from its surface normal with light from the
upper left, so the whole still life shares one light.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import SIZE, Icon, rgb

SEED = 23

# ---- projection and light -------------------------------------------------------------------------
KX, KY = 0.50, -0.30          # screen offset per unit of depth Z (away from the viewer: up and right)
OX, OY = 390.0, 720.0         # screen position of the world origin (cabin's front-left foot)


def unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


VIEW = unit((0.50, 0.30, 1.0))      # towards the viewer, in (X, Y, Zt) with Zt = -Z
LIGHT = unit((-0.55, 0.66, 0.52))   # upper left, a little from the front


def P(X: float, Y: float, Z: float) -> tuple[float, float]:
    return (OX + X + Z * KX, OY - Y + Z * KY)


def sdir(v) -> np.ndarray:
    """Screen offset of a world vector given in (X, Y, Zt)."""
    v = np.asarray(v, float)
    return np.array([v[..., 0] - v[..., 2] * KX, -v[..., 1] - v[..., 2] * KY])


def zt(d) -> np.ndarray:
    return np.array([d[0], d[1], -d[2]], float)


YY, XX = np.mgrid[0:SIZE, 0:SIZE].astype(float)

# ---- palettes (lambert value -> colour) ----------------------------------------------------------
PEELED = [(-1.0, "#2a1408"), (-0.35, "#542c0e"), (0.15, "#8a5024"), (0.55, "#b47236"), (0.85, "#d49656"), (1.0, "#eebc7c")]
POLE = [(-1.0, "#4a2a12"), (-0.35, "#7a4c22"), (0.15, "#b98244"), (0.55, "#e0ae6c"), (0.85, "#f4d296"), (1.0, "#fff0c8")]
POLE_FAR = [(-1.0, "#3a200c"), (-0.35, "#643c1a"), (0.15, "#9c6a36"), (0.55, "#c48e54"), (0.85, "#dcb07a"), (1.0, "#ecc89a")]
BARK = [(-1.0, "#22160c"), (-0.35, "#3e2a18"), (0.15, "#6a4a2c"), (0.55, "#8e6a44"), (0.85, "#ab8a5e"), (1.0, "#c4a47a")]
HELVE = [(-1.0, "#3a220e"), (-0.35, "#5e3a1a"), (0.15, "#9a6432"), (0.6, "#c88a4a"), (1.0, "#f0c088")]
CUT = ("#f6dca6", "#b98a52")     # sawn end: lit upper left -> shaded lower right


def ramp(lam: np.ndarray, stops) -> np.ndarray:
    vals = [s[0] for s in stops]
    cols = np.array([rgb(s[1]) for s in stops])
    return np.stack([np.interp(lam, vals, cols[:, i]) for i in range(3)], -1)


def put(ic: Icon, box, col: np.ndarray, mask: np.ndarray, noise: float = 0.2, chroma: float = 0.08) -> None:
    """Paste colour array ``col`` (box-sized) where ``mask`` (box-sized, bool or 0..1) is set."""
    x0, y0, x1, y1 = box
    col = col * (1 + noise * ic.noise[y0:y1, x0:x1])[..., None] * (1 + chroma * ic.chroma[y0:y1, x0:x1])
    img = Image.fromarray(np.clip(col, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    m = Image.fromarray((np.clip(mask.astype(float), 0, 1) * 255).astype("uint8"))
    ic.image.paste(img, (x0, y0), m)


def bbox(points, pad: float) -> tuple[int, int, int, int]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (max(0, int(min(xs) - pad)), max(0, int(min(ys) - pad)),
            min(SIZE, int(max(xs) + pad) + 1), min(SIZE, int(max(ys) + pad) + 1))


def disc_pts(c, axis, r: float, n: int = 64) -> list[tuple[float, float]]:
    """Screen outline of a disc of radius r centred at world point c, perpendicular to world axis."""
    A = unit(zt(axis))
    tmp = np.array([0.0, 1.0, 0.0]) if abs(A[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = unit(np.cross(A, tmp))
    e2 = np.cross(A, e1)
    cs = np.array(P(*c))
    out = []
    for th in np.linspace(0, 2 * math.pi, n, endpoint=False):
        off = sdir(r * (math.cos(th) * e1 + math.sin(th) * e2))
        out.append((cs[0] + off[0], cs[1] + off[1]))
    return out


def cyl(ic: Icon, w0, w1, r: float, stops, noise: float = 0.2, streak: float = 0.18, seam: float = 0.0,
        clip: Image.Image | None = None) -> Image.Image:
    """Cylinder (log, pole, rafter) between world points w0 and w1, shaded from its surface normals.

    ``streak`` adds grain/bark furrows along the axis; ``seam`` darkens the lower edge (contact shadow
    where it rests on the log below). Returns the full-canvas mask of the body."""
    a, b = np.array(P(*w0)), np.array(P(*w1))
    A = unit(zt(np.subtract(w1, w0)))
    u = unit(b - a)
    n = np.array([-u[1], u[0]])
    if n[1] < 0 or (abs(n[1]) < 1e-6 and n[0] < 0):   # n points down the screen (or right)
        n = -n
    Ls = float(np.linalg.norm(b - a))
    tmp = np.array([0.0, 1.0, 0.0]) if abs(A[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = unit(np.cross(A, tmp))
    e2 = np.cross(A, e1)
    th = np.linspace(0, 2 * math.pi, 1440, endpoint=False)
    N = np.outer(np.cos(th), e1) + np.outer(np.sin(th), e2)
    o = sdir(N).T @ n
    half = float(np.abs(o).max())
    vis = N @ VIEW > 0
    s_v, lam_v = o[vis] / half, N[vis] @ LIGHT
    order = np.argsort(s_v)
    s_v, lam_v = s_v[order], lam_v[order]
    R = half * r
    caps = [disc_pts(w0, np.subtract(w1, w0), r), disc_pts(w1, np.subtract(w1, w0), r)]
    box = bbox([tuple(a), tuple(b)] + caps[0] + caps[1], 4)
    x0, y0, x1, y1 = box
    rx, ry = XX[y0:y1, x0:x1] - a[0], YY[y0:y1, x0:x1] - a[1]
    t = rx * u[0] + ry * u[1]
    s = (rx * n[0] + ry * n[1]) / R
    full = Image.new("L", (SIZE, SIZE), 0)
    d = ImageDraw.Draw(full)
    d.polygon([tuple(a - n * R), tuple(b - n * R), tuple(b + n * R), tuple(a + n * R)], fill=255)
    for cp in caps:
        d.polygon(cp, fill=255)
    if clip is not None:
        full = Image.fromarray(np.minimum(np.asarray(full), np.asarray(clip)))
    m = np.asarray(full)[y0:y1, x0:x1] > 0
    lam = np.interp(np.clip(s, -1, 1), s_v, lam_v)
    col = ramp(lam, stops)
    if streak:
        rng = ic.rng
        ns, nt = max(6, int(R / 2.5)), max(4, int(Ls / 22) + 2)
        tex = Image.fromarray((rng.random((ns, nt)) * 255).astype("uint8")).resize(
            (max(2, int(Ls) + 1), max(2, int(2 * R) + 1)), Image.BICUBIC)
        tex = np.asarray(tex, float) / 255 - 0.5
        ti = np.clip(t, 0, tex.shape[1] - 1).astype(int)
        si = np.clip((s + 1) / 2 * (tex.shape[0] - 1), 0, tex.shape[0] - 1).astype(int)
        col = col * (1 + streak * 2.2 * tex[si, ti])[..., None]
    if seam:
        col = col * (1 - seam * np.clip((s - 0.55) / 0.45, 0, 1) ** 1.5)[..., None]
    put(ic, box, col, m, noise)
    return full


def cap(ic: Icon, c, axis, r: float, bark: str = "#5a3c22", rings: bool = True) -> None:
    """Visible sawn end of a log: bark rim, pale face lit upper left, growth rings, dark heart."""
    pts = disc_pts(c, axis, r)
    inner = disc_pts(c, axis, r * 0.84)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    ic.fill(ic.poly_mask(pts), bark, "#24160a", (min(ys), max(ys)), noise=0.2)
    ic.fill(ic.poly_mask(inner), CUT[0], CUT[1], radial=(min(xs) + (max(xs) - min(xs)) * 0.2,
                                                       min(ys) + (max(ys) - min(ys)) * 0.15,
                                                       (max(xs) - min(xs)) * 1.05), noise=0.12)
    cx, cy = P(*c)
    if rings:
        def paint(dr):
            for f in (0.66, 0.46, 0.26):
                dr.polygon(disc_pts(c, axis, r * f, 40), outline=(150, 100, 52, 120))
            hr = max(3.0, r * 0.08)
            dr.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=(120, 76, 36, 200))
            dr.line([(cx + 2, cy - 2), (cx + r * 0.55, cy - r * 0.5)], fill=(96, 60, 28, 150), width=3)
        ic.overlay(paint, ic.poly_mask(inner))
    # shaded lower right of the face
    ic.shade(ic.intersect(ic.poly_mask(inner), ic.mask("ellipse", (cx - r * 0.2, cy - r * 0.1, cx + r * 1.6, cy + r * 1.6))),
             (60, 30, 8), 0.22, blur=r * 0.25)


# ---- the hut ---------------------------------------------------------------------------------------
W, D = 340.0, 270.0     # width (X) and depth (Z) of the hut
H = 50.0                # one log course
NC = 5                  # courses on the end walls; the side walls carry one more (the wall plate)
RL = H * 0.54           # wall log radius
PR = 26.0               # log ends stand out this far at the corners
ROOF = 228.0            # ridge above the wall plate
DOOR = (196.0, 278.0)   # doorway in the front wall (X)
DOOR_C = 3              # courses cut for the doorway


def floor_and_interior(ic: Icon) -> None:
    top = 5 * H
    pts = [P(0, 0, 0), P(W, 0, 0), P(W, 0, D), P(W, top, D), P(0, top, D), P(0, 0, D)]
    ic.fill(ic.poly_mask(pts), "#3a2414", "#1e120a", noise=0.2)


def side_wall(ic: Icon, X: float) -> None:
    for k in range(NC + 1):
        y = (k + 0.5) * H
        cyl(ic, (X, y, -PR), (X, y, D + PR), RL, PEELED, seam=0.55, streak=0.16)


def end_wall(ic: Icon, Z: float, door: bool = False) -> None:
    for k in range(NC):
        y = (k + 0.5) * H
        if door and k < DOOR_C:
            cyl(ic, (-PR * 0.4, y, Z), (DOOR[0], y, Z), RL, PEELED, seam=0.55, streak=0.16)
            cyl(ic, (DOOR[1], y, Z), (W + RL * 0.3, y, Z), RL, PEELED, seam=0.55, streak=0.16)
            cap(ic, (DOOR[0], y, Z), (1, 0, 0), RL, rings=False)
        else:
            cyl(ic, (-PR * 0.4, y, Z), (W + RL * 0.3, y, Z), RL, PEELED, seam=0.55, streak=0.16)


def interior_shadow(ic: Icon) -> None:
    """Inside the open walls: the back wall's inner face in the shadow of the left wall, darker low down."""
    top = (NC + 0.5) * H
    opening = ic.poly_mask([P(RL, top, 0), P(W - RL, top, 0), P(W - RL, top, D), P(RL, top, D)])
    back = ic.poly_mask([P(RL, 0, D - RL), P(W - RL, 0, D - RL), P(W - RL, NC * H, D - RL), P(RL, NC * H, D - RL)])
    region = ic.intersect(opening, back)
    ic.shade(region, (20, 10, 4), 0.62, blur=6)
    # the front wall shades the lower part of the inside
    lo = ic.poly_mask([P(0, NC * H, D - RL), P(W, NC * H, D - RL), P(W, NC * H - 70, D - RL), P(0, NC * H - 70, D - RL)])
    ic.shade(ic.intersect(region, lo), (10, 4, 0), 0.4, blur=10)
    # cast shadow of the left wall falling across the back wall (light from the left)
    x0, y0 = P(0, NC * H, D)
    sh = ic.poly_mask([(x0 - 40, y0 - 60), (x0 + 150, y0 - 60), (x0 + 60, y0 + 260), (x0 - 40, y0 + 260)])
    ic.shade(ic.intersect(region, sh), (12, 6, 2), 0.5, blur=18)


def door_frame(ic: Icon) -> None:
    top = DOOR_C * H
    for x in DOOR:
        cyl(ic, (x, 0, -8), (x, top + 6, -8), 12, POLE, streak=0.1)
    # the open doorway shows the dark inside, a little light on its floor
    ic.shade(ic.poly_mask([P(DOOR[0] + 12, 0, 0), P(DOOR[1] - 12, 0, 0), P(DOOR[1] - 12, 0, 160),
                           P(DOOR[0] + 12, 0, 160)]), (140, 96, 56), 0.25, blur=10)


def rafter_pair(ic: Icon, Z: float, stops=None) -> None:
    plate = (NC + 1) * H                      # top of the side walls' plate logs
    run, over, tip = W / 2, 46.0, 40.0
    L = math.hypot(run, ROOF)
    cx, sy = run / L, ROOF / L
    for sgn in (1, -1):
        x_foot = W / 2 - sgn * (run + over * cx)
        x_tip = W / 2 + sgn * tip * cx
        a = (x_foot, plate - over * sy - 6, Z)
        b = (x_tip, plate + ROOF + tip * sy, Z)
        cyl(ic, a, b, RAFTER_R, stops or POLE, streak=0.12, noise=0.16)


def chinking(ic: Icon) -> None:
    """Moss stuffed into the seams between the courses of the front and the near side wall."""
    moss = (104, 112, 62, 150)
    for k in range(1, NC + 1):
        y = k * H + 2
        segs = [((-PR * 0.3, DOOR[0] - 4) if k <= DOOR_C else (-PR * 0.3, W)), ((DOOR[1] + 4, W) if k <= DOOR_C else None)]
        for seg in segs:
            if seg:
                ic.line([P(seg[0], y, -RL * 0.9), P(seg[1], y, -RL * 0.9)], 5, moss)
        ic.line([P(W + RL * 0.9, y, 0), P(W + RL * 0.9, y, D + PR * 0.6)], 5, moss)


def ridge(ic: Icon) -> None:
    y = (NC + 1) * H + ROOF - 4
    cyl(ic, (W / 2, y, -40), (W / 2, y, D + 40), 20.0, POLE, streak=0.12, noise=0.16)


RAFTER_R = 19.0
LATH = (0.38, 0.6, 0.82)       # laths across the rafters, as fractions of the rafter from wall plate to ridge


def roof_point(sgn: int, f: float, lift: float) -> tuple[float, float]:
    """(X, Y) on a roof slope (sgn +1 = near/right slope, -1 = far/left) at fraction f from the wall plate
    to the ridge, ``lift`` above the rafters' axis."""
    plate = (NC + 1) * H
    run = W / 2
    L = math.hypot(run, ROOF)
    cx, sy = run / L, ROOF / L
    x = W / 2 + sgn * run * (1 - f)
    y = plate - 6 + f * ROOF
    nx, ny = sgn * sy, cx                    # outward normal of the slope
    return x + nx * lift, y + ny * lift


def laths(ic: Icon, sgn: int, stops=None) -> None:
    for f in LATH:
        x, y = roof_point(sgn, f, RAFTER_R + 7)
        cyl(ic, (x, y, -22), (x, y, D + 14), 8.5, stops or POLE, streak=0.1, noise=0.14)


def hut(ic: Icon) -> None:
    floor_and_interior(ic)
    end_wall(ic, D)                           # back wall (only its inner face shows)
    side_wall(ic, 0)                          # left wall (its top and inner face show)
    interior_shadow(ic)
    side_wall(ic, W)                          # right wall, in shade
    end_wall(ic, 0, door=True)                # front gable wall with the doorway
    chinking(ic)
    door_frame(ic)
    for k in range(NC + 1):                   # the side walls' log ends standing out at the front corners
        y = (k + 0.5) * H
        for X in (0, W):
            cap(ic, (X, y, -PR), (0, 0, -1), RL)
    # roof frame back to front: far laths, rafters with the ridge pole in their crossed tips, near laths;
    # the far parts a shade darker so the front pair stands out as the hut's gable
    laths(ic, -1, POLE_FAR)
    rafter_pair(ic, D - 6, POLE_FAR)
    ridge(ic)
    rafter_pair(ic, 4)
    laths(ic, 1)


# ---- log pile and axe ------------------------------------------------------------------------------
PILE_R = 47.0
PILE_Z = (-280.0, -70.0)
PILE_X = ((0.0, 96.0), (48.0,))


def pile(ic: Icon) -> tuple[float, float]:
    z0, z1 = PILE_Z
    r = PILE_R
    top_y = r + 2 * r * 0.86
    rows = [[(x, r) for x in PILE_X[0]], [(x, top_y) for x in PILE_X[1]]]
    # contact shadow on the front wall and the ground behind the pile
    gl = [P(PILE_X[0][0] - r, 0, z1), P(PILE_X[0][-1] + r * 1.6, 0, z1), P(PILE_X[0][-1] + r * 1.6, top_y + r, z1 + 40),
          P(PILE_X[0][0] - r, top_y + r, z1 + 40)]
    ic.shade(ic.poly_mask(gl), (10, 4, 0), 0.4, blur=16)
    for row in rows:
        for x, y in row:
            zz = z0 + ic.random.uniform(-14, 14)
            cyl(ic, (x, y, zz), (x, y, z1), r, BARK, streak=0.34, noise=0.26, seam=0.35)
            cap(ic, (x, y, zz), (0, 0, -1), r)
    return PILE_X[1][0], top_y


def axe(ic: Icon, x: float, y: float) -> None:
    """Felling axe bitten into the top of the pile's top log: the broad blade's face to the viewer, its
    edge just sunk into the bark, the helve rising up and to the left."""
    bx, by = P(x - 4, y + PILE_R * 0.9, -215)    # where the edge bites
    nb = unit((-0.78, 0.62))                     # from the eye towards the edge (down and left)
    uh = unit((-0.62, -0.78))                    # from the eye along the helve (up and left)
    reach = 96.0
    ex, ey = bx - nb[0] * reach, by - nb[1] * reach

    def L(h, b):                                 # head-local: h along the helve, b towards the edge
        return (ex + uh[0] * h + nb[0] * b, ey + uh[1] * h + nb[1] * b)

    # the helve: a turned ash handle, lit on its upper left
    hx1, hy1 = L(175, 4)
    hx0, hy0 = L(-30, -2)
    lay = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(lay).line([(hx0, hy0), (hx1, hy1)], fill=255, width=26)
    ic.fill(lay, "#e2a866", "#6e4220", (hx1, hx0), vertical=False, noise=0.16)
    ic.shade(ic.poly_mask([L(-30, 13), L(175, 13), L(175, 2), L(-30, 2)]), (40, 18, 4), 0.5, blur=3)
    ic.line([L(-20, -6), L(165, -6)], 4, (255, 236, 200, 120))
    # the iron head: thick poll round the eye, narrow neck, broad flaring blade with a curved edge
    head = [L(-24, -30), L(26, -30), L(30, 0), L(20, 34), L(42, 74), L(48, reach + 6), L(10, reach + 14),
            L(-36, reach + 4), L(-44, reach - 8), L(-20, 56), L(-24, 20)]
    m = ic.poly_mask(head)
    hxs = [p[0] for p in head]
    ic.fill(m, "#d4d8d8", "#4a4e54", (min(hxs), max(hxs)), vertical=False, noise=0.12)
    ic.shade(ic.intersect(m, ic.poly_mask([L(-26, -32), L(28, -32), L(10, 40), L(-30, 40)])), (20, 22, 26), 0.35, blur=6)
    ic.shade(ic.poly_mask([L(46, reach + 4), L(10, reach + 12), L(-38, reach + 2), L(-34, reach - 14), L(8, reach - 2),
                           L(40, reach - 10)]), (255, 255, 250), 0.55, blur=3)   # the honed edge catches the light
    ic.shade(ic.poly_mask([L(28, -28), L(30, 0), L(20, 34), L(42, 74), L(30, 74), L(10, 30)]), (0, 0, 0), 0.4, blur=4)
    ic.outline(head, 4, (26, 22, 20, 210))
    # the split the edge opened in the bark
    ic.line([L(-34, reach + 8), L(46, reach + 10)], 6, (24, 14, 6, 200))


def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 0.96, "gamma": 0.84, "light": 0.10, "rim": 0.22, "soften": 1.0})
    hut(ic)
    x, y = pile(ic)
    axe(ic, x, y)
