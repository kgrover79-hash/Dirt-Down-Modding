r"""Simplify one part of a Dirt Town .mesh (DIGM v2) by vertex clustering: the part's vertices are
merged on a grid `cell` metres fine, kept apart where their colour or their normal differs (so
creases and paint edges stay), each merged vertex at its members' mean; triangles that collapse go.
Every other part is untouched. Weld the result (weld_mesh.py) to drop the vertices left unused.

    python tools\simplify_part.py in.mesh out.mesh part cell_m
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402

NORMAL_STEP = 0.35          # normals binned this coarsely: about 20 deg, so creases keep their edge


def simplify(src, dst, part, cell):
    parts, ranges, verts, idx = rp.load(src)
    pis = {i for i, p in enumerate(parts) if p["name"] == part}
    assert pis, "no part %r" % part
    mine = [k for k, r in enumerate(ranges) if r[0] in pis]
    before = sum(ranges[k][3] for k in mine) // 3

    # the part's triangles as global vertex indices
    tris = [idx[ranges[k][2]:ranges[k][2] + ranges[k][3]].astype(np.int64) + ranges[k][4] for k in mine]
    used = np.unique(np.concatenate(tris))
    V = verts[used]
    key = np.zeros(len(V), np.dtype([("g", "<i8", 3), ("n", "<i2", 3), ("c", "u1", 4)]))
    key["g"] = np.floor(V["p"] / cell)
    key["n"] = np.round(V["n"] / NORMAL_STEP)
    key["c"] = V["c"]
    _, inv = np.unique(key.view(np.dtype((np.void, key.dtype.itemsize))), return_inverse=True)
    inv = inv.reshape(-1)
    n = inv.max() + 1
    cnt = np.bincount(inv, minlength=n).astype(float)
    new = np.zeros(n, verts.dtype)
    for a in range(3):
        new["p"][:, a] = np.bincount(inv, V["p"][:, a].astype(float), n) / cnt
        new["n"][:, a] = np.bincount(inv, V["n"][:, a].astype(float), n)
    new["n"] /= np.maximum(np.linalg.norm(new["n"], axis=1, keepdims=True), 1e-12)
    first = np.full(n, -1, np.int64)
    first[inv[::-1]] = np.arange(len(inv))[::-1]
    new["c"] = V["c"][first]

    lut = np.full(int(used.max()) + 1, -1, np.int64)
    lut[used] = inv
    base = len(verts)
    verts2 = np.concatenate([verts, new])
    ranges2 = [list(r) for r in ranges]
    pieces, pos = [], 0
    for k, r in enumerate(ranges):
        pi, mat, i0, ic, v0 = r
        if k in mine:
            t = lut[idx[i0:i0 + ic].astype(np.int64) + v0].reshape(-1, 3)
            t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])].reshape(-1)
            pieces.append(t.astype("<u4"))
            ranges2[k] = [pi, mat, pos, len(t), base]
        else:
            pieces.append(idx[i0:i0 + ic])
            ranges2[k] = [pi, mat, pos, ic, v0]
        pos += ranges2[k][3]
    after = sum(ranges2[k][3] for k in mine) // 3
    ranges2 = [r for r in ranges2 if r[3] > 0]       # the game refuses an empty primitive
    rp.save(dst, parts, ranges2, verts2, np.concatenate(pieces))
    return before, after


if __name__ == "__main__":
    b, a = simplify(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
    print("simplified %s in %s: %d -> %d triangles" % (sys.argv[3], sys.argv[2], b, a))
