"""Modifier icons for the estate co-payment lines ("<Group> Cost, Paid by the <Estate>").

Shared finish for every icon so the 25 drawings read as one set next to vanilla's cost modifiers:
the agent's draw.py paints only the SUBJECT on the iconkit 1024 px canvas (the building group);
this file grades it, outlines it, fits it into the 64 px modifier frame and puts the same gold-coin
stack (vanilla's sign for a cost) in the bottom-right corner.

    cd ~/development/eu5-building-pipeline
    uv run python ../pp_workspace/copay_icons/kit/modicon.py ../pp_workspace/copay_icons/<group>/draw.py

writes into the script's folder: icon_64.png (the game icon), icon_128.png, compare_1x.png,
compare_3x.png (the icon between vanilla cost modifiers) and subject_raw.png.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from eu5_building_pipeline.iconkit.canvas import Icon
fz = importlib.import_module("eu5_building_pipeline.iconkit.finalize")

SIZE = 1024
VANILLA = Path.home() / ".cache/eu5-vanilla/game/main_menu/gfx/interface/icons/modifier_types"
REFS = ("food_purchase_cost", "capital_building_cost_modifier", "stability_investment", "army_infantry_build_cost_modifier", "army_maintenance_cost",
        "invite_artist_cost_modifier", "send_gift_cost_modifier")
BOX = 112          # the subject fits a 120 px box on the 128 px canvas (vanilla 64 px icons: 61 x 60 of 64)
BADGE = 58         # coin stack width on the 128 px canvas (vanilla badges: about 40-45 % of the icon)


def _load(script: Path):
    spec = importlib.util.spec_from_file_location(f"modicon_{script.parent.name}", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _finish(icon: Icon) -> Image.Image:
    """Grade + soften + rim + black outline at 1024 px (the building kit's finish)."""
    g = icon.grade
    art = fz.grade(icon.image, g["mute"], g["gamma"], g["light"])
    art = fz.rim(fz.soften(art, g.get("soften", 0)), g.get("rim", 0))
    return fz.outline(art)


def _fit(img: Image.Image, box: int, canvas: int = 128, anchor: str = "centre") -> Image.Image:
    a = np.asarray(img.getchannel("A")) > 40
    ys, xs = np.nonzero(a)
    crop = img.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
    scale = box / max(crop.width, crop.height)
    crop = crop.resize((max(1, round(crop.width * scale)), max(1, round(crop.height * scale))), Image.LANCZOS)
    out = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    if anchor == "centre":   # a little up and left: the coin stack takes the bottom-right corner
        out.alpha_composite(crop, ((canvas - crop.width) // 2 - 4, (canvas - crop.height) // 2 - 4))
    else:  # bottom-right corner
        out.alpha_composite(crop, (canvas - crop.width - 1, canvas - crop.height - 1))
    return out


def coin(icon: Icon, cx: float, cy: float, rx: float, ry: float, thick: float) -> None:
    """One gold coin lying flat: rim (edge) below, face on top, with a struck ring and a glint."""
    edge = icon.mask("ellipse", (cx - rx, cy - ry + thick, cx + rx, cy + ry + thick))
    side = icon.mask("rectangle", (cx - rx, cy, cx + rx, cy + thick))
    body = Image.fromarray(np.maximum(np.asarray(edge), np.asarray(side)))
    icon.fill(body, "#e6b552", "#9c6a1c", span=(cy - ry, cy + ry + thick), noise=0.2)
    # the lower part of the milled edge in shadow, so each coin of a stack reads as its own band
    upper = icon.mask("ellipse", (cx - rx, cy - ry + thick * 0.5, cx + rx, cy + ry + thick * 0.5))
    crescent = Image.fromarray(((np.asarray(body) > 0) & (np.asarray(upper) == 0)).astype("uint8") * 255)
    icon.shade(crescent, "#3a2205", 0.8, blur=1)
    # a lit left flank
    flank = icon.mask("rectangle", (cx - rx, cy - ry, cx - rx * 0.45, cy + ry + thick))
    icon.shade(Image.fromarray(np.minimum(np.asarray(flank), np.asarray(body))), "#fff0b0", 0.25, blur=8)
    face = icon.mask("ellipse", (cx - rx, cy - ry, cx + rx, cy + ry))
    icon.fill(face, "#f6d873", "#b5821f", span=(cy - ry, cy + ry), noise=0.3)
    ring = icon.mask("ellipse", (cx - rx * 0.78, cy - ry * 0.78, cx + rx * 0.78, cy + ry * 0.78))
    inner = icon.mask("ellipse", (cx - rx * 0.7, cy - ry * 0.7, cx + rx * 0.7, cy + ry * 0.7))
    ring_only = Image.fromarray(((np.asarray(ring) > 0) & (np.asarray(inner) == 0)).astype("uint8") * 255)
    icon.shade(ring_only, "#6e4710", 0.55, blur=2)
    glint = icon.mask("ellipse", (cx - rx * 0.55, cy - ry * 0.75, cx - rx * 0.05, cy - ry * 0.35))
    icon.shade(glint, "#fff4c2", 0.55, blur=10)


def badge() -> Image.Image:
    """The shared coin stack (the vanilla sign for a cost): two stacks of thin coins, the back one taller."""
    icon = Icon(seed=7)
    rx, ry, t = 120, 38, 30
    for i in range(10):         # back stack, right
        coin(icon, 600, 760 - i * t, rx, ry, t)
    for i in range(6):          # front stack, left and lower
        coin(icon, 410, 880 - i * t, rx, ry, t)
    icon.grade = {"mute": 0.95, "gamma": 0.85, "light": 0.10, "rim": 0.15, "soften": 0.8}
    return _finish(icon)


def build(script: Path) -> Path:
    module = _load(script)
    icon = Icon(seed=getattr(module, "SEED", 1))
    module.draw(icon)
    out = script.parent
    icon.image.save(out / "subject_raw.png")
    subject = _fit(_finish(icon), BOX)
    stack = _fit(badge(), BADGE, anchor="corner")
    full = subject.copy()
    full.alpha_composite(stack)
    full.save(out / "icon_128.png")
    small = full.resize((64, 64), Image.LANCZOS).filter(ImageFilter.UnsharpMask(0.6, 60, 2))
    small.save(out / "icon_64.png")
    for zoom in (1, 3):
        cells = [Image.open(VANILLA / f"{n}.dds").convert("RGBA") for n in REFS if (VANILLA / f"{n}.dds").exists()]
        cells.insert(len(cells) // 2, small)
        cells = [c.resize((c.width * zoom, c.height * zoom), Image.NEAREST) for c in cells]
        pad = 8 * zoom
        sheet = Image.new("RGBA", (sum(c.width for c in cells) + pad * (len(cells) + 1), 64 * zoom + 2 * pad),
                          (38, 33, 28, 255))   # tooltip-dark background
        x = pad
        for c in cells:
            sheet.alpha_composite(c, (x, pad))
            x += c.width + pad
        sheet.save(out / f"compare_{zoom}x.png")
    sat, lum = metrics(subject.resize((64, 64), Image.LANCZOS))
    ok = SAT_BAND[0] <= sat <= SAT_BAND[1] and LUM_BAND[0] <= lum <= LUM_BAND[1]
    print(f"subject median saturation {sat:.2f} (vanilla band {SAT_BAND[0]}-{SAT_BAND[1]}), "
          f"luminance {lum:.2f} (band {LUM_BAND[0]}-{LUM_BAND[1]}): {'on spec' if ok else 'OFF SPEC'}")
    return out / "icon_64.png"


# Measured 2026-12-17 on the 1,439 vanilla 64 px modifier icons: median of each icon's opaque pixels,
# band = their 25th to 75th percentile (median 0.47 saturation, 0.42 luminance).
SAT_BAND = (0.32, 0.59)
LUM_BAND = (0.35, 0.51)


def metrics(img: Image.Image) -> tuple[float, float]:
    arr = np.asarray(img.convert("RGBA"), float) / 255
    rgb = arr[..., :3][arr[..., 3] > 0.8]
    mx, mn = rgb.max(1), rgb.min(1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    return float(np.median(sat)), float(np.median(rgb @ np.array([0.299, 0.587, 0.114])))


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(build(Path(arg).resolve()))
