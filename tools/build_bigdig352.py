"""Build the Big Dig 352 (plain and fuel) from the Big Dig 395 GP, reshaped to the Cat 352 spec sheet (2026-12-22).

The model is the Roughneck Modding Crew's CAT 395 as our 395 carries it, every part moved region by region into the
352's proportions, each scale taken from the two Cat spec sheets (395: CM20241111, 352: CM20241119):

  undercarriage  track length 6350 -> 5370 mm (0.846, also its height), the tracks moved in to the 2740 mm gauge,
                 900 mm shoes kept 900 mm
  upper          tail swing radius 4840 -> 3760 mm (0.777 behind the swing centre), front 0.88 (cab height 3670 ->
                 3230 mm), width 3490 -> 3020 mm (0.865), standing 0.846 lower with the undercarriage
  boom           8.4 m GP boom -> 6.9 m reach boom, from its foot (section 0.85)
  stick          GP3.7 (3.81 m pin to pin) -> R3.9TB 3.9 m, from its pin (section 0.85)
  coupler        the S70 coupler, the rocker and the H-link as they are (the coupler is a standard), carried with the
                 bucket pin, so the four-bar is the 395's own

What the rig poses between pins (cylinders, track shoes, wheels) is moved by its pin and scaled evenly, so nothing
skews. The buckets are the 395 GP bucket reshaped to the 352's HD 1650 mm and SD 1900 mm (Cat 528-4551, 581-3599),
with the 352's 1.89 m tip radius and the sheets' capacities and weights, in the game's bucket frame with [bucket].

Performance from the 352 sheet: 50.5 t (R3.9TB, 900 mm shoes, 9.8 t counterweight), 330 kW net at 1700 rpm,
8.3 rpm swing at 189 kN m, 4.5 km/h, 351 kN drawbar, ISO bucket 267 kN and stick 183 kN.

    python tools/build_bigdig352.py        (writes repo/mods/bigdig352 and repo/mods/bigdig352_fuel)
"""
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tomllib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_io          # noqa: E402
import bucket_frame     # noqa: E402

REPO = os.path.join(os.path.dirname(HERE), "repo", "mods")
KIT = os.path.join(os.path.dirname(HERE), "reference", "dirt_town_mods_zip_20261220", "tools")

# ---------------------------------------------------------------- the 395 GP's own geometry (item frame)
SLEW_Y = 1.324
FOOT = (0.0, 2.731, 0.240377)          # boom_joint
STICK_PIN = (0.0, 2.731, 8.624662)     # stick_joint
BUCKET_PIN = (0.0, 2.731, 12.439252)   # bucket_joint (the coupler's hinge)

# ---------------------------------------------------------------- the 352's
UC = 5370.0 / 6350.0                   # undercarriage: track length
GAUGE_352 = 2.74
SHOE_X_395 = 1.547                     # the 395 model's shoe centre line
UC_IN = 0.9                            # the frame's middle (|x| under this) squeezed, the tracks beyond moved in
UC_IN_K = (GAUGE_352 / 2 - (SHOE_X_395 - UC_IN)) / UC_IN
H_X, H_Y, H_ZF, H_ZR = 3020.0 / 3490.0, 3230.0 / 3670.0, 3230.0 / 3670.0, 3760.0 / 4840.0
SLEW_Y_352 = SLEW_Y * UC
BOOM_L, STICK_L = 6.9, 3.9
SEC = 0.85                             # boom and stick section
KB = BOOM_L / (STICK_PIN[2] - FOOT[2])
KS = STICK_L / (BUCKET_PIN[2] - STICK_PIN[2])


def uc_map(p):
    x, y, z = p
    ax = abs(x)
    if ax <= UC_IN:
        nx, sx = x * UC_IN_K, UC_IN_K
    else:
        nx, sx = math.copysign(UC_IN * UC_IN_K + ax - UC_IN, x), 1.0
    return (nx, y * UC, z * UC), (sx, UC, UC)


def house_map(p):
    x, y, z = p
    sz = H_ZF if z >= 0 else H_ZR
    return (x * H_X, SLEW_Y_352 + H_Y * (y - SLEW_Y), z * sz), (H_X, H_Y, sz)


FOOT_352 = house_map(FOOT)[0]
STICK_PIN_352 = (0.0, FOOT_352[1], FOOT_352[2] + BOOM_L)
BUCKET_PIN_352 = (0.0, FOOT_352[1], STICK_PIN_352[2] + STICK_L)
RIGID_D = tuple(b - a for a, b in zip(BUCKET_PIN, BUCKET_PIN_352))


def boom_map(p):
    x, y, z = p
    return (x * SEC, FOOT_352[1] + SEC * (y - FOOT[1]), FOOT_352[2] + KB * (z - FOOT[2])), (SEC, SEC, KB)


def stick_map(p):
    x, y, z = p
    return (x * SEC, STICK_PIN_352[1] + SEC * (y - STICK_PIN[1]), STICK_PIN_352[2] + KS * (z - STICK_PIN[2])), (SEC, SEC, KS)


def rigid_map(p):
    return tuple(a + d for a, d in zip(p, RIGID_D)), (1.0, 1.0, 1.0)


MAPS = {"uc": uc_map, "house": house_map, "boom": boom_map, "stick": stick_map, "rigid": rigid_map}
BODY_REGION = {"frame": "uc", "house": "house", "boom": "boom", "stick": "stick", "coupler": "rigid", "rocker": "rigid",
               "fuel_tank": "uc", "service_state": "uc", "wear_state": "uc"}

# ---------------------------------------------------------------- quaternions
def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def qinv(q):
    return (-q[0], -q[1], -q[2], q[3])


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def norm(v):
    n = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / n for c in v)


def f(v):
    return ("%.6f" % v).rstrip("0").rstrip(".") if abs(v) > 5e-7 else "0.0"


def vec(v):
    return "[%s]" % ", ".join(f(c) for c in v)


# ---------------------------------------------------------------- the model
RIGID_PARTS = {"coupler", "rocker", "bucket_link", "bucket_rod", "bucket_cyl_end", "link_base", "link_pin", "link_tail",
               "coupler_wedge", "bucket"}
CYLINDERS = {  # rig-posed parts: (base node, end node)
    "boom_barrel_l": ("boom_l_cyl_base", "boom_l_cyl_end"), "boom_rod_l": ("boom_l_cyl_base", "boom_l_cyl_end"),
    "boom_barrel_r": ("boom_r_cyl_base", "boom_r_cyl_end"), "boom_rod_r": ("boom_r_cyl_base", "boom_r_cyl_end"),
    "stick_barrel": ("stick_cyl_base", "stick_cyl_end"), "stick_rod": ("stick_cyl_base", "stick_cyl_end"),
    "bucket_barrel": ("bucket_cyl_base", "bucket_cyl_end"),
}


def part_region(parts, i):
    names = []
    j = i
    while j >= 0:
        names.append(parts[j][0])
        j = parts[j][1]
    if parts[i][0] in RIGID_PARTS or "coupler" in names or "rocker" in names:
        return "rigid"
    if "stick" in names:
        return "stick"
    if "boom" in names:
        return "boom"
    if "house" in names:
        return "house"
    return "uc"


def reshape_mesh(src, dst):
    m = mesh_io.read_mesh(src)
    parts = m["parts"]
    n = len(parts)
    Ow, Qw = [None] * n, [None] * n
    for i, (name, par, o, q) in enumerate(parts):      # parents come first
        if par < 0:
            Ow[i], Qw[i] = tuple(o), tuple(q)
        else:
            Ow[i] = add(Ow[par], qrot(Qw[par], o))
            Qw[i] = qmul(Qw[par], q)
    region = [part_region(parts, i) for i in range(n)]
    idx = {p[0]: i for i, p in enumerate(parts)}
    newO = [MAPS[region[i]](Ow[i])[0] for i in range(n)]

    # the cylinders' lengths, pin to pin, before and after
    klen = {}
    for c, (b, e) in CYLINDERS.items():
        d0 = math.dist(Ow[idx[b]], Ow[idx[e]])
        d1 = math.dist(newO[idx[b]], newO[idx[e]])
        klen[c] = d1 / d0
    local_scale = {}
    for i, (name, par, o, q) in enumerate(parts):
        if name.startswith(("cat_shoe_", "cat_wheel_")):
            local_scale[i] = (1.0, UC, UC)
        elif name in CYLINDERS:
            # the barrel stands at its true length; a rod is modelled to the game's stretch (its +z scaled by the
            # pins' distance less the barrel's length), so its length stays as modelled, 1.1 to overlap the barrel
            local_scale[i] = (SEC, SEC, klen[name] if "barrel" in name else 1.0)

    verts = []
    for k, pr in enumerate(m["prims"]):
        i = pr[0]
        b = bytearray(m["verts"][k])
        for off in range(0, len(b), 28):
            x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, off)
            if region[i] == "rigid":
                continue
            if i in local_scale:
                s = local_scale[i]
                p = (x * s[0], y * s[1], z * s[2])
                nn = norm((nx / s[0], ny / s[1], nz / s[2]))
            else:
                pw = add(Ow[i], qrot(Qw[i], (x, y, z)))
                pw2, s = MAPS[region[i]](pw)
                p = qrot(qinv(Qw[i]), sub(pw2, newO[i]))
                nw = qrot(Qw[i], (nx, ny, nz))
                nn = qrot(qinv(Qw[i]), norm((nw[0] / s[0], nw[1] / s[1], nw[2] / s[2])))
            struct.pack_into("<6f", b, off, *p, *nn)
        verts.append(bytes(b))
    new_parts = []
    for i, (name, par, o, q) in enumerate(parts):
        lo = list(newO[i]) if par < 0 else list(qrot(qinv(Qw[par]), sub(newO[i], newO[par])))
        new_parts.append([name, par, lo, list(q)])
    mesh_io.write_mesh(dst, dict(parts=new_parts, prims=m["prims"], verts=verts, idx=m["idx"]))
    return klen


# ---------------------------------------------------------------- the 352's own look (user's photos, 2026-12-22)
# house-local boxes (x0, x1, y0, y1, z0, z1) on the reshaped mesh, each checked painted red in a render first
GPS_AND_WHIP = [
    (0.30, 0.65, 1.99, 3.0, -3.12, -2.82),      # the GPS mast, left rear of the roof
    (-1.15, -0.79, 1.99, 3.0, -3.20, -2.82),    # the GPS mast, right rear
    (1.395, 1.445, 2.2, 3.6, 0.30, 0.57),       # the tall whip aerial on the cab's left front corner
]
MODEL_NO = (0.66, 0.86, -2.53, -2.09)           # the "395" on each counterweight side: y and z, |x| over 1.47
COUPLER_BLACK = (34, 34, 34)                    # the pin grabber, black as Cat's
# the 395's side walkways, slabs out to |x| 1.93 at house y 0.37-0.56 from the counterweight forward; the 352's
# sides are flush. Off: every house triangle under y 0.6 wholly past |x| 1.535 or centred past 1.6, behind the front
# end (the right one stops short of the step on the right front corner, which stays)
WALKWAY = (1.535, 1.60, 0.60, {1: 1.10, -1: 0.58})
WALKWAY_BOX_X = 1.53                            # and the house's collision boxes standing wholly out there


def text_rects(text, height):
    """text in the game's own font (repaint.py's) as ink rectangles (u0, u1, v0, v1), metres, centred, height tall"""
    from PIL import Image, ImageDraw, ImageFont
    import repaint
    font = ImageFont.truetype(repaint.BADGE_FONT, 240)
    img = Image.new("L", (900, 360), 0)
    ImageDraw.Draw(img).text((40, 20), text, font=font, fill=255)
    ink = np.asarray(img) >= 128
    ys, xs = np.nonzero(ink)
    ink = ink[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    h, w = ink.shape
    px = height / h
    return [((x0 - w / 2) * px, (x1 - w / 2) * px, (h / 2 - y1) * px, (h / 2 - y0) * px)
            for x0, x1, y0, y1 in repaint.bitmap_rects(ink)]


def style_352(path):
    """The 352's look from the user's photos: the GPS masts and the tall whip off, "352" where the 395's model
    number was (same plate, size and black, the game's font), and the coupler the black of Cat's pin grabber.
    The rest of its look (black right-side panel, black barrels, chrome rods, black undercarriage) is the 395's."""
    import repaint
    m = mesh_io.read_mesh(path)
    names = [p[0] for p in m["parts"]]
    house, coupler = names.index("house"), names.index("coupler")
    gone = 0
    plates = []                                         # (prim, side, x face, y mid, z mid, height, colour bytes)
    for k, (part, _, _) in enumerate(m["prims"]):
        V = np.frombuffer(m["verts"][k], dtype=np.uint8).reshape(-1, 28).copy()
        if part == coupler:
            for i in range(len(V)):
                if repaint.is_paint(tuple(int(c) for c in V[i, 24:27])):
                    V[i, 24:27] = COUPLER_BLACK
            m["verts"][k] = V.tobytes()
            continue
        if part != house or not m["idx"][k]:
            continue
        P = V[:, :12].copy().view(np.float32).reshape(-1, 3)
        T = np.asarray(m["idx"][k], dtype=np.int64).reshape(-1, 3)
        Q = P[T]
        cut = np.zeros(len(T), bool)
        for x0, x1, y0, y1, z0, z1 in GPS_AND_WHIP:
            cut |= ((Q[:, :, 0] >= x0) & (Q[:, :, 0] <= x1) & (Q[:, :, 1] >= y0) & (Q[:, :, 1] <= y1)
                    & (Q[:, :, 2] >= z0) & (Q[:, :, 2] <= z1)).all(1)
        x_out, x_mid, y_top, z_front = WALKWAY
        for side in (1, -1):
            sx = side * Q[:, :, 0]
            low = (Q[:, :, 1] < y_top).all(1) & (Q[:, :, 2] < z_front[side]).all(1)
            cut |= low & ((sx > x_out).all(1) | (sx.mean(1) > x_mid))
        y0, y1, z0, z1 = MODEL_NO
        col = V[T[:, 0], 24:27].astype(int)
        for side in (1, -1):
            num = ((side * Q[:, :, 0] > 1.47).all(1) & (Q[:, :, 1] >= y0).all(1) & (Q[:, :, 1] <= y1).all(1)
                   & (Q[:, :, 2] >= z0).all(1) & (Q[:, :, 2] <= z1).all(1) & (col.max(1) < 40))
            if num.sum() >= 30:
                q = Q[num].reshape(-1, 3)
                plates.append((k, side, float((side * q[:, 0]).max()), float((q[:, 1].min() + q[:, 1].max()) / 2),
                               float((q[:, 2].min() + q[:, 2].max()) / 2), float(q[:, 1].max() - q[:, 1].min()),
                               bytes(V[T[num][0, 0], 24:28])))
                cut |= num
        gone += int(cut.sum())
        m["idx"][k] = [int(i) for i in T[~cut].reshape(-1)]
    assert len(plates) == 2, "the 395's model number not found on both sides: %d" % len(plates)
    for k, side, xf, ym, zm, hgt, colour in plates:
        V = bytearray(m["verts"][k])
        base = len(V) // 28
        n = np.array([side, 0.0, 0.0])
        up = np.array([0.0, 1.0, 0.0])
        right = np.cross(up, n)                          # right x up = n: counter-clockwise seen from outside
        c = np.array([side * (xf + 0.001), ym, zm])
        new = []
        for u0, u1, v0, v1 in text_rects("352", hgt):
            corners = [c + right * u + up * v for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
            for p in corners:
                V += struct.pack("<6f", *p, *n) + colour
            b = base + len(new) // 6 * 4
            new += [b, b + 1, b + 2, b, b + 2, b + 3]
        m["verts"][k] = bytes(V)
        m["idx"][k] = m["idx"][k] + new
    mesh_io.write_mesh(path, m)
    print("  styled: %d triangles off (GPS masts, whip, side walkways, the 395's number), \"352\" on both sides, "
          "the coupler black" % gone)


# ---------------------------------------------------------------- hoses (user, 2026-12-22: "add all the hose connections")
# Each hose runs from a fitting already in the 395's model to its mate on the next part, as the user pointed them out in
# game (2026-12-22): the house bar's 7 black caps behind the boom foot to the boom root's fittings (made 90 degree
# elbows here, the outer two turned out so their hoses clear the boom), the 4 caps on the frame between the boom rams to
# the rams' elbows, and at the boom nose each steel line's cap on to the bucket ram's elbow (inner) or, wire wrapped,
# to the 90 degree elbow atop the stick's side tube (outer). Every hose comes straight out of both its fittings.
# They are drawn as rig cylinders (hose_cylinders below): the item file's [[hose]] rows and the rig file's skinned ones
# both drew nothing on the 352 in game (2026-12-22), though the game draws them on other machines.
HOSE_MID = {"boom": -10.0, "stick": 85.0}  # render_shop's pose (boom tipped by -joint): boom joint 10, stick 85
HOSE_COLOUR = (18, 18, 20)
FERRULE_COLOUR = (150, 150, 155)
STEEL = (170, 170, 175)
HOSE_SLACK = 1.06          # each hose this much longer than its fittings ever stand apart
MESH_LIMIT_KB = 16384     # the game refuses a mod whose .mesh is bigger (log, 2026-12-22)
HOSE_STUB = 0.05           # m of hose fixed straight out of each fitting
ROOT_X = (-0.358, -0.25, -0.117, 0.0, 0.117, 0.25, 0.358)     # the boom root's fittings (boom frame), right to left
CAP_X = (-0.385, -0.25, -0.125, 0.0, 0.125, 0.25, 0.385)      # the house bar's black caps behind them
ELBOW_TOP, ELBOW_PORT = (0.66, 0.385), (0.545, 0.29)          # boom-frame y, z of a root elbow's root and its port
ROOT_ROLL = {-0.358: -60.0, 0.358: 60.0}   # degrees the outer two elbows' ports are turned out from straight down
NOSE_OUT = [0, -0.565, 0.825]              # the boom nose's steel lines, on through their caps


def arm_pose(boom_joint, stick_joint):
    """render_shop's pose for the joints' angles: the boom hinge turns about -x, the stick's about +x"""
    return {"boom": -boom_joint, "stick": stick_joint}


def elbow_port(x):
    """where a boom root elbow's port is and which way it points (boom frame)"""
    th = math.radians(ROOT_ROLL.get(x, 0.0))
    p = np.array([math.sin(th), -math.cos(th), 0.0])
    return np.array([x, ELBOW_TOP[0], ELBOW_PORT[1]]) + p * (ELBOW_TOP[0] - ELBOW_PORT[0]), p


def elbow(x):
    """a boom root elbow's centre line: back out of the bar, then round 90 degrees to its port (boom frame)"""
    y0, z0 = ELBOW_TOP
    rb = z0 - ELBOW_PORT[1] - 0.02                      # bend radius
    port, p = elbow_port(x)
    s2 = np.array([x, y0, z0 - 0.02])
    c = s2 + rb * p
    back = np.array([0, 0, -1.0])
    pts = [np.array([x, y0, z0]), s2]
    pts += [c + rb * (-p * math.cos(a) + back * math.sin(a)) for a in np.linspace(0, math.pi / 2, 9)[1:]]
    return pts + [port]


def hose_rows():
    """name, part a, at, out, part b, at, out, radius, wire wrapped; each `out` the way the hose leaves its fitting"""
    rows = []
    for cx, bx in zip(CAP_X, ROOT_X):
        port, pd = elbow_port(bx)
        rows.append(("rear_%+.2f" % cx, "house", [cx, 1.63, -1.02], [0, 0, 1], "boom", list(port), list(pd), 0.022, False))
    for s, sd in ((1, "l"), (-1, "r")):
        bb = "boom_barrel_" + sd
        rows += [
            ("front_up_" + sd, "house", [s * 0.17, 0.776, 0.795], [0, 0, 1], bb, [s * -0.356, 0.056, 0.683], [0, 0, -1],
             0.028, False),
            ("front_lo_" + sd, "house", [s * 0.211, 0.652, 0.795], [0, 0, 1], bb, [s * -0.273, 0.056, 0.683], [0, 0, -1],
             0.028, False),
            ("nose_in_" + sd, "boom", [s * 0.336, 0.255, 6.93], NOSE_OUT, "bucket_barrel", [s * 0.281, -0.13, 0.345],
             [s * 0.067, -0.729, 0.682], 0.024, False),
            ("nose_out_" + sd, "boom", [s * 0.45, 0.255, 6.93], NOSE_OUT, "stick", [s * 0.295, 0.29, 1.215],
             [0, -0.985, -0.171], 0.024, True),
        ]
    return rows


def sweep(pts, r, colour, zdiv=1.0, sides=8):
    """vertex bytes and indices of a tube of radius r along the polyline pts, its rings across the line; z is divided
    by zdiv, for a shaft the rig stretches along z to the fittings' distance"""
    V, I = bytearray(), []
    col = bytes(colour) + b"\xff"
    pts = np.asarray(pts, float)
    prev = None
    for i, p in enumerate(pts):
        t = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        t /= np.linalg.norm(t)
        if prev is None:
            a = np.cross(t, [1.0, 0, 0]) if abs(t[0]) < 0.9 else np.cross(t, [0, 1.0, 0])
        else:
            a = prev - t * (prev @ t)
        a /= np.linalg.norm(a)
        prev = a
        b = np.cross(t, a)
        for k in range(sides + 1):
            ang = 2 * math.pi * k / sides
            nrm = a * math.cos(ang) + b * math.sin(ang)
            q = p + r * nrm
            V += struct.pack("<6f", q[0], q[1], q[2] / zdiv, *nrm) + col
    w = sides + 1
    for i in range(len(pts) - 1):
        for k in range(sides):
            p = i * w + k
            I += [p, p + 1, p + w, p + 1, p + w + 1, p + w]
    return bytes(V), I


def helix_on(pts, r, colour, pitch, zdiv, wire=0.004, per_turn=6):
    """a wire wound round the polyline pts at radius r, a hose's spring guard"""
    pts = np.asarray(pts, float)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    out, prev = [], None
    for u in np.linspace(0, s[-1], max(int(s[-1] / pitch * per_turn), per_turn)):
        i = min(np.searchsorted(s, u, side="right") - 1, len(pts) - 2)
        p = pts[i] + (pts[i + 1] - pts[i]) * (u - s[i]) / max(seg[i], 1e-9)
        t = (pts[i + 1] - pts[i]) / max(seg[i], 1e-9)
        a = (np.cross(t, [1.0, 0, 0]) if abs(t[0]) < 0.9 else np.cross(t, [0, 1.0, 0])) if prev is None else prev - t * (prev @ t)
        a /= np.linalg.norm(a)
        prev = a
        ang = 2 * math.pi * u / pitch
        out.append(p + r * (a * math.cos(ang) + np.cross(t, a) * math.sin(ang)))
    return sweep(out, wire, colour, zdiv, sides=3)


def bezier(p0, p1, p2, p3, n=24):
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3


def add_prim(m, part, vi):
    m["prims"].append([part, 10, None])
    m["verts"].append(vi[0])
    m["idx"].append(vi[1])


def root_elbows(m):
    """the boom root's flat L plates (the 395's) out, 90 degree elbows with a nut at either end in"""
    boom = [p[0] for p in m["parts"]].index("boom")
    cut = 0
    for k, ((pp, slot, area), v, ind) in enumerate(zip(m["prims"], m["verts"], m["idx"])):
        if pp != boom:
            continue
        a = np.frombuffer(v, dtype=np.uint8).reshape(-1, 28)
        pos = np.frombuffer(a[:, :12].tobytes(), dtype="<f4").reshape(-1, 3)
        col = a[:, 24:27].astype(int)
        T = np.array(ind).reshape(-1, 3)
        c, cc = pos[T].mean(1), col[T].mean(1)
        off = ((cc.min(1) > 140) & (cc.max(1) - cc.min(1) < 30) & (np.abs(c[:, 0]) < 0.43) &
               (c[:, 1] > 0.52) & (c[:, 1] < 0.71) & (c[:, 2] > 0.27) & (c[:, 2] < 0.43))
        if off.any():
            m["idx"][k] = T[~off].reshape(-1).tolist()
            cut += int(off.sum())
    assert cut == 847, cut          # the 7 fittings' triangles, and nothing else
    for x in ROOT_X:
        pts = elbow(x)
        add_prim(m, boom, sweep(pts, 0.017, STEEL))
        add_prim(m, boom, sweep([pts[0] + [0, 0, 0.005], pts[0] - [0, 0, 0.022]], 0.027, STEEL, sides=6))
        add_prim(m, boom, sweep([pts[-1] - elbow_port(x)[1] * 0.012, pts[-1]], 0.025, STEEL, sides=6))


def hose_cylinders(mesh_path, rig_text):
    """The hoses as the rig's [[cylinder]] rows, the way the 352's own rams are drawn: per hose an empty fitting on each
    part just off the ends of two short stubs fixed straight out of the real fittings, and the hose as the shaft, aimed
    back from the second and stretched to the fittings' distance. The shaft is modelled at the arm's middle pose as a
    curve leaving both stubs along them, as long as the widest the stubs ever stand apart times HOSE_SLACK."""
    import render_shop as rs
    m = mesh_io.read_mesh(mesh_path)
    root_elbows(m)
    mesh_io.write_mesh(mesh_path, m)
    parts = rs.load(mesh_path)[0]
    cyl = tomllib.loads(rig_text)["cylinder"]
    ix = {p["name"]: i for i, p in enumerate(parts)}

    def placed(pose):
        R, O = rs.placements(parts, pose)
        rs.aim_cylinders(parts, R, O, None, None, cyl)
        return R, O

    rows = []
    for name, a, at, ao, b, bt, bo, r, wrap in hose_rows():
        at, bt = np.array(at, float), np.array(bt, float)
        ao, bo = np.array(ao, float) / np.linalg.norm(ao), np.array(bo, float) / np.linalg.norm(bo)
        rows.append((name, a, at, ao, at + ao * HOSE_STUB, b, bt, bo, bt + bo * HOSE_STUB, r, wrap))
    far = [0.0] * len(rows)
    for bj in (-45, -20, 10, 40, 65):
        for sj in (40, 65, 85, 110, 130):
            R, O = placed(arm_pose(bj, sj))
            for k, (_, a, _at, _ao, ta, b, _bt, _bo, tb, *_r) in enumerate(rows):
                far[k] = max(far[k], float(np.linalg.norm(O[ix[a]] + R[ix[a]] @ ta - O[ix[b]] - R[ix[b]] @ tb)))
    Rm, Om = placed(HOSE_MID)
    out = ["", "# The 352's hoses (tools/build_bigdig352.py, hose_cylinders): each a cylinder from an empty fitting on "
           "one part", "# to one on the next, its shaft the hose, stretched between them as a ram's rod is; the stubs at "
           "either end", "# are fixed to their fittings, so a hose always comes straight out of one.", ""]
    total = 0.0
    for (name, a, at, ao, ta, b, bt, bo, tb, r, wrap), dmax in zip(rows, far):
        L = dmax * HOSE_SLACK
        total += L + 2 * HOSE_STUB
        pa, pb = Om[ix[a]] + Rm[ix[a]] @ ta, Om[ix[b]] + Rm[ix[b]] @ tb
        d = float(np.linalg.norm(pa - pb))
        z = (pa - pb) / d                                       # the shaft's +z, from the second fitting back
        pin = Rm[ix[a]] @ np.array([1.0, 0.0, 0.0])
        x = pin - z * (pin @ z)
        x /= np.linalg.norm(x)
        F = np.stack([x, np.cross(z, x), z])                    # world to the shaft's frame
        ub, ua = F @ (Rm[ix[b]] @ bo), F @ (Rm[ix[a]] @ ao)     # the way out of each stub, in that frame
        p0, p3 = np.zeros(3), np.array([0.0, 0.0, d])
        lo, hi = 0.0, 3.0                                       # handle length for the hose's length
        for _ in range(40):
            h = (lo + hi) / 2
            c = bezier(p0, p0 + ub * h, p3 + ua * h, p3)
            if np.linalg.norm(np.diff(c, axis=0), axis=1).sum() < L:
                lo = h
            else:
                hi = h
        tag = "hz_" + name.replace("+", "p").replace("-", "m").replace(".", "")
        ia, ib = ix[a], ix[b]
        base = len(m["parts"])
        m["parts"] += [[tag + "_a", ia, [float(v) for v in ta], [0.0, 0.0, 0.0, 1.0]],
                       [tag + "_b", ib, [float(v) for v in tb], [0.0, 0.0, 0.0, 1.0]],
                       [tag + "_f", ia, [float(v) for v in ta], [0.0, 0.0, 0.0, 1.0]],
                       [tag + "_h", ib, [float(v) for v in tb], [0.0, 0.0, 0.0, 1.0]]]
        for part, p, o in ((ia, at, ao), (ib, bt, bo)):        # the stubs and their ferrules, on the fittings' parts
            add_prim(m, part, sweep([p, p + o * HOSE_STUB], r, HOSE_COLOUR))
            add_prim(m, part, sweep([p, p + o * 0.035], r * 1.35, FERRULE_COLOUR, sides=6))
        add_prim(m, base + 3, sweep(c, r, HOSE_COLOUR, zdiv=d))
        if wrap:
            add_prim(m, base + 3, helix_on(c, r * 1.1, STEEL, 0.03, d))
            add_prim(m, ia, helix_on([at, ta], r * 1.1, STEEL, 0.03, 1.0))
            add_prim(m, ib, helix_on([bt, tb], r * 1.1, STEEL, 0.03, 1.0))
        add_prim(m, base + 2, sweep([np.zeros(3), np.array([0, 0, 0.001])], 0.001, HOSE_COLOUR, sides=3))  # barrel: unseen
        out += ["[[cylinder]]  # hose " + name, 'base = "%s_a"' % tag, 'end = "%s_b"' % tag, 'barrel = "%s_f"' % tag,
                'shaft = "%s_h"' % tag, "barrel_length_m = 0.0", "pin_axis = [1, 0, 0]", ""]
    mesh_io.write_mesh(mesh_path, m)
    print("  hoses: %d as rig cylinders, %.1f m together, boom root elbows 90 degree, %d parts in the model" % (
        len(rows), total, len(m["parts"])))
    return "\n".join(out)


# ---------------------------------------------------------------- the rig
def reshape_rig(text, klen):
    cyl_barrel = {"boom_barrel_l": "boom_barrel_l", "boom_barrel_r": "boom_barrel_r", "stick_barrel": "stick_barrel",
                  "bucket_barrel": "bucket_barrel"}
    out = []
    cur_barrel = None
    for ln in text.split("\n"):
        m = re.match(r"^points = \[(.*)\]$", ln)
        if m:
            pts = re.findall(r"\[([-0-9.e]+), ([-0-9.e]+)\]", m.group(1))
            ln = "points = [%s]" % ", ".join("[%s, %s]" % (f(float(a) * UC), f(float(b) * UC)) for a, b in pts)
        elif re.match(r"^length = ", ln):
            ln = "length = %s" % f(float(ln.split("=")[1]) * UC)
        elif re.match(r"^phase_m = ", ln):
            ln = "phase_m = %s" % f(float(ln.split("=")[1]) * UC)
        elif re.match(r"^radius_m = ", ln):
            ln = "radius_m = %s" % f(float(ln.split("=")[1]) * UC)
        elif re.match(r'^barrel = "', ln):
            cur_barrel = ln.split('"')[1]
        elif re.match(r"^barrel_length_m = ", ln) and cur_barrel in cyl_barrel:
            ln = "barrel_length_m = %s" % f(float(ln.split("=")[1]) * klen[cur_barrel])
        out.append(ln)
    return "\n".join(out)


# ---------------------------------------------------------------- the item file
def blocks(text):
    """[(header line or None, [lines])]"""
    res, cur = [], (None, [])
    for ln in text.split("\n"):
        if re.match(r"^\[", ln):
            res.append(cur)
            cur = (ln, [])
        else:
            cur[1].append(ln)
    res.append(cur)
    return res


def join(bl):
    out = []
    for h, lines in bl:
        if h is not None:
            out.append(h)
        out.extend(lines)
    return "\n".join(out)


def getkey(lines, k):
    for ln in lines:
        m = re.match(r"^%s = (.*?)(\s+#.*)?$" % re.escape(k), ln)
        if m:
            return m.group(1)
    return None


def setkey(lines, k, v, note=None):
    for j, ln in enumerate(lines):
        if re.match(r"^%s = " % re.escape(k), ln):
            lines[j] = "%s = %s" % (k, v) + ("   # %s" % note if note else "")
            return
    raise KeyError(k)


def parse_vec(s):
    return [float(c) for c in s.strip("[] ").split(",")]


def map_shapes(s, region):
    def one(m):
        box = parse_vec(m.group(1))
        at = parse_vec(m.group(2))
        at2, sc = MAPS[region](at)
        return "box = %s, at = %s" % (vec([abs(b * k) for b, k in zip(box, sc)]), vec(at2))
    return re.sub(r"box = (\[[^\]]+\]), at = (\[[^\]]+\])", one, s)


def drop_walkway_boxes(s):
    """the house's shape list without the boxes standing wholly past |x| WALKWAY_BOX_X, the walkways' own"""
    keep, dropped = [], 0
    for e in re.findall(r"\{[^{}]*\}", s):
        m = re.search(r"box = (\[[^\]]+\]), at = (\[[^\]]+\])", e)
        if m and "rot_deg" not in e:
            box, at = parse_vec(m.group(1)), parse_vec(m.group(2))
            if abs(at[0]) - box[0] >= WALKWAY_BOX_X - 0.005:
                dropped += 1
                continue
        keep.append(e)
    assert dropped == 2, "the walkways' two collision boxes not found: %d" % dropped
    return "[%s]" % ", ".join(keep)


# masses: the 395's split, brought to the 352's 50.5 t with its 3.30 m3 GDC (2464 kg, NA chart) off and the pin
# grabber coupler (1060 kg) on: 49.1 t on the tracks before a bucket
MASS_395 = {"frame": 48450.5, "house": 23500.0, "boom": 2550.0, "stick": 1650.0}
COUPLER_KG = 1060.0
SPAWN_DEG = {"boom_joint": 45.0, "stick_joint": 129.0}
ROCKER_KG = 60.0
TARGET = 50500.0 - 2464.0 + COUPLER_KG
KM = (TARGET - COUPLER_KG - ROCKER_KG) / sum(MASS_395.values())


def item_toml(text, fuel):
    bl = blocks(text)
    names_seen = {}
    for h, lines in bl:
        if h is None:
            continue
        name = (getkey(lines, "name") or "").strip('"')
        if h == "[[body]]":
            reg = BODY_REGION[name]
            o = getkey(lines, "origin")
            if o:
                setkey(lines, "origin", vec(MAPS[reg](parse_vec(o))[0]))
            sh = getkey(lines, "shape")
            if sh:
                setkey(lines, "shape", map_shapes(sh, reg))
                if name == "house":
                    setkey(lines, "shape", drop_walkway_boxes(getkey(lines, "shape")))
            com = getkey(lines, "center_of_mass")
            if com:
                setkey(lines, "center_of_mass", vec(MAPS[reg](parse_vec(com))[0]))
            if name in MASS_395:
                setkey(lines, "mass", f(round(MASS_395[name] * KM, 1)), "the 395's share of the 352's 49.1 t on the coupler")
            if name == "coupler":
                setkey(lines, "mass", f(COUPLER_KG), "the Cat pin grabber coupler (352 sheet)")
            if name == "frame":
                setkey(lines, "inertia", vec([round(v * KM * UC * UC, -3) for v in parse_vec(getkey(lines, "inertia"))]))
            if name in ("fuel_tank", "service_state", "wear_state"):
                pass
        elif h == "[[joint]]":
            at = parse_vec(getkey(lines, "at"))
            parent = getkey(lines, "parent").strip('"')
            reg = {"frame": "uc", "house": "house", "boom": "boom", "stick": "stick"}[parent]
            if name in ("stick_joint", "plane_stick"):
                reg = "boom"
            if name == "bucket_joint":
                reg = "stick"
            if name == "rocker_joint":
                reg = "rigid"
            if name == "slew_joint":
                reg = "house"
            setkey(lines, "at", vec(MAPS[reg](at)[0]))
            # the 395's spawn pose (boom 29.9, stick 119.9) holds the 352's shorter arm's coupler pin only 1.89 m up,
            # and a GD 2050 hangs 2 m under it (user: "the boom isn't high enough for the GD2050 bucket to spawn"):
            # boom 45 and stick 129 hold it 3.35 m up, the stick 6 degrees off plumb
            if name in SPAWN_DEG:
                setkey(lines, "start_deg", f(SPAWN_DEG[name]),
                       "spawns with the stick near plumb and the coupler pin 3.35 m up, a GD 2050 clear under it")
        elif h == "[[plane]]":
            at = parse_vec(getkey(lines, "at"))
            reg = "boom" if name == "plane_stick" else "stick"
            setkey(lines, "at", vec(MAPS[reg](at)[0]))
        elif h == "[[recovery]]":
            body = getkey(lines, "body").strip('"')
            setkey(lines, "at", vec(MAPS[BODY_REGION[body]](parse_vec(getkey(lines, "at")))[0]))
        elif h == "[[seat]]":
            setkey(lines, "eye", vec(house_map(parse_vec(getkey(lines, "eye")))[0]))
        elif h == "[[screen]]":
            setkey(lines, "from_needle", vec([v * k for v, k in zip(parse_vec(getkey(lines, "from_needle")), (H_X, H_Y, H_ZF))]))
            setkey(lines, "half", vec([v * k for v, k in zip(parse_vec(getkey(lines, "half")), (H_X, H_Y))]))
        elif h == "[[light_bar]]":
            setkey(lines, "at", vec([v * k for v, k in zip(parse_vec(getkey(lines, "at")), (H_X, H_Y, H_ZF))]))
            for k in ("height", "width", "step"):
                setkey(lines, k, f(float(getkey(lines, k)) * H_Y))
        elif h == "[[track_pair]]":
            setkey(lines, "x", f(GAUGE_352 / 2), "the 352's 2740 mm gauge")
            setkey(lines, "radius", f(0.36 * UC))
            setkey(lines, "axle_y", f(0.36 * UC + 0.01 * UC), "the shoes' bottoms on the ground")
            setkey(lines, "spacing", f(0.6 * UC))
        elif h == "[[ram]]":
            if name == "slew_ram":
                setkey(lines, "hung_reach", f(BUCKET_PIN_352[2] + 0.008), "the pinned tool and its load carried here")
                setkey(lines, "rate_deg", "49.8", "the Cat 352 sheet's 8.3 rpm swing")
                setkey(lines, "relief", "1045000", "the 395's, by swing torque 189 / 362 kN m")
                setkey(lines, "brake", "5220000")
            elif name == "boom_ram":
                setkey(lines, "hung_reach", f(BOOM_L), "the pinned tool and its load carried here")
                setkey(lines, "rate_deg", "20.0", "352: two 170 mm boom cylinders on both pumps (779 L/min)")
                setkey(lines, "force", "277000", "the 395's by boom bore (170/210)^2 and the shorter arm")
                setkey(lines, "lever", f(BOOM_L + STICK_L))
            elif name == "stick_ram":
                setkey(lines, "hung_reach", f(STICK_L), "the pinned tool and its load carried here")
                setkey(lines, "rate_deg", "34.0", "352: 190 mm stick cylinder")
                setkey(lines, "force", "183000", "Cat 352 ISO stick digging force, R3.9TB")
                setkey(lines, "lever", f(STICK_L + 1.89), "the stick plus the 352's 1.89 m tip radius")
            elif name == "bucket_ram":
                setkey(lines, "rate_deg", "48.0", "352: 160 mm TB bucket cylinder")
                setkey(lines, "force", "267000", "Cat 352 ISO bucket digging force")
                setkey(lines, "lever", "1.89", "the 352's bucket tip radius")
        elif h == "[[engine]]":
            setkey(lines, "rated_rpm", "1700", "Cat 352: C13B, 330 kW net at 1700 rpm")
            setkey(lines, "power", "384000", "the 395's 470 kW by net power 330 / 404 kW")
            gov = getkey(lines, "governor")
            setkey(lines, "governor", gov.replace("range_rpm = [1500, 1500]", "range_rpm = [1400, 1400]"))
        elif h == "[[pump]]":
            setkey(lines, "power", "261000", "the 395's 320 kW by net power 330 / 404 kW; 2 x 389 L/min at 35 MPa")
        elif h == "[[hydrostatic_drive]]":
            setkey(lines, "top_speed", f(3.675 * 4.5 / 4.6), "the 395's, by travel speed 4.5 / 4.6 km/h")
            # rimpull is both belts' push at a stall; the game's machines carry well over their makers' drawbar
            # pull (its excavator 4x its weight), our 395 1.37x (1230 kN on 91.8 t). The 352 the same 1.37x of its
            # 49.1 t and a 3.08 t bucket, so it drives and pivots as the 395 does (user, 2026-12-22); Cat: 351 kN
            setkey(lines, "rimpull", "700000", "the 395's 1.37 x weight (Cat drawbar pull 351 kN)")
        elif h == "[tune]" and fuel:
            for k, v in (("tank_l", 715), ("idle_lph", 10), ("full_lph", 78)):
                for j, ln in enumerate(lines):
                    if ln.startswith(k + " = "):
                        lines[j] = re.sub(r"value = [0-9.]+", "value = %d" % v, ln)
    text = join(bl)
    text = re.sub(r'^name = "Big Dig 395 CAT - GP Bucket( \(fuel\))?"', lambda m: 'name = "Big Dig 352 CAT%s"' % (m.group(1) or ""), text, count=1, flags=re.M)
    text = text.replace('walk = "bigdig395.walk.toml"', 'walk = "bigdig352.walk.toml"')
    text = text.replace('file = "bigdig395.mesh"', 'file = "bigdig352.mesh"')
    text = text.replace('rig = "bigdig395_rig.toml"', 'rig = "bigdig352_rig.toml"')
    text = re.sub(r'"bigdig395_(step|cab|render)\.luau"', r'"bigdig352_\1.luau"', text)
    return text


def step_script(text):
    dz = STICK_L - (BUCKET_PIN[2] - STICK_PIN[2])

    def shift(m):
        return "%s%s" % (m.group(1), f(float(m.group(2)) + dz))
    text = re.sub(r"^(local [SJBK]Z,[SJBK]Y = )([-0-9.]+)", shift, text, flags=re.M)
    text = text.replace("-- CAT 395 four-bar linkage", "-- CAT 395 four-bar linkage (on the 352: the 395's, carried to the 3.9 m stick)")
    return float_centre_hold(text)


def float_centre_hold(text):
    """The float hold with the lever centred, on a 395-style step script; a script that has it already is returned
    as it is (2026-12-22: the 395 and 395 fuel carry it too, user: "The 395 has the same boom drift")."""
    if "fpCHold" in text:
        return text
    # float, lever centred (2026-12-22, user: with float on, the boom drifted down under a full bucket): the 395's
    # gave until the boom fell 0.5 deg/s, held a tick and gave again, a steady sink. A first fix by cut_force still
    # sank (the log). Now by the boom's own load: held from the lever's centring, it notes what the arm hangs at
    # after a quarter second and gives (floats) once that falls under FP_GROUND of it, the ground taking the arm or
    # curling into the ground pushing it up (the 395's v43 case); floating, it holds again and takes a new note the
    # moment the boom starts to fall. User, same day: "it looks good".
    a = ("        if fpHold and fpHold:engaged() then\n            -- the grade servo has the boom\n"
         "        elseif machine.joint_speed(FP_BOOM_JOINT) < -0.5 then\n            fpBoom:ask(0, 1)\n"
         "        else\n            fpBoom:float()\n        end\n    else\n        fpMeter = false\n        fpAir = nil\n    end\n")
    assert text.count(a) == 1
    text = text.replace(a, '''        if fpHold and fpHold:engaged() then
            -- the grade servo has the boom
            fpCHold, fpCT, fpCRef = true, 0, nil
        else
            local load = machine.joint_load(FP_BOOM_JOINT)
            if fpCHold then
                fpCT += dt
                if fpCRef == nil and fpCT > 0.25 then fpCRef = load end       -- what the arm hangs at, held
                if fpCRef ~= nil and (fpCRef < 0.03 or load < FP_GROUND * fpCRef) then
                    fpCHold = false                               -- the ground carries the arm: give
                end
            elseif machine.joint_speed(FP_BOOM_JOINT) < -0.5 then
                fpCHold, fpCT, fpCRef = true, 0, nil              -- falling: it hangs in the air, hold it
            end
            if fpCHold then fpBoom:ask(0, 1) else fpBoom:float() end
        end
    else
        fpMeter = false
        fpAir = nil
        fpCHold, fpCT, fpCRef = true, 0, nil                      -- centred next, it starts held
    end
''')
    a = "local fpMeterT = 0.0\n"
    text = text.replace(a, a + "local fpCHold, fpCT, fpCRef: number? = true, 0.0, nil   -- float, lever centred: held, its time, its load\n")
    return text


# ---------------------------------------------------------------- buckets
BUCKETS = [  # (id suffix, shop name with Cat's rated heaped capacity, width m, ISO capacity m3, kg, Cat part, tip radius
             # from the upper S pin)
    ("hd_bucket", "352 HD bucket 1650 mm 2.4 m3 / 3.2 yd3", 1.65, 3.15 * 0.764555, 2209, "528-4551", 1.89),
    ("sd_bucket", "352 SD bucket 1900 mm 3.1 m3 / 4.1 yd3", 1.90, 4.05 * 0.764555, 2745, "581-3599", 1.89),
    # the GD sheets' weights (3679, 3814 kg) are for a larger machine's buckets: these are the 352's own 3.30 m3 GDC
    # (2464 kg, NA chart) by plate area, capacity to the 2/3
    ("gd1750_bucket", "352 GD bucket 1750 mm 3.9 m3 / 5.1 yd3", 1.75, 5.14 * 0.764555, 2770, "519-5290", 1.95),
    ("gd2050_bucket", "352 GD bucket 2050 mm 4.6 m3 / 6.0 yd3", 2.05, 6.02 * 0.764555, 3080, "581-3643", 1.95),
]


BUCKET_HEAP = 0.6   # 2026-12-23: the load heaped higher over the rim (user), was 0.25


def bucket_volume(shapes):
    t = bucket_frame.bucket_table(shapes)[0]
    b = tomllib.loads(t)["bucket"]
    return 2 * b["load_half_width"] * (b["lip_z"] - b["back_z"]) * b["wall_height"]


def section(prims, xs):
    """The mesh cut across at each x in xs: the cut's points (y, z). prims: [(points n x 3, triangle indices)]."""
    out = []
    for V, idx in prims:
        T = V[np.asarray(idx, dtype=np.int64).reshape(-1, 3)]
        for X in xs:
            s = T[:, :, 0] - X
            cross = ~((s > 0).all(1) | (s < 0).all(1))
            for t, d in zip(T[cross], s[cross]):
                for i, j in ((0, 1), (1, 2), (2, 0)):
                    if (d[i] > 0) != (d[j] > 0):
                        q = t[i] + d[i] / (d[i] - d[j]) * (t[j] - t[i])
                        out.append((q[1], q[2]))
    return np.array(out)


def fit_plates(shapes, prims, n_bins=18, per_box=6, thick=0.04):
    """The floor laid on the drawn floor (2026-12-22, user: the material showed outside the buckets, the bottom
    drawn inside the physical one). The shapes carry the loose material (grains = true), and the 395 GP's three
    straight floor boxes lie 0.05 to 0.1 m under its curved drawn floor, a thin shell, so a load rested under the
    floor drawn and showed through it. They are replaced by boxes laid along the drawn floor's inside from the heel
    to the lip plate, cut across the bucket's middle, each 0.04 m thick behind its inside face: the bucket stands on
    its drawn bottom and the load lies on its drawn floor. The lip plate (the edge and the grade hold's reference),
    the heel, the back plate, the guard and the side plates stay as they were."""
    bowl = [sh for sh in shapes if abs(sh["at"][0]) <= 0.3]
    bottom = min(bowl, key=lambda sh: sh["at"][1])
    lip = max(bowl, key=lambda sh: sh["at"][2])
    top = max(sh["at"][1] for sh in bowl)

    def is_floor(sh):
        x0, y0, z0 = sh["at"]
        c = math.cos(math.radians(sh.get("rot_deg", [0.0])[0]))
        return (abs(x0) <= 0.3 and sh is not lip and z0 >= bottom["at"][2] - 0.05 and abs(c) < 0.9
                and y0 <= bottom["at"][1] + 0.6 * (top - bottom["at"][1]))
    floor = [sh for sh in shapes if is_floor(sh)]
    ends = []
    for sh in floor:
        hx, hy, hz = sh["box"]
        x0, y0, z0 = sh["at"]
        r = math.radians(sh.get("rot_deg", [0.0])[0])
        c, sn = math.cos(r), math.sin(r)
        ends += [(y0 + ly * c - hz * sn, z0 + ly * sn + hz * c) for ly in (-hy, hy)]
    A = min(ends, key=lambda q: q[1])                         # the floor's back end, at the heel
    B = max(ends, key=lambda q: q[1])                         # its front end, at the lip plate
    C = (B[0] - 0.2, A[1] + 0.45 * (B[1] - A[1]))             # a point in the bowl the floor is seen round from
    ang = lambda q: math.atan2(q[0] - C[0], q[1] - C[1])
    ta, tb = ang(A), ang(B)
    hx = bottom["box"][0]
    cut = section(prims, [-0.25 * hx, -0.1 * hx, 0.1 * hx, 0.25 * hx])
    ca = np.arctan2(cut[:, 0] - C[0], cut[:, 1] - C[1])
    cr = np.hypot(cut[:, 0] - C[0], cut[:, 1] - C[1])
    ra, rb = math.dist(A, C), math.dist(B, C)
    skin = []
    for k in range(n_bins + 1):
        t = ta + (tb - ta) * k / n_bins
        guess = ra + (rb - ra) * k / n_bins
        sel = (abs(ca - t) < abs(tb - ta) / n_bins * 0.75) & (abs(cr - guess) < 0.3)
        rad = float(cr[sel].min()) if sel.any() else None     # the shell's inside: its nearer line
        skin.append([t, rad])
    known = [(t, r) for t, r in skin if r is not None]
    for q in skin:
        if q[1] is None:
            q[1] = float(np.interp(q[0], *zip(*sorted(known))))
    pts = [(C[0] + r * math.sin(t), C[1] + r * math.cos(t)) for t, r in skin]
    extra = {k: v for k, v in bottom.items() if k not in ("box", "at", "rot_deg")}

    def lay(pts):
        """Boxes on the chain pts, each with how far the drawn inside stands over its inside face."""
        laid, dev, nrms = [], [], []
        for k in range(0, n_bins, per_box):
            p1, p2 = pts[k], pts[min(k + per_box, n_bins)]
            L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            r = math.atan2(p2[1] - p1[1], p2[0] - p1[0])       # the box's own y along the floor
            nrm = (-math.sin(r), math.cos(r))                  # its own z, which must face into the bowl
            mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
            if nrm[0] * (C[0] - mid[0]) + nrm[1] * (C[1] - mid[1]) < 0:
                r += math.pi
                nrm = (-nrm[0], -nrm[1])
            h = thick / 2
            at = [0.0, mid[0] - nrm[0] * h, mid[1] - nrm[1] * h]
            deg = (math.degrees(r) + 540) % 360 - 180
            laid.append(dict(extra, box=[hx, L / 2 + 0.03, h], at=at, rot_deg=[deg, 0.0, 0.0]))
            dy, dz = cut[:, 0] - mid[0], cut[:, 1] - mid[1]
            along = dy * math.cos(r) + dz * math.sin(r)
            acr = dy * nrm[0] + dz * nrm[1]
            band = acr[(abs(along) < L / 2) & (abs(acr) < 0.15)]
            dev.append(float(band.max()) if len(band) else 0.0)
            nrms.append(nrm)
        return laid, dev, nrms
    # the skin found round C can take a double plate's outer sheet: each point moved by its boxes' misses, twice
    for _ in range(2):
        laid, dev, nrms = lay(pts)
        moved = []
        for k, q in enumerate(pts):
            near = [j for j in (k // per_box - (1 if k % per_box == 0 else 0), k // per_box) if 0 <= j < len(dev)]
            dv = sum(dev[j] for j in near) / len(near)
            ny = sum(nrms[j][0] for j in near) / len(near)
            nz = sum(nrms[j][1] for j in near) / len(near)
            moved.append((q[0] + ny * dv, q[1] + nz * dv))
        pts = moved
    laid, dev, _ = lay(pts)
    print("    floor: %d plates replaced by %d laid on the drawn floor; the drawn inside over each box's face, m: %s" % (
        len(floor), len(laid), " ".join("%+.3f" % v for v in dev)))
    out, done = [], False
    for sh in shapes:
        if is_floor(sh):
            if not done:
                out += laid
                done = True
            continue
        out.append(sh)
    return out


def scale_bucket_shapes(shapes, P, s):
    out = []
    for sh in shapes:
        x, y, z = sh["at"]
        r = sh.get("rot_deg", [0.0, 0.0, 0.0])[0]
        hx, hy, hz = sh["box"]
        # a box turned about x: its y/z half extents scaled by the scale along its own axes
        c, sn = math.cos(math.radians(r)), math.sin(math.radians(r))
        ky = math.hypot(s[1] * c, s[2] * sn)
        kz = math.hypot(s[1] * sn, s[2] * c)
        r2 = math.degrees(math.atan2(s[2] * sn, s[1] * c))       # the box's own y axis after the stretch
        out.append(dict(sh, at=[x * s[0], P[1] + s[1] * (y - P[1]), P[2] + s[2] * (z - P[2])],
                        box=[hx * s[0], hy * ky, hz * kz], rot_deg=[r2, 0.0, 0.0]))
    return out


def shape_text(sh):
    extra = "".join(", %s = %s" % (k, ("true" if v is True else "false" if v is False else
                                     '[%s]' % ", ".join('"%s"' % e for e in v) if isinstance(v, list) else v))
                    for k, v in sh.items() if k not in ("box", "at", "rot_deg"))
    return "  { box = %s, at = %s, rot_deg = %s%s }," % (vec(sh["box"]), vec(sh["at"]), vec(sh["rot_deg"]), extra)


def build_bucket(src_toml, src_mesh, out_dir, bid, shop, width, cap, kg, part, tip_r):
    d = tomllib.load(open(src_toml, "rb"))
    body = d["body"][0]
    shapes = body["shape"]
    pins = d["s_pins"]["pins"]
    P = (0.0, (pins[0][1] + pins[1][1]) / 2, (pins[0][2] + pins[1][2]) / 2)
    w0 = body["cut"]["face"]["width"]
    sx = width / w0
    # z from the tip radius, y from the capacity (the load box below the heap, 0.85 of the ISO heaped figure)
    tip = bucket_frame.bucket_table(shapes)
    ty, tz = tip[1], tip[2]
    H = pins[0]           # the upper S pin: the 395 GP's 2.36 m from it to the lip is a Cat tip radius
    lo, hi = 0.5, 1.5
    for _ in range(60):
        sz = (lo + hi) / 2
        r = math.hypot(ty - H[1], P[2] + sz * (tz - P[2]) - H[2])
        lo, hi = (sz, hi) if r < tip_r else (lo, sz)
    lo, hi = 0.3, 1.5
    for _ in range(60):
        sy = (lo + hi) / 2
        v = bucket_volume(scale_bucket_shapes(shapes, P, (sx, sy, sz)))
        lo, hi = (sy, hi) if v < 0.85 * cap else (lo, sy)
    s = (sx, sy, sz)
    new = scale_bucket_shapes(shapes, P, s)

    def mp(p):
        return (p[0] * s[0], P[1] + s[1] * (p[1] - P[1]), P[2] + s[2] * (p[2] - P[2]))

    def mp_mesh(p):
        # the ears and pin bosses stay on the S pins the coupler takes, the stretch eased in from 0.25 to 0.6 m off them
        dmin = min(math.hypot(p[1] - q[1], p[2] - q[2]) for q in pins)
        t = min(max((dmin - 0.25) / 0.35, 0.0), 1.0)
        w = t * t * (3 - 2 * t)
        q = mp(p)
        return tuple(a + w * (b - a) for a, b in zip(p, q)), w
    face = body["cut"]["face"]
    rec = d["recovery"][0]
    stem = "bd352_" + bid
    # the model: turned into the body frame by its rot_deg, then the same stretch
    rot = d["model"].get("rot_deg", [0.0, 0.0, 0.0])[0]
    qm = (math.sin(math.radians(rot) / 2), 0.0, 0.0, math.cos(math.radians(rot) / 2))
    m = mesh_io.read_mesh(src_mesh)
    assert all(p[2] == [0.0, 0.0, 0.0] and p[3] == [0.0, 0.0, 0.0, 1.0] for p in m["parts"])
    verts, prims = [], []
    for b0, ix in zip(m["verts"], m["idx"]):
        b = bytearray(b0)
        for off in range(0, len(b), 28):
            x, y, z, nx, ny, nz = struct.unpack_from("<6f", b, off)
            p, w = mp_mesh(qrot(qm, (x, y, z)))
            n = qrot(qm, (nx, ny, nz))
            k = [1 + w * (sc - 1) for sc in s]
            n = norm((n[0] / k[0], n[1] / k[1], n[2] / k[2]))
            struct.pack_into("<6f", b, off, *p, *n)
        verts.append(bytes(b))
        prims.append((np.frombuffer(bytes(b), dtype=np.float32).reshape(-1, 7)[:, :3].astype(float), ix))
    mesh_io.write_mesh(os.path.join(out_dir, stem + ".mesh"), dict(m, verts=verts))
    new = fit_plates(new, prims)
    # the game hides the drawn load behind at most 28 of a container's grains plates (the log's "grain clip: N plates
    # for 28 slots, the last ones clamp no drawn grain"; the 8-box floor made 33): the 395 GP's 28, its three floor
    # boxes swapped for three laid on the drawn floor
    n_grains = sum(1 for sh in new if sh.get("grains"))
    assert n_grains <= 28, "%s: %d grains plates, the game clips the drawn load with 28" % (stem, n_grains)
    table, tip_y, tip_z, _, _ = bucket_frame.bucket_table(new, heap=BUCKET_HEAP)
    text = '''name = "%s"

# The Big Dig 352's %s (Cat %s, North America, pin grabber coupler): %.2f m wide, %.2f m3, %d kg.
# The 395 GP bucket's shell reshaped by tools/build_bigdig352.py: %.3f across, %.3f up, %.3f forward about the S pins'
# middle, for the 352's 1.89 m tip radius and the sheet's capacity, in the game's bucket frame (+z toward the lip).
[[body]]
name = "bucket"
part = "tool"
mass = %d
shape = [
%s
]
cut = { sharpness = %s, face = { width = %s, height = %s, thickness = %s, at = %s } }
%s
[s_pins]
pins = [%s]

[[recovery]]
body = "bucket"
side = "rear"
at = %s
through = [-1.0, 0.0, 0.0]
face = %s
drawn = false
name = "hook"

[model]
file = "%s.mesh"
coarse = "%s.coarse"
axes = ["left", "up", "forward"]
''' % (shop, shop.split("352 ")[1], part, width, cap, kg, s[0], s[1], s[2], kg, "\n".join(shape_text(x) for x in new),
       f(body["cut"]["sharpness"]), f(width), f(face["height"] * s[1]), f(face["thickness"]), vec(mp(face["at"])), table,
       ", ".join(vec(p) for p in pins), vec(mp(rec["at"])), vec(norm((rec["face"][0] / s[0], rec["face"][1] / s[1], rec["face"][2] / s[2]))),
       stem, stem)
    open(os.path.join(out_dir, stem + ".toml"), "w", encoding="utf-8", newline="\n").write(text)
    print("  %s: scale %.3f %.3f %.3f, tip y %.3f z %.3f (radius %.2f from the upper pin), load box %.2f m3" % (
        stem, s[0], s[1], s[2], tip_y, tip_z, math.hypot(tip_y - H[1], tip_z - H[2]), bucket_volume(new)))
    return stem


# ---------------------------------------------------------------- the mod
def snapshot(folder):
    """Each built file's bytes, but mod.toml and the far copy and walk files the kit's tools remake from the rest."""
    if not os.path.isdir(folder):
        return {}
    return {f: open(os.path.join(folder, f), "rb").read() for f in sorted(os.listdir(folder))
            if f != "mod.toml" and not f.endswith((".coarse", ".walk.toml"))}


def build(fuel):
    src = os.path.join(REPO, "bigdig395_fuel" if fuel else "bigdig395")
    mod = "bigdig352_fuel" if fuel else "bigdig352"
    out = os.path.join(REPO, mod)
    os.makedirs(out, exist_ok=True)
    print(mod)
    before = snapshot(out)
    for fn in os.listdir(src):
        if fn.endswith(".wav"):
            shutil.copyfile(os.path.join(src, fn), os.path.join(out, fn))
    klen = reshape_mesh(os.path.join(src, "bigdig395.mesh"), os.path.join(out, "bigdig352.mesh"))
    style_352(os.path.join(out, "bigdig352.mesh"))
    rig = reshape_rig(open(os.path.join(src, "bigdig395_rig.toml"), encoding="utf-8").read(), klen)
    rig = rig.rstrip("\n") + "\n" + hose_cylinders(os.path.join(out, "bigdig352.mesh"), rig)
    open(os.path.join(out, "bigdig352_rig.toml"), "w", encoding="utf-8", newline="\n").write(rig)
    kb = os.path.getsize(os.path.join(out, "bigdig352.mesh")) / 1024
    assert kb <= MESH_LIMIT_KB, "bigdig352.mesh is %.0f KB, over the game's %d KB" % (kb, MESH_LIMIT_KB)
    print("  mesh %.0f KB of the game's %d KB" % (kb, MESH_LIMIT_KB))
    item = open(os.path.join(src, "bigdig395.toml"), encoding="utf-8").read()
    open(os.path.join(out, "bigdig352.toml"), "w", encoding="utf-8", newline="\n").write(item_toml(item, fuel))
    for sc in ("step", "cab", "render"):
        t = open(os.path.join(src, "bigdig395_%s.luau" % sc), encoding="utf-8").read()
        if sc == "step":
            t = step_script(t)
        open(os.path.join(out, "bigdig352_%s.luau" % sc), "w", encoding="utf-8", newline="").write(t)
    # the 395 GP bucket's plates as they were before fit_395_buckets.py laid its floor (each 352 bucket is fitted
    # from those, scaled), its model the 395's own (colours and all)
    stems = [build_bucket(os.path.join(HERE, "bd395_gp_bucket_unfitted.toml"), os.path.join(src, "bd395_gp_bucket.mesh"), out, *b)
             for b in BUCKETS]
    sfx = "_fuel" if fuel else ""
    items = ['[[item]]\nid = "bigdig352%s"\nfile = "bigdig352.toml"\n' % sfx]
    for (bid, *_), stem in zip(BUCKETS, stems):
        items.append('[[item]]\nid = "bigdig352_%s%s"\nfile = "%s.toml"\n' % (bid, sfx, stem))
    ver = 1
    old = os.path.join(out, "mod.toml")
    if os.path.exists(old):
        mv = re.search(r"^version = (\d+)", open(old, encoding="utf-8").read(), re.M)
        ver = int(mv.group(1)) if mv else 1
        if snapshot(out) != before:
            ver += 1            # something in the mod changed: a new version, or Workshop refuses the update
    print("  version", ver)
    open(old, "w", encoding="utf-8", newline="\n").write('''format = 2
id = "%s"
name = "Big Dig 352%s"
author = "Big Dig; inspired by Roughneck Modding Crew's CAT 395"
version = %d

%s''' % (mod, " with fuel" if fuel else "", ver, "\n".join(items)))
    # the far copy and the walk surface, by the kit's own tools
    for tool, args in (("mod_coarse.py", []), ("mod_walk.py", ["--skip", "^cab_", "--drawn", "boom", "stick", "coupler"])):
        r = subprocess.run(["uv", "run", os.path.join(KIT, tool), out] + args, capture_output=True, text=True)
        print("  %s: %s" % (tool, (r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else r.returncode))
        if r.returncode:
            print(r.stdout + r.stderr)
            raise SystemExit(1)


if __name__ == "__main__":
    print("boom foot %s, stick pin %s, bucket pin %s, coupler moved by %s, masses x%.3f" % (
        vec(FOOT_352), vec(STICK_PIN_352), vec(BUCKET_PIN_352), vec(RIGID_D), KM))
    build(False)
    build(True)
