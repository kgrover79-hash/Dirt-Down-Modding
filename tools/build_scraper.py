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
VERSION = 33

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


def smooth_quad(part, mat, col, ps, ns, out):
    """v33: a quad with a normal at each corner, so neighbours that share them shade as one round surface."""
    if dot(cross(sub(ps[1], ps[0]), sub(ps[2], ps[0])), out) < 0:
        ps, ns = [ps[0], ps[3], ps[2], ps[1]], [ns[0], ns[3], ns[2], ns[1]]
    pos, nrm, cols, idx = part.prim(mat)
    i = len(pos)
    for p, n in zip(ps, ns):
        pos.append(sub(p, part.origin)); nrm.append(n); cols.append(col)
    idx += [i, i + 1, i + 2, i, i + 2, i + 3]


def tube(part, mat, col, line, r, seg=8, closed=False, caps=True):
    """v33: one unbroken round bar along a line of points, r its radius (or one a point), shaded smooth."""
    m = len(line)
    rs = list(r) if isinstance(r, (list, tuple)) else [r] * m
    ts = [norm(sub(line[(i + 1) % m] if closed else line[min(i + 1, m - 1)], line[i - 1] if closed else line[max(i - 1, 0)]))
          for i in range(m)]
    e = norm(cross(ts[0], (0, 1, 0) if abs(ts[0][1]) < 0.9 else (1, 0, 0)))
    pos, nrm, cols, idx = part.prim(mat)
    base = len(pos)
    for i in range(m):
        e = norm(sub(e, mul(ts[i], dot(e, ts[i]))))              # carried along without twisting
        f = cross(ts[i], e)
        for k in range(seg):
            a = 2 * math.pi * k / seg
            n = add(mul(e, math.cos(a)), mul(f, math.sin(a)))
            pos.append(sub(add(line[i], mul(n, rs[i])), part.origin)); nrm.append(n); cols.append(col)
    for i in range(m if closed else m - 1):
        q = base + ((i + 1) % m) * seg
        off = 0
        if closed and i == m - 1:                                # the last ring joins the first at its nearest turn
            off = min(range(seg), key=lambda s: -dot(nrm[base + i * seg], nrm[base + s]))
        for k in range(seg):
            j = (k + 1) % seg
            a0, a1, b0, b1 = base + i * seg + k, base + i * seg + j, q + (k + off) % seg, q + (j + off) % seg
            idx += [a0, a1, b1, a0, b1, b0]
    if caps and not closed:
        for i, s in ((0, -1.0), (m - 1, 1.0)):
            c0, n = len(pos), mul(ts[i], s)
            for k in range(seg):
                pos.append(pos[base + i * seg + k]); nrm.append(n); cols.append(col)
            for k in range(1, seg - 1):
                idx += [c0, c0 + k, c0 + k + 1] if s > 0 else [c0, c0 + k + 1, c0 + k]


def curve_beam(part, mat, col, p0, p1, p2, w0, w1, h0, h1, n=8):
    """A box beam along a bezier in an upright plane across x, w wide in x and h deep, tapering from 0 to 1; v33: one
    piece, its top and bottom shaded smooth."""
    rows = []
    for i in range(n + 1):
        t = i / n
        c = bez(p0, p1, p2, t)
        d = norm(sub(bez(p0, p1, p2, min(1.0, t + 0.01)), bez(p0, p1, p2, max(0.0, t - 0.01))))
        u = norm(cross((1.0, 0.0, 0.0), d))
        w, h = (w0 + (w1 - w0) * t) / 2, (h0 + (h1 - h0) * t) / 2
        rows.append((c, d, u, w, h, [add(c, add((sx * w, 0, 0), mul(u, su * h))) for sx, su in ((1, 1), (-1, 1), (-1, -1), (1, -1))]))
    for a, b in zip(rows, rows[1:]):
        A, B = a[5], b[5]
        smooth_quad(part, mat, col, [A[0], A[1], B[1], B[0]], [a[2], a[2], b[2], b[2]], a[2])
        smooth_quad(part, mat, col, [A[2], A[3], B[3], B[2]], [mul(a[2], -1), mul(a[2], -1), mul(b[2], -1), mul(b[2], -1)], mul(a[2], -1))
        quad_out(part, mat, col, A[0], A[3], B[3], B[0], (1.0, 0.0, 0.0))
        quad_out(part, mat, col, A[1], A[2], B[2], B[1], (-1.0, 0.0, 0.0))
    quad_out(part, mat, col, *rows[0][5], mul(rows[0][1], -1))
    quad_out(part, mat, col, *rows[-1][5], rows[-1][1])


def arc_plate(part, mat, col, x0, x1, cy, cz, r, a0, a1, thick, n=14):
    """A curved plate across x0..x1, bent round the axis (y cy, z cz) at radius r from a0 to a1 degrees
    (0 = straight up, + toward the front)."""
    annulus_yz(part, mat, col, cy, cz, r - thick / 2, r + thick / 2, a0, a1, min(x0, x1), max(x0, x1), n)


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
    """v29: a solid curved band between radii r0 and r1 round the axis (y cy, z cz), from a0 to a1 degrees; v33: one
    piece, its curved faces shaded smooth."""
    rad = lambda a: (0.0, math.cos(math.radians(a)), math.sin(math.radians(a)))
    P = lambda x, r, a: (x, *arc_pt(cy, cz, r, a))
    for i in range(n):
        b0, b1 = a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n
        for r, s in ((r1, 1.0), (r0, -1.0)):
            u, v = mul(rad(b0), s), mul(rad(b1), s)
            smooth_quad(part, mat, col, [P(x0, r, b0), P(x1, r, b0), P(x1, r, b1), P(x0, r, b1)], [u, u, v, v], u)
        for x, s in ((x0, -1.0), (x1, 1.0)):
            quad_out(part, mat, col, P(x, r0, b0), P(x, r1, b0), P(x, r1, b1), P(x, r0, b1), (s, 0.0, 0.0))
    for a, s in ((a0, -1.0), (a1, 1.0)):
        t = (0.0, -s * math.sin(math.radians(a)), s * math.cos(math.radians(a)))
        quad_out(part, mat, col, P(x0, r0, a), P(x1, r0, a), P(x1, r1, a), P(x0, r1, a), t)


def tube_arc(part, mat, col, x, cy, cz, r, a0, a1, tr, n=20):
    """v29: a round bar bent along an arc at x: a fender's rolled lip."""
    tube(part, mat, col, [(x, *arc_pt(cy, cz, r, a0 + (a1 - a0) * i / n)) for i in range(n + 1)], tr, 8)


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
    "-": [[(0.3, 2), (1.7, 2)]],
    ".": [[(0.9, 0), (1.1, 0)]],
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
    # v33: from the photo: a thick round rim, three dished spokes sweeping in to a deep hub, its worn cap
    RW = 0.215
    on = lambda ang, rr, up: add(C, add(add(mul(e1, rr * math.cos(ang)), mul(e2, rr * math.sin(ang))), mul(wn, up)))
    tube(wh, D, DARK, [on(2 * math.pi * i / 40, RW, 0.0) for i in range(40)], 0.0165, 10, closed=True)            # rim
    for deg in (90.0, 210.0, 330.0):
        t = math.radians(deg)
        line = smooth_line([on(t, 0.030, -0.050), on(t, 0.080, -0.046), on(t, 0.140, -0.026), on(t, 0.185, -0.006), on(t, RW, 0.0)], 3)
        k = len(line) - 1
        for off in (-0.007, 0.007):                                  # a pair of ribs makes the spoke broad and flat
            side = add(mul(e1, -math.sin(t)), mul(e2, math.cos(t)))
            tube(wh, D, DARK, [add(p, mul(side, off * (1.6 - 0.8 * i / k))) for i, p in enumerate(line)],
                 [0.015 - 0.005 * i / k for i in range(k + 1)], 8)
    hub = [on(0, 0, u) for u in (-0.085, -0.072, -0.040, -0.026)]
    tube(wh, D, DARK, hub, [0.036, 0.046, 0.044, 0.036], 20)                                       # hub
    tube(wh, "paint:knob", W, [on(0, 0, u) for u in (-0.028, -0.020, -0.014)], [0.033, 0.031, 0.022], 20)   # its worn cap
    ka = 0.3 * math.pi
    tube(wh, S, STEEL, [on(ka, RW, 0.010), on(ka, RW, 0.032)], 0.008, 8)                           # v30: the spinner's stem
    tube(wh, "paint:knob", W, [on(ka, RW, u) for u in (0.026, 0.032, 0.050, 0.064, 0.070)], [0.012, 0.019, 0.022, 0.017, 0.008], 12)   # and knob
    foot = (0.78, 2.50, 2.10)
    ax = norm(sub(foot, C))
    tube(tr, "paint:cabin", W, [add(C, mul(ax, 0.085)), foot], 0.030, 14)                          # column, the cab's green
    for d0, d1, cr in ((0.085, 0.120, 0.040), (0.235, 0.265, 0.036)):
        tube(tr, S, STEEL, [add(C, mul(ax, d0)), add(C, mul(ax, d1))], cr, 14)                    # its bearing and clamp
    tube(tr, D, DARK, [sub(foot, mul(ax, 0.075)), sub(foot, mul(ax, 0.050)), sub(foot, mul(ax, 0.025)), foot], [0.036, 0.046, 0.050, 0.062], 14)   # rubber boot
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


RX, RY0, RY1, RZ0, RZ1 = 0.82, 1.25, 2.86, -9.55, -7.25   # v31: the rear hood; its top 2.62 -> 3.00, as the photos
BAY = (-9.02, -7.62)                   # v31: the hood's open sides, showing the engine


# ---------------------------------------------------------------------------------------------------------------
# v31: the detail pass (the owner: "more details, more like the cold planer"), from the photos of the real machine.
# Everything here is on parts of its own (detail_..., fan_...), left out of the walk surface: drawn only.
WEAR, DECAL, ENGINE, RUST = "paint:wear", "paint:decal", "paint:engine", "paint:rust"


def smooth_line(pts, n=6):
    """Points along a smooth curve through pts (Catmull-Rom), n to a leg."""
    q = [add(pts[0], sub(pts[0], pts[1]))] + list(pts) + [add(pts[-1], sub(pts[-1], pts[-2]))]
    out = []
    for a, b, c, d in zip(q, q[1:], q[2:], q[3:]):
        for i in range(n):
            t = i / n
            out.append(tuple(0.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t
                                    + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t ** 3) for k in range(3)))
    return out + [tuple(pts[-1])]


def hose(part, pts, r=0.022, mat="dark", col=DARK, n=5, seg=6, ends=True):
    """A hose or pipe along a smooth curve, a steel fitting at each end."""
    line = smooth_line(pts, n)
    tube(part, mat, col, line, r, seg, caps=not ends)
    if ends:
        for a, b in ((line[0], line[1]), (line[-1], line[-2])):
            u = norm(sub(b, a))
            part.cyl("steel", STEEL, a, add(a, mul(u, 0.07)), r * 1.45, seg=6)


def bolts(part, pts, n, r=0.022, h=0.016, mat="steel", col=STEEL):
    w = norm(n)                                                # v32: six sides and a top, no face underneath
    e1 = norm(cross(w, (0, 1, 0) if abs(w[1]) < 0.9 else (1, 0, 0)))
    e2 = cross(w, e1)
    d = [add(mul(e1, r * math.cos(math.pi * i / 3)), mul(e2, r * math.sin(math.pi * i / 3))) for i in range(6)]
    for p in pts:
        lo, hi = [add(p, q) for q in d], [add(add(p, q), mul(w, h)) for q in d]
        for i in range(6):
            j = (i + 1) % 6
            quad_out(part, mat, col, lo[i], lo[j], hi[j], hi[i], norm(add(d[i], d[j])))
        quad_out(part, mat, col, hi[0], hi[1], hi[2], hi[3], w)
        quad_out(part, mat, col, hi[0], hi[3], hi[4], hi[5], w)


def flat_axes(n, up):
    """Box axes for something lying on a face: x along the face, y up it, z out of it."""
    y = norm(sub(up, mul(n, dot(up, n))))
    return (cross(y, n), y, n)


def text_on(part, area, text, c, n, up, h, weight=0.24, th=0.004):
    """Block letters on a flat face, centred at c, facing n: read left to right by whoever faces them."""
    ax, sc = flat_axes(n, up), h / 4.0
    x0 = -(3 * len(text) - 1) * sc / 2
    at = lambda gx, gy: add(c, add(mul(ax[0], gx), mul(ax[1], gy)))
    for k, ch in enumerate(text):
        for line in GLYPHS.get(ch, []):
            for (xa, ya), (xb, yb) in zip(line, line[1:]):
                a, b = at(x0 + (3 * k + xa) * sc, ya * sc - h / 2), at(x0 + (3 * k + xb) * sc, yb * sc - h / 2)
                d = sub(b, a); ln = math.sqrt(dot(d, d)); d = mul(d, 1 / ln)
                m, e, s = add(mul(add(a, b), 0.5), mul(n, th)), mul(d, ln / 2 + sc * weight), mul(cross(n, d), sc * weight)
                quad_out(part, area, DARK if area == "dark" else W, sub(sub(m, e), s), add(sub(m, e), s), add(add(m, e), s), sub(add(m, e), s), n)


def decal(part, c, n, up=(0, 1, 0), w=0.16, h=0.11):
    """A yellow warning label: a dark border, a triangle's strokes and two lines of 'writing'."""
    ax = flat_axes(n, up)
    at = lambda u, v, o=0.0: add(c, add(add(mul(ax[0], u), mul(ax[1], v)), mul(n, o)))
    part.box("dark", DARK, at(0, 0), (w / 2, h / 2, 0.002), ax)
    part.box(DECAL, W, at(0, 0, 0.002), (w / 2 - 0.006, h / 2 - 0.006, 0.002), ax)
    tri = [(-w * 0.40, -h * 0.25), (-w * 0.06, -h * 0.25), (-w * 0.23, h * 0.30)]
    for (xa, ya), (xb, yb) in zip(tri, tri[1:] + tri[:1]):
        a, b = at(xa, ya, 0.005), at(xb, yb, 0.005)
        d = sub(b, a); ln = math.sqrt(dot(d, d)); d = mul(d, 1 / ln)
        part.box("dark", DARK, mul(add(a, b), 0.5), (0.004, 0.001, ln / 2), (cross(n, d), n, d))
    for v in (0.18, 0.0, -0.18):
        part.box("dark", DARK, at(w * 0.22, h * v, 0.005), (w * 0.18, h * 0.04, 0.001), ax)


def reflector(part, c, n, col=(1.0, 0.45, 0.05), w=0.05, h=0.03):
    ax = flat_axes(n, (0, 1, 0) if abs(n[1]) < 0.9 else (0, 0, 1))
    part.box("dark", DARK, c, (w + 0.01, h + 0.01, 0.006), ax)
    part.box("lamp", col, add(c, mul(n, 0.006)), (w, h, 0.005), ax)


def ring_pane(part, mat, col, c, n, up, w, h, rad, bw, th, seg=4):
    """A window's rounded rubber frame, w by h outside, its bars bw wide."""
    ax = flat_axes(n, up)
    pts = []
    for cx, cy, a0 in ((w / 2 - rad, h / 2 - rad, 0), (-(w / 2 - rad), h / 2 - rad, 90),
                       (-(w / 2 - rad), -(h / 2 - rad), 180), (w / 2 - rad, -(h / 2 - rad), 270)):
        for i in range(seg + 1):
            a = math.radians(a0 + 90 * i / seg)
            pts.append(add(c, add(mul(ax[0], cx + rad * math.cos(a)), mul(ax[1], cy + rad * math.sin(a)))))
    for a, b in zip(pts, pts[1:] + pts[:1]):
        d = sub(b, a); ln = math.sqrt(dot(d, d)); d = mul(d, 1 / ln)
        part.box(mat, col, mul(add(a, b), 0.5), (bw / 2, th / 2, ln / 2 + bw * 0.3), (cross(n, d), n, d))


def tread(part, x0, x1, z0, z1, y, pitch=0.085):
    """Raised lozenges on a deck, alternate ones turned: flat quads, two triangles each."""
    nx, nz = int((x1 - x0) / pitch), int((z1 - z0) / pitch)
    for i in range(nx):
        for j in range(nz):
            cx, cz = x0 + (i + 0.5) * (x1 - x0) / nx, z0 + (j + 0.5) * (z1 - z0) / nz
            s = 0.707 if (i + j) % 2 else -0.707
            u, v = (0.026 * 0.707, 0, 0.026 * s), (-0.007 * s, 0, 0.007 * 0.707)
            p = (cx, y, cz)
            quad_out(part, "dark", DARK, add(p, add(u, v)), add(p, sub(v, u)), sub(p, add(u, v)), add(p, sub(u, v)), (0.0, 1.0, 0.0))


def fan(name, c, r, parent, blades=8):
    """A cooling fan facing along z, turned by the render script; its shroud ring stays on the parent."""
    f = Part(name, c, parent)
    f.cyl("steel", STEEL, add(c, (0, 0, -0.016)), add(c, (0, 0, 0.022)), 0.085, seg=14)
    for i in range(blades):
        a = 2 * math.pi * i / blades
        d = (math.cos(a), math.sin(a), 0.0)
        t = (-math.sin(a), math.cos(a), 0.0)
        ax_n = norm(add((0, 0, 1.0), mul(t, 0.30)))
        f.box("paint:fan", W, add(c, mul(d, 0.07 + (r - 0.09) / 2)), ((r - 0.09) / 2, 0.062, 0.003), (d, cross(ax_n, d), ax_n))
    tube(parent, "steel", STEEL, [add(c, ((r + 0.02) * math.cos(2 * math.pi * i / 32), (r + 0.02) * math.sin(2 * math.pi * i / 32), 0))
                                  for i in range(32)], 0.013, 6, closed=True)


def grille(part, z, out, y0, y1, half, nx, ny):
    """A wire mesh over a radiator opening, standing off it so the fan shows behind: z its plane, out +-1."""
    for i in range(nx + 1):
        x = -half + 2 * half * i / nx
        part.box("trim", W, (x, (y0 + y1) / 2, z), (0.007, (y1 - y0) / 2, 0.007))
    for i in range(ny + 1):
        y = y0 + (y1 - y0) * i / ny
        part.box("trim", W, (0, y, z + out * 0.008), (half, 0.007, 0.007))


def hazard(part, x0, x1, y0, y1, z, nz, pitch=0.14):
    """Yellow diagonal stripes on an upright face at z looking along nz."""
    h, x = y1 - y0, x0 - (y1 - y0)
    while x < x1:
        a = [(max(x0, min(x1, q)), yy) for q, yy in ((x, y0), (x + pitch / 2, y0), (x + pitch / 2 + h, y1), (x + h, y1))]
        if a[1][0] - a[0][0] > 0.004 or a[2][0] - a[3][0] > 0.004:
            quad_out(part, DECAL, W, *[(p[0], p[1], z) for p in a], (0.0, 0.0, float(nz)))
        x += pitch


def round_bolts(c, n, r, count, a0=0.0):
    ax = flat_axes(n, (0, 1, 0) if abs(n[1]) < 0.9 else (0, 0, 1))
    return [add(c, add(mul(ax[0], r * math.cos(a0 + 2 * math.pi * i / count)), mul(ax[1], r * math.sin(a0 + 2 * math.pi * i / count))))
            for i in range(count)]


def grease(part, p, n):
    part.cyl("lamp", (1.0, 0.45, 0.05), p, add(p, mul(n, 0.022)), 0.012, seg=6)


def detail_tractor(tr):
    P, T, S, D, GL, L = "paint", "trim", "steel", "dark", "glass", "lamp"
    d = Part("detail_tractor", (0.0, 1.5, 1.0), tr)
    # the front radiator: the fan in its shroud before the core, the mesh over it, the name on the header
    fan("fan_front", (0.0, 1.69, HZ1 + 0.175), 0.47, d)
    grille(d, HZ1 + 0.225, 1, 1.14, HY1 + 0.02, 0.68, 20, 16)
    text_on(d, "paint:label", "BIG DIG", (0.0, HY1 + 0.105, HZ1 + 0.104), (0, 0, 1), (0, 1, 0), 0.07)
    # the bumper: bolts, tow hooks, reflectors
    bolts(d, [(sx * x, y, HZ1 + 0.32) for sx in (1, -1) for x in (0.55, 0.95) for y in (0.78, 0.97)], (0, 0, 1), 0.028)
    for sx in (1, -1):
        x = sx * 0.72
        hose(d, [(x, 0.80, HZ1 + 0.32), (x, 0.80, HZ1 + 0.44), (x, 0.90, HZ1 + 0.46), (x, 0.94, HZ1 + 0.39)], 0.024, S, STEEL, 4, 8, False)
        reflector(d, (sx * 0.98, 1.00, HZ1 + 0.325), (0, 0, 1))
        # the side panels ahead of the tyres: a door in each, hinges, a latch, louvres, a decal, reflectors
        X, n = sx * 1.70, (float(sx), 0.0, 0.0)
        ring_pane(d, D, DARK, (X, 1.72, 2.12), n, (0, 1, 0), 0.92, 0.80, 0.06, 0.016, 0.008, 3)
        for y in (1.48, 1.95):
            d.cyl(S, STEEL, (X + sx * 0.012, y - 0.06, 1.66), (X + sx * 0.012, y + 0.06, 1.66), 0.018, seg=8)
        d.box(S, STEEL, (X + sx * 0.02, 1.74, 2.50), (0.014, 0.022, 0.06))
        for i in range(6):
            d.box(D, DARK, (X + sx * 0.004, 1.50 + 0.065 * i, 2.02), (0.010, 0.016, 0.20))
        decal(d, (X + sx * 0.002, 1.98, 2.42), n)
        reflector(d, (X + sx * 0.004, 1.27, 2.68), n)
        bolts(d, [(X, y, z) for y in (1.25, 2.12) for z in (1.50, 2.74)], n, 0.018, 0.012)
        # under the fender: three braces from the frame, a mud flap behind the tyre
        for a in (-52.0, 8.0, 66.0):
            y, z = arc_pt(HUB_Y, FRONT_Z, FENDER_R - 0.10, a)
            beam(d, T, W, (sx * 0.78, y - 0.02, z), (sx * 1.64, y, z), 0.05, 0.05)
        y, z = arc_pt(HUB_Y, FRONT_Z, FENDER_R - 0.05, -60.0)
        x0, x1 = sorted((sx * 0.90, sx * 1.62))
        prism_yz(d, D, DARK, [(y + 0.02, z + 0.012), (y + 0.02, z - 0.012), (y - 0.62, z - 0.262), (y - 0.62, z - 0.238)], x0, x1)   # v32: leans clear of the tyre
        d.span(S, STEEL, (x0, y - 0.05, z - 0.022), (x1, y - 0.01, z + 0.022))
        # bolts along the fender's rolled lip
        bolts(d, [(sx * 1.70, *arc_pt(HUB_Y, FRONT_Z, FENDER_R - 0.09, a)) for a in range(-52, 81, 12)], n, 0.014, 0.010)
        # the axle: the housing's rounded middle and the drive hubs reaching to the wheels
        d.cyl(T, W, (sx * 0.30, HUB_Y, FRONT_Z), (sx * 0.86, HUB_Y, FRONT_Z), 0.23, seg=18)
        bolts(d, round_bolts((sx * 0.84, HUB_Y, FRONT_Z), n, 0.19, 10), n, 0.018, 0.03)
    # the decks: tread plate, and anti-slip treads on the ladder
    tread(d, -1.62, -0.84, 2.14, 2.76, DECK_Y + 0.004)
    tread(d, 1.02, 1.62, 2.46, 2.78, DECK_Y + 0.004)
    tread(d, 0.86, 1.62, 0.28, 0.66, DECK_Y + 0.004)
    LZ = HZ1 + 0.06
    for y in (0.60, 0.95, 1.30, 1.65, 1.98):
        d.span(S, STEEL, (1.145, y + 0.018, LZ - 0.06), (1.455, y + 0.026, LZ + 0.07))
        for i in range(6):
            d.span(D, DARK, (1.17 + 0.048 * i, y + 0.026, LZ - 0.05), (1.185 + 0.048 * i, y + 0.034, LZ + 0.06))
    # the air intake on the right deck: a lying canister with its bands and end cap, a pipe over to the pre-cleaner
    AY, AZ = DECK_Y + 0.34, 2.46
    d.cyl(P, W, (-1.42, AY, AZ), (-0.62, AY, AZ), 0.25, seg=24)
    d.cyl(P, W, (-1.47, AY, AZ), (-1.42, AY, AZ), 0.20, seg=24)
    for x in (-1.30, -1.02, -0.74):
        d.cyl(S, STEEL, (x - 0.018, AY, AZ), (x + 0.018, AY, AZ), 0.257, seg=24)
        d.box(S, STEEL, (x, AY + 0.262, AZ), (0.03, 0.018, 0.035))
    bolts(d, round_bolts((-1.47, AY, AZ), (-1, 0, 0), 0.13, 6), (-1, 0, 0), 0.016)
    d.cyl(T, W, (-1.485, AY, AZ), (-1.47, AY, AZ), 0.045, seg=10)
    for x in (-1.25, -0.80):
        d.span(T, W, (x - 0.04, DECK_Y, AZ - 0.20), (x + 0.04, AY - 0.16, AZ + 0.20))
    hose(d, [(-0.62, AY, AZ), (-0.34, AY, AZ), (-0.05, AY - 0.02, 2.52), (0.22, HY1 + 0.36, 2.55)], 0.085, P, W, 7, 14, False)
    for p in ((-0.60, AY, AZ), (-0.30, AY, AZ + 0.01)):
        d.cyl(S, STEEL, p, add(p, (0.035, 0, 0.0)), 0.095, seg=14)
    # the hydraulic tank: seams, a second filler and a breather, a framed level glass, lifting eyes, a decal, the return filter
    TZ0, TZ1, TT = CAB["z0"], CAB["z1"] - 0.20, DECK_Y + 0.74
    for z in (TZ0 + 0.38, TZ0 + 0.78):
        d.span(T, W, (-1.408, DECK_Y + 0.02, z - 0.012), (-1.398, DECK_Y + 0.68, z + 0.012))
    d.cyl(S, STEEL, (-1.12, TT, TZ0 + 0.80), (-1.12, TT + 0.05, TZ0 + 0.80), 0.10, seg=16)
    d.cyl(D, DARK, (-1.12, TT + 0.05, TZ0 + 0.80), (-1.12, TT + 0.16, TZ0 + 0.80), 0.065, seg=14)
    d.cyl(P, W, (-0.80, TT, TZ0 + 0.80), (-0.80, TT + 0.20, TZ0 + 0.80), 0.10, seg=18)
    d.cyl(S, STEEL, (-0.80, TT + 0.20, TZ0 + 0.80), (-0.80, TT + 0.235, TZ0 + 0.80), 0.112, seg=18)
    bolts(d, round_bolts((-0.80, TT + 0.235, TZ0 + 0.80), (0, 1, 0), 0.085, 6), (0, 1, 0), 0.013)
    ring_pane(d, S, STEEL, (-1.424, DECK_Y + 0.35, TZ0 + 0.43), (-1, 0, 0), (0, 1, 0), 0.10, 0.46, 0.02, 0.014, 0.014, 2)
    decal(d, (-1.402, DECK_Y + 0.42, TZ0 + 0.18), (-1, 0, 0))
    bolts(d, [(x, TT, z) for x in (-1.36, -0.82, -0.29) for z in (TZ0 + 0.03, TZ1 - 0.03)], (0, 1, 0), 0.016)
    for x, z in ((-1.34, TZ0 + 0.10), (-0.33, TZ1 - 0.10)):
        hose(d, [(x - 0.05, TT, z), (x - 0.04, TT + 0.09, z), (x + 0.04, TT + 0.09, z), (x + 0.05, TT, z)], 0.013, S, STEEL, 4, 6, False)
    # its hoses back to the hitch tower, under the steering rams
    for i in range(4):
        x = -0.42 - 0.11 * i
        hose(d, [(x, DECK_Y + 0.14, TZ0), (x, DECK_Y + 0.16, TZ0 - 0.16), (x * 0.7, DECK_Y + 0.22, 0.52), (-0.10 - 0.09 * i, HITCH[1] + 0.52, 0.35)], 0.024)
    # the battery box and a fire extinguisher behind the tank
    d.span(P, W, (-1.60, DECK_Y, 0.26), (-1.22, DECK_Y + 0.26, 0.72))
    d.span(T, W, (-1.615, DECK_Y + 0.26, 0.245), (-1.205, DECK_Y + 0.285, 0.735))
    for z in (0.36, 0.62):
        d.box(S, STEEL, (-1.61, DECK_Y + 0.23, z), (0.012, 0.045, 0.018))
    text_on(d, "paint:label", "24V", (-1.603, DECK_Y + 0.12, 0.49), (-1, 0, 0), (0, 1, 0), 0.08)
    d.cyl(L, (0.85, 0.06, 0.05), (1.52, DECK_Y + 0.03, 0.50), (1.52, DECK_Y + 0.40, 0.50), 0.065, seg=14)
    d.cyl(D, DARK, (1.52, DECK_Y + 0.40, 0.50), (1.52, DECK_Y + 0.47, 0.50), 0.028, seg=8)
    d.span(S, STEEL, (1.445, DECK_Y + 0.20, 0.435), (1.595, DECK_Y + 0.225, 0.565))
    # the front stack: heat shield slots, clamps
    SX, SZ = STACK_F
    for y in (DECK_Y + 0.06, DECK_Y + 0.50):
        d.cyl(S, STEEL, (SX, y, SZ), (SX, y + 0.03, SZ), 0.178, seg=16)
    d.cyl(S, STEEL, (SX, DECK_Y + 0.62, SZ), (SX, DECK_Y + 0.66, SZ), 0.088, seg=14)
    for i in range(12):
        a = 2 * math.pi * i / 12
        d.span(S, STEEL, (SX + 0.175 * math.cos(a) - 0.008, DECK_Y + 0.14, SZ + 0.175 * math.sin(a) - 0.008),
               (SX + 0.175 * math.cos(a) + 0.008, DECK_Y + 0.44, SZ + 0.175 * math.sin(a) + 0.008))
    # -- the cab: rounded rubber round every pane, the door's hinges, handle and grab bar, wipers, mirrors --
    c = CAB
    xm, zm, ym, gh = (c["x0"] + c["x1"]) / 2, (c["z0"] + c["z1"]) / 2, (c["sill"] + c["eave"]) / 2, c["eave"] - c["sill"]
    wd = c["x1"] - c["x0"]
    ring_pane(d, D, DARK, (xm, ym, c["z1"] + 0.004), (0, 0, 1), (0, 1, 0), wd - 0.14, gh - 0.04, 0.12, 0.035, 0.03)
    ring_pane(d, D, DARK, (xm, ym, c["z0"] - 0.004), (0, 0, -1), (0, 1, 0), wd - 0.14, gh - 0.04, 0.12, 0.035, 0.03)
    zd = c["z0"] + 0.63                                               # the door post
    for sx, x in ((1, c["x1"] + 0.004), (-1, c["x0"] - 0.004)):
        for za, zb in ((c["z0"] + 0.09, zd - 0.04), (zd + 0.04, c["z1"] - 0.09)):
            ring_pane(d, D, DARK, (x, ym, (za + zb) / 2), (float(sx), 0, 0), (0, 1, 0), zb - za, gh - 0.04, 0.10, 0.032, 0.03)
    X = c["x1"]
    for y in (c["sill"] - 0.02, 2.98, 3.44):
        d.cyl(S, STEEL, (X + 0.03, y - 0.05, zd), (X + 0.03, y + 0.05, zd), 0.018, seg=8)
        d.span(S, STEEL, (X, y - 0.035, zd - 0.05), (X + 0.02, y + 0.035, zd + 0.05))
    hose(d, [(X + 0.01, 2.68, zd + 0.13), (X + 0.08, 2.72, zd + 0.13), (X + 0.08, 3.28, zd + 0.13), (X + 0.01, 3.32, zd + 0.13)], 0.014, S, STEEL, 5, 8, False)
    decal(d, (X + 0.002, c["sill"] - 0.09, c["z1"] - 0.30), (1, 0, 0), w=0.14, h=0.09)
    # a second wiper, both with their blades
    for x, lean in ((0.45, 0.10), (1.10, 0.10)):
        z = c["z1"] + 0.035
        d.cyl(D, DARK, (x, c["eave"] - 0.06, z - 0.02), (x, c["eave"] - 0.06, z + 0.02), 0.03, seg=10)
        beam(d, D, DARK, (x, c["eave"] - 0.06, z + 0.01), (x + lean, c["eave"] - 0.46, z + 0.01), 0.014, 0.012)
        beam(d, D, DARK, (x + lean - 0.05, c["eave"] - 0.26, z), (x + lean + 0.05, c["eave"] - 0.70, z), 0.016, 0.022)
    # mirrors on both front corners of the frame: tube arms, a steel glass in a dark shell
    R = ROPS
    for sx, x in ((1, R["xl"][1]), (-1, R["xr"][0])):
        hose(d, [(x, 3.36, R["zf"][1] - 0.03), (x + sx * 0.18, 3.38, R["zf"][1] + 0.06), (x + sx * 0.28, 3.24, R["zf"][1] + 0.08)], 0.013, T, W, 5, 8, False)
        hose(d, [(x, 2.86, R["zf"][1] - 0.03), (x + sx * 0.18, 2.84, R["zf"][1] + 0.06), (x + sx * 0.28, 2.96, R["zf"][1] + 0.08)], 0.013, T, W, 5, 8, False)
        d.box(D, DARK, (x + sx * 0.28, 3.10, R["zf"][1] + 0.08), (0.09, 0.17, 0.022))
        d.box(S, STEEL, (x + sx * 0.28, 3.10, R["zf"][1] + 0.057), (0.078, 0.155, 0.003))
    # -- the rollover frame: its corners cut across as the photos, gusset plates, foot flanges --
    top = R["top"]
    xr, xl = sum(R["xr"]) / 2, sum(R["xl"]) / 2
    zf, zb = sum(R["zf"]) / 2, sum(R["zb"]) / 2
    for z in (zf, zb):
        for x, s in ((xr, 1), (xl, -1)):
            beam(d, P, W, (x, top - 0.40, z), (x + s * 0.32, top - 0.04, z), 0.09, 0.09)
    for x in (xr, xl):
        for z, s in ((zf, -1), (zb, 1)):
            beam(d, P, W, (x, top - 0.40, z), (x, top - 0.04, z + s * 0.32), 0.09, 0.09)
            d.span(P, W, (x - 0.11, DECK_Y, z - 0.11), (x + 0.11, DECK_Y + 0.03, z + 0.11))
            bolts(d, [(x + a * 0.08, DECK_Y + 0.03, z + b * 0.08) for a in (1, -1) for b in (1, -1)], (0, 1, 0), 0.018)
    for z in (zb + 0.35, (zf + zb) / 2, zf - 0.35):                    # ribs across the canopy
        d.span(P, W, (xr - 0.05, top + 0.08, z - 0.03), (xl + 0.05, top + 0.10, z + 0.03))
    for x in (xr + 0.12, xl - 0.12):                                  # lifting eyes, and lamps looking back
        hose(d, [(x - 0.05, top + 0.08, zb + 0.10), (x - 0.04, top + 0.17, zb + 0.10), (x + 0.04, top + 0.17, zb + 0.10), (x + 0.05, top + 0.08, zb + 0.10)], 0.013, S, STEEL, 4, 6, False)
        d.box(D, DARK, (x, top - 0.18, zb - 0.10), (0.085, 0.06, 0.045))
        d.box(L, LAMP, (x, top - 0.18, zb - 0.147), (0.07, 0.045, 0.004))
    # the beacon, caged, the air horns and an aerial
    bx_, bz_ = xl - 0.25, zb + 0.30
    d.cyl(D, DARK, (bx_, top + 0.08, bz_), (bx_, top + 0.12, bz_), 0.085, seg=16)
    d.cyl(L, (1.0, 0.50, 0.05), (bx_, top + 0.12, bz_), (bx_, top + 0.25, bz_), 0.065, seg=16)
    for i in range(4):
        a = math.pi / 4 + math.pi * i / 2
        q = lambda r, y: (bx_ + r * math.cos(a), top + y, bz_ + r * math.sin(a))
        hose(d, [q(0.10, 0.08), q(0.10, 0.22), q(0.05, 0.29), (bx_, top + 0.30, bz_)], 0.007, S, STEEL, 4, 6, False)
    for i, ln in enumerate((0.36, 0.28)):
        hx = xr + 0.42 + 0.13 * i
        d.cyl(S, STEEL, (hx, top + 0.15, zf - ln), (hx, top + 0.15, zf - 0.06), 0.022, seg=10)
        d.cyl(S, STEEL, (hx, top + 0.15, zf - 0.06), (hx, top + 0.15, zf + 0.02), 0.045, seg=14)
        d.span(S, STEEL, (hx - 0.015, top + 0.08, zf - ln + 0.04), (hx + 0.015, top + 0.15, zf - ln + 0.08))
    d.cyl(D, DARK, (xr + 0.10, top + 0.08, zf - 0.55), (xr + 0.10, top + 0.75, zf - 0.55), 0.006, seg=6)
    # -- the hitch tower: gusset webs, bolts round the kingpin's cap, grease points, a decal --
    ky = HITCH[1] + 0.78
    bolts(d, round_bolts((0.0, ky, -0.25), (0, 1, 0), 0.19, 8), (0, 1, 0), 0.022, 0.022)
    for sx in (1, -1):
        for y in (1.55, 2.05, 2.50):
            d.span(P, W, (min(sx * 0.50, sx * 0.53), y, -0.50), (max(sx * 0.50, sx * 0.53), y + 0.05, 0.32))
        grease(d, (sx * 0.53, 2.35, -0.30), (float(sx), 0, 0))
        decal(d, (sx * 0.502, 2.28, 0.10), (float(sx), 0, 0))
        q = (sx * STEER_A[0], STEER_Y + 0.105, STEER_A[1])
        bolts(d, [add(q, (0.08 * a, 0, -0.03)) for a in (1, -1)], (0, 1, 0), 0.018)


def detail_goose(gn):
    P, T, S, D = "paint", "trim", "steel", "dark"
    d = Part("detail_gooseneck", HITCH, gn)
    GC, R0, R1, GW = (2.20, -1.55), 0.80, 1.40, 0.52
    # hoses over the arch in clamps, from the kingpin's swivel to the yoke
    ky = HITCH[1] + 0.80
    d.cyl(S, STEEL, (0.0, ky, -0.25), (0.0, ky + 0.10, -0.25), 0.13, seg=16)
    for i in range(5):
        x = -0.24 + 0.12 * i
        pts = [(x * 0.35, ky + 0.06, -0.25)] + [(x, *arc_pt(*GC, R1 + 0.075 + 0.10 * (a == 50), a)) for a in (50, 36, 20, 4, -12, -28, -42)]
        hose(d, pts + [(x, 3.02, -2.80)], 0.026 if i % 2 else 0.021, n=3)
    for a in (34, 10, -14, -38):
        y, z = arc_pt(*GC, R1 + 0.075, a)
        t = math.radians(a)
        up, fw = (0.0, math.cos(t), math.sin(t)), (0.0, -math.sin(t), math.cos(t))
        d.box(S, STEEL, (0.0, y, z), (0.31, 0.036, 0.024), ((1, 0, 0), up, cross((1, 0, 0), up)))
        bolts(d, [add((s * 0.285, y, z), mul(up, 0.036)) for s in (1, -1)], up, 0.016)
    for sx in (1, -1):
        n = (float(sx), 0.0, 0.0)
        X = sx * (GW + 0.002)
        # the name along the arch, a letter at a time
        text, step = "BIG DIG", 11.6
        for k, ch in enumerate(text):
            a = 19.0 + (3 - k) * step * sx
            t = math.radians(a)
            text_on(d, T, ch, (X, *arc_pt(*GC, 1.10, a)), n, (0.0, math.cos(t), math.sin(t)), 0.33, 0.34)
        # bolts by the flanges, the arch's foot plate, the yoke's gussets
        bolts(d, [(X, *arc_pt(*GC, r, a)) for r in (R0 + 0.06, R1 - 0.05) for a in range(-54, 92, 12)], n, 0.015, 0.012)
        decal(d, (sx * 0.623, 3.20, -2.42), n)
        d.box(P, W, (sx * 0.76, 2.78, -2.53), (0.14, 0.09, 0.03), zrot_axes(sx * 30))
        d.box(P, W, (sx * 1.30, 2.845, -2.53), (0.50, 0.02, 0.17))
        # the apron's valve cylinders standing on the yoke's front, as the real one's twin rams
        cx, cz = sx * 0.76, -2.18
        d.cyl(T, W, (cx, 2.46, cz), (cx, 3.24, cz), 0.085, seg=18)
        d.cyl(S, STEEL, (cx, 3.24, cz), (cx, 3.28, cz), 0.095, seg=18)
        d.cyl(S, STEEL, (cx, 3.28, cz), (cx, 3.46, cz), 0.045, seg=12)
        d.cyl(S, STEEL, (cx - 0.07, 3.48, cz), (cx + 0.07, 3.48, cz), 0.055, seg=12)
        for s in (-0.10, 0.10):
            d.span(P, W, (cx + s - 0.014, 3.20, -2.34), (cx + s + 0.014, 3.56, cz + 0.06))
        d.span(S, STEEL, (cx - 0.10, 2.60, -2.34), (cx + 0.10, 2.66, cz + 0.04))
        hose(d, [(cx, 2.52, cz + 0.08), (cx + sx * 0.10, 2.50, cz + 0.16), (cx + sx * 0.24, 2.76, cz + 0.06), (cx + sx * 0.30, 2.94, -2.335)], 0.018)
        hose(d, [(cx, 3.18, cz + 0.08), (cx + sx * 0.12, 3.20, cz + 0.15), (cx + sx * 0.26, 3.16, cz + 0.02), (cx + sx * 0.30, 3.12, -2.335)], 0.018)
        # the draft arms: a brown wear plate along the outside, round pin caps with their bolts, grease points
        AX = 1.83
        curve_beam(d, WEAR, W, (sx * (AX + 0.085), 2.95, -2.62), (sx * (AX + 0.085), 2.00, -3.12), (sx * (AX + 0.085), 1.12, -4.30),
                   0.045, 0.045, 0.30, 0.17, n=14)
        for c, r in (((sx * (AX + 0.09), 3.05, -2.52), 0.20), ((sx * (AX + 0.09), TRUN[1], TRUN[2]), 0.23)):
            d.cyl(P, W, c, add(c, (sx * 0.035, 0, 0)), r, seg=28)
            d.cyl(S, STEEL, add(c, (sx * 0.035, 0, 0)), add(c, (sx * 0.055, 0, 0)), r * 0.45, seg=20)
            bolts(d, round_bolts(add(c, (sx * 0.035, 0, 0)), n, r * 0.76, 10), n, 0.018, 0.014)
            grease(d, add(c, (sx * 0.055, 0, 0)), n)
        # hoses along the yoke and down the arm, clamped
        ys = [bez((0, 3.05, -2.52), (0, 2.00, -3.10), (0, TRUN[1], TRUN[2]), t) for t in (0.10, 0.28, 0.46, 0.62)]
        for j in range(2):
            off = 0.03 + 0.05 * j
            hose(d, [(sx * 0.62, 3.34 + off, -2.50), (sx * 1.20, 3.34 + off, -2.52), (sx * (AX - 0.02), 3.36 + off, -2.60)]
                 + [(sx * (AX - 0.03 + 0.05 * j), p[1] + 0.20, p[2] - 0.20) for p in ys[:3]] + [(sx * (AX - 0.03 + 0.05 * j), ys[3][1] + 0.10, ys[3][2] - 0.10)], 0.018, n=5)
        for x in (0.85, 1.45):
            d.span(S, STEEL, (min(sx * (x - 0.025), sx * (x + 0.025)), 3.31, -2.58), (max(sx * (x - 0.025), sx * (x + 0.025)), 3.46, -2.44))


def detail_bowl(bw):
    P, T, S, D = "paint", "trim", "steel", "dark"
    d = Part("detail_bowl", TRUN, bw)
    for sx in (1, -1):
        n = (float(sx), 0.0, 0.0)
        side = lambda x0, x1: tuple(sorted((sx * x0, sx * x1)))
        X = BOWL_X
        # stepped rails along the side, a brown wear strip along the foot
        for y, h, o in ((2.36, 0.10, 0.05), (1.98, 0.06, 0.035), (1.16, 0.08, 0.05)):
            a, b = side(X, X + o)
            d.span(P, W, (a, y - h / 2, BOWL_BACK + 0.02), (b, y + h / 2, -3.62 if y > 1.5 else -3.30))
        a, b = side(X + 0.03, X + 0.055)
        d.span(WEAR, W, (a, FLOOR_Y + 0.02, BOWL_BACK), (b, FLOOR_Y + 0.30, -3.50))
        bolts(d, [(sx * (X + 0.055), FLOOR_Y + y, -3.64 - 0.29 * i) for i in range(13) for y in (0.08, 0.24)], n, 0.016, 0.012)
        # weld beads under the rails and by the ribs
        for y in (2.655, 1.49, 1.61):
            d.cyl(S, STEEL, (sx * (X + 0.004), y - 0.10 * (y > 2), BOWL_BACK), (sx * (X + 0.004), y - 0.10 * (y > 2), -3.60), 0.009, seg=6, caps=False)
        # the side cutting plate at the front corner, bolted on
        a, b = side(X, X + 0.045)
        prism_yz(d, S, STEEL, [(0.52, -3.02), (1.42, -3.02), (1.34, -3.24), (0.52, -3.44)], a, b)
        bolts(d, [(sx * (X + 0.045), y, z) for y, z in ((0.62, -3.10), (0.62, -3.32), (0.88, -3.10), (0.88, -3.26), (1.14, -3.10), (1.32, -3.10))], n, 0.024, 0.016, D, DARK)
        # the reinforcing plate round the trunnion
        d.cyl(P, W, (sx * X, TRUN[1], TRUN[2]), (sx * (X + 0.075), TRUN[1], TRUN[2]), 0.34, seg=28)
        bolts(d, round_bolts((sx * (X + 0.075), TRUN[1], TRUN[2]), n, 0.285, 12), n, 0.020, 0.014)
        # the pair of long rams along the side with their brackets, glands, pins and hoses
        for y, z0, z1 in ((2.17, -6.45, -5.10), (1.80, -6.25, -4.95)):
            cx = sx * (X + 0.145)
            d.cyl(P, W, (cx, y, z0), (cx, y, z1), 0.082, seg=18)
            d.cyl(S, STEEL, (cx, y, z1 - 0.03), (cx, y, z1 + 0.05), 0.095, seg=18)
            d.cyl(T, W, (cx, y, z0 - 0.03), (cx, y, z0 + 0.05), 0.095, seg=18)
            d.cyl(S, STEEL, (cx, y, z1), (cx, y, z1 + 0.62), 0.045, seg=14)
            for z, r in ((z0 - 0.10, 0.075), (z1 + 0.68, 0.075)):
                d.cyl(S, STEEL, (cx, y - 0.09, z), (cx, y + 0.09, z), 0.036, seg=12)
                d.cyl(T, W, (cx, y - 0.05, z), (cx, y + 0.05, z), r, seg=16)
                a, b = side(X, X + 0.19)
                for dy in (-0.085, 0.065):
                    d.span(T, W, (a, y + dy, z - 0.09), (b, y + dy + 0.02, z + 0.09))
                grease(d, (cx, y + 0.09, z), (0, 1, 0))
            for z in (z0 + 0.12, z1 - 0.12):
                hose(d, [(cx, y + 0.08, z), (cx + sx * 0.02, y + 0.155, z + 0.03), (sx * (X + 0.09), y + 0.165, z - 0.18), (sx * (X + 0.075), 2.45, -5.95)], 0.016, n=5)
        # supply lines along under the top rail, in clips
        for j in range(3):
            y = 2.44 + 0.045 * j
            hose(d, [(sx * (X + 0.075), y, BOWL_BACK + 0.10), (sx * (X + 0.075), y, -5.4), (sx * (X + 0.075), y, -3.75), (sx * (X + 0.10), y + 0.08, -3.42), (sx * 1.40, y + 0.20, -3.28)], 0.015, n=2)
        for z in (-6.95, -6.20, -5.40, -4.60, -3.85):
            a, b = side(X, X + 0.105)
            d.span(S, STEEL, (a, 2.41, z - 0.02), (b, 2.56, z + 0.02))
        # lifting eyes on the rail, decals, reflectors, the size in block letters
        for z in (-3.75, -6.90):
            hose(d, [(sx * 1.55, SIDE_TOP + 0.05, z - 0.07), (sx * 1.55, SIDE_TOP + 0.17, z - 0.05), (sx * 1.55, SIDE_TOP + 0.17, z + 0.05), (sx * 1.55, SIDE_TOP + 0.05, z + 0.07)], 0.018, S, STEEL, 4, 8, False)
        decal(d, (sx * (X + 0.003), 1.34, -3.62), n, w=0.20, h=0.14)
        decal(d, (sx * (X + 0.003), 1.36, -6.05), n, w=0.20, h=0.14)
        text_on(d, T, "BD 24", (sx * (X + 0.004), 1.355, -5.25), n, (0, 1, 0), 0.155, 0.34)
        for z in (-3.95, -5.40, -6.62):
            reflector(d, (sx * (X + 0.054), 2.36, z), n)
        # -- behind it: the fender's braces, its lip's bolts, the mud flap, the drive hubs --
        for a in (-70.0, -10.0, 38.0):
            y, z = arc_pt(HUB_Y, REAR_Z, FENDER_R - 0.10, a)
            beam(d, T, W, (sx * 0.80, y - 0.02, z), (sx * 1.64, y, z), 0.05, 0.05)
        bolts(d, [(sx * 1.70, *arc_pt(HUB_Y, REAR_Z, FENDER_R - 0.09, a)) for a in range(-76, 46, 12)], n, 0.014, 0.010)
        y, z = arc_pt(HUB_Y, REAR_Z, FENDER_R - 0.05, -80.0)
        a, b = side(0.90, 1.62)
        d.span(D, DARK, (a, y - 0.62, z - 0.012), (b, y + 0.04, z + 0.012))
        d.cyl(T, W, (sx * 0.30, HUB_Y, REAR_Z), (sx * 0.86, HUB_Y, REAR_Z), 0.23, seg=18)
        bolts(d, round_bolts((sx * 0.84, HUB_Y, REAR_Z), n, 0.19, 10), n, 0.018, 0.03)
        a, b = side(0.90, 1.60)
        tread(d, a, b, -8.20, -7.46, DECK_Y + 0.004)
    # the ladder's anti-slip treads
    for y in (0.60, 0.95, 1.30, 1.65, 1.98, 2.32):
        d.span(S, STEEL, (1.64, y + 0.018, -7.06), (1.80, y + 0.026, -6.74))
        for i in range(5):
            d.span(D, DARK, (1.65, y + 0.026, -7.03 + 0.06 * i), (1.79, y + 0.034, -7.015 + 0.06 * i))


def detail_rear_engine(bw):
    """The rear engine, seen through the hood's open sides: a V-block, its heads and covers, the blower on top, the
    exhaust manifolds and pipes; the fan and mesh at the back; the hood's rails, hinges and latches; the push block."""
    P, T, S, D, L = "paint", "trim", "steel", "dark", "lamp"
    d = Part("detail_rear", TRUN, bw)
    Z0, Z1 = BAY
    d.span(ENGINE, W, (-0.34, 1.55, Z0 + 0.10), (0.34, 2.18, Z1 - 0.10))     # block
    d.cyl(ENGINE, W, (0, 1.90, Z0 - 0.02), (0, 1.90, Z0 + 0.10), 0.36, seg=24)   # flywheel housing
    d.cyl(D, DARK, (0, 1.90, Z1 - 0.10), (0, 1.90, Z1 - 0.04), 0.20, seg=20)     # crank pulley
    for sx in (1, -1):
        n = (float(sx), 0.0, 0.0)
        ax = zrot_axes(-sx * 28)
        hc = (sx * 0.38, 2.34, (Z0 + Z1) / 2)
        d.box(ENGINE, W, hc, (0.13, 0.20, 0.58), ax)                         # head
        cc = add(hc, mul(ax[1], 0.25))
        d.box(S, STEEL, cc, (0.115, 0.055, 0.57), ax)                        # valve cover, ribbed
        for i in range(9):
            d.box(S, STEEL, add(cc, add(mul(ax[1], 0.058), (0, 0, -0.52 + 0.13 * i))), (0.10, 0.008, 0.014), ax)
        for z in (-0.36, 0.0, 0.36):
            q = add(cc, add(mul(ax[1], 0.055), (0, 0, z)))
            d.cyl(D, DARK, q, add(q, mul(ax[1], 0.03)), 0.022, seg=8)
        # the exhaust manifold: four ports into a log, a pipe up and over to the muffler
        for i in range(4):
            z = Z0 + 0.28 + 0.28 * i
            hose(d, [(sx * 0.46, 2.26, z), (sx * 0.58, 2.28, z), (sx * 0.635, 2.36, z + 0.03)], 0.046, RUST, W, 4, 10, False)
            d.box(RUST, W, (sx * 0.50, 2.265, z), (0.014, 0.065, 0.075))
        d.cyl(RUST, W, (sx * 0.64, 2.40, Z0 + 0.18), (sx * 0.64, 2.40, Z1 - 0.18), 0.066, seg=14)
        hose(d, [(sx * 0.64, 2.40, Z1 - 0.20), (sx * 0.62, 2.50, Z1 - 0.08), (sx * 0.30 - 0.15, 2.76, Z1 - 0.10), (-0.42, 2.80, -7.75)], 0.055, RUST, W, 6, 12, False)
        # the injector lines, coolant pipe, a filter pair, the oil filler
        for i in range(4):
            z = Z0 + 0.24 + 0.28 * i
            hose(d, [(sx * 0.16, 2.58, z), (sx * 0.30, 2.70, z + 0.02), (sx * 0.42, 2.58, z + 0.04)], 0.010, S, STEEL, 5, 6, False)
        hose(d, [(sx * 0.70, 2.62, Z0 - 0.02), (sx * 0.70, 2.64, -8.55), (sx * 0.68, 2.66, -8.10), (sx * 0.52, 2.70, Z1 - 0.06)], 0.030, D, DARK, 5, 10, False)
        for z in (Z1 - 0.40, Z1 - 0.24):
            d.cyl(L, (0.92, 0.92, 0.88), (sx * 0.62, 1.86, z), (sx * 0.62, 2.12, z), 0.06, seg=14)
            d.cyl(ENGINE, W, (sx * 0.62, 2.12, z), (sx * 0.62, 2.17, z), 0.068, seg=14)
        # the hood's frame round the bay: a post in the middle, hinges, latches, a rail along the roof, a decal
        X = sx * 0.82
        d.span(P, W, (min(X, X - sx * 0.04), 1.55, -8.345), (max(X, X - sx * 0.04), 2.80, -8.295))
        ring_pane(d, T, W, (X + sx * 0.004, 2.18, (Z0 + Z1) / 2), n, (0, 1, 0), Z1 - Z0 + 0.04, 1.28, 0.08, 0.030, 0.014, 4)
        for z in (-8.85, -8.32, -7.80):
            d.cyl(S, STEEL, (X + sx * 0.012, 2.845, z - 0.06), (X + sx * 0.012, 2.845, z + 0.06), 0.017, seg=8)
        for z in (-9.30, -7.45):
            d.box(S, STEEL, (X + sx * 0.018, 2.62, z), (0.014, 0.05, 0.022))
            d.box(D, DARK, (X + sx * 0.006, 2.62, z), (0.008, 0.075, 0.045))
        decal(d, (X + sx * 0.002, 2.76, -9.30), n)
        pts = [(sx * 0.70, 2.96, -9.35), (sx * 0.70, 3.20, -9.32), (sx * 0.70, 3.20, -8.60), (sx * 0.70, 3.20, -8.00), (sx * 0.70, 3.20, -7.38), (sx * 0.70, 2.96, -7.35)]
        for a, b in zip(pts, pts[1:]):
            d.cyl(P, W, a, b, 0.018, seg=8)
        for z in (-8.67, -8.02):
            d.cyl(P, W, (sx * 0.70, 2.96, z), (sx * 0.70, 3.20, z), 0.016, seg=8)
    # the blower between the heads, its cover and bolts, the intake pipe to the air cleaner
    d.span(ENGINE, W, (-0.17, 2.18, Z0 + 0.22), (0.17, 2.62, Z1 - 0.22))
    d.span(S, STEEL, (-0.15, 2.62, Z0 + 0.26), (0.15, 2.68, Z1 - 0.26))
    bolts(d, [(sx * 0.125, 2.68, Z0 + 0.32 + 0.15 * i) for sx in (1, -1) for i in range(6)], (0, 1, 0), 0.014)
    hose(d, [(0.0, 2.66, -7.98), (0.10, 2.78, -7.90), (0.34, 2.82, -7.78), (0.42, 2.98, -7.75)], 0.075, D, DARK, 5, 12, False)
    d.cyl(S, STEEL, (0.30, 1.78, Z1 - 0.34), (0.30, 1.78, Z1 - 0.08), 0.10, seg=16)      # alternator
    # the stack: a taller pipe in a heat shield, its cap (the photos' mushroom), and clamps
    SX, SZ, ST = -0.42, -7.75, RY1 + 0.62
    d.cyl(RUST, W, (SX, ST, SZ), (SX, 4.12, SZ), 0.078, seg=16)
    d.cyl(D, DARK, (SX, 4.12, SZ), (SX, 4.17, SZ), 0.11, seg=18)
    d.cyl(D, DARK, (SX, 4.20, SZ), (SX, 4.25, SZ), 0.15, seg=20)
    for i in range(6):
        a = 2 * math.pi * i / 6
        d.cyl(D, DARK, (SX + 0.09 * math.cos(a), 4.16, SZ + 0.09 * math.sin(a)), (SX + 0.09 * math.cos(a), 4.21, SZ + 0.09 * math.sin(a)), 0.010, seg=6)
    for y in (RY1 + 0.18, RY1 + 0.54, 3.86):
        r = 0.168 if y < ST else 0.088
        d.cyl(S, STEEL, (SX, y, SZ), (SX, y + 0.03, SZ), r, seg=18)
    # the hood's roof: a radiator cap, the coolant tank, lifting eyes
    d.cyl(S, STEEL, (0.0, RY1 + 0.14, -9.38), (0.0, RY1 + 0.20, -9.38), 0.07, seg=14)
    d.span(P, W, (-0.30, RY1 + 0.14, -9.18), (0.30, RY1 + 0.24, -8.86))
    d.cyl(D, DARK, (0.18, RY1 + 0.24, -9.02), (0.18, RY1 + 0.29, -9.02), 0.045, seg=12)
    # the back: the fan in its shroud, the mesh, the name on the header, a camera and lamps
    zc = RZ0 - 0.10
    fan("fan_rear", (0.0, (1.12 + RY1 + 0.04) / 2, zc - 0.075), 0.60, d, 10)
    grille(d, zc - 0.125, -1, 1.14, RY1 + 0.02, 0.68, 20, 24)
    text_on(d, "paint:label", "BIG DIG", (0.0, RY1 + 0.115, zc - 0.004), (0, 0, -1), (0, 1, 0), 0.065)
    for sx in (1, -1):
        d.cyl(D, DARK, (sx * 0.77, RY1 - 0.10, zc), (sx * 0.77, RY1 - 0.10, zc - 0.06), 0.075, seg=16)
        d.cyl(L, LAMP, (sx * 0.77, RY1 - 0.10, zc - 0.06), (sx * 0.77, RY1 - 0.10, zc - 0.07), 0.060, seg=16)
        bolts(d, [(sx * 0.79, y, zc) for y in (1.10, 1.50, 1.90, 2.30)], (0, 0, -1), 0.016)
    d.box(D, DARK, (0.0, 1.72, -10.40), (0.05, 0.12, 0.05))
    d.box(D, DARK, (0.0, 1.88, -10.44), (0.07, 0.045, 0.06), tilt_axes(-20))
    # the push block: hazard stripes, bolts round the plate, gussets, a number plate, steps up
    zp = -10.532
    hazard(d, -0.93, 0.93, 1.50, 1.63, zp, -1)
    hazard(d, -0.93, 0.93, 0.78, 0.91, zp, -1)
    bolts(d, [(x, y, -10.53) for x in (-0.55, -0.18, 0.18, 0.55) for y in (0.99, 1.43)], (0, 0, -1), 0.034, 0.02, D, DARK)
    d.box(L, (0.92, 0.92, 0.88), (0.0, 1.21, -10.535), (0.20, 0.065, 0.004))
    text_on(d, D, "BD 24", (0.0, 1.21, -10.541), (0, 0, -1), (0, 1, 0), 0.08, 0.26, 0.002)
    for sx in (1, -1):
        for z in (-10.25, -9.95):
            d.box(T, W, (sx * 0.92, 1.20, z), (0.025, 0.36, 0.03))
        d.span(T, W, (min(sx * 0.95, sx * 1.30), 0.66, -9.94), (max(sx * 0.95, sx * 1.30), 0.70, -9.70))
        for x in (0.97, 1.27):
            d.span(T, W, (min(sx * x, sx * (x + 0.03)), 0.66, -9.84), (max(sx * x, sx * (x + 0.03)), 1.02, -9.80))
        reflector(d, (sx * 0.78, 1.02, -10.536), (0, 0, -1), (0.9, 0.05, 0.03))


def detail_front(ap):
    """The apron's small finish: bolts, the wear plate along its lip, decals, reflectors."""
    d = Part("detail_apron", APRON_AT, ap)
    for (c, h, ax) in apron_boxes():
        for x in (-1.40, -0.70, 0.0, 0.70, 1.40):
            bolts(d, [add(add(c, (x, 0, 0)), add(mul(ax[1], h[1] * v), mul(ax[2], h[2]))) for v in (-0.8, 0.0, 0.8)], ax[2], 0.020, 0.014)
    c, h, ax = apron_boxes()[0]
    d.box(WEAR, W, add(c, add(mul(ax[1], -h[1] + 0.10), mul(ax[2], h[2] + 0.008))), (h[0], 0.10, 0.010), ax)
    c, h, ax = apron_boxes()[1]
    for sx in (1, -1):
        decal(d, add(c, add((sx * 1.24, 0, 0), add(mul(ax[1], 0.20), mul(ax[2], h[2] + 0.003)))), ax[2], ax[1], 0.20, 0.14)
        reflector(d, add(c, add((sx * 1.24, 0, 0), add(mul(ax[1], 0.36), mul(ax[2], h[2] + 0.006)))), ax[2])


# ---------------------------------------------------------------------------------------------------------------
# v32: the scraper's own wheels, from the owner's photos: a rounded carcass with deep angled lugs wrapping over the
# shoulders, a deep-dish rim with a rusty lock ring, the final drive's hub with its ring of studs. The rig file poses
# each at its hub, each axle's right wheel first. Drawn only: the tyres' size and grip are the [wheels] table's.
WHEELS = (("wheel_fr", -1, FRONT_Z), ("wheel_fl", 1, FRONT_Z), ("wheel_rr", -1, REAR_Z), ("wheel_rl", 1, REAR_Z))
CARCASS = [(0.300, 0.530), (0.365, 0.560), (0.405, 0.640), (0.420, 0.740), (0.424, 0.820), (0.412, 0.900), (0.380, 0.965),
           (0.320, 1.005), (0.200, 1.018), (0.0, 1.024)]             # (outboard of the wheel's middle, radius)
LUGS, LUG_SWEEP = 22, 0.30             # lugs each side; how far round a lug's shoulder end trails its middle (rad)
LUG_PATH = [(-0.02, 1.090, 0.050), (0.10, 1.090, 0.060), (0.22, 1.088, 0.072), (0.33, 1.078, 0.084), (0.398, 1.030, 0.090),
            (0.430, 0.950, 0.088), (0.432, 0.880, 0.080)]            # (x, radius of its top, half width round the tyre)


def lathe(part, mat, col, c, side, prof, s, seg=40, smooth=False):
    """A profile [(outboard x, radius)] turned about the wheel's axle; it faces (dr, -dx) * s."""
    ns = []
    for (xa, ra), (xb, rb) in zip(prof, prof[1:]):
        ln = math.hypot(xb - xa, rb - ra)
        ns.append(((rb - ra) / ln * s, -(xb - xa) / ln * s))
    pos, nrm, cols, idx = part.prim(mat)
    for k, ((xa, ra), (xb, rb)) in enumerate(zip(prof, prof[1:])):
        na = nb = ns[k]
        if smooth:
            na = ns[k] if k == 0 else tuple((p + q) / 2 for p, q in zip(ns[k - 1], ns[k]))
            nb = ns[k] if k == len(ns) - 1 else tuple((p + q) / 2 for p, q in zip(ns[k], ns[k + 1]))
        base = len(pos)
        for i in range(seg):
            a = 2 * math.pi * i / seg
            for (x, r), n in (((xa, ra), na), ((xb, rb), nb)):
                pos.append(sub(add(c, (side * x, r * math.cos(a), r * math.sin(a))), part.origin))
                nrm.append(norm((side * n[0], n[1] * math.cos(a), n[1] * math.sin(a)))); cols.append(col)
        for i in range(seg):
            j = (i + 1) % seg
            a0, b0, a1, b1 = base + 2 * i, base + 2 * i + 1, base + 2 * j, base + 2 * j + 1
            tris = [t for t, r in (((a0, a1, b1), ra), ((a0, b1, b0), rb)) if r > 1e-6]
            for t in tris:
                g = cross(sub(pos[t[1]], pos[t[0]]), sub(pos[t[2]], pos[t[0]]))
                m = add(add(nrm[t[0]], nrm[t[1]]), nrm[t[2]])
                idx += list(t) if dot(g, m) > 0 else [t[0], t[2], t[1]]


def carcass_r(x):
    """The carcass's radius under a lug at x across the tread."""
    x = abs(x)
    for (xa, ra), (xb, rb) in zip(CARCASS[4:], CARCASS[5:]):
        if xb <= x <= xa:
            return ra + (rb - ra) * (x - xa) / (xb - xa)
    return CARCASS[4][1]


def wheel(name, side, z):
    c = (side * TRACK / 2, HUB_Y, z)
    w = Part(name, c)
    TY, P, S, D, RU = "rubber", "paint", "steel", "dark", "paint:rust"
    n = (float(side), 0.0, 0.0)
    lathe(w, TY, W, c, side, CARCASS + [(-x, r) for x, r in CARCASS[-2::-1]], 1, seg=44, smooth=True)
    at = lambda x, r, a: add(c, (x, r * math.cos(a), r * math.sin(a)))
    # the lugs: each half's staggered against the other's, the shoulders trailing the middle as the machine drives ahead
    for half in (1, -1):
        for i in range(LUGS):
            a0 = 2 * math.pi * (i + (0.5 if half < 0 else 0.0)) / LUGS
            rows = []
            for x, r, hw in LUG_PATH:
                a = a0 - LUG_SWEEP * max(0.0, min(1.0, x / 0.40)) ** 0.85
                low = min(r - 0.03, carcass_r(x) - 0.01) if x < 0.41 else r
                xl = x if x < 0.41 else x - 0.05
                rows.append([at(half * x, r, a - hw / 1.09), at(half * x, r, a + hw / 1.09),
                             at(half * xl, low, a - (hw + 0.014) / 1.09), at(half * xl, low, a + (hw + 0.014) / 1.09)])
            for p, q in zip(rows, rows[1:]):
                mid = mul(add(add(p[0], p[1]), add(q[0], q[1])), 0.25)
                core = mul(add(add(p[2], p[3]), add(q[2], q[3])), 0.25)
                out = sub(mid, core)
                quad_out(w, TY, W, p[0], p[1], q[1], q[0], out)
                quad_out(w, TY, W, p[0], q[0], q[2], p[2], sub(p[0], p[1]))
                quad_out(w, TY, W, p[1], q[1], q[3], p[3], sub(p[1], p[0]))
            for p, q in ((rows[0], rows[1]), (rows[-1], rows[-2])):
                quad_out(w, TY, W, p[0], p[1], p[3], p[2], sub(p[0], q[0]))
    # the sidewall outside: two raised rings, the name and the size
    for r in (0.615, 0.700):
        x = 0.395 if r < 0.65 else 0.414
        lathe(w, TY, W, c, side, [(x - 0.012, r - 0.012), (x + 0.008, r - 0.006), (x + 0.008, r + 0.006), (x, r + 0.012)], 1, seg=44)
    for text, mid in (("BIG DIG", 0.0), ("33.5-33", math.pi)):
        for k, ch in enumerate(text):
            a = mid - side * (k - (len(text) - 1) / 2) * 0.135
            u = (0.0, math.cos(a), math.sin(a))
            text_on(w, "paint:sidewall", ch, add(add(c, (side * 0.4225, 0, 0)), mul(u, 0.775)), n, u, 0.10, 0.30, 0.005)
    # the rim: a flange over the bead, the rusty lock ring, the lime dish down to the disc
    lathe(w, P, W, c, side, [(0.295, 0.535), (0.330, 0.552), (0.346, 0.540), (0.340, 0.508), (0.310, 0.500)], -1, seg=40)
    lathe(w, RU, W, c, side, [(0.310, 0.500), (0.318, 0.494), (0.318, 0.474), (0.300, 0.468)], -1, seg=40)
    lathe(w, P, W, c, side, [(0.300, 0.468), (0.270, 0.452), (0.150, 0.425), (0.120, 0.400), (0.120, 0.330)], -1, seg=40)
    # the final drive's hub: a flange with its studs, a stepped drum and a cap
    lathe(w, RU, W, c, side, [(0.120, 0.330), (0.120, 0.315), (0.215, 0.310)], -1, seg=36)
    lathe(w, P, W, c, side, [(0.215, 0.310), (0.225, 0.300), (0.225, 0.236), (0.300, 0.228), (0.322, 0.205), (0.328, 0.105),
                             (0.345, 0.098), (0.348, 0.0)], -1, seg=36)
    bolts(w, round_bolts(add(c, (side * 0.225, 0, 0)), n, 0.268, 24), n, 0.017, 0.034, RU, W)
    bolts(w, round_bolts(add(c, (side * 0.120, 0, 0)), n, 0.366, 16, 0.1), n, 0.020, 0.040, S, STEEL)
    bolts(w, round_bolts(add(c, (side * 0.326, 0, 0)), n, 0.160, 8), n, 0.012, 0.014, S, STEEL)
    bolts(w, round_bolts(add(c, (side * 0.347, 0, 0)), n, 0.055, 3, 0.5), n, 0.012, 0.012, D, DARK)
    # the valve stem, bent out from the dish
    a = 0.6
    hose(w, [at(side * 0.19, 0.440, a), at(side * 0.25, 0.415, a), at(side * 0.33, 0.420, a)], 0.009, S, STEEL, 3, 6, False)
    w.cyl(D, DARK, at(side * 0.325, 0.420, a), at(side * 0.355, 0.422, a), 0.014, seg=6)
    # the inside: the bead's flange and a plain dish to the axle
    lathe(w, P, W, c, -side, [(0.295, 0.535), (0.335, 0.548), (0.335, 0.500), (0.110, 0.450), (0.090, 0.200)], -1, seg=28)
    return w


def rig_toml():
    out = ["# Big Dig scraper rig (tools/build_scraper.py, v32): its own wheels at their hubs, each axle's right wheel first.", ""]
    for i, (name, _, _) in enumerate(WHEELS):
        out += ["[[road_wheel]]", 'part = "%s"' % name, "wheel = %d" % i, ""]
    return "\n".join(out)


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
        o0, o1 = sorted((sx * 1.64, sx * 1.715))
        tr.span(T, W, (o0, DECK_Y - 0.16, FRONT_Z), (o1, DECK_Y + 0.01, HZ1 + 0.01))            # deck edge flange
        o0, o1 = sorted((sx * 1.00, sx * 1.66))
        tr.span(P, W, (o0, 1.20, HZ1 - 0.06), (o1, DECK_Y - 0.08, HZ1 - 0.01))                  # v31: front panel beside the radiator
        o0, o1 = sorted((sx * 1.64, sx * 1.70))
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
    for x in (c["x0"] + 0.15, c["x1"] - 0.15):
        tr.cyl(D, DARK, (x, c["eave"] + 0.12, z1 + 0.05), (x, c["eave"] + 0.12, z1 + 0.17), 0.07, seg=12)  # work lamps
        tr.cyl(L, LAMP, (x, c["eave"] + 0.12, z1 + 0.17), (x, c["eave"] + 0.12, z1 + 0.18), 0.055, seg=12)
    # the climb up: a ladder on the front left corner to the deck ahead of the cab, a handrail along the deck's edge
    LZ = HZ1 + 0.06
    for x in (1.12, 1.48):
        tr.span(T, W, (x - 0.025, 0.45, LZ - 0.03), (x + 0.025, DECK_Y + 0.95, LZ + 0.03))       # ladder stile / rail post
    for y in (0.60, 0.95, 1.30, 1.65, 1.98):
        tr.span(S, STEEL, (1.12, y - 0.02, LZ - 0.026), (1.48, y + 0.02, LZ + 0.026))               # rungs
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
    for a in (66.0, -36.0):                                            # side stiffener ribs (v31: clear of the name)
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
                   0.18, 0.18, 0.46, 0.28, n=20)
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
    bw.span(P, W, (-RX, RY0, RZ0), (RX, 1.55, RZ1))                                             # v31: the hood's plinth
    bw.span(P, W, (-RX, 1.55, RZ0), (RX, 2.80, BAY[0]))                                         # its back section
    bw.span(P, W, (-RX, 1.55, BAY[1]), (RX, 2.80, RZ1))                                         # its front bulkhead
    round_top_box(bw, P, W, RX, 2.80, RY1 + 0.14, RZ0, RZ1, 0.18)                               # and its roof
    bw.span(P, W, (-0.86, 1.00, RZ0 - 0.10), (0.86, RY1 + 0.16, RZ0))                          # radiator shell
    bw.span(D, DARK, (-0.68, 1.12, RZ0 - 0.14), (0.68, RY1 + 0.04, RZ0 - 0.10))                # core, set in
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
        bw.span(S, STEEL, (1.675, y - 0.02, -7.09), (1.715, y + 0.02, -6.71))                       # rungs
    bw.span(T, W, (1.55, DECK_Y + 0.92, -8.80), (1.60, DECK_Y + 0.96, -7.10))                  # handrail
    bw.span(T, W, (1.55, DECK_Y + 0.92, -7.10), (1.72, DECK_Y + 0.96, -7.06))                  # handrail to the ladder
    bw.span(T, W, (1.55, DECK_Y, -8.80), (1.60, DECK_Y + 0.95, -8.75))                         # handrail post
    detail_tractor(tr)
    detail_goose(gn)
    detail_bowl(bw)
    detail_rear_engine(bw)
    detail_front(ap)
    return [tr, gn, bw, bd, ed, ap] + [wheel(*w) for w in WHEELS]   # roots, each drawn by its body or posed joint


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
rig = "{MESH}_rig.toml"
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
wear = [0.28, 0.15, 0.10]
rust = [0.36, 0.20, 0.13]
decal = [0.95, 0.75, 0.05]
engine = [0.24, 0.40, 0.34]
fan = [0.80, 0.78, 0.70]
sidewall = [0.30, 0.30, 0.30]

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
color = [0.075, 0.075, 0.080]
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
local FORWARD = vector.create(0, 0, 1)
local fans = { machine.part("fan_front"), machine.part("fan_rear") }
local fanAngle, fanRate = 0, 0
local lifts = { { barrel = machine.part("lift_barrel_l"), rod = machine.part("lift_rod_l") },
	{ barrel = machine.part("lift_barrel_r"), rod = machine.part("lift_rod_r") } }
for _, side in ipairs({ { "l", 1 }, { "r", -1 } }) do
	table.insert(rams, { barrel = machine.part("steer_barrel_" .. side[1]), rod = machine.part("steer_rod_" .. side[1]), sx = side[2] })
end

local function heading(x, z)
	return math.atan2(x, z)
end

function render(dt)
	-- v31: the two cooling fans, spun up while the engines run and coasting down after
	local fanWant = if machine.running() then 900 + machine.rpm() * 0.5 else 0
	fanRate += math.clamp(fanWant - fanRate, -300 * dt, 600 * dt)
	if fanRate > 0 then
		fanAngle = (fanAngle + dt * fanRate) %% 360
		for _, f in fans do f:spin(fanAngle, FORWARD) end
	end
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
    return """-- Big Dig scraper cab script (tools/build_scraper.py, v33): the tachometer follows the engine's revs, the oil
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
        wheel:spin(-wheel_shown, WHEEL_AXIS)         -- v33: the other way round (the owner saw it turn backward)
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
             MESH + "_cab.luau": cab_script(), MESH + "_rig.toml": rig_toml()}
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
    r = subprocess.run(["uv", "run", os.path.join(KIT, "tools", "mod_walk.py"), OUT, "--skip", "^(apron|detail_|fan_|wheel_)"], capture_output=True, text=True)
    print("mod_walk:", (r.stdout + r.stderr).strip()[-1200:])
    if r.returncode:
        sys.exit(1)


if __name__ == "__main__":
    main()
