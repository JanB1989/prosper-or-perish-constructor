"""Textile Works cost modifier icon (group `textiles`): three dyed cloth bolts stacked in a pyramid,
ends to the front left, with a polished weaver's boat shuttle lying across them.

The bolts are ray-traced on the 1024 px canvas (orthographic camera from the front and a little
above, light from the upper left): every pixel gets a real normal, cast shadow from the other bolts
and contact darkening in the grooves, then a per-material colour ramp and the kit's painterly noise.
The cut ends show the wound cloth as a spiral of layers around a wooden core; woven border stripes
and twine ties run round the bolts, the outer layer's loose edge runs along each one. The shuttle
is a 2.5D height field (rounded top, side band, open slot with an ivory yarn pirn, steel tips).

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/textiles/draw.py
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.canvas import rgb

SEED = 11
S = 1024


def unit(*v: float) -> np.ndarray:
    a = np.array(v, float)
    return a / np.linalg.norm(a)


# ---------------------------------------------------------------- camera and light (world: x right, y up, z to viewer)
PITCH = math.radians(27)
FWD = np.array([0.0, -math.sin(PITCH), -math.cos(PITCH)])  # view direction
CUP = np.array([0.0, math.cos(PITCH), -math.sin(PITCH)])  # screen up
CRT = np.array([1.0, 0.0, 0.0])  # screen right
LIGHT = unit(-0.66, 0.62, 0.46)
HALF = unit(*(LIGHT - FWD))
UP = np.array([0.0, 1.0, 0.0])

ALPHA = math.radians(36)  # bolt axes: back and to the right
AX = np.array([math.cos(ALPHA), 0.0, -math.sin(ALPHA)])
SIDE = np.array([math.sin(ALPHA), 0.0, math.cos(ALPHA)])  # horizontal, perpendicular to the axes (front right)

# colour ramps: value 0 (deep shadow) .. 1 (highlight); shadows shift deeper, lights warmer
CRIMSON = [(0.0, "#2a060c"), (0.28, "#621320"), (0.55, "#a5222a"), (0.78, "#d34434"), (0.93, "#ec7550"),
           (1.0, "#f8b08a")]
INDIGO = [(0.0, "#0a1230"), (0.28, "#1b3166"), (0.55, "#3158a2"), (0.78, "#5584c8"), (0.93, "#8ab2e0"),
          (1.0, "#c6ddf2")]
GREEN = [(0.0, "#0a1a0c"), (0.28, "#1d4624"), (0.55, "#35763c"), (0.78, "#5a9a4c"), (0.93, "#8fbc66"),
         (1.0, "#cde4a4")]
IVORY = [(0.0, "#2c2214"), (0.3, "#6e5a3a"), (0.58, "#bba57a"), (0.8, "#e4d4a8"), (1.0, "#fcf4da")]
GOLD = [(0.0, "#2a1904"), (0.3, "#6b4410"), (0.58, "#bd8a26"), (0.8, "#e6bb4c"), (1.0, "#fbe9a6")]
TWINE = [(0.0, "#2a1d10"), (0.35, "#67502f"), (0.6, "#a88c60"), (0.85, "#d2b88c"), (1.0, "#efdcb8")]
WOOD = [(0.0, "#1c1006"), (0.3, "#4a2c12"), (0.58, "#8a5a2a"), (0.8, "#b8854a"), (1.0, "#e8c48c")]
HONEY = [(0.0, "#1a0c04"), (0.28, "#48250c"), (0.55, "#8a4f1c"), (0.78, "#bd7d36"), (0.92, "#e2ab62"),
         (1.0, "#fbdca4")]
STEEL = [(0.0, "#141618"), (0.35, "#40464c"), (0.65, "#8a929a"), (0.85, "#c2c9cf"), (1.0, "#f2f5f7")]
BRASS = [(0.0, "#2a1a04"), (0.5, "#8a6a1c"), (1.0, "#f0d27a")]


def ramp(val: np.ndarray, stops) -> np.ndarray:
    pos = np.array([p for p, _ in stops], float)
    cols = np.array([rgb(c) for _, c in stops], float)
    v = np.clip(val, 0, 1)
    return np.stack([np.interp(v, pos, cols[:, k]) for k in range(3)], -1)


def soft(arr: np.ndarray, blur: float) -> np.ndarray:
    img = Image.fromarray((np.clip(arr, 0, 1) * 255).astype("uint8"))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(blur)), float) / 255


# ---------------------------------------------------------------- bolts
def bolt(c, r: float, length: float, cloth, border=None, ties=(), seam: float = 1.1, turns: float = 8) -> dict:
    return dict(C=np.asarray(c, float), R=r, L=length, cloth=cloth, border=border, ties=list(ties), seam=seam,
                turns=turns)


def cyl_hit(O: np.ndarray, D: np.ndarray, b: dict, eps: float = 1e-4):
    """Nearest hit of rays O + tD with a closed cylinder; part 1 body, 2 back cap, 3 front cap."""
    C, R, L = b["C"], b["R"], b["L"]
    Q = O - C
    Qa = Q @ AX
    Da = float(D @ AX)
    Qp = Q - Qa[:, None] * AX
    Dp = D - Da * AX
    A = float(Dp @ Dp)
    t = np.full(len(O), np.inf)
    part = np.zeros(len(O), np.int8)
    if A > 1e-12:
        B = 2 * (Qp @ Dp)
        Cc = np.einsum("ij,ij->i", Qp, Qp) - R * R
        disc = B * B - 4 * A * Cc
        ok = disc >= 0
        sq = np.sqrt(np.where(ok, disc, 0))
        for root in ((-B - sq) / (2 * A), (-B + sq) / (2 * A)):
            s = Qa + root * Da
            good = ok & (np.abs(s) <= L / 2) & (root > eps) & (root < t)
            t = np.where(good, root, t)
            part = np.where(good, 1, part)
    if abs(Da) > 1e-9:
        for sign, code in ((1, 2), (-1, 3)):
            tc = (sign * L / 2 - Qa) / Da
            q = Qp + tc[:, None] * Dp
            good = (np.einsum("ij,ij->i", q, q) <= R * R) & (tc > eps) & (tc < t)
            t = np.where(good, tc, t)
            part = np.where(good, code, part)
    return t, part


def render_bolts(icon: Icon, bolts: list[dict], box) -> dict:
    """Ray-trace the bolts into the canvas; returns the projection (k, ox, oy) and the hit mask."""
    pts = []
    for b in bolts:
        for end in (-1, 1):
            for a in np.linspace(0, 2 * math.pi, 48):
                pts.append(b["C"] + AX * end * b["L"] / 2 + b["R"] * (math.cos(a) * UP + math.sin(a) * SIDE))
    pts = np.array(pts)
    px, py = pts @ CRT, -(pts @ CUP)
    x0, y0, x1, y1 = box
    k = min((x1 - x0) / (px.max() - px.min()), (y1 - y0) / (py.max() - py.min()))
    ox = x0 - px.min() * k + ((x1 - x0) - (px.max() - px.min()) * k) / 2
    oy = y0 - py.min() * k + ((y1 - y0) - (py.max() - py.min()) * k) / 2

    yy, xx = icon._yy.ravel().astype(float), icon._xx.ravel().astype(float)
    O = (CRT[None] * ((xx - ox) / k)[:, None] + CUP[None] * (-(yy - oy) / k)[:, None] - FWD[None] * 40)
    hits = [cyl_hit(O, FWD, b) for b in bolts]
    T = np.stack([h[0] for h in hits])
    idx = np.argmin(T, 0)
    rows = np.arange(len(idx))
    tmin = T[idx, rows]
    hit = np.isfinite(tmin)
    part = np.stack([h[1] for h in hits])[idx, rows]
    H = O + np.where(hit, tmin, 0)[:, None] * FWD
    ident = np.where(hit, idx, -1)

    def frame(b, Hs, p):
        Q = Hs - b["C"]
        s = Q @ AX
        rad = Q - s[:, None] * AX
        rl = np.maximum(np.linalg.norm(rad, axis=1), 1e-6)
        n = rad / rl[:, None]
        n = np.where((p == 2)[:, None], AX, n)
        n = np.where((p == 3)[:, None], -AX, n)
        return s, rad, rl / b["R"], n

    # shadows cast by the other bolts (soft) and contact darkening in the grooves
    shadow = np.zeros(len(idx))
    occl = np.ones(len(idx))
    for i, b in enumerate(bolts):
        sel = hit & (idx == i)
        if not sel.any():
            continue
        Hs = H[sel]
        _, _, _, n = frame(b, Hs, part[sel])
        sh = np.zeros(len(Hs))
        ao = np.ones(len(Hs))
        for j, o in enumerate(bolts):
            if j == i:
                continue
            tj, _ = cyl_hit(Hs + n * 0.02, LIGHT, o)
            sh = np.maximum(sh, np.isfinite(tj).astype(float))
            Qo = Hs - o["C"]
            so = Qo @ AX
            dist = np.abs(np.linalg.norm(Qo - so[:, None] * AX, axis=1) - o["R"])
            inside = np.abs(so) <= o["L"] / 2 + 0.1
            ao *= 1 - np.where(inside, 0.6 * np.exp(-dist / 0.20), 0)
        ao *= 1 - 0.40 * np.exp(-np.maximum(Hs[:, 1], 0) / 0.22)  # floor contact under the bottom bolts
        shadow[sel] = sh
        occl[sel] = ao
    shadow = soft(shadow.reshape(S, S), 7).ravel()

    color = np.zeros((len(idx), 3))
    for i, b in enumerate(bolts):
        sel = hit & (idx == i)
        if not sel.any():
            continue
        Hs = H[sel]
        p = part[sel]
        cap = p >= 2
        s, rad, rho, n = frame(b, Hs, p)
        phi = np.arctan2(rad @ SIDE, rad @ UP)  # 0 = top, + towards the front right
        L2 = b["L"] / 2
        nz = icon.noise.ravel()[sel]

        # the cut end is a little domed and soft: tilt its normal outwards towards the rim
        radial = rad / np.maximum(np.linalg.norm(rad, axis=1), 1e-6)[:, None]
        n = np.where(cap[:, None], n + radial * (0.45 * rho ** 2)[:, None], n)
        n /= np.linalg.norm(n, axis=1, keepdims=True)

        diff = np.clip((n @ LIGHT + 0.22) / 1.22, 0, 1) * (1 - 0.72 * shadow[sel])
        val = 0.24 + 0.76 * diff
        val *= 0.64 + 0.36 * occl[sel]
        spec = np.clip(n @ HALF, 0, 1) ** 12 * (1 - shadow[sel])
        bounce = np.clip(n @ unit(0.5, -0.55, 0.65), 0, 1) * 0.08  # warm light thrown back from below

        # body: soft uneven wrapping (long low wrinkles) and a fine twill
        body = ~cap
        wr = 1 + 0.045 * np.sin(phi * 6 + 1.2 * np.sin(s * 2.3 + 2.3 * i) + nz * 2.5)
        twill = np.where(((s * 26 + phi * 9) % 1.0) < 0.5, 0.975, 1.025)
        val = np.where(body, val * wr * twill, val)

        mat = np.zeros(len(Hs), np.int8)  # 0 cloth, 1 border, 2 twine, 3 core wood
        if b["border"] is not None:
            d = L2 - np.abs(s)
            band = ((d > 0.24) & (d < 0.40)) | ((d > 0.47) & (d < 0.52))
            mat = np.where(body & band, 1, mat)
        for tpos in b["ties"]:
            dd = np.abs(s - tpos)
            tie = body & (dd < 0.05)
            mat = np.where(tie, 2, mat)
            val = np.where(tie, val * (0.95 + 0.25 * np.cos(dd / 0.05 * math.pi / 2)), val)
            val = np.where(body & (dd >= 0.05) & (dd < 0.10), val * 0.78, val)  # the cord presses in
        # the outer layer's loose edge: a lit lip, then its shadow on the turn below
        seam = b["seam"] + 0.012 * np.sin(s * 1.7 + i)
        dphi = (phi - seam + math.pi) % (2 * math.pi) - math.pi
        val = np.where(body & (dphi > 0) & (dphi < 0.10), val * (0.74 + 0.26 * dphi / 0.10), val)
        val = np.where(body & (dphi > -0.12) & (dphi <= 0), val * 1.12, val)

        # cut end: the wound layers as a fine spiral, each turn a slightly different tone, wooden core
        turns = b["turns"]
        sp = rho * turns - phi / (2 * math.pi)
        spiral = sp % 1.0
        layer = np.floor(sp)
        ev = val * (0.96 + 0.06 * np.sin(layer * 2.7 + i))
        ev = np.where(spiral < 0.12, ev * (0.72 + 0.16 * np.clip(nz * 2.5 + 0.2, -1, 1)), ev)
        ev = np.where((spiral >= 0.12) & (spiral < 0.26), ev * 1.07, ev)
        ev = np.where(rho > 0.95, ev * 0.86, ev)
        core = rho < 0.12
        ev = np.where(core, val * (0.70 + 0.5 * np.clip((0.12 - rho) / 0.12, 0, 1)), ev)
        ev = np.where((rho >= 0.12) & (rho < 0.16), ev * 0.45, ev)
        val = np.where(cap, ev, val)
        mat = np.where(cap & core, 3, mat)

        col = ramp(val, b["cloth"])
        if b["border"] is not None:
            col = np.where((mat == 1)[:, None], ramp(val, b["border"]), col)
        col = np.where((mat == 2)[:, None], ramp(val, TWINE), col)
        col = np.where((mat == 3)[:, None], ramp(val, WOOD), col)
        sheen = np.where(cap, 0.08, 0.30)
        col = col + (spec * sheen)[:, None] * np.array([255, 238, 214]) + bounce[:, None] * np.array([120, 70, 40])
        color[sel] = col

    color = color.reshape(S, S, 3)
    color = color * (1 + 0.14 * icon.noise)[..., None] * (1 + 0.08 * icon.chroma)
    hitm = hit.reshape(S, S)

    # soft dark seam where one bolt passes in front of another, a lit rim round each cut end
    ident = ident.reshape(S, S)
    part2 = part.reshape(S, S)
    edge = np.zeros((S, S), bool)
    rim = np.zeros((S, S), bool)
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        sh_id = np.roll(np.roll(ident, dy, 0), dx, 1)
        sh_p = np.roll(np.roll(part2, dy, 0), dx, 1)
        edge |= hitm & (sh_id >= 0) & (sh_id != ident)
        rim |= hitm & (sh_id == ident) & ((sh_p >= 2) != (part2 >= 2)) & (part2 >= 2)
    img = Image.fromarray(np.clip(color, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    icon.image.paste(img, (0, 0), Image.fromarray(hitm.astype("uint8") * 255))
    em = Image.fromarray(edge.astype("uint8") * 255).filter(ImageFilter.MaxFilter(5))
    icon.shade(em, (22, 10, 8), 0.70, blur=2.5)
    rm = Image.fromarray(rim.astype("uint8") * 255).filter(ImageFilter.MaxFilter(5))
    icon.shade(rm, (255, 236, 205), 0.30, blur=2)
    return dict(k=k, ox=ox, oy=oy, mask=Image.fromarray(hitm.astype("uint8") * 255))


def project(P, proj) -> tuple[float, float]:
    P = np.asarray(P, float)
    return proj["ox"] + proj["k"] * float(P @ CRT), proj["oy"] - proj["k"] * float(P @ CUP)


# ---------------------------------------------------------------- shuttle (2.5D height field)
def shuttle(icon: Icon, cx: float, cy: float, half: float, width: float, deg: float, thick: float) -> None:
    """Boat shuttle lying flat: rounded wooden body tapering to steel points, an open slot with a
    wound ivory pirn, a side band below the top, cast shadow on what it lies on."""
    th = math.radians(deg)
    c, s = math.cos(th), math.sin(th)
    xx, yy = icon._xx.astype(float), icon._yy.astype(float)

    def local(ox: float, oy: float):
        dx, dy = xx - cx - ox, yy - cy - oy
        return (dx * c + dy * s) / half, (-dx * s + dy * c)

    def halfwidth(u):
        au = np.clip(np.abs(u), 0, 1)
        return width * (1 - au ** 2.6) ** 0.9

    # cast shadow down and right of the shuttle onto the bolts below
    u, v = local(24, 34)
    shadow_m = (np.abs(u) < 1) & (np.abs(v) < halfwidth(u))
    icon.shade(Image.fromarray(shadow_m.astype("uint8") * 255), (16, 6, 4), 0.70, blur=18)

    # side band: the top outline swept down by the thickness
    side = np.zeros((S, S), bool)
    for k in range(0, int(thick) + 1, 2):
        u, v = local(0, k)
        side |= (np.abs(u) < 1) & (np.abs(v) < halfwidth(u))
    u, v = local(0, 0)
    w = halfwidth(u)
    top = (np.abs(u) < 1) & (np.abs(v) < w)
    au = np.clip(np.abs(u), 0, 1)
    tip = au > 0.80

    sval = 0.34 + 0.06 * icon.noise
    scol = np.where(tip[..., None], ramp(sval * 1.1, STEEL), ramp(sval, HONEY))
    sm = side & ~top
    lay = Image.fromarray(np.clip(scol, 0, 255).astype("uint8"), "RGB")
    icon.image.paste(lay.convert("RGBA"), (0, 0), Image.fromarray(sm.astype("uint8") * 255))

    # height field: rounded top, flatter in the middle
    hmax = thick * 1.2 * (1 - au ** 2.4) ** 0.5
    q = np.clip(np.abs(v) / np.maximum(w, 1e-3), 0, 1)
    z = hmax * np.sqrt(np.clip(1 - q ** 3, 0, 1))
    slot = (au < 0.42) & (q < 0.56)
    z = np.where(slot, hmax * 0.15, z)
    pirn = (au < 0.34) & (np.abs(v) < width * 0.42)
    pr = np.clip(np.abs(v) / (width * 0.42), 0, 1)
    z = np.where(pirn, hmax * 0.15 + width * 0.34 * np.sqrt(np.clip(1 - pr ** 2, 0, 1)), z)
    for axis in (0, 1):  # soften the steps of the slot a little (3-tap box blur each way)
        z = (np.roll(z, 1, axis) + z + np.roll(z, -1, axis)) / 3
    gy, gx = np.gradient(z)
    nrm = np.stack([-gx, -gy, np.ones_like(z)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    ls = unit(-0.62, -0.62, 0.55)
    hs = unit(*(ls + np.array([0, 0, 1.0])))
    val = 0.16 + 0.84 * np.clip((nrm @ ls + 0.15) / 1.15, 0, 1)
    spec = np.clip(nrm @ hs, 0, 1) ** 28
    # wood grain running along the shuttle
    grain = np.sin(v / width * 8 + np.sin(u * 6.0) * 1.4 + icon.noise * 2.2)
    col = ramp(val * (0.93 + 0.07 * grain), HONEY) + (spec * 0.6)[..., None] * np.array([255, 236, 200])
    # slot: dark hollow; the pirn a wound cylinder with fine turns of yarn
    hollow = slot & ~pirn
    col = np.where(hollow[..., None], ramp(val * 0.30, HONEY), col)
    turns = (u * half / 10.0 + v / 26.0) % 1.0
    yv = val * np.where(turns < 0.25, 0.84, 1.0)
    col = np.where(pirn[..., None], ramp(yv, IVORY) + (spec * 0.25)[..., None] * 255, col)
    collar = pirn & (au > 0.29)
    col = np.where(collar[..., None], ramp(val * 0.85, WOOD), col)
    col = np.where(tip[..., None], ramp(val, STEEL) + (spec * 0.9)[..., None] * np.array([235, 240, 250]), col)
    ring = np.abs(au - 0.80) < 0.014
    col = np.where((ring & top)[..., None], ramp(val * 0.7, BRASS), col)
    col = col * (1 + 0.08 * icon.noise[..., None])
    lay = Image.fromarray(np.clip(col, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    icon.image.paste(lay, (0, 0), Image.fromarray(top.astype("uint8") * 255))
    edge = Image.fromarray(top.astype("uint8") * 255)
    ring_m = ImageChops.subtract(edge, edge.filter(ImageFilter.MinFilter(5)))
    icon.shade(ring_m, (30, 16, 8), 0.45, blur=1.5)


def thread(icon: Icon, pts, width: int = 9) -> None:
    """Yarn: dark under-stroke, ivory stroke, a lit core, along a smooth curve through ``pts``."""
    p = np.array(pts, float)
    ts = np.linspace(0, 1, 60)
    # quadratic-ish spline through the points (Catmull-Rom)
    out = []
    P = np.vstack([p[0], p, p[-1]])
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for t in ts[:-1]:
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-1])
    line = [tuple(q) for q in out]
    icon.overlay(lambda d: d.line(line, fill=(30, 18, 10, 150), width=width + 6, joint="curve"))
    icon.overlay(lambda d: d.line(line, fill=(222, 206, 168, 255), width=width, joint="curve"))
    shifted = [(x - 2, y - 2) for x, y in line]
    icon.overlay(lambda d: d.line(shifted, fill=(255, 248, 225, 170), width=max(2, width // 3), joint="curve"))


def draw(icon: Icon) -> None:
    icon.grade = {"mute": 0.86, "gamma": 0.84, "light": 0.10, "rim": 0.18, "soften": 0.8}
    L = 4.4
    bolts = [
        bolt(1.00 * UP - 2.02 * SIDE + 0.40 * AX, 1.0, L, GREEN, ties=[-1.25, 1.25], seam=0.9, turns=7),
        bolt(2.74 * UP - 1.01 * SIDE - 0.30 * AX, 1.0, L, INDIGO, ties=[-1.15, 1.15], seam=1.25, turns=8),
        bolt(1.00 * UP, 1.0, L, CRIMSON, border=GOLD, seam=1.0, turns=8.5),
    ]
    render_bolts(icon, bolts, (70, 150, 954, 900))
    # the weft thread from the shuttle's eye down into the red cloth
    shuttle(icon, 482, 478, 360, 76, 30, 40)
