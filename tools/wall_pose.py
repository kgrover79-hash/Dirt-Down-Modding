"""Draw the wall paver with its mould out: wall_pose.py <mesh> <out.mesh> <x> <up> <h> <w> [wall: 1 adds a length of wall behind the mould]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
from add_driver import box
from paver_narrow import AX
from paver_wall import ZF, G
src, out = sys.argv[1:3]; x, up, h, w = map(float, sys.argv[3:7])
m = mesh_io.read_mesh(src); P = m["parts"]; ix = {p[0]: i for i, p in enumerate(P)}; top = max(0, h - 1)
def by(n, *d): P[ix[n]][2] = [a + b for a, b in zip(P[ix[n]][2], d)]
by("wall_beam", (1 if x > 0 else -1) * max(0, abs(x) - 1.15), 0, 0); by("wall_car", x, up, 0); by("wall_a", w / 2, 0, 0); by("wall_b", -w / 2, 0, 0)
for s in "ab":
    for k in (1, 2, 3): by("wall_%s%d" % (s, k), 0, top * (k - 1) / 2, 0)
by("wall_top", 0, h, 0); by("wall_hop", 0, top, 0)
n = round(w * 4); gone = {ix["wall_pan%d" % k] for k in range(n + 1, 5)}
for k in range(1, 5): by("wall_pan%d" % k, (k - 0.5) * 0.25 - w / 2, 0, 0)
keep = [i for i, p in enumerate(m["prims"]) if p[0] not in gone]
m["prims"], m["verts"], m["idx"] = [[m[a][i] for i in keep] for a in ("prims", "verts", "idx")]
if len(sys.argv) > 7: box(m, ix["frame"], 3, (176, 174, 168), (x, G + h / 2, ZF - 3.6), (w / 2, h / 2, 3.4), AX)
mesh_io.write_mesh(out, m)
