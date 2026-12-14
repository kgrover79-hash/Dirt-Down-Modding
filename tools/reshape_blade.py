r"""Resize the D11 model's blade to another blade's width and height.

The model's blade (part d5_blade_geo under d5_blade, built forward, left, up) is the mod's 6.77 m by
3.45 m one. A blade of another size is drawn from it:

  - across (the model's y): scaled about the blade pin by `width_share`;
  - up (the model's z): only what stands above the blade pin is scaled, by `top_share`, so the cutting
    edge and the pins on the blade's back stay where the push arms and cylinders meet them;
  - forward: unchanged.

Every part hung under d5_blade (the cylinders' and the arms' pins on the blade) is moved the same way,
so the rig's cylinders still reach the blade.

    python tools\reshape_blade.py in.mesh out.mesh width_share top_share
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402

BLADE, BLADE_GEO = "d5_blade", "d5_blade_geo"


def reshape(src, dst, width_share, top_share):
    parts, ranges, verts, idx = rp.load(src)
    R, O = rp.placements(parts)
    ix = {p["name"]: i for i, p in enumerate(parts)}
    b = ix[BLADE]
    pin = O[b]

    def under(i):
        p = parts[i]["parent"]
        while p >= 0:
            if p == b:
                return True
            p = parts[p]["parent"]
        return False

    def T(rel):
        rel = np.array(rel, float)
        rel[..., 1] *= width_share
        up = rel[..., 2]
        rel[..., 2] = np.where(up > 0, up * top_share, up)
        return rel

    # the blade's own triangles, in the blade pin's frame (the model's blade parts are not turned)
    geo = ix[BLADE_GEO]
    assert np.allclose(R[geo], np.eye(3)), "the blade is turned in the model"
    moved = 0
    for (pi, mat, i0, ic, v0) in ranges:
        if pi != geo:
            continue
        vi = np.unique(idx[i0:i0 + ic].astype(np.int64) + v0)
        rel = verts["p"][vi].astype(float) + (O[geo] - pin)
        newrel = T(rel)
        verts["p"][vi] = newrel - (O[geo] - pin)
        n = verts["n"][vi].astype(float)
        up = rel[:, 2] > 0
        n[:, 1] /= width_share
        n[up, 2] /= top_share
        verts["n"][vi] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        moved += len(vi)

    # the parts hung under the blade: their pins moved likewise, written back relative to their parents
    new_world = {}
    out_parts = list(parts)
    for i in range(len(parts)):
        if not under(i):
            continue
        new_world[i] = pin + T(O[i] - pin)
    for i, w in new_world.items():
        p = parts[i]["parent"]
        parent_world = new_world.get(p, O[p])
        f = struct.unpack_from("<32si7f", parts[i]["raw"])
        local = R[p].T @ (w - parent_world)
        out_parts[i] = dict(parts[i], raw=struct.pack("<32si7f", f[0], f[1], *local, *f[5:]))
    rp.save(dst, out_parts, ranges, verts, idx)
    return moved, len(new_world)


if __name__ == "__main__":
    a = sys.argv
    moved, pins = reshape(a[1], a[2], float(a[3]), float(a[4]))
    print("reshaped the blade: %d vertices, %d pins under it (width x%.3f, above the pin x%.3f)"
          % (moved, pins, float(a[3]), float(a[4])))
