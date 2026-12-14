r"""The 988's cab (the user's 2026-12-14 asks), on a yellow 988 .mesh (DIGM v2):

- dash gauges: the centre panel was a plain white face with six fixed needles, the four round pods
  plain black. Faces are drawn on them (ticks, coloured bands, numbers and labels, 3x5 pixel font)
  and each gets a needle part the cab script turns:
      centre: RPM x100 (cab_scr_g_tach) and KM/H (cab_scr_g_spd)
      pods, the operator's left to right: COOLANT, TRANS, HYD, FUEL (cab_scr_g_cool/_trans/_hyd/_fuel)
  Needle parts start "cab_scr", so the 988's [model] inside already covers them.
- front wiper: the model's own wiper (an arm and a long blade, drawn into `rear`) never moved, and the
  Big Dig wiper bd_wiper_f sat beside it. bd_wiper_f's own triangles go; the model's arm becomes
  bd_wiper_f (pivoting at its foot, about the glass's normal) and its blade bd_wiper_fb, a child
  hinged at the arm's tip, which the cab script turns back so the blade stays upright (a pantograph).

    python tools\dash988.py in.mesh out.mesh
"""
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402

MAT = 10                                   # the dash's own material

# ---- 3x5 pixel font -------------------------------------------------------------------------------
FONT = {
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001011001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
    "8": "111101111101111", "9": "111101111001111", "A": "010101111101101", "C": "011100100100011",
    "D": "110101101101110", "E": "111100110100111", "F": "111100110100100", "H": "101101111101101",
    "K": "101101110101101", "L": "100100100100111", "M": "101111111101101", "N": "110101101101101",
    "O": "010101101101010", "P": "110101110100100", "R": "110101110101101", "S": "011100010001110",
    "T": "111010010010010", "U": "101101101101111", "X": "101101010101101", "Y": "101101010010010",
    "/": "001001010100100", " ": "000000000000000",
}

# ---- the dash as the yellow 988 has it --------------------------------------------------------------
PANEL_BL, PANEL_TR = np.array([0.11, 2.1773, -0.107]), np.array([-0.1094, 2.2464, -0.0944])
POD_Y, POD_Z, POD_R = 2.1085, -0.0815, 0.046          # face just in front of the pods' (z -0.078 .. -0.081)
PODS = [("cool", "COOLANT", 0.3294), ("trans", "TRANS", 0.2115), ("hyd", "HYD", -0.2115), ("fuel", "FUEL", -0.3294)]
POD_SWEEP, POD_FROM = 100.0, 140.0                    # degrees; from 140 (upper left) clockwise to 40
DIAL_SWEEP, DIAL_FROM = 160.0, 170.0
WHITE, BLACK, FACE, BEZEL = (235, 235, 230), (16, 17, 20), (20, 22, 27), (105, 105, 112)
GREEN, AMBER, RED, NEEDLE, HUB = (40, 165, 70), (240, 170, 20), (215, 35, 30), (255, 110, 20), (60, 60, 64)


class Frame:
    """A flat face: origin c, u to the operator's right, v up the face, n toward the operator."""
    def __init__(self, c, u, v):
        self.c, self.u, self.v = np.asarray(c, float), np.asarray(u, float), np.asarray(v, float)
        self.n = np.cross(self.u, self.v)

    def at(self, a, b, lift=0.0):
        return self.c + a * self.u + b * self.v + lift * self.n


class Geo:
    def __init__(self):
        self.p, self.n, self.c, self.t = [], [], [], []

    def tri(self, a, b, c, col, n):
        if np.dot(np.cross(b - a, c - a), n) < 0:
            b, c = c, b
        k = len(self.p)
        for x in (a, b, c):
            self.p.append(x); self.n.append(n); self.c.append(col)
        self.t.append((k, k + 1, k + 2))

    def quad(self, a, b, c, d, col, n):
        k = len(self.p)
        if np.dot(np.cross(b - a, c - a), n) < 0:
            a, b, c, d = a, d, c, b
        for x in (a, b, c, d):
            self.p.append(x); self.n.append(n); self.c.append(col)
        self.t += [(k, k + 1, k + 2), (k, k + 2, k + 3)]

    def rect(self, f, a0, b0, a1, b1, col, lift):
        self.quad(f.at(a0, b0, lift), f.at(a1, b0, lift), f.at(a1, b1, lift), f.at(a0, b1, lift), col, f.n)

    def disc(self, f, a, b, r, col, lift, seg=24):
        k0 = len(self.p)
        self.p.append(f.at(a, b, lift)); self.n.append(f.n); self.c.append(col)
        for i in range(seg):
            t = 2 * math.pi * i / seg
            self.p.append(f.at(a + r * math.cos(t), b + r * math.sin(t), lift)); self.n.append(f.n); self.c.append(col)
        for i in range(seg):
            self.t.append((k0, k0 + 1 + i, k0 + 1 + (i + 1) % seg))      # u x v = n: counter-clockwise seen

    def band(self, f, a, b, r0, r1, deg0, deg1, col, lift, step=8.0):
        """an annulus piece from deg0 to deg1 (degrees, counter-clockwise from u)"""
        n = max(1, int(math.ceil(abs(deg1 - deg0) / step)))
        for i in range(n):
            t0 = math.radians(deg0 + (deg1 - deg0) * i / n)
            t1 = math.radians(deg0 + (deg1 - deg0) * (i + 1) / n)
            pts = [f.at(a + r * math.cos(t), b + r * math.sin(t), lift) for r, t in ((r0, t0), (r1, t0), (r1, t1), (r0, t1))]
            self.quad(*pts, col, f.n)

    def tick(self, f, a, b, r0, r1, deg, w, col, lift):
        t = math.radians(deg)
        d, s = np.array([math.cos(t), math.sin(t)]), np.array([-math.sin(t), math.cos(t)]) * w / 2
        pts = [np.array([a, b]) + r * d + k * s for r, k in ((r0, -1), (r1, -1), (r1, 1), (r0, 1))]
        self.quad(*[f.at(x, y, lift) for x, y in pts], col, f.n)

    def text(self, f, a, b, s, h, col, lift):
        """centred on (a, b), h tall"""
        px = h / 5
        width = (4 * len(s) - 1) * px
        x0 = a - width / 2
        for ci, ch in enumerate(s.upper()):
            g = FONT[ch]
            for row in range(5):
                col0 = None
                for cc in range(4):
                    on = cc < 3 and g[row * 3 + cc] == "1"
                    if on and col0 is None:
                        col0 = cc
                    if not on and col0 is not None:
                        xa = x0 + (ci * 4 + col0) * px
                        xb = x0 + (ci * 4 + cc) * px
                        yt = b + h / 2 - row * px
                        self.rect(f, xa, yt - px, xb, yt, col, lift)
                        col0 = None


def polar(a, b, r, deg):
    t = math.radians(deg)
    return a + r * math.cos(t), b + r * math.sin(t)


def needle(f, length, from_deg, lift):
    """a needle pointing at from_deg, about the frame's origin, in the frame's own coordinates"""
    g = Geo()
    t = math.radians(from_deg)
    d = np.array([math.cos(t), math.sin(t)]); s = np.array([-d[1], d[0]])
    pts = [-0.006 * d - 0.0014 * s, length * d - 0.0004 * s, length * d + 0.0004 * s, -0.006 * d + 0.0014 * s]
    g.quad(*[f.at(x, y, lift) for x, y in pts], NEEDLE, f.n)
    g.disc(f, 0, 0, 0.0045, HUB, lift + 0.0005, seg=10)
    return g


def scale(g, f, a, b, r_tick, from_deg, sweep, marks, bands, numbers, lift):
    """ticks at fractions `marks` [(fraction, major)], coloured `bands` [(f0, f1, colour)], numbers [(fraction, text)]"""
    ang = lambda x: from_deg - sweep * x
    for f0, f1, col in bands:
        g.band(f, a, b, r_tick + 0.0005, r_tick + 0.0025, ang(f0), ang(f1), col, lift)
    for x, major in marks:
        g.tick(f, a, b, r_tick - (0.008 if major else 0.004), r_tick, ang(x), 0.0012 if major else 0.0008, WHITE, lift)
    for x, s in numbers:
        tx, ty = polar(a, b, r_tick - 0.0145, ang(x))
        g.text(f, tx, ty, s, 0.0045, WHITE, lift)


def build_gauges():
    """-> (the static faces as one Geo, needles [(part name, Frame at the pivot, Geo in world)])"""
    g, needles = Geo(), []
    # centre panel: two half dials, RPM x100 on the operator's left, KM/H on the right
    v = PANEL_TR - np.array([PANEL_TR[0], PANEL_BL[1], PANEL_BL[2]]); v[0] = 0
    v = v / np.linalg.norm(v)
    u = np.array([-1.0, 0, 0])
    c = (PANEL_BL + PANEL_TR) / 2
    pf = Frame(c, u, v)
    half_w, half_h = abs(PANEL_TR[0] - PANEL_BL[0]) / 2, np.linalg.norm((PANEL_TR - PANEL_BL)[1:]) / 2
    g.rect(pf, -half_w, -half_h, half_w, half_h, FACE, 0.0015)
    g.rect(pf, -0.0012, -half_h + 0.004, 0.0012, half_h - 0.004, BEZEL, 0.002)      # a divider
    for name, a, label, top, red, majors, minor_every in (
            ("tach", -0.054, "RPM X100", 25, 21, 5, 1),
            ("spd", 0.054, "KM/H", 40, None, 10, 5)):
        b = -0.017
        marks = [(i / top, i % majors == 0) for i in range(0, top + 1, minor_every)]
        bands = [(red / top, 1.0, RED)] if red else []
        nums = [(i / top, str(i)) for i in range(0, top + 1, majors)]
        scale(g, pf, a, b, 0.040, DIAL_FROM, DIAL_SWEEP, marks, bands, nums, 0.002)
        g.text(pf, a, b - 0.0115, label, 0.0045, WHITE, 0.002)
        nf = Frame(pf.at(a, b, 0.003), u, v)
        needles.append(("cab_scr_g_" + name, nf, needle(nf, 0.037, DIAL_FROM, 0.0)))
    # the four pods
    for name, label, x in PODS:
        f = Frame((x, POD_Y, POD_Z), (-1.0, 0, 0), (0, 1.0, 0))
        g.disc(f, 0, 0, POD_R + 0.0045, BEZEL, 0.0, seg=32)
        g.disc(f, 0, 0, POD_R, BLACK, 0.0005, seg=32)
        if name == "fuel":
            bands = [(0.0, 0.15, RED)]
            ends = [(0.0, "E"), (1.0, "F")]
        else:
            bands = [(0.15, 0.70, GREEN), (0.70, 0.85, AMBER), (0.85, 1.0, RED)]
            ends = []
        marks = [(i / 4, i % 2 == 0) for i in range(5)]
        scale(g, f, 0, 0, 0.038, POD_FROM, POD_SWEEP, marks, bands, [], 0.001)
        for x_, s in ends:
            tx, ty = polar(0, 0, 0.026, POD_FROM - POD_SWEEP * x_)
            g.text(f, tx, ty, s, 0.006, WHITE, 0.001)
        g.text(f, 0, -0.019, label, 0.0065, WHITE, 0.001)
        nf = Frame(f.at(0, 0, 0.002), f.u, f.v)
        needles.append(("cab_scr_g_" + name, nf, needle(nf, 0.034, POD_FROM, 0.0)))
    return g, needles


# ---- mesh editing ------------------------------------------------------------------------------------
def pack_part(name, parent, pivot, quat=(0.0, 0.0, 0.0, 1.0)):
    return rp.PART.pack(name.encode(), parent, *[float(x) for x in pivot], *quat)


def add_part(parts, name, parent, pivot):
    parts.append(dict(raw=pack_part(name, parent, pivot), name=name, parent=parent,
                      pivot=np.array(pivot, float), rot=np.eye(3)))
    return len(parts) - 1


def geo_arrays(g, origin):
    v = np.zeros(len(g.p), rp.VERT)
    v["p"] = np.array(g.p) - origin
    v["n"] = np.array(g.n)
    v["c"][:, :3] = np.array(g.c)
    v["c"][:, 3] = 255
    return v, np.array(g.t, np.int64).reshape(-1)


def find_ranges(parts, ranges, verts, idx, pi, test):
    out = []
    for k, (p, mat, i0, ic, v0) in enumerate(ranges):
        if p == pi and ic:
            w = verts["p"][idx[i0:i0 + ic].astype(np.int64) + v0].astype(np.float64)
            if test(w.min(0), w.max(0)):
                out.append(k)
    return out


def edit(src, dst):
    parts, ranges, verts, idx = rp.load(src)
    names = [p["name"] for p in parts]
    rear = names.index("rear")
    R, O = rp.placements(parts)
    assert np.allclose(R[rear], np.eye(3)) and np.allclose(O[rear], 0), "rear is expected at the model's origin"
    near = lambda lo, hi, a, b: np.allclose(lo, a, atol=0.003) and np.allclose(hi, b, atol=0.003)
    old_needles = find_ranges(parts, ranges, verts, idx, rear, lambda lo, hi: (lo > [-0.1, 2.18, -0.112]).all()
                              and (hi < [0.1, 2.24, -0.098]).all())
    arm = find_ranges(parts, ranges, verts, idx, rear, lambda lo, hi: near(lo, hi, [-0.008, 2.18, 0.08], [0.366, 2.584, 0.185]))
    blade = find_ranges(parts, ranges, verts, idx, rear, lambda lo, hi: near(lo, hi, [0.346, 2.201, 0.014], [0.368, 2.892, 0.152]))
    assert len(old_needles) == 6 and len(arm) == 1 and len(blade) == 1, (old_needles, arm, blade)
    arm, blade = arm[0], blade[0]
    for k in (arm, blade):
        assert sum(1 for r in ranges if r[4] == ranges[k][4]) == 1, "the wiper's vertices are shared"

    def pts(k):
        p, mat, i0, ic, v0 = ranges[k]
        return verts["p"][np.unique(idx[i0:i0 + ic].astype(np.int64)) + v0].astype(np.float64)

    # the wiper: the foot of the arm, its tip, the glass's normal (the arm and blade lie on it)
    A, B = pts(arm), pts(blade)
    foot = A[A[:, 0] < A[:, 0].min() + 0.006].mean(0)
    tip = A[A[:, 0] > A[:, 0].max() - 0.012].mean(0)
    allp = np.concatenate([A, B])
    w_, vecs = np.linalg.eigh(np.cov((allp - allp.mean(0)).T))
    axis = vecs[:, 0]
    axis[0] = 0.0                            # the glass is square across the machine
    axis /= np.linalg.norm(axis)
    # positive turns (right hand about the axis) carry the arm over to the operator's right (-x)
    r = tip - foot
    if np.dot(np.cross(axis, r), [-1, 0, 0]) < 0:
        axis = -axis
    # the sweep: from the arm's rest to its mirror image across the glass's upright
    up = np.array([0, 1.0, 0]) - axis * axis[1]; up /= np.linalg.norm(up)
    rp_ = r - axis * np.dot(axis, r)
    sweep = 2 * math.degrees(math.atan2(np.linalg.norm(np.cross(up, rp_)), np.dot(up, rp_)))

    wf = names.index("bd_wiper_f")
    wfa = names.index("bd_wiper_f_axis")
    # bd_wiper_f's own (small) wiper goes; it now carries the model's arm
    parts[wf]["raw"] = pack_part("bd_wiper_f", rear, foot)
    parts[wfa]["raw"] = pack_part("bd_wiper_f_axis", wf, axis * 0.1)
    wb = add_part(parts, "bd_wiper_fb", wf, tip - foot)
    add_part(parts, "bd_wiper_fb_axis", wb, axis * 0.1)

    new_ranges, new_verts, new_idx = [], [verts], [idx]
    nv, ni = len(verts), len(idx)
    for k, rg in enumerate(ranges):
        if rg[0] == wf or k in old_needles:
            continue
        p, mat, i0, ic, v0 = rg
        if k in (arm, blade):
            # its vertices move into the wiper parts' frames (rear is at the origin, unturned)
            blk = np.unique(idx[i0:i0 + ic].astype(np.int64)) + v0
            verts["p"][blk] -= (foot if k == arm else tip).astype(np.float32)
            p = wf if k == arm else wb
        new_ranges.append([p, mat, i0, ic, v0])

    def append(pi, g, origin):
        nonlocal nv, ni
        v, t = geo_arrays(g, origin)
        new_verts.append(v); new_idx.append(t.astype("<u4"))
        new_ranges.append([pi, MAT, ni, len(t), nv])
        nv += len(v); ni += len(t)

    # the old white panel face (it shows round the new one's edge): repainted the new face's colour
    pv = verts["p"].astype(np.float64)
    in_rear = np.zeros(len(verts), bool)
    for p, mat, i0, ic, v0 in ranges:
        if p == rear and ic:
            in_rear[idx[i0:i0 + ic].astype(np.int64) + v0] = True
    white = (in_rear & (verts["c"][:, :3] == 200).all(1) & (pv[:, 0] > -0.111) & (pv[:, 0] < 0.112)
             & (pv[:, 1] > 2.176) & (pv[:, 1] < 2.248) & (pv[:, 2] > -0.108) & (pv[:, 2] < -0.093))
    assert white.sum() >= 4, white.sum()
    verts["c"][white, :3] = FACE

    faces, needles = build_gauges()
    append(rear, faces, np.zeros(3))
    for name, f, g in needles:
        pi = add_part(parts, name, rear, f.c)
        add_part(parts, name + "_axis", pi, -f.n * 0.1)       # away from the operator: + turns clockwise
        append(pi, g, f.c)
    rp.save(dst, parts, new_ranges, np.concatenate(new_verts), np.concatenate(new_idx))
    return dict(sweep=sweep, foot=foot, tip=tip, axis=axis, needles=[n for n, _, _ in needles],
                face_tris=len(faces.t))


if __name__ == "__main__":
    info = edit(sys.argv[1], sys.argv[2])
    print(info)
