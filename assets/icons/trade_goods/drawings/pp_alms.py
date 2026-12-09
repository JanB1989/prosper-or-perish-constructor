"""Trade good ``pp_alms`` (the charity a religious house hands out): a wooden bowl of pottage with a round loaf beside it.

Drawn in code with ``eu5_building_pipeline.iconkit`` like the building icons, but finished as a goods icon
(vanilla ``icons/trade_goods`` format: 128 px, content ~121 px wide, ~4 px margins, soft black outline,
more saturated than building icons). Writes ``assets/icons/trade_goods/icon_goods_pp_alms.png`` (128 x 128), which
the build turns into DDS (``good_icons.py``). Food only, no religious symbol, so it reads at 32-40 px.

Run (from eu5-building-pipeline, which provides the kit):
  uv run python ../ProsperOrPerishConstructor/assets/icons/trade_goods/drawings/pp_alms.py
Add ``--preview <dir>`` to also write the 1024 px art and a comparison sheet against vanilla goods icons.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter

from eu5_building_pipeline.iconkit import Icon
from eu5_building_pipeline.iconkit.canvas import SCALE, SIZE
from eu5_building_pipeline.iconkit.finalize import grade, outline, soften

SEED = 11
ROOT = Path(__file__).resolve().parents[1]  # assets/icons/trade_goods
ICON_PNG = ROOT / "icon_goods_pp_alms.png"


def tint(ic: Icon, mask: Image.Image, clip: Image.Image | None, color, alpha: float, blur: float = 0) -> None:
    if blur:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))
    if clip is not None:
        mask = ic.intersect(mask, clip)
    ic.shade(mask, color, alpha)


def half_ellipse(cx, cy, rx, ry, a0, a1, n=48):
    return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(a0, a1, n)]


# ---------------------------------------------------------------- bowl of pottage
def bowl(ic: Icon, cx, cy, rx, ry, depth) -> None:
    """Turned wooden bowl in three-quarter view, filled with thick pease pottage."""
    # foot ring under the body
    ic.ellipse((cx - rx * 0.42, cy + depth - 44, cx + rx * 0.42, cy + depth + 26), "#6a3a1a", "#2a1408", edge=0)
    body_pts = half_ellipse(cx, cy, rx, depth, 0, math.pi)
    body = ImageChops.lighter(ic.poly_mask(body_pts), ic.mask("ellipse", (cx - rx, cy - ry, cx + rx, cy + ry)))
    ic.fill(body, "#8e4420", "#1e0a02", radial=(cx - rx * 0.55, cy + depth * 0.15, rx * 1.55), noise=0.14)
    # turned grain: arcs following the body's curve
    for f in (0.3, 0.48, 0.64, 0.78, 0.9):
        arc = half_ellipse(cx, cy + depth * f * 0.18, rx * math.sqrt(1 - f * f * 0.75), depth * f, 0.12, math.pi - 0.12, 32)
        ic.line(arc, 5, (60, 30, 10, 110))
        ic.line([(x - 2, y - 5) for x, y in arc[: len(arc) // 2]], 3, (255, 210, 150, 60))
    # body light from upper left, shadow on the right
    tint(ic, ic.mask("ellipse", (cx + rx * 0.2, cy - ry, cx + rx * 1.6, cy + depth + 40)), body, (20, 6, 0), 0.35, 50)
    tint(ic, ic.mask("ellipse", (cx - rx * 0.9, cy + 20, cx - rx * 0.35, cy + depth * 0.7)), body, (255, 220, 160), 0.22, 40)
    # rim: lit top band
    rim = ImageChops.subtract(ic.mask("ellipse", (cx - rx, cy - ry, cx + rx, cy + ry)),
                              ic.mask("ellipse", (cx - rx + 34, cy - ry + 22, cx + rx - 34, cy + ry - 18)))
    ic.fill(rim, "#c07a44", "#5a260e", (cx - rx, cx + rx), vertical=False, noise=0.12)
    # inner wall (dark) and the pottage surface a little below the rim
    inner = (cx - rx + 34, cy - ry + 22, cx + rx - 34, cy + ry - 18)
    ic.fill(ic.mask("ellipse", inner), "#4a240c", "#7a4420", (inner[1], inner[3]), noise=0.12)
    soup_box = (inner[0] + 10, inner[1] + 30, inner[2] - 10, inner[3] + 6)
    soup = ic.intersect(ic.mask("ellipse", soup_box), ic.mask("ellipse", inner))
    ic.fill(soup, "#e6c650", "#8a6a18", radial=(cx - rx * 0.35, cy - ry * 0.3, rx * 1.3), noise=0.22, chroma=0.16)
    # lumps: peas, barley, onion, a few herb flecks; each with a wet highlight
    rnd = ic.random.uniform
    lumps = []
    for _ in range(40):
        a, r = rnd(0, 2 * math.pi), math.sqrt(rnd(0, 1))
        x = cx + math.cos(a) * r * (soup_box[2] - soup_box[0]) * 0.42
        y = (soup_box[1] + soup_box[3]) / 2 + math.sin(a) * r * (soup_box[3] - soup_box[1]) * 0.36
        lumps.append((x, y))
    lumps.sort(key=lambda p: p[1])
    kinds = [("#9ab43a", "#4a6418", 17), ("#f4e2a4", "#a68a4a", 14), ("#f0e6c4", "#b0a070", 12), ("#6a8a28", "#2e4410", 8)]
    for i, (x, y) in enumerate(lumps):
        c1, c2, s = kinds[i % 4]
        s *= rnd(0.85, 1.25)
        box = (x - s, y - s * 0.8, x + s, y + s * 0.8)
        lump = ic.intersect(ic.mask("ellipse", box), soup)
        ic.fill(lump, c1, c2, (box[1], box[3]), noise=0.1)
        tint(ic, ic.mask("ellipse", (x - s * 0.6, y - s * 0.7, x - s * 0.05, y - s * 0.2)), lump, (255, 255, 230), 0.6)
    # shallow shadow of the back wall on the soup, sheen at the front
    tint(ic, ic.mask("ellipse", (soup_box[0] - 30, soup_box[1] - 80, soup_box[2] + 30, soup_box[1] + 40)), soup,
         (40, 20, 0), 0.4, 18)
    ic.overlay(lambda d: d.arc((soup_box[0] + 40, soup_box[1] + 30, soup_box[2] - 140, soup_box[3] - 14), 150, 215,
                               fill=(255, 250, 220, 150), width=7))
    ic.overlay(lambda d: d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=(50, 24, 8, 220), width=6))
    ic.overlay(lambda d: d.ellipse(inner, outline=(40, 18, 6, 180), width=4))
    ic.overlay(lambda d: d.arc((cx - rx + 6, cy - ry + 4, cx + rx - 6, cy + ry - 4), 180, 260,
                               fill=(255, 226, 180, 170), width=6))


def spoon(ic: Icon, p0, p1, w) -> None:
    """Wooden spoon handle leaning out of the bowl (the bowl end hidden in the pottage)."""
    ic.line([p0, p1], w + 10, (46, 22, 8))
    ic.line([p0, p1], w, (206, 150, 86))
    ic.line([(p0[0] - 4, p0[1] - 3), (p1[0] - 4, p1[1] - 3)], 5, (255, 230, 180, 170))
    ic.line([(p0[0] + w * 0.3, p0[1] + 2), (p1[0] + w * 0.3, p1[1] + 2)], 5, (90, 50, 20, 150))
    ic.draw.ellipse((p1[0] - w * 0.62, p1[1] - w * 0.62, p1[0] + w * 0.62, p1[1] + w * 0.62), fill=(46, 22, 8, 255))
    ic.draw.ellipse((p1[0] - w * 0.48, p1[1] - w * 0.48, p1[0] + w * 0.48, p1[1] + w * 0.48), fill=(206, 150, 86, 255))
    # where it dips into the pottage
    ic.ellipse((p0[0] - w * 1.1, p0[1] - w * 0.45, p0[0] + w * 1.1, p0[1] + w * 0.45), "#d8b444", "#8a6a18", edge=0)


# ---------------------------------------------------------------- round loaf
def loaf(ic: Icon, cx, cy, rx, top, bottom) -> None:
    """Round country loaf: domed crust, three scored cuts showing pale crumb, a dusting of flour."""
    pts = half_ellipse(cx, cy, rx, top, math.pi, 2 * math.pi) + half_ellipse(cx, cy, rx, bottom, 0, math.pi)
    m = ic.poly_mask(pts)
    ic.fill(m, "#fcc85c", "#7a3a0a", radial=(cx - rx * 0.35, cy - top * 0.7, rx * 1.6), noise=0.2, chroma=0.12)
    # under-crust darker, shadow on the right
    tint(ic, ic.mask("ellipse", (cx - rx * 1.2, cy + bottom * 0.1, cx + rx * 1.2, cy + bottom * 2.4)), m, (40, 14, 0), 0.4, 30)
    tint(ic, ic.mask("ellipse", (cx + rx * 0.25, cy - top * 1.2, cx + rx * 1.6, cy + bottom * 1.4)), m, (40, 14, 0), 0.3, 50)
    # three scored cuts across the dome, opened up to show pale crumb
    ang = math.radians(-32)
    ux, uy = math.cos(ang), math.sin(ang)
    for off, ry_f, ln in ((-0.46, 0.42, 0.52), (0.0, 0.6, 0.66), (0.46, 0.42, 0.52)):
        mx, my = cx + off * rx, cy - top * ry_f
        length = rx * ln
        cut, lip = [], []
        for t in np.linspace(-0.5, 0.5, 14):
            sag = 18 * (1 - 4 * t * t)
            x, y = mx + ux * length * t - uy * sag, my + uy * length * t + ux * sag
            w = 26 * math.sin(math.pi * (t + 0.5))
            cut.append((x, y))
            lip.append((x + uy * w, y - ux * w))
        ic.fill(ic.poly_mask(cut + lip[::-1]), "#fbe8b4", "#d8a860", noise=0.12)
        ic.line(cut, 8, (70, 28, 6, 230))
        ic.line(lip, 6, (255, 214, 140, 170))
    # flour dusting on the top
    rnd = ic.random.uniform
    dust = []
    for _ in range(26):
        a, r = rnd(math.pi * 1.05, math.pi * 1.95), math.sqrt(rnd(0.05, 0.95))
        dust.append((cx + math.cos(a) * rx * r * 0.9, cy + math.sin(a) * top * r * 0.9, rnd(3, 7)))
    ic.overlay(lambda d: [d.ellipse((x - s, y - s, x + s, y + s), fill=(255, 248, 230, 70)) for x, y, s in dust], m)
    ic.outline(pts, 6, (50, 20, 4, 220))


def draw(ic: Icon) -> None:
    bowl(ic, 430, 470, 360, 160, 360)
    spoon(ic, (300, 440), (130, 150), 40)
    # shadow of the loaf on the bowl, then the loaf in front at the right
    tint(ic, ic.mask("ellipse", (540, 500, 1010, 910)), None, (20, 6, 0), 0.35, 30)
    loaf(ic, 770, 800, 235, 270, 90)


# ---------------------------------------------------------------- goods finish
def finish(ic: Icon) -> Image.Image:
    """Vanilla goods format at 1024: warm grade, black outline, silhouette 121/128 wide, 5 px margins."""
    art = grade(ic.image, 1.08, 0.88, 0.2)
    art = soften(art, 1.0)
    full = outline(art)
    a = np.asarray(full.getchannel("A")) > 128
    ys, xs = np.nonzero(a)
    bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    scale = min(121 * SCALE / bw, 119 * SCALE / bh)
    crop = full.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    crop = crop.resize((round(crop.width * scale), round(crop.height * scale)), Image.LANCZOS)
    out = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    out.alpha_composite(crop, ((SIZE - crop.width) // 2, SIZE - 5 * SCALE - crop.height))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", type=Path, help="Also write the 1024 px art and a sheet next to vanilla goods icons.")
    args = ap.parse_args()
    ic = Icon(seed=SEED)
    draw(ic)
    full = finish(ic)
    icon = full.resize((128, 128), Image.LANCZOS).filter(ImageFilter.UnsharpMask(0.8, 70, 2))
    ICON_PNG.parent.mkdir(parents=True, exist_ok=True)
    icon.save(ICON_PNG)
    print("wrote", ICON_PNG)
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        full.save(args.preview / "pp_alms_1024.png")
        van = Path.home() / ".cache/eu5-vanilla/game/main_menu/gfx/interface/icons/trade_goods"
        cells = [Image.open(van / f"icon_goods_{g}.dds").convert("RGBA").resize((128, 128)) for g in ("legumes", "wheat")]
        cells.insert(1, icon)
        cells.append(Image.open(van / "icon_goods_pottery.dds").convert("RGBA").resize((128, 128)))
        for zoom, px in ((1, 128), (3, 128), (1, 40)):
            step = px + 12
            sheet = Image.new("RGBA", (len(cells) * step * zoom + 12 * zoom, (px + 24) * zoom), (58, 52, 45, 255))
            for i, c in enumerate(cells):
                c = c.resize((px, px), Image.LANCZOS).resize((px * zoom, px * zoom), Image.NEAREST)
                sheet.alpha_composite(c, (12 * zoom + i * step * zoom, 12 * zoom))
            sheet.save(args.preview / f"pp_alms_compare_{px}px_{zoom}x.png")


if __name__ == "__main__":
    main()
