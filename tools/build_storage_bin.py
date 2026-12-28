r"""Build the RGC skip hoist hopper (bigdig_storage_bin): dump in the block bay, park a truck under the hopper to load it.

  bay          concrete block walls on a thin steel floor; the step script sells what lies in it
  skip         drawn only: runs up the rails, tips over the rim and comes down while the bay is being emptied
  hopper       nothing is stored; a truck's load is bought back and poured out of the middle gate (crusher_rocks.belt)
  lane         along z between the feet, open at both ends
  plates       three on the ground at the right: a player standing on one works it (material, load size, auto load)

It is an item with [hooks], so the game lists it as an attachment and not a vehicle: no seat, engine, panel, belt or [tune].
Its hooks are up in the head frame, where no bracket reaches. One body, dragged by the eyes on its feet. Our own model,
its look after a picture Oreo sent. The item frame: +x left, +y up, +z forward, the origin on the ground under the gate.
Run:  python tools\\build_storage_bin.py [output folder, whose last part must be bigdig_storage_bin] [--preview[=0..1.2]]
"""
import math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_storage_bin_v1 as v1
from build_storage_bin_v1 import (Part, write_glb, add, sub, mul, norm, cross, box_shape, rot_shape, hexa, beam,
                                  KIT, ROOT, P, DARK, STEEL, BLACK)

ID = "bigdig_storage_bin"
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
PRE = [a for a in sys.argv if a.startswith("--preview")]
PREVIEW = bool(PRE)
SKIP_AT = float(PRE[0].split("=")[1]) if PRE and "=" in PRE[0] else 0.45
OUT = os.path.abspath(ARGS[0]) if ARGS else os.path.join(ROOT, "mods_bin11", ID)
VERSION = 11
NAME = "RGC Skip Hoist Hopper"
COLOR, TRIM = [0.62, 0.05, 0.06], [0.15, 0.155, 0.17]
RED = tuple(COLOR) if PREVIEW else (1.0, 1.0, 1.0)          # the game tints "paint" with COLOR
YEL, WHITE, GREY = (0.90, 0.72, 0.06), (0.85, 0.86, 0.86), (0.50, 0.51, 0.53)
SIGN_RED = (0.85, 0.10, 0.09)
D = "dark"                                                  # the untinted material: its own vertex colours
B = "baked"                                                # v9: true colours in the shade too, and the slot self-lit parts glow in

FX0, FX1, FZ, CZ = 3.60, 4.10, 3.10, 2.20                   # the feet, the columns' z
GATE_Y = 5.20
HX, HZ, HY0, HY1 = 3.90, 2.35, 6.90, 10.40                  # the hopper's box
# the rails: up from (RX, RY), leaning in; U the way up, N out of them toward the bay
RX, RY = 6.00, 0.95
U = norm((-1.90, 9.45, 0.0))
N = (U[1], -U[0], 0.0)
RAIL_L, RAIL_Z, TRAVEL, PIVOT, TIP = 11.70, 0.98, 10.0, 1.30, 105.0
SHEAVE, SHEAVE_R = (2.98, 13.95, 0.0), 0.90
# the bay
WX0, WX1, BX1, BZ, WT, WH, FLOOR = 6.95, 7.40, 11.00, 3.00, 0.45, 1.50, 0.08
BH = 3.00                                                   # v8: the back wall, twice as high as the sides
OPEN_Z, OPEN_Y = 0.90, 0.75
PX0 = 4.45                                                  # the pocket behind the wall
PADS = [("MATERIAL", 1.75), ("LOAD SIZE", 0.0), ("AUTO LOAD", -1.75)]      # the plates, their z
PAD_X, PAD_H = -5.00, 0.50
EYES = [(s * 3.85, 0.30, e * 3.16) for s in (1, -1) for e in (1, -1)]
MASS = 15000


def rail(s, n=0.0, z=0.0):
    return add((RX, RY, z), add(mul(U, s), mul(N, n)))


def ink_rects(text, font, px, grow=0):
    """text's ink as (u0, v0, u1, v1), its capitals 1 high, centred; grow thickens it by so many of px pixels."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    f = ImageFont.truetype(os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", font), int(px * 1.45))
    im = Image.new("L", (int(px * len(text) * 1.6) + 80, px * 3), 0)
    ImageDraw.Draw(im).text((40, px // 2), text, font=f, fill=255)
    a = np.asarray(im) > 127
    ys, xs = np.nonzero(a)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    if grow:
        a = np.asarray(Image.fromarray((a * 255).astype("uint8")).filter(ImageFilter.MaxFilter(2 * grow + 1))) > 127
    h, cx, cy = y1 - y0, (x0 + x1) / 2, (y0 + y1) / 2
    live, out = {}, []
    for y in range(a.shape[0] + 1):
        runs = set()
        if y < a.shape[0] and a[y].any():
            e = np.flatnonzero(np.diff(np.concatenate(([0], a[y].astype(int), [0]))))
            runs = set(zip(e[::2].tolist(), e[1::2].tolist()))
        for r in [r for r in live if r not in runs]:
            out.append(((r[0] - cx) / h, (cy - y) / h, (r[1] - cx) / h, (cy - live.pop(r)) / h))
        for r in runs:
            live.setdefault(r, y)
    return out


def sign(part, text, c, right, h, col, font, px=56, grow=0, squeeze=1.0):
    """Flat lettering standing on a face: c its middle, right the reader's right, up +y."""
    n = cross(right, (0, 1, 0))
    for u0, v0, u1, v1 in ink_rects(text, font, px, grow):
        q = [add(c, add(mul(right, u * h * squeeze), (0, v * h, 0))) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        part.quad(B, col, *q, n)


def stripes(part, lo, hi, axis, n):
    """A box cut in yellow and black lengths along one axis."""
    for i in range(n):
        a, b = list(lo), list(hi)
        a[axis] = lo[axis] + (hi[axis] - lo[axis]) * i / n
        b[axis] = lo[axis] + (hi[axis] - lo[axis]) * (i + 1) / n
        part.span(B, BLACK if i % 2 else YEL, tuple(a), tuple(b))


def cone(f, dk, xc, hw, y1, g, y0):
    """An open hopper bottom from the box's floor down to a gate g half wide."""
    t = [(xc - hw, y1, -HZ), (xc + hw, y1, -HZ), (xc + hw, y1, HZ), (xc - hw, y1, HZ)]
    b = [(xc - g, y0, -g), (xc + g, y0, -g), (xc + g, y0, g), (xc - g, y0, g)]
    for i in range(4):
        j = (i + 1) % 4
        q = [b[i], b[j], t[j], t[i]]
        n = norm(cross(sub(q[1], q[0]), sub(q[3], q[0])))
        m = mul(add(q[0], q[2]), 0.5)
        if n[0] * (m[0] - xc) + n[2] * m[2] < 0:
            q, n = q[::-1], mul(n, -1)
        f.quad(P, RED, *q, n)
        f.quad(P, RED, *q[::-1], mul(n, -1))
        beam(dk, P, RED, b[i], t[i], 0.08, 0.08)
        for k in (1 / 3, 2 / 3):
            beam(dk, P, RED, add(b[i], mul(sub(b[j], b[i]), k)), add(t[i], mul(sub(t[j], t[i]), k)), 0.06, 0.08)


def hopper(f, sg, dk):
    for s in (1, -1):                                       # the four walls, open on top
        f.span(P, RED, (-HX, HY0, s * HZ), (HX, HY1, s * (HZ - 0.06)))
        f.span(P, RED, (s * HX, HY0, -HZ), (s * (HX - 0.06), HY1, HZ))
        for y, w in ((HY0, 0.14), (HY1 - 0.08, 0.14)):      # rims
            f.span(D, DARK, (-HX - 0.10, y - w, s * HZ), (HX + 0.10, y + 0.08, s * (HZ + 0.14)))
            f.span(D, DARK, (s * HX, y - w, -HZ - 0.10), (s * (HX + 0.14), y + 0.08, HZ + 0.10))
        for y in (7.70, 9.72):                              # the belts either side of the sign, edged yellow
            f.span(P, RED, (-HX, y - 0.07, s * HZ), (HX, y + 0.07, s * (HZ + 0.12)))
            f.span(B, YEL, (-HX, y + (0.07 if y < 8 else -0.10), s * HZ), (HX, y + (0.10 if y < 8 else -0.07), s * (HZ + 0.13)))
            f.span(D, DARK, (s * HX, y - 0.08, -HZ), (s * (HX + 0.12), y + 0.08, HZ))
        for i in range(14):                                 # ribs
            x = -HX + 0.05 + i * (2 * HX - 0.10) / 13
            for a, b in ((HY0 + 0.08, 7.63), (9.79, HY1 - 0.20)):
                dk.span(P, RED, (x - 0.04, a, s * HZ), (x + 0.04, b, s * (HZ + 0.10)))
        for i in range(6):
            z = -HZ + 0.05 + i * (2 * HZ - 0.10) / 5
            dk.span(P, RED, (s * HX, HY0 + 0.08, z - 0.05), (s * (HX + 0.10), HY1 - 0.20, z + 0.05))
        f.span(D, BLACK, (-HX + 0.10, 7.80, s * HZ), (HX - 0.10, 9.62, s * (HZ + 0.05)))
        face, right = s * (HZ + 0.055), (s, 0, 0)
        sign(sg, "RGC", (0, 8.92, face), right, 0.98, YEL, "ROCKEB.TTF", 64, 4)
        sign(sg, "RGC", (0, 8.92, face + s * 0.008), right, 0.98, SIGN_RED, "ROCKEB.TTF", 64)
        sign(sg, "REALISTIC GAMING CREW", (0, 8.07, face), right, 0.34, YEL, "impact.ttf", 40, 0, 1.12)
    cone(f, dk, 0.0, HX / 3, HY0, 0.55, GATE_Y + 0.25)
    for s in (1, -1):
        cone(f, dk, s * HX * 2 / 3, HX / 3, HY0, 0.35, 5.98)
        # the outer cones' conveyor to the middle gate, and its motor
        f.span(D, DARK, (s * 0.72, 5.62, -0.32), (s * 3.10, 5.98, 0.32))
        f.span(D, (0.12, 0.32, 0.62), (s * 3.10, 5.66, -0.18), (s * 3.45, 5.94, 0.18))
    for s in (1, -1):                                       # the gate's frame and rams
        f.span(D, DARK, (s * 0.45, GATE_Y - 0.02, -1.45), (s * 0.65, GATE_Y + 0.44, 1.45))     # v9: a long outlet, along the bed
        f.span(D, DARK, (-0.45, GATE_Y - 0.02, s * 1.27), (0.45, GATE_Y + 0.44, s * 1.45))
        f.cyl("steel", STEEL, (s * 0.35, GATE_Y + 0.14, 1.45), (s * 0.35, GATE_Y + 0.14, 1.85), 0.07, seg=12)
    f.span(D, DARK, (-0.64, GATE_Y + 0.40, -1.44), (0.64, GATE_Y + 0.46, 1.44))


def portal(f, dk):
    for s in (1, -1):
        f.span(D, DARK, (s * FX0, 0, -FZ), (s * FX1, 0.16, FZ))
        f.span(P, RED, (s * (FX1 - 0.02), 0.02, -FZ), (s * (FX1 + 0.04), 0.20, FZ))
        for z in (-CZ, 0.0, CZ):
            f.span(D, DARK, (s * 3.64, 0.16, z - 0.15), (s * 3.94, HY0 - 0.10, z + 0.15))
            stripes(f, (min(s * 3.62, s * 3.96), 0.30, z - 0.17), (max(s * 3.62, s * 3.96), 1.55, z + 0.17), 1, 6)
        for z in (-CZ, CZ):
            beam(f, D, DARK, (s * 3.70, 4.40, z), (s * 2.75, 5.55, z), 0.14, 0.16)
        for z0, z1 in ((-CZ, 0.0), (0.0, CZ)):
            for a, b in ((1.95, 4.1), (4.1, 6.6)):
                beam(dk, D, DARK, (s * 3.79, a, z0), (s * 3.79, b, z1), 0.06, 0.08)
                beam(dk, D, DARK, (s * 3.79, a, z1), (s * 3.79, b, z0), 0.06, 0.08)
            f.span(D, DARK, (s * 3.73, 4.05, z0), (s * 3.85, 4.17, z1))
        f.span(D, DARK, (s * 3.62, 5.50, -CZ), (s * 3.96, 5.80, CZ))
    for z in (-CZ, CZ):
        f.span(D, DARK, (-3.62, 5.50, z - 0.15), (3.62, 5.80, z + 0.15))
        o = 0.16 if z > 0 else -0.16                        # height stripes over the lane's mouths
        stripes(f, (-2.8, 5.52, min(z, z + o)), (2.8, 5.72, max(z, z + o)), 0, 14)


def rails_and_head(f, dk):
    for s in (1, -1):
        z = s * RAIL_Z
        beam(f, D, GREY, rail(-0.4, 0, z), rail(RAIL_L, 0, z), 0.10, 0.18)
        beam(f, D, DARK, rail(-0.4, -0.13, z), rail(RAIL_L, -0.13, z), 0.18, 0.08)
        # stays to the ground and to the hopper
        f.span(D, DARK, (rail(0)[0] - 0.12, 0.05, z - 0.08), (rail(0)[0] + 0.12, RY, z + 0.08))
        beam(f, D, DARK, (4.60, 0.10, z), rail(4.0, -0.15, z), 0.09, 0.09)
        for q in (3.0, 5.2):
            p = rail(q, -0.1, z)
            f.span(D, DARK, (3.90, p[1] - 0.05, z - 0.05), (p[0], p[1] + 0.05, z + 0.05))
        f.span(D, DARK, (HX, 9.0, z - 0.06), (rail(8.2)[0], 9.12, z + 0.06))
        # the handrail beside them
        zz = s * 1.42
        for n in (0.35, 0.90):
            beam(dk, D, YEL, rail(1.2, n, zz), rail(10.4, n, zz), 0.045, 0.045)
        for i in range(7):
            q = 1.2 + i * 9.2 / 6
            beam(dk, D, YEL, rail(q, -0.10, z), rail(q, 0.35, zz), 0.04, 0.04)
            beam(dk, D, YEL, rail(q, 0.35, zz), rail(q, 0.90, zz), 0.04, 0.04)
    for i in range(15):
        q = 0.2 + i * 0.81
        beam(f, D, DARK, rail(q, -0.16, -RAIL_Z), rail(q, -0.16, RAIL_Z), 0.09, 0.06)
    # the rope: up the rails and over the sheave
    beam(dk, "steel", (0.30, 0.30, 0.31), rail(0.3, -0.06), (SHEAVE[0] + SHEAVE_R * 0.93, SHEAVE[1], 0), 0.035, 0.035)
    # the head frame
    for s in (1, -1):
        for x0, x1 in ((1.30, 2.70), (3.66, 3.26)):
            beam(f, P, RED, (x0, HY1, s * 1.45), (x1, SHEAVE[1], s * 0.42), 0.20, 0.22)
        a, b = add((1.30, HY1, s * 1.45), mul(sub((2.70, SHEAVE[1], s * 0.42), (1.30, HY1, s * 1.45)), 0.45)), \
            add((3.66, HY1, s * 1.45), mul(sub((3.26, SHEAVE[1], s * 0.42), (3.66, HY1, s * 1.45)), 0.45))
        beam(f, P, RED, a, b, 0.12, 0.14)
        f.span(D, DARK, (2.55, SHEAVE[1] - 0.18, s * 0.26), (3.41, SHEAVE[1] + 0.20, s * 0.58))     # bearings
        f.span(D, DARK, (1.20, HY1 - 0.02, s * 1.33), (3.80, HY1 + 0.12, s * 1.57))
        for x0, x1 in ((2.60, 1.95), (3.36, 4.05)):
            beam(dk, D, DARK, (x0, SHEAVE[1] + 0.15, s * 0.42), (x1, 15.15, s * 0.95), 0.07, 0.07)
    for x in (1.30, 3.66):
        f.span(D, DARK, (x - 0.10, HY1 - 0.02, -HZ), (x + 0.10, HY1 + 0.10, HZ))
    dk.span(D, DARK, (1.70, 15.15, -1.15), (4.30, 15.25, 1.15))
    dk.span(P, RED, (1.66, 15.25, -1.19), (4.34, 15.31, 1.19))
    dk.cyl(B, YEL, (3.0, 15.31, 0), (3.0, 15.46, 0), 0.10, seg=12)
    f.cyl("steel", STEEL, (SHEAVE[0], SHEAVE[1], -0.55), (SHEAVE[0], SHEAVE[1], 0.55), 0.07, seg=12)
    # the sheave: a yellow rim, red spokes
    w = Part("sheave", SHEAVE, f)
    M = 28
    at = lambda i, r: (SHEAVE[0] + r * math.cos(2 * math.pi * i / M), SHEAVE[1] + r * math.sin(2 * math.pi * i / M), 0)
    for i in range(M):
        for z in (-0.07, 0.07):
            beam(w, D, YEL, add(at(i, SHEAVE_R), (0, 0, z)), add(at(i + 1, SHEAVE_R), (0, 0, z)), 0.06, 0.14)
        beam(w, D, YEL, at(i, SHEAVE_R - 0.05), at(i + 1, SHEAVE_R - 0.05), 0.10, 0.08)
    for i in range(0, M, 4):
        beam(w, D, SIGN_RED, at(i, 0.10), at(i, SHEAVE_R - 0.06), 0.07, 0.09)
    w.cyl(D, DARK, (SHEAVE[0], SHEAVE[1], -0.16), (SHEAVE[0], SHEAVE[1], 0.16), 0.16, seg=14)
    # the winch beside the rails' foot
    f.span(D, DARK, (4.45, 0.02, 1.25), (6.75, 0.16, 2.75))
    for z in (1.40, 2.40):
        f.span(D, DARK, (5.20, 0.16, z - 0.05), (5.80, 0.62, z + 0.05))
    f.span(D, (0.12, 0.32, 0.62), (6.00, 0.16, 1.70), (6.60, 0.70, 2.30))
    dr = Part("drum", (5.50, 0.68, 1.90), f)
    dr.cyl("steel", STEEL, (5.50, 0.68, 1.46), (5.50, 0.68, 2.34), 0.26, seg=18)
    for z in (1.46, 2.28):
        dr.cyl(B, YEL, (5.50, 0.68, z), (5.50, 0.68, z + 0.06), 0.44, seg=22)
        for a in (0, 90):
            c, q = math.cos(math.radians(a)), math.sin(math.radians(a))
            zf = z - 0.01 if z < 2 else z + 0.07
            beam(dr, D, BLACK, (5.50 - 0.38 * c, 0.68 - 0.38 * q, zf), (5.50 + 0.38 * c, 0.68 + 0.38 * q, zf), 0.02, 0.05)


def skip(f):
    """The bucket, drawn half way up (a part slides at most 10 m an axis), hung from its tipping pin."""
    base = add(rail(PIVOT + TRAVEL / 2, 0.10), (0, 0, 0))
    at = add(base, mul(U, (min(SKIP_AT, 1.0) - 0.5) * TRAVEL)) if PREVIEW else base
    k = Part("skip", at, f)
    t = math.radians(TIP * max(0.0, SKIP_AT - 1) / 0.2) if PREVIEW else 0.0
    turn = lambda v: (v[0] * math.cos(t) - v[1] * math.sin(t), v[0] * math.sin(t) + v[1] * math.cos(t), 0.0)
    u, n = turn(U), turn(N)
    pt = lambda a, b, z: add(at, add(add(mul(u, a), mul(n, b)), (0, 0, z)))
    box = lambda mat, col, a0, a1, b0, b1, z0, z1: k.box(mat, col, pt((a0 + a1) / 2, (b0 + b1) / 2, (z0 + z1) / 2),
                                                        ((b1 - b0) / 2, (a1 - a0) / 2, (z1 - z0) / 2), (n, u, (0, 0, 1)))
    lo, hi, W, DP = -1.25, 0.15, 0.80, 0.82
    box(P, RED, lo, hi, 0.0, 0.05, -W, W)                   # back
    box(P, RED, lo, hi - 0.30, DP - 0.05, DP, -W, W)        # front, lower
    box(P, RED, lo, lo + 0.05, 0.0, DP, -W, W)              # floor
    for s in (1, -1):
        z0, z1 = sorted((s * W, s * (W - 0.05)))
        box(P, RED, lo, hi - 0.30, 0.0, DP, z0, z1)
        hexa(k, P, RED, [pt(hi - 0.30, 0, z0), pt(hi - 0.30, DP, z0), pt(hi - 0.27, DP, z0), pt(hi, 0, z0)],
             [pt(hi - 0.30, 0, z1), pt(hi - 0.30, DP, z1), pt(hi - 0.27, DP, z1), pt(hi, 0, z1)])
        zs = sorted((s * (W - 0.24), s * (W - 0.12)))
        box(B, YEL, lo - 0.02, hi - 0.28, DP, DP + 0.03, *zs)
        for a in (lo + 0.15, 0.0):                          # wheels on the rails
            c0, c1 = pt(a, 0.08, s * W), pt(a, 0.08, s * (RAIL_Z + 0.06))
            k.cyl("steel", STEEL, c0, c1, 0.05, seg=10)
            k.cyl(D, GREY, pt(a, 0.11, s * (RAIL_Z - 0.05)), pt(a, 0.11, s * (RAIL_Z + 0.05)), 0.11, seg=14)
        beam(k, D, GREY, pt(0.0, 0.40, s * (W + 0.03)), pt(0.62, 0.25, 0), 0.05, 0.05)              # bail
    for a in (lo + 0.38, lo + 0.80):
        box(P, RED, a - 0.04, a + 0.04, DP, DP + 0.05, -W, W)
    box(D, DARK, hi - 0.33, hi - 0.27, DP - 0.06, DP + 0.04, -W, W)


def deck(f, dk):
    y, w = HY1 + 0.02, 0.85
    X, Z = HX + w, HZ + w
    G = 1.50                                                # the gap where the skip comes over
    for s in (1, -1):
        f.span(D, GREY, (-X, y - 0.06, s * HZ), (X, y, s * Z))
        dk.span(B, YEL, (-X, y - 0.10, s * Z), (X, y + 0.12, s * (Z + 0.03)))
    f.span(D, GREY, (-X, y - 0.06, -HZ), (-HX, y, HZ))
    dk.span(B, YEL, (-X - 0.03, y - 0.10, -Z), (-X, y + 0.12, Z))
    for s in (1, -1):
        f.span(D, GREY, (HX, y - 0.06, s * G), (X, y, s * HZ))
        dk.span(B, YEL, (X, y - 0.10, s * G), (X + 0.03, y + 0.12, s * Z))
        for i in range(5):                                  # brackets under it
            x = -HX + 0.2 + i * (2 * HX - 0.4) / 4
            beam(f, D, DARK, (x, HY1 - 0.75, s * HZ), (x, y - 0.06, s * (Z - 0.1)), 0.06, 0.06)
    for z in (-1.6, 0, 1.6):
        beam(f, D, DARK, (-HX, HY1 - 0.75, z), (-X + 0.1, y - 0.06, z), 0.06, 0.06)

    def fence(a, b, n):
        for h in (0.55, 1.10):
            beam(dk, D, YEL, add(a, (0, h, 0)), add(b, (0, h, 0)), 0.045, 0.045)
        for i in range(n + 1):
            p = add(a, mul(sub(b, a), i / n))
            beam(dk, D, YEL, p, add(p, (0, 1.10, 0)), 0.045, 0.045)
    for s in (1, -1):
        fence((-X, y, s * Z), (X, y, s * Z), 7)
        fence((X, y, s * G), (X, y, s * Z), 2)
        for x in (-X, X):                                   # work lights
            dk.span(D, DARK, (x - 0.03, y, s * Z - 0.03), (x + 0.03, y + 1.95, s * Z + 0.03))
            dk.span(D, DARK, (x - 0.20, y + 1.90, s * Z - 0.12), (x + 0.20, y + 2.15, s * Z + 0.12))
            dk.span(D, WHITE, (x - 0.17, y + 1.93, s * (Z + 0.12)), (x + 0.17, y + 2.12, s * (Z + 0.135)))
    fence((-X, y, -Z), (-X, y, Z), 4)


def bay(f, gl, dk):
    f.span("steel", (0.42, 0.43, 0.45), (WX1 - 0.05, 0.02, -BZ), (BX1 - 0.25, FLOOR, BZ))
    hexa(f, "steel", (0.42, 0.43, 0.45), [(BX1 - 0.25, FLOOR, -BZ), (BX1 - 0.25, FLOOR, BZ), (BX1 + 0.10, 0.025, BZ), (BX1 + 0.10, 0.025, -BZ)],
         [(BX1 - 0.25, 0.0, -BZ), (BX1 - 0.25, 0.0, BZ), (BX1 + 0.10, 0.0, BZ), (BX1 + 0.10, 0.0, -BZ)])
    shade = [0.66, 0.70, 0.63, 0.72, 0.68]
    k = 0

    def block(lo, hi, p=None):
        nonlocal k
        c = shade[k % 5]
        k += 1
        (p or f).span(D, (c, c * 0.965, c * 0.90), lo, hi)
    g = 0.012
    dark = (0.30, 0.29, 0.28)                               # the joints
    for s in (1, -1):
        z0, z1 = sorted((s * BZ, s * (BZ + WT)))
        f.span(D, dark, (WX0 + 0.02, 0.02, z0 + 0.02), (BX1 - 0.02, WH, z1 - 0.02))
        for row, cuts in ((0, (WX0, 8.30, 9.65, BX1)), (1, (WX0, 7.65, 9.00, 10.35, BX1))):
            for a, b in zip(cuts, cuts[1:]):
                block((a + g, 0.02 + row * 0.75 + g, z0), (b - g, 0.75 + row * 0.75 - g, z1))
        stripes(f, (WX1, WH, z0 - 0.02), (BX1 + 0.02, WH + 0.13, z1 + 0.02), 0, 16)
        stripes(f, (BX1, 0.02, z0 - 0.01), (BX1 + 0.03, WH, z1 + 0.01), 1, 8)
        f.span(D, dark, (WX0 + 0.02, 0.02, s * OPEN_Z), (WX1 - 0.02, WH, s * BZ))
        a, b = sorted((s * OPEN_Z, s * BZ))
        block((WX0, 0.02 + g, a), (WX1, 0.75 - g, (a + b) / 2 - g))
        block((WX0, 0.02 + g, (a + b) / 2 + g), (WX1, 0.75 - g, b))
        a, b = sorted((s * 1.0, s * BZ))
        block((WX0, 0.75 + g, a + g), (WX1, WH - g, b - g))
    f.span(D, dark, (WX0 + 0.02, OPEN_Y, -OPEN_Z), (WX1 - 0.02, WH, OPEN_Z))
    block((WX0, 0.75 + g, -1.0 + g), (WX1, WH - g, 1.0 - g))
    W = BZ + WT                                             # v8: two more courses on the back wall, corner to corner
    dk.span(D, dark, (WX0 + 0.02, WH, -W + 0.02), (WX1 - 0.02, BH, W - 0.02))
    for row, cuts in ((0, (-W, -2.10, -0.70, 0.70, 2.10, W)), (1, (-W, -2.80, -1.40, 0.0, 1.40, 2.80, W))):
        for a, b in zip(cuts, cuts[1:]):
            block((WX0, WH + row * 0.75 + g, a + g), (WX1, WH + (row + 1) * 0.75 - g, b - g), dk)
    stripes(dk, (WX0 - 0.02, BH, -W - 0.02), (WX1 + 0.02, BH + 0.13, W + 0.02), 2, 22)
    for i in range(11):                                     # the grate
        z = -OPEN_Z + 0.06 + i * (2 * OPEN_Z - 0.12) / 10
        f.span("steel", STEEL, (WX1 - 0.10, 0.08, z - 0.025), (WX1 - 0.04, OPEN_Y, z + 0.025))
    dk.span(D, BLACK, (WX1, 1.83, -1.55), (WX1 + 0.03, 2.45, 1.55))
    for y in (1.83, 2.42):
        dk.span(B, YEL, (WX1, y, -1.55), (WX1 + 0.035, y + 0.03, 1.55))
    sign(gl, "DUMP HERE", (WX1 + 0.036, 2.14, 0), (0, 0, -1), 0.36, YEL, "impact.ttf", 40, 0, 1.15)
    # the pocket behind the grate, with its belt inside
    for s in (1, -1):
        f.span(D, DARK, (PX0, 0.03, s * OPEN_Z), (WX0, 0.92, s * (OPEN_Z + 0.06)))
        f.span(D, DARK, (FX1, 0.02, s * 1.02), (WX0, 0.18, s * 1.20))
        f.span(D, DARK, (FX1, 0.02, s * 2.85), (WX0, 0.18, s * 3.05))
    f.span(D, DARK, (PX0, 0.88, -OPEN_Z), (WX0 - 0.05, 0.92, OPEN_Z))
    f.span(D, DARK, (PX0, 0.03, -OPEN_Z), (PX0 + 0.05, 0.92, OPEN_Z))
    f.span(D, DARK, (PX0, 0.03, -OPEN_Z), (WX0, 0.06, OPEN_Z))


def plates(f, dk, gl):
    """The three plates to stand on, each with its board, and the drag eyes."""
    for z in (-2.45, -0.875, 0.875, 2.45):
        f.span(D, DARK, (-4.22, 0.05, z - 0.05), (-4.12, 2.16, z + 0.05))
    for s in (1, -1):
        f.span(D, DARK, (-4.12, 1.70, s * 2.20 - 0.05), (-3.90, 1.80, s * 2.20 + 0.05))
    for text, z in PADS:
        h = PAD_H
        f.span("steel", (0.42, 0.43, 0.45), (PAD_X - h, 0.0, z - h), (PAD_X + h, 0.05, z + h))
        f.span(D, DARK, (PAD_X + h, 0.0, z - 0.10), (-4.10, 0.04, z + 0.10))
        f.span(B, YEL, (PAD_X - h + 0.02, 0.045, z - h + 0.02), (PAD_X + h - 0.02, 0.056, z + h - 0.02))
        f.span("steel", (0.42, 0.43, 0.45), (PAD_X - h + 0.10, 0.05, z - h + 0.10), (PAD_X + h - 0.10, 0.064, z + h - 0.10))
        f.span(D, BLACK, (-4.26, 1.33, z - 0.76), (-4.22, 2.13, z + 0.76))
        for y in (1.33, 2.10):
            f.span(B, YEL, (-4.265, y, z - 0.76), (-4.22, y + 0.03, z + 0.76))
        sign(gl, text, (-4.266, 1.86, z), (0, 0, 1), 0.27, YEL, "impact.ttf", 40, 0, 1.08)
        sign(gl, "STAND ON PLATE", (-4.266, 1.52, z), (0, 0, 1), 0.17, WHITE, "impact.ttf", 28, 0, 1.12)
    for x, y, z in EYES:
        e = 1 if z > 0 else -1
        f.span(B, YEL, (x - 0.16, 0.10, z - e * 0.10), (x - 0.10, 0.44, z + e * 0.12))
        f.span(B, YEL, (x + 0.10, 0.10, z - e * 0.10), (x + 0.16, 0.44, z + e * 0.12))
        f.cyl("steel", STEEL, (x - 0.16, y, z + e * 0.06), (x + 0.16, y, z + e * 0.06), 0.035, seg=10)


# v10: the readout over the boards. What is to be read stands on its face; the render script slides the rest in behind it.
RO_X, RO_IN = -4.30, 0.06                                   # the face, and how far in a part is hidden
AMBER, GREEN, LAMP_RED = (1.0, 0.62, 0.08), (0.20, 0.95, 0.30), (1.0, 0.16, 0.10)
MAT_WORDS = ["GRAVEL", "SAND", "ROADMIX", "TOPSOIL", "DIRT", "CLAY", "MORAINE"]     # in the order of SELLS
SIZE_WORDS = ["20 M3", "25 M3", "30 M3", "NO LIMIT", "4 M3", "8 M3", "12 M3", "16 M3"]     # in the order of SIZES
NUMBERS = {"l": (-1.56, -1.37, -1.18, -0.95), "s": (0.06, 0.25, 0.44, 0.67), "d": (1.32, 1.51, 1.70, 1.89, 2.08)}     # the digits' z
SEG = {"a": (0, 1), "b": (1, 0.5), "c": (1, -0.5), "d": (0, -1), "e": (-1, -0.5), "f": (-1, 0.5), "g": (0, 0)}
DIGITS = ["abcdef", "bc", "abged", "abgcd", "fgbc", "afgcd", "afgedc", "abc", "abcdefg", "abcdfg"]
DEMO = {"mat": 1, "size": 1, "auto": 1, "l": " 199", "s": " 200", "d": "  799", "lamp": 2}      # what the pictures show


def segment(part, slot, col, x, y, z, seg):
    """One bar of a seven-segment digit 0.12 wide and 0.26 high, on the face at x."""
    u, v = SEG[seg]
    w, h, t = 0.052, 0.114, 0.015
    if seg in "adg":
        lo, hi = (y + v * h - t, z - w + t * 1.2), (y + v * h + t, z + w - t * 1.2)
    else:
        lo, hi = (y + v * h - h / 2 + t * 0.4, z + u * w - t), (y + v * h + h / 2 - t * 0.4, z + u * w + t)
    part.quad(slot, col, (x, lo[0], lo[1]), (x, lo[0], hi[1]), (x, hi[0], hi[1]), (x, hi[0], lo[1]), (-1, 0, 0))


def readout(f, dk, gl):
    x, face = RO_X - 0.006, RO_X
    dk.span(D, DARK, (face + 0.004, 2.17, -2.52), (-3.98, 3.12, 2.52))
    dk.span(D, BLACK, (face, 2.20, -2.48), (face + 0.03, 3.09, 2.48))
    for y in (2.17, 2.62, 3.09):
        dk.span(B, YEL, (face - 0.008, y, -2.52), (face + 0.02, y + 0.03, 2.52))
    for z in (-0.875, 0.875):
        dk.span(B, YEL, (face - 0.008, 2.17, z - 0.015), (face + 0.02, 2.64, z + 0.015))
    dk.span(B, YEL, (face - 0.008, 2.62, -0.585), (face + 0.02, 3.10, -0.555))

    def word(name, text, z, col, on, h=0.25):
        if PREVIEW and not on:
            return
        sign(Part(name, (0, 0, 0), f), text, (x, 2.44, z), (0, 0, 1), h, col, "impact.ttf", 40, 0, 1.12)
    for i, w in enumerate(MAT_WORDS):
        word("ro_mat_%d" % (i + 1), w, PADS[0][1], AMBER, DEMO["mat"] == i + 1)
    for i, w in enumerate(SIZE_WORDS):
        word("ro_size_%d" % (i + 1), w, PADS[1][1], AMBER, DEMO["size"] == i + 1)
    word("ro_auto_1", "ON", PADS[2][1], GREEN, DEMO["auto"] == 1)
    word("ro_auto_2", "OFF", PADS[2][1], LAMP_RED, DEMO["auto"] == 2)
    for i, (_, z) in enumerate(PADS):                       # a light that comes on over the plate someone stands on
        dk.span(D, (0.10, 0.10, 0.10), (face - 0.004, 2.215, z - 0.66), (face + 0.02, 2.265, z + 0.66))
        if not PREVIEW or DEMO["lamp"] == i + 1:
            Part("ro_lamp_%d" % (i + 1), (0, 0, 0), f).quad(B, GREEN, (x, 2.22, z - 0.65), (x, 2.22, z + 0.65), (x, 2.26, z + 0.65), (x, 2.26, z - 0.65), (-1, 0, 0))
    y = 2.87
    for text, z, h in (("LOADED", -1.98, 0.15), ("M3", -0.74, 0.13), ("LAST SALE", -0.27, 0.10), ("M3", 0.88, 0.13), ("$", 1.17, 0.20)):
        sign(gl, text, (x, y, z), (0, 0, 1), h, WHITE, "impact.ttf", 40, 0, 1.08)
    for k, zs in NUMBERS.items():
        if k != "d":                                        # the decimal point
            z = (zs[2] + zs[3]) / 2
            gl.quad(B, AMBER, (x, y - 0.13, z - 0.018), (x, y - 0.13, z + 0.018), (x, y - 0.094, z + 0.018), (x, y - 0.094, z - 0.018), (-1, 0, 0))
        for i, z in enumerate(zs):
            for g in SEG:
                segment(dk, D, (0.09, 0.075, 0.05), face - 0.003, y, z, g)
                c = DEMO[k][i]
                if not PREVIEW or (c != " " and g in DIGITS[int(c)]):
                    segment(Part("ro_%s%d%s" % (k, i + 1, g), (0, 0, 0), f), B, AMBER, x, y, z, g)


def build_model():
    f = Part("frame")
    dk, sg = Part("deck", (0, 0, 0), f), Part("signs", (0, 0, 0), f)
    gl = Part("glow", (0, 0, 0), f)                         # v7: lettering drawn self-lit, readable in the shade
    portal(f, dk)
    hopper(f, sg, dk)
    deck(f, dk)
    rails_and_head(f, dk)
    skip(f)
    bay(f, gl, dk)
    plates(f, dk, gl)
    readout(f, dk, gl)
    return [f]


def shapes():
    G = ", grains = true"
    o = []
    e = lambda lo, hi, x="": o.append(box_shape(tuple(min(a, b) for a, b in zip(lo, hi)), tuple(max(a, b) for a, b in zip(lo, hi)), x))
    for s in (1, -1):
        e((s * FX0, 0, -FZ), (s * FX1, 0.16, FZ))
        for z in (-CZ, 0.0, CZ):
            e((s * 3.62, 0.16, z - 0.17), (s * 3.96, HY0, z + 0.17))
        e((s * 3.62, 5.50, -CZ), (s * 3.96, 5.80, CZ))
        e((WX0, 0.02, s * BZ), (BX1, WH + 0.13, s * (BZ + WT)), G)
        e((WX0, 0.02, s * OPEN_Z), (WX1, WH, s * BZ), G)
        e((PX0, 0.03, s * OPEN_Z), (WX0, 0.92, s * (OPEN_Z + 0.10)), G)
        e((FX1, 0.02, s * 2.85), (WX0, 0.18, s * 3.05))
        e((-3.62, 5.50, s * (CZ - 0.15)), (3.62, 5.80, s * (CZ + 0.15)))
    e((WX0, OPEN_Y, -OPEN_Z), (WX1, WH, OPEN_Z), G)
    e((WX0, WH, -BZ - WT), (WX1, BH + 0.13, BZ + WT), G)
    e((PX0, 0.0, -OPEN_Z - 0.05), (WX1, FLOOR, OPEN_Z + 0.05), G)
    e((WX1 - 0.05, 0.0, -BZ), (BX1 - 0.10, FLOOR, BZ), G + ", walk = true")
    e((PX0, 0.86, -OPEN_Z), (WX0, 0.94, OPEN_Z), G)
    e((PX0 - 0.06, 0.03, -OPEN_Z), (PX0 + 0.04, 0.92, OPEN_Z), G)
    e((-HX - 0.1, HY0 - 0.1, -HZ - 0.1), (HX + 0.1, HY1, HZ + 0.1))
    e((-3.6, 5.62, -0.8), (3.6, HY0 - 0.1, 0.8))
    e((1.2, HY1, -1.5), (3.8, 15.2, 1.5))
    lean = math.degrees(math.atan2(-U[0], U[1]))
    o.append(rot_shape(rail(RAIL_L / 2 + 0.4, 0.05), (0.18, RAIL_L / 2 - 0.4, 1.05), (0, lean)))
    e((4.45, 0.02, 1.25), (6.75, 1.10, 2.75))
    e((-4.26, 0.05, -2.50), (-3.96, 3.12, 2.52))
    for _, z in PADS:
        e((PAD_X - PAD_H, 0.0, z - PAD_H), (PAD_X + PAD_H, 0.05, z + PAD_H), ", walk = true")
    return o


def item_toml():
    eyes = "".join('''
[[recovery]]
body = "frame"
side = "%s"
at = [%.2f, %.2f, %.2f]
through = [1.0, 0.0, 0.0]
name = "drag eye"
drawn = false
''' % ("front" if z > 0 else "rear", x, y, z + (0.06 if z > 0 else -0.06)) for x, y, z in EYES)
    sh = ",\n".join(shapes())
    vals = "".join('\n[[value]]\nname = "%s"\n' % n for n in
                   ("size_pick", "mat_pick", "manual", "skip", "note", "bought", "sales", "sold_m3", "sold_k", "pad"))
    return f'''# RGC skip hoist hopper v{VERSION}, built by tools/build_storage_bin.py. The item frame: +x left, +y up, +z forward, the origin on
# the ground under the gate. Dump in the block bay on the left: the step script sells it, and the skip runs up the rails
# meanwhile. A truck parked under the gate has its load bought and poured. Nothing is stored.

name = "{NAME}"

[scripts]
step = "{ID}_step.luau"
render = "{ID}_render.luau"

[model]
file = "{ID}.mesh"
walk = "{ID}.walk.toml"
axes = ["left", "up", "forward"]
color = {COLOR}
trim = {TRIM}
lit = ["glow", "ro_"]                # v7: the lettering of the plate boards and the bay; v10: the readout

# What makes it no vehicle: the station lists it among the attachments. The hooks are in the head frame, out of any reach.
[hooks]
bar = [0.0, 0.0, 0.0]
offset = [0.0, -14.0, 0.0]
ear_x = 0.5
seat_radius = 0.05

[[body]]
name = "frame"
part = "frame"
mass = {MASS}
center_of_mass = [0.0, 0.8, 0.0]
inertia_box = [{{ box = [5.5, 4.0, 3.2], at = [0.0, 2.0, 0.0] }}]
friction = 0.6
damping = {{ linear = 0.3, angular = 1.0 }}
gripped = false
shape = [
{sh}
]
{eyes}
# size_pick, mat_pick, manual: what the plates chose. skip: 0 the foot, 1 the top, 1.2 tipped. The rest is what the
# render script tells the players near by: a note, the load so far, and the last sale (its count, m3 and thousands).
{vals}'''


LISTS = '''local SELLS = { "gravel", "sand", "roadmix", "topsoil", "dirt", "clay", "moraine" }     -- what it sells back
local SIZES = { 20, 25, 30, 0, 4, 8, 12, 16 }      -- m3, 0 until the truck drives off
'''


def render_luau():
    step = open(os.path.join(HERE, "storage_bin_step.luau"), encoding="utf-8").read()
    assert LISTS in step                                    # both scripts must read the plates alike
    return f'''--!strict
-- RGC skip hoist hopper, render script: the skip, the sheave and the winch drum, and, on the screen of each player near it,
-- what it is set to and doing. All of it comes from the values the step script sets, so every player's game shows the same.
{LISTS}local COST: {{ [string]: number }} = {{ gravel = 40, sand = 30, roadmix = 40 }}     -- the rest 10
local NOTES = {{
[2] = "Loading", [3] = "Waiting for the truck to come back",
	[4] = "Loaded: pull out to free the lane", [5] = "The truck left: load stopped", [6] = "The gate is blocked: load stopped",
	[10] = "Not enough money for that load", [11] = "This site has none of that: pick another material",
	[12] = "Only a hopper the host ordered can buy and sell", [13] = "It needs the crusher_rocks code mod",
	[14] = "It needs the mod loader's extended Luau",
}}
local NEAR = 30.0

local frame = machine.body("frame")
local skip, sheave, drum = machine.part("skip"), machine.part("sheave"), machine.part("drum")
local at, sizePick, matPick = machine.value("skip"), machine.value("size_pick"), machine.value("mat_pick")
local manual, note, bought = machine.value("manual"), machine.value("note"), machine.value("bought")
local sales, soldM3, soldK = machine.value("sales"), machine.value("sold_m3"), machine.value("sold_k")
local pad = machine.value("pad")
local UP = vector.create({U[0]:.5f}, {U[1]:.5f}, 0)          -- the way up the rails
local ACROSS = vector.create(0, 0, 1)
local TRAVEL, TIP = {TRAVEL}, {TIP}
local shown, tellIn, lastSale, saleFor = 0.0, 0.0, -1, 0.0

local function tell()
	if loader == nil or loader.show == nil or loader.player_pos == nil then return end
	local me = loader.player_pos()
	if me == nil or vector.magnitude(me - frame:position()) > NEAR then return end
	local mat = SELLS[matPick:get() + 1] or "gravel"
	local size = SIZES[sizePick:get() + 1] or 20
	local n = note:get()
	local text = NOTES[n]
	if n == 1 then                                          -- v10: the rest stands on the readout; a driver can not see it
		text = string.format("Loading in a moment: %s, %s, $%d a m3", mat, if size == 0 then "no limit" else string.format("%d m3", size), COST[mat] or 10)
	end
	if text then
		if n >= 2 and n <= 6 then text = string.format("%s, %.1f m3 so far", text, bought:get()) end
		loader.show("rgc_hopper_load", text, 0.6)
	end
	if saleFor > 0 then
		loader.show("rgc_hopper_sale", string.format("Sold %.1f m3 for $%.0f", soldM3:get(), soldK:get() * 1000), 0.6)
	end
end

-- v10: the readout. A part that is not to be read stands behind the face, one that is on it.
local HIDE, SHOW = vector.create({RO_IN}, 0, 0), vector.create(0, 0, 0)
-- v11: the game lets a part be moved only inside render, so they are hidden there, a few a frame, before anything is shown
local toHide, hidden = table.create(120) :: {{ any }}, 0
local function row(name: string, n: number): {{ any }}
	local t = table.create(n)
	for i = 1, n do
		t[i] = machine.part(name .. i)
		table.insert(toHide, t[i])
	end
	return t
end
local matWords, sizeWords, autoWords, lamps = row("ro_mat_", {len(MAT_WORDS)}), row("ro_size_", {len(SIZE_WORDS)}), row("ro_auto_", 2), row("ro_lamp_", 3)
local wordAt: {{ [any]: number }} = {{}}
local function pick(t: {{ any }}, i: number)
	local was = wordAt[t] or 0
	if was == i then return end
	if was > 0 then t[was]:slide(HIDE) end
	if t[i] then t[i]:slide(SHOW) end
	wordAt[t] = if t[i] then i else 0
end

-- which bars of a digit are lit, a to g as bits; 0 for a blank
local BARS = {{ {", ".join(str(sum(1 << "abcdefg".index(c) for c in d)) for d in DIGITS)} }}
local function digits(name: string, n: number): {{ any }}
	local t = table.create(n)
	for i = 1, n do
		local d = {{ lit = 0, part = table.create(7) }}
		for k = 1, 7 do
			d.part[k] = machine.part("ro_" .. name .. i .. string.sub("abcdefg", k, k))
			table.insert(toHide, d.part[k])
		end
		t[i] = d
	end
	return t
end
local loadedAt, soldAt, cashAt = digits("l", {len(NUMBERS["l"])}), digits("s", {len(NUMBERS["s"])}), digits("d", {len(NUMBERS["d"])})
-- Shows the whole number v, blank ahead of its first figure but for the last `keep`; only the bars that change are moved.
local function number(t: {{ any }}, v: number, keep: number)
	v = math.clamp(math.floor(v + 0.5), 0, 10 ^ #t - 1)
	for i = #t, 1, -1 do
		local want = if v > 0 or #t - i < keep then BARS[v % 10 + 1] else 0
		v //= 10
		local d = t[i]
		if d.lit ~= want then
			local change = bit32.bxor(d.lit, want)
			for k = 1, 7 do
				local bit = bit32.lshift(1, k - 1)
				if bit32.band(change, bit) ~= 0 then
					d.part[k]:slide(if bit32.band(want, bit) ~= 0 then SHOW else HIDE)
				end
			end
			d.lit = want
		end
	end
end
local readIn, turn = 0.0, 0
local function readout(dt: number)
	if hidden < #toHide then
		for _ = 1, 30 do
			hidden += 1
			toHide[hidden]:slide(HIDE)
			if hidden == #toHide then break end
		end
		return
	end
	pick(lamps, pad:get())
	readIn -= dt
	if readIn > 0 then return end
	readIn = 0.05
	turn = (turn + 1) % 4                                   -- one part of it at a time
	if turn == 0 then
		pick(matWords, matPick:get() + 1)
		pick(sizeWords, sizePick:get() + 1)
		pick(autoWords, if manual:get() > 0.5 then 2 else 1)
	elseif turn == 1 then
		number(loadedAt, bought:get() * 10, 2)
	elseif turn == 2 then
		number(soldAt, soldM3:get() * 10, 2)
	else
		number(cashAt, soldK:get() * 1000, 1)
	end
end

function render(dt: number)
	readout(dt)
	shown += (at:get() - shown) * math.min(1, dt * 12)      -- smooth on a watching game too
	local s = math.clamp(shown, 0, 1)
	skip:slide(UP * ((s - 0.5) * TRAVEL))
	skip:spin(math.clamp((shown - 1) / 0.2, 0, 1) * TIP, ACROSS)
	sheave:spin(math.deg(s * TRAVEL / {SHEAVE_R}) % 360, ACROSS)
	drum:spin(math.deg(s * TRAVEL / 0.27) % 360, ACROSS)
	local n = sales:get()
	if n ~= lastSale then
		saleFor = if lastSale >= 0 then 8 else 0
		lastSale = n
	end
	saleFor -= dt
	tellIn -= dt
	if tellIn <= 0 then
		tellIn = 0.25
		tell()
	end
end
'''


def main():
    assert os.path.basename(OUT) == ID
    os.makedirs(OUT, exist_ok=True)
    glb = os.path.join(OUT, ID + ".glb")
    tris, parts = write_glb(glb, build_model())
    print("model %d triangles, %d parts; %d boxes" % (tris, parts, len(shapes())))
    step = open(os.path.join(HERE, "storage_bin_step.luau"), encoding="utf-8").read()
    mod = 'format = 2\nid = "%s"\nname = "%s"\nauthor = "Big Dig"\nversion = %d\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, NAME, VERSION, ID, ID)
    for nm, text in {ID + ".toml": item_toml(), ID + "_step.luau": step, ID + "_render.luau": render_luau(), "mod.toml": mod}.items():
        with open(os.path.join(OUT, nm), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    cmds = [[sys.executable, "-I", os.path.join(KIT, "tools", "mod_build.py"), OUT]]
    if not PREVIEW:
        cmds.append(["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT, "--skip", "^(deck|signs|glow|ro_|skip|sheave|drum)"])
    for cmd in cmds:
        r = subprocess.run(cmd, capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()[-700:])
        if r.returncode:
            sys.exit(1)
    os.remove(glb)


if __name__ == "__main__":
    main()
