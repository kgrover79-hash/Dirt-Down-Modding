r"""Turn an exhaust stack and its rain-cap flap 180 degrees about the stack's upright, so the angled
outlet faces the other way (the user's 2026-12-14 ask: the Big Dig stacks blew forward, at the cab).

The stack is drawn into its parent part's big ranges: its pieces are the connected pieces of those
ranges that lie wholly inside `box` (world, the parent unturned at the origin) and are dark. They turn
in place; the flap part is turned about the same upright with yaw_part.

    python tools\turn_stack.py in.mesh out.mesh flap_part x0,y0,z0 x1,y1,z1
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402
import yaw_part                                                                 # noqa: E402


def components(tri):
    par = {}

    def find(a):
        while par.setdefault(a, a) != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b, c in tri:
        par[find(a)] = find(b)
        par[find(b)] = find(c)
    return np.array([find(a) for a, b, c in tri])


def turn(src, dst, flap, lo, hi, deg=180.0):
    parts, ranges, verts, idx = rp.load(src)
    names = [p["name"] for p in parts]
    fi = names.index(flap)
    host = parts[fi]["parent"]
    R, O = rp.placements(parts)
    assert np.allclose(R[host], np.eye(3)), "the stack's part is expected unturned"
    lo, hi = np.asarray(lo) - O[host], np.asarray(hi) - O[host]          # in the host's frame
    moved, kept, picks = set(), set(), []
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if pi != host or not ic:
            continue
        tri = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
        p = verts["p"][tri].astype(np.float64)
        # within the upright cylinder the box's x and z span (its round), between the box's heights
        mid, rad = (lo + hi) / 2, (hi[0] - lo[0]) / 2
        inb = (((p[..., 0] - mid[0]) ** 2 + (p[..., 2] - mid[2]) ** 2 < rad ** 2)
               & (p[..., 1] > lo[1]) & (p[..., 1] < hi[1])).all(1)
        if not inb.any():
            continue
        # the stack: dark triangles wholly in the box (the deck round it is paint)
        dark = verts["c"][tri, :3].astype(int).max(2).max(1) < 90
        sel = inb & dark
        moved.update(np.unique(tri[sel]).tolist())
        kept.update(np.unique(tri[~sel]).tolist())
        picks.append((k, np.nonzero(sel)[0]))
    assert moved, "no stack found"
    # vertices the stack shares with what stays (the 988's pipe runs on down below the box, a round ring
    # where the box cuts it): the stack gets its own copies, which turn with it, back onto the same circle
    shared = sorted(moved & kept)
    if shared:
        copy = {v: len(verts) + i for i, v in enumerate(shared)}
        verts = np.concatenate([verts, verts[shared]])
        for k, sel in picks:
            pi, mat, i0, ic, v0 = ranges[k]
            t = idx[i0:i0 + ic].reshape(-1, 3)
            for j in sel:
                for e in range(3):
                    g = int(t[j, e]) + v0
                    if g in copy:
                        t[j, e] = copy[g] - v0
        moved = (moved - set(shared)) | set(copy.values())
    vi = np.array(sorted(moved))
    P = verts["p"][vi].astype(np.float64)
    # the upright: the centre of the stack's lowest 3 cm
    base = P[P[:, 1] < P[:, 1].min() + 0.03]
    c = (base.min(0) + base.max(0)) / 2
    a = math.radians(deg)
    Ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    verts["p"][vi] = ((P - c) @ Ry.T + c).astype(np.float32)
    verts["n"][vi] = (verts["n"][vi].astype(np.float64) @ Ry.T).astype(np.float32)
    rp.save(dst, parts, ranges, verts, idx)
    yaw_part.yaw(dst, dst, flap, deg, centre=c + O[host])
    return c + O[host], len(vi), P.min(0) + O[host], P.max(0) + O[host]


if __name__ == "__main__":
    c, n, a, b = turn(sys.argv[1], sys.argv[2], sys.argv[3],
                      [float(v) for v in sys.argv[4].split(",")], [float(v) for v in sys.argv[5].split(",")])
    print("turned %d stack vertices (%s .. %s) and the flap about x %.3f z %.3f" % (n, a.round(3), b.round(3), c[0], c[2]))
