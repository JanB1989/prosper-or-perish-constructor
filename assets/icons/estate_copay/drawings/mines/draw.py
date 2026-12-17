"""Mine and Quarry Cost (group `mines`): an iron-banded wooden mine cart heaped with ore, a pick leaning on it.

Build:
  cd ~/development/eu5-building-pipeline && \
    uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/mines/draw.py

Composition: a hund (the plank-built mine cart of Agricola's mines) seen from the front-left and a
little above: long front side and the lit left end, small iron-tyred wheels, a mound of faceted ore
lumps (red hematite, blue-grey galena, ochre limonite, copper ore with malachite) heaped above the rim.
A miner's pick leans on the left end, its head resting on the ore. The coin stack of the shared finish
takes the bottom right (the right wheel), so the identity sits in the heap, the left wheel and the pick.
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon

SEED = 11

# ---- palette
WOOD_LIT = "#a8602a"
WOOD = "#7a401c"
WOOD_DK = "#38190a"
END_LIT = "#d4904c"
END_DK = "#985a2a"
IRON_LIT = "#7c7e88"
IRON = "#4a4a52"
IRON_DK = "#22222a"
HANDLE = ("#c4884a", "#6e3e18")
LIGHT = np.array([-0.55, -0.83])  # direction towards the light (upper left)

ORES = {  # light, base, dark
    "hematite": ("#dc7c54", "#ae4c2e", "#46180c"),
    "rock": ("#c8bba8", "#8c8070", "#2e2822"),
    "limonite": ("#c48c48", "#8e5a24", "#36200c"),
    "galena": ("#8e98aa", "#525a6a", "#1c2028"),
    "copper": ("#9a6a52", "#6a4434", "#2a1610"),
}

# ---- cart geometry (front face trapezoid, depth runs up and to the left)
FTL, FTR, FBR, FBL = (330, 540), (800, 540), (770, 812), (362, 812)
BTL, BTR, BBL = (205, 442), (675, 442), (257, 730)
RIM = (-16, -12)  # wall thickness seen from above


def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch that stays inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def lerp(p, q, t: float):
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


def add(p, d, k: float = 1.0):
    return (p[0] + d[0] * k, p[1] + d[1] * k)


def boards(ic: Icon, quad, n: int, c1, c2, span, vertical=True) -> Image.Image:
    """Plank face: quad [TL, TR, BR, BL] cut into ``n`` boards parallel to the top edge, each with its own
    tone, grain streaks along the board and a dark seam with a lit lip below it. Returns the face mask."""
    tl, tr, br, bl = quad
    m = ic.poly_mask(quad)
    ic.fill(m, c1, c2, span, vertical, noise=0.22, chroma=0.06)
    rnd = ic.random.uniform
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for k in range(n):
        t0, t1 = k / n, (k + 1) / n
        a0, b0 = lerp(tl, bl, t0), lerp(tr, br, t0)
        a1, b1 = lerp(tl, bl, t1), lerp(tr, br, t1)
        t = rnd(-1, 1)
        d.polygon([a0, b0, b1, a1], fill=(24, 12, 6, int(-t * 55)) if t < 0 else (255, 236, 205, int(t * 34)))
        # grain: long wavy streaks along the board
        for _ in range(9):
            f = rnd(0.12, 0.88)
            s0, s1 = sorted((rnd(0, 1), rnd(0, 1)))
            if s1 - s0 < 0.25:
                s1 = min(1, s0 + 0.35)
            p0 = lerp(lerp(a0, a1, f), lerp(b0, b1, f), s0)
            p1 = lerp(lerp(a0, a1, f), lerp(b0, b1, f), s1)
            mid = lerp(p0, p1, 0.5)
            mid = (mid[0], mid[1] + rnd(-4, 4))
            d.line([p0, mid, p1], fill=(48, 26, 12, int(rnd(40, 80))), width=3, joint="curve")
        # a knot now and then
        if ic.random.random() < 0.5:
            kp = lerp(lerp(a0, a1, 0.5), lerp(b0, b1, 0.5), rnd(0.2, 0.8))
            d.ellipse((kp[0] - 9, kp[1] - 5, kp[0] + 9, kp[1] + 5), fill=(46, 24, 10, 120))
        if k:
            d.line([a0, b0], fill=(30, 16, 8, 200), width=7)
            d.line([add(a0, (0, 6)), add(b0, (0, 6))], fill=(255, 230, 190, 60), width=3)
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)
    return m


def strap(ic: Icon, p0, p1, w: float, rivets: int = 3, tone: float = 1.0) -> None:
    """Flat iron band from p0 to p1: dark iron, a lit upper-left edge, rivet heads."""
    v = np.array(p1, float) - np.array(p0, float)
    u = v / np.linalg.norm(v)
    n = np.array([-u[1], u[0]])
    if n @ LIGHT < 0:
        n = -n  # n points towards the light
    a, b = np.array(p0, float), np.array(p1, float)
    quad = [tuple(a + n * w / 2), tuple(b + n * w / 2), tuple(b - n * w / 2), tuple(a - n * w / 2)]
    m = ic.poly_mask(quad)
    k = tone
    lit = tuple(int(c * k) for c in (124, 126, 136))
    ic.fill(m, lit, IRON_DK, radial=(min(p[0] for p in quad), min(p[1] for p in quad), np.linalg.norm(v) + w), noise=0.3)
    ic.line([tuple(a + n * w * 0.32), tuple(b + n * w * 0.32)], max(3, int(w * 0.18)), (205, 205, 210, 120))
    ic.line([tuple(a - n * w * 0.42), tuple(b - n * w * 0.42)], max(3, int(w * 0.16)), (10, 8, 8, 150))
    for i in range(rivets):
        t = (i + 0.5) / rivets
        c = a + v * t
        r = w * 0.2
        ic.overlay(lambda d, c=c, r=r: d.ellipse((c[0] - r, c[1] - r, c[0] + r, c[1] + r), fill=(28, 26, 30, 255)))
        ic.overlay(lambda d, c=c, r=r: d.ellipse((c[0] - r * 0.7, c[1] - r * 0.75, c[0] + r * 0.1, c[1] + r * 0.05),
                                                 fill=(200, 200, 206, 170)))
    ic.outline(quad, 3, (20, 14, 10, 160))


def wheel(ic: Icon, cx: float, cy: float, r: float, dim: float = 1.0) -> None:
    """Small solid plank wheel with an iron tyre and hub, face-on, lit from the upper left."""
    def col(c):
        return tuple(int(v * dim) for v in c)

    tyre = ic.mask("ellipse", (cx - r, cy - r, cx + r, cy + r))
    ic.fill(tyre, col((132, 134, 144)), col((26, 26, 32)), radial=(cx - r * 0.7, cy - r * 0.7, r * 2.2), noise=0.3)
    ri = r * 0.8
    disc = ic.mask("ellipse", (cx - ri, cy - ri, cx + ri, cy + ri))
    ic.fill(disc, col((200, 142, 86)), col((70, 42, 24)), radial=(cx - ri * 0.6, cy - ri * 0.7, ri * 2.1), noise=0.28)

    def seams(d: ImageDraw.ImageDraw) -> None:
        for dx in (-ri * 0.36, ri * 0.34):
            d.line([(cx + dx, cy - ri), (cx + dx, cy + ri)], fill=(34, 18, 8, 170), width=6)
        for _ in range(10):
            x = cx + ic.random.uniform(-ri, ri)
            y = cy + ic.random.uniform(-ri, ri * 0.4)
            d.line([(x, y), (x + ic.random.uniform(-3, 3), y + ic.random.uniform(30, 70))], fill=(50, 26, 10, 70), width=3)

    ic.overlay(seams, disc)
    # iron cross plate holding the planks, under the hub
    plate = ic.poly_mask([(cx - ri * 0.95, cy - r * 0.12), (cx + ri * 0.95, cy - r * 0.12),
                          (cx + ri * 0.95, cy + r * 0.12), (cx - ri * 0.95, cy + r * 0.12)])
    plate = ic.intersect(plate, disc)
    ic.fill(plate, col((110, 112, 122)), col((34, 34, 40)), (cy - r * 0.12, cy + r * 0.12), noise=0.3)
    ic.shade(ic.mask("rectangle", (cx - ri, cy + r * 0.1, cx + ri, cy + r * 0.17)), (0, 0, 0), 0.35)
    # inner shadow of the tyre on the disc (upper left) and lit inner rim (lower right)
    ring = ImageChops.subtract(disc, ic.mask("ellipse", (cx - ri + 10, cy - ri + 12, cx + ri + 10, cy + ri + 12)))
    ic.shade(ring, (0, 0, 0), 0.4, blur=3)
    # hub and axle cap
    rh = r * 0.27
    ic.fill(ic.mask("ellipse", (cx - rh, cy - rh, cx + rh, cy + rh)), col((150, 152, 160)), col((30, 30, 36)),
            radial=(cx - rh * 0.6, cy - rh * 0.6, rh * 2.0), noise=0.2)
    ra = r * 0.11
    ic.overlay(lambda d: d.ellipse((cx - ra, cy - ra, cx + ra, cy + ra), fill=(22, 20, 24, 255)))
    ic.overlay(lambda d: d.ellipse((cx - rh * 0.7, cy - rh * 0.75, cx - rh * 0.1, cy - rh * 0.2), fill=(225, 225, 230, 130)))
    # rivets on the tyre
    for a in np.linspace(0, 2 * math.pi, 8, endpoint=False) + 0.3:
        x, y = cx + math.cos(a) * r * 0.9, cy + math.sin(a) * r * 0.9
        ic.overlay(lambda d, x=x, y=y: d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=(20, 18, 22, 230)))
        ic.overlay(lambda d, x=x, y=y: d.ellipse((x - 5, y - 5, x, y), fill=(190, 190, 198, 150)))
    # tyre highlight (upper left) and core shadow (lower right)
    ic.overlay(lambda d: d.arc((cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6), 165, 275, fill=(232, 232, 238, 150), width=9))
    ic.shade(ic.poly_mask([(cx + r * 1.2, cy - r * 1.2), (cx + r * 1.2, cy + r * 1.2), (cx - r * 1.2, cy + r * 1.2)]),
             (0, 0, 0), 0.25, blur=r * 0.4)
    ic.outline([(cx + math.cos(a) * r, cy + math.sin(a) * r) for a in np.linspace(0, 2 * math.pi, 48)], 4, (18, 12, 8, 180))


def lump(ic: Icon, cx: float, cy: float, r: float, kind: str) -> None:
    """One faceted ore lump: flat lit top, facets shaded by their normal against the light, crisp edges,
    an occlusion halo on whatever lies behind it, and a kind-specific accent."""
    light, base, dark = ORES[kind]
    n = ic.random.randint(5, 7)
    a0 = ic.random.uniform(0, 2 * math.pi)
    angles = [a0 + (k + ic.random.uniform(-0.25, 0.25)) * 2 * math.pi / n for k in range(n)]
    pts = [(cx + math.cos(a) * r * ic.random.uniform(0.78, 1.15), cy + math.sin(a) * r * 0.8 * ic.random.uniform(0.78, 1.15))
           for a in angles]
    m = ic.poly_mask(pts)
    ic.shade(m.filter(ImageFilter.MaxFilter(7)), (14, 6, 2), 0.45, blur=5)  # crevice under / around it
    ic.fill(m, base, dark, radial=(cx - r * 0.5, cy - r * 0.6, r * 2.0), noise=0.38, chroma=0.14)
    # top facet: the polygon shrunk towards a point up and left of the centre
    c = np.array([cx - r * ic.random.uniform(0.05, 0.35), cy - r * ic.random.uniform(0.1, 0.35)])
    inner = [tuple(c + (np.array(p) - c) * ic.random.uniform(0.3, 0.6)) for p in pts]
    for i in range(n):
        p, q = np.array(pts[i]), np.array(pts[(i + 1) % n])
        e = q - p
        nrm = np.array([e[1], -e[0]])
        nrm /= np.linalg.norm(nrm) + 1e-9
        if nrm @ (np.array([(p[0] + q[0]) / 2, (p[1] + q[1]) / 2]) - np.array([cx, cy])) < 0:
            nrm = -nrm
        dot = float(nrm @ LIGHT)
        facet = ic.poly_mask([tuple(p), tuple(q), inner[(i + 1) % n], inner[i]])
        if dot > 0:
            ic.shade(facet, light, 0.08 + 0.34 * dot)
            if dot > 0.5:
                ic.line([tuple(p), tuple(q)], 4, (255, 236, 210, int(40 * dot)))
        else:
            ic.shade(facet, dark, 0.12 + 0.45 * -dot)
        if ic.random.random() < 0.6:
            ic.line([tuple(p), inner[i]], 3, (20, 10, 6, 60))
    top = ic.poly_mask(inner)
    ic.fill(top, light, base, radial=(c[0] - r * 0.2, c[1] - r * 0.2, r * 1.0), noise=0.32)
    # a crack now and then so the faces read as broken stone, not cut gems
    if ic.random.random() < 0.6:
        p0 = (cx + ic.random.uniform(-r * 0.5, 0), cy + ic.random.uniform(-r * 0.2, r * 0.3))
        p1 = (p0[0] + ic.random.uniform(r * 0.3, r * 0.7), p0[1] + ic.random.uniform(-r * 0.2, r * 0.3))
        mid = (lerp(p0, p1, 0.5)[0] + ic.random.uniform(-8, 8), lerp(p0, p1, 0.5)[1] + ic.random.uniform(-8, 8))
        with ic.clipped(m):
            ic.line([p0, mid, p1], 4, (24, 10, 6, 120))
    if kind == "copper":  # malachite crust: a crisp, ragged patch on the shaded lower right
        for _ in range(7):
            gx = cx + r * ic.random.uniform(-0.1, 0.6)
            gy = cy + r * ic.random.uniform(0.0, 0.5)
            gr = r * ic.random.uniform(0.08, 0.16)
            tint(ic, ic.poly_mask(ic.jitter(gx, gy, gr, gr * 0.8, 7, 0.35)), m,
                 ic.random.choice([(40, 120, 80), (58, 150, 100), (30, 96, 66)]), 0.8, blur=1)
    elif kind == "galena":  # one metallic glint
        gx, gy = cx + ic.random.uniform(-r * 0.4, r * 0.1), cy + ic.random.uniform(-r * 0.4, 0)
        tint(ic, ic.mask("ellipse", (gx - 8, gy - 5, gx + 8, gy + 5)), m, (235, 242, 250), 0.55, 1)
    elif kind == "hematite" and ic.random.random() < 0.3:  # a golden pyrite fleck
        gx, gy = cx + ic.random.uniform(-r * 0.3, r * 0.3), cy + ic.random.uniform(-r * 0.3, r * 0.1)
        tint(ic, ic.mask("ellipse", (gx - 8, gy - 6, gx + 8, gy + 6)), m, (255, 214, 100), 0.85, 2)
    ic.outline(pts, 4, (24, 12, 8, 140))


def heap_outline():
    """Mound of ore above the opening: closes along the inner edge of the front and left rims."""
    a, b, c = add(FTL, (20 + RIM[0], RIM[1])), add(FTR, RIM), add(BTL, (20, 0))
    return [a, lerp(a, c, 0.5), (252, 400), (300, 322), (378, 258), (468, 224), (562, 218), (650, 244), (726, 296),
            (780, 372), (806, 456), b]


def heap(ic: Icon) -> None:
    pts = heap_outline()
    body = ic.poly_mask(pts)
    ic.fill(body, "#5a2c1c", "#22100a", (220, 540), noise=0.35)
    # lump centres: rejection sampling inside the mound, radius growing towards the front rim
    inside = np.asarray(body.filter(ImageFilter.MinFilter(15))) > 0
    placed: list[tuple[float, float, float]] = []
    # lumps on the crest make the silhouette lumpy
    for k in range(2, len(pts) - 2):
        p = lerp(pts[k], pts[k + 1], ic.random.uniform(0.2, 0.6))
        placed.append((p[0] + 8, p[1] + 34, ic.random.uniform(66, 80)))
    tries = 0
    while tries < 20000 and len(placed) < 120:
        tries += 1
        x, y = ic.random.uniform(200, 840), ic.random.uniform(220, 540)
        if not inside[int(y), int(x)]:
            continue
        t = np.clip((y - 230) / 300, 0, 1)
        r = (72 + 30 * t) * ic.random.uniform(0.85, 1.12)
        if all(math.hypot(x - px, (y - py) * 1.15) > (r + pr) * 0.5 for px, py, pr in placed):
            placed.append((x, y, r))
    # a row along the front rim so the ore spills over it
    for x in np.linspace(375, 765, 4):
        y = 522 + ic.random.uniform(-10, 6)
        placed.append((x + ic.random.uniform(-16, 16), y, ic.random.uniform(84, 96)))
    kinds = ["hematite"] * 10 + ["rock"] * 3 + ["galena"] * 3 + ["limonite"] * 1 + ["copper"] * 2
    front = ["hematite", "hematite", "rock", "hematite", "limonite"]
    for x, y, r in sorted(placed, key=lambda p: p[1]):
        # the big front row stays warm (red ore), so the heap reads as one mass above the wood
        kind = ic.random.choice(front if y > 505 else kinds)
        lump(ic, x, y, r, kind)


def cart(ic: Icon) -> None:
    # far wheel peeking under the left end
    wheel(ic, 342, 744, 70, dim=0.55)
    # underframe sill
    sill = [(366, 796), (766, 796), (760, 846), (372, 846)]
    ic.poly(sill, "#6e4628", "#2a180c", noise=0.25, edge=4)
    # open top: dark inside, rim tops of the back and right walls
    ic.poly([BTL, BTR, FTR, FTL], "#3a2416", "#1c100a", noise=0.25, edge=0)
    ic.poly([BTL, BTR, add(BTR, (-RIM[0], -RIM[1])), add(BTL, (-RIM[0], -RIM[1]))], "#c08a56", "#8a5a34", edge=3)
    ic.poly([BTR, FTR, add(FTR, (-22, 0)), add(BTR, (-22, 0))], "#a87444", "#6e4628", edge=3)
    # left end (lit) and front side
    end_q = [BTL, FTL, FBL, BBL]
    end = boards(ic, end_q, 3, END_LIT, END_DK, (BTL[0], FTL[0] + 40), vertical=False)
    front_q = [FTL, FTR, FBR, FBL]
    front = boards(ic, front_q, 3, WOOD_LIT, WOOD_DK, (FTL[0], FTR[0] + 60), vertical=False)
    tint(ic, ic.mask("rectangle", (0, 700, 1024, 820)), front, (16, 8, 2), 0.35, blur=30)   # darker bottom
    tint(ic, ic.mask("rectangle", (0, 640, 1024, 820)), end, (16, 8, 2), 0.25, blur=30)
    tint(ic, ic.poly_mask([FTL, (440, 520), (400, 800), FBL]), front, (255, 236, 200), 0.12, blur=40)  # light near the corner
    # rim tops of the front and left walls (lit end grain of the boards)
    ic.poly([FTL, FTR, add(FTR, RIM), add(FTL, RIM)], "#e2b07a", "#b07a46", edge=3)
    ic.poly([BTL, FTL, add(FTL, (20, 0)), add(BTL, (20, 0))], "#eab984", "#c08a56", edge=3)
    # iron: top bands, corner straps, uprights on the front, bottom band
    strap(ic, (FTL[0] + 4, FTL[1] + 16), (FTR[0] - 2, FTR[1] + 16), 30, rivets=7)
    strap(ic, add(BTL, (8, 16)), add(FTL, (2, 16)), 26, rivets=2, tone=1.15)
    strap(ic, (FTL[0] + 18, FTL[1] + 6), (FBL[0] + 14, FBL[1] - 6), 34, rivets=4)
    strap(ic, (FTR[0] - 22, FTR[1] + 6), (FBR[0] - 18, FBR[1] - 6), 32, rivets=4, tone=0.85)
    top, bot = lerp(FTL, FTR, 0.5), lerp(FBL, FBR, 0.5)
    strap(ic, (top[0], top[1] + 30), (bot[0], bot[1] - 8), 26, rivets=3, tone=0.9)
    strap(ic, (FBL[0] + 8, FBL[1] - 16), (FBR[0] - 8, FBR[1] - 16), 26, rivets=0, tone=0.8)
    strap(ic, add(BBL, (4, -12)), add(FBL, (4, -14)), 22, rivets=0, tone=1.1)
    strap(ic, add(BTL, (10, 6)), add(BBL, (8, -8)), 22, rivets=3, tone=1.1)
    # occlusion along the corner where end meets front
    tint(ic, ic.poly_mask([FTL, (FTL[0] + 30, FTL[1]), (FBL[0] + 30, FBL[1]), FBL]), front, (0, 0, 0), 0.18, blur=10)


def pick(ic: Icon, foot, top, left: float = 140, right: float = 240, bow: float = 46, thick: float = 58) -> None:
    """Miner's pick leaning with its foot at ``foot`` and the head at ``top``: a short chisel end to the left,
    a long point to the right lying on the ore. Casts a soft shadow first."""
    f, t = np.array(foot, float), np.array(top, float)
    u = (t - f) / np.linalg.norm(t - f)
    nrm = np.array([u[1], -u[0]])
    if nrm[0] < 0:
        nrm = -nrm  # head axis points right
    w = 44
    hq = [tuple(f + nrm * w / 2), tuple(t + u * 34 + nrm * w / 2), tuple(t + u * 34 - nrm * w / 2), tuple(f - nrm * w / 2)]
    ss = np.linspace(-1, 1, 41)
    up, lo = [], []
    for s in ss:
        p = t + nrm * s * (left if s < 0 else right) - u * bow * s * s
        tip = 0.42 if s < 0 else 0.05
        wd = thick * max(tip, (1 - abs(s)) ** 0.6) + (10 if abs(s) < 0.12 else 0)
        up.append(tuple(p + u * wd / 2))
        lo.append(tuple(p - u * wd / 2))
    head_pts = up + lo[::-1]
    # cast shadow on the cart and ore (down and right)
    sh = union(ic.poly_mask(hq), ic.poly_mask(head_pts))
    sh = ImageChops.offset(sh, 26, 20)
    ic.shade(sh, (14, 6, 2), 0.42, blur=8)
    # handle: ash wood, lit on the upper-left side
    hm = ic.poly_mask(hq)
    ic.fill(hm, HANDLE[0], HANDLE[1], (f[1], t[1]), noise=0.2)
    lit_side = -nrm if (-nrm) @ LIGHT > 0 else nrm
    ic.line([tuple(f + lit_side * w * 0.22), tuple(t + lit_side * w * 0.22)], 7, (255, 232, 190, 150))
    ic.line([tuple(f - lit_side * w * 0.3), tuple(t - lit_side * w * 0.3)], 8, (40, 20, 8, 150))
    for k in range(6):
        a = ic.random.uniform(0.05, 0.9)
        p0 = f + (t - f) * a
        ic.line([tuple(p0), tuple(p0 + u * ic.random.uniform(40, 90))], 2, (70, 40, 16, 110))
    ic.outline(hq, 4, (26, 14, 6, 200))
    # head: forged iron, upper edge lit
    m = ic.poly_mask(head_pts)
    ic.fill(m, (150, 152, 162), (26, 26, 32), (min(p[1] for p in up) - 10, max(p[1] for p in lo)), noise=0.3)
    ic.line(up[3:-3], 7, (236, 236, 242, 150))
    ic.line(lo[2:-2], 8, (8, 8, 10, 140))
    # eye collar where the handle passes
    c0 = t - u * 6
    collar = [tuple(c0 + u * 40 + nrm * 26), tuple(c0 + u * 40 - nrm * 26), tuple(c0 - u * 40 - nrm * 26),
              tuple(c0 - u * 40 + nrm * 26)]
    ic.fill(ic.poly_mask(collar), (130, 132, 142), (30, 30, 36), radial=(c0[0] - 30, c0[1] - 30, 90), noise=0.3)
    ic.outline(collar, 4, (14, 10, 8, 200))
    ic.overlay(lambda d: d.ellipse((c0[0] - 8, c0[1] - 8, c0[0] + 8, c0[1] + 8), fill=(205, 205, 212, 200)))
    # handle end wedge above the collar
    e = t + u * 34
    ic.overlay(lambda d: d.ellipse((e[0] - 15, e[1] - 11, e[0] + 15, e[1] + 11), fill=(196, 150, 96, 255)))
    ic.outline(head_pts, 5, (14, 10, 8, 210))


def draw(ic: Icon) -> None:
    ic.grade = {"mute": 0.92, "gamma": 0.72, "light": 0.14, "rim": 0.22, "soften": 1.0}
    cart(ic)
    heap(ic)
    wheel(ic, 458, 830, 82)
    wheel(ic, 700, 830, 82)
    pick(ic, (128, 918), (256, 378))
