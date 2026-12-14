r"""Weld a Dirt Town .mesh (DIGM v2): vertices that are byte-for-byte the same (position, normal and
colour) within one vertex block are stored once, and the triangles point at the one copy. Nothing
drawn changes; the file gets smaller. The game takes a .mesh of at most 16 MB.

A vertex block is the vertices the ranges sharing one base (v0) index into.

    python tools\weld_mesh.py in.mesh out.mesh
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402

LIMIT = 16 * 1024 * 1024


def weld(src, dst, pos_tol=0.0, nrm_tol=0.0):
    """pos_tol (m) and nrm_tol (unit-normal components) > 0 also weld vertices that close: none
    drawn differently at those sizes (0.1 mm, 0.002 ~ 0.1 deg)."""
    parts, ranges, verts, idx = rp.load(src)
    groups = {}
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        groups.setdefault(v0, []).append(k)
    if pos_tol > 0:
        key = np.zeros(len(verts), np.dtype([("p", "<i8", 3), ("n", "<i4", 3), ("c", "u1", 4)]))
        key["p"] = np.round(verts["p"] / pos_tol)
        key["n"] = np.round(verts["n"] / nrm_tol)
        key["c"] = verts["c"]
        raw = key.view(np.dtype((np.void, key.dtype.itemsize)))
    else:
        raw = verts.view(np.dtype((np.void, verts.dtype.itemsize)))
    new_verts, new_idx, new_ranges = [], [], []
    base, remaps, bases = 0, {}, {}
    for v0 in sorted(groups):                        # the blocks keep their order
        used = np.unique(np.concatenate([idx[ranges[k][2]:ranges[k][2] + ranges[k][3]].astype(np.int64)
                                         for k in groups[v0]]))
        uniq, first, inv = np.unique(raw[v0 + used], return_index=True, return_inverse=True)
        # local index (relative to v0) -> welded index (relative to the new base)
        remap = np.full(int(used.max()) + 1, -1, np.int64)
        remap[used] = inv.reshape(-1)
        new_verts.append(verts[v0 + used[first]])
        remaps[v0], bases[v0] = remap, base
        base += len(uniq)
    ipos = 0
    for (pi, mat, i0, ic, v0) in ranges:             # the ranges and their triangles keep theirs
        t = remaps[v0][idx[i0:i0 + ic].astype(np.int64)].reshape(-1, 3)
        # a triangle welded to a line or a point draws nothing; one repeated with the same winding
        # draws the same pixels twice (an opposite winding is the other side of a plate: kept)
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        rot = np.argmin(t, axis=1)
        canon = np.stack([np.roll(r, -k) for r, k in zip(t, rot)]) if len(t) else t
        _, keep = np.unique(canon, axis=0, return_index=True)
        t = t[np.sort(keep)].reshape(-1)
        if len(t) == 0:
            # a piece smaller than the weld (the 988's sub-mm bits): the game refuses an empty
            # primitive ("primitive N has 0 indices"), so the range goes
            continue
        new_idx.append(t.astype("<u4"))
        new_ranges.append([pi, mat, ipos, len(t), bases[v0]])
        ipos += len(t)
    lost = {r[0] for r in ranges if r[3]} - {r[0] for r in new_ranges}
    assert not lost, "welding would leave parts with nothing drawn: %s" % [parts[i]["name"] for i in lost]
    verts2 = np.concatenate(new_verts)
    idx2 = np.concatenate(new_idx)
    rp.save(dst, parts, new_ranges, verts2, idx2)
    return len(verts), len(verts2), os.path.getsize(dst)


if __name__ == "__main__":
    before, after, size = weld(sys.argv[1], sys.argv[2])
    print("welded %s: %d -> %d vertices, %.2f MB%s" % (
        sys.argv[2], before, after, size / 2 ** 20, "" if size <= LIMIT else "  STILL OVER 16 MB"))
