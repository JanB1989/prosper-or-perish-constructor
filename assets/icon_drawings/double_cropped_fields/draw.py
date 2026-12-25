"""Double-Cropped Fields (double_cropped_fields): one strip reaped, the next already green, the third ploughed in.

Build (from eu5-building-pipeline):
  EU5_VANILLA_DIR=~/.cache/eu5-vanilla/game uv run eu5-building icon build \
    --script ../ProsperOrPerishConstructor/assets/icon_drawings/double_cropped_fields/draw.py \
    --out ../ProsperOrPerishConstructor/artifacts/icons/double_cropped_fields

Identity: later tier of irrigated_fields. The same levelled, channelled land from the raised camera, but in
two long strips on either side of a feeder channel: on the left the golden harvest (standing corn at the
back, pale stubble with big sheaves in front, a cart heaped with sheaves on the headland), on the right the
next crop standing thick and green, its front part being turned under by a wooden plough. A timber headgate
feeds the channel. Unlike irrigated_fields there is no shaduf; the picture is gold against green.
"""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from field_water_kit import (  # noqa: E402
    SIZE, Block, back_ears, bund, canal, composite, earth_face, falls, ground, harvest_cart, layer, lush, planks, plough,
    rim_darken, stook, stubble, timber, turned_in, weeds, wheat,
)

SEED = 23
REFS = ("irrigation_systems", "polders", "terraces", "farming_village")


def headgate(ic, x0, x1, y, h) -> None:
    """Timber gate at the head of the feeder channel, board half raised, water running under it."""
    ic.shade(ic.mask("rectangle", (x0 - 10, y - 20, x1 + 50, y + 16)), alpha=0.35, blur=8)
    gate = [(x0 + 6, y - h * 0.82), (x1 - 6, y - h * 0.82), (x1 - 6, y - h * 0.24), (x0 + 6, y - h * 0.24)]
    planks(ic, gate, "#aa7e4a", "#5a3e26", board=20)
    ic.outline(gate, 4, (40, 26, 16, 200))
    falls(ic, x0 + 10, x1 - 10, y - h * 0.24, y + 6, splash=0.6)
    for x in (x0, x1):
        timber(ic, (x, y + 8), (x, y - h), 24, "#8a6644", "#4e3624")
    timber(ic, (x0 - 24, y - h + 4), (x1 + 24, y - h), 22, "#a07850", "#573b24")


def draw(ic) -> None:
    R = ic.random
    ic.grade["gamma"] = 0.74
    ic.grade["mute"] = 0.86
    blk = Block(168, 866, 430, 36, 988, 812)
    front = [(x, y + R.uniform(-2, 2)) for x, y in (blk.P(u, 1.0) for u in np.linspace(0, 1, 26))]
    earth_face(ic, front, 68)
    ground(ic, blk, 0, 1, 0, 1, "#96794e", "#6e5436")

    L1, C0, C1, R0 = 0.465, 0.487, 0.558, 0.58
    CUT, TURN = 0.33, 0.54

    # the cart waits on the headland behind the standing corn
    harvest_cart(ic, 322, 450, 0.88)
    canal(ic, blk, C0, C1, 0.0, 1.0, 24)
    stubble(ic, blk, CUT, 0.975, 0.02, L1, step=0.06)
    back_ears(ic, blk, 0.02, L1, 0.06, 58)
    wheat(ic, blk, 0.05, CUT, 0.02, L1)
    lush(ic, blk, 0.05, TURN - 0.02, R0, 0.98, rows=7, h=66)
    turned_in(ic, blk, TURN + 0.015, 0.975, R0, 0.98, rows=5)

    # banks along the channel and between the two halves of the right strip
    for u in (C0 - 0.01, C1 + 0.01):
        bund(ic, [blk.P(u, v) for v in np.linspace(0.02, 0.99, 8)], 15)
    headgate(ic, blk.P(C0, 0)[0] - 8, blk.P(C1, 0)[0] + 8, blk.P(0, 0.03)[1], 118)

    # sheaves standing in the stubble
    for u, v, h in ((0.10, 0.62, 156), (0.35, 0.66, 164), (0.225, 0.99, 218)):
        x, y = blk.P(u, v)
        ic.shade(ic.mask("ellipse", (x - h * 0.42, y - 30, x + h * 0.66, y + 18)), (24, 14, 4), 0.5, blur=12)
        stook(ic, x, y - 6, h, h * 0.74)
        ic.shade(ic.mask("ellipse", (x - h * 0.34, y - h * 0.98, x + h * 0.06, y - h * 0.1)), (255, 222, 120), 0.42, blur=14)

    # plough at work in the green manure
    px, py = blk.P(0.715, 0.945)
    plough(ic, px, py, 0.8, angle=2)

    bund(ic, [p for p in front if p[0] < blk.P(C0, 1)[0]], 18)
    bund(ic, [p for p in front if p[0] > blk.P(C1, 1)[0]], 18)
    x0, x1 = blk.P(C0, 1)[0], blk.P(C1, 1)[0]
    falls(ic, x0 + 4, x1 - 4, blk.fy - 4, blk.fy + 56, splash=1.0)
    for u, w in ((0.03, 34), (0.66, 30), (0.95, 40)):
        x, y = blk.P(u, 1.0)
        weeds(ic, x, y + 4, w)
    lay, d = layer()
    for _ in range(26):  # straws dropped on the front bank
        x, y = blk.P(R.uniform(0.04, 0.44), R.uniform(0.985, 1.01))
        d.line([(x, y), (x + R.uniform(-22, 22), y + R.uniform(-5, 7))], fill=(230, 194, 112, 230), width=4)
    composite(ic, lay)
    ic.shade(ic.poly_mask([(0, 0), (SIZE, 0), (SIZE, 420), (0, 640)]), (255, 240, 200), 0.06, blur=40)
    rim_darken(ic, alpha=0.26)
