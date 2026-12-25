"""Winter-Cropped Paddies (winter_cropped_paddies): drained paddies carrying milk vetch and young wheat.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script ../ProsperOrPerishConstructor/assets/icon_drawings/winter_cropped_paddies/draw.py \
    --out ../ProsperOrPerishConstructor/artifacts/icons/winter_cropped_paddies

Identity: later tier of paddy_water_control, the same land in winter. The water is let out through a timber
sluice in the front dike and the paddies between the grassy dikes carry a second crop: a big carpet of
purple milk vetch in front, young wheat on raised ridges with open drain furrows beside it, rice stubble
with two tall straw stacks at the back and one paddy still holding water. Purple and straw instead of the
water and machinery of paddy_water_control.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from field_water_kit import (  # noqa: E402
    SIZE, Block, bund, bund_u, composite, const, earth_face, flood, ground, layer, milk_vetch, rim_darken, sluice,
    straw_stack, stubble, tint, turf, wavy, weeds, winter_wheat,
)

SEED = 64
REFS = ("irrigation_systems", "polders", "terraces", "farming_village")


def draw(ic) -> None:
    R = ic.random
    ic.grade["gamma"] = 0.74
    ic.grade["mute"] = 0.9
    blk = Block(150, 878, 400, 34, 990, 742)
    front = [(x, y + R.uniform(-3, 3)) for x, y in (blk.P(u, 1.0) for u in np.linspace(0, 1, 28))]
    FACE = 134
    face = earth_face(ic, front, FACE)
    grass = ic.intersect(face, ic.poly_mask(list(front) + [(x, y + R.uniform(34, 66)) for x, y in front[::-1]]))
    turf(ic, grass, "#8a9a4a", "#5a6a2c")
    ground(ic, blk, 0, 1, 0, 1, "#7a6240", "#5a452c")

    mid = wavy(0.36, 0.014, 0.9, 0.4)
    VM, UB, UF = 0.36, 0.56, 0.60  # back / front dike, cross dikes of the two bands

    # back band: rice stubble on drained mud | the one paddy that still holds water
    stubble(ic, blk, 0.03, VM - 0.01, 0.01, UB, wet=True, step=0.052)
    wm = ic.poly_mask(blk.quad(UB, 0.99, 0.02, VM + 0.02, 16))
    flood(ic, wm, blk.by, blk.by + 150, glints=22)
    tint(ic, ic.mask("ellipse", (640, 392, 860, 452)), wm, (244, 252, 250), 0.35, 16)
    lay, d = layer()
    for _ in range(26):  # drowned stubble
        x, y = blk.P(R.uniform(UB + 0.05, 0.96), R.uniform(0.06, VM - 0.04))
        d.line([(x, y + 3), (x, y + 14)], fill=(40, 70, 70, 90), width=5)
        for _ in range(3):
            d.line([(x, y), (x + R.uniform(-7, 7), y - R.uniform(10, 18))], fill=(196, 160, 88, 255), width=4)
    composite(ic, lay)
    bund(ic, bund_u(blk, const(0.0)), 20)
    bund(ic, [blk.P(UB, v) for v in np.linspace(0, VM, 6)], 22)
    # straw stacks after the rice harvest
    for u, v, h, w in ((0.155, 0.16, 226, 150), (0.375, 0.27, 262, 172)):
        x, y = blk.P(u, v)
        straw_stack(ic, x, y, h, w)
    bund(ic, bund_u(blk, mid), 26)

    # front band: milk vetch in flower | young wheat on ridges
    milk_vetch(ic, blk, VM + 0.055, 0.965, 0.02, UF - 0.02, bloom=0.6, k=1.12)
    winter_wheat(ic, blk, VM + 0.05, 0.97, UF + 0.02, 0.98, beds=4)
    bund(ic, [blk.P(UF + 0.012 * np.sin(5 * v), v) for v in np.linspace(VM + 0.02, 1.0, 8)], 28)
    for u in (0.004, 0.996):
        bund(ic, [blk.P(u, v) for v in np.linspace(0.0, 1.0, 10)], 16)
    bund(ic, front, 28)

    # drain sluice in the front dike
    sluice(ic, 566, 742, 748, 862, rise=128)
    lay, d = layer()
    for _ in range(26):
        r = R.uniform(8, 15)
        sx, sy = R.uniform(610, 700), 866 + R.uniform(-4, 18)
        d.ellipse((sx - r * 1.7, sy - r * 0.55, sx + r * 1.7, sy + r * 0.6), fill=(238, 247, 247, 228))
    composite(ic, lay)
    for u, w in ((0.05, 44), (0.3, 36), (0.5, 40), (0.86, 40)):
        x, y = blk.P(u, 1.0)
        weeds(ic, x, y + 6, w)
    ic.shade(ic.poly_mask([(0, 0), (SIZE, 0), (SIZE, 400), (0, 620)]), (255, 240, 206), 0.06, blur=40)
    rim_darken(ic, alpha=0.26)
