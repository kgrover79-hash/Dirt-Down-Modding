r"""Build the Big Dig twin-engine scraper (mods\bigdig_scraper) from scratch: no outside model.

An old-style twin-engine wheel tractor-scraper (Terex lime, black trim), a 24-yard class machine, checked against the TS-24 brochure.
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
from build_paver import Part, write_glb, add, sub, mul, norm, cross, dot   # the paver's GLB writer

KIT = os.path.join(ROOT, "reference", "dirt_town_mods_zip_20261220")
HAULER = os.path.join(KIT, "examples", "articulated_hauler")
OUT = os.path.join(ROOT, "mods", "bigdig_scraper")

MOD_ID = ITEM = MESH = "bigdig_scraper"
VERSION = 30

# ---------------------------------------------------------------------------------------------------------------
# Colours: "paint" is tinted by [model] color (white here), "trim" by [model] trim.
GREEN = [0.62, 0.68, 0.12]             # v26: Terex lime, from the TS-24 brochure (was the darker [0.20, 0.42, 0.17])
BLACK = [0.07, 0.07, 0.07]
W = (1.0, 1.0, 1.0)
DARK = (0.10, 0.10, 0.11)
STEEL = (0.62, 0.63, 0.65)
GLASS = (0.30, 0.38, 0.42)
LAMP = (1.0, 0.95, 0.80)

# Dimensions (metres)
R_WHEEL, W_WHEEL, TRACK = 1.09, 0.85, 2.55     # v26: 33.5-33 tyres (brochure rolling radius 1.09 m); track out 0.10 keeps the inner tread at 0.85
FRONT_Z, REAR_Z = 0.235, -8.30         # the axles (v27: front 1.90 -> 0.235, the hitch just behind it; wheelbase 8.535 as the brochure)
HUB_Y = 0.95 + 0.12                    # the axle row's y in the item frame (kept from the 0.95 m tyres: the bigger tyres stand the whole machine 0.14 m higher)
HITCH = (0.0, 2.10, 0.0)               # the kingpin, the articulation (v28: 1.30 -> 2.10, the gooseneck on a tower over the tyres)
TRUN = (0.0, 1.00, -4.45)              # the draft arms' trunnions, the lift hinge (v27: -3.60 -> -4.45, between the 1st and 2nd ribs)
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
APRON_LIFT = 1.50                      # v26: 1.50 (was 2.20): its top stays under the floor's back wall tipped to 90 (4.24 m)
APRON_OPEN = 1.0                       # the floor may tip with the apron lifted past this (m)
RAIL_X, RAIL_Z = 1.64, EDGE_Z - 0.30   # the guide rails on the bowl sides
# v14: the tipping floor ("bed"): the floor and back wall as a body of their own, hinged across the floor's front edge;
# + raises its back end, so the settled load pours forward over the front lip, ahead of the edge.
TIP_PIN = (0.0, 0.67, -3.45)
TIP_MAX = 90.0                         # v26: 90 (v18 60): the back wall ends as a roof over the apron at 4.24-4.32 m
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
    for (y0, z0), (y1, z1) in (((1.00, EDGE_Z - 0.10), (1.70, EDGE_Z - 0.22)), ((1.70, EDGE_Z - 0.22), (2.66, EDGE_Z - 0.42))):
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


def tri_out(part, mat, col, a, b, c, n):
    """v29: one triangle, wound to face n."""
    if dot(cross(sub(b, a), sub(c, a)), n) < 0:
        b, c = c, b
    pos, nrm, cols, idx = part.prim(mat)
    i = len(pos)
    for q in (a, b, c):
        pos.append(sub(q, part.origin)); nrm.append(n); cols.append(col)
    idx += [i, i + 1, i + 2]


def quad_out(part, mat, col, a, b, c, d, n):
    """v29: one flat quad, wound to face n."""
    if dot(cross(sub(b, a), sub(c, a)), n) < 0:
        a, b, c, d = a, d, c, b
    part.quad(mat, col, a, b, c, d, n)


def prism_yz(part, mat, col, poly, x0, x1):
    """v29: a solid from a convex polygon of (y, z) points, across x0..x1."""
    cy = sum(q[0] for q in poly) / len(poly)
    cz = sum(q[1] for q in poly) / len(poly)
    for x, sgn in ((x1, 1.0), (x0, -1.0)):
        pts = [(x, q[0], q[1]) for q in poly]
        for i in range(1, len(pts) - 1):
            tri_out(part, mat, col, pts[0], pts[i], pts[i + 1], (sgn, 0.0, 0.0))
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        dy, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dy, dz)
        if L < 1e-6:
            continue
        ny, nz = dz / L, -dy / L
        if ny * ((a[0] + b[0]) / 2 - cy) + nz * ((a[1] + b[1]) / 2 - cz) < 0:
            ny, nz = -ny, -nz
        quad_out(part, mat, col, (x0, a[0], a[1]), (x1, a[0], a[1]), (x1, b[0], b[1]), (x0, b[0], b[1]), (0.0, ny, nz))


def arc_pt(cy, cz, r, a):
    """(y, z) on a circle round (cy, cz), angle a degrees from straight up, + toward the front."""
    return (cy + r * math.cos(math.radians(a)), cz + r * math.sin(math.radians(a)))


def annulus_yz(part, mat, col, cy, cz, r0, r1, a0, a1, x0, x1, n=24):
    """v29: a solid curved band between radii r0 and r1 round the axis (y cy, z cz), from a0 to a1 degrees."""
    for i in range(n):
        b0, b1 = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
        prism_yz(part, mat, col, [arc_pt(cy, cz, r0, b0), arc_pt(cy, cz, r1, b0), arc_pt(cy, cz, r1, b1), arc_pt(cy, cz, r0, b1)], x0, x1)


def tube_arc(part, mat, col, x, cy, cz, r, a0, a1, tr, n=16):
    """v29: a round bar bent along an arc at x: a fender's rolled lip."""
    pts = [arc_pt(cy, cz, r, a0 + (a1 - a0) * i / n) for i in range(n + 1)]
    for (ya, za), (yb, zb) in zip(pts, pts[1:]):
        part.cyl(mat, col, (x, ya, za), (x, yb, zb), tr, seg=10)


def round_top_box(part, mat, col, x_half, y0, y1, z0, z1, R):
    """v29: an engine hood: a box with its two long top edges rounded at radius R."""
    part.span(mat, col, (-x_half, y0, z0), (x_half, y1 - R, z1))
    part.span(mat, col, (-(x_half - R), y1 - R, z0), (x_half - R, y1, z1))
    for sx in (1, -1):
        part.cyl(mat, col, (sx * (x_half - R), y1 - R, z0), (sx * (x_half - R), y1 - R, z1), R, seg=20)


# v30: the dash's strip font (from tools/build_planer.py, with O, W, K, V, Y, 4, 6, 7, 8 added): each glyph's strokes,
# polylines on a 2 wide by 4 tall grid
_S = [[(2, 4), (0, 4), (0, 2), (2, 2), (2, 0), (0, 0)]]
GLYPHS = {
    "A": [[(0, 0), (0, 3), (1, 4), (2, 3), (2, 0)], [(0, 2), (2, 2)]],
    "B": [[(0, 0), (0, 4), (1.5, 4), (2, 3.5), (2, 2.5), (1.5, 2), (0, 2)], [(1.5, 2), (2, 1.5), (2, 0.5), (1.5, 0), (0, 0)]],
    "C": [[(2, 4), (0, 4), (0, 0), (2, 0)]],
    "D": [[(0, 0), (0, 4), (1.2, 4), (2, 3), (2, 1), (1.2, 0), (0, 0)]],
    "E": [[(2, 4), (0, 4), (0, 0), (2, 0)], [(0, 2), (1.5, 2)]],
    "F": [[(2, 4), (0, 4), (0, 0)], [(0, 2), (1.5, 2)]],
    "G": [[(2, 4), (0, 4), (0, 0), (2, 0), (2, 2), (1, 2)]],
    "H": [[(0, 0), (0, 4)], [(2, 0), (2, 4)], [(0, 2), (2, 2)]],
    "I": [[(1, 0), (1, 4)], [(0.3, 4), (1.7, 4)], [(0.3, 0), (1.7, 0)]],
    "K": [[(0, 0), (0, 4)], [(2, 4), (0, 2), (2, 0)]],
    "L": [[(0, 4), (0, 0), (2, 0)]],
    "M": [[(0, 0), (0, 4), (1, 2), (2, 4), (2, 0)]],
    "N": [[(0, 0), (0, 4), (2, 0), (2, 4)]],
    "O": [[(0.5, 0), (0, 0.5), (0, 3.5), (0.5, 4), (1.5, 4), (2, 3.5), (2, 0.5), (1.5, 0), (0.5, 0)]],
    "P": [[(0, 0), (0, 4), (2, 4), (2, 2), (0, 2)]],
    "R": [[(0, 0), (0, 4), (2, 4), (2, 2), (0, 2), (2, 0)]],
    "S": _S,
    "T": [[(0, 4), (2, 4)], [(1, 4), (1, 0)]],
    "U": [[(0, 4), (0, 0), (2, 0), (2, 4)]],
    "V": [[(0, 4), (1, 0), (2, 4)]],
    "W": [[(0, 4), (0.5, 0), (1, 2), (1.5, 0), (2, 4)]],
    "X": [[(0, 0), (2, 4)], [(0, 4), (2, 0)]],
    "Y": [[(0, 4), (1, 2), (2, 4)], [(1, 2), (1, 0)]],
    "/": [[(0, 0), (2, 4)]],
    "0": [[(0, 0), (0, 4), (2, 4), (2, 0), (0, 0)]],
    "1": [[(1, 0), (1, 4), (0.4, 3.4)]],
    "2": [[(0, 4), (2, 4), (2, 2), (0, 2), (0, 0), (2, 0)]],
    "3": [[(0, 4), (2, 4), (2, 0), (0, 0)], [(0.5, 2), (2, 2)]],
    "4": [[(0, 4), (0, 2), (2, 2)], [(2, 4), (2, 0)]],
    "5": _S,
    "6": [[(2, 4), (0, 4), (0, 0), (2, 0), (2, 2), (0, 2)]],
    "7": [[(0, 4), (2, 4), (0.8, 0)]],
    "8": [[(0, 0), (0, 4), (2, 4), (2, 0), (0, 0)], [(0, 2), (2, 2)]],
    "9": [[(0, 0), (2, 0), (2, 4), (0, 4), (0, 2), (2, 2)]],
}


def cab_inside(tr):
    """v29: the cab's inside, from the owner's photos: floor and mat, the high-backed seat, the wood-grain dash with its
    gauges under a black stripe, the three-spoke wheel, the brake and twin throttle pedals, and the three levers.
    Returns the tachometer's needle part and the axis the cab script turns it about."""
    P, S, D = "paint", "steel", "dark"
    c = CAB
    x0, x1, z0, z1 = c["x0"], c["x1"], c["z0"], c["z1"]
    F = CAB_FLOOR
    tr.span(P, W, (x0, DECK_Y, z0), (x1, F, z1))                                                  # floor plate
    tr.span("paint:mat", W, (x0 + 0.04, F, z0 + 0.04), (x1 - 0.04, F + 0.01, z1 - 0.04))         # rubber mat
    for lo, hi in (((x0, F, z0), (x1, c["sill"], z0 + 0.04)), ((x0, F, z1 - 0.04), (x1, c["sill"], z1)),
                   ((x0, F, z0), (x0 + 0.04, c["sill"], z1)), ((x1 - 0.04, F, z0), (x1, c["sill"], z1))):
        tr.span(P, W, lo, hi)                                                                     # lower walls
    # the seat
    tr.span(D, DARK, (0.70, F, 1.28), (0.86, F + 0.16, 1.55))                                     # pedestal
    tr.span("paint:seat", W, (0.56, F + 0.16, 1.20), (1.00, F + 0.27, 1.68))                      # cushion
    tr.box("paint:seat", W, (0.78, F + 0.58, 1.15), (0.22, 0.31, 0.05), tilt_axes(-12))            # high back
    for x in (0.55, 1.01):
        tr.span(D, DARK, (x - 0.02, F + 0.42, 1.22), (x + 0.02, F + 0.46, 1.55))                  # arm rests
    # the dash: a wood-grain panel across the front, tilted to the driver's eye, a black stripe along its top
    DC = (0.785, 2.76, 2.13)
    n = norm(sub(SEAT_EYE, DC))
    ux = (1.0, 0.0, 0.0)
    uy = cross(ux, n)
    ax = (ux, uy, cross(ux, uy))
    PT = lambda u, v, d: add(DC, add(mul(ux, u), add(mul(uy, v), mul(n, d))))
    tr.span("paint:cabin", W, (x0 + 0.04, F, 2.06), (x1 - 0.04, 2.63, z1 - 0.04))                # cowl under it
    tr.box(D, DARK, PT(0, 0, -0.02), (0.49, 0.165, 0.012), ax)                                    # the panel's frame
    tr.box("paint:wood", W, DC, (0.46, 0.13, 0.012), ax)                                          # wood-grain panel
    tr.box("paint:stripe", W, PT(0, 0.150, 0.004), (0.49, 0.022, 0.010), ax)                      # black stripe
    for v in (0.141, 0.159):
        for u in (-0.33, 0.33):
            tr.box("paint:dial", W, PT(u, v, 0.0145), (0.14, 0.0018, 0.001), ax)                  # pin stripes on it
    # v30: the dials' faces read clockwise from lower left over 270 deg, as the driver sees them (his left is +u)
    def dial_uv(cu, cv, r, frac):
        a = math.radians(225.0 - 270.0 * frac)
        return cu - r * math.cos(a), cv + r * math.sin(a)
    def stroke(part, area, col, pa, pb, hw, d):
        dd = sub(pb, pa)
        ln = math.sqrt(dot(dd, dd))
        dd = mul(dd, 1.0 / ln)
        part.box(area, col, mul(add(pa, pb), 0.5), (hw, 0.0005, ln / 2 + hw), (cross(n, dd), n, dd))
    def label(text, cu, cv, h, d, area):
        """v30: text centred at (cu, cv) on the dash, h tall, in strips of paint, read left to right (toward -u)."""
        sc = h / 4.0
        u0 = cu + (3 * len(text) - 1) * sc / 2
        for k, ch in enumerate(text):
            for line in GLYPHS.get(ch, []):
                for (ga, gb), (gc, gd) in zip(line, line[1:]):
                    stroke(tr, area, W, PT(u0 - (3 * k + ga) * sc, cv - h / 2 + gb * sc, d),
                           PT(u0 - (3 * k + gc) * sc, cv - h / 2 + gd * sc, d), sc * 0.24, d)
    def gauge(u, v, r):
        tr.cyl(S, STEEL, PT(u, v, 0.006), PT(u, v, 0.016), r + 0.013, seg=24)                      # v30: chrome ring
        tr.cyl(D, DARK, PT(u, v, 0.008), PT(u, v, 0.018), r + 0.009, seg=24)                      # bezel
        tr.cyl("paint:dial", W, PT(u, v, 0.018), PT(u, v, 0.021), r, seg=24)                      # white face
    FACE = 0.0215                                                                                 # paint on a face
    WOOD = 0.0125                                                                                 # paint on the wood
    def ticks(cu, cv, r, n_div, long_every, r_long, r_short, red_from, hw):
        for i in range(n_div + 1):
            f = i / n_div
            ri = r_long if i % long_every == 0 else r_short
            area = "paint:needle" if f >= red_from - 1e-6 else "paint:tick"
            stroke(tr, area, W, PT(*dial_uv(cu, cv, ri, f), FACE), PT(*dial_uv(cu, cv, r, f), FACE), hw, FACE)
    def needle(part, cu, cv, frac, length, d):
        c = PT(cu, cv, d)
        u_, v_ = dial_uv(0.0, 0.0, 1.0, frac)
        dn = norm(add(mul(ux, u_), mul(uy, v_)))
        part.box("paint:needle", W, add(c, mul(dn, length / 2 - 0.004)), (length / 2, 0.0025, 0.001), (dn, cross(n, dn), n))
        part.cyl(D, DARK, add(c, mul(n, -0.002)), add(c, mul(n, 0.004)), 0.005, seg=8)
    # the tachometer: 0 to 2500 rpm, a tick each 100, numbered each 500, red from 2200
    TU, TV = 0.33, -0.02
    gauge(TU, TV, 0.075)
    ticks(TU, TV, 0.071, 25, 5, 0.058, 0.065, 22 / 25, 0.0011)
    for k, num in enumerate(("0", "5", "10", "15", "20", "25")):
        label(num, *dial_uv(TU, TV, 0.046, k / 5), 0.0095, FACE, "paint:tick")
    label("RPM", TU, TV - 0.030, 0.008, FACE, "paint:tick")
    label("X100", TU, TV - 0.043, 0.007, FACE, "paint:tick")
    label("TACH", TU, TV + 0.022, 0.007, FACE, "paint:tick")
    # the five small gauges: six divisions each, the last one red, a name under each
    SMALL = (("OIL", 0.17, None), ("WATER", 0.06, None), ("AMPS", -0.16, 0.50), ("AIR", -0.27, 0.72), ("TRANS", -0.38, 0.45))
    SV = 0.06
    for name, u, rest in SMALL:
        gauge(u, SV, 0.033)
        ticks(u, SV, 0.031, 6, 3, 0.022, 0.025, 1.0, 0.0009)
        label(name, u, SV - 0.054, 0.012, WOOD, "paint:label")
        if rest is not None:
            needle(tr, u, SV, rest, 0.026, 0.0225)                                                # these rest where they read
    gauge_parts = {}
    for name, key in (("OIL", "cab_oil"), ("WATER", "cab_water")):
        u = dict((s[0], s[1]) for s in SMALL)[name]
        gp = Part(key, PT(u, SV, 0.0225), tr)                                                     # v30: turned by the cab script
        needle(gp, u, SV, 0.0, 0.026, 0.0225)
        gauge_parts[key] = gp
    # the hourmeter: a window of counter digits, its name under it
    HU = -0.05
    tr.box(D, DARK, PT(HU, SV, 0.014), (0.036, 0.036, 0.006), ax)
    tr.box("paint:dial", W, PT(HU, SV, 0.0205), (0.030, 0.009, 0.0005), ax)
    label("04217", HU, SV, 0.0095, 0.0215, "paint:tick")
    label("HOURS", HU, SV - 0.054, 0.012, WOOD, "paint:label")
    # the switches and knobs, each named under it
    for u, name in ((0.16, "LIGHTS"), (0.05, "WIPER"), (-0.12, "THROTTLE"), (-0.22, "START"), (-0.32, "STOP")):
        tr.cyl("paint:knob", W, PT(u, -0.07, 0.012), PT(u, -0.07, 0.042), 0.014, seg=10)
        tr.cyl(S, STEEL, PT(u, -0.07, 0.008), PT(u, -0.07, 0.014), 0.019, seg=12)                 # v30: its collar
        label(name, u, -0.098, 0.009, WOOD, "paint:label")
    tr.cyl("lamp", (1.0, 0.1, 0.05), PT(-0.02, -0.07, 0.012), PT(-0.02, -0.07, 0.026), 0.012, seg=10)   # high-beam lamp
    tr.box("paint:knob", W, PT(-0.40, -0.07, 0.02), (0.03, 0.025, 0.008), ax)                     # parking brake handle
    label("BRAKE", -0.40, -0.104, 0.009, WOOD, "paint:label")
    pivot = PT(TU, TV, 0.026)
    nd = Part("cab_tach", pivot, tr)                                                              # the needle, turned
    d0 = norm(add(mul(ux, 0.707), mul(uy, -0.707)))                                                # resting at 0 rpm
    nd.box("paint:needle", W, add(pivot, mul(d0, 0.03)), (0.036, 0.004, 0.0015), (d0, cross(n, d0), n))
    nd.cyl(D, DARK, add(pivot, mul(n, -0.002)), add(pivot, mul(n, 0.005)), 0.009, seg=10)         # its hub
    # the wheel: three spokes on a column rising out of the cowl. v30: the wheel is a part of its own that the cab
    # script turns about the column with the hitch
    C = (0.78, 2.92, 1.90)
    wn = norm(sub(SEAT_EYE, C))
    e1, e2 = (1.0, 0.0, 0.0), cross(wn, (1.0, 0.0, 0.0))
    e2 = mul(e2, -1.0) if e2[1] < 0 else e2
    wh = Part("cab_wheel", C, tr)
    rim = [add(C, add(mul(e1, 0.20 * math.cos(2 * math.pi * i / 20)), mul(e2, 0.20 * math.sin(2 * math.pi * i / 20)))) for i in range(21)]
    for a, b in zip(rim, rim[1:]):
        beam(wh, D, DARK, a, b, 0.03, 0.03)                                                       # rim
    for t in (0.0, math.pi, 1.5 * math.pi):
        beam(wh, D, DARK, C, add(C, add(mul(e1, 0.19 * math.cos(t)), mul(e2, 0.19 * math.sin(t)))), 0.025, 0.015)   # spokes
    wh.cyl(D, DARK, add(C, mul(wn, -0.01)), add(C, mul(wn, 0.03)), 0.05, seg=14)                  # hub
    kp = add(C, add(mul(e1, 0.20 * math.cos(0.3 * math.pi)), mul(e2, 0.20 * math.sin(0.3 * math.pi))))
    wh.cyl("paint:knob", W, add(kp, mul(wn, 0.01)), add(kp, mul(wn, 0.075)), 0.018, seg=10)      # v30: the spinner knob
    beam(tr, D, DARK, add(C, mul(wn, -0.01)), (0.78, 2.52, 2.09), 0.06, 0.06)                     # column
    global WHEEL_AXIS
    WHEEL_AXIS = wn
    # the pedals: brake on the left, the twin engines' throttles on the right
    tr.box("paint:pedal", W, (1.02, F + 0.13, 1.98), (0.045, 0.10, 0.012), tilt_axes(40))
    tr.box(D, DARK, (0.58, F + 0.13, 1.98), (0.04, 0.11, 0.012), tilt_axes(40))
    tr.box(S, STEEL, (0.48, F + 0.13, 1.98), (0.035, 0.11, 0.008), tilt_axes(40))
    # the three levers (bowl, apron, tip) on a console right of the seat
    tr.span("paint:cabin", W, (0.20, F, 1.60), (0.46, 2.66, 1.95))
    tr.span(D, DARK, (0.24, 2.66, 1.77), (0.42, 2.665, 1.88))
    for x in (0.27, 0.33, 0.39):
        tr.cyl(S, STEEL, (x, 2.66, 1.82), (x, 2.98, 1.86), 0.011, seg=8)
        tr.cyl("paint:knob", W, (x, 2.965, 1.858), (x, 3.03, 1.866), 0.028, seg=12)
    global TACH_AXIS
    TACH_AXIS = n
    return nd, n


FENDER_R = 1.25                        # v26: the fender rolls' outer radius about the hub (8 cm over the 1.09 m tyre)
DECK_Y = HUB_Y + FENDER_R              # 2.32: the fender decks' top; the cab stands on the left one
CAB = dict(x0=0.15, x1=1.42, z0=0.95, z1=2.30, sill=2.55, eave=3.55)   # v27: ahead of the front axle
CAB_FLOOR = 2.40                       # v29: the cab's floor, over the hood top (2.36)
SEAT_EYE = (0.78, 3.20, 1.45)          # v29: over the seat
ROPS = dict(xr=(0.00, 0.10), xl=(1.47, 1.57), zf=(2.34, 2.44), zb=(0.70, 0.80), top=3.80)   # v29: the rollover frame
SLOPE_Y, SLOPE_Z = 1.90, -3.30           # v29: the bowl sides' upper front edge slopes back from (1.90, edge) to (top, -3.30)
HX, HY0, HY1, HZ0, HZ1 = 0.78, 1.35, 2.22, 0.00, 2.80   # v27: the engine hood, ahead of the hitch; bumper front HZ1 + 0.32
STACK_F = (0.85, HZ1 - 0.20)           # v27: the front stack, ahead of the windscreen
STACK_TOP = 3.95                       # v29: up past the canopy's front edge
# v24: the steering rams' pins, (x, z) in the item frame (mirrored for the right), and their lengths: across the hitch's
# +-55 deg the pins stand 1.09 to 2.16 m apart, so the rod always stays in its barrel. The render script aims them.
STEER_A, STEER_B, STEER_Y = (1.07, 0.90), (0.289, -0.345), 3.05   # v27: up top, the tractor's pins behind the cab; 0.96-1.84 m apart over +-80   # v26: for +-80 deg the pins stand 1.42 to 2.73 m apart      # A on the tractor's frame, B on the gooseneck's yoke
STEER_BARREL, STEER_ROD = 0.955, 0.955
# v25: the bowl's lift rams, (y, z) of the pins: A on the gooseneck's yoke, B at the bowl's front corner. Over the lift's
# -14..10 deg the pins stand 1.43 to 1.59 m apart. The render script aims them about x.
LIFT_X, LIFT_A, LIFT_B = 1.35, (2.90, -2.60), (1.50, -3.07)
LIFT_BARREL, LIFT_ROD = 1.20, 0.95       # v27: the pins 1.30 to 1.79 m apart with the trunnions at -4.45
HEADLAMP_X, HEADLAMP_Y = 0.86, (1.55, 1.92)   # v26: two round lamps each side of the grille
APRON_CYL_Z = RAIL_Z + 0.27            # the apron cylinders stand just in front of the guide rails
APRON_ROD = 1.70                       # lower end 1.22 m, into the barrel (from the side's top) at every lift


def build_model():
    P, T, S, D, GL, L = "paint", "trim", "steel", "dark", "glass", "lamp"

    # -- the tractor (v27: a single-axle tractor, all ahead of its axle, the hitch just behind the axle's centreline,
    # the cab at the front left over the engine, the fenders wrapping the tyres) ---------------------------------------
    tr = Part("tractor")
    tr.span(T, W, (-0.55, 0.75, -0.40), (0.55, 1.35, HZ1 + 0.05))      # main frame
    tr.span(T, W, (-0.50, 0.65, -0.55), (0.50, HITCH[1] + 0.65, 0.35))   # the hitch tower (v28: up 0.80)
    tr.cyl(S, STEEL, (0.0, HITCH[1] + 0.65, -0.25), (0.0, HITCH[1] + 0.78, -0.25), 0.24, seg=18)   # kingpin cap, top
    tr.cyl(S, STEEL, (0.0, HITCH[1] - 0.55, -0.25), (0.0, HITCH[1] - 0.45, -0.25), 0.24, seg=18)   # and bottom
    tr.span(T, W, (-0.90, 0.95, FRONT_Z - 0.80), (0.90, 1.25, FRONT_Z + 0.80))   # front axle housing
    # the engine hood (v29: its top edges rounded, as the photos; the cab sits over its left half)
    round_top_box(tr, P, W, HX, HY0, HY1 + 0.14, HZ0, HZ1, 0.18)
    for sx in (1, -1):
        for z in (HZ0 + 1.40, HZ0 + 2.30):
            tr.span(T, W, (sx * HX - 0.015, HY0 + 0.10, z), (sx * HX + 0.015, HY1 - 0.08, z + 0.03))  # side door edges
        for i in range(7):                                             # louvres in each side door
            z = HZ0 + 1.53 + 0.11 * i
            tr.box(D, DARK, (sx * (HX + 0.015), 1.86, z), (0.012, 0.22, 0.035), tilt_axes(-30))
        tr.span(S, STEEL, (sx * HX, 1.58, HZ1 - 0.37), (sx * (HX + 0.06), 1.62, HZ1 - 0.17))        # door latch handle
    # the radiator: a full-width panel, upright bars over a dark core, two round lamps each side
    RR = 0.14                                                          # v29: the radiator panel's top corners rounded
    tr.span(P, W, (-1.02, 1.00, HZ1), (1.02, HY1 + 0.16 - RR, HZ1 + 0.10))  # radiator panel
    tr.span(P, W, (-(1.02 - RR), HY1 + 0.16 - RR, HZ1), (1.02 - RR, HY1 + 0.16, HZ1 + 0.10))
    for sx in (1, -1):
        tr.cyl(P, W, (sx * (1.02 - RR), HY1 + 0.16 - RR, HZ1), (sx * (1.02 - RR), HY1 + 0.16 - RR, HZ1 + 0.10), RR, seg=16)
    for sx in (1, -1):
        for ly in HEADLAMP_Y:
            tr.cyl(D, DARK, (sx * HEADLAMP_X, ly, HZ1 + 0.10), (sx * HEADLAMP_X, ly, HZ1 + 0.17), 0.105, seg=16)   # lamp rim
            tr.cyl(L, LAMP, (sx * HEADLAMP_X, ly, HZ1 + 0.17), (sx * HEADLAMP_X, ly, HZ1 + 0.19), 0.085, seg=16)   # lens
    tr.span(D, DARK, (-0.66, 1.12, HZ1 + 0.10), (0.66, HY1 + 0.04, HZ1 + 0.14))   # core, set in
    for i in range(11):
        x = -0.60 + 0.12 * i
        tr.span(T, W, (x - 0.02, 1.12, HZ1 + 0.10), (x + 0.02, HY1 + 0.04, HZ1 + 0.20))   # grille bars
    for y in (1.12, HY1 + 0.04):
        tr.span(T, W, (-0.70, y - 0.04, HZ1 + 0.10), (0.70, y + 0.04, HZ1 + 0.21))        # grille frame, top and bottom
    tr.span(T, W, (-1.05, 0.70, HZ1 + 0.10), (1.05, 1.05, HZ1 + 0.32))  # front bumper
    for sx in (1, -1):
        tr.cyl(S, STEEL, (sx * 0.30, 0.88, HZ1 + 0.32), (sx * 0.30, 0.88, HZ1 + 0.42), 0.07, seg=12)   # tow eyes
    # the fenders: wrapping each tyre from behind to its front, then a flat deck ahead of it to the radiator
    FR = FENDER_R
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.80, sx * 1.68))
        arc_plate(tr, P, W, x0, x1, HUB_Y, FRONT_Z, FR - 0.04, -60.0, 80.0, 0.08)               # fender over the tyre
        tube_arc(tr, P, W, sx * 1.70, HUB_Y, FRONT_Z, FR - 0.03, -60.0, 80.0, 0.05)             # v29: its rolled outer lip
        tube_arc(tr, T, W, sx * 0.81, HUB_Y, FRONT_Z, FR - 0.04, -60.0, 0.0, 0.03, n=8)         # and inner edge
        tr.span(P, W, (x0, DECK_Y - 0.08, FRONT_Z), (x1, DECK_Y, HZ1))                          # deck ahead of the tyre
        o0, o1 = sorted((sx * 1.64, sx * 1.70))
        tr.span(T, W, (o0, DECK_Y - 0.16, FRONT_Z), (o1, DECK_Y + 0.01, HZ1))                   # deck edge flange
        tr.span(P, W, (o0, 1.20, FRONT_Z + 1.20), (o1, DECK_Y - 0.08, HZ1))                     # side panel ahead of the tyre
        i0_, i1_ = sorted((sx * HX, sx * 0.80))
        tr.span(T, W, (i0_, 1.20, FRONT_Z + 1.20), (i1_, DECK_Y - 0.08, FRONT_Z + 1.30))        # inner fender wall
    # the cab: corner posts on the front left deck, glass all round, a roof with an overhang
    c = CAB
    z0, z1 = c["z0"], c["z1"]
    tach, tach_axis = cab_inside(tr)                                                              # v29: floor, seat, dash
    tr.span(T, W, (c["x0"] - 0.02, c["sill"] - 0.04, z0 - 0.02), (c["x1"] + 0.02, c["sill"], z1 + 0.02))  # sill trim
    for x in (c["x0"] + 0.04, c["x1"] - 0.04):
        for z in (z0 + 0.04, z1 - 0.04):
            tr.span(T, W, (x - 0.045, c["sill"], z - 0.045), (x + 0.045, c["eave"], z + 0.045))  # corner post
    tr.span(T, W, (c["x1"] - 0.08, c["sill"], z0 + 0.60), (c["x1"], c["eave"], z0 + 0.66))       # door post
    g = 0.012
    tr.span(GL, GLASS, (c["x0"] + 0.08, c["sill"], z1 - 0.03 - g), (c["x1"] - 0.08, c["eave"], z1 - 0.03 + g))  # windscreen
    tr.span(GL, GLASS, (c["x0"] + 0.08, c["sill"], z0 + 0.03 - g), (c["x1"] - 0.08, c["eave"], z0 + 0.03 + g))  # back glass
    for x in (c["x0"] + 0.03, c["x1"] - 0.03):
        tr.span(GL, GLASS, (x - g, c["sill"], z0 + 0.08), (x + g, c["eave"], z1 - 0.08))                          # side glass
    tr.span(T, W, (c["x1"] - 0.02, 2.95, z0 + 0.10), (c["x1"] + 0.02, 3.00, z0 + 0.58))          # door's mid rail
    tr.span(S, STEEL, (c["x1"] + 0.01, 2.86, z0 + 0.16), (c["x1"] + 0.05, 2.90, z0 + 0.28))      # door handle
    tr.span(P, W, (c["x0"] - 0.12, c["eave"], z0 - 0.14), (c["x1"] + 0.12, c["eave"] + 0.12, z1 + 0.16))  # roof
    tr.span(T, W, (c["x0"] - 0.13, c["eave"] - 0.03, z0 - 0.15), (c["x1"] + 0.13, c["eave"] + 0.01, z1 + 0.17))  # drip rail
    tr.span(D, DARK, (0.45, c["eave"] - 0.10, z1 - 0.02), (0.48, c["eave"] - 0.02, z1 + 0.02))  # wiper motor
    tr.span(D, DARK, (0.43, 2.70, z1 - 0.01), (0.46, 3.20, z1 + 0.02))                           # wiper arm
    for x in (c["x0"] + 0.15, c["x1"] - 0.15):
        tr.cyl(D, DARK, (x, c["eave"] + 0.12, z1 + 0.05), (x, c["eave"] + 0.12, z1 + 0.17), 0.07, seg=12)  # work lamps
        tr.cyl(L, LAMP, (x, c["eave"] + 0.12, z1 + 0.17), (x, c["eave"] + 0.12, z1 + 0.18), 0.055, seg=12)
    tr.span(T, W, (c["x1"] + 0.02, 3.05, z1 - 0.06), (c["x1"] + 0.30, 3.08, z1 - 0.02))          # mirror arm
    tr.span(D, DARK, (c["x1"] + 0.24, 2.90, z1 - 0.08), (c["x1"] + 0.34, 3.18, z1 - 0.02))       # mirror
    # the climb up: a ladder on the front left corner to the deck ahead of the cab, a handrail along the deck's edge
    LZ = HZ1 + 0.06
    for x in (1.12, 1.48):
        tr.span(T, W, (x - 0.025, 0.45, LZ - 0.03), (x + 0.025, DECK_Y + 0.95, LZ + 0.03))       # ladder stile / rail post
    for y in (0.60, 0.95, 1.30, 1.65, 1.98):
        tr.span(S, STEEL, (1.12, y - 0.02, LZ - 0.03), (1.48, y + 0.02, LZ + 0.03))               # rungs
    for z in (z0 + 0.05, (z0 + z1) / 2, LZ):
        tr.span(T, W, (1.60, DECK_Y, z - 0.025), (1.65, DECK_Y + 0.95, z + 0.025))                # handrail posts
    tr.span(T, W, (1.60, DECK_Y + 0.92, z0), (1.65, DECK_Y + 0.96, LZ + 0.03))                   # handrail
    tr.span(T, W, (1.10, DECK_Y + 0.92, LZ - 0.03), (1.65, DECK_Y + 0.96, LZ + 0.03))            # ladder top rail
    # the right deck beside the cab: the hydraulic tank
    tr.span(P, W, (-1.40, DECK_Y, z0), (-0.25, DECK_Y + 0.72, z1 - 0.20))                        # hydraulic tank
    tr.span(T, W, (-1.42, DECK_Y + 0.68, z0 - 0.02), (-0.23, DECK_Y + 0.74, z1 - 0.18))          # tank lid flange
    tr.cyl(S, STEEL, (-0.55, DECK_Y + 0.74, z0 + 0.30), (-0.55, DECK_Y + 0.84, z0 + 0.30), 0.08, seg=12)   # filler cap
    tr.span(D, DARK, (-1.42, DECK_Y + 0.15, z0 + 0.40), (-1.40, DECK_Y + 0.55, z0 + 0.46))       # sight gauge
    # ahead of the windscreen: the air cleaner with its pre-cleaner bowl, and the stack and muffler
    AC = (0.40, HZ1 - 0.25)
    tr.cyl(P, W, (AC[0], HY1 + 0.14, AC[1]), (AC[0], HY1 + 0.60, AC[1]), 0.20, seg=18)          # air cleaner
    tr.cyl(GL, GLASS, (AC[0], HY1 + 0.60, AC[1]), (AC[0], HY1 + 0.76, AC[1]), 0.21, seg=18)     # pre-cleaner bowl
    tr.cyl(D, DARK, (AC[0], HY1 + 0.76, AC[1]), (AC[0], HY1 + 0.82, AC[1]), 0.14, seg=16)       # its cap
    SX, SZ = STACK_F
    tr.cyl(D, DARK, (SX, DECK_Y, SZ), (SX, DECK_Y + 0.56, SZ), 0.17, seg=16)                     # muffler
    tr.cyl(D, DARK, (SX, DECK_Y + 0.56, SZ), (SX, STACK_TOP, SZ), 0.075, seg=12)                 # stack (v29: past the canopy)
    tr.box(D, DARK, (SX, STACK_TOP + 0.03, SZ + 0.05), (0.09, 0.008, 0.09), tilt_axes(-25))      # rain cap, flipped open
    # v29: the rollover frame, from the photos: four square posts outside the cab, a flat canopy, a rear cross bar
    R = ROPS
    for xa, xb in (R["xr"], R["xl"]):
        for za, zb in (R["zf"], R["zb"]):
            tr.span(P, W, (xa, DECK_Y, za), (xb, R["top"], zb))                                   # post
    tr.span(P, W, (R["xr"][0] - 0.06, R["top"], R["zb"][0] - 0.06), (R["xl"][1] + 0.06, R["top"] + 0.08, R["zf"][1] + 0.06))   # canopy
    tr.span(T, W, (R["xr"][0] - 0.07, R["top"] - 0.04, R["zb"][0] - 0.07), (R["xl"][1] + 0.07, R["top"], R["zf"][1] + 0.07))   # its rim
    for za, zb in (R["zf"], R["zb"]):
        tr.span(P, W, (R["xr"][0], R["top"] - 0.12, za), (R["xl"][1], R["top"], zb))              # header
    tr.span(P, W, (R["xr"][0], 2.68, R["zb"][0] + 0.02), (R["xl"][1], 2.76, R["zb"][1] - 0.02))   # rear cross bar

    # -- the gooseneck (hangs off the kingpin) ----------------------------------------------------------------
    gn = Part("gooseneck", HITCH)
    gn.span(T, W, (-0.42, HITCH[1] - 0.40, -0.75), (0.42, HITCH[1] + 0.60, -0.15))   # kingpin yoke
    gn.cyl(S, STEEL, (0.0, HITCH[1] - 0.45, -0.25), (0.0, HITCH[1] + 0.65, -0.25), 0.20, seg=18)   # the hitch collar round the kingpin
    # the neck: a box section rising from the yoke and arching back, deep and narrow at the hitch, wide at the top
    N0, N1, N2 = (0.0, 2.25, -0.50), (0.0, 3.55, -0.85), (0.0, 3.10, -2.50)   # v28: foot up 0.80, top up 0.30
    # v29: a wide box-section arch round a big round opening, as the photos: from over the kingpin up and back to the yoke
    GC, GR0, GR1, GW = (2.20, -1.55), 0.80, 1.40, 0.52
    annulus_yz(gn, P, W, GC[0], GC[1], GR0, GR1, -60.0, 95.0, -GW, GW, n=30)
    annulus_yz(gn, T, W, GC[0], GC[1], GR1, GR1 + 0.04, -60.0, 95.0, -GW - 0.04, GW + 0.04, n=30)   # top flange
    annulus_yz(gn, T, W, GC[0], GC[1], GR0 - 0.04, GR0, -60.0, 95.0, -GW - 0.04, GW + 0.04, n=30)   # opening's flange
    for a in (60.0, 20.0, -20.0):                                      # side stiffener ribs
        for sx in (1, -1):
            x0_, x1_ = sorted((sx * GW, sx * (GW + 0.03)))
            annulus_yz(gn, T, W, GC[0], GC[1], GR0, GR1, a - 1.5, a + 1.5, x0_, x1_, n=1)
    # the yoke: deep at the neck, tapering out to the draft arms
    gn.span(P, W, (-0.62, 2.75, -2.78), (0.62, 3.38, -2.28))
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.60, sx * 1.90))
        gn.span(P, W, (x0, 2.86, -2.74), (x1, 3.28, -2.32))
        gn.span(T, W, (x0, 3.28, -2.76), (x1, 3.31, -2.30))            # yoke top flange
    # the draft arms: curved, tapered box arms outside the apron's rails, pin bosses at both ends
    AX = 1.83
    for sx in (1, -1):
        curve_beam(gn, P, W, (sx * AX, 3.05, -2.52), (sx * AX, 2.00, -3.10), (sx * AX, TRUN[1], TRUN[2]),
                   0.14, 0.14, 0.46, 0.28, n=14)
        gn.cyl(S, STEEL, (sx * 1.58, TRUN[1], TRUN[2]), (sx * 1.94, TRUN[1], TRUN[2]), 0.12, seg=16)   # trunnion pin
        gn.cyl(T, W, (sx * (AX - 0.09), TRUN[1], TRUN[2]), (sx * (AX + 0.09), TRUN[1], TRUN[2]), 0.21, seg=18)  # boss
        gn.cyl(T, W, (sx * (AX - 0.09), 3.05, -2.52), (sx * (AX + 0.09), 3.05, -2.52), 0.17, seg=16)    # top boss
        # v24: the steering rams, barrel pinned to the tractor's frame, rod pinned to the gooseneck's yoke; the render
        # script turns each about its pin so they keep pointing at each other as the hitch steers
        s = "l" if sx > 0 else "r"
        A = (sx * STEER_A[0], STEER_Y, STEER_A[1])
        B = (sx * STEER_B[0], STEER_Y, STEER_B[1])
        u = norm(sub(B, A))
        k0, k1 = sorted((sx * (STEER_A[0] - 0.12), sx * (STEER_A[0] + 0.12)))
        tr.span(T, W, (k0, DECK_Y - 0.08, STEER_A[1] - 0.08), (k1, STEER_Y + 0.10, STEER_A[1] + 0.04))   # pedestal on the deck
        brl = Part("steer_barrel_" + s, A, tr)
        brl.cyl(T, W, A, add(A, mul(u, STEER_BARREL)), 0.10, seg=14)
        brl.cyl(S, STEEL, add(A, mul(u, STEER_BARREL - 0.04)), add(A, mul(u, STEER_BARREL + 0.01)), 0.115, seg=14)  # gland
        brl.cyl(S, STEEL, (A[0] - 0.12, A[1], A[2]), (A[0] + 0.12, A[1], A[2]), 0.045, seg=10)      # pin
        g0, g1 = sorted((sx * 0.15, sx * 0.40))
        gn.span(T, W, (g0, STEER_Y - 0.13, STEER_B[1] - 0.10), (g1, STEER_Y - 0.09, STEER_B[1] + 0.10))   # neck ear, below
        gn.span(T, W, (g0, STEER_Y + 0.09, STEER_B[1] - 0.10), (g1, STEER_Y + 0.13, STEER_B[1] + 0.10))   # and above
        rod = Part("steer_rod_" + s, B, gn)
        rod.cyl(S, STEEL, B, add(B, mul(u, -STEER_ROD)), 0.055, seg=12)
        rod.cyl(S, STEEL, (B[0], B[1] - 0.10, B[2]), (B[0], B[1] + 0.10, B[2]), 0.075, seg=12)    # rod eye on its pin

    # -- the bowl (hangs off the trunnions) -------------------------------------------------------------------
    bw = Part("bowl", TRUN)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BOWL_X - 0.10), sx * BOWL_X))
        prism_yz(bw, P, W, [(FLOOR_Y + 0.05, BOWL_BACK), (SIDE_TOP, BOWL_BACK), (SIDE_TOP, SLOPE_Z),
                            (SLOPE_Y, EDGE_Z - 0.10), (FLOOR_Y + 0.05, EDGE_Z - 0.10)], x0, x1)        # side plate (v29: sloped front)
        # v25: a heavy box-section top rail, outer ribs deeper at the foot, a mid rail and a wear strip
        r0, r1 = sorted((sx * (BOWL_X - 0.12), sx * (BOWL_X + 0.05)))
        bw.span(T, W, (r0, SIDE_TOP - 0.18, BOWL_BACK - 0.02), (r1, SIDE_TOP + 0.06, SLOPE_Z))   # top rail
        beam(bw, T, W, (sx * (BOWL_X - 0.035), SIDE_TOP - 0.06, SLOPE_Z + 0.02), (sx * (BOWL_X - 0.035), SLOPE_Y, EDGE_Z - 0.10),
             0.17, 0.12)                                                                          # v29: trim down the slope
        bw.span(T, W, (x0 - 0.02, FLOOR_Y, BOWL_BACK), (x1 + 0.02, FLOOR_Y + 0.15, EDGE_Z - 0.10))  # bottom rail
        o0, o1 = sorted((sx * BOWL_X, sx * (BOWL_X + 0.04)))
        bw.span(T, W, (o0, 1.50, BOWL_BACK), (o1, 1.60, EDGE_Z - 0.40))                          # mid rail
        w0, w1 = sorted((sx * BOWL_X, sx * (BOWL_X + 0.03)))
        bw.span(S, STEEL, (w0, FLOOR_Y + 0.15, BOWL_BACK), (w1, FLOOR_Y + 0.27, EDGE_Z - 0.10))   # wear strip
        for z in (-4.05, -4.85, -5.65, -6.45):
            q0, q1 = sorted((sx * BOWL_X, sx * (BOWL_X + 0.06)))
            bw.span(T, W, (q0, FLOOR_Y + 0.27, z - 0.06), (q1, 1.50, z + 0.06))                  # rib, foot
            q0, q1 = sorted((sx * BOWL_X, sx * (BOWL_X + 0.04)))
            bw.span(T, W, (q0, 1.60, z - 0.05), (q1, SIDE_TOP - 0.18, z + 0.05))                 # rib, top
        # the lift rams: barrel pinned on the yoke, rod pinned at the bowl's front corner; the render script turns
        # each about its pin as the bowl lifts, so the rod slides in its barrel
        s = "l" if sx > 0 else "r"
        A = (sx * LIFT_X, LIFT_A[0], LIFT_A[1])
        B = (sx * LIFT_X, LIFT_B[0], LIFT_B[1])
        u = norm(sub(B, A))
        brl = Part("lift_barrel_" + s, A, gn)
        brl.cyl(T, W, A, add(A, mul(u, LIFT_BARREL)), 0.12, seg=16)
        brl.cyl(S, STEEL, add(A, mul(u, LIFT_BARREL - 0.04)), add(A, mul(u, LIFT_BARREL + 0.01)), 0.135, seg=16)  # gland
        brl.cyl(S, STEEL, (A[0] - 0.13, A[1], A[2]), (A[0] + 0.13, A[1], A[2]), 0.05, seg=10)       # pin
        gn.span(T, W, (A[0] - 0.13, A[1] - 0.10, A[2] - 0.10), (A[0] - 0.09, A[1] + 0.20, A[2] + 0.12))   # yoke clevis
        gn.span(T, W, (A[0] + 0.09, A[1] - 0.10, A[2] - 0.10), (A[0] + 0.13, A[1] + 0.20, A[2] + 0.12))
        rod = Part("lift_rod_" + s, B, bw)
        rod.cyl(S, STEEL, B, add(B, mul(u, -LIFT_ROD)), 0.065, seg=12)
        rod.cyl(S, STEEL, (B[0] - 0.08, B[1], B[2]), (B[0] + 0.08, B[1], B[2]), 0.085, seg=12)    # rod eye
        bw.span(T, W, (sx * LIFT_X - 0.12, B[1] - 0.16, B[2] - 0.12), (sx * LIFT_X + 0.12, B[1] - 0.06, B[2] + 0.12))  # bowl bracket
        bw.cyl(S, STEEL, (sx * LIFT_X, B[1] - 0.11, B[2]), (sx * (BOWL_X - 0.10), B[1] - 0.11, B[2]), 0.07, seg=10)  # to the side
    for lo, hi in seal_spans():
        bw.span(T, W, lo, hi)                                                          # front strip and side ledges (v14b)
    for sx in (1, -1):
        bw.cyl(S, STEEL, (sx * 0.60, FLOOR_Y - 0.10, -6.60), (sx * 0.60, FLOOR_Y - 0.25, -4.20), 0.08, seg=12)  # tip ram
    bw.span(T, W, (-BED_X, FLOOR_Y - 0.25, -4.30), (BED_X, FLOOR_Y - 0.10, -4.10))          # tip ram cross member
    bw.span(T, W, (-BOWL_X, SIDE_TOP - 0.20, BOWL_BACK - 0.20), (BOWL_X, SIDE_TOP + 0.04, BOWL_BACK))   # rear portal beam
    bw.span(T, W, (-0.84, FLOOR_Y, BOWL_BACK - 0.20), (0.84, FLOOR_Y + 0.20, BOWL_BACK))                 # rear sill (v26: between the tyres)
    for sx in (1, -1):
        x0, x1 = sorted((sx * (RAIL_X - 0.06), sx * (RAIL_X + 0.06)))
        top = APRON_AT[1] + APRON_LIFT + 1.80                                         # 5.0 m
        bw.span(T, W, (x0, 0.90, RAIL_Z - 0.08), (x1, top, RAIL_Z + 0.08))                         # apron guide rail
        bw.span(T, W, (x0, SIDE_TOP - 0.10, RAIL_Z - 0.60), (x1, SIDE_TOP + 0.05, RAIL_Z + 0.08))  # rail brace on the side's top
        bw.span(T, W, (x0, top - 0.10, RAIL_Z - 0.10), (x1, top, RAIL_Z + 0.10))                   # rail cap
        # v25: the apron's lift cylinder in front of its rail: barrel fixed to the rail, rod lifting with the apron
        cx, cz = sx * RAIL_X, APRON_CYL_Z
        bw.cyl(T, W, (cx, SIDE_TOP + 0.05, cz), (cx, top + 0.20, cz), 0.075, seg=14)               # barrel
        bw.cyl(S, STEEL, (cx, top + 0.20, cz), (cx, top + 0.26, cz), 0.05, seg=12)                  # its top pin
        bw.span(T, W, (x0, top - 0.10, cz - 0.02), (x1, top + 0.02, RAIL_Z + 0.08))                 # top bracket to the rail
        bw.span(T, W, (x0, SIDE_TOP + 0.02, cz - 0.08), (x1, SIDE_TOP + 0.10, SLOPE_Z - 0.04))       # foot bracket
    # -- the apron (v22): a curved front gate lifting straight up, its shoes riding the guide rails
    ap = Part("apron", APRON_AT)
    for c, h, ax in apron_boxes():
        ap.box(P, W, c, h, ax)
        for x in (-1.05, -0.35, 0.35, 1.05):                                                      # v25: ribs on its face
            ap.box(T, W, add((x, c[1], c[2]), mul(ax[2], h[2] + 0.03)), (0.04, h[1], 0.03), ax)
    ap.cyl(T, W, (-(BOWL_X - 0.12), 2.62, EDGE_Z - 0.40), (BOWL_X - 0.12, 2.62, EDGE_Z - 0.40), 0.06, seg=12)  # top tube
    for sx in (1, -1):
        x0, x1 = sorted((sx * (BOWL_X - 0.12), sx * (RAIL_X + 0.10)))
        for y in (1.05, 2.40):
            ap.span(T, W, (x0, y, RAIL_Z - 0.13), (x1, y + 0.20, RAIL_Z + 0.13))                   # guide shoe round the rail
        cx = sx * RAIL_X
        l0, l1 = sorted((sx * (RAIL_X - 0.06), sx * (RAIL_X + 0.06)))
        ap.span(T, W, (l0, 1.10, RAIL_Z + 0.13), (l1, 1.22, APRON_CYL_Z + 0.08))                   # lug to the cylinder rod
        ap.cyl(S, STEEL, (cx, 1.22, APRON_CYL_Z), (cx, 1.22 + APRON_ROD, APRON_CYL_Z), 0.045, seg=12)   # cylinder rod
    # -- the tipping floor (v14): floor and back wall, hinged across the floor's front edge
    bd = Part("bed", TIP_PIN)
    for lo, hi in bed_spans():
        bd.span(P, W, lo, hi)
    for y in (1.10, 1.80):
        bd.span(T, W, (-BED_X + 0.05, y - 0.06, BED_BACK - 0.18), (BED_X - 0.05, y + 0.06, BED_BACK - 0.08))   # back wall stiffeners
    for x in (-0.60, 0.60):
        bd.span(T, W, (x - 0.08, FLOOR_Y - 0.10, BED_BACK - 0.08), (x + 0.08, FLOOR_Y, TIP_PIN[2] - 0.10))     # floor runners
    bd.cyl(S, STEEL, (-BED_X, TIP_PIN[1] - 0.06, TIP_PIN[2]), (BED_X, TIP_PIN[1] - 0.06, TIP_PIN[2]), 0.06, seg=12)  # hinge pin
    # -- the cutting edge: a sloped plate from the edge up to the floor, its steel strip at the front
    ed = Part("edge", EDGE_PIN)
    ed.box(P, W, *edge_plate())
    ed.span(S, STEEL, (-BOWL_X + 0.08, EDGE_Y, EDGE_Z - 0.12), (BOWL_X - 0.08, EDGE_Y + 0.08, EDGE_Z + 0.02))
    for sx in (1, -1):                                                                             # v25: corner bits
        b0, b1 = sorted((sx * 1.18, sx * (BOWL_X - 0.04)))
        ed.span(S, STEEL, (b0, EDGE_Y - 0.02, EDGE_Z - 0.18), (b1, EDGE_Y + 0.14, EDGE_Z + 0.04))
    for i in range(11):                                                                            # the edge's bolt heads
        x = -1.25 + 0.25 * i
        ed.span(D, DARK, (x - 0.025, EDGE_Y + 0.08, EDGE_Z - 0.09), (x + 0.025, EDGE_Y + 0.10, EDGE_Z - 0.04))
    # the rear frame, the axle and the rear engine
    bw.span(T, W, (-0.95, 0.80, REAR_Z - 0.35), (0.95, 1.25, BOWL_BACK))
    bw.span(T, W, (-0.90, 0.90, REAR_Z - 0.40), (0.90, 1.25, REAR_Z + 0.40))     # rear axle housing
    # v25: the rear engine: square hood with chamfered top corners, louvred side doors, the radiator at the back
    RX, RY0, RY1, RZ0, RZ1 = 0.82, 1.25, 2.48, -9.55, -7.25
    round_top_box(bw, P, W, RX, RY0, RY1 + 0.14, RZ0, RZ1, 0.18)                               # v29: rounded top edges
    for sx in (1, -1):
        for z in (-9.10, -8.15):
            bw.span(T, W, (sx * RX - 0.015, RY0 + 0.10, z), (sx * RX + 0.015, RY1 - 0.08, z + 0.03))  # door edges
        for i in range(7):
            bw.box(D, DARK, (sx * (RX + 0.015), 1.95, -9.00 + 0.11 * i), (0.012, 0.24, 0.035), tilt_axes(-30))   # louvres
        bw.span(S, STEEL, (sx * RX, 1.55, -7.85), (sx * (RX + 0.06), 1.59, -7.65))                 # door latch
    bw.span(P, W, (-0.86, 1.00, RZ0 - 0.10), (0.86, RY1 + 0.16, RZ0))                          # radiator shell
    bw.span(D, DARK, (-0.68, 1.12, RZ0 - 0.14), (0.68, RY1 + 0.04, RZ0 - 0.10))                # core, set in
    for i in range(11):
        x = -0.60 + 0.12 * i
        bw.span(T, W, (x - 0.02, 1.12, RZ0 - 0.20), (x + 0.02, RY1 + 0.04, RZ0 - 0.10))         # grille bars
    for y in (1.12, RY1 + 0.04):
        bw.span(T, W, (-0.72, y - 0.04, RZ0 - 0.21), (0.72, y + 0.04, RZ0 - 0.10))              # grille frame
    # the push block: a deep box on the frame, a steel push plate on its face, gussets
    bw.span(T, W, (-0.90, 0.80, -10.45), (0.90, 1.60, -9.65))   # v27: out 0.40
    bw.span(S, STEEL, (-0.95, 0.75, -10.53), (0.95, 1.65, -10.45))                             # push plate
    for sx in (1, -1):
        bw.box(T, W, (sx * 0.80, 0.95, -9.55), (0.04, 0.22, 0.18), tilt_axes(35))                # gusset
        bw.span(L, (1.0, 0.1, 0.05), (sx * 0.78 - 0.07, 1.30, -10.54), (sx * 0.78 + 0.07, 1.44, -10.52))   # tail lamp
        bw.span(L, (1.0, 0.55, 0.05), (sx * 0.78 - 0.07, 1.12, -10.54), (sx * 0.78 + 0.07, 1.24, -10.52))  # indicator
    # the stack and muffler on the right, the air cleaner and its pre-cleaner on the left
    bw.cyl(D, DARK, (-0.42, RY1 + 0.14, -7.75), (-0.42, RY1 + 0.62, -7.75), 0.16, seg=16)      # muffler
    bw.cyl(D, DARK, (-0.42, RY1 + 0.62, -7.75), (-0.42, 3.85, -7.75), 0.07, seg=12)            # stack (v26: up to the brochure's 3.99 m)
    bw.box(D, DARK, (-0.42, 3.88, -7.70), (0.085, 0.008, 0.085), tilt_axes(-25))               # rain cap
    bw.cyl(P, W, (0.42, RY1 + 0.14, -7.75), (0.42, RY1 + 0.50, -7.75), 0.17, seg=16)           # air cleaner
    bw.cyl(GL, GLASS, (0.42, RY1 + 0.50, -7.75), (0.42, RY1 + 0.66, -7.75), 0.19, seg=16)      # pre-cleaner bowl
    bw.cyl(D, DARK, (0.42, RY1 + 0.66, -7.75), (0.42, RY1 + 0.72, -7.75), 0.12, seg=16)
    # the rear fender decks: flat over the tyres, rolling down at the back, a ladder and a handrail on the left
    for sx in (1, -1):
        x0, x1 = sorted((sx * 0.84, sx * 1.68))
        bw.span(P, W, (x0, DECK_Y - 0.08, REAR_Z), (x1, DECK_Y, BOWL_BACK - 0.22))               # deck
        arc_plate(bw, P, W, x0, x1, HUB_Y, REAR_Z, FENDER_R - 0.04, -80.0, 45.0, 0.08)          # v29: wraps the tyre's front too
        tube_arc(bw, P, W, sx * 1.70, HUB_Y, REAR_Z, FENDER_R - 0.03, -80.0, 45.0, 0.05)        # rolled outer lip
        f0, f1 = sorted((sx * 1.64, sx * 1.70))
        bw.span(T, W, (f0, DECK_Y - 0.16, REAR_Z), (f1, DECK_Y + 0.01, BOWL_BACK - 0.22))        # edge flange
    # v26: the rear ladder stands off the bowl's left side, ahead of the bigger tyre
    for z in (-7.08, -6.72):
        bw.span(T, W, (1.67, 0.45, z - 0.02), (1.72, DECK_Y + 0.95, z + 0.02))                     # ladder stile
        for y in (1.00, 2.30):
            bw.span(T, W, (BOWL_X, y - 0.03, z - 0.02), (1.67, y + 0.03, z + 0.02))               # stand-off bracket
    for y in (0.60, 0.95, 1.30, 1.65, 1.98, 2.32):
        bw.span(S, STEEL, (1.67, y - 0.02, -7.10), (1.72, y + 0.02, -6.70))                       # rungs
    bw.span(T, W, (1.55, DECK_Y + 0.92, -8.80), (1.60, DECK_Y + 0.96, -7.10))                  # handrail
    bw.span(T, W, (1.55, DECK_Y + 0.92, -7.10), (1.72, DECK_Y + 0.96, -7.06))                  # handrail to the ladder
    bw.span(T, W, (1.55, DECK_Y, -8.80), (1.60, DECK_Y + 0.95, -8.75))                         # handrail post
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
cab = "{MESH}_cab.luau"

[model]
file = "{MESH}.mesh"
walk = "{MESH}.walk.toml"
axes = ["left", "up", "forward"]
color = {GREEN}
trim = {BLACK}
inside = ["cab_tach", "cab_oil", "cab_water", "cab_wheel"]
lit = ["cab_tach", "cab_oil", "cab_water"]

# v29: the cab's own colours, from the owner's photos
[model.paint]
wood = [0.47, 0.31, 0.17]
seat = [0.72, 0.52, 0.24]
stripe = [0.05, 0.05, 0.05]
dial = [0.93, 0.93, 0.88]
tick = [0.05, 0.05, 0.05]
label = [0.92, 0.89, 0.78]
needle = [0.90, 0.25, 0.06]
knob = [0.55, 0.56, 0.55]
pedal = [0.42, 0.24, 0.14]
mat = [0.10, 0.10, 0.10]
cabin = [0.62, 0.70, 0.56]

# The tractor: front axle, front engine and the cab.
[[body]]
name = "tractor"
part = "tractor"
mass = 15000
center_of_mass = [0.0, 1.50, 1.00]
damping = {{ linear = 0.0, angular = 0.2 }}
hull = true
nose = {{ run = 0.6, rise = 0.35 }}
grains = true
shape = [
{bx((-0.55, 0.75, -0.40), (0.55, 1.35, HZ1 + 0.46))}
{bx((-HX, 1.35, HZ0), (HX, 2.35, HZ1 + 0.18))}
{bx((-1.68, 1.35, FRONT_Z + 1.20), (1.68, DECK_Y, HZ1))}
{bx((CAB["x0"], DECK_Y, CAB["z0"]), (CAB["x1"], 3.56, CAB["z1"]))}
{bx((-1.40, DECK_Y, CAB["z0"]), (-0.25, DECK_Y + 0.72, CAB["z1"] - 0.20))}
]

# The gooseneck and its yoke and draft arms, on the kingpin.
[[body]]
name = "gooseneck"
part = "gooseneck"
origin = {v3(HITCH)}
mass = 4000
center_of_mass = [0.0, 2.90, -1.80]
damping = {{ linear = 0.0, angular = 0.2 }}
shape = [
{bx((-0.42, HITCH[1] - 0.40, -0.75), (0.42, HITCH[1] + 0.60, -0.15))}
{bx((-0.47, 2.80, -1.40), (0.47, 3.65, -0.60))}
{bx((-1.78, 2.85, -2.75), (1.78, 3.30, -2.30))}
{bx((1.76, 0.85, TRUN[2] - 0.15), (1.90, 3.20, -2.40))}
{bx((-1.90, 0.85, TRUN[2] - 0.15), (-1.76, 3.20, -2.40))}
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
{bx((-0.84, FLOOR_Y, BOWL_BACK - 0.20), (0.84, FLOOR_Y + 0.20, BOWL_BACK))}
{bx((-0.95, 0.80, REAR_Z - 0.40), (0.95, 2.60, BOWL_BACK))}
{bx((-0.82, 1.25, -9.68), (0.82, 2.60, REAR_Z - 0.40))}
{bx((-0.85, 0.85, -10.50), (0.85, 1.55, -9.68))}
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
  {{ name = "roll", axis = [0.0, 0.0, 1.0], min_deg = 0, max_deg = 0 }},   # v28: locked, the hitch turns only about the upright
  {{ name = "steer", axis = [0.0, 1.0, 0.0], min_deg = -80, max_deg = 80, hz = 4.0, damping = 1.0 }},
]

[[steer]]
name = "steering"
joint = "hitch.steer"
engine = "engine"
ask = "steer.value"
held = true
torque = 700000
rate_deg = 30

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

# v29: the game's grade hold on the cutting edge: the grade sticks and lines, the seat's grade rows; the step script
# drives the bowl's lift to follow it.
[[grade_hold]]
name = "hold"
body = "tractor"
edge = {{ body = "edge", across = [1.0, 0.0, 0.0], width = {2 * (BOWL_X - 0.08):.2f} }}
engine = "engine"
step = 0.02
offset_max = 3.0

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
eye = [{SEAT_EYE[0]:.2f}, {SEAT_EYE[1]:.2f}, {SEAT_EYE[2]:.2f}]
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
top_speed = 15.6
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
at = [0.86, 1.92, 3.00]
aim = [0.0, -0.10, 1.0]

[[lamp]]
part = "tractor"
at = [-0.86, 1.92, 3.00]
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
at = [{STACK_F[0]:.2f}, {STACK_TOP + 0.03:.2f}, {STACK_F[1]:.2f}]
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
-- v29: the grade hold's servo, as the game's dozer: with the hold engaged the bowl's lift is asked on the edge's error,
-- at its full rate; the hand on the Bowl lever past HOLD_RELEASE lets the hold go.
local lift = machine.ram("lift_ram")
local hold = machine.grade("hold")
local HOLD_GAIN = 3.0       -- share of the lift's full rate per metre the edge stands off the held surface
local HOLD_RELEASE = 0.1

function step(dt)
    if math.abs(machine.lever("bowl")) > HOLD_RELEASE then
        hold:let_go()
    end
    if hold:engaged() then
        lift:ask(math.clamp(HOLD_GAIN * hold:error(), -1, 1), 1)
    end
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
    """v24: the render script: aims the steering rams' barrels and rods at each other's pins as the hitch steers;
    v25: the bowl's lift rams likewise as the bowl lifts."""
    return """-- Big Dig scraper render script (tools/build_scraper.py, v24).
-- Turns each steering ram's barrel about its pin on the tractor and its rod about its pin on the gooseneck, so the two
-- keep pointing at each other and the rod slides in its barrel as the hitch steers. The steer is read from the two
-- bodies' facings, so it needs no sign convention. The pins stand round the hitch's upright axis at x = z = 0.
local tractor = machine.body("tractor")
local goose = machine.body("gooseneck")
local bowl = machine.body("bowl")
local UP = vector.create(0, 1, 0)
local LEFT = vector.create(1, 0, 0)
local AX, AZ, BX, BZ = %.3f, %.3f, %.3f, %.3f
local TY, TZ, LAY, LAZ, LBY, LBZ = %.3f, %.3f, %.3f, %.3f, %.3f, %.3f
local rams = {}
local lifts = { { barrel = machine.part("lift_barrel_l"), rod = machine.part("lift_rod_l") },
	{ barrel = machine.part("lift_barrel_r"), rod = machine.part("lift_rod_r") } }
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
	-- the lift rams: the bowl turns about +x on the gooseneck, about the trunnions (y TY, z TZ); in the (y, z) plane a
	-- turn t about +x adds t to atan2(z, y)
	local fb = bowl:forward()
	local t = math.atan2(-vector.dot(fb, goose:up()), vector.dot(fb, goose:forward()))
	local ct, st = math.cos(t), math.sin(t)
	local by, bz = LBY - TY, LBZ - TZ                    -- the rod's pin, from the trunnions, at rest
	local ay, az = LAY - TY, LAZ - TZ                    -- the barrel's pin, likewise
	local byt, bzt = by * ct - bz * st, by * st + bz * ct     -- the rod's pin as the bowl stands, seen from the gooseneck
	local ayb, azb = ay * ct + az * st, -ay * st + az * ct    -- the barrel's pin seen from the bowl
	local barrel = math.deg(math.atan2(bzt - az, byt - ay) - math.atan2(bz - az, by - ay))
	local rod = math.deg(math.atan2(azb - bz, ayb - by) - math.atan2(az - bz, ay - by))
	for _, r in ipairs(lifts) do
		r.barrel:spin(barrel, LEFT)
		r.rod:spin(rod, LEFT)
	end
end
""" % (STEER_A[0], STEER_A[1], STEER_B[0], STEER_B[1], TRUN[1], TRUN[2], LIFT_A[0], LIFT_A[1], LIFT_B[0], LIFT_B[1])


SOUNDS = ["engine_hauler_1.wav", "engine_hauler_2.wav", "engine_hauler_3.wav", "engine_hauler_4.wav",
          "hauler_start.wav", "relief_valve_hiss.wav", "dump_truck_hiss.wav", "tyres_gravel.wav", "horn_1.wav"]


def cab_script():
    return """-- Big Dig scraper cab script (tools/build_scraper.py, v30): the tachometer follows the engine's revs, the oil
-- pressure and water temperature gauges follow the engine, and the steering wheel turns with the hitch.
local function part(name): any
    local ok, p = pcall(machine.part, name)
    if ok then return p end
    return nil
end
local needle, oil, water, wheel = part("cab_tach"), part("cab_oil"), part("cab_water"), part("cab_wheel")
local AXIS = vector.create(%.4f, %.4f, %.4f)        -- the dash's face, toward the driver, in the tractor's frame
local WHEEL_AXIS = vector.create(%.4f, %.4f, %.4f)  -- the steering column, toward the driver
local FULL_RPM = 2500                                -- the dial's full 270 degrees
local WHEEL_RATIO = 6                                -- wheel degrees per hitch degree: 480 each way, 2.7 turns lock to lock
local LEVER_DEG = 480                                -- if the hitch can't be read: the steer lever's full throw
local shown, oil_shown, warm, wheel_shown = 0, 0, 0, 0
local source = nil                                   -- how the wheel reads the steering, found on the first call

local function num(f, ...)
    local ok, v = pcall(f, ...)
    if ok and type(v) == "number" then return v end
    return nil
end

local function steer_deg(): number
    if source == nil then
        if num(machine.joint, "hitch.steer") ~= nil then source = "joint"
        elseif num(machine.lever, "steer") ~= nil then source = "lever"
        else source = "none" end
        if loader then loader.log("bigdig_scraper cab: the wheel follows the " .. source) end
    end
    if source == "joint" then return (num(machine.joint, "hitch.steer") or 0) * WHEEL_RATIO end
    if source == "lever" then return (num(machine.lever, "steer") or 0) * LEVER_DEG end
    return 0
end

function cab(dt, fresh)
    local rpm = num(machine.rpm) or 0
    local k = if fresh then 1 else math.min(1, dt * 8)
    if needle ~= nil then
        local want = math.clamp(rpm / FULL_RPM, 0, 1) * 270
        shown += (want - shown) * k
        needle:spin(-shown, AXIS)                    -- clockwise as the driver sees it
    end
    local running = rpm > 100
    if oil ~= nil then
        local want = if running then (0.25 + 0.55 * math.clamp(rpm / FULL_RPM, 0, 1)) * 270 else 0
        oil_shown += (want - oil_shown) * math.min(1, dt * 3)
        oil:spin(-oil_shown, AXIS)
    end
    if water ~= nil then
        if running then warm = math.min(1, warm + dt / 90) else warm = math.max(0, warm - dt / 600) end
        water:spin(-(0.15 + 0.50 * warm) * 270, AXIS)   -- climbs to two thirds over a minute and a half of running
    end
    if wheel ~= nil then
        local want = steer_deg()
        wheel_shown += (want - wheel_shown) * k
        wheel:spin(wheel_shown, WHEEL_AXIS)          -- counter-clockwise as the driver sees it for a left turn
    end
end
""" % (tuple(TACH_AXIS) + tuple(WHEEL_AXIS))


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
    files = {ITEM + ".toml": item_toml(), "mod.toml": MOD_TOML, MESH + "_step.luau": STEP, MESH + "_render.luau": render_script(),
             MESH + "_cab.luau": cab_script()}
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
