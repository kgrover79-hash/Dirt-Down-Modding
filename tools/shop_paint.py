"""A mesh with its item's paint, trim and area colours put into it, for tools/render_shop.py: shop_paint.py <mesh> <item.toml> <out.mesh>"""
import os, sys, tomllib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io
V = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
m = mesh_io.read_mesh(sys.argv[1]); M = tomllib.load(open(sys.argv[2], "rb"))["model"]
for k, ((p, slot, area), v) in enumerate(zip(m["prims"], m["verts"])):
    t = M.get("paint", {}).get(area) if area else {0: M["color"], 1: M["trim"]}.get(slot)
    if t:
        a = np.frombuffer(v, V).copy(); a["c"][:, :3] = np.clip(a["c"][:, :3] * np.array(t), 0, 255); m["verts"][k] = a.tobytes()
    m["prims"][k][2] = None
mesh_io.write_mesh(sys.argv[3], m)
