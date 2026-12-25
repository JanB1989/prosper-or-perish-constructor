"""Garden Fields (garden_fields): small hand-tended beds of many crops around a water-lifting wheel.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script ../ProsperOrPerishConstructor/assets/icon_drawings/garden_fields/draw.py \
    --out ../ProsperOrPerishConstructor/artifacts/icons/garden_fields

Identity: last tier of irrigated_fields. No open field any more but a patchwork of small beds with narrow
paths and a runnel between them: cotton with open bolls, cabbages, leeks, beans on crossed poles, a pollarded
mulberry at the back. On the left a big wooden wheel with clay pots lifts water into a flume that feeds the
runnel; in front right stand a manure jar and a stack of round bean cakes. The wheel, the trellis and the
mulberry make the skyline, unlike the shaduf of irrigated_fields and the sheaves of double_cropped_fields.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from field_water_kit import (  # noqa: E402
    SIZE, Block, ashlar, bund, cabbage_heads, cake_stack, canal, cotton_bush, earth_face, falls, ground, jar, leeks,
    noria, pollard2, rim_darken, timber, trellis, weeds,
)

SEED = 58
REFS = ("irrigation_systems", "polders", "terraces", "farming_village")


def flume(ic, x0, x1, y0, y1, legs) -> None:
    """Hollowed-log flume on forked legs, carrying the lifted water to the beds."""
    for x, foot in legs:
        timber(ic, (x, foot), (x, y0 + 20), 17, "#7a5636", "#442e1c")
    trough = [(x0, y0 - 15), (x1, y1 - 15), (x1, y1 + 22), (x0, y0 + 22)]
    ic.poly(trough, "#a87c50", "#553a24", span=(y0 - 15, y1 + 22), edge=4)
    wat = [(x0 + 4, y0 - 21), (x1 - 2, y1 - 21), (x1 - 2, y1 - 9), (x0 + 4, y0 - 9)]
    ic.fill(ic.poly_mask(wat), "#b4dce0", "#5a9aa4", noise=0.08)
    ic.line([(x0, y0 - 6), (x1, y1 - 6)], 6, (216, 176, 122, 190))


def draw(ic) -> None:
    R = ic.random
    ic.grade["gamma"] = 0.73
    ic.grade["mute"] = 0.88
    blk = Block(150, 880, 456, 30, 994, 822)
    front = [(x, y + R.uniform(-2, 2)) for x, y in (blk.P(u, 1.0) for u in np.linspace(0, 1, 26))]

    # skyline: pollarded mulberry behind the beds
    pollard2(ic, 760, 486, 330, 138, 104)

    earth_face(ic, front, 62)
    ground(ic, blk, 0, 1, 0, 1, "#b0905e", "#8a6c44")
    U1, U2 = 0.345, 0.675
    V1, V2 = 0.34, 0.66
    canal(ic, blk, U1 - 0.026, U1 + 0.026, 0.06, 1.0, 14)
    canal(ic, blk, 0.0, 1.0, V1 - 0.028, V1 + 0.03, 18)

    # back band
    cabbage_heads(ic, blk, 0.04, V1 - 0.05, U1 + 0.05, U2 - 0.02, r0=23, step=0.075, pal=((196, 206, 116), (136, 158, 66), (56, 74, 26)))
    leeks(ic, blk, 0.05, V1 - 0.05, U2 + 0.02, 0.98, rows=3)

    # wheel, its sump and the flume towards the runnel
    sump = ic.mask("ellipse", (138, 548, 360, 600))
    ic.fill(sump, "#4a3a26", "#2e2216", noise=0.2)
    ic.fill(ic.mask("ellipse", (148, 552, 350, 594)), "#6cb0ba", "#2a5c68", (552, 594), noise=0.1)
    # masonry pier behind the wheel, its top carries the flume
    ic.shade(ic.mask("rectangle", (380, 330, 470, 580)), alpha=0.35, blur=14)
    ashlar(ic, (96, 252, 424, 566), "#dcc8a2", "#a8926e", course=(34, 46), width=(60, 120))
    ic.outline([(96, 252), (424, 252), (424, 566), (96, 566)], 4, (50, 36, 22, 190))
    ic.rect((84, 236, 436, 262), "#d8c49c", "#a08a66", edge=4)
    ic.shade(ic.mask("ellipse", (96, 236, 440, 590)), (30, 20, 10), 0.14, blur=16)
    noria(ic, 250, 392, 166, 572)
    flume(ic, 330, 458, 270, 284, ())
    falls(ic, 424, 456, 286, 494, splash=0.9)

    # middle band: leeks and the bean trellis
    leeks(ic, blk, V1 + 0.055, V2 - 0.02, 0.02, U1 - 0.05, rows=4)
    ground(ic, blk, U1 + 0.05, 0.98, V1 + 0.055, V2 - 0.02, "#6e5236", "#4a3622")
    a, b = blk.P(U1 + 0.12, V2 - 0.05), blk.P(0.93, V2 - 0.05)
    trellis(ic, a, b, 178, frames=4, pods=12, cover=0.8)

    # front band: cotton, cabbages, the manure corner
    ground(ic, blk, 0.02, U1 - 0.045, V2 + 0.025, 0.98, "#6e5236", "#4a3622")
    cabbage_heads(ic, blk, V2 + 0.02, 0.985, U1 + 0.045, U2 + 0.03, r0=33, step=0.098)
    for u, v, w, h in ((0.075, 0.84, 118, 118), (0.18, 0.83, 122, 122), (0.275, 0.84, 108, 116),
                       (0.05, 0.985, 124, 124), (0.155, 0.99, 136, 130), (0.262, 0.985, 122, 124)):
        x, y = blk.P(u, v)
        cotton_bush(ic, x, y, h, w, density=1.15, boll_r=19)

    cx, cy = blk.P(0.795, 0.95)
    cake_stack(ic, cx - 4, cy, 126, 26, 4)
    jx, jy = blk.P(0.93, 0.985)
    jar(ic, jx - 4, jy + 2, 124, 146)

    for u in (U1 - 0.036, U1 + 0.036):
        bund(ic, [blk.P(u, v) for v in np.linspace(V1 + 0.05, 0.99, 6)], 10)
    for f in (blk.P(0.1, V2), blk.P(0.72, V2)):
        weeds(ic, f[0], f[1] + 4, 26, hang=False)
    xa, xb = blk.P(U1 - 0.026, 1)[0], blk.P(U1 + 0.026, 1)[0]
    bund(ic, [p for p in front if p[0] < xa], 14)
    bund(ic, [p for p in front if p[0] > xb], 14)
    falls(ic, xa + 4, xb - 4, blk.fy - 4, blk.fy + 50, splash=0.9)
    ic.shade(ic.poly_mask([(0, 0), (SIZE, 0), (SIZE, 420), (0, 640)]), (255, 240, 200), 0.06, blur=40)
    rim_darken(ic, alpha=0.24)
