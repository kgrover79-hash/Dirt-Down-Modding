r"""Repaint a Dirt Town .mesh (DIGM v2): CAT yellow -> pumpkin orange, CAT badges and lettering
painted out, and a round "Powered by AI" badge (black text in the game's Roboto Bold inside a black
circle, no fill) laid just off the surface where each big badge was.

    python tools\repaint.py in.mesh out.mesh

Used by build_bigdig395.py. Needs numpy. The walk file's mesh_hash must be refreshed afterwards
(dt_walk.py rehash), the build script does that.
"""
import colorsys
import math
import os
import struct
import sys

import numpy as np

HEAD = struct.Struct("<4sIIIII")
PART = struct.Struct("<32si7f")
RANGE = struct.Struct("<5I")
VERT = np.dtype([("p", "<f4", 3), ("n", "<f4", 3), ("c", "u1", 4)])

# ----------------------------------------------------------------------------------------- colours
PUMPKIN_HUE = 24.6 / 360          # #FF7518
PUMPKIN_SAT = 0.906
CLAUDE_CORAL = (0xD9, 0x77, 0x57)  # the Claude spark
CLAUDE_CREAM = (0xF0, 0xEE, 0xE6)  # its background


def is_paint(rgb):
    """the CAT yellow family: hue 30..60 deg, clearly coloured, not dark"""
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return 30 / 360 <= h <= 60 / 360 and s >= 0.45 and v >= 0.25


def to_pumpkin(rgb):
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    r, g, b = colorsys.hsv_to_rgb(PUMPKIN_HUE, min(1.0, s * PUMPKIN_SAT), v)
    return (round(r * 255), round(g * 255), round(b * 255))


BODY_ORANGE = to_pumpkin((0xE2, 0x9D, 0x00))   # the main CAT yellow, repainted

# ------------------------------------------------------------------------------------------ badges
# Each CAT badge: its part, the face it sits on (axis, sign = outward), the plane, and its extent on
# the face, in model coordinates (measured from the badge's own triangles). A badge's triangles are
# every triangle of that part inside the box and facing along the axis.
# (part, axis, sign, plane, (y0, y1), (h0, h1) along the face's horizontal axis)
BADGES = {
    "gp": [
        ("boom", 0, +1, 0.34, (2.96, 3.70), (6.16, 7.12)),
        ("boom", 0, -1, -0.33, (2.96, 3.70), (6.16, 7.12)),
        ("house", 0, +1, 1.725, (2.34, 2.94), (-3.84, -2.90)),
        ("house", 2, -1, -4.65, (2.24, 3.07), (-0.66, 0.62)),
        ("house", 0, -1, -1.735, (1.94, 3.06), (-1.16, -0.40)),   # CAT badge + "395" decal by the cab
    ],
    "mass": [
        ("boom", 0, +1, 0.34, (2.87, 3.63), (5.52, 6.48)),
        ("boom", 0, -1, -0.33, (2.87, 3.63), (5.52, 6.48)),
        ("house", 0, +1, 1.725, (2.34, 2.94), (-3.84, -2.90)),
        ("house", 2, -1, -4.65, (2.24, 3.07), (-0.66, 0.62)),
        ("house", 0, -1, -1.735, (1.94, 3.06), (-1.16, -0.40)),   # CAT badge + "395" decal by the cab
    ],
}
# decals painted out only (no emblem): (part, x range, y range, z range), model coordinates
_STRAY_BOTH = [
    ("cab_fittings", (0.80, 0.92), (2.50, 2.62), (1.62, 1.74)),     # 3 badge triangles inside the cab
    # the "395" sticker by the cab: its triangles face every way, so clear its whole box
    ("house", (-1.80, -1.70), (1.94, 2.36), (-0.86, -0.17)),
]
STRAY = {"gp": _STRAY_BOTH, "mass": _STRAY_BOTH,
         # the D11's CAT badges and "D11" plates, model axes (x forward, y left, z up)
         "d11": [
             ("d5_body_geo", (-2.03, -1.50), (1.825, 1.845), (2.86, 3.19)),    # CAT badge, left
             ("d5_body_geo", (-2.13, -1.59), (-1.876, -1.855), (2.86, 3.19)),  # CAT badge, right
             ("d5_body_geo", (0.50, 0.94), (0.60, 0.70), (3.33, 3.53)),        # "D11" plate, left
             ("d5_body_geo", (0.50, 0.94), (-0.73, -0.63), (3.33, 3.53)),      # "D11" plate, right
             # the CAT logo on the black housing's front, a plate 3..7 cm proud of the dark grey panel:
             # painted the panel's grey, a blank plate
             ("d5_body_geo", (2.75, 2.82), (-0.20, 0.17), (3.39, 3.62), (0x30, 0x30, 0x30)),
         ]}

# badges laid on a measured plane, nothing painted out: (part, centre, outward normal, half size),
# model coordinates. The 988 carries no CAT lettering, only blank plates, so it just gets badges:
#  - each hood side, on the flat panel between the ribs (outer skin |x| 0.82..0.88, so the badge
#    sits at 0.885 and clears every rib), z -3.98..-3.42, y 1.42..1.98
#  - the rear grille's light-grey plate (0.6 x 0.35 m, tilted 6 deg: normal (0, 0.1057, -0.9944)),
#    black text reads on grey where the black grille round it would hide it; 4 mm off the plane
#    because the plate bows out up to 3.6 mm
_PLATES_988 = [
    ("rear", (0.885, 1.70, -3.70), (1.0, 0.0, 0.0), 0.28),
    ("rear", (-0.885, 1.70, -3.70), (-1.0, 0.0, 0.0), 0.28),
    ("rear", (-0.06, 1.28 + 0.004 * 0.1057, -5.3287 - 0.004 * 0.9944), (0.0, 0.1057, -0.9944), 0.165),
]
# The D11 (built forward, left, up: x forward, y left, z up). Its CAT badges and "D11" plates are thin
# pieces laid on the panels (a black plate, a red chevron, white letters, a honeycomb), so they are
# painted body orange where they lie (STRAY) rather than deleted: raised a millimetre or two, flush to
# the eye, and no hole behind. The badges go where the CAT badges were, on the flat rear side panels
# (left at y +1.836, right at y -1.867), 0.36 m across, up the model's +z.
_PLATES_D11 = [
    ("d5_body_geo", (-1.765, 1.836, 3.025), (0.0, 1.0, 0.0), 0.18, (0.0, 0.0, 1.0)),
    ("d5_body_geo", (-1.862, -1.867, 3.025), (0.0, -1.0, 0.0), 0.18, (0.0, 0.0, 1.0)),
]
PLATES = {"988": _PLATES_988, "d11": _PLATES_D11}

# the CAT logo on each side of the bucket sits in a cut-out of the bucket's outer side skin (GP: a
# boss 1.2 cm proud of the side, letters engraved in it; Mass: a plate ~1 cm proud, letters engraved
# in it). Every logo triangle (wholly inside the box) is deleted and the side plate is closed with
# one solid outward-facing panel in body orange over the box (+ PANEL_MARGIN), PANEL_LIFT outside
# the side skin so it never flickers against it.
# (part, x range, y range, z range, outer side skin |x|), model coordinates. The x ranges stop short
# of the side plate's inward faces (GP 0.726/0.728, Mass 1.0612/1.0627), which stay.
PANEL_MARGIN = 0.01
PANEL_LIFT = 0.0015
SIDE_PLATE = {
    "gp": [   # side skin |x| 0.7451 / 0.7472, boss top 0.7573 / 0.7595
        ("bucket", (0.735, 0.765), (3.33, 3.57), (13.76, 13.93), 0.7451),
        ("bucket", (-0.765, -0.737), (3.33, 3.57), (13.76, 13.93), 0.7472),
    ],
    "mass": [
        ("bucket", (1.0615, 1.100), (3.34, 3.58), (11.90, 12.08), 1.0826),
        ("bucket", (-1.100, -1.0635), (3.34, 3.58), (11.90, 12.08), 1.0841),
    ],
}


def quat_mat(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def load(fn):
    d = open(fn, "rb").read()
    magic, ver, nparts, nranges, nverts, nidx = HEAD.unpack_from(d, 0)
    assert magic == b"DIGM" and ver == 2, "%s: only DIGM version 2" % fn
    p = HEAD.size
    parts = []
    for _ in range(nparts):
        name, parent, *f = PART.unpack_from(d, p)
        parts.append(dict(raw=d[p:p + PART.size], name=name.split(b"\0")[0].decode(), parent=parent,
                          pivot=np.array(f[:3]), rot=quat_mat(f[3:])))
        p += PART.size
    ranges = [list(RANGE.unpack_from(d, p + RANGE.size * i)) for i in range(nranges)]
    p += RANGE.size * nranges
    verts = np.frombuffer(d, VERT, nverts, p).copy()
    p += VERT.itemsize * nverts
    idx = np.frombuffer(d, "<u4", nidx, p).copy()
    assert p + 4 * nidx == len(d), "%s: unexpected data after the triangles" % fn
    return parts, ranges, verts, idx


def save(fn, parts, ranges, verts, idx):
    out = [HEAD.pack(b"DIGM", 2, len(parts), len(ranges), len(verts), len(idx))]
    out += [p["raw"] for p in parts]
    out += [RANGE.pack(*r) for r in ranges]
    out += [verts.tobytes(), idx.astype("<u4").tobytes()]
    open(fn, "wb").write(b"".join(out))


def placements(parts):
    R, O = [None] * len(parts), [None] * len(parts)

    def place(i):
        if R[i] is None:
            pr = parts[i]["parent"]
            if pr < 0:
                R[i], O[i] = parts[i]["rot"], parts[i]["pivot"]
            else:
                Rp, Op = place(pr)
                R[i], O[i] = Rp @ parts[i]["rot"], Op + Rp @ parts[i]["pivot"]
        return R[i], O[i]

    for i in range(len(parts)):
        place(i)
    return R, O


# ------------------------------------------------------------------------------- the Claude emblem
def rounded_square(half, radius, seg=6):
    pts = []
    for cx, cy, a0 in ((half - radius, half - radius, 0), (-half + radius, half - radius, 90),
                       (-half + radius, -half + radius, 180), (half - radius, -half + radius, 270)):
        for k in range(seg + 1):
            a = math.radians(a0 + 90 * k / seg)
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def fan(poly, centre=(0.0, 0.0)):
    """triangles (counter-clockwise) filling a convex polygon"""
    tris = []
    for a, b in zip(poly, poly[1:] + poly[:1]):
        tris.append((centre, a, b))
    return tris


def spark(R):
    """the Claude spark: rays of slightly different lengths round a small hub, each a tapered blade"""
    tris = []
    n = 12
    lengths = [1.0, 0.78, 0.94, 0.82, 1.0, 0.76, 0.96, 0.8, 0.98, 0.77, 0.92, 0.84]
    hub = 0.16 * R
    for i in range(n):
        a = math.radians(90 + i * 360 / n + (4 if i % 2 else 0))
        L = R * lengths[i]
        d = (math.cos(a), math.sin(a)); s = (-d[1], d[0])
        w0, w1 = 0.11 * R, 0.045 * R
        b0 = (d[0] * hub * 0.6 - s[0] * w0, d[1] * hub * 0.6 - s[1] * w0)
        b1 = (d[0] * hub * 0.6 + s[0] * w0, d[1] * hub * 0.6 + s[1] * w0)
        t0 = (d[0] * L * 0.92 - s[0] * w1, d[1] * L * 0.92 - s[1] * w1)
        t1 = (d[0] * L * 0.92 + s[0] * w1, d[1] * L * 0.92 + s[1] * w1)
        tip = (d[0] * L, d[1] * L)
        tris += [(b0, t0, t1), (b0, t1, b1), (t0, tip, t1)]
    hubpoly = [(hub * math.cos(2 * math.pi * k / 16), hub * math.sin(2 * math.pi * k / 16)) for k in range(16)]
    return tris + fan(hubpoly)


def footprint(yr, hr):
    """the emblem's square: centre (y, h) and half side"""
    return (yr[0] + yr[1]) / 2, (hr[0] + hr[1]) / 2, 0.45 * min(yr[1] - yr[0], hr[1] - hr[0])


BADGE_LINES = ["Powered", "by", "AI"]
BADGE_SCALES = (1.0, 0.75, 1.25)                 # "by" smaller, "AI" larger
# the game's own UI font (data/fonts/Roboto-Bold.ttf, Apache License 2.0), taken out of data.pack
# with dt_files.py; text drawn with it is ordinary artwork
BADGE_FONT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "game_files", "fonts", "Roboto-Bold.ttf")
BADGE_BLACK = (18, 18, 18)
BADGE_PX = 360                                   # the badge is drawn on a BADGE_PX square, then meshed


def badge_bitmap(n=BADGE_PX):
    """a circle with three lines of black Comic Sans text, as a boolean image (True = ink)"""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(img)
    ring = max(2, round(n * 0.045))
    d.ellipse([ring // 2, ring // 2, n - 1 - ring // 2, n - 1 - ring // 2], outline=255, width=ring)
    # size the text so the longest line spans ~68 % of the circle, "by" a little smaller
    sizes = []
    for line, scale in zip(BADGE_LINES, BADGE_SCALES):
        size = 10
        while True:
            f = ImageFont.truetype(BADGE_FONT, size + 1)
            if d.textlength(max(BADGE_LINES, key=len), font=f) > n * 0.68:
                break
            size += 1
        sizes.append(max(8, round(size * scale)))
    fonts = [ImageFont.truetype(BADGE_FONT, s) for s in sizes]
    boxes = [d.textbbox((0, 0), line, font=f) for line, f in zip(BADGE_LINES, fonts)]
    heights = [b[3] - b[1] for b in boxes]
    gap = n * 0.035
    total = sum(heights) + gap * (len(heights) - 1)
    y = (n - total) / 2
    for line, f, b, h in zip(BADGE_LINES, fonts, boxes, heights):
        w = b[2] - b[0]
        d.text(((n - w) / 2 - b[0], y - b[1]), line, font=f, fill=255)
        y += h + gap
    return np.asarray(img) >= 128


def bitmap_rects(ink):
    """merge inked pixels into rectangles (x0, x1, y0, y1), pixel units, x1/y1 exclusive"""
    rects, open_ = [], {}
    H, W = ink.shape
    for y in range(H + 1):
        runs = set()
        if y < H:
            row = ink[y]
            x = 0
            while x < W:
                if row[x]:
                    x0 = x
                    while x < W and row[x]:
                        x += 1
                    runs.add((x0, x))
                else:
                    x += 1
        for key in list(open_):
            if key not in runs:
                rects.append((key[0], key[1], open_.pop(key), y))
        for key in runs:
            open_.setdefault(key, y)
    return rects


_BADGE_RECTS = None


def emblem(axis, sign, plane, yr, hr):
    """the badge on an axis-aligned face (see BADGES)"""
    n = np.zeros(3); n[axis] = sign
    cy, ch, half = footprint(yr, hr)
    centre = np.zeros(3)
    centre[axis] = plane
    centre[1] = cy
    centre[2 if axis == 0 else 0] = ch
    return emblem_at(centre, n, half), n


def emblem_at(centre, n, half, world_up=(0.0, 1.0, 0.0)):
    """the "Powered by AI" badge's triangles in model space on the plane through centre with outward
    normal n (any direction but straight up/down), upright by world_up (the model's up: +y, or +z for a
    model built forward, left, up), counter-clockwise seen from outside"""
    global _BADGE_RECTS
    if _BADGE_RECTS is None:
        _BADGE_RECTS = bitmap_rects(badge_bitmap())
    centre, n = np.asarray(centre, float), np.asarray(n, float) / np.linalg.norm(n)
    wu = np.asarray(world_up, float)
    up = wu - n * (n @ wu)
    up /= np.linalg.norm(up)
    right = np.cross(up, n)                    # right x up = n, so (u, v) counter-clockwise = seen from n
    px = 2 * half / BADGE_PX
    lift = n * 0.005
    out = []
    for (x0, x1, y0, y1) in _BADGE_RECTS:
        u0, u1 = (x0 - BADGE_PX / 2) * px, (x1 - BADGE_PX / 2) * px
        v0, v1 = (BADGE_PX / 2 - y1) * px, (BADGE_PX / 2 - y0) * px      # image y runs down
        a, b, c, d = [centre + lift + right * u + up * v for (u, v) in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        out += [([a, b, c], BADGE_BLACK), ([a, c, d], BADGE_BLACK)]
    return out


# ---------------------------------------------------------------------------------------- repaint
def repaint(src, dst, arm):
    parts, ranges, verts, idx = load(src)
    R, O = placements(parts)
    ix = {p["name"]: i for i, p in enumerate(parts)}

    # 1. paint: every CAT-yellow vertex to pumpkin orange
    cols = verts["c"]
    lut = {}
    painted = 0
    for k in range(len(cols)):
        rgb = tuple(int(c) for c in cols[k, :3])
        if rgb not in lut:
            lut[rgb] = to_pumpkin(rgb) if is_paint(rgb) else None
        if lut[rgb] is not None:
            cols[k, :3] = lut[rgb]
            painted += 1

    # 2. badges: every triangle of the part inside the badge box and facing out goes body orange;
    #    meanwhile find how far the surface stands out under each emblem's square, so the emblem
    #    sits proud of it everywhere (the house panels are not flat)
    badges = BADGES.get(arm, [])
    erased = 0
    proud = [None] * len(badges)
    for (pi, mat, i0, ic, v0) in ranges:
        name = parts[pi]["name"]
        tri_v = idx[i0:i0 + ic].astype(np.int64) + v0
        P = verts["p"][tri_v].astype(float) @ R[pi].T + O[pi]
        # facing from the triangle's own shape: some decal triangles carry broken stored normals
        T = P.reshape(-1, 3, 3)
        fn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        N = np.repeat(fn, 3, axis=0)
        for k in range(0, len(tri_v), 3):
            c = P[k:k + 3].mean(0)
            hit = False
            for bi, (bp, axis, sign, plane, yr, hr) in enumerate(badges):
                h_axis = 2 if axis == 0 else 0
                cy, ch, half = footprint(yr, hr)
                if (bp == name and abs(c[axis] - plane) < 0.15 and N[k, axis] * sign > 0.5
                        and abs(c[1] - cy) <= half and abs(c[h_axis] - ch) <= half):
                    out = (P[k:k + 3, axis] * sign).max()
                    proud[bi] = out if proud[bi] is None else max(proud[bi], out)
                if (bp == name and abs(c[axis] - plane) < 0.03 and abs(N[k, axis]) > 0.7
                        and yr[0] <= c[1] <= yr[1] and hr[0] <= c[h_axis] <= hr[1]):
                    hit = True
                    break
            colour = BODY_ORANGE
            for stray in STRAY.get(arm, []):
                sp, xr, yr, zr = stray[:4]
                if sp == name and xr[0] <= c[0] <= xr[1] and yr[0] <= c[1] <= yr[1] and zr[0] <= c[2] <= zr[1]:
                    hit = True
                    if len(stray) > 4:
                        colour = stray[4]          # painted the colour of the panel it lies on
            if hit:
                verts["c"][tri_v[k:k + 3], :3] = colour
                erased += 1

    # 2b. the bucket's CAT logo: delete every logo triangle (wholly inside the box: the boss / plate,
    #     its bevels and the lettering), then close each side plate with one solid panel (see SIDE_PLATE)
    deleted = 0
    kept_idx, new_ranges = [], []
    for (pi, mat, i0, ic, v0) in ranges:
        name = parts[pi]["name"]
        tri = idx[i0:i0 + ic].reshape(-1, 3)
        P = verts["p"][tri.astype(np.int64) + v0].astype(float) @ R[pi].T + O[pi]
        keep = np.ones(len(tri), bool)
        for (fp, xr, yr, zr, xs) in SIDE_PLATE.get(arm, []):
            if fp == name:
                keep &= ~((P[..., 0] >= xr[0]) & (P[..., 0] <= xr[1]) & (P[..., 1] >= yr[0]) & (P[..., 1] <= yr[1])
                          & (P[..., 2] >= zr[0]) & (P[..., 2] <= zr[1])).all(axis=1)
        deleted += int((~keep).sum())
        new_ranges.append([pi, mat, len(kept_idx) * 3, int(keep.sum()) * 3, v0])
        kept_idx.extend(tri[keep])
    idx = np.array(kept_idx, dtype=np.uint32).reshape(-1)
    ranges = [r for r in new_ranges if r[3] > 0]

    # 3. new geometry, a new range each, material 10: the bucket side panels, then the emblems
    new_v, new_i, new_r = [], [], []
    vbase, ibase = len(verts), len(idx)
    for (fp, xr, yr, zr, xs) in SIDE_PLATE.get(arm, []):
        pi = ix[fp]
        s = 1.0 if xr[0] > 0 else -1.0
        n = np.array([s, 0.0, 0.0])
        m = PANEL_MARGIN
        x = s * (xs + PANEL_LIFT)
        a, b, c, d = (np.array([x, yr[0] - m, zr[0] - m]), np.array([x, yr[0] - m, zr[1] + m]),
                      np.array([x, yr[1] + m, zr[1] + m]), np.array([x, yr[1] + m, zr[0] - m]))
        quad = [a, b, c, a, c, d]
        # counter-clockwise seen from outside
        if np.cross(b - a, c - a) @ n < 0:
            quad = [a, c, b, a, d, c]
        first, base = ibase + len(new_i), vbase + len(new_v)
        for X in quad:
            new_i.append(vbase + len(new_v) - base)
            new_v.append((R[pi].T @ (X - O[pi]), R[pi].T @ n, BODY_ORANGE))
        new_r.append([pi, 10, first, len(quad), base])
    for bi, (bp, axis, sign, plane, yr, hr) in enumerate(badges):
        pi = ix[bp]
        surface = sign * proud[bi] if proud[bi] is not None else plane
        tris, n = emblem(axis, sign, surface, yr, hr)
        first, count, base = ibase + len(new_i), 0, vbase + len(new_v)
        for pts, colour in tris:
            for X in pts:
                local = R[pi].T @ (X - O[pi])
                new_i.append(vbase + len(new_v) - base)
                new_v.append((local, R[pi].T @ n, colour))
                count += 1
        new_r.append([pi, 10, first, count, base])
    for plate in PLATES.get(arm, []):
        bp, centre, n, half = plate[:4]
        world_up = plate[4] if len(plate) > 4 else (0.0, 1.0, 0.0)
        pi = ix[bp]
        n = np.asarray(n, float) / np.linalg.norm(n)
        tris = emblem_at(centre, n, half, world_up)
        first, count, base = ibase + len(new_i), 0, vbase + len(new_v)
        for pts, colour in tris:
            for X in pts:
                new_i.append(vbase + len(new_v) - base)
                new_v.append((R[pi].T @ (X - O[pi]), R[pi].T @ n, colour))
                count += 1
        new_r.append([pi, 10, first, count, base])
    add = np.zeros(len(new_v), VERT)
    for k, (p, nn, c) in enumerate(new_v):
        add[k]["p"] = p; add[k]["n"] = nn; add[k]["c"] = (*c, 255)
    verts = np.concatenate([verts, add])
    idx = np.concatenate([idx, np.array(new_i, dtype=np.uint32)])
    ranges = ranges + new_r
    save(dst, parts, ranges, verts, idx)
    return painted, erased, deleted, len(new_i) // 3


if __name__ == "__main__":
    src, dst, arm = sys.argv[1], sys.argv[2], sys.argv[3]
    painted, erased, deleted, added = repaint(src, dst, arm)
    print("repainted %s: %d vertices to pumpkin orange, %d badge triangles painted out, %d bucket logo "
          "triangles deleted and the side plates closed, %d new triangles added" % (dst, painted, erased, deleted, added))
