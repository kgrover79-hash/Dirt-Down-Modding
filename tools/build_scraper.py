r"""Build the Big Dig twin-engine scraper (mods\bigdig_scraper) from scratch: no outside model.

An old-style twin-engine wheel tractor-scraper (Terex green, black trim), a 24-yard class machine worked from memory.
Loads: the cutting edge (a cutting body of its own, held to the bowl) slices the ground it is lowered into and the
bowl fills by pushing. The dirt settles as a container load on the tipping floor.
Unloads: the apron (posed slider, G / H) lifts straight up off the bowl's front; the tipping floor (Q / E, only raised with the apron
open past APRON_OPEN) lifts its back end and the load pours forward over the container's front lip, ahead of the edge.
Not a TS24's ejector: the game's settled load is moved by no part, and a container lets it go only by pouring.
The step script holds the floor down on its stop whenever it is not being tipped, so dirt under the bowl cannot lift it
past the game's 2 degree pour.

Bodies:  tractor (front axle, front engine, cab)  <- articulation "hitch" (roll + steer)  <- gooseneck (neck, yoke,
         draft arms)  <- hinge "lift" at the draft-arm trunnions  <- bowl (bowl, rear axle, rear engine)
         <- hinge "edge_pin", held by a pumpless ram (a closed column)  <- edge (the cutting body);
         bowl <- hinge "tip_pin" <- bed (the tipping floor, carrying the container "load").
The articulation keeps the gooseneck's pitch locked to the tractor's, as a scraper's kingpin hitch does, so the lift
rams' swing of the bowl about the trunnions raises and lowers the cutting edge (the tractor rides its axle, the bowl
its own).

One [[engine]] and one [[wheel_drive]] a machine: the two engines are one engine of their summed power driving both
axles; the rear engine is drawn on the bowl.

Frames: the item's own, +x left, +y up, +z forward, the origin on the ground under the hitch. Every figure is at the
file's pose (every joint at 0), which is the carry pose: the edge 0.30 m up.

Run:  python tools\build_scraper.py
"""
import math, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from build_paver import Part, write_glb, add, sub, mul, norm, cross   # the paver's GLB writer

KIT = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220")
HAULER = os.path.join(KIT, "examples", "articulated_hauler")
OUT = os.path.join(ROOT, "mods", "bigdig_scraper")

MOD_ID = ITEM = MESH = "bigdig_scraper"
VERSION = 24

# ---------------------------------------------------------------------------------------------------------------
# Colours: "paint" is tinted by [model] color (white here), "trim" by [model] trim.
GREEN = [0.20, 0.42, 0.17]             # old Terex-style green
BLACK = [0.07, 0.07, 0.07]
W = (1.0, 1.0, 1.0)
DARK = (0.10, 0.10, 0.11)
STEEL = (0.62, 0.63, 0.65)
GLASS = (0.30, 0.38, 0.42)
LAMP = (1.0, 0.95, 0.80)

# Dimensions (metres)
R_WHEEL, W_WHEEL, TRACK = 0.95, 0.75, 2.45
FRONT_Z, REAR_Z = 1.90, -8.30          # the axles
HUB_Y = R_WHEEL + 0.12                 # the axle row's y: the hub at full droop is this, sagging ~0.1 under load
HITCH = (0.0, 1.30, 0.0)               # the kingpin, the articulation
TRUN = (0.0, 1.00, -3.60)              # the draft arms' trunnions, the lift hinge
BOWL_X = 1.58                          # the bowl's outer half width (3.16 m)
EDGE_Z = -2.95                         # the cutting edge's front
BOWL_BACK = -7.20
SIDE_TOP = 2.75
FLOOR_Y = 0.55                         # the floor's bottom (its top 0.67)
EDGE_Y = 0.30                          # the cutting edge's bottom at the carry pose
EDGE_PIN = (0.0, 0.55, -3.40)          # where the edge plate meets the floor
LIFT_MIN, LIFT_MAX = -14.0, 10.0       # lowered (digging) to raised; 0 the carry pose
LOAD_DEG = -2.0                        # "Loading" shows with the bowl lowered past this
# v22: the apron lifts straight up on guide rails (it swung on arms, lying near flat at 65 degrees, and the tipped
# floor's throw landed on it); upright, it sheds what hits it, and it stays clear ahead of the tipped floor.
APRON_AT = (0.0, 1.00, EDGE_Z - 0.10)  # the slide's anchor: the apron's lower edge, closed
APRON_LIFT = 2.20                      # its stroke: lower edge 1.00 -> 3.20 m, top 2.66 -> 4.86 m
APRON_OPEN = 1.0                       # the floor may tip with the apron lifted past this (m)
RAIL_X, RAIL_Z = 1.64, EDGE_Z - 0.30   # the guide rails on the bowl sides
# v14: the tipping floor ("bed"): the floor and back wall as a body of their own, hinged across the floor's front edge;
# + raises its back end, so the settled load pours forward over the front lip, ahead of the edge.
TIP_PIN = (0.0, 0.67, -3.45)
TIP_MAX = 60.0                         # v18: 60 (was 50), for the higher lip
BED_X = BOWL_X - 0.12                  # 1.46: 2 cm inside the side plates (v16)
BED_BACK = -7.02                       # the back wall's inside face
# v16: the outline reaches the side plates and forward over the front strip, so no dirt rests outside it
BED_TOP = 2.70                         # v17: the load's walls and the back wall, up near the side plates' top (2.75)
HOPPER = dict(floor_half_width=1.44, rail_half_width=1.47, floor_y=0.67, knee_y=0.72, rail_y=BED_TOP,
              front_z=BED_BACK, chute_z=-4.56, lip_z=-3.36, lip_rise=0.60, front_lean_deg=0.0)
# v18: the lip raised 0.6 m on a chute over the front 1.2 m of the floor: a lip at floor height let the load heap only
# in a wedge rising from it (~12 m3), the rest shed loose (v18 held 16.1 m3). v19: no plate along the chute, which walled
# off the bowl's mouth; dirt resting in the wedge under the chute line is outside the load (~1 m3 at most).


def beam(part, mat, col, p0, p1, w, h):
    """A box from p0 to p1, w wide (across, level) and h deep."""
    d = sub(p1, p0)
    L = math.sqrt(sum(c * c for c in d))
    uz = mul(d, 1.0 / L)
    ux = norm(cross((0.0, 1.0, 0.0), uz))
    uy = cross(uz, ux)
    part.box(mat, col, mul(add(p0, p1), 0.5), (w / 2, h / 2, L / 2), (ux, uy, uz))


def tilt_axes(deg):
    """Axes turned deg about +x (right hand, as a box's rot_deg): +z tips DOWN for positive deg."""
    a = math.radians(deg)
    return ((1, 0, 0), (0, math.cos(a), math.sin(a)), (0, -math.sin(a), math.cos(a)))


def seal_spans():
    """v14b: fixed to the bowl, closing the gaps round the tipping floor: a strip between the edge plate and the floor's
    front edge, level with the floor's top, and a ledge under each of the floor's side edges."""
    out = [((-(BOWL_X - 0.10), FLOOR_Y, TIP_PIN[2]), (BOWL_X - 0.10, TIP_PIN[1], EDGE_PIN[2] + 0.04))]
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BED_X - 0.04), sx * (BOWL_X - 0.10)))
        out.append(((x0, FLOOR_Y - 0.10, BED_BACK - 0.08), (x1, FLOOR_Y, TIP_PIN[2])))
    return out


def bed_spans():
    """v14: the tipping floor's plates: the floor, from the hinge back, and the back wall standing on it."""
    return [((-BED_X, FLOOR_Y, BED_BACK - 0.08), (BED_X, TIP_PIN[1], TIP_PIN[2])),            # floor
            ((-BED_X, TIP_PIN[1], BED_BACK - 0.08), (BED_X, BED_TOP, BED_BACK))]               # back wall


def apron_boxes():
    """The apron's plates, curved: a lower lip and an upper panel leaning back, (centre, half, axes)."""
    out = []
    for (y0, z0), (y1, z1) in (((1.00, EDGE_Z - 0.10), (1.70, EDGE_Z - 0.22)), ((1.70, EDGE_Z - 0.22), (2.66, EDGE_Z - 0.48))):
        dz, dy = z1 - z0, y1 - y0
        L = math.hypot(dz, dy)
        deg = -math.degrees(math.atan2(-dz, dy))        # the plate's +y leaning back: turns +z up
        out.append(((0.0, (y0 + y1) / 2, (z0 + z1) / 2), (BOWL_X - 0.12, L / 2, 0.05), tilt_axes(deg)))
    return out


def box_row(c, h, ax=None, extra=""):
    if ax is None:
        return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f]%s }," % (*h, *c, extra)
    deg = math.degrees(math.atan2(-ax[2][1], ax[2][2]))
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f], rot_deg = [%.2f, 0, 0]%s }," % (*h, *c, deg, extra)


def edge_plate():
    """The sloped edge plate: centre, half extents, axes; from the edge's front-bottom up and back to the floor."""
    lo = (EDGE_Z - 0.05, EDGE_Y + 0.05)                 # (z, y)
    hi = (EDGE_PIN[2], EDGE_PIN[1] + 0.03)
    dz, dy = hi[0] - lo[0], hi[1] - lo[1]               # dz < 0: back, dy > 0: up
    L = math.hypot(dz, dy)
    deg = math.degrees(math.atan2(dy, -dz))             # front down (tilt_axes: + tips +z down)
    c = (0.0, (lo[1] + hi[1]) / 2, (lo[0] + hi[0]) / 2)
    return c, (BOWL_X - 0.08, 0.03, L / 2), tilt_axes(deg)


def bez(p0, p1, p2, t):
    """A point on the quadratic curve p0 -> p2 pulled toward p1."""
    return tuple((1 - t) ** 2 * a + 2 * (1 - t) * t * b + t * t * c for a, b, c in zip(p0, p1, p2))


def curve_beam(part, mat, col, p0, p1, p2, w0, w1, h0, h1, n=8):
    """A tapered box beam along a curve: n short beams, each run a little into the next so no seams open."""
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        a, b = bez(p0, p1, p2, max(0.0, t0 - 0.02)), bez(p0, p1, p2, min(1.0, t1 + 0.02))
        tm = (t0 + t1) / 2
        beam(part, mat, col, a, b, w0 + (w1 - w0) * tm, h0 + (h1 - h0) * tm)


def arc_plate(part, mat, col, x0, x1, cy, cz, r, a0, a1, thick, n=8):
    """A curved plate across x0..x1, bent round the axis (y cy, z cz) at radius r from a0 to a1 degrees
    (0 = straight up, + toward the front)."""
    pts = [(cy + r * math.cos(math.radians(a)), cz + r * math.sin(math.radians(a)))
           for a in (a0 + (a1 - a0) * i / n for i in range(n + 1))]
    xm, w = (x0 + x1) / 2, abs(x1 - x0)
    for (ya, za), (yb, zb) in zip(pts, pts[1:]):
        dy, dz = yb - ya, zb - za
        L = math.hypot(dy, dz)
        e = 0.01 / L                                       # run each piece 1 cm into the next
        beam(part, mat, col, (xm, ya - dy * e, za - dz * e), (xm, yb + dy * e, zb + dz * e), w, thick)


def zrot_axes(deg):
    """Axes turned deg about +z (the box's x leaning up toward +y for positive deg)."""
    a = math.radians(deg)
    return ((math.cos(a), math.sin(a), 0), (-math.sin(a), math.cos(a), 0), (0, 0, 1))


DECK_Y = 2.24                          # v23: the fender decks' top; the cab stands on the left one
CAB = dict(x0=0.15, x1=1.42, z0=0.02, z1=1.55, sill=2.55, eave=3.55)
# v24: the steering rams' pins, (x, z) in the item frame (mirrored for the right), and their lengths: across the hitch's
# +-55 deg the pins stand 1.09 to 2.16 m apart, so the rod always stays in its barrel. The render script aims them.
STEER_A, STEER_B, STEER_Y = (0.66, 1.45), (0.62, -0.25), 1.40      # A on the tractor's frame, B on the gooseneck's yoke
STEER_BARREL, STEER_ROD = 1.10, 1.12


def build_model():
    P, T, S, D, GL, L = "paint", "trim", "steel", "dark", "glass", "lamp"

    # -- the tractor (v23: drawn to look like the old twin-engine machines; the shapes are unchanged) ----------
    tr = Part("tractor")
    tr.span(T, W, (-0.55, 0.75, -0.40), (0.55, 1.35, 3.80))            # main frame
    tr.span(T, W, (-0.50, 0.65, -0.55), (0.50, 1.95, 0.35))            # the hitch housing (horse collar)
    tr.cyl(S, STEEL, (0.0, 1.95, -0.25), (0.0, 2.08, -0.25), 0.24, seg=18)   # kingpin cap, top
    tr.cyl(S, STEEL, (0.0, 0.55, -0.25), (0.0, 0.65, -0.25), 0.24, seg=18)   # and bottom
    tr.span(T, W, (-0.90, 0.95, 1.10), (0.90, 1.25, 2.70))             # front axle housing
    # the engine hood: square sides, chamfered top corners, a lower centre top panel
    HX, HY0, HY1, HZ0, HZ1 = 0.78, 1.35, 2.22, 1.55, 3.72
    tr.span(P, W, (-HX, HY0, HZ0), (HX, HY1, HZ1))
    tr.span(P, W, (-0.62, HY1, HZ0), (0.62, HY1 + 0.14, HZ1))          # hood top
    for sx in (1, -1):
        tr.box(P, W, (sx * 0.70, HY1 + 0.02, (HZ0 + HZ1) / 2), (0.115, 0.06, (HZ1 - HZ0) / 2), zrot_axes(-sx * 45))   # chamfer
        tr.span(T, W, (sx * HX - 0.02, HY1 - 0.04, HZ0), (sx * HX + 0.02, HY1, HZ1))                # hood side seam
        for z in (2.02, 2.92):
            tr.span(T, W, (sx * HX - 0.015, HY0 + 0.10, z), (sx * HX + 0.015, HY1 - 0.08, z + 0.03))  # side door edges
        for i in range(7):                                             # louvres in each side door
            z = 2.15 + 0.11 * i
            tr.box(D, DARK, (sx * (HX + 0.015), 1.86, z), (0.012, 0.22, 0.035), tilt_axes(-30))
        tr.span(S, STEEL, (sx * HX, 1.58, 3.35), (sx * (HX + 0.06), 1.62, 3.55))                    # door latch handle
        tr.span(T, W, (sx * 0.70 - 0.03, HY1 + 0.10, 1.95), (sx * 0.70 + 0.03, HY1 + 0.16, 3.40))   # grab rail on the hood
    # the radiator: a framed shell standing proud of the hood, upright bars over a dark core
    tr.span(P, W, (-0.82, 1.00, HZ1), (0.82, HY1 + 0.16, HZ1 + 0.10))  # radiator shell
    tr.span(D, DARK, (-0.66, 1.12, HZ1 + 0.10), (0.66, HY1 + 0.04, HZ1 + 0.14))   # core, set in
    for i in range(11):
        x = -0.60 + 0.12 * i
        tr.span(T, W, (x - 0.02, 1.12, HZ1 + 0.10), (x + 0.02, HY1 + 0.04, HZ1 + 0.20))   # grille bars
    for y in (1.12, HY1 + 0.04):
        tr.span(T, W, (-0.70, y - 0.04, HZ1 + 0.10), (0.70, y + 0.04, HZ1 + 0.21))        # grille frame, top and bottom
    tr.span(T, W, (-1.05, 0.70, HZ1 + 0.10), (1.05, 1.05, HZ1 + 0.32))  # front bumper
    for sx in (1, -1):
        tr.cyl(S, STEEL, (sx * 0.30, 0.88, HZ1 + 0.32), (sx * 0.30, 0.88, HZ1 + 0.42), 0.07, seg=12)   # tow eyes
    # the fender decks: flat over the tyre, rolling down round its front; headlamps set into the roll
    FR = 1.17                                                          # the roll's outer radius about the hub
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.80, sx * 1.68))
        tr.span(P, W, (x0, DECK_Y - 0.08, -0.05), (x1, DECK_Y, FRONT_Z))                        # deck
        arc_plate(tr, P, W, x0, x1, HUB_Y, FRONT_Z, FR - 0.04, 0.0, 80.0, 0.08)                 # front roll
        o0, o1 = sorted((sx * 1.64, sx * 1.70))
        tr.span(T, W, (o0, DECK_Y - 0.16, -0.05), (o1, DECK_Y + 0.01, FRONT_Z))                 # deck edge flange
        # v24: the deck's posts stand behind the tyre, out of the steering rams' way, on a low cross member
        for a, b in ((0.86, 1.00), (1.50, 1.64)):
            p0, p1 = sorted((sx * a, sx * b))
            tr.span(T, W, (p0, 0.90, -0.05), (p1, DECK_Y - 0.08, 0.15))                         # deck post
        c0, c1 = sorted((sx * 0.55, sx * 1.64))
        tr.span(T, W, (c0, 0.90, -0.05), (c1, 1.05, 0.15))                                       # cross member
        lx = sx * 1.24
        hy, hz = HUB_Y + FR * math.cos(math.radians(52)), FRONT_Z + FR * math.sin(math.radians(52))
        tr.cyl(D, DARK, (lx, hy, hz - 0.12), (lx, hy, hz + 0.06), 0.13, seg=16)                  # headlamp bucket
        tr.cyl(L, LAMP, (lx, hy, hz + 0.06), (lx, hy, hz + 0.08), 0.10, seg=16)                  # lens
    # the cab: open corner posts on the left deck, glass all round, a roof with an overhang
    c = CAB
    tr.span(P, W, (c["x0"], DECK_Y, c["z0"]), (c["x1"], c["sill"], c["z1"]))                     # cab base, to the sill
    tr.span(T, W, (c["x0"] - 0.02, c["sill"] - 0.04, c["z0"] - 0.02), (c["x1"] + 0.02, c["sill"], c["z1"] + 0.02))  # sill trim
    for x in (c["x0"] + 0.04, c["x1"] - 0.04):
        for z in (c["z0"] + 0.04, c["z1"] - 0.04):
            tr.span(T, W, (x - 0.045, c["sill"], z - 0.045), (x + 0.045, c["eave"], z + 0.045))  # corner post
    tr.span(T, W, (c["x1"] - 0.08, c["sill"], 0.62), (c["x1"], c["eave"], 0.68))                 # door post
    g = 0.012
    tr.span(GL, GLASS, (c["x0"] + 0.08, c["sill"], c["z1"] - 0.03 - g), (c["x1"] - 0.08, c["eave"], c["z1"] - 0.03 + g))  # windscreen
    tr.span(GL, GLASS, (c["x0"] + 0.08, c["sill"], c["z0"] + 0.03 - g), (c["x1"] - 0.08, c["eave"], c["z0"] + 0.03 + g))  # back glass
    for x in (c["x0"] + 0.03, c["x1"] - 0.03):
        tr.span(GL, GLASS, (x - g, c["sill"], c["z0"] + 0.08), (x + g, c["eave"], c["z1"] - 0.08))                    # side glass
    tr.span(T, W, (c["x1"] - 0.02, 2.95, 0.12), (c["x1"] + 0.02, 3.00, 0.60))                    # door's mid rail
    tr.span(S, STEEL, (c["x1"] + 0.01, 2.86, 0.18), (c["x1"] + 0.05, 2.90, 0.30))                # door handle
    tr.span(P, W, (c["x0"] - 0.12, c["eave"], c["z0"] - 0.14), (c["x1"] + 0.12, c["eave"] + 0.12, c["z1"] + 0.16))  # roof
    tr.span(T, W, (c["x0"] - 0.13, c["eave"] - 0.03, c["z0"] - 0.15), (c["x1"] + 0.13, c["eave"] + 0.01, c["z1"] + 0.17))  # drip rail
    tr.span(D, DARK, (0.45, c["eave"] - 0.10, c["z1"] - 0.02), (0.48, c["eave"] - 0.02, c["z1"] + 0.02))  # wiper motor
    tr.span(D, DARK, (0.43, 2.70, c["z1"] - 0.01), (0.46, 3.20, c["z1"] + 0.02))                 # wiper arm
    for x in (c["x0"] + 0.15, c["x1"] - 0.15):
        tr.cyl(D, DARK, (x, c["eave"] + 0.12, c["z1"] + 0.05), (x, c["eave"] + 0.12, c["z1"] + 0.17), 0.07, seg=12)  # work lamps
        tr.cyl(L, LAMP, (x, c["eave"] + 0.12, c["z1"] + 0.17), (x, c["eave"] + 0.12, c["z1"] + 0.18), 0.055, seg=12)
    tr.span(T, W, (c["x1"] + 0.02, 3.05, c["z1"] - 0.06), (c["x1"] + 0.30, 3.08, c["z1"] - 0.02))  # mirror arm
    tr.span(D, DARK, (c["x1"] + 0.24, 2.90, c["z1"] - 0.08), (c["x1"] + 0.34, 3.18, c["z1"] - 0.02))  # mirror
    # the climb up: a ladder behind the left tyre to the deck, a handrail round the deck's open edge
    for x in (1.25, 1.58):
        tr.span(T, W, (x - 0.025, 0.45, 0.30), (x + 0.025, DECK_Y + 0.95, 0.36))                 # ladder stile / rail post
    for y in (0.60, 0.95, 1.30, 1.65, 1.98):
        tr.span(S, STEEL, (1.25, y - 0.02, 0.30), (1.58, y + 0.02, 0.36))                         # rungs
    tr.span(T, W, (1.23, DECK_Y + 0.92, 0.30), (1.60, DECK_Y + 0.96, 0.36))                      # ladder top rail
    for z in (0.95, 1.85):
        tr.span(T, W, (1.55, DECK_Y, z - 0.025), (1.60, DECK_Y + 0.95, z + 0.025))                 # handrail posts
    tr.span(T, W, (1.55, DECK_Y + 0.92, 0.30), (1.60, DECK_Y + 0.96, 1.88))                      # handrail
    # the right deck: the hydraulic tank, the air cleaner with its pre-cleaner bowl, the stack and muffler
    tr.span(P, W, (-1.40, DECK_Y, 0.10), (-0.25, DECK_Y + 0.72, 1.35))                           # hydraulic tank
    tr.span(T, W, (-1.42, DECK_Y + 0.68, 0.08), (-0.23, DECK_Y + 0.74, 1.37))                    # tank lid flange
    tr.cyl(S, STEEL, (-0.55, DECK_Y + 0.74, 0.40), (-0.55, DECK_Y + 0.84, 0.40), 0.08, seg=12)   # filler cap
    tr.span(D, DARK, (-1.42, DECK_Y + 0.15, 0.50), (-1.40, DECK_Y + 0.55, 0.56))                  # sight gauge
    tr.cyl(P, W, (-0.40, HY1 + 0.14, 3.20), (-0.40, HY1 + 0.55, 3.20), 0.18, seg=16)             # air cleaner
    tr.cyl(GL, GLASS, (-0.40, HY1 + 0.55, 3.20), (-0.40, HY1 + 0.72, 3.20), 0.20, seg=16)        # pre-cleaner bowl
    tr.cyl(D, DARK, (-0.40, HY1 + 0.72, 3.20), (-0.40, HY1 + 0.78, 3.20), 0.13, seg=16)          # its cap
    SX, SZ = -0.42, 2.25
    tr.cyl(D, DARK, (SX, HY1 + 0.14, SZ), (SX, HY1 + 0.70, SZ), 0.17, seg=16)                    # muffler
    tr.cyl(D, DARK, (SX, HY1 + 0.70, SZ), (SX, 3.65, SZ), 0.075, seg=12)                         # stack
    tr.box(D, DARK, (SX, 3.68, SZ + 0.05), (0.09, 0.008, 0.09), tilt_axes(-25))                  # rain cap, flipped open

    # -- the gooseneck (hangs off the kingpin) ----------------------------------------------------------------
    gn = Part("gooseneck", HITCH)
    gn.span(T, W, (-0.42, 0.90, -0.75), (0.42, 1.90, -0.15))           # kingpin yoke
    gn.cyl(S, STEEL, (0.0, 0.85, -0.25), (0.0, 1.95, -0.25), 0.20, seg=18)   # the hitch collar round the kingpin
    # the neck: a box section rising from the yoke and arching back, deep and narrow at the hitch, wide at the top
    N0, N1, N2 = (0.0, 1.45, -0.50), (0.0, 3.25, -0.85), (0.0, 3.10, -2.50)
    curve_beam(gn, P, W, N0, N1, N2, 0.80, 1.05, 0.80, 0.58, n=10)
    curve_beam(gn, T, W, tuple(a + b for a, b in zip(N0, (0, 0.40, 0))), tuple(a + b for a, b in zip(N1, (0, 0.30, 0))),
               tuple(a + b for a, b in zip(N2, (0, 0.30, 0))), 0.86, 1.11, 0.04, 0.04, n=10)    # top flange cap
    for t in (0.30, 0.55, 0.80):                                       # side stiffener ribs
        p = bez(N0, N1, N2, t)
        for sx in (1, -1):
            gn.span(T, W, (sx * (0.40 + 0.13 * t) - 0.02, p[1] - 0.34, p[2] - 0.04), (sx * (0.40 + 0.13 * t) + 0.02, p[1] + 0.30, p[2] + 0.04))
    # the yoke: deep at the neck, tapering out to the draft arms
    gn.span(P, W, (-0.62, 2.75, -2.78), (0.62, 3.38, -2.28))
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.60, sx * 1.90))
        gn.span(P, W, (x0, 2.86, -2.74), (x1, 3.28, -2.32))
        gn.span(T, W, (x0, 3.28, -2.76), (x1, 3.31, -2.30))            # yoke top flange
    # the draft arms: curved, tapered box arms outside the apron's rails, pin bosses at both ends
    AX = 1.83
    for sx in (1, -1):
        curve_beam(gn, P, W, (sx * AX, 3.05, -2.52), (sx * AX, 2.10, -2.70), (sx * AX, TRUN[1], TRUN[2]),
                   0.14, 0.14, 0.46, 0.28, n=8)
        gn.cyl(S, STEEL, (sx * 1.58, TRUN[1], TRUN[2]), (sx * 1.94, TRUN[1], TRUN[2]), 0.12, seg=16)   # trunnion pin
        gn.cyl(T, W, (sx * (AX - 0.09), TRUN[1], TRUN[2]), (sx * (AX + 0.09), TRUN[1], TRUN[2]), 0.21, seg=18)  # boss
        gn.cyl(T, W, (sx * (AX - 0.09), 3.05, -2.52), (sx * (AX + 0.09), 3.05, -2.52), 0.17, seg=16)    # top boss
        # the lift ram's barrel, hanging from the yoke; its rod rides on the bowl
        gn.cyl(T, W, (sx * 1.35, 2.90, -2.60), (sx * 1.35, 2.10, -2.95), 0.12, seg=14)
        # v24: the steering rams, barrel pinned to the tractor's frame, rod pinned to the gooseneck's yoke; the render
        # script turns each about its pin so they keep pointing at each other as the hitch steers
        s = "l" if sx > 0 else "r"
        A = (sx * STEER_A[0], STEER_Y, STEER_A[1])
        B = (sx * STEER_B[0], STEER_Y, STEER_B[1])
        u = norm(sub(B, A))
        k0, k1 = sorted((sx * 0.55, sx * 0.77))
        tr.span(T, W, (k0, STEER_Y - 0.12, STEER_A[1] - 0.02), (k1, STEER_Y + 0.12, STEER_A[1] + 0.10))   # frame clevis
        brl = Part("steer_barrel_" + s, A, tr)
        brl.cyl(T, W, A, add(A, mul(u, STEER_BARREL)), 0.10, seg=14)
        brl.cyl(S, STEEL, add(A, mul(u, STEER_BARREL - 0.04)), add(A, mul(u, STEER_BARREL + 0.01)), 0.115, seg=14)  # gland
        brl.cyl(S, STEEL, (A[0] - 0.12, A[1], A[2]), (A[0] + 0.12, A[1], A[2]), 0.045, seg=10)      # pin
        g0, g1 = sorted((sx * 0.42, sx * 0.72))
        gn.span(T, W, (g0, STEER_Y - 0.08, STEER_B[1] - 0.11), (g1, STEER_Y + 0.08, STEER_B[1] + 0.11))   # yoke ear
        rod = Part("steer_rod_" + s, B, gn)
        rod.cyl(S, STEEL, B, add(B, mul(u, -STEER_ROD)), 0.055, seg=12)
        rod.cyl(S, STEEL, (B[0], B[1] - 0.10, B[2]), (B[0], B[1] + 0.10, B[2]), 0.075, seg=12)    # rod eye on its pin

    # -- the bowl (hangs off the trunnions) -------------------------------------------------------------------
    bw = Part("bowl", TRUN)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BOWL_X - 0.10), sx * BOWL_X))
        bw.span(P, W, (x0, FLOOR_Y + 0.05, BOWL_BACK), (x1, SIDE_TOP, EDGE_Z - 0.10))            # side plate
        bw.span(T, W, (x0 - 0.02, SIDE_TOP - 0.12, BOWL_BACK), (x1 + 0.02, SIDE_TOP + 0.04, EDGE_Z - 0.10))  # top rail
        bw.span(T, W, (x0 - 0.02, FLOOR_Y, BOWL_BACK), (x1 + 0.02, FLOOR_Y + 0.15, EDGE_Z - 0.10))  # bottom rail
        bw.cyl(S, STEEL, (sx * 1.35, 1.55, -3.05), (sx * 1.35, 2.35, -2.75), 0.07, seg=12)  # lift ram rod
        bw.span(T, W, (sx * 1.35 - 0.10, 1.40, -3.20), (sx * 1.35 + 0.10, 1.60, -2.95))   # rod bracket
        bw.cyl(S, STEEL, (sx * 1.35, 1.50, -3.07), (sx * BOWL_X, 1.50, -3.07), 0.09, seg=12)
    for lo, hi in seal_spans():
        bw.span(T, W, lo, hi)                                                          # front strip and side ledges (v14b)
    for sx in (1, -1):
        bw.cyl(S, STEEL, (sx * 0.60, FLOOR_Y - 0.10, -6.60), (sx * 0.60, FLOOR_Y - 0.25, -4.20), 0.08, seg=12)  # tip ram
    bw.span(T, W, (-BED_X, FLOOR_Y - 0.25, -4.30), (BED_X, FLOOR_Y - 0.10, -4.10))          # tip ram cross member
    bw.span(T, W, (-BOWL_X, SIDE_TOP - 0.20, BOWL_BACK - 0.20), (BOWL_X, SIDE_TOP + 0.04, BOWL_BACK))   # rear portal beam
    bw.span(T, W, (-BOWL_X, FLOOR_Y, BOWL_BACK - 0.20), (BOWL_X, FLOOR_Y + 0.20, BOWL_BACK))             # rear sill
    for sx in (1, -1):
        x0, x1 = sorted((sx * (RAIL_X - 0.06), sx * (RAIL_X + 0.06)))
        top = APRON_AT[1] + APRON_LIFT + 1.80                                         # 5.0 m
        bw.span(T, W, (x0, 0.90, RAIL_Z - 0.08), (x1, top, RAIL_Z + 0.08))                         # apron guide rail
        bw.span(T, W, (x0, SIDE_TOP - 0.10, RAIL_Z - 0.60), (x1, SIDE_TOP + 0.05, RAIL_Z + 0.08))  # rail brace on the side's top
        bw.span(T, W, (x0, top - 0.10, RAIL_Z - 0.10), (x1, top, RAIL_Z + 0.10))                   # rail cap
    # -- the apron (v22): a curved front gate lifting straight up, its shoes riding the guide rails
    ap = Part("apron", APRON_AT)
    for c, h, ax in apron_boxes():
        ap.box(P, W, c, h, ax)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BOWL_X - 0.12), sx * (RAIL_X + 0.10)))
        for y in (1.05, 2.40):
            ap.span(T, W, (x0, y, RAIL_Z - 0.13), (x1, y + 0.20, RAIL_Z + 0.13))                   # guide shoe round the rail
    # -- the tipping floor (v14): floor and back wall, hinged across the floor's front edge
    bd = Part("bed", TIP_PIN)
    for lo, hi in bed_spans():
        bd.span(P, W, lo, hi)
    for y in (1.10, 1.80):
        bd.span(T, W, (-BED_X + 0.05, y - 0.06, BED_BACK - 0.20), (BED_X - 0.05, y + 0.06, BED_BACK - 0.08))   # back wall stiffeners
    for x in (-0.60, 0.60):
        bd.span(T, W, (x - 0.08, FLOOR_Y - 0.10, BED_BACK - 0.08), (x + 0.08, FLOOR_Y, TIP_PIN[2] - 0.10))     # floor runners
    bd.cyl(S, STEEL, (-BED_X, TIP_PIN[1] - 0.06, TIP_PIN[2]), (BED_X, TIP_PIN[1] - 0.06, TIP_PIN[2]), 0.06, seg=12)  # hinge pin
    # -- the cutting edge: a sloped plate from the edge up to the floor, its steel strip at the front
    ed = Part("edge", EDGE_PIN)
    ed.box(P, W, *edge_plate())
    ed.span(S, STEEL, (-BOWL_X + 0.08, EDGE_Y, EDGE_Z - 0.12), (BOWL_X - 0.08, EDGE_Y + 0.08, EDGE_Z + 0.02))
    # the rear frame, the axle and the rear engine
    bw.span(T, W, (-0.95, 0.80, REAR_Z - 0.35), (0.95, 1.25, BOWL_BACK))
    bw.span(T, W, (-0.90, 0.90, REAR_Z - 0.40), (0.90, 1.25, REAR_Z + 0.40))     # rear axle housing
    bw.span(P, W, (-0.82, 1.25, -9.55), (0.82, 2.60, -7.25))                       # rear engine hood
    bw.span(D, DARK, (-0.70, 1.35, -9.68), (0.70, 2.50, -9.55))                    # rear radiator
    bw.span(T, W, (-0.85, 0.85, -10.10), (0.85, 1.55, -9.70))                      # push block
    bw.cyl(D, DARK, (-0.45, 2.60, -8.00), (-0.45, 3.30, -8.00), 0.07, seg=12)      # rear stack
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.84, sx * 1.62))
        bw.span(P, W, (x0, 2.05, REAR_Z - 1.05), (x1, 2.12, REAR_Z + 0.95))       # rear fenders
        bw.span(L, (1.0, 0.1, 0.05), (sx * 0.55 - 0.08, 2.20, -9.58), (sx * 0.55 + 0.08, 2.32, -9.54))   # tail lamps
    return [tr, gn, bw, bd, ed, ap]   # roots, each drawn by its body or posed joint


def v3(p):
    return "[%.3f, %.3f, %.3f]" % tuple(p)


def bx(lo, hi, extra=""):
    c = [(a + b) / 2 for a, b in zip(lo, hi)]
    h = [(b - a) / 2 for a, b in zip(lo, hi)]
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f]%s }," % (*h, *c, extra)


def edge_shape():
    c, h, ax = edge_plate()
    deg = math.degrees(math.atan2(ax[2][1], ax[2][2]))     # +z tipped up by this
    return "  { box = [%.3f, %.3f, %.3f], at = [%.3f, %.3f, %.3f], rot_deg = [%.2f, 0, 0], grains = true }," % (*h, *c, -deg)


def item_toml():
    t = []
    a = t.append
    a(f"""# Big Dig twin-engine scraper: drives, steers, lifts its bowl, loads by pushing and unloads on its tipping floor. Built by tools/build_scraper.py.
# The item frame: +x left, +y up, +z forward, the origin on the ground under the hitch.
name = "Big Dig twin scraper"

[scripts]
step = "{MESH}_step.luau"
render = "{MESH}_render.luau"

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
axes = ["left", "up", "forward"]
color = {GREEN}
trim = {BLACK}

# The tractor: front axle, front engine and the cab.
[[body]]
name = "tractor"
part = "tractor"
mass = 15000
center_of_mass = [0.0, 1.30, 1.60]
damping = {{ linear = 0.0, angular = 0.2 }}
hull = true
nose = {{ run = 0.6, rise = 0.35 }}
grains = true
shape = [
{bx((-0.55, 0.75, -0.40), (0.55, 1.35, 4.18))}
{bx((-0.78, 1.35, 1.55), (0.78, 2.35, 3.90))}
{bx((0.15, 1.35, 0.05), (1.40, 3.56, 1.55))}
{bx((-1.25, 1.35, 0.15), (-0.15, 2.20, 1.45))}
]

# The gooseneck and its yoke and draft arms, on the kingpin.
[[body]]
name = "gooseneck"
part = "gooseneck"
origin = {v3(HITCH)}
mass = 4000
center_of_mass = [0.0, 2.60, -1.80]
damping = {{ linear = 0.0, angular = 0.2 }}
shape = [
{bx((-0.42, 0.90, -0.75), (0.42, 1.90, -0.15))}
{bx((-0.47, 2.00, -1.40), (0.47, 3.35, -0.60))}
{bx((-1.78, 2.85, -2.75), (1.78, 3.30, -2.30))}
{bx((1.61, 1.00, -3.60), (1.79, 3.00, -2.55))}
{bx((-1.79, 1.00, -3.60), (-1.61, 3.00, -2.55))}
]

# The bowl, with the rear axle and the rear engine, on the trunnions.
[[body]]
name = "bowl"
part = "bowl"
origin = {v3(TRUN)}
mass = 18000
center_of_mass = [0.0, 1.40, -6.80]
damping = {{ linear = 0.0, angular = 0.2 }}
shape = [
{chr(10).join(bx(lo, hi) for lo, hi in seal_spans())}
{bx((BOWL_X - 0.10, FLOOR_Y + 0.05, BOWL_BACK), (BOWL_X, SIDE_TOP, EDGE_Z - 0.10))}
{bx((-BOWL_X, FLOOR_Y + 0.05, BOWL_BACK), (-BOWL_X + 0.10, SIDE_TOP, EDGE_Z - 0.10))}
{bx((-BOWL_X, FLOOR_Y, BOWL_BACK - 0.20), (BOWL_X, FLOOR_Y + 0.20, BOWL_BACK))}
{bx((-0.95, 0.80, REAR_Z - 0.40), (0.95, 2.60, BOWL_BACK))}
{bx((-0.82, 1.25, -9.68), (0.82, 2.60, REAR_Z - 0.40))}
{bx((-0.85, 0.85, -10.10), (0.85, 1.55, -9.68))}
]

# v14: the tipping floor: the floor and back wall, a body of its own on the hinge "tip_pin"; the load rides it.
[[body]]
name = "bed"
part = "bed"
origin = {v3(TIP_PIN)}
mass = 2500
center_of_mass = [0.0, 1.00, -5.80]
damping = {{ linear = 0.0, angular = 0.2 }}
shape = [
{chr(10).join(bx(lo, hi, ", grains = true" + NG) for lo, hi in bed_spans())}
]

# The apron: a posed part, its boxes shapes of the bowl moved with its joint.
[[body]]
name = "apron"
part = "apron"
origin = {v3(APRON_AT)}
grains = true
shape = [
{chr(10).join(box_row(c, h, ax, NG) for c, h, ax in apron_boxes())}
]

# The cutting edge: a cutting body of its own (a cutting body carries no wheels), held to the bowl.
[[body]]
name = "edge"
part = "edge"
origin = {v3(EDGE_PIN)}
mass = 1500
inertia = "shapes"
cut = {{ sharpness = 0.02, face = {{ width = {2 * (BOWL_X - 0.08):.2f}, height = 0.30, thickness = 0.06, at = [0.0, {EDGE_Y + 0.12:.2f}, {EDGE_Z - 0.10:.2f}] }} }}
shape = [
{edge_shape()}
{bx((-BOWL_X + 0.08, EDGE_Y, EDGE_Z - 0.12), (BOWL_X - 0.08, EDGE_Y + 0.08, EDGE_Z + 0.02), ", grains = true")}
]

[[joint]]
name = "hitch"
kind = "articulation"
parent = "tractor"
child = "gooseneck"
at = {v3(HITCH)}
axes = [
  {{ name = "roll", axis = [0.0, 0.0, 1.0], min_deg = -15, max_deg = 15 }},
  {{ name = "steer", axis = [0.0, 1.0, 0.0], min_deg = -55, max_deg = 55, hz = 4.0, damping = 1.0 }},
]

[[steer]]
name = "steering"
joint = "hitch.steer"
engine = "engine"
ask = "steer.value"
held = true
torque = 700000
rate_deg = 30

[[roll_spring]]
name = "roll_spring"
joint = "hitch.roll"
body = "tractor"
axle = "front_axle"
k = 10.0
from_deg = 0.5
to_deg = 3
max = 0.3

# The bowl's lift: positive raises the cutting edge (the bowl turns tail-down about the trunnions).
[[joint]]
name = "lift"
kind = "hinge"
parent = "gooseneck"
child = "bowl"
at = {v3(TRUN)}
axis = [-1.0, 0.0, 0.0]
min_deg = {LIFT_MIN}
max_deg = {LIFT_MAX}

[[ram]]
name = "lift_ram"
joint = "lift"
pump = "pump"
ask = "bowl.value"
rate_deg = 6
force = 900000
lever = 1.5
revs = {{ rise = 0.35, strain = 0.45 }}

# The apron (v22): + lifts it straight up its guide rails, upright, clear ahead of the tipped floor.
[[joint]]
name = "apron_slide"
kind = "slider"
posed = true
parent = "bowl"
child = "apron"
at = {v3(APRON_AT)}
axis = [0.0, 1.0, 0.0]
min = 0
max = {APRON_LIFT}

[[ram]]
name = "apron_ram"
joint = "apron_slide"
pump = "pump"
ask = "apron.value"
rate = 0.8

# v14: the tipping floor's hinge, across the floor's front edge: + raises its back end, pouring the load forward.
[[joint]]
name = "tip_pin"
kind = "hinge"
parent = "bowl"
child = "bed"
at = {v3(TIP_PIN)}
axis = [1.0, 0.0, 0.0]
min_deg = 0
max_deg = {TIP_MAX}

# Asked by the step script's value "tipcmd": the eject lever, raising only with the apron open.
[[ram]]
name = "tip_ram"
joint = "tip_pin"
pump = "pump"
ask = "tipcmd.value"
rate_deg = 10
force = 1200000
lever = 1.5

[[value]]
name = "tipcmd"

# The edge's pin: a ram with no pump is a closed column of oil that holds where it stands.
[[joint]]
name = "edge_pin"
kind = "hinge"
parent = "bowl"
child = "edge"
at = {v3(EDGE_PIN)}
axis = [-1.0, 0.0, 0.0]
min_deg = -1
max_deg = 1

[[ram]]
name = "edge_hold"
joint = "edge_pin"
rate_deg = 1

# v14: the load, on the tipping floor: its own hopper with upright sides, the closed end at the back wall and the
# lip at the front, over the edge. It pours over the lip while the floor stands tipped past 2 degrees.
[[container]]
name = "load"
body = "bed"
metal = true
tip = "tip_pin"
hopper = {{ {", ".join("%s = %s" % (k, v) for k, v in HOPPER.items())} }}

[wheels]
radius = {R_WHEEL}
width = {W_WHEEL}
mass = 700
suspension_min = 0.0
suspension_max = 0.15
suspension_freq = 2.0
suspension_damping = 0.6
tyre_freq = 2.0
tyre_damping = 0.6
ride_damping = 0.3
rim_radius = 0.37
friction = 1.0
wear = 4
tyre_pressure = 300
shear_gain = 1
color = [0.10, 0.10, 0.10]
rolling_resistance = 0.03
compact_depth = 0.6

[[axle]]
name = "front_axle"
body = "tractor"
z = {FRONT_Z}
y = {HUB_Y:.3f}
track = {TRACK}
mount = "strut"

[[axle]]
name = "rear_axle"
body = "bowl"
z = {REAR_Z}
y = {HUB_Y:.3f}
track = {TRACK}
mount = "tyre"

[[seat]]
name = "cab"
body = "tractor"
eye = [0.78, 3.20, 0.80]
spring = {{ hz = 1.6, damping = 0.35, travel = 0.03 }}
fov_deg = 80
chase_focus = {{ body = "bowl", at = [0.0, 1.5, -4.5] }}
chase_set = "drive"
chase_speed_full = 12
chase_distance_scale = 1.5

[[control]]
name = "throttle"
label = "Drive"
kind = "axis"
ends = ["reverse", "forward"]
key = "W / S"
pad = "RT / LT"
stick = "-left y"

[[control]]
name = "steer"
label = "Steer"
kind = "axis"
ends = ["right", "left"]
key = "A / D"
pad = "-LS x"
stick = "-left x"

[[control]]
name = "brake"
label = "Brake / handbrake"
kind = "hold"
key = "Space"
pad = "d-pad left"
stick = "left button 2"

[[control]]
name = "park"
label = "Parking brake"
kind = "hold"

[[control]]
name = "range"
kind = "select"
positions = [0.15, 0.3, 0.55, 1.0]
start = 3

[[control]]
name = "apron"
label = "Apron"
kind = "axis"
ends = ["close", "open"]
key = "G / H"
pad = "RS x"

[[control]]
name = "eject"
label = "Tip floor"
kind = "axis"
ends = ["lower", "tip"]
key = "Q / E"
pad = "LB + RS x"

[[control]]
name = "bowl"
label = "Bowl"
kind = "axis"
ends = ["lower", "raise"]
key = "Down / Up"
pad = "LB + RS y"
stick = "right y"

# Two engines of ~210 kW each, as one.
[[engine]]
name = "engine"
seat = "cab"
start_s = 0.6
idle_rpm = 650
rated_rpm = 2100
power = 420000

[[pump]]
name = "pump"
engine = "engine"

[[wheel_drive]]
name = "drive"
engine = "engine"
axles = ["front_axle", "rear_axle"]
throttle = "throttle.value"
brake = "brake.value"
park = "park.value"
rimpull = 260000
rise_s = 0.5
brake_rise_s = 0.1
climb_boost = 6.0
top_speed = 13.5
engine_brake = 0
engine_drag = 45000
engine_drag_speed = 2.0
engine_drag_downshift = 0.45
shuttle_brake = 0.70
stall_rpm = 1500
gear_ratios = [6.0, 3.4, 2.0, 1.1]
reverse_ratios = [-1.1]
differential_ratio = 25

[[lamp]]
part = "tractor"
at = [0.60, 2.17, 4.06]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "tractor"
at = [-0.60, 2.17, 4.06]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "bowl"
kind = "tail"
at = [0.55, 2.26, -9.58]
aim = [0.0, -0.15, -1.0]

[[lamp]]
part = "bowl"
kind = "tail"
at = [-0.55, 2.26, -9.58]
aim = [0.0, -0.15, -1.0]

[exhaust]
part = "tractor"
at = [0.45, 3.25, 2.40]
aim = [0.0, 1.0, 0.0]

# Placeholder voice: the game's hauler recordings, until the owner's own engine is recorded.
[[engine_voice]]
name = "engine_voice"
engine = "engine"
gain = 0.2
load_lift = 0.0
cylinders = 8
strokes = 2
ignition = "compression"
pipe_m = 1.9
muffler_m = 0.9
muffler_area = 7.0
stack_m = 1.6
packing_hz = 1000
outlet_hz = 1000
knock = 0.9
block_modes_hz = [440, 780, 1260, 1950, 2950]
valves = 1.0
turbo = 1.0
spool_s = 1.3
fan = 1.0
wander = 0.010
samples = [{{ file = "engine_hauler_1.wav", rpm = 644 }}, {{ file = "engine_hauler_2.wav", rpm = 1512, at_rpm = 1150 }}, {{ file = "engine_hauler_3.wav", rpm = 1604, at_rpm = 1400 }}, {{ file = "engine_hauler_4.wav", rpm = 1909 }}]
sample_gain = 1.11
sample_load_db = 3.0
sample_stretch = 1.3
start = {{ file = "hauler_start.wav", gain = 1.28 }}

[[pump_voice]]
pump = "pump"
whine = false
relief = {{ file = "relief_valve_hiss.wav" }}

[[drive_voice]]
driveline_whine = 0.006
driveline_hiss = 0.1
driveline_hz = 1050
driveline_speed = 8.0
driveline_hiss_hz = 410
driveline_coast = 1.0
brake_hiss = "dump_truck_hiss.wav"
brake_hiss_gain = 0.3
brake_hiss_from = 2.0
brake_hiss_pitch = 0.2
park_brake = "dump_truck_hiss.wav"
park_brake_gain = 0.3
ground_gravel = "tyres_gravel.wav"
ground_gravel_gain = 0.6
ground_speed = 3.0

[[horn]]
file = "horn_1.wav"
release_s = 5.23
pitch = 0.9
""")
    text = "".join(t)
    a = text.index('name = "bowl"\npart = "bowl"')
    b0 = text.index("shape = [", a); b1 = text.index("\n]", b0)
    # v12: grains on each bowl shape, not the body (a passes plate needs its own grains, which a body-wide grains forbids)
    blk = text[b0:b1].replace(" },", ", grains = true" + NG + " },")
    return text[:b0] + blk + text[b1:]


NG = ", ground = false"   # v8: the bowl rides above the ground's reach; only the tyres and the edge meet it


STEP = """-- Big Dig scraper step script (tools/build_scraper.py).
-- Loading: the bowl fills by pushing; "Loading" shows while it is lowered past LOAD_DEG.
-- Unloading (v14): the eject lever works the tipping floor's ram through the value "tipcmd". It raises the floor only
-- with the apron open past APRON_OPEN, and lowers it whenever asked; the load pours over the front lip once the floor
-- stands past 2 degrees.
local LOAD_DEG = %(load_deg).1f
local APRON_OPEN = %(apron_open).1f
local tipcmd: any = nil
local mode = ""
local LOG = false         -- true for a test build: a status line to the game log every LOG_S while anything works
local LOG_S = 1.0
local logT = 0.0

function step(dt)
    if tipcmd == nil then
        tipcmd = machine.value("tipcmd")
    end
    local running = machine.running()
    local open = machine.joint("apron_slide") > APRON_OPEN
    local lever = machine.lever("eject")
    local tip = machine.joint("tip_pin")
    -- v20: hold the floor down: unless it is being tipped (or left tipped with the apron open), drive it onto its stop,
    -- so dirt under the bowl cannot lift it past the game's 2 degree pour.
    local ask = -1
    if lever < -0.05 then ask = lever
    elseif open and lever > 0.1 then ask = lever
    elseif open and tip >= 2 then ask = 0 end
    tipcmd:set(ask)
    local ejecting = running and (tip > 2 or (open and lever > 0.1))
    local lowered = running and not ejecting and machine.joint("lift") < LOAD_DEG
    if LOG then
        logT += dt
        local apron = machine.joint("apron_slide")
        if logT >= LOG_S and running and (lowered or ejecting or apron > 0.05 or tip > 0.5 or math.abs(lever) > 0.05) then
            logT = 0
            print(string.format("scraper lift %%.1f deg load %%.3f | apron %%.2f m tip %%.1f deg lever %%.2f | %%s%%s | speed %%.1f m/s cut %%.0f kN",
                machine.joint("lift"), machine.joint_load("lift"), apron, tip, lever,
                if lowered then "LOADING" else "", if ejecting then "EJECTING" else "",
                machine.forward_speed(), machine.cut_force() / 1000))
        end
    end
    local now = if ejecting then "Ejecting" elseif lowered then "Loading" else ""
    if now ~= mode then
        if now ~= "" then machine.toast(now) elseif mode == "Loading" then machine.toast("Bowl up") end
        mode = now
    end
end
""" % dict(load_deg=LOAD_DEG, apron_open=APRON_OPEN)


MOD_TOML = f"""# Big Dig twin-engine scraper, built by tools/build_scraper.py.
format = 2
id = "{MOD_ID}"
name = "Big Dig twin scraper"
author = "Big Dig"
version = {VERSION}

[[item]]
id = "{ITEM}"
file = "{ITEM}.toml"
"""

def render_script():
    """v24: the render script: aims the steering rams' barrels and rods at each other's pins as the hitch steers."""
    return """-- Big Dig scraper render script (tools/build_scraper.py, v24).
-- Turns each steering ram's barrel about its pin on the tractor and its rod about its pin on the gooseneck, so the two
-- keep pointing at each other and the rod slides in its barrel as the hitch steers. The steer is read from the two
-- bodies' facings, so it needs no sign convention. The pins stand round the hitch's upright axis at x = z = 0.
local tractor = machine.body("tractor")
local goose = machine.body("gooseneck")
local UP = vector.create(0, 1, 0)
local AX, AZ, BX, BZ = %.3f, %.3f, %.3f, %.3f
local rams = {}
for _, side in ipairs({ { "l", 1 }, { "r", -1 } }) do
	table.insert(rams, { barrel = machine.part("steer_barrel_" .. side[1]), rod = machine.part("steer_rod_" .. side[1]), sx = side[2] })
end

local function heading(x, z)
	return math.atan2(x, z)
end

function render(dt)
	local fg = goose:forward()
	local gx = -vector.dot(fg, tractor:right())          -- the gooseneck's forward in the tractor's frame (+x its left)
	local gz = vector.dot(fg, tractor:forward())
	local phi = math.atan2(gx, gz)                       -- the gooseneck's turn about +y on the tractor
	local c, s = math.cos(phi), math.sin(phi)
	for _, r in ipairs(rams) do
		local ax, bx = r.sx * AX, r.sx * BX
		-- the rod's pin, carried round by the gooseneck, seen from the tractor
		local bxt, bzt = bx * c + BZ * s, -bx * s + BZ * c
		r.barrel:spin(math.deg(heading(bxt - ax, bzt - AZ) - heading(bx - ax, BZ - AZ)), UP)
		-- the barrel's pin seen from the gooseneck
		local axg, azg = ax * c - AZ * s, ax * s + AZ * c
		r.rod:spin(math.deg(heading(axg - bx, azg - BZ) - heading(ax - bx, AZ - BZ)), UP)
	end
end
""" % (STEER_A[0], STEER_A[1], STEER_B[0], STEER_B[1])


SOUNDS = ["engine_hauler_1.wav", "engine_hauler_2.wav", "engine_hauler_3.wav", "engine_hauler_4.wav",
          "hauler_start.wav", "relief_valve_hiss.wav", "dump_truck_hiss.wav", "tyres_gravel.wav", "horn_1.wav"]


def main():
    if os.path.isdir(OUT):
        for f in os.listdir(OUT):
            os.remove(os.path.join(OUT, f))
    else:
        os.makedirs(OUT)
    parts = build_model()
    glb = os.path.join(OUT, MESH + ".glb")
    tris, nparts = write_glb(glb, parts)
    print("model: %d triangles, %d parts" % (tris, nparts))
    files = {ITEM + ".toml": item_toml(), "mod.toml": MOD_TOML, MESH + "_step.luau": STEP, MESH + "_render.luau": render_script()}
    for nm, text in files.items():
        with open(os.path.join(OUT, nm), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for s in SOUNDS:
        shutil.copyfile(os.path.join(HAULER, s), os.path.join(OUT, s))
    r = subprocess.run([sys.executable, "-I", os.path.join(KIT, "tools", "mod_build.py"), OUT], capture_output=True, text=True)
    print("mod_build:", (r.stdout + r.stderr).strip()[-800:])
    if r.returncode:
        sys.exit(1)
    os.remove(glb)
    r = subprocess.run(["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT, "--skip", "^(apron)"], capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1200:])
    if r.returncode:
        sys.exit(1)


if __name__ == "__main__":
    main()
