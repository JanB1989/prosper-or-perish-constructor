"""Harbour Works (group ports: Dock, Dry Dock, Shipyard, Grand Shipyard, Naval Base).

Subject: a ship's hull on the stocks, seen from the bow quarter: planked two thirds of the way up,
the open frames standing above the planking and held by ribbands, keel blocks under it. A ship being
built, not a finished one (vanilla's navy icons show finished ships under sail; its naval supplies
show anchor and rope, so no anchor here).

The hull is a small 3D model (hull surface, frames, ribbands, keel, stem and sternpost, blocks)
rasterised with a z-buffer and lit from the upper left (wrapped Lambert plus a satin sheen), then
given the kit's painterly noise, soft seams between planks and contact shadows.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageFilter

SEED = 5

LIGHT = np.array([-0.45, 0.58, 0.68]) / np.linalg.norm([-0.45, 0.58, 0.68])
HALF = (LIGHT + np.array([0, 0, 1.0])) / np.linalg.norm(LIGHT + np.array([0, 0, 1.0]))


# ---------------------------------------------------------------- a tiny z-buffer renderer
def unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-12 else v


def rot_x(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], float)


def rot_y(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], float)


def rot_z(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], float)


class Scene:
    """Faces in view space (x right, y up, z towards the viewer). ``gid`` groups faces into parts
    (one plank, one frame); soft seams are drawn where parts meet."""

    def __init__(self, yaw: float, pitch: float, roll: float) -> None:
        self.Rw = rot_x(math.radians(pitch)) @ rot_y(math.radians(yaw))
        self.Rroll = rot_z(-math.radians(roll))
        self.Rs = self.Rw @ self.Rroll
        self.faces: list[dict] = []
        self._gid = 0
        self.contacts: list[np.ndarray] = []

    def gid(self) -> int:
        self._gid += 1
        return self._gid

    def to_world(self, p) -> np.ndarray:
        return self.Rroll @ np.asarray(p, float)

    def add(self, pts, color, hint, ship: bool = True, inner=None, occ: float = 1.0, occ_in: float = 1.0,
            gid: int | None = None, gloss: float = 1.0, lip: bool = False) -> None:
        R = self.Rs if ship else self.Rw
        self.faces.append(dict(P=[R @ np.asarray(p, float) for p in pts], hint=R @ np.asarray(hint, float),
                               color=np.array(color, float),
                               inner=None if inner is None else np.array(inner, float), occ=occ, occ_in=occ_in,
                               gid=self.gid() if gid is None else gid, gloss=gloss, lip=lip))

    def tube(self, centers, us, vs, hu: float, hv: float, color, cap=None, ship: bool = True, occ: float = 1.0,
             gloss: float = 1.0, occs=None) -> None:
        """Square timber along a path: four long faces per segment and end caps.
        ``occs`` (one per centre) darkens parts of the timber lying in the shadow of something else."""
        C = [np.asarray(c, float) for c in centers]
        O = [occ] * len(C) if occs is None else [occ * o for o in occs]
        g = self.gid()
        corners = []
        for P, u, v in zip(C, us, vs):
            u, v = np.asarray(u, float), np.asarray(v, float)
            corners.append([P + hu * u + hv * v, P - hu * u + hv * v, P - hu * u - hv * v, P + hu * u - hv * v])
        for i in range(len(C) - 1):
            mid = (C[i] + C[i + 1]) / 2
            for k in range(4):
                a, b = corners[i][k], corners[i][(k + 1) % 4]
                c, d = corners[i + 1][(k + 1) % 4], corners[i + 1][k]
                self.add([a, b, c, d], color, mid, ship, occ=(O[i] + O[i + 1]) / 2, gid=g, gloss=gloss)
        capc = color if cap is None else cap
        self.add(corners[0], capc, (C[0] + C[1]) / 2, ship, occ=O[0], gid=g, gloss=gloss)
        self.add(corners[-1], capc, (C[-1] + C[-2]) / 2, ship, occ=O[-1], gid=g, gloss=gloss)

    def box(self, lo, hi, color, ship: bool = False, occ: float = 1.0, top=None) -> None:
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        c = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
        g = self.gid()
        quads = [
            [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],  # top
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)],
            [(x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0)],
        ]
        for i, q in enumerate(quads):
            self.add(q, top if (i == 0 and top is not None) else color, c, ship, occ=occ, gid=g, gloss=0.4)


def newell(P) -> np.ndarray:
    n = np.zeros(3)
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    return unit(n)


def lit(base: np.ndarray, n: np.ndarray, gloss: float) -> np.ndarray:
    d = float(n @ LIGHT)
    wrap = min(1.0, max(0.0, (d + 0.30) / 1.30))
    v = 0.40 + 1.0 * wrap ** 1.35
    spec = gloss * 0.30 * max(0.0, float(n @ HALF)) ** 10
    return base * v + spec * np.array([255, 238, 205])


def _tri(zb, cb, gb, a, b, c, col, gid) -> None:
    W = zb.shape[0]
    x0 = max(int(math.floor(min(a[0], b[0], c[0]))), 0)
    x1 = min(int(math.ceil(max(a[0], b[0], c[0]))), W - 1)
    y0 = max(int(math.floor(min(a[1], b[1], c[1]))), 0)
    y1 = min(int(math.ceil(max(a[1], b[1], c[1]))), W - 1)
    if x1 < x0 or y1 < y0:
        return
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(den) < 1e-9:
        return
    X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
    w0 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / den
    w1 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / den
    w2 = 1 - w0 - w1
    e = -1e-3
    inside = (w0 >= e) & (w1 >= e) & (w2 >= e)
    z = w0 * a[2] + w1 * b[2] + w2 * c[2]
    sub = zb[y0:y1 + 1, x0:x1 + 1]
    upd = inside & (z > sub)
    if not upd.any():
        return
    sub[upd] = z[upd]
    cb[y0:y1 + 1, x0:x1 + 1][upd] = col
    gb[y0:y1 + 1, x0:x1 + 1][upd] = gid


def render(scene: Scene, icon, fit: float = 960, seam: float = 0.42):
    pts = np.array([p for f in scene.faces for p in f["P"]])
    x0, x1 = pts[:, 0].min(), pts[:, 0].max()
    y0, y1 = pts[:, 1].min(), pts[:, 1].max()
    k = fit / max(x1 - x0, y1 - y0)
    ox = 512 - k * (x0 + x1) / 2
    oy = 512 + k * (y0 + y1) / 2

    def scr(p):
        return (ox + k * p[0], oy - k * p[1], p[2])

    W = icon.size
    zb = np.full((W, W), -1e9)
    cb = np.zeros((W, W, 3))
    gb = np.full((W, W), -1, np.int64)
    lips = set()
    for f in scene.faces:
        n = newell(f["P"])
        c = np.mean(f["P"], axis=0)
        if n @ (c - f["hint"]) < 0:
            n = -n
        inside = False
        if n[2] <= 1e-4:
            if f["inner"] is None:
                continue
            n, base, occ, inside = -n, f["inner"], f["occ_in"], True
        else:
            base, occ = f["color"], f["occ"]
        col = np.clip(lit(base, n, f["gloss"] * (0.25 if inside else 1.0)) * occ, 0, 255)
        S = [scr(p) for p in f["P"]]
        gid = f["gid"] * 2 + (1 if inside else 0)
        if f["lip"] and not inside:
            lips.add(gid)
        for i in range(1, len(S) - 1):
            _tri(zb, cb, gb, S[0], S[i], S[i + 1], col, gid)
    mask = zb > -1e8
    # soft seams where two parts meet (planks, frames, ribbands): painted accents, not outlines
    edge = np.zeros_like(mask)
    dy = (gb[1:, :] != gb[:-1, :]) & mask[1:, :] & mask[:-1, :]
    dx = (gb[:, 1:] != gb[:, :-1]) & mask[:, 1:] & mask[:, :-1]
    edge[1:, :] |= dy
    edge[:-1, :] |= dy
    edge[:, 1:] |= dx
    edge[:, :-1] |= dx
    e = np.asarray(Image.fromarray((edge * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(0.8)), float) / 255
    cb *= (1 - seam * np.clip(e * 1.4, 0, 1))[..., None]
    # the upper edge of the outer planking catches the light (plank thickness)
    L = np.isin(gb, list(lips))
    above = np.zeros_like(L)
    above[6:, :] = L[:-6, :]
    lip = L & ~above
    lipf = np.asarray(Image.fromarray((lip * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.2)), float) / 255
    cb = cb * (1 + 0.35 * lipf)[..., None] + 26 * lipf[..., None]
    cb *= (1 + 0.13 * icon.noise)[..., None] * (1 + 0.07 * icon.chroma)
    rgba = np.zeros((W, W, 4))
    rgba[..., :3] = np.clip(cb, 0, 255)
    rgba[..., 3] = mask * 255
    icon.image.alpha_composite(Image.fromarray(rgba.astype("uint8"), "RGBA"))
    return scr


# ---------------------------------------------------------------- the hull (length 1, bow at x = -0.5)
B, H, E = 0.19, 0.30, 0.85


def beam(t: float) -> float:
    if t < 0.45:
        return B * max(0.0, 1 - ((0.45 - t) / 0.45) ** 2) ** 0.5
    return B * (1 - 0.5 * ((t - 0.45) / 0.55) ** 2)


def sheer(t: float) -> float:
    if t < 0.5:
        return H + 0.085 * ((0.5 - t) / 0.5) ** 2
    return H + 0.075 * ((t - 0.5) / 0.5) ** 2


def keel_y(t: float) -> float:
    return sheer(t) * ((0.17 - t) / 0.17) ** 1.7 if t < 0.17 else 0.0


def surf(t: float, frac: float, s: int) -> np.ndarray:
    """Hull surface: t from bow (0) to stern (1), frac from keel (0) to sheer (1), side s (+1 near)."""
    t = min(max(t, 0.0), 1.0)
    yk, hs = keel_y(t), sheer(t)
    if frac > 1:
        return surf(t, 1.0, s) + np.array([0, (frac - 1) * (hs - yk), 0])
    c = (1 - frac) ** (1 / E)
    sn = max(0.0, 1 - c * c) ** (E / 2)
    return np.array([t - 0.5, yk + (hs - yk) * frac, s * beam(t) * sn])


def axis_pt(t: float) -> np.ndarray:
    yk, hs = keel_y(t), sheer(t)
    return np.array([t - 0.5, yk + 0.6 * (hs - yk), 0.0])


def snormal(t: float, frac: float, s: int) -> np.ndarray:
    e = 2e-3
    dt = surf(t + e, frac, s) - surf(t - e, frac, s)
    df = surf(t, min(frac + e, 1.0), s) - surf(t, max(frac - e, 0.0), s)
    n = np.cross(dt, df)
    if n @ (surf(t, frac, s) - axis_pt(t)) < 0:
        n = -n
    return unit(n)


OAK = (222, 136, 62)        # new planking
OAK_IN = (186, 118, 62)      # inside of the planking
FRAME = (248, 200, 110)     # fresh-cut frames
FRAME_END = (246, 212, 150)
RIBBAND = (214, 140, 70)
KEEL = (152, 94, 48)
KEEL_END = (176, 128, 80)
BLOCK = (104, 80, 60)
BLOCK_TOP = (150, 120, 90)

NS = 12                     # strakes from keel to sheer
COVER = {+1: [(0, 1)] * 6 + [(0.0, 0.88), (0.0, 0.62), (0.0, 0.34)],
         -1: [(0, 1)] * 6 + [(0.0, 0.80), (0.0, 0.45)]}
NT = 56


def planking(sc: Scene, rnd) -> None:
    ts = np.linspace(0.0, 1.0, NT + 1)
    for s, cover in COVER.items():
        for k, (ta, tb) in enumerate(cover):
            f0, f1 = k / NS, (k + 1) / NS
            plank_len = 0.42
            off = (k * 0.37 + (0.11 if s < 0 else 0)) % plank_len
            parts: dict[int, tuple[int, float]] = {}
            for j in range(NT):
                t0, t1 = ts[j], ts[j + 1]
                if t1 <= ta + 1e-9 or t0 >= tb - 1e-9:
                    continue
                t0, t1 = max(t0, ta), min(t1, tb)
                m = math.floor((t0 - off) / plank_len)
                if m not in parts:
                    parts[m] = (sc.gid(), rnd.uniform(0.91, 1.07))
                g, tone = parts[m]
                tone *= 0.90 + 0.14 * f1
                q = [surf(t0, f0, s), surf(t1, f0, s), surf(t1, f1, s), surf(t0, f1, s)]
                sc.add(q, np.array(OAK) * tone, axis_pt((t0 + t1) / 2), inner=np.array(OAK_IN) * tone,
                       occ=1.0 if s > 0 else 0.9, occ_in=0.60 + 0.35 * f1, gid=g, lip=s > 0)
    for k in range(7):  # transom: flat planked stern
        f0, f1 = k / NS, (k + 1) / NS
        q = [surf(1, f0, 1), surf(1, f0, -1), surf(1, f1, -1), surf(1, f1, 1)]
        sc.add(q, np.array(OAK) * 0.95, (0.38, 0.1, 0.0), inner=np.array(OAK_IN) * 0.9, occ_in=0.55 + 0.3 * f1)


def frame(sc: Scene, t: float, width: float, thick: float, rnd) -> None:
    us = np.linspace(0, 1, 15)
    fr = list(us ** 2) + [1.03, 1.06]
    path = [(f, -1) for f in fr[::-1]] + [(f, 1) for f in fr[1:]]
    # sit inside the narrower of the two faces of the frame (the hull closes towards bow and stern)
    tf = t - width / 2 if t < 0.45 else t + width / 2
    C, U, V, O = [], [], [], []
    for f, s in path:
        O.append((0.52 + 0.48 * min(f, 1.0) ** 0.7) * (0.86 if s < 0 else 1.0))
        q = surf(tf, f, s)
        q[0] = t - 0.5
        n = snormal(tf, min(f, 1.0), s)
        u = np.array([1.0, 0, 0])
        v = unit(n - (n @ u) * u)
        C.append(q - v * (0.003 + thick / 2))
        U.append(u)
        V.append(v)
    g = rnd.uniform(0.94, 1.05)
    sc.tube(C, U, V, width / 2, thick / 2, np.array(FRAME) * g, cap=np.array(FRAME_END) * g, occs=O)


def ribband(sc: Scene, frac: float, s: int, t0: float = 0.03, t1: float = 0.995, w: float = 0.024,
            th: float = 0.012) -> None:
    C, U, V = [], [], []
    for t in np.linspace(t0, t1, 40):
        q = surf(t, frac, s)
        n = snormal(t, frac, s)
        df = unit(surf(t, min(frac + 0.01, 1), s) - surf(t, frac - 0.01, s))
        C.append(q + n * (th / 2 - 0.001))
        U.append(unit(df - (df @ n) * n))
        V.append(n)
    sc.tube(C, U, V, w / 2, th / 2, RIBBAND, cap=FRAME_END, occ=1.0 if s > 0 else 0.88)


def keel_and_stem(sc: Scene) -> None:
    kt = 0.032
    ts = list(np.linspace(1.0, 0.17, 18)) + list(np.linspace(0.16, 0.0, 16))
    prof = [np.array([t - 0.5, keel_y(t)]) for t in ts]
    tang = unit(prof[-1] - prof[-2])
    head = prof[-1]
    for d in (0.04, 0.08, 0.12):   # stem head above the sheer
        prof.append(head + tang * d)
    C, U, V = [], [], []
    for i, p in enumerate(prof):
        a, b = prof[max(i - 1, 0)], prof[min(i + 1, len(prof) - 1)]
        T = unit(b - a)
        nrm = np.array([-T[1], T[0]])
        C.append(np.array([p[0] + nrm[0] * kt / 2, p[1] + nrm[1] * kt / 2, 0.0]))
        U.append(np.array([0, 0, 1.0]))
        V.append(np.array([nrm[0], nrm[1], 0.0]))
    sc.tube(C, U, V, 0.016, kt / 2, KEEL, cap=KEEL_END)
    top = sheer(1.0) + 0.10       # sternpost, slightly raked
    C = [np.array([0.5 + 0.016 + 0.03 * y / top, y, 0.0]) for y in np.linspace(-kt, top, 8)]
    sc.tube(C, [np.array([0, 0, 1.0])] * 8, [np.array([1.0, 0, 0])] * 8, 0.016, 0.016, KEEL, cap=KEEL_END)


def blocks(sc: Scene) -> None:
    """Stacked keel blocks (world frame, level ground) under the keel."""
    spots = [sc.to_world((t - 0.5, -0.032, 0.0)) for t in (0.30, 0.58, 0.86)]
    ground = min(w[1] for w in spots) - 0.05
    for w in spots:
        x, top = w[0], w[1]
        mid = ground + (top - ground) * 0.48
        sc.box((x - 0.034, ground, -0.085), (x + 0.034, mid, 0.085), BLOCK, top=BLOCK_TOP)
        sc.box((x - 0.027, mid, -0.065), (x + 0.027, top, 0.065), np.array(BLOCK) * 1.06, top=BLOCK_TOP, occ=0.85)
    sc.contacts = [sc.Rw @ w for w in spots]


def draw(icon) -> None:
    rnd = icon.random
    sc = Scene(yaw=40, pitch=27, roll=3)
    planking(sc, rnd)
    for i in range(7):
        frame(sc, 0.12 + i * 0.13, 0.052, 0.026, rnd)
    for s in (1, -1):
        ribband(sc, 0.965, s)
    keel_and_stem(sc)
    blocks(sc)
    scr = render(sc, icon)
    for p in sc.contacts:   # the keel's weight on the blocks
        x, y, _ = scr(p)
        icon.shade(icon.mask("ellipse", (x - 70, y - 22, x + 70, y + 40)), (30, 16, 6), 0.55, blur=14)
    icon.grade = {"mute": 1.0, "gamma": 0.78, "light": 0.24, "rim": 0.18, "soften": 1.0}
