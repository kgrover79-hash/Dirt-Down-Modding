r"""Slide a piece drawn into a part's ranges (e.g. the 395's GPS mast, in the house) by an offset.

The piece: the triangles wholly inside `box` (world, the part unturned) of the one range that holds the
box's highest point. Vertices the piece shares with triangles that stay get their own copies first.

    python tools\move_piece.py in.mesh out.mesh part x0,y0,z0 x1,y1,z1 dx,dy,dz
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402


def move(src, dst, part, lo, hi, d):
    parts, ranges, verts, idx = rp.load(src)
    host = [p["name"] for p in parts].index(part)
    R, O = rp.placements(parts)
    assert np.allclose(R[host], np.eye(3)), "the piece's part is expected unturned"
    lo, hi = np.asarray(lo, float) - O[host], np.asarray(hi, float) - O[host]
    best, top = None, -np.inf
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if pi != host or not ic:
            continue
        p = verts["p"][idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0]
        inb = ((p > lo) & (p < hi)).all(2).all(1)
        if inb.any() and p[inb][..., 1].max() > top:
            best, top = k, p[inb][..., 1].max()
    assert best is not None, "nothing in the box"
    pi, mat, i0, ic, v0 = ranges[best]
    t = idx[i0:i0 + ic].reshape(-1, 3)
    g = t.astype(np.int64) + v0
    sel = ((verts["p"][g] > lo) & (verts["p"][g] < hi)).all(2).all(1)
    moved = set(np.unique(g[sel]).tolist())
    kept = set()
    for (qi, _, j0, jc, w0) in ranges:                   # every other user of these vertices
        if jc:
            kept.update((idx[j0:j0 + jc].astype(np.int64) + w0).tolist())
    kept = set(np.unique(g[~sel]).tolist()) | (kept - set(g.reshape(-1).tolist()))
    shared = sorted(moved & kept)
    if shared:
        copy = {v: len(verts) + i for i, v in enumerate(shared)}
        verts = np.concatenate([verts, verts[shared]])
        for j in np.nonzero(sel)[0]:
            for e in range(3):
                if int(t[j, e]) + v0 in copy:
                    t[j, e] = copy[int(t[j, e]) + v0] - v0
        moved = (moved - set(shared)) | set(copy.values())
    vi = np.array(sorted(moved))
    verts["p"][vi] = (verts["p"][vi].astype(np.float64) + np.asarray(d, float)).astype(np.float32)
    rp.save(dst, parts, ranges, verts, idx)
    return int(sel.sum()), len(shared)


if __name__ == "__main__":
    f = [[float(v) for v in a.split(",")] for a in sys.argv[4:7]]
    n, s = move(sys.argv[1], sys.argv[2], sys.argv[3], *f)
    print("moved %d triangles (%d shared vertices copied)" % (n, s))
