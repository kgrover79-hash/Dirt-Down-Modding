r"""Build the Big Dig storage bin (bigdig_storage_bin): dump low at the back, load trucks at the front. Our own model.

  dump pan     low and wide, over the tail of the fill belt; [[intake]] pan covers all of it
  fill belt    [[belt]] fill: fast, from the pan up over the bin's rear wall
  bin          nothing is stored: the step script sells what lands in it (crusher_rocks.grains, world.add_money) and
               buys a truck's load back, laid in the chamber under it (crusher_rocks.belt)
  truck belt   [[intake]] draw in that chamber, [[belt]] load: out of the front and up to a truck

It drives on tracks (body tracks, the root) with the plant (body frame) raised on a slider, and sets the plant down on
the ground to work. The item frame, drawn set down: +x left, +y up, +z forward, the origin on the ground.
Run:  python tools\build_storage_bin.py [output folder, whose last part must be bigdig_storage_bin]
"""
import math, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_paver import Part, write_glb, add, sub, mul, norm, cross
import build_track_crusher as btc
from build_track_crusher import belt_loop, loop_length, loop_at, box_shape, rot_shape, v3, KIT, CRUSHER

ID = "bigdig_storage_bin"
OUT = os.path.join(ROOT, "mods_bin1", ID)
VERSION = 1

# the bin
ZB = 0.0
FLOOR_Y, KNEE_Y, RAIL_Y = 1.10, 2.40, 3.50
FW, RW = 0.80, 2.20
HL0 = 0.90                              # the floor's half length; the ends lean out 45 degrees
HL1 = HL0 + (RAIL_Y - FLOOR_Y)
SLAB = 0.15
SX, SZ = RW + 0.30, HL1 + 0.30       # the slab's half width and length
# the fill belt and its pan
FR, FWID, FSPEED, FAREA = 0.13, 1.80, 5.0, 0.70
FTAIL, FHEAD, FKNEE = (-14.10, 0.20), (-0.80, 5.20), -10.60
PZ0, PZ1 = -14.70, -10.60               # the pan's dump lip and its front wall
PX0, PX1 = 0.95, 3.00
PAN_Y = FTAIL[1] + FR + 0.02            # its floor, just over the belt
PAN_SIDE, PAN_LIP, PAN_RIM, PAN_FRONT = 0.80, 0.50, 0.95, 1.50
# the truck belt
LR, LWID, LSPEED, LAREA = 0.15, 1.20, 4.0, 0.25
LTAIL, LHEAD, LKNEE = (-1.20, 0.42), (11.10, 5.50), 1.25
MASS = 30000
TX, TW, TR, STATIONS, SPACING = 1.75, 0.50, 0.30, 11, 0.56     # the tracks, under the bin
TH = SPACING * (STATIONS - 1) / 2
LIFT = 1.00                             # how far the plant stands up to travel
TOP_SPEED = 8.0
PANEL_X, PANEL_Y = RW + 0.62, 1.20
PANELS = [("engine", 3.40), ("load", 2.70), ("size", 2.00), ("mat", 1.30)]

P = "paint"
OR = (1.0, 1.0, 1.0)
DARK, STEEL, RUBBER, BLACK = (0.13, 0.135, 0.15), (0.55, 0.56, 0.58), (0.07, 0.07, 0.07), (0.05, 0.05, 0.05)
LAMPS = {"engine": (0.75, 0.08, 0.06), "load": (0.10, 0.65, 0.20), "size": (0.10, 0.35, 0.90), "mat": (0.95, 0.75, 0.10)}


def hexa(part, mat, col, a, b):
    """A closed plate between two matching faces, a and b, each four corners in turn."""
    pts = list(a) + list(b)
    mid = tuple(sum(p[i] for p in pts) / 8 for i in range(3))
    for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
        q = [pts[i] for i in f]
        n = norm(cross(sub(q[2], q[0]), sub(q[3], q[1])))
        c = tuple(sum(p[i] for p in q) / 4 for i in range(3))
        if sum(n[i] * (c[i] - mid[i]) for i in range(3)) < 0:
            q, n = q[::-1], mul(n, -1)
        part.quad(mat, col, *q, n)


def plate(part, mat, col, q, t, out):
    """A plate whose inner face is q, t thick toward out."""
    hexa(part, mat, col, q, [add(p, mul(norm(out), t)) for p in q])


def beam(part, mat, col, p, q, w, h):
    d = norm(sub(q, p))
    side = norm(cross((0, 1, 0), d)) if abs(d[1]) < 0.99 else (1, 0, 0)
    up = cross(d, side)
    L = math.dist(p, q)
    part.box(mat, col, mul(add(p, q), 0.5), (w / 2, h / 2, L / 2), (side, up, d))


def wide(y):
    return min(RW, FW + (y - FLOOR_Y) * (RW - FW) / (KNEE_Y - FLOOR_Y))


FILL = belt_loop(FTAIL, FHEAD, FR, FKNEE)
LOAD = belt_loop(LTAIL, LHEAD, LR, LKNEE)


def climb(loop, z):
    """The belt's top on its climb at z."""
    (z0, y0), (z1, y1) = loop[1][1], loop[1][2]
    return y0 + (y1 - y0) * (z - z0) / (z1 - z0)


def conveyor(root, loop, tail, head, r, w, name, z_from):
    pts, corners, ang = loop
    a = math.radians(ang)
    ax = ((1, 0, 0), (0, math.cos(a), -math.sin(a)), (0, math.sin(a), math.cos(a)))
    n, d = (0, math.cos(a), -math.sin(a)), (0, math.sin(a), math.cos(a))
    p0, p1 = (0, climb(loop, z_from), z_from), (0, climb(loop, head[0]), head[0])
    mid, half = mul(add(p0, p1), 0.5), math.dist(p0, p1) / 2
    hx = w / 2 + 0.10
    for s in (1, -1):
        for off, hh in ((0.03, 0.06), (-0.50, 0.05)):          # the truss's chords
            root.box(P, OR, add(mid, add(mul(n, off), (s * hx, 0, 0))), (0.05, hh, half + 0.15), ax)
        root.box("steel", STEEL, add(mid, add(mul(n, 0.18), (s * (hx - 0.03), 0, 0))), (0.012, 0.12, half), ax)
        k = max(3, int(2 * half / 0.9))
        for i in range(k):                                     # its lacing
            q0 = add(p0, mul(d, 2 * half * i / k)); q1 = add(p0, mul(d, 2 * half * (i + 1) / k))
            lo, hi = (-0.50, 0.03) if i % 2 else (0.03, -0.50)
            beam(root, P, OR, add(q0, add(mul(n, lo), (s * hx, 0, 0))), add(q1, add(mul(n, hi), (s * hx, 0, 0))), 0.05, 0.05)
    k = max(3, int(2 * half / 1.2))
    for i in range(k + 1):                                     # rollers and cross ties
        q = add(p0, mul(d, 0.2 + (2 * half - 0.6) * i / k))
        root.cyl("steel", STEEL, add(q, add(mul(n, -0.075), (w / 2, 0, 0))), add(q, add(mul(n, -0.075), (-w / 2, 0, 0))), 0.055, seg=10)
        root.box("dark", DARK, add(q, mul(n, -0.50)), (hx, 0.04, 0.04), ax)
    # the head's hood: a roof, cheeks and a front plate it pours down behind
    hz, hy = head
    root.span(P, OR, (-hx, hy + 0.75, hz - 0.5), (hx, hy + 0.80, hz + 0.85))
    for s in (1, -1):
        root.span(P, OR, (s * hx, hy - 0.45, hz - 0.25), (s * (hx + 0.04), hy + 0.80, hz + 0.85))
    root.span(P, OR, (-hx, hy - 0.45, hz + 0.81), (hx, hy + 0.80, hz + 0.85))
    root.cyl("dark", DARK, (hx + 0.04, hy, hz), (hx + 0.42, hy, hz), 0.17, seg=18)      # the drive motor
    for nm, c in ((name + "_tail", tail), (name + "_head", head)):
        Part(nm, (0, c[1], c[0]), root).cyl("steel", STEEL, (w / 2 + 0.03, c[1], c[0]), (-w / 2 - 0.03, c[1], c[0]), r - 0.012, seg=18)
    L = loop_length(pts)
    cnt = int(round(L / 0.10))
    for i in range(cnt):
        z, y = loop_at(pts, L * i / cnt)
        z2, y2 = loop_at(pts, (L * i / cnt + 0.01) % L)
        dd = norm((0, y2 - y, z2 - z))
        nn = (0, dd[2], -dd[1])
        Part("%sb_%03d" % (name, i), (0, y, z), root).box("rubber", RUBBER, (0, y, z), (w / 2, 0.01, 0.052), ((1, 0, 0), nn, dd))
    return L, cnt


def build_model():
    f = Part("frame")
    # the slab
    f.span("dark", DARK, (-1.40, 0, ZB - SZ), (1.40, SLAB, ZB + SZ))
    for s in (1, -1):
        f.span("dark", DARK, (s * 2.05, 0, ZB - SZ), (s * SX, SLAB, ZB + SZ))
        for e in (1, -1):
            f.span("dark", DARK, (s * 1.40, 0.02, ZB + e * SZ), (s * 2.05, SLAB, ZB + e * (SZ - 0.40)))
    for s in (1, -1):
        f.span(P, OR, (s * (SX - 0.12), SLAB, ZB - SZ), (s * SX, SLAB + 0.12, ZB + SZ))
    t = 0.06
    zf, zk, zt = HL0, HL0 + KNEE_Y - FLOOR_Y, HL1
    for s in (1, -1):
        # side: the slope and the upright board over it
        plate(f, P, OR, [(s * FW, FLOOR_Y, ZB - zf), (s * FW, FLOOR_Y, ZB + zf), (s * RW, KNEE_Y, ZB + zk), (s * RW, KNEE_Y, ZB - zk)], t,
              (s * (KNEE_Y - FLOOR_Y), -(RW - FW), 0))
        plate(f, P, OR, [(s * RW, KNEE_Y, ZB - zk), (s * RW, KNEE_Y, ZB + zk), (s * RW, RAIL_Y, ZB + zt), (s * RW, RAIL_Y, ZB - zt)], t, (s, 0, 0))
        # end: the sloping lower part and the full-width upper part
        for e, m, col in ((1, P, OR),):
            plate(f, m, col, [(-FW, FLOOR_Y, ZB + s * zf), (FW, FLOOR_Y, ZB + s * zf), (RW, KNEE_Y, ZB + s * zk), (-RW, KNEE_Y, ZB + s * zk)], t, (0, -1, s))
            plate(f, m, col, [(-RW, KNEE_Y, ZB + s * zk), (RW, KNEE_Y, ZB + s * zk), (RW, RAIL_Y, ZB + s * zt), (-RW, RAIL_Y, ZB + s * zt)], t, (0, -1, s))
        # rims, ribs
        f.span("dark", DARK, (s * RW, RAIL_Y - 0.10, ZB - zt - 0.08), (s * (RW + 0.14), RAIL_Y + 0.04, ZB + zt + 0.08))
        f.span("dark", DARK, (-RW, RAIL_Y - 0.10, ZB + s * zt), (RW, RAIL_Y + 0.04, ZB + s * (zt + 0.12)))
        f.span("dark", DARK, (s * RW, KNEE_Y - 0.09, ZB - zk), (s * (RW + 0.14), KNEE_Y + 0.09, ZB + zk))
        for z in (-2.1, -1.26, -0.42, 0.42, 1.26, 2.1):
            f.span(P, OR, (s * (RW + t), KNEE_Y, ZB + z - 0.05), (s * (RW + 0.13), RAIL_Y - 0.1, ZB + z + 0.05))
            if abs(z) < zf + 0.6:
                beam(f, P, OR, (s * (FW + 0.12), FLOOR_Y - 0.02, ZB + z), (s * (RW + 0.05), KNEE_Y - 0.10, ZB + z), 0.08, 0.12)
        # the legs, their feet and braces
        for z in (-2.0, 0.0, 2.0):
            f.span(P, OR, (s * (RW - 0.14), SLAB, ZB + z - 0.12), (s * (RW + 0.10), KNEE_Y, ZB + z + 0.12))
            f.span("dark", DARK, (s * (RW - 0.26), SLAB, ZB + z - 0.26), (s * (RW + 0.18), SLAB + 0.05, ZB + z + 0.26))
        for z0, z1 in ((-2.0, 0.0), (0.0, 2.0)):
            beam(f, "dark", DARK, (s * (RW - 0.02), 0.35, ZB + z0), (s * (RW - 0.02), KNEE_Y - 0.25, ZB + z1), 0.07, 0.09)
            beam(f, "dark", DARK, (s * (RW - 0.02), KNEE_Y - 0.25, ZB + z0), (s * (RW - 0.02), 0.35, ZB + z1), 0.07, 0.09)
        # the chute under the mouth
        f.span("steel", STEEL, (s * FW, 0.62, ZB - zf), (s * (FW + 0.05), FLOOR_Y, ZB + zf))
        f.span("steel", STEEL, (-FW, 0.62 if s < 0 else 0.78, ZB + s * zf), (FW, FLOOR_Y, ZB + s * (zf + 0.05)))
    f.span("steel", STEEL, (-FW, FLOOR_Y - 0.06, ZB - HL0), (FW, FLOOR_Y, ZB + HL0))
    # the truck belt's flat run: side frames down to the slab
    for s in (1, -1):
        f.span(P, OR, (s * 0.66, SLAB, LTAIL[0] - 0.3), (s * 0.76, 0.50, LKNEE + 0.3))
    # the fill belt's pan
    for s in (1, -1):
        plate(f, "steel", STEEL, [(s * PX0, PAN_Y, PZ0 + 0.03), (s * PX0, PAN_Y, PZ1), (s * PX1, PAN_SIDE, PZ1), (s * PX1, PAN_SIDE, PZ0 + 0.03)], 0.05, (s * 0.2, -1, 0))
        f.span(P, OR, (s * PX1, 0.05, PZ0), (s * (PX1 + 0.08), PAN_RIM, PZ1))
        f.span("dark", DARK, (s * PX0, 0.05, PZ0 + 0.55), (s * (PX0 + 0.06), PAN_Y - 0.03, PZ1))
        f.span(P, OR, (s * PX0, PAN_Y, PZ1), (s * PX1, PAN_FRONT, PZ1 + 0.08))
        for i in range(8):
            z0 = PZ0 + i * (PZ1 - PZ0) / 8
            f.span("dark" if i % 2 else P, BLACK if i % 2 else OR, (s * (PX1 - 0.01), PAN_RIM, z0), (s * (PX1 + 0.10), PAN_RIM + 0.05, z0 + (PZ1 - PZ0) / 8))
        # skids from the pan to the slab, posts under the fill belt
        f.span("dark", DARK, (s * 1.02, 0.02, PZ1), (s * 1.22, 0.22, ZB - SZ))
        for z in (-8.3, -5.9):
            f.span(P, OR, (s * 1.02, 0.22, z - 0.07), (s * 1.16, climb(FILL, z) - 0.50, z + 0.07))
        beam(f, "dark", DARK, (s * 1.09, 0.3, -8.3), (s * 1.09, climb(FILL, -5.9) - 0.65, -5.9), 0.06, 0.08)
        # the truck belt's struts back to the slab's front, the fill belt's head on the bin's rim
        beam(f, P, OR, (s * 1.50, SLAB, ZB + SZ - 0.15), (s * 0.74, climb(LOAD, 8.1) - 0.62, 8.1), 0.14, 0.18)
        f.span("dark", DARK, (s * 1.00, RAIL_Y - 0.05, ZB - zt - 0.06), (s * 1.10, climb(FILL, ZB - zt) - 0.40, ZB - zt + 0.08))
    f.span("dark", DARK, (-1.60, SLAB, ZB + SZ - 0.25), (1.60, SLAB + 0.12, ZB + SZ - 0.05))
    f.span("dark", DARK, (-PX0, 0.03, PZ0 + 0.4), (PX0, 0.045, PZ1))
    # the front hood where the belt leaves the pan, and the dump lip
    f.span(P, OR, (-PX0, 1.10, PZ1), (PX0, PAN_FRONT, PZ1 + 0.08))
    hexa(f, "steel", STEEL, [(-PX1, PAN_Y, PZ0 + 0.60), (PX1, PAN_Y, PZ0 + 0.60), (PX1, PAN_LIP, PZ0), (-PX1, PAN_LIP, PZ0)],
         [(-PX1, PAN_Y - 0.05, PZ0 + 0.60), (PX1, PAN_Y - 0.05, PZ0 + 0.60), (PX1, 0.05, PZ0), (-PX1, 0.05, PZ0)])
    for i in range(12):
        x0 = -PX1 + i * PX1 / 6
        f.span("dark" if i % 2 else P, BLACK if i % 2 else OR, (x0, PAN_LIP - 0.16, PZ0 - 0.03), (x0 + PX1 / 6, PAN_LIP, PZ0))
    # the power pack and the button boards on the left
    f.span(P, OR, (1.70, 0.30, 3.75), (2.70, 1.40, 4.85))
    f.span("dark", BLACK, (2.70, 0.50, 3.95), (2.712, 1.20, 4.65))
    f.span("steel", STEEL, (1.65, 1.40, 3.70), (2.75, 1.45, 4.90))
    f.span("dark", DARK, (1.80, 0.05, 3.40), (2.60, 0.30, 4.40))
    f.cyl("steel", STEEL, (1.80, 1.45, 3.82), (1.80, 2.60, 3.82), 0.06, seg=12)
    for x, z in ((2.73, 3.72), (2.73, 4.88), (1.67, 4.88)):
        f.span(P, OR, (x - 0.02, 1.45, z - 0.02), (x + 0.02, 2.45, z + 0.02))
    f.span(P, OR, (2.71, 2.41, 3.70), (2.75, 2.45, 4.90))
    f.span(P, OR, (1.65, 2.41, 4.86), (2.75, 2.45, 4.90))
    f.span("dark", DARK, (2.00, 1.45, 4.60), (2.50, 2.30, 4.84))
    for k in range(4):
        f.span("steel", STEEL, (2.75, 0.30 + 0.27 * k, 3.95), (2.90, 0.34 + 0.27 * k, 4.45))
    f.span("dark", DARK, (PANEL_X - 0.10, 0.93, 1.05), (PANEL_X - 0.04, 1.47, 3.65))
    for z in (1.15, 3.55):
        f.span("dark", DARK, (PANEL_X - 0.20, SLAB, z - 0.04), (PANEL_X - 0.10, 1.40, z + 0.04))
    for nm, z in PANELS:
        f.span(P, OR, (PANEL_X - 0.04, PANEL_Y - 0.17, z - 0.17), (PANEL_X, PANEL_Y + 0.17, z + 0.17))
        f.cyl("lamp", LAMPS[nm], (PANEL_X, PANEL_Y, z), (PANEL_X + 0.05, PANEL_Y, z), 0.08, seg=16)
    fill = conveyor(f, FILL, FTAIL, FHEAD, FR, FWID, "fill", FKNEE + 0.1)
    load = conveyor(f, LOAD, LTAIL, LHEAD, LR, LWID, "load", LKNEE + 0.1)
    # the undercarriage: track frames, cross beams and the four lift rams (the tracks are the game's)
    u = Part("undercarriage")
    for s in (1, -1):
        u.span("dark", DARK, (s * (TX - 0.20), 0.18, ZB - TH), (s * (TX + 0.20), 0.60, ZB + TH))
        for z in (-1.4, 1.4):
            u.cyl(P, OR, (s * TX, 0.55, ZB + z), (s * TX, 1.05, ZB + z), 0.10, seg=14)
            f.cyl("steel", (0.85, 0.86, 0.88), (s * TX, 1.20, ZB + z), (s * TX, 0.15, ZB + z), 0.06, seg=12, caps=False)
    for z in (-1.75, 1.65):
        u.span(P, OR, (-TX, 0.17, ZB + z), (TX, 0.24, ZB + z + 0.20))
    return [u, f], dict(fill=fill, load=load)


def tilt_box(a, b, hx, t, x=0.0, extra=""):
    """A box along the line a-b in the (z, y) plane, its top face on that line."""
    dz, dy = b[0] - a[0], b[1] - a[1]
    L, ang = math.hypot(dz, dy), math.atan2(dy, dz)
    n = (0, math.cos(ang), -math.sin(ang))
    if n[1] < 0:
        n = mul(n, -1)
    c = add((x, (a[1] + b[1]) / 2, (a[0] + b[0]) / 2), mul(n, -t / 2))
    return rot_shape(c, (hx, t / 2, L / 2), (-math.degrees(ang), 0), extra)


def side_box(s, x0, y0, x1, y1, z0, z1, t):
    """A box sloping up and out on side s, its top face through (x0, y0) and (x1, y1)."""
    a = math.atan2(y1 - y0, x1 - x0)
    n = (-s * math.sin(a), math.cos(a), 0)
    c = add((s * (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), mul(n, -t / 2))
    return rot_shape(c, (math.hypot(x1 - x0, y1 - y0) / 2, t / 2, (z1 - z0) / 2), (0, s * math.degrees(a)), ", grains = true")


def shapes():
    G = ", grains = true"
    o = [box_shape((-1.40, 0, ZB - SZ), (1.40, SLAB, ZB + SZ), G + ", walk = true"),
         box_shape((2.05, 0, ZB - SZ), (SX, SLAB, ZB + SZ), G + ", walk = true"),
         box_shape((-SX, 0, ZB - SZ), (-2.05, SLAB, ZB + SZ), G + ", walk = true")]
    T = 0.12
    for s in (1, -1):
        e = lambda lo, hi, x=G: box_shape(tuple(min(a, b) for a, b in zip(lo, hi)), tuple(max(a, b) for a, b in zip(lo, hi)), x)
        o += [side_box(s, FW, FLOOR_Y, RW, KNEE_Y, ZB - HL1, ZB + HL1, T),
              e((s * RW, KNEE_Y - 0.1, ZB - HL1 - 0.1), (s * (RW + T), RAIL_Y, ZB + HL1 + 0.1)),
              tilt_box((ZB + s * HL0, FLOOR_Y), (ZB + s * HL1, RAIL_Y), RW, T, extra=G),
              e((s * FW, 0.55, ZB - HL0), (s * (FW + 0.10), FLOOR_Y, ZB + HL0)),
              e((-FW, 0.55, ZB + s * HL0), (FW, FLOOR_Y, ZB + s * (HL0 + 0.10)))]
        for z in (-2.0, 0.0, 2.0):
            o.append(e((s * (RW - 0.14), SLAB, ZB + z - 0.12), (s * (RW + 0.10), KNEE_Y, ZB + z + 0.12), ""))
        o += [side_box(s, PX0, PAN_Y, PX1, PAN_SIDE, PZ0 + 0.4, PZ1, 0.10),
              e((s * PX1, 0.05, PZ0), (s * (PX1 + 0.12), PAN_RIM, PZ1)),
              e((s * 1.02, 0.02, PZ1), (s * 1.22, 0.22, ZB - SZ), "")]
    o += [box_shape((-FW - 0.1, 0.45, ZB - HL0 - 0.1), (FW + 0.1, 0.56, ZB + HL0 + 0.1), G),       # the draw chamber's floor
          box_shape((-FW - 0.1, FLOOR_Y - 0.08, ZB - HL0 - 0.1), (FW + 0.1, FLOOR_Y, ZB + HL0 + 0.1), G),       # the bin's floor
          box_shape((-PX0 - 0.02, 0.05, PZ0 + 0.4), (PX0 + 0.02, PAN_Y, PZ1), G),                  # the pan's
          tilt_box((PZ0, PAN_LIP), (PZ0 + 0.62, PAN_Y), PX1, 0.12, extra=G),
          box_shape((-PX1, 0.05, PZ0), (PX1, PAN_LIP - 0.12, PZ0 + 0.10), G),
          box_shape((-PX1, 0.05, PZ1), (PX1, PAN_FRONT, PZ1 + 0.10), G),
          tilt_box((FKNEE + 0.5, climb(FILL, FKNEE + 0.5)), (FHEAD[0], climb(FILL, FHEAD[0])), FWID / 2 + 0.15, 0.50),
          tilt_box((LKNEE + 0.6, climb(LOAD, LKNEE + 0.6)), (LHEAD[0], climb(LOAD, LHEAD[0])), LWID / 2 + 0.15, 0.55),
          box_shape((PANEL_X - 0.20, SLAB, 1.05), (PANEL_X - 0.04, 1.47, 3.65)),
          box_shape((1.70, 0.05, 3.40), (2.70, 1.45, 4.85), ", walk = true")]
    return o


def item_toml():
    sh = ",\n".join(shapes())
    panels = "".join('''
[[panel]]
name = "p_%s"
body = "frame"
at = [%.2f, %.2f, %.2f]
reach = 1.5
reach_up = 2.5
controls = ["%s"]%s
''' % (n, PANEL_X, PANEL_Y, z, dict(engine="switch", load="load", size="size", mat="mat")[n],
       '\nlead = "not switch.value"' if n == "engine" else "") for n, z in PANELS)
    return f'''# Big Dig storage bin v{VERSION}, built by tools/build_storage_bin.py. The item frame: +x left, +y up, +z forward, the origin
# on the ground. Dump into the low pan at the back; the fill belt lifts it into the bin, where the step script sells it.
# Load truck buys a load back and the truck belt pours it over the front. Nothing is stored in between.

name = "Big Dig Storage Bin"

[scripts]
step = "{ID}_step.luau"

[tune]
pay = {{ value = 1.0, min = 0.0, max = 20.0 }}       # what it pays, times the game's price a cubic metre
buy = {{ value = 1.0, min = 0.0, max = 20.0 }}       # what it charges, times the same price: under pay it would make money
calls = {{ value = 24, min = 1, max = 64 }}           # grains calls a tick, 8 grains each
log = {{ value = 1, min = 0, max = 1 }}

[model]
file = "{ID}.mesh"
rig = "{ID}_rig.toml"
walk = "{ID}.walk.toml"
axes = ["left", "up", "forward"]
color = [0.93, 0.62, 0.10]
trim = [0.20, 0.21, 0.23]

# The undercarriage, the first body: what drives.
[[body]]
name = "tracks"
part = "undercarriage"
mass = 14000
center_of_mass = [0.0, 0.40, {ZB:.1f}]
inertia_box = [{{ box = [2.0, 0.30, 3.0], at = [0.0, 0.40, {ZB:.1f}] }}]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 8 }}
gripped = false
shape = [
{box_shape((TX - 0.20, 0.18, ZB - TH), (TX + 0.20, 0.60, ZB + TH))},
{box_shape((-TX - 0.20, 0.18, ZB - TH), (-TX + 0.20, 0.60, ZB + TH))}
]

# The plant: set down on the ground to work, stood up on the tracks to travel.
[[body]]
name = "frame"
part = "frame"
drawn = "joint"
mass = {MASS}
center_of_mass = [0.0, 1.0, {ZB:.1f}]
inertia_box = [{{ box = [3.0, 2.0, 5.0], at = [0.0, 1.0, {ZB:.1f}] }}]
friction = 1.0
damping = {{ linear = 1.0, angular = 2.0 }}
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 10 }}
gripped = false
shape = [
{sh}
]

[[joint]]
name = "lift"
kind = "slider"
parent = "tracks"
child = "frame"
at = [0.0, 0.60, {ZB:.2f}]
axis = [0, 1, 0]
min = -0.10
max = {LIFT:.2f}
start = {LIFT:.2f}

[[ram]]
name = "lift_ram"
joint = "lift"
pump = "hand"
rate = 0.20

[[track_pair]]
name = "tracks"
x = {TX}
axle_y = {TR:.3f}
stations = {STATIONS}
spacing = {SPACING}
radius = {TR}
width = {TW}
seat = 0.002
friction = 1.0
keyed = 0.6
shear_gain = 0.5
wear = 2
flat_length = {SPACING}
longitudinal_friction = 2.0
lateral_friction = 0.8
rolling_resistance = 0.05
compact_depth = 0.4
ground_hold = 2.0
bearing_rows = true

[[engine]]
name = "engine"
run = "switch.value"
start_s = 2.0
idle_rpm = 900
rated_rpm = 1900
power = 400000
governor = {{ range = "range.position", range_rpm = [1300, 1600, 1900], load_rpm = 500, demand = "drive.push", demand_free = 0.3, demand_full = 0.75 }}

[[hydrostatic_drive]]
name = "drive"
engine = "engine"
tracks = "tracks"
left = "travel.left"
right = "travel.right"
brake = "park.value"
range = {{ share = "range.value" }}
rimpull = 350000
top_speed = {TOP_SPEED}
stroke_s = 1.0
brake_rise_s = 0.1
pivot_speed = 0.4
turn_speed = 0.3
load_sense = 1.0

[[seat]]
name = "stand"
body = "frame"
eye = [2.25, 3.10, 4.25]
fov_deg = 80
chase_focus = {{ body = "frame", at = [0.0, 2.0, {ZB:.1f}], up = 3.0 }}

[[control]]
name = "throttle"
label = "Throttle"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "-LS y"
stick = "-left y"

[[control]]
name = "steer"
label = "Steer"
kind = "axis"
ends = ["left", "right"]
key = "D / A"
pad = "LS x"
stick = "left x"

[[control]]
name = "brake"
label = "Brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.1, 0.4, 1.0]
start = 2

[[filter]]
name = "travel"
throttle = "throttle.value"
steer = "steer.value"

# 1 while the travel brake is on: set by the step script.
[[value]]
name = "park"

[[control]]
name = "switch"
label = "Engine"
kind = "toggle"
prompts = [
  {{ when = "switch.value", text = "stop the bin" }},
  {{ text = "start the bin and its fill belt" }},
]

[[control]]
name = "load"
label = "Load truck"
kind = "toggle"
prompts = [
  {{ when = ["not engine.running", "not load.value"], text = "start the engine to load a truck" }},
  {{ when = "load.value", text = "stop loading" }},
  {{ text = "load the truck under the belt" }},
]

[[control]]
name = "size"
label = "Load size"
kind = "press"
prompts = [{{ text = "change the load size" }}]

[[control]]
name = "mat"
label = "Material"
kind = "press"
prompts = [{{ text = "change the material to buy" }}]

# The chosen load size and material, kept by a save.
[[value]]
name = "size_pick"

[[value]]
name = "mat_pick"
{panels}
# The chamber under the bin, where the script lays what is bought: onto the truck belt.
[[intake]]
name = "draw"
body = "frame"
at = [0.0, 0.805, {ZB:.2f}]
half = [{FW + 0.02:.2f}, 0.255, {HL0 + 0.02:.2f}]
rate = 2000
onto = "load"

# The whole dump pan, and the heap over it: onto the fill belt.
[[intake]]
name = "pan"
body = "frame"
at = [0.0, 1.15, {(PZ0 + PZ1) / 2:.3f}]
half = [{PX1:.2f}, 0.87, {(PZ1 - PZ0) / 2:.3f}]
rate = {int(FSPEED * FAREA * 1000)}
onto = "fill"

[[belt]]
name = "fill"
body = "frame"
loop = "fill"
speed = {FSPEED}
area = {FAREA}
rider_lift = 0.05
hood = {{ front = 0.75, foot = -0.45 }}
drop = 0.6

[[belt]]
name = "load"
body = "frame"
loop = "load"
speed = {LSPEED}
area = {LAREA}
rider_lift = 0.05
hood = {{ front = 0.75, foot = -0.45 }}
drop = 0.8

[exhaust]
part = "frame"
at = [1.80, 2.60, 3.82]
aim = [0.0, 1.0, 0.0]

[[recovery]]
body = "frame"
side = "front"
at = [0.0, 0.25, {ZB + SZ + 0.05:.2f}]
through = [1.0, 0.0, 0.0]

[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.2
load_lift = 0.4
cylinders = 6
strokes = 4
ignition = "compression"
firing_order = [1, 5, 3, 6, 2, 4]
samples = [{{ file = "engine_medium_loader_1.wav", rpm = 651 }}, {{ file = "engine_crusher_1.wav", rpm = 1794 }}]
sample_gain = 0.71
sample_load_db = 3.0
start = {{ file = "rock_crush_start.wav", gain = 1.2, fade_s = 0.3 }}
'''


def rig_toml(info):
    out = ["# Big Dig storage bin's two belts, built by tools/build_storage_bin.py. Points are [z, y, 0].", ""]
    for nm, loop, tail, head, r, w in (("fill", FILL, FTAIL, FHEAD, FR, FWID), ("load", LOAD, LTAIL, LHEAD, LR, LWID)):
        pts, c, ang = loop
        L, cnt = info[nm]
        out += ["[loop.%s]" % nm, 'parts = ["frame"]', "points = [" + ", ".join("[%.5f, %.5f, 0]" % p for p in pts) + "]",
                "length = %.6f" % L, "segments = %d" % cnt, "thickness = 0.0200", "width = %.4f" % w, ""]
        for i in range(cnt):
            out += ["[[%s_segment]]" % nm, 'node = "%sb_%03d"' % (nm, i), "index = %d" % i, ""]
        sup = [(tail[0], tail[1], r, "plain")]
        sup += [(tail[0] + (c[1][0] - tail[0]) * k, c[0][1] - 0.07, 0.07, "idler") for k in (0.35, 0.7)]
        a = math.radians(ang)
        for k in (0.12, 0.27, 0.42, 0.57, 0.72, 0.87):
            z = c[1][0] + (c[2][0] - c[1][0]) * k
            y = c[1][1] + (c[2][1] - c[1][1]) * k
            sup.append((z + 0.07 * math.sin(a), y - 0.07 * math.cos(a), 0.07, "idler"))
        sup.append((head[0], head[1], r, "drive"))
        for z, y, rr, kind in sup:
            out += ["[[%s_support]]" % nm, "z = %.5f" % z, "y = %.5f" % y, "r = %.5f" % rr, 'kind = "%s"' % kind, ""]
        for e in ("tail", "head"):
            out += ["[[%s_pulley]]" % nm, 'node = "%s_%s"' % (nm, e), "radius_m = %.4f" % r, ""]
    return "\n".join(out)


STEP = open(os.path.join(HERE, 'storage_bin_step_v1.luau'), encoding='utf-8').read()


def main():
    global OUT
    if len(sys.argv) > 1:
        OUT = os.path.abspath(sys.argv[1])
    assert os.path.basename(OUT) == ID
    os.makedirs(OUT, exist_ok=True)
    roots, info = build_model()
    glb = os.path.join(OUT, ID + ".glb")
    tris, parts = write_glb(glb, roots)
    print("model %d triangles, %d parts; fill belt %.1f deg, truck belt %.1f deg; %d boxes"
          % (tris, parts, FILL[2], LOAD[2], len(shapes())))
    step = STEP % dict(clear=(math.hypot(LHEAD[0] - LKNEE, LHEAD[1] - LTAIL[1]) + LKNEE - LTAIL[0]) / LSPEED + 0.5,
                       hy=LHEAD[1] - 0.8, hz=LHEAD[0] + 0.45, x1=RW, y0=FLOOR_Y - 0.05, y1=RAIL_Y + 0.1, z0=ZB - HL1, z1=ZB + HL1, zb=ZB)
    item = item_toml()
    for txt in re.findall(r'text = "([^"]*)"', item):
        assert len(txt.encode()) <= 64, txt
    mod = 'format = 2\nid = "%s"\nname = "Big Dig Storage Bin"\nauthor = "Big Dig"\nversion = %d\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (ID, VERSION, ID, ID)
    for nm, text in {ID + ".toml": item, ID + "_rig.toml": rig_toml(info), ID + "_step.luau": step, "mod.toml": mod}.items():
        with open(os.path.join(OUT, nm), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
    for s in ("engine_medium_loader_1.wav", "engine_crusher_1.wav", "rock_crush_start.wav"):
        shutil.copyfile(os.path.join(CRUSHER, s), os.path.join(OUT, s))
    for cmd in ([sys.executable, "-I", os.path.join(KIT, "tools", "mod_build.py"), OUT],
                ["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT, "--skip", "^(fillb_|loadb_|fill_|load_|undercarriage)"]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        print((r.stdout + r.stderr).strip()[-900:])
        if r.returncode:
            sys.exit(1)
    os.remove(glb)


if __name__ == "__main__":
    main()
