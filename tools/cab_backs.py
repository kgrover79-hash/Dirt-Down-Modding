"""Backs for the cab's one-sided panels: python tools/cab_backs.py <item path without ending> [--look <picture folder>]   (in place, once)

The game leaves out surfaces that face away, and parts of the cab's posts and trims have only an outside face: from the seat the
sky shows through them in slivers that flash as the house swings. This draws the view from the seat every way round, from the eye
and a little beside it, finds the panels of the cab seen from behind with nothing close at their back, and adds the same panel
facing in. Run after dig_page.py and before mod_coarse.py. With --look it changes nothing and draws pictures, sky-through in red.
"""
import os, sys, tomllib
from collections import Counter
from multiprocessing import Pool
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

DT = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
PARTS = ("house", "cab_fittings")
CLOSE = 0.02                                             # m: a surface this near behind the panel already closes the view
W, H = 960, 800
G = {}


def load(stem):
    d = tomllib.load(open(stem + ".toml", "rb"))
    m = mesh_io.read_mesh(stem + ".mesh")
    skip = tuple(d["model"].get("leave_out", []))
    w = []
    for _, par, o, _ in m["parts"]:
        w.append(np.array(o, float) + (w[par] if par >= 0 else 0))
    T, K, I = [], [], []
    for i, ((p, slot, _), v, ix) in enumerate(zip(m["prims"], m["verts"], m["idx"])):
        n = m["parts"][p][0]
        if slot == 5 or (skip and n.startswith(skip)):
            continue
        a, ix = np.frombuffer(v, DT), np.array(ix).reshape(-1, 3)
        T.append((a["p"] + w[p])[ix])
        K.append(a["c"][ix[:, 0]][:, :3])
        I.append(np.stack([np.full(len(ix), i), np.arange(len(ix)), np.full(len(ix), n in PARTS)], 1))
    return d, m, np.concatenate(T), np.concatenate(K), np.concatenate(I)


def raster(c, sel):
    Z, N, F = np.full((H, W), 1e9), np.full((H, W), -1), W / 2 / np.tan(np.radians(50))
    for t in np.nonzero(sel)[0]:
        s = c[t]
        X, Y = W / 2 + F * s[:, 0] / s[:, 2], H / 2 - F * s[:, 1] / s[:, 2]
        x0, x1, y0, y1 = max(0, int(X.min())), min(W - 1, int(X.max()) + 1), max(0, int(Y.min())), min(H - 1, int(Y.max()) + 1)
        A = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
        if x0 > x1 or y0 > y1 or abs(A) < 1e-6:
            continue
        gx, gy = np.arange(x0, x1 + 1)[None] + .5, np.arange(y0, y1 + 1)[:, None] + .5
        b = ((gx - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (gy - Y[0])) / A
        e = ((X[1] - X[0]) * (gy - Y[0]) - (gx - X[0]) * (Y[1] - Y[0])) / A
        q = (1 - b - e) / s[0, 2] + b / s[1, 2] + e / s[2, 2]
        z = np.where((b >= 0) & (e >= 0) & (b + e <= 1) & (q > 0), 1 / np.where(q > 0, q, 1), 1e9)
        zz, nn = Z[y0:y1 + 1, x0:x1 + 1], N[y0:y1 + 1, x0:x1 + 1]
        l = z < zz
        zz[l], nn[l] = z[l], t
    return Z, N


def clip_near(c):
    return (c[:, :, 2] > 0.03).all(1) & (c[:, :, 2].min(1) < 8)


def view(a):
    off, yaw, pit = a
    T = G["T"] - G["eye"] - off
    y, q = np.radians(yaw), np.radians(pit)
    f = np.array([-np.sin(y) * np.cos(q), np.sin(q), np.cos(y) * np.cos(q)])
    r = np.array([-np.cos(y), 0, -np.sin(y)])
    c = np.stack([T @ r, T @ np.cross(r, f), T @ f], -1)
    front = (np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * T[:, 0]).sum(1) < 0
    ok = clip_near(c)
    zf, nf = raster(c, ok & front)
    zb, nb = raster(c, ok & ~front & (G["I"][:, 2] == 1))
    hole = (nb >= 0) & (zf - zb > CLOSE)
    ids, n = np.unique(nb[hole], return_counts=True)
    if G["look"]:
        from PIL import Image
        col = np.where((nf >= 0)[..., None], G["K"][nf], [150, 190, 230]).astype(np.uint8)
        col[hole] = [255, 0, 0]
        Image.fromarray(col).save(os.path.join(G["look"], "%s_%+04d_%+03d.png" % (os.path.basename(G["stem"]), yaw, pit)))
    return dict(zip(ids.tolist(), n.tolist()))


def setup(stem, look):
    d, _, T, K, I = load(stem)
    G.update(stem=stem, look=look, T=T, K=K, I=I, eye=np.array(d["seat"][0]["eye"]))


def main():
    stem, look = sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None
    eyes = [np.zeros(3)] if look else [np.array(o) for o in ((0, 0, 0), (.07, .05, .05), (-.07, -.05, .05), (0, .03, -.09))]
    views = [(o, yaw, pit) for o in eyes for yaw in range(-180, 180, 60) for pit in (-45, 0, 45)]
    with Pool(6, setup, (stem, look)) as pool:
        got = Counter()
        for c in pool.imap_unordered(view, views):
            got.update(c)
    d, m, T, K, I = load(stem)
    print("%s: %d panels seen from behind, %d pixels in %d views" % (stem, len(got), sum(got.values()), len(views)))
    size = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    for t, n in got.most_common(8):
        print("   %-13s %6d pixels, %.4f m2, colour %s, at %s" % (m["parts"][m["prims"][I[t][0]][0]][0], n, size[t], K[t].tolist(), T[t].mean(0).round(2).tolist()))
    if look:
        return
    by = {}
    for t in got:
        by.setdefault(int(I[t][0]), []).append(int(I[t][1]))
    for i, js in by.items():
        a = np.frombuffer(m["verts"][i], DT)
        tri = np.array(m["idx"][i]).reshape(-1, 3)[sorted(js)][:, ::-1]      # turned round
        keep, new = np.unique(tri, return_inverse=True)
        v = a[keep].copy()
        v["n"] = -v["n"]
        m["verts"][i] = m["verts"][i] + v.tobytes()
        m["idx"][i] = list(m["idx"][i]) + [int(k) + len(a) for k in new.reshape(-1)]
    n = mesh_io.write_mesh(stem + ".mesh", m)
    assert n <= 16 << 20, n
    print("   written, %.2f of 16 MB" % (n / 2 ** 20))


if __name__ == "__main__":
    main()
