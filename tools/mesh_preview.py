"""A rough preview of a packed .mesh: flat-shaded triangles, painter's order, from a few angles, to one PNG.

Colours: each prim's vertex colour times its slot's tint (paint: [model] color, trim: [model] trim, a paint area its
[model.paint] colour), the rest as written. Part rotations are ignored (the built models here carry none).
Usage: python tools\\mesh_preview.py <mesh> <out.png> [item.toml]
"""
import math, sys, struct, tomllib
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, __import__("os").path.dirname(__file__))
import mesh_io

SLOTS = ["paint", "trim", "rubber", "steel", "dark", "glass", "lamp", "beacon", "bark", "leaf", "baked", "mirror"]


def load(path, item):
    m = mesh_io.read_mesh(path)
    model = {}
    if item:
        model = tomllib.load(open(item, "rb")).get("model", {})
    tint = {"paint": model.get("color", [1, 1, 1]), "trim": model.get("trim", [0.2, 0.2, 0.2])}
    areas = model.get("paint", {})
    leave = set(model.get("leave_out_named", []))
    parts = m["parts"]
    world = []
    for i, (name, parent, o, r) in enumerate(parts):
        w = np.array(o, float) + (world[parent] if parent >= 0 else 0)
        world.append(w)

    def hidden(i):
        while i >= 0:
            if parts[i][0] in leave:
                return True
            i = parts[i][1]
        return False
    tris, cols = [], []
    for (part, slot, area), v, idx in zip(m["prims"], m["verts"], m["idx"]):
        if hidden(part):
            continue
        a = np.frombuffer(v, dtype=np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)]))
        pos = a["p"] + world[part]
        c = a["c"][:, :3] / 255.0
        name = SLOTS[slot]
        t = areas.get(area) if area else tint.get(name)
        if t is not None:
            c = c * np.array(t)
        ind = np.array(idx).reshape(-1, 3)
        tris.append(pos[ind])
        cols.append(c[ind].mean(axis=1))
    return np.concatenate(tris), np.concatenate(cols)


def view(tris, cols, yaw, pitch, size=700):
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    R = np.array([[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]]) @ np.eye(3)
    P = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    M = P @ R
    p = tris @ M.T
    n = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    ln = np.linalg.norm(n, axis=1) + 1e-12
    n = n / ln[:, None]
    light = np.array([0.4, 0.7, -0.6]); light /= np.linalg.norm(light)
    shade = 0.45 + 0.55 * np.abs(n @ light)
    xy = p[:, :, :2]
    lo, hi = xy.reshape(-1, 2).min(0), xy.reshape(-1, 2).max(0)
    s = (size - 40) / max(hi - lo)
    img = Image.new("RGB", (size, size), (178, 196, 214))
    d = ImageDraw.Draw(img)
    order = np.argsort(p[:, :, 2].mean(1))[::-1]
    for i in order:
        pts = [((x - lo[0]) * s + 20, size - ((y - lo[1]) * s + 20)) for x, y in xy[i]]
        c = tuple(int(255 * min(1, v * shade[i])) for v in cols[i])
        d.polygon(pts, fill=c)
    return img


def main():
    tris, cols = load(sys.argv[1], sys.argv[3] if len(sys.argv) > 3 else None)
    views = [(math.radians(-35), math.radians(-20)), (math.radians(145), math.radians(-20)),
             (math.radians(-90), 0.0), (math.radians(0), math.radians(-89))]
    imgs = [view(tris, cols, y, p) for y, p in views]
    out = Image.new("RGB", (1400, 1400))
    for k, im in enumerate(imgs):
        out.paste(im, ((k % 2) * 700, (k // 2) * 700))
    out.save(sys.argv[2])


if __name__ == "__main__":
    main()
