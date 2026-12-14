r"""Turn one part of a Dirt Town .mesh (DIGM v2) about the world vertical through its own drawn
centre: the part's pivot and rotation are rewritten (relative to its parent), its vertices and
children ride along. Used for the 395's exhaust flap, which hinged on the wrong edge.

    python tools\yaw_part.py in.mesh out.mesh part degrees
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402


def mat_quat(m):
    """Rotation matrix -> (x, y, z, w), the order repaint.quat_mat reads."""
    t = m[0, 0] + m[1, 1] + m[2, 2]
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4)
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = (s / 4, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = ((m[0, 1] + m[1, 0]) / s, s / 4, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    else:
        s = math.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, s / 4, (m[1, 0] - m[0, 1]) / s)
    q = np.array(q)
    return q / np.linalg.norm(q)


def yaw(src, dst, name, deg, centre=None):
    """centre: a world point on the upright to turn about (default: the part's drawn centre)"""
    parts, ranges, verts, idx = rp.load(src)
    i = next(k for k, p in enumerate(parts) if p["name"] == name)
    R, O = rp.placements(parts)
    # the part's drawn centre, in the world
    pts = []
    for (pi, mat, i0, ic, v0) in ranges:
        if pi == i and ic:
            pts.append(verts["p"][v0 + idx[i0:i0 + ic].astype(np.int64)])
    pts = np.concatenate(pts) @ R[i].T + O[i]
    c = (pts.min(0) + pts.max(0)) / 2 if centre is None else np.asarray(centre, float)
    a = math.radians(deg)
    Ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    Rw, Ow = Ry @ R[i], c + Ry @ (O[i] - c)
    pr = parts[i]["parent"]
    Rp, Op = (R[pr], O[pr]) if pr >= 0 else (np.eye(3), np.zeros(3))
    rot, piv = Rp.T @ Rw, Rp.T @ (Ow - Op)
    raw = parts[i]["raw"]
    nm, parent, *_ = rp.PART.unpack(raw)
    parts[i]["raw"] = rp.PART.pack(nm, parent, *piv, *mat_quat(rot))
    rp.save(dst, parts, ranges, verts, idx)
    # check: the part's drawn box is where it was, turned about c
    p2, r2, v2, i2 = rp.load(dst)
    R2, O2 = rp.placements(p2)
    pts2 = np.concatenate([v2["p"][v0 + i2[i0:i0 + ic].astype(np.int64)] for (pi, m_, i0, ic, v0) in r2 if pi == i and ic])
    pts2 = pts2 @ R2[i].T + O2[i]
    assert np.allclose(pts2, (pts - c) @ Ry.T + c, atol=1e-4)
    return c, O[i], Ow


if __name__ == "__main__":
    c, o, o2 = yaw(sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]))
    print("turned %s about x %.3f z %.3f: pivot %s -> %s" % (sys.argv[3], c[0], c[2], o.round(3), o2.round(3)))
