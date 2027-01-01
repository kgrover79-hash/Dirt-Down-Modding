"""The excavators' cab roof in glass: python tools/roof_352.py <folder> [bigdig352 | bigdig395 | bigdig395_mass]   (in place, once, on a test copy)

The roof is two skins over the seat. Both are cut open between the side rails, the opening's edge is closed, and a pane
that follows the top skin is laid in it, in the cab's own window glass. The dome light moves back off the opening.
The walk surface keeps the roof solid to stand on; the far copy has to be made again after (the kit's mod_coarse.py).
"""
import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import game_limits, mesh_io

# the opening (metres in the item's frame: x to the left, z forward), the heights the two skins lie between, how far the
# pane's face is under the top skin, the box round the dome light, how far back the light goes
CABS = {
    "bigdig352": ((0.76, 1.36, 0.74, 1.53), (3.07, 3.165), 0.012, (0.98, 3.07, 1.01, 1.18, 3.13, 1.11), -0.41),
    "bigdig395": ((0.88, 1.56, 0.84, 1.735), (3.55, 3.645), 0.014, (1.13, 3.54, 1.146, 1.363, 3.61, 1.262), -0.47),
}
CABS["bigdig395_mass"] = CABS["bigdig395"]
ITEM = sys.argv[2] if len(sys.argv) > 2 else "bigdig352"
(X0, X1, Z0, Z1), (Y0, Y1), DROP, LAMP, LAMP_BACK = CABS[ITEM]
DT = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])


def clip(poly, k, at, keep_low):
    """poly (n x 10: position, normal, colour) cut at coordinate k = at: (the wanted side, the other side)"""
    a, b = [], []
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        low = p[k] <= at
        (a if low == keep_low else b).append(p)
        if (p[k] - at) * (q[k] - at) < 0:
            m = p + (q - p) * (at - p[k]) / (q[k] - p[k])
            a.append(m); b.append(m)
    return a, b


def fan(poly):
    for i in range(1, len(poly) - 1):
        t = [poly[0], poly[i], poly[i + 1]]
        if np.linalg.norm(np.cross(t[1][:3] - t[0][:3], t[2][:3] - t[0][:3])) > 1e-9:
            yield t


def pack(rows, origin):
    r = np.array(rows)
    v = np.zeros(len(r), DT)
    v["p"] = r[:, :3] - origin
    v["n"] = r[:, 3:6] / (np.linalg.norm(r[:, 3:6], axis=1)[:, None] + 1e-12)
    v["c"] = np.clip(np.round(r[:, 6:10]), 0, 255)
    return v.tobytes()


def height(tris, x, z, top):
    best = None
    for t in tris:
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = [q[:3] for q in t]
        d = (bz - cz) * (ax - cx) + (cx - bx) * (az - cz)
        if abs(d) < 1e-12:
            continue
        u = ((bz - cz) * (x - cx) + (cx - bx) * (z - cz)) / d
        w = ((cz - az) * (x - cx) + (ax - cx) * (z - cz)) / d
        if min(u, w, 1 - u - w) < -1e-4:
            continue
        y = u * ay + w * by + (1 - u - w) * cy
        if best is None or (y > best if top else y < best):
            best = y
    assert best is not None, ("no roof at", x, z)
    return best


def main(d):
    path = os.path.join(d, ITEM + ".mesh")
    m = mesh_io.read_mesh(path)
    world = []
    for _, parent, o, _ in m["parts"]:
        world.append(np.array(o, float) + (world[parent] if parent >= 0 else 0))
    house = [i for i, p in enumerate(m["parts"]) if p[0] == "house"][0]
    cut, lamps = [], 0
    for k, (part, slot, _) in enumerate(m["prims"]):
        name = m["parts"][part][0]
        a = np.frombuffer(m["verts"][k], DT).copy()
        pos = a["p"].astype(float) + world[part]
        idx = np.array(m["idx"][k]).reshape(-1, 3)
        if name in ("cab_fittings", "cab_lit"):
            on = np.all(pos > LAMP[:3], 1) & np.all(pos < LAMP[3:], 1)
            if on.any():
                whole = on[idx].all(1) | ~on[idx].any(1)
                assert whole.all(), "the dome light shares a face with something else"
                a["p"][on, 2] += LAMP_BACK
                m["verts"][k] = a.tobytes()
                lamps += int(on.sum())
            continue
        if part != house or slot != 10:
            continue
        q = pos[idx]
        lo, hi = q.min(1), q.max(1)
        hit = (hi[:, 0] > X0) & (lo[:, 0] < X1) & (hi[:, 2] > Z0) & (lo[:, 2] < Z1) & (lo[:, 1] > Y0) & (hi[:, 1] < Y1)
        if not hit.any():
            continue
        rows = np.concatenate([pos, a["n"], a["c"]], 1).astype(float)
        extra = []
        for t in idx[hit]:
            poly = [rows[i] for i in t]
            for axis, at, low in ((0, X0, False), (0, X1, True), (2, Z0, False), (2, Z1, True)):
                poly, rest = clip(poly, axis, at, low)
                extra += [v for f in fan(rest) for v in f]
                if len(poly) < 3:
                    break
            else:
                cut += list(fan(poly))
        n = len(a)
        m["idx"][k] = idx[~hit].ravel().tolist() + list(range(n, n + len(extra)))
        m["verts"][k] = a.tobytes() + (pack(extra, world[part]) if extra else b"")
    assert cut and lamps, (len(cut), lamps)

    top = [t for t in cut if np.mean([v[4] for v in t]) > 0.5]
    # the pane, the top skin's own shape a little lower, added to the cab's windows
    g = [k for k, p in enumerate(m["prims"]) if p[0] == house and p[1] == 5][0]
    glass = np.frombuffer(m["verts"][g], DT)["c"][0].astype(float)
    pane = []
    for t in top:
        for v in t:
            w = v.copy(); w[1] -= DROP; w[6:10] = glass
            pane.append(w)
    # the opening's edge, from the lining up to the top skin, facing into the opening
    frame = [k for k, p in enumerate(m["prims"]) if p[0] == house and p[1] == 10][0]
    colour = np.array([22, 22, 24, 255.0])
    ring, e, N = [], 1e-3, 14
    for (xa, za), (xb, zb), nrm in (((X0, Z0), (X0, Z1), (1, 0, 0)), ((X1, Z0), (X1, Z1), (-1, 0, 0)),
                                    ((X0, Z0), (X1, Z0), (0, 0, 1)), ((X0, Z1), (X1, Z1), (0, 0, -1))):
        pts = []
        for i in range(N + 1):
            x, z = xa + (xb - xa) * i / N, za + (zb - za) * i / N
            sx, sz = min(max(x, X0 + e), X1 - e), min(max(z, Z0 + e), Z1 - e)
            pts.append((np.array([x, height(cut, sx, sz, False), z]), np.array([x, height(cut, sx, sz, True), z])))
        for (a0, a1), (b0, b1) in zip(pts, pts[1:]):
            for t in ((a0, b0, b1), (a0, b1, a1)):
                if np.dot(np.cross(t[1] - t[0], t[2] - t[0]), nrm) < 0:
                    t = (t[0], t[2], t[1])
                ring += [np.concatenate([p, nrm, colour]) for p in t]
    for k, add in ((g, pane), (frame, ring)):
        n = len(m["verts"][k]) // 28
        m["verts"][k] += pack(add, world[house])
        m["idx"][k] = list(m["idx"][k]) + list(range(n, n + len(add)))
    mesh_io.write_mesh(path, m)
    walk = os.path.join(d, ITEM + ".walk.toml")
    t = open(walk, encoding="utf-8").read()
    t, n = re.subn(r'mesh_hash = "[0-9a-f]+"', 'mesh_hash = "%016x"' % game_limits.fnv1a64(open(path, "rb").read()), t, count=1)
    assert n == 1
    open(walk, "w", encoding="utf-8", newline="\n").write(t)
    print("cut %d faces, pane %d, edge %d, dome light corners moved %d" % (len(cut), len(pane) // 3, len(ring) // 3, lamps))


main(sys.argv[1])
