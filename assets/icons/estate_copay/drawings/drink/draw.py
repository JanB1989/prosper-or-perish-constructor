"""Drink Trades (co-payment group `drink`): breweries, distilleries, wineries.

Subject: a hammered copper alembic (gourd-shaped pot, onion helm, long beak) whose beak runs down
into a green glass bottle standing in front of it. Distinct from Kitchen and Store (open cooking pot
with steam) and Victualling (casks): a closed still with a beak, and glass.

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/drink/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon

SEED = 5

COPPER = ("#ff8a3c", "#6a1404")
COPPER_LINE = (60, 22, 8, 200)
BRASS = ("#f2d184", "#6e4a14")
GLASS = ("#2f7a2a", "#0a2a0e")


# ---------------------------------------------------------------- helpers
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


def smooth_hw(knots, n=160, sigma=5.0):
    """Half-width fractions along s = 0..1, linear between knots, then rounded by a gaussian."""
    ss = np.linspace(0, 1, n)
    hw = np.interp(ss, [k[0] for k in knots], [k[1] for k in knots])
    r = int(sigma * 3)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    hw = np.convolve(np.pad(hw, r, mode="edge"), k, mode="valid")
    return ss, hw


def profile(cx, top, h, w, knots, n=160, sigma=5.0):
    """Closed outline of a turned vessel from (s, half-width fraction) knots, s = 0 at the top."""
    ss, hw = smooth_hw(knots, n, sigma)
    hw = hw * w
    return [(cx - v, top + h * s) for s, v in zip(ss, hw)] + [(cx + v, top + h * s) for s, v in zip(ss[::-1], hw[::-1])]


def halfwidth(h, w, knots, y, top):
    ss, hw = smooth_hw(knots)
    return float(np.interp((y - top) / h, ss, hw) * w)


def hammered(ic: Icon, m: Image.Image, box, n: int, r: float) -> None:
    """Hammered copper: soft uneven facets, some catching light, some in shadow (no drawn marks)."""
    x0, y0, x1, y1 = box
    lay = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for _ in range(n):
        x, y = ic.random.uniform(x0, x1), ic.random.uniform(y0, y1)
        rr = r * ic.random.uniform(0.6, 1.4)
        if ic.random.random() < 0.5:
            d.ellipse((x - rr, y - rr * 0.8, x + rr, y + rr * 0.8), fill=(255, 214, 160, int(ic.random.uniform(20, 45))))
        else:
            d.ellipse((x - rr, y - rr * 0.8, x + rr, y + rr * 0.8), fill=(50, 10, 0, int(ic.random.uniform(20, 50))))
    lay = lay.filter(ImageFilter.GaussianBlur(r * 0.35))
    clip = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    clip.paste(lay, (0, 0), m)
    ic.image.alpha_composite(clip)


def band(ic: Icon, clip: Image.Image, cx, y, hw, ry, thick, rivets=0) -> None:
    """A riveted ring around a turned body: a lower-half ellipse arc, lit on the left, kept on the body."""
    box = (cx - hw, y - ry, cx + hw, y + ry)

    def paint(d: ImageDraw.ImageDraw) -> None:
        d.arc(box, 0, 180, fill=(60, 20, 6, 230), width=thick + 8)
        d.arc(box, 0, 180, fill=(196, 104, 52, 255), width=thick)
        d.arc((box[0], box[1] - 4, box[2], box[3] - 4), 100, 178, fill=(255, 220, 160, 190), width=max(3, thick // 3))
        for k in range(rivets):
            a = math.pi * (k + 0.5) / rivets
            rx, ry2 = cx + math.cos(a) * hw * 0.97, y + math.sin(a) * ry
            lit = 0.35 + 0.65 * k / max(rivets - 1, 1)
            d.ellipse((rx - 8, ry2 - 8, rx + 8, ry2 + 8), fill=(50, 18, 6, 255))
            d.ellipse((rx - 6, ry2 - 7, rx + 3, ry2 + 2), fill=(int(150 + 105 * lit), int(80 + 100 * lit), 40, 255))

    ic.overlay(paint, clip)


def tube(ic: Icon, pts, w0, w1, col=COPPER) -> Image.Image:
    """Tapered round tube along a polyline: mid copper, a hot highlight along its upper edge, a dark
    lower edge. Returns its mask."""
    pts = np.array(pts, float)
    seg = np.diff(pts, axis=0)
    L = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0], np.cumsum(L)])
    total = cum[-1]
    left, right, top_line, low_line = [], [], [], []
    for i, p in enumerate(pts):
        d = seg[min(i, len(seg) - 1)] / L[min(i, len(seg) - 1)]
        n = np.array([d[1], -d[0]])  # points "up" for a tube running left/right
        if n[1] > 0:
            n = -n
        w = (w0 + (w1 - w0) * cum[i] / total) / 2
        left.append(tuple(p + n * w))
        right.append(tuple(p - n * w))
        top_line.append(tuple(p + n * w * 0.45))
        low_line.append(tuple(p - n * w * 0.6))
    outline = left + right[::-1]
    m = ic.poly_mask(outline)
    ys = [q[1] for q in outline]
    ic.fill(m, "#d98850", "#7a3416", (min(ys), max(ys)), noise=0.08, chroma=0.04)
    lo = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(lo).line(low_line, fill=255, width=int(max(w0, w1) * 0.55), joint="curve")
    tint(ic, lo, m, (36, 10, 2), 0.6, 6)
    hi = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(hi).line(top_line, fill=255, width=int(max(w0, w1) * 0.22), joint="curve")
    tint(ic, hi, m, (255, 226, 176), 0.8, 4)
    ic.outline(outline, 5, COPPER_LINE)
    return m


# ---------------------------------------------------------------- the still
POT_CX, POT_BASE, POT_W, POT_H = 640, 900, 460, 410
POT_TOP = POT_BASE - POT_H
POT_K = [(0, 0.17), (0.06, 0.2), (0.25, 0.4), (0.55, 0.5), (0.82, 0.47), (0.95, 0.38), (1, 0.34)]
HELM_TOP, HELM_BOT, HELM_W = 196, POT_TOP + 16, 430
HELM_H = HELM_BOT - HELM_TOP
HELM_K = [(0, 0.03), (0.12, 0.09), (0.38, 0.27), (0.62, 0.335), (0.82, 0.29), (0.94, 0.2), (1, 0.18)]


def along(cx, top, h, w, knots, f, s0, s1, n=30):
    """Polyline on a turned body at a fixed fraction ``f`` of the half-width (-1 left edge, +1 right)."""
    ss, hw = smooth_hw(knots)
    out = []
    for s_ in np.linspace(s0, s1, n):
        out.append((cx + f * float(np.interp(s_, ss, hw)) * w, top + h * s_))
    return out


def stroke(ic: Icon, pts, width, clip, color, alpha, blur) -> None:
    lay = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(lay).line([tuple(p) for p in pts], fill=255, width=int(width), joint="curve")
    tint(ic, lay, clip, color, alpha, blur)


def copper_body(ic: Icon, cx, top, h, w, knots, light=(0.3, 0.68), dents=90) -> Image.Image:
    """Polished hammered copper on a turned body: warm orange mids, deep red-brown core shadow,
    a dark reflection just inside the lit edge, a hot specular streak that follows the curve, and
    an orange bounce light on the shadow edge."""
    pts = profile(cx, top, h, w, knots)
    m = ic.poly_mask(pts)
    ic.fill(m, COPPER[0], COPPER[1], radial=(cx - w * 0.22, top + h * 0.36, w * 0.72), noise=0.10, chroma=0.05)
    hammered(ic, m, (cx - w / 2, top, cx + w / 2, top + h), dents, 20)
    tint(ic, ic.mask("ellipse", (cx + w * 0.0, top + h * 0.02, cx + w * 0.66, top + h * 1.25)), m, (24, 4, 0), 0.62,
         34)
    stroke(ic, along(cx, top, h, 1, knots, -0.86 * w, 0.12, 0.95), w * 0.07, m, (40, 8, 0), 0.45, 10)
    stroke(ic, along(cx, top, h, 1, knots, 0.9 * w, 0.25, 0.9), w * 0.045, m, (255, 132, 60), 0.45, 8)
    tint(ic, ic.mask("ellipse", (cx - w * 0.44, top + h * 0.16, cx - w * 0.02, top + h * 0.82)), m, (255, 156, 76),
         0.42, 30)
    stroke(ic, along(cx, top, h, 1, knots, -0.52 * w, *light), w * 0.06, m, (255, 246, 222), 0.85, 5)
    stroke(ic, along(cx, top, h, 1, knots, -0.36 * w, light[0] + 0.04, light[0] + 0.14, 8), w * 0.03, m,
           (255, 240, 210), 0.5, 4)
    tint(ic, ic.mask("rectangle", (0, top + h * 0.86, 1024, top + h + 4)), m, (20, 4, 0), 0.4, 18)
    return m


def pot(ic: Icon) -> Image.Image:
    m = copper_body(ic, POT_CX, POT_TOP, POT_H, POT_W, POT_K, light=(0.3, 0.66))
    for f in (0.42, 0.74):
        y = POT_TOP + POT_H * f
        band(ic, m, POT_CX, y - 26, halfwidth(POT_H, POT_W, POT_K, y, POT_TOP) * 0.995, 30, 14, rivets=7)
    ic.outline(profile(POT_CX, POT_TOP, POT_H, POT_W, POT_K), 5, COPPER_LINE)
    return m


def helm(ic: Icon) -> Image.Image:
    m = copper_body(ic, POT_CX, HELM_TOP, HELM_H, HELM_W, HELM_K, light=(0.3, 0.7), dents=45)
    ic.outline(profile(POT_CX, HELM_TOP, HELM_H, HELM_W, HELM_K), 5, COPPER_LINE)
    # brass finial
    fy = HELM_TOP - 14
    ic.fill(ic.mask("ellipse", (POT_CX - 22, fy - 24, POT_CX + 22, fy + 20)), BRASS[0], BRASS[1],
            radial=(POT_CX - 10, fy - 16, 44), noise=0.08)
    ic.overlay(lambda d: d.ellipse((POT_CX - 22, fy - 24, POT_CX + 22, fy + 20), outline=COPPER_LINE, width=4))
    return m


def collar(ic: Icon) -> None:
    """Brass collar where the helm sits on the pot's neck."""
    hw = halfwidth(POT_H, POT_W, POT_K, POT_TOP + 6, POT_TOP) + 14
    y0, y1 = POT_TOP - 14, POT_TOP + 30
    box = (POT_CX - hw, y0, POT_CX + hw, y1)
    body = union(ic.mask("rectangle", (box[0], y0 + 12, box[2], y1 - 12)),
                 ic.mask("ellipse", (box[0], y1 - 30, box[2], y1 + 6)))
    ic.fill(body, BRASS[0], BRASS[1], (box[0], box[2]), vertical=False, noise=0.08)
    tint(ic, ic.mask("rectangle", (POT_CX + hw * 0.1, y0, box[2], y1 + 10)), body, (30, 14, 0), 0.4, 12)
    tint(ic, ic.mask("rectangle", (POT_CX - hw * 0.7, y0, POT_CX - hw * 0.45, y1 + 10)), body, (255, 248, 210),
         0.6, 5)
    ic.overlay(lambda d: d.arc((box[0], y1 - 30, box[2], y1 + 6), 0, 180, fill=COPPER_LINE, width=5))
    ic.overlay(lambda d: d.line([(box[0], y0 + 12), (box[0], y1 - 12)], fill=COPPER_LINE, width=5))
    ic.overlay(lambda d: d.line([(box[2], y0 + 12), (box[2], y1 - 12)], fill=COPPER_LINE, width=5))


# ---------------------------------------------------------------- the bottle
B_CX, B_BASE, B_TOP = 284, 948, 506
B_H = B_BASE - B_TOP
# half-widths in px: string-rim neck, sloped shoulder, straight mallet body widening a little to the heel
B_K = [(0, 30), (0.28, 30), (0.33, 38), (0.42, 88), (0.5, 122), (0.56, 130), (0.93, 136), (0.98, 126), (1, 108)]


def bottle(ic: Icon) -> Image.Image:
    pts = profile(B_CX, B_TOP, B_H, 1, B_K, 160, 3.0)
    m = ic.poly_mask(pts)
    shoulder = B_TOP + B_H * 0.42
    ic.fill(m, GLASS[0], GLASS[1], (B_TOP, B_BASE), noise=0.05, chroma=0.04)
    # transmitted light: a glow inside the body, right of centre and low; dark glass at the edges
    tint(ic, ic.mask("ellipse", (B_CX - 40, shoulder + 40, B_CX + 120, B_BASE - 10)), m, (150, 220, 80), 0.5, 34)
    edge = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(31)))
    tint(ic, edge, m, (2, 14, 4), 0.6, 10)
    tint(ic, ic.mask("rectangle", (B_CX - 140, B_TOP, B_CX - 70, B_BASE)), m, (2, 14, 4), 0.25, 20)
    # the spirit inside: darker below its surface, a pale meniscus just under the shoulder
    surf = shoulder + 46
    tint(ic, ic.mask("rectangle", (0, surf, 1024, 1024)), m, (60, 40, 0), 0.25, 3)
    tint(ic, ic.mask("ellipse", (B_CX - 128, surf - 8, B_CX + 128, surf + 10)), m, (220, 236, 150), 0.5, 4)
    tint(ic, ic.mask("rectangle", (0, B_BASE - 26, 1024, 1024)), m, (0, 8, 0), 0.5, 8)
    # specular streaks (light from the upper left): body, shoulder, neck; a faint one on the right
    sh = Image.new("L", (ic.size, ic.size), 0)
    d = ImageDraw.Draw(sh)
    d.line([(B_CX - 84, shoulder + 70), (B_CX - 90, B_BASE - 40)], fill=255, width=24)
    d.line([(B_CX - 30, shoulder - 34), (B_CX - 88, shoulder + 30)], fill=255, width=16)
    d.line([(B_CX - 12, B_TOP + 44), (B_CX - 12, B_TOP + B_H * 0.29)], fill=255, width=10)
    tint(ic, sh, m, (236, 255, 230), 0.9, 3)
    tint(ic, ic.mask("rectangle", (B_CX + 92, shoulder + 90, B_CX + 104, B_BASE - 60)), m, (200, 250, 170), 0.35, 5)
    ic.outline(pts, 5, (6, 28, 10, 220))
    # string rim at the mouth
    lip = (B_CX - 40, B_TOP - 6, B_CX + 40, B_TOP + 26)
    ic.fill(ic.mask("rounded_rectangle", lip, radius=10), "#8ad070", "#164018", (lip[0], lip[2]), vertical=False,
            noise=0.05)
    ic.overlay(lambda d: d.rounded_rectangle(lip, radius=10, outline=(6, 28, 10, 220), width=4))
    return m


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 0.83, "gamma": 0.72, "light": 0.12, "rim": 0.22, "soften": 1.0})

    pm = pot(ic)
    collar(ic)
    hm = helm(ic)
    # beak: leaves the helm's lower flank and runs down into the bottle's neck
    beak = [(POT_CX - HELM_W * 0.26, HELM_TOP + HELM_H * 0.74), (470, 430), (B_CX + 8, B_TOP + 30)]
    tube(ic, beak, 74, 40)
    # where the beak meets the helm: a soldered cuff
    cx, cy = beak[0]
    ic.fill(ic.mask("ellipse", (cx - 30, cy - 40, cx + 22, cy + 40)), "#e09a5c", "#5a240c",
            radial=(cx - 16, cy - 26, 70), noise=0.08)
    ic.overlay(lambda d: d.ellipse((cx - 30, cy - 40, cx + 22, cy + 40), outline=COPPER_LINE, width=4))
    # contact shadow of the bottle on the pot
    tint(ic, ic.mask("ellipse", (B_CX + 60, B_TOP + 200, B_CX + 240, B_BASE + 20)), pm, (20, 4, 0), 0.6, 24)
    bottle(ic)
