"""Hair-thin strips off a cab's windows: python tools/cab_hairs.py <item path without ending>   (in place)

Long edges a few millimetres wide on the windshield's frame stand alone against the open air and come out under a pixel wide from
the seat, so they show as broken lines that crawl as the house swings. This draws the view from the seat finely, finds the strips of
the cab that are seen as such lines and little else, and leaves them out. Run after cab_backs.py and before mod_coarse.py.
"""
import sys
from collections import Counter
from multiprocessing import Pool
import numpy as np
import cab_backs as cb
import mesh_io

WIDE, LONG, NEAR = 0.010, 0.10, 1.8                      # m: a strip narrower and longer than these, this near the eye


def erode(a, k):
    for ax in (0, 1):
        b = a.copy()
        for s in range(-k, k + 1):
            b &= np.roll(a, s, ax)
        a = b
    return a


def view(a):
    yaw, pit = a
    T = cb.G["T"] - cb.G["eye"]
    y, q = np.radians(yaw), np.radians(pit)
    f = np.array([-np.sin(y) * np.cos(q), np.sin(q), np.cos(y) * np.cos(q)])
    r = np.array([-np.cos(y), 0, -np.sin(y)])
    c = np.stack([T @ r, T @ np.cross(r, f), T @ f], -1)
    c[:, :, :2] *= np.tan(np.radians(50)) / np.tan(np.radians(15))
    front = (np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]) * T[:, 0]).sum(1) < 0
    z, n = cb.raster(c, cb.clip_near(c) & front)
    on = z < 2.2
    thin = on & erode(~erode(on, 2), 2)                  # under five of these fine pixels wide, 2.7 thousandths of the way out
    return Counter(n[on].tolist()), Counter(n[thin].tolist())


def main(stem):
    views = [(y, q) for y in range(-180, 180, 26) for q in (-52, -26, 0, 26, 52)]
    for turn in (1, 2):
        A, B = Counter(), Counter()
        with Pool(5, cb.setup, (stem, None)) as p:
            for a, b in p.imap_unordered(view, views):
                A.update(a)
                B.update(b)
        d, m, T, K, I = cb.load(stem)
        eye = np.array(d["seat"][0]["eye"])
        e = np.linalg.norm(T - np.roll(T, 1, 1), axis=2).max(1)
        h = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / np.maximum(e, 1e-9)
        near = np.linalg.norm(T.mean(1) - eye, axis=1) < NEAR
        out = [t for t in B if I[t][2] and near[t] and h[t] < WIDE and e[t] > LONG and B[t] >= 40 and B[t] > 0.35 * A[t]]
        print("%s: turn %d, %d fine-line pixels, %d strips left out" % (stem, turn, sum(B[t] for t in B if I[t][2] and near[t]), len(out)))
        for t in sorted(out, key=lambda t: -B[t]):
            print("   %4d of %4d pixels, %.1f mm wide, %.2f m long, at %s" % (B[t], A[t], h[t] * 1000, e[t], T[t].mean(0).round(2).tolist()))
        if not out:
            break
        gone = {}
        for t in out:
            gone.setdefault(int(I[t][0]), set()).add(int(I[t][1]))
        for i, js in gone.items():
            ix = np.array(m["idx"][i]).reshape(-1, 3)
            left = ix[[j for j in range(len(ix)) if j not in js]]
            keep, new = np.unique(left, return_inverse=True)
            m["verts"][i] = np.frombuffer(m["verts"][i], cb.DT)[keep].tobytes()
            m["idx"][i] = [int(k) for k in new.reshape(-1)]
        mesh_io.write_mesh(stem + ".mesh", m)


if __name__ == "__main__":
    main(sys.argv[1])
