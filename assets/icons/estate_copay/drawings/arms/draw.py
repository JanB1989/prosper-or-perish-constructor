"""Arms and Tool Works (co-payment group `arms`): a cast bronze cannon barrel lying on two timber chocks,
a smith's cross-peen hammer laid across it. Distinct from vanilla's artillery cost (a black gun on its
wheeled carriage): no carriage, bronze, the barrel as the founder's product, the hammer as the works."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import LINE, rgb

SEED = 11

LIGHT = np.array([-0.6, -0.68, 0.42])
LIGHT /= np.linalg.norm(LIGHT)
HALF = LIGHT + np.array([0.0, 0.0, 1.0])
HALF /= np.linalg.norm(HALF)


# ---------------------------------------------------------------- small helpers
def to_img(a: np.ndarray) -> Image.Image:
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))


def to_arr(m: Image.Image) -> np.ndarray:
    return np.asarray(m, float) / 255


def ramp(vals: np.ndarray, stops, colors) -> np.ndarray:
    cols = np.array([rgb(c) for c in colors])
    return np.stack([np.interp(vals, stops, cols[:, k]) for k in range(3)], -1)


def paint(icon, colour: np.ndarray, mask: Image.Image, noise: float = 0.12, chroma: float = 0.08) -> None:
    layer = colour * (1 + noise * icon.noise)[..., None] * (1 + chroma * icon.chroma)
    icon.image.paste(icon._layer(layer), (0, 0), mask)


def local(icon, origin, ax, ay):
    """Coordinates of every pixel in a local frame: along unit vector ax and along unit vector ay."""
    X = icon._xx - origin[0]
    Y = icon._yy - origin[1]
    return X * ax[0] + Y * ax[1], X * ay[0] + Y * ay[1]


def to_screen(origin, ax, ay, pts):
    return [(origin[0] + x * ax[0] + y * ay[0], origin[1] + x * ax[1] + y * ay[1]) for x, y in pts]


# ---------------------------------------------------------------- turned solids (barrel, handle)
def solid(icon, origin, theta, prof_s, prof_r, tilt=0.4, smooth=5.0):
    """A solid of revolution lying along a screen direction (theta degrees, rising to the right),
    its near end at ``origin``; the far end recedes, so rings bow towards it by ``tilt``.
    Returns the per-pixel geometry (no painting)."""
    th = np.radians(theta)
    u = np.array([np.cos(th), -np.sin(th)])
    v = np.array([np.sin(th), np.cos(th)])
    ss, tt = local(icon, origin, u, v)
    fs = np.linspace(prof_s[0], prof_s[-1], 4000)
    fr = np.interp(fs, prof_s, prof_r)
    n = max(1, int(smooth / (fs[1] - fs[0])))
    fr = np.convolve(np.pad(fr, n, mode="edge"), np.ones(2 * n + 1) / (2 * n + 1), mode="valid")
    dr = np.gradient(fr, fs)

    def R(s):
        return np.interp(s, fs, fr, left=0, right=0)

    s = ss.copy()
    for _ in range(6):
        r = R(s)
        q = np.clip(tt / np.maximum(r, 1e-3), -1, 1)
        s = 0.5 * s + 0.5 * (ss - tilt * r * np.sqrt(1 - q * q))
    r = R(s)
    alpha = np.clip(r - np.abs(tt) + 0.5, 0, 1) * (r > 0.5)
    q = np.clip(tt / np.maximum(r, 1e-3), -1, 1)
    nz = np.sqrt(1 - q * q)
    d = np.interp(s, fs, dr)
    N = np.stack([q * v[0] - d * u[0], q * v[1] - d * u[1], nz], -1)
    N /= np.linalg.norm(N, axis=-1, keepdims=True)
    return {"alpha": alpha, "s": s, "q": q, "t": tt, "ss": ss, "r": r, "N": N, "u": u, "v": v,
            "R": R, "tilt": tilt, "origin": origin}


def lit(G, stops, colors, spec=0.0, power=30, spec_col="#fff4d6", wrap=0.3):
    lam = G["N"] @ LIGHT
    w = np.clip((lam + wrap) / (1 + wrap), 0, 1)
    col = ramp(w, stops, colors)
    if spec:
        sp = np.clip(G["N"] @ HALF, 0, 1) ** power
        col = col + spec * sp[..., None] * rgb(spec_col)
    return col


# ---------------------------------------------------------------- props
def chock(icon, x0, y0, w, h, dz, rise=0.5):
    """Squared timber block: end grain to the front, long grain on top, the right side in shadow."""
    top = [(x0, y0), (x0 + w, y0), (x0 + w + dz, y0 - dz * rise), (x0 + dz, y0 - dz * rise)]
    front = [(x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h)]
    side = [(x0 + w, y0), (x0 + w + dz, y0 - dz * rise), (x0 + w + dz, y0 + h - dz * rise), (x0 + w, y0 + h)]
    icon.fill(icon.poly_mask(side), "#5c3a1f", "#36210f", (y0 - dz * rise, y0 + h), noise=0.25)
    icon.fill(icon.poly_mask(top), "#c99459", "#9a6638", (y0 - dz * rise, y0), noise=0.22)
    icon.fill(icon.poly_mask(front), "#9b6a3c", "#5e3b1d", (y0, y0 + h), noise=0.25)
    fm = icon.poly_mask(front)
    # end grain: growth rings around a pith low and off centre, two radial checks
    cx, cy = x0 + w * 0.42, y0 + h * 0.72

    def rings(d):
        for k, rr in enumerate(np.arange(14, w, 17)):
            d.ellipse((cx - rr, cy - rr * 0.85, cx + rr, cy + rr * 0.85), outline=(60, 36, 18, 70 + 10 * (k % 2)), width=3)
        d.line([(cx, cy), (cx - w * 0.3, y0 + 4)], fill=(40, 22, 10, 150), width=4)
        d.line([(cx, cy), (cx + w * 0.35, y0 + h * 0.25)], fill=(40, 22, 10, 120), width=3)
    icon.overlay(rings, fm)
    tm = icon.poly_mask(top)

    def grain(d):
        for k in range(7):
            yy = y0 - dz * rise * (k + 0.5) / 7
            d.line([(x0 + dz * (k + 0.5) / 7 + 4, yy), (x0 + w + dz * (k + 0.5) / 7 - 4, yy + icon.random.uniform(-3, 3))],
                   fill=(90, 55, 25, 90), width=3)
    icon.overlay(grain, tm)
    # worn lit front edge
    icon.line([(x0 + 4, y0 + 2), (x0 + w - 4, y0 + 2)], 5, (235, 200, 150, 150))
    icon.outline(front, 4)
    icon.outline(top, 4)
    icon.outline(side, 4)
    return front, top, side


def barrel(icon, origin, theta, ks=0.9, kr=1.16):
    """Cast bronze gun: muzzle swell, chase, reinforces, base ring, breech, cascabel."""
    # (s, r) from the muzzle face to the cascabel knob
    prof = [
        (0, 74), (8, 84), (30, 84), (40, 74), (70, 64), (104, 58), (112, 66), (124, 66), (132, 59),
        (460, 72), (466, 80), (488, 80), (494, 76),
        (640, 84), (646, 94), (668, 94), (674, 90),
        (800, 96), (806, 106), (830, 106), (836, 100),
        (850, 96), (864, 86), (876, 70), (884, 48), (888, 28), (910, 24),
    ]
    knob = [(910 + 46 * (1 - np.cos(a)), 38 * np.sin(a)) for a in np.linspace(0.12, np.pi - 0.05, 16)]
    prof += [(s, max(r, 24 if s < 930 else 0)) for s, r in knob]
    ps = [p[0] * ks for p in prof]
    pr = [p[1] * kr for p in prof]
    G = solid(icon, origin, theta, ps, pr, tilt=0.42, smooth=4)
    G["r0"] = 83 * kr
    col = lit(G, [0, 0.15, 0.35, 0.55, 0.75, 0.9, 1.0],
              ["#140f07", "#2b2210", "#524221", "#836c37", "#ae9152", "#cbb06c", "#e6d397"], spec=0.4, power=45,
              spec_col="#fff6d8", wrap=0.08)
    # warm bounce from below on the shadow edge
    bounce = np.clip((G["q"] - 0.62) / 0.3, 0, 1) * (1 - np.clip((G["q"] - 0.95) / 0.05, 0, 1))
    col = col + bounce[..., None] * np.array([66, 46, 16]) * 0.6
    mask = to_img(G["alpha"])
    paint(icon, col, mask, noise=0.14, chroma=0.10)
    # patina and casting grime in the shadow half and at the ring steps
    grid = np.arange(0, 1010, 1.0)
    dr = np.abs(np.gradient(G["R"](grid)))
    step = np.interp(G["s"], grid, np.convolve(dr, np.ones(9) / 9, mode="same"))
    pat = np.clip(icon.noise * 1.6 + 0.1, 0, 1) * (np.clip(G["q"], 0, 1) * 0.6 + np.clip(step * 0.4, 0, 0.6))
    icon.shade(to_img(pat * G["alpha"]), "#4d6440", 0.6, blur=3)
    return G


def muzzle_face(icon, G):
    """The muzzle face towards the viewer: a bronze ring with the dark bore."""
    r0, tilt = G["r0"], G["tilt"]
    ss, tt = G["ss"], G["t"]
    e = (ss / (tilt * r0)) ** 2 + (tt / r0) ** 2
    face = np.clip((1 - e) * 40, 0, 1)
    col = ramp(tt / r0, [-1, -0.6, 0, 0.7, 1], ["#e2cf8f", "#bda060", "#8d7537", "#5a4a1f", "#3c3113"])
    paint(icon, col, to_img(face), noise=0.12)
    rb = r0 * 0.58
    eb = ((ss - tilt * r0 * 0.12) / (tilt * rb)) ** 2 + (tt / rb) ** 2
    bore = np.clip((1 - eb) * 30, 0, 1)
    col = ramp(tt / rb, [-1, -0.2, 0.5, 1], ["#120b05", "#1a1008", "#2a1a0c", "#4a2f15"])
    paint(icon, col, to_img(bore), noise=0.08)
    # bright lip on the lit side of the rim
    lip = np.clip(1 - np.abs(np.sqrt(e) - 0.93) / 0.07, 0, 1) * (tt < -r0 * 0.1) * face
    icon.shade(to_img(lip), "#fff0c0", 0.6, blur=2)


def hammer_geometry(icon, head_c, w_dir, length):
    """Masks and frames of the smith's hammer: handle from the head along w_dir."""
    w = np.array(w_dir, float) / np.hypot(*w_dir)
    p = np.array([w[1], -w[0]])          # head axis, up and to the right
    # handle: a turned solid from the butt (near) to the head (far)
    butt = (head_c[0] + w[0] * length, head_c[1] + w[1] * length)
    theta = np.degrees(np.arctan2(w[1], -w[0]))  # direction butt -> head, rising
    prof = [(0, 14), (6, 32), (16, 37), (46, 38), (84, 31), (300, 28), (length - 120, 29), (length, 31)]
    H = solid(icon, butt, theta, [a for a, _ in prof], [b for _, b in prof], tilt=0.08, smooth=6)
    return {"w": w, "p": p, "handle": H, "head_c": head_c, "butt": butt}


HEAD_K = 1.25
DEPTH = (7, -20)   # the head's thickness as seen: its top face shows towards the light


def head_polys(hm, k=HEAD_K):
    """Side face, top face and striking face of a prism (local x along p, y along w), as screen polygons."""
    c, p, w = hm["head_c"], hm["p"], hm["w"]
    top_edge = [(-116, -24), (-62, -34), (-30, -40), (50, -42), (106, -44), (122, -50)]
    bottom_edge = [(122, 52), (106, 46), (50, 44), (-30, 42), (-62, 36), (-116, 26)]
    side = top_edge + bottom_edge
    dx, dy = DEPTH
    top = top_edge + [(x + dx, y + dy) for x, y in reversed(top_edge)]
    face = [(122, -50), (122 + dx, -50 + dy), (122 + dx, 52 + dy), (122, 52)]
    tip = [(-116, -24), (-116 + dx, -24 + dy), (-118, -20), (-118, 20), (-116, 26)]
    f = lambda pts: to_screen(c, p, w, [(x * k, y * k) for x, y in pts])
    return f(side), f(top), f(face), f(tip)


def draw(icon):
    icon.grade = {"mute": 0.92, "gamma": 0.72, "light": 0.12, "rim": 0.22, "soften": 1.0}
    origin, theta = (110, 760), 30.0

    # ---- timber chocks under the chase and under the first reinforce (behind the gun)
    chock(icon, 220, 740, 150, 92, 46)
    chock(icon, 700, 520, 124, 76, 38)

    # ---- the gun
    G = barrel(icon, origin, theta)
    muzzle_face(icon, G)
    gun = to_img(G["alpha"])
    # contact shadow of the gun on the chocks
    below = gun.transform(gun.size, Image.AFFINE, (1, 0, -6, 0, 1, -18)).filter(ImageFilter.GaussianBlur(10))
    under = to_arr(below) * (1 - G["alpha"])
    icon.shade(to_img(under), "#1a0d04", 0.75)

    # ---- the hammer laid across it
    hm = hammer_geometry(icon, (262, 236), (0.80, 0.60), 700)
    H = hm["handle"]
    side, top, face, tip = head_polys(hm)
    head_mask = Image.new("L", icon.image.size, 0)
    dm = ImageDraw.Draw(head_mask)
    for poly in (side, top, face, tip):
        dm.polygon(poly, fill=255)
    hammer = np.maximum(H["alpha"], to_arr(head_mask))
    # cast shadow of the hammer on the gun and the chocks
    hm_img = to_img(hammer)
    cast = hm_img.transform(hm_img.size, Image.AFFINE, (1, 0, 2, 0, 1, -34)).filter(ImageFilter.GaussianBlur(8))
    icon.shade(to_img(to_arr(cast) * (1 - hammer)), "#140a03", 0.7)

    # handle: ash wood with grain
    col = lit(H, [0, 0.25, 0.5, 0.75, 1.0], ["#2a170a", "#552f15", "#8a5428", "#b97d44", "#deb078"],
              spec=0.22, power=18, spec_col="#fff0d0")
    grain = 0.5 + 0.5 * np.sin(H["t"] * 0.9 + icon.noise * 2.5)
    col = col * (1 - 0.10 * grain ** 3)[..., None]
    paint(icon, col, to_img(H["alpha"]), noise=0.10)

    # head: forged iron
    pv, wv, c = hm["p"], hm["w"], hm["head_c"]
    lx, ly = local(icon, c, pv, wv)
    lx, ly = lx / HEAD_K, ly / HEAD_K
    side_m, top_m, face_m = icon.poly_mask(side), icon.poly_mask(top), icon.poly_mask(face)
    paint(icon, ramp(ly, [-46, -32, -5, 30, 50], ["#9aa1a9", "#767c84", "#53575e", "#2f3136", "#3e4147"]),
          side_m, noise=0.2, chroma=0.06)
    paint(icon, ramp(lx, [-116, -40, 60, 130], ["#c4cad1", "#e9edf0", "#dfe4e8", "#b8bfc7"]), top_m, noise=0.10)
    # chamfers: a lit line under the top edge, a dark one above the bottom edge
    icon.line(to_screen(c, pv, wv, [(x * HEAD_K, (y + 7) * HEAD_K) for x, y in
                                     [(-112, -24), (-62, -34), (-30, -40), (50, -42), (104, -44)]]), 7, (215, 222, 230, 150))
    icon.line(to_screen(c, pv, wv, [(x * HEAD_K, (y - 7) * HEAD_K) for x, y in
                                     [(-112, 26), (-62, 36), (-30, 42), (50, 44), (104, 46)]]), 7, (20, 20, 24, 150))
    paint(icon, ramp(ly, [-66, 0, 30], ["#cdd3d9", "#8f969f", "#5b6067"]), face_m, noise=0.10)
    paint(icon, ramp(ly, [-26, 8], ["#aab0b8", "#4c5056"]), icon.poly_mask(tip), noise=0.10)
    # temper colours near the striking face, forge scale low on the side
    temper = np.clip(1 - np.abs(lx - 92) / 26, 0, 1) * (np.asarray(side_m) / 255)
    icon.shade(to_img(temper * np.clip((ly + 46) / 40, 0, 1)), "#c79a52", 0.22, blur=4)
    icon.shade(to_img(temper * np.clip(ly / 40, 0, 1)), "#3d5a8c", 0.30, blur=4)
    scale = np.clip(icon.noise * 2.2 - 0.1, 0, 1) * np.clip((ly + 10) / 50, 0, 1)
    icon.shade(Image.fromarray((np.asarray(side_m) * scale).astype("uint8")), "#5a3a26", 0.4, blur=2)
    # the handle's end and its iron wedge showing in the eye on the top face
    K = HEAD_K
    ring = [(8 + 26 * np.cos(a), -54 + 8 * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
    eb = to_screen(c, pv, wv, [(x * K, y * K) for x, y in ring])
    icon.fill(icon.poly_mask(eb), "#d9a868", "#9c6a38", noise=0.12)
    icon.line(to_screen(c, pv, wv, [(-12 * K, -54 * K), (28 * K, -54 * K)]), 7, (55, 56, 62, 235))
    icon.outline(eb, 4)
    for poly in (side, top, face, tip):
        icon.outline(poly, 4)
