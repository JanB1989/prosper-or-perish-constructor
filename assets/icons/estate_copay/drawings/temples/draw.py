"""Houses of Faith (group `temples`): a bronze temple bell hanging from an oak yoke.

Seen from a little below, as a hanging bell is: the dark mouth with the iron clapper shows under the
front lip. No faith-specific sign (no cross, crescent, wheel, lotus): plain raised bands, a row of cast
bosses and a little verdigris. A thread of incense smoke was tried three ways (outside the bell it
turns into an outlined squiggle at 64 px, in front of it it reads as a crack) and left out: the bell
alone carries the meaning.

Build (from eu5-building-pipeline):
  uv run python ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/modicon.py ../ProsperOrPerishConstructor-locplan/assets/icons/estate_copay/drawings/temples/draw.py
"""

import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from eu5_building_pipeline.iconkit import Icon

SEED = 11

CX = 500            # bell axis
YT = 340            # shoulder (where the dome meets the side)
YL = 830            # lip
R = 330             # lip half-width
K = 0.20            # view from a little below: a horizontal circle of radius r bows up by K * r
DOME = 64           # dome height above the shoulder
# bell profile: (fraction of the height from shoulder to lip, half-width / R)
PROFILE = [(0.00, 0.520), (0.03, 0.560), (0.08, 0.580), (0.20, 0.588), (0.35, 0.594), (0.48, 0.612),
           (0.58, 0.643), (0.67, 0.690), (0.75, 0.752), (0.82, 0.822), (0.88, 0.893), (0.93, 0.950),
           (0.97, 0.988), (1.00, 1.000)]

# bronze ramp across the form (u = -1 left edge .. +1 right edge), light from the upper left
BRONZE = [(-1.00, (104, 58, 24)), (-0.86, (172, 104, 46)), (-0.66, (236, 186, 116)), (-0.54, (255, 230, 172)),
          (-0.42, (226, 164, 84)), (-0.15, (186, 116, 50)), (0.20, (140, 80, 32)), (0.50, (92, 50, 20)),
          (0.70, (72, 40, 16)), (0.86, (128, 102, 64)), (1.00, (48, 28, 12))]
IRON = (38, 34, 32)


# ---------------------------------------------------------------- helpers
def union(*masks: Image.Image) -> Image.Image:
    out = masks[0]
    for m in masks[1:]:
        out = ImageChops.lighter(out, m)
    return out


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    """Blurred colour patch kept inside ``clip``."""
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def ramp(u: np.ndarray, stops=BRONZE) -> np.ndarray:
    xs = [s[0] for s in stops]
    return np.stack([np.interp(u, xs, [s[1][c] for s in stops]) for c in range(3)], axis=-1)


def half_width(y: np.ndarray) -> np.ndarray:
    t = np.clip((y - YT) / (YL - YT), 0, 1)
    hw = np.interp(t, [p[0] for p in PROFILE], [p[1] for p in PROFILE]) * R
    dome = np.clip((YT - y) / DOME, 0, 1)
    return np.where(y < YT, PROFILE[0][1] * R * np.sqrt(np.clip(1 - dome ** 2, 0, 1)), hw)


def hw_at(y: float) -> float:
    return float(half_width(np.array([float(y)]))[0])


def paint_metal(ic: Icon, mask: Image.Image, u: np.ndarray, lift=0.0, noise: float = 0.10) -> None:
    """Polished bronze: the ramp across the form, a little painterly noise and hue drift."""
    col = ramp(np.clip(u, -1, 1)) * (1 + np.asarray(lift, float))[..., None]
    col = col * (1 + noise * ic.noise)[..., None] * (1 + 0.05 * ic.chroma)
    ic.image.paste(Image.fromarray(np.clip(col, 0, 255).astype("uint8"), "RGB").convert("RGBA"), (0, 0), mask)


def ring_arc(y0: float, hw: float, n: int = 60) -> list[tuple[float, float]]:
    """Front half of a horizontal circle at height y0 (seen from below: bows upwards)."""
    return [(CX + hw * math.cos(a), y0 - K * hw * math.sin(a)) for a in np.linspace(math.pi, 0, n)]


def band(ic: Icon, body: Image.Image, y0: float, width: float) -> None:
    """Raised fillet round the bell: a lit upper lip, the band itself, a shadow below it."""
    hw = hw_at(y0)
    top = ring_arc(y0 - width / 2, hw)
    bot = ring_arc(y0 + width / 2, hw)
    m = ic.intersect(ic.poly_mask(top + bot[::-1]), body)
    paint_metal(ic, m, (ic._xx - CX) / max(hw, 1) - 0.10, lift=0.10, noise=0.06)
    lit = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(lit).line(top, fill=255, width=5)
    tint(ic, lit, ic.intersect(body, ic.mask("rectangle", (0, 0, CX + hw * 0.1, ic.size))), (255, 238, 190), 0.55, 1)
    sh = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(sh).line([(x, y + 5) for x, y in bot], fill=255, width=9)
    tint(ic, sh, body, (24, 12, 4), 0.55, 3)


def boss(ic: Icon, x: float, y: float, r: float, u: float) -> None:
    """Small cast boss: a lit dome on the bell's surface (u = where on the form it sits)."""
    m = ic.mask("ellipse", (x - r, y - r * 0.9, x + r, y + r * 0.9))
    base = ramp(np.array([u + 0.15]))[0]
    hi = np.minimum(base * 1.45 + 30, 255)
    ic.fill(m, tuple(int(v) for v in hi), tuple(int(v * 0.45) for v in base), radial=(x - r * 0.4, y - r * 0.45, r * 1.9),
            noise=0.06)
    tint(ic, ic.mask("ellipse", (x - r * 0.2, y + r * 0.5, x + r * 1.4, y + r * 1.4)), None, (20, 10, 2), 0.35, 3)


# ---------------------------------------------------------------- drawing
def draw(ic: Icon) -> None:
    ic.grade.update({"mute": 0.92, "gamma": 0.76, "light": 0.10, "rim": 0.22, "soften": 1.0})
    X, Y = ic._xx, ic._yy

    # ---- oak yoke (headstock) the bell hangs from; seen from a little below: front face + underside
    bx0, bx1, by0, by1 = 160, 840, 126, 214
    under = [(bx0 + 6, by1), (bx1 - 6, by1), (bx1 - 20, by1 + 22), (bx0 + 20, by1 + 22)]
    ic.poly(under, "#3a2414", "#24160c", edge=4)
    face = ic.mask("rectangle", (bx0, by0, bx1, by1))
    ic.fill(face, "#8c6646", "#4a3222", (by0, by1), noise=0.22)
    grain = Image.new("RGBA", (ic.size, ic.size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grain)
    for _ in range(18):
        y = ic.random.uniform(by0 + 8, by1 - 6)
        x0 = ic.random.uniform(bx0, bx1 - 200)
        gd.line([(x0, y), (x0 + ic.random.uniform(120, 380), y + ic.random.uniform(-3, 3))], fill=(50, 30, 16, 110),
                width=3)
    ic.image.alpha_composite(Image.composite(grain, Image.new("RGBA", grain.size, (0, 0, 0, 0)), face))
    tint(ic, ic.mask("rectangle", (bx0, by0, bx1, by0 + 14)), face, (255, 230, 190), 0.32, 3)    # lit top arris
    tint(ic, ic.mask("rectangle", (bx0 + 420, by0, bx1 + 40, by1)), face, (0, 0, 0), 0.26, 40)  # far end darker
    tint(ic, ic.mask("rectangle", (bx0, by0, bx0 + 26, by1)), face, (255, 226, 180), 0.25, 4)    # sawn end catches light
    tint(ic, ic.mask("rectangle", (bx1 - 22, by0, bx1, by1)), face, (0, 0, 0), 0.30, 4)
    ic.outline([(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)], 5)

    # ---- iron hanger: two straps round the yoke holding a pin through the bell's crown loop
    for x in (CX - 74, CX + 74):
        ic.rect((x - 19, by0 - 10, x + 19, 276), "#5e5854", "#26221f", noise=0.12)
        tint(ic, ic.mask("rectangle", (x - 19, by0 - 10, x - 8, 276)), None, (220, 214, 206), 0.25, 2)
        for ry in (by0 + 22, by1 - 30):
            ic.draw.ellipse((x - 8, ry, x + 8, ry + 15), fill=(128, 120, 112, 255))   # rivet heads
    tint(ic, ic.mask("rectangle", (CX - 100, by1 + 10, CX + 100, by1 + 50)), None, (0, 0, 0), 0.35, 10)

    # ---- crown loop (canon): a thick bronze ring standing on the dome
    ly = 262
    outer = ic.mask("ellipse", (CX - 68, ly - 68, CX + 68, ly + 68))
    inner = ic.mask("ellipse", (CX - 30, ly - 34, CX + 30, ly + 30))
    loop = Image.fromarray(((np.asarray(outer) > 0) & (np.asarray(inner) == 0)).astype("uint8") * 255)
    paint_metal(ic, loop, (X - CX) / 68.0 * 0.9, lift=0.05)
    tint(ic, ic.mask("ellipse", (CX - 62, ly - 64, CX + 10, ly - 10)), loop, (255, 236, 180), 0.35, 8)
    ic.overlay(lambda d: d.ellipse((CX - 68, ly - 68, CX + 68, ly + 68), outline=(40, 24, 10, 200), width=5))
    ic.overlay(lambda d: d.ellipse((CX - 30, ly - 34, CX + 30, ly + 30), outline=(40, 24, 10, 200), width=4))
    ic.rect((CX - 100, ly - 15, CX + 100, ly + 15), "#6a6460", "#2a2624", noise=0.1)   # iron pin through the loop

    # ---- the mouth (seen from below): lip underside, dark inside, clapper; the body then covers its top
    mouth = ic.mask("ellipse", (CX - R, YL - K * R, CX + R, YL + K * R))
    lipw = 28
    ic.fill(mouth, "#a26a2c", "#5a3612", (YL - K * R, YL + K * R), noise=0.10)      # underside face of the lip
    tint(ic, ic.mask("rectangle", (CX, YL - K * R, CX + R, YL + K * R)), mouth, (0, 0, 0), 0.45, 30)
    inside = ic.mask("ellipse", (CX - R + lipw, YL - K * R + lipw * 0.55, CX + R - lipw, YL + K * R - lipw * 0.55))
    ic.fill(inside, "#4a2c12", "#140a04", radial=(CX - R * 0.3, YL + K * R * 0.6, R * 1.1), noise=0.10)
    tint(ic, ic.mask("ellipse", (CX - R * 0.7, YL - 10, CX + R * 0.1, YL + K * R)), inside, (210, 140, 60), 0.22, 26)
    # clapper: iron rod from the crown, ball hanging low in the mouth
    with ic.clipped(union(inside, ic.mask("rectangle", (0, YL, ic.size, ic.size)))):
        ic.line([(CX + 6, YL - 120), (CX + 10, YL + 18)], 17, IRON)
    cb = (CX + 10, YL + 36, 47)
    ball = ic.mask("ellipse", (cb[0] - cb[2], cb[1] - cb[2], cb[0] + cb[2], cb[1] + cb[2]))
    ic.fill(ball, "#8a8480", "#141212", radial=(cb[0] - cb[2] * 0.5, cb[1] - cb[2] * 0.55, cb[2] * 2.0), noise=0.08)
    tint(ic, ic.mask("ellipse", (cb[0] - cb[2], cb[1] + cb[2] * 0.2, cb[0] + cb[2] * 1.2, cb[1] + cb[2] * 1.4)), ball,
         (170, 110, 50), 0.25, 8)                                          # warm bounce from the lip
    ic.overlay(lambda d: d.ellipse((cb[0] - cb[2], cb[1] - cb[2], cb[0] + cb[2], cb[1] + cb[2]),
                                   outline=(20, 16, 14, 220), width=4))
    ic.shade(ic.mask("ellipse", (cb[0] - cb[2] * 0.6, cb[1] - cb[2] * 0.7, cb[0] - cb[2] * 0.1, cb[1] - cb[2] * 0.25)),
             (235, 230, 220), 0.5, blur=4)

    # ---- bell body: shaded across the form, lip arc bowing up (front lip seen from below)
    hw = half_width(Y.astype(float))
    lipline = YL - K * R * np.sqrt(np.clip(1 - ((X - CX) / R) ** 2, 0, 1))
    body_arr = (np.abs(X - CX) <= hw) & (Y >= YT - DOME) & (Y <= lipline)
    body = Image.fromarray((body_arr * 255).astype("uint8"))
    u = (X - CX) / np.maximum(hw, 1)
    # the shoulder faces up into the light: lighter; the flare of the sound bow faces down-out: darker
    t = np.clip((Y - YT) / (YL - YT), 0, 1)
    lift = 0.10 * np.clip(1 - t / 0.25, 0, 1) - 0.12 * np.clip((t - 0.80) / 0.2, 0, 1)
    paint_metal(ic, body, u, lift=lift)
    # verdigris in the hollows of the waist and under the bands, patchy, mostly on the shadow side
    patina = Image.new("L", (ic.size, ic.size), 0)
    pd = ImageDraw.Draw(patina)
    for _ in range(36):
        yy = ic.random.uniform(YT + 40, YL - 60)
        hx = hw_at(yy)
        xx = CX + ic.random.uniform(-0.2, 0.95) * hx
        r = ic.random.uniform(12, 36)
        pd.ellipse((xx - r * 1.6, yy - r * 0.7, xx + r * 1.6, yy + r * 0.7), fill=int(ic.random.uniform(90, 200)))
    tint(ic, patina, body, (64, 126, 102), 0.42, 10)
    # bands: two at the shoulder with a row of bosses between, three above the sound bow
    for y0, w in ((YT + 34, 18), (YT + 120, 14), (YL - 152, 16), (YL - 114, 12), (YL - 44, 20)):
        band(ic, body, y0, w)
    yb = YT + 77
    hwb = hw_at(yb)
    for a in np.linspace(math.pi * 0.92, math.pi * 0.08, 9):
        ub = math.cos(a)
        boss(ic, CX + hwb * ub * 0.95, yb - K * hwb * math.sin(a), 16 * (0.55 + 0.45 * math.sin(a)), ub)
    # soft cast shadow of the yoke and hanger on the dome, a broad specular streak on the lit flank
    tint(ic, ic.mask("ellipse", (CX - 120, YT - DOME - 30, CX + 210, YT + 30)), body, (20, 10, 2), 0.30, 24)
    streak = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(streak).line([(CX - hw_at(yy) * 0.56, yy) for yy in np.linspace(YT + 10, YL - 70, 30)],
                                fill=255, width=24)
    tint(ic, streak, body, (255, 248, 220), 0.40, 9)
    # the front lip edge: a thin bright line where the rim turns under, a dark seam below it
    lip = Image.new("L", (ic.size, ic.size), 0)
    ImageDraw.Draw(lip).line(ring_arc(YL - 3, R), fill=255, width=7)
    tint(ic, lip, union(body, mouth), (255, 226, 160), 0.5, 1)
    ic.overlay(lambda d: d.line(ring_arc(YL + 2, R), fill=(36, 20, 8, 200), width=4))
