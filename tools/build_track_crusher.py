r"""Build the Big Dig tracked crusher (mods\bigdig_track_crusher) from scratch: no outside model.

A tracked crusher with a LOW, WIDE input and a transport mode, on the game's own crusher rows (kit of 2026-12-20,
examples/wheeled_crusher):

  work mode       the plant sits down on its tracks; the two side wings and the rear flap fold down into a 4.8 m wide
                  funnel, its slot 0.80 m and its rim 1.25 m off the ground
  transport mode  the wings and flap fold up (3.1 m wide), then the plant lifts 0.5 m on the tracks for clearance

  [[container]] hopper   the funnel, its floor's mouth (a slot under a grizzly plate) draining into the chamber
  [[intake]] feed        the chamber under the slot: lays the loose material CRUSHED on the main belt
  [[jaw]] rock           takes the rock bodies that drop through the plate, breaks the big ones, chews onto main
  [[shaker]] shake       hops the rocks on the wings and floor toward the slot
  [[belt]] main          under the hopper, up through the crusher housing to its head over the stacker's chute
  [[intake]] transfer    the stacker's chute: lays what the main belt pours on the stacker
  [[belt]] stack         the 9 m output conveyor, on a hinge its ram raises and lowers (5 to 30 degrees)

Bodies: tracks (the undercarriage, first) <- slider lift <- frame (the plant) <- hinges: wing_l, wing_r, flap, stacker.
The engine starts from the panel's switch, as the game's crusher's does; every plant control is on that panel (a
seat's control reads 0 while nobody sits in it), so the plant runs with nobody aboard. The stand drives the tracks,
up to 12 m/s, with the excavators' auto parking brake.

Frames: the item's own, +x left, +y up, +z forward, the origin on the ground under the middle of the tracks; every
figure here is in WORK mode (the lift at 0, wings and flap at 0), which is what the file draws.

Run:  python tools\build_track_crusher.py
"""
import re
import math, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_paver import Part, write_glb, add, sub, mul, norm, cross   # the paver's GLB writer

KIT = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220")
CRUSHER = os.path.join(KIT, "examples", "wheeled_crusher")
DOZER = os.path.join(KIT, "examples", "crawler_dozer")
LOADER_TOOLS = os.path.join(ROOT, "reference", "DirtTownModLoader", "tools")
OUT = os.path.join(ROOT, "mods", "bigdig_track_crusher")

MOD_ID = ITEM = MESH = "bigdig_track_crusher"
VERSION = 7

# ---------------------------------------------------------------------------------------------------------------
# Dimensions (metres), work mode
TX, TW, TR = 1.30, 0.50, 0.30          # tracks: centre line, width, wheel radius
STATIONS, SPACING = 9, 0.56
T_HALF = SPACING * (STATIONS - 1) / 2  # 2.24

LIFT = 0.60                            # how far the plant rises for transport
FRAME_O = (0.0, 0.60, 0.0)             # the plant body's origin, the slider's anchor

FLOOR_Y = 0.66                         # the funnel's floor (the slot's plate top)
FW = 0.75                              # the floor's half width: the wings' hinges
RAIL_HW = 3.00                         # the wings' outer edge (v6: 2.40 -> 3.00, a 6 m wide input)
SIDE_H = 0.50                          # v6: the upright side boards over the wings' outer edges
KNEE_Y = FLOOR_Y + (RAIL_HW - FW) * math.tan(math.radians(10.0))     # the wings' outer edge height, at 10 degrees
RAIL_Y = KNEE_Y + SIDE_H               # the side boards' top
TALL_S = 1.0                           # the end boards stand SIDE_H tall over the wings' outer metre
WING_A = math.degrees(math.atan((KNEE_Y - FLOOR_Y) / (RAIL_HW - FW)))   # the wings' slope, about 12 degrees
WING_L = (RAIL_HW - FW) / math.cos(math.radians(WING_A))
WING_Z0, WING_Z1 = -3.55, 1.80         # the wings' length (they cover the flap's corners)
FRONT_Z, FRONT_LEAN = 1.50, 30.0       # the fixed front wall's foot and lean
CHUTE_Z, LIP_Z = -2.00, -3.50          # the rear flap's hinge and its lip
LIP_RISE = 0.0                         # v4: flat, so a truck's tipped bed hangs over it
FLAP_A = math.degrees(math.atan(LIP_RISE / (CHUTE_Z - LIP_Z)))          # about 20 degrees
FLAP_L = (CHUTE_Z - LIP_Z) / math.cos(math.radians(FLAP_A))
FLAP_HW = 0.72
FLAP_SEAL_HW = 0.74                    # v5: the flap's collision reaches under the hinge sills
SILL_X0 = 0.70                         # v5: the hinge sills, from the slot's edge out under the wings' hinges
GUSSET_X0, GUSSET_Z0, GUSSET_Z1 = 0.70, 1.40, 2.00
GUSSET_TOP = RAIL_Y + 0.25
PLATE_T = 0.06
MX = 0.70                              # the slot's half width
MZ0, MZ1 = -1.95, 1.40                 # the slot's rear and front ends
MZC, MZH = (MZ0 + MZ1) / 2, (MZ1 - MZ0) / 2
CH_Y, CH_T = 0.40, 0.06                # the chamber's floor top and thickness
WING_UP = 90.0 - WING_A                # folded: upright
FLAP_UP = 90.0 - FLAP_A

R_MAIN, R_STACK = 0.10, 0.15           # belt pulleys: centre to the belt's mid-line
MAIN_W, STACK_W = 0.90, 0.80
TAIL_Z = -1.90
KNEE_Z = 1.60
HOUSING_Z0, HOUSING_Z1 = 1.85, 4.10
PIVOT = (0.0, 0.92, 4.55)              # the stacker's hinge, at its tail pulley
A0 = 18.0                              # the stacker's angle at rest (joint 0)
STACK_L = 9.0
MAIN_HEAD = (4.62, 1.92)               # main belt's head pulley (z, y): over the stacker's chute
LIFT_MIN, LIFT_MAX = -13.0, 12.0       # the stacker's travel about its rest: 5 to 30 degrees

TRACKS_MASS, FRAME_MASS, WING_MASS, FLAP_MASS, STACK_MASS = 11000, 23000, 1900, 700, 3500
BTN_X, BTN_Y = -1.71, 0.95             # the three buttons, on a board under the stand's deck
BTN_MODE_Z, BTN_ENGINE_Z, BTN_CRUSH_Z, BTN_LOAD_Z = 2.05, 2.60, 3.15, 3.70   # 0.55 apart (panels need 0.5)
TOP_SPEED = 12.0                       # m/s, 10x the first build: it drives everywhere

YELLOW = (1.0, 1.0, 1.0)               # "paint": tinted by [model] color
DARK = (0.10, 0.10, 0.11)
STEEL = (0.55, 0.56, 0.58)
RUBBER = (0.07, 0.07, 0.07)
BLACK = (0.05, 0.05, 0.05)
GRILLE = (0.16, 0.16, 0.17)
RED = (0.75, 0.08, 0.06)
GREEN = (0.10, 0.65, 0.20)
AMBER = (0.95, 0.75, 0.10)
BLUE = (0.10, 0.35, 0.90)


# ---------------------------------------------------------------------------------------------------------------
# Small geometry
def stacker_axes(deg=A0):
    a = math.radians(deg)
    return (0.0, math.sin(a), math.cos(a)), (0.0, math.cos(a), -math.sin(a))     # along the belt, up off it


def on_stacker(s, h, x=0.0):
    d, n = stacker_axes()
    return add(add(add(PIVOT, mul(d, s)), mul(n, h)), (x, 0.0, 0.0))


def wing_axes(side):
    """side 1 the left wing (+x), -1 the right: u out along the plate, n up off it, in the item frame."""
    a = math.radians(WING_A)
    return (side * math.cos(a), math.sin(a), 0.0), (-side * math.sin(a), math.cos(a), 0.0)


def on_wing(side, s, h, z):
    u, n = wing_axes(side)
    return add(add((side * FW, FLOOR_Y, z), mul(u, s)), mul(n, h))


def flap_axes():
    a = math.radians(FLAP_A)
    return (0.0, math.sin(a), -math.cos(a)), (0.0, math.cos(a), math.sin(a))      # back along the flap, up off it


def on_flap(s, h, x=0.0):
    v, n = flap_axes()
    return add(add((x, FLOOR_Y, CHUTE_Z), mul(v, s)), mul(n, h))


# ---------------------------------------------------------------------------------------------------------------
# Belt loops, side view (z, y): the top run toward the head, round the head clockwise, back, round the tail
def arc(c, r, a0, a1, n):
    return [(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             c[1] + r * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def line_meet(p, d, q, e):
    den = d[0] * e[1] - d[1] * e[0]
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / den
    return (p[0] + d[0] * t, p[1] + d[1] * t)


def belt_loop(tail_c, head_c, r, knee_z=None):
    top_y = tail_c[1] + r
    corners = [(tail_c[0], top_y)]
    if knee_z is not None:
        corners.append((knee_z, top_y))
    k = corners[-1]
    v = (head_c[0] - k[0], head_c[1] - k[1])
    a = math.atan2(v[1], v[0]) - math.asin(r / math.hypot(*v))
    corners.append((head_c[0] - r * math.sin(a), head_c[1] + r * math.cos(a)))
    a_deg = math.degrees(a)
    pts = list(corners[:-1])
    pts += arc(head_c, r, 90 + a_deg, a_deg - 90, 14)
    segs = []
    for p, q in zip(corners[:-1], corners[1:]):
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        d = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
        segs.append(((p[0] + 2 * r * d[1], p[1] - 2 * r * d[0]), d))
    for i in range(len(segs) - 1, 0, -1):
        pts.append(line_meet(segs[i - 1][0], segs[i - 1][1], segs[i][0], segs[i][1]))
    pts += arc(tail_c, r, -90, -270, 12)[:-1]
    clean = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 1e-4:
            clean.append(p)
    if math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-4:
        clean.pop()
    return clean, corners, a_deg


def loop_length(pts):
    return sum(math.hypot(pts[(i + 1) % len(pts)][0] - pts[i][0], pts[(i + 1) % len(pts)][1] - pts[i][1])
               for i in range(len(pts)))


def loop_at(pts, s):
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        if s <= L:
            t = s / L
            return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        s -= L
    return pts[0]


MAIN_TAIL = (TAIL_Z, CH_Y + 0.03 - R_MAIN)


def main_loop():
    return belt_loop(MAIN_TAIL, MAIN_HEAD, R_MAIN, KNEE_Z)


def stack_loop():
    d, _ = stacker_axes()
    head = add(PIVOT, mul(d, STACK_L))
    return belt_loop((PIVOT[2], PIVOT[1]), (head[2], head[1]), R_STACK)


RAM_BASE = (0.0, 0.62, 3.95)           # the stacker ram's pins: on the frame under the housing's front ...
RAM_END = on_stacker(3.2, -0.30)       # ... and under the stacker 3.2 m out
RAM_BARREL = 2.0


# ---------------------------------------------------------------------------------------------------------------
# The model
def build_model():
    P = "paint"

    # -- the undercarriage: track frames, cross beams and the four lift rams' barrels (the tracks are the game's)
    under = Part("undercarriage")
    for sx in (1, -1):
        under.span("dark", DARK, (sx * TX - 0.22, 0.20, -T_HALF - 0.05), (sx * TX + 0.22, 0.62, T_HALF + 0.05))
        under.span(P, YELLOW, (sx * TX - 0.25, 0.62, -T_HALF + 0.2), (sx * TX + 0.25, 0.66, T_HALF - 0.2))
        for z in (-1.75, 1.75):
            under.cyl(P, YELLOW, (sx * 0.93, 0.18, z), (sx * 0.93, 0.58, z), 0.10, seg=14)    # under the rails in work mode
            under.span(P, YELLOW, (sx * 0.86, 0.42, z - 0.12), (sx * 1.10, 0.52, z + 0.12))
    for z0, z1 in ((-2.50, -2.20), (2.00, 2.35)):
        under.span(P, YELLOW, (-1.10, 0.42, z0), (1.10, 0.58, z1))

    # -- the plant
    frame = Part("frame", FRAME_O)
    # lift ram rods (chrome) out of the undercarriage's barrels into the frame's rails
    for sx in (1, -1):
        for z in (-1.75, 1.75):
            frame.cyl("steel", (0.85, 0.86, 0.88), (sx * 0.93, 0.58, z), (sx * 0.93, -0.05, z), 0.06, seg=12, caps=False)   # still in the barrel when raised
    # side rails, the chamber, the floor strips, the grizzly bars
    for sx in (1, -1):
        frame.span(P, YELLOW, (sx * 0.80, 0.44, -2.30), (sx * 1.04, 0.60, 4.85))
        frame.span(P, YELLOW, (sx * 0.70, CH_Y, MZ0 - 0.08), (sx * 0.80, FLOOR_Y - PLATE_T, MZ1 + 0.08))
        frame.span("steel", STEEL, (sx * MX, FLOOR_Y - PLATE_T, MZ0), (sx * (FW + 0.05), FLOOR_Y, MZ1))
    frame.span("dark", DARK, (-0.80, CH_Y - CH_T, MZ0 - 0.08), (0.80, CH_Y, MZ1 + 0.08))
    frame.span(P, YELLOW, (-0.70, CH_Y, MZ0 - 0.08), (0.70, FLOOR_Y - PLATE_T, MZ0))
    frame.span("steel", STEEL, (-(FW + 0.05), FLOOR_Y - 0.12, CHUTE_Z - 0.02), (FW + 0.05, FLOOR_Y, MZ0))
    frame.span("steel", STEEL, (-(FW + 0.05), FLOOR_Y - 0.12, MZ1), (FW + 0.05, FLOOR_Y, FRONT_Z))
    for i in range(8):
        x = -MX + 0.06 + (2 * MX - 0.12) * i / 7
        frame.span("dark", DARK, (x - 0.025, FLOOR_Y - PLATE_T, MZ0), (x + 0.025, FLOOR_Y - 0.005, MZ1))
    for z in (MZ0 + 0.85, MZC, MZ1 - 0.85):
        frame.span("dark", DARK, (-MX, FLOOR_Y - PLATE_T - 0.02, z - 0.03), (MX, FLOOR_Y - PLATE_T + 0.02, z + 0.03))
    # the hinge tubes the wings and the flap turn on
    for sx in (1, -1):
        frame.cyl("steel", STEEL, (sx * FW, FLOOR_Y - 0.04, WING_Z0), (sx * FW, FLOOR_Y - 0.04, WING_Z1), 0.05, seg=10)
    frame.cyl("steel", STEEL, (FLAP_HW, FLOOR_Y - 0.04, CHUTE_Z), (-FLAP_HW, FLOOR_Y - 0.04, CHUTE_Z), 0.05, seg=10)
    # v5: the seals along the wings' hinges (the flap's edges and the floor's front corners leaked) and the gussets
    # closing the front wall's ends to the hinges
    for sx in (1, -1):
        frame.span(P, YELLOW, (sx * SILL_X0, FLOOR_Y - 0.06, WING_Z0), (sx * (FW + 0.05), FLOOR_Y - 0.002, WING_Z1))
        frame.span(P, YELLOW, (sx * GUSSET_X0, FLOOR_Y, GUSSET_Z0), (sx * FW, GUSSET_TOP, GUSSET_Z1))
    # the front wall, leaning forward
    fl = math.radians(FRONT_LEAN)
    wall_h = (RAIL_Y + 0.25 - FLOOR_Y) / math.cos(fl)
    wall_c = (0.0, FLOOR_Y + (RAIL_Y + 0.25 - FLOOR_Y) / 2, FRONT_Z + 0.04 + (RAIL_Y + 0.25 - FLOOR_Y) / 2 * math.tan(fl))
    wall_ax = ((1, 0, 0), (0, math.cos(fl), math.sin(fl)), (0, -math.sin(fl), math.cos(fl)))
    frame.box(P, YELLOW, wall_c, (0.72, wall_h / 2, 0.04), wall_ax)
    # the crusher housing, its feed hood and flywheels
    frame.span(P, YELLOW, (-0.80, 0.76, HOUSING_Z0), (0.80, 2.45, HOUSING_Z1))
    frame.span("dark", DARK, (-0.82, 2.45, HOUSING_Z0 + 0.08), (0.82, 2.60, HOUSING_Z1 - 0.10))
    for sx, nm in ((1, "flywheel_l"), (-1, "flywheel_r")):
        c = (sx * 0.88, 1.75, 2.95)
        f = Part(nm, c, frame)
        f.cyl("dark", DARK, (sx * 0.82, c[1], c[2]), (sx * 0.94, c[1], c[2]), 0.60, seg=28)
        f.cyl("steel", STEEL, (sx * 0.80, c[1], c[2]), (sx * 0.97, c[1], c[2]), 0.14, seg=16)
        for k in range(3):
            a = math.radians(60 * k)
            f.box(P, YELLOW, (sx * 0.955, c[1], c[2]), (0.012, 0.05, 0.53),
                  ((1, 0, 0), (0, math.cos(a), -math.sin(a)), (0, math.sin(a), math.cos(a))))
    # the front frame out to the stacker's hinge, its lugs and pin
    frame.span(P, YELLOW, (-0.75, 0.48, HOUSING_Z1), (0.75, 0.62, 4.85))
    for sx in (1, -1):
        frame.span(P, YELLOW, (sx * 0.58, 0.62, 4.25), (sx * 0.70, PIVOT[1] + 0.15, 4.85))
    frame.cyl("steel", STEEL, (0.72, PIVOT[1], PIVOT[2]), (-0.72, PIVOT[1], PIVOT[2]), 0.07, seg=12)
    # the power pack on the left, grille and stack
    frame.span(P, YELLOW, (0.85, 0.80, 1.95), (1.55, 2.25, 3.95))
    frame.span("dark", GRILLE, (1.551, 1.05, 2.20), (1.56, 2.00, 3.70))
    frame.span("dark", DARK, (0.85, 2.25, 2.00), (1.55, 2.31, 3.90))
    frame.cyl("steel", STEEL, (1.20, 2.31, 3.45), (1.20, 2.95, 3.45), 0.08, seg=12)
    # the operator's stand on the right: deck, rails, ladder, the control box and its lamps
    frame.span("steel", STEEL, (-1.65, 1.10, 1.95), (-0.85, 1.18, 3.95))
    for z in (1.97, 3.93):
        frame.span(P, YELLOW, (-1.65, 1.18, z - 0.02), (-1.61, 2.20, z + 0.02))
    frame.span(P, YELLOW, (-1.65, 2.16, 1.95), (-1.61, 2.20, 3.95))
    frame.span(P, YELLOW, (-1.65, 1.68, 1.95), (-1.61, 1.71, 3.95))
    for k in range(4):
        y = 0.30 + 0.24 * k
        frame.span("steel", STEEL, (-1.70, y, 3.98), (-1.30, y + 0.04, 4.18))
    frame.span("dark", DARK, (-1.32, 1.18, 2.40), (-0.92, 2.25, 2.72))
    # the button board under the stand's deck: Transport mode (amber), Engine (red), Crusher (green), Load-out (blue)
    frame.span("dark", DARK, (BTN_X + 0.01, BTN_Y - 0.17, BTN_MODE_Z - 0.23), (BTN_X + 0.05, 1.10, BTN_LOAD_Z + 0.23))
    for z, col in ((BTN_MODE_Z, AMBER), (BTN_ENGINE_Z, RED), (BTN_CRUSH_Z, GREEN), (BTN_LOAD_Z, BLUE)):
        frame.span(P, YELLOW, (BTN_X - 0.03, BTN_Y - 0.13, z - 0.13), (BTN_X + 0.01, BTN_Y + 0.13, z + 0.13))
        frame.cyl("lamp", col, (BTN_X - 0.03, BTN_Y, z), (BTN_X - 0.08, BTN_Y, z), 0.075, seg=16)

    # the main belt
    pts, corners, a_main = main_loop()
    for nm, c in (("main_tail", MAIN_TAIL), ("main_head", MAIN_HEAD)):
        p = Part(nm, (0.0, c[1], c[0]), frame)
        p.cyl("steel", STEEL, (MAIN_W / 2 + 0.03, c[1], c[0]), (-MAIN_W / 2 - 0.03, c[1], c[0]), R_MAIN - 0.012, seg=16)
    main_len = loop_length(pts)
    main_n = int(round(main_len / 0.10))
    for i in range(main_n):
        z, y = loop_at(pts, main_len * i / main_n)
        Part("mbelt_%03d" % i, (0.0, y, z), frame).span("rubber", RUBBER, (-MAIN_W / 2, y - 0.01, z - 0.048), (MAIN_W / 2, y + 0.01, z + 0.048))
    for sx in (1, -1):
        frame.span("steel", STEEL, (sx * (MAIN_W / 2 + 0.03), MAIN_HEAD[1] - 0.45, HOUSING_Z1), (sx * (MAIN_W / 2 + 0.07), MAIN_HEAD[1] + 0.35, MAIN_HEAD[0] + 0.25))
    frame.span("dark", DARK, (-(MAIN_W / 2 + 0.07), MAIN_HEAD[1] + 0.30, HOUSING_Z1), (MAIN_W / 2 + 0.07, MAIN_HEAD[1] + 0.36, MAIN_HEAD[0] + 0.55))

    # the stacker ram's base and barrel on the frame
    base = Part("lift_base", RAM_BASE, frame)
    base.span(P, YELLOW, add(RAM_BASE, (-0.10, -0.10, -0.10)), add(RAM_BASE, (0.10, 0.06, 0.10)))
    Part("lift_barrel", RAM_BASE, frame).cyl(P, YELLOW, RAM_BASE, add(RAM_BASE, (0, 0, RAM_BARREL)), 0.09, seg=14)

    # -- the wings: plates sloping up and out, a ribbed underside, a front cheek, the little upright lip
    wings = []
    for side, nm in ((1, "wing_l"), (-1, "wing_r")):
        w = Part(nm, (side * FW, FLOOR_Y, 0.0))
        u, n = wing_axes(side)
        ax = (u, n, cross(u, n))      # right-handed, so the faces wind outward
        zc, zh = (WING_Z0 + WING_Z1) / 2, (WING_Z1 - WING_Z0) / 2
        w.box("steel", STEEL, on_wing(side, WING_L / 2, -0.03, zc), (WING_L / 2, 0.03, zh), ax)
        for z in (WING_Z0 + 0.3, -1.6, 0.0, WING_Z1 - 0.3):
            w.box(P, YELLOW, on_wing(side, WING_L / 2, -0.12, z), (WING_L / 2 - 0.05, 0.06, 0.05), ax)
        w.box(P, YELLOW, on_wing(side, WING_L / 2, 0.20, WING_Z1 - 0.03), (WING_L / 2, 0.20, 0.03), ax)
        w.box(P, YELLOW, on_wing(side, WING_L + 0.03, SIDE_H / 2 - 0.04, zc), (0.03, SIDE_H / 2 + 0.04, zh), ax)
        for z in (WING_Z1 - 0.03, WING_Z0 + 0.03):      # the end boards' tall outer metre, front and rear
            w.box(P, YELLOW, on_wing(side, WING_L - TALL_S / 2, SIDE_H / 2, z), (TALL_S / 2, SIDE_H / 2, 0.03), ax)
        for i in range(8):     # warning stripes along the side board's top
            z0 = WING_Z0 + i * (WING_Z1 - WING_Z0) / 8
            w.box("dark" if i % 2 else P, BLACK if i % 2 else YELLOW, on_wing(side, WING_L + 0.065, SIDE_H - 0.10, z0 + zh / 8),
                  (0.006, 0.10, zh / 8), ax)
        wings.append(w)

    # -- the rear flap: a plate sloping up and back to the lip, its ribs and a striped lip
    flap = Part("flap", (0.0, FLOOR_Y, CHUTE_Z))
    v, n = flap_axes()
    fax = ((1, 0, 0), n, cross((1, 0, 0), n))
    flap.box("steel", STEEL, on_flap(FLAP_L / 2, -0.03), (FLAP_HW, 0.03, FLAP_L / 2), fax)
    for x in (-0.55, 0.0, 0.55):
        flap.box(P, YELLOW, on_flap(FLAP_L / 2, -0.12, x), (0.05, 0.06, FLAP_L / 2 - 0.05), fax)
    for i in range(6):
        x0 = -FLAP_HW + i * 2 * FLAP_HW / 6
        flap.box("dark" if i % 2 else P, BLACK if i % 2 else YELLOW, on_flap(FLAP_L + 0.03, 0.06, x0 + FLAP_HW / 6),
                 (FLAP_HW / 6, 0.10, 0.03), fax)

    # -- the stacker
    d, n = stacker_axes()
    st = Part("stacker", PIVOT)
    ax = ((1, 0, 0), n, d)
    mid = on_stacker(STACK_L / 2, -0.05)
    for sx in (1, -1):
        st.box(P, YELLOW, add(mid, (sx * (STACK_W / 2 + 0.08), 0, 0)), (0.04, 0.18, STACK_L / 2 + 0.35), ax)
    s = 0.5
    while s < STACK_L - 0.3:
        st.box(P, YELLOW, on_stacker(s, -R_STACK - 0.04), (STACK_W / 2 + 0.12, 0.03, 0.04), ax)
        st.cyl("steel", STEEL, on_stacker(s, -0.06, STACK_W / 2), on_stacker(s, -0.06, -STACK_W / 2), 0.055, seg=10)
        s += 1.0
    for sx in (1, -1):
        st.box("steel", STEEL, on_stacker(0.35, R_STACK + 0.30, sx * (STACK_W / 2 + 0.03)), (0.025, 0.30, 0.70), ax)
    st.box("steel", STEEL, on_stacker(-0.33, R_STACK + 0.30), (STACK_W / 2 + 0.05, 0.30, 0.025), ax)
    st.box("dark", DARK, on_stacker(STACK_L - 0.05, R_STACK + 0.25), (STACK_W / 2 + 0.10, 0.03, 0.40), ax)
    spts, _, _ = stack_loop()
    head = add(PIVOT, mul(d, STACK_L))
    for nm, c in (("stack_tail", PIVOT), ("stack_head", head)):
        Part(nm, c, st).cyl("steel", STEEL, (STACK_W / 2 + 0.03, c[1], c[2]), (-STACK_W / 2 - 0.03, c[1], c[2]), R_STACK - 0.012, seg=16)
    stack_len = loop_length(spts)
    stack_n = int(round(stack_len / 0.10))
    for i in range(stack_n):
        z, y = loop_at(spts, stack_len * i / stack_n)
        Part("sbelt_%03d" % i, (0.0, y, z), st).span("rubber", RUBBER, (-STACK_W / 2, y - 0.01, z - 0.048), (STACK_W / 2, y + 0.01, z + 0.048))
    end = Part("lift_end", RAM_END, st)
    end.span(P, YELLOW, add(RAM_END, (-0.10, -0.06, -0.10)), add(RAM_END, (0.10, 0.12, 0.10)))
    Part("lift_rod", RAM_END, st).cyl("steel", (0.85, 0.86, 0.88), RAM_END, add(RAM_END, (0, 0, 1.0)), 0.055, seg=12, caps=False)

    info = dict(main=(pts, corners, a_main, main_len, main_n), stack=(spts, stack_len, stack_n))
    return [under, frame, wings[0], wings[1], flap, st], info


# ---------------------------------------------------------------------------------------------------------------
# The item
def box_shape(lo, hi, extra=""):
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    h = [(b - a) / 2 for a, b in zip(lo, hi)]
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f]%s }" % (*h, *c, extra)


def rot_shape(c, h, rot, extra=""):
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f], rot_deg = [%.2f, 0, %.2f]%s }" % (*h, *c, rot[0], rot[1], extra)


def v3(p):
    return "[%.3f, %.3f, %.3f]" % tuple(p)


def item_toml(info):
    G = ", grains = true"
    NG = ", ground = false"
    tracks_shapes = [
        box_shape((TX - 0.22, 0.20, -T_HALF), (TX + 0.22, 0.66, T_HALF)),
        box_shape((-TX - 0.22, 0.20, -T_HALF), (-TX + 0.22, 0.66, T_HALF)),
        box_shape((-1.10, 0.42, -2.50), (1.10, 0.58, -2.20)),
        box_shape((-1.10, 0.42, 2.00), (1.10, 0.58, 2.35)),
    ]
    fl = FRONT_LEAN
    wall_c = (0.0, FLOOR_Y + (RAIL_Y + 0.25 - FLOOR_Y) / 2, FRONT_Z + 0.04 + (RAIL_Y + 0.25 - FLOOR_Y) / 2 * math.tan(math.radians(fl)))
    wall_h = (RAIL_Y + 0.25 - FLOOR_Y) / math.cos(math.radians(fl))
    frame_shapes = [
        # the floor strips round the slot (the wings and the flap are the funnel's slopes)
        box_shape((MX, FLOOR_Y - PLATE_T, MZ0), (FW + 0.05, FLOOR_Y, MZ1), G),
        box_shape((-(FW + 0.05), FLOOR_Y - PLATE_T, MZ0), (-MX, FLOOR_Y, MZ1), G),
        box_shape((-(FW + 0.05), FLOOR_Y - 0.12, CHUTE_Z - 0.02), (FW + 0.05, FLOOR_Y, MZ0), G),
        box_shape((-(FW + 0.05), FLOOR_Y - 0.12, MZ1), (FW + 0.05, FLOOR_Y, FRONT_Z), G),
        # v5: the hinge sills the length of the wings, and the gussets from the front wall's ends to the hinges
        box_shape((SILL_X0, FLOOR_Y - 0.06, WING_Z0), (FW + 0.05, FLOOR_Y, WING_Z1), G),
        box_shape((-(FW + 0.05), FLOOR_Y - 0.06, WING_Z0), (-SILL_X0, FLOOR_Y, WING_Z1), G),
        box_shape((GUSSET_X0, FLOOR_Y, GUSSET_Z0), (FW, GUSSET_TOP, GUSSET_Z1), G),
        box_shape((-FW, FLOOR_Y, GUSSET_Z0), (-GUSSET_X0, GUSSET_TOP, GUSSET_Z1), G),
        # the grizzly plate over the slot: rocks and grains drop through it, the walker stands on it
        box_shape((-MX, FLOOR_Y - PLATE_T, MZ0), (MX, FLOOR_Y, MZ1), ', grains = true, passes = ["rocks", "grains"], walk = true'),
        # the front wall, leaning forward
        rot_shape(wall_c, (0.72, wall_h / 2, 0.04), (fl, 0), G),
        # the chamber under the slot
        box_shape((-0.80, CH_Y - CH_T, MZ0 - 0.08), (0.80, CH_Y, MZ1 + 0.08), G),
        box_shape((0.70, CH_Y, MZ0 - 0.08), (0.80, FLOOR_Y - PLATE_T, MZ1 + 0.08), G),
        box_shape((-0.80, CH_Y, MZ0 - 0.08), (-0.70, FLOOR_Y - PLATE_T, MZ1 + 0.08), G),
        box_shape((-0.70, CH_Y, MZ0 - 0.08), (0.70, FLOOR_Y - PLATE_T, MZ0), G),
        box_shape((-0.70, CH_Y, MZ1), (0.70, FLOOR_Y - PLATE_T, MZ1 + 0.08), G),
        # the side rails, the housing, the front frame, the power pack, the stand and its control box
        box_shape((0.80, 0.44, -2.30), (1.04, 0.60, 4.85)),
        box_shape((-1.04, 0.44, -2.30), (-0.80, 0.60, 4.85)),
        box_shape((-0.80, 0.76, HOUSING_Z0), (0.80, 2.60, HOUSING_Z1)),
        box_shape((-0.75, 0.48, HOUSING_Z1), (0.75, 0.62, 4.85)),
        box_shape((0.85, 0.80, 1.95), (1.55, 2.31, 3.95)),
        box_shape((-1.65, 1.10, 1.95), (-0.85, 1.18, 3.95), ", walk = true"),
        box_shape((-1.32, 1.18, 2.40), (-0.92, 2.25, 2.72)),
    ]

    def wing_shapes(side):
        zc, zh = (WING_Z0 + WING_Z1) / 2, (WING_Z1 - WING_Z0) / 2
        rz = side * WING_A
        return [
            rot_shape(on_wing(side, WING_L / 2, -0.03, zc), (WING_L / 2, 0.03, zh), (0, rz), NG + G + ", walk = true"),
            rot_shape(on_wing(side, WING_L / 2, 0.20, WING_Z1 - 0.03), (WING_L / 2, 0.20, 0.03), (0, rz), NG + G),
            rot_shape(on_wing(side, WING_L + 0.03, SIDE_H / 2 - 0.04, zc), (0.03, SIDE_H / 2 + 0.04, zh), (0, rz), NG + G),
            rot_shape(on_wing(side, WING_L - TALL_S / 2, SIDE_H / 2, WING_Z1 - 0.03), (TALL_S / 2, SIDE_H / 2, 0.03), (0, rz), NG + G),
            rot_shape(on_wing(side, WING_L - TALL_S / 2, SIDE_H / 2, WING_Z0 + 0.03), (TALL_S / 2, SIDE_H / 2, 0.03), (0, rz), NG + G),
        ]

    flap_shapes = [rot_shape(on_flap(FLAP_L / 2, -0.03), (FLAP_SEAL_HW, 0.03, FLAP_L / 2), (FLAP_A, 0), NG + G + ", walk = true"),
                   rot_shape(on_flap(FLAP_L + 0.03, 0.06), (FLAP_HW, 0.10, 0.03), (FLAP_A, 0), NG + G)]
    stack_shapes = [
        rot_shape(on_stacker(STACK_L / 2, -0.05), (STACK_W / 2 + 0.12, 0.18, STACK_L / 2 + 0.35), (-A0, 0), NG),
        rot_shape(on_stacker(0.35, R_STACK + 0.03), (STACK_W / 2 + 0.03, 0.02, 0.68), (-A0, 0), NG + G),
        rot_shape(on_stacker(0.35, R_STACK + 0.30, STACK_W / 2 + 0.03), (0.025, 0.30, 0.70), (-A0, 0), NG + G),
        rot_shape(on_stacker(0.35, R_STACK + 0.30, -(STACK_W / 2 + 0.03)), (0.025, 0.30, 0.70), (-A0, 0), NG + G),
        rot_shape(on_stacker(-0.33, R_STACK + 0.30), (STACK_W / 2 + 0.05, 0.30, 0.025), (-A0, 0), NG + G),
    ]
    stack_mid = on_stacker(STACK_L / 2, 0.0)
    lo_pt, hi_pt = on_stacker(-0.30, R_STACK), on_stacker(1.0, R_STACK)
    t_lo = (-(STACK_W / 2), lo_pt[1] - 0.05, lo_pt[2] - 0.05)
    t_hi = (STACK_W / 2, hi_pt[1] + 0.60, hi_pt[2])
    t_at = [(a + b) / 2 for a, b in zip(t_lo, t_hi)]
    t_half = [(b - a) / 2 for a, b in zip(t_lo, t_hi)]
    eye = (-1.25, 1.18 + 1.65, 2.30)
    wl_mid = on_wing(1, WING_L / 2, 0, (WING_Z0 + WING_Z1) / 2)
    wr_mid = on_wing(-1, WING_L / 2, 0, (WING_Z0 + WING_Z1) / 2)
    hits = ", ".join('"track_hit_%d.wav"' % i for i in range(1, 25))
    j = "\n".join
    return f'''# Big Dig tracked crusher v{VERSION}: a low, wide-input tracked crusher on the game's own crusher rows, with a transport
# mode. Built by tools/build_track_crusher.py. The item frame: +x left, +y up, +z forward, the origin on the ground under
# the middle of the tracks; the file draws WORK mode (the plant down on its tracks, the wings and flap folded down).
#
# Work: material tipped or dumped into the funnel (the wings, the rear flap and the floor) drains through the slot under
# the grizzly plate into the chamber, where the feed intake lays it crushed on the main belt; rocks dropping through the
# plate are taken by the jaw, a big one broken first. The main belt climbs through the housing and pours onto the
# stacker's chute; the transfer intake lays it on the stacker, which pours it off its head.
# Transport: the wings and flap fold up, then the plant rises {LIFT:.2f} m on its four lift rams.

name = "Big Dig Tracked Crusher"

[scripts]
step = "{MESH}_step.luau"
render = "{MESH}_render.luau"

[tune]
spin_up = {{ value = 4.0, min = 0.1, max = 30.0 }}        # s the plant takes to full run, and to stop
jaw_rpm = {{ value = 280, min = 1, max = 2000 }}          # the flywheels' revs at full run
stacker_rate = {{ value = 1.0, min = 0.1, max = 1.0 }}    # share of the stacker ram's rate at a full lever

[model]
file = "{MESH}.mesh"
rig = "{MESH}_rig.toml"
walk = "{MESH}.walk.toml"
axes = ["left", "up", "forward"]
color = [1.0, 0.804, 0.067]
trim = [0.19, 0.19, 0.19]
station_color = [0.16, 0.16, 0.17]

# The undercarriage: the tracks' frames and cross beams, the lift rams' barrels.
[[body]]
name = "tracks"
part = "undercarriage"
mass = {TRACKS_MASS}
center_of_mass = [0.0, 0.45, 0.0]
inertia_box = [1.50, 0.30, 2.60]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 8 }}
gripped = false
shape = [
{j(s + "," for s in tracks_shapes)[:-1]}
]

# The plant, on its four lift rams.
[[body]]
name = "frame"
part = "frame"
origin = {v3(FRAME_O)}
drawn = "joint"
mass = {FRAME_MASS}
center_of_mass = [0.0, 1.20, 0.80]
inertia_box = [{{ box = [1.20, 0.80, 3.40], at = [0.0, 1.20, 1.00] }}]
friction = 0.6
damping = {{ linear = 0.05, angular = 0.3 }}
sleeps = false
solver = {{ velocity_steps = 40, position_steps = 8 }}
gripped = false
shape = [
{j(s + "," for s in frame_shapes)[:-1]}
]

[[body]]
name = "wing_l"
part = "wing_l"
origin = {v3((FW, FLOOR_Y, 0.0))}
drawn = "joint"
mass = {WING_MASS}
center_of_mass = {v3(wl_mid)}
inertia_box = [{{ box = [{WING_L / 2:.3f}, 0.10, {(WING_Z1 - WING_Z0) / 2:.3f}], at = {v3(wl_mid)}, rot_deg = [0, 0, {WING_A:.2f}] }}]
sleeps = false
gripped = false
shape = [
{j(s + "," for s in wing_shapes(1))[:-1]}
]

[[body]]
name = "wing_r"
part = "wing_r"
origin = {v3((-FW, FLOOR_Y, 0.0))}
drawn = "joint"
mass = {WING_MASS}
center_of_mass = {v3(wr_mid)}
inertia_box = [{{ box = [{WING_L / 2:.3f}, 0.10, {(WING_Z1 - WING_Z0) / 2:.3f}], at = {v3(wr_mid)}, rot_deg = [0, 0, {-WING_A:.2f}] }}]
sleeps = false
gripped = false
shape = [
{j(s + "," for s in wing_shapes(-1))[:-1]}
]

[[body]]
name = "flap"
part = "flap"
origin = {v3((0.0, FLOOR_Y, CHUTE_Z))}
drawn = "joint"
mass = {FLAP_MASS}
center_of_mass = {v3(on_flap(FLAP_L / 2, 0))}
inertia_box = [{{ box = [{FLAP_HW:.3f}, 0.10, {FLAP_L / 2:.3f}], at = {v3(on_flap(FLAP_L / 2, 0))}, rot_deg = [{FLAP_A:.2f}, 0, 0] }}]
sleeps = false
gripped = false
shape = [
{j(s + "," for s in flap_shapes)[:-1]}
]

[[body]]
name = "stacker"
part = "stacker"
origin = {v3(PIVOT)}
drawn = "joint"
mass = {STACK_MASS}
center_of_mass = {v3(on_stacker(4.2, -0.05))}
inertia_box = [{{ box = [{STACK_W / 2 + 0.12:.3f}, 0.25, {STACK_L / 2 + 0.3:.3f}], at = {v3(stack_mid)}, rot_deg = [{-A0:.1f}, 0, 0] }}]
damping = {{ linear = 0.05, angular = 1.0 }}
sleeps = false
gripped = false
shape = [
{j(s + "," for s in stack_shapes)[:-1]}
]

# The plant's lift: 0 sat down on the tracks (work), {LIFT:.2f} up (transport, where a new one is built).
[[joint]]
name = "lift"
kind = "slider"
parent = "tracks"
child = "frame"
at = {v3(FRAME_O)}
axis = [0, 1, 0]
min = 0
max = {LIFT:.2f}
start = {LIFT:.2f}

# The wings and the flap: 0 folded down (work), up to upright (transport).
[[joint]]
name = "wing_l"
kind = "hinge"
parent = "frame"
child = "wing_l"
at = {v3((FW, FLOOR_Y, 0.0))}
axis = [0, 0, 1]
min_deg = 0
max_deg = {WING_UP + 2:.1f}
start_deg = {WING_UP:.1f}

[[joint]]
name = "wing_r"
kind = "hinge"
parent = "frame"
child = "wing_r"
at = {v3((-FW, FLOOR_Y, 0.0))}
axis = [0, 0, -1]
min_deg = 0
max_deg = {WING_UP + 2:.1f}
start_deg = {WING_UP:.1f}

[[joint]]
name = "flap"
kind = "hinge"
parent = "frame"
child = "flap"
at = {v3((0.0, FLOOR_Y, CHUTE_Z))}
axis = [1, 0, 0]
min_deg = 0
max_deg = {FLAP_UP + 2:.1f}
start_deg = {FLAP_UP:.1f}

# The stacker's hinge at its tail pulley: + raises it. At 0 it stands at {A0:.0f} degrees.
[[joint]]
name = "stacker"
kind = "hinge"
parent = "frame"
child = "stacker"
at = {v3(PIVOT)}
axis = [-1, 0, 0]
min_deg = {LIFT_MIN:.0f}
max_deg = {LIFT_MAX:.0f}
start_deg = 0

# Every ram a hand ram the step script asks: the lift and the folds only while the engine runs.
[[ram]]
name = "lift_ram"
joint = "lift"
pump = "hand"
rate = 0.08

[[ram]]
name = "wing_l_ram"
joint = "wing_l"
pump = "hand"
rate_deg = 18

[[ram]]
name = "wing_r_ram"
joint = "wing_r"
pump = "hand"
rate_deg = 18

[[ram]]
name = "flap_ram"
joint = "flap"
pump = "hand"
rate_deg = 18

[[ram]]
name = "stacker_ram"
joint = "stacker"
pump = "hand"
rate_deg = 3.0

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
ground_hold = 2.0     # the game's excavator's: each station holds the ground as it starts to lift (no rocking onto the track ends)
bearing_rows = true   # the game's excavator's: the tracks answer a push on the same tick (no bounce)

# The engine: started and stopped by the panel's switch, as the game's crusher's, so the plant runs with nobody aboard.
[[engine]]
name = "engine"
run = "switch.value"
start_s = 2.0
idle_rpm = 900
rated_rpm = 1900
power = 450000
governor = {{ range = "range.position", range_rpm = [1300, 1600, 1900], load_rpm = 500, demand = "drive.push", demand_free = 0.3, demand_full = 0.75 }}
flood = {{ at = [1.20, 1.20, 2.90], half = [0.30, 0.20, 0.90] }}

[[hydrostatic_drive]]
name = "drive"
engine = "engine"
tracks = "tracks"
left = "travel.left"
right = "travel.right"
brake = "park.value"      # the travel motors' spring brake: on with the levers at rest, the engine off or Brake held (step script)
range = {{ share = "range.value" }}
rimpull = 380000
top_speed = {TOP_SPEED}
stroke_s = 1.0
brake_rise_s = 0.1
pivot_speed = 0.4
turn_speed = 0.3
load_sense = 1.0

[[seat]]
name = "stand"
body = "frame"
eye = {v3(eye)}
fov_deg = 80
chase_focus = {{ body = "frame", at = [0.0, 1.0, 1.0], up = 2.0 }}

# ---- The side panel: everything the plant does, worked on foot with Use (and from the stand) ----
[[control]]
name = "switch"
label = "Engine"
kind = "toggle"
prompts = [
  {{ when = "switch.value", text = "stop the crusher's engine" }},
  {{ text = "start the crusher's engine" }},
]

[[control]]
name = "plant"
label = "Crusher"
kind = "toggle"
prompts = [
  {{ when = ["not engine.running", "not plant.value"], text = "start the engine to run the crusher" }},
  {{ when = ["transport.value", "not plant.value"], text = "set the crusher up to work first" }},
  {{ when = "plant.value", text = "stop the crusher and belts" }},
  {{ text = "run the crusher and belts" }},
]

[[control]]
name = "transport"
label = "Transport mode"
kind = "toggle"
prompts = [
  {{ when = ["not engine.running"], text = "start the engine to fold or unfold the crusher" }},
  {{ when = "transport.value", text = "set the crusher up to work (lower it, wings down)" }},
  {{ text = "fold the crusher for travel (wings up, raise it)" }},
]

[[control]]
name = "loadout"
label = "Load-out"
kind = "toggle"
prompts = [
  {{ when = "loadout.value", text = "stockpile: unload wherever the stacker points" }},
  {{ text = "load out: unload only onto a truck or machine under it" }},
]

[[control]]
name = "stacker"
label = "Stacker"
kind = "axis"
ends = ["lower", "raise"]
prompts = [
  {{ when = "not engine.running", text = ["start the engine to lower the stacker", "start the engine to raise the stacker"] }},
  {{ text = ["lower the stacker", "raise the stacker"] }},
]

# One press a panel: Next action has no keyboard key until a player binds one, so Use reaches only a panel's first
# toggle (the kit's notes). The stacker is the engine box's axis, on the Trailer jack keys.
[[panel]]
name = "box"
body = "frame"
at = [{BTN_X:.2f}, {BTN_Y:.2f}, {BTN_ENGINE_Z:.2f}]
reach = 1.4
reach_up = 2.5
controls = ["switch", "stacker"]
lead = "not switch.value"

[[panel]]
name = "crusher"
body = "frame"
at = [{BTN_X:.2f}, {BTN_Y:.2f}, {BTN_CRUSH_Z:.2f}]
reach = 1.4
reach_up = 2.5
controls = ["plant"]

[[panel]]
name = "mode"
body = "frame"
at = [{BTN_X:.2f}, {BTN_Y:.2f}, {BTN_MODE_Z:.2f}]
reach = 1.4
reach_up = 2.5
controls = ["transport"]

[[panel]]
name = "loadout"
body = "frame"
at = [{BTN_X:.2f}, {BTN_Y:.2f}, {BTN_LOAD_Z:.2f}]
reach = 1.4
reach_up = 2.5
controls = ["loadout"]

# ---- The stand: driving ----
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

# The plant's share of its full run, which the step script spins up; every game reads it.
[[value]]
name = "shaft"

# 1 while the travel brake is on: set by the step script, read by the drive's brake.
[[value]]
name = "park"

# The funnel's load record: the floor between the wings' hinges, the wings sloping up and out to their lip, the front
# wall leaning forward, the rear flap climbing to its lip. Its slot drains into the chamber while the feed runs.
[[container]]
name = "hopper"
body = "frame"
hopper = {{ floor_half_width = {FW:.2f}, rail_half_width = {RAIL_HW:.2f}, floor_y = {FLOOR_Y:.2f}, knee_y = {KNEE_Y:.2f}, rail_y = {RAIL_Y:.2f}, front_z = {FRONT_Z:.2f}, chute_z = {CHUTE_Z:.2f}, lip_z = {LIP_Z:.2f}, lip_rise = {LIP_RISE:.2f}, front_lean_deg = {FRONT_LEAN:.1f} }}
metal = true
mouth = {{ at = [0.0, {FLOOR_Y - PLATE_T:.2f}, {MZC:.3f}], half = [{MX:.2f}, {MZH:.3f}], draw_lps = 300, into = "feed" }}

[[intake]]
name = "feed"
body = "frame"
at = [0.0, {(CH_Y + FLOOR_Y - PLATE_T) / 2:.3f}, {MZC:.3f}]
half = [{MX:.2f}, {(FLOOR_Y - PLATE_T - CH_Y) / 2:.3f}, {MZH:.3f}]
take_depth = 0.15
rate = 300
onto = "main"
crush = true

[[intake]]
name = "transfer"
body = "stacker"
at = {v3(t_at)}
half = {v3(t_half)}
rate = 2000
onto = "stack"

[[belt]]
name = "main"
body = "frame"
loop = "main"
speed = 3.0
area = 0.16
rider_lift = 0.05
hood = {{ front = 0.30, foot = -0.50 }}
drop = 0.3

[[belt]]
name = "stack"
body = "stacker"
loop = "stack"
speed = 3.0
area = 0.18
rider_lift = 0.05
hood = {{ front = 0.50, foot = -0.50 }}
drop = 0.4

# The rocks on the wings, the flap and the floor hopped toward the slot, and those fallen into the chamber.
[[shaker]]
name = "shake"
body = "frame"
at = [0.0, {FLOOR_Y + 0.55:.2f}, {(LIP_Z + FRONT_Z) / 2:.3f}]
half = [{RAIL_HW:.2f}, 0.75, {(FRONT_Z - LIP_Z) / 2:.3f}]
rim = 0.80
also = [{{ at = [0.0, {(CH_Y + FLOOR_Y - PLATE_T) / 2:.3f}, {MZC:.3f}], half = [{MX:.2f}, {(FLOOR_Y - PLATE_T - CH_Y) / 2 + 0.01:.3f}, {MZH:.3f}] }}]
hop_mps = 0.8
hop_s = 0.35
hop_spin = 0.8
hop_in = 0.9
metal = true

[[jaw]]
name = "rock"
body = "frame"
onto = "main"
at = [0.0, {FLOOR_Y:.2f}, {MZC:.3f}]
half = [{MX:.2f}, {MZH:.3f}]
reach = 0.30
lift = 0.80
chamber = {FLOOR_Y - CH_Y:.2f}
fit = [1.2, 1.6]
whole_m3 = 0.6
break_s = 1.5
break_lift = 0.30
break_throw = 0.1
rate_lps = 240
yield = 2.0
crush = true
draw = {{ fixed_top = [{FLOOR_Y - 0.10:.2f}, {MZC - 0.45:.2f}], fixed_foot = [{CH_Y + 0.03:.2f}, {MZC - 0.12:.2f}], swing_top = [{FLOOR_Y - 0.10:.2f}, {MZC + 0.45:.2f}], swing_foot = [{CH_Y + 0.03:.2f}, {MZC + 0.03:.2f}], stroke_s = 0.2143, parts = 3, least_m3 = 0.04 }}

[exhaust]
part = "frame"
at = [1.20, 2.95, 3.45]
aim = [0.0, 1.0, 0.0]

[[recovery]]
body = "tracks"
side = "front"
at = [0.0, 0.50, 2.40]
through = [1.0, 0.0, 0.0]
drawn = true

[[recovery]]
body = "tracks"
side = "rear"
at = [0.55, 0.50, -2.55]
through = [1.0, 0.0, 0.0]
drawn = true

[[recovery]]
body = "tracks"
side = "rear"
at = [-0.55, 0.50, -2.55]
through = [1.0, 0.0, 0.0]
drawn = true

[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.242
load_lift = 0.55
cylinders = 6
strokes = 4
ignition = "compression"
firing_order = [1, 5, 3, 6, 2, 4]
runners_m = [0.70, 0.52, 0.34, 0.32, 0.50, 0.68]
pipe_m = 1.1
muffler_m = 0.55
muffler_area = 5.0
stack_m = 0.9
packing_hz = 1400
outlet_hz = 1450
knock = 1.0
block_modes_hz = [600, 1050, 1700, 2600, 3900]
valves = 1.0
turbo = 1.1
spool_s = 0.7
fan = 1.3
wander = 0.012
samples = [{{ file = "engine_medium_loader_1.wav", rpm = 651 }}, {{ file = "engine_crusher_1.wav", rpm = 1794 }}]
sample_gain = 0.71
sample_load_db = 3.0
start = {{ file = "rock_crush_start.wav", gain = 1.4, fade_s = 0.3 }}

[[track_voice]]
speeds = {{ left = "drive.left_speed", right = "drive.right_speed" }}
hits = [{hits}]
beds = [{{ file = "track_bed_1.wav", speed = 0.5 }}, {{ file = "track_bed_2.wav", speed = 1.0 }}, {{ file = "track_bed_3.wav", speed = 1.6 }}, {{ file = "track_bed_4.wav", speed = 2.4 }}]
hit_gain = 0.8
bed_gain = 1.6
bed_stretch = 1.25
full_speed = 3.0
pick_spread = 0.35
pitch_spread = 0.075
level_spread_db = 2.0
asphalt_hz = 20000
dirt_hz = 5000
grass_hz = 4500
gravel_hz = 8000
mud_hz = 2500
snow_hz = 3000
asphalt_gain = 2.0
gravel_gain = 1.4

[[loop_voice]]
name = "crushing"
file = "rock_crushing.wav"
gain = 1.0

[[loop_voice]]
name = "crushing_rock"
file = "rock_crushing_active.wav"
gain = 5.4
'''


def rig_toml(info):
    out = ["# Big Dig tracked crusher rig, built by tools/build_track_crusher.py: the two belt loops and the stacker ram.",
           "# Loop points are [z, y, 0] in the model's frame (the item's, work mode), the top run toward the head.", ""]

    def loop(name, part, pts, length, nseg, width, r, segp, supports, pulleys):
        out.append("[loop.%s]" % name)
        out.append('parts = ["%s"]' % part)
        out.append("points = [" + ", ".join("[%.5f, %.5f, 0]" % p for p in pts) + "]")
        out.append("length = %.6f" % length)
        out.append("segments = %d" % nseg)
        out.append("thickness = 0.0200")
        out.append("width = %.4f" % width)
        out.append("")
        for i in range(nseg):
            out.extend(["[[%s_segment]]" % name, 'node = "%s%03d"' % (segp, i), "index = %d" % i, ""])
        for z, y, rr, kind in supports:
            out.extend(["[[%s_support]]" % name, "z = %.5f" % z, "y = %.5f" % y, "r = %.5f" % rr, 'kind = "%s"' % kind, ""])
        for node in pulleys:
            out.extend(["[[%s_pulley]]" % name, 'node = "%s"' % node, "radius_m = %.4f" % r, ""])

    pts, corners, a_main, mlen, mn = info["main"]
    sup = [(MAIN_TAIL[0], MAIN_TAIL[1], R_MAIN, "plain")]
    for z in (-1.0, 0.0, 1.0):
        sup.append((z, corners[0][1] - 0.07, 0.07, "idler"))
    a = math.radians(a_main)
    k = corners[1]
    climb = math.hypot(corners[2][0] - k[0], corners[2][1] - k[1])
    for f in (0.3, 0.65):
        p = (k[0] + math.cos(a) * climb * f, k[1] + math.sin(a) * climb * f)
        sup.append((p[0] + 0.07 * math.sin(a), p[1] - 0.07 * math.cos(a), 0.07, "idler"))
    sup.append((MAIN_HEAD[0], MAIN_HEAD[1], R_MAIN, "drive"))
    loop("main", "frame", pts, mlen, mn, MAIN_W, R_MAIN, "mbelt_", sup, ["main_tail", "main_head"])

    spts, slen, sn = info["stack"]
    d, _ = stacker_axes()
    ssup = [(PIVOT[2], PIVOT[1], R_STACK, "plain")]
    s = 0.5
    while s < STACK_L - 0.3:
        c = on_stacker(s, R_STACK - 0.06)
        ssup.append((c[2], c[1], 0.06, "idler"))
        s += 1.0
    head = add(PIVOT, mul(d, STACK_L))
    ssup.append((head[2], head[1], R_STACK, "drive"))
    loop("stack", "stacker", spts, slen, sn, STACK_W, R_STACK, "sbelt_", ssup, ["stack_tail", "stack_head"])

    out += ["[[cylinder]]", 'base = "lift_base"', 'end = "lift_end"', 'barrel = "lift_barrel"', 'shaft = "lift_rod"',
            "barrel_length_m = %.3f" % RAM_BARREL, "pin_axis = [1.0, 0.0, 0.0]", ""]
    return "\n".join(out)


STACK_HEAD_REL = sub(on_stacker(STACK_L, 0.0), PIVOT)

STEP = r'''--!strict
-- Big Dig tracked crusher, step script.
--  * Modes, by the panel's Transport mode toggle, only while the engine runs. Transport: the wings and the flap fold
--    up, then the plant rises on its lift. Work: the plant sits down, then the wings and the flap fold down.
--  * The plant (both belts, both intakes, the jaw and the shaker) spins up over tune.spin_up while the engine runs,
--    the Crusher switch is on and the crusher stands set up to work, and down again otherwise. The shaft value
--    carries its share to the render script and every other player's game.
--  * The stacker's ram follows its lever while the engine runs.
--  * The travel brake (the drive's, by the park value) comes on once both travel levers have rested a moment, while
--    the engine is off and while Brake is held, as the excavators' spring brake does.
--  * Load-out (the blue button): the belts and intakes run only while a truck or another machine stands under the
--    stacker's head. The tracks body asks Body:bears of level slabs stacked under the head, a few each tick, from
--    just under it down to 1 m over the ground; the flow keeps on HOLD_S past the last hit so a truck can shuffle.
-- Every plant control is on the side panel: a seat's control reads 0 while nobody stands at the seat.
local main = machine.belt("main")
local stack = machine.belt("stack")
local feed = machine.intake("feed")
local transfer = machine.intake("transfer")
local rock = machine.jaw("rock")
local shake = machine.shaker("shake")
local shaft = machine.value("shaft")
local park = machine.value("park")
local stackerRam = machine.ram("stacker_ram")
local liftRam = machine.ram("lift_ram")
local tracks = machine.body("tracks")
local stackerBody = machine.body("stacker")
local HEAD = vector.create(%(head_x).3f, %(head_y).3f, %(head_z).3f)   -- the head pulley from the stacker's origin, drawn pose
local AHEAD = 1.0          -- the probe's middle, this far past the head along the stacker's line on the level
local ACROSS, ALONG = 0.9, 1.2
local STEP_Y, TOP_Y, MIN_H = 0.15, 0.30, 1.0
local PER_TICK = 8
local HOLD_S = 1.5
local probeK = 0
local sinceHit = math.huge
local gate = 0
local waiting = false
local wingL = machine.ram("wing_l_ram")
local wingR = machine.ram("wing_r_ram")
local flap = machine.ram("flap_ram")
local _, LIFT_UP = machine.joint_range("lift")
local WING_UP = %(wing_up).3f
local FLAP_UP = %(flap_up).3f
local PARK_S = 0.3
local DEAD = 0.04
local spin = 0
local rest = 0
local wasReady = nil
local setUp = false      -- latched once the plant is down and the wings and flap are out, until Transport mode

-- Ask a ram toward a target, slowing over the last `slow` of the way; true once within a tenth of that.
local function toward(ram: any, joint: string, target: number, slow: number): boolean
	local e = target - machine.joint(joint)
	ram:ask(math.clamp(e / slow, -1, 1))
	return math.abs(e) < slow * 0.1
end

function start(how: string)
	spin = if how == "taken" then shaft:get() else 0
	shaft:set(spin)
	-- a new, respawned or placed one is built folded and raised: its switch says so
	if how == "new" or how == "stood" or how == "site" then
		machine.latch("transport")
	end
end

function step(dt: number)
	local running = machine.running()
	local transport = machine.lever("transport") > 0.5
	local ready = false
	if running then
		if transport then
			setUp = false
			local a = toward(wingL, "wing_l", WING_UP, 6)
			local b = toward(wingR, "wing_r", WING_UP, 6)
			local c = toward(flap, "flap", FLAP_UP, 6)
			if a and b and c then
				toward(liftRam, "lift", LIFT_UP, 0.05)
			else
				liftRam:ask(0)
			end
		else
			if toward(liftRam, "lift", 0, 0.05) then
				local a = toward(wingL, "wing_l", 0, 6)
				local b = toward(wingR, "wing_r", 0, 6)
				local c = toward(flap, "flap", 0, 6)
				-- once out, the plant stays set up while the loaded wings settle a little off their stops
				if a and b and c then setUp = true end
			else
				wingL:ask(0)
				wingR:ask(0)
				flap:ask(0)
			end
		end
		stackerRam:ask(machine.lever("stacker") * tune.stacker_rate)
	else
		liftRam:ask(0)
		wingL:ask(0)
		wingR:ask(0)
		flap:ask(0)
		stackerRam:ask(0)
	end
	ready = setUp and not transport
	if ready ~= wasReady and wasReady ~= nil and running then
		machine.toast(if ready then "Crusher set up to work" else "Crusher folding for travel")
	end
	wasReady = ready

	local on = ready and machine.lever("plant") > 0.5
	spin = math.clamp(spin + (if on then dt else -dt) / tune.spin_up, 0, 1)

	-- load-out: is anything but the ground under the stacker's head?
	local loadout = machine.lever("loadout") > 0.5
	sinceHit += dt
	if loadout and spin > 0 then
		local f = stackerBody:forward()
		local head = stackerBody:position() - stackerBody:right() * HEAD.x + stackerBody:up() * HEAD.y + f * HEAD.z
		local flat = vector.create(f.x, 0, f.z)
		if vector.magnitude(flat) > 0.01 then head += vector.normalize(flat) * AHEAD end
		local d = head - tracks:position()
		local at = vector.create(-vector.dot(d, tracks:right()), vector.dot(d, tracks:up()), vector.dot(d, tracks:forward()))
		for _ = 1, PER_TICK do
			local p = at - vector.create(0, TOP_Y + probeK * STEP_Y, 0)
			if probeK > 60 or tracks:height(p) < MIN_H then
				probeK = 0
			else
				probeK += 1
				if tracks:bears(p, ACROSS, ALONG) then sinceHit = 0 end
			end
		end
	end
	local target = not loadout or sinceHit < HOLD_S
	gate = math.clamp(gate + (if target then dt else -dt) / 0.5, 0, 1)
	local w = on and loadout and not target
	if w and not waiting then machine.toast("Stacker waiting for a truck under it") end
	waiting = w
	local flow = spin * gate
	stack:run(flow)
	main:run(flow)
	transfer:run(flow)
	feed:run(flow)
	rock:run(spin)
	shake:run(spin, 1)
	shaft:set(spin)

	local moving = math.abs(machine.lever("throttle")) > DEAD or math.abs(machine.lever("steer")) > DEAD
	if moving then rest = 0 else rest += dt end
	park:set(if rest >= PARK_S or not running or machine.lever("brake") > 0.5 then 1 else 0)
end
'''

RENDER = r'''--!strict
-- Big Dig tracked crusher, render script: the flywheels turning at tune.jaw_rpm by the plant's share, the crushing
-- loop by that share and the rock-in-the-jaw loop while the jaw chews.
local shaft = machine.value("shaft")
local flywheels = { machine.part("flywheel_l"), machine.part("flywheel_r") }
local crushing = machine.voice("crushing")
local crushingRock = machine.voice("crushing_rock")
local rock = machine.jaw("rock")
local X = vector.create(1, 0, 0)
local turn = 0

function render(dt: number)
	local share = shaft:get()
	crushing:play(share)
	crushingRock:play(if rock:chewing() then share else 0)
	turn = (turn + 2 * math.pi * tune.jaw_rpm / 60 * share * dt) % (2 * math.pi)
	for _, f in flywheels do
		f:spin(math.deg(turn), X)
	end
end
'''

MOD_TOML = '''format = 2
id = "%s"
name = "Big Dig Tracked Crusher"
author = "Big Dig"
version = %d

[[item]]
id = "%s"
file = "%s.toml"
''' % (MOD_ID, VERSION, ITEM, ITEM)


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    else:
        os.makedirs(OUT)
    roots, info = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, roots)
    print("model: %d triangles, %d parts; main belt %.2f m / %d segs, stacker belt %.2f m / %d segs"
          % (tris, nparts, info["main"][3], info["main"][4], info["stack"][1], info["stack"][2]))
    print("wings %.1f deg, %.2f m; flap %.1f deg, %.2f m; main belt climbs %.1f deg"
          % (WING_A, WING_L, FLAP_A, FLAP_L, info["main"][2]))
    files = {ITEM + ".toml": item_toml(info), MESH + "_rig.toml": rig_toml(info), "mod.toml": MOD_TOML,
             MESH + "_step.luau": STEP % dict(wing_up=WING_UP, flap_up=FLAP_UP, head_x=0.0, head_y=STACK_HEAD_REL[1], head_z=STACK_HEAD_REL[2]), MESH + "_render.luau": RENDER}
    # the game refuses a prompt text over 64 bytes (and the whole mod with it)
    for blob in re.findall(r'text = (\[[^\]]*\]|"[^"]*")', files[ITEM + ".toml"]):
        for txt in re.findall(r'"([^"]*)"', blob):
            assert 1 <= len(txt.encode()) <= 64, "prompt over 64 bytes: " + txt
    for nm, text in files.items():
        with open(os.path.join(OUT, nm), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for s in ("engine_medium_loader_1.wav", "engine_crusher_1.wav", "rock_crush_start.wav", "rock_crushing.wav",
              "rock_crushing_active.wav"):
        shutil.copyfile(os.path.join(CRUSHER, s), os.path.join(OUT, s))
    for s in ["track_hit_%d.wav" % i for i in range(1, 25)] + ["track_bed_%d.wav" % i for i in range(1, 5)]:
        shutil.copyfile(os.path.join(DOZER, s), os.path.join(OUT, s))

    r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip()[-800:])
    if r.returncode:
        sys.exit(1)
    os.remove(glb)
    r = subprocess.run(["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT, "--skip",
                        "^(mbelt_|sbelt_|main_|stack_|flywheel_|lift_)"], capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1200:])
    if r.returncode:
        sys.exit(1)


if __name__ == "__main__":
    main()
