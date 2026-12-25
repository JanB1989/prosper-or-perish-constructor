"""Double-Rice Paddies (double_rice_paddies): one terrace ripe and gold, the next just transplanted.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script ../ProsperOrPerishConstructor/assets/icon_drawings/double_rice_paddies/draw.py \
    --out ../ProsperOrPerishConstructor/artifacts/icons/double_rice_paddies

Identity: last tier of paddy_water_control. Three curved hill terraces: the upper one full of ripe golden
rice with tied sheaves on its bank, the two below flooded and planted with straight rows of fresh green
seedlings. A long dragon-backbone chain pump climbs from the lowest paddy up to its treadle stand, water
spilling from its head; bamboo stands on the hill top. Unlike paddy_water_control (canal, sluice, thatched
pump house) the terraces themselves are the picture, gold over green.
"""

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from field_water_kit import (  # noqa: E402
    SIZE, Curved, back_ears, bamboo_grove, bund, chain_pump, composite, earth_face, falls, flood, ground, layer, post, rice, rim_darken,
    seed_basket, stook, timber, treadle_wheel, turf, weeds, wheat,
)

SEED = 17
REFS = ("irrigation_systems", "polders", "terraces", "farming_village")


def terrace(ic, blk, face, cuts=(), dv=0.12, du=0.05, bank=22, wet=True):
    """One curved terrace: water or drained ground, bunds, rows of rice, grassy earth step below."""
    R = ic.random
    top = ic.poly_mask(blk.quad(0, 1, 0, 1, 30))
    front = [(x, y + R.uniform(-2, 2)) for x, y in (blk.P(u, 1.0) for u in np.linspace(0, 1, 30))]
    fm = earth_face(ic, front, face)
    turf(ic, ic.intersect(fm, ic.poly_mask(list(front) + [(x, y + R.uniform(0.35, 0.6) * face) for x, y in front[::-1]])),
         "#8a9a4a", "#5a6a2c")
    if wet:
        flood(ic, top, blk.by, blk.fy + blk.sag, glints=int((blk.fx1 - blk.fx0) / 26))
    else:
        ground(ic, blk, 0, 1, 0, 1, "#a07a3c", "#6a4a20")
        back_ears(ic, blk, 0.01, 0.99, 0.08, 50)
        wheat(ic, blk, 0.06, 0.95, 0.015, 0.985)
        ic.shade(ic.intersect(ic.poly_mask(blk.quad(0, 1, -0.4, 1.0, 20)), ic.alpha()), (255, 190, 60), 0.12)
    for u in cuts:
        bund(ic, [blk.P(u + 0.02 * math.sin(4 * v), v) for v in np.linspace(0.0, 1, 7)], bank * 0.7)
    edges = [0.0] + list(cuts) + [1.0]
    for a, b in zip(edges[:-1], edges[1:]) if wet else ():
        rice(ic, blk, lambda u, v, a=a, b=b: a + 0.025 < u < b - 0.025 and 0.1 < v < 0.95, "young", 0.0, 1.0, a, b,
             dv=dv, du=du, jitter=0.08, clip=top)
    for u in (0.004, 0.996):
        bund(ic, [blk.P(u, v) for v in np.linspace(0, 1, 6)], bank * 0.6)
    bund(ic, front, bank)
    return front


def treadle(ic, cx, cy, half, rail) -> None:
    """Head of the pump: chain wheel on a long axle with pedal pegs, two posts, a handrail to lean on."""
    for x in (cx - half, cx + half):
        ic.shade(ic.mask("ellipse", (x - 20, cy + 36, x + 44, cy + 58)), alpha=0.45, blur=6)
        post(ic, x, rail - 14, cy + 50, 25)
    timber(ic, (cx - half - 30, rail + 4), (cx + half + 30, rail - 2), 23, "#a07850", "#573b24")
    ic.rect((cx - half + 6, cy - 16, cx + half - 6, cy + 16), "#a87c52", "#4e3420", noise=0.2, edge=5)
    ic.line([(cx - half + 12, cy - 8), (cx + half - 12, cy - 8)], 5, (255, 232, 192, 110))
    for x, a in ((cx - half + 40, 0.35), (cx - half + 92, -0.3)):
        for b in (a, a + math.pi / 2):
            ex, ey = math.cos(b) * 40, math.sin(b) * 40
            timber(ic, (x - ex, cy - ey), (x + ex, cy + ey), 13, "#b48c62", "#6a4a2c")
        ic.ellipse((x - 13, cy - 13, x + 13, cy + 13), "#9a7048", "#3e2a18", noise=0.2, edge=3)


def draw(ic) -> None:
    R = ic.random
    ic.grade["mute"] = 0.9
    ic.grade["gamma"] = 0.74
    t3 = Curved(262, 806, 282, 206, 862, 404, k=0.84, sag=22, amp=5, freq=1.0, phase=0.6)
    t2 = Curved(196, 876, 470, 118, 940, 580, k=1.0, sag=26, amp=5, freq=1.0, phase=2.2)
    t1 = Curved(108, 950, 656, 28, 996, 806, k=1.18, sag=26, amp=4, freq=0.8, phase=0.2)

    bamboo_grove(ic, 716, 322, 318, 280, 8)
    f3 = terrace(ic, t3, 104, wet=False, bank=22)
    for u, h in ((0.12, 140), (0.30, 150)):
        x, y = t3.P(u, 1.0)
        stook(ic, x, y + 14, h, h * 0.76)
    terrace(ic, t2, 112, cuts=(0.36,), dv=0.22, du=0.046, bank=23)
    front = terrace(ic, t1, 66, cuts=(0.5,), dv=0.2, du=0.05, bank=26)
    for blk, u, face in ((t3, 0.60, 74), (t2, 0.2, 84)):
        x, y = blk.P(u, 1.0)
        falls(ic, x - 20, x + 20, y - 6, y + face - 6, splash=0.8)

    foot, head = (884, 806), (610, 520)
    treadle(ic, 548, 486, 140, 372)
    falls(ic, 556, 604, 520, 572, splash=1.0)
    chain_pump(ic, foot, head, k=0.92)
    treadle_wheel(ic, 632, 488, 74)
    lay, d = layer()
    for _ in range(18):
        r = R.uniform(7, 13)
        sx, sy = foot[0] + R.uniform(-60, 60), foot[1] + 14 + R.uniform(-8, 10)
        d.ellipse((sx - r * 1.7, sy - r * 0.55, sx + r * 1.7, sy + r * 0.6), fill=(238, 247, 247, 215))
    composite(ic, lay)
    seed_basket(ic, 76, 744, 196, 834)
    for x, y in (front[9], front[17], front[26]):
        weeds(ic, x, y + 6, 40)
    ic.shade(ic.poly_mask([(0, 0), (SIZE, 0), (SIZE, 400), (0, 620)]), (255, 240, 206), 0.06, blur=40)
    rim_darken(ic, alpha=0.24)
